# MODULE 1 — GROUP B AUDIT REPORT (`MODULE_1_GROUP_B_AUDIT.md`)

- **Dự án**: SHOEX – Website Thương mại Điện tử Bán Giày Tích hợp AI (ITA203)
- **Phạm vi**: Audit 6 hạng mục **Nhóm B (Module 1 – Quản lý Đơn hàng)**: `B.1` đến `B.6`
- **Ngày kiểm toán**: 09/12/2026
- **Trạng thái nền trước khi audit**: Nhóm A đã hoàn thành và đạt **PASS** ([GROUP_A_COMPLETION_REPORT.md](file:///E:/CNTT/SHOEX/docs/defense/GROUP_A_COMPLETION_REPORT.md))
- **Phương pháp**: Đọc trực tiếp toàn bộ mã nguồn hiện tại (`app/routers/api/orders.py`, `app/services/order_service.py`, `app/routers/web/admin.py`, `app/routers/web/store.py`, `app/models/order.py`, `app/models/order_log.py`, `app/tasks/order_background.py`, `app/core/database.py`, `app/templates/admin/orders.html`). **Chỉ đọc và phân tích — không chỉnh sửa mã nguồn, không thay đổi Database, không chạy lệnh ghi/xóa.**

---

## 1. Tổng quan Kết quả Kiểm tra

Qua kiểm tra trực tiếp mã nguồn thực tế đối với 6 hạng mục Nhóm B:
- **0/6 hạng mục đạt `PASS`** (cần hoàn thiện thêm trước khi chốt hoàn toàn Module 1).
- **3/6 hạng mục ở trạng thái `FAIL`** (lỗi đã xác nhận trực tiếp trong code):
  - **B.1** (Validation query `priority`/`status`): giá trị sai bị bỏ qua âm thầm, trả `200 OK` toàn bộ bảng thay vì `422`.
  - **B.3** (Path validation `order_id`): `order_id <= 0` không bị chặn bằng `422`, vẫn mở truy vấn DB.
  - **B.4** (Database error handling): các REST API ghi (`PUT`, `DELETE`, `retry`) thiếu `db.rollback()` và chưa bắt `IntegrityError`/`DataError`/`SQLAlchemyError`; `api_update_order` đang gộp mọi `ValueError` thành `404`.
- **3/6 hạng mục ở trạng thái `NEED IMPROVEMENT`** (rủi ro kiến trúc/hiệu năng đã xác nhận trong code):
  - **B.2** (Pagination): không có `limit`/`offset`, `admin_dashboard` tải toàn bộ bảng chỉ để cắt `[:6]` và `[:5]`.
  - **B.5** (OrderLog sorting): `Order.logs` vẫn sắp xếp theo `desc(OrderLog.created_at)` thay vì `desc(OrderLog.log_id)`.
  - **B.6** (Race condition): thiếu row-level lock trên `Order` khi phân loại đồng thời và thiếu atomic conditional claim trên `OrderLog` trong `BackgroundTasks`.

---

## 2. Bảng Tổng hợp 6 Hạng mục B.1 – B.6

| Mã | Hạng mục Audit | Trạng thái | Mức độ | Phân loại bằng chứng | File chính liên quan |
|:-:|---|:---:|:---:|---|---|
| **B.1** | Validation `priority` và `status` (Query Filter) | **FAIL** | **MEDIUM** | Lỗi đã xác nhận trong code | `app/routers/api/orders.py`, `app/services/order_service.py`, `app/routers/web/admin.py` |
| **B.2** | Pagination & Hiệu năng danh sách đơn hàng | **NEED IMPROVEMENT** | **MEDIUM** | Vấn đề đã xác nhận trong code | `app/routers/api/orders.py`, `app/services/order_service.py`, `app/routers/web/admin.py` |
| **B.3** | Path Validation (`order_id`, `log_id`) | **FAIL** | **LOW** | Lỗi đã xác nhận trong code | `app/routers/api/orders.py`, `app/routers/web/admin.py`, `app/routers/web/store.py` |
| **B.4** | Database Error Handling & Rollback | **FAIL** | **HIGH** | Lỗi đã xác nhận trong code | `app/routers/api/orders.py`, `app/routers/web/store.py`, `app/core/database.py` |
| **B.5** | Thứ tự sắp xếp `OrderLogs` | **NEED IMPROVEMENT** | **LOW** | Lỗi bất nhất đã xác nhận trong code | `app/models/order.py` |
| **B.6** | Race Condition khi phân loại `High` đồng thời | **NEED IMPROVEMENT** | **MEDIUM** | Rủi ro kiến trúc đã xác nhận trong code *(chưa stress-test tải đồng thời thực tế)* | `app/services/order_service.py`, `app/tasks/order_background.py` |

---

## 3. Phân tích Chi tiết Từng Hạng mục (B.1 – B.6)

### B.1 – Validation `priority` và `status`

- **Trạng thái**: **FAIL**
- **Mức độ**: **MEDIUM**
- **File và dòng code liên quan**:
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L49-L54) (`api_list_orders`)
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L151-L155) (`api_list_order_logs`)
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L47-L50) (`list_orders`) và [L365-L366](file:///E:/CNTT/SHOEX/app/services/order_service.py#L365-L366) (`list_order_logs`)
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L82-L102) (`admin_orders_page`) và [L207-L220](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L207-L220) (`admin_order_logs_page`)
  - [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L60-L77) (form lọc trên Admin UI)
