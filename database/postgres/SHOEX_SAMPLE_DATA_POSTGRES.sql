/* ============================================================================
   SHOEX - PostgreSQL / Supabase Sample Data Script (Idempotent & Non-Destructive)
   Target   : Supabase PostgreSQL 15+ (chạy trong Supabase SQL Editor hoặc psql)
   Chạy SAU : database/postgres/SHOEX_DATABASE_SCHEMA.sql
   Nguồn    : Chuyển đổi 1-1 từ database/sqlserver/SHOEX_SAMPLE_DATA_SQLSERVER.sql
   Quy tắc an toàn:
     - Không DROP / DELETE / TRUNCATE dữ liệu có sẵn.
     - Mọi INSERT đều kiểm tra tồn tại theo khóa tự nhiên (email, slug, sku,
       variant_sku, ...) nên chạy lại nhiều lần vẫn cho 0 dòng trùng lặp.
     - Toàn bộ nằm trong 1 transaction: lỗi ở bất kỳ bước nào sẽ rollback hết.
   Số dòng mong đợi sau khi chạy:
     1. categories       :  5      6. carts         :  4
     2. users            :  6      7. cart_items    :  5
     3. products         : 10      8. orders        :  4 (2 High, 1 Medium, 1 Low)
     4. product_images   : 10      9. order_details :  4
     5. product_variants : 20     10. order_logs    :  2
   Tài khoản demo: admin@shoex.vn / admin123 ; minh.nguyen@gmail.com / customer123
   ============================================================================ */

BEGIN;

/* ============================================================================
   1. CATEGORIES (5 danh mục giày)
   ============================================================================ */
INSERT INTO public.categories (name, slug, description, is_active)
VALUES
    ('Giày Chạy Bộ', 'giay-chay-bo', 'Giày running chuyên dụng đệm êm, hoàn trả năng lượng cao cho marathon và tập luyện hằng ngày.', TRUE),
    ('Giày Sneaker Lifestyle', 'giay-sneaker-lifestyle', 'Sneaker thời trang đường phố, dễ phối đồ đi học, đi làm và dạo phố.', TRUE),
    ('Giày Bóng Rổ', 'giay-bong-ro', 'Giày bóng rổ cổ cao và cổ trung, bảo vệ cổ chân và bám sân vượt trội.', TRUE),
    ('Giày Đá Bóng', 'giay-da-bong', 'Giày bóng đá sân cỏ nhân tạo TF và sân cỏ tự nhiên FG kiểm soát bóng chính xác.', TRUE),
    ('Giày Công Sở & Casual', 'giay-cong-so-casual', 'Giày da Loafer, Derby và slip-on lịch lãm dành cho môi trường công sở.', TRUE)
ON CONFLICT (slug) DO NOTHING;

/* ============================================================================
   2. USERS (1 Admin + 5 Khách hàng)
   password_hash giữ nguyên giá trị demo của bản SQL Server để
   app/core/security.py::verify_password nhận đúng mật khẩu demo.
   ============================================================================ */
