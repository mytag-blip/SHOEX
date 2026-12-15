/*
===============================================================================
SHOEX - SQL Server development database
Target: Microsoft SQL Server 2017+ / SSMS 22
ORM: SQLAlchemy 2.0
Purpose: Local development and testing before preparing the PostgreSQL
         deployment schema for the ASM Supabase requirement.

IMPORTANT:
- Run this script in SSMS.
- It creates a NEW database named SHOEX_DB if it does not already exist.
- It does not drop or overwrite an existing database.
- If SHOEX_DB already exists, this script creates missing tables/indexes,
  but it does not migrate or alter existing table definitions.
===============================================================================
*/

USE master;
GO

IF DB_ID(N'SHOEX_DB') IS NULL
BEGIN
    CREATE DATABASE SHOEX_DB;
END;
GO

USE SHOEX_DB;
GO

/* 1. USERS */
IF OBJECT_ID(N'dbo.users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.users (
        user_id INT IDENTITY(1,1) NOT NULL,
        full_name NVARCHAR(150) NOT NULL,
        email NVARCHAR(150) NOT NULL,
        password_hash NVARCHAR(255) NOT NULL,
        phone NVARCHAR(20) NULL,
        default_address NVARCHAR(500) NULL,
        role NVARCHAR(20) NOT NULL CONSTRAINT df_users_role DEFAULT N'customer',
        is_active BIT NOT NULL CONSTRAINT df_users_is_active DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_users_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_users_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_users PRIMARY KEY (user_id),
        CONSTRAINT uq_users_email UNIQUE (email),
        CONSTRAINT ck_users_full_name_not_blank CHECK (LEN(LTRIM(RTRIM(full_name))) > 0),
        CONSTRAINT ck_users_email_not_blank CHECK (LEN(LTRIM(RTRIM(email))) > 3),
        CONSTRAINT ck_users_password_hash_not_blank CHECK (LEN(LTRIM(RTRIM(password_hash))) > 0),
        CONSTRAINT ck_users_role CHECK (role IN (N'customer', N'admin'))
    );
END;
GO

