# SHOEX IMPLEMENTATION ROADMAP — Lộ trình Triển khai Dự án theo Từng Giai đoạn

Tài liệu này hoạch định lộ trình triển khai chi tiết từ con số 0 cho dự án **SHOEX – Website thương mại điện tử chuyên bán giày tích hợp AI**, đảm bảo hoàn thành toàn bộ yêu cầu bắt buộc của **ASM ITA203** (`30% Kỹ thuật + 25% Mô hình AI + 25% Triển khai Vercel/Supabase + 20% Hệ thống/Bảo mật/Log = 100%`) kết hợp trải nghiệm mua sắm giày chuyên nghiệp.

---

## 1. Sơ đồ Lộ trình Tổng thể (6 Phases)

```mermaid
flowchart LR
    P1["Phase 1<br/>Nền tảng FastAPI &<br/>Supabase (Port 6543)"] --> P2["Phase 2<br/>Huấn luyện ML (.pkl)<br/>Vector hóa & Phân loại"]
    P2 --> P3["Phase 3<br/>OpenAI API &<br/>BackgroundTasks -> OrderLogs"]
    P3 --> P4["Phase 4<br/>Core APIs, API Key Auth<br/>& Nghiệp vụ Giày SHOEX"]
    P4 --> P5["Phase 5<br/>Giao diện Web SSR<br/>(Storefront & Admin AI)"]
    P5 --> P6["Phase 6<br/>Kiểm thử, Cấu hình<br/>vercel.json & Deploy"]
```

---

## 2. Chi tiết Công việc Từng Giai đoạn (Phased Breakdown)

### Phase 1: Khởi tạo Nền tảng FastAPI & Kết nối Supabase PostgreSQL (Cổng `6543`)
- **Mục tiêu**: Thiết lập khung dự án sạch, cấu hình biến môi trường và kết nối thành công tới Supabase PostgreSQL qua Supavisor cổng `6543`.
- **Hạng mục công việc**:
  1. Thiết lập cấu trúc thư mục chuẩn (`app/`, `api/`, `ml_training/`, `tests/`), file `requirements.txt` và `.env.example`.
  2. Xây dựng `app/core/config.py` và `app/core/logging_config.py`.
  3. Xây dựng `app/core/database.py` kết nối Supabase qua cổng `6543` với `NullPool` và `pool_pre_ping=True`.
  4. Định nghĩa toàn bộ SQLAlchemy ORM Models trong `app/models/`:
     - **Nhóm bắt buộc ASM**: `Order` (`orders`), `OrderLog` (`order_logs` / `OrderLogs`).
     - **Nhóm thương mại điện tử SHOEX**: `User`, `Category`, `Product`, `ProductImage`, `ProductVariant`, `Cart`, `CartItem`, `OrderDetail`.
  5. Viết script khởi tạo bảng (`Base.metadata.create_all`) và nạp dữ liệu mẫu ban đầu (Danh mục giày, 12+ mẫu giày Sneaker/Running/Basketball kèm biến thể Size/Màu/Tồn kho, tài khoản Admin & Customer mẫu).
- **Đầu ra nghiệm thu**: Kết nối Supabase cổng `6543` thành công, các bảng được tạo đầy đủ với PK, FK, CHECK, UNIQUE.

---

