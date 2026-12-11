# SHOEX — SYSTEM ARCHITECTURE (Tài liệu Kiến trúc Hệ thống)

## 1. Tổng quan Kiến trúc Hợp nhất (Unified FastAPI Architecture)

SHOEX sử dụng mô hình **Unified FastAPI ASGI Application** (`app/main.py`, entrypoint Serverless tại `api/index.py`), phục vụ đồng thời trên một tiến trình duy nhất:
1. **Giao diện Web Server-Side Rendering (Jinja2 Templates)**: Storefront cho khách hàng (`/`, `/products`, `/cart`, `/checkout`, `/my-orders`) và Admin Control Center (`/admin/*`).
2. **RESTful API (`/api/v1/...`) + Swagger OpenAPI (`/docs`, `/redoc`)**: Dành cho tích hợp hệ thống và kiểm thử chấm bài ASM ITA203.
3. **Tầng Trí tuệ Nhân tạo tích hợp**:
   - **Synchronous/Threadpool ML Inference**: Nạp Singleton `tfidf_vectorizer.pkl` & `priority_model.pkl` (`@lru_cache`).
   - **Non-blocking Async BackgroundTasks**: Gọi OpenAI Chat Completions API bằng `httpx.AsyncClient` sau khi đã trả HTTP response cho khách hàng.

---

## 2. Sơ đồ Kiến trúc Tổng thể

```mermaid
flowchart TB
    Client["Trình duyệt Web / API Client / Swagger"] --> Vercel["Vercel Serverless (api/index.py + vercel.json) / Local Uvicorn"]
    Vercel --> Middleware["FastAPI + SessionMiddleware (HttpOnly Cookie) + Exception Handler"]

    Middleware --> WebRouter["Web SSR Routers (app/routers/web/*)<br/>Session Cookie + CSRF + RBAC"]
    Middleware --> ApiRouter["REST API Routers (app/routers/api/*)<br/>X-API-Key Header Auth"]

    WebRouter --> Services["Service Layer (app/services/*)<br/>Order / Cart / Product / Auth / Dashboard / Storage"]
    ApiRouter --> Services

    Services --> ML["ML Priority Classifier (app/ai/ml_classifier.py)<br/>Singleton: tfidf_vectorizer.pkl + priority_model.pkl"]
    Services --> ORM["SQLAlchemy 2.0 ORM (app/models/* & app/core/database.py)"]
    Services -- "Nếu priority == 'High'" --> BG["FastAPI BackgroundTasks<br/>process_high_priority_order_task_async"]

    BG --> OpenAI["OpenAI Chat Completions API<br/>(httpx.AsyncClient, timeout 6s, retry, fallback)"]
    BG --> BGSess["SessionLocal() độc lập"]
    BGSess --> DB

    ORM --> DB["Dual-Dialect Database<br/>• Cloud: Supabase PostgreSQL (Supavisor Port 6543, NullPool)<br/>• Local: Microsoft SQL Server (SHOEX_DB)"]
    Services --> Storage["Supabase Storage Bucket<br/>(Upload ảnh sản phẩm)"]
```

---

## 3. Phân tầng Mã nguồn (Layered Architecture)

