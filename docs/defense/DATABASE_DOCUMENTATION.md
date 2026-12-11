# SHOEX — DATABASE DOCUMENTATION (Tài liệu Cơ sở dữ liệu & Kết quả Kiểm toán)

## 1. Kiến trúc Cơ sở dữ liệu Kép (Dual-Dialect Parity)

Hệ thống thiết kế 10 bảng chuẩn hóa 3NF đồng nhất giữa hai hệ quản trị:
- **Môi trường Cloud Production (Yêu cầu ASM Y3)**: **Supabase PostgreSQL 15+** kết nối qua **Supavisor Transaction Pooler (Port `6543`)** với `SQLAlchemy NullPool`. Kịch bản DDL: `database/postgres/SHOEX_DATABASE_SCHEMA.sql`.
- **Môi trường Local Development & Kiểm thử**: **Microsoft SQL Server 2025 (`KHOAMA / SHOEX_DB`)** qua `pyodbc`. Kịch bản DDL & dữ liệu mẫu: `database/sqlserver/SHOEX_DATABASE_SQLSERVER_DEV.sql`, `SHOEX_SAMPLE_DATA_SQLSERVER.sql`.

---

## 2. Sơ đồ Thực thể Quan hệ (ERD — 10 Bảng)

```mermaid
erDiagram
    users ||--o| carts : "1-1 UNIQUE(user_id)"
    users ||--o{ orders : "1-N (ON DELETE SET NULL)"
    categories ||--o{ products : "1-N (RESTRICT)"
    products ||--o{ product_images : "1-N (CASCADE)"
    products ||--o{ product_variants : "1-N (CASCADE)"
    carts ||--o{ cart_items : "1-N (CASCADE)"
    product_variants ||--o{ cart_items : "1-N (RESTRICT)"
    orders ||--o{ order_details : "1-N (CASCADE)"
    product_variants ||--o{ order_details : "1-N (SET NULL)"
    orders ||--o{ order_logs : "1-N (CASCADE)"

    users {
        int user_id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar phone
        varchar default_address
        varchar role
        boolean is_active
    }
    categories {
        int category_id PK
        varchar name UK
        varchar slug UK
        text description
        boolean is_active
    }
    products {
        int product_id PK
        int category_id FK
        varchar sku UK
        varchar name
        varchar brand
        numeric base_price
        numeric original_price
        int sold_count
        text description
        boolean is_active
    }
    product_images {
        int image_id PK
        int product_id FK
        varchar image_url
        varchar storage_path
        varchar mime_type
        int file_size_bytes
        boolean is_primary
        int sort_order
    }
    product_variants {
        int variant_id PK
        int product_id FK
        varchar variant_sku UK
        varchar shoe_size
        varchar color
        int stock
        numeric price_override
        boolean is_active
    }
    carts {
        int cart_id PK
        int user_id FK
    }
    cart_items {
        int cart_item_id PK
        int cart_id FK
        int variant_id FK
        int quantity
    }
    orders {
        int order_id PK
        varchar customer_name
        text product_description
        varchar priority
        varchar status
        int user_id FK
        varchar customer_email
        varchar customer_phone
        varchar shipping_address
        varchar payment_method
        numeric total_amount
    }
    order_details {
        int order_detail_id PK
        int order_id FK
        int variant_id FK
        varchar product_name_snapshot
        varchar shoe_size_snapshot
        varchar color_snapshot
        numeric unit_price
        int quantity
        numeric line_total
    }
    order_logs {
        int log_id PK
        int order_id FK
        varchar priority_level
        varchar log_status
        int attempt_count
        varchar email_source
        varchar ai_model_used
        varchar email_subject
        text email_content
        text error_message
    }
```

---

## 3. Chi tiết Đáp ứng Ràng buộc ASM trên Bảng `orders` & `order_logs`

### 3.1. Bảng `orders` (Module 1 & 2 ASM)
Giữ nguyên 100% **5 trường bắt buộc của đề bài**:
1. `order_id` (`PK`, `IDENTITY`)
2. `customer_name` (`NOT NULL`, `CHECK not blank`)
3. `product_description` (`TEXT / NVARCHAR(MAX) NOT NULL` — đầu vào cho mô hình ML)
4. `priority` (`CHECK IN ('High', 'Medium', 'Low')`)
5. `status` (`CHECK IN ('Pending', 'Confirmed', 'Shipping', 'Completed', 'Cancelled')`)

