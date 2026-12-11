# SHOEX — PROJECT AUDIT REPORT (Báo cáo Kiểm toán Toàn diện Dự án)

- **Ngày kiểm toán**: 07/12/2026
- **Phạm vi**: Toàn bộ source code tại `E:\CNTT\SHOEX`, Cơ sở dữ liệu thực tế `SHOEX_DB` (Microsoft SQL Server 2025), Pipeline ML/AI, Giao diện Web SSR & Cấu hình triển khai Vercel/Supabase.
- **Tài liệu đối chiếu chuẩn**: `docs/assignment/ITA203-Assignment.pdf` (Module: Phát triển ứng dụng AI với Python).

---

## 1. Tổng quan Tình trạng Dự án

SHOEX là ứng dụng Thương mại điện tử chuyên bán giày chính hãng được xây dựng theo kiến trúc **Unified FastAPI** (phục vụ đồng thời RESTful API `/api/v1/...` và giao diện Web Server-Side Rendering bằng Jinja2 Templates). Dự án tích hợp đầy đủ 3 trụ cột AI/Kỹ thuật cốt lõi của đề ASM ITA203:

1. **Quản lý đơn hàng (CRUD + SQLAlchemy 2.0 ORM)**: 10 bảng chuẩn hóa; bảng `orders` giữ nguyên 5 cột bắt buộc (`order_id`, `customer_name`, `product_description`, `priority`, `status`).
2. **Machine Learning phân loại độ ưu tiên (`.pkl`)**: Tiền xử lý văn bản, vector hóa bằng `TfidfVectorizer` (đối chiếu với `CountVectorizer`), đánh giá 3 thuật toán bắt buộc (`RandomForestClassifier`, `LogisticRegression`, `DecisionTreeClassifier`), đóng gói và nạp runtime từ `.pkl`.
3. **Tự động soạn email VIP với OpenAI API & Async `BackgroundTasks` → `OrderLogs`**: Kích hoạt khi `priority == "High"`, chạy trên session DB độc lập (`SessionLocal()`), có cơ chế retry, timeout `6.0s` và structured fallback email.

---

## 2. Kết quả Kiểm toán Chi tiết theo Từng Tầng (Phase 1 – Phase 6)

### 2.1. Cấu trúc Thư mục & Kiến trúc
- **Đánh giá**: Tổ chức phân tầng rõ ràng (`app/core`, `app/models`, `app/schemas`, `app/services`, `app/routers/api`, `app/routers/web`, `app/ai`, `app/tasks`, `app/templates`, `app/static`, `database/`, `ml_training/`, `tests/`, `api/index.py`).
- **Điểm mạnh**: Tách bạch Router ↔ Service ↔ ORM Model ↔ Pydantic Schema; không trộn lẫn logic SQL vào router hoặc template.
- **Lưu ý git working tree**: Trong workspace hiện có các thay đổi chưa commit từ đợt tái cấu trúc thư mục (`app/routers/api/*`, `app/routers/web/*`, `database/*`, `docs/*`). Đã tạo backup checkpoint an toàn trước khi sửa lỗi.

### 2.2. Cơ sở dữ liệu (`SHOEX_DB` & PostgreSQL DDL)
- **Kiểm tra thực tế trên `KHOAMA / SHOEX_DB` (Microsoft SQL Server 2025 RTM 17.0.1000.7)**:
  - Đủ **10 bảng**: `users` (6), `categories` (5), `products` (11), `product_images` (10), `product_variants` (21), `carts` (5), `cart_items` (7), `orders` (4), `order_details` (4), `order_logs` (2).
  - Ràng buộc toàn vẹn: **10 PKs**, **10 FKs**, **38 CHECK constraints**, **9 UNIQUE constraints**, **13 Non-PK/UQ Indexes**, **8 Active Triggers** (`updated_at`).
  - Bảo vệ SQL Injection: 100% truy vấn sử dụng SQLAlchemy 2.0 parameterized statements (`select()`, `update()`, `db.get()`), không có chuỗi nối SQL thô.
