/* ============================================================================
   SHOEX - SQL Server Database Verification & CRUD/Constraint Test Script
   Target Database : SHOEX_DB (Microsoft SQL Server 2017+ / SSMS 22)
   Safety Guarantee:
     - Read-only verification queries for Sections A, B, C, D, E.
     - All negative constraint tests (Section F) and CRUD/Trigger tests
       (Section G / Step 5) run inside isolated transactions that ALWAYS
       ROLLBACK so existing sample data in SHOEX_DB remains 100% untouched.
   ============================================================================ */

USE SHOEX_DB;
GO

SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
GO

PRINT N'======================================================================';
PRINT N'PHẦN A. KIỂM TRA SỐ LƯỢNG DỮ LIỆU TRONG CẢ 10 BẢNG';
PRINT N'======================================================================';

SELECT N'1. categories'       AS table_name, COUNT(*) AS actual_rows, 5  AS expected_rows FROM dbo.categories
UNION ALL
SELECT N'2. users'            AS table_name, COUNT(*) AS actual_rows, 6  AS expected_rows FROM dbo.users
UNION ALL
SELECT N'3. products'         AS table_name, COUNT(*) AS actual_rows, 10 AS expected_rows FROM dbo.products
UNION ALL
SELECT N'4. product_images'   AS table_name, COUNT(*) AS actual_rows, 10 AS expected_rows FROM dbo.product_images
UNION ALL
SELECT N'5. product_variants' AS table_name, COUNT(*) AS actual_rows, 20 AS expected_rows FROM dbo.product_variants
UNION ALL
SELECT N'6. carts'            AS table_name, COUNT(*) AS actual_rows, 4  AS expected_rows FROM dbo.carts
UNION ALL
SELECT N'7. cart_items'       AS table_name, COUNT(*) AS actual_rows, 5  AS expected_rows FROM dbo.cart_items
UNION ALL
SELECT N'8. orders'           AS table_name, COUNT(*) AS actual_rows, 4  AS expected_rows FROM dbo.orders
UNION ALL
SELECT N'9. order_details'    AS table_name, COUNT(*) AS actual_rows, 4  AS expected_rows FROM dbo.order_details
UNION ALL
SELECT N'10. order_logs'      AS table_name, COUNT(*) AS actual_rows, 2  AS expected_rows FROM dbo.order_logs;
GO

PRINT N'======================================================================';
PRINT N'PHẦN B. KIỂM TRA SẢN PHẨM, DANH MỤC, GIÁ, SIZE/MÀU VÀ TỒN KHO';
PRINT N'======================================================================';

SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    p.brand,
    c.name AS category_name,
    p.base_price,
    p.original_price,
    v.variant_id,
    v.variant_sku,
    v.shoe_size,
    v.color,
    COALESCE(v.price_override, p.base_price) AS effective_price,
    v.stock,
    img.image_url AS primary_image_url
FROM dbo.products p
INNER JOIN dbo.categories c
    ON c.category_id = p.category_id
INNER JOIN dbo.product_variants v
    ON v.product_id = p.product_id
LEFT JOIN dbo.product_images img
    ON img.product_id = p.product_id AND img.is_primary = 1
ORDER BY p.product_id, v.variant_id;
GO

PRINT N'======================================================================';
PRINT N'PHẦN C. KIỂM TRA GIỎ HÀNG (KHÁCH HÀNG SỞ HỮU, SẢN PHẨM & SỐ LƯỢNG)';
PRINT N'======================================================================';

SELECT
    ca.cart_id,
    u.user_id,
    u.full_name AS customer_name,
    u.email,
    ci.cart_item_id,
    p.sku,
    p.name AS product_name,
    v.shoe_size,
    v.color,
    COALESCE(v.price_override, p.base_price) AS unit_price,
    ci.quantity,
    CONVERT(DECIMAL(12,2), COALESCE(v.price_override, p.base_price) * ci.quantity) AS estimated_subtotal
FROM dbo.carts ca
INNER JOIN dbo.users u
    ON u.user_id = ca.user_id
INNER JOIN dbo.cart_items ci
    ON ci.cart_id = ca.cart_id
INNER JOIN dbo.product_variants v
    ON v.variant_id = ci.variant_id
INNER JOIN dbo.products p
    ON p.product_id = v.product_id
ORDER BY ca.cart_id, ci.cart_item_id;
GO

PRINT N'======================================================================';
PRINT N'PHẦN D. KIỂM TRA ĐƠN HÀNG (KHÁCH HÀNG, GIÁ LÚC MUA, TỔNG TIỀN, AI PRIORITY)';
PRINT N'======================================================================';