| Tầng | Đường dẫn | Trách nhiệm chính |
|---|---|---|
| **Serverless Entrypoint** | `api/index.py`, `vercel.json` | Export `app` cho `@vercel/python` runtime. |
| **App Bootstrap** | `app/main.py` | Khởi tạo FastAPI, `SessionMiddleware`, mount `/static`, đăng ký router, custom HTTP exception handler (JSON cho `/api/*`, HTML `error.html` cho Web). |
| **Core Infrastructure** | `app/core/{config,database,security,logging_config}.py` | Đọc `.env`, Dual-Dialect SQLAlchemy Engine (`NullPool` cho Supavisor 6543 / `pyodbc` cho SQL Server), PBKDF2-HMAC-SHA256, `X-API-Key`, CSRF, `sanitize_redirect_url`, structured stdout logging. |
| **ORM Models** | `app/models/*.py` | 10 SQLAlchemy 2.0 Declarative Models (`Mapped` / `mapped_column`) khớp 1-1 với CSDL. |
| **Validation Schemas** | `app/schemas/*.py` | Pydantic v2 schemas validate đầu vào/đầu ra REST API. |
| **Business Services** | `app/services/*.py` | Nghiệp vụ đặt hàng (trừ tồn kho nguyên tử, snapshot giá, tổng hợp `product_description`), giỏ hàng 1-1, sản phẩm/biến thể, xác thực/hồ sơ, thống kê dashboard, upload Supabase Storage. |
| **HTTP Routers** | `app/routers/api/*.py`, `app/routers/web/*.py` | Định tuyến tách biệt 2 lớp REST API và Web SSR. |
| **AI & ML Engine** | `app/ai/{preprocessor,ml_classifier,openai_mailer}.py` | Tiền xử lý tiếng Việt NFC, dự đoán priority từ `.pkl`, sinh email VIP qua OpenAI API (sync & async) + structured fallback. |
| **Background Workers** | `app/tasks/order_background.py` | Xử lý bất đồng bộ đơn `High Priority` với `SessionLocal()` độc lập và máy trạng thái 4 bước trong `order_logs`. |
| **Presentation** | `app/templates/`, `app/static/` | Giao diện Jinja2 Responsive (Storefront + Admin Portal) & client JS tối giản không lưu secret. |

---

## 4. Kiến trúc Bảo mật Tách lớp (Security Boundaries)

1. **Tách biệt Cơ chế Xác thực**:
   - **Programmatic REST API (`/api/v1/*`)**: Bắt buộc Header `X-API-Key` so sánh chống timing attack bằng `secrets.compare_digest`. Không chấp nhận cookie trình duyệt.
   - **Web SSR (`/admin/*`, `/cart`, `/checkout`, `/my-orders`)**: Sử dụng Signed HttpOnly Cookie (`shoex_session`, `SameSite=Lax`) kết hợp **RBAC** (`role == "admin"` vs `"customer"`) và **CSRF Token** bắt buộc trên mọi biểu mẫu `POST`.
2. **Zero Secret Exposure**: Không bao giờ nhúng `APP_API_KEY`, `OPENAI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY` vào HTML/JS phía trình duyệt.
3. **Chống lỗi Bảo mật Phổ biến**:
   - **SQL Injection**: 100% truy vấn tham số hóa qua SQLAlchemy 2.0 ORM.
   - **XSS**: Jinja2 auto-escaping mặc định; loại bỏ chèn chuỗi trực tiếp vào JS `confirm()`.
   - **Open Redirect**: Mọi `next_url` và `Referer` đều đi qua `sanitize_redirect_url()`.
   - **Password Storage**: PBKDF2-HMAC-SHA256 (260,000 iterations + random salt).

---

## 5. Thiết kế Sync vs Async & Tối ưu Serverless

- **Tại sao dùng `def` kết hợp `async def` + `anyio.to_thread.run_sync`?**
  - Trình điều khiển DB `psycopg2` / `pyodbc` là đồng bộ. Trong FastAPI, route `def` tự động chạy trên worker threadpool để không khóa event loop.
  - Các tác vụ I/O mạng như gọi OpenAI API (`httpx.AsyncClient`) và upload ảnh Supabase Storage (`httpx.AsyncClient`) chạy `async/await` hoàn toàn non-blocking.
  - Riêng `process_high_priority_order_task_async` kết hợp `await anyio.to_thread.run_sync(...)` cho các bước DB ngắn và `await generate_high_priority_email_async(...)` cho mạng OpenAI → vừa không chặn response khách hàng, vừa không chặn asyncio event loop.
- **Tối ưu Vercel Serverless + Supabase Supavisor (Port 6543)**:
  - Sử dụng `poolclass=NullPool` để không giữ connection nhàn rỗi giữa các lần gọi Lambda (tránh cạn kiệt pooler cổng `6543`).
  - Artifact `.pkl` gọn nhẹ (`tfidf_vectorizer.pkl` 58 KB + `priority_model.pkl` 36 KB ≈ **94 KB tổng cộng**), giúp cold start rất nhanh.
