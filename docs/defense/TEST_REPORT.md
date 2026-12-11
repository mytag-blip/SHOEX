# SHOEX — TEST REPORT (Báo cáo Kiểm thử Tự động Sau Kiểm toán)

- **Ngày chạy kiểm thử**: 07/12/2026
- **Môi trường thực thi**: Windows · Python `3.14.2` · FastAPI `0.136.3` · SQLAlchemy `2.0.50` · Scikit-learn `1.8.0` · Microsoft SQL Server `2025 (RTM) - 17.0.1000.7` (`KHOAMA / SHOEX_DB`)

---

## 1. Tổng hợp Kết quả Kiểm thử Thực tế

| Hạng mục Kiểm thử | Lệnh Thực thi | Số Test | Kết quả | Thời gian |
|---|---|:---:|:---:|:---:|
| **1. Python Syntax & Bytecode Check** | `python -m compileall -q app api ml_training tests` | Toàn bộ source | **PASS** (Exit 0) | <1s |
| **2. Huấn luyện & Đánh giá ML (`.pkl`)** | `python ml_training/train_priority_model.py` | 3 models × 2 vectorizers + 5-Fold Group CV | **PASS** (Exit 0) | ~12s |
| **3. ML Unseen Generalization Probe** | `probe_ml.py` (13 kịch bản VN/EN & product-agnostic) | 13 kịch bản | **13/13 PASS** | ~2s |
| **4. Unit Tests Core, Security, OpenAI Mock & Vercel Config** | `tests/test_unit_core.py` | 8 tests | **8/8 PASS** | ~0.4s |
| **5. Unit Tests ML Classifier & Artifacts** | `tests/test_ml_classifier.py` | 4 tests | **4/4 PASS** | ~0.5s |
| **6. Integration Tests API, DB, Async BackgroundTasks, SSR & RBAC** | `tests/test_integration.py` | 6 suites | **6/6 PASS** | ~5.5s |
| **7. Zero-Residue Database Verification** | `probe_db.py` (trước & sau khi chạy test) | 10 bảng `SHOEX_DB` | **PASS (100% nguyên vẹn)** | ~1.2s |
| **TỔNG HỢP SUITE TỰ ĐỘNG (`unittest discover`)** | `python -m unittest discover -s tests -p "test_*.py" -v` | **18 automated tests** | **18/18 PASS (100%)** | **6.419s** |

---

## 2. Chi tiết 18 Bài Test Tự động Đã Chạy

### 2.1. `tests/test_unit_core.py` (8/8 PASS — Offline Unit Tests)
1. `test_password_hashing_and_iteration_verification`: Xác minh PBKDF2-HMAC-SHA256 đọc đúng số vòng lặp (`100000`) từ chuỗi hash và từ chối mật khẩu sai/rỗng.
2. `test_sanitize_redirect_url_blocks_open_redirects`: Xác minh chặn `//evil.com`, `https://evil.com`, `/\evil.com` và cho phép đường dẫn nội bộ hợp lệ (`/admin/orders`, `/products?q=Nike`).
3. `test_text_preprocessor_and_description_builder`: Xác minh chuẩn hóa tiếng Việt Unicode NFC (`clean_order_text`) và sinh `product_description` có/không có ghi chú khách hàng.
4. `test_database_url_normalization_for_supabase_supavisor`: Xác minh chuẩn hóa `postgres://` và `postgresql://` sang `postgresql+psycopg2://` cho Supavisor cổng `6543`.
5. `test_openai_mailer_missing_key_returns_fallback`: Xác minh trả về structured fallback email (`email_source="FALLBACK"`) kèm `error_message` khi thiếu `OPENAI_API_KEY`.
6. `test_openai_mailer_async_mocked_success`: Mock phản hồi HTTP 200 JSON hợp lệ từ OpenAI API → xác minh `generate_high_priority_email_async` trả về `email_source="OPENAI"`, `error_message=None`.
7. `test_openai_mailer_async_timeout_triggers_retry_and_fallback`: Mock `httpx.TimeoutException` → xác minh retry đúng 2 lần và chuyển sang `FALLBACK` kèm thông báo lỗi chẩn đoán.
8. `test_vercel_deployment_configuration`: Xác minh cấu trúc `vercel.json`, export `api.index:app`, và điều kiện `pyodbc>=5.1.0; sys_platform == "win32"` + `psycopg2-binary` trong `requirements.txt`.

