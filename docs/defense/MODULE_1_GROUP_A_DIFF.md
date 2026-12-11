# MODULE 1 — GROUP A GIT DIFF & CODE REVIEW (`MODULE_1_GROUP_A_DIFF.md`)

- **Dự án**: SHOEX – AI E-Commerce Shoe Store (ITA203)
- **Phạm vi**: Đối chiếu đầy đủ Git Diff và mã nguồn trước/sau khi sửa **Nhóm A (Logic ML `reclassify_priority` & Validation)** trên 4 file:
  1. [app/schemas/order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py)
  2. [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py)
  3. [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)
  4. [app/templates/admin/orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html)
- **Ngày trích xuất**: 09/12/2026 (chế độ chỉ đọc, không sửa code, không chạy test ghi/xóa trên Database thật).

---

## 1. Kiểm tra `git status` & Xác minh Phạm vi File Bị Thay đổi

### 1.1. Dấu thời gian chỉnh sửa thực tế trong ngày `09/12/2026` (Nhóm A)
Kết quả lệnh PowerShell kiểm tra toàn bộ file thay đổi từ `2026-12-09 00:00:00`:

```text
LastWriteTime         FullName
-------------         --------
12/9/2026 12:29:55 PM E:\CNTT\SHOEX\docs\defense\MODULE_1_AUDIT.md
12/9/2026 12:33:52 PM E:\CNTT\SHOEX\app\schemas\order_schema.py
12/9/2026 12:33:52 PM E:\CNTT\SHOEX\app\services\order_service.py
12/9/2026 12:34:22 PM E:\CNTT\SHOEX\app\routers\web\admin.py
12/9/2026 12:34:22 PM E:\CNTT\SHOEX\app\templates\admin\orders.html
12/9/2026 12:39:26 PM E:\CNTT\SHOEX\docs\defense\GROUP_A_FIX_REPORT.md
```

**Kết luận xác minh**: Trong toàn bộ phiên sửa Nhóm A, **chỉ đúng 4 file mã nguồn được phép** bị chỉnh sửa (cộng các file báo cáo `.md` trong `docs/defense/` theo yêu cầu người dùng). Không có bất kỳ file code ngoài dự kiến nào bị tác động.

### 1.2. Đầu ra `git status -sb` hiện tại (so với commit gốc `bcdf378`)
> **Lưu ý về Git history**: Repo hiện mới có 1 commit gốc `bcdf378` (từ `25/11/2026`). Toàn bộ đợt tái cấu trúc thư mục (`app/routers/api/`, `app/routers/web/`, `database/`, `docs/`) và đợt audit tổng thể ngày `07/12/2026` đều đang nằm trong working tree chưa commit — vì vậy `git status` hiển thị cả các file đó, đồng thời `app/routers/web/admin.py` đang ở trạng thái untracked (`?? app/routers/web/`) nên diff của `admin.py` được xuất bằng `git diff --no-index` so với bản backup trước sửa.

```text
## main...origin/main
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
?? tests/test_unit_core.py
```

---

## 2. Git Diff Đầy Đủ Của 4 File

### 2.1. `git diff app/schemas/order_schema.py`

