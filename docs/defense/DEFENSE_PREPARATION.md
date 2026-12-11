# SHOEX — DEFENSE PREPARATION (Cẩm nang Chuẩn bị Bảo vệ Môn học ITA203)

Tài liệu này tổng hợp đầy đủ nội dung trình bày và bộ câu hỏi phản biện từ hội đồng cho buổi bảo vệ môn **Phát triển ứng dụng AI với Python (ITA203)**.

---

## 1. SHOEX giải quyết vấn đề gì?

Trong thương mại điện tử bán giày (Sneaker & Giày thể thao), các cửa hàng thường nhận hàng trăm đơn hàng mỗi ngày với mức độ khẩn cấp rất khác nhau:
- **Đơn khẩn cấp / VIP (`High`)**: Khách đặt quà sự kiện cần giao hỏa tốc trong 2 giờ, đơn sỉ giá trị lớn, hoặc khách khiếu nại lỗi giày/nhầm size cần đổi ngay cho giải đấu. Nếu xử lý theo thứ tự FIFO thông thường, cửa hàng dễ mất khách VIP hoặc gặp khủng hoảng đánh giá.
- **Đơn có yêu cầu cụ thể (`Medium`)**: Giao giờ hành chính công ty, yêu cầu gọi trước, bọc double-box cẩn thận, kèm hóa đơn/phiếu bảo hành.
- **Đơn tiêu chuẩn (`Low`)**: Mua đi học/đi chơi thường ngày, chọn giao tiết kiệm 3–5 ngày, không gấp.

**SHOEX** giải quyết bài toán bằng cách **tự động hóa hoàn toàn khâu phân loại ưu tiên và chăm sóc đơn hàng VIP**:
1. Cung cấp nền tảng mua bán giày đầy đủ (quản lý tồn kho theo từng Size & Màu, giỏ hàng 1-1, snapshot giá tại thời điểm mua).
2. Tự động đọc mô tả sản phẩm & ghi chú đơn hàng (`product_description`) qua mô hình **Machine Learning (`.pkl`)** để gắn nhãn `High / Medium / Low` tức thì.
3. Khi phát hiện đơn `High Priority`, tự động kích hoạt **OpenAI API trong `BackgroundTasks`** để soạn thảo email xác nhận VIP cá nhân hóa và lưu vết minh bạch vào bảng **`OrderLogs`**, không làm chậm trải nghiệm đặt hàng của khách.

---

## 2. Kiến trúc Hệ thống

- **Unified FastAPI Architecture**: 1 ứng dụng ASGI duy nhất phục vụ song song **RESTful API (`/api/v1/...` + Swagger `/docs`)** và **Web Server-Side Rendering (Jinja2)** cho Storefront & Admin Portal.
- **Phân tầng chuẩn kỹ thuật**: `Routers (API & Web)` → `Services (Business Logic)` → `ORM Models (SQLAlchemy 2.0)` + `AI/ML Engine` + `Async BackgroundTasks`.
- **Triển khai Serverless**: Tối ưu cho **Vercel (`vercel.json` + `api/index.py`)** kết hợp **Supabase PostgreSQL (Supavisor Port 6543, `NullPool`)** và **Supabase Storage** (lưu ảnh sản phẩm ngoài filesystem read-only của Vercel).

---

## 3. Công nghệ Sử dụng

| Nhóm | Công nghệ & Phiên bản | Vai trò |
|---|---|---|
| **Web & API Framework** | FastAPI `0.136+`, Uvicorn, Starlette, Jinja2 | REST API (OpenAPI `/docs`) & SSR Web UI |
| **ORM & Validation** | SQLAlchemy `2.0`, Pydantic `v2` | ORM 10 bảng, parameterized queries, validate request/response |
| **Database** | Supabase PostgreSQL 15+ (Port `6543`, `psycopg2-binary`) & SQL Server 2025 (Local Dev `pyodbc`) | Dual-dialect hỗ trợ phát triển cục bộ & triển khai Cloud |
| **Machine Learning** | Scikit-learn `1.8`, `TfidfVectorizer`, `LogisticRegression` (đối chiếu `RandomForest`, `DecisionTree`, `CountVectorizer`), `joblib` | Tiền xử lý, vector hóa, huấn luyện & đóng gói `.pkl` |
| **LLM / Generative AI** | OpenAI Chat Completions API (`gpt-4o-mini`), `httpx.AsyncClient` | Tự động soạn email phản hồi ưu tiên định dạng JSON |
| **Bảo mật** | `X-API-Key`, Signed HttpOnly Session Cookie (`itsdangerous`), CSRF Token, PBKDF2-HMAC-SHA256 | Tách lớp bảo mật API & Web, chống CSRF/XSS/SQLi/Open Redirect |
| **Kiểm thử** | Python `unittest`, FastAPI `TestClient` | 18 test tự động (Unit + ML + Integration + Zero-Residue DB) |

