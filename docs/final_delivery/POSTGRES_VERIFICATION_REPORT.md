# POSTGRES VERIFICATION REPORT – SHOEX (Chuẩn bị tiêu chí Y3)

- **Ngày kiểm chứng:** 2026-12-11
- **Mục đích:** Chạy toàn bộ ứng dụng trên PostgreSQL thật trước khi deploy lên Vercel + Supabase. Mục tiêu là phát hiện lỗi khác biệt giữa SQL Server (môi trường dev) và PostgreSQL (môi trường production).
- **Môi trường:** PostgreSQL 16 (Docker image `postgres:16-alpine`) chạy local thay cho Supabase; Python 3.14.2; `psycopg2-binary` 2.9.x; app kết nối qua biến `DATABASE_URL` giống như trên Vercel (engine `NullPool`).
- **Giới hạn:** Chưa phải Supabase cloud và chưa qua Supavisor cổng 6543. Kết quả trên Vercel thật cần được xác nhận lại bằng `scripts/smoke_test_deploy.py` sau khi deploy.

---

## 1. Schema và dữ liệu mẫu

| Bước | Kết quả |
|---|---|
| Chạy `database/postgres/SHOEX_DATABASE_SCHEMA.sql` | PASS (10 bảng, constraint, index, trigger) |
| Chạy `database/postgres/SHOEX_SAMPLE_DATA_POSTGRES.sql` lần 1 | PASS |
| Chạy lại seed lần 2 (kiểm tra idempotent) | PASS, số dòng không đổi |
| Số dòng sau seed | categories 5, users 6, products 10, product_images 10, product_variants 20, carts 4, cart_items 5, orders 4, order_details 4, order_logs 2 |
| `orders.total_amount` khớp `SUM(order_details.line_total)` | PASS cả 4 đơn |
| Thứ tự `order_id` giống bản SQL Server (1–2 High, 3 Medium, 4 Low) | PASS |

## 2. Smoke test API (`scripts/smoke_test_deploy.py`)

| Bước | Kết quả |
|---|---|
| Health check | PASS: `dialect=postgresql`, model `LogisticRegression + TfidfVectorizer` nạp từ `.pkl` |
| Trang web SSR `/`, `/products`, `/login`, `/docs` | PASS (HTTP 200) |
| API catalog công khai | PASS (5 danh mục, 10 sản phẩm) |
| Bảo mật `X-API-Key` | PASS (thiếu key 401, sai key 401, đúng key 200) |
| `/api/v1/ai/predict-priority` | PASS (`High`, confidence 0.81) |
| Tạo đơn `High` → `BackgroundTasks` → `OrderLogs` | PASS (`COMPLETED` sau khoảng 1 giây, `email_source=FALLBACK` vì chưa đặt `OPENAI_API_KEY`) |
| Dọn đơn test | PASS |

**Tổng: 7/7 PASS.**

## 3. Luồng Web SSR trên PostgreSQL

| Kịch bản | Kết quả |
|---|---|
| Đăng nhập khách hàng bằng tài khoản demo | PASS |
| Thêm giỏ hàng → Checkout | PASS: tồn kho trừ đúng, giá `price_override` được lưu vào `order_details.unit_price`, giỏ hàng được xóa, `line_total` (cột GENERATED) đúng |
| Trang theo dõi đơn `/my-orders/{id}` | PASS |
| Khách hàng truy cập `/admin` | PASS: bị chặn 403 |
| Đăng nhập Admin và mở 6 trang Admin | PASS (HTTP 200) |
| Nút Retry cho OrderLog `PENDING` | PASS: `PENDING` → `COMPLETED`, `attempt_count` 0 → 1 |

## 4. Chống trùng OrderLog khi cập nhật đồng thời (B6) trên PostgreSQL

Chạy 3 vòng, mỗi vòng 8 luồng cùng gọi `update_order(reclassify_priority=True)` trên một đơn. Mỗi luồng dùng kết nối riêng, có `SELECT ... FOR UPDATE`.