### Phase 2: Xây dựng & Huấn luyện Module Machine Learning Phân loại Đơn hàng (Module 2 ASM — 25% Điểm)
- **Mục tiêu**: Xây dựng bộ dữ liệu đơn hàng giày thực tế, tiền xử lý văn bản và huấn luyện mô hình phân loại `priority` (`High`, `Medium`, `Low`), xuất ra file `.pkl`.
- **Hạng mục công việc**:
  1. Xây dựng tập dữ liệu huấn luyện `ml_training/dataset/shoe_orders_training.csv` (tối thiểu 300–500 mẫu mô tả đơn hàng giày đa dạng tình huống:
     - **`High`**: Đơn hàng VIP/giá trị lớn, mua nhiều đôi, giày phiên bản giới hạn (Limited Edition), yêu cầu giao gấp hỏa tốc trong ngày, quà tặng sự kiện khẩn cấp, hoặc yêu cầu đổi trả/bảo hành lỗi gấp.
     - **`Medium`**: Đơn hàng mua giày thông thường có yêu cầu giao giờ hành chính, gọi trước khi giao, đóng gói hộp bảo vệ.
     - **`Low`**: Đơn hàng tiêu chuẩn, giao tiết kiệm không gấp, mua phụ kiện/dép hoặc đơn thông thường không có yêu cầu đặc biệt).
  2. Viết script `ml_training/train_priority_model.py`:
     - Tiền xử lý & Vector hóa `product_description` bằng **`TfidfVectorizer`** (hoặc `CountVectorizer`).
     - Huấn luyện và đánh giá các mô hình theo đúng danh sách bắt buộc của ASM: **Random Forest Classifier**, **Logistic Regression**, **Decision Tree**.
     - Xuất bộ Vectorizer và Model đạt độ chính xác cao nhất ra file `.pkl` tại `app/ai/artifacts/tfidf_vectorizer.pkl` và `app/ai/artifacts/priority_model.pkl`.
  3. Xây dựng `app/ai/ml_classifier.py`:
     - Load file `.pkl` từ đĩa một lần duy nhất khi khởi động.
     - Cung cấp hàm `predict_priority(product_description: str) -> str` trả về nhãn `"High"`, `"Medium"`, hoặc `"Low"` kèm xác suất tin cậy (`confidence`).
- **Đầu ra nghiệm thu**: File `.pkl` được tạo sẵn, hàm dự đoán chạy dưới 5ms và phân loại chính xác các kịch bản đơn hàng `High / Medium / Low`.

---

### Phase 3: Tích hợp OpenAI API & FastAPI BackgroundTasks (Module 3 ASM — Trọng tâm `Y1` & `Y4`)
- **Mục tiêu**: Tự động soạn thảo email phản hồi cho các đơn hàng có `priority == "High"` ở chế độ chạy ngầm (`BackgroundTasks`) và lưu vào bảng `OrderLogs`.
- **Hạng mục công việc**:
  1. Xây dựng `app/ai/openai_mailer.py`:
     - Kết nối OpenAI SDK bằng `OPENAI_API_KEY` từ biến môi trường.
     - Thiết kế System Prompt & User Prompt chuyên biệt cho thương hiệu giày **SHOEX**: Dựa trên `order_id`, `customer_name`, `product_description`, tự động soạn Tiêu đề (`email_subject`) và Nội dung (`email_content`) xác nhận đơn hàng ưu tiên cao, cam kết xử lý/giao giày hỏa tốc.
     - Bổ sung cơ chế Fallback an toàn khi môi trường chấm bài chưa cấu hình hoặc hết hạn mức OpenAI key (ghi rõ trạng thái vào log để không làm gãy luồng ứng dụng).
  2. Xây dựng `app/tasks/order_background.py`:
     - Định nghĩa hàm `process_high_priority_order_task(order_id: int)` được kích hoạt qua `fastapi.BackgroundTasks`.
     - Mở session DB độc lập, gọi `openai_mailer`, lưu bản ghi mới vào bảng `OrderLogs` (`order_logs`) và ghi log hệ thống.
- **Đầu ra nghiệm thu**: Khi tạo đơn hàng có `priority == "High"`, HTTP response trả về tức thì (< 300ms), và sau 1–2 giây bảng `OrderLogs` tự động xuất hiện bản ghi email hoàn chỉnh do OpenAI soạn thảo.

---

