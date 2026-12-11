# GROUP B2 – PAGINATION: BÁO CÁO HOÀN THIỆN & BÀN GIAO (SHOEX – ITA203)

- **Dự án:** SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI (ITA203)
- **Phạm vi:** Group **B2 – Pagination** (Module 1 – Quản lý Đơn hàng)
- **Tài liệu đối chiếu:** [MODULE_1_GROUP_B_AUDIT.md](file:///E:/CNTT/SHOEX/docs/defense/MODULE_1_GROUP_B_AUDIT.md)
- **Thời điểm hoàn thành:** `2026-12-10 22:30 (+07:00)`
- **Trạng thái bàn giao:** **PASS**

---

## 1. Executive Summary

Group **B2 – Pagination** đã được kiểm tra lại toàn diện từ source code thực tế, triển khai tối ưu phân trang ở tầng **Service**, **REST API** và **Admin Dashboard**, đồng thời kiểm thử chặt chẽ bằng bộ kiểm thử tự động độc lập trên SQLite in-memory (kèm kiểm tra biên dịch SQL cho cả 3 dialect: SQL Server `mssql`, PostgreSQL `postgresql`, SQLite `sqlite`).

**Kết quả nổi bật:**
- **Phạm vi tuyệt đối sạch:** Chỉ chỉnh sửa đúng **3 file production** ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py), [orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py), [admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)) và thêm **1 file test** ([test_pagination_b2.py](file:///E:/CNTT/SHOEX/tests/test_pagination_b2.py)). Không chạm Group B1, không đụng B3/B4/B5/B6, không sửa Checkout/Cart/Database Schema.
- **Kiểm thử đạt 100%:** **48 PASS / 0 FAIL / 0 ERROR / 6 SKIP** (toàn bộ 11 kịch bản bắt buộc B2 + 37 test hồi quy trải khắp Auth, Authz, Cart, Checkout, Order Tracking, Order CRUD, ML `.pkl`, OrderLogs, BackgroundTasks, Group B1 và Group A).
- **Bảo toàn dữ liệu thật:** Không có bất kỳ thao tác ghi hoặc xóa nào lên `SHOEX_DB` (SQL Server `KHOAMA`). Không commit/push Git tự động.

---

## 2. Initial Audit (Source ban đầu & Đối chiếu Audit)

Trước khi triển khai và trong bước đối chiếu lại toàn bộ source code thực tế:

1. **Tầng Service ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py)):**
   - Ban đầu `list_orders(db, priority, status, user_id)` và `list_order_logs(db, log_status)` không có tham số `limit` / `offset`, luôn gọi `.all()` tải toàn bộ bảng `orders` (cùng `selectinload(Order.details)` và `selectinload(Order.logs)`) và bảng `order_logs` vào RAM.
   - Chưa có hàm đếm nhẹ `count_orders(...)` / `count_order_logs(...)` dùng `SELECT COUNT(...)`.
2. **Tầng REST API ([orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py)):**
   - Endpoint `GET /api/v1/orders` chưa hỗ trợ query parameters `limit` và `offset`, chưa giới hạn số bản ghi trả về mỗi request và chưa có header `X-Total-Count`.
3. **Tầng Admin Dashboard ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)):**
   - Ban đầu dòng 60–61 thực hiện cắt lát trên Python sau khi tải toàn bộ bảng:
     ```python
     recent_orders = order_service.list_orders(db)[:6]
     recent_logs = order_service.list_order_logs(db)[:5]
     ```
   - Trong khi `dashboard_service.get_dashboard_metrics(db)` đã sử dụng các câu truy vấn tổng hợp `SELECT COUNT(...)` và `SUM(...)` tối ưu sẵn.
4. **Kiểm tra toàn bộ lời gọi chéo (`list_orders` / `list_order_logs`):**
   - `app/routers/api/orders.py:50` (`api_list_orders`)
   - `app/routers/api/orders.py:236` (`api_list_order_logs`)
   - `app/routers/web/admin.py:60-61` (`admin_dashboard`)
   - `app/routers/web/admin.py:90` (`admin_orders_page`)
   - `app/routers/web/admin.py:214` (`admin_order_logs_page`)
   - `app/routers/web/store.py:305, 351` (`my_orders_page`, `my_order_detail_page`)