### 2.2. `tests/test_ml_classifier.py` (4/4 PASS — ML Artifacts & Generalization)
1. `test_pkl_artifacts_exist_and_load`: Xác minh tồn tại `tfidf_vectorizer.pkl` (58,007 bytes) & `priority_model.pkl` (36,127 bytes) và nạp thành công `TfidfVectorizer + LogisticRegression`.
2. `test_evaluation_report_has_valid_metrics`: Xác minh `evaluation_report.json` đủ 900 mẫu (`720 Train / 180 Test`), so sánh đủ 3 mô hình ASM + `count_vectorizer_comparison`, có đầy đủ `precision`, `recall`, `f1_score`, `confusion_matrix` 3×3.
3. `test_predict_high_medium_low_priorities`: Xác minh dự đoán đúng cả 3 lớp `High`, `Medium`, `Low`.
4. `test_product_agnostic_and_bilingual_generalization`: Xác minh **không còn bias theo tên giày** (`Air Jordan 1` giao tiêu chuẩn → `Low`, `Bitis Hunter` giao gấp VIP → `High`) và dự đoán chính xác các câu tiếng Anh chưa từng thấy (`Urgent express...` → `High`, `Deliver during office hours...` → `Medium`, `Standard cheap delivery no rush` → `Low`) cũng như chuỗi rỗng (`Low`).

### 2.3. `tests/test_integration.py` (6/6 PASS — Live SQL Server `SHOEX_DB`)
1. `test_01_health_and_public_catalog_apis`: `GET /api/v1/health` (200, `database_status="connected"`, `ml_model="LogisticRegression"`), `GET /api/v1/categories` (≥5), `GET /api/v1/products` (≥10).
2. `test_02_api_key_security_and_ml_predict_endpoint`: Chặn thiếu/sai `X-API-Key` bằng `401`, xác minh `GET /api/v1/orders` (200) và `POST /api/v1/ai/predict-priority` (async endpoint, 200, `priority="High"`).
3. `test_03_high_priority_order_triggers_async_background_task_and_retry`: `POST /api/v1/orders` (201) → ML phân loại `High` → Async `BackgroundTasks` chạy trên `SessionLocal()` độc lập tạo `OrderLogs` `COMPLETED` → `POST /api/v1/order-logs/{id}/retry` tăng `attempt_count >= 2` → `PUT /api/v1/orders/{id}` cập nhật `Confirmed` → `DELETE /api/v1/orders/{id}` dọn sạch bản ghi test.
4. `test_04_web_ssr_pages_csrf_admin_and_zero_secret_exposure`: Xác minh `/`, `/products?min_price=1000000&max_price=6000000` (giữ bộ lọc trong link phân trang), `/products/1`, chặn `POST /login` thiếu CSRF bằng `403`, đăng nhập Admin thành công, kiểm tra 5 trang `/admin/*` trả 200 và **0 lộ `APP_API_KEY`**.
5. `test_05_customer_rbac_open_redirect_and_profile_page`: Xác minh chặn Open Redirect `next_url=//evil.com` → chuyển về `/`; xác minh khách hàng truy cập `/admin` nhận trang lỗi HTML `403 Forbidden`; xác minh `/my-orders` và `/cart` hoạt động 200.
6. `test_06_api_error_handling_duplicate_and_not_found`: Xác minh `GET /api/v1/orders/999999` trả `404`; tạo trùng SKU `SHX-RUN-001` trả `400/409` (không bị 500).

---

## 3. Bằng chứng Bảo toàn Dữ liệu (`SHOEX_DB`)

| Bảng | Trước Test | Sau Test | Trạng thái |
|---|:---:|:---:|:---:|
| `users` | 6 | 6 | Nguyên vẹn |
| `categories` | 5 | 5 | Nguyên vẹn |
| `products` | 11 | 11 | Nguyên vẹn |
| `product_images` | 10 | 10 | Nguyên vẹn |
| `product_variants` | 21 | 21 | Nguyên vẹn |
| `carts` | 5 | 5 | Nguyên vẹn |
| `cart_items` | 7 | 7 | Nguyên vẹn |
| `orders` | 4 | 4 | Nguyên vẹn |
| `order_details` | 4 | 4 | Nguyên vẹn |
| `order_logs` | 2 | 2 | Nguyên vẹn |

---

## 4. Các Kịch bản Chưa Thể Chạy Tự động tại Local (Cần chạy sau khi cấu hình Cloud)
- Gọi **OpenAI API live** với `OPENAI_API_KEY` thật (xác nhận `email_source == "OPENAI"` trong `order_logs`).
- Kiểm thử kết nối trực tiếp **Supabase PostgreSQL (Supavisor Port 6543)** bằng `DATABASE_URL` thật.
- Kiểm thử end-to-end trên URL **Vercel Production (`.vercel.app`)**.