| Vòng | Tác vụ nền được lên lịch | Số OrderLog |
|---|:---:|:---:|
| 1 | 1 | 1 |
| 2 | 1 | 1 |
| 3 | 1 | 1 |

## 5. Bộ test tự động của dự án

- Lần chạy đầu với `DATABASE_URL` PostgreSQL: **37/38 PASS**. Test lỗi là `test_04_b6_concurrent_high_reclassification_creates_single_log`. Test này dùng SQLite in-memory với `StaticPool`, tức mọi luồng dùng chung **một** kết nối, nên truy vấn đồng thời giẫm lên nhau (`IndexError`, "Không tìm thấy đơn hàng"). Test cũng lỗi khi chạy với cấu hình mặc định. `test_05_b6_...` có cùng vấn đề và thỉnh thoảng báo nhiều luồng cùng nhận một OrderLog.
- **Đã sửa (2026-12-11):** hai test B6 đa luồng chuyển sang một database SQLite tạm dạng file, chế độ WAL, mỗi session một kết nối riêng và pool đã được mở sẵn kết nối (`_make_multi_connection_session_factory`). Nếu không mở sẵn, việc mở kết nối mới trên Windows chậm đến mức các luồng chạy gần như tuần tự, và test không còn kiểm tra được tranh chấp. `test_04` chạy 10 vòng × 8 luồng.
- **Kết quả sau khi sửa:** toàn bộ **38/38 PASS** (chạy 4 lần liên tiếp). Hai test B6 chạy 10 lần mỗi test, PASS 10/10.
- **Kiểm tra test bắt được lỗi thật (mutation test):** tắt khóa theo đơn hàng thì `test_04` FAIL 10/10; thay cơ chế nhận việc nguyên tử bằng kiểu "đọc rồi mới ghi" thì `test_05` FAIL 10/10.

## 6. Lỗi phát hiện và đã sửa

| Lỗi | Ảnh hưởng | Cách sửa |
|---|---|---|
| Không có dữ liệu mẫu cho PostgreSQL (thư mục `database/postgres/` chỉ có schema) | App trên Supabase sẽ trống: không có sản phẩm và không đăng nhập được tài khoản demo | Thêm `SHOEX_SAMPLE_DATA_POSTGRES.sql`, chuyển 1-1 từ bản SQL Server |
| Hướng dẫn deploy trỏ tới file không tồn tại `schema_postgres.sql` | Người deploy không tìm thấy script | Sửa đường dẫn, bổ sung các bước deploy và smoke test |
| Logger ghi tiếng Việt bị lỗi `UnicodeEncodeError` khi output bị chuyển hướng trên Windows (cp1252) | Mất dòng log (app không crash) | `app/core/logging_config.py` chuyển stdout sang UTF-8 |
| Hai test B6 đa luồng dùng chung một kết nối SQLite (`StaticPool`) | `test_04` luôn lỗi, `test_05` lỗi ngẫu nhiên, và khi PASS cũng không chứng minh được gì | Chuyển sang SQLite file WAL, mỗi luồng một kết nối, pool mở sẵn; xác nhận bằng mutation test |
| Máy dev chưa cài `psycopg2` | Trước đây chưa từng chạy được nhánh PostgreSQL ở local | Đã cài theo `requirements.txt`; ghi chú trong báo cáo này |

## 7. Việc còn lại để hoàn tất Y3 (cần tài khoản của sinh viên)

1. Tạo project Supabase và chạy 2 file SQL trong SQL Editor.
2. Tạo project Vercel từ GitHub, đặt `DATABASE_URL` (Supavisor cổng 6543), `SECRET_KEY`, `APP_API_KEY`, `OPENAI_API_KEY`.
3. Chạy `python scripts/smoke_test_deploy.py --base-url https://<ten-app>.vercel.app --api-key <APP_API_KEY> --report docs/final_delivery/smoke_test_result.json` và đính kèm kết quả.
