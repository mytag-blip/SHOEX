/* ============================================================================
   SHOEX - SQL Server Sample Data Script (Idempotent & Non-Destructive)
   Target Database : SHOEX_DB (Microsoft SQL Server 2017+ / SSMS 22)
   Purpose         : Seed realistic shoe e-commerce & AI order priority data
   Safety Rules    :
     - No DROP DATABASE, no DROP TABLE, no DELETE/TRUNCATE of existing records.
     - No schema/table/column/trigger/constraint modifications.
     - Wrapped in a single TRANSACTION with TRY...CATCH and XACT_STATE() check.
     - Checks IF NOT EXISTS before every INSERT and resolves Foreign Keys
       dynamically by natural keys (email, slug, sku, variant_sku, etc.) so
       re-running the script produces 0 duplicate rows and 0 errors.
   Expected Row Counts:
     1. dbo.categories       :  5 rows
     2. dbo.users            :  6 rows (1 admin, 5 customers)
     3. dbo.products         : 10 rows
     4. dbo.product_images   : 10 rows (1 primary image per product)
     5. dbo.product_variants : 20 rows (2 size/color variants per product)
     6. dbo.carts            :  4 rows (1-1 with 4 customers)
     7. dbo.cart_items       :  5 rows
     8. dbo.orders           :  4 rows (2 High, 1 Medium, 1 Low)
     9. dbo.order_details    :  4 rows (exact unit_price snapshot & total match)
    10. dbo.order_logs       :  2 rows (for High priority orders)
   ============================================================================ */

USE SHOEX_DB;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
GO