- **Đoạn code hiện tại**:
  ```python
  # app/routers/api/orders.py:49-54
  def api_list_orders(
      priority: str | None = Query(default=None, description="High | Medium | Low"),
      status_filter: str | None = Query(default=None, alias="status", description="Pending | Confirmed | Shipping | Completed | Cancelled"),
      db: Session = Depends(get_db),
  ):
      return order_service.list_orders(db, priority=priority, status=status_filter)

  # app/services/order_service.py:47-50
  if priority and priority in {"High", "Medium", "Low"}:
      stmt = stmt.where(Order.priority == priority)
  if status and status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
      stmt = stmt.where(Order.status == status)
  ```
- **Nguyên nhân và hậu quả**:
  - Tham số query trên REST API khai báo là `str | None` thay vì `Literal[...] | None`. Khi client gọi `GET /api/v1/orders?priority=Urgent`, `?priority=high` (sai hoa/thường), hoặc `?status=Unknown`, tầng service lặng lẽ bỏ qua mệnh đề `WHERE` và trả **HTTP `200 OK` kèm toàn bộ đơn hàng** thay vì báo lỗi `422`. Điều tương tự xảy ra trên `GET /api/v1/order-logs?log_status=INVALID`.
  - Đối chiếu schema/router/service: `OrderCreateASM` và `OrderUpdateASM` (Nhóm A) đã dùng `Literal` rất chặt, nhưng query lọc của `GET /api/v1/orders` và `GET /api/v1/order-logs` lại chưa đồng bộ.
  - **Cảnh báo ảnh hưởng tới Admin UI**: Form lọc trong [orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L61-L72) có `<option value="">Tất cả Priority</option>`, nên khi Admin chọn "Tất cả" và bấm `"Lọc dữ liệu"`, trình duyệt gửi **`/admin/orders?priority=&status=`** (chuỗi rỗng `""`, không phải `None`). Nếu áp đặt `Literal` trực tiếp lên `admin_orders_page` mà không chuẩn hóa `"" -> None`, giao diện Admin sẽ bị lỗi `422`!
- **Phương án khắc phục đề xuất**:
  1. Trên **REST API** (`app/routers/api/orders.py`): dùng `Literal["High", "Medium", "Low"] | None` cho `priority`, `Literal["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"] | None` cho `status_filter`, và `Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"] | None` cho `log_status` → FastAPI tự động trả **HTTP `422 Unprocessable Entity`** chuẩn OpenAPI khi sai giá trị.
  2. Trên **Web Admin** (`app/routers/web/admin.py`): chuẩn hóa `priority = (priority or "").strip() or None` và `status_filter = (status_filter or "").strip() or None` (tương tự `log_status`); nếu giá trị khác `None` nhưng không thuộc tập hợp lệ (`VALID_PRIORITIES` / `VALID_STATUSES`) thì flash cảnh báo thân thiện và bỏ lọc thay vì crash trang web.
  3. Tại `order_service.py`: tái sử dụng `VALID_PRIORITIES`, `VALID_STATUSES` thay vì viết lại tập literal cứng.
- **Các chức năng có nguy cơ bị ảnh hưởng**:
  - Form lọc trên `/admin/orders` và `/admin/order-logs` (khi chọn `"Tất cả"` gửi `""`) nếu xử lý không cẩn thận.
  - Các client gọi `GET /api/v1/orders?priority=` (chuỗi rỗng) sẽ nhận `422` nếu dùng `Literal` thuần trên API (hành vi đúng chuẩn REST; nên ghi rõ trên Swagger description).
- **Test cần bổ sung**:
  - `GET /api/v1/orders?priority=Invalid` → `422`; `?priority=high` → `422`; `?status=Invalid` → `422`.
  - `GET /api/v1/orders?priority=High&status=Pending` → `200` lọc đúng.
  - `GET /api/v1/order-logs?log_status=INVALID` → `422`; `?log_status=COMPLETED` → `200`.
  - `GET /admin/orders?priority=&status=` → vẫn trả `200` (không vỡ form lọc Admin UI).

