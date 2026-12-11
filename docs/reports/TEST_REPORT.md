# TEST REPORT — Báo cáo Kiểm thử Tự động Toàn Hệ thống SHOEX

> Báo cáo chi tiết bản chuẩn bảo vệ cũng được đồng bộ tại `docs/defense/TEST_REPORT.md`.

- **Thời gian kiểm thử mới nhất**: 07/12/2026
- **Môi trường kiểm thử**: Python 3.14.2 · FastAPI 0.136.3 · SQLAlchemy 2.0.50 · Scikit-learn 1.8.0 · Microsoft SQL Server 2025 (`KHOAMA / SHOEX_DB`)

---

## 1. Tổng hợp Kết quả Kiểm thử

| Nhóm Kiểm thử | File / Lệnh Thực thi | Số lượng Test | Kết quả | Thời gian |
| :--- | :--- | :-: | :---: | :-: |
| **1. Python Syntax Check** | `python -m compileall -q app api ml_training tests` | Toàn bộ source | **PASS** | <1s |
| **2. Unit Tests Core, Security, OpenAI Mock & Vercel Config** | `tests/test_unit_core.py` | 8 unit tests | **PASS (8/8)** | ~0.4s |
| **3. Unit & Generalization Tests ML (`.pkl`)** | `tests/test_ml_classifier.py` | 4 ML tests | **PASS (4/4)** | ~0.5s |
| **4. Integration Tests API, DB, Async BackgroundTasks, SSR & RBAC** | `tests/test_integration.py` | 6 integration suites | **PASS (6/6)** | ~5.5s |
| **TỔNG CỘNG (`unittest discover`)** | `python -m unittest discover -s tests -p "test_*.py" -v` | **18 automated tests** | **18/18 PASS (100%)** | **6.419s** |

---

## 2. Kết quả Đánh giá Mô hình ML (`ml_training/evaluation_report.json`)

- **Tập dữ liệu**: `ml_training/dataset/shoe_orders_training.csv` (**900 mẫu**: `300 High`, `300 Medium`, `300 Low`), dùng chung pool 14 mẫu giày trên cả 3 lớp (0% product-name bias).
- **Chiến lược chia**: Stratified Group Split 80/20 (**720 Train / 180 Unseen-Template Test**) + **5-Fold StratifiedGroupKFold Pipeline CV**.
- **Kết quả thực nghiệm**:
  - **`LogisticRegression`** (Đã chọn xuất ra `app/ai/artifacts/priority_model.pkl` — **36 KB**):
    - Held-out Unseen Test Accuracy & Macro F1: **1.0000** (support 60/lớp)
    - 5-Fold Group CV Macro F1: **0.9581 ± 0.0340**
  - **`RandomForestClassifier`**: 5-Fold Group CV Macro F1 = **0.8908 ± 0.0798**
  - **`DecisionTreeClassifier`**: 5-Fold Group CV Macro F1 = **0.6644 ± 0.2420**
- **Kiểm thử tổng quát hóa ngoài tập mẫu**: **13/13 kịch bản** (Việt/Anh, giày đắt giao thường → `Low`, giày rẻ giao gấp → `High`) PASS 100%.

---

## 3. Hạng mục Cloud Chưa Xác minh Trực tiếp ở Local
- Gọi OpenAI API live với `OPENAI_API_KEY` thật (hiện đã pass mock HTTP 200 & timeout fallback).
- Kết nối trực tiếp Supabase PostgreSQL (cổng `6543`) và kiểm thử live trên đường dẫn `.vercel.app`.