---

## 4. Thiết kế Database (10 Bảng Chuẩn hóa 3NF)

- **Nhóm Người dùng & Giỏ hàng**: `users` ←(1-1 `UNIQUE`)→ `carts` → `cart_items`.
- **Nhóm Danh mục & Giày**: `categories` → `products` → `product_images` (Filtered Unique Index đảm bảo tối đa 1 ảnh chính) & `product_variants` (tồn kho `stock >= 0` theo cặp duy nhất `shoe_size` + `color`).
- **Nhóm Đơn hàng & AI (Trọng tâm ASM)**:
  - `orders`: Giữ nguyên **5 trường bắt buộc của ASM** (`order_id`, `customer_name`, `product_description`, `priority`, `status`) + các cột mở rộng thương mại điện tử.
  - `order_details`: Lưu snapshot tên giày, size, màu và giá tại thời điểm mua (`unit_price`) + cột tự tính `line_total` (tránh sai lệch lịch sử khi đổi giá sau này).
  - `order_logs` (`OrderLogs`): Lưu vết toàn bộ vòng đời soạn email AI (`PENDING → PROCESSING → COMPLETED | FAILED`, `attempt_count`, `email_source`, `ai_model_used`, `email_subject`, `email_content`, `error_message`).

---

## 5. Quy trình Đặt hàng (E-Commerce Checkout & ASM Direct Mode)

1. **Khách hàng mua từ Storefront**: Chọn sản phẩm → chọn Size & Màu (cập nhật giá/tồn kho thực) → Thêm vào giỏ hàng → Điền thông tin giao nhận & Ghi chú tại `/checkout` → Submit (kiểm tra CSRF).
2. **Xử lý nguyên tử tại `order_service.checkout_cart_to_order`**:
   - Trừ tồn kho từng biến thể bằng câu lệnh nguyên tử `UPDATE product_variants SET stock = stock - :qty WHERE variant_id = :id AND is_active = 1 AND stock >= :qty` (kiểm tra `rowcount == 1`, chống overselling).
   - Tổng hợp chuỗi `product_description` chuẩn hóa từ danh sách giày + tổng tiền + ghi chú khách hàng.
   - Chạy mô hình ML `.pkl` dự đoán `priority` (`High` / `Medium` / `Low`).
   - Lưu `orders`, `order_details`, xóa `cart_items`, và nếu `priority == "High"` thì chèn `order_logs(log_status="PENDING")` — tất cả trong **1 transaction duy nhất**.
   - Commit xong mới đăng ký `BackgroundTasks` và chuyển hướng khách sang trang theo dõi `/my-orders/{order_id}` ngay lập tức.
3. **Chế độ ASM Direct Mode**: Giảng viên/Admin có thể test nhanh trực tiếp qua `POST /api/v1/orders` (Swagger `/docs` với `X-API-Key`) hoặc form tạo đơn nhanh trên `/admin/orders`.

---

## 6. Quy trình Machine Learning