SELECT
    o.order_id,
    o.customer_name,
    o.customer_email,
    o.priority AS ai_priority,
    o.status AS order_status,
    o.payment_method,
    od.order_detail_id,
    od.product_name_snapshot,
    od.shoe_size_snapshot,
    od.color_snapshot,
    od.unit_price AS unit_price_at_purchase,
    od.quantity,
    od.line_total,
    o.total_amount AS order_total_amount,
    CASE
        WHEN o.total_amount = SUM(od.line_total) OVER (PARTITION BY o.order_id) THEN N'MATCH'
        ELSE N'MISMATCH'
    END AS total_amount_check
FROM dbo.orders o
INNER JOIN dbo.order_details od
    ON od.order_id = o.order_id
ORDER BY o.order_id, od.order_detail_id;
GO

PRINT N'======================================================================';
PRINT N'PHẦN E. KIỂM TRA ORDERLOGS (ĐƠN HÀNG LIÊN QUAN, PRIORITY, TRẠNG THÁI, SỐ LẦN THỬ)';
PRINT N'======================================================================';

SELECT
    ol.log_id,
    ol.order_id,
    o.customer_name,
    o.priority AS order_priority,
    ol.priority_level AS log_priority_level,
    ol.log_status,
    ol.attempt_count,
    ol.email_source,
    ol.ai_model_used,
    ol.email_subject,
    LEFT(ol.email_content, 80) AS email_content_preview,
    ol.error_message,
    ol.created_at,
    ol.updated_at
FROM dbo.order_logs ol
INNER JOIN dbo.orders o
    ON o.order_id = ol.order_id
ORDER BY ol.log_id;
GO

PRINT N'======================================================================';
PRINT N'PHẦN F. KIỂM TRA TOÀN VẸN DỮ LIỆU (FOREIGN KEY, UNIQUE & CHECK CONSTRAINTS)';
PRINT N'Mọi thao tác không hợp lệ phải bị SQL Server từ chối và ROLLBACK an toàn';
PRINT N'======================================================================';

DECLARE @TestResults TABLE (
    test_code     NVARCHAR(20),
    test_name     NVARCHAR(250),
    expected      NVARCHAR(40),
    actual_result NVARCHAR(40),
    error_number  INT,
    error_detail  NVARCHAR(400)
);

DECLARE @valid_cat_id  INT = (SELECT TOP 1 category_id FROM dbo.categories ORDER BY category_id);
DECLARE @valid_prod_id INT = (SELECT TOP 1 product_id FROM dbo.products ORDER BY product_id);
DECLARE @valid_var_id  INT = (SELECT TOP 1 variant_id FROM dbo.product_variants ORDER BY variant_id DESC);
DECLARE @valid_cart_id INT = (SELECT TOP 1 cart_id FROM dbo.carts ORDER BY cart_id);
DECLARE @valid_ord_id  INT = (SELECT TOP 1 order_id FROM dbo.orders ORDER BY order_id);
DECLARE @valid_user_id INT = (SELECT TOP 1 user_id FROM dbo.carts ORDER BY cart_id);

