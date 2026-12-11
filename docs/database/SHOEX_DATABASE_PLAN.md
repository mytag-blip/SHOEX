# SHOEX DATABASE PLAN — Thiết kế Cơ sở dữ liệu Supabase PostgreSQL & SQLAlchemy ORM

Tài liệu này định nghĩa thiết kế cơ sở dữ liệu hoàn chỉnh và đồng nhất cho **SHOEX** trên hệ quản trị **Supabase PostgreSQL**, được ánh xạ 1-1 qua **SQLAlchemy 2.0 ORM** và kết nối thông qua **Supavisor Connection Pooler (cổng `6543`)**.

Thiết kế này đảm bảo:
1. **Giữ nguyên 100% các bảng và trường bắt buộc của `ITA203-Assignment.pdf`**:
   - Bảng `orders` (`Order`) giữ đầy đủ 5 trường bắt buộc theo đúng tên trong đề bài: **`order_id`**, **`customer_name`**, **`product_description`**, **`priority`** (`High` / `Medium` / `Low`), **`status`**.
   - Bảng `order_logs` (`OrderLog` — tương ứng bảng **`OrderLogs`** trong đề bài) lưu trữ kết quả email phản hồi tự động do **OpenAI API** soạn thảo thông qua `BackgroundTasks` cho các đơn hàng có `priority = 'High'`.
2. **Chuẩn hóa quan hệ và ràng buộc toàn vẹn cho nghiệp vụ bán giày SHOEX**:
   - Quan hệ **`users` – `carts` là `1-1` chặt chẽ** (`||--o|` trong ERD) khớp tuyệt đối với ràng buộc `UNIQUE(user_id)`.
   - Bổ sung **Filtered / Partial Unique Index (`ux_product_images_one_primary_per_product`)** trên bảng `product_images` (`WHERE is_primary = TRUE`) đảm bảo mỗi sản phẩm giày có **tối đa 1 ảnh đại diện chính**.
   - Quản lý tồn kho theo từng **Size** và **Màu** (`product_variants`) và lưu cứng đơn giá tại thời điểm đặt hàng (`order_details.unit_price`).

---

## 1. Sơ đồ Thực thể Liên kết (ERD — Supabase PostgreSQL)