Các trường thương mại điện tử mở rộng (`user_id`, `customer_email`, `customer_phone`, `shipping_address`, `payment_method`, `total_amount`) đều nullable hoặc có giá trị mặc định để hỗ trợ song song cả **đặt hàng từ giỏ hàng** và **tạo đơn trực tiếp theo ASM Mode**.

### 3.2. Bảng `order_logs` (Module 3 ASM — `OrderLogs`)
- Lưu trữ toàn bộ vòng đời xử lý `BackgroundTasks`: `PENDING → PROCESSING → COMPLETED | FAILED`.
- Ràng buộc dữ liệu chất lượng cao: `ck_order_logs_completed_payload` bắt buộc khi `log_status = 'COMPLETED'` thì `email_subject`, `email_content` không rỗng và `email_source IN ('OPENAI', 'FALLBACK')`.

---

## 4. Kết quả Kiểm toán Thực tế trên `SHOEX_DB` (07/12/2026)

| Hạng mục Kiểm tra | Kết quả Thực tế trên `SHOEX_DB` | Đánh giá |
|---|---|---|
| **Số lượng bảng** | 10 bảng (đúng 100% thiết kế) | PASS |
| **Primary Keys** | 10 PKs (`IDENTITY`) | PASS |
| **Foreign Keys** | 10 FKs với hành vi xóa chuẩn (`CASCADE` cho phụ thuộc yếu, `SET NULL` bảo tồn lịch sử `orders`/`order_details`, `RESTRICT/NO ACTION` bảo vệ `categories` và `cart_items`) | PASS |
| **CHECK Constraints** | 38 CHECK constraints (kiểm soát giá > 0, `stock >= 0`, `quantity > 0`, enum `priority`/`status`/`role`/`log_status`/`email_source`, không chuỗi trắng) | PASS |
| **UNIQUE Constraints & Filtered Unique Indexes** | 9 UNIQUE constraints + Filtered Unique Index đảm bảo tối đa 1 ảnh `is_primary = TRUE` mỗi sản phẩm và không trùng `variant_sku` khác NULL | PASS |
| **Performance Indexes** | 13 Non-PK/UQ indexes tối ưu lọc sản phẩm theo danh mục/thương hiệu/giá, lọc đơn hàng theo `(priority, status, created_at DESC)`, tra cứu `order_logs` theo `(log_status, created_at)` | PASS |
| **Triggers** | 8 Active Triggers tự động cập nhật `updated_at` trên mọi bản ghi thay đổi (PostgreSQL `BEFORE UPDATE`, SQL Server `AFTER UPDATE` xử lý multi-row + `TRIGGER_NESTLEVEL()`) | PASS |
| **Computed Column** | `order_details.line_total = ROUND(unit_price * quantity, 2)` (`STORED` ở PostgreSQL / `PERSISTED` ở SQL Server), khớp `Computed(..., persisted=True)` trong SQLAlchemy ORM | PASS |
| **Transaction & Chống Overselling** | `checkout_cart_to_order` thực hiện trừ tồn kho bằng **conditional atomic `UPDATE ... WHERE variant_id = :id AND is_active = 1 AND stock >= :qty`** kiểm tra `rowcount == 1`, chèn `Order`, `OrderDetail` (snapshot giá), `OrderLog` (`PENDING`) và xóa giỏ hàng trong **1 transaction duy nhất** | PASS |
| **Chống SQL Injection** | 100% truy vấn qua SQLAlchemy 2.0 ORM & bound parameters | PASS |

---

## 5. Lưu ý Kỹ thuật giữa ORM Mapping và SQL DDL
- Các constraint `CHECK` và `Filtered Unique Index` hiện được định nghĩa đầy đủ trong các file SQL DDL (`SHOEX_DATABASE_SCHEMA.sql` và `SHOEX_DATABASE_SQLSERVER_DEV.sql`), không phụ thuộc vào `Base.metadata.create_all()`. Vì vậy khi khởi tạo cơ sở dữ liệu mới trên Supabase, **bắt buộc chạy script `database/postgres/SHOEX_DATABASE_SCHEMA.sql` trực tiếp trong Supabase SQL Editor** để có đầy đủ toàn bộ 38 CHECK constraints, indexes và triggers.
