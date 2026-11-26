# SHOEX SYSTEM ARCHITECTURE — Kiến trúc Hệ thống & Luồng Xử lý AI

Tài liệu này mô tả kiến trúc kỹ thuật chi tiết và đồng nhất của hệ thống **SHOEX**, bao gồm sơ đồ kiến trúc phân tầng, cấu trúc thư mục chuẩn, thiết kế từng thành phần (SSR Frontend, FastAPI Routers, Services, SQLAlchemy Models, Supabase Storage cho ảnh sản phẩm, ML `.pkl`, OpenAI Module, BackgroundTasks với máy trạng thái và cơ chế thử lại trên Vercel, Tách biệt API Key Authentication & Admin Session kèm CSRF Protection, Logging) và cấu hình triển khai Serverless trên **Vercel + Supabase Supavisor (cổng 6543)**.

---

## 1. Kiến trúc Tổng thể Hệ thống (High-Level Architecture)

Hệ thống SHOEX được thiết kế theo mô hình **Modular Monolith định hướng Serverless (Serverless-First Layered Architecture)** trên nền tảng **FastAPI**:

```mermaid
flowchart TB
    subgraph Client_Layer ["1. Tầng Giao diện & Client (Browser / Swagger / API Client)"]
        StoreUI["SHOEX Storefront UI<br/>(Jinja2 SSR + CSRF Token)"]
        AdminUI["SHOEX Admin Portal<br/>(Jinja2 SSR + Admin Session + CSRF Token)"]
        SwaggerUI["FastAPI Swagger /docs & External Client<br/>(REST API + Header X-API-Key)"]
    end

    subgraph Vercel_Serverless ["2. Nền tảng Vercel Serverless Python Runtime (vercel.json)"]
        Entry["api/index.py -> app/main.py (FastAPI Application)"]

        subgraph Router_Layer ["Tầng Điều hướng (FastAPI Routers)"]
            WebRouter["Web SSR Routers<br/>(web_store.py, web_auth.py, web_admin.py)"]
            ApiRouter["REST API Routers (/api/v1)<br/>(api_orders.py, api_products.py, api_auth.py)"]
        end

        subgraph Security_Layer ["Tầng Bảo mật & Phân quyền Độc lập (app/core/security.py)"]
            ApiKeyGuard["verify_api_key (CHỈ dành cho REST API)<br/>(Header: X-API-Key == APP_API_KEY)"]
            SessionGuard["require_customer / require_admin (CHỈ dành cho Web SSR)<br/>(HttpOnly Signed Session Cookie + CSRF Token)"]
        end

        subgraph Service_Layer ["Tầng Nghiệp vụ (app/services/)"]
            OrderService["order_service.py<br/>(Tạo đơn, khởi tạo OrderLogs PENDING, trừ tồn kho)"]
            ProductService["product_service.py<br/>(CRUD Danh mục, Giày, Size/Màu/Stock)"]
            StorageService["storage_service.py<br/>(Upload ảnh lên Supabase Storage -> Lấy Public URL)"]
            CartService["cart_service.py<br/>(Giỏ hàng 1-1 User & Tính tổng tiền)"]
            AuthService["auth_service.py<br/>(Đăng ký, Đăng nhập, Quản lý Khách hàng)"]
            DashboardService["dashboard_service.py<br/>(Thống kê Doanh thu & Phân bố Priority)"]
        end

        subgraph AI_Engine ["3. Tầng Trí tuệ Nhân tạo & Xử lý Ngầm (app/ai/ & app/tasks/)"]
            MLModule["ml_classifier.py<br/>(Load .pkl: TfidfVectorizer + Classifier)"]
            BgTask["order_background.py<br/>(BackgroundTasks: PENDING -> PROCESSING -> COMPLETED/FAILED + Retry)"]
            OpenAIModule["openai_mailer.py<br/>(OPENAI_API_KEY -> Soạn email ưu tiên + Fallback)"]
        end

        subgraph Data_Access_Layer ["4. Tầng Truy cập Dữ liệu (SQLAlchemy 2.0 ORM)"]
            ORMModels["app/models/<br/>(User, Category, Product, ProductImage, ProductVariant,<br/>Cart, CartItem, Order, OrderDetail, OrderLog)"]
            DBSession["app/core/database.py (NullPool)<br/>DATABASE_URL (Supavisor Port 6543)"]
        end
    end

    subgraph External_Cloud ["5. Hạ tầng Đám mây Bên ngoài (Cloud Services)"]
        Supavisor["Supabase Supavisor Pooler<br/>(Transaction Mode - Port 6543)"]
        Postgres[("Supabase PostgreSQL<br/>(Lưu URL & Metadata ảnh, Đơn hàng, OrderLogs)")]
        SupaStorage[("Supabase Storage Bucket<br/>(Lưu trữ file ảnh sản phẩm lâu dài)")]
        OpenAICloud["OpenAI API Cloud<br/>(Chat Completions)"]
    end

    StoreUI --> WebRouter
    AdminUI --> WebRouter
    SwaggerUI --> ApiRouter

    WebRouter --> SessionGuard
    ApiRouter --> ApiKeyGuard

    SessionGuard --> OrderService
    SessionGuard --> ProductService
    SessionGuard --> StorageService
    SessionGuard --> CartService
    SessionGuard --> AuthService
    SessionGuard --> DashboardService

    ApiKeyGuard --> OrderService
    ApiKeyGuard --> ProductService

    StorageService --> SupaStorage
    OrderService --> MLModule
    OrderService --> ORMModels
    ProductService --> ORMModels
    CartService --> ORMModels
    AuthService --> ORMModels
    DashboardService --> ORMModels

    OrderService -. "Nếu priority == 'High'<br/>Đăng ký BackgroundTasks" .-> BgTask
    BgTask --> OpenAIModule
    OpenAIModule --> OpenAICloud
    BgTask --> ORMModels

    ORMModels --> DBSession
    DBSession --> Supavisor
    Supavisor --> Postgres
```