---

### B.2 – Pagination (Phân trang & Hiệu năng)

- **Trạng thái**: **NEED IMPROVEMENT**
- **Mức độ**: **MEDIUM**
- **File và dòng code liên quan**:
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L34-L55) (`list_orders`) và [L363-L368](file:///E:/CNTT/SHOEX/app/services/order_service.py#L363-L368) (`list_order_logs`)
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L43-L54) (`api_list_orders`) và [L145-L155](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L145-L155) (`api_list_order_logs`)
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L60-L61) (`admin_dashboard`), [L90](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L90) (`admin_orders_page`), [L214](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L214) (`admin_order_logs_page`)
  - [app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L293) và [L339](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L339) (`my_orders_page`, `my_order_detail_page`)
- **Đoạn code hiện tại**:
  ```python
  # app/services/order_service.py:34-55
  def list_orders(db: Session, priority: str | None = None, status: str | None = None, user_id: int | None = None) -> list[Order]:
      stmt = select(Order).options(selectinload(Order.details), selectinload(Order.logs))
      ...
      stmt = stmt.order_by(Order.order_id.desc())
      return list(db.scalars(stmt).unique().all())

  # app/routers/web/admin.py:60-61
  recent_orders = order_service.list_orders(db)[:6]
  recent_logs = order_service.list_order_logs(db)[:5]
  ```
- **Nguyên nhân và hậu quả**:
  - **Không có `limit` / `offset`**: Toàn bộ bảng `orders`, `order_details`, và `order_logs` (chứa nội dung email AI dài hàng KB mỗi dòng) đều bị kéo vào RAM trong mỗi request `GET /api/v1/orders`, `/admin`, `/admin/orders`, `/admin/order-logs`.
  - **Lãng phí lớn nhất tại `admin_dashboard`**: Kéo 100% bảng `orders` + `details` + `logs` chỉ để lấy `[:6]` và `[:5]` trên Python.
  - **Đánh giá N+1 query**: Hiện **KHÔNG bị N+1 query kinh điển** vì đã dùng `selectinload(Order.details)`, `selectinload(Order.logs)` (tối đa 3 query cố định cho tập kết quả nhỏ) và `selectinload(OrderLog.order)` (2 query). Tuy nhiên, khi không giới hạn `limit`, `selectinload` phải chia lô `IN (...)` mỗi 500 ID (do giới hạn 2.100 tham số của SQL Server), làm số query và bộ nhớ tăng tuyến tính theo quy mô dữ liệu, rất dễ chạm giới hạn payload/timeout trên Vercel Serverless.
- **Phương án khắc phục đề xuất (giữ nguyên 100% API response contract)**:
  1. Tại `order_service.py`:
     - Bổ sung tham số tùy chọn `limit: int | None = None, offset: int = 0` cho `list_orders()` và `list_order_logs()` (chỉ áp dụng `.offset(offset)` và `.limit(limit)` khi `limit is not None` → tương thích ngược hoàn toàn với mọi lời gọi cũ).
     - Bổ sung hàm nhẹ `count_orders(db, priority, status, user_id)` và `count_order_logs(db, log_status)` dùng `SELECT COUNT(*)` để lấy tổng số bản ghi thực tế.
  2. Tại **REST API** (`app/routers/api/orders.py`):
     - Thêm `limit: int = Query(default=50, ge=1, le=200)` và `offset: int = Query(default=0, ge=0)` cho `GET /api/v1/orders` và `GET /api/v1/order-logs`.
     - **Giữ nguyên `response_model=list[OrderResponse]`** (không làm gãy frontend/tests đang đọc mảng JSON trực tiếp), đồng thời gắn Header `X-Total-Count` (qua tham số `response: Response`) để client biết tổng số bản ghi!
  3. Tại **Admin Dashboard** (`app/routers/web/admin.py:60-61`):
     - Đổi sang `order_service.list_orders(db, limit=6)` và `order_service.list_order_logs(db, limit=5)` — cắt trực tiếp ở tầng SQL (`TOP 6` / `LIMIT 6`).
  4. Tại **Admin Orders & OrderLogs pages** (`admin.py` + `orders.html` / `order_logs.html`):
     - Có thể thêm phân trang nhẹ `page` / `page_size` (mặc định `page_size=20` hoặc `50`, hiển thị `total_orders` từ `count_orders`) hoặc giữ mặc định `limit=100` nếu muốn ít thay đổi UI nhất.
