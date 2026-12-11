# MODULE 1 AUDIT REPORT — QUẢN LÝ ĐƠN HÀNG (SHOEX / ITA203)

- **Dự án**: SHOEX – Website Thương mại Điện tử Bán Giày Tích hợp AI
- **Học phần**: ITA203 – Phát triển ứng dụng AI với Python
- **Phạm vi**: Audit chuyên sâu **Module 1 – Quản lý Đơn hàng (`Orders`)**
- **Ngày kiểm toán**: 09/12/2026
- **Phương pháp**: Kiểm tra trực tiếp mã nguồn (`app/models/order.py`, `app/models/order_log.py`, `app/schemas/order_schema.py`, `app/routers/api/orders.py`, `app/services/order_service.py`, `app/routers/web/admin.py`, `app/core/database.py`, `app/core/security.py`, `app/templates/admin/orders.html`, `tests/test_integration.py`) và đối chiếu siêu dữ liệu `INFORMATION_SCHEMA.COLUMNS` (read-only) trên cơ sở dữ liệu thực tế `KHOAMA / SHOEX_DB` (Microsoft SQL Server 2025). Không chỉnh sửa mã nguồn hay dữ liệu trong quá trình audit.

---

## A. Những chức năng đã hoạt động tốt

1. **Cấu trúc bảng `orders` đạt đủ 5 trường bắt buộc của ASM ITA203 và khớp 1-1 với Database thực tế**:
   - Đối chiếu trực tiếp giữa [order.py](file:///E:/CNTT/SHOEX/app/models/order.py#L27-L60) và `INFORMATION_SCHEMA.COLUMNS` trên `KHOAMA / SHOEX_DB`:
     - `order_id`: `int`, `NOT NULL`, `PK IDENTITY`
     - `customer_name`: `nvarchar(150)`, `NOT NULL`
     - `product_description`: `nvarchar(max)`, `NOT NULL`
     - `priority`: `nvarchar(20)`, `NOT NULL`, default `'Low'`
     - `status`: `nvarchar(30)`, `NOT NULL`, default `'Pending'`
   - Các cột thương mại điện tử mở rộng (`user_id`, `customer_email`, `customer_phone`, `shipping_address`, `payment_method`, `total_amount`, `created_at`, `updated_at`) đều nullable hoặc có giá trị mặc định, tương thích song song giữa luồng Checkout thương mại điện tử và luồng tạo đơn trực tiếp ASM.
   - Bảng `order_details` và `order_logs` ([order_log.py](file:///E:/CNTT/SHOEX/app/models/order_log.py#L19-L37)) khớp 100% tên cột, kiểu dữ liệu, độ dài, độ chính xác (`decimal(12,2)`) và quan hệ khóa ngoại (`ON DELETE CASCADE` / `SET NULL`).

2. **Đầy đủ 5 thao tác CRUD cho Đơn hàng trên cả REST API và Web Admin SSR**:
   - **REST API** ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L43-L143)):
     - List Orders: `GET /api/v1/orders`
     - Read Order: `GET /api/v1/orders/{order_id}`
     - Create Order: `POST /api/v1/orders` (`201 Created`)
     - Update Order: `PUT /api/v1/orders/{order_id}`
     - Delete Order: `DELETE /api/v1/orders/{order_id}`
   - **Web Admin SSR** ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L58-L158)):
     - `GET /admin/orders`, `POST /admin/orders/create`, `POST /admin/orders/{order_id}/update`, `POST /admin/orders/{order_id}/delete`.
   - **Checkout nguyên tử** ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L131-L245)): Trừ tồn kho bằng conditional atomic `UPDATE ... WHERE variant_id = :id AND is_active = 1 AND stock >= :qty` kiểm tra `rowcount == 1`, lưu snapshot `unit_price` vào `order_details` và xóa giỏ hàng trong cùng 1 transaction.

