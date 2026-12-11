# GROUP A FINAL REVIEW — KIỂM TRA BỔ SUNG NHÓM A (`GROUP_A_FINAL_REVIEW.md`)

- **Dự án**: SHOEX – Website Thương mại Điện tử Bán Giày Tích hợp AI (ITA203)
- **Ngày kiểm tra**: 09/12/2026
- **Tài liệu & Mã nguồn đối chiếu**:
  - [docs/defense/GROUP_A_FIX_REPORT.md](file:///E:/CNTT/SHOEX/docs/defense/GROUP_A_FIX_REPORT.md)
  - [docs/defense/MODULE_1_GROUP_A_DIFF.md](file:///E:/CNTT/SHOEX/docs/defense/MODULE_1_GROUP_A_DIFF.md)
  - [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py), [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py), [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py), [app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py), [app/tasks/order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py)
- **Chế độ thực hiện**: Chỉ kiểm tra, không chỉnh sửa mã nguồn, không commit/reset/xóa file.

---

## 1. Các điểm đã xác nhận đúng

### 1.1. Nghiệp vụ `OrderLogs` với trường hợp `COMPLETED` và bấm `🤖 ML` nhiều lần
- **Trường hợp `High (OrderLog COMPLETED) → Low → High`**:
  - Về nghiệp vụ, **không cần tự động tạo thêm email mới** vì đơn hàng đã từng có email xác nhận ưu tiên hoàn tất (`COMPLETED`); tạo lại tự động dễ gây spam email trùng lặp. Nếu Admin muốn soạn lại email sau khi sửa nội dung lớn, hệ thống đã có nút **↻ Retry** trên `/admin/order-logs`.
  - Code tại [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L320) (`if order.priority == "High" and not order.logs:`) xử lý đúng yêu cầu này.
- **Trường hợp bấm nút `🤖 ML` nhiều lần tuần tự**:
  - Do `order.logs` đã có bản ghi sau lần đầu phân loại `High`, các lần bấm tiếp theo đều có `not order.logs == False` → **không tạo nhiều `OrderLog` / email trùng lặp**.

### 1.2. Phân tách thay đổi Git sạch sẽ, không ảnh hưởng file ngoài phạm vi Nhóm A
Kiểm chứng bằng `LastWriteTime` trên toàn bộ workspace (không reset, không xóa, không commit):
- **Các file thay đổi trước ngày `09/12/2026`**:
  - Tái cấu trúc thư mục (`app/routers/api/*`, `app/routers/web/*`, `database/*`, `docs/*`) từ đợt chuẩn hóa trước commit tiếp theo.
  - 41 file thuộc đợt kiểm toán tổng thể ngày `07/12/2026` (`12:54–13:05`: core, security, database, ML retrain `.pkl`, async `BackgroundTasks`, storefront/admin UI, tests, `docs/defense/*`).
- **Các file thay đổi trong Nhóm A ngày `09/12/2026`**:
  - Đúng **4 file code trong phạm vi cho phép**:
    1. `app/schemas/order_schema.py` (`12:33:52`)
    2. `app/services/order_service.py` (`12:33:52`)
    3. `app/routers/web/admin.py` (`12:34:22`)
    4. `app/templates/admin/orders.html` (`12:34:22`)
  - Kèm các file báo cáo tài liệu trong `docs/defense/` (`MODULE_1_AUDIT.md`, `GROUP_A_FIX_REPORT.md`, `MODULE_1_GROUP_A_DIFF.md`).

### 1.3. Tính tương thích giữa 5 hàm nghiệp vụ cốt lõi

| Hàm | Điểm gọi (Callers) | Kết quả kiểm tra tương thích |
|---|---|---|
| `create_asm_order` ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L74-L162)) | `api_create_order` ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L83)), `admin_create_asm_order` ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L119)) | **Tương thích 100%**. Chữ ký không đổi; tự động gọi ML khi `priority_override is None`; đẩy `process_high_priority_order_task_async` khi `High`. |
| `checkout_cart_to_order` ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L165-L276)) | `checkout_submit` ([store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L265)) | **Tương thích 100%**. Không bị ảnh hưởng bởi chỉnh sửa Nhóm A; trừ kho nguyên tử, tổng hợp `product_description`, gọi ML và `BackgroundTasks` hoạt động bình thường. |
| `update_order` ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L279-L340)) | `api_update_order` ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L117)), `admin_update_order` ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L156)) | **Tương thích 100%**. Chữ ký không đổi; `reclassify_priority=True` chạy đúng trên cả mô tả mới và mô tả sẵn có trong DB. |
| `process_high_priority_order_task_async` ([order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py#L130-L161)) | `create_asm_order`, `checkout_cart_to_order`, `update_order`, `retry_order_log` | **Tương thích 100%**. Nhận đúng `(order_id, log_id)`, mở `SessionLocal()` độc lập qua `anyio.to_thread.run_sync`, dùng `resolved_log_id` đảm bảo ghi `FAILED` khi có lỗi. |
| `retry_order_log` ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L359-L378)) | `api_retry_order_log` ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L170)), `admin_retry_order_log` ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L232)) | **Tương thích ở tầng Service**, reset `log_status="PENDING"` và `error_message=None` trước khi gọi `process_high_priority_order_task_async`. *(Nhưng caller `admin_retry_order_log` còn thiếu rollback & che lỗi SQL — xem mục 2.1).* |

---

## 2. Các vấn đề còn tồn tại

