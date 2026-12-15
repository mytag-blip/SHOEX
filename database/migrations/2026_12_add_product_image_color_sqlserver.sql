/* ============================================================================
   SHOEX Migration (SQL Server - SHOEX_DB): Ảnh sản phẩm theo phối màu
   - Thêm cột product_images.color (NULL = ảnh chung của sản phẩm).
   - Chạy an toàn nhiều lần (idempotent), không xóa / sửa dữ liệu có sẵn.
   - BẮT BUỘC chạy trước khi triển khai phiên bản code có bộ chọn Size / Màu riêng.
   ============================================================================ */
USE SHOEX_DB;
GO

IF COL_LENGTH(N'dbo.product_images', N'color') IS NULL
    ALTER TABLE dbo.product_images ADD color NVARCHAR(50) NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_product_images_product_color' AND object_id = OBJECT_ID(N'dbo.product_images'))
    CREATE INDEX ix_product_images_product_color ON dbo.product_images(product_id, color);
GO
