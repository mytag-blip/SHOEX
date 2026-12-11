# FINAL TEST REPORT – SHOEX (ITA203)

- **Ngày thực thi:** `2026-12-10`
- **Môi trường Python:** Windows 11, Python `3.14.2`, FastAPI `0.136.3`, SQLAlchemy `2.0.50`, Scikit-learn
- **Nguyên tắc an toàn:** Toàn bộ kiểm thử ghi/sửa/xóa chạy cô lập 100% trên **SQLite in-memory (`StaticPool`)**; **0 thao tác ghi/xóa lên `SHOEX_DB` thật**. Kiểm thử live server tại `http://127.0.0.1:8000` thực hiện **chỉ đọc (READ-ONLY)** trên SQL Server `KHOAMA / SHOEX_DB`.

---

## 1. Tổng hợp kết quả kiểm thử

| Phân loại | Số lượng | Chi tiết |
|---|---:|---|
| **PASS (Automated Unit / Concurrency / API / E2E)** | **57** | 9 (`test_final_b3_b6_e2e`) + 11 (`test_pagination_b2`) + 8 (`test_unit_core`) + 4 (`test_ml_classifier`) + 11 (`test_group_b1_db_errors`) + 7 (`test_group_a_isolated`) + 7 (`test_group_a_completion`) |
| **PASS (Live Server Read-Only HTTP Verification)** | **25** | 25 endpoint thực tế trên `http://127.0.0.1:8000` (SQL Server `SHOEX_DB`): `/api/v1/health`, Storefront, Static CSS/JS, Swagger `/docs`, REST API, Admin Portal (6 trang), Customer `/cart` & `/my-orders` |
| **PASS (Static & Dialect Checks)** | **3** | `compileall` (`exit 0`), AST unused-imports (`{}`), SQLAlchemy multi-dialect compile (`mssql`, `postgresql`, `sqlite`) |
| **FAIL** | **0** | Không có bài test nào thất bại |
| **SKIP** | **6** | `tests/test_integration.py` (có `test_03` và `test_06` ghi/xóa trên DB thật `SHOEX_DB` — chủ động bỏ qua theo quy tắc bảo vệ dữ liệu) |
| **BLOCKED** | **3** | (1) Gọi OpenAI API thật (`OPENAI_API_KEY` chưa cấu hình), (2) Kết nối Supabase PostgreSQL thật (`DATABASE_URL` chưa cấu hình), (3) Chụp ảnh tự động bằng Chrome DevTools (`DevToolsActivePort` chưa bật trên Chrome) |

---

## 2. Danh sách lệnh đã chạy & kết quả thực tế

```powershell
# 1. Static compile check
python -m compileall -q app api ml_training tests
# -> COMPILE_EXIT=0

# 2. Final B3-B6, Multi-threaded Race Condition, ML Edge Cases, Security & 14-Step E2E
python -m unittest tests.test_final_b3_b6_e2e -v
# -> Ran 9 tests in 5.730s — OK

# 3. Group B2 Pagination + Core Unit + ML Classifier
python -m unittest tests.test_pagination_b2 tests.test_unit_core tests.test_ml_classifier -v
# -> Ran 23 tests in 4.765s — OK

# 4. Group B1 Database Error Handling Regression
python C:\Users\admin\.gemini\antigravity\brain\ed78ff25-e1e4-4d1d-af3f-4d4d6376369b\scratch\test_group_b1_db_errors.py -v
# -> Ran 11 tests in 3.997s — OK

# 5. Group A Regression Suites
python C:\Users\admin\.gemini\antigravity\brain\ed78ff25-e1e4-4d1d-af3f-4d4d6376369b\scratch\test_group_a_isolated.py -v
# -> Ran 7 tests in 4.150s — OK
python C:\Users\admin\.gemini\antigravity\brain\ed78ff25-e1e4-4d1d-af3f-4d4d6376369b\scratch\test_group_a_completion.py -v
# -> Ran 7 tests in 3.840s — OK

# 6. Live FastAPI Server (SQL Server KHOAMA / SHOEX_DB) + Read-Only HTTP Verification
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
python C:\Users\admin\.gemini\antigravity\brain\ed78ff25-e1e4-4d1d-af3f-4d4d6376369b\scratch\live_probe.py
# -> 25/25 live HTTP checks PASSED
```

---

## 3. Chi tiết kết quả kiểm thử theo nhóm chức năng

