/* ============================================================================
   SHOEX Migration (Supabase PostgreSQL): Ảnh sản phẩm theo phối màu
   - Thêm cột product_images.color (NULL = ảnh chung của sản phẩm).
   - Chạy an toàn nhiều lần (idempotent), không xóa / sửa dữ liệu có sẵn.
   - BẮT BUỘC chạy (Supabase SQL Editor) trước khi deploy phiên bản code có bộ chọn Size / Màu riêng.
   ============================================================================ */
BEGIN;

ALTER TABLE public.product_images ADD COLUMN IF NOT EXISTS color VARCHAR(50) NULL;

CREATE INDEX IF NOT EXISTS ix_product_images_product_color
    ON public.product_images (product_id, color);

COMMIT;