---

## 2. Sơ đồ Cấu trúc Thư mục Chuẩn hóa (Project Directory Structure)

```text
E:\CNTT\SHOEX\
├── api/
│   └── index.py                        # Entrypoint cho Vercel Serverless Function (from app.main import app)
├── app/
│   ├── __init__.py
│   ├── main.py                         # Khởi tạo FastAPI app, mount StaticFiles, đăng ký Routers & Exception Handlers
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                   # Quản lý Env Vars: DATABASE_URL, OPENAI_API_KEY, APP_API_KEY, SECRET_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_STORAGE_BUCKET
│   │   ├── database.py                 # Cấu hình SQLAlchemy Engine (cổng 6543, NullPool), SessionLocal, Base, get_db()
│   │   ├── security.py                 # Tách riêng: verify_api_key (REST API), require_admin/require_customer (Session), verify_csrf_token (Form POST/PUT/DELETE)
│   │   └── logging_config.py           # Cấu hình chuẩn hóa Python logging (Stdout/Stderr cho Vercel Logs)
│   ├── models/                         # Tầng SQLAlchemy 2.0 ORM Models (Đồng bộ 100% với 10 bảng trong ERD)
│   │   ├── __init__.py                 # Export tất cả 10 models phục vụ Base.metadata
│   │   ├── user.py                     # Model User -> bảng 'users'
│   │   ├── category.py                 # Model Category -> bảng 'categories'
│   │   ├── product.py                  # Models: Product ('products'), ProductImage ('product_images' - lưu URL & metadata), ProductVariant ('product_variants')
│   │   ├── cart.py                     # Models: Cart ('carts' - quan hệ 1-1 với User), CartItem ('cart_items')
│   │   ├── order.py                    # Models: Order ('orders' - giữ đủ 5 cột ASM) & OrderDetail ('order_details')
│   │   └── order_log.py                # Model OrderLog -> bảng 'order_logs' (Trạng thái: PENDING, PROCESSING, COMPLETED, FAILED)
│   ├── schemas/                        # Tầng Pydantic v2 Schemas (Validation Input/Output cho REST API)
│   │   ├── __init__.py
│   │   ├── order_schema.py             # ASMOrderCreate, CheckoutOrderCreate, OrderUpdate, OrderResponse, OrderLogResponse
│   │   ├── product_schema.py           # CategoryCreate, ProductCreate, ProductImageCreate, VariantCreate, ProductResponse
│   │   ├── cart_schema.py              # CartItemAdd, CartItemUpdate, CartResponse
│   │   └── auth_schema.py              # UserRegister, UserLogin, UserResponse
│   ├── ai/                             # Tầng Trí tuệ Nhân tạo (Module 2 & Module 3 của ASM)
│   │   ├── __init__.py
│   │   ├── artifacts/                  # Thư mục lưu file mô hình đã huấn luyện (.pkl) - Read-only ở runtime
│   │   │   ├── tfidf_vectorizer.pkl    # Bộ vector hóa văn bản product_description
│   │   │   └── priority_model.pkl      # Mô hình phân loại đã chọn (RandomForest / LogisticRegression / DecisionTree)
│   │   ├── preprocessor.py             # Làm sạch văn bản & Hàm build_product_description() từ giỏ hàng giày + ghi chú
│   │   ├── ml_classifier.py            # Singleton nạp file .pkl và dự đoán priority -> ("High" | "Medium" | "Low")
│   │   └── openai_mailer.py            # Gọi OpenAI API với timeout, retry và fallback email cho đơn priority == "High"
│   ├── tasks/                          # Tầng Xử lý Bất đồng bộ (Module 3 của ASM)
│   │   ├── __init__.py
│   │   └── order_background.py         # BackgroundTasks: dùng SessionLocal() độc lập, quản lý trạng thái PENDING -> PROCESSING -> COMPLETED/FAILED & hỗ trợ retry
│   ├── services/                       # Tầng Xử lý Nghiệp vụ (Business Logic Layer)
│   │   ├── __init__.py
│   │   ├── auth_service.py             # Đăng ký, đăng nhập, quản lý danh sách khách hàng
│   │   ├── storage_service.py          # Upload/Xóa file ảnh trên Supabase Storage Bucket, trả về Public URL & metadata
│   │   ├── product_service.py          # CRUD danh mục, sản phẩm giày, metadata ảnh (1 primary/sp), tồn kho Size/Màu
│   │   ├── cart_service.py             # Khởi tạo giỏ hàng 1-1 cho user, thêm/sửa/xóa biến thể giày trong giỏ
│   │   ├── order_service.py            # Tạo đơn, gọi ML .pkl, tạo OrderLogs (PENDING), đăng ký BackgroundTasks & Retry
│   │   └── dashboard_service.py        # Truy vấn số liệu thống kê cho Admin Dashboard
│   ├── routers/                        # Tầng FastAPI Routers (Phân tách rõ REST API và Web SSR)
│   │   ├── __init__.py
│   │   ├── api_orders.py               # REST API /api/v1/orders, /api/v1/order-logs, /api/v1/order-logs/{id}/retry (Bảo vệ bằng X-API-Key)
│   │   ├── api_products.py             # REST API /api/v1/products, /api/v1/categories, /api/v1/variants (Public GET / X-API-Key Write)
│   │   ├── api_auth.py                 # REST API /api/v1/auth/... & /api/v1/cart/...
│   │   ├── web_store.py                # SSR Khách hàng: Trang chủ, Danh sách giày, Chi tiết, Giỏ hàng, Đặt hàng, Theo dõi đơn (Bảo vệ bằng Session + CSRF)
│   │   ├── web_auth.py                 # SSR Đăng ký, Đăng nhập, Đăng xuất (Bảo vệ bằng CSRF)
│   │   └── web_admin.py                # SSR Quản trị viên: Dashboard, CRUD Giày (Upload Supabase Storage), Đơn hàng AI, OrderLogs (Có nút Retry), Khách hàng (Bảo vệ bằng Admin Session + CSRF)
│   ├── templates/                      # Giao diện Server-Side Rendering (Jinja2 - Tuyệt đối không nhúng APP_API_KEY)
│   │   ├── layouts/
│   │   │   ├── base_store.html         # Layout cửa hàng giày SHOEX
│   │   │   └── base_admin.html         # Layout trang quản trị Admin & Giám sát AI
│   │   ├── store/
│   │   │   ├── home.html               # Trang chủ
│   │   │   ├── product_list.html       # Danh sách + Tìm kiếm & Lọc giày
│   │   │   ├── product_detail.html     # Chi tiết giày + Chọn Size & Màu
│   │   │   ├── cart.html               # Giỏ hàng (Form có csrf_token)
│   │   │   ├── checkout.html           # Đặt hàng (Form có csrf_token)
│   │   │   └── order_tracking.html     # Theo dõi đơn hàng & Xem email phản hồi ưu tiên từ AI
│   │   ├── auth/
│   │   │   ├── login.html              # Form đăng nhập (có csrf_token)
│   │   │   └── register.html           # Form đăng ký (có csrf_token)
│   │   └── admin/
│   │       ├── dashboard.html          # Thống kê tổng quan & Phân bố Priority
│   │       ├── orders.html             # Quản lý đơn hàng + Form tạo Đơn hàng AI (Admin Session + csrf_token)
│   │       ├── order_logs.html         # Xem OrderLogs (PENDING/PROCESSING/COMPLETED/FAILED) + Nút Thử lại (Retry)
│   │       ├── products.html           # CRUD sản phẩm giày, upload ảnh lên Supabase Storage & biến thể Size/Màu
│   │       ├── categories.html         # CRUD danh mục
│   │       └── customers.html          # Quản lý khách hàng
│   └── static/
│       ├── css/
│       │   ├── store.css               # Stylesheet cho SHOEX Storefront
│       │   └── admin.css               # Stylesheet cho SHOEX Admin
│       ├── js/
│       │   └── main.js                 # Tương tác UI thuần (chọn Size/Màu, đổi ảnh gallery) - KHÔNG chứa API Key
│       └── images/                     # Chỉ chứa logo thương hiệu, favicon và icon giao diện tĩnh của hệ thống
├── ml_training/                        # Công cụ Huấn luyện & Đánh giá Mô hình ML Offline
│   ├── dataset/
│   │   └── shoe_orders_training.csv    # Tập dữ liệu huấn luyện mô tả đơn hàng giày -> nhãn High/Medium/Low
│   ├── train_priority_model.py         # Script train/test split, đánh giá Precision/Recall/F1/Confusion Matrix và xuất .pkl
│   └── evaluation_report.json          # File lưu kết quả thực nghiệm thật sau khi chạy script train_priority_model.py
├── tests/                              # Kiểm thử tự động
│   ├── test_ml_classifier.py           # Kiểm thử nạp file .pkl và dự đoán priority
│   ├── test_api_orders.py              # Kiểm thử CRUD đơn hàng, X-API-Key, CSRF và trạng thái BackgroundTasks
│   └── test_db_connection.py           # Kiểm thử kết nối Supabase cổng 6543
├── .env.example                        # Mẫu biến môi trường
├── vercel.json                         # Cấu hình định tuyến Serverless bắt buộc cho Vercel
├── requirements.txt                    # Danh sách thư viện Python
└── README.md                           # Tài liệu hướng dẫn cài đặt, huấn luyện model, chạy local và deploy Vercel
```

