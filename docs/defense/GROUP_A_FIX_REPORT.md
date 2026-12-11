# GROUP A FIX REPORT — SỬA LOGIC ML VÀ VALIDATION (MODULE 1)

- **Dự án**: SHOEX – Website Thương mại Điện tử Bán Giày Tích hợp AI (ITA203)
- **Phạm vi**: Nhóm A – Logic `reclassify_priority`, Validation dữ liệu đầu vào (Pydantic & Service), Xử lý lỗi an toàn trên Web Admin
- **Ngày hoàn thành**: 09/12/2026
- **Trạng thái**: **HOÀN TẤT & ĐÃ KIỂM THỬ (23/23 PASS, 0 tác động lên `SHOEX_DB`)**

---

## 1. Những file đã chỉnh sửa

Chỉ chỉnh sửa đúng 4 file trong phạm vi được phép:
1. [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py)
2. [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py)
3. [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)
4. [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html)

*(Không thay đổi cấu trúc thư mục, không đổi tên API, không sửa bảng/cột DB, không cài thêm thư viện ngoài).*

---

## 2. Những đoạn code đã thay đổi

### 2.1. [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L1-L185)
- Bổ sung `MAX_ORDER_AMOUNT = Decimal("9999999999.99")`, `EMAIL_REGEX`, `_validate_non_blank_text()` và `_validate_optional_email()`.
- Bật `model_config = ConfigDict(str_strip_whitespace=True)` cùng `@field_validator(..., mode="before")` cho `OrderCreateASM`, `OrderUpdateASM`, `PredictPriorityRequest`:
  - Chặn chuỗi rỗng hoặc chỉ chứa khoảng trắng cho `customer_name` (≥ 1 ký tự) và `product_description` (≥ 3 ký tự ở Create/Update, ≥ 2 ký tự ở `PredictPriorityRequest`).
  - Kiểm tra định dạng `customer_email` hợp lệ (tương thích khi `None` hoặc `""` → chuẩn hóa thành `None`).
- Giới hạn `total_amount` khớp `NUMERIC(12,2)` mà không mất độ chính xác `Decimal`:
  ```python
  total_amount: Decimal = Field(
      default=Decimal("0.00"),
      ge=Decimal("0.00"),
      le=MAX_ORDER_AMOUNT,
      max_digits=12,
      decimal_places=2,
      description="Tổng tiền đơn hàng (0.00 đến 9999999999.99, khớp NUMERIC(12,2))",
  )
  ```
- Đồng bộ docstring của `OrderCreateASM` (loại bỏ mô tả `priority='AUTO'`) và `OrderUpdateASM.reclassify_priority`.

### 2.2. [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L20-L335)
- Thêm hằng số `VALID_PRIORITIES`, `VALID_STATUSES`, `VALID_PAYMENT_METHODS`.
- Trong `create_asm_order`: kiểm tra chặt `customer_name`, `product_description`, `status`, `priority_override`, `payment_method`, `total_amount`, `customer_email` (ném `ValueError` tiếng Việt rõ ràng); giữ nguyên phân loại ML tự động khi `priority_override is None`.
- Trong `update_order`: tách nhánh `reclassify_priority` chạy độc lập và chống tạo trùng `OrderLog`:
  ```python
  if product_description is not None:
      clean_desc = product_description.strip()
      if len(clean_desc) < 3:
          raise ValueError("Mô tả sản phẩm và yêu cầu đơn hàng phải có ít nhất 3 ký tự hợp lệ.")
      order.product_description = clean_desc

  if reclassify_priority:
      order.priority = predict_order_priority(order.product_description)
  elif priority is not None:
      if priority not in VALID_PRIORITIES:
          raise ValueError("Mức độ ưu tiên không hợp lệ. Chỉ chấp nhận: High, Medium, Low.")
      order.priority = priority
  ...
  if order.priority == "High" and not order.logs:
      new_log = OrderLog(...)
  ```

### 2.3. [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L10-L202)
- Thêm `_parse_order_total_amount()` parse `Decimal` nghiêm ngặt (không âm thầm chuyển chữ/số âm thành `0`, chặn overflow > `9999999999.99` và > 2 chữ số thập phân).
- Cập nhật `admin_create_asm_order`, `admin_update_order`, `admin_delete_order`:
  - Luôn gọi `db.rollback()` trong khối `except`.
  - Tách `except ValueError` (hiển thị thông báo lỗi nghiệp vụ rõ ràng) và `except Exception` (ghi log qua `logger.exception(...)`, hiển thị thông báo thân thiện, **không lộ lỗi SQL thô**).
  - Hiển thị thông báo riêng khi bấm nút `🤖 ML` (`reclassify == "1"`).

### 2.4. [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L22-L49)
- Đồng bộ ràng buộc HTML5 với backend/DB: `maxlength="150"` cho `customer_name` & `customer_email`, `min="0" max="9999999999.99" step="0.01"` cho `total_amount`, `minlength="3"` cho `product_description`.

---

## 3. Nguyên nhân và Cách khắc phục