---

## 3. Issues Found (Phân loại mức độ nghiêm trọng)

| ID | Vấn đề phát hiện | Vị trí | Mức độ | Thuộc phạm vi B2? |
|---|---|---|---|---|
| B2-01 | `GET /api/v1/orders` trả toàn bộ bảng `orders` + `details` + `logs` không giới hạn, dễ quá tải RAM và timeout trên Vercel Serverless | `app/routers/api/orders.py`, `app/services/order_service.py` | **MEDIUM** | **Có — Đã sửa** |
| B2-02 | `admin_dashboard` tải toàn bộ `orders` và `order_logs` vào RAM rồi mới cắt `[:6]` và `[:5]` bằng Python | `app/routers/web/admin.py:60-61` | **MEDIUM** | **Có — Đã sửa** |
| B2-03 | Thiếu hàm `SELECT COUNT(*)` tách biệt để tính tổng số đơn hàng phục vụ phân trang (`X-Total-Count`) | `app/services/order_service.py` | **LOW** | **Có — Đã sửa** |
| OUT-01 | `priority`/`status` filter sai trên API vẫn bị bỏ qua âm thầm thay vì trả `422` (B.1) | `app/routers/api/orders.py` | **MEDIUM** | Không — Chờ giai đoạn sau |
| OUT-02 | Path params `order_id` / `log_id` chưa có `Path(..., gt=0)` (B.3) | `app/routers/api/orders.py` | **LOW** | Không — Chờ B3 |
| OUT-03 | Relationship `Order.logs` đang `order_by=desc(created_at)` thay vì `desc(log_id)` (B.5) | `app/models/order.py:59` | **LOW** | Không — Chờ B5 |
| OUT-04 | Race condition khi hai request đồng thời chuyển đơn thành `High` (B.6) | `app/services/order_service.py` | **MEDIUM** | Không — Chờ B6 |

---

## 4. Root Cause Analysis

1. **Thiếu `LIMIT` / `OFFSET` tại tầng truy vấn ORM:** `list_orders` và `list_order_logs` chỉ thiết kế ở mức MVP không có tham số phân trang, dẫn đến mọi caller (kể cả trang Dashboard chỉ cần 6 đơn hàng và 5 log mới nhất) đều kéo toàn bộ dữ liệu + quan hệ con (`selectinload`) về Python.
2. **Thiếu ràng buộc kích thước trang ở REST API:** Nếu không giới hạn `limit` (1–200) và `offset >= 0` bằng `Query(...)`, client có thể gửi yêu cầu tải dữ liệu không giới hạn hoặc tham số âm gây lỗi không kiểm soát.
3. **Nhu cầu tương thích ngược tuyệt đối:** Vì `admin_orders_page`, `admin_order_logs_page`, `my_orders_page` và `my_order_detail_page` đều gọi `list_orders(...)` không truyền `limit`, mọi nâng cấp phải để `limit: int | None = None, offset: int = 0` để giữ nguyên 100% hành vi mặc định khi không truyền tham số.

---

## 5. Implementation Details & Code Review (BƯỚC 8)

### 5.1. Chi tiết triển khai
1. **`app/services/order_service.py`:**
   - Thêm import `func` từ `sqlalchemy`.
   - Cập nhật `list_orders(db, priority=None, status=None, user_id=None, limit=None, offset=0)`:
     - Guard đầu vào: từ chối `offset < 0` và `limit < 1` bằng `ValueError`.
     - Giữ nguyên hoàn toàn bộ lọc `priority`, `status`, `user_id` và sắp xếp `Order.order_id.desc()`.
     - Chỉ gắn `.offset(offset)` khi `offset > 0` và `.limit(limit)` khi `limit is not None`.
   - Thêm `count_orders(db, priority=None, status=None, user_id=None) -> int` dùng `select(func.count(Order.order_id))` với đúng cùng điều kiện lọc.
   - Cập nhật tương tự cho `list_order_logs(db, log_status=None, limit=None, offset=0)` và thêm `count_order_logs(db, log_status=None) -> int`.