/* F1. Thêm sản phẩm có category_id không tồn tại (-9999) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.products (category_id, sku, name, brand, base_price, description)
    VALUES (-9999, N'TEST-INVALID-CAT', N'Giày Test Sai Danh Mục', N'Nike', 1000000.00, N'Mô tả test');
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F1', N'Thêm sản phẩm có category_id không tồn tại', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F1', N'Thêm sản phẩm có category_id không tồn tại', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F2. Thêm biến thể có product_id không tồn tại (-9999) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock)
    VALUES (-9999, N'TEST-INVALID-PROD', N'42', N'Đen', 10);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F2', N'Thêm biến thể có product_id không tồn tại', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F2', N'Thêm biến thể có product_id không tồn tại', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F3. Thêm chi tiết đơn hàng có order_id không tồn tại (-9999) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.order_details (order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity)
    VALUES (-9999, @valid_var_id, N'Giày Test', N'42', N'Đen', 1500000.00, 1);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F3', N'Thêm order_details có order_id không tồn tại', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F3', N'Thêm order_details có order_id không tồn tại', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F4. Thêm biến thể có số lượng tồn kho âm (stock = -5) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock)
    VALUES (@valid_prod_id, N'TEST-NEG-STOCK', N'45', N'Đỏ', -5);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F4', N'Thêm biến thể có tồn kho âm (stock = -5)', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F4', N'Thêm biến thể có tồn kho âm (stock = -5)', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F5. Thêm cart_items có số lượng không hợp lệ (quantity = 0) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.cart_items (cart_id, variant_id, quantity)
    VALUES (@valid_cart_id, @valid_var_id, 0);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F5', N'Thêm cart_items có số lượng quantity = 0', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F5', N'Thêm cart_items có số lượng quantity = 0', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F6. Thêm đơn hàng có priority sai quy định ('Urgent') */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.orders (customer_name, product_description, priority, status, total_amount)
    VALUES (N'Khách Test', N'Mô tả đơn hàng test', N'Urgent', N'Pending', 1000000.00);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F6', N'Thêm orders có priority không hợp lệ (Urgent)', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F6', N'Thêm orders có priority không hợp lệ (Urgent)', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F7. Thêm ảnh đại diện chính thứ 2 (is_primary = 1) cho cùng 1 sản phẩm */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.product_images (product_id, image_url, is_primary, sort_order)
    VALUES (@valid_prod_id, N'https://shoex.supabase.co/storage/v1/object/public/test/second_primary.jpg', 1, 2);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F7', N'Thêm ảnh đại diện chính thứ 2 cho cùng 1 sản phẩm', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F7', N'Thêm ảnh đại diện chính thứ 2 cho cùng 1 sản phẩm', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F8. Thêm giỏ hàng thứ 2 cho cùng 1 user (vi phạm quan hệ 1-1 uq_carts_user_id) */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.carts (user_id) VALUES (@valid_user_id);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F8', N'Thêm giỏ hàng thứ 2 cho cùng 1 user (1-1)', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F8', N'Thêm giỏ hàng thứ 2 cho cùng 1 user (1-1)', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

/* F9. Thêm OrderLogs trạng thái COMPLETED nhưng thiếu nội dung email */
BEGIN TRY
    BEGIN TRANSACTION;
    INSERT INTO dbo.order_logs (order_id, priority_level, log_status, attempt_count, email_source, email_subject, email_content)
    VALUES (@valid_ord_id, N'High', N'COMPLETED', 1, N'OPENAI', NULL, NULL);
    ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F9', N'Thêm order_logs COMPLETED nhưng thiếu email_subject/content', N'REJECTED', N'UNEXPECTED_PASS', 0, N'Không bị chặn');
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO @TestResults VALUES (N'F9', N'Thêm order_logs COMPLETED nhưng thiếu email_subject/content', N'REJECTED', N'REJECTED_OK', ERROR_NUMBER(), LEFT(ERROR_MESSAGE(), 400));
END CATCH;

SELECT * FROM @TestResults;
GO

PRINT N'======================================================================';
PRINT N'BƯỚC 5. KIỂM THỬ CRUD & TRIGGER TRÊN 8 BẢNG QUAN TRỌNG (TRONG TRANSACTION + ROLLBACK)';
PRINT N'Bảng kiểm thử: users, categories, products, product_variants, carts, cart_items, orders, order_details';
PRINT N'======================================================================';