---

## 3. Thiết kế Chi tiết 4 Thành phần Trọng tâm

### 3.1. BackgroundTasks trên Vercel Serverless: Vòng đời Trạng thái, Xử lý Lỗi OpenAI, Fallback & Cơ chế Thử lại (Retry)

#### (a) Nhận diện Giới hạn Thực tế của `BackgroundTasks` trên Vercel Serverless
- **Không khẳng định tác vụ luôn hoàn thành 100% trên Vercel**: Trên môi trường Serverless của Vercel, vòng đời container gắn liền với HTTP invocation. Dù Starlette/FastAPI thực thi `BackgroundTasks` trong cùng chu kỳ ASGI trước khi đóng kết nối, một tác vụ chạy ngầm vẫn **có khả năng bị gián đoạn hoặc thất bại** nếu:
  1. Thời gian thực thi vượt quá giới hạn timeout của Vercel Function (ví dụ gói Hobby giới hạn 10s–60s).
  2. Container bị thu hồi sớm (cold-start / scale-down) hoặc mạng giữa Vercel và OpenAI/Supabase bị đứt quãng.
  3. OpenAI API trả về lỗi hệ thống (`5xx`), quá tải (`429 RateLimitError`), hoặc khóa `OPENAI_API_KEY` hết hạn mức.

#### (b) Máy Trạng thái Bốn Bước (`PENDING` $\rightarrow$ `PROCESSING` $\rightarrow$ `COMPLETED` / `FAILED`) trong `OrderLogs`
Để không bao giờ mất dấu tác vụ ngay cả khi container Vercel bị ngắt giữa chừng, quá trình xử lý đơn hàng `priority == "High"` được thiết kế theo máy trạng thái bền vững trong bảng `OrderLogs` (`order_logs`):