### 2.1. [MEDIUM] `admin_retry_order_log` chưa có `db.rollback()` và vẫn hiển thị lỗi SQL/Exception thô ra giao diện
- **File & dòng code**: [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L223-L236)
  ```python
  except Exception as exc:
      add_flash(request, f"Lỗi khi thử lại OrderLog: {exc}", "error")
  ```
- **Chi tiết**:
  - Chưa gọi `db.rollback()` khi `retry_order_log` gặp lỗi DB ở `db.commit()`.
  - Hiển thị trực tiếp `{exc}` ra flash message trên trình duyệt (nguy cơ lộ thông báo lỗi SQL/ODBC thô), chưa tách `except ValueError` và `except Exception` + `logger.exception(...)` như 3 route `admin_create_asm_order`, `admin_update_order`, `admin_delete_order`.

### 2.2. [MEDIUM] Nghiệp vụ `OrderLogs` khi bản ghi cũ đang ở trạng thái `FAILED`
- **File & dòng code**: [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L319-L331)
  ```python
  if order.priority == "High" and not order.logs:
  ```
- **Chi tiết**:
  - Nếu đơn hàng trước đó có `OrderLog` bị `FAILED` (chưa từng tạo email thành công), khi Admin bấm `🤖 ML` hoặc gọi `PUT` phân loại lại thành `High`, điều kiện `not order.logs` là `False` → hệ thống **không tự động kích hoạt chạy lại bản ghi `FAILED`**, khiến đơn vẫn bị kẹt ở `FAILED` cho đến khi Admin tự vào `/admin/order-logs` bấm Retry thủ công.

### 2.3. [LOW] Các lưu ý phòng thủ thêm (có thể gộp khi xử lý Nhóm B)
1. **Race condition double-click đồng thời nút `🤖 ML`**: Nếu 2 request bấm `🤖 ML` gửi song song trong cùng 1 mili-giây trên đơn chưa có log, cả hai có thể cùng thấy `not order.logs` trước khi commit.
2. **Độ đồng nhất validation ở `checkout_cart_to_order`** ([app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L224-L235)): Hiện `checkout_cart_to_order` chưa áp dụng kiểm tra chuỗi toàn khoảng trắng cho `customer_name`/`customer_phone`/`shipping_address` và định dạng `customer_email` chặt như `create_asm_order`.
3. **Phân tách HTTP status trong `api_create_order` & `api_update_order`** ([app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L82-L129)): `api_create_order` chưa bắt `ValueError` (dù Pydantic đã chặn trước), và `api_update_order` đang map mọi `ValueError` thành `404` (sẽ gọn hơn nếu phân biệt `404` cho "Không tìm thấy" và `400` cho lỗi nghiệp vụ).

---

## 3. Những thay đổi cần thiết (đề xuất — chưa áp dụng code)

1. **Bắt buộc nhỏ (nên bổ sung gọn cho hoàn thiện 100% Nhóm A)**:
   - Tại [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L234-L235) (`admin_retry_order_log`): tách `except ValueError as exc:` (`db.rollback()`, flash `str(exc)`) và `except Exception:` (`db.rollback()`, `logger.exception(...)`, flash thông báo lỗi thân thiện không lộ SQL thô).
2. **Đề xuất cải thiện cơ chế `OrderLogs` khi có bản ghi `FAILED`** tại [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L319-L331):
   - Khi `order.priority == "High"`:
     - Nếu `not order.logs`: tạo `OrderLog(PENDING)` mới + chạy `BackgroundTasks`.
     - Nếu đã có bất kỳ log nào ở trạng thái `COMPLETED`, `PROCESSING`, hoặc `PENDING`: **không tạo mới và không chạy trùng** (giữ nguyên cơ chế chống spam khi `High → Low → High` hoặc bấm `🤖 ML` nhiều lần).
     - Nếu toàn bộ log hiện có đều ở trạng thái `FAILED`: **tái sử dụng bản ghi `FAILED` mới nhất** (`log_status = "PENDING"`, `error_message = None`) và đưa vào `BackgroundTasks` — vừa tự phục hồi lỗi, vừa **không sinh dòng `OrderLog` trùng lặp**.
3. **Các hạng mục còn lại** (`Literal` query filter, phân trang `limit`/`offset`, `Path(..., gt=0)`, `DataError` handler, `desc(OrderLog.log_id)`) giữ đúng kế hoạch xử lý ở **Nhóm B**.

---

## 4. Kết luận Nhóm A

### **PASS WITH CONDITIONS**

- **Lý do**: Toàn bộ 6 yêu cầu cốt lõi của Nhóm A (logic `reclassify_priority`, nút `🤖 ML`, validation chuỗi trắng, `total_amount` `Decimal`, `customer_email`, đồng bộ docstring, và rollback + che lỗi SQL trên `admin_create/update/delete_order`) đã hoạt động chính xác, tương thích tốt với các luồng liên quan và vượt qua 23/23 bài test.
- **Điều kiện cần hoàn tất trước khi đóng hẳn Nhóm A** (hoặc xử lý ngay đầu bước kế tiếp khi bạn cho phép):
  1. Bổ sung `db.rollback()` và che lỗi SQL thô cho `admin_retry_order_log` ([app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L234-L235)).
  2. (Khuyến nghị) Cho phép tự động tái kích hoạt bản ghi `OrderLog` đang `FAILED` (không tạo dòng mới) khi phân loại lại thành `High` tại [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L320).