```diff
diff --git a/app/schemas/order_schema.py b/app/schemas/order_schema.py
index 86eaf65..e774303 100644
--- a/app/schemas/order_schema.py
+++ b/app/schemas/order_schema.py
@@ -1,20 +1,48 @@
 """Pydantic v2 Schemas for Orders, OrderDetails, OrderLogs, and ML Priority Prediction."""
 from __future__ import annotations
 
+import re
 from datetime import datetime
 from decimal import Decimal
 from typing import Literal
 
-from pydantic import BaseModel, ConfigDict, Field
+from pydantic import BaseModel, ConfigDict, Field, field_validator
+
+MAX_ORDER_AMOUNT = Decimal("9999999999.99")
+EMAIL_REGEX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
+
+
+def _validate_non_blank_text(value: str | None, field_label: str, min_len: int) -> str | None:
+    if value is None:
+        return None
+    cleaned = value.strip()
+    if not cleaned:
+        raise ValueError(f"{field_label} không được để trống hoặc chỉ chứa khoảng trắng.")
+    if len(cleaned) < min_len:
+        raise ValueError(f"{field_label} phải có ít nhất {min_len} ký tự hợp lệ.")
+    return cleaned
+
+
+def _validate_optional_email(value: str | None) -> str | None:
+    if value is None:
+        return None
+    cleaned = value.strip()
+    if not cleaned:
+        return None
+    if len(cleaned) > 150 or ".." in cleaned or not EMAIL_REGEX.match(cleaned):
+        raise ValueError("customer_email không đúng định dạng email hợp lệ.")
+    return cleaned
 
 
 class OrderCreateASM(BaseModel):
     """
     ASM Module 1 & 2 Direct Order Schema.
     Supports creating an order with just the core ASM fields (or optional e-commerce fields).
-    If priority is not supplied (or set to 'AUTO'), the ML .pkl model classifies it automatically.
+    If priority is not supplied (null), the ML .pkl model classifies it automatically.
     """
 
+    model_config = ConfigDict(str_strip_whitespace=True)
+
     customer_name: str = Field(..., min_length=1, max_length=150, description="Tên khách hàng đặt đơn")
     product_description: str = Field(
         ...,
@@ -33,19 +61,63 @@ class OrderCreateASM(BaseModel):
     customer_phone: str | None = Field(default=None, max_length=20)
     shipping_address: str | None = Field(default=None, max_length=500)
     payment_method: Literal["COD", "BANK_TRANSFER"] = Field(default="COD")
-    total_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
+    total_amount: Decimal = Field(
+        default=Decimal("0.00"),
+        ge=Decimal("0.00"),
+        le=MAX_ORDER_AMOUNT,
+        max_digits=12,
+        decimal_places=2,
+        description="Tổng tiền đơn hàng (0.00 đến 9999999999.99, khớp NUMERIC(12,2))",
+    )
+
+    @field_validator("customer_name", mode="before")
+    @classmethod
+    def check_customer_name(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_non_blank_text(v, "customer_name", 1)
+        return v
+
+    @field_validator("product_description", mode="before")
+    @classmethod
+    def check_product_description(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_non_blank_text(v, "product_description", 3)
+        return v
+
+    @field_validator("customer_email", mode="before")
+    @classmethod
+    def check_customer_email(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_optional_email(v)
+        return v
 
 
 class OrderUpdateASM(BaseModel):
+    model_config = ConfigDict(str_strip_whitespace=True)
+
     customer_name: str | None = Field(default=None, min_length=1, max_length=150)
     product_description: str | None = Field(default=None, min_length=3)
     status: Literal["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"] | None = None
     priority: Literal["High", "Medium", "Low"] | None = None
     reclassify_priority: bool = Field(
         default=False,
-        description="Nếu True, chạy lại mô hình ML .pkl trên product_description mới",
+        description="Nếu True, chạy lại mô hình ML .pkl trên product_description (mới hoặc hiện tại trong DB)",
     )
 
+    @field_validator("customer_name", mode="before")
+    @classmethod
+    def check_customer_name(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_non_blank_text(v, "customer_name", 1)
+        return v
+
+    @field_validator("product_description", mode="before")
+    @classmethod
+    def check_product_description(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_non_blank_text(v, "product_description", 3)
+        return v
+
 
 class OrderDetailResponse(BaseModel):
     model_config = ConfigDict(from_attributes=True)
@@ -102,8 +174,17 @@ class OrderResponse(BaseModel):
 
 
 class PredictPriorityRequest(BaseModel):
+    model_config = ConfigDict(str_strip_whitespace=True)
+
     product_description: str = Field(..., min_length=2, description="Chuỗi mô tả đơn hàng cần phân loại")
 
+    @field_validator("product_description", mode="before")
+    @classmethod
+    def check_product_description(cls, v: object) -> object:
+        if isinstance(v, str):
+            return _validate_non_blank_text(v, "product_description", 2)
+        return v
+
 
 class PredictPriorityResponse(BaseModel):
     product_description: str
```

---

### 2.2. `git diff app/services/order_service.py`

> *Lưu ý*: Diff so với `HEAD` (`bcdf378`) bao gồm cả phần nâng cấp atomic stock + async `BackgroundTasks` từ đợt audit ngày `07/12/2026`. Các hunk thuộc **Nhóm A (`09/12/2026`)** là phần hằng số `VALID_*`, validation trong `create_asm_order`, và logic `reclassify_priority` + validation + chống trùng `OrderLog` trong `update_order`.

