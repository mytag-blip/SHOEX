/* ============================================================================
   SHOEX Migration (SQL Server - SHOEX_DB): Bảng đánh giá sản phẩm (product_reviews)
   - Cùng cấu trúc với MIGRATION_2026_12_REVIEWS_COLOR_IMAGES.sql của nhánh
     claude/read-project-file-fafcb1: nếu bảng đã có thì script không làm gì.
   - 1-5 sao, nhận xét <= 250 ký tự, "Có mua lại không?"; mỗi khách 1 đánh giá / sản phẩm.
   - Chạy an toàn nhiều lần (idempotent), không sửa dữ liệu có sẵn.
   ============================================================================ */
USE SHOEX_DB;
GO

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
