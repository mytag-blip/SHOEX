# PROJECT STATUS — Trạng thái Tổng thể Dự án SHOEX

- **Cập nhật lần cuối**: 25/11/2026
- **Thư mục dự án**: `E:\CNTT\SHOEX`
- **Trạng thái tổng thể**: `COMPLETED` (Sẵn sàng chạy Local với `SHOEX_DB` trên SQL Server và sẵn sàng Deploy lên Vercel + Supabase PostgreSQL cổng `6543` khi cấu hình `DATABASE_URL` & `OPENAI_API_KEY`).

---

## 1. Bảng Trạng thái Các Phân hệ Cốt lõi

| Phân hệ (Module) | Trạng thái | Bằng chứng Kiểm thử Thực tế |
| :--- | :---: | :--- |
| **1. Database & Dữ liệu Mẫu (`SHOEX_DB`)** | `COMPLETED` | 10 bảng, 10 PKs, 10 FKs, 38 CHECK Constraints, 8 Active Triggers. Dữ liệu mẫu idempotent (`5 categories, 6 users, 10 products, 10 images, 20 variants, 4 carts, 5 cart_items, 4 orders, 4 order_details, 2 order_logs`). `SHOEX_DATABASE_TEST.sql` PASS 100%. |
| **2. Tầng Core & SQLAlchemy 2.0 ORM (`app/core/`, `app/models/`)** | `COMPLETED` | Dual-dialect Engine hỗ trợ cả SQL Server (`SHOEX_DB`) và Supabase PostgreSQL (Supavisor cổng `6543` với `NullPool`). 10 ORM models khớp 1-1 với schema DB. |
| **3. Module Machine Learning (`.pkl`) (`app/ai/`, `ml_training/`)** | `COMPLETED` | Huấn luyện 540 mẫu (Train 432 / Test 108) với `TfidfVectorizer` + 3 mô hình (`RandomForestClassifier`, `LogisticRegression`, `DecisionTreeClassifier`). Xuất file `tfidf_vectorizer.pkl` & `priority_model.pkl`. Unit tests `test_ml_classifier.py` PASS 3/3. |
| **4. Module OpenAI Email & `BackgroundTasks` (`app/ai/openai_mailer.py`, `app/tasks/order_background.py`)** | `COMPLETED` | Máy trạng thái 4 bước (`PENDING` $\rightarrow$ `PROCESSING` $\rightarrow$ `COMPLETED` / `FAILED`) trong bảng `order_logs`, sử dụng `SessionLocal()` độc lập, timeout `6.0s`, in-task retry, fallback email tự động và endpoint/nút Retry. |
| **5. Bảo mật API Key, Session & CSRF (`app/core/security.py`)** | `COMPLETED` | Tách biệt hoàn toàn `X-API-Key` cho REST API (`/api/v1/...`) và `HttpOnly Session Cookie + CSRF Token` cho Web SSR. Không lộ `APP_API_KEY` hay `OPENAI_API_KEY` ở HTML/JS. |
| **6. Giao diện Web SSR (Storefront & Admin Portal)** | `COMPLETED` | Đầy đủ trang Khách hàng (Trang chủ, Danh sách & Lọc giày, Chi tiết chọn Size/Màu, Giỏ hàng, Đặt hàng, Theo dõi đơn & Email AI) và trang Admin (Dashboard & ML Report, Quản lý Đơn hàng & ASM Direct Mode, Nhật ký `OrderLogs` + Retry, Sản phẩm & Tồn kho, Danh mục, Khách hàng). |
| **7. Cấu hình Triển khai Vercel (`vercel.json`, `api/index.py`)** | `COMPLETED` | Đã cấu hình sẵn `vercel.json`, `api/index.py`, `.env.example`, `requirements.txt` và `README.md`. |
