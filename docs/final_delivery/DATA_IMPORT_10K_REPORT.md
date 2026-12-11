# BÁO CÁO IMPORT 10.000 DỮ LIỆU MẪU VÀO SHOEX_DB

- **Thời điểm thực hiện:** `2026-12-10 22:54 (+07:00)`
- **Cơ sở dữ liệu đích:** Microsoft SQL Server (`KHOAMA / SHOEX_DB`)
- **Chế độ:** **APPEND-ONLY** (giữ nguyên 100% dữ liệu gốc, gắn nhãn `[DEMO-10K]` và `@demo10k.shoex.vn`)
- **Trạng thái:** **THÀNH CÔNG (100% PASS)**

---

## 1. Kết quả số lượng bản ghi thực tế trong `SHOEX_DB`

| Bảng / Nhóm | Trước khi Import | Đã thêm mới | Sau khi Import |
|---|---:|---:|---:|
| **`orders` (Tổng số)** | `4` | **`+10,000`** | **`10,004`** |
| ↳ `Priority = High` | `2` | `+1,996` | `1,998` (~20%) |
| ↳ `Priority = Medium` | `1` | `+3,534` | `3,535` (~35%) |
| ↳ `Priority = Low` | `1` | `+4,470` | `4,471` (~45%) |
| **`order_logs` (Tổng số)** | `2` | **`+1,996`** | **`1,998`** |

- **Thời gian nạp tổng cộng:** **`12.61 giây`** (`9.54s` cho 10.000 đơn hàng theo lô 500 bản ghi + `3.07s` cho 1.996 bản ghi `OrderLogs`).
- **Dữ liệu sinh ra:** Tên tiếng Việt tự nhiên, sản phẩm & giá thật từ danh mục `products` của `SHOEX_DB`, phân bố size `38–44`, trạng thái (`Completed`, `Shipping`, `Confirmed`, `Pending`, `Cancelled`), thời gian rải đều 90 ngày gần nhất; `OrderLogs` có đủ 3 trạng thái (`COMPLETED` 85% dạng `FALLBACK`, `PENDING` 10%, `FAILED` 5% sẵn sàng test nút Retry).

---

## 2. Tối ưu phân trang giao diện Admin đi kèm

Để trình duyệt tải mượt **10.004 đơn hàng** và **1.998 OrderLogs** mà không bị treo DOM, đã bổ sung phân trang SQL + thanh điều hướng trang (`Đầu / Trang trước / Trang sau / Cuối`) cho:
- [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) (`/admin/orders` mặc định `page_size=50`, `/admin/order-logs` mặc định `page_size=30`)
- [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html)
- [app/templates/admin/order_logs.html](file:///E:/CNTT/SHOEX/app/templates/admin/order_logs.html)

---

## 3. Đo hiệu năng thực tế trên `http://127.0.0.1:8000` (10.004 đơn hàng)

| Endpoint / Trang | HTTP | Dữ liệu trả về | Thời gian phản hồi |
|---|---|---|---:|
| `GET /api/v1/orders?limit=50&offset=5000` | `200` | 50 đơn · `X-Total-Count: 10004` | **30.3 ms** |
| `GET /api/v1/orders?priority=High&limit=20` | `200` | 20 đơn · `X-Total-Count: 1998` | **47.6 ms** |
| `GET /admin` (Admin Dashboard) | `200` | 13,239 bytes (`TOP 6` & `TOP 5`) | **124.3 ms** |
| `GET /admin/orders?page=100&page_size=50` | `200` | 50 đơn (trang 100/201) | **63.1 ms** |
| `GET /admin/orders?priority=High&page=1` | `200` | 50 đơn `High` (tổng 1.998) | **61.0 ms** |
| `GET /admin/order-logs?page=1&page_size=30` | `200` | 30 log (trang 1/67) | **49.8 ms** |
| `GET /admin/order-logs?log_status=FAILED` | `200` | Các bản ghi `FAILED` để test Retry | **27.9 ms** |

*(Ghi chú: Request đầu tiên sau khi khởi động server mất thêm thời gian cold-start nạp connection pool & mô hình ML `.pkl` vào cache Singleton; mọi request tiếp theo đạt 28–63 ms).*

- **Kiểm thử hồi quy sau cập nhật:** `python -m compileall -q app api ml_training tests database` (`exit 0`), `tests.test_pagination_b2` + `tests.test_final_b3_b6_e2e` đạt **20/20 PASS** (`6.619s`).

---

## 4. Script tái sử dụng & Cách dọn sạch dữ liệu 10K khi cần

File script: [seed_10k_orders.py](file:///E:/CNTT/SHOEX/database/sqlserver/seed_10k_orders.py)

- **Nạp thêm dữ liệu (nếu cần):**
  ```powershell
  python database/sqlserver/seed_10k_orders.py --count 10000
  ```
- **Xóa DUY NHẤT 10.000 đơn hàng mẫu `[DEMO-10K]` (giữ nguyên 100% 4 đơn hàng gốc và toàn bộ sản phẩm/người dùng trong `SHOEX_DB`):**
  ```powershell
  python database/sqlserver/seed_10k_orders.py --cleanup
  ```