```mermaid
stateDiagram-v2
    [*] --> PENDING : 1. Khi tạo Order có priority='High'<br/>(Ghi ngay trong Transaction chính)
    PENDING --> PROCESSING : 2. BackgroundTasks bắt đầu chạy<br/>(Mở DB Session độc lập)
    PROCESSING --> COMPLETED : 3a. OpenAI soạn email thành công<br/>(Hoặc áp dụng Fallback Email an toàn)
    PROCESSING --> FAILED : 3b. Lỗi nghiêm trọng / Hết số lần thử lại<br/>(Lưu error_message vào OrderLogs)
    FAILED --> PROCESSING : 4. Admin / API kích hoạt Thử lại (Manual/Auto Retry)
    PENDING --> PROCESSING : 4. Quét các bản ghi PENDING bị kẹt do Serverless tắt sớm
```

- **Chi tiết 4 trạng thái (`log_status`) trong `OrderLogs`**:
  1. **`PENDING`**: Được khởi tạo **ngay trong cùng DB Transaction** lúc lưu đơn hàng `priority == "High"` (trước khi trả HTTP response và trước khi `BackgroundTasks` chạy). Điều này đảm bảo nếu Vercel đóng băng container ngay lập tức thì trong DB vẫn có bản ghi `PENDING` ghi nhận đơn hàng này đang chờ soạn email.
  2. **`PROCESSING`**: Ngay khi `BackgroundTasks` khởi chạy, tác vụ cập nhật `log_status = 'PROCESSING'` và tăng bộ đếm `attempt_count`.
  3. **`COMPLETED`**: Khi email phản hồi đã được tạo và lưu thành công vào `email_subject` và `email_content` (kèm cờ `is_fallback = False` nếu do OpenAI sinh trực tiếp, hoặc `is_fallback = True` nếu dùng mẫu email dự phòng khi dịch vụ OpenAI gặp sự cố).
  4. **`FAILED`**: Khi quá trình xử lý trong `BackgroundTasks` gặp lỗi không thể khắc phục sau các lần thử lại, hệ thống cập nhật `log_status = 'FAILED'` và ghi chi tiết nguyên nhân vào cột/trường ghi chú lỗi để Admin biết chính xác lý do.

#### (c) Sử dụng DB Session Độc lập Tuyệt đối trong `BackgroundTasks`
- Dependency `db: Session = Depends(get_db)` của HTTP request chính sẽ bị đóng (`db.close()`) ngay khi endpoint kết thúc.
- Do đó, hàm `process_high_priority_order_task(order_id: int, log_id: int)` trong `app/tasks/order_background.py` **chỉ nhận các ID kiểu số nguyên (`order_id`, `log_id`)**, tuyệt đối không nhận đối tượng `Session` hay model instance từ request.
- Bên trong `BackgroundTasks`, hàm tự khởi tạo một session hoàn toàn mới thông qua `with SessionLocal() as bg_db:`, thực hiện truy vấn, cập nhật trạng thái `OrderLogs`, commit và tự đóng kết nối trả về cho Supavisor cổng `6543`.

#### (d) Xử lý Lỗi OpenAI, Fallback Email và Cơ chế Thử lại (Automatic & Manual Retry)
1. **Cơ chế Thử lại Tự động Ngắn hạn (In-Task Retry)**:
   - Khi gọi OpenAI API (`app/ai/openai_mailer.py`), thiết lập `timeout=6.0s` mỗi lần gọi và thực hiện tối đa **2 lần thử (1 lần gọi chính + 1 lần retry sau backoff ngắn `1.0s`)** nếu gặp lỗi mạng tạm thời (`APIConnectionError`, `APITimeoutError`, `RateLimitError`). Tổng thời gian tối đa vẫn nằm gọn dưới ngưỡng timeout của Vercel.
2. **Cơ chế Fallback Email An toàn**:
   - Nếu sau khi retry mà OpenAI API vẫn lỗi (hoặc `OPENAI_API_KEY` hết quota/không hợp lệ), hệ thống ghi log cảnh báo (`logger.warning`), tự động sinh **Email Phản hồi Ưu tiên Dự phòng (Structured Fallback Email)** chứa đầy đủ mã đơn `#order_id`, tên khách `customer_name` và tóm tắt `product_description`, lưu vào `OrderLogs` để đơn hàng `High Priority` vẫn có nội dung email phản hồi, đồng thời ghi rõ nguồn sinh (`ai_model_used = 'fallback-template'`) hoặc đánh dấu `FAILED` nếu lỗi ở tầng kết nối dữ liệu.
3. **Cơ chế Thử lại Chủ động từ Giao diện Admin & API (Manual Retry for `PENDING` / `FAILED`)**:
   - Cung cấp endpoint `POST /api/v1/order-logs/{log_id}/retry` (bảo vệ bằng `X-API-Key`) và nút **"Thử lại (Retry AI Email)"** trên màn hình Admin `/admin/order-logs` (bảo vệ bằng Admin Session + CSRF).
   - Nếu một tác vụ `BackgroundTasks` trên Vercel từng bị ngắt ngang (đang kẹt ở `PENDING` hoặc `PROCESSING` quá hạn) hay bị `FAILED`, Admin hoặc giảng viên có thể bấm **Thử lại** để kích hoạt lại quá trình gọi OpenAI và cập nhật bản ghi sang `COMPLETED`.

---

### 3.2. Quản lý Hình ảnh Sản phẩm Giày: Sử dụng Supabase Storage & PostgreSQL Metadata