3. **API Key Authentication cho toàn bộ REST API quản lý đơn hàng**:
   - Toàn bộ 8 endpoint trong [orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L28-L172) đều được bảo vệ bằng `dependencies=[Depends(verify_api_key)]`.
   - [verify_api_key](file:///E:/CNTT/SHOEX/app/core/security.py#L83-L93) xác thực Header `X-API-Key` bằng `secrets.compare_digest` (chống timing attack), trả `401 Unauthorized` nếu thiếu hoặc sai khóa, và tách biệt hoàn toàn khỏi session cookie trình duyệt.

4. **Phân quyền Admin & bảo vệ CSRF cho giao diện Web quản lý đơn hàng**:
   - Toàn bộ route `/admin/orders*` ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L58-L158)) yêu cầu `Depends(require_admin_session)` ([security.py](file:///E:/CNTT/SHOEX/app/core/security.py#L145-L159)): chưa đăng nhập chuyển hướng `303` sang `/login`, khách hàng thường (`role != "admin"`) bị chặn `403 Forbidden`.
   - Toàn bộ route ghi `POST /admin/orders/*` đều yêu cầu `Depends(verify_csrf_token)` ([security.py](file:///E:/CNTT/SHOEX/app/core/security.py#L105-L117)).

5. **Validation Pydantic v2 cơ bản và quản lý SQLAlchemy Session chuẩn**:
   - [OrderCreateASM](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L11-L36) và [OrderUpdateASM](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L39-L47) sử dụng `Literal` chặn các giá trị `priority`, `status`, `payment_method` không hợp lệ và kiểm tra `total_amount >= 0`.
   - `GET/PUT/DELETE /api/v1/orders/{order_id}` trả đúng `404 Not Found` khi `order_id` không tồn tại.
   - [database.py](file:///E:/CNTT/SHOEX/app/core/database.py#L17-L66) đóng session an toàn trong `finally`, dùng `NullPool` + `pool_pre_ping=True` + `connect_timeout=10` cho PostgreSQL Supavisor cổng `6543` và thiết lập đầy đủ session options cho SQL Server.

---

## B. Những lỗi thực sự phát hiện được (kèm file và dòng code)

### B.1. [HIGH] Nút `🤖 ML` trên Admin UI và cờ `reclassify_priority=True` trên API không chạy lại ML khi thiếu `product_description`
- **File & dòng code**:
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L266-L271)
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L120-L134)
  - [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L117-L131)
- **Phân tích**:
  ```python
  if product_description is not None and product_description.strip():
      order.product_description = product_description.strip()
      if reclassify_priority:
          order.priority = predict_order_priority(order.product_description)
  if priority in {"High", "Medium", "Low"} and not reclassify_priority:
      order.priority = priority
  ```
  - Form cập nhật từng dòng trong `orders.html` không gửi trường `product_description`, nên `admin_update_order` truyền `product_description=None` và `reclassify_priority=True`. Nhánh `if product_description is not None` bị `False` → **`predict_order_priority` không bao giờ được gọi**, đồng thời nhánh `and not reclassify_priority` cũng bị `False`, nhưng hệ thống vẫn flash thông báo cập nhật thành công.
  - Trên REST API, gọi `PUT /api/v1/orders/{id}` với `{"reclassify_priority": true}` mà không lặp lại `product_description` cũng gặp lỗi tương tự.

### B.2. [HIGH] Chuỗi chỉ gồm khoảng trắng (`"   "`) vượt qua Pydantic Validation trên `customer_name` và `product_description`
- **File & dòng code**:
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L18-L23) (`OrderCreateASM`)
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L40-L41) (`OrderUpdateASM`)
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L105) (`PredictPriorityRequest`)
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L84-L92), [L264-L267](file:///E:/CNTT/SHOEX/app/services/order_service.py#L264-L267)
- **Phân tích**:
  - Schema chưa bật `str_strip_whitespace=True` và không kiểm tra chuỗi sau `.strip()`.
  - Với `POST /api/v1/orders` gửi `{"customer_name": "   ", "product_description": "     "}`: Pydantic cho qua → `create_asm_order` `.strip()` thành `""` → vi phạm `CHECK` constraint DB (`ck_orders_customer_name_not_blank`) → trả `400` chung chung thay vì `422 Unprocessable Entity` chi tiết theo trường.
  - Với `PUT /api/v1/orders/{id}` gửi `{"customer_name": "   "}`: `update_order` bỏ qua âm thầm (`if customer_name.strip():` là `False`) và trả `200 OK`.

### B.3. [MEDIUM] Filter `priority` và `status` không hợp lệ trên `GET /api/v1/orders` bị bỏ qua âm thầm
- **File & dòng code**:
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L49-L54) và [L151-L155](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L151-L155)
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L42-L45) và [L309-L310](file:///E:/CNTT/SHOEX/app/services/order_service.py#L309-L310)
- **Phân tích**:
  - Tham số query được khai báo `str | None` thay vì `Literal[...] | None`. Khi gọi `GET /api/v1/orders?priority=Urgent`, `?priority=high`, hoặc `?status=Unknown`, điều kiện lọc bị bỏ qua âm thầm và API trả toàn bộ đơn hàng với `200 OK` thay vì `422`.

### B.4. [MEDIUM] Thiếu xử lý `DataError`/`SQLAlchemyError` trên REST API và thiếu `db.rollback()` tại các route đơn hàng Web Admin
- **File & dòng code**:
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L96-L101) (`api_create_order` không bắt `DataError`), [L116-L128](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L116-L128) (`api_update_order`), [L138-L142](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L138-L142) (`api_delete_order`).
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L108-L109), [L140-L141](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L140-L141), [L155-L156](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L155-L156), [L187-L188](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L187-L188).
- **Phân tích**:
  - Trên `PUT`/`DELETE /api/v1/orders/{id}`, nếu có lỗi DB (`IntegrityError` / `DataError`), API không `rollback()` và trả `500 Internal Server Error`.
  - Trên Web Admin (`/admin/orders/create`, `/update`, `/delete`, `/order-logs/{id}/retry`), khối `except Exception as exc:` **không gọi `db.rollback()`** và đưa thẳng chuỗi exception thô (`{exc}`) ra flash message.