- **Vấn đề phát hiện & đã sửa**:
  - `checkout_cart_to_order` trước đó trừ tồn kho bằng read-then-write trong Python (nguy cơ race condition / overselling) → Đã nâng cấp lên **atomic conditional `UPDATE`** (`WHERE variant_id = :id AND is_active = 1 AND stock >= :qty` kiểm tra `rowcount == 1`).
  - Xóa sản phẩm đang có trong `cart_items` gây lỗi FK 500 → Đã chặn sớm ở tầng Service và bắt `IntegrityError` trả HTTP `409 Conflict`.

### 2.3. Backend, API, Auth & Bảo mật
- **Authentication & Authorization**:
  - REST API (`/api/v1/...`): Bảo vệ các endpoint quản trị/ghi/chấm bài bằng Header `X-API-Key` (`secrets.compare_digest`).
  - Web SSR (`/admin/*`, `/cart`, `/checkout`, `/my-orders`): Bảo vệ bằng HttpOnly Signed Session Cookie (`SessionMiddleware`) + RBAC (`require_admin_session`, `require_customer_session`) + CSRF Token (`verify_csrf_token`).
  - Zero Secret Exposure: Không có `APP_API_KEY` hay `OPENAI_API_KEY` trong HTML/JS (đã xác minh bằng automated test).
- **Vấn đề phát hiện & đã sửa**:
  - Lỗ hổng **Open Redirect** tại `/login` (`next_url=//evil.com`) và `/cart/add` (raw `Referer`) → Đã chặn bằng `sanitize_redirect_url()`.
  - `verify_password()` bỏ qua số vòng lặp `iterations` trong chuỗi hash lưu trữ → Đã sửa đọc động `iterations`.
  - Thiếu xử lý `IntegrityError` tại các API `PUT/DELETE/POST` products/categories/variants → Đã chuẩn hóa rollback + HTTP `400/409`.
  - Các endpoint và tác vụ nền trước đó chạy đồng bộ gần như hoàn toàn → Đã nâng cấp `POST /api/v1/ai/predict-priority` lên `async def` (dùng `anyio.to_thread.run_sync`) và `BackgroundTasks` lên `process_high_priority_order_task_async` (`httpx.AsyncClient` non-blocking cho OpenAI API).
  - Trang lỗi HTTP (403/404) trên trình duyệt trước đó trả JSON thô → Đã bổ sung `app/templates/error.html` thân thiện cho trình duyệt trong khi giữ JSON cho `/api/*`.

### 2.4. Machine Learning & AI Pipeline
- **Vấn đề nghiêm trọng phát hiện khi kiểm toán**:
  - Tập huấn luyện cũ (`540` mẫu) lặp lại chỉ 10 mẫu câu cố định mỗi lớp và gán cứng từng mẫu giày vào 1 lớp duy nhất → Gây **template leakage** (tất cả 3 model đạt 100% ảo) và **product-name bias** (câu tiếng Anh `"Standard cheap delivery no rush"` bị dự đoán sai thành **`High`**).
- **Giải pháp đã triển khai**:
  - Xây dựng lại bộ dữ liệu `900` mẫu cân bằng (`300 High / 300 Medium / 300 Low`) với **pool sản phẩm dùng chung cho cả 3 lớp** và tách nhóm mẫu câu độc lập hoàn toàn (`Stratified Group Split 80/20` + `5-Fold StratifiedGroupKFold Pipeline CV`).
  - Kết quả thực nghiệm trung thực: `LogisticRegression` dẫn đầu Group CV (**Macro F1 = 0.9581 ± 0.0340**), vượt `RandomForestClassifier` (**0.8908 ± 0.0798**) và `DecisionTreeClassifier` (**0.6644 ± 0.2420**); dung lượng `priority_model.pkl` giảm từ **703 KB → 35 KB** (tối ưu cold start trên Vercel Serverless).
  - 13/13 test tổng quát hóa (câu mới tiếng Việt & tiếng Anh, giày đắt giao thường → `Low`, giày rẻ giao gấp → `High`) đạt **100% chính xác**.