#### (a) Không Phụ thuộc vào Hệ thống File (Filesystem) của Vercel để Lưu Ảnh Lâu dài
- Hệ thống tệp tin của Vercel Serverless là **Read-Only** (ngoại trừ thư mục tạm `/tmp` sẽ bị xóa sạch ngay khi container serverless tắt hoặc khởi động lại).
- Do đó, **tuyệt đối không lưu ảnh sản phẩm do Admin upload vào thư mục `app/static/images/` trên đĩa local của Vercel**. Thư mục `app/static/images/` chỉ dùng để chứa các tài nguyên giao diện cố định của mã nguồn (logo SHOEX, favicon, banner tĩnh mặc định được commit trong Git).

#### (b) Lưu trữ File Ảnh Vật lý trên Supabase Storage (`app/services/storage_service.py`)
- Toàn bộ file ảnh sản phẩm giày do Admin tải lên được lưu trữ bền vững trên **Supabase Storage** (Bucket công khai: `shoex-product-images`).
- Giao thức kết nối: Sử dụng trực tiếp **Supabase Storage REST API** thông qua biến môi trường `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (hoặc `SUPABASE_KEY`) và `SUPABASE_STORAGE_BUCKET` (không cần cài đặt thêm framework ngoài stack quy định):
  1. Khi Admin upload file ảnh (`.jpg`, `.jpeg`, `.png`, `.webp`) qua form sản phẩm, tầng FastAPI kiểm tra định dạng, kích thước file ($\le 5\text{ MB}$) và đổi tên file theo chuẩn `<product_sku>/<uuid4>.<ext>`.
  2. `storage_service.py` đẩy luồng byte trực tiếp lên Supabase Storage Bucket và nhận về đường dẫn **Public URL** (`https://<project_ref>.supabase.co/storage/v1/object/public/shoex-product-images/...`).

#### (c) PostgreSQL Chỉ Lưu URL và Metadata Ảnh (`product_images`)
- Bảng `product_images` trong **Supabase PostgreSQL** không lưu dữ liệu nhị phân (`BYTEA`) của ảnh mà **chỉ lưu URL và metadata quản lý**:
  - `image_id` (`SERIAL PK`)
  - `product_id` (`INTEGER FK -> products.product_id`)
  - `image_url` (`VARCHAR(500) NOT NULL` — Public URL trỏ tới file trên Supabase Storage)
  - `storage_path` (`VARCHAR(255) NULL` — Đường dẫn object trong Supabase Storage bucket để phục vụ thao tác xóa/cập nhật file trên cloud khi xóa ảnh sản phẩm)
  - `mime_type` (`VARCHAR(50) NULL` — Ví dụ: `image/jpeg`, `image/png`, `image/webp`)
  - `file_size_bytes` (`INTEGER NULL` — Dung lượng file tính bằng byte)
  - `is_primary` (`BOOLEAN NOT NULL DEFAULT FALSE` — Có Filtered Unique Index đảm bảo tối đa 1 ảnh đại diện chính cho mỗi sản phẩm)
  - `sort_order` (`INTEGER NOT NULL DEFAULT 0` — Thứ tự hiển thị trong album ảnh giày)

---

### 3.3. Thiết kế Module Machine Learning Phân loại Đơn hàng (Module 2 ASM)

Thực hiện theo đúng yêu cầu tại Module 2 (trang 3) và Ghi chú (trang 4) của `ITA203-Assignment.pdf`:

#### (a) Xác định Nguồn Dữ liệu Huấn luyện (`ml_training/dataset/shoe_orders_training.csv`)
- **Nguồn dữ liệu**: Xây dựng bộ dữ liệu huấn luyện có cấu trúc dựa trên mẫu dữ liệu đơn hàng thương mại điện tử & yêu cầu khách hàng từ Kaggle (E-Commerce Order & Customer Request Datasets), được biên tập và bản địa hóa cho lĩnh vực bán lẻ giày dép (**SHOEX**).
- **Thành phần dữ liệu**: Mỗi mẫu huấn luyện đại diện cho một trường `product_description` thực tế trong bảng `orders`, kết hợp:
  1. Thông tin mặt hàng giày (Tên dòng giày, Thương hiệu, Phân khúc giá, Số lượng đôi, Size, Màu sắc).
  2. Ngữ cảnh giao nhận & Yêu cầu của khách hàng (Ghi chú thời gian giao, mục đích mua, yêu cầu đóng gói hoặc yêu cầu đổi trả/bảo hành).

#### (b) Quy tắc Gán nhãn `High` / `Medium` / `Low` (Ground-Truth Labeling Rules)
Tập dữ liệu được gán nhãn theo 3 mức độ ưu tiên với tiêu chí phân tách rõ ràng:
1. **Nhãn `High` (Ưu tiên Cao — Cần xử lý ngay & Kích hoạt OpenAI soạn email)**:
   - Đơn hàng có yêu cầu giao gấp/hỏa tốc trong ngày, kịp sự kiện/sinh nhật/chuyến bay.
   - Đơn hàng khách VIP, đơn mua sỉ/số lượng lớn ($\ge 3$ đôi hoặc giá trị cao), hoặc dòng giày phiên bản giới hạn (Limited Edition / Collab).
   - Đơn hàng có ghi chú khiếu nại, giao nhầm size, lỗi sản xuất cần đổi trả/bảo hành khẩn cấp.
2. **Nhãn `Medium` (Ưu tiên Trung bình — Xử lý theo khung giờ yêu cầu)**:
   - Đơn hàng mua giày thể thao/chạy bộ/công sở tiêu chuẩn (1–2 đôi) có kèm yêu cầu giao nhận cụ thể như: giao trong giờ hành chính, hẹn gọi trước khi giao, yêu cầu bọc hộp bảo vệ (`double-box`), kiểm tra kỹ ngoại quan trước khi gửi.