/* 2. CATEGORIES */
IF OBJECT_ID(N'dbo.categories', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.categories (
        category_id INT IDENTITY(1,1) NOT NULL,
        name NVARCHAR(100) NOT NULL,
        slug NVARCHAR(120) NOT NULL,
        description NVARCHAR(MAX) NULL,
        is_active BIT NOT NULL CONSTRAINT df_categories_is_active DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_categories_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_categories_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_categories PRIMARY KEY (category_id),
        CONSTRAINT uq_categories_name UNIQUE (name),
        CONSTRAINT uq_categories_slug UNIQUE (slug),
        CONSTRAINT ck_categories_name_not_blank CHECK (LEN(LTRIM(RTRIM(name))) > 0),
        CONSTRAINT ck_categories_slug_not_blank CHECK (LEN(LTRIM(RTRIM(slug))) > 0)
    );
END;
GO

/* 3. PRODUCTS */
IF OBJECT_ID(N'dbo.products', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.products (
        product_id INT IDENTITY(1,1) NOT NULL,
        category_id INT NOT NULL,
        sku NVARCHAR(50) NOT NULL,
        name NVARCHAR(200) NOT NULL,
        brand NVARCHAR(100) NOT NULL,
        base_price DECIMAL(12,2) NOT NULL,
        original_price DECIMAL(12,2) NULL,
        sold_count INT NOT NULL CONSTRAINT df_products_sold_count DEFAULT 0,
        description NVARCHAR(MAX) NOT NULL,
        is_active BIT NOT NULL CONSTRAINT df_products_is_active DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_products_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_products_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_products PRIMARY KEY (product_id),
        CONSTRAINT fk_products_category_id FOREIGN KEY (category_id)
            REFERENCES dbo.categories(category_id) ON DELETE NO ACTION,
        CONSTRAINT uq_products_sku UNIQUE (sku),
        CONSTRAINT uq_products_brand_name UNIQUE (brand, name),
        CONSTRAINT ck_products_sku_not_blank CHECK (LEN(LTRIM(RTRIM(sku))) > 0),
        CONSTRAINT ck_products_name_not_blank CHECK (LEN(LTRIM(RTRIM(name))) > 0),
        CONSTRAINT ck_products_brand_not_blank CHECK (LEN(LTRIM(RTRIM(brand))) > 0),
        CONSTRAINT ck_products_description_not_blank CHECK (LEN(LTRIM(RTRIM(description))) > 0),
        CONSTRAINT ck_products_base_price_positive CHECK (base_price > 0),
        CONSTRAINT ck_products_original_price_valid CHECK (original_price IS NULL OR original_price >= base_price),
        CONSTRAINT ck_products_sold_count_non_negative CHECK (sold_count >= 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_products_category_active_price' AND object_id = OBJECT_ID(N'dbo.products'))
    CREATE INDEX ix_products_category_active_price ON dbo.products(category_id, is_active, base_price);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_products_brand_active' AND object_id = OBJECT_ID(N'dbo.products'))
    CREATE INDEX ix_products_brand_active ON dbo.products(brand, is_active);
GO

/* 4. PRODUCT IMAGES */
IF OBJECT_ID(N'dbo.product_images', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.product_images (
        image_id INT IDENTITY(1,1) NOT NULL,
        product_id INT NOT NULL,
        image_url NVARCHAR(500) NOT NULL,
        storage_path NVARCHAR(255) NULL,
        mime_type NVARCHAR(50) NULL,
        file_size_bytes INT NULL,
        is_primary BIT NOT NULL CONSTRAINT df_product_images_is_primary DEFAULT 0,
        sort_order INT NOT NULL CONSTRAINT df_product_images_sort_order DEFAULT 0,
        color NVARCHAR(50) NULL, -- Phối màu ảnh minh họa (khớp product_variants.color); NULL = ảnh chung
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_product_images_created_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_product_images PRIMARY KEY (image_id),
        CONSTRAINT fk_product_images_product_id FOREIGN KEY (product_id)
            REFERENCES dbo.products(product_id) ON DELETE CASCADE,
        CONSTRAINT uq_product_images_product_url UNIQUE (product_id, image_url),
        CONSTRAINT ck_product_images_url_not_blank CHECK (LEN(LTRIM(RTRIM(image_url))) > 0),
        CONSTRAINT ck_product_images_mime_type CHECK (
            mime_type IS NULL OR mime_type IN (N'image/jpeg', N'image/png', N'image/webp')
        ),
        CONSTRAINT ck_product_images_file_size CHECK (
            file_size_bytes IS NULL OR (file_size_bytes > 0 AND file_size_bytes <= 5242880)
        ),
        CONSTRAINT ck_product_images_sort_order_non_negative CHECK (sort_order >= 0)
    );
END;
GO

/* Nâng cấp CSDL đã tạo trước đó: bổ sung cột color (ảnh theo phối màu) nếu chưa có */
IF COL_LENGTH(N'dbo.product_images', N'color') IS NULL
    ALTER TABLE dbo.product_images ADD color NVARCHAR(50) NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_images_product_color' AND object_id = OBJECT_ID(N'dbo.product_images'))
    CREATE INDEX ix_product_images_product_color ON dbo.product_images(product_id, color);

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ux_product_images_one_primary_per_product' AND object_id = OBJECT_ID(N'dbo.product_images'))
    CREATE UNIQUE INDEX ux_product_images_one_primary_per_product
        ON dbo.product_images(product_id) WHERE is_primary = 1;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_images_product_sort' AND object_id = OBJECT_ID(N'dbo.product_images'))
    CREATE INDEX ix_product_images_product_sort
        ON dbo.product_images(product_id, is_primary DESC, sort_order ASC);
GO

/* 5. PRODUCT VARIANTS */
IF OBJECT_ID(N'dbo.product_variants', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.product_variants (
        variant_id INT IDENTITY(1,1) NOT NULL,
        product_id INT NOT NULL,
        variant_sku NVARCHAR(60) NULL,
        shoe_size NVARCHAR(20) NOT NULL,
        color NVARCHAR(50) NOT NULL,
        stock INT NOT NULL CONSTRAINT df_product_variants_stock DEFAULT 0,
        price_override DECIMAL(12,2) NULL,
        is_active BIT NOT NULL CONSTRAINT df_product_variants_is_active DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_product_variants_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_product_variants_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_product_variants PRIMARY KEY (variant_id),
        CONSTRAINT fk_product_variants_product_id FOREIGN KEY (product_id)
            REFERENCES dbo.products(product_id) ON DELETE CASCADE,
        CONSTRAINT uq_product_variants_product_size_color UNIQUE (product_id, shoe_size, color),
        CONSTRAINT ck_product_variants_size_not_blank CHECK (LEN(LTRIM(RTRIM(shoe_size))) > 0),
        CONSTRAINT ck_product_variants_color_not_blank CHECK (LEN(LTRIM(RTRIM(color))) > 0),
        CONSTRAINT ck_product_variants_stock_non_negative CHECK (stock >= 0),
        CONSTRAINT ck_product_variants_price_override_positive CHECK (price_override IS NULL OR price_override > 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ux_product_variants_variant_sku' AND object_id = OBJECT_ID(N'dbo.product_variants'))
    CREATE UNIQUE INDEX ux_product_variants_variant_sku
        ON dbo.product_variants(variant_sku) WHERE variant_sku IS NOT NULL;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_variants_product_active' AND object_id = OBJECT_ID(N'dbo.product_variants'))
    CREATE INDEX ix_product_variants_product_active
        ON dbo.product_variants(product_id, is_active, shoe_size, color);
GO

/* 6. CARTS */
IF OBJECT_ID(N'dbo.carts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.carts (
        cart_id INT IDENTITY(1,1) NOT NULL,
        user_id INT NOT NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_carts_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_carts_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_carts PRIMARY KEY (cart_id),
        CONSTRAINT fk_carts_user_id FOREIGN KEY (user_id)
            REFERENCES dbo.users(user_id) ON DELETE CASCADE,
        CONSTRAINT uq_carts_user_id UNIQUE (user_id)
    );
END;
GO

/* 7. CART ITEMS */
IF OBJECT_ID(N'dbo.cart_items', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.cart_items (
        cart_item_id INT IDENTITY(1,1) NOT NULL,
        cart_id INT NOT NULL,
        variant_id INT NOT NULL,
        quantity INT NOT NULL CONSTRAINT df_cart_items_quantity DEFAULT 1,
        added_at DATETIME2(3) NOT NULL CONSTRAINT df_cart_items_added_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_cart_items_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_cart_items PRIMARY KEY (cart_item_id),
        CONSTRAINT fk_cart_items_cart_id FOREIGN KEY (cart_id)
            REFERENCES dbo.carts(cart_id) ON DELETE CASCADE,
        CONSTRAINT fk_cart_items_variant_id FOREIGN KEY (variant_id)
            REFERENCES dbo.product_variants(variant_id) ON DELETE NO ACTION,
        CONSTRAINT uq_cart_items_cart_variant UNIQUE (cart_id, variant_id),
        CONSTRAINT ck_cart_items_quantity_positive CHECK (quantity > 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_cart_items_cart_id' AND object_id = OBJECT_ID(N'dbo.cart_items'))
    CREATE INDEX ix_cart_items_cart_id ON dbo.cart_items(cart_id);
GO

/* 8. ORDERS - keep all five required ASM fields unchanged */
IF OBJECT_ID(N'dbo.orders', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.orders (
        order_id INT IDENTITY(1,1) NOT NULL,
        customer_name NVARCHAR(150) NOT NULL,
        product_description NVARCHAR(MAX) NOT NULL,
        priority NVARCHAR(20) NOT NULL CONSTRAINT df_orders_priority DEFAULT N'Low',
        status NVARCHAR(30) NOT NULL CONSTRAINT df_orders_status DEFAULT N'Pending',
        user_id INT NULL,
        customer_email NVARCHAR(150) NULL,
        customer_phone NVARCHAR(20) NULL,
        shipping_address NVARCHAR(500) NULL,
        payment_method NVARCHAR(30) NOT NULL CONSTRAINT df_orders_payment_method DEFAULT N'COD',
        total_amount DECIMAL(12,2) NOT NULL CONSTRAINT df_orders_total_amount DEFAULT 0.00,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_orders_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_orders_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_orders PRIMARY KEY (order_id),
        CONSTRAINT fk_orders_user_id FOREIGN KEY (user_id)
            REFERENCES dbo.users(user_id) ON DELETE SET NULL,
        CONSTRAINT ck_orders_customer_name_not_blank CHECK (LEN(LTRIM(RTRIM(customer_name))) > 0),
        CONSTRAINT ck_orders_product_description_not_blank CHECK (LEN(LTRIM(RTRIM(product_description))) > 0),
        CONSTRAINT ck_orders_priority CHECK (priority IN (N'High', N'Medium', N'Low')),
        CONSTRAINT ck_orders_status CHECK (status IN (N'Pending', N'Confirmed', N'Shipping', N'Completed', N'Cancelled')),
        CONSTRAINT ck_orders_payment_method CHECK (payment_method IN (N'COD', N'BANK_TRANSFER', N'VNPAY')),
        CONSTRAINT ck_orders_total_amount_non_negative CHECK (total_amount >= 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_orders_priority_status_created' AND object_id = OBJECT_ID(N'dbo.orders'))
    CREATE INDEX ix_orders_priority_status_created ON dbo.orders(priority, status, created_at DESC);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_orders_user_id_created' AND object_id = OBJECT_ID(N'dbo.orders'))
    CREATE INDEX ix_orders_user_id_created ON dbo.orders(user_id, created_at DESC);
GO

/* 9. ORDER DETAILS - snapshot data and computed line total */
IF OBJECT_ID(N'dbo.order_details', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.order_details (
        order_detail_id INT IDENTITY(1,1) NOT NULL,
        order_id INT NOT NULL,
        variant_id INT NULL,
        product_name_snapshot NVARCHAR(200) NOT NULL,
        shoe_size_snapshot NVARCHAR(20) NOT NULL,
        color_snapshot NVARCHAR(50) NOT NULL,
        unit_price DECIMAL(12,2) NOT NULL,
        quantity INT NOT NULL,
        line_total AS CONVERT(DECIMAL(12,2), ROUND(unit_price * quantity, 2)) PERSISTED,
        CONSTRAINT pk_order_details PRIMARY KEY (order_detail_id),
        CONSTRAINT fk_order_details_order_id FOREIGN KEY (order_id)
            REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT fk_order_details_variant_id FOREIGN KEY (variant_id)
            REFERENCES dbo.product_variants(variant_id) ON DELETE SET NULL,
        CONSTRAINT ck_order_details_product_name_not_blank CHECK (LEN(LTRIM(RTRIM(product_name_snapshot))) > 0),
        CONSTRAINT ck_order_details_shoe_size_not_blank CHECK (LEN(LTRIM(RTRIM(shoe_size_snapshot))) > 0),
        CONSTRAINT ck_order_details_color_not_blank CHECK (LEN(LTRIM(RTRIM(color_snapshot))) > 0),
        CONSTRAINT ck_order_details_unit_price_non_negative CHECK (unit_price >= 0),
        CONSTRAINT ck_order_details_quantity_positive CHECK (quantity > 0)
    );
END;
GO

/* SQL Server filtered unique index: uniqueness only for non-NULL variants */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ux_order_details_order_variant_not_null' AND object_id = OBJECT_ID(N'dbo.order_details'))
    CREATE UNIQUE INDEX ux_order_details_order_variant_not_null
        ON dbo.order_details(order_id, variant_id) WHERE variant_id IS NOT NULL;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_order_details_order_id' AND object_id = OBJECT_ID(N'dbo.order_details'))
    CREATE INDEX ix_order_details_order_id ON dbo.order_details(order_id);
GO

/* 10. ORDER LOGS - ASM Module 3 */
IF OBJECT_ID(N'dbo.order_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.order_logs (
        log_id INT IDENTITY(1,1) NOT NULL,
        order_id INT NOT NULL,
        priority_level NVARCHAR(20) NOT NULL CONSTRAINT df_order_logs_priority_level DEFAULT N'High',
        log_status NVARCHAR(20) NOT NULL CONSTRAINT df_order_logs_log_status DEFAULT N'PENDING',
        attempt_count INT NOT NULL CONSTRAINT df_order_logs_attempt_count DEFAULT 0,
        email_source NVARCHAR(30) NULL,
        ai_model_used NVARCHAR(50) NULL,
        email_subject NVARCHAR(255) NULL,
        email_content NVARCHAR(MAX) NULL,
        error_message NVARCHAR(MAX) NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_order_logs_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_order_logs_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_order_logs PRIMARY KEY (log_id),
        CONSTRAINT fk_order_logs_order_id FOREIGN KEY (order_id)
            REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT ck_order_logs_priority_level CHECK (priority_level IN (N'High', N'Medium', N'Low')),
        CONSTRAINT ck_order_logs_status CHECK (log_status IN (N'PENDING', N'PROCESSING', N'COMPLETED', N'FAILED')),
        CONSTRAINT ck_order_logs_attempt_count_non_negative CHECK (attempt_count >= 0),
        CONSTRAINT ck_order_logs_email_source CHECK (email_source IS NULL OR email_source IN (N'OPENAI', N'FALLBACK')),
        CONSTRAINT ck_order_logs_completed_payload CHECK (
            log_status <> N'COMPLETED'
            OR (
                email_subject IS NOT NULL AND LEN(LTRIM(RTRIM(email_subject))) > 0
                AND email_content IS NOT NULL AND LEN(LTRIM(RTRIM(email_content))) > 0
                AND email_source IS NOT NULL
            )
        )
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_order_logs_order_id_created' AND object_id = OBJECT_ID(N'dbo.order_logs'))
    CREATE INDEX ix_order_logs_order_id_created ON dbo.order_logs(order_id, created_at DESC);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_order_logs_status_created' AND object_id = OBJECT_ID(N'dbo.order_logs'))
    CREATE INDEX ix_order_logs_status_created ON dbo.order_logs(log_status, created_at ASC);
GO

/* 11. PRODUCT REVIEWS - Đánh giá sản phẩm sau khi đơn hàng hoàn thành */
IF OBJECT_ID(N'dbo.product_reviews', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.product_reviews (
        review_id INT IDENTITY(1,1) NOT NULL,
        product_id INT NOT NULL,
        user_id INT NOT NULL,
        order_id INT NULL,
        rating SMALLINT NOT NULL,
        comment NVARCHAR(250) NOT NULL,
        would_buy_again BIT NOT NULL CONSTRAINT df_product_reviews_would_buy_again DEFAULT 1,
        image_url NVARCHAR(500) NULL,
        storage_path NVARCHAR(255) NULL,
        mime_type NVARCHAR(50) NULL,
        file_size_bytes INT NULL,
        is_visible BIT NOT NULL CONSTRAINT df_product_reviews_is_visible DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_product_reviews_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_product_reviews_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_product_reviews PRIMARY KEY (review_id),
        CONSTRAINT fk_product_reviews_product_id FOREIGN KEY (product_id)
            REFERENCES dbo.products(product_id) ON DELETE CASCADE,
        CONSTRAINT fk_product_reviews_user_id FOREIGN KEY (user_id)
            REFERENCES dbo.users(user_id) ON DELETE CASCADE,
        CONSTRAINT uq_product_reviews_product_user UNIQUE (product_id, user_id),
        CONSTRAINT ck_product_reviews_rating CHECK (rating BETWEEN 1 AND 5),
        CONSTRAINT ck_product_reviews_comment_length CHECK (
            LEN(LTRIM(RTRIM(comment))) > 0 AND LEN(comment) <= 250
        ),
        CONSTRAINT ck_product_reviews_mime_type CHECK (
            mime_type IS NULL OR mime_type IN (N'image/jpeg', N'image/png', N'image/webp')
        ),
        CONSTRAINT ck_product_reviews_file_size CHECK (
            file_size_bytes IS NULL OR (file_size_bytes > 0 AND file_size_bytes <= 5242880)
        )
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_reviews_product_visible' AND object_id = OBJECT_ID(N'dbo.product_reviews'))
    CREATE INDEX ix_product_reviews_product_visible
        ON dbo.product_reviews(product_id, is_visible, created_at DESC);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_reviews_user_id' AND object_id = OBJECT_ID(N'dbo.product_reviews'))
    CREATE INDEX ix_product_reviews_user_id ON dbo.product_reviews(user_id);
GO

CREATE OR ALTER TRIGGER dbo.trg_product_reviews_updated_at
ON dbo.product_reviews
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE r SET updated_at = SYSUTCDATETIME()
    FROM dbo.product_reviews r INNER JOIN inserted i ON i.review_id = r.review_id;
END;
GO

/* 12. PAYMENT TRANSACTIONS - Thanh toán online VNPay (mỗi lần thanh toán là 1 dòng) */
IF OBJECT_ID(N'dbo.payment_transactions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.payment_transactions (
        txn_id INT IDENTITY(1,1) NOT NULL,
        order_id INT NOT NULL,
        provider NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_provider DEFAULT N'VNPAY',
        mode NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_mode DEFAULT N'demo',
        txn_ref NVARCHAR(50) NOT NULL,
        amount DECIMAL(12,2) NOT NULL,
        status NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_status DEFAULT N'PENDING',
        bank_code NVARCHAR(30) NULL,
        response_code NVARCHAR(10) NULL,
        provider_txn_no NVARCHAR(50) NULL,
        paid_at DATETIME2(3) NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_payment_transactions PRIMARY KEY (txn_id),
        CONSTRAINT fk_payment_transactions_order_id FOREIGN KEY (order_id)
            REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT uq_payment_transactions_txn_ref UNIQUE (txn_ref),
        CONSTRAINT ck_payment_transactions_status CHECK (status IN (N'PENDING', N'PAID', N'FAILED', N'CANCELLED')),
        CONSTRAINT ck_payment_transactions_mode CHECK (mode IN (N'sandbox', N'demo')),
        CONSTRAINT ck_payment_transactions_amount_positive CHECK (amount > 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_payment_transactions_order_id' AND object_id = OBJECT_ID(N'dbo.payment_transactions'))
    CREATE INDEX ix_payment_transactions_order_id ON dbo.payment_transactions(order_id, txn_id DESC);
GO

/* Cho phép phương thức thanh toán online VNPAY (thay ràng buộc cũ COD / BANK_TRANSFER) */
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method'
           AND parent_object_id = OBJECT_ID(N'dbo.orders')
           AND definition NOT LIKE N'%VNPAY%')
    ALTER TABLE dbo.orders DROP CONSTRAINT ck_orders_payment_method;
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method' AND parent_object_id = OBJECT_ID(N'dbo.orders'))
    ALTER TABLE dbo.orders ADD CONSTRAINT ck_orders_payment_method
        CHECK (payment_method IN (N'COD', N'BANK_TRANSFER', N'VNPAY'));
GO

/* Updated-at triggers: SQL Server triggers must handle multi-row UPDATEs */
CREATE OR ALTER TRIGGER dbo.trg_users_updated_at
ON dbo.users
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE u SET updated_at = SYSUTCDATETIME()
    FROM dbo.users u INNER JOIN inserted i ON i.user_id = u.user_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_categories_updated_at
ON dbo.categories
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE c SET updated_at = SYSUTCDATETIME()
    FROM dbo.categories c INNER JOIN inserted i ON i.category_id = c.category_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_products_updated_at
ON dbo.products
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE p SET updated_at = SYSUTCDATETIME()
    FROM dbo.products p INNER JOIN inserted i ON i.product_id = p.product_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_product_variants_updated_at
ON dbo.product_variants
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE v SET updated_at = SYSUTCDATETIME()
    FROM dbo.product_variants v INNER JOIN inserted i ON i.variant_id = v.variant_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_carts_updated_at
ON dbo.carts
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE c SET updated_at = SYSUTCDATETIME()
    FROM dbo.carts c INNER JOIN inserted i ON i.cart_id = c.cart_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_cart_items_updated_at
ON dbo.cart_items
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE ci SET updated_at = SYSUTCDATETIME()
    FROM dbo.cart_items ci INNER JOIN inserted i ON i.cart_item_id = ci.cart_item_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_orders_updated_at
ON dbo.orders
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE o SET updated_at = SYSUTCDATETIME()
    FROM dbo.orders o INNER JOIN inserted i ON i.order_id = o.order_id;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_order_logs_updated_at
ON dbo.order_logs
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF TRIGGER_NESTLEVEL() > 1 RETURN;
    UPDATE ol SET updated_at = SYSUTCDATETIME()
    FROM dbo.order_logs ol INNER JOIN inserted i ON i.log_id = ol.log_id;
END;
GO

/* ---- Thanh toán online VNPay (giống database/migrations/2026_12_add_vnpay_payments_sqlserver.sql) ---- */
IF OBJECT_ID(N'dbo.payment_transactions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.payment_transactions (
        txn_id INT IDENTITY(1,1) NOT NULL,
        order_id INT NOT NULL,
        provider NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_provider DEFAULT N'VNPAY',
        mode NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_mode DEFAULT N'demo',
        txn_ref NVARCHAR(50) NOT NULL,
        amount DECIMAL(12,2) NOT NULL,
        status NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_status DEFAULT N'PENDING',
        bank_code NVARCHAR(30) NULL,
        response_code NVARCHAR(10) NULL,
        provider_txn_no NVARCHAR(50) NULL,
        paid_at DATETIME2(3) NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_payment_transactions PRIMARY KEY (txn_id),
        CONSTRAINT fk_payment_transactions_order_id FOREIGN KEY (order_id)
            REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT uq_payment_transactions_txn_ref UNIQUE (txn_ref),
        CONSTRAINT ck_payment_transactions_status CHECK (status IN (N'PENDING', N'PAID', N'FAILED', N'CANCELLED')),
        CONSTRAINT ck_payment_transactions_mode CHECK (mode IN (N'sandbox', N'demo')),
        CONSTRAINT ck_payment_transactions_amount_positive CHECK (amount > 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_payment_transactions_order_id' AND object_id = OBJECT_ID(N'dbo.payment_transactions'))
    CREATE INDEX ix_payment_transactions_order_id ON dbo.payment_transactions(order_id, txn_id DESC);
GO

/* Cho phép phương thức thanh toán online VNPAY (thay ràng buộc cũ COD / BANK_TRANSFER) */
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method'
           AND parent_object_id = OBJECT_ID(N'dbo.orders')
           AND definition NOT LIKE N'%VNPAY%')
    ALTER TABLE dbo.orders DROP CONSTRAINT ck_orders_payment_method;
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method' AND parent_object_id = OBJECT_ID(N'dbo.orders'))
    ALTER TABLE dbo.orders ADD CONSTRAINT ck_orders_payment_method
        CHECK (payment_method IN (N'COD', N'BANK_TRANSFER', N'VNPAY'));
GO

/* ---- Wishlist, mã giảm giá & flash sale (giống database/migrations/2026_12_add_promotions_sqlserver.sql) ---- */
IF COL_LENGTH(N'dbo.orders', N'coupon_code') IS NULL
    ALTER TABLE dbo.orders ADD coupon_code NVARCHAR(30) NULL;
IF COL_LENGTH(N'dbo.orders', N'discount_amount') IS NULL
    ALTER TABLE dbo.orders ADD discount_amount DECIMAL(12,2) NOT NULL
        CONSTRAINT df_orders_discount_amount DEFAULT 0
        CONSTRAINT ck_orders_discount_amount_non_negative CHECK (discount_amount >= 0);
GO

IF OBJECT_ID(N'dbo.wishlists', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.wishlists (
        wishlist_id INT IDENTITY(1,1) NOT NULL,
        user_id INT NOT NULL,
        product_id INT NOT NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_wishlists_created_at DEFAULT SYSDATETIME(),
        CONSTRAINT pk_wishlists PRIMARY KEY (wishlist_id),
        CONSTRAINT fk_wishlists_user_id FOREIGN KEY (user_id) REFERENCES dbo.users(user_id) ON DELETE CASCADE,
        CONSTRAINT fk_wishlists_product_id FOREIGN KEY (product_id) REFERENCES dbo.products(product_id) ON DELETE CASCADE,
        CONSTRAINT uq_wishlists_user_product UNIQUE (user_id, product_id)
    );
END;
GO

IF OBJECT_ID(N'dbo.coupons', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.coupons (
        coupon_id INT IDENTITY(1,1) NOT NULL,
        code NVARCHAR(30) NOT NULL,
        description NVARCHAR(200) NOT NULL CONSTRAINT df_coupons_description DEFAULT N'',
        discount_type NVARCHAR(10) NOT NULL CONSTRAINT df_coupons_discount_type DEFAULT N'percent',
        discount_value DECIMAL(12,2) NOT NULL,
        max_discount DECIMAL(12,2) NULL,
        min_order_amount DECIMAL(12,2) NOT NULL CONSTRAINT df_coupons_min_order DEFAULT 0,
        starts_at DATETIME2(0) NULL,
        ends_at DATETIME2(0) NULL,
        usage_limit INT NULL,
        used_count INT NOT NULL CONSTRAINT df_coupons_used_count DEFAULT 0,
        per_user_limit INT NOT NULL CONSTRAINT df_coupons_per_user DEFAULT 1,
        is_flash_sale BIT NOT NULL CONSTRAINT df_coupons_is_flash_sale DEFAULT 0,
        is_active BIT NOT NULL CONSTRAINT df_coupons_is_active DEFAULT 1,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_coupons_created_at DEFAULT SYSDATETIME(),
        CONSTRAINT pk_coupons PRIMARY KEY (coupon_id),
        CONSTRAINT uq_coupons_code UNIQUE (code),
        CONSTRAINT ck_coupons_discount_type CHECK (discount_type IN (N'percent', N'fixed')),
        CONSTRAINT ck_coupons_discount_value CHECK (discount_value > 0),
        CONSTRAINT ck_coupons_used_count CHECK (used_count >= 0),
        CONSTRAINT ck_coupons_window CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at)
    );
END;
GO

IF OBJECT_ID(N'dbo.coupon_redemptions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.coupon_redemptions (
        redemption_id INT IDENTITY(1,1) NOT NULL,
        coupon_id INT NOT NULL,
        user_id INT NOT NULL,
        order_id INT NOT NULL,
        discount_amount DECIMAL(12,2) NOT NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_coupon_redemptions_created_at DEFAULT SYSDATETIME(),
        CONSTRAINT pk_coupon_redemptions PRIMARY KEY (redemption_id),
        CONSTRAINT fk_coupon_redemptions_coupon_id FOREIGN KEY (coupon_id) REFERENCES dbo.coupons(coupon_id) ON DELETE CASCADE,
        CONSTRAINT fk_coupon_redemptions_user_id FOREIGN KEY (user_id) REFERENCES dbo.users(user_id),
        CONSTRAINT fk_coupon_redemptions_order_id FOREIGN KEY (order_id) REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT uq_coupon_redemptions_order UNIQUE (order_id)
    );
    CREATE INDEX ix_coupon_redemptions_coupon_user ON dbo.coupon_redemptions(coupon_id, user_id);
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.coupons WHERE code = N'SHOEX10')
    INSERT INTO dbo.coupons (code, description, discount_type, discount_value, max_discount, min_order_amount, usage_limit, per_user_limit)
    VALUES (N'SHOEX10', N'Giảm 10% cho đơn từ 1 triệu, tối đa 300.000₫', N'percent', 10, 300000, 1000000, 500, 1);
IF NOT EXISTS (SELECT 1 FROM dbo.coupons WHERE code = N'GIAM200K')
    INSERT INTO dbo.coupons (code, description, discount_type, discount_value, min_order_amount, usage_limit, per_user_limit)
    VALUES (N'GIAM200K', N'Giảm thẳng 200.000₫ cho đơn từ 3 triệu', N'fixed', 200000, 3000000, 200, 1);
IF NOT EXISTS (SELECT 1 FROM dbo.coupons WHERE code = N'FLASH25')
    INSERT INTO dbo.coupons (code, description, discount_type, discount_value, max_discount, min_order_amount, starts_at, ends_at, usage_limit, per_user_limit, is_flash_sale)
    VALUES (N'FLASH25', N'Flash sale: giảm 25%, tối đa 500.000₫, số lượng có hạn', N'percent', 25, 500000, 0,
            DATEADD(HOUR, -1, SYSDATETIME()), DATEADD(DAY, 3, SYSDATETIME()), 50, 1, 1);
GO

/* ---- Phân quyền nhân viên & nhật ký thao tác (giống database/migrations/2026_12_add_staff_roles_audit_sqlserver.sql) ---- */
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_users_role'
           AND parent_object_id = OBJECT_ID(N'dbo.users')
           AND definition NOT LIKE N'%staff_support%')
    ALTER TABLE dbo.users DROP CONSTRAINT ck_users_role;
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_users_role' AND parent_object_id = OBJECT_ID(N'dbo.users'))
    ALTER TABLE dbo.users ADD CONSTRAINT ck_users_role
        CHECK (role IN (N'customer', N'admin', N'staff_warehouse', N'staff_support'));
GO

IF OBJECT_ID(N'dbo.admin_audit_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.admin_audit_logs (
        audit_id INT IDENTITY(1,1) NOT NULL,
        user_id INT NULL,
        user_email NVARCHAR(150) NOT NULL CONSTRAINT df_admin_audit_logs_user_email DEFAULT N'',
        role NVARCHAR(20) NOT NULL CONSTRAINT df_admin_audit_logs_role DEFAULT N'',
        method NVARCHAR(10) NOT NULL,
        path NVARCHAR(300) NOT NULL,
        entity NVARCHAR(40) NULL,
        entity_id NVARCHAR(40) NULL,
        action NVARCHAR(40) NULL,
        outcome NVARCHAR(20) NOT NULL,
        status_code INT NOT NULL,
        detail NVARCHAR(500) NULL,
        ip_address NVARCHAR(45) NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_admin_audit_logs_created_at DEFAULT SYSDATETIME(),
        CONSTRAINT pk_admin_audit_logs PRIMARY KEY (audit_id),
        CONSTRAINT fk_admin_audit_logs_user_id FOREIGN KEY (user_id) REFERENCES dbo.users(user_id) ON DELETE SET NULL,
        CONSTRAINT ck_admin_audit_logs_outcome CHECK (outcome IN (N'success', N'error', N'denied'))
    );
    CREATE INDEX ix_admin_audit_logs_created ON dbo.admin_audit_logs(audit_id DESC);
    CREATE INDEX ix_admin_audit_logs_user_email ON dbo.admin_audit_logs(user_email);
END;
GO

/* Quick verification: should return exactly 10 user tables */
SELECT
    s.name AS schema_name,
    t.name AS table_name
FROM sys.tables t
INNER JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE s.name = N'dbo'
  AND t.name IN (
      N'users', N'categories', N'products', N'product_images',
      N'product_variants', N'carts', N'cart_items', N'orders',
      N'order_details', N'order_logs'
  )
ORDER BY t.name;
GO

/*
Business logic implemented in FastAPI service layer:
1. Insert orders and order_details in one SQLAlchemy transaction.
2. Calculate orders.total_amount from SUM(order_details.line_total).
3. Prevent overselling with one conditional stock UPDATE:
   UPDATE dbo.product_variants
   SET stock = stock - @quantity
   WHERE variant_id = @variant_id
     AND is_active = 1
     AND stock >= @quantity;
   Check affected rows = 1; otherwise rollback the whole transaction.
4. Use product and variant data to create immutable order snapshots.
5. Only create OrderLog for High priority orders; process PENDING ->
   PROCESSING -> COMPLETED or FAILED. COMPLETED requires email payload and
   email_source OPENAI or FALLBACK.
6. This SQL Server script is for local development. The ASM deployment
   target still requires a separate PostgreSQL/Supabase schema and testing.
*/
