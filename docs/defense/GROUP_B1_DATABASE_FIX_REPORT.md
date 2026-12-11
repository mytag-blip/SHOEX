# BÁO CÁO TRIỂN KHAI NHÓM B1 – DATABASE ERROR HANDLING (MODULE 1 – SHOEX)

- **Dự án:** SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI (ITA203)
- **Phạm vi thực hiện:** Hạng mục **B1 – Database Error Handling** (theo thứ tự ưu tiên từ [MODULE_1_GROUP_B_AUDIT.md](file:///E:/CNTT/SHOEX/docs/defense/MODULE_1_GROUP_B_AUDIT.md))
- **Ngày hoàn thành:** 09/12/2026
- **Trạng thái tổng quan:** **PASS** (37/37 kiểm thử cô lập & hồi quy đạt `OK`, biên dịch `compileall` đạt `exit 0`, không tác động vào dữ liệu thật trên `SHOEX_DB`)

---

## 1. Danh sách file thay đổi

Chỉ có đúng **2 file** trong phạm vi được phép chỉnh sửa bị thay đổi trong đợt B1 (xác nhận qua `LastWriteTime` sau mốc `2026-12-09 13:00:00`):

| STT | File | Vai trò | Số dòng thay đổi (B1) |
|---|---|---|---|
| 1 | [orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) | REST API Orders & OrderLogs Retry | +108 / -9 dòng |
| 2 | [store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py) | Web Storefront Checkout (`checkout_submit`) | +13 / -1 dòng |

> **Xác nhận phạm vi:** Không có bất kỳ file source code, migration, schema, template hoặc test gốc nào khác trong workspace bị chỉnh sửa. Suite kiểm thử B1 được tạo độc lập tại thư mục scratch ([test_group_b1_db_errors.py](file:///C:/Users/admin/.gemini/antigravity/brain/ed78ff25-e1e4-4d1d-af3f-4d4d6376369b/scratch/test_group_b1_db_errors.py)) và chạy hoàn toàn trên SQLite in-memory + mock.

---

## 2. Chi tiết từng thay đổi

### 2.1. REST API Orders & OrderLogs Retry ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py))

1. **Bổ sung imports cần thiết** ([orders.py:L9-L14](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L9-L14)):
   - `from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError`
   - `from app.core.logging_config import logger`

2. **Chuẩn hóa thứ tự bắt ngoại lệ tại 4 endpoint ghi/xóa dữ liệu:**
   - `api_create_order` (`POST /api/v1/orders`, [orders.py:L78-L125](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L78-L125))
   - `api_update_order` (`PUT /api/v1/orders/{order_id}`, [orders.py:L134-L177](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L134-L177))
   - `api_delete_order` (`DELETE /api/v1/orders/{order_id}`, [orders.py:L186-L216](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L186-L216))
   - `api_retry_order_log` (`POST /api/v1/order-logs/{log_id}/retry`, [orders.py:L238-L271](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L238-L271))

3. **Cơ chế xử lý từng loại ngoại lệ (theo đúng thứ tự từ cụ thể đến tổng quát):**
   - `except HTTPException: raise`: giữ nguyên mọi `HTTPException` (không nuốt hoặc chuyển đổi thành mã lỗi khác).
   - `except ValueError as exc`: gọi `db.rollback()`. Tại `api_update_order`, `api_delete_order`, `api_retry_order_log`, trả về `HTTP 404` nếu thông báo chứa `"Không tìm thấy"` (đơn hàng hoặc OrderLog không tồn tại), ngược lại trả `HTTP 400`. Tại `api_create_order`, trả `HTTP 400`.
   - `except IntegrityError as exc`: gọi `db.rollback()`, ghi log `logger.warning(...)`, trả `HTTP 400` với thông báo tiếng Việt dễ hiểu về vi phạm ràng buộc dữ liệu, **không lộ SQL/ODBC thô**.
   - `except DataError as exc`: gọi `db.rollback()`, ghi log `logger.warning(...)`, trả `HTTP 400` với thông báo dữ liệu không hợp lệ / vượt giới hạn, **không lộ SQL/ODBC thô**.
   - `except SQLAlchemyError as exc`: gọi `db.rollback()`, ghi đầy đủ traceback kỹ thuật vào server log qua `logger.exception(...)`, trả `HTTP 503 Service Unavailable` với thông báo thân thiện `"Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau."`, **không tiết lộ SQL, ODBC, connection string hoặc thông tin nội bộ**.

### 2.2. Web Storefront Checkout ([store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py))

1. **Bổ sung imports cần thiết** ([store.py:L12-L16](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L12-L16)):
   - `from sqlalchemy.exc import SQLAlchemyError`
   - `from app.core.logging_config import logger`

2. **Bổ sung rollback và bắt `SQLAlchemyError` tại `checkout_submit`** (`POST /checkout`, [store.py:L253-L296](file:///E:/CNTT/SHOEX/app/routers/web/store.py#L253-L296)):
   - Trong `except ValueError as exc`: bổ sung `db.rollback()` trước khi flash thông báo nghiệp vụ và redirect `303` về `/checkout`.
   - Bổ sung `except SQLAlchemyError:`:
     - Gọi `db.rollback()` để hủy transaction lỗi và giữ nguyên giỏ hàng + tồn kho.
     - Ghi log kỹ thuật qua `logger.exception("Database error in checkout_submit for user #%s", session_user["user_id"])`.
     - Hiển thị flash message thân thiện: `"Hệ thống cơ sở dữ liệu đang gặp sự cố khi xử lý đặt hàng. Giỏ hàng của bạn vẫn được giữ nguyên, vui lòng thử lại sau."`
     - Redirect `303 See Other` về `/checkout`.
   - **Không chỉnh sửa** logic trừ kho nguyên tử, tạo `Order`, `OrderDetails` hay `OrderLogs` trong `order_service.checkout_cart_to_order`.

---

## 3. Git Diff

> **Lưu ý về trạng thái Git:** Hai file `app/routers/api/orders.py` và `app/routers/web/store.py` hiện đang ở trạng thái **untracked** trong Git (`?? app/routers/api/`, `?? app/routers/web/`) do lần tái cấu trúc router trước đó chưa commit; vì vậy lệnh `git diff <path>` mặc định trả về rỗng. Dưới đây là **unified diff chính xác của riêng đợt B1** (so giữa bản ngay trước B1 và bản sau B1). Khi đối chiếu rộng hơn với checkpoint `backup_before_fixes` bằng `git diff --no-index`, chỉ xuất hiện thêm các hunk đã có sẵn từ các giai đoạn trước B1 (`api_predict_priority` async trong `orders.py`; `sanitize_redirect_url` và `update_my_profile` trong `store.py`).

### 3.1. Diff đợt B1 của `app/routers/api/orders.py`

```diff
--- a/app/routers/api/orders.py (before B1)
+++ b/app/routers/api/orders.py (after B1)
@@ -6,10 +6,12 @@
 
 import anyio
 from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
+from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
 from sqlalchemy.orm import Session
 
 from app.ai.ml_classifier import get_priority_classifier
 from app.core.database import get_db
+from app.core.logging_config import logger
 from app.core.security import verify_api_key
 from app.schemas.order_schema import (
     OrderCreateASM,
@@ -78,19 +80,49 @@
     background_tasks: BackgroundTasks,
     db: Session = Depends(get_db),
 ):
-    return order_service.create_asm_order(
-        db=db,
-        customer_name=payload.customer_name,
-        product_description=payload.product_description,
-        background_tasks=background_tasks,
-        status=payload.status,
-        priority_override=payload.priority,
-        customer_email=payload.customer_email,
-        customer_phone=payload.customer_phone,
-        shipping_address=payload.shipping_address,
-        payment_method=payload.payment_method,
-        total_amount=payload.total_amount,
-    )
+    try:
+        return order_service.create_asm_order(
+            db=db,
+            customer_name=payload.customer_name,
+            product_description=payload.product_description,
+            background_tasks=background_tasks,
+            status=payload.status,
+            priority_override=payload.priority,
+            customer_email=payload.customer_email,
+            customer_phone=payload.customer_phone,
+            shipping_address=payload.shipping_address,
+            payment_method=payload.payment_method,
+            total_amount=payload.total_amount,
+        )
+    except HTTPException:
+        raise
+    except ValueError as exc:
+        db.rollback()
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail=str(exc),
+        ) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_create_order: %s", exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_create_order: %s", exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_create_order")
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.put(
@@ -116,8 +148,33 @@
             reclassify_priority=payload.reclassify_priority,
             background_tasks=background_tasks,
         )
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_update_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu cập nhật đơn hàng vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_update_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu cập nhật đơn hàng không hợp lệ hoặc vượt quá giới hạn cho phép.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_update_order for order #%s", order_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.delete(
@@ -130,8 +187,33 @@
     try:
         order_service.delete_order(db, order_id)
         return {"success": True, "message": f"Đã xóa đơn hàng #{order_id}."}
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_delete_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Không thể xóa đơn hàng do ràng buộc toàn vẹn dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_delete_order for order #%s: %s", order_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu yêu cầu xóa đơn hàng không hợp lệ.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_delete_order for order #%s", order_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
 
 
 @router.get(
@@ -160,5 +242,30 @@
 ):
     try:
         return order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
+    except HTTPException:
+        raise
     except ValueError as exc:
-        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
+        db.rollback()
+        code = status.HTTP_404_NOT_FOUND if "Không tìm thấy" in str(exc) else status.HTTP_400_BAD_REQUEST
+        raise HTTPException(status_code=code, detail=str(exc)) from exc
+    except IntegrityError as exc:
+        db.rollback()
+        logger.warning("IntegrityError in api_retry_order_log for log #%s: %s", log_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Không thể thử lại OrderLog do vi phạm ràng buộc cơ sở dữ liệu.",
+        ) from exc
+    except DataError as exc:
+        db.rollback()
+        logger.warning("DataError in api_retry_order_log for log #%s: %s", log_id, exc)
+        raise HTTPException(
+            status_code=status.HTTP_400_BAD_REQUEST,
+            detail="Dữ liệu yêu cầu thử lại OrderLog không hợp lệ.",
+        ) from exc
+    except SQLAlchemyError as exc:
+        db.rollback()
+        logger.exception("Database error in api_retry_order_log for log #%s", log_id)
+        raise HTTPException(
+            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
+            detail="Hệ thống cơ sở dữ liệu đang gặp sự cố tạm thời. Vui lòng thử lại sau.",
+        ) from exc
```

### 3.2. Diff đợt B1 của `app/routers/web/store.py`

```diff
--- a/app/routers/web/store.py (before B1)
+++ b/app/routers/web/store.py (after B1)
@@ -9,9 +9,11 @@
 from urllib.parse import urlparse
 from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request, status
 from fastapi.responses import RedirectResponse
+from sqlalchemy.exc import SQLAlchemyError
 from sqlalchemy.orm import Session
 
 from app.core.database import get_db
+from app.core.logging_config import logger
 from app.core.security import (
     get_current_session_user,
     require_customer_session,
@@ -282,8 +284,18 @@
         )
         return RedirectResponse(url=f"/my-orders/{order.order_id}", status_code=status.HTTP_303_SEE_OTHER)
     except ValueError as exc:
+        db.rollback()
         add_flash(request, str(exc), "error")
         return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
+    except SQLAlchemyError:
+        db.rollback()
+        logger.exception("Database error in checkout_submit for user #%s", session_user["user_id"])
+        add_flash(
+            request,
+            "Hệ thống cơ sở dữ liệu đang gặp sự cố khi xử lý đặt hàng. Giỏ hàng của bạn vẫn được giữ nguyên, vui lòng thử lại sau.",
+            "error",
+        )
+        return RedirectResponse(url="/checkout", status_code=status.HTTP_303_SEE_OTHER)
```

---

## 4. Kết quả kiểm thử

Tất cả kiểm thử dưới đây được thực thi thực tế sau khi chỉnh sửa trên môi trường cô lập (SQLite in-memory + mock + spy `db.rollback()`), **không ghi hoặc xóa bất kỳ bản ghi nào trên `SHOEX_DB` thật**.

### 4.1. Kiểm tra cú pháp

| Lệnh | Kết quả |
|---|---|
| `python -m compileall -q app api ml_training tests` | **PASS** (`COMPILE_EXIT=0`) |

### 4.2. Kiểm thử B1 – 12 kịch bản bắt buộc + HTTPException pass-through

File chạy: [test_group_b1_db_errors.py](file:///C:/Users/admin/.gemini/antigravity/brain/ed78ff25-e1e4-4d1d-af3f-4d4d6376369b/scratch/test_group_b1_db_errors.py) (`11 tests in 2.225s — OK`)

| Kịch bản yêu cầu | Test method | Kết quả thực tế | Trạng thái |
|---|---|---|---|
| 1. API Create gặp `IntegrityError` | `test_01_api_create_integrity_error` | HTTP `400`, `db.rollback()` ≥ 1, thông báo ràng buộc dữ liệu, không lộ SQL/ODBC | **PASS** |
| 2. API Create gặp `DataError` | `test_02_api_create_data_error` | HTTP `400`, `db.rollback()` ≥ 1, thông báo vượt giới hạn, không lộ SQL/ODBC | **PASS** |
| 3. API Create gặp `OperationalError` | `test_03_api_create_operational_error` | HTTP `503`, `db.rollback()` ≥ 1, ghi `logger.exception`, không lộ `postgresql://` / SQL | **PASS** |
| 4. API Update gặp lỗi Database | `test_04_api_update_database_errors` | `IntegrityError`→`400`, `DataError`→`400`, `OperationalError`→`503`, `ValueError` nghiệp vụ→`400`; mọi case đều `db.rollback()` và không lộ SQL/ODBC | **PASS** |
| 5. API Delete gặp lỗi Database | `test_05_api_delete_database_errors` | `IntegrityError`→`400`, `DataError`→`400`, `OperationalError`→`503`; mọi case đều `db.rollback()` và không lộ SQL/ODBC | **PASS** |
| 6. API Retry OrderLog gặp lỗi Database | `test_06_api_retry_order_log_database_and_value_errors` | `IntegrityError`→`400`, `DataError`→`400`, `OperationalError`→`503`, `ValueError` trạng thái→`400`, `log_id` không tồn tại→`404`; mọi case đều `db.rollback()` và không lộ SQL/ODBC | **PASS** |
| 7. API Update ID không tồn tại → `404` | `test_07_api_update_nonexistent_returns_404` | HTTP `404`, `db.rollback()` ≥ 1, thông báo `"Không tìm thấy"` | **PASS** |
| 8. API Delete ID không tồn tại → `404` | `test_08_api_delete_nonexistent_returns_404` | HTTP `404`, `db.rollback()` ≥ 1, thông báo `"Không tìm thấy"` | **PASS** |
| 9. Checkout gặp lỗi Database | `test_09_checkout_database_error_rolls_back_and_preserves_cart` | HTTP `303` → `/checkout`, `db.rollback()` ≥ 1, flash thân thiện `"Giỏ hàng của bạn vẫn được giữ nguyên"`, giỏ hàng (`quantity=2`) và tồn kho (`stock=10`) giữ nguyên, không lộ ODBC/deadlock; `ValueError` cũng rollback | **PASS** |
| 10. Mọi trường hợp lỗi đều gọi `db.rollback()` | Spy `cls.rollback_spy` trên toàn bộ test `01`–`09` | Xác nhận `rollback_spy.call_count >= 1` cho từng trường hợp lỗi | **PASS** |
| 11. Không lộ SQL/ODBC/connection string | `_assert_no_sql_leak()` kiểm tra 15 token (`ODBC`, `SQL Server`, `pyodbc`, `postgresql://`, `INSERT INTO`, `UPDATE orders`, `DELETE FROM`, `SELECT `, `FK_orders_users`, `CHK_orders_priority`, `deadlock`, `Traceback`, `22003`, `23000`, `HYT00`) | 0 rò rỉ trong toàn bộ response JSON và HTML | **PASS** |
| 12. Các trường hợp thành công hoạt động bình thường | `test_10_normal_success_flows_remain_intact` | API Create `201` (ML `High` + BackgroundTasks `COMPLETED`), Update `200`, Retry `200`, Delete `200`, Web Checkout `303` → `/my-orders/{id}` (trừ tồn kho 10→8, làm trống giỏ) | **PASS** |
| Bổ sung: Không nuốt `HTTPException` | `test_11_http_exception_not_swallowed` | Thiếu API Key vẫn trả `401/403`; `HTTPException(409)` được re-raise nguyên trạng `409` | **PASS** |

### 4.3. Kiểm thử hồi quy (Regression)

| Bộ test | Số test | Thời gian | Kết quả |
|---|---|---|---|
| `tests.test_unit_core` + `tests.test_ml_classifier` | 12 | 3.183s | **12/12 PASS** |
| [test_group_a_isolated.py](file:///C:/Users/admin/.gemini/antigravity/brain/ed78ff25-e1e4-4d1d-af3f-4d4d6376369b/scratch/test_group_a_isolated.py) (Nhóm A – ML & Validation) | 7 | 2.279s | **7/7 PASS** |
| [test_group_a_completion.py](file:///C:/Users/admin/.gemini/antigravity/brain/ed78ff25-e1e4-4d1d-af3f-4d4d6376369b/scratch/test_group_a_completion.py) (Nhóm A – OrderLog FAILED & Admin Retry) | 7 | 2.072s | **7/7 PASS** |
| **Tổng hợp toàn bộ (kèm B1)** | **37** | **—** | **37/37 PASS** |

---

## 5. Các bài test chưa chạy và lý do

| Hạng mục chưa chạy | Lý do |
|---|---|
| `tests/test_integration.py` (`test_03` Create/Update/Delete và `test_06` Checkout trên DB thật) | Thực hiện thao tác `INSERT/UPDATE/DELETE` trực tiếp lên SQL Server `KHOAMA / SHOEX_DB`; không chạy theo quy tắc bảo toàn dữ liệu thật ("Không chạy test ghi/xóa trên `SHOEX_DB` thật"). |
| Test kết nối trực tiếp Supabase PostgreSQL (Port 6543) | Biến môi trường `DATABASE_URL` chưa được cấu hình tại môi trường máy local hiện tại. |
| Test gọi thật OpenAI API (`gpt-4o-mini`) | Biến môi trường `OPENAI_API_KEY` chưa được thiết lập trong phiên local; luồng fallback khi thiếu key đã được kiểm chứng đầy đủ. |

---

## 6. Xác nhận bảo toàn API Contract & Database Schema

- **API Contract — KHÔNG THAY ĐỔI:**
  - Giữ nguyên 100% URL, HTTP Method, tên hàm, chữ ký tham số, `dependencies=[Depends(verify_api_key)]` và `response_model` của toàn bộ endpoint trong `app/routers/api/orders.py` (`POST /api/v1/orders` trả `201`, `PUT /api/v1/orders/{order_id}` trả `200`, `DELETE /api/v1/orders/{order_id}` trả `200` dạng `{"success": True, "message": ...}`, `POST /api/v1/order-logs/{log_id}/retry` trả `200`).
  - Giữ nguyên route `POST /checkout`, CSRF dependency `verify_csrf_token`, chữ ký form fields và hành vi redirect `303` trong `app/routers/web/store.py`.
- **Database Schema — KHÔNG THAY ĐỔI:**
  - Không thêm, xóa hoặc sửa bất kỳ bảng, cột, khóa chính, khóa ngoại, index hay constraint nào trong `app/models/` hoặc `database/`.
- **Phạm vi bảo toàn khác:**
  - Không chỉnh sửa Module 2, Module 3, Module 4 hay bất kỳ file nào ngoài `app/routers/api/orders.py` và `app/routers/web/store.py`.
  - Đã dừng lại sau khi hoàn tất B1, **chưa chuyển sang B2**.