```diff
diff --git a/app/services/order_service.py b/app/services/order_service.py
index 07c6214..c31d605 100644
--- a/app/services/order_service.py
+++ b/app/services/order_service.py
@@ -9,17 +9,26 @@ from __future__ import annotations
 
 from decimal import Decimal
 from fastapi import BackgroundTasks
-from sqlalchemy import select
+from sqlalchemy import select, update
 from sqlalchemy.orm import Session, selectinload
 
 from app.ai.ml_classifier import predict_order_priority
 from app.ai.preprocessor import build_product_description_from_items
+from app.core.config import settings
 from app.core.logging_config import logger
 from app.models.order import Order, OrderDetail
 from app.models.order_log import OrderLog
-from app.models.product import ProductVariant
+from app.models.product import Product, ProductVariant
+from app.schemas.order_schema import EMAIL_REGEX, MAX_ORDER_AMOUNT
 from app.services.cart_service import compute_cart_summary, get_or_create_user_cart
-from app.tasks.order_background import process_high_priority_order_task
+from app.tasks.order_background import (
+    process_high_priority_order_task,
+    process_high_priority_order_task_async,
+)
+
+VALID_PRIORITIES = {"High", "Medium", "Low"}
+VALID_STATUSES = {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}
+VALID_PAYMENT_METHODS = {"COD", "BANK_TRANSFER"}
 
 
 def list_orders(
@@ -77,22 +86,48 @@ def create_asm_order(
     If `priority == 'High'`, inserts an initial OrderLog(log_status='PENDING') in the same transaction
     and schedules `process_high_priority_order_task` in FastAPI BackgroundTasks.
     """
-    clean_desc = product_description.strip()
-    if priority_override in {"High", "Medium", "Low"}:
+    clean_name = (customer_name or "").strip()
+    if not clean_name:
+        raise ValueError("Tên khách hàng không được để trống hoặc chỉ chứa khoảng trắng.")
+    if len(clean_name) > 150:
+        raise ValueError("Tên khách hàng không được vượt quá 150 ký tự.")
+
+    clean_desc = (product_description or "").strip()
+    if len(clean_desc) < 3:
+        raise ValueError("Mô tả sản phẩm và yêu cầu đơn hàng phải có ít nhất 3 ký tự hợp lệ.")
+
+    if status not in VALID_STATUSES:
+        raise ValueError("Trạng thái đơn hàng không hợp lệ. Chỉ chấp nhận: Pending, Confirmed, Shipping, Completed, Cancelled.")
+
+    if priority_override is not None:
+        if priority_override not in VALID_PRIORITIES:
+            raise ValueError("Mức độ ưu tiên không hợp lệ. Chỉ chấp nhận: High, Medium, Low.")
         predicted_priority = priority_override
     else:
         predicted_priority = predict_order_priority(clean_desc)
 
+    if payment_method not in VALID_PAYMENT_METHODS:
+        raise ValueError("Phương thức thanh toán không hợp lệ. Chỉ chấp nhận: COD, BANK_TRANSFER.")
+
+    if total_amount < Decimal("0.00") or total_amount > MAX_ORDER_AMOUNT:
+        raise ValueError("Tổng tiền đơn hàng phải nằm trong khoảng từ 0 đến 9.999.999.999,99 VNĐ.")
+
+    clean_email: str | None = None
+    if customer_email and customer_email.strip():
+        clean_email = customer_email.strip()
+        if len(clean_email) > 150 or ".." in clean_email or not EMAIL_REGEX.match(clean_email):
+            raise ValueError("Địa chỉ email khách hàng không đúng định dạng hợp lệ.")
+
     order = Order(
-        customer_name=customer_name.strip(),
+        customer_name=clean_name,
         product_description=clean_desc,
         priority=predicted_priority,
-        status=status if status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"} else "Pending",
+        status=status,
         user_id=user_id,
-        customer_email=customer_email.strip() if customer_email else None,
-        customer_phone=customer_phone.strip() if customer_phone else None,
-        shipping_address=shipping_address.strip() if shipping_address else None,
-        payment_method=payment_method if payment_method in {"COD", "BANK_TRANSFER"} else "COD",
+        customer_email=clean_email,
+        customer_phone=customer_phone.strip() if customer_phone and customer_phone.strip() else None,
+        shipping_address=shipping_address.strip() if shipping_address and shipping_address.strip() else None,
+        payment_method=payment_method,
         total_amount=total_amount,
     )
     db.add(order)
@@ -105,7 +140,7 @@ def create_asm_order(
             priority_level="High",
             log_status="PENDING",
             attempt_count=0,
-            ai_model_used="gpt-4o-mini",
+            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
         )
         db.add(order_log)
         db.flush()
@@ -115,8 +150,8 @@ def create_asm_order(
 
     if predicted_priority == "High":
         if background_tasks is not None:
-            logger.info("Scheduling BackgroundTask for High-priority Order #%s (log_id=%s)", order.order_id, pending_log_id)
-            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
+            logger.info("Scheduling Async BackgroundTask for High-priority Order #%s (log_id=%s)", order.order_id, pending_log_id)
+            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
         else:
             # Synchronous fallback if called outside a request with BackgroundTasks
             process_high_priority_order_task(order.order_id, pending_log_id)
@@ -151,19 +186,33 @@ def checkout_cart_to_order(
     items_for_desc = summary["items"]
     total_amount: Decimal = summary["total_amount"]
 
-    # Verify stock and deduct
+    # Verify stock and deduct atomically via conditional UPDATE (prevents overselling race conditions)
     for cart_item in cart.items:
-        variant = db.get(ProductVariant, cart_item.variant_id)
-        if not variant or not variant.is_active:
-            raise ValueError("Một sản phẩm trong giỏ đã ngừng kinh doanh.")
-        if variant.stock < cart_item.quantity:
+        res = db.execute(
+            update(ProductVariant)
+            .where(
+                ProductVariant.variant_id == cart_item.variant_id,
+                ProductVariant.is_active == True,
+                ProductVariant.stock >= cart_item.quantity,
+            )
+            .values(stock=ProductVariant.stock - cart_item.quantity)
+        )
+        if res.rowcount != 1:
+            db.rollback()
+            variant = db.get(ProductVariant, cart_item.variant_id)
+            if not variant or not variant.is_active:
+                raise ValueError("Một sản phẩm trong giỏ đã ngừng kinh doanh.")
+            prod_name = variant.product.name if variant.product else "Giày SHOEX"
             raise ValueError(
-                f"Sản phẩm {variant.product.name} (Size {variant.shoe_size}, {variant.color}) "
+                f"Sản phẩm {prod_name} (Size {variant.shoe_size}, {variant.color}) "
                 f"chỉ còn {variant.stock} đôi trong kho."
             )
-        variant.stock -= cart_item.quantity
-        if variant.product:
-            variant.product.sold_count = (variant.product.sold_count or 0) + cart_item.quantity
+        if cart_item.variant and cart_item.variant.product_id:
+            db.execute(
+                update(Product)
+                .where(Product.product_id == cart_item.variant.product_id)
+                .values(sold_count=Product.sold_count + cart_item.quantity)
+            )
 
     synthesized_description = build_product_description_from_items(
         items=items_for_desc,
@@ -206,7 +255,7 @@ def checkout_cart_to_order(
             priority_level="High",
             log_status="PENDING",
             attempt_count=0,
-            ai_model_used="gpt-4o-mini",
+            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
         )
         db.add(order_log)
         db.flush()
@@ -220,7 +269,7 @@ def checkout_cart_to_order(
 
     if predicted_priority == "High":
         if background_tasks is not None:
-            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
+            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
         else:
             process_high_priority_order_task(order.order_id, pending_log_id)
 
@@ -241,27 +290,40 @@ def update_order(
     if not order:
         raise ValueError("Không tìm thấy đơn hàng.")
 
-    previous_priority = order.priority
-
-    if customer_name is not None and customer_name.strip():
-        order.customer_name = customer_name.strip()
-    if product_description is not None and product_description.strip():
-        order.product_description = product_description.strip()
-        if reclassify_priority:
-            order.priority = predict_order_priority(order.product_description)
-    if priority in {"High", "Medium", "Low"} and not reclassify_priority:
+    if customer_name is not None:
+        clean_name = customer_name.strip()
+        if not clean_name:
+            raise ValueError("Tên khách hàng không được để trống hoặc chỉ chứa khoảng trắng.")
+        if len(clean_name) > 150:
+            raise ValueError("Tên khách hàng không được vượt quá 150 ký tự.")
+        order.customer_name = clean_name
+
+    if product_description is not None:
+        clean_desc = product_description.strip()
+        if len(clean_desc) < 3:
+            raise ValueError("Mô tả sản phẩm và yêu cầu đơn hàng phải có ít nhất 3 ký tự hợp lệ.")
+        order.product_description = clean_desc
+
+    if reclassify_priority:
+        order.priority = predict_order_priority(order.product_description)
+    elif priority is not None:
+        if priority not in VALID_PRIORITIES:
+            raise ValueError("Mức độ ưu tiên không hợp lệ. Chỉ chấp nhận: High, Medium, Low.")
         order.priority = priority
-    if status in {"Pending", "Confirmed", "Shipping", "Completed", "Cancelled"}:
+
+    if status is not None:
+        if status not in VALID_STATUSES:
+            raise ValueError("Trạng thái đơn hàng không hợp lệ. Chỉ chấp nhận: Pending, Confirmed, Shipping, Completed, Cancelled.")
         order.status = status
 
     pending_log_id: int | None = None
-    if order.priority == "High" and (previous_priority != "High" or not order.logs):
+    if order.priority == "High" and not order.logs:
         new_log = OrderLog(
             order_id=order.order_id,
             priority_level="High",
             log_status="PENDING",
             attempt_count=0,
-            ai_model_used="gpt-4o-mini",
+            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
         )
         db.add(new_log)
         db.flush()
@@ -271,7 +333,7 @@ def update_order(
 
     if pending_log_id is not None:
         if background_tasks is not None:
-            background_tasks.add_task(process_high_priority_order_task, order.order_id, pending_log_id)
+            background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)
         else:
             process_high_priority_order_task(order.order_id, pending_log_id)
 
@@ -303,8 +365,12 @@ def retry_order_log(
     if not order_log:
         raise ValueError("Không tìm thấy bản ghi OrderLog.")
 
+    order_log.log_status = "PENDING"
+    order_log.error_message = None
+    db.commit()
+
     if background_tasks is not None:
-        background_tasks.add_task(process_high_priority_order_task, order_log.order_id, order_log.log_id)
+        background_tasks.add_task(process_high_priority_order_task_async, order_log.order_id, order_log.log_id)
     else:
         process_high_priority_order_task(order_log.order_id, order_log.log_id)
```