INSERT INTO public.users (full_name, email, password_hash, phone, default_address, role, is_active)
VALUES
    ('Quản Trị Viên SHOEX', 'admin@shoex.vn', 'pbkdf2:sha256:260000$shoexadmin$5cce6c1b9b3c7555ddcbbd7860bd6a6e138ef376c41e5dfc3ac7514aadb632ae', '0901000001', 'Tòa nhà FPT Polytechnic, Quận 12, TP. Hồ Chí Minh', 'admin', TRUE),
    ('Nguyễn Nhật Minh', 'minh.nguyen@gmail.com', 'pbkdf2:sha256:260000$cust01$3f9c383e6df8f5b7eec9002038b53232c59204466a534df8ae38c1c4b39c9ff3', '0912345001', '125 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh', 'customer', TRUE),
    ('Trần Thu Hương', 'huong.tran@gmail.com', 'pbkdf2:sha256:260000$cust02$ae5595f0632ccf7c30c4721b2146c29989e4d215bb5245f73a628b2e3f1ee03e', '0912345002', '88 Cầu Giấy, Quận Cầu Giấy, Hà Nội', 'customer', TRUE),
    ('Lê Đăng Khoa', 'khoa.le@gmail.com', 'pbkdf2:sha256:260000$cust03$ba56bc25111c8d15cff26ccb467cc90856550b0c91f79b81ce9fda0ba38ef283', '0912345003', '42 Bạch Đằng, Quận Hải Châu, Đà Nẵng', 'customer', TRUE),
    ('Phạm Ngọc Ánh', 'anh.pham@gmail.com', 'pbkdf2:sha256:260000$cust04$60eb001955b394e8313b65d7fc4b91b08ba6e8efc6ed85e1e9f092f2a19ea6b4', '0912345004', '19 Đại lộ Hòa Bình, Quận Ninh Kiều, Cần Thơ', 'customer', TRUE),
    ('Hoàng Quốc Tuấn', 'tuan.hoang@gmail.com', 'pbkdf2:sha256:260000$cust05$18a3ceed04ada6820eded01a885cdcb0d36017155471e9da6136dc1268398927', '0912345005', '305 Lê Lợi, Quận Ngô Quyền, Hải Phòng', 'customer', TRUE)
ON CONFLICT (email) DO NOTHING;

/* ============================================================================
   3. PRODUCTS (10 sản phẩm giày) — category_id tra theo slug
   ============================================================================ */
INSERT INTO public.products (category_id, sku, name, brand, base_price, original_price, sold_count, description, is_active)
SELECT c.category_id, v.sku, v.name, v.brand, v.base_price, v.original_price, v.sold_count, v.description, TRUE
FROM (VALUES
    ('giay-chay-bo', 'SHX-RUN-001', 'Nike Air Zoom Pegasus 40', 'Nike', 3250000.00, 3690000.00, 142,
     'Giày chạy bộ Nike Air Zoom Pegasus 40 với đệm React kết hợp 2 túi Zoom Air đàn hồi, lưới kỹ thuật thoáng khí cho cự ly 5km đến Marathon.'),
    ('giay-chay-bo', 'SHX-RUN-002', 'Adidas Ultraboost Light', 'Adidas', 4200000.00, 5200000.00, 98,
     'Giày chạy bộ Adidas Ultraboost Light sử dụng đệm Light BOOST nhẹ hơn 30%, đế ngoài Continental bám đường vượt trội.'),
    ('giay-sneaker-lifestyle', 'SHX-SNK-003', 'Nike Air Force 1 07 Low', 'Nike', 2900000.00, 3200000.00, 315,
     'Biểu tượng sneaker đường phố Nike Air Force 1 07 với thân da cao cấp bền bỉ, đế đệm Air êm ái dễ phối mọi trang phục.'),
    ('giay-sneaker-lifestyle', 'SHX-SNK-004', 'New Balance 550 White Green', 'New Balance', 3100000.00, 3500000.00, 127,
     'Giày sneaker retro New Balance 550 phong cách cổ điển thập niên 80, chất liệu da thật phối lưới thoáng khí.'),
    ('giay-bong-ro', 'SHX-BSK-005', 'Air Jordan 1 Retro High OG Chicago', 'Jordan', 5500000.00, 6200000.00, 84,
     'Phiên bản giới hạn Air Jordan 1 Retro High OG phối màu đỏ trắng đen kinh điển, cổ cao bảo vệ cổ chân và giá trị sưu tầm cao.'),
    ('giay-bong-ro', 'SHX-BSK-006', 'Nike LeBron XXI Akoya', 'Nike', 4800000.00, 5400000.00, 53,
     'Giày bóng rổ hiệu năng cao Nike LeBron XXI trang bị cáp giữ form 360 độ và đệm Zoom Turbo hỗ trợ bật nhảy bùng nổ.'),
    ('giay-da-bong', 'SHX-FTB-007', 'Adidas Predator Accuracy.3 TF', 'Adidas', 2350000.00, 2650000.00, 176,
     'Giày đá bóng sân cỏ nhân tạo Adidas Predator Accuracy.3 TF với bề mặt vân High Definition Texture giúp kiểm soát và cứa lòng chuẩn xác.'),
    ('giay-da-bong', 'SHX-FTB-008', 'Nike Mercurial Vapor 15 Academy TF', 'Nike', 2450000.00, 2750000.00, 204,
     'Giày đá bóng tốc độ Nike Mercurial Vapor 15 Academy TF tích hợp đệm Zoom Air ở gót, trọng lượng siêu nhẹ cho tiền đạo cánh.'),
    ('giay-cong-so-casual', 'SHX-CSL-009', 'Clarks Tilden Walk Derby Leather', 'Clarks', 2600000.00, 2950000.00, 69,
     'Giày da công sở Clarks Tilden Walk kiểu dáng Derby lịch lãm, lót đệm OrthoLite kháng khuẩn êm chân suốt ngày dài.'),
    ('giay-cong-so-casual', 'SHX-CSL-010', 'Bitis Hunter Street Vintage', 'Bitis', 950000.00, 1150000.00, 412,
     'Giày casual Bitis Hunter Street đế LiteFlex nhẹ êm, vải canvas chống bám bẩn phù hợp đi học và đi làm hằng ngày.')
) AS v(category_slug, sku, name, brand, base_price, original_price, sold_count, description)
JOIN public.categories c ON c.slug = v.category_slug
ON CONFLICT (sku) DO NOTHING;