### 2.5. Frontend & UI/UX
- **Kiểm tra toàn bộ 12 màn hình** (Homepage, Product Listing, Product Detail, Cart, Checkout, Login/Register, User Profile, Order History, Admin Dashboard, Product Management, Order Management, AI Logs).
- **Lỗi UI/UX đã sửa**:
  - Phân trang `/products` đánh mất bộ lọc `min_price` & `max_price`.
  - Grid giỏ hàng (`cart.html`) và Dashboard Admin (`dashboard.html`) không responsive trên mobile.
  - Trang thanh toán (`checkout.html`) điền cứng số điện thoại & địa chỉ giả khi user chưa thiết lập.
  - Menu mobile thiếu nút Đăng xuất khi đã đăng nhập.
  - Thiếu empty state và hỗ trợ quick search trên trang `OrderLogs`.
  - Lỗi tiềm ẩn vỡ chuỗi JS `confirm('... {{ p.name }}')` nếu tên có dấu nháy đơn `'`.
  - Bổ sung form chỉnh sửa **Hồ sơ người dùng** (`/my-orders/profile`), form **Sửa sản phẩm** (`/admin/products/{id}/update`) và nút **🤖 ML Re-classify** trên trang Quản lý Đơn hàng.

### 2.6. Triển khai (Vercel & Supabase)
- **Lỗi chặn deploy nghiêm trọng đã phát hiện & sửa**:
  - `requirements.txt` chứa `pyodbc>=5.1.0` không điều kiện (gây lỗi compile C++ `sql.h` trên Vercel Linux container) → Đã giới hạn `pyodbc>=5.1.0; sys_platform == "win32"`.
  - `STATIC_DIR.mkdir(...)` trong `app/main.py` có thể lỗi trên filesystem read-only của Vercel → Đã bảo vệ bằng kiểm tra tồn tại + `try/except OSError`.
  - Bổ sung `connect_timeout=10` cho PostgreSQL `NullPool` engine (`app/core/database.py`).

---

## 3. Những Rủi ro & Hạng mục Chưa Được Kiểm chứng Trực tiếp (Honest Gaps)

> [!WARNING]
> Tại thời điểm kiểm toán cục bộ (`07/12/2026`), có **3 hạng mục ASM quan trọng chưa có bằng chứng chạy trực tiếp trên môi trường thật** vì thiếu khóa/biến môi trường trong workspace:
> 1. **OpenAI API Live Call (`OPENAI_API_KEY`)**: Code đã cài đặt đầy đủ và đã pass unit test mock HTTP 200 & timeout fallback, nhưng biến `OPENAI_API_KEY` chưa được nạp ở local nên chưa kiểm chứng phản hồi thật từ `api.openai.com`.
> 2. **Supabase PostgreSQL Live Connection (Port 6543)**: File `SHOEX_DATABASE_SCHEMA.sql` và `NullPool` đã sẵn sàng, nhưng `DATABASE_URL` chưa được cấu hình ở local (mọi integration test hiện chạy trên SQL Server `SHOEX_DB`).
> 3. **Vercel Production Deployment (`.vercel.app`)**: Đã sửa lỗi build `pyodbc` và xác minh cấu hình `vercel.json` / `api/index.py`, nhưng chưa triển khai và kiểm thử trực tiếp trên đường dẫn `.vercel.app` thật.

---

## 4. Đánh giá Mức độ Sẵn sàng Bảo vệ

- **Mức độ hoàn thiện Source Code, ML, Database Local, UI/UX & Kiểm thử**: **95% — Rất tốt (18/18 test tự động PASS)**.
- **Trạng thái Sẵn sàng Bảo vệ Tổng thể**: **CHƯA ĐẠT 100% READY FOR DEFENSE** cho đến khi người dùng hoàn tất 3 bước triển khai thực tế cuối cùng:
  1. Chạy `database/postgres/SHOEX_DATABASE_SCHEMA.sql` trên Supabase và cấu hình `DATABASE_URL` (Supavisor cổng `6543`).
  2. Cấu hình `OPENAI_API_KEY` thật (và đổi `APP_API_KEY`, `SECRET_KEY` production) trên Vercel Dashboard.
  3. Deploy lên Vercel, kiểm tra `/api/v1/health` + tạo 1 đơn `High Priority` xác minh `OrderLogs.email_source == "OPENAI"` trên đường dẫn `.vercel.app`.
