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

## 5. Bộ test tự động của dự án khi đặt `DATABASE_URL` PostgreSQL

- **37/38 PASS.**
- Test lỗi: `test_final_b3_b6_e2e.test_04_b6_concurrent_high_reclassification_creates_single_log`. Test này **không dùng PostgreSQL** mà dùng SQLite in-memory với `StaticPool`, tức 5 luồng dùng chung **một** kết nối, nên truy vấn đồng thời giẫm lên nhau (`IndexError` / `Không tìm thấy đơn hàng`). Test cũng lỗi khi chạy với cấu hình mặc định, nên đây là lỗi của môi trường test có sẵn từ trước, không phải lỗi của ứng dụng. Kịch bản tương đương ở mục 4 chạy đúng trên PostgreSQL thật.

## 6. Lỗi phát hiện và đã sửa

| Lỗi | Ảnh hưởng | Cách sửa |
|---|---|---|
| Không có dữ liệu mẫu cho PostgreSQL (thư mục `database/postgres/` chỉ có schema) | App trên Supabase sẽ trống: không có sản phẩm và không đăng nhập được tài khoản demo | Thêm `SHOEX_SAMPLE_DATA_POSTGRES.sql`, chuyển 1-1 từ bản SQL Server |
| Hướng dẫn deploy trỏ tới file không tồn tại `schema_postgres.sql` | Người deploy không tìm thấy script | Sửa đường dẫn, bổ sung các bước deploy và smoke test |
| Logger ghi tiếng Việt bị lỗi `UnicodeEncodeError` khi output bị chuyển hướng trên Windows (cp1252) | Mất dòng log (app không crash) | `app/core/logging_config.py` chuyển stdout sang UTF-8 |
| Máy dev chưa cài `psycopg2` | Trước đây chưa từng chạy được nhánh PostgreSQL ở local | Đã cài theo `requirements.txt`; ghi chú trong báo cáo này |

## 7. Việc còn lại để hoàn tất Y3 (cần tài khoản của sinh viên)

1. Tạo project Supabase và chạy 2 file SQL trong SQL Editor.
2. Tạo project Vercel từ GitHub, đặt `DATABASE_URL` (Supavisor cổng 6543), `SECRET_KEY`, `APP_API_KEY`, `OPENAI_API_KEY`.
3. Chạy `python scripts/smoke_test_deploy.py --base-url https://<ten-app>.vercel.app --api-key <APP_API_KEY> --report docs/final_delivery/smoke_test_result.json` và đính kèm kết quả.