1. **Tiền xử lý (`clean_order_text`)**: Chuẩn hóa Unicode NFC, lowercase, loại bỏ ký tự nhiễu nhưng giữ nguyên dấu tiếng Việt và chữ số (size, giờ, số lượng).
2. **Vector hóa (`TfidfVectorizer`)**: Chuyển văn bản thành ma trận TF-IDF unigram + bigram (`ngram_range=(1, 2)`, `sublinear_tf=True`, `min_df=2`), fit **chỉ trên tập Train** để tránh data leakage.
3. **Huấn luyện & Đánh giá (`ml_training/train_priority_model.py`)**:
   - Dataset 900 mẫu cân bằng (300/lớp), **dùng chung pool 14 mẫu giày ở cả 3 lớp** để triệt tiêu product-name bias.
   - Chia **Stratified Group Split 80/20** (720 Train / 180 Test nhóm mẫu câu mới hoàn toàn) + **5-Fold StratifiedGroupKFold Pipeline CV**.
   - So sánh 3 thuật toán ASM: `LogisticRegression` (5-Fold Group CV F1 = **0.9581 ± 0.0340**) > `RandomForestClassifier` (**0.8908 ± 0.0798**) > `DecisionTreeClassifier` (**0.6644 ± 0.2420**).
4. **Đóng gói & Phục vụ Runtime**: Xuất `tfidf_vectorizer.pkl` (58 KB) và `priority_model.pkl` (36 KB) bằng `joblib`; nạp 1 lần duy nhất bằng Singleton (`@lru_cache`) trong `app/ai/ml_classifier.py`.

---

## 7. Cách Hoạt động của OpenAI API

- Nằm tại `app/ai/openai_mailer.py`.
- Đọc `OPENAI_API_KEY` và `OPENAI_MODEL` (mặc định `gpt-4o-mini`) từ biến môi trường.
- Gửi prompt đóng vai Chuyên viên CSKH VIP SHOEX tới `POST https://api.openai.com/v1/chat/completions` bằng **`httpx.AsyncClient`** với `response_format={"type": "json_object"}` để ép trả về cấu trúc JSON sạch (`email_subject`, `email_content`).
- Có **timeout 6.0 giây**, **retry 2 lần** (non-blocking `await asyncio.sleep(1.0)`), và **Structured Fallback Email** tự động nếu thiếu key hoặc OpenAI API gặp sự cố — đảm bảo hệ thống không bao giờ crash và khách hàng/admin vẫn có mẫu email chuẩn để gửi.

---

## 8. BackgroundTasks Hoạt động Như Thế Nào?

- Khi đơn hàng có `priority == "High"`, API/Web **không chờ 2–6 giây** để OpenAI trả lời mà gọi `background_tasks.add_task(process_high_priority_order_task_async, order.order_id, pending_log_id)` và trả response HTTP ngay cho người dùng.
- Sau khi gửi response, FastAPI thực thi coroutine nền:
  1. Mở `SessionLocal()` **độc lập** (thông qua `anyio.to_thread.run_sync`) — tuyệt đối không tái sử dụng session của request vì session đó đã đóng.
  2. Chuyển `order_logs.log_status` từ `PENDING` → `PROCESSING`, tăng `attempt_count`.
  3. Gọi `await generate_high_priority_email_async(...)` non-blocking.
  4. Lưu kết quả vào `order_logs` với trạng thái `COMPLETED` (hoặc `FAILED` kèm `error_message` nếu gặp lỗi hệ thống).

---

## 9. Vai trò của Bảng `OrderLogs`