- **Các chức năng có nguy cơ bị ảnh hưởng**:
  - `tests/test_integration.py` (nếu có >50 đơn hàng mà test mong đợi thấy tất cả, mặc định `limit=50` vẫn đủ lớn cho bộ test hiện tại).
  - Thanh tìm kiếm nhanh phía client `#admin-table-search` trong `main.js` chỉ lọc các dòng đang hiển thị trên trang hiện tại nếu bật phân trang UI.
- **Test cần bổ sung**:
  - `GET /api/v1/orders?limit=2&offset=0` → trả tối đa 2 đơn hàng + Header `X-Total-Count` đúng tổng số.
  - `GET /api/v1/orders?limit=0` hoặc `?limit=1000` hoặc `?offset=-1` → `422`.
  - Kiểm tra `offset` phân trang không lặp bản ghi giữa trang 1 (`offset=0, limit=2`) và trang 2 (`offset=2, limit=2`).
  - Kiểm tra `GET /admin` vẫn hiển thị tối đa 6 đơn gần nhất và 5 log gần nhất.

---

### B.3 – Path Validation (`order_id`, `log_id`)

- **Trạng thái**: **FAIL**
- **Mức độ**: **LOW**
- **File và dòng code liên quan**:
  - REST API ([app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py)):
    - `GET /api/v1/orders/{order_id}` — dòng [63](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L63)
    - `PUT /api/v1/orders/{order_id}` — dòng [111](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L111)
    - `DELETE /api/v1/orders/{order_id}` — dòng [137](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L137)
    - `POST /api/v1/order-logs/{log_id}/retry` — dòng [165](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L165) (liên quan trực tiếp trong cùng router)
  - Web Admin ([app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)):
    - `POST /admin/orders/{order_id}/update` — dòng [145](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L145)
    - `POST /admin/orders/{order_id}/delete` — dòng [190](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L190)
    - `POST /admin/order-logs/{log_id}/retry` — dòng [226](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L226)
  - Web Storefront ([app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py)):
    - `GET /my-orders/{order_id}` — dòng [330](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L330)
- **Đoạn code hiện tại**:
  ```python
  # app/routers/api/orders.py
  def api_get_order(order_id: int, db: Session = Depends(get_db)): ...
  def api_update_order(order_id: int, payload: OrderUpdateASM, ...): ...
  def api_delete_order(order_id: int, db: Session = Depends(get_db)): ...
  def api_retry_order_log(log_id: int, ...): ...
  ```
- **Nguyên nhân và hậu quả**:
  - Tất cả endpoint chỉ khai báo `order_id: int` (không có `Path(..., gt=0)`). Khi client gửi `order_id=0` hoặc `order_id=-1`, FastAPI vẫn chấp nhận, khởi tạo SQLAlchemy session và chạy câu `SELECT` xuống Database rồi mới trả `404 Not Found` (thay vì từ chối sớm ở tầng validation với **HTTP `422`** mà không cần chạm DB).
- **Phương án khắc phục đề xuất**:
  - Trên **REST API** (`app/routers/api/orders.py`): thay `order_id: int` thành `order_id: int = Path(..., gt=0, description="Mã đơn hàng (số nguyên dương)")` ở `api_get_order`, `api_update_order`, `api_delete_order` (và `log_id: int = Path(..., gt=0)` ở `api_retry_order_log`).
  - Trên **Web SSR** (`admin.py`, `store.py`): áp dụng `Path(..., gt=0)` cho `admin_update_order`, `admin_delete_order`, `admin_retry_order_log`, hoặc kiểm tra `if order_id <= 0:` redirect kèm flash trên `my_order_detail_page` để giữ trải nghiệm trình duyệt mượt mà (vì `RequestValidationError` mặc định trả JSON `422`).
- **Các chức năng có nguy cơ bị ảnh hưởng**:
  - Không có ảnh hưởng tiêu cực vì `IDENTITY(1,1)` / `GENERATED BY DEFAULT AS IDENTITY` trên cả SQL Server và PostgreSQL luôn sinh ID `>= 1`.
- **Test cần bổ sung**:
  - `GET /api/v1/orders/0`, `GET /api/v1/orders/-5` → `422`.
  - `PUT /api/v1/orders/0`, `DELETE /api/v1/orders/-1` → `422`.
  - `POST /api/v1/order-logs/0/retry` → `422`.
  - `GET /api/v1/orders/999999` → vẫn trả `404`.

---

### B.4 – Database Error Handling

- **Trạng thái**: **FAIL**
- **Mức độ**: **HIGH**
- **File và dòng code liên quan**:
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L77-L172) (`api_create_order`, `api_update_order`, `api_delete_order`, `api_retry_order_log`, `api_list_orders`, `api_get_order`)
  - [app/core/database.py](file:///E:/CNTT/SHOEX/app/core/database.py#L60-L66) (`get_db`)
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L105-L241) (các route đơn hàng & `order-logs` đã an toàn sau Nhóm A) và [L307-L430](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L307-L430) (các route product/category ngoài Module 1 vẫn còn in `{exc}`)
  - [app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L264-L285) (`checkout_submit`)
