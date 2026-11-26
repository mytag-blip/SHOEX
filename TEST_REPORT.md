# TEST REPORT — Báo cáo Kiểm thử Tự động Toàn Hệ thống SHOEX

- **Thời gian kiểm thử**: 25/11/2026
- **Môi trường kiểm thử**: Python 3.14.2 · FastAPI 0.136.3 · SQLAlchemy 2.0.50 · Scikit-learn 1.8.0 · Microsoft SQL Server (`KHOAMA / SHOEX_DB`)

---

## 1. Tổng hợp Kết quả Kiểm thử

| Nhóm Kiểm thử | File / Lệnh Thực thi | Số lượng Test | Kết quả | Thời gian |
| :--- | :--- | :-: | :---: | :-: |
| **1. Kiểm thử Database & Ràng buộc SQL Server** | `sqlcmd -S KHOAMA -E -C -d SHOEX_DB -i SHOEX_DATABASE_TEST.sql` | 15 kịch bản (A–F + CRUD 8 bảng) | **PASS 100%** | ~2.1s |
| **2. Kiểm thử Unit Mô hình ML (`.pkl`)** | `tests/test_ml_classifier.py` | 3 unit tests | **PASS (3/3)** | ~0.8s |
| **3. Kiểm thử Tích hợp API, Bảo mật, `BackgroundTasks` & Web SSR** | `tests/test_integration.py` | 4 integration suites | **PASS (4/4)** | ~5.4s |
| **TỔNG CỘNG** | — | **22 hạng mục kiểm thử** | **100% PASS** | **~8.3s** |

---

## 2. Chi tiết Kết quả Đánh giá Thực nghiệm Mô hình ML (`ml_training/evaluation_report.json`)

- **Tập dữ liệu**: `ml_training/dataset/shoe_orders_training.csv` (**540 mẫu**: `180 High`, `180 Medium`, `180 Low`).
- **Chia tập dữ liệu**: Stratified Train/Test Split 80/20 (**432 mẫu Train**, **108 mẫu Test độc lập**, `random_state=42`).
- **Bộ Vector hóa**: `TfidfVectorizer(ngram_range=(1, 2), max_features=3000, sublinear_tf=True)`.
- **Kết quả đánh giá trên tập Test (108 mẫu)** cho cả 3 thuật toán trong ASM:
  - **`RandomForestClassifier`** (Đã chọn xuất ra `app/ai/artifacts/priority_model.pkl`):
    - Test Accuracy: **1.0000** (`100%` trên 108 mẫu test có cấu trúc rõ ràng theo rubric)
    - Test Macro F1-Score: **1.0000**
    - 5-Fold Stratified CV Macro F1: **1.0000**
  - **`LogisticRegression`**: Test Macro F1 = **1.0000**
  - **`DecisionTreeClassifier`**: Test Macro F1 = **1.0000**
- **Kiểm thử câu mô tả mới ngoài tập mẫu (Unseen Inference Tests)**:
  - Câu mẫu `High`: Dự đoán **`High`** (Confidence: `0.84`).
  - Câu mẫu `Medium`: Dự đoán **`Medium`** (Confidence: `0.90`).
  - Câu mẫu `Low`: Dự đoán **`Low`** (Confidence: `0.865`).

---

## 3. Chi tiết Kiểm thử Tích hợp (`tests/test_integration.py`)

1. **`test_01_health_and_public_catalog_apis` (PASS)**:
   - `GET /api/v1/health` trả về `HTTP 200`, xác nhận kết nối Database `connected` và nạp thành công `RandomForestClassifier` + `TfidfVectorizer`.
   - `GET /api/v1/categories` trả về đúng 5 danh mục giày; `GET /api/v1/products` trả về đúng 10 sản phẩm giày kèm ảnh và 20 biến thể Size/Màu.
2. **`test_02_api_key_security_enforcement` (PASS)**:
   - Gọi `GET /api/v1/orders` không có header `X-API-Key` hoặc sai key đều bị chặn với **`HTTP 401 Unauthorized`**.
   - Truyền đúng `X-API-Key` trả về `HTTP 200` cùng danh sách đơn hàng.
3. **`test_03_high_priority_order_triggers_background_task_and_order_logs` (PASS)**:
   - `POST /api/v1/orders` với mô tả đơn hàng khách VIP giao gấp hỏa tốc $\rightarrow$ Mô hình ML `.pkl` tự động phân loại `priority = "High"` $\rightarrow$ Khởi tạo `OrderLog(log_status="PENDING")` $\rightarrow$ `BackgroundTasks` chạy với `SessionLocal()` độc lập, chuyển trạng thái sang `PROCESSING` $\rightarrow$ `COMPLETED`, lưu đầy đủ `email_subject`, `email_content`, `attempt_count = 1`.
   - Sau khi kiểm thử, đơn hàng test được xóa sạch qua `DELETE /api/v1/orders/{id}` để giữ nguyên 100% số lượng dữ liệu mẫu trong `SHOEX_DB`.
4. **`test_04_web_ssr_pages_csrf_and_zero_secret_exposure` (PASS)**:
   - Kiểm tra các trang `/`, `/products/1`, `/login`, `/admin`, `/admin/orders`, `/admin/order-logs`, `/admin/products`, `/admin/categories`, `/admin/customers` đều phản hồi `HTTP 200`.
   - Xác minh `POST /login` thiếu `csrf_token` bị chặn ngay với **`HTTP 403 Forbidden`**.
   - Xác minh chuỗi `APP_API_KEY` hoàn toàn không xuất hiện trong mã nguồn HTML/JS của bất kỳ trang nào.
