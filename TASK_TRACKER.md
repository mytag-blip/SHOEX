# TASK TRACKER — Danh sách Nhiệm vụ Dự án SHOEX

| Mã Task | Tên Nhiệm vụ | Giai đoạn | Trạng thái | Ghi chú / Kết quả |
| :---: | :--- | :---: | :---: | :--- |
| **T-01** | Kiểm tra cấu trúc 10 bảng, PK, FK, 38 CHECK Constraints và 8 Triggers trên `SHOEX_DB` | Stage 1 | `COMPLETED` | Khớp 100% với `SHOEX_DATABASE_SQLSERVER_DEV.sql` |
| **T-02** | Tạo script dữ liệu mẫu idempotent `SHOEX_SAMPLE_DATA_SQLSERVER.sql` và nạp vào `SHOEX_DB` | Stage 1 | `COMPLETED` | Đã chạy 2 lần liên tiếp, 0 trùng lặp |
| **T-03** | Tạo và thực thi bộ kiểm thử SQL `SHOEX_DATABASE_TEST.sql` (Phần A–F & CRUD 8 bảng) | Stage 1 | `COMPLETED` | 9/9 Negative Constraint Tests REJECTED_OK, CRUD PASS |
| **T-04** | Xây dựng tầng `app/core/` (`config.py`, `database.py`, `security.py`, `logging_config.py`) | Stage 2 | `COMPLETED` | Hỗ trợ SQL Server `SHOEX_DB` & Supabase cổng `6543` |
| **T-05** | Xây dựng 10 SQLAlchemy 2.0 ORM Models trong `app/models/` | Stage 2 | `COMPLETED` | Giữ nguyên 5 trường bắt buộc của bảng `orders` theo ASM |
| **T-06** | Tạo tập dữ liệu 540 mẫu & huấn luyện mô hình ML `.pkl` (`train_priority_model.py`) | Stage 3 | `COMPLETED` | Xuất `tfidf_vectorizer.pkl`, `priority_model.pkl`, `evaluation_report.json` |
| **T-07** | Xây dựng `ml_classifier.py`, `openai_mailer.py` và `order_background.py` (`BackgroundTasks`) | Stage 3 | `COMPLETED` | Session DB độc lập, trạng thái `PENDING` -> `PROCESSING` -> `COMPLETED`/`FAILED` |
| **T-08** | Xây dựng tầng `app/services/` & `app/schemas/` (Pydantic v2) | Stage 4 | `COMPLETED` | Bao gồm `storage_service.py` cho Supabase Storage |
| **T-09** | Xây dựng REST API Routers (`api_orders.py`, `api_products.py`) bảo vệ bằng `X-API-Key` | Stage 4 | `COMPLETED` | Tích hợp Swagger `/docs` Authorize |
| **T-10** | Xây dựng Web SSR Routers & Jinja2 Templates cho Storefront và Admin Portal | Stage 5 | `COMPLETED` | Bảo vệ bằng Session Cookie + CSRF Token |
| **T-11** | Viết và chạy bộ kiểm thử tự động `tests/test_ml_classifier.py` & `tests/test_integration.py` | Stage 6 | `COMPLETED` | 7/7 tests PASS trên `SHOEX_DB` thật, 0 dữ liệu rác |
| **T-12** | Hoàn thiện `vercel.json`, `api/index.py`, `.env.example`, `README.md` và các tài liệu quản lý | Stage 6 | `COMPLETED` | Sẵn sàng bàn giao và bảo vệ ASM |
