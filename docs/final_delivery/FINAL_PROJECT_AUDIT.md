# FINAL PROJECT AUDIT – SHOEX (ITA203)

- **Dự án:** SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI
- **Môn học:** ITA203 – Phát triển ứng dụng AI với Python
- **Ngày hoàn thiện:** `2026-12-10`
- **Trạng thái tổng thể:** **READY FOR LOCAL DEMO & DEFENSE** (các tích hợp cloud bên ngoài như OpenAI API thật & Supabase PostgreSQL thật chờ biến môi trường credentials)

---

## 1. Tổng quan kiến trúc & source code

SHOEX được xây dựng theo kiến trúc phân lớp rõ ràng trên **FastAPI + SQLAlchemy 2.0 + Jinja2 SSR + Scikit-learn (`.pkl`) + OpenAI API + BackgroundTasks**:

- **Entrypoint & Cấu hình:** [app/main.py](file:///E:/CNTT/SHOEX/app/main.py), [api/index.py](file:///E:/CNTT/SHOEX/api/index.py), [vercel.json](file:///E:/CNTT/SHOEX/vercel.json), [app/core/config.py](file:///E:/CNTT/SHOEX/app/core/config.py), [app/core/database.py](file:///E:/CNTT/SHOEX/app/core/database.py), [app/core/security.py](file:///E:/CNTT/SHOEX/app/core/security.py).
- **Database Models (10 bảng):** `users`, `categories`, `products`, `product_images`, `product_variants`, `carts`, `cart_items`, `orders` (đủ 5 trường bắt buộc ASM: `order_id`, `customer_name`, `product_description`, `priority`, `status`), `order_details`, `order_logs`.
- **Services:** `order_service.py`, `product_service.py`, `cart_service.py`, `auth_service.py`, `dashboard_service.py`, `storage_service.py`.
- **Routers:** REST API (`/api/v1/...`: `orders.py`, `products.py`) tách biệt hoàn toàn với Web SSR (`store.py`, `admin.py`, `auth.py`).
- **AI / ML & BackgroundTasks:** `app/ai/preprocessor.py`, `app/ai/ml_classifier.py` (`.pkl` Singleton), `app/ai/openai_mailer.py` (sync + async `httpx`, timeout 6s, retry 2 lần, fallback), `app/tasks/order_background.py` (session độc lập `SessionLocal()`, 4 trạng thái `PENDING → PROCESSING → COMPLETED | FAILED`).

---

## 2. Những lỗi đã phát hiện & đã sửa trong toàn chu trình hoàn thiện

| Nhóm | Lỗi phát hiện thực tế | Mức độ | Trạng thái |
|---|---|---|---|
| **Module 1 – Group A** | `reclassify_priority=True` không chạy lại ML khi thiếu mô tả mới; thiếu validate khoảng trắng, `total_amount` âm/tràn `NUMERIC(12,2)`, `customer_email`; nút Retry Admin thiếu `db.rollback()`; không tái sử dụng `OrderLog` `FAILED` | **HIGH** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B1** | `api_create_order`, `api_update_order`, `api_delete_order`, `api_retry_order_log`, `checkout_submit` chưa xử lý đầy đủ `IntegrityError`, `DataError`, `SQLAlchemyError` + `db.rollback()` | **HIGH** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B2** | `GET /api/v1/orders` và `admin_dashboard` tải toàn bộ bảng `orders`/`order_logs` vào RAM rồi mới cắt lát `[:6]`/`[:5]` trên Python | **MEDIUM** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B3** | Các API endpoint `order_id`, `log_id`, `product_id`, `category_id` chấp nhận ID `<= 0` rồi mới truy vấn DB; Web SSR chưa chặn ID `<= 0` sớm | **LOW** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B4** | `/api/v1/health`, `/api/v1/products`, `/api/v1/categories` và các route sản phẩm/danh mục trên Admin UI làm lộ `str(exc)` (có thể lộ lỗi SQL/ODBC/connection string); các route `cart`/`profile`/`register` thiếu `db.rollback()` khi lỗi DB | **HIGH** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B5** | Relationship `Order.logs` sắp xếp theo `desc(OrderLog.created_at)` gây thứ tự không tất định khi nhiều bản ghi trùng mốc thời gian | **LOW** | **ĐÃ SỬA & PASS** |
| **Module 1 – Group B6** | Race condition khi nhiều request đồng thời phân loại đơn thành `High` (tạo trùng `OrderLog`), nhiều worker `BackgroundTasks` cùng xử lý một `OrderLog`, và `retry_order_log` cho phép reset bản ghi đang `PROCESSING` | **HIGH** | **ĐÃ SỬA & PASS** (kiểm chứng đa luồng `ThreadPoolExecutor` + `Barrier`) |
| **Bảo mật (PHẦN 8)** | Thiếu HTTP Security Headers; `SessionMiddleware.https_only` cố định `False` ngay cả trên Vercel HTTPS; upload ảnh chỉ kiểm tra header MIME mà chưa kiểm tra magic bytes; chưa có cảnh báo runtime khi chạy production với secret mặc định | **MEDIUM** | **ĐÃ SỬA & PASS** |
| **UI/UX (PHẦN 7)** | Nút submit trên form POST chưa có phản hồi trạng thái loading để chống double-click khi đặt hàng / chạy AI | **LOW** | **ĐÃ SỬA & PASS** |

---

## 3. Đối chiếu Machine Learning (PHẦN 4)

- **Dataset:** `ml_training/dataset/shoe_orders_training.csv` — **900 mẫu cân bằng tuyệt đối** (300 `High`, 300 `Medium`, 300 `Low`), không mất cân bằng lớp.
- **Chống Data Leakage:** Chia tập theo **Leakage-Free Stratified Group Split** (80% train = 720 mẫu / 20% unseen test templates = 180 mẫu) + **5-Fold StratifiedGroupKFold Pipeline CV** (fit vectorizer trong từng fold).
- **Kết quả thực nghiệm thực tế (`ml_training/evaluation_report.json`):**
  - `LogisticRegression` (được chọn lưu `.pkl`): Test Accuracy = **100%**, Test Macro F1 = **1.0000**, 5-Fold Group CV Macro F1 = **0.9581 ± 0.0340**.
  - `RandomForestClassifier`: Test Accuracy = **100%**, 5-Fold Group CV Macro F1 = **0.8908 ± 0.0798**.
  - `DecisionTreeClassifier`: Test Accuracy = **100%**, 5-Fold Group CV Macro F1 = **0.6644 ± 0.2420**.
  - So sánh `CountVectorizer`: cả 3 mô hình đạt Test Macro F1 = 1.0 trên tập kiểm thử tách nhóm.
- **Lưu ý trung thực về dữ liệu:** Tập 900 mẫu là dữ liệu tổng hợp theo mẫu câu domain thương mại điện tử giày (`synthetic/templated`). Vì vậy Test Macro F1 = 1.0 trên mẫu câu tách nhóm là cao hơn dữ liệu thực tế ngoài đời; chỉ số đáng tin cậy nhất để trình bày trước hội đồng là **5-Fold StratifiedGroupKFold CV Macro F1 = 0.9581 ± 0.0340**.

---

## 4. Những vấn đề / giới hạn còn tồn tại (Ngoài khả năng tự giải quyết cục bộ)

1. **Tích hợp thật `OPENAI_API_KEY`:** Chưa cấu hình key trả phí trong môi trường local hiện tại → luồng gọi thật OpenAI đang ở trạng thái **BLOCKED** (luồng async retry, timeout, empty JSON và fallback email đã được kiểm thử đầy đủ bằng mock và hoạt động ổn định).
2. **Tích hợp thật Supabase PostgreSQL (`DATABASE_URL`) & Vercel Production:** Chưa cấu hình `DATABASE_URL` Supabase và chưa thực hiện deploy production (theo quy tắc không tự ý deploy production). Đã kiểm chứng SQLAlchemy URL normalization, `NullPool` cho Supavisor 6543, biên dịch SQL dialect `postgresql`, và cấu trúc `vercel.json` + `api/index.py`.
3. **Kiểm tra trực quan tự động trên Chrome DevTools:** Trình duyệt Chrome trên máy chưa bật cờ remote debugging (`DevToolsActivePort ENOENT`), nên chưa tự động chụp ảnh màn hình từ Chrome. Đã khởi chạy live server tại `http://127.0.0.1:8000` và kiểm tra thực tế toàn bộ 25 endpoint HTML/API/Static trả `200`/`303`/`422` trên SQL Server thật (`KHOAMA / SHOEX_DB`).
4. **Hạng mục nhỏ tùy chọn:** Bộ lọc `priority` / `status` trên `GET /api/v1/orders` hiện giữ hành vi tương thích cũ (bỏ qua giá trị lạ thay vì trả `422`) để không phá vỡ bất kỳ client/UI lọc nào; phân trang UI trên `/admin/orders` chưa tách trang giao diện vì giữ tìm kiếm tức thì `#admin-table-search`.