3. **Nhãn `Low` (Ưu tiên Thấp — Xử lý theo luồng giao tiết kiệm tiêu chuẩn)**:
   - Đơn hàng mua giày phổ thông, sandal/dép hoặc phụ kiện (dây giày, tất, dung dịch vệ sinh) sử dụng hình thức giao hàng tiêu chuẩn/tiết kiệm, không có yêu cầu thời gian gấp hoặc ghi chú *"giao lúc nào cũng được"*.

#### (c) Quy trình Train/Test Split, Vector hóa & Đánh giá Mô hình (Không Tự Tạo Kết quả Giả)
1. **Tiền xử lý & Vector hóa**:
   - Làm sạch chuỗi `product_description` (chuẩn hóa chữ thường, loại bỏ khoảng trắng thừa/ký tự nhiễu).
   - Sử dụng `TfidfVectorizer` (hoặc `CountVectorizer`) của `scikit-learn` để chuyển đổi văn bản thành vector đặc trưng chỉ trên tập Train (`fit_transform` trên tập Train, chỉ `transform` trên tập Test để chống rò rỉ dữ liệu — data leakage).
2. **Chia Tập Dữ liệu (`Train/Test Split`)**:
   - Sử dụng `train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)` (80% dùng để huấn luyện, 20% giữ độc lập hoàn toàn để kiểm thử).
3. **Huấn luyện & Đánh giá Thực nghiệm**:
   - Huấn luyện các mô hình thuộc danh sách bắt buộc của ASM: **Random Forest Classifier** (`RandomForestClassifier`), **Logistic Regression** (`LogisticRegression`), **Decision Tree** (`DecisionTreeClassifier`).
   - Đánh giá trên tập Test bằng `scikit-learn.metrics`:
     - **Precision, Recall, F1-score** (chi tiết cho từng lớp `High`, `Medium`, `Low` và trung bình `Macro / Weighted`).
     - **Confusion Matrix** (ma trận nhầm lẫn $3 \times 3$ giữa các nhãn thực tế và nhãn dự đoán).
   - **Cam kết không tự tạo kết quả đánh giá giả**: Tài liệu kiến trúc này **tuyệt đối không điền sẵn bất kỳ con số Accuracy/Precision/Recall/F1 giả định nào**. Toàn bộ số liệu đánh giá và Confusion Matrix chỉ được sinh ra sau khi chạy thực tế script `ml_training/train_priority_model.py` ở giai đoạn lập trình và lưu vào file `ml_training/evaluation_report.json`.
4. **Đóng gói và Nạp File `.pkl`**:
   - Xuất Vectorizer và Model đã huấn luyện ra file `app/ai/artifacts/tfidf_vectorizer.pkl` và `app/ai/artifacts/priority_model.pkl`.
   - Tại runtime, `app/ai/ml_classifier.py` tải 2 file `.pkl` này vào bộ nhớ để phân loại đơn hàng mới.

---

### 3.4. Kiến trúc Bảo mật: Tách biệt API Key & Admin Session, Bổ sung CSRF và Bảo vệ Khóa Bí mật

Để đảm bảo an toàn bảo mật ứng dụng web thực tế và đáp ứng tiêu chí `Y4 (20%)` của ASM, hệ thống áp dụng 3 nguyên tắc bảo mật nghiêm ngặt trong `app/core/security.py`:

#### (a) Tách biệt Hoàn toàn `API Key Authentication` và `Admin Session Authentication`
Hai cơ chế xác thực này phục vụ hai kênh giao tiếp khác nhau và **không dùng lẫn lộn**:

| Kênh Giao tiếp | Cơ chế Xác thực Bắt buộc | Dependency trong FastAPI | Phạm vi Áp dụng |
| :--- | :--- | :--- | :--- |
| **1. Kênh Programmatic REST API (`/api/v1/...`)** | **API Key Authentication** qua HTTP Header `X-API-Key` (so sánh hằng thời gian `secrets.compare_digest` với biến môi trường `APP_API_KEY`). | `Depends(verify_api_key)` | Chỉ áp dụng cho các REST API endpoints (`/api/v1/orders`, `/api/v1/order-logs`, `/api/v1/products`, `/api/v1/categories`, `/api/v1/ai/predict-priority`) dùng khi chấm bài trên Swagger `/docs` hoặc tích hợp hệ thống. |
| **2. Kênh Giao diện Web Quản trị (`/admin/...`)** | **Admin Session Authentication** qua Signed `HttpOnly`, `SameSite=Lax` Session Cookie (kiểm tra `user_id` tồn tại và `role == 'admin'`). | `Depends(require_admin_session)` | Chỉ áp dụng cho các route giao diện Web SSR của Admin (`/admin`, `/admin/orders`, `/admin/products`, `/admin/categories`, `/admin/customers`, `/admin/order-logs`). |
| **3. Kênh Giao diện Web Khách hàng (`/cart`, `/checkout`, `/my-orders`)** | **Customer Session Authentication** qua Signed `HttpOnly`, `SameSite=Lax` Session Cookie. | `Depends(require_customer_session)` | Chỉ áp dụng cho các route Web SSR thao tác giỏ hàng, đặt hàng và theo dõi đơn hàng của khách. |

