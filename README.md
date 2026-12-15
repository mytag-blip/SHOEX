# SHOEX – Website Thương Mại Điện Tử Bán Giày Tích Hợp AI (ITA203 Assignment)

[![CI](https://github.com/mytag-blip/SHOEX/actions/workflows/ci.yml/badge.svg)](https://github.com/mytag-blip/SHOEX/actions/workflows/ci.yml)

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
- **Khách hàng (Storefront)**: Trang chủ, Danh sách sản phẩm, Tìm kiếm & Lọc theo Danh mục/Thương hiệu/Size/Màu/Giá, Chi tiết sản phẩm với **chọn Màu và Size riêng** (ảnh đổi theo màu, 4 góc chụp mỗi màu), **gợi ý size** theo chiều dài bàn chân, **giày tương tự** (hệ gợi ý ML), Giỏ hàng (quan hệ `1-1` với User), Đặt hàng tự động trừ tồn kho, Thanh toán **COD / chuyển khoản / VNPay**, Theo dõi đơn hàng **cập nhật trực tiếp**, **email xác nhận / đổi trạng thái qua SMTP**, **Đánh giá sản phẩm kèm ảnh** sau khi nhận hàng, **trợ lý chat “Hỏi SHOEX”** (tư vấn và **đặt hàng bằng câu nói**: “mua 2 đôi Vomero size 42”), **Giày yêu thích ♥**, **So sánh tối đa 3 đôi**, **Mã giảm giá** và **Flash sale đếm ngược**.
- **Quản trị viên (Admin Portal)**: Dashboard doanh thu & biểu đồ bán hàng, Quản lý Đơn hàng + tạo nhanh đơn hàng AI (`ASM Direct Mode`), Nhật ký `OrderLogs` & nút Thử lại (`Retry`), CRUD Sản phẩm & Tồn kho theo Size/Màu (ảnh theo màu, upload **Supabase Storage**), CRUD Danh mục, Quản lý Khách hàng, Kiểm duyệt đánh giá, **Giám sát Model AI** (`/admin/ml`), **Dự báo & Nhập hàng**, **Rủi ro đơn COD**, **Mã giảm giá & Flash sale**, **Báo cáo Excel / PDF**, **Nhân viên & phân quyền** (Kho, CSKH), **Nhật ký thao tác**, Đề xuất phát triển (hoàn thành 100%).

### 1.3. Các mô hình AI trong dự án
| Mô hình | Dùng để | Ở đâu |
|---|---|---|
| TF-IDF + LogisticRegression (`.pkl`) | Phân loại ưu tiên đơn hàng High/Medium/Low (ASM) | `app/ai/ml_classifier.py` |
| OpenAI `gpt-4o-mini` (có mẫu dự phòng) | Soạn email cho đơn ưu tiên cao (ASM) | `app/ai/openai_mailer.py` |
| TF-IDF từ + ký tự → LogisticRegression (`.pkl`) | Phân tích cảm xúc đánh giá | `app/ai/sentiment.py` |
| Gợi ý lai (nội dung + mua cùng + độ phổ biến) | “Giày tương tự”, “Gợi ý cho bạn” | `app/ai/recommender.py` |
| Holt / trung bình trượt (tự chọn bằng backtest) | Dự báo nhu cầu & đề xuất nhập hàng | `app/ai/forecast.py` |
| Điểm luật + LogisticRegression kiểm chứng | Rủi ro đơn COD (bom hàng) | `app/ai/cod_risk.py` |
| OpenAI function calling + bộ nhận diện ý định dự phòng | Trợ lý chat “Hỏi SHOEX” (tìm giày, size, đơn hàng, chính sách) | `app/ai/chatbot.py` |

---

## 2. Cấu trúc Thư mục Dự án

```text
SHOEX/
├── api/                        # Entrypoint Serverless cho Vercel (api/index.py)
├── app/                        # Mã nguồn ứng dụng web FastAPI chính
│   ├── main.py                 # Khởi tạo FastAPI, Middleware & đăng ký Router
│   ├── core/                   # Cấu hình (.env), kết nối DB, bảo mật, logging
│   ├── models/                 # SQLAlchemy 2.0 ORM Models (12 bảng)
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
│   ├── sqlserver/              # Schema, dữ liệu mẫu & kiểm thử cho SQL Server
│   └── migrations/             # Nâng cấp CSDL đã có (ảnh theo màu, đánh giá, thanh toán)
├── docs/                       # Tài liệu dự án & tài nguyên môn học
│   ├── architecture/           # Tổng quan, kiến trúc & quyết định kỹ thuật
│   ├── assignment/             # Đề bài ITA203 & Slide thuyết trình
│   ├── database/               # Thiết kế, kế hoạch & thẩm định CSDL
│   ├── planning/               # Lộ trình, trạng thái & danh sách task
│   └── reports/                # Báo cáo kiểm thử & báo cáo UI/UX
├── ml_training/                # Dữ liệu, script huấn luyện & báo cáo đánh giá ML
├── scripts/                    # Dữ liệu demo, tạo ảnh giày theo màu, smoke test bản deploy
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

> Làm theo đúng thứ tự dưới đây trên máy **Windows**. Mỗi thành viên làm một lần; các lần sau chỉ cần bước 3.5.

### 3.1. Cài sẵn phần mềm
- **Python 3.11+** (khi cài nhớ tích *Add python.exe to PATH*) và **Git**.
- **SQL Server** (bản *Express* hoặc *Developer*, miễn phí) + **SQL Server Management Studio (SSMS)**.
- **ODBC Driver 18 for SQL Server** (app dùng driver này để kết nối).

### 3.2. Tải code và cài thư viện
```powershell
git clone https://github.com/mytag-blip/SHOEX.git
cd SHOEX
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
> Nếu PowerShell báo lỗi *running scripts is disabled*, chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` rồi kích hoạt lại `.venv`.
> Các model `.pkl` được huấn luyện bằng **scikit-learn 1.8** — `requirements.txt` đã chốt đúng phiên bản này.

### 3.3. Tạo file cấu hình `.env`
```powershell
copy .env.example .env
```
Mở `.env` và sửa **`SQL_SERVER_HOST`** thành tên SQL Server trên máy bạn — chính là ô *Server name* khi đăng nhập SSMS (ví dụ `localhost` hoặc `.\SQLEXPRESS`). Để trống `DATABASE_URL`. App đăng nhập SQL Server bằng **tài khoản Windows** (không cần mật khẩu).
> ⚠️ **Không commit file `.env`** (đã có trong `.gitignore`).

### 3.4. Tạo cơ sở dữ liệu (một lần)
Trong SSMS, mở và bấm **Execute** lần lượt:
1. `database\sqlserver\SHOEX_DATABASE_SQLSERVER_DEV.sql` — tự tạo `SHOEX_DB` và toàn bộ bảng.
2. `database\sqlserver\SHOEX_SAMPLE_DATA_SQLSERVER.sql` — dữ liệu mẫu (giày, size/màu, tài khoản, đơn hàng).

Tùy chọn — thêm nhiều dữ liệu demo (16 mẫu giày, đủ size 38–44, khách hàng, đơn hàng, đánh giá):
```powershell
python scripts/seed_demo_data.py
python scripts/seed_more_products.py
```
`seed_more_products.py` thêm 15 mẫu giày nữa (25 phối màu, đủ size 38–44, tổng đúng 500 đôi); cả hai script chạy lại nhiều lần an toàn. Ảnh của mọi phối màu đã có sẵn trong `app/static/images/shoes/`.
> Thư mục `database\migrations\` **chỉ dành cho CSDL đã tạo từ phiên bản cũ** (chạy để bổ sung cột/bảng mới): ảnh theo màu, đánh giá, thanh toán VNPay, **khuyến mãi** (wishlist, mã giảm giá, flash sale) và **phân quyền nhân viên + nhật ký thao tác**. Các file đều chạy lại nhiều lần an toàn. CSDL tạo mới bằng 2 file trên đã có đủ.

### 3.4b. Chạy bằng Docker (không cần cài SQL Server / Python)
Cần Docker Desktop. Một lệnh dựng PostgreSQL 16 (nạp sẵn schema + dữ liệu mẫu), Redis và web:
```powershell
docker compose up --build
```
Mở http://localhost:8000 (tài khoản demo như mục 3.5). Xóa sạch CSDL Docker: `docker compose down -v`.

### 3.4c. Quản lý phiên bản CSDL bằng Alembic
- CSDL **mới, trống**: `python -m alembic upgrade head` (dựng đủ 16 bảng từ model).
- CSDL đã tạo bằng file SQL: chạy **một lần** `python -m alembic stamp head`, sau đó mỗi lần có thay đổi: `python -m alembic upgrade head`.
- Sửa model → tạo revision: `python -m alembic revision --autogenerate -m "mô tả"`. Test `test_alembic_builds_the_schema_and_matches_the_models` báo lỗi nếu quên.
- Mặc định Alembic dùng CSDL trong `.env`; chỉ định khác bằng `ALEMBIC_DATABASE_URL`.

### 3.5. Chạy website
```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```
- **Cửa hàng**: http://127.0.0.1:8000
- **Quản trị**: http://127.0.0.1:8000/admin — `admin@shoex.vn` / `admin123`
- **Khách hàng mẫu**: `minh.nguyen@gmail.com` / `customer123`
- Hai mật khẩu demo này **chỉ dùng được trên máy cá nhân**. Trên production chúng bị từ chối — xem mục 3.10.
- Database tạo từ dữ liệu mẫu **cũ** (trước 12/2026) mà không đăng nhập được: chạy `python scripts/upgrade_demo_password_hashes.py --apply`.
- **Swagger UI**: http://127.0.0.1:8000/docs — bấm **Authorize**, nhập `X-API-Key` = giá trị `APP_API_KEY` trong `.env`.
- **Thanh toán VNPay** trên máy cá nhân dùng **cổng mô phỏng** (không trừ tiền); muốn dùng sandbox VNPay thật thì điền `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET` trong `.env`.
- **Mã giảm giá mẫu**: `SHOEX10` (giảm 10%, tối đa 300.000₫, đơn từ 1 triệu), `GIAM200K` (đơn từ 3 triệu), `FLASH25` (flash sale, hiện đếm ngược trên trang chủ).
- **Tài khoản nhân viên**: admin tạo ở **Nhân viên & Phân quyền** (`/admin/staff`) với vai trò *Nhân viên kho* hoặc *Nhân viên CSKH* — mỗi vai trò chỉ mở được đúng các trang của mình.
- **Email thật** (tùy chọn): điền `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME`, `SMTP_PASSWORD` (Gmail **App Password**) trong `.env`, rồi bấm **Gửi email thử tới tôi** ở trang Nhật ký Email. Không điền thì email chỉ được ghi log.
- **Redis** (tùy chọn): `REDIS_URL=redis://localhost:6379/0` để cache và giới hạn tần suất dùng chung giữa nhiều tiến trình; không có thì dùng bộ nhớ trong.

### 3.6. Chạy kiểm thử tự động
```powershell
python -m unittest discover -s tests -v
```
Kết quả mong đợi: **tất cả test OK** (GitHub Actions cũng tự chạy toàn bộ test trên PostgreSQL ở mỗi lần push / Pull Request — xem tab **Actions**). (Một số test tích hợp dùng `SHOEX_DB` thật và tài khoản `admin@shoex.vn`.)

### 3.7. Dùng chung một CSDL trên Supabase (không cần cài SQL Server)
1. Một thành viên tạo project Supabase, vào **SQL Editor** chạy `database/postgres/SHOEX_DATABASE_SCHEMA.sql` rồi `database/postgres/SHOEX_SAMPLE_DATA_POSTGRES.sql`.
2. Gửi **riêng** chuỗi kết nối Transaction Pooler (cổng `6543`) cho cả nhóm, mỗi người điền vào `DATABASE_URL` trong `.env` của mình.

### 3.8. Làm việc nhóm với Git
```powershell
git pull                         # luôn lấy code mới nhất trước khi làm
git switch -c ten-ban/tinh-nang  # mỗi người làm trên nhánh riêng
git add . ; git commit -m "Mô tả thay đổi"
git push -u origin ten-ban/tinh-nang
```
Sau đó tạo **Pull Request** trên GitHub vào `main`; không sửa thẳng trên `main`.

### 3.9. Huấn luyện lại các mô hình ML (đã có sẵn trong `app/ai/artifacts/`)
```powershell
python ml_training/train_priority_model.py
python ml_training/train_sentiment_model.py
```

### 3.10. Deploy lên Vercel + Supabase
Làm theo [docs/final_delivery/FINAL_DEPLOYMENT_GUIDE.md](docs/final_delivery/FINAL_DEPLOYMENT_GUIDE.md) (mục 3–5). Lưu ý cho bản hiện tại:
- Bắt buộc đặt biến môi trường **`SECRET_KEY`** (≥ 24 ký tự) và **`APP_API_KEY`** (≥ 16 ký tự) — ở production app **từ chối khởi động** nếu dùng giá trị mặc định.
- **Đặt mật khẩu thật cho tài khoản admin.** Mật khẩu demo `admin123` / `customer123` đã công khai trong repo nên production **từ chối đăng nhập** bằng chúng. Chạy trên máy với `DATABASE_URL` trỏ tới Supabase:
  ```powershell
  $env:DATABASE_URL = "postgresql://..."
  python scripts/set_password.py admin@shoex.vn --generate
  ```
  Script in mật khẩu ngẫu nhiên một lần — lưu lại ngay. Bỏ `--generate` để tự gõ mật khẩu (nhập ẩn, không lưu vào lịch sử lệnh).
- Nếu CSDL Supabase được tạo từ phiên bản cũ: chạy các file `database/migrations/*_postgres.sql`.
- Muốn bật VNPay: đặt `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET` và `PUBLIC_BASE_URL` (ví dụ `https://<ten-app>.vercel.app`).
- Email và giới hạn tần suất dùng chung (tùy chọn): `SMTP_*`, `REDIS_URL` (ví dụ Upstash Redis).

Kiểm tra bản deploy:
```powershell
python scripts/smoke_test_deploy.py --base-url https://<ten-app>.vercel.app --api-key <APP_API_KEY>
```