```mermaid
erDiagram
    users ||--o| carts : "sở hữu (1-1: UNIQUE user_id)"
    users ||--o{ orders : "đặt hàng (1-N)"
    categories ||--o{ products : "phân loại (1-N)"
    products ||--o{ product_images : "có nhiều ảnh (1-N, tối đa 1 ảnh chính)"
    products ||--o{ product_variants : "có biến thể size & màu (1-N)"
    carts ||--o{ cart_items : "chứa (1-N)"
    product_variants ||--o{ cart_items : "được chọn vào giỏ (1-N)"
    orders ||--o{ order_details : "bao gồm chi tiết giày (1-N)"
    product_variants ||--o{ order_details : "được đặt mua (1-N)"
    orders ||--o{ order_logs : "sinh email AI & log (1-N)"

    users {
        SERIAL user_id PK
        VARCHAR(150) full_name "NOT NULL"
        VARCHAR(150) email "UNIQUE, NOT NULL"
        VARCHAR(255) password_hash "NOT NULL"
        VARCHAR(20) phone "NULL"
        VARCHAR(500) default_address "NULL"
        VARCHAR(20) role "NOT NULL ('customer' | 'admin')"
        BOOLEAN is_active "DEFAULT TRUE"
        TIMESTAMPTZ created_at
    }

    categories {
        SERIAL category_id PK
        VARCHAR(100) name "UNIQUE, NOT NULL"
        VARCHAR(120) slug "UNIQUE, NOT NULL"
        TEXT description "NULL"
        BOOLEAN is_active "DEFAULT TRUE"
        TIMESTAMPTZ created_at
    }

    products {
        SERIAL product_id PK
        INTEGER category_id FK "NOT NULL -> categories.category_id"
        VARCHAR(50) sku "UNIQUE, NOT NULL"
        VARCHAR(200) name "NOT NULL, UNIQUE(brand, name)"
        VARCHAR(100) brand "NOT NULL"
        NUMERIC(12_2) base_price "NOT NULL, > 0"
        NUMERIC(12_2) original_price "NULL, >= base_price"
        INTEGER sold_count "NOT NULL, >= 0, DEFAULT 0"
        TEXT description "NOT NULL"
        BOOLEAN is_active "DEFAULT TRUE"
        TIMESTAMPTZ created_at
    }

    product_images {
        SERIAL image_id PK
        INTEGER product_id FK "NOT NULL -> products.product_id"
        VARCHAR(500) image_url "NOT NULL"
        BOOLEAN is_primary "NOT NULL, DEFAULT FALSE (Partial UNIQUE WHERE is_primary=TRUE)"
        INTEGER sort_order "NOT NULL, >= 0, DEFAULT 0"
    }

    product_variants {
        SERIAL variant_id PK
        INTEGER product_id FK "NOT NULL -> products.product_id"
        VARCHAR(20) shoe_size "NOT NULL (VD: 38, 39, 40, 41, 42)"
        VARCHAR(50) color "NOT NULL (VD: Trắng, Đen, Đỏ)"
        INTEGER stock "NOT NULL, >= 0, DEFAULT 0"
        NUMERIC(12_2) price_override "NULL, > 0"
        BOOLEAN is_active "DEFAULT TRUE"
    }

    carts {
        SERIAL cart_id PK
        INTEGER user_id FK "UNIQUE, NOT NULL -> users.user_id (Quan hệ 1-1)"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    cart_items {
        SERIAL cart_item_id PK
        INTEGER cart_id FK "NOT NULL -> carts.cart_id"
        INTEGER variant_id FK "NOT NULL -> product_variants.variant_id"
        INTEGER quantity "NOT NULL, > 0"
        TIMESTAMPTZ added_at
    }

    orders {
        SERIAL order_id PK "[BẮT BUỘC ASM 1/5] Mã đơn hàng"
        VARCHAR(150) customer_name "[BẮT BUỘC ASM 2/5] Tên khách hàng"
        TEXT product_description "[BẮT BUỘC ASM 3/5] Mô tả đơn hàng để vector hóa ML"
        VARCHAR(20) priority "[BẮT BUỘC ASM 4/5] High | Medium | Low"
        VARCHAR(30) status "[BẮT BUỘC ASM 5/5] Pending | Confirmed | Shipping | Completed | Cancelled"
        INTEGER user_id FK "NULL -> users.user_id"
        VARCHAR(150) customer_email "NULL"
        VARCHAR(20) customer_phone "NULL"
        VARCHAR(500) shipping_address "NULL"
        NUMERIC(12_2) total_amount "NOT NULL, >= 0, DEFAULT 0"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    order_details {
        SERIAL order_detail_id PK
        INTEGER order_id FK "NOT NULL -> orders.order_id"
        INTEGER variant_id FK "NULL -> product_variants.variant_id"
        VARCHAR(200) product_name_snapshot "NOT NULL"
        VARCHAR(20) shoe_size_snapshot "NOT NULL"
        VARCHAR(50) color_snapshot "NOT NULL"
        NUMERIC(12_2) unit_price "NOT NULL, >= 0 (Giá chốt tại thời điểm đặt)"
        INTEGER quantity "NOT NULL, > 0"
    }

    order_logs {
        SERIAL log_id PK "[BẮT BUỘC ASM - Bảng OrderLogs]"
        INTEGER order_id FK "NOT NULL -> orders.order_id"
        VARCHAR(20) priority_level "NOT NULL ('High')"
        VARCHAR(255) email_subject "NOT NULL"
        TEXT email_content "NOT NULL (Nội dung email OpenAI soạn thảo)"
        VARCHAR(50) ai_model_used "NOT NULL, DEFAULT 'gpt-4o-mini'"
        VARCHAR(30) log_status "NOT NULL ('GENERATED' | 'FALLBACK_GENERATED')"
        TIMESTAMPTZ created_at
    }
```

---

## 2. Bảng Đối chiếu Nhất quán: PostgreSQL Table $\leftrightarrow$ SQLAlchemy Model $\leftrightarrow$ File Module

Toàn bộ 10 bảng trong ERD khớp 1-1 với 10 class SQLAlchemy ORM trong `app/models/`:

| STT | Tên Bảng PostgreSQL | Tên Class SQLAlchemy | File Định nghĩa trong `app/models/` | Phân loại Yêu cầu | Quan hệ Chính |
| :-: | :--- | :--- | :--- | :---: | :--- |
| **1** | **`orders`** | `Order` | `app/models/order.py` | **Bắt buộc ASM (Module 1 & 2)** | `N-1` với `User`, `1-N` với `OrderDetail`, `1-N` với `OrderLog` |
| **2** | **`order_logs`** | `OrderLog` | `app/models/order_log.py` | **Bắt buộc ASM (Module 3 - `OrderLogs`)** | `N-1` với `Order` (`orders.order_id`) |
| **3** | `users` | `User` | `app/models/user.py` | Mở rộng SHOEX | `1-1` với `Cart` (`uselist=False`), `1-N` với `Order` |
| **4** | `categories` | `Category` | `app/models/category.py` | Mở rộng SHOEX | `1-N` với `Product` |
| **5** | `products` | `Product` | `app/models/product.py` | Mở rộng SHOEX | `N-1` với `Category`, `1-N` với `ProductImage`, `1-N` với `ProductVariant` |
| **6** | `product_images` | `ProductImage` | `app/models/product.py` | Mở rộng SHOEX | `N-1` với `Product` (Có Partial Unique Index cho `is_primary = TRUE`) |
| **7** | `product_variants` | `ProductVariant` | `app/models/product.py` | Mở rộng SHOEX | `N-1` với `Product`, `1-N` với `CartItem`, `1-N` với `OrderDetail` |
| **8** | `carts` | `Cart` | `app/models/cart.py` | Mở rộng SHOEX | **`1-1` với `User`** (`UNIQUE(user_id)`), `1-N` với `CartItem` |
| **9** | `cart_items` | `CartItem` | `app/models/cart.py` | Mở rộng SHOEX | `N-1` với `Cart`, `N-1` với `ProductVariant` |
| **10** | `order_details` | `OrderDetail` | `app/models/order.py` | Mở rộng SHOEX | `N-1` với `Order`, `N-1` với `ProductVariant` |

---

## 3. Đặc tả Chi tiết Hai Bảng Bắt buộc của ASM (`orders` & `order_logs`)

### 3.1. Bảng `orders` (SQLAlchemy Model: `Order` — `app/models/order.py`)
Đề bài `ITA203-Assignment.pdf` (Module 1, trang 3) quy định:
> *"Xây dựng trang web quản lý đơn hàng (Orders) bằng FastAPI & SQLAlchemy. Dữ liệu gồm: `order_id`, `customer_name`, `product_description`, `priority` (High/Medium/Low), `status`."*

Bảng `orders` giữ nguyên tên 5 trường bắt buộc này ở vị trí trung tâm, đồng thời bổ sung các trường phục vụ giao nhận giày (cho phép `NULL` hoặc có giá trị mặc định để khi giảng viên gửi JSON chỉ có đúng 5 trường của ASM thì DB vẫn lưu thành công 100%):