### Phase 4: Xây dựng Tầng Services, REST APIs & Bảo mật API Key (Module 1 & Tiêu chí `Y4`)
- **Mục tiêu**: Cung cấp hệ thống RESTful API đầy đủ chức năng CRUD, bảo mật bằng API Key (`X-API-Key`) và xử lý trọn vẹn nghiệp vụ đặt giày SHOEX.
- **Hạng mục công việc**:
  1. Xây dựng `app/core/security.py`:
     - Dependency `verify_api_key` kiểm tra header `X-API-Key` cho các API quản trị/dữ liệu theo yêu cầu tiêu chí `Y4`.
     - Cơ chế băm mật khẩu và xác thực phiên đăng nhập người dùng (Customer & Admin).
  2. Xây dựng `app/services/order_service.py`:
     - Hỗ trợ cả **2 luồng tạo đơn**:
       - *Luồng 1 (ASM Direct API / Quick Test)*: Nhận trực tiếp `{customer_name, product_description, status}` $\rightarrow$ Gọi ML `.pkl` gán `priority` $\rightarrow$ Lưu `Orders` $\rightarrow$ Nếu `High` thì chạy `BackgroundTasks` lưu `OrderLogs`.
       - *Luồng 2 (SHOEX E-Commerce Checkout)*: Khách đặt mua giày từ giỏ hàng (kèm Size & Màu) $\rightarrow$ Kiểm tra và trừ tồn kho `ProductVariants` $\rightarrow$ Lưu `OrderDetails` (chốt `unit_price` tại thời điểm đặt) $\rightarrow$ Tự động tổng hợp chuỗi `product_description` $\rightarrow$ Gọi ML `.pkl` gán `priority` $\rightarrow$ Lưu `Orders` $\rightarrow$ Nếu `High` thì kích hoạt `BackgroundTasks` lưu `OrderLogs`.
  3. Xây dựng `app/routers/api_orders.py` và `app/routers/api_products.py`:
     - Đầy đủ CRUD `/api/v1/orders`, `/api/v1/order-logs`, `/api/v1/products`, `/api/v1/categories` hiển thị rõ ràng trên `/docs`.
- **Đầu ra nghiệm thu**: Toàn bộ API test trực tiếp được trên Swagger UI (`/docs`) với nút Authorize `X-API-Key`.

---

### Phase 5: Xây dựng Giao diện Web Server-Side Rendering (SHOEX Storefront & Admin Portal)
- **Mục tiêu**: Mang lại giao diện web bán giày chuyên nghiệp cho cả Khách hàng lẫn Quản trị viên bằng FastAPI + Jinja2 Templates.
- **Hạng mục công việc**:
  1. **Giao diện Khách hàng (`app/templates/store/`)**:
     - **Trang chủ (`home.html`)**: Banner chiến dịch giày mới, danh mục nổi bật, danh sách giày bán chạy.
     - **Danh sách & Bộ lọc giày (`product_list.html`)**: Tìm kiếm theo tên/thương hiệu, lọc theo danh mục, khoảng giá, kích cỡ (Size giày).
     - **Chi tiết sản phẩm (`product_detail.html`)**: Xem nhiều ảnh sản phẩm, chọn **Size** và **Màu sắc** (hiển thị tồn kho theo biến thể), nút Thêm vào giỏ / Mua ngay.
     - **Giỏ hàng & Đặt hàng (`cart.html`, `checkout.html`)**: Cập nhật số lượng, nhập thông tin giao nhận và **Ghi chú yêu cầu đơn hàng** (gợi ý các mẫu ghi chú gấp/VIP để demo AI phân loại `High Priority`).
     - **Theo dõi đơn hàng (`order_tracking.html`)**: Xem trạng thái đơn hàng, nhãn `Priority` do AI đánh giá, và nếu là đơn `High Priority` sẽ hiển thị luôn bức thư phản hồi ưu tiên do OpenAI tự động gửi cho khách.
  2. **Giao diện Quản trị viên (`app/templates/admin/`)**:
     - **Dashboard thống kê (`dashboard.html`)**: Tổng doanh thu, tổng đơn hàng, thống kê số lượng đơn theo mức độ ưu tiên (`High` / `Medium` / `Low`) và số email tự động đã soạn.
     - **Quản lý Đơn hàng & Test nhanh AI (`orders.html`)**: Bảng CRUD đơn hàng có bộ lọc theo `Priority` và `Status`, tích hợp hộp thoại **"Tạo/Test nhanh Đơn hàng AI (ASM Mode)"**.
     - **Nhật ký Email AI (`order_logs.html`)**: Hiển thị chi tiết từng bản ghi trong bảng `OrderLogs` (Mã đơn, Tên khách, Mô tả đơn, Thời gian chạy BackgroundTask, Tiêu đề & Nội dung Email do OpenAI soạn).
     - **CRUD Sản phẩm & Tồn kho Size/Màu (`products.html`)**, **CRUD Danh mục (`categories.html`)**, **Quản lý Khách hàng (`customers.html`)**.