---

### 2.3. Diff của `app/routers/web/admin.py` (so với bản backup trước sửa)

> *Lưu ý*: Phần `ml_model_label` và `admin_update_product` được thêm trong đợt audit `07/12/2026`. Các hunk thuộc **Nhóm A (`09/12/2026`)** là `_parse_order_total_amount()`, `admin_create_asm_order`, `admin_update_order`, và `admin_delete_order`.

```diff
diff --git a/app/routers/web/admin.py b/app/routers/web/admin.py
index ba4fc7d..ef4ebf2 100644
--- a/app/routers/web/admin.py
+++ b/app/routers/web/admin.py
@@ -8,16 +8,19 @@ Web SSR Admin Portal Router for SHOEX:
 from __future__ import annotations
 
 import json
-from decimal import Decimal
+from decimal import Decimal, InvalidOperation
 
 from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile, status
 from fastapi.responses import RedirectResponse
 from sqlalchemy.orm import Session
 
+from app.ai.ml_classifier import get_priority_classifier
 from app.core.config import BASE_DIR
 from app.core.database import get_db
+from app.core.logging_config import logger
 from app.core.security import require_admin_session, verify_csrf_token
 from app.routers.web.helpers import add_flash, render_page
+from app.schemas.order_schema import MAX_ORDER_AMOUNT
 from app.services import auth_service, dashboard_service, order_service, product_service, storage_service
 
 router = APIRouter(prefix="/admin", tags=["Web Admin Portal"])
@@ -25,6 +28,28 @@ router = APIRouter(prefix="/admin", tags=["Web Admin Portal"])
 EVAL_REPORT_PATH = BASE_DIR / "ml_training" / "evaluation_report.json"
 
 
+def _parse_order_total_amount(raw_value: str) -> Decimal:
+    """Strictly parse and validate total_amount for Admin order form (matches NUMERIC(12, 2))."""
+    cleaned = (raw_value or "").strip()
+    if not cleaned:
+        return Decimal("0.00")
+    try:
+        amount = Decimal(cleaned)
+    except InvalidOperation as exc:
+        raise ValueError("Tổng tiền không hợp lệ. Vui lòng nhập số hợp lệ (VD: 5500000).") from exc
+
+    if not amount.is_finite():
+        raise ValueError("Tổng tiền không hợp lệ.")
+    if amount < Decimal("0.00"):
+        raise ValueError("Tổng tiền không được là số âm.")
+    if amount > MAX_ORDER_AMOUNT:
+        raise ValueError("Tổng tiền vượt quá giới hạn cho phép (tối đa 9.999.999.999,99 VNĐ).")
+    exponent = amount.as_tuple().exponent
+    if isinstance(exponent, int) and exponent < -2:
+        raise ValueError("Tổng tiền chỉ hỗ trợ tối đa 2 chữ số thập phân.")
+    return amount
+
+
 @router.get("")
 def admin_dashboard(
     request: Request,
@@ -88,7 +115,7 @@ def admin_create_asm_order(
     db: Session = Depends(get_db),
 ):
     try:
-        amount_dec = Decimal(total_amount) if total_amount and total_amount.replace(".", "", 1).isdigit() else Decimal("0.00")
+        amount_dec = _parse_order_total_amount(total_amount)
         order = order_service.create_asm_order(
             db=db,
             customer_name=customer_name,
@@ -102,8 +129,13 @@ def admin_create_asm_order(
         if order.priority == "High":
             msg += " (Đã kích hoạt BackgroundTasks gọi OpenAI soạn email vào OrderLogs)."
         add_flash(request, msg, "success")
-    except Exception as exc:
-        add_flash(request, f"Lỗi khi tạo đơn hàng: {exc}", "error")
+    except ValueError as exc:
+        db.rollback()
+        add_flash(request, f"Dữ liệu đơn hàng không hợp lệ: {exc}", "error")
+    except Exception:
+        db.rollback()
+        logger.exception("Unexpected error in admin_create_asm_order")
+        add_flash(request, "Không thể tạo đơn hàng do lỗi hệ thống. Vui lòng kiểm tra lại dữ liệu và thử lại.", "error")
     return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)
 
 
@@ -120,22 +152,35 @@ def admin_update_order(
     db: Session = Depends(get_db),
 ):
     try:
+        is_reclassify = reclassify == "1"
         updated = order_service.update_order(
             db=db,
             order_id=order_id,
             product_description=product_description if product_description.strip() else None,
             status=status_val,
             priority=priority,
-            reclassify_priority=(reclassify == "1"),
+            reclassify_priority=is_reclassify,
             background_tasks=background_tasks,
         )
-        add_flash(
-            request,
-            f"Đã cập nhật đơn hàng #{order_id} (Trạng thái: {updated.status}, Priority: {updated.priority}).",
-            "success",
-        )
-    except Exception as exc:
-        add_flash(request, f"Lỗi cập nhật đơn hàng: {exc}", "error")
+        if is_reclassify:
+            add_flash(
+                request,
+                f"Đã phân loại lại bằng AI cho đơn hàng #{order_id} → Priority: {updated.priority} (Trạng thái: {updated.status}).",
+                "success",
+            )
+        else:
+            add_flash(
+                request,
+                f"Đã cập nhật đơn hàng #{order_id} (Trạng thái: {updated.status}, Priority: {updated.priority}).",
+                "success",
+            )
+    except ValueError as exc:
+        db.rollback()
+        add_flash(request, f"Không thể cập nhật đơn hàng #{order_id}: {exc}", "error")
+    except Exception:
+        db.rollback()
+        logger.exception("Unexpected error in admin_update_order for order #%s", order_id)
+        add_flash(request, f"Không thể cập nhật đơn hàng #{order_id} do lỗi hệ thống. Vui lòng thử lại.", "error")
     return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)
 
 
@@ -149,8 +194,13 @@ def admin_delete_order(
     try:
         order_service.delete_order(db, order_id)
         add_flash(request, f"Đã xóa đơn hàng #{order_id}.", "success")
-    except Exception as exc:
-        add_flash(request, f"Không thể xóa đơn hàng: {exc}", "error")
+    except ValueError as exc:
+        db.rollback()
+        add_flash(request, str(exc), "error")
+    except Exception:
+        db.rollback()
+        logger.exception("Unexpected error in admin_delete_order for order #%s", order_id)
+        add_flash(request, f"Không thể xóa đơn hàng #{order_id} do lỗi hệ thống.", "error")
     return RedirectResponse(url="/admin/orders", status_code=status.HTTP_303_SEE_OTHER)
```