| STT | Tên Cột | Kiểu PostgreSQL | Ràng buộc (Constraints) | Vai trò & Quy tắc Nghiệp vụ |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **`order_id`** | `SERIAL` (`INTEGER`) | `PRIMARY KEY` | **[Bắt buộc ASM 1/5]** Mã đơn hàng tự tăng duy nhất. |
| **2** | **`customer_name`** | `VARCHAR(150)` | `NOT NULL`, `CHECK (LENGTH(BTRIM(customer_name)) > 0)` | **[Bắt buộc ASM 2/5]** Tên khách hàng đặt đơn. |
| **3** | **`product_description`** | `TEXT` | `NOT NULL`, `CHECK (LENGTH(BTRIM(product_description)) > 0)` | **[Bắt buộc ASM 3/5]** Chuỗi mô tả sản phẩm & yêu cầu của đơn hàng. Đây là đầu vào trực tiếp của bộ `TfidfVectorizer` / `CountVectorizer` và mô hình ML `.pkl`. |
| **4** | **`priority`** | `VARCHAR(20)` | `NOT NULL`, `CHECK (priority IN ('High', 'Medium', 'Low'))` | **[Bắt buộc ASM 4/5]** Mức độ ưu tiên của đơn hàng do mô hình ML `.pkl` phân loại (`High`, `Medium`, `Low`). |
| **5** | **`status`** | `VARCHAR(30)` | `NOT NULL`, `DEFAULT 'Pending'`, `CHECK (status IN ('Pending', 'Confirmed', 'Shipping', 'Completed', 'Cancelled'))` | **[Bắt buộc ASM 5/5]** Trạng thái xử lý đơn hàng. |
| 6 | `user_id` | `INTEGER` | `NULL`, ` REFERENCES users(user_id) ON DELETE SET NULL` | Liên kết tới tài khoản khách hàng đã đăng nhập (nếu đặt qua Storefront). |
| 7 | `customer_email` | `VARCHAR(150)` | `NULL` | Email khách hàng nhận phản hồi tự động. |
| 8 | `customer_phone` | `VARCHAR(20)` | `NULL` | Số điện thoại người nhận giày. |
| 9 | `shipping_address` | `VARCHAR(500)` | `NULL` | Địa chỉ giao hàng. |
| 10 | `total_amount` | `NUMERIC(12,2)` | `NOT NULL`, `DEFAULT 0`, `CHECK (total_amount >= 0)` | Tổng tiền thanh toán của đơn hàng. |
| 11 | `created_at` | `TIMESTAMPTZ` | `NOT NULL`, `DEFAULT NOW()` | Thời điểm tạo đơn hàng. |
| 12 | `updated_at` | `TIMESTAMPTZ` | `NOT NULL`, `DEFAULT NOW()` | Thời điểm cập nhật đơn hàng gần nhất. |

---

### 3.2. Bảng `order_logs` / `OrderLogs` (SQLAlchemy Model: `OrderLog` — `app/models/order_log.py`)
Đề bài `ITA203-Assignment.pdf` (Module 3, trang 3) quy định:
> *"Sử dụng OpenAI API để tự động soạn email cho các đơn hàng có priority là 'High'. Yêu cầu: Sử dụng BackgroundTasks để thực hiện việc soạn email này, lưu kết quả soạn thảo vào bảng OrderLogs."*

| STT | Tên Cột | Kiểu PostgreSQL | Ràng buộc (Constraints) | Vai trò & Quy tắc Nghiệp vụ |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `log_id` | `SERIAL` (`INTEGER`) | `PRIMARY KEY` | Mã định danh bản ghi log. |
| 2 | `order_id` | `INTEGER` | `NOT NULL`, `REFERENCES orders(order_id) ON DELETE CASCADE` | Khóa ngoại trỏ tới đơn hàng có `priority = 'High'`. |
| 3 | `priority_level` | `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'High'`, `CHECK (priority_level IN ('High', 'Medium', 'Low'))` | Mức độ ưu tiên của đơn hàng tại thời điểm soạn email (`High`). |
| 4 | `email_subject` | `VARCHAR(255)` | `NOT NULL`, `CHECK (LENGTH(BTRIM(email_subject)) > 0)` | Tiêu đề email phản hồi do OpenAI API tự động soạn. |
| 5 | `email_content` | `TEXT` | `NOT NULL`, `CHECK (LENGTH(BTRIM(email_content)) > 0)` | Nội dung chi tiết bức thư phản hồi do OpenAI API tự động soạn thảo. |
| 6 | `ai_model_used` | `VARCHAR(50)` | `NOT NULL`, `DEFAULT 'gpt-4o-mini'` | Tên model LLM đã dùng để sinh nội dung. |
| 7 | `log_status` | `VARCHAR(30)` | `NOT NULL`, `DEFAULT 'GENERATED'`, `CHECK (log_status IN ('GENERATED', 'FALLBACK_GENERATED', 'ERROR'))` | Trạng thái thực thi của `BackgroundTasks`. |
| 8 | `created_at` | `TIMESTAMPTZ` | `NOT NULL`, `DEFAULT NOW()` | Thời điểm `BackgroundTasks` lưu kết quả vào DB. |

---

## 4. Đặc tả Chi tiết Các Bảng Nghiệp vụ Thương mại Điện tử SHOEX