#### (b) Bổ sung Bảo vệ CSRF (Cross-Site Request Forgery) cho Mọi Biểu mẫu Thay đổi Dữ liệu trên Website
- Mọi thao tác làm thay đổi trạng thái dữ liệu từ trình duyệt web (các biểu mẫu `POST`, và các hành động tương đương `PUT`, `DELETE` gửi từ giao diện Storefront hoặc Admin Portal) đều bắt buộc đi qua bước kiểm tra **CSRF Token**:
  1. **Sinh Token**: Khi khởi tạo phiên làm việc (`session`), hệ thống sinh một `csrf_token = secrets.token_urlsafe(32)` lưu trong Session của người dùng và truyền vào Jinja2 Template context.
  2. **Nhúng vào Biểu mẫu**: Mọi thẻ `<form method="post">` trên giao diện (Đăng ký, Đăng nhập, Thêm/Cập nhật/Xóa giỏ hàng, Đặt hàng `/checkout`, và toàn bộ form Thêm/Sửa/Xóa Sản phẩm, Danh mục, Đơn hàng, Retry OrderLog trong `/admin/...`) đều chứa trường ẩn:
     `<input type="hidden" name="csrf_token" value="{{ csrf_token }}">` (hoặc header `X-CSRF-Token` cho các request cùng nguồn).
  3. **Xác thực ở Server (`Depends(verify_csrf_token)`)**: Trước khi xử lý bất kỳ request `POST` / `PUT` / `DELETE` nào trên các Web SSR Routers (`web_store.py`, `web_auth.py`, `web_admin.py`), FastAPI đối chiếu token gửi lên với `session["csrf_token"]` bằng `secrets.compare_digest()`. Nếu thiếu hoặc không khớp, lập tức từ chối với `HTTP 403 Forbidden (CSRF verification failed)`.

#### (c) Tuyệt đối Không Để `APP_API_KEY` hay `OPENAI_API_KEY` Xuất hiện ở Phía Client (HTML / JavaScript)
- **Nguyên tắc cô lập bí mật (Zero Client-Side Secret Exposure)**:
  - Biến môi trường `APP_API_KEY` và `OPENAI_API_KEY` chỉ tồn tại trong bộ nhớ phía Server (`app/core/config.py`).
  - **Không bao giờ** render `APP_API_KEY` vào bất kỳ template HTML Jinja2 nào, không gán vào biến `window.*` hay file `app/static/js/main.js`, và không gửi qua URL query string.
  - Khi Quản trị viên thao tác trên giao diện Web `/admin/...` (ví dụ: tạo đơn hàng thử nghiệm, sửa sản phẩm, hoặc bấm nút Retry `OrderLogs`), trình duyệt gửi form `POST` trực tiếp tới `web_admin.py` và được xác thực bằng **Admin Session Cookie + CSRF Token** (sau đó `web_admin.py` gọi trực tiếp tầng `Service` ở phía server), hoàn toàn không cần dùng đến `APP_API_KEY` ở phía trình duyệt.

---

## 4. Luồng Dữ liệu Đầu-Cuối: Từ lúc Đặt giày đến khi AI Phân loại & Xử lý Email Tự động

```mermaid
sequenceDiagram
    autonumber
    actor Actor as Khách hàng (Web Checkout + Session + CSRF)<br/>hoặc Giảng viên (POST /api/v1/orders + X-API-Key)
    participant Router as FastAPI Router
    participant Security as Security Layer<br/>(Session+CSRF hoặc X-API-Key)
    participant OrderSvc as OrderService
    participant ML as ML Classifier (.pkl)<br/>(TfidfVectorizer + Model)
    participant DB as Supabase PostgreSQL<br/>(Supavisor Port 6543)
    participant BG as FastAPI BackgroundTasks<br/>(order_background.py)
    participant OpenAI as OpenAI API<br/>(Timeout + In-Task Retry)

    Actor->>Router: 1. Gửi yêu cầu Đặt hàng (Form Checkout hoặc JSON API)
    Router->>Security: 2. Kiểm tra bảo mật:<br/>- Web: Session Cookie + CSRF Token<br/>- API: Header X-API-Key
    Security-->>Router: 3. Hợp lệ
    Router->>OrderSvc: 4. Gọi create_order()
    OrderSvc->>OrderSvc: 5. Chuẩn hóa chuỗi product_description<br/>(Tên giày + Size + Màu + Số lượng + Ghi chú khách)
    OrderSvc->>ML: 6. Gọi predict_priority(product_description)
    ML->>ML: 7. Vector hóa bằng tfidf_vectorizer.pkl<br/>& Dự đoán bằng priority_model.pkl
    ML-->>OrderSvc: 8. Trả về priority ("High" | "Medium" | "Low")

    OrderSvc->>DB: 9. BEGIN TRANSACTION (Request Session):<br/>- INSERT bảng orders (order_id, customer_name, product_description, priority, status...)<br/>- Nếu đặt từ giỏ: INSERT order_details & Trừ stock trong product_variants<br/>- Nếu priority == "High": INSERT bảng order_logs với log_status = 'PENDING'<br/>COMMIT & Đóng Request Session
    DB-->>OrderSvc: 10. Trả về order_id (và log_id nếu priority == "High")

    alt Nếu priority == "High"
        OrderSvc->>BG: 11. background_tasks.add_task(process_high_priority_order_task, order_id, log_id)
    end

    OrderSvc-->>Router: 12. Trả thông tin Order + Priority
    Router-->>Actor: 13. HTTP 200/201 (Phản hồi ngay cho người dùng)

    par Thực thi Bất đồng bộ trong BackgroundTasks (Chỉ khi priority == "High")
        BG->>DB: 14. Mở SessionLocal() ĐỘC LẬP:<br/>UPDATE order_logs SET log_status = 'PROCESSING', attempt_count = attempt_count + 1
        BG->>OpenAI: 15. Gọi OpenAI Chat Completions (timeout=6.0s, tối đa 2 lần thử)<br/>soạn Email phản hồi đơn hàng ưu tiên cao
        alt OpenAI trả về thành công
            OpenAI-->>BG: 16a. Trả về Tiêu đề & Nội dung Email
            BG->>DB: 17a. UPDATE order_logs SET email_subject=..., email_content=...,<br/>log_status = 'COMPLETED' & COMMIT
        else OpenAI lỗi nhưng tạo được Fallback Email
            OpenAI-->>BG: 16b. Lỗi Quota / Timeout OpenAI
            BG->>DB: 17b. Sinh Fallback Email + UPDATE order_logs SET<br/>log_status = 'COMPLETED' (hoặc ghi chú fallback) & COMMIT
        else Lỗi nghiêm trọng không thể hoàn tất tác vụ
            BG->>DB: 17c. UPDATE order_logs SET log_status = 'FAILED',<br/>error_message = ... & COMMIT (Hỗ trợ Retry về sau)
        end
        BG->>DB: 18. Đóng SessionLocal() độc lập
    end
```

