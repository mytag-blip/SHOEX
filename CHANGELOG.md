# CHANGELOG — Lịch sử Thay đổi Dự án SHOEX

## [1.0.0] — 2026-11-25

### Added
- **Database & Sample Data (`E:\CNTT\SHOEX`)**:
  - `SHOEX_DATABASE_DESIGN.md`, `SHOEX_DATABASE_SCHEMA.sql` (PostgreSQL DDL), `SHOEX_DATABASE_REVIEW.md`.
  - `SHOEX_SAMPLE_DATA_SQLSERVER.sql`: Kịch bản nạp dữ liệu mẫu idempotent có `TRANSACTION` và `TRY...CATCH` cho 10 bảng trên Microsoft SQL Server (`SHOEX_DB`).
  - `SHOEX_DATABASE_TEST.sql` & `SHOEX_DATABASE_TEST_REPORT.md`: Bộ kiểm thử SQL toàn diện (Phần A–F và CRUD + Trigger trên 8 bảng chính).
- **Backend Core & SQLAlchemy 2.0 ORM (`app/core/`, `app/models/`)**:
  - `app/core/config.py`, `app/core/database.py`, `app/core/security.py`, `app/core/logging_config.py`.
  - 10 SQLAlchemy 2.0 ORM Models (`User`, `Category`, `Product`, `ProductImage`, `ProductVariant`, `Cart`, `CartItem`, `Order`, `OrderDetail`, `OrderLog`).
- **AI & Background Processing (`ml_training/`, `app/ai/`, `app/tasks/`)**:
  - `ml_training/train_priority_model.py`, `ml_training/dataset/shoe_orders_training.csv`, `ml_training/evaluation_report.json`.
  - `app/ai/artifacts/tfidf_vectorizer.pkl` & `app/ai/artifacts/priority_model.pkl`.
  - `app/ai/preprocessor.py`, `app/ai/ml_classifier.py`, `app/ai/openai_mailer.py`.
  - `app/tasks/order_background.py`: Tác vụ `BackgroundTasks` sử dụng `SessionLocal()` độc lập và máy trạng thái 4 bước trong bảng `OrderLogs`.
- **Services, REST APIs & Web SSR UI (`app/services/`, `app/routers/`, `app/templates/`, `app/static/`)**:
  - REST APIs tại `/api/v1/orders`, `/api/v1/order-logs`, `/api/v1/ai/predict-priority`, `/api/v1/products`, `/api/v1/categories`, `/api/v1/health`.
  - Giao diện Storefront và Admin Portal hoàn chỉnh kèm CSRF Protection.
- **Testing & Deployment (`tests/`, `api/index.py`, `vercel.json`, `README.md`)**:
  - Bộ kiểm thử tự động `tests/test_ml_classifier.py` và `tests/test_integration.py` (7/7 PASS).