### B.5. [MEDIUM] Thiếu phân trang (`limit` / `offset`) cho danh sách đơn hàng — rủi ro hiệu năng & ổn định
- **File & dòng code**:
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L29-L50)
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L49-L54)
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L36-L37) và [L66](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L66)
- **Phân tích**:
  - `list_orders()` tải toàn bộ bảng `orders` kèm `selectinload(Order.details)` và `selectinload(Order.logs)` (chứa `email_content` lớn) mà không có `LIMIT`/`OFFSET`.
  - Ngay cả `admin_dashboard` ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L36-L37)) cũng tải hết toàn bộ bảng vào RAM rồi mới cắt `[:6]` và `[:5]` bằng Python.

### B.6. [MEDIUM] Validation chưa chặt trên `total_amount`, `customer_email`, docstring `'AUTO'` sai lệch, và Web Admin nuốt lỗi tham số form
- **File & dòng code**:
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L15) vs [L28](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L28): Docstring ghi hỗ trợ `priority='AUTO'`, nhưng kiểu thực tế chỉ nhận `Literal["High", "Medium", "Low"] | None` (gửi `"AUTO"` bị `422`).
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L36): `total_amount` thiếu cận trên khớp `NUMERIC(12, 2)` (`<= 9999999999.99`), gửi số lớn gây `DataError` (HTTP `500`).
  - [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L32): `customer_email` không kiểm tra định dạng email.
  - [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L94): `total_amount` âm hoặc sai định dạng bị ép âm thầm về `0.00`.
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L94), [L270-L273](file:///E:/CNTT/SHOEX/app/services/order_service.py#L270-L273): Giá trị `status`/`priority` sai từ form Web Admin bị ép mặc định hoặc bỏ qua âm thầm thay vì báo lỗi.

### B.7. [LOW] `order_id` chưa chặn `<= 0` ở Path Parameter & Admin Web UI chưa sửa được `customer_name` / `product_description`
- **File & dòng code**:
  - [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L63), [L111](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L111), [L137](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L137): thiếu `Path(..., gt=0)`.
  - [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L117-L131): mới chỉ có dropdown sửa `priority` và `status`.

---

## C. Những điểm chưa đáp ứng Assignment ITA203 (Module 1)

Đối chiếu với yêu cầu Module 1 trong [ITA203-Assignment.pdf](file:///E:/CNTT/SHOEX/docs/assignment/ITA203-Assignment.pdf) (trang 3–4):
- **Yêu cầu cốt lõi Module 1** (`Orders` bằng FastAPI + SQLAlchemy, đủ 5 trường `order_id`, `customer_name`, `product_description`, `priority`, `status` và CRUD web/API): **ĐÃ ĐÁP ỨNG**.
- **Điểm cần bổ sung để đạt trọn vẹn tiêu chí Y1 (CRUD) & Y4 (Code sạch / Hệ thống)**:
  1. Khắc phục lỗi logic `reclassify_priority=True` / nút `🤖 ML` (B.1) để thao tác cập nhật kết hợp phân loại lại hoạt động đúng như thiết kế.
  2. Siết validation trường hợp biên (B.2, B.3, B.6) để không phát sinh lỗi `500` hoặc bỏ qua âm thầm dữ liệu sai khi giảng viên test qua Swagger `/docs`.
  3. Chưa có bằng chứng chạy CRUD Module 1 trực tiếp trên **Supabase PostgreSQL cổng `6543`** (hiện mới xác minh trực tiếp trên SQL Server `SHOEX_DB`).

---

## D. Những rủi ro tiềm ẩn cần kiểm tra thêm

1. **Không hoàn kho khi Hủy (`Cancelled`) hoặc Xóa đơn hàng có `order_details`**: [update_order](file:///E:/CNTT/SHOEX/app/services/order_service.py#L248-L296) và [delete_order](file:///E:/CNTT/SHOEX/app/services/order_service.py#L299-L304) không cộng hoàn `product_variants.stock` và trừ lại `products.sold_count`.
2. **Múi giờ `DateTime` giữa SQLAlchemy, SQL Server và Supabase PostgreSQL**: [order.py](file:///E:/CNTT/SHOEX/app/models/order.py#L46-L47) dùng `DateTime` (naive) với `onupdate=func.now()` trong khi PostgreSQL dùng `TIMESTAMPTZ` và SQL Server dùng `DATETIME2` + `SYSUTCDATETIME()` (UTC). Cần kiểm tra định dạng timestamp JSON khi nối Supabase thật.
3. **Thứ tự sắp xếp `Order.logs` khi trùng thời điểm**: [order.py](file:///E:/CNTT/SHOEX/app/models/order.py#L59) dùng `desc(OrderLog.created_at)`; nên dùng `desc(OrderLog.log_id)` để luôn tất định.
4. **Độ phủ kiểm thử edge cases trong [tests/test_integration.py](file:///E:/CNTT/SHOEX/tests/test_integration.py)**: Chưa kiểm thử chuỗi khoảng trắng, `priority`/`status` sai, `total_amount` âm/overflow, `PUT`/`DELETE` 404, partial update, `reclassify_priority=True`, và Web Admin CRUD `/admin/orders/*`.
5. **Partial update với payload rỗng `{}` trên `PUT /api/v1/orders/{id}`**: Hiện trả `200 OK` không thay đổi gì — cần xác nhận đây là hành vi mong muốn hoặc trả cảnh báo nếu không có trường nào được cập nhật.

---

## E. Đề xuất phương án sửa chữa ít ảnh hưởng nhất đến dự án

Mọi thay đổi đều giữ nguyên 100% đường dẫn API, cấu trúc thư mục, schema DB và tương thích ngược với Frontend/Tests hiện có:

1. **Sửa `reclassify_priority` trong [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L266-L271)**:
   - Tách `if reclassify_priority:` ra khỏi nhánh `if product_description is not None:` để luôn gọi `predict_order_priority(order.product_description)` trên mô tả mới hoặc mô tả hiện tại của đơn hàng.
2. **Siết Pydantic Validation trong [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py)**:
   - Bật `model_config = ConfigDict(str_strip_whitespace=True)` cho `OrderCreateASM`, `OrderUpdateASM`, `PredictPriorityRequest`.
   - Thêm cận trên `le=Decimal("9999999999.99")` cho `total_amount` khớp `NUMERIC(12, 2)`.
   - Đồng bộ docstring bỏ chú thích `'AUTO'` (hoặc chuẩn hóa `"AUTO"` → `None` trước `Literal`).
3. **Chuẩn hóa validation query, path, lỗi DB và phân trang trong [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) & [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py)**:
   - Dùng `Literal` cho query `priority`, `status` (và `log_status` tại `/order-logs`).
   - Thêm `limit: int = Query(default=100, ge=1, le=500)` và `offset: int = Query(default=0, ge=0)` vào `api_list_orders` và `list_orders()` (giữ nguyên `response_model=list[OrderResponse]`), đồng thời truyền `limit=6` / `limit=5` từ `admin_dashboard` thay vì slice Python.
   - Dùng `Path(..., gt=0)` cho `order_id`.
   - Bắt `(IntegrityError, DataError)` + `db.rollback()` trả HTTP `400` trên `POST`/`PUT`/`DELETE`.
4. **An toàn session & validate form trong [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)**:
   - Gọi `db.rollback()` trong các khối `except` của `admin_create_asm_order`, `admin_update_order`, `admin_delete_order`, `admin_retry_order_log`.
   - Validate rõ `customer_name`, `product_description`, `total_amount`, `status`, `priority` trước khi ghi DB và không hiển thị raw SQL error ra flash.
5. **Tinh chỉnh ORM** ([app/models/order.py](file:///E:/CNTT/SHOEX/app/models/order.py#L59)):
   - Đổi `order_by="desc(OrderLog.created_at)"` thành `order_by="desc(OrderLog.log_id)"`.

---

## F. Danh sách test cần chạy sau khi sửa

1. **Syntax Check**: `python -m compileall -q app api ml_training tests`
2. **Regression Test toàn hệ thống**: `python -m unittest discover -s tests -p "test_*.py" -v`
3. **Bộ test biên bổ sung cho Module 1** (đảm bảo zero-residue xóa bản ghi test trong `finally`):
   - `POST /api/v1/orders` với `customer_name=""` hoặc `"   "` → `422`.
   - `POST /api/v1/orders` với `product_description="  "` hoặc `"ab"` → `422`.
   - `POST /api/v1/orders` với `priority="Urgent"` hoặc `status="Invalid"` → `422`.
   - `POST /api/v1/orders` với `total_amount="-1"` hoặc `"99999999999999"` → `422`.
   - `POST /api/v1/orders` với `priority="Low"` (override) → `201`, không tạo `OrderLog`.
   - `GET /api/v1/orders?priority=Invalid` & `?status=Invalid` → `422`.
   - `GET /api/v1/orders?limit=2&offset=0` → `200`, số phần tử `<= 2`.
   - `GET/PUT/DELETE /api/v1/orders/999999` → `404`; `order_id=0` hoặc `-1` → `422`.
   - `PUT /api/v1/orders/{id}` với partial update (chỉ đổi `customer_name`, chỉ đổi `status`, chỉ `{"reclassify_priority": true}` không gửi `product_description`) → `200` và xác nhận ML thực sự cập nhật `priority`.
   - `PUT /api/v1/orders/{id}` với `{"customer_name": "   "}` → `422`.
   - Web Admin: customer vào `/admin/orders` nhận `403`; admin bấm `reclassify=1` tại `POST /admin/orders/{id}/update` cập nhật đúng `priority` theo ML.
4. **Kiểm tra hậu kiểm DB**: Xác minh số lượng bản ghi trên 10 bảng `SHOEX_DB` hoàn toàn không thay đổi sau khi chạy test.

---

## KẾT LUẬN TRẠNG THÁI MODULE 1

### **ĐẠT NHƯNG CẦN CẢI THIỆN**

- Module 1 đáp ứng đầy đủ các yêu cầu cốt lõi của Assignment ITA203 (5 cột bắt buộc bảng `orders`, CRUD đầy đủ qua FastAPI + SQLAlchemy 2.0, khớp schema thực tế `SHOEX_DB`, bảo mật `X-API-Key` và Admin RBAC + CSRF).
- Cần xử lý các lỗi phát hiện ở mục **B** (đặc biệt lỗi `reclassify_priority` / nút `🤖 ML`, whitespace validation, query filter validation, `db.rollback()` và phân trang `limit`/`offset`) để đảm bảo độ ổn định cao nhất khi kiểm thử biên và bảo vệ trước hội đồng.
