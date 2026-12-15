/* ============================================================================
   SHOEX Migration (SQL Server - SHOEX_DB): Wishlist, mã giảm giá & flash sale
   - Thêm bảng dbo.wishlists, dbo.coupons, dbo.coupon_redemptions.
   - Thêm cột orders.coupon_code, orders.discount_amount.
   - Nạp 3 mã mẫu (SHOEX10, GIAM200K, FLASH25) nếu chưa có.
   - Chạy an toàn nhiều lần (idempotent), không sửa dữ liệu có sẵn.
   ============================================================================ */
USE SHOEX_DB;
GO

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
