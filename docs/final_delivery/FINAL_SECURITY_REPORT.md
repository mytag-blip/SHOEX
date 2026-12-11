# FINAL SECURITY REPORT – SHOEX (ITA203)

- **Ngày đánh giá:** `2026-12-10`
- **Phạm vi:** Authentication, Authorization, Session, CSRF, API Key, Password Hashing, SQL Injection, XSS, Open Redirect, Input Validation, File Upload, Secret Management, Error Handling & Logging.

---

## 1. Bảng đánh giá các lớp bảo mật

| Lớp bảo mật | Cơ chế đã triển khai & xác minh | Trạng thái |
|---|---|---|
| **API Authentication** | Header `X-API-Key` so sánh chống timing attack bằng `secrets.compare_digest()` ([security.py:L88](file:///E:/CNTT/SHOEX/app/core/security.py#L88)); tuyệt đối không nhúng `APP_API_KEY` vào HTML/JS phía client | **PASS** |
| **Web Authentication & Password Hashing** | PBKDF2-HMAC-SHA256 kèm salt ngẫu nhiên 16 byte và `200,000` vòng lặp ([security.py](file:///E:/CNTT/SHOEX/app/core/security.py)) | **PASS** |
| **Authorization (RBAC)** | Phân tách `require_customer_session` (`303` về `/login` khi chưa đăng nhập) và `require_admin_session` (`403 Forbidden` khi role `customer` cố truy cập `/admin/*`) | **PASS** |
| **Session Cookie Security** | `SessionMiddleware` ký cookie `shoex_session` (`HttpOnly`, `SameSite=Lax`, `https_only=settings.is_production` — tự bật `Secure` trên Vercel HTTPS mà vẫn chạy mượt trên `http://127.0.0.1:8000` local) | **PASS** |
| **CSRF Protection** | Per-session random 32-byte `csrf_token` kiểm tra bằng `secrets.compare_digest` trên mọi route `POST` của Web SSR (`auth`, `store`, `admin`) | **PASS** |
| **HTTP Security Headers** | Middleware tại [main.py](file:///E:/CNTT/SHOEX/app/main.py) tự động gắn `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` | **PASS** |
| **SQL Injection Prevention** | 100% truy vấn dùng SQLAlchemy 2.0 ORM & parameterized queries (kể cả `LIMIT`, `OFFSET`, atomic `UPDATE` tồn kho và `OrderLog`) | **PASS** |
| **XSS Prevention** | Jinja2 auto-escaping mặc định trên tất cả template `.html`; không dùng `|safe` với dữ liệu người dùng nhập | **PASS** |
| **Open Redirect Prevention** | `sanitize_redirect_url()` chặn tuyệt đối URL ngoại (`https://evil.com`, `//evil.com`, `javascript:`) tại `/login` và `/cart/add` | **PASS** |
| **Input & Path Validation** | Pydantic v2 validate chuỗi không rỗng/khoảng trắng, `Decimal` đúng giới hạn `NUMERIC(12,2)`, định dạng email; `Path(..., gt=0)` trên REST API; `Query(ge=1, le=200)` cho pagination | **PASS** |
| **File Upload Validation** | Giới hạn dung lượng `5 MB`, danh sách MIME trắng (`JPEG/PNG/WEBP`), sanitize SKU, và **xác thực magic bytes thực tế** (`\xff\xd8\xff`, `\x89PNG\r\n\x1a\n`, `RIFF...WEBP`) chống giả mạo file HTML/script | **PASS** |
| **Error Handling & Zero Info Leak** | Bịt toàn bộ rò rỉ `str(exc)`/SQL/ODBC/connection string trên `/api/v1/health`, `orders.py`, `products.py`, `admin.py`, `store.py`, `auth.py`; lỗi kỹ thuật chỉ ghi vào server log qua `logger.exception()` | **PASS** |

---

## 2. Quản lý Secrets & Rủi ro còn tồn tại khi triển khai Production

| Biến môi trường | Thực trạng Local | Yêu cầu bắt buộc khi Deploy Production (Vercel) |
|---|---|---|
| `SECRET_KEY` | Dùng fallback phát triển trong `config.py` | **BẮT BUỘC** đặt chuỗi ngẫu nhiên ≥ 32 ký tự trong Vercel Environment Variables (app sẽ ghi `SECURITY WARNING` vào log nếu phát hiện dùng giá trị mặc định trên production). |
| `APP_API_KEY` | Dùng fallback phát triển trong `config.py` | **BẮT BUỘC** đặt khóa bí mật riêng ≥ 24 ký tự trên Vercel và không dùng lại giá trị trong `.env.example`. |
| `DATABASE_URL` | Trống (kết nối SQL Server local `KHOAMA`) | **BẮT BUỘC** cấu hình chuỗi Supabase Supavisor Port `6543` có `?sslmode=require`. |
| `OPENAI_API_KEY` | Trống (chạy chế độ `FALLBACK`) | Cấu hình key OpenAI hợp lệ nếu muốn sinh email thực tế bằng `gpt-4o-mini`. |
| `SUPABASE_SERVICE_ROLE_KEY` | Trống | Chỉ đặt ở backend Vercel (tuyệt đối không lộ ra client) khi bật upload ảnh lên Supabase Storage. |

### Rủi ro mức thấp còn lại (Khuyến nghị nâng cấp sau môn học)
- Chưa áp dụng Rate Limiting (VD: `slowapi` / Cloudflare WAF) cho `/login` và `/api/v1/ai/predict-priority` — ở môi trường Vercel production có thể bật Vercel Firewall / Rate Limit ở lớp edge mà không cần thêm dependency Python.
- Chưa bật `Content-Security-Policy` (CSP) chặt do các template hiện dùng inline style cục bộ; có thể bổ sung sau khi gom CSS inline vào stylesheet.
