# BÁO CÁO TRIỂN KHAI GROUP B2 – PAGINATION (MODULE 1 – SHOEX)

- **Dự án:** SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI (ITA203)
- **Phạm vi thực hiện:** Group **B2 – Pagination** (theo báo cáo [MODULE_1_GROUP_B_AUDIT.md](file:///E:/CNTT/SHOEX/docs/defense/MODULE_1_GROUP_B_AUDIT.md))
- **Ngày hoàn thành:** 09/12/2026
- **Trạng thái tổng quan:** **PASS** (**47/47** kiểm thử đạt `OK`, `0 FAIL`, `0 ERROR`, biên dịch `compileall` đạt `exit 0`, không ghi/xóa trên `SHOEX_DB` thật)

---

## 1. Các file đã thay đổi

Xác nhận qua `LastWriteTime > 2026-12-09 13:30:00`, chỉ đúng **4 file** trong phạm vi được phép của B2 bị chỉnh sửa / tạo mới:

| STT | File | Loại thay đổi | Số dòng (B2) |
|---|---|---|---|
| 1 | [order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py) | Chỉnh sửa (Service) | +50 / -2 dòng |
| 2 | [orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) | Chỉnh sửa (REST API) | +16 / -5 dòng |
| 3 | [admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) | Chỉnh sửa (Admin Dashboard) | +2 / -2 dòng |
| 4 | [test_pagination_b2.py](file:///E:/CNTT/SHOEX/tests/test_pagination_b2.py) | Tạo mới (Unit/API/SQL Test Suite B2) | +284 dòng |

> **Kiểm tra toàn bộ lời gọi `list_orders` / `list_order_logs` trong dự án:**
> - `app/routers/api/orders.py` (`api_list_orders`): đã cập nhật truyền `limit`, `offset` và gắn `X-Total-Count`.
> - `app/routers/web/admin.py` (`admin_dashboard`): đã cập nhật gọi `limit=6` và `limit=5` trực tiếp ở SQL.
> - `app/routers/web/admin.py` (`admin_orders_page`, `admin_order_logs_page`) và `app/routers/web/store.py` (`my_orders_page`, `my_order_detail_page`): giữ nguyên lời gọi không truyền `limit`, hoạt động tương thích ngược 100%.
> - Không chỉnh sửa `app/routers/web/store.py`, các template HTML, Group B1 hay các hạng mục B.1, B.3, B.5, B.6.

---

## 2. Nội dung thay đổi của từng file

### 2.1. `app/services/order_service.py`
- Bổ sung import `func` từ `sqlalchemy` ([order_service.py:L12](file:///E:/CNTT/SHOEX/app/services/order_service.py#L12)).
- Mở rộng `list_orders(db, priority=None, status=None, user_id=None, limit=None, offset=0)` ([order_service.py:L34-L66](file:///E:/CNTT/SHOEX/app/services/order_service.py#L34-L66)):
  - Thêm bảo vệ đầu vào: từ chối `offset < 0` và `limit < 1` bằng `ValueError`.
  - Chỉ áp dụng `.offset(offset)` khi `offset > 0` và `.limit(limit)` khi `limit is not None` sau `ORDER BY order_id DESC` (tương thích hoàn toàn cả SQL Server `OFFSET ... FETCH NEXT ...` và PostgreSQL/SQLite `LIMIT ... OFFSET ...`).
  - Khi không truyền `limit` và `offset`, hành vi giống hệt trước đây (tương thích ngược với toàn bộ caller cũ).
- Tách truy vấn đếm tổng số bản ghi bằng hàm nhẹ `count_orders(db, priority=None, status=None, user_id=None) -> int` dùng `SELECT COUNT(orders.order_id)` ([order_service.py:L69-L82](file:///E:/CNTT/SHOEX/app/services/order_service.py#L69-L82)).
- Mở rộng tương tự cho `list_order_logs(db, log_status=None, limit=None, offset=0)` và bổ sung `count_order_logs(db, log_status=None) -> int` ([order_service.py:L390-L416](file:///E:/CNTT/SHOEX/app/services/order_service.py#L390-L416)) để phục vụ tối ưu truy vấn Dashboard (`limit=5`).

### 2.2. `app/routers/api/orders.py`
- Bổ sung import `Response` từ `fastapi` ([orders.py:L8](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L8)).
- Cập nhật `api_list_orders` (`GET /api/v1/orders`, [orders.py:L44-L68](file:///E:/CNTT/SHOEX/app/routers/api/orders.py#L44-L68)):
  - Thêm tham số `limit: int = Query(default=50, ge=1, le=200)` và `offset: int = Query(default=0, ge=0)`.
  - Truy vấn tổng số bản ghi theo bộ lọc qua `order_service.count_orders(db, priority=priority, status=status_filter)` và gắn vào HTTP Header `X-Total-Count`.
  - Gọi `order_service.list_orders(db, priority=priority, status=status_filter, limit=limit, offset=offset)`.
  - Giữ nguyên URL `/api/v1/orders`, `dependencies=[Depends(verify_api_key)]` và `response_model=list[OrderResponse]`.
  - Giữ nguyên hoàn toàn các endpoint của Group B1 (`api_create_order`, `api_update_order`, `api_delete_order`, `api_retry_order_log`).

### 2.3. `app/routers/web/admin.py`
- Tại `admin_dashboard` (`GET /admin`, [admin.py:L60-L61](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L60-L61)):
  - Thay `order_service.list_orders(db)[:6]` thành `order_service.list_orders(db, limit=6)`.
  - Thay `order_service.list_order_logs(db)[:5]` thành `order_service.list_order_logs(db, limit=5)`.
  - Cắt giới hạn ngay tại tầng SQL thay vì nạp toàn bộ bảng `orders` và `order_logs` vào RAM rồi mới cắt lát trên Python; giao diện và dữ liệu hiển thị giữ nguyên 100%.

### 2.4. `tests/test_pagination_b2.py`
- Tạo bộ test độc lập chạy trên SQLite in-memory (`StaticPool`) gồm 10 bài test bao phủ toàn bộ 10 kịch bản bắt buộc (kèm SQLAlchemy `before_cursor_execute` event listener xác minh truy vấn Dashboard thực sự sinh `LIMIT 6` và `LIMIT 5` ở tầng SQL).

---

## 3. Git Diff đầy đủ (chính xác các thay đổi trong B2)

> **Lưu ý về trạng thái Git:** `app/services/order_service.py` là file tracked (khi chạy `git diff -- app/services/order_service.py` sẽ hiển thị gộp cả các thay đổi từ Nhóm A trước đó). Hai file `app/routers/api/orders.py` và `app/routers/web/admin.py` đang ở trạng thái untracked (`??`), và `tests/test_pagination_b2.py` là file mới. Dưới đây là unified diff **chính xác từng dòng thay đổi của riêng đợt B2**.

### 3.1. `app/services/order_service.py`

```diff
--- a/app/services/order_service.py (before B2)
+++ b/app/services/order_service.py (after B2)
@@ -9,7 +9,7 @@
 
 from decimal import Decimal
 from fastapi import BackgroundTasks
-from sqlalchemy import select, update
+from sqlalchemy import func, select, update
 from sqlalchemy.orm import Session, selectinload
 
 from app.ai.ml_classifier import predict_order_priority
@@ -36,7 +36,14 @@
     priority: str | None = None,
     status: str | None = None,
     user_id: int | None = None,
+    limit: int | None = None,
+    offset: int = 0,
 ) -> list[Order]:
+    if offset < 0:
+        raise ValueError("Giá trị offset không được là số âm.")
+    if limit is not None and limit < 1:
+        raise ValueError("Giá trị limit phải lớn hơn hoặc bằng 1.")
+
     stmt = (
         select(Order)
         .options(
@@ -52,9 +59,29 @@
         stmt = stmt.where(Order.user_id == user_id)
 
     stmt = stmt.order_by(Order.order_id.desc())
+    if offset > 0:
+        stmt = stmt.offset(offset)
+    if limit is not None:
+        stmt = stmt.limit(limit)
     return list(db.scalars(stmt).unique().all())
 
 
+def count_orders(
+    db: Session,
+    priority: str | None = None,
+    status: str | None = None,
+    user_id: int | None = None,
+) -> int:
+    stmt = select(func.count(Order.order_id))
+    if priority and priority in {"High", "Medium", "Low"}:
+        stmt = stmt.where(Order.priority == priority)
+    if status and status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
+        stmt = stmt.where(Order.status == status)
+    if user_id is not None:
+        stmt = stmt.where(Order.user_id == user_id)
+    return int(db.scalar(stmt) or 0)
+
+
 def get_order_by_id(db: Session, order_id: int) -> Order | None:
@@ -360,13 +387,34 @@
     db.commit()
 
 
-def list_order_logs(db: Session, log_status: str | None = None) -> list[OrderLog]:
+def list_order_logs(
+    db: Session,
+    log_status: str | None = None,
+    limit: int | None = None,
+    offset: int = 0,
+) -> list[OrderLog]:
+    if offset < 0:
+        raise ValueError("Giá trị offset không được là số âm.")
+    if limit is not None and limit < 1:
+        raise ValueError("Giá trị limit phải lớn hơn hoặc bằng 1.")
+
     stmt = select(OrderLog).options(selectinload(OrderLog.order))
     if log_status and log_status in {"PENDING", "PROCESSING", "COMPLETED", "FAILED"}:
         stmt = stmt.where(OrderLog.log_status == log_status)
     stmt = stmt.order_by(OrderLog.log_id.desc())
+    if offset > 0:
+        stmt = stmt.offset(offset)
+    if limit is not None:
+        stmt = stmt.limit(limit)
     return list(db.scalars(stmt).all())
 
 
+def count_order_logs(db: Session, log_status: str | None = None) -> int:
+    stmt = select(func.count(OrderLog.log_id))
+    if log_status and log_status in {"PENDING", "PROCESSING", "COMPLETED", "FAILED"}:
+        stmt = stmt.where(OrderLog.log_status == log_status)
+    return int(db.scalar(stmt) or 0)
+
+
 def retry_order_log(
```

### 3.2. `app/routers/api/orders.py`

```diff
--- a/app/routers/api/orders.py (before B2)
+++ b/app/routers/api/orders.py (after B2)
@@ -5,7 +5,7 @@
 from __future__ import annotations
 
 import anyio
-from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
+from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
 from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
 from sqlalchemy.orm import Session
 
@@ -44,15 +44,26 @@
 @router.get(
     "/orders",
     response_model=list[OrderResponse],
-    summary="Danh sách đơn hàng (Hỗ trợ lọc theo priority và status)",
+    summary="Danh sách đơn hàng (Hỗ trợ lọc theo priority, status và phân trang limit/offset)",
     dependencies=[Depends(verify_api_key)],
 )
 def api_list_orders(
+    response: Response,
     priority: str | None = Query(default=None, description="High | Medium | Low"),
     status_filter: str | None = Query(default=None, alias="status", description="Pending | Confirmed | Shipping | Completed | Cancelled"),
+    limit: int = Query(default=50, ge=1, le=200, description="Số bản ghi tối đa mỗi trang (1 - 200)"),
+    offset: int = Query(default=0, ge=0, description="Vị trí bắt đầu phân trang (>= 0)"),
     db: Session = Depends(get_db),
 ):
-    return order_service.list_orders(db, priority=priority, status=status_filter)
+    total_count = order_service.count_orders(db, priority=priority, status=status_filter)
+    response.headers["X-Total-Count"] = str(total_count)
+    return order_service.list_orders(
+        db,
+        priority=priority,
+        status=status_filter,
+        limit=limit,
+        offset=offset,
+    )
```

### 3.3. `app/routers/web/admin.py`

```diff
--- a/app/routers/web/admin.py (before B2)
+++ b/app/routers/web/admin.py (after B2)
@@ -57,8 +57,8 @@
     db: Session = Depends(get_db),
 ):
     metrics = dashboard_service.get_dashboard_metrics(db)
-    recent_orders = order_service.list_orders(db)[:6]
-    recent_logs = order_service.list_order_logs(db)[:5]
+    recent_orders = order_service.list_orders(db, limit=6)
+    recent_logs = order_service.list_order_logs(db, limit=5)
     ml_report = {}
```

### 3.4. `tests/test_pagination_b2.py`
- File mới tạo tại [test_pagination_b2.py](file:///E:/CNTT/SHOEX/tests/test_pagination_b2.py) (284 dòng, kiểm thử 10 kịch bản bắt buộc trên SQLite in-memory).

---

## 4. Kết quả từng test

### 4.1. Kiểm tra biên dịch cú pháp
- `python -m compileall -q app api ml_training tests` → **PASS** (`COMPILE_EXIT=0`).

### 4.2. Kết quả 10 bài test bắt buộc của Group B2 (`python -m unittest tests.test_pagination_b2 -v`)

| STT | Kịch bản bắt buộc | Test method | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| 1 | API mặc định `limit = 50` | `test_01_api_default_limit_50` | Trả đúng `50/65` bản ghi (mới nhất trước, `order_id DESC`), JSON dạng `list`, header `X-Total-Count: 65` | **PASS** |
| 2 | API `limit = 10` | `test_02_api_limit_10` | Trả đúng `10` bản ghi, `X-Total-Count: 65` | **PASS** |
| 3 | API `offset = 10` | `test_03_api_offset_10_and_tail_page` | Trang 1 (`offset=0`) và trang 2 (`offset=10`) không trùng bản ghi, `p1[-1].order_id > p2[0].order_id`, trang cuối (`offset=60`) trả đủ `5` bản ghi còn lại | **PASS** |
| 4 | API `limit > 200` bị từ chối | `test_04_api_limit_over_200_rejected` | `limit=201`, `500`, `10000` đều trả HTTP `422` | **PASS** |
| 5 | API `limit = 0` bị từ chối | `test_05_api_limit_zero_or_negative_rejected` | `limit=0`, `-1`, `-50` đều trả HTTP `422` | **PASS** |
| 6 | API `offset` âm bị từ chối | `test_06_api_negative_offset_rejected` | `offset=-1`, `-10`, `-999` đều trả HTTP `422` | **PASS** |
| 7 | Tổng số đơn hàng chính xác | `test_07_total_count_accurate_unfiltered_and_filtered` | `X-Total-Count`, `count_orders()` và `count_order_logs()` khớp 100% cả khi không lọc (`65` đơn / `12` log) lẫn khi lọc (`priority=High`, `priority=Medium&status=Completed`, `log_status=COMPLETED`) | **PASS** |
| 8 | Service không truyền `limit` vẫn tương thích | `test_08_service_backward_compatible_without_limit` | `list_orders(db)` trả đủ `65` đơn, `list_order_logs(db)` trả đủ `12` log; kiểm tra thêm guard `ValueError` khi truyền `offset < 0` hoặc `limit < 1` trực tiếp | **PASS** |
| 9 | Dashboard chỉ truy vấn số lượng dữ liệu cần thiết | `test_09_admin_dashboard_queries_only_needed_rows` | `GET /admin` trả `200`; spy xác nhận gọi `list_orders(db, limit=6)` và `list_order_logs(db, limit=5)`; SQL event listener xác nhận câu SQL thực thi có `LIMIT` với tham số `6` và `5` | **PASS** |
| 10 | Các chức năng cũ không bị lỗi | `test_10_existing_features_unaffected` | `/admin/orders` (có và không lọc), `/admin/order-logs`, `GET /api/v1/orders/{id}`, `GET /api/v1/order-logs`, cùng vòng đời `POST → PUT → DELETE /api/v1/orders` đều hoạt động bình thường | **PASS** |

### 4.3. Kiểm thử hồi quy toàn hệ thống

| Bộ test | Số test | Thời gian | Kết quả |
|---|---|---|---|
| `tests.test_pagination_b2` (Group B2) | 10 | 6.402s | **10 PASS / 0 FAIL** |
| `tests.test_unit_core` + `tests.test_ml_classifier` | 12 | 2.332s | **12 PASS / 0 FAIL** |
| `test_group_b1_db_errors.py` (Group B1) | 11 | 2.050s | **11 PASS / 0 FAIL** |
| `test_group_a_isolated.py` (Group A – ML & Validation) | 7 | 2.055s | **7 PASS / 0 FAIL** |
| `test_group_a_completion.py` (Group A – OrderLog FAILED & Admin Retry) | 7 | 1.886s | **7 PASS / 0 FAIL** |

---

## 5. Tổng số test PASS / FAIL

- **Tổng số bài test đã thực thi:** **47**
- **PASS:** **47**
- **FAIL:** **0**
- **ERROR:** **0**

---

## 6. Xác nhận Database không bị thay đổi

- **KHÔNG có bất kỳ thay đổi nào đối với cấu trúc Database hoặc dữ liệu thật:**
  - Không chỉnh sửa bất kỳ file model nào trong `app/models/` hoặc file SQL trong `database/`.
  - Không tạo migration.
  - Không chạy bất kỳ thao tác `INSERT`, `UPDATE`, `DELETE` nào lên `SHOEX_DB` (SQL Server `KHOAMA`); toàn bộ kiểm thử B2 và hồi quy chạy cô lập trên SQLite in-memory (`sqlite:///:memory:`).

---

## 7. Xác nhận API Contract không bị thay đổi

- **URL giữ nguyên:** `GET /api/v1/orders` (không đổi path, không đổi method, giữ nguyên `X-API-Key`).
- **Cấu trúc JSON Response giữ nguyên:** vẫn trả về mảng JSON `list[OrderResponse]` với cùng schema trường dữ liệu.
- **Tương thích client cũ:** Tham số `limit` (mặc định `50`, hợp lệ `1..200`) và `offset` (mặc định `0`, `>= 0`) là tùy chọn; tổng số bản ghi được trả bổ sung qua HTTP Response Header `X-Total-Count` mà không phá vỡ cấu trúc body JSON.
- **Không đổi tên hàm/API hiện có** và **không thay đổi** bất kỳ hành vi nào của Group B1 hoặc logic checkout.

---

## 8. Những vấn đề chưa xử lý được / Ghi chú ngoài phạm vi B2

| Hạng mục | Trạng thái & Lý do |
|---|---|
| Phân trang giao diện (UI Pagination bar) cho `/admin/orders` và `/admin/order-logs` | Chưa thêm để tuân thủ phạm vi B2 (không chỉnh sửa template HTML `orders.html`/`order_logs.html` khi chưa được yêu cầu, và giữ nguyên tính năng lọc/tìm kiếm bảng hiện tại). Tầng service `list_orders(..., limit, offset)` và `count_orders(...)` đã sẵn sàng nếu cần bổ sung UI sau. |
| Phân trang cho `GET /api/v1/order-logs` | Giữ nguyên trong đợt này vì yêu cầu B2 mục 3.B chỉ định riêng `GET /api/v1/orders`; tuy nhiên tầng service `list_order_logs` và `count_order_logs` đã hỗ trợ sẵn `limit`/`offset`. |
| Kiểm thử trực tiếp truy vấn `OFFSET ... FETCH NEXT` trên SQL Server thật (`SHOEX_DB`) và Supabase PostgreSQL | Chưa chạy ghi/đọc tích hợp trên DB thật trong phiên này do quy tắc bảo vệ dữ liệu thật và `DATABASE_URL` Supabase chưa cấu hình ở máy local; cú pháp SQLAlchemy `.order_by(...).offset(...).limit(...)` tuân chuẩn tương thích đa hệ quản trị (SQL Server 2012+, PostgreSQL, SQLite). |
| Các hạng mục B.1 (Filter `Literal`), B.3 (`Path(gt=0)`), B.5 (`OrderLog` sort `log_id`), B.6 (Race condition) | Giữ nguyên chưa triển khai theo đúng quy tắc phạm vi "Không sửa B1, B3, B4, B5, B6 hoặc các module khác". |