### 4.1. Bảng `users` & Bảng `carts` — Quan hệ `1-1` Chặt chẽ (`UNIQUE(user_id)`)
- **Bảng `users` (`app/models/user.py`)**:
  - `user_id` (`SERIAL PRIMARY KEY`), `full_name` (`VARCHAR(150) NOT NULL`), `email` (`VARCHAR(150) NOT NULL UNIQUE`), `password_hash` (`VARCHAR(255) NOT NULL`), `phone` (`VARCHAR(20)`), `default_address` (`VARCHAR(500)`), `role` (`VARCHAR(20) NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'admin'))`), `is_active` (`BOOLEAN NOT NULL DEFAULT TRUE`), `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`).
- **Bảng `carts` (`app/models/cart.py`)**:
  - `cart_id` (`SERIAL PRIMARY KEY`).
  - `user_id` (`INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE`).
  - `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`), `updated_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`).
  - **Khai báo ORM 1-1 chuẩn trong SQLAlchemy**:
    - Trên `User`: `cart = relationship("Cart", back_populates="user", uselist=False, cascade="all, delete-orphan")`
    - Trên `Cart`: `user = relationship("User", back_populates="cart", single_parent=True)`
    - Ràng buộc `UNIQUE (user_id)` ở tầng PostgreSQL kết hợp `uselist=False` ở tầng SQLAlchemy đảm bảo **mỗi người dùng chỉ có duy nhất 1 giỏ hàng (1-1)**.

### 4.2. Bảng `categories` & `products`
- **Bảng `categories` (`app/models/category.py`)**:
  - `category_id` (`SERIAL PK`), `name` (`VARCHAR(100) NOT NULL UNIQUE`), `slug` (`VARCHAR(120) NOT NULL UNIQUE`), `description` (`TEXT`), `is_active` (`BOOLEAN NOT NULL DEFAULT TRUE`), `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`).
- **Bảng `products` (`app/models/product.py`)**:
  - `product_id` (`SERIAL PK`), `category_id` (`INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT`), `sku` (`VARCHAR(50) NOT NULL UNIQUE`), `name` (`VARCHAR(200) NOT NULL`), `brand` (`VARCHAR(100) NOT NULL`), `base_price` (`NUMERIC(12,2) NOT NULL CHECK (base_price > 0)`), `original_price` (`NUMERIC(12,2) NULL CHECK (original_price IS NULL OR original_price >= base_price)`), `sold_count` (`INTEGER NOT NULL DEFAULT 0 CHECK (sold_count >= 0)`), `description` (`TEXT NOT NULL`), `is_active` (`BOOLEAN NOT NULL DEFAULT TRUE`), `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`).
  - Ràng buộc chống trùng sản phẩm: `CONSTRAINT uq_products_brand_name UNIQUE (brand, name)`.

### 4.3. Bảng `product_images` — Hỗ trợ Nhiều Ảnh & Filtered Unique Index cho Ảnh Đại diện Chính
- **Các cột**:
  - `image_id` (`SERIAL PK`), `product_id` (`INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE`), `image_url` (`VARCHAR(500) NOT NULL CHECK (LENGTH(BTRIM(image_url)) > 0)`), `is_primary` (`BOOLEAN NOT NULL DEFAULT FALSE`), `sort_order` (`INTEGER NOT NULL DEFAULT 0 CHECK (sort_order >= 0)`).
  - Ràng buộc chống trùng file ảnh trong cùng 1 sản phẩm: `CONSTRAINT uq_product_images_product_url UNIQUE (product_id, image_url)`.
- **Filtered / Partial Unique Index bảo đảm mỗi sản phẩm có tối đa 1 ảnh đại diện (`is_primary = TRUE`)**:
  - Trong PostgreSQL & SQLAlchemy (`Index(..., unique=True, postgresql_where=...)`), chỉ mục duy nhất có điều kiện được định nghĩa như sau:
    ```sql
    CREATE UNIQUE INDEX ux_product_images_one_primary_per_product
        ON product_images (product_id)
        WHERE is_primary = TRUE;
    ```
  - **Tác dụng**: Một sản phẩm giày có thể có rất nhiều ảnh phụ (`is_primary = FALSE`), nhưng CSDL sẽ chặn tuyệt đối việc tồn tại 2 ảnh cùng có `is_primary = TRUE` cho cùng một `product_id`.