/* ============================================================================
   4. PRODUCT IMAGES (1 ảnh đại diện chính / sản phẩm)
   Ghi chú: URL trỏ tới bucket Supabase Storage "shoex-product-images".
   Sau khi tạo project Supabase thật, cập nhật lại domain nếu muốn ảnh hiển thị.
   ============================================================================ */
INSERT INTO public.product_images (product_id, image_url, storage_path, mime_type, file_size_bytes, is_primary, sort_order)
SELECT p.product_id,
       'https://shoex.supabase.co/storage/v1/object/public/shoex-product-images/' || v.sku || '/main.jpg',
       v.sku || '/main.jpg', 'image/jpeg', v.file_size_bytes, TRUE, 0
FROM (VALUES
    ('SHX-RUN-001', 245120), ('SHX-RUN-002', 238400), ('SHX-SNK-003', 198650),
    ('SHX-SNK-004', 214300), ('SHX-BSK-005', 312800), ('SHX-BSK-006', 289100),
    ('SHX-FTB-007', 226900), ('SHX-FTB-008', 231500), ('SHX-CSL-009', 184200),
    ('SHX-CSL-010', 175600)
) AS v(sku, file_size_bytes)
JOIN public.products p ON p.sku = v.sku
WHERE NOT EXISTS (
    SELECT 1 FROM public.product_images pi
    WHERE pi.product_id = p.product_id AND pi.is_primary = TRUE
);

/* ============================================================================
   5. PRODUCT VARIANTS (20 biến thể Size & Màu — 2 biến thể / sản phẩm)
   ============================================================================ */