- **Đoạn code hiện tại**:
  ```python
  # app/routers/api/orders.py:82-101
  try:
      return order_service.create_asm_order(...)
  except IntegrityError as exc:
      db.rollback()
      raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Dữ liệu đơn hàng vi phạm ràng buộc cơ sở dữ liệu.") from exc

  # app/routers/api/orders.py:116-128
  try:
      return order_service.update_order(...)
  except ValueError as exc:
      raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

  # app/routers/api/orders.py:138-142
  try:
      order_service.delete_order(db, order_id)
      return {"success": True, "message": f"Đã xóa đơn hàng #{order_id}."}
  except ValueError as exc:
      raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
  ```
- **Nguyên nhân và hậu quả**:
  1. **Session closing ([database.py](file:///E:/CNTT/SHOEX/app/core/database.py#L60-L66))**: ĐÃ ĐÚNG — `get_db()` dùng `try: yield db finally: db.close()` nên session luôn được đóng dù có exception.
  2. **Admin UI cho Module 1 (`admin_create/update/delete_order`, `admin_retry_order_log`)**: ĐÃ AN TOÀN sau Nhóm A — đều có `db.rollback()`, `logger.exception()`, không lộ SQL/ODBC thô. *(Lưu ý phụ ngoài phạm vi Module 1: các route sản phẩm/danh mục tại `admin.py:307-430` vẫn còn in `{exc}` trực tiếp ra flash).*
  3. **Lỗ hổng còn lại ở REST API (`app/routers/api/orders.py`)**:
     - `api_create_order`: chỉ bắt `IntegrityError`; chưa bắt `ValueError`, `DataError`, `SQLAlchemyError` (nếu có lỗi DB khác sẽ không gọi `db.rollback()` và trả `500` không kiểm soát).
     - `api_update_order`: chỉ bắt `ValueError` và **ép toàn bộ `ValueError` thành `404`** (nếu lỗi nghiệp vụ không phải "Không tìm thấy" thì đáng lẽ là `400`); **không bắt `IntegrityError`, `DataError`, `SQLAlchemyError`** và **không gọi `db.rollback()`**.
     - `api_delete_order` và `api_retry_order_log`: chỉ bắt `ValueError`; **không bắt `IntegrityError`/`SQLAlchemyError`** và **không gọi `db.rollback()`**.
     - Không có logging lỗi DB (`logger.exception(...)`) khi API gặp `SQLAlchemyError`.
  4. **Lỗ hổng ở `checkout_submit` ([store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L264-L285))**: chỉ bắt `ValueError`, không bắt `SQLAlchemyError` + `db.rollback()` nếu lỗi phát sinh lúc commit đặt hàng.
- **Phương án khắc phục đề xuất**:
  - Tạo hàm helper hoặc khối `except` chuẩn trong `app/routers/api/orders.py`:
    - `ValueError`: phân biệt `"Không tìm thấy"` → `404`, còn lại → `400` (kèm `db.rollback()`).
    - `(IntegrityError, DataError)`: `db.rollback()`, `logger.warning(...)`, trả HTTP `400 Bad Request` với thông báo tiếng Việt sạch (không lộ SQL/ODBC).
    - `SQLAlchemyError`: `db.rollback()`, `logger.exception(...)`, trả HTTP `503 Service Unavailable` hoặc `500` với JSON `{"success": false, "detail": "Lỗi hệ thống cơ sở dữ liệu. Vui lòng thử lại sau."}`.
  - Bổ sung `except SQLAlchemyError:` + `db.rollback()` + `logger.exception()` + flash thân thiện tại `checkout_submit` (`app/routers/web/store.py`).
- **Các chức năng có nguy cơ bị ảnh hưởng**:
  - Hành vi luồng thành công (`200`/`201`) và lỗi `404` không tìm thấy giữ nguyên 100%, không phá vỡ bất kỳ contract nào.
- **Test cần bổ sung**:
  - Mock `IntegrityError`, `DataError`, `OperationalError` trên `POST`, `PUT`, `DELETE /api/v1/orders` và `POST /api/v1/order-logs/{id}/retry` → xác minh `db.rollback()` được gọi, API trả `400` / `503` (hoặc `500`) chuẩn JSON và **không chứa chuỗi SQL/ODBC**.
  - Kiểm tra `PUT /api/v1/orders/999999` và `DELETE /api/v1/orders/999999` vẫn trả `404`.

---

### B.5 – `OrderLog` Sorting

- **Trạng thái**: **NEED IMPROVEMENT**
- **Mức độ**: **LOW**
- **File và dòng code liên quan**:
  - [app/models/order.py](file:///E:/CNTT/SHOEX/app/models/order.py#L55-L60) (`Order.logs` relationship)
  - Đối chiếu các nơi khác đã dùng `log_id.desc()`:
    - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L367) (`list_order_logs` — hiển thị tại `/admin/order-logs` và `/api/v1/order-logs`)
    - [app/tasks/order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py#L40) (`_claim_log_for_processing`)
    - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L337) (`max(order.logs, key=lambda l: l.log_id)`)
  - Template phụ thuộc `o.logs[0]`: [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L111), [app/templates/store/order_tracking.html](file:///E:/CNTT/SHOEX/app/templates/store/order_tracking.html#L71) & [L113](file:///E:/CNTT/SHOEX/app/templates/store/order_tracking.html#L113).
- **Đoạn code hiện tại**:
  ```python
  # app/models/order.py:55-60
  logs: Mapped[list["OrderLog"]] = relationship(
      "OrderLog",
      back_populates="order",
      cascade="all, delete-orphan",
      order_by="desc(OrderLog.created_at)",
  )
  ```
- **Nguyên nhân và hậu quả**:
  - `/admin/order-logs` và `/api/v1/order-logs` đã sắp xếp ổn định theo `OrderLog.log_id.desc()`.
  - Riêng relationship `Order.logs` trong `Order` model lại đang sắp xếp theo `desc(OrderLog.created_at)`. Khi một đơn hàng có nhiều bản ghi `OrderLog` được tạo trong cùng một đơn vị thời gian (đặc biệt trên SQLite độ phân giải giây/mili-giây hoặc SQL Server `DATETIME2(3)` khi insert nhanh), `ORDER BY created_at DESC` không đảm bảo thứ tự tất định → `order.logs[0]` trên `/admin/orders`, `/my-orders` và `GET /api/v1/orders/{id}` có thể trả nhầm bản ghi cũ thay vì bản ghi có `log_id` mới nhất.
- **Phương án khắc phục đề xuất**:
  - Đổi dòng [59](file:///E:/CNTT/SHOEX/app/models/order.py#L59) của `app/models/order.py` từ `order_by="desc(OrderLog.created_at)"` thành `order_by="desc(OrderLog.log_id)"`.
- **Ảnh hưởng tới Retry & BackgroundTasks**:
  - **Không gây lỗi; tăng tính ổn định**: `_claim_log_for_processing` và `list_order_logs` vốn đã dùng `log_id.desc()`, việc đồng bộ `Order.logs` giúp `order.logs[0]` luôn khớp 100% với log mới nhất vừa được Retry hoặc tạo mới.
- **Test cần bổ sung**:
  - Tạo 2 `OrderLog` cho cùng 1 `Order` có cùng `created_at` → truy vấn `get_order_by_id()` và xác nhận `order.logs[0].log_id > order.logs[1].log_id`.

---

### B.6 – Race Condition (Phân loại `High` đồng thời & Chống trùng `OrderLog` / `BackgroundTasks`)

- **Trạng thái**: **NEED IMPROVEMENT**
- **Mức độ**: **MEDIUM**
- **File và dòng code liên quan**:
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L289-L350) (`update_order`)
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L371-L390) (`retry_order_log`)
  - [app/tasks/order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py#L24-L65) (`_claim_log_for_processing`)
- **Đoạn code hiện tại**:
  ```python
  # app/services/order_service.py:289 & 320-343
  order = get_order_by_id(db, order_id)  # SELECT thường, KHÔNG khóa dòng
  ...
  if order.priority == "High":
      if not order.logs:
          new_log = OrderLog(...)
          db.add(new_log)
          ...
      else:
          ...
          if not has_active_or_completed and all(log.log_status == "FAILED" for log in order.logs):
              latest_failed_log.log_status = "PENDING"
              ...
  db.commit()

  # app/tasks/order_background.py:55-58
  order_log.log_status = "PROCESSING"    # Ghi đè trực tiếp, KHÔNG kiểm tra điều kiện nguyên tử
  order_log.attempt_count = (order_log.attempt_count or 0) + 1
  bg_db.commit()
  ```
- **Nguyên nhân và hậu quả (Rủi ro kiến trúc đã xác nhận qua phân tích luồng đồng thời — chưa stress-test trực tiếp trên DB production)**:
  1. **Tạo trùng 2 `OrderLog` cho cùng 1 `Order`**: Khi 2 request `PUT /api/v1/orders/{id}` hoặc 2 lần bấm `🤖 ML` đồng thời chạy song song trên một đơn hàng chưa có log, cả hai đều chạy `SELECT` thấy `order.logs == []` trước khi transaction kia `COMMIT` → cả hai đều `INSERT` một dòng `OrderLog(PENDING)` → sinh **2 bản ghi `OrderLog`** và **2 `BackgroundTasks` gọi OpenAI API song song**.
  2. **Kích hoạt trùng 2 `BackgroundTasks` trên cùng 1 `OrderLog`**: Khi 2 request cùng tái kích hoạt một bản ghi `FAILED` (hoặc 2 lần bấm `Retry` đồng thời), cả hai đều xếp `process_high_priority_order_task_async(order_id, log_id)` vào hàng đợi; vì `_claim_log_for_processing` không kiểm tra điều kiện nguyên tử `WHERE log_status IN ('PENDING', 'FAILED')`, **cả 2 worker đều có thể đọc trạng thái và gọi OpenAI API 2 lần** cho cùng 1 `log_id`.
- **Phương án khắc phục đề xuất (tương thích cả SQL Server & Supabase PostgreSQL, KHÔNG cần thay đổi Database Schema)**:
  1. **Tầng 1 — Khóa dòng `Order` (`with_for_update()`) trong `update_order()`**:
     - Trước khi kiểm tra `order.logs`, khóa dòng cha bằng một truy vấn ngắn riêng lẻ:
       `select(Order).where(Order.order_id == order_id).with_for_update()`
     - SQLAlchemy tự biên dịch thành `SELECT ... FOR UPDATE` (PostgreSQL/Supabase) và `SELECT ... WITH (UPDLOCK, ROWLOCK)` (SQL Server) — tuần tự hóa mọi request cập nhật đồng thời trên cùng `order_id` mà **không phải sửa schema**! Sau khi giữ khóa dòng `Order`, mới đọc danh sách `OrderLog` của đơn đó trong cùng transaction (tránh lỗi `FOR UPDATE` đi kèm `LEFT OUTER JOIN`).
     - *(Lưu ý: `predict_order_priority()` nên chạy trước hoặc giữ nhanh <2ms để không giữ khóa dòng lâu).*
  2. **Tầng 2 — Atomic Conditional Claim trong `_claim_log_for_processing()` (`app/tasks/order_background.py`)**:
     - Thay thế read-then-write bằng câu lệnh nguyên tử (cùng mẫu đã dùng ở `checkout_cart_to_order`):
       ```python
       res = bg_db.execute(
           update(OrderLog)
           .where(
               OrderLog.log_id == resolved_log_id,
               OrderLog.log_status.in_(["PENDING", "FAILED"]),
           )
           .values(
               log_status="PROCESSING",
               attempt_count=OrderLog.attempt_count + 1,
           )
       )
       if res.rowcount != 1:
           bg_db.rollback()
           return None  # Worker khác đã nhận xử lý hoặc đã COMPLETED
       ```
     - Đảm bảo **chỉ duy nhất 1 BackgroundTask** được phép chuyển từ `PENDING`/`FAILED` sang `PROCESSING` và gọi OpenAI API; hoạt động đồng nhất trên SQL Server, Supabase PostgreSQL và SQLite với **0 thay đổi schema**.
  3. **Tầng 3 (Tùy chọn phía UI)**: Disable tạm nút `🤖 ML` / `Retry` trong khi form đang submit để ngăn double-click từ người dùng.
- **Các chức năng có nguy cơ bị ảnh hưởng**:
  - `retry_order_log`: vì `retry_order_log` đã đặt `log_status = "PENDING"` trước khi gọi worker, nên điều kiện `WHERE log_status IN ('PENDING', 'FAILED')` trong `_claim_log_for_processing` vẫn tương thích 100% với cả Retry từ `COMPLETED` lẫn Retry từ `FAILED`.
  - Lưu ý `with_for_update()` trên SQLite (unit test in-memory): SQLAlchemy tự bỏ qua mệnh đề `FOR UPDATE` trên SQLite nên không gây lỗi test.
- **Test cần bổ sung**:
  - Test atomic claim: gọi `_claim_log_for_processing` 2 lần liên tiếp (hoặc 2 thread) trên cùng 1 `OrderLog(PENDING)` → chỉ đúng 1 lần trả về payload, lần thứ 2 trả về `None` (không gọi OpenAI lần 2).
  - Test `update_order` đồng thời: kiểm chứng với 2 phiên gọi cạnh tranh trên DB hỗ trợ row-lock (SQL Server / PostgreSQL) hoặc mock lock đảm bảo chỉ tạo tối đa 1 `OrderLog`.

---

## 4. Danh sách File Dự kiến Phải Sửa ở Bước Triển khai Nhóm B

Chỉ cần chỉnh sửa tối đa **5–6 file** (giữ nguyên cấu trúc thư mục, không thay đổi DB schema, không đổi API contract):

1. [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) — B.1 (`Literal` query filters), B.2 (`limit`/`offset` + Header `X-Total-Count`), B.3 (`Path(..., gt=0)`), B.4 (`IntegrityError`/`DataError`/`SQLAlchemyError` + `db.rollback()` + phân tách `404`/`400`).
2. [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py) — B.1 (dùng hằng số `VALID_*`), B.2 (`limit`/`offset` + `count_orders`/`count_order_logs`), B.6 (`with_for_update()` khóa dòng `Order` trong `update_order`).
3. [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) — B.1 (chuẩn hóa `"" -> None` & cảnh báo filter URL sai trên `/admin/orders` và `/admin/order-logs`), B.2 (`limit=6` / `limit=5` trên `admin_dashboard` + giới hạn trang hợp lý trên `/admin/orders`), B.3 (bảo vệ `order_id <= 0` / `log_id <= 0`).
4. [app/models/order.py](file:///E:/CNTT/SHOEX/app/models/order.py) — B.5 (`order_by="desc(OrderLog.log_id)"`).
5. [app/tasks/order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py) — B.6 (atomic conditional `UPDATE` trong `_claim_log_for_processing`).
6. *(Tùy chọn cho B.4 & B.3 trên Storefront)* [app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py) — thêm `except SQLAlchemyError:` + `db.rollback()` ở `checkout_submit` và kiểm tra `order_id <= 0` ở `my_order_detail_page`.

---

## 5. Những Vấn đề Không Thể Xác minh trong Bước Audit và Lý do

1. **Hành vi khóa dòng (`FOR UPDATE` / `WITH (UPDLOCK, ROWLOCK)`) thực tế dưới tải đồng thời trên SQL Server và Supabase PostgreSQL**: Chưa chạy kiểm thử đa luồng/tải đồng thời trên DB thật vì quy tắc audit cấm ghi/xóa trên `SHOEX_DB` và chưa có instance Supabase test (`DATABASE_URL` để trống).
2. **Hiệu năng truy vấn và độ trễ `selectinload` trên tập dữ liệu lớn (hàng nghìn đơn hàng)**: `SHOEX_DB` hiện chỉ có 4 đơn hàng và 2 `order_logs`, nên đánh giá về độ trễ và giới hạn tham số `IN (...)` dựa trên phân tích mã nguồn và cơ chế SQLAlchemy, chưa benchmark thực nghiệm ở quy mô lớn.
3. **Tương thích `X-Total-Count` với proxy/CORS hoặc client bên ngoài**: Chưa có client frontend tách rời gọi `/api/v1/orders` (Web UI đang dùng Jinja2 SSR), chỉ xác minh tương thích với `tests/test_integration.py` và Swagger `/docs`.

---

## 6. Kết luận và Thứ tự Ưu tiên Xử lý

Nhóm B phát hiện **3 lỗi thực tế (`FAIL`: B.4, B.1, B.3)** và **3 điểm cần nâng cấp độ bền vững (`NEED IMPROVEMENT`: B.2, B.6, B.5)**. Tất cả đều có thể khắc phục gọn nhẹ, tương thích ngược 100% và **không cần thay đổi Database Schema**.

**Thứ tự ưu tiên triển khai đề xuất khi bạn phê duyệt**:
1. **Ưu tiên 1 — B.4 (HIGH — Database Error Handling)**: Bổ sung `db.rollback()`, bắt `IntegrityError`/`DataError`/`SQLAlchemyError` và phân tách `404`/`400` trên `app/routers/api/orders.py` (và `checkout_submit`).
2. **Ưu tiên 2 — B.1 (MEDIUM — Validation `priority`/`status`)**: Áp `Literal` trả `422` trên REST API và chuẩn hóa `"" -> None` an toàn trên Web Admin.
3. **Ưu tiên 3 — B.6 (MEDIUM — Race Condition)**: Thêm row-level lock `with_for_update()` trong `update_order` và atomic conditional claim trong `_claim_log_for_processing` (0 thay đổi schema).
4. **Ưu tiên 4 — B.2 (MEDIUM — Pagination)**: Thêm `limit`/`offset` + `X-Total-Count` cho API và dùng `limit=6`/`limit=5` cho `admin_dashboard`.
5. **Ưu tiên 5 — B.3 (LOW — Path Validation)** & **B.5 (LOW — OrderLog Sorting)**: Thêm `Path(..., gt=0)` và đổi `Order.logs` sang `desc(OrderLog.log_id)`.

Tôi đã dừng ở bước Audit và đang chờ phê duyệt từ bạn trước khi triển khai chỉnh sửa Nhóm B.
