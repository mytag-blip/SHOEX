# TECHNICAL DECISIONS — Các Quyết định Kỹ thuật Đã Thống nhất cho Dự án SHOEX

Tài liệu này ghi nhận toàn bộ quyết định kiến trúc và kỹ thuật cho hệ thống **SHOEX – Website thương mại điện tử bán giày tích hợp AI**.

---

## 1. Kiến trúc Ứng dụng Hợp nhất (Unified FastAPI Architecture)
- **Framework**: **Python + FastAPI** phục vụ đồng thời cả **RESTful API (`/api/v1/...`)** (có tài liệu OpenAPI `/docs`) và **Giao diện Web Server-Side Rendering (Jinja2 Templates)** trên cùng một tiến trình ASGI.
- **Lợi ích**: Đáp ứng 100% mục tiêu môn học `ITA203-Assignment.pdf`, không tách project Frontend riêng, triển khai gọn nhẹ lên Vercel Serverless melalui `api/index.py` và `vercel.json`.

## 2. Cơ sở dữ liệu Kép (Dual-Dialect SQLAlchemy 2.0 Engine: SQL Server Dev & Supabase PostgreSQL Cloud)
- **Môi trường phát triển & kiểm thử cục bộ (Local Dev)**: Kết nối trực tiếp tới **Microsoft SQL Server (`KHOAMA` / `SHOEX_DB`)** thông qua `SQLAlchemy 2.0 + pyodbc` (ODBC Driver 18 for SQL Server, Windows Authentication).
- **Môi trường triển khai Cloud Serverless (Vercel + Supabase)**: Khi biến môi trường `DATABASE_URL` được cung cấp dưới dạng chuỗi kết nối **Supabase PostgreSQL (Supavisor Transaction Pooler cổng `6543`)**, `app/core/database.py` tự động chuyển sang `postgresql+psycopg2://` với `poolclass=NullPool` và `pool_pre_ping=True`.
- **Thiết kế 10 bảng chuẩn hóa**:
  1. `users`
  2. `categories`
  3. `products`
  4. `product_images` (Filtered Unique Index đảm bảo tối đa 1 ảnh đại diện chính `is_primary = 1`)
  5. `product_variants` (Quản lý tồn kho `stock >= 0` theo `shoe_size` và `color`)
  6. `carts` (Quan hệ `1-1` với `users` qua `UNIQUE(user_id)`)
  7. `cart_items` (Chống trùng biến thể trong giỏ qua `UNIQUE(cart_id, variant_id)`)
  8. `orders` (**Giữ nguyên 100% 5 cột bắt buộc của ASM**: `order_id`, `customer_name`, `product_description`, `priority`, `status`, mở rộng thêm thông tin giao nhận giày)
  9. `order_details` (Lưu cứng giá tại thời điểm mua `unit_price` và cột tự động tính `line_total`)
  10. `order_logs` (Bảng `OrderLogs` lưu trạng thái `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`, `attempt_count`, `email_source`, `ai_model_used`, `email_subject`, `email_content`, `error_message`)

## 3. Phân loại Đơn hàng bằng Machine Learning (`.pkl`)
- **Vector hóa**: Sử dụng `TfidfVectorizer` (và hỗ trợ so sánh với `CountVectorizer`) của `scikit-learn` trên trường `product_description`.
- **Thuật toán phân loại**: Huấn luyện thực nghiệm cả 3 mô hình theo yêu cầu ASM (`RandomForestClassifier`, `LogisticRegression`, `DecisionTreeClassifier`) với `train_test_split` (`80/20`, `stratify=y`, `random_state=42`).
- **Đóng gói**: Lưu mô hình tốt nhất và bộ vectorizer ra file `.pkl` tại `app/ai/artifacts/tfidf_vectorizer.pkl` và `app/ai/artifacts/priority_model.pkl`, nạp Singleton 1 lần khi khởi động.

## 4. Tự động Soạn Email với OpenAI API & FastAPI BackgroundTasks
- **Điều kiện kích hoạt**: Chỉ chạy khi đơn hàng được phân loại có `priority == "High"`.
- **Máy trạng thái bền vững trong `order_logs`**:
  - Tạo bản ghi `log_status = "PENDING"` ngay trong cùng Transaction tạo đơn hàng `High Priority`.
  - `BackgroundTasks` mở **`SessionLocal()` độc lập** (không dùng chung session của HTTP request), chuyển trạng thái sang `PROCESSING`, tăng `attempt_count`, gọi OpenAI API (hỗ trợ cả SDK `openai` lẫn REST client `httpx` trực tiếp tới `https://api.openai.com/v1/chat/completions` với `timeout=6.0s` và in-task retry).
  - Nếu OpenAI thành công: Lưu `email_subject`, `email_content`, `email_source = "OPENAI"`, `log_status = "COMPLETED"`.
  - Nếu chưa cấu hình `OPENAI_API_KEY` hoặc OpenAI lỗi mạng/quota: Tự động sinh **Structured Fallback Email**, lưu `email_source = "FALLBACK"`, ghi rõ nguyên nhân vào `error_message` và chuyển `log_status = "COMPLETED"` (hoặc `"FAILED"` nếu lỗi hệ thống, hỗ trợ nút/API **Retry**).

## 5. Bảo mật Tách biệt & Chống CSRF
- **REST API (`/api/v1/...`)**: Bảo vệ các thao tác ghi và chấm bài ASM bằng Header `X-API-Key` (`Depends(verify_api_key)`).
- **Web SSR (`/admin/...`, `/cart`, `/checkout`, `/my-orders`)**: Bảo vệ bằng `HttpOnly Signed Session Cookie` kết hợp **CSRF Token** (`csrf_token`) trên mọi biểu mẫu `POST`.
- **Cô lập khóa bí mật**: Tuyệt đối không đưa `APP_API_KEY` hay `OPENAI_API_KEY` ra HTML hoặc JavaScript phía trình duyệt.
