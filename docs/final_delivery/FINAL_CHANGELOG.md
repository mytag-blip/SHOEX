# FINAL CHANGELOG – SHOEX (TOÀN BỘ THAY ĐỔI HOÀN THIỆN DỰ ÁN)

- **Ngày cập nhật:** `2026-12-10`
- **Lưu ý Git:** Không tự động `git commit`, `git push`, `git reset --hard` hay xóa file untracked theo quy tắc bảo vệ dự án.

---

## 1. Danh sách các file thay đổi trong đợt hoàn thiện toàn diện (Module 1 B3–B6, Security, UX, Tests)

| STT | File | Nhóm | Tóm tắt lý do thay đổi |
|---|---|---|---|
| 1 | [app/models/order.py](file:///E:/CNTT/SHOEX/app/models/order.py) | **B5** | Đổi `Order.logs` relationship sang `order_by="desc(OrderLog.log_id)"` để thứ tự bản ghi mới nhất luôn tất định khi trùng `created_at`. |
| 2 | [app/tasks/order_background.py](file:///E:/CNTT/SHOEX/app/tasks/order_background.py) | **B6** | Thay cập nhật `PROCESSING` không điều kiện bằng câu lệnh atomic `UPDATE order_logs SET log_status='PROCESSING', attempt_count=COALESCE(attempt_count,0)+1 WHERE log_id=:id AND log_status IN ('PENDING','FAILED')` — ngăn tuyệt đối 2 worker chạy trùng OpenAI. |
| 3 | [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py) | **Group A, B2, B6** | (A) Sửa `reclassify_priority`, validation, tái sử dụng `OrderLog FAILED`; (B2) Thêm `limit`/`offset` & `count_orders`/`count_order_logs`; (B6) Bổ sung `_lock_order_for_update` (`FOR UPDATE` PostgreSQL / `WITH (UPDLOCK, ROWLOCK)` SQL Server) + per-order `threading.Lock`, truy vấn `OrderLog` tươi trong transaction, và atomic guard `WHERE log_status != 'PROCESSING'` cho `retry_order_log`. |
| 4 | [app/routers/api/orders.py](file:///E:/CNTT/SHOEX/app/routers/api/orders.py) | **B1, B2, B3, B4** | (B1) Xử lý `ValueError`/`IntegrityError`/`DataError`/`SQLAlchemyError` + `rollback`; (B2) `limit=50 (1..200)`, `offset=0 (>=0)`, header `X-Total-Count`; (B3) `Path(..., gt=0)` cho `order_id` và `log_id`; (B4) Bảo vệ `SQLAlchemyError` cho các endpoint đọc (`api_list_orders`, `api_get_order`, `api_list_order_logs`). |
| 5 | [app/routers/api/products.py](file:///E:/CNTT/SHOEX/app/routers/api/products.py) | **B3, B4** | Thêm `Path(..., gt=0)` cho `category_id` & `product_id`; xóa hoàn toàn rò rỉ `{exc}` tại `/api/v1/health`, `api_create_category`, `api_create_product`; bổ sung `db.rollback()` + `DataError`/`SQLAlchemyError`. |
| 6 | [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) | **Group A, B2, B3, B4** | (A) Validate form & rollback `admin_retry_order_log`; (B2) Dashboard `limit=6`, `limit=5`; (B3) Chặn ID `<= 0` với flash + redirect `303`; (B4) Xóa rò rỉ `{exc}` trên toàn bộ route sản phẩm, biến thể, danh mục. |
| 7 | [app/routers/web/store.py](file:///E:/CNTT/SHOEX/app/routers/web/store.py) | **B1, B3, B4** | (B1) Rollback + giữ nguyên giỏ khi `checkout_submit` lỗi DB; (B3) Chặn `product_id`/`order_id <= 0`; (B4) Bổ sung `db.rollback()` & `SQLAlchemyError` tại `cart_add/update/remove` và `update_my_profile`. |
| 8 | [app/routers/web/auth.py](file:///E:/CNTT/SHOEX/app/routers/web/auth.py) | **B4** | Bổ sung `db.rollback()`, `IntegrityError` và `SQLAlchemyError` cho `register_submit`. |
| 9 | [app/core/config.py](file:///E:/CNTT/SHOEX/app/core/config.py) | **Security** | Thêm `APP_ENV`, `is_production`, `has_openai_key`, `insecure_default_secrets` phục vụ phát hiện secret yếu trên production. |
| 10 | [app/main.py](file:///E:/CNTT/SHOEX/app/main.py) | **Security** | Bật `https_only=settings.is_production`, bổ sung HTTP Security Headers Middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) và log cảnh báo secret mặc định trên production. |
| 11 | [app/services/storage_service.py](file:///E:/CNTT/SHOEX/app/services/storage_service.py) | **Security** | Kiểm tra magic bytes thực tế của JPEG, PNG, WEBP chống giả mạo MIME upload. |
| 12 | [app/static/js/main.js](file:///E:/CNTT/SHOEX/app/static/js/main.js) | **UI/UX** | Thêm trạng thái loading `Đang xử lý...` chống double-submit an toàn (chạy sau 1 tick để giữ nguyên `name=value` của nút submit). |
| 13 | [tests/test_pagination_b2.py](file:///E:/CNTT/SHOEX/tests/test_pagination_b2.py) | **Tests (B2)** | 11 test xác minh Pagination, SQL `LIMIT`, filters & hồi quy toàn hệ thống. |
| 14 | [tests/test_final_b3_b6_e2e.py](file:///E:/CNTT/SHOEX/tests/test_final_b3_b6_e2e.py) | **Tests (B3–B6 & E2E)** | 9 test xác minh B3, B4, B5, B6 đa luồng (`Barrier`), ML edge cases, OpenAI empty/fail, Security & 14-step E2E. |

---

## 2. Trích yếu Diff các thay đổi kỹ thuật trọng yếu (Đợt B3–B6 & Bảo mật)

### 2.1. `app/models/order.py` (B5)
```diff
     logs: Mapped[list["OrderLog"]] = relationship(
         "OrderLog",
         back_populates="order",
         cascade="all, delete-orphan",
-        order_by="desc(OrderLog.created_at)",
+        order_by="desc(OrderLog.log_id)",
     )
```

### 2.2. `app/tasks/order_background.py` (B6 – Atomic Worker Claim)
```diff
-        # Transition 1: PENDING/FAILED -> PROCESSING
-        order_log.log_status = "PROCESSING"
-        order_log.attempt_count = (order_log.attempt_count or 0) + 1
-        bg_db.commit()
+        claim_stmt = (
+            update(OrderLog)
+            .where(
+                OrderLog.log_id == target_log_id,
+                OrderLog.log_status.in_(("PENDING", "FAILED")),
+            )
+            .values(
+                log_status="PROCESSING",
+                attempt_count=func.coalesce(OrderLog.attempt_count, 0) + 1,
+                error_message=None,
+            )
+        )
+        claim_res = bg_db.execute(claim_stmt)
+        bg_db.commit()
+        if claim_res.rowcount != 1:
+            return None
```

### 2.3. `app/services/order_service.py` (B6 – Cross-Dialect Row Lock & Retry Guard)
```diff
+def _lock_order_for_update(db: Session, order_id: int) -> Order | None:
+    stmt = select(Order).where(Order.order_id == order_id)
+    bind = db.get_bind()
+    dialect_name = bind.dialect.name if bind is not None else ""
+    if dialect_name == "postgresql":
+        stmt = stmt.with_for_update()
+    elif dialect_name == "mssql":
+        stmt = stmt.with_hint(Order, "WITH (UPDLOCK, ROWLOCK)")
+    return db.scalars(stmt).first()
```

### 2.4. `app/main.py` (Security Headers & Production Cookie Flag)
```diff
-    https_only=False,
+    https_only=settings.is_production,
 )
+
+@app.middleware("http")
+async def security_headers_middleware(request: Request, call_next):
+    response = await call_next(request)
+    response.headers.setdefault("X-Content-Type-Options", "nosniff")
+    response.headers.setdefault("X-Frame-Options", "DENY")
+    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
+    return response
```