---

### 2.4. `git diff app/templates/admin/orders.html`

```diff
diff --git a/app/templates/admin/orders.html b/app/templates/admin/orders.html
index a7976c4..8463a72 100644
--- a/app/templates/admin/orders.html
+++ b/app/templates/admin/orders.html
@@ -10,7 +10,7 @@
       <div class="section-eyebrow">ASM DIRECT TEST CONSOLE</div>
       <h3 style="font-size:19px;">⚡ Tạo Nhanh Đơn Hàng & Kích Hoạt AI Phân Loại (.pkl) + BackgroundTasks</h3>
     </div>
-    <span class="badge badge-accent">TfidfVectorizer + RandomForest (.pkl)</span>
+    <span class="badge badge-accent">{{ ml_model_label or 'TfidfVectorizer + ML Classifier (.pkl)' }}</span>
   </div>
   <p style="font-size:13.5px;color:var(--text-secondary);margin:0 0 16px;">
     Nhập <code>customer_name</code> và <code>product_description</code>. Hệ thống tự động dự đoán nhãn <code>priority</code> (<b>High / Medium / Low</b>). Khi đơn hàng được phân loại là <b>High</b>, FastAPI <code>BackgroundTasks</code> sẽ tự động gọi <b>OpenAI API</b> soạn email và lưu vào bảng <b>OrderLogs</b>.
@@ -21,11 +21,11 @@
     <div class="form-grid">
       <div class="field">
         <label>Tên khách hàng (customer_name) *</label>
-        <input type="text" name="customer_name" required placeholder="VD: Trần Minh Quân (Khách VIP)">
+        <input type="text" name="customer_name" required maxlength="150" placeholder="VD: Trần Minh Quân (Khách VIP)">
       </div>
       <div class="field">
         <label>Email khách hàng</label>
-        <input type="email" name="customer_email" placeholder="quan.vip@gmail.com">
+        <input type="email" name="customer_email" maxlength="150" placeholder="quan.vip@gmail.com">
       </div>
       <div class="field">
         <label>Trạng thái (status)</label>
@@ -38,13 +38,13 @@
       </div>
       <div class="field">
         <label>Tổng tiền (VNĐ)</label>
-        <input type="number" name="total_amount" value="5500000" min="0">
+        <input type="number" name="total_amount" value="5500000" min="0" max="9999999999.99" step="0.01">
       </div>
     </div>
 
     <div class="field" style="margin-top:14px;">
       <label>Mô tả sản phẩm & Yêu cầu đơn hàng (product_description) *</label>
-      <textarea name="product_description" rows="2" required placeholder="VD: Air Jordan 1 Retro High OG Chicago (Size 42) x2 đôi. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp làm quà tặng sự kiện!"></textarea>
+      <textarea name="product_description" rows="2" required minlength="3" placeholder="VD: Air Jordan 1 Retro High OG Chicago (Size 42) x2 đôi. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp làm quà tặng sự kiện!"></textarea>
     </div>
 
     <div style="margin-top:16px;display:flex;justify-content:flex-end;">
@@ -127,6 +127,7 @@
                   {% endfor %}
                 </select>
                 <button class="btn btn-secondary btn-sm" type="submit">Lưu</button>
+                <button class="btn btn-secondary btn-sm" type="submit" name="reclassify" value="1" title="Phân loại lại Priority bằng mô hình ML (.pkl)">🤖 ML</button>
               </form>
               <form method="post" action="/admin/orders/{{ o.order_id }}/delete" onsubmit="return confirm('Bạn có chắc muốn xóa đơn hàng #{{ o.order_id }}?');">
                 <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
```

