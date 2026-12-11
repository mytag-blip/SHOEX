# FINAL DEPLOYMENT GUIDE – SHOEX (LOCAL, SUPABASE & VERCEL)

---

## 1. Yêu cầu hệ thống (Local Development)

- **Python:** 3.11 – 3.14 (đã xác minh chạy ổn định trên Python `3.14.2`).
- **Database phát triển cục bộ:** Microsoft SQL Server (mặc định `SERVER=KHOAMA`, `DATABASE=SHOEX_DB`, `ODBC Driver 18 for SQL Server`).
- **Trình duyệt web:** Chrome / Edge / Firefox hiện đại.

---

## 2. Cài đặt & Chạy Local

### Bước 1: Cài đặt thư viện
```powershell
cd E:\CNTT\SHOEX
pip install -r requirements.txt
```

### Bước 2: Khởi tạo cấu hình `.env` (Tùy chọn cho Local)
Sao chép từ `.env.example` thành `.env` (không commit `.env` lên Git):
```powershell
Copy-Item .env.example .env
```
- Để kết nối SQL Server local: để trống `DATABASE_URL` và giữ `SQL_SERVER_HOST=KHOAMA`, `SQL_SERVER_DB=SHOEX_DB`.
- Để kích hoạt OpenAI API thật: điền `OPENAI_API_KEY=sk-...` và `OPENAI_MODEL=gpt-4o-mini`.

### Bước 3: (Tùy chọn) Huấn luyện lại mô hình ML (`.pkl`)
Các artifact đã được huấn luyện sẵn trong `app/ai/artifacts/tfidf_vectorizer.pkl` và `app/ai/artifacts/priority_model.pkl`. Nếu muốn huấn luyện lại:
```powershell
python ml_training/train_priority_model.py
```

### Bước 4: Khởi chạy FastAPI Server
```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- **Website Storefront:** `http://127.0.0.1:8000`
- **Admin Portal:** `http://127.0.0.1:8000/admin`
- **Swagger UI (API Docs):** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`

---

## 3. Cấu hình Supabase PostgreSQL (Cloud Database)

1. Tạo project mới trên [Supabase](https://supabase.com/).
2. Vào **SQL Editor** và chạy script tạo bảng PostgreSQL đã chuẩn hóa tại [database/postgres/schema_postgres.sql](file:///E:/CNTT/SHOEX/database/postgres/schema_postgres.sql) (nếu có file seed PostgreSQL thì nạp thêm dữ liệu mẫu).
3. Lấy chuỗi kết nối **Transaction Pooler (Supavisor Port 6543)**:
   ```text
   postgresql+psycopg2://postgres.<project_ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   *(Ứng dụng tự động chuẩn hóa tiền tố `postgres://` hoặc `postgresql://` sang `postgresql+psycopg2://` và bật `NullPool` tối ưu cho Serverless Supavisor tại [app/core/database.py](file:///E:/CNTT/SHOEX/app/core/database.py)).*
4. *(Tùy chọn lưu ảnh sản phẩm)* Tạo bucket Public tên `shoex-product-images` trong **Supabase Storage**, lấy `SUPABASE_URL` và `SUPABASE_SERVICE_ROLE_KEY`.

---

## 4. Triển khai lên Vercel Serverless

Dự án đã sẵn sàng cho Vercel với:
- [vercel.json](file:///E:/CNTT/SHOEX/vercel.json): trỏ mọi route `/(.*)` vào `api/index.py` với `@vercel/python`.
- [api/index.py](file:///E:/CNTT/SHOEX/api/index.py): export `app` từ `app.main`.
- [requirements.txt](file:///E:/CNTT/SHOEX/requirements.txt): gắn marker `sys_platform == "win32"` cho `pyodbc` để build Linux trên Vercel không lỗi cài driver ODBC, dùng `psycopg2-binary` cho Supabase PostgreSQL.

### Danh sách Environment Variables bắt buộc trên Vercel Dashboard

| Biến môi trường | Bắt buộc | Mô tả |
|---|---|---|
| `APP_ENV` | Khuyến nghị | Đặt `production` (tự bật `https_only=True` cho session cookie `Secure`). |
| `DATABASE_URL` | **Bắt buộc** | Chuỗi kết nối Supabase Supavisor Port `6543` (`?sslmode=require`). |
| `SECRET_KEY` | **Bắt buộc** | Chuỗi ngẫu nhiên ≥ 32 ký tự để ký Session Cookie & CSRF. |
| `APP_API_KEY` | **Bắt buộc** | Khóa bí mật ≥ 24 ký tự bảo vệ REST API `/api/v1/...`. |
| `OPENAI_API_KEY` | Tùy chọn | Khóa API OpenAI (`sk-...`). Nếu để trống, hệ thống chạy cơ chế `FALLBACK` email ổn định. |
| `OPENAI_MODEL` | Tùy chọn | Mặc định `gpt-4o-mini`. |
| `SUPABASE_URL` | Tùy chọn | URL project Supabase (dùng cho upload ảnh Storage). |
| `SUPABASE_SERVICE_ROLE_KEY` | Tùy chọn | Service Role Key cho Storage upload ở backend. |
| `SUPABASE_STORAGE_BUCKET` | Tùy chọn | Mặc định `shoex-product-images`. |

### Lưu ý quan trọng về `BackgroundTasks` trên Vercel Serverless
- Trên Vercel Python Serverless, vòng đời hàm có thể kết thúc nhanh sau khi trả HTTP response; do đó SHOEX đã:
  1. Lưu bản ghi `OrderLog` trạng thái `PENDING` ngay trong transaction tạo/cập nhật đơn hàng trước khi trả response.
  2. Giới hạn timeout gọi OpenAI ở mức `6.0s` (async non-blocking `httpx.AsyncClient`).
  3. Cung cấp nút **Retry** trên `/admin/order-logs` và endpoint `POST /api/v1/order-logs/{log_id}/retry` (có chống chạy trùng B6) để kích hoạt lại bất kỳ bản ghi `PENDING`/`FAILED` nào nếu Serverless function bị cắt sớm.