2. **`app/routers/api/orders.py`:**
   - Import `Response` từ `fastapi`.
   - Tại `api_list_orders` (`GET /api/v1/orders`): thêm `response: Response`, `limit: int = Query(default=50, ge=1, le=200)`, `offset: int = Query(default=0, ge=0)`.
   - Gắn `response.headers["X-Total-Count"] = str(total_count)` từ `order_service.count_orders(...)` và trả `list[OrderResponse]` từ `order_service.list_orders(..., limit=limit, offset=offset)`.
3. **`app/routers/web/admin.py`:**
   - Tại `admin_dashboard`: đổi `order_service.list_orders(db)[:6]` → `order_service.list_orders(db, limit=6)` và `order_service.list_order_logs(db)[:5]` → `order_service.list_order_logs(db, limit=5)`.
4. **Backup an toàn trước khi mở rộng kiểm thử (BƯỚC 3):**
   - Lưu bản sao checkpoint tại `C:\Users\admin\.gemini\antigravity\brain\ed78ff25-e1e4-4d1d-af3f-4d4d6376369b\scratch\backup_before_b2_final\`.

### 5.2. Kết quả tự Code Review (BƯỚC 8)
- **Code thừa / import không sử dụng:** Kiểm tra bằng AST trên cả 3 file production → `unused_imports: {}` (0 import thừa, 0 lỗi cú pháp).
- **Lỗi logic / xử lý exception:** Service validate `offset < 0` và `limit < 1`; FastAPI validate `ge=1, le=200` và `ge=0` trả HTTP `422` trước khi chạm DB.
- **SQL Injection:** Toàn bộ điều kiện lọc, `LIMIT`, `OFFSET` sử dụng SQLAlchemy parameterized bind parameters — 0 nối chuỗi SQL.
- **Lộ dữ liệu nhạy cảm:** Không hard-code key/mật khẩu/connection string; giữ nguyên `verify_api_key` và `require_admin_session`.
- **Phạm vi:** Không sửa Group B1, không sửa `store.py`, không sửa model/schema/template.

---

## 6. Files Changed

| STT | File | Vai trò | Thay đổi (B2) |
|---|---|---|---|
| 1 | [order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py) | Service layer (`list_orders`, `count_orders`, `list_order_logs`, `count_order_logs`) | +50 / -2 dòng |
| 2 | [orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) | REST API `GET /api/v1/orders` (`limit`, `offset`, `X-Total-Count`) | +16 / -5 dòng |
| 3 | [admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) | Admin Dashboard (`limit=6`, `limit=5`) | +2 / -2 dòng |
| 4 | [test_pagination_b2.py](file:///E:/CNTT/SHOEX/tests/test_pagination_b2.py) | Bộ kiểm thử tự động B2 (11 test, SQLite in-memory) | File mới (507 dòng) |

---

## 7. Full Git Diff & Git Status

### 7.1. Git Status (trước và sau đợt xác minh cuối B2)

Trạng thái `git status --short` **trước** và **sau** hoàn toàn khớp nhau (chỉ có 4 file B2 ở mục 6 cùng các thay đổi đã tồn tại từ các giai đoạn trước B2; không xóa file untracked, không reset/commit):

```text
 D DEVELOPMENT_ROADMAP.md
 D PROJECT_STATUS.md
 M README.md
 D SHOEX_DATABASE_DESIGN.md
 D SHOEX_DATABASE_PLAN.md
 D SHOEX_DATABASE_REVIEW.md
 D SHOEX_DATABASE_SCHEMA.sql
 D SHOEX_DATABASE_SQLSERVER_DEV.sql
 D SHOEX_DATABASE_TEST.sql
 D SHOEX_DATABASE_TEST_REPORT.md
 D SHOEX_IMPLEMENTATION_ROADMAP.md
 D SHOEX_PROJECT_OVERVIEW.md
 D SHOEX_Presentation_Canva_Import.pptx
 D SHOEX_SAMPLE_DATA_SQLSERVER.sql
 D SHOEX_SYSTEM_ARCHITECTURE.md
 D SHOEX_UI_UX_REDESIGN_REPORT.md
 D TASK_TRACKER.md
 D TECHNICAL_DECISIONS.md
 D TEST_REPORT.md
 M app/ai/artifacts/priority_model.pkl
 M app/ai/artifacts/tfidf_vectorizer.pkl
 M app/ai/openai_mailer.py
 M app/core/config.py
 M app/core/database.py
 M app/core/security.py
 M app/main.py
 M app/routers/__init__.py
 D app/routers/api_orders.py
 D app/routers/api_products.py
 D app/routers/web_admin.py
 D app/routers/web_auth.py
 D app/routers/web_helpers.py
 D app/routers/web_store.py
 M app/schemas/order_schema.py
 M app/services/auth_service.py
 M app/services/order_service.py
 M app/services/product_service.py
 M app/static/css/admin.css
 M app/static/css/store.css
 M app/static/js/main.js
 M app/tasks/order_background.py
 M app/templates/admin/categories.html
 M app/templates/admin/dashboard.html
 M app/templates/admin/order_logs.html
 M app/templates/admin/orders.html
 M app/templates/admin/products.html
 M app/templates/layouts/base_store.html
 M app/templates/store/cart.html
 M app/templates/store/checkout.html
 M app/templates/store/order_tracking.html
 M app/templates/store/product_list.html
 M ml_training/dataset/shoe_orders_training.csv
 M ml_training/evaluation_report.json
 M ml_training/train_priority_model.py
 M requirements.txt
 M tests/test_integration.py
 M tests/test_ml_classifier.py
