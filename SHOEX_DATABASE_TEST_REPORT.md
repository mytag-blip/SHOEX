# SHOEX DATABASE TEST REPORT — Báo cáo Hoàn thiện Dữ liệu Mẫu & Kiểm thử SQL Server (`SHOEX_DB`)

- **Ngày thực hiện**: 25/11/2026
- **Máy chủ CSDL**: Microsoft SQL Server (`KHOAMA`) — Quản lý qua SSMS 22
- **Database mục tiêu**: `SHOEX_DB`
- **File cấu trúc gốc**: [E:/CNTT/SHOEX/SHOEX_DATABASE_SQLSERVER_DEV.sql](file:///E:/CNTT/SHOEX/SHOEX_DATABASE_SQLSERVER_DEV.sql)
- **File dữ liệu mẫu**: [E:/CNTT/SHOEX/SHOEX_SAMPLE_DATA_SQLSERVER.sql](file:///E:/CNTT/SHOEX/SHOEX_SAMPLE_DATA_SQLSERVER.sql)
- **File kịch bản kiểm thử**: [E:/CNTT/SHOEX/SHOEX_DATABASE_TEST.sql](file:///E:/CNTT/SHOEX/SHOEX_DATABASE_TEST.sql)

---

## 1. Kết quả Bước 1: Kiểm tra Cấu trúc Thực tế của Database `SHOEX_DB`

Trước khi viết script dữ liệu mẫu, hệ thống đã đọc trực tiếp file [SHOEX_DATABASE_SQLSERVER_DEV.sql](file:///E:/CNTT/SHOEX/SHOEX_DATABASE_SQLSERVER_DEV.sql) và truy vấn catalog hệ thống (`sys.tables`, `sys.key_constraints`, `sys.foreign_keys`, `sys.check_constraints`, `sys.triggers`, `sys.indexes`) của `SHOEX_DB` trên SQL Server.

### 1.1. Thống kê Đối tượng Database Thực tế
| Hạng mục Kiểm tra | Số lượng Mong đợi | Số lượng Thực tế trên `SHOEX_DB` | Trạng thái |
| :--- | :-: | :-: | :---: |
| Tổng số bảng (`dbo.*`) | 10 | **10** | **KHỚP 100%** |
| Khóa chính (`Primary Keys`) | 10 | **10** | **KHỚP 100%** |
| Khóa ngoại (`Foreign Keys`) | 10 | **10** | **KHỚP 100%** |
| Ràng buộc kiểm tra (`CHECK Constraints`) | 38 | **38** | **KHỚP 100%** |
| Triggers tự động cập nhật `updated_at` | 8 | **8 (8 Active, 0 Disabled)** | **KHỚP 100%** |

### 1.2. Đặc điểm Kỹ thuật Quan trọng Phát hiện từ Schema SQL Server Thực tế
1. **Computed Column & Filtered Unique Indexes**:
   - Bảng `dbo.product_images` có Filtered Unique Index `ux_product_images_one_primary_per_product ON dbo.product_images(product_id) WHERE is_primary = 1`.
   - Bảng `dbo.product_variants` có Filtered Unique Index `ux_product_variants_variant_sku ON dbo.product_variants(variant_sku) WHERE variant_sku IS NOT NULL`.
   - Bảng `dbo.order_details` có Persisted Computed Column `line_total AS CONVERT(DECIMAL(12,2), ROUND(unit_price * quantity, 2)) PERSISTED` và Filtered Unique Index `ux_order_details_order_variant_not_null ON dbo.order_details(order_id, variant_id) WHERE variant_id IS NOT NULL`.
   - **Lưu ý tương thích SQL Server (`QUOTED_IDENTIFIER`)**: Vì có Filtered Index và Persisted Computed Column, mọi script thực thi qua CLI (`sqlcmd`) hoặc SSMS đều bắt buộc bật `SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;` ở đầu phiên làm việc để tránh lỗi `Msg 1934`. Cả 2 file `SHOEX_SAMPLE_DATA_SQLSERVER.sql` và `SHOEX_DATABASE_TEST.sql` đều đã được cấu hình đầy đủ tập lệnh `SET` chuẩn này.
2. **Bảo toàn 5 Trường Bắt buộc của ASM trên bảng `dbo.orders`**:
   - Bảng `dbo.orders` có đầy đủ: `order_id`, `customer_name`, `product_description`, `priority` (`'High'`, `'Medium'`, `'Low'`), `status` (`'Pending'`, `'Confirmed'`, `'Shipping'`, `'Completed'`, `'Cancelled'`).

---

## 2. Kết quả Bước 2 & 3: Tạo Dữ liệu Mẫu An toàn & Kiểm tra Chống Trùng Lặp (Idempotency)

Script [SHOEX_SAMPLE_DATA_SQLSERVER.sql](file:///E:/CNTT/SHOEX/SHOEX_SAMPLE_DATA_SQLSERVER.sql) đã được chạy **2 lần liên tiếp** trên `SHOEX_DB`. Nhờ cơ chế `IF NOT EXISTS` kết hợp tra cứu khóa ngoại động theo mã tự nhiên (`slug`, `email`, `sku`, `variant_sku`) bên trong khối `BEGIN TRY ... BEGIN TRANSACTION ... COMMIT ... END TRY BEGIN CATCH ... ROLLBACK ... END CATCH`:
- Lần chạy 1: Nạp đầy đủ dữ liệu mẫu vào 10 bảng.
- Lần chạy 2: Không phát sinh lỗi và **không tạo thêm bất kỳ dòng trùng lặp nào**.

### Bảng Thống kê Số lượng Bản ghi Sau Khi Nạp (Phần A)
| STT | Tên Bảng (`SHOEX_DB`) | Số lượng Yêu cầu | Số lượng Thực tế | Chi tiết Dữ liệu Mẫu Đã Nạp |
| :-: | :--- | :-: | :-: | :--- |
| 1 | `dbo.categories` | 5 | **5** | *Giày Chạy Bộ, Giày Sneaker Lifestyle, Giày Bóng Rổ, Giày Đá Bóng, Giày Công Sở & Casual* |
| 2 | `dbo.users` | 6 | **6** | 1 tài khoản `admin` (`admin@shoex.vn`) + 5 tài khoản `customer` |
| 3 | `dbo.products` | 10 | **10** | 10 mẫu giày chính hãng (*Nike, Adidas, New Balance, Jordan, Clarks, Bitis*) |
| 4 | `dbo.product_images` | 10 | **10** | 10 ảnh đại diện chính (`is_primary = 1`) lưu URL Supabase Storage |
| 5 | `dbo.product_variants` | 20 | **20** | 20 biến thể Size (38–44) & Màu sắc với mức tồn kho (`stock`) từ 4 đến 45 đôi |
| 6 | `dbo.carts` | 4 | **4** | 4 giỏ hàng gắn `1-1` với 4 khách hàng (`user_id` = 2, 3, 4, 5) |
| 7 | `dbo.cart_items` | 5 | **5** | 5 dòng sản phẩm trong giỏ hàng, không trùng biến thể |
| 8 | `dbo.orders` | 4 | **4** | 4 đơn hàng đủ 3 mức ưu tiên AI (`2 High`, `1 Medium`, `1 Low`) và 4 trạng thái (`Confirmed`, `Pending`, `Shipping`, `Completed`) |
| 9 | `dbo.order_details` | 4 | **4** | 4 dòng chi tiết đơn hàng lưu cứng `unit_price` lúc mua và tự tính `line_total` |
| 10 | `dbo.order_logs` | 2 | **2** | 2 bản ghi `OrderLogs` cho 2 đơn `High Priority` (1 `COMPLETED` bởi `OPENAI`/`gpt-4o-mini`, 1 `PENDING` chờ `BackgroundTasks`) |

---

## 3. Kết quả Bước 4: Kiểm thử Truy vấn Nghiệp vụ & Toàn vẹn Dữ liệu

### 3.1. Đối soát Tổng tiền Đơn hàng & Giá tại Thời điểm Mua (Phần D)
| `order_id` | Khách hàng | `ai_priority` | `order_status` | Sản phẩm Snapshot | Size / Màu | `unit_price` | `quantity` | `line_total` | `orders.total_amount` | Đối soát |
| :-: | :--- | :---: | :---: | :--- | :--- | ---: | :-: | ---: | ---: | :---: |
| **1** | Nguyễn Nhật Minh | `High` | `Confirmed` | Air Jordan 1 Retro High OG Chicago | 42 / Đỏ Trắng Đen Chicago | `5,500,000.00` | 2 | `11,000,000.00` | `11,000,000.00` | **MATCH** |
| **2** | Lê Đăng Khoa | `High` | `Pending` | Nike LeBron XXI Akoya | 42 / Kem Ánh Kim | `4,800,000.00` | 1 | `4,800,000.00` | `4,800,000.00` | **MATCH** |
| **3** | Trần Thu Hương | `Medium` | `Shipping` | Nike Air Zoom Pegasus 40 | 41 / Đen Trắng | `3,250,000.00` | 1 | `3,250,000.00` | `3,250,000.00` | **MATCH** |
| **4** | Phạm Ngọc Ánh | `Low` | `Completed` | Bitis Hunter Street Vintage | 38 / Kem Vintage | `950,000.00` | 1 | `950,000.00` | `950,000.00` | **MATCH** |

### 3.2. Kết quả Kiểm thử Ràng buộc Toàn vẹn Dữ liệu — Negative Tests (Phần F)
Toàn bộ 9 tình huống dữ liệu sai quy tắc đều được thực thi trong Transaction cô lập và **bị SQL Server từ chối chính xác 100%**:

| Mã Test | Kịch bản Kiểm thử Vi phạm | Kỳ vọng | Kết quả Thực tế | Mã lỗi SQL Server & Ràng buộc Đã Chặn |
| :-: | :--- | :---: | :---: | :--- |
| **F1** | Thêm sản phẩm có `category_id` không tồn tại (`-9999`) | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm Foreign Key `fk_products_category_id` |
| **F2** | Thêm biến thể có `product_id` không tồn tại (`-9999`) | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm Foreign Key `fk_product_variants_product_id` |
| **F3** | Thêm chi tiết đơn hàng có `order_id` không tồn tại (`-9999`) | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm Foreign Key `fk_order_details_order_id` |
| **F4** | Thêm biến thể có tồn kho âm (`stock = -5`) | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm CHECK Constraint `ck_product_variants_stock_non_negative` |
| **F5** | Thêm sản phẩm vào giỏ có số lượng `quantity = 0` | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm CHECK Constraint `ck_cart_items_quantity_positive` |
| **F6** | Thêm đơn hàng có `priority` không hợp lệ (`'Urgent'`) | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm CHECK Constraint `ck_orders_priority` |
| **F7** | Thêm ảnh đại diện chính thứ 2 (`is_primary = 1`) cho cùng 1 sản phẩm | `REJECTED` | **`REJECTED_OK`** | `Msg 2601`: Vi phạm Filtered Unique Index `ux_product_images_one_primary_per_product` |
| **F8** | Tạo giỏ hàng thứ 2 cho cùng 1 khách hàng (`1-1`) | `REJECTED` | **`REJECTED_OK`** | `Msg 2627`: Vi phạm UNIQUE Constraint `uq_carts_user_id` |
| **F9** | Thêm `order_logs` trạng thái `COMPLETED` nhưng để trống tiêu đề/nội dung email | `REJECTED` | **`REJECTED_OK`** | `Msg 547`: Vi phạm CHECK Constraint `ck_order_logs_completed_payload` |

---

## 4. Kết quả Bước 5: Kiểm thử CRUD & Trigger trên 8 Bảng Quan trọng

Bài kiểm thử CRUD trong [SHOEX_DATABASE_TEST.sql](file:///E:/CNTT/SHOEX/SHOEX_DATABASE_TEST.sql) đã thực thi đầy đủ `INSERT` $\rightarrow$ `UPDATE` $\rightarrow$ `SELECT` $\rightarrow$ `DELETE` trên 8 bảng (`users`, `categories`, `products`, `product_variants`, `carts`, `cart_items`, `orders`, `order_details`) bên trong một Transaction và kết thúc bằng `ROLLBACK TRANSACTION`:

1. **`INSERT`**: Tạo mới thành công bản ghi liên kết xuyên suốt 8 bảng, cột computed `order_details.line_total` tự động tính chính xác `1,800,000.00 * 2 = 3,600,000.00`.
2. **`UPDATE` & Kiểm chứng Trigger `updated_at`**: Sau lệnh `UPDATE`, cột `updated_at` tự động lớn hơn `created_at` (`user_trigger_check = TRIGGER_OK`), chứng minh cả 8 `AFTER UPDATE` Triggers hoạt động đúng và không bị đệ quy vô hạn nhờ `IF TRIGGER_NESTLEVEL() > 1 RETURN;`.
3. **Kiểm tra khóa ngoại trước khi `DELETE`**:
   - Khi cố tình `DELETE FROM dbo.categories` lúc đang còn sản phẩm tham chiếu, SQL Server lập tức chặn lại (`restricted_category_delete_blocked_as_expected = 1`) đúng thiết kế `ON DELETE NO ACTION`.
   - Khi thực hiện `DELETE` theo đúng thứ tự phụ thuộc từ bảng con lên bảng cha (`order_details` $\rightarrow$ `orders` $\rightarrow$ `cart_items` $\rightarrow$ `carts` $\rightarrow$ `product_variants` $\rightarrow$ `products` $\rightarrow$ `categories` $\rightarrow$ `users`), toàn bộ bản ghi test được xóa sạch (`remaining_crud_test_rows = 0`).
4. **Bảo toàn dữ liệu mẫu**: Sau khi `ROLLBACK TRANSACTION`, số lượng bản ghi trong cả 10 bảng của `SHOEX_DB` giữ nguyên 100%.

---

## 5. Tổng hợp các Vấn đề Đã Phát hiện, Đã Xử lý & Nội dung Chờ Giai đoạn Tiếp theo

### 5.1. Lỗi / Lưu ý Kỹ thuật Đã Phát hiện và Đã Khắc phục
- **Phát hiện**: Khi chạy `INSERT` vào bảng có Filtered Index (`product_images`, `product_variants`, `order_details`) hoặc Computed Column (`order_details.line_total`) qua công cụ dòng lệnh `sqlcmd`, mặc định của `sqlcmd` tắt `QUOTED_IDENTIFIER` nên gây lỗi `Msg 1934`.
- **Đã xử lý**: Đã bổ sung khối cấu hình `SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON; SET ANSI_PADDING ON; SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON; SET NUMERIC_ROUNDABORT OFF;` vào đầu cả hai file `SHOEX_SAMPLE_DATA_SQLSERVER.sql` và `SHOEX_DATABASE_TEST.sql` để chạy mượt mà trên cả SSMS 22 lẫn `sqlcmd`.

### 5.2. Những Nội dung Chưa Kiểm chứng ở Giai đoạn Này (Sẽ thực hiện ở Giai đoạn FastAPI & Deployment)
1. **Kết nối từ tầng Python / SQLAlchemy 2.0 ORM**: Hiện tại chưa viết code FastAPI/SQLAlchemy theo đúng quy tắc từng giai đoạn; sẽ kiểm chứng ở giai đoạn tiếp theo.
2. **Tự động gọi mô hình ML `.pkl` và OpenAI API trong `BackgroundTasks`**: Hiện tại `orders.priority` và `order_logs` được kiểm chứng ở tầng dữ liệu mẫu SQL; luồng suy luận AI tự động sẽ được kết nối khi xây dựng FastAPI backend.
3. **Đồng bộ sang Supabase PostgreSQL khi deploy Vercel**: Như ghi chú ở cuối file `SHOEX_DATABASE_SQLSERVER_DEV.sql`, database `SHOEX_DB` trên SQL Server đang đóng vai trò môi trường phát triển và kiểm thử cục bộ trên SSMS 22, còn khi triển khai lên Vercel ở bước cuối vẫn có sẵn kịch bản PostgreSQL tương ứng (`SHOEX_DATABASE_SCHEMA.sql`).
