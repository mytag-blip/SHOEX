# GROUP A COMPLETION REPORT — HOÀN THIỆN NHÓM A (`GROUP_A_COMPLETION_REPORT.md`)

- **Dự án**: SHOEX – Website Thương mại Điện tử Bán Giày Tích hợp AI (ITA203)
- **Ngày hoàn thành**: 09/12/2026
- **Cơ sở thực hiện**: Hai điều kiện cuối cùng được xác nhận trong [GROUP_A_FINAL_REVIEW.md](file:///E:/CNTT/SHOEX/docs/defense/GROUP_A_FINAL_REVIEW.md)
- **Trạng thái Nhóm A sau hoàn thiện**: **PASS (100% đạt toàn bộ yêu cầu Nhóm A — 30/30 bài test PASS)**

---

## 1. Danh sách file thực sự thay đổi

Kiểm chứng trực tiếp qua `LastWriteTime` sau thời điểm hoàn thành `GROUP_A_FINAL_REVIEW.md` (`12:48:26`), **chỉ đúng 2 file code trong phạm vi được phép** bị chỉnh sửa:

1. [app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py) (`12:51:12`)
2. [app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py) (`12:52:36`)

*(Không chỉnh sửa bất kỳ file nào khác ngoài phạm vi cho phép).*

---

## 2. Nội dung từng thay đổi

### 2.1. Yêu cầu 1 — `admin_retry_order_log` ([app/routers/web/admin.py](file:///E:/CNTT/SHOEX/app/routers/web/admin.py#L223-L241))
- Tách riêng `except ValueError as exc:` (lỗi nghiệp vụ, VD: không tìm thấy `OrderLog`) và `except Exception:` (lỗi DB/ODBC/hệ thống).
- Bổ sung `db.rollback()` ở cả hai nhánh lỗi để đảm bảo session không rơi vào trạng thái treo sau lỗi commit.
- Ghi đầy đủ traceback kỹ thuật vào server log bằng `logger.exception("Unexpected error in admin_retry_order_log for log #%s", log_id)`.
- Không hiển thị bất kỳ lỗi SQL, ODBC hay Exception thô nào ra giao diện (chỉ flash thông báo tiếng Việt thân thiện).
- Giữ nguyên tuyệt đối URL `/admin/order-logs/{log_id}/retry`, phương thức `POST`, tên hàm `admin_retry_order_log`, dependency CSRF + Admin session và chức năng Retry.

### 2.2. Yêu cầu 2 — Tái sử dụng `OrderLog` trạng thái `FAILED` khi phân loại lại `High` ([app/services/order_service.py](file:///E:/CNTT/SHOEX/app/services/order_service.py#L319-L345))
- Khi `order.priority == "High"` trong `update_order()`:
  - **Chưa có `OrderLog` (`not order.logs`)**: tạo 1 bản ghi `OrderLog(log_status="PENDING")` mới và lên lịch `BackgroundTasks`.
  - **Đã có bất kỳ log nào ở trạng thái `COMPLETED`, `PROCESSING`, hoặc `PENDING`**: giữ nguyên, **không tạo log mới và không chạy tác vụ trùng**.
  - **Toàn bộ log hiện có đều ở trạng thái `FAILED`**: chọn bản ghi `FAILED` mới nhất (`max(order.logs, key=lambda l: l.log_id)`), tái sử dụng trực tiếp bản ghi đó (đặt `priority_level="High"`, `log_status="PENDING"`, `error_message=None`) và kích hoạt lại `BackgroundTasks` với đúng `log_id` cũ — **không tạo thêm dòng `OrderLog` trùng lặp**.
- **Bổ sung xử lý cache ORM phát hiện khi kiểm thử**: Gọi `db.expire(order, ["logs"])` ngay sau `db.commit()` (do `SessionLocal` cấu hình `expire_on_commit=False`) để `get_order_by_id(db, order_id)` trả về danh sách `order.logs` mới nhất ngay trong cùng phiên giao dịch.

---

## 3. Các test đã chạy và kết quả thực tế

### 3.1. Bộ 7 bài test bắt buộc (trên SQLite in-memory cô lập — `test_group_a_completion.py`, 0 tác động `SHOEX_DB`)

| # | Kịch bản kiểm thử | Kết quả thực tế |
|:-:|:---|:-:|
| **1** | `High` + chưa có log (`test_01_high_no_log_creates_pending_and_schedules_background_task`) | **PASS** — Tạo 1 `OrderLog(PENDING)`, trả về đúng `len(updated.logs) == 1` và lên lịch đúng 1 `BackgroundTasks` với `(order_id, log_id)`. |
| **2** | `High` + đã có `COMPLETED` (`test_02_high_with_completed_log_does_not_create_new_log`) | **PASS** — Không tạo log mới (`len == 1`), giữ nguyên `COMPLETED`, `len(bg.tasks) == 0`. |
| **3** | `High` + đang `PROCESSING` (`test_03_high_with_processing_log_does_not_run_duplicate`) | **PASS** — Không tạo log mới, giữ nguyên `PROCESSING`, `len(bg.tasks) == 0`. |
| **4** | `High` + đang `PENDING` (`test_04_high_with_pending_log_does_not_run_duplicate`) | **PASS** — Không tạo log mới, giữ nguyên `PENDING`, `len(bg.tasks) == 0`. |
| **5** | `High` + toàn bộ log `FAILED` (2 bản ghi `FAILED`) (`test_05_high_with_all_failed_logs_reuses_latest_failed_log`) | **PASS** — Không tạo log thứ 3 (`len == 2`), chọn đúng log `FAILED` có `log_id` lớn nhất, reset `log_status="PENDING"`, `error_message=None`, lên lịch `BackgroundTasks` với đúng `latest_failed_id`. |
| **6** | Admin Retry gặp lỗi DB (`OperationalError` chứa chuỗi ODBC/SQL Server/deadlock) & `ValueError` (`test_06_admin_retry_db_error_rolls_back_and_hides_raw_sql`) | **PASS** — `db.rollback()` được gọi (`call_count >= 1`), `logger.exception` ghi log server, HTML flash hiển thị `"do lỗi hệ thống"`, **không chứa** `"ODBC Driver"`, `"deadlock"`, `"UPDATE order_logs"`; `ValueError` (ID 999999) cũng rollback và hiển thị thông báo tiếng Việt rõ ràng. |
| **7** | Admin Retry thành công (`test_07_admin_retry_success_works_end_to_end`) | **PASS** — Flash `"Đã kích hoạt thử lại (Retry)..."`, `BackgroundTasks` chạy hoàn tất, `log_status == "COMPLETED"`, `attempt_count` tăng `1 → 2`, đủ `email_subject` & `email_content`. |

- **Tổng 7 test bắt buộc**: **7/7 PASS (1.717s)**.

### 3.2. Kiểm thử hồi quy (Nhóm A + Unit + ML + Read-only Integration)

| Bộ kiểm thử | Số test | Kết quả | Thời gian |
|---|:---:|:---:|:---:|
| `python -m compileall -q app api ml_training tests` | Toàn bộ source | **PASS (Exit 0)** | <1s |
| `test_group_a_isolated.py` (ML reclassify, nút `🤖 ML`, 422 validation, Decimal, email, Web Admin) | 7 | **7/7 PASS** | 1.826s |
| `tests/test_unit_core.py` (Core, Security, OpenAI mock, Vercel config) | 8 | **8/8 PASS** | trong 3.215s |
| `tests/test_ml_classifier.py` (ML `.pkl`, metrics, unseen generalization) | 4 | **4/4 PASS** | trong 3.215s |
| `tests/test_integration.py` (chỉ đọc: `test_01`, `test_02`, `test_04`, `test_05`) | 4 | **4/4 PASS** | trong 3.215s |
| **TỔNG CỘNG ĐÃ CHẠY** | **30 tests** | **30/30 PASS (100%)** | **~6.76s** |

---

## 4. Những test chưa chạy được và lý do

1. **`tests/test_integration.py::test_03` và `test_06` trên `SHOEX_DB` thật**: Không chạy trực tiếp vì 2 test này có thao tác `POST`/`DELETE` lên cơ sở dữ liệu thật (`KHOAMA / SHOEX_DB`), nhằm tuân thủ nguyên tắc bảo toàn dữ liệu không chạy test ghi/xóa trên DB thật khi chưa có DB test riêng. Toàn bộ luồng ghi/cập nhật/retry/BackgroundTasks tương đương đã được chạy và xác minh 100% trên SQLite in-memory cô lập (`test_group_a_completion.py` & `test_group_a_isolated.py`).
2. **Kiểm thử live với `OPENAI_API_KEY` thật và Supabase PostgreSQL cổng `6543`**: Chưa chạy vì các biến môi trường `OPENAI_API_KEY` và `DATABASE_URL` chưa được cấu hình tại môi trường local (không thuộc phạm vi sửa Nhóm A).

---

## 5. Git Diff của hai file thay đổi

### 5.1. Phần thay đổi trong đợt hoàn thiện này (so với ngay trước bước này)

#### `app/routers/web/admin.py` (dòng 223–241)
```diff
 @router.post("/order-logs/{log_id}/retry", dependencies=[Depends(verify_csrf_token)])
 def admin_retry_order_log(
     request: Request,
     log_id: int,
     background_tasks: BackgroundTasks,
     _admin: dict = Depends(require_admin_session),
     db: Session = Depends(get_db),
 ):
     try:
         order_service.retry_order_log(db, log_id=log_id, background_tasks=background_tasks)
         add_flash(request, f"Đã kích hoạt thử lại (Retry) soạn email AI cho OrderLog #{log_id}.", "success")
-    except Exception as exc:
-        add_flash(request, f"Lỗi khi thử lại OrderLog: {exc}", "error")
+    except ValueError as exc:
+        db.rollback()
+        add_flash(request, f"Không thể thử lại OrderLog #{log_id}: {exc}", "error")
+    except Exception:
+        db.rollback()
+        logger.exception("Unexpected error in admin_retry_order_log for log #%s", log_id)
+        add_flash(request, f"Không thể thử lại OrderLog #{log_id} do lỗi hệ thống. Vui lòng thử lại sau.", "error")
     return RedirectResponse(url="/admin/order-logs", status_code=status.HTTP_303_SEE_OTHER)
```

#### `app/services/order_service.py` (dòng 319–345)
```diff
     pending_log_id: int | None = None
-    if order.priority == "High" and not order.logs:
-        new_log = OrderLog(
-            order_id=order.order_id,
-            priority_level="High",
-            log_status="PENDING",
-            attempt_count=0,
-            ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
-        )
-        db.add(new_log)
-        db.flush()
-        pending_log_id = new_log.log_id
+    if order.priority == "High":
+        if not order.logs:
+            new_log = OrderLog(
+                order_id=order.order_id,
+                priority_level="High",
+                log_status="PENDING",
+                attempt_count=0,
+                ai_model_used=settings.OPENAI_MODEL or "gpt-4o-mini",
+            )
+            db.add(new_log)
+            db.flush()
+            pending_log_id = new_log.log_id
+        else:
+            has_active_or_completed = any(
+                log.log_status in {"COMPLETED", "PROCESSING", "PENDING"} for log in order.logs
+            )
+            if not has_active_or_completed and all(log.log_status == "FAILED" for log in order.logs):
+                latest_failed_log = max(order.logs, key=lambda l: l.log_id)
+                latest_failed_log.priority_level = "High"
+                latest_failed_log.log_status = "PENDING"
+                latest_failed_log.error_message = None
+                pending_log_id = latest_failed_log.log_id
 
     db.commit()
+    db.expire(order, ["logs"])
```

---

## 6. Xác nhận Bảo toàn Database Schema & API Contract

- **Database Schema**: **KHÔNG THAY ĐỔI** — không thêm/xóa/đổi tên bất kỳ bảng, cột, khóa, index, constraint hay trigger nào; dữ liệu thật trên `SHOEX_DB` giữ nguyên 100%.
- **API & Route Contract**: **KHÔNG THAY ĐỔI** — toàn bộ URL (`/api/v1/orders`, `/api/v1/order-logs/{log_id}/retry`, `/admin/orders/*`, `/admin/order-logs/{log_id}/retry`), phương thức HTTP, tên hàm, chữ ký tham số và cấu trúc Response giữ nguyên 100%.
- **Phạm vi**: Đã dừng sau khi hoàn thiện trọn vẹn **Nhóm A**, chưa chuyển sang **Nhóm B**.