- **Đầu ra nghiệm thu**: Giao diện đẹp, trực quan, responsive, thể hiện rõ nét cả tính năng bán giày SHOEX lẫn luồng AI của ASM.

---

### Phase 6: Kiểm thử, Đóng gói Serverless (`vercel.json`) & Hướng dẫn Triển khai Vercel
- **Mục tiêu**: Đảm bảo ứng dụng chạy ổn định trên Vercel và kết nối mượt với Supabase cổng `6543` theo tiêu chí `Y3 (25%)`.
- **Hạng mục công việc**:
  1. Cấu hình `api/index.py` và `vercel.json`.
  2. Viết bộ kiểm thử tự động trong `tests/` kiểm tra:
     - Nạp model `.pkl` và phân loại đúng 3 nhãn `High`, `Medium`, `Low`.
     - CRUD đơn hàng và kiểm tra bảo mật `X-API-Key`.
     - Xác minh `BackgroundTasks` tạo bản ghi trong `OrderLogs` khi `priority == "High"`.
  3. Hoàn thiện tài liệu `README.md` hướng dẫn từng bước cấu hình Supabase Supavisor (cổng `6543`), thiết lập `DATABASE_URL` + `OPENAI_API_KEY` trên Vercel Dashboard và kịch bản demo bảo vệ trước hội đồng.

---

## 3. Danh sách Kiểm tra Nghiệm thu theo Rubrics ASM (100% Score Checklist)

| Tiêu chí Đánh giá trong `ITA203-Assignment.pdf` | Trọng số | Hạng mục Kiểm tra Nghiệm thu trong SHOEX |
| :--- | :---: | :--- |
| **Y1: Kỹ thuật** (CRUD, Async, Background Tasks, ML Model, LLM) | **30%** | - [ ] CRUD đầy đủ cho `Orders` (kèm CRUD `Products`, `Categories`, `Variants`).<br>- [ ] Tích hợp mô hình ML phân loại `priority` (`High`/`Medium`/`Low`).<br>- [ ] Tích hợp OpenAI API soạn email tự động cho đơn `High`.<br>- [ ] Chạy bất đồng bộ qua FastAPI `BackgroundTasks` và lưu vào `OrderLogs`. |
| **Y2: Mô hình AI** (Tiền xử lý vector hóa đúng cách, load từ `.pkl`) | **25%** | - [ ] Tiền xử lý `product_description` bằng `TfidfVectorizer` (hoặc `CountVectorizer`).<br>- [ ] Sử dụng 1 trong 3 model bắt buộc (`RandomForestClassifier` / `LogisticRegression` / `DecisionTreeClassifier`).<br>- [ ] Có script train rõ ràng và load model + vectorizer từ file `.pkl`. |
| **Y3: Triển khai** (Chạy ổn định trên Vercel, kết nối Supabase) | **25%** | - [ ] Có file cấu hình `vercel.json` và entrypoint Serverless chuẩn.<br>- [ ] Kết nối Supabase PostgreSQL qua Supavisor **cổng `6543`**.<br>- [ ] Cấu hình `OPENAI_API_KEY` và `DATABASE_URL` qua Environment Variables. |
| **Y4: Hệ thống** (DB khoa học, bảo mật API Key, code sạch, có log) | **20%** | - [ ] Thiết kế DB chuẩn hóa với SQLAlchemy ORM.<br>- [ ] Bảo mật API bằng xác thực **API Key** (`X-API-Key`).<br>- [ ] Cấu trúc project phân tầng rõ ràng (`routers`, `services`, `models`, `ai`, `tasks`), có logging đầy đủ và bảng `OrderLogs`. |