| Hạng mục | Nguyên nhân gốc | Cách khắc phục |
|---|---|---|
| **Logic `reclassify_priority` & nút `🤖 ML`** | `predict_order_priority()` nằm trong nhánh `if product_description is not None and product_description.strip():` nên khi gọi phân loại lại không gửi mô tả mới thì ML không chạy. | Tách `if reclassify_priority:` độc lập sau bước cập nhật `product_description` (nếu có); dùng `order.product_description` hiện tại trong DB nếu không gửi mới; chỉ tạo `OrderLog` khi `order.priority == "High" and not order.logs`. |
| **Chuỗi khoảng trắng vượt qua Pydantic** | Schema thiếu `str_strip_whitespace=True` và thiếu kiểm tra chuỗi trắng sau `.strip()`. | Bật `str_strip_whitespace=True` + `@field_validator` trên `OrderCreateASM`, `OrderUpdateASM`, `PredictPriorityRequest` → trả HTTP `422`. |
| **`total_amount` vượt `NUMERIC(12,2)`** | Chỉ kiểm tra `ge=0`, thiếu cận trên và giới hạn chữ số thập phân. | Đặt `ge=Decimal("0.00"), le=MAX_ORDER_AMOUNT, max_digits=12, decimal_places=2` và kiểm tra tương đương ở `order_service` + `admin.py`. |
| **`customer_email` không kiểm tra định dạng** | Khai báo `str \| None` không có validator. | Bổ sung regex validator `_validate_optional_email()`, vẫn tương thích khi bỏ trống (`None`/`""`). |
| **Docstring `priority='AUTO'` sai lệch** | Docstring mô tả `'AUTO'` nhưng `Literal` chỉ nhận `High/Medium/Low \| None`. | Cập nhật docstring khớp đúng đặc tả API hiện tại. |
| **Web Admin nuốt lỗi & lộ SQL thô** | `admin.py` ép `total_amount` sai về `0.00`, `order_service` bỏ qua `status`/`priority` sai, `except Exception` thiếu `db.rollback()` và in thẳng `{exc}`. | Parse chặt bằng `_parse_order_total_amount()`, ném `ValueError` cho `status`/`priority` sai, thêm `db.rollback()` và chỉ flash thông báo dễ hiểu. |

---

## 4. Kết quả từng bài test

### 4.1. Kiểm thử Nhóm A trên SQLite in-memory cô lập (`test_group_a_isolated.py` — 0 tác động lên `SHOEX_DB`)

| Bài test | Nội dung kiểm tra | Kết quả |
|---|---|:-:|
| `test_a1_api_reclassify_without_product_description_and_no_duplicate_log` | `PUT /api/v1/orders/{id}` với `reclassify_priority=True` không truyền mô tả mới → đổi `Low → High`, tạo đúng 1 `OrderLog`, gọi lại hoặc đổi `High→Low→High` không tạo trùng; truyền mô tả mới → cập nhật trước rồi phân loại `Low`. | **PASS** |
| `test_a2_web_admin_ml_button_reclassifies_using_db_description` | Bấm nút `🤖 ML` (`reclassify=1`, không truyền `product_description`) trên `/admin/orders/{id}/update` → cập nhật `Medium → High` & `status=Confirmed`, flash `"Đã phân loại lại bằng AI"`. | **PASS** |
| `test_a3_auto_classification_on_create_unchanged` | `POST /api/v1/orders` không truyền `priority` vẫn tự động gọi ML phân loại. | **PASS** |
| `test_b1_whitespace_strings_return_422` | `customer_name="   "`, `product_description="   "` (Create, Update, `PredictPriorityRequest`) → **HTTP 422**. | **PASS** |
| `test_b2_total_amount_validation_returns_422_and_preserves_decimal` | `-1`, `99999999999999`, `100.123` → **HTTP 422**; `9999999999.99` → **201** và bảo toàn `Decimal`. | **PASS** |
| `test_b3_customer_email_validation_and_optional_compatibility` | 5 định dạng email sai → **HTTP 422**; email hợp lệ, `None`, `""` → **201**. | **PASS** |
| `test_b4_web_admin_rejects_invalid_inputs_cleanly` | Web Admin chặn `total_amount="abc"`, `"-500"`, `status="HackedStatus"`, `priority="SuperUrgent"` bằng flash tiếng Việt rõ ràng, không tạo/sửa sai. | **PASS** |

- **Tổng Nhóm A (Isolated DB)**: **7/7 PASS (1.895s)**.

### 4.2. Kiểm tra hồi quy (Syntax + Unit + ML + Read-only Integration)

| Hạng mục | Số test | Kết quả |
|---|:---:|:---:|
| `python -m compileall -q app api ml_training tests` | Toàn bộ source | **PASS (Exit 0)** |
| `tests/test_unit_core.py` | 8 | **8/8 PASS** |
| `tests/test_ml_classifier.py` | 4 | **4/4 PASS** |
| `tests/test_integration.py` (chỉ chạy các test read-only: `test_01`, `test_02`, `test_04`, `test_05`) | 4 | **4/4 PASS** |

- **Tổng hồi quy đã chạy**: **16/16 PASS (8.077s)**.
- *Ghi chú bảo vệ dữ liệu*: Không chạy `test_03` và `test_06` trực tiếp lên `SHOEX_DB` để tuân thủ yêu cầu không chạy test ghi/xóa trên Database thật khi chưa có Database test riêng.

---

## 5. Những vấn đề chưa xử lý được (thuộc Nhóm B / ngoài phạm vi 4 file Nhóm A)

1. Query filter `priority`/`status` sai trên `GET /api/v1/orders` và `log_status` trên `GET /api/v1/order-logs` (`app/routers/api/orders.py`).
2. Phân trang `limit`/`offset` cho `GET /api/v1/orders` và tối ưu `admin_dashboard` (`app/routers/api/orders.py`, `app/services/order_service.py`, `app/routers/web/admin.py`).
3. `Path(..., gt=0)` cho `order_id` và bắt `(IntegrityError, DataError)` + `db.rollback()` trên `PUT`/`DELETE /api/v1/orders/{order_id}` (`app/routers/api/orders.py`).
4. Đổi thứ tự `Order.logs` từ `desc(OrderLog.created_at)` sang `desc(OrderLog.log_id)` (`app/models/order.py`).
5. Hoàn trả tồn kho khi hủy/xóa đơn hàng thương mại điện tử và kiểm thử live trên Supabase PostgreSQL cổng `6543`.
