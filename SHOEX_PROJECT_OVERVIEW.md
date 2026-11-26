# SHOEX PROJECT OVERVIEW — Tổng quan Dự án & Đối chiếu Yêu cầu ASM (ITA203)

Tài liệu này định nghĩa mục tiêu, phạm vi, ma trận phân tách giữa **Yêu cầu bắt buộc của ASM (`ITA203-Assignment.pdf`)** và **Chức năng mở rộng của website thương mại điện tử chuyên bán giày SHOEX**, chiến lược dữ liệu huấn luyện ML, phân quyền API và ma trận truy vết yêu cầu làm kim chỉ nam cho toàn bộ quá trình phát triển từ con số 0 (Clean-slate).

---

## 1. Mục tiêu và Phạm vi Dự án

### 1.1. Mục tiêu Dự án
Xây dựng **SHOEX** – Hệ thống thương mại điện tử chuyên bán giày thông minh tích hợp Trí tuệ Nhân tạo (Machine Learning & Large Language Model), vừa mang lại trải nghiệm mua sắm chuyên nghiệp (theo phong cách Shopee/Sneaker Store hiện đại), vừa đáp ứng **tuyệt đối 100% yêu cầu kỹ thuật và tiêu chí chấm điểm (`Y1` – `Y4`)** của bài Assignment môn **ITA203 – Phát triển ứng dụng AI với Python**.

### 1.2. Phạm vi Dự án (Project Scope)
- **Khởi tạo hoàn toàn mới (Greenfield Project tại `E:\CNTT\SHOEX`)**: Không phụ thuộc và không sử dụng lại mã nguồn Flask/Express hay cơ sở dữ liệu SQL Server của bài thực hành cũ.
- **Ứng dụng Web hợp nhất (Unified FastAPI Application)**: Sử dụng duy nhất **Python + FastAPI** để phục vụ đồng thời cả **RESTful API** và **Giao diện Web Server-Side Rendering (Jinja2 Templates)** trên cùng một tiến trình ASGI, tối ưu hóa cho môi trường Serverless của **Vercel**.
- **Ba trụ cột nghiệp vụ chính**:
  1. **SHOEX Storefront (Khách hàng)**: Trang chủ, danh sách sản phẩm giày, tìm kiếm và lọc sản phẩm, chi tiết sản phẩm, chọn biến thể (Size & Màu), giỏ hàng, đặt hàng, đăng ký/đăng nhập và theo dõi đơn hàng.
  2. **SHOEX Admin Portal (Quản trị viên)**: Dashboard thống kê, CRUD sản phẩm, CRUD danh mục, quản lý khách hàng, quản lý đơn hàng, quản lý tồn kho theo size và màu, cùng màn hình giám sát kết quả AI phân loại đơn hàng & nhật ký email tự động (`OrderLogs`).
  3. **SHOEX AI Order Intelligence Pipeline (Trọng tâm ASM ITA203)**:
     - Tự động tổng hợp (hoặc nhận trực tiếp) chuỗi `product_description` của đơn hàng.
     - Tiền xử lý văn bản bằng `TfidfVectorizer` (hoặc `CountVectorizer`) và phân loại mức độ ưu tiên đơn hàng `priority` (`High`, `Medium`, `Low`) bằng mô hình `scikit-learn` (`RandomForestClassifier`, `LogisticRegression`, hoặc `DecisionTreeClassifier`) nạp từ file `.pkl`.
     - Khi đơn hàng có `priority == "High"`, kích hoạt `FastAPI BackgroundTasks` gọi **OpenAI API** để tự động soạn thảo email phản hồi chăm sóc/xác nhận ưu tiên cho khách hàng và lưu kết quả vào bảng `OrderLogs` (`order_logs`) trên **Supabase PostgreSQL**.

---

## 2. Phân biệt Rõ: Yêu cầu Bắt buộc của ASM vs. Chức năng Mở rộng SHOEX