INSERT INTO public.product_variants (product_id, variant_sku, shoe_size, color, stock, price_override, is_active)
SELECT p.product_id, v.variant_sku, v.shoe_size, v.color, v.stock, v.price_override, TRUE
FROM (VALUES
    ('SHX-RUN-001', 'SHX-RUN-001-41-BLK', '41', 'Đen Trắng',            25, NULL::NUMERIC(12,2)),
    ('SHX-RUN-001', 'SHX-RUN-001-42-BLU', '42', 'Xanh Navy',            18, NULL),
    ('SHX-RUN-002', 'SHX-RUN-002-40-WHT', '40', 'Trắng Tinh',           14, NULL),
    ('SHX-RUN-002', 'SHX-RUN-002-42-ORG', '42', 'Đỏ Cam Solar',          9, 4350000.00),
    ('SHX-SNK-003', 'SHX-SNK-003-39-WHT', '39', 'Trắng Toàn Bộ',        40, NULL),
    ('SHX-SNK-003', 'SHX-SNK-003-41-BLK', '41', 'Đen Tuyền',            32, NULL),
    ('SHX-SNK-004', 'SHX-SNK-004-40-GRN', '40', 'Trắng Xanh Lá',        16, NULL),
    ('SHX-SNK-004', 'SHX-SNK-004-42-GRY', '42', 'Trắng Xám',            21, NULL),
    ('SHX-BSK-005', 'SHX-BSK-005-42-CHI', '42', 'Đỏ Trắng Đen Chicago',  6, NULL),
    ('SHX-BSK-005', 'SHX-BSK-005-43-CHI', '43', 'Đỏ Trắng Đen Chicago',  4, 5700000.00),
    ('SHX-BSK-006', 'SHX-BSK-006-42-GLD', '42', 'Kem Ánh Kim',          11, NULL),
    ('SHX-BSK-006', 'SHX-BSK-006-44-PRP', '44', 'Tím Lakers',            8, NULL),
    ('SHX-FTB-007', 'SHX-FTB-007-40-BLK', '40', 'Đen Hồng',             28, NULL),
    ('SHX-FTB-007', 'SHX-FTB-007-41-WHT', '41', 'Trắng Xanh Neon',      22, NULL),
    ('SHX-FTB-008', 'SHX-FTB-008-40-YEL', '40', 'Vàng Chanh',           19, NULL),
    ('SHX-FTB-008', 'SHX-FTB-008-42-BLU', '42', 'Xanh Dương',           15, NULL),
    ('SHX-CSL-009', 'SHX-CSL-009-41-BRN', '41', 'Nâu Bò',               17, NULL),
    ('SHX-CSL-009', 'SHX-CSL-009-42-BLK', '42', 'Đen Bóng',             20, NULL),
    ('SHX-CSL-010', 'SHX-CSL-010-38-BEG', '38', 'Kem Vintage',          45, NULL),
    ('SHX-CSL-010', 'SHX-CSL-010-41-GRN', '41', 'Xanh Rêu',             38, NULL)
) AS v(product_sku, variant_sku, shoe_size, color, stock, price_override)
JOIN public.products p ON p.sku = v.product_sku
WHERE NOT EXISTS (
    SELECT 1 FROM public.product_variants pv WHERE pv.variant_sku = v.variant_sku
);

/* ============================================================================
   6. CARTS (quan hệ 1-1 với 4 khách hàng)
   ============================================================================ */
INSERT INTO public.carts (user_id)
SELECT u.user_id
FROM public.users u
WHERE u.email IN ('minh.nguyen@gmail.com', 'huong.tran@gmail.com', 'khoa.le@gmail.com', 'anh.pham@gmail.com')
ON CONFLICT (user_id) DO NOTHING;

/* ============================================================================
   7. CART ITEMS (5 dòng, không trùng biến thể trong cùng giỏ)
   ============================================================================ */
INSERT INTO public.cart_items (cart_id, variant_id, quantity)
SELECT c.cart_id, pv.variant_id, v.quantity
FROM (VALUES
    ('minh.nguyen@gmail.com', 'SHX-RUN-001-41-BLK', 1),
    ('minh.nguyen@gmail.com', 'SHX-BSK-005-42-CHI', 2),
    ('huong.tran@gmail.com',  'SHX-SNK-003-39-WHT', 1),
    ('khoa.le@gmail.com',     'SHX-FTB-007-41-WHT', 2),
    ('anh.pham@gmail.com',    'SHX-CSL-010-38-BEG', 1)
) AS v(email, variant_sku, quantity)
JOIN public.users u            ON u.email = v.email
JOIN public.carts c            ON c.user_id = u.user_id
JOIN public.product_variants pv ON pv.variant_sku = v.variant_sku
ON CONFLICT (cart_id, variant_id) DO NOTHING;