---

## 3. Phân tích Chuyên sâu Từng Nhóm Thay đổi

### 3.1. Các đoạn code liên quan đến `reclassify_priority` & nút `🤖 ML`
- **Trước khi sửa** ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py)):
  ```python
  if product_description is not None and product_description.strip():
      order.product_description = product_description.strip()
      if reclassify_priority:
          order.priority = predict_order_priority(order.product_description)
  if priority in {"High", "Medium", "Low"} and not reclassify_priority:
      order.priority = priority
  ...
  if order.priority == "High" and (previous_priority != "High" or not order.logs):
  ```
- **Sau khi sửa** ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L301-L320)):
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
  ```
- **Giải thích hoạt động**:
  1. Nếu gửi `product_description` mới → validate & cập nhật `order.product_description` **trước**.
  2. Nếu `reclassify_priority=True` (gồm cả nút `<button name="reclassify" value="1">🤖 ML</button>` trên [orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L130)) → luôn chạy `predict_order_priority(order.product_description)` trên mô tả mới hoặc mô tả đang lưu trong DB, bỏ qua giá trị dropdown `priority`.
  3. Chỉ tạo `OrderLog(PENDING)` và kích hoạt `BackgroundTasks` khi `order.priority == "High" and not order.logs` → **tuyệt đối không tạo trùng `OrderLog`** nếu đơn đã có bản ghi log trước đó (ngay cả khi đảo `High → Low → High` hoặc bấm `🤖 ML` nhiều lần).
  4. Trong [admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L155-L177), `admin_update_order` phát thông báo riêng `"Đã phân loại lại bằng AI cho đơn hàng #{order_id} → Priority: {updated.priority}..."` khi `is_reclassify=True`.

### 3.2. Các Validator mới (Pydantic & Service)
1. **Tầng Pydantic** ([order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L15-L185)):
   - `ConfigDict(str_strip_whitespace=True)` được bật trên `OrderCreateASM`, `OrderUpdateASM`, `PredictPriorityRequest`.
   - `_validate_non_blank_text(value, field_label, min_len)` + `@field_validator(..., mode="before")`:
     - `customer_name`: bắt buộc không rỗng/khoảng trắng, `min_len=1`, `max_length=150` (Create & Update).
     - `product_description`: bắt buộc không rỗng/khoảng trắng, `min_len=3` (Create & Update) và `min_len=2` (`PredictPriorityRequest`).
     - Trả về **HTTP 422 Unprocessable Entity** kèm thông báo rõ ràng bằng tiếng Việt khi dữ liệu không hợp lệ.
2. **Tầng Service** ([order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L30-L320)):
   - Kiểm tra đồng bộ tại cả `create_asm_order` và `update_order` để bảo vệ cả luồng gọi từ Web SSR (không đi qua Pydantic JSON body) lẫn lời gọi trực tiếp trong Python.

### 3.3. Cách xử lý `Decimal` (`total_amount`) và `customer_email`
- **Xử lý `Decimal` (`total_amount`)**:
  - **REST API** ([order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L64-L71)): Dùng `Decimal` nguyên bản với `ge=Decimal("0.00")`, `le=Decimal("9999999999.99")`, `max_digits=12`, `decimal_places=2` — khớp tuyệt đối với kiểu `NUMERIC(12, 2)` / `DECIMAL(12, 2)` trên cả SQL Server và PostgreSQL, không chuyển sang `float` nên không mất độ chính xác.
  - **Web Admin** ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L31-L50)): `_parse_order_total_amount()` dùng `Decimal(cleaned)` bắt `InvalidOperation`, kiểm tra `is_finite()`, `>= 0.00`, `<= MAX_ORDER_AMOUNT`, và `exponent >= -2` (tối đa 2 chữ số thập phân); chỉ trả `Decimal("0.00")` khi input thực sự trống `""`.
  - **HTML5 Form** ([orders.html](file:///E:/CNTT/SHOEX/app/templates/admin/orders.html#L41)): `min="0" max="9999999999.99" step="0.01"`.
- **Xử lý `customer_email`**:
  - Dùng regex chuẩn `_validate_optional_email()` ([order_schema.py](file:///E:/CNTT/SHOEX/app/schemas/order_schema.py#L26-L34)) không cần cài thêm thư viện `email-validator`:
    - Nếu `None` hoặc `""` / toàn khoảng trắng → chuẩn hóa thành `None` (tương thích 100% với trường hợp không cung cấp email).
    - Nếu có nội dung → kiểm tra `len <= 150`, không chứa `".."`, khớp `EMAIL_REGEX` (phải có phần tên, `@`, tên miền và TLD sau dấu `.`); sai định dạng sẽ trả `422` (API) hoặc `ValueError` flash lỗi rõ ràng (Web Admin).

### 3.4. Cách xử lý Exception và `db.rollback()`
- **Trước khi sửa** ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py)):
  - `admin_create_asm_order`, `admin_update_order`, `admin_delete_order` chỉ có 1 khối `except Exception as exc:` → không gọi `db.rollback()` và in nguyên `{exc}` (nguy cơ lộ thông báo lỗi SQL/ODBC ra giao diện).
- **Sau khi sửa** ([admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L132-L203)):
  - Tách rõ 2 tầng xử lý lỗi:
    1. `except ValueError as exc:` → `db.rollback()` + flash thông báo lỗi nghiệp vụ tiếng Việt dễ hiểu cho Admin.
    2. `except Exception:` → `db.rollback()` + ghi đầy đủ traceback vào server log bằng `logger.exception(...)` + chỉ hiển thị thông báo lỗi hệ thống chung, thân thiện (**tuyệt đối không lộ lỗi SQL thô**).