---

## 5. Thiết kế Triển khai trên Vercel (`vercel.json`) & Quản lý Biến Môi trường

### 5.1. Cấu hình `vercel.json`
```json
{
  "version": 2,
  "builds": [
    {
      "src": "api/index.py",
      "use": "@vercel/python"
    }
  ],
  "routes": [
    {
      "src": "/(.*)",
      "dest": "api/index.py"
    }
  ]
}
```

### 5.2. Danh sách Biến môi trường (`.env` & Vercel Dashboard)
| Tên Biến | Bắt buộc theo ASM | Mô tả |
| :--- | :---: | :--- |
| `DATABASE_URL` | **Có (Module 4)** | Chuỗi kết nối Supabase PostgreSQL qua Supavisor ở **cổng `6543`**. |
| `OPENAI_API_KEY` | **Có (Module 4)** | API Key của OpenAI dùng trong Module 3 để soạn email cho đơn `High Priority`. |
| `APP_API_KEY` | **Có (Tiêu chí Y4)** | Khóa bí mật dùng để xác thực header `X-API-Key` cho các REST API (`/api/v1/...`). Chỉ lưu ở Server. |
| `SECRET_KEY` | Có (Web Auth & CSRF) | Khóa bí mật dùng để ký Session Cookie và bảo vệ CSRF Token trên giao diện web. |
| `SUPABASE_URL` | Có (Storage) | URL project Supabase dùng để upload/phục vụ ảnh sản phẩm qua Supabase Storage. |
| `SUPABASE_SERVICE_ROLE_KEY` | Có (Storage) | Khóa quyền dịch vụ (chỉ lưu ở Server) để backend upload ảnh giày lên Supabase Storage Bucket. |
| `SUPABASE_STORAGE_BUCKET` | Có (Storage) | Tên bucket lưu trữ ảnh sản phẩm (mặc định: `shoex-product-images`). |

---

## 6. Những Rủi ro Kỹ thuật Cần Lưu ý & Giải pháp Phòng ngừa

| STT | Rủi ro Kỹ thuật | Nguyên nhân | Giải pháp Thiết kế trong SHOEX |
| :-: | :--- | :--- | :--- |
| **1** | **`BackgroundTasks` trên Vercel có thể bị ngắt nếu vượt timeout hoặc container đóng sớm** | Vercel Serverless quản lý vòng đời container theo invocation; tác vụ chạy ngầm không được đảm bảo hoàn thành 100% như worker queue chuyên dụng. | 1. Tạo bản ghi `OrderLogs` với trạng thái `PENDING` ngay trong Transaction tạo đơn hàng.<br>2. `BackgroundTasks` dùng `SessionLocal()` độc lập, chuyển trạng thái sang `PROCESSING` $\rightarrow$ `COMPLETED` / `FAILED`.<br>3. Giới hạn timeout OpenAI (`6.0s`), có in-task retry, fallback email và nút/API **Retry** cho các bản ghi `PENDING`/`FAILED`. |
| **2** | **Mất ảnh upload nếu lưu vào filesystem của Vercel** | Filesystem của Vercel là Read-Only (và `/tmp` là bộ nhớ tạm thời bị xóa khi container tắt). | Sử dụng **Supabase Storage** để lưu trữ lâu dài toàn bộ ảnh sản phẩm upload; bảng `product_images` trong PostgreSQL chỉ lưu Public URL và metadata ảnh. |
| **3** | **Lộ `APP_API_KEY` hoặc tấn công CSRF trên giao diện Web** | Nếu gộp chung API Key vào mã JS/HTML phía trình duyệt hoặc không kiểm tra CSRF trên các form `POST`. | Tách biệt hoàn toàn: REST API dùng `X-API-Key`, còn giao diện Web dùng `HttpOnly Session Cookie` kết hợp **CSRF Token** cho mọi form `POST/PUT/DELETE`. Tuyệt đối không đưa `APP_API_KEY` ra HTML/JS. |
| **4** | **Tràn kết nối PostgreSQL trên cổng `6543`** | Cổng `6543` của Supavisor hoạt động ở chế độ Transaction Pooler. | Cấu hình SQLAlchemy Engine với `poolclass=NullPool` và `pool_pre_ping=True` trong `app/core/database.py`. |
| **5** | **Giới hạn dung lượng gói triển khai Vercel (250 MB unzipped)** | Cài đặt các thư viện dư thừa quá nặng. | Giữ `requirements.txt` tinh gọn đúng stack bắt buộc (`fastapi`, `uvicorn`, `sqlalchemy`, `psycopg2-binary`, `scikit-learn`, `joblib`, `openai`, `jinja2`, `python-multipart`, `python-dotenv`, `itsdangerous`). |