### 4.4. Bảng `product_variants` — Quản lý Tồn kho theo Size và Màu
- **Các cột**:
  - `variant_id` (`SERIAL PK`), `product_id` (`INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE`), `shoe_size` (`VARCHAR(20) NOT NULL CHECK (LENGTH(BTRIM(shoe_size)) > 0)`), `color` (`VARCHAR(50) NOT NULL CHECK (LENGTH(BTRIM(color)) > 0)`), `stock` (`INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)`), `price_override` (`NUMERIC(12,2) NULL CHECK (price_override IS NULL OR price_override > 0)`), `is_active` (`BOOLEAN NOT NULL DEFAULT TRUE`).
- **Ràng buộc chống trùng biến thể**:
  - `CONSTRAINT uq_product_variants_product_size_color UNIQUE (product_id, shoe_size, color)`.

### 4.5. Bảng `cart_items` & Bảng `order_details` (Lưu Giá tại Thời điểm Đặt hàng)
- **Bảng `cart_items` (`app/models/cart.py`)**:
  - `cart_item_id` (`SERIAL PK`), `cart_id` (`INTEGER NOT NULL REFERENCES carts(cart_id) ON DELETE CASCADE`), `variant_id` (`INTEGER NOT NULL REFERENCES product_variants(variant_id) ON DELETE RESTRICT`), `quantity` (`INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0)`), `added_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`).
  - Ràng buộc chống trùng dòng biến thể trong cùng một giỏ: `CONSTRAINT uq_cart_items_cart_variant UNIQUE (cart_id, variant_id)`.
- **Bảng `order_details` (`app/models/order.py`)**:
  - `order_detail_id` (`SERIAL PK`), `order_id` (`INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE`), `variant_id` (`INTEGER NULL REFERENCES product_variants(variant_id) ON DELETE SET NULL`), `product_name_snapshot` (`VARCHAR(200) NOT NULL`), `shoe_size_snapshot` (`VARCHAR(20) NOT NULL`), `color_snapshot` (`VARCHAR(50) NOT NULL`), **`unit_price`** (`NUMERIC(12,2) NOT NULL CHECK (unit_price >= 0)` — **Lưu cứng giá bán tại thời điểm đặt hàng**), `quantity` (`INTEGER NOT NULL CHECK (quantity > 0)`).
  - Ràng buộc: `CONSTRAINT uq_order_details_order_variant UNIQUE (order_id, variant_id)`.

---

## 5. Danh mục Chỉ mục (Database Indexes) Tối ưu Hiệu năng Truy vấn

| Tên Index | Bảng Áp dụng | Cột & Điều kiện | Mục đích Tối ưu |
| :--- | :--- | :--- | :--- |
| `ux_product_images_one_primary_per_product` | `product_images` | `UNIQUE (product_id) WHERE is_primary = TRUE` | **Bảo đảm mỗi sản phẩm giày chỉ có tối đa 1 ảnh đại diện chính.** |
| `ix_products_category_active_price` | `products` | `(category_id, is_active, base_price)` | Tối ưu lọc giày theo danh mục và khoảng giá trên Storefront. |
| `ix_product_variants_product_size_color` | `product_variants` | `(product_id, shoe_size, color)` | Tối ưu kiểm tra tồn kho theo Size và Màu khi khách chọn biến thể. |
| `ix_orders_priority_status_created` | `orders` | `(priority, status, created_at DESC)` | Tối ưu lọc đơn hàng theo mức độ ưu tiên AI (`High`/`Medium`/`Low`) trên trang Admin. |
| `ix_order_logs_order_id_created` | `order_logs` | `(order_id, created_at DESC)` | Tối ưu truy xuất lịch sử email tự động do OpenAI soạn thảo cho từng đơn hàng. |

---

## 6. Cấu hình Kết nối Supabase PostgreSQL qua Supavisor (Cổng `6543`)

1. **Chuỗi kết nối chuẩn trên Vercel & `.env`**:
   ```text
   DATABASE_URL=postgresql+psycopg2://postgres.<project_ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
2. **Xử lý an toàn trong `app/core/database.py`**:
   - Tự động chuyển `postgres://` hoặc `postgresql://` thành `postgresql+psycopg2://`.
   - Khởi tạo SQLAlchemy Engine với `poolclass=NullPool` và `pool_pre_ping=True` để ủy thác toàn bộ việc quản lý connection pooling cho **Supavisor (cổng `6543`)**, đảm bảo tương thích tuyệt đối với môi trường Serverless của Vercel.