Việc phân tách rõ hai nhóm chức năng này giúp hệ thống luôn đảm bảo **100% điểm cốt lõi của giảng viên** trước khi làm giàu trải nghiệm thương mại điện tử, đồng thời giúp hội đồng chấm thi dễ dàng kiểm tra độc lập từng tiêu chí.

### 2.1. Nhóm A — Yêu cầu Bắt buộc theo `ITA203-Assignment.pdf` (Core ASM Requirements)

| Hạng mục trong Đề bài ASM | Yêu cầu Kỹ thuật Bắt buộc từ `ITA203-Assignment.pdf` | Tiêu chí chấm |
| :--- | :--- | :---: |
| **Module 1: Quản lý đơn hàng (`Orders`)** | Xây dựng trang web & API quản lý đơn hàng bằng **FastAPI & SQLAlchemy**. Bảng đơn hàng bắt buộc giữ đầy đủ 5 trường: `order_id`, `customer_name`, `product_description`, `priority` (`High` / `Medium` / `Low`), `status`. Hỗ trợ đầy đủ CRUD. | `Y1 (30%)`, `Y4 (20%)` |
| **Module 2: AI phân loại đơn hàng (ML)** | Tiền xử lý dữ liệu: vector hóa `product_description` bằng `CountVectorizer` hoặc `TfidfVectorizer` của `scikit-learn`. Phân loại `priority` (`High`, `Medium`, `Low`) bằng 1 trong 3 model: **Random Forest Classifier**, **Logistic Regression**, hoặc **Decision Tree**. Bắt buộc huấn luyện trước và **load model + vectorizer từ file `.pkl`**. | `Y1 (30%)`, `Y2 (25%)` |
| **Module 3: Tự động soạn thảo phản hồi (LLM + Async)** | Khi đơn hàng được phân loại có `priority == "High"`, sử dụng **OpenAI API** để tự động soạn email phản hồi cho khách hàng. Bắt buộc sử dụng **FastAPI `BackgroundTasks`** để thực hiện bất đồng bộ (không chặn luồng đặt hàng của user) và lưu kết quả soạn thảo vào bảng **`OrderLogs`** (`order_logs`). | `Y1 (30%)`, `Y4 (20%)` |
| **Module 4: Cơ sở dữ liệu & Triển khai Serverless** | Kết nối cơ sở dữ liệu **Supabase PostgreSQL** qua **Supavisor Connection Pooler (cổng `6543`)**. Triển khai toàn bộ ứng dụng lên **Vercel** có file cấu hình `vercel.json`, cấu hình `OPENAI_API_KEY` và `DATABASE_URL` trong Vercel Environment Variables, xuất bản thành công dưới tên miền `.vercel.app`. | `Y3 (25%)` |
| **Hệ thống, Bảo mật & Logging (`Y4`)** | Thiết kế Database khoa học (SQLAlchemy ORM), **bảo mật API bằng xác thực `API Key`** (`X-API-Key` header), tổ chức code sạch theo kiến trúc phân tầng, có ghi log hệ thống và bảng `OrderLogs`. | `Y4 (20%)` |

---

### 2.2. Nhóm B — Chức năng Mở rộng của Website Bán Giày SHOEX (E-Commerce Domain Extensions)

Để biến bài toán "Quản lý đơn hàng" trong ASM thành một sản phẩm thương mại điện tử bán giày hoàn chỉnh mà **không phá vỡ bất kỳ cấu trúc bắt buộc nào của Nhóm A**:

| Phân hệ | Chức năng Mở rộng SHOEX | Cách kết nối mượt mà vào Yêu cầu Bắt buộc ASM |
| :--- | :--- | :--- |
| **Khách hàng (Storefront)** | - Trang chủ SHOEX.<br>- Danh sách sản phẩm giày, tìm kiếm từ khóa, lọc theo danh mục, thương hiệu, khoảng giá, size.<br>- Chi tiết sản phẩm giày với nhiều hình ảnh (`product_images`), chọn **Size** và **Màu sắc** (`product_variants`).<br>- Giỏ hàng (`carts`, `cart_items`), Đặt hàng (`checkout`), Đăng ký/Đăng nhập tài khoản (`users`), Theo dõi đơn hàng. | Khi khách hàng bấm **"Đặt hàng"** từ giỏ hàng SHOEX:<br>1. Hệ thống tạo bản ghi trong bảng `orders` có đầy đủ 5 trường bắt buộc `order_id`, `customer_name`, `product_description`, `priority`, `status` (trong đó `product_description` được tổng hợp chuẩn hóa từ tên giày, size, màu, số lượng, tổng giá trị đơn và ghi chú giao hàng của khách).<br>2. Trường `product_description` này lập tức được đưa vào **Module 2 (ML `.pkl`)** để dự đoán `priority` (`High`/`Medium`/`Low`), và nếu là `High` sẽ kích hoạt **Module 3 (`BackgroundTasks` + OpenAI API $\rightarrow$ `OrderLogs`)**. |
| **Quản trị viên (Admin Portal)** | - Dashboard thống kê doanh thu, tổng đơn, phân bố đơn `High/Medium/Low Priority`.<br>- CRUD Danh mục giày (`categories`).<br>- CRUD Sản phẩm giày (`products`, `product_images`) & Quản lý tồn kho theo Size/Màu (`product_variants`).<br>- Quản lý Khách hàng (`users`). | Ngoài luồng khách đặt giày từ Storefront, Admin Portal và Swagger `/docs` còn cung cấp luồng **"Tạo/Kiểm tra Đơn hàng ASM (ASM Direct Mode)"** nhận đúng payload `{customer_name, product_description, status}` bảo vệ bằng `X-API-Key` để giảng viên chấm trực tiếp Module 1, Module 2, Module 3 và bảng `OrderLogs`. |

---

## 3. Phương án Dữ liệu Huấn luyện ML, Quy tắc Gán nhãn & Đánh giá Mô hình (Module 2 ASM)

Thực hiện theo đúng ghi chú tại trang 4 của `ITA203-Assignment.pdf`: *"Model ML: Khuyến khích sử dụng thư viện scikit-learn. Sinh viên tự tìm tập dữ liệu mẫu đơn hàng (có thể dùng tập dữ liệu giả lập từ Kaggle) để train model trước khi nhúng vào dự án."*

### 3.1. Phương án Xây dựng Tập Dữ liệu Huấn luyện (`ml_training/dataset/shoe_orders_training.csv`)
- Kết hợp cấu trúc mô tả đơn hàng thương mại điện tử giả lập (theo mẫu Kaggle E-commerce Orders / Customer Support Requests) và miền dữ liệu chuyên biệt ngành bán lẻ giày dép (**SHOEX**), bao gồm cả tiếng Việt và thuật ngữ thương mại điện tử thông dụng (tên dòng giày, size, màu, hình thức giao hàng).
- Cấu trúc tập dữ liệu gồm các cột chính:
  - `product_description` (`TEXT`): Chuỗi mô tả sản phẩm giày được đặt kết hợp với ghi chú/yêu cầu xử lý đơn hàng.
  - `priority` (`VARCHAR`): Nhãn mục tiêu thuộc tập `{"High", "Medium", "Low"}`.
- Quy mô dữ liệu dự kiến: Tối thiểu **450 – 600 mẫu** được phân bố cân bằng giữa 3 lớp (`~150–200 mẫu/lớp`) để tránh hiện tượng lệch lớp (class imbalance).

### 3.2. Quy tắc Nghiệp vụ Gán nhãn `High` / `Medium` / `Low` (Labeling Rubric)
Để mô hình học máy dựa trên `CountVectorizer` / `TfidfVectorizer` học được các đặc trưng từ vựng rõ ràng, tập dữ liệu huấn luyện được gán nhãn theo bộ quy tắc nhất quán sau:

| Nhãn (`priority`) | Định nghĩa Nghiệp vụ trong SHOEX | Tín hiệu Ngôn ngữ / Từ khóa Đặc trưng trong `product_description` |
| :---: | :--- | :--- |
| **`High`** | Đơn hàng khẩn cấp, đơn khách VIP/đơn sỉ số lượng lớn, sản phẩm giày phiên bản giới hạn (Limited Edition), hoặc đơn đổi trả/bảo hành lỗi cần xử lý ngay lập tức. | - Yêu cầu thời gian: *"giao gấp"*, *"hỏa tốc"*, *"urgent"*, *"express"*, *"trong ngày"*, *"kịp sự kiện/sinh nhật/chuyến bay"*.<br>- Giá trị/Số lượng/Phân khúc: *"VIP"*, *"Limited Edition"*, *"đơn sỉ"*, *"số lượng lớn"*, *"tổng đơn trên 5 triệu"*, *"Air Jordan / Yeezy / Collab bản giới hạn"*.<br>- Sự cố cần ưu tiên: *"đổi size gấp"*, *"giao nhầm size"*, *"lỗi keo/rách hộp cần đền bù ngay"*. |
| **`Medium`** | Đơn hàng mua giày chính hãng tiêu chuẩn có kèm yêu cầu giao nhận cụ thể (khung giờ, đóng gói, kiểm hàng) nhưng không đòi hỏi hỏa tốc khẩn cấp. | - Yêu cầu giao nhận: *"giao giờ hành chính"*, *"gọi trước khi giao"*, *"bọc 2 lớp hộp (double box)"*, *"kiểm tra kỹ đường may"*, *"giao buổi chiều/cuối tuần"*.<br>- Sản phẩm: Các dòng giày thể thao/chạy bộ/công sở phổ thông (1–2 đôi). |
| **`Low`** | Đơn hàng thông thường không có ghi chú đặc biệt, đơn giao tiết kiệm tiêu chuẩn, hoặc đơn mua phụ kiện giày/dép cơ bản. | - Yêu cầu giao nhận: *"giao tiêu chuẩn"*, *"giao tiết kiệm"*, *"không gấp"*, *"nhận lúc nào cũng được"*, *"để ở lễ tân/bảo vệ"*.<br>- Sản phẩm: Giày canvas basic, dép sandal, dây giày, tất/vớ, bình vệ sinh giày, không có yêu cầu chăm sóc đặc biệt. |

### 3.3. Quy trình Tiền xử lý, Huấn luyện & Đánh giá Mô hình (Không suy đoán độ chính xác khi chưa chạy thực nghiệm)
1. **Tiền xử lý (`app/ai/preprocessor.py`)**:
   - Chuẩn hóa chữ thường (`lowercase`), loại bỏ khoảng trắng thừa và ký tự điều khiển, giữ lại các từ khóa tiếng Việt có dấu và thuật ngữ giày/vận chuyển.
   - Vector hóa bằng `TfidfVectorizer(ngram_range=(1, 2), max_features=3000, sublinear_tf=True)` (hoặc so sánh với `CountVectorizer`).
2. **Chia tập dữ liệu & Huấn luyện (`ml_training/train_priority_model.py`)**:
   - Chia tập dữ liệu theo tỷ lệ **80% Train / 20% Test** có phân tầng (`stratify=y`, cố định `random_state=42`).
   - Huấn luyện thử nghiệm cả 3 thuật toán được phép trong ASM:
     1. `RandomForestClassifier(n_estimators=200, random_state=42)`
     2. `LogisticRegression(max_iter=1000, random_state=42)`
     3. `DecisionTreeClassifier(max_depth=15, random_state=42)`