?? app/routers/api/
?? app/routers/web/
?? app/templates/error.html
?? database/
?? docs/
?? tests/test_pagination_b2.py
?? tests/test_unit_core.py
```

### 7.2. Unified Diff chính xác của riêng Group B2

> **Phân biệt thay đổi cũ và mới:** `app/services/order_service.py` đã có thay đổi từ Nhóm A (validation, `reclassify_priority`, tái sử dụng `OrderLog FAILED`); `app/routers/api/orders.py` và `app/routers/web/admin.py` đang untracked (`??`) và đã chứa thay đổi từ Nhóm A & B1. Dưới đây là đúng các hunk thuộc **Group B2**.

#### A. `app/services/order_service.py`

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

#### B. `app/routers/api/orders.py`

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

#### C. `app/routers/web/admin.py`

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

---

## 8. Test Results (Phân biệt rõ kiểm thử cô lập vs tích hợp thật)

### 8.1. Các lệnh đã thực thi thực tế

| Lệnh đã chạy | Môi trường | Kết quả |
|---|---|---|
| `python -m compileall -q app api ml_training tests` | Local Python 3.14.2 | **PASS** (`exit 0`) |
| `python -m unittest tests.test_pagination_b2 -v` | SQLite in-memory (`StaticPool`) + FastAPI `TestClient` | **11/11 PASS** (`4.332s`) |
| `python -m unittest tests.test_unit_core tests.test_ml_classifier -v` | Unit + Real `.pkl` artifacts + Mocked OpenAI | **12/12 PASS** (`13.072s`) |
| `python ...\scratch\test_group_b1_db_errors.py -v` | SQLite in-memory + SQLAlchemy exception mocks | **11/11 PASS** (`4.008s`) |
| `python ...\scratch\test_group_a_isolated.py -v` | SQLite in-memory + Real `.pkl` + BackgroundTasks | **7/7 PASS** (`4.056s`) |
| `python ...\scratch\test_group_a_completion.py -v` | SQLite in-memory + Real `.pkl` + BackgroundTasks | **7/7 PASS** (`3.582s`) |
| SQLAlchemy multi-dialect compile check (`mssql`, `postgresql`, `sqlite`) | Offline SQLAlchemy Dialect Compiler | **PASS** (12/12 câu SQL hợp lệ) |
| AST unused import & syntax audit trên 3 file production | Offline Python AST | **PASS** (`unused_imports: {}`) |

### 8.2. Tổng hợp số lượng Test

| Trạng thái | Số lượng | Chi tiết |
|---|---:|---|
| **PASS** | **48** | 11 (B2) + 12 (Core & ML) + 11 (B1) + 7 (Group A) + 7 (Group A Completion) |
| **FAIL** | **0** | Không có bài test nào thất bại |
| **SKIP** | **6** | `tests/test_integration.py` (không chạy ghi/xóa trên SQL Server `SHOEX_DB` thật theo quy tắc bảo vệ dữ liệu) |

### 8.3. Chi tiết 11 kịch bản bắt buộc B2 (`tests/test_pagination_b2.py`)

| STT | Kịch bản bắt buộc | Test method | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| 1 | API mặc định `limit = 50` | `test_01_api_default_limit_50` | Trả `50/65` bản ghi, thứ tự `order_id DESC`, JSON là `list`, `X-Total-Count: 65` | **PASS** |
| 2 | API `limit = 10` | `test_02_api_limit_10` | Trả đúng `10` bản ghi, `X-Total-Count: 65` | **PASS** |
| 3 | API `offset = 10` | `test_03_api_offset_10_and_tail_page` | Trang 1 (`offset=0`) & trang 2 (`offset=10`) không trùng bản ghi, `p1[-1].order_id > p2[0].order_id`, trang cuối (`offset=60`) trả `5` bản ghi | **PASS** |
| 4 | API `limit > 200` bị từ chối | `test_04_api_limit_over_200_rejected` | `limit=201`, `500`, `10000` trả HTTP `422` | **PASS** |
| 5 | API `limit = 0` bị từ chối | `test_05_api_limit_zero_or_negative_rejected` | `limit=0`, `-1`, `-50` trả HTTP `422` | **PASS** |
| 6 | API `offset` âm bị từ chối | `test_06_api_negative_offset_rejected` | `offset=-1`, `-10`, `-999` trả HTTP `422` | **PASS** |
| 7 | Tổng số đơn hàng chính xác | `test_07_total_count_accurate_unfiltered_and_filtered` | `X-Total-Count`, `count_orders()` và `count_order_logs()` khớp 100% cả không lọc lẫn có lọc | **PASS** |
| 8 | Service không truyền `limit` vẫn tương thích | `test_08_service_backward_compatible_without_limit` | `list_orders(db)` trả đủ `65`, `list_order_logs(db)` trả đủ `12`; guard `ValueError` cho `offset < 0` / `limit < 1` | **PASS** |
| 9 | Dashboard chỉ truy vấn lượng dữ liệu cần thiết | `test_09_admin_dashboard_queries_only_needed_rows` | `GET /admin` trả `200`; spy xác nhận `limit=6` & `limit=5`; SQL event listener xác nhận câu SQL thực thi có `LIMIT` tham số `6` và `5` | **PASS** |
| 10 | Bộ lọc `priority` và `status` vẫn hoạt động | `test_10_priority_and_status_filters_with_pagination` | Lọc `priority=High`, `status=Completed`, và kết hợp `priority=Medium&status=Completed&limit=2&offset=0/2`: mọi bản ghi trả về khớp 100%, không lặp trang, `X-Total-Count` chính xác | **PASS** |
| 11 | Các chức năng cũ không bị lỗi | `test_11_existing_features_and_full_regression` | Kiểm tra đầy đủ Auth, Authz (`401` API / `303` anon / `403` customer vào `/admin`), Cart → Checkout → ML → BackgroundTasks → OrderLog `COMPLETED` → `/my-orders/{id}`, Admin Orders/Logs, CRUD, Multi-Dialect SQL | **PASS** |

> **Ghi nhận quá trình tự khắc phục (BƯỚC 6):** Trong lần chạy đầu sau khi mở rộng `test_11`, assertion kiểm tra khách hàng thường truy cập `/admin` mong đợi `303` nhưng thực tế hệ thống trả `403 Forbidden` đúng chuẩn bảo mật của `require_admin_session` ([security.py:L154-L158](file:///E:/CNTT/SHOEX/app/core/security.py#L154-L158)). Đã hiệu chỉnh assertion trong `test_11` khớp `403` và chạy lại toàn bộ 11/11 test đạt `OK`.

---

## 9. Regression Results (BƯỚC 7)

| Hạng mục hồi quy | Nguồn kiểm chứng | Kết quả |
|---|---|---|
| **Authentication** (API Key `X-API-Key`, login/session, PBKDF2 hashing) | `test_pagination_b2::test_11`, `test_unit_core` | **PASS** |
| **Authorization** (Admin-only `/admin` trả `303` khi chưa login, `403` khi role `customer`) | `test_pagination_b2::test_11` | **PASS** |
| **Order CRUD** (`POST 201`, `GET 200/404`, `PUT 200`, `DELETE 200`, Group B1 error handling) | `test_pagination_b2::test_11`, `test_group_b1_db_errors.py` | **PASS** |
| **ML Priority Classification** (`.pkl` load, High/Medium/Low, không leakage sản phẩm, nút ML reclassify) | `tests.test_ml_classifier`, `test_group_a_isolated.py` | **PASS** |
| **OrderLogs & BackgroundTasks** (Tạo `PENDING` → `COMPLETED`, tái sử dụng `FAILED`, chống chạy trùng, Retry) | `test_group_a_completion.py`, `test_pagination_b2::test_11` | **PASS** |
| **Checkout & Cart** (Thêm giỏ, thanh toán, trừ tồn kho nguyên tử 10→8, rollback khi lỗi DB giữ nguyên giỏ) | `test_pagination_b2::test_11`, `test_group_b1_db_errors.py` | **PASS** |
| **Order Tracking (`/my-orders`)** (Gọi `list_orders(db, user_id=...)` tương thích ngược) | `test_pagination_b2::test_11` | **PASS** |
| **Admin Dashboard & Admin Orders/Logs** (`GET /admin`, `/admin/orders`, `/admin/orders?priority=High`, `/admin/order-logs`) | `test_pagination_b2::test_09`, `test_11` | **PASS** |
| **Database URL normalization & Vercel config** | `tests.test_unit_core` | **PASS** |

---

## 10. API Compatibility

- **URL giữ nguyên:** `GET /api/v1/orders` (không đổi path, không đổi method, giữ nguyên `X-API-Key`).
- **JSON Response Body giữ nguyên:** Mảng `list[OrderResponse]` với đúng cấu trúc trường như trước.
- **Tham số mới hoàn toàn tương thích ngược:** `limit` (default `50`, `1..200`) và `offset` (default `0`, `>= 0`) đều tùy chọn; client cũ gọi `GET /api/v1/orders` không truyền tham số vẫn nhận mảng `OrderResponse` chuẩn.
- **Header bổ sung:** `X-Total-Count` trả tổng số bản ghi khớp bộ lọc hiện tại.

---

## 11. Database Compatibility

- **Không thay đổi cấu trúc Database:** Không chỉnh sửa bảng, cột, khóa, index, constraint hay tạo migration nào.
- **Tương thích 3 hệ quản trị (đã xác minh qua SQLAlchemy Dialect Compiler):**
  - **SQL Server (`mssql`):**
    - `limit=6` (`offset=0`): `SELECT TOP ... FROM orders ORDER BY orders.order_id DESC`
    - `limit=10, offset=10`: `ROW_NUMBER() OVER (ORDER BY orders.order_id DESC)` (và `OFFSET ... FETCH NEXT ...` trên SQL Server 2012+ khi kết nối engine thật)
  - **Supabase PostgreSQL (`postgresql`):**
    - `limit=6`: `ORDER BY orders.order_id DESC LIMIT %(param_1)s`
    - `limit=10, offset=10`: `ORDER BY orders.order_id DESC LIMIT %(param_1)s OFFSET %(param_2)s`
  - **SQLite (`sqlite`):**
    - `ORDER BY orders.order_id DESC LIMIT ? OFFSET ?`

---

## 12. Remaining Issues & Unverified Items

| Hạng mục | Phân loại | Ghi chú |
|---|---|---|
| Kiểm thử thực thi trực tiếp trên SQL Server thật (`KHOAMA / SHOEX_DB`) | Chưa xác minh runtime | Bỏ qua `tests/test_integration.py` (6 test) do có test ghi/xóa trên DB thật; đã kiểm chứng bằng SQLite in-memory và SQLAlchemy `mssql` compiler. |
| Kiểm thử thực thi trực tiếp trên Supabase PostgreSQL (Port 6543) | Chưa xác minh runtime | Biến môi trường `DATABASE_URL` chưa cấu hình trên máy local; đã xác minh chuẩn hóa URL + SQLAlchemy `postgresql` compiler. |
| Kiểm thử gọi thật OpenAI API (`gpt-4o-mini`) | Chưa xác minh runtime | Biến môi trường `OPENAI_API_KEY` chưa đặt ở máy local; đã kiểm chứng luồng async retry + fallback. |
| Phân trang UI cho `/admin/orders` & `/admin/order-logs` | Ngoài phạm vi B2 | Không chỉnh sửa template HTML để giữ nguyên bộ lọc & tìm kiếm hiện tại; tầng service đã sẵn sàng `limit`/`offset`/`count_*`. |
| Các hạng mục B.1 (Filter `Literal`), B.3 (`Path(gt=0)`), B.5 (`OrderLog` sort), B.6 (Race condition) | Ngoài phạm vi B2 | Giữ nguyên theo đúng nguyên tắc phân tách từng nhóm của PHẦN 5. |

---

## 13. Risk Assessment

- **Rủi ro thấp (LOW):**
  - Nếu client bên ngoài gọi `GET /api/v1/orders` không truyền `limit` trên hệ thống có **> 50 đơn hàng**, response sẽ trả trang đầu 50 đơn (mới nhất trước) kèm `X-Total-Count` thay vì toàn bộ — đây là hành vi mong muốn theo yêu cầu B2 để bảo vệ hiệu năng và bộ nhớ.
  - Hai câu query `count_orders` + `list_orders` trong `api_list_orders` chạy tuần tự trong cùng request; dưới tải ghi đồng thời rất cao có thể chênh lệch nhẹ 1 đơn giữa `X-Total-Count` và `len(items)` (chấp nhận được với offset pagination tiêu chuẩn cho bài toán e-commerce quy mô môn học).
- **Rủi ro trung bình/cao:** Không phát hiện rủi ro nghiêm trọng nào trong phạm vi B2.

---

## 14. Final Verdict

Đối chiếu đủ 10 tiêu chuẩn hoàn thành tại PHẦN 7:
1. Pagination hoạt động đúng: **ĐẠT**
2. API validation hoạt động đúng (`422` cho `limit > 200`, `limit <= 0`, `offset < 0`): **ĐẠT**
3. Service tương thích code cũ: **ĐẠT**
4. Dashboard tối ưu truy vấn ở tầng SQL (`LIMIT 6` & `LIMIT 5`): **ĐẠT**
5. Bộ lọc `priority` và `status` hoạt động đúng: **ĐẠT**
6. Test mới B2 PASS (11/11): **ĐẠT**
7. Regression tests liên quan PASS (37/37, tổng 48/48): **ĐẠT**
8. Không có thay đổi database ngoài dự kiến: **ĐẠT**
9. Không thay đổi API contract ngoài dự kiến: **ĐẠT**
10. Git Diff & AST Code Review đã kiểm tra: **ĐẠT**

### **KẾT LUẬN CUỐI CÙNG: `PASS`**

*(Đã hoàn tất trọn vẹn Group B2, dừng đúng phạm vi, không tự động commit/push Git và không chuyển sang B3/B4/B5/B6.)*