- Là **bằng chứng kiểm toán (Audit Trail)** và **trung tâm khôi phục lỗi** cho tác vụ AI bất đồng bộ.
- Cho phép Admin giám sát trạng thái từng email (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`), biết rõ email được tạo bởi `OPENAI` hay `FALLBACK`, số lần thử (`attempt_count`), và bấm **↻ Thử lại (Retry)** (`POST /api/v1/order-logs/{log_id}/retry` hoặc trên `/admin/order-logs`) bất cứ lúc nào.

---

## 10. Các Điểm Nổi bật của SHOEX

1. **Đầy đủ cả chiều sâu thương mại điện tử lẫn yêu cầu ASM**: Không chỉ là CRUD 1 bảng đơn giản mà là cửa hàng giày hoàn chỉnh 10 bảng (biến thể Size/Màu, giỏ hàng 1-1, trừ kho nguyên tử, snapshot giá).
2. **ML trung thực, không data leakage, không bias tên sản phẩm**: Đã áp dụng StratifiedGroupKFold Pipeline CV, chứng minh rõ vì sao `LogisticRegression` vượt `DecisionTree` trên dữ liệu TF-IDF thưa, `.pkl` chỉ nặng 94 KB tổng cộng.
3. **Bảo mật nghiêm túc chuẩn sản xuất**: Tách biệt hoàn toàn `X-API-Key` và Web Session + CSRF + RBAC + chống Open Redirect; 0% lộ bí mật ra client.
4. **Kiến trúc Async & Fallback bền vững**: Không khóa event loop, không mất trạng thái `OrderLogs`, tự động retry và có nút Retry cho Admin.
5. **18 bài kiểm thử tự động PASS 100%** (bao gồm zero-residue test trên DB thực tế).

---

## 11. Những Hạn chế Còn Tồn tại (Trung thực khi Trình bày)

1. **Tập dữ liệu ML là dữ liệu bán tổng hợp (curated synthetic dataset)**: Tuy đã loại bỏ leakage và product-name bias (900 mẫu), trong thực tế sản xuất cần thu thập lịch sử đơn hàng thật từ người dùng và huấn luyện lại định kỳ (retrain pipeline).
2. **Chưa tích hợp gửi SMTP/SendGrid thật**: Hiện tại OpenAI soạn thảo và lưu nội dung email vào `OrderLogs` (đúng yêu cầu ASM Module 3), chưa tự động gửi ra hộp thư Gmail thật của khách hàng.
3. **Giới hạn của `BackgroundTasks` trên Serverless (Vercel)**: Trên Vercel Serverless Function, thời gian chạy nền sau khi trả response bị giới hạn bởi vòng đời invocation; nếu mở rộng quy mô lớn cần chuyển sang hàng đợi chuyên dụng (Redis + Celery / QStash / Supabase Edge Functions).
4. **Hạng mục cần hoàn tất ngay trước buổi bảo vệ**: Nạp `OPENAI_API_KEY` thật, chạy DDL trên Supabase cổng `6543` và deploy live lên `.vercel.app` để xác minh trực tiếp trước hội đồng.

---

## 12. Bộ Câu hỏi Giảng viên Có Thể Đặt Ra & Gợi ý Trả lời

### Câu 1: Tại sao em chọn `LogisticRegression` thay vì `RandomForestClassifier` hay `DecisionTreeClassifier`?
- **Trả lời**: Em đã thực nghiệm cả 3 mô hình trong ASM cùng với `TfidfVectorizer` và `CountVectorizer` bằng **5-Fold StratifiedGroupKFold Pipeline CV** (các nhóm câu diễn đạt trong fold kiểm tra hoàn toàn chưa từng xuất hiện trong tập huấn luyện). Kết quả thực tế: `LogisticRegression` đạt Macro F1 cao nhất (**0.9581 ± 0.0340**), vượt `RandomForest` (0.8908) và `DecisionTree` (0.6644). Lý do toán học: dữ liệu TF-IDF có hàng nghìn chiều thưa (sparse linear-separable space), mô hình tuyến tính L2 tổng quát hóa tốt hơn cây quyết định (vốn dễ overfit vào vài từ đơn lẻ). Hơn nữa, file `priority_model.pkl` của LogisticRegression chỉ nặng **36 KB** (so với 703 KB của RandomForest), rất tối ưu cho Vercel Serverless cold start.

### Câu 2: Làm sao em đảm bảo mô hình ML không bị Data Leakage?
- **Trả lời**: Em áp dụng 3 biện pháp: (1) Chia dữ liệu theo **nhóm mẫu câu (`template_group`)** trước khi vector hóa để không có câu lặp nào xuất hiện ở cả Train và Test; (2) Dùng chung toàn bộ 14 mẫu giày cho cả 3 lớp để mô hình không học vẹt theo tên thương hiệu; (3) Chỉ gọi `tfidf.fit_transform(X_train)` trên tập huấn luyện, tập kiểm tra chỉ dùng `tfidf.transform(X_test)`, và trong 5-Fold CV dùng `Pipeline` để `fit` lại vectorizer riêng bên trong mỗi fold.

### Câu 3: Tại sao phải mở `SessionLocal()` mới bên trong `BackgroundTasks` thay vì truyền biến `db` từ endpoint?
- **Trả lời**: Vì dependency `get_db()` dùng `try ... yield db ... finally: db.close()`. Ngay khi FastAPI gửi HTTP Response xong thì session `db` của request đã bị đóng. Nếu `BackgroundTasks` dùng lại session đó sẽ gặp lỗi `DetachedInstanceError` hoặc `Session is closed`. Mở `SessionLocal()` độc lập trong worker đảm bảo vòng đời kết nối sạch và an toàn.

### Câu 4: Tại sao kết nối Supabase trên Vercel phải dùng cổng `6543` và `NullPool`?
- **Trả lời**: Vercel chạy mô hình **Serverless** — mỗi request đồng thời có thể khởi tạo một container mới. Nếu dùng kết nối trực tiếp cổng `5432` kèm SQLAlchemy `QueuePool` mặc định, hàng chục container sẽ giữ hàng trăm kết nối nhàn rỗi làm cạn giới hạn `max_connections` của PostgreSQL. Cổng **`6543` là Supavisor Transaction Pooler** của Supabase tự quản lý tái sử dụng kết nối ở tầng server; kết hợp `poolclass=NullPool` ở phía SQLAlchemy giúp mỗi tác vụ mượn và trả kết nối ngay lập tức, không gây rò rỉ connection.

### Câu 5: Nếu OpenAI API bị lỗi mạng, timeout hoặc hết quota thì đơn hàng của khách có bị lỗi không?
- **Trả lời**: Hoàn toàn không. Thứ nhất, việc tạo đơn hàng và trừ tồn kho đã commit xong trước khi `BackgroundTasks` chạy nên trải nghiệm đặt hàng không bao giờ bị gián đoạn. Thứ hai, `openai_mailer.py` cài đặt `timeout=6.0s`, tự động retry 2 lần, và nếu vẫn thất bại sẽ sinh **Structured Fallback Email**, lưu vào `order_logs` kèm `email_source="FALLBACK"` và ghi rõ nguyên nhân vào `error_message` để Admin theo dõi và bấm nút **Retry** khi dịch vụ OpenAI phục hồi.

### Câu 6: Em xử lý bài toán 2 khách cùng đặt đôi giày cuối cùng (Race Condition / Overselling) như thế nào?
- **Trả lời**: Trong `checkout_cart_to_order`, thay vì đọc `stock` ra Python rồi trừ (dễ bị race condition), em dùng câu lệnh SQL nguyên tử có điều kiện: `UPDATE product_variants SET stock = stock - :qty WHERE variant_id = :id AND is_active = 1 AND stock >= :qty` và kiểm tra `result.rowcount == 1`. Cơ sở dữ liệu khóa dòng ở mức row-level lock, nên chỉ đúng 1 transaction thành công; transaction còn lại nhận `rowcount == 0`, tự động `rollback()` toàn bộ đơn hàng và thông báo hết hàng.

### Câu 7: Tại sao REST API dùng `X-API-Key` còn Web UI dùng Session Cookie + CSRF Token?
- **Trả lời**: Nếu nhúng `APP_API_KEY` vào HTML/JS để Web UI gọi API thì bất kỳ ai mở DevTools (F12) cũng lấy được khóa API quản trị. Tách biệt hai cơ chế giúp: (1) REST API `/api/v1/*` phục vụ tích hợp hệ thống và chấm bài ASM an toàn qua `X-API-Key` (header); (2) Giao diện Web SSR dùng `HttpOnly Signed Session Cookie` (JS không đọc được) kết hợp `CSRF Token` chống tấn công giả mạo yêu cầu liên trang.

### Câu 8: Em có dùng Async không? Sync và Async trong FastAPI khác nhau thế nào trong dự án này?
- **Trả lời**: Có. Em kết hợp đúng nguyên tắc của FastAPI: các route làm việc với driver DB đồng bộ (`psycopg2`/`pyodbc`) chạy trên threadpool để không chặn event loop; còn các tác vụ I/O mạng như gọi OpenAI (`httpx.AsyncClient` trong `process_high_priority_order_task_async`), upload ảnh Supabase Storage (`httpx.AsyncClient`), xác thực CSRF (`await request.form()`) và endpoint `POST /api/v1/ai/predict-priority` (`anyio.to_thread.run_sync`) sử dụng `async/await` để xử lý đồng thời hiệu quả mà không block event loop.