BEGIN TRY
    /* 0. Verify all 10 required tables exist before starting transaction */
    IF OBJECT_ID(N'dbo.users', N'U') IS NULL
       OR OBJECT_ID(N'dbo.categories', N'U') IS NULL
       OR OBJECT_ID(N'dbo.products', N'U') IS NULL
       OR OBJECT_ID(N'dbo.product_images', N'U') IS NULL
       OR OBJECT_ID(N'dbo.product_variants', N'U') IS NULL
       OR OBJECT_ID(N'dbo.carts', N'U') IS NULL
       OR OBJECT_ID(N'dbo.cart_items', N'U') IS NULL
       OR OBJECT_ID(N'dbo.orders', N'U') IS NULL
       OR OBJECT_ID(N'dbo.order_details', N'U') IS NULL
       OR OBJECT_ID(N'dbo.order_logs', N'U') IS NULL
    BEGIN
        THROW 51000, N'Cấu trúc SHOEX_DB chưa đủ 10 bảng bắt buộc. Dừng nạp dữ liệu mẫu.', 1;
    END;

    BEGIN TRANSACTION;

    /* ========================================================================
       1. CATEGORIES (5 danh mục giày)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.categories WHERE slug = N'giay-chay-bo')
        INSERT INTO dbo.categories (name, slug, description, is_active)
        VALUES (N'Giày Chạy Bộ', N'giay-chay-bo', N'Giày running chuyên dụng đệm êm, hoàn trả năng lượng cao cho marathon và tập luyện hằng ngày.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.categories WHERE slug = N'giay-sneaker-lifestyle')
        INSERT INTO dbo.categories (name, slug, description, is_active)
        VALUES (N'Giày Sneaker Lifestyle', N'giay-sneaker-lifestyle', N'Sneaker thời trang đường phố, dễ phối đồ đi học, đi làm và dạo phố.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.categories WHERE slug = N'giay-bong-ro')
        INSERT INTO dbo.categories (name, slug, description, is_active)
        VALUES (N'Giày Bóng Rổ', N'giay-bong-ro', N'Giày bóng rổ cổ cao và cổ trung, bảo vệ cổ chân và bám sân vượt trội.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.categories WHERE slug = N'giay-da-bong')
        INSERT INTO dbo.categories (name, slug, description, is_active)
        VALUES (N'Giày Đá Bóng', N'giay-da-bong', N'Giày bóng đá sân cỏ nhân tạo TF và sân cỏ tự nhiên FG kiểm soát bóng chính xác.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.categories WHERE slug = N'giay-cong-so-casual')
        INSERT INTO dbo.categories (name, slug, description, is_active)
        VALUES (N'Giày Công Sở & Casual', N'giay-cong-so-casual', N'Giày da Loafer, Derby và slip-on lịch lãm dành cho môi trường công sở.', 1);

    /* ========================================================================
       2. USERS (6 tài khoản: 1 Admin + 5 Khách hàng)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'admin@shoex.vn')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Quản Trị Viên SHOEX', N'admin@shoex.vn', N'pbkdf2:sha256:260000$shoexadmin$5cce6c1b9b3c7555ddcbbd7860bd6a6e138ef376c41e5dfc3ac7514aadb632ae', N'0901000001', N'Tòa nhà FPT Polytechnic, Quận 12, TP. Hồ Chí Minh', N'admin', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'minh.nguyen@gmail.com')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Nguyễn Nhật Minh', N'minh.nguyen@gmail.com', N'pbkdf2:sha256:260000$cust01$3f9c383e6df8f5b7eec9002038b53232c59204466a534df8ae38c1c4b39c9ff3', N'0912345001', N'125 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh', N'customer', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'huong.tran@gmail.com')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Trần Thu Hương', N'huong.tran@gmail.com', N'pbkdf2:sha256:260000$cust02$ae5595f0632ccf7c30c4721b2146c29989e4d215bb5245f73a628b2e3f1ee03e', N'0912345002', N'88 Cầu Giấy, Quận Cầu Giấy, Hà Nội', N'customer', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'khoa.le@gmail.com')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Lê Đăng Khoa', N'khoa.le@gmail.com', N'pbkdf2:sha256:260000$cust03$ba56bc25111c8d15cff26ccb467cc90856550b0c91f79b81ce9fda0ba38ef283', N'0912345003', N'42 Bạch Đằng, Quận Hải Châu, Đà Nẵng', N'customer', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'anh.pham@gmail.com')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Phạm Ngọc Ánh', N'anh.pham@gmail.com', N'pbkdf2:sha256:260000$cust04$60eb001955b394e8313b65d7fc4b91b08ba6e8efc6ed85e1e9f092f2a19ea6b4', N'0912345004', N'19 Đại lộ Hòa Bình, Quận Ninh Kiều, Cần Thơ', N'customer', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE email = N'tuan.hoang@gmail.com')
        INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role, is_active)
        VALUES (N'Hoàng Quốc Tuấn', N'tuan.hoang@gmail.com', N'pbkdf2:sha256:260000$cust05$18a3ceed04ada6820eded01a885cdcb0d36017155471e9da6136dc1268398927', N'0912345005', N'305 Lê Lợi, Quận Ngô Quyền, Hải Phòng', N'customer', 1);

    /* Lấy Category IDs động */
    DECLARE @cat_running   INT = (SELECT category_id FROM dbo.categories WHERE slug = N'giay-chay-bo');
    DECLARE @cat_sneaker   INT = (SELECT category_id FROM dbo.categories WHERE slug = N'giay-sneaker-lifestyle');
    DECLARE @cat_basket    INT = (SELECT category_id FROM dbo.categories WHERE slug = N'giay-bong-ro');
    DECLARE @cat_football  INT = (SELECT category_id FROM dbo.categories WHERE slug = N'giay-da-bong');
    DECLARE @cat_casual    INT = (SELECT category_id FROM dbo.categories WHERE slug = N'giay-cong-so-casual');

    /* ========================================================================
       3. PRODUCTS (10 sản phẩm giày chính hãng)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-RUN-001')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_running, N'SHX-RUN-001', N'Nike Air Zoom Pegasus 40', N'Nike', 3250000.00, 3690000.00, 142,
                N'Giày chạy bộ Nike Air Zoom Pegasus 40 với đệm React kết hợp 2 túi Zoom Air đàn hồi, lưới kỹ thuật thoáng khí cho cự ly 5km đến Marathon.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-RUN-002')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_running, N'SHX-RUN-002', N'Adidas Ultraboost Light', N'Adidas', 4200000.00, 5200000.00, 98,
                N'Giày chạy bộ Adidas Ultraboost Light sử dụng đệm Light BOOST nhẹ hơn 30%, đế ngoài Continental bám đường vượt trội.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-SNK-003')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_sneaker, N'SHX-SNK-003', N'Nike Air Force 1 07 Low', N'Nike', 2900000.00, 3200000.00, 315,
                N'Biểu tượng sneaker đường phố Nike Air Force 1 07 với thân da cao cấp bền bỉ, đế đệm Air êm ái dễ phối mọi trang phục.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-SNK-004')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_sneaker, N'SHX-SNK-004', N'New Balance 550 White Green', N'New Balance', 3100000.00, 3500000.00, 127,
                N'Giày sneaker retro New Balance 550 phong cách cổ điển thập niên 80, chất liệu da thật phối lưới thoáng khí.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-BSK-005')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_basket, N'SHX-BSK-005', N'Air Jordan 1 Retro High OG Chicago', N'Jordan', 5500000.00, 6200000.00, 84,
                N'Phiên bản giới hạn Air Jordan 1 Retro High OG phối màu đỏ trắng đen kinh điển, cổ cao bảo vệ cổ chân và giá trị sưu tầm cao.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-BSK-006')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_basket, N'SHX-BSK-006', N'Nike LeBron XXI Akoya', N'Nike', 4800000.00, 5400000.00, 53,
                N'Giày bóng rổ hiệu năng cao Nike LeBron XXI trang bị cáp giữ form 360 độ và đệm Zoom Turbo hỗ trợ bật nhảy bùng nổ.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-FTB-007')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_football, N'SHX-FTB-007', N'Adidas Predator Accuracy.3 TF', N'Adidas', 2350000.00, 2650000.00, 176,
                N'Giày đá bóng sân cỏ nhân tạo Adidas Predator Accuracy.3 TF với bề mặt vân High Definition Texture giúp kiểm soát và cứa lòng chuẩn xác.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-FTB-008')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_football, N'SHX-FTB-008', N'Nike Mercurial Vapor 15 Academy TF', N'Nike', 2450000.00, 2750000.00, 204,
                N'Giày đá bóng tốc độ Nike Mercurial Vapor 15 Academy TF tích hợp đệm Zoom Air ở gót, trọng lượng siêu nhẹ cho tiền đạo cánh.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-CSL-009')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_casual, N'SHX-CSL-009', N'Clarks Tilden Walk Derby Leather', N'Clarks', 2600000.00, 2950000.00, 69,
                N'Giày da công sở Clarks Tilden Walk kiểu dáng Derby lịch lãm, lót đệm OrthoLite kháng khuẩn êm chân suốt ngày dài.', 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.products WHERE sku = N'SHX-CSL-010')
        INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
        VALUES (@cat_casual, N'SHX-CSL-010', N'Bitis Hunter Street Vintage', N'Bitis', 950000.00, 1150000.00, 412,
                N'Giày casual Bitis Hunter Street đế LiteFlex nhẹ êm, vải canvas chống bám bẩn phù hợp đi học và đi làm hằng ngày.', 1);

    /* Lấy Product IDs động */
    DECLARE @p1  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-RUN-001');
    DECLARE @p2  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-RUN-002');
    DECLARE @p3  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-SNK-003');
    DECLARE @p4  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-SNK-004');
    DECLARE @p5  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-BSK-005');
    DECLARE @p6  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-BSK-006');
    DECLARE @p7  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-FTB-007');
    DECLARE @p8  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-FTB-008');
    DECLARE @p9  INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-CSL-009');
    DECLARE @p10 INT = (SELECT product_id FROM dbo.products WHERE sku = N'SHX-CSL-010');

    /* ========================================================================
       4. PRODUCT IMAGES (10 ảnh đại diện chính trên Supabase Storage)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p1 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p1, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-RUN-001/main.jpg', N'SHX-RUN-001/main.jpg', N'image/jpeg', 245120, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p2 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p2, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-RUN-002/main.jpg', N'SHX-RUN-002/main.jpg', N'image/jpeg', 238400, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p3 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p3, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-SNK-003/main.jpg', N'SHX-SNK-003/main.jpg', N'image/jpeg', 198650, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p4 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p4, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-SNK-004/main.jpg', N'SHX-SNK-004/main.jpg', N'image/jpeg', 214300, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p5 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p5, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-BSK-005/main.jpg', N'SHX-BSK-005/main.jpg', N'image/jpeg', 312800, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p6 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p6, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-BSK-006/main.jpg', N'SHX-BSK-006/main.jpg', N'image/jpeg', 289100, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p7 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p7, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-FTB-007/main.jpg', N'SHX-FTB-007/main.jpg', N'image/jpeg', 226900, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p8 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p8, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-FTB-008/main.jpg', N'SHX-FTB-008/main.jpg', N'image/jpeg', 231500, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p9 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p9, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-CSL-009/main.jpg', N'SHX-CSL-009/main.jpg', N'image/jpeg', 184200, 1, 0);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_images WHERE product_id = @p10 AND is_primary = 1)
        INSERT INTO dbo.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
        VALUES (@p10, N'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/SHX-CSL-010/main.jpg', N'SHX-CSL-010/main.jpg', N'image/jpeg', 175600, 1, 0);

    /* ========================================================================
       5. PRODUCT VARIANTS (20 biến thể Size & Màu sắc — mỗi sản phẩm 2 biến thể)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-001-41-BLK')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p1, N'SHX-RUN-001-41-BLK', N'41', N'Đen Trắng', 25, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-001-42-BLU')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p1, N'SHX-RUN-001-42-BLU', N'42', N'Xanh Navy', 18, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-002-40-WHT')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p2, N'SHX-RUN-002-40-WHT', N'40', N'Trắng Tinh', 14, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-002-42-ORG')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p2, N'SHX-RUN-002-42-ORG', N'42', N'Đỏ Cam Solar', 9, 4350000.00, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-003-39-WHT')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p3, N'SHX-SNK-003-39-WHT', N'39', N'Trắng Toàn Bộ', 40, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-003-41-BLK')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p3, N'SHX-SNK-003-41-BLK', N'41', N'Đen Tuyền', 32, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-004-40-GRN')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p4, N'SHX-SNK-004-40-GRN', N'40', N'Trắng Xanh Lá', 16, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-004-42-GRY')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p4, N'SHX-SNK-004-42-GRY', N'42', N'Trắng Xám', 21, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-005-42-CHI')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p5, N'SHX-BSK-005-42-CHI', N'42', N'Đỏ Trắng Đen Chicago', 6, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-005-43-CHI')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p5, N'SHX-BSK-005-43-CHI', N'43', N'Đỏ Trắng Đen Chicago', 4, 5700000.00, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-006-42-GLD')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p6, N'SHX-BSK-006-42-GLD', N'42', N'Kem Ánh Kim', 11, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-006-44-PRP')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p6, N'SHX-BSK-006-44-PRP', N'44', N'Tím Lakers', 8, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-FTB-007-40-BLK')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p7, N'SHX-FTB-007-40-BLK', N'40', N'Đen Hồng', 28, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-FTB-007-41-WHT')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p7, N'SHX-FTB-007-41-WHT', N'41', N'Trắng Xanh Neon', 22, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-FTB-008-40-YEL')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p8, N'SHX-FTB-008-40-YEL', N'40', N'Vàng Chanh', 19, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-FTB-008-42-BLU')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p8, N'SHX-FTB-008-42-BLU', N'42', N'Xanh Dương', 15, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-CSL-009-41-BRN')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p9, N'SHX-CSL-009-41-BRN', N'41', N'Nâu Bò', 17, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-CSL-009-42-BLK')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p9, N'SHX-CSL-009-42-BLK', N'42', N'Đen Bóng', 20, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-CSL-010-38-BEG')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p10, N'SHX-CSL-010-38-BEG', N'38', N'Kem Vintage', 45, NULL, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.product_variants WHERE variant_sku = N'SHX-CSL-010-41-GRN')
        INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
        VALUES (@p10, N'SHX-CSL-010-41-GRN', N'41', N'Xanh Rêu', 38, NULL, 1);

    /* Lấy User IDs và Variant IDs động */
    DECLARE @u_minh  INT = (SELECT user_id FROM dbo.users WHERE email = N'minh.nguyen@gmail.com');
    DECLARE @u_huong INT = (SELECT user_id FROM dbo.users WHERE email = N'huong.tran@gmail.com');
    DECLARE @u_khoa  INT = (SELECT user_id FROM dbo.users WHERE email = N'khoa.le@gmail.com');
    DECLARE @u_anh   INT = (SELECT user_id FROM dbo.users WHERE email = N'anh.pham@gmail.com');

    DECLARE @v_peg41    INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-001-41-BLK');
    DECLARE @v_ub40     INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-RUN-002-40-WHT');
    DECLARE @v_af39     INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-003-39-WHT');
    DECLARE @v_nb40     INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-SNK-004-40-GRN');
    DECLARE @v_aj42     INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-005-42-CHI');
    DECLARE @v_lb42     INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-BSK-006-42-GLD');
    DECLARE @v_pred41   INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-FTB-007-41-WHT');
    DECLARE @v_bitis38  INT = (SELECT variant_id FROM dbo.product_variants WHERE variant_sku = N'SHX-CSL-010-38-BEG');

    /* ========================================================================
       6. CARTS (4 giỏ hàng — quan hệ 1-1 với 4 khách hàng)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.carts WHERE user_id = @u_minh)
        INSERT INTO dbo.carts (user_id) VALUES (@u_minh);

    IF NOT EXISTS (SELECT 1 FROM dbo.carts WHERE user_id = @u_huong)
        INSERT INTO dbo.carts (user_id) VALUES (@u_huong);

    IF NOT EXISTS (SELECT 1 FROM dbo.carts WHERE user_id = @u_khoa)
        INSERT INTO dbo.carts (user_id) VALUES (@u_khoa);

    IF NOT EXISTS (SELECT 1 FROM dbo.carts WHERE user_id = @u_anh)
        INSERT INTO dbo.carts (user_id) VALUES (@u_anh);

    DECLARE @cart_minh  INT = (SELECT cart_id FROM dbo.carts WHERE user_id = @u_minh);
    DECLARE @cart_huong INT = (SELECT cart_id FROM dbo.carts WHERE user_id = @u_huong);
    DECLARE @cart_khoa  INT = (SELECT cart_id FROM dbo.carts WHERE user_id = @u_khoa);
    DECLARE @cart_anh   INT = (SELECT cart_id FROM dbo.carts WHERE user_id = @u_anh);

    /* ========================================================================
       7. CART ITEMS (5 dòng sản phẩm trong giỏ, không trùng biến thể)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.cart_items WHERE cart_id = @cart_minh AND variant_id = @v_peg41)
        INSERT INTO dbo.cart_items (cart_id, variant_id, quantity) VALUES (@cart_minh, @v_peg41, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.cart_items WHERE cart_id = @cart_minh AND variant_id = @v_aj42)
        INSERT INTO dbo.cart_items (cart_id, variant_id, quantity) VALUES (@cart_minh, @v_aj42, 2);

    IF NOT EXISTS (SELECT 1 FROM dbo.cart_items WHERE cart_id = @cart_huong AND variant_id = @v_af39)
        INSERT INTO dbo.cart_items (cart_id, variant_id, quantity) VALUES (@cart_huong, @v_af39, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.cart_items WHERE cart_id = @cart_khoa AND variant_id = @v_pred41)
        INSERT INTO dbo.cart_items (cart_id, variant_id, quantity) VALUES (@cart_khoa, @v_pred41, 2);

    IF NOT EXISTS (SELECT 1 FROM dbo.cart_items WHERE cart_id = @cart_anh AND variant_id = @v_bitis38)
        INSERT INTO dbo.cart_items (cart_id, variant_id, quantity) VALUES (@cart_anh, @v_bitis38, 1);

    /* ========================================================================
       8. ORDERS (4 đơn hàng: 2 High, 1 Medium, 1 Low; đủ trạng thái & khớp tổng tiền)
       ======================================================================== */
    DECLARE @desc_ord1 NVARCHAR(MAX) = N'Air Jordan 1 Retro High OG Chicago (Size 42, Đỏ Trắng Đen Chicago) x2 đôi - Tổng 11.000.000đ. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để kịp làm quà tặng sự kiện, bọc double-box chống móp hộp.';
    DECLARE @desc_ord2 NVARCHAR(MAX) = N'Nike LeBron XXI Akoya (Size 42, Kem Ánh Kim) x1 đôi - Tổng 4.800.000đ. Đơn cần hỗ trợ đổi gấp trong ngày kịp giải đấu bóng rổ cuối tuần, ưu tiên xử lý hỏa tốc.';
    DECLARE @desc_ord3 NVARCHAR(MAX) = N'Nike Air Zoom Pegasus 40 (Size 41, Đen Trắng) x1 đôi - Tổng 3.250.000đ. Giao trong giờ hành chính từ 9h-16h tại văn phòng, vui lòng gọi điện trước khi giao 15 phút.';
    DECLARE @desc_ord4 NVARCHAR(MAX) = N'Bitis Hunter Street Vintage (Size 38, Kem Vintage) x1 đôi - Tổng 950.000đ. Đơn hàng giao tiêu chuẩn tiết kiệm, không gấp, có thể gửi ở quầy lễ tân chung cư.';

    /* Order 1: High Priority - Confirmed - 2 x 5,500,000 = 11,000,000 */
    IF NOT EXISTS (SELECT 1 FROM dbo.orders WHERE customer_email = N'minh.nguyen@gmail.com' AND total_amount = 11000000.00)
        INSERT INTO dbo.orders (
            customer_name, product_description, priority, status,
            user_id, customer_email, customer_phone, shipping_address, payment_method, total_amount
        )
        VALUES (
            N'Nguyễn Nhật Minh', @desc_ord1, N'High', N'Confirmed',
            @u_minh, N'minh.nguyen@gmail.com', N'0912345001',
            N'125 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh', N'BANK_TRANSFER', 11000000.00
        );

    /* Order 2: High Priority - Pending - 1 x 4,800,000 = 4,800,000 */
    IF NOT EXISTS (SELECT 1 FROM dbo.orders WHERE customer_email = N'khoa.le@gmail.com' AND total_amount = 4800000.00)
        INSERT INTO dbo.orders (
            customer_name, product_description, priority, status,
            user_id, customer_email, customer_phone, shipping_address, payment_method, total_amount
        )
        VALUES (
            N'Lê Đăng Khoa', @desc_ord2, N'High', N'Pending',
            @u_khoa, N'khoa.le@gmail.com', N'0912345003',
            N'42 Bạch Đằng, Quận Hải Châu, Đà Nẵng', N'BANK_TRANSFER', 4800000.00
        );

    /* Order 3: Medium Priority - Shipping - 1 x 3,250,000 = 3,250,000 */
    IF NOT EXISTS (SELECT 1 FROM dbo.orders WHERE customer_email = N'huong.tran@gmail.com' AND total_amount = 3250000.00)
        INSERT INTO dbo.orders (
            customer_name, product_description, priority, status,
            user_id, customer_email, customer_phone, shipping_address, payment_method, total_amount
        )
        VALUES (
            N'Trần Thu Hương', @desc_ord3, N'Medium', N'Shipping',
            @u_huong, N'huong.tran@gmail.com', N'0912345002',
            N'88 Cầu Giấy, Quận Cầu Giấy, Hà Nội', N'COD', 3250000.00
        );

    /* Order 4: Low Priority - Completed - 1 x 950,000 = 950,000 */
    IF NOT EXISTS (SELECT 1 FROM dbo.orders WHERE customer_email = N'anh.pham@gmail.com' AND total_amount = 950000.00)
        INSERT INTO dbo.orders (
            customer_name, product_description, priority, status,
            user_id, customer_email, customer_phone, shipping_address, payment_method, total_amount
        )
        VALUES (
            N'Phạm Ngọc Ánh', @desc_ord4, N'Low', N'Completed',
            @u_anh, N'anh.pham@gmail.com', N'0912345004',
            N'19 Đại lộ Hòa Bình, Quận Ninh Kiều, Cần Thơ', N'COD', 950000.00
        );

    DECLARE @ord1 INT = (SELECT TOP 1 order_id FROM dbo.orders WHERE customer_email = N'minh.nguyen@gmail.com' AND total_amount = 11000000.00 ORDER BY order_id);
    DECLARE @ord2 INT = (SELECT TOP 1 order_id FROM dbo.orders WHERE customer_email = N'khoa.le@gmail.com' AND total_amount = 4800000.00 ORDER BY order_id);
    DECLARE @ord3 INT = (SELECT TOP 1 order_id FROM dbo.orders WHERE customer_email = N'huong.tran@gmail.com' AND total_amount = 3250000.00 ORDER BY order_id);
    DECLARE @ord4 INT = (SELECT TOP 1 order_id FROM dbo.orders WHERE customer_email = N'anh.pham@gmail.com' AND total_amount = 950000.00 ORDER BY order_id);

    /* ========================================================================
       9. ORDER DETAILS (4 chi tiết đơn hàng — Lưu giá tại thời điểm mua)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.order_details WHERE order_id = @ord1 AND variant_id = @v_aj42)
        INSERT INTO dbo.order_details (
            order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity
        )
        VALUES (@ord1, @v_aj42, N'Air Jordan 1 Retro High OG Chicago', N'42', N'Đỏ Trắng Đen Chicago', 5500000.00, 2);

    IF NOT EXISTS (SELECT 1 FROM dbo.order_details WHERE order_id = @ord2 AND variant_id = @v_lb42)
        INSERT INTO dbo.order_details (
            order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity
        )
        VALUES (@ord2, @v_lb42, N'Nike LeBron XXI Akoya', N'42', N'Kem Ánh Kim', 4800000.00, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.order_details WHERE order_id = @ord3 AND variant_id = @v_peg41)
        INSERT INTO dbo.order_details (
            order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity
        )
        VALUES (@ord3, @v_peg41, N'Nike Air Zoom Pegasus 40', N'41', N'Đen Trắng', 3250000.00, 1);

    IF NOT EXISTS (SELECT 1 FROM dbo.order_details WHERE order_id = @ord4 AND variant_id = @v_bitis38)
        INSERT INTO dbo.order_details (
            order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity
        )
        VALUES (@ord4, @v_bitis38, N'Bitis Hunter Street Vintage', N'38', N'Kem Vintage', 950000.00, 1);

    /* ========================================================================
       10. ORDER LOGS (2 bản ghi OrderLogs cho 2 đơn hàng High Priority)
       - Log 1 (Order 1): COMPLETED (do OpenAI gpt-4o-mini soạn thành công)
       - Log 2 (Order 2): PENDING (đang chờ BackgroundTasks xử lý email AI)
       ======================================================================== */
    IF NOT EXISTS (SELECT 1 FROM dbo.order_logs WHERE order_id = @ord1)
        INSERT INTO dbo.order_logs (
            order_id, priority_level, log_status, attempt_count,
            email_source, ai_model_used, email_subject, email_content, error_message
        )
        VALUES (
            @ord1, N'High', N'COMPLETED', 1,
            N'OPENAI', N'gpt-4o-mini',
            N'[SHOEX VIP] Xác nhận ưu tiên xử lý & giao hỏa tốc đơn hàng Air Jordan 1 Retro High OG',
            N'Xin chào anh Nguyễn Nhật Minh, SHOEX đã ghi nhận đơn hàng ưu tiên cao (High Priority) gồm 02 đôi Air Jordan 1 Retro High OG Chicago (Size 42). Bộ phận kho VIP đã kiểm tra ngoại quan, đóng gói double-box chống móp hộp và bàn giao shipper hỏa tốc để giao tới 125 Nguyễn Huệ, Quận 1 trước 17h hôm nay. Trân trọng cảm ơn anh!',
            NULL
        );

    IF NOT EXISTS (SELECT 1 FROM dbo.order_logs WHERE order_id = @ord2)
        INSERT INTO dbo.order_logs (
            order_id, priority_level, log_status, attempt_count,
            email_source, ai_model_used, email_subject, email_content, error_message
        )
        VALUES (
            @ord2, N'High', N'PENDING', 0,
            NULL, N'gpt-4o-mini',
            NULL, NULL, NULL
        );

    COMMIT TRANSACTION;
    PRINT N'Nạp dữ liệu mẫu SHOEX_SAMPLE_DATA_SQLSERVER.sql thành công (Idempotent).';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;

    DECLARE @ErrorMessage NVARCHAR(4000) = ERROR_MESSAGE();
    DECLARE @ErrorNumber  INT            = ERROR_NUMBER();
    DECLARE @ErrorLine    INT            = ERROR_LINE();

    RAISERROR(N'Lỗi khi chạy SHOEX_SAMPLE_DATA_SQLSERVER.sql (Mã lỗi %d tại dòng %d): %s', 16, 1, @ErrorNumber, @ErrorLine, @ErrorMessage);
END CATCH;
GO