BEGIN TRY
    BEGIN TRANSACTION;

    /* 1. INSERT thử nghiệm trên cả 8 bảng */
    INSERT INTO dbo.users (full_name, email, password_hash, phone, default_address, role)
    VALUES (N'Khách Hàng Kiểm Thử CRUD', N'crud.test@shoex.vn', N'hash_crud_test_123', N'0999888777', N'Địa chỉ test CRUD', N'customer');
    DECLARE @crud_user_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.categories (name, slug, description)
    VALUES (N'Danh Mục Test CRUD', N'danh-muc-test-crud', N'Mô tả danh mục test CRUD');
    DECLARE @crud_cat_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.products (category_id, sku, name, brand, base_price, original_price, description)
    VALUES (@crud_cat_id, N'SHX-CRUD-999', N'Giày Sneaker Test CRUD', N'SHOEX Lab', 1800000.00, 2000000.00, N'Mô tả sản phẩm giày test CRUD');
    DECLARE @crud_prod_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.product_variants (product_id, variant_sku, shoe_size, color, stock)
    VALUES (@crud_prod_id, N'SHX-CRUD-999-42-WHT', N'42', N'Trắng Test', 15);
    DECLARE @crud_var_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.carts (user_id) VALUES (@crud_user_id);
    DECLARE @crud_cart_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.cart_items (cart_id, variant_id, quantity)
    VALUES (@crud_cart_id, @crud_var_id, 2);
    DECLARE @crud_ci_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.orders (customer_name, product_description, priority, status, user_id, customer_email, total_amount)
    VALUES (N'Khách Hàng Kiểm Thử CRUD', N'Giày Sneaker Test CRUD (Size 42, Trắng Test) x2 đôi - Giao gấp', N'High', N'Pending', @crud_user_id, N'crud.test@shoex.vn', 3600000.00);
    DECLARE @crud_ord_id INT = SCOPE_IDENTITY();

    INSERT INTO dbo.order_details (order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity)
    VALUES (@crud_ord_id, @crud_var_id, N'Giày Sneaker Test CRUD', N'42', N'Trắng Test', 1800000.00, 2);
    DECLARE @crud_od_id INT = SCOPE_IDENTITY();

    /* 2. UPDATE thử nghiệm & kiểm tra Trigger tự động cập nhật updated_at */
    WAITFOR DELAY '00:00:00.020';

    UPDATE dbo.users SET full_name = N'Khách Hàng Kiểm Thử CRUD (Đã Sửa)' WHERE user_id = @crud_user_id;
    UPDATE dbo.categories SET description = N'Mô tả danh mục đã cập nhật' WHERE category_id = @crud_cat_id;
    UPDATE dbo.products SET base_price = 1750000.00 WHERE product_id = @crud_prod_id;
    UPDATE dbo.product_variants SET stock = 13 WHERE variant_id = @crud_var_id;
    UPDATE dbo.cart_items SET quantity = 3 WHERE cart_item_id = @crud_ci_id;
    UPDATE dbo.orders SET status = N'Confirmed' WHERE order_id = @crud_ord_id;

    /* 3. SELECT đối chiếu dữ liệu vừa INSERT + UPDATE */
    SELECT
        u.user_id,
        u.full_name,
        CASE WHEN u.updated_at > u.created_at THEN N'TRIGGER_OK' ELSE N'SAME_TS' END AS user_trigger_check,
        c.name AS category_name,
        p.sku,
        p.base_price AS updated_base_price,
        v.stock AS updated_stock,
        ci.quantity AS updated_cart_qty,
        o.status AS updated_order_status,
        od.unit_price AS snapshot_unit_price,
        od.line_total AS computed_line_total
    FROM dbo.users u
    INNER JOIN dbo.carts ca ON ca.user_id = u.user_id
    INNER JOIN dbo.cart_items ci ON ci.cart_id = ca.cart_id
    INNER JOIN dbo.product_variants v ON v.variant_id = ci.variant_id
    INNER JOIN dbo.products p ON p.product_id = v.product_id
    INNER JOIN dbo.categories c ON c.category_id = p.category_id
    INNER JOIN dbo.orders o ON o.user_id = u.user_id
    INNER JOIN dbo.order_details od ON od.order_id = o.order_id
    WHERE u.user_id = @crud_user_id;

    /* 4. Kiểm tra ràng buộc Foreign Key ON DELETE NO ACTION khi cố xóa Category đang có Product */
    DECLARE @fk_delete_blocked BIT = 0;
    BEGIN TRY
        SAVE TRANSACTION BeforeRestrictedDelete;
        DELETE FROM dbo.categories WHERE category_id = @crud_cat_id;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() = 1
            ROLLBACK TRANSACTION BeforeRestrictedDelete;
        SET @fk_delete_blocked = 1;
    END CATCH;

    /* 5. Thực hiện DELETE theo đúng thứ tự phụ thuộc khóa ngoại */
    DELETE FROM dbo.order_details WHERE order_detail_id = @crud_od_id;
    DELETE FROM dbo.orders WHERE order_id = @crud_ord_id;
    DELETE FROM dbo.cart_items WHERE cart_item_id = @crud_ci_id;
    DELETE FROM dbo.carts WHERE cart_id = @crud_cart_id;
    DELETE FROM dbo.product_variants WHERE variant_id = @crud_var_id;
    DELETE FROM dbo.products WHERE product_id = @crud_prod_id;
    DELETE FROM dbo.categories WHERE category_id = @crud_cat_id;
    DELETE FROM dbo.users WHERE user_id = @crud_user_id;

    SELECT
        @fk_delete_blocked AS restricted_category_delete_blocked_as_expected,
        (SELECT COUNT(*) FROM dbo.users WHERE user_id = @crud_user_id) AS remaining_crud_test_rows;

    /* Luôn ROLLBACK để không làm tăng hay ảnh hưởng dữ liệu mẫu thật */
    ROLLBACK TRANSACTION;
    PRINT N'Kiểm thử CRUD 8 bảng hoàn tất và đã ROLLBACK an toàn (Dữ liệu mẫu nguyên vẹn 100%).';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    DECLARE @CrudErr NVARCHAR(4000) = ERROR_MESSAGE();
    RAISERROR(N'Lỗi trong quá trình kiểm thử CRUD: %s', 16, 1, @CrudErr);
END CATCH;
GO
