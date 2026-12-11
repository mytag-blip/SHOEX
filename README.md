# SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI (ITA203 Assignment)

Hệ thống thương mại điện tử chuyên bán giày tích hợp Trí tuệ Nhân tạo (**Machine Learning Phân loại Độ ưu tiên Đơn hàng `.pkl`** & **OpenAI API Tự động Soạn Email qua `FastAPI BackgroundTasks`**), đáp ứng đầy đủ 100% yêu cầu của đề bài **ITA203 – Phát triển ứng dụng AI với Python**.

---

## 1. Tính năng Chính

### 1.1. Các Module Bắt buộc theo ASM (`docs/assignment/ITA203-Assignment.pdf`)
- **Module 1 – Quản lý Đơn hàng (`Orders`)**:
  - Xây dựng bằng **FastAPI & SQLAlchemy 2.0 ORM**.
  - Bảng `orders` giữ nguyên 5 trường bắt buộc: `order_id`, `customer_name`, `product_description`, `priority` (`High`/`Medium`/`Low`), `status`.
- **Module 2 – AI Phân loại Đơn hàng (`.pkl`)**:
  - Tiền xử lý & Vector hóa `product_description` bằng `TfidfVectorizer` (hỗ trợ cả `CountVectorizer`).
  - Huấn luyện và đánh giá thực nghiệm 3 mô hình (`RandomForestClassifier`, `LogisticRegression`, `DecisionTreeClassifier`), lưu và nạp từ file `.pkl` (`app/ai/artifacts/tfidf_vectorizer.pkl` & `priority_model.pkl`).
- **Module 3 – Tự động Soạn thảo Phản hồi (`OpenAI API` + `BackgroundTasks` $\rightarrow$ `OrderLogs`)**:
  - Khi đơn hàng có `priority == "High"`, kích hoạt `FastAPI BackgroundTasks` (với `SessionLocal()` độc lập) gọi **OpenAI API** để soạn email phản hồi ưu tiên và lưu vào bảng `OrderLogs` (`order_logs`) theo vòng đời trạng thái `PENDING` $\rightarrow$ `PROCESSING` $\rightarrow$ `COMPLETED` / `FAILED` (có cơ chế Retry và Fallback Email an toàn).
- **Module 4 & Tiêu chí `Y3`, `Y4` – Bảo mật & Triển khai**:
  - Hỗ trợ kết nối kép: **Microsoft SQL Server (`SHOEX_DB`)** cho môi trường phát triển cục bộ và **Supabase PostgreSQL qua Supavisor (cổng `6543`)** cho môi trường Serverless trên **Vercel** (`vercel.json`, `api/index.py`).
  - Bảo mật REST API (`/api/v1/...`) bằng Header **`X-API-Key`** và bảo mật giao diện Web SSR bằng **HttpOnly Signed Session Cookie + CSRF Token**.

### 1.2. Chức năng Thương mại Điện tử Bán Giày SHOEX
- **Khách hàng (Storefront)**: Trang chủ, Danh sách sản phẩm, Tìm kiếm & Lọc theo Danh mục/Thương hiệu/Size giày, Chi tiết sản phẩm chọn Size & Màu, Giỏ hàng (quan hệ `1-1` với User), Đặt hàng tự động trừ tồn kho và lưu giá tại thời điểm mua (`order_details.unit_price`), Theo dõi đơn hàng & Xem email phản hồi AI.
- **Quản trị viên (Admin Portal)**: Dashboard thống kê doanh thu & báo cáo thực nghiệm ML, Quản lý Đơn hàng + Chế độ tạo nhanh đơn hàng AI (`ASM Direct Mode`), Xem Nhật ký `OrderLogs` & Nút Thử lại (`Retry`), CRUD Sản phẩm & Tồn kho theo Size/Màu (hỗ trợ upload ảnh lên **Supabase Storage**), CRUD Danh mục, Quản lý Khách hàng.

---

## 2. Cấu trúc Thư mục Dự án