/* ============================================================================
   8. ORDERS (4 đơn: 2 High, 1 Medium, 1 Low — khớp tổng tiền với order_details)
   Không có khóa tự nhiên nên kiểm tra (customer_email, total_amount) như bản SQL Server.
   ============================================================================ */
INSERT INTO public.orders (
    customer_name, product_description, priority, status,
    user_id, customer_email, customer_phone, shipping_address, payment_method, total_amount
)
SELECT v.customer_name, v.product_description, v.priority, v.status,
       u.user_id, v.email, v.phone, v.shipping_address, v.payment_method, v.total_amount
FROM (VALUES
    (1, 'Nguyễn Nhật Minh',
     'Air Jordan 1 Retro High OG Chicago (Size 42, Đỏ Trắng Đen Chicago) x2 đôi - Tổng 11.000.000đ. Khách VIP yêu cầu giao gấp hỏa tốc trong ngày trước 17h để kịp làm quà tặng sự kiện, bọc double-box chống móp hộp.',
     'High', 'Confirmed', 'minh.nguyen@gmail.com', '0912345001', '125 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh', 'BANK_TRANSFER', 11000000.00),
    (2, 'Lê Đăng Khoa',
     'Nike LeBron XXI Akoya (Size 42, Kem Ánh Kim) x1 đôi - Tổng 4.800.000đ. Đơn cần hỗ trợ đổi gấp trong ngày kịp giải đấu bóng rổ cuối tuần, ưu tiên xử lý hỏa tốc.',
     'High', 'Pending', 'khoa.le@gmail.com', '0912345003', '42 Bạch Đằng, Quận Hải Châu, Đà Nẵng', 'BANK_TRANSFER', 4800000.00),
    (3, 'Trần Thu Hương',
     'Nike Air Zoom Pegasus 40 (Size 41, Đen Trắng) x1 đôi - Tổng 3.250.000đ. Giao trong giờ hành chính từ 9h-16h tại văn phòng, vui lòng gọi điện trước khi giao 15 phút.',
     'Medium', 'Shipping', 'huong.tran@gmail.com', '0912345002', '88 Cầu Giấy, Quận Cầu Giấy, Hà Nội', 'COD', 3250000.00),
    (4, 'Phạm Ngọc Ánh',
     'Bitis Hunter Street Vintage (Size 38, Kem Vintage) x1 đôi - Tổng 950.000đ. Đơn hàng giao tiêu chuẩn tiết kiệm, không gấp, có thể gửi ở quầy lễ tân chung cư.',
     'Low', 'Completed', 'anh.pham@gmail.com', '0912345004', '19 Đại lộ Hòa Bình, Quận Ninh Kiều, Cần Thơ', 'COD', 950000.00)
) AS v(seq, customer_name, product_description, priority, status, email, phone, shipping_address, payment_method, total_amount)
JOIN public.users u ON u.email = v.email
WHERE NOT EXISTS (
    SELECT 1 FROM public.orders o
    WHERE o.customer_email = v.email AND o.total_amount = v.total_amount
)
ORDER BY v.seq;

/* ============================================================================
   9. ORDER DETAILS (lưu giá tại thời điểm mua — unit_price snapshot)
   ============================================================================ */