### 3.1. Bộ test mới `tests/test_final_b3_b6_e2e.py` (9/9 PASS)
1. `test_01_b3_path_parameter_validation_api_and_web` — **PASS**: `order_id/log_id/product_id/category_id <= 0` trả `422` trên REST API và redirect `303` thân thiện trên Web SSR; ID dương không tồn tại vẫn trả `404`.
2. `test_02_b4_zero_sql_odbc_leak_across_health_products_and_admin` — **PASS**: Lỗi DB trên `/api/v1/orders`, `/api/v1/products`, `/admin/products/create` trả `503`/`409`/flash sạch, 0 rò rỉ `ODBC`/`postgresql://`/tên constraint.
3. `test_03_b5_order_logs_sorted_deterministically_by_log_id_desc` — **PASS**: 3 bản ghi `OrderLog` cùng `created_at` vẫn trả đúng thứ tự `log_id DESC` cả qua ORM lẫn REST API.
4. `test_04_b6_concurrent_high_reclassification_creates_single_log` — **PASS**: 5 luồng đồng thời (`threading.Barrier(5)`) phân loại cùng đơn hàng → chỉ tạo đúng **1 `OrderLog`** và lập lịch đúng **1 `BackgroundTask`**.
5. `test_05_b6_concurrent_background_workers_atomic_claim_executes_once` — **PASS**: 5 worker đồng thời xử lý cùng `OrderLog` `PENDING` → atomic `UPDATE ... WHERE log_status IN ('PENDING','FAILED')` chỉ cho đúng **1 worker** gọi hàm soạn email (`call_count == 1`, `attempt_count == 1`), 4 worker còn lại bỏ qua an toàn.
6. `test_06_b6_retry_blocked_while_processing_and_lock_dialects` — **PASS**: Retry bản ghi đang `PROCESSING` bị chặn với HTTP `400`; xác minh SQL lock biên dịch hợp lệ cho PostgreSQL (`FOR UPDATE`) và SQL Server (`WITH (UPDLOCK, ROWLOCK)`).
7. `test_07_ml_edge_cases_and_openai_failure_handling` — **PASS**: Kiểm chứng 7 đầu vào biên ML (bình thường, ngắn, tiếng Việt có dấu, ký tự đặc biệt, chuỗi rỗng/khoảng trắng, tiếng Anh); xác minh OpenAI trả JSON rỗng tự động fallback; xác minh lỗi worker chuyển `OrderLog → FAILED`.
8. `test_08_security_headers_and_upload_magic_bytes` — **PASS**: Xác minh `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`; file HTML giả mạo `image/jpeg` bị từ chối; file PNG hợp lệ được chấp nhận.
9. `test_09_full_14_step_e2e_storefront_ai_and_admin_flow` — **PASS**: Đủ 14 bước từ Đăng nhập khách hàng → Xem SP → Thêm giỏ → Cập nhật SL → Checkout VIP → ML `High` → OrderLog → BackgroundTask `COMPLETED` → Theo dõi `/my-orders/{id}` → Đăng nhập Admin → Quản lý đơn → Xem OrderLogs → Retry `FAILED → COMPLETED` (`attempt_count=2`).

### 3.2. Kiểm chứng Live Server thực tế (`http://127.0.0.1:8000` trên SQL Server `KHOAMA / SHOEX_DB`)
- `GET /api/v1/health` → `200`: `{"status":"ok","database_dialect":"mssql","database_status":"connected","ml_model":"LogisticRegression","ml_vectorizer":"TfidfVectorizer"}`
- Storefront & Static: `/`, `/products`, `/products/1`, `/login`, `/register`, `/docs`, `/openapi.json`, `/static/css/store.css`, `/static/css/admin.css`, `/static/js/main.js` → tất cả **`200 OK`**.
- Live REST API: `GET /api/v1/orders?limit=5&offset=0` → `200` (`count=4`, `X-Total-Count=4`); `GET /api/v1/categories` → `200` (`count=5`); `GET /api/v1/products` → `200` (`count=11`); `GET /api/v1/orders/0` → **`422`**.
- Live Admin (`admin@shoex.vn` / `admin123`): `POST /login` → `303 /admin`; `/admin`, `/admin/orders`, `/admin/order-logs`, `/admin/products`, `/admin/categories`, `/admin/customers` → tất cả **`200 OK`**.
- Live Customer (`minh.nguyen@gmail.com` / `customer123`): `POST /login` → `303 /my-orders`; `/cart`, `/my-orders` → tất cả **`200 OK`**.

---

## 4. Giới hạn kiểm thử cần lưu ý

- Chưa chạy kiểm thử trực quan trên Chrome tự động do Chrome trên máy chưa mở cổng remote debugging (`DevToolsActivePort ENOENT`); người dùng có thể mở trực tiếp `http://127.0.0.1:8000` (server đang chạy sẵn) để trải nghiệm và kiểm tra trực quan.
- Chưa chạy gọi OpenAI API trả phí thật và kết nối Supabase PostgreSQL thật vì chưa cấu hình `OPENAI_API_KEY` và `DATABASE_URL` trong môi trường local.