```text
SHOEX/
├── api/                        # Entrypoint Serverless cho Vercel (api/index.py)
├── app/                        # Mã nguồn ứng dụng web FastAPI chính
│   ├── main.py                 # Khởi tạo FastAPI, Middleware & đăng ký Router
│   ├── core/                   # Cấu hình (.env), kết nối DB, bảo mật, logging
│   ├── models/                 # SQLAlchemy 2.0 ORM Models (10 bảng)
│   ├── schemas/                # Pydantic Schemas (validate dữ liệu API)
│   ├── services/               # Tầng nghiệp vụ (Auth, Cart, Order, Product, Dashboard, Storage)
│   ├── routers/                # Định tuyến HTTP tách riêng 2 lớp
│   │   ├── api/                # RESTful API (/api/v1/...)
│   │   └── web/                # Giao diện Web SSR (Storefront, Auth, Admin)
│   ├── ai/                     # Phân loại ML (.pkl), tiền xử lý & OpenAI Mailer
│   ├── tasks/                  # Tác vụ nền (BackgroundTasks -> OrderLogs)
│   ├── static/                 # Tài nguyên tĩnh (CSS, JS, ảnh SVG)
│   └── templates/              # Giao diện HTML Jinja2 (store, admin, auth, layouts)
├── database/                   # Kịch bản SQL (tách riêng theo hệ quản trị)
│   ├── postgres/               # Schema + dữ liệu mẫu cho Supabase PostgreSQL
│   └── sqlserver/              # Schema, dữ liệu mẫu & kiểm thử cho SQL Server
├── docs/                       # Tài liệu dự án & tài nguyên môn học
│   ├── architecture/           # Tổng quan, kiến trúc & quyết định kỹ thuật
│   ├── assignment/             # Đề bài ITA203 & Slide thuyết trình
│   ├── database/               # Thiết kế, kế hoạch & thẩm định CSDL
│   ├── planning/               # Lộ trình, trạng thái & danh sách task
│   └── reports/                # Báo cáo kiểm thử & báo cáo UI/UX
├── ml_training/                # Dữ liệu, script huấn luyện & báo cáo đánh giá ML
├── scripts/                    # Công cụ vận hành (smoke test bản deploy Vercel)
├── tests/                      # Kiểm thử đơn vị & kiểm thử tích hợp tự động
├── .env.example                # Mẫu biến môi trường
├── .gitignore
├── CHANGELOG.md
├── README.md
├── requirements.txt
└── vercel.json
```

---

## 3. Hướng dẫn Cài đặt & Chạy Ứng dụng

### 3.1. Cài đặt thư viện
```powershell
cd E:\CNTT\SHOEX
pip install -r requirements.txt
```

### 3.2. Huấn luyện lại Mô hình ML (`.pkl`) (Đã huấn luyện sẵn trong `app/ai/artifacts/`)
```powershell
python ml_training/train_priority_model.py
```

### 3.3. Khởi động FastAPI Server
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- **Giao diện Cửa hàng SHOEX**: `http://127.0.0.1:8000`
- **Giao diện Quản trị Admin**: `http://127.0.0.1:8000/admin`
  - Tài khoản Admin mẫu: `admin@shoex.vn` / Mật khẩu: `admin123`
  - Tài khoản Khách hàng mẫu: `minh.nguyen@gmail.com` / Mật khẩu: `customer123`
- **Tài liệu Swagger UI (`/docs`)**: `http://127.0.0.1:8000/docs`
  - Nhấn nút **Authorize** trên `/docs` và nhập `X-API-Key`: `shoex-asm-secret-api-key-2026` (hoặc giá trị `APP_API_KEY` trong `.env`).

### 3.4. Chạy Kiểm thử Tự động
```powershell
$env:PYTHONPATH="E:\CNTT\SHOEX"
python -m unittest discover -s tests -p "test_*.py" -v
```

### 3.5. Deploy lên Vercel + Supabase và kiểm tra
Làm theo [docs/final_delivery/FINAL_DEPLOYMENT_GUIDE.md](docs/final_delivery/FINAL_DEPLOYMENT_GUIDE.md) (mục 3–5), sau đó chạy:
```powershell
python scripts/smoke_test_deploy.py --base-url https://<ten-app>.vercel.app --api-key <APP_API_KEY>
```