INSERT INTO public.order_details (
    order_id, variant_id, product_name_snapshot, shoe_size_snapshot, color_snapshot, unit_price, quantity
)
SELECT o.order_id, pv.variant_id, v.product_name, v.shoe_size, v.color, v.unit_price, v.quantity
FROM (VALUES
    ('minh.nguyen@gmail.com', 11000000.00, 'SHX-BSK-005-42-CHI', 'Air Jordan 1 Retro High OG Chicago', '42', 'Đỏ Trắng Đen Chicago', 5500000.00, 2),
    ('khoa.le@gmail.com',      4800000.00, 'SHX-BSK-006-42-GLD', 'Nike LeBron XXI Akoya',              '42', 'Kem Ánh Kim',          4800000.00, 1),
    ('huong.tran@gmail.com',   3250000.00, 'SHX-RUN-001-41-BLK', 'Nike Air Zoom Pegasus 40',           '41', 'Đen Trắng',            3250000.00, 1),
    ('anh.pham@gmail.com',      950000.00, 'SHX-CSL-010-38-BEG', 'Bitis Hunter Street Vintage',        '38', 'Kem Vintage',           950000.00, 1)
) AS v(email, total_amount, variant_sku, product_name, shoe_size, color, unit_price, quantity)
JOIN LATERAL (
    SELECT o2.order_id FROM public.orders o2
    WHERE o2.customer_email = v.email AND o2.total_amount = v.total_amount
    ORDER BY o2.order_id
    LIMIT 1
) o ON TRUE
JOIN public.product_variants pv ON pv.variant_sku = v.variant_sku
ON CONFLICT (order_id, variant_id) DO NOTHING;

/* ============================================================================
   10. ORDER LOGS (2 bản ghi cho 2 đơn High)
   - Đơn của Minh : COMPLETED (email do OpenAI gpt-4o-mini soạn)
   - Đơn của Khoa : PENDING (chờ BackgroundTasks xử lý — dùng để demo nút Retry)
   ============================================================================ */
INSERT INTO public.order_logs (
    order_id, priority_level, log_status, attempt_count,
    email_source, ai_model_used, email_subject, email_content, error_message
)
SELECT o.order_id, 'High', v.log_status, v.attempt_count,
       v.email_source, 'gpt-4o-mini', v.email_subject, v.email_content, NULL
FROM (VALUES
    ('minh.nguyen@gmail.com', 11000000.00, 'COMPLETED', 1, 'OPENAI',
     '[SHOEX VIP] Xác nhận ưu tiên xử lý & giao hỏa tốc đơn hàng Air Jordan 1 Retro High OG',
     'Xin chào anh Nguyễn Nhật Minh, SHOEX đã ghi nhận đơn hàng ưu tiên cao (High Priority) gồm 02 đôi Air Jordan 1 Retro High OG Chicago (Size 42). Bộ phận kho VIP đã kiểm tra ngoại quan, đóng gói double-box chống móp hộp và bàn giao shipper hỏa tốc để giao tới 125 Nguyễn Huệ, Quận 1 trước 17h hôm nay. Trân trọng cảm ơn anh!'),
    ('khoa.le@gmail.com', 4800000.00, 'PENDING', 0, NULL::VARCHAR, NULL::VARCHAR, NULL::TEXT)
) AS v(email, total_amount, log_status, attempt_count, email_source, email_subject, email_content)
JOIN LATERAL (
    SELECT o2.order_id FROM public.orders o2
    WHERE o2.customer_email = v.email AND o2.total_amount = v.total_amount
    ORDER BY o2.order_id
    LIMIT 1
) o ON TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM public.order_logs ol WHERE ol.order_id = o.order_id
);

COMMIT;

/* ============================================================================
   Kiểm tra nhanh số dòng sau khi nạp (chạy riêng nếu muốn):
   SELECT 'categories' AS t, COUNT(*) FROM public.categories
   UNION ALL SELECT 'users', COUNT(*) FROM public.users
   UNION ALL SELECT 'products', COUNT(*) FROM public.products
   UNION ALL SELECT 'product_images', COUNT(*) FROM public.product_images
   UNION ALL SELECT 'product_variants', COUNT(*) FROM public.product_variants
   UNION ALL SELECT 'carts', COUNT(*) FROM public.carts
   UNION ALL SELECT 'cart_items', COUNT(*) FROM public.cart_items
   UNION ALL SELECT 'orders', COUNT(*) FROM public.orders
   UNION ALL SELECT 'order_details', COUNT(*) FROM public.order_details
   UNION ALL SELECT 'order_logs', COUNT(*) FROM public.order_logs;
   ============================================================================ */