3. **Phương pháp Đánh giá (Evaluation Metrics)**:
   - Đánh giá định lượng trên tập Test độc lập (20%) và kiểm định chéo 5-Fold (`5-Fold Stratified Cross-Validation`) thông qua các chỉ số:
     - **Accuracy** (Độ chính xác tổng thể).
     - **Macro-averaged Precision, Recall, F1-Score** (đặc biệt chú trọng **Recall và F1 của lớp `High`** để không bỏ sót đơn hàng khẩn cấp cần OpenAI soạn email).
     - **Confusion Matrix** (Ma trận nhầm lẫn 3x3 cho `High`, `Medium`, `Low`).
   - **Nguyên tắc trung thực học thuật**: Tài liệu thiết kế này **không tự tuyên bố trước con số phần trăm độ chính xác** khi chưa chạy thực nghiệm. Toàn bộ bảng chỉ số thực tế sau khi chạy script huấn luyện sẽ được xuất tự động ra báo cáo `ml_training/evaluation_report.json` và ghi vào tài liệu nghiệm thu.
   - Mô hình có `Macro F1-Score` cao nhất trên tập Test sẽ được đóng gói cùng Vectorizer thành file `.pkl` tại `app/ai/artifacts/tfidf_vectorizer.pkl` và `app/ai/artifacts/priority_model.pkl`.

---

## 4. Ma trận Phân quyền Truy cập: Web SSR, API Khách hàng, API Quản trị & API Kiểm tra ASM (`X-API-Key`)

Để đáp ứng đồng thời trải nghiệm người dùng trên trình duyệt và yêu cầu **"bảo mật (xác thực bằng API Key)"** trong tiêu chí `Y4 (20%)` của ASM, hệ thống phân định rõ 4 cấp độ truy cập:

| Nhóm Endpoint / Route | Đường dẫn (Path Pattern) | Cơ chế Xác thực & Phân quyền | Đối tượng Sử dụng |
| :--- | :--- | :--- | :--- |
| **1. Giao diện & API Công khai (Public Access)** | - Web: `GET /`, `GET /products`, `GET /products/{id}`, `GET /login`, `GET /register`<br>- API: `GET /api/v1/health`, `GET /api/v1/products`, `GET /api/v1/products/{id}`, `GET /api/v1/categories`<br>- Docs: `GET /docs`, `GET /openapi.json` | **Không yêu cầu xác thực (Public)**.<br>Khách vãng lai có thể xem trang chủ, tìm kiếm/lọc giày, xem chi tiết size/màu và mở trang Swagger `/docs`. | Khách vãng lai, Khách hàng, Giảng viên chấm bài. |
| **2. Giao diện & Thao tác Khách hàng (Customer Authenticated)** | - Web: `GET /cart`, `POST /cart/add`, `POST /cart/update`, `POST /cart/remove`, `GET /checkout`, `POST /checkout`, `GET /my-orders`, `GET /my-orders/{order_id}`<br>- API: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/cart`, `POST /api/v1/checkout` | **Session Cookie (`user_id`, `role='customer'` hoặc `'admin'`)**.<br>Bảo vệ các thao tác giỏ hàng, đặt mua giày và xem lịch sử đơn hàng cá nhân. | Khách hàng đã đăng nhập trên trình duyệt. |
| **3. Giao diện Quản trị viên (Admin Web Portal)** | - Web: `GET /admin`, `GET /admin/products`, `POST /admin/products/...`, `GET /admin/categories`, `POST /admin/categories/...`, `GET /admin/orders`, `POST /admin/orders/...`, `GET /admin/customers`, `GET /admin/order-logs` | **Session Cookie (`role == 'admin'`)**.<br>Nếu chưa đăng nhập hoặc tài khoản thường (`customer`) cố truy cập sẽ bị chặn (`HTTP 403` / chuyển hướng về `/login`). | Quản trị viên cửa hàng SHOEX. |
| **4. REST API Quản trị & Kiểm tra ASM (`X-API-Key` Protected)** | - API Đơn hàng ASM: `GET /api/v1/orders`, `GET /api/v1/orders/{order_id}`, `POST /api/v1/orders`, `PUT /api/v1/orders/{order_id}`, `DELETE /api/v1/orders/{order_id}`<br>- API Log Email AI: `GET /api/v1/order-logs`, `GET /api/v1/order-logs/{order_id}`<br>- API Dự đoán ML độc lập: `POST /api/v1/ai/predict-priority`<br>- API Quản trị Danh mục/Sản phẩm/Biến thể: `POST/PUT/DELETE /api/v1/products...`, `POST/PUT/DELETE /api/v1/categories...` | **Bắt buộc xác thực bằng Header `X-API-Key`** (đối chiếu với biến môi trường `APP_API_KEY` bằng `secrets.compare_digest`), hoặc Session Admin hợp lệ khi gọi từ Admin UI.<br>Thiếu hoặc sai `X-API-Key` trả về `HTTP 401/403 Unauthorized`. | Giảng viên chấm bài trên Swagger `/docs` (nút **Authorize**), hệ thống tích hợp bên ngoài, hoặc Admin. |

---

## 5. Bảng Đối chiếu Từng Yêu cầu ASM với Module Kiến trúc Tương ứng (Traceability Matrix)

| Mã Yêu cầu | Nội dung Yêu cầu trong `ITA203-Assignment.pdf` | Module / File Thiết kế trong Dự án SHOEX |
| :--- | :--- | :--- |
| **ASM-M1.1** | Web & API quản lý đơn hàng bằng FastAPI & SQLAlchemy | `app/routers/web_admin.py`, `app/routers/web_store.py`, `app/routers/api_orders.py`, `app/services/order_service.py` |
| **ASM-M1.2** | Bảng `orders` có đủ 5 trường: `order_id`, `customer_name`, `product_description`, `priority`, `status` | `app/models/order.py` (Model `Order` ánh xạ bảng `orders` giữ nguyên vẹn tên 5 cột bắt buộc của ASM, mở rộng thêm các cột E-commerce và bảng `order_details`) |
| **ASM-M2.1** | Tiền xử lý `product_description` bằng `CountVectorizer` hoặc `TfidfVectorizer` | `app/ai/preprocessor.py` & `ml_training/train_priority_model.py` (`TfidfVectorizer`) |
| **ASM-M2.2** | Sử dụng 1 trong 3 model: `RandomForestClassifier`, `LogisticRegression`, `DecisionTreeClassifier` | `ml_training/train_priority_model.py` (Huấn luyện và đánh giá thực nghiệm 3 model, chọn model tối ưu xuất ra `.pkl`) |
| **ASM-M2.3** | Lưu và tải mô hình từ file `.pkl` | `app/ai/artifacts/tfidf_vectorizer.pkl` & `app/ai/artifacts/priority_model.pkl` nạp qua Singleton tại `app/ai/ml_classifier.py` |
| **ASM-M3.1** | Dùng OpenAI API tự động soạn email cho đơn hàng có `priority == "High"` | `app/ai/openai_mailer.py` (Sử dụng SDK `openai` đọc `OPENAI_API_KEY` từ biến môi trường, có timeout chặt chẽ & fallback an toàn) |
| **ASM-M3.2** | Dùng `BackgroundTasks` để chạy tác vụ soạn email và lưu vào `OrderLogs` | `app/tasks/order_background.py` (`process_high_priority_order_task`) & `app/models/order_log.py` (Bảng `order_logs` / `OrderLogs`) |
| **ASM-M4.1** | Kết nối Supabase PostgreSQL qua Supavisor (cổng `6543`) | `app/core/database.py` (Chuẩn hóa `DATABASE_URL` cổng `6543`, sử dụng `NullPool` và `pool_pre_ping=True`) |
| **ASM-M4.2** | Triển khai lên Vercel có `vercel.json` và biến môi trường `OPENAI_API_KEY`, `DATABASE_URL` | `vercel.json`, `api/index.py`, `.env.example` |
| **ASM-Y4.1** | Bảo mật xác thực bằng API Key, code sạch, có log | `app/core/security.py` (Dependency `verify_api_key` kiểm tra header `X-API-Key`), `app/core/logging_config.py` |
