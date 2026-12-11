# FINAL USER GUIDE – HƯỚNG DẪN SỬ DỤNG & TRẢI NGHIỆM SHOEX

---

## 1. Địa chỉ truy cập & Tài khoản Demo (đã xác minh trực tiếp trên `SHOEX_DB`)

- **Website Cửa hàng (Storefront):** `http://127.0.0.1:8000`
- **Trang Quản trị (Admin Portal):** `http://127.0.0.1:8000/admin`
- **Tài liệu API tương tác (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Kiểm tra trạng thái hệ thống:** `http://127.0.0.1:8000/api/v1/health`

| Vai trò | Email đăng nhập | Mật khẩu | Trạng thái xác minh |
|---|---|---|---|
| **Quản trị viên (Admin)** | `admin@shoex.vn` | `admin123` | Đã xác minh live (`POST /login → 303 /admin`) |
| **Khách hàng mẫu** | `minh.nguyen@gmail.com` | `customer123` | Đã xác minh live (`POST /login → 303 /my-orders`) |

- **REST API Key (môi trường local):** Header `X-API-Key: shoex-asm-secret-api-key-2026` (nhấn nút **Authorize** góc phải trên trang `/docs` để thử API trực tiếp).

---

## 2. Hướng dẫn trải nghiệm luồng Khách hàng (Storefront)

1. **Trang chủ (`/`):** Xem sản phẩm nổi bật, bán chạy, mới nhất và danh mục giày.
2. **Danh sách & Bộ lọc (`/products`):** Tìm kiếm theo từ khóa, lọc theo danh mục, thương hiệu, size giày (`38–44`), màu sắc, khoảng giá và sắp xếp.
3. **Chi tiết sản phẩm (`/products/{id}`):** Chuyển đổi các góc chụp sản phẩm, chọn **Size & Phối Màu** bằng pill tương tác (giá và tồn kho cập nhật tức thì), chỉnh số lượng bằng nút `−`/`＋`, sau đó bấm **Thêm vào Giỏ** hoặc **Mua Ngay**.
4. **Giỏ hàng (`/cart`):** Cập nhật số lượng từng biến thể hoặc xóa khỏi giỏ.
5. **Thanh toán (`/checkout`):** Điền thông tin giao hàng, chọn `COD` hoặc `Chuyển khoản`, và nhập **Ghi chú đơn hàng**.
   - *Mẹo thử AI High Priority:* Nhập ghi chú `"Khách VIP yêu cầu giao gấp hỏa tốc trong ngày kịp sự kiện"`.
   - Khi nhấn **Xác Nhận Đặt Giày**, hệ thống trừ tồn kho nguyên tử, lưu đơn hàng, gọi mô hình ML `.pkl` xếp mức `High`, và tự động tạo `OrderLog` + chạy `BackgroundTasks` soạn email ưu tiên.
6. **Theo dõi đơn hàng & Hồ sơ (`/my-orders`):** Xem danh sách đơn hàng đã đặt, trạng thái giao hàng, mức độ ưu tiên AI, nội dung email AI phản hồi và cập nhật hồ sơ cá nhân.

---

## 3. Hướng dẫn trải nghiệm luồng Quản trị viên (Admin Portal)

1. Đăng nhập tại `/login` bằng `admin@shoex.vn` / `admin123`.
2. **Admin Dashboard (`/admin`):** Xem 4 thẻ KPI (doanh thu thực, phân bố High/Medium/Low, thống kê OrderLogs, danh mục & tồn kho), bảng so sánh thực nghiệm 3 mô hình ML (`LogisticRegression`, `RandomForestClassifier`, `DecisionTreeClassifier`) và 6 đơn hàng gần đây nhất (tối ưu truy vấn `LIMIT 6`).
3. **Quản lý Đơn hàng & Test AI (`/admin/orders`):**
   - Dùng khung **ASM Direct Test Console** để tạo nhanh đơn hàng trực tiếp bằng `customer_name` + `product_description` và quan sát AI phân loại ngay lập tức.
   - Chỉnh sửa trạng thái/độ ưu tiên của từng đơn, hoặc nhấn nút **🤖 ML** để chạy lại phân loại `.pkl` trực tiếp trên mô tả hiện tại của đơn hàng.
   - Lọc nhanh theo `Priority`, `Status` hoặc ô tìm kiếm tức thì trên bảng.
4. **Nhật ký Email AI – OrderLogs (`/admin/order-logs`):**
   - Xem toàn bộ bản ghi `OrderLog` được sắp xếp mới nhất trước (`log_id DESC`), theo dõi trạng thái (`PENDING` / `PROCESSING` / `COMPLETED` / `FAILED`), nguồn email (`OPENAI` hoặc `FALLBACK`), số lần thử (`attempt_count`) và toàn văn email.
   - Bấm **↻ Chạy / Thử lại AI Email** để kích hoạt lại `BackgroundTasks` cho đơn hàng (có cơ chế bảo vệ chống chạy trùng nếu bản ghi đang `PROCESSING`).
5. **Quản lý Sản phẩm, Danh mục, Khách hàng (`/admin/products`, `/admin/categories`, `/admin/customers`):** Thêm/sửa/xóa sản phẩm, thêm biến thể Size/Màu/Tồn kho, quản lý danh mục và danh sách khách hàng.
