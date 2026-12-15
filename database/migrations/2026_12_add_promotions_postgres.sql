/* ============================================================================
   SHOEX Migration (PostgreSQL / Supabase): Wishlist, mã giảm giá & flash sale
   - Thêm bảng wishlists, coupons, coupon_redemptions.
   - Thêm cột orders.coupon_code, orders.discount_amount.
   - Nạp 3 mã mẫu (SHOEX10, GIAM200K, FLASH25) nếu chưa có.
   - Chạy an toàn nhiều lần (idempotent).
   Thời gian áp dụng mã (starts_at / ends_at) là giờ Việt Nam, kiểu TIMESTAMP không múi giờ.
   ============================================================================ */
BEGIN;

ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS coupon_code VARCHAR(30);
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS discount_amount NUMERIC(12,2) NOT NULL DEFAULT 0
    CONSTRAINT ck_orders_discount_amount_non_negative CHECK (discount_amount >= 0);

CREATE TABLE IF NOT EXISTS public.wishlists (
    wishlist_id SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES public.users(user_id) ON DELETE CASCADE,
    product_id  INT NOT NULL REFERENCES public.products(product_id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_wishlists_user_product UNIQUE (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS public.coupons (
    coupon_id        SERIAL PRIMARY KEY,
    code             VARCHAR(30)  NOT NULL UNIQUE,
    description      VARCHAR(200) NOT NULL DEFAULT '',
    discount_type    VARCHAR(10)  NOT NULL DEFAULT 'percent' CHECK (discount_type IN ('percent', 'fixed')),
    discount_value   NUMERIC(12,2) NOT NULL CHECK (discount_value > 0),
    max_discount     NUMERIC(12,2),
    min_order_amount NUMERIC(12,2) NOT NULL DEFAULT 0,
    starts_at        TIMESTAMP,
    ends_at          TIMESTAMP,
    usage_limit      INT,
    used_count       INT NOT NULL DEFAULT 0 CHECK (used_count >= 0),
    per_user_limit   INT NOT NULL DEFAULT 1,
    is_flash_sale    BOOLEAN NOT NULL DEFAULT FALSE,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_coupons_window CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at)
);

CREATE TABLE IF NOT EXISTS public.coupon_redemptions (
    redemption_id   SERIAL PRIMARY KEY,
    coupon_id       INT NOT NULL REFERENCES public.coupons(coupon_id) ON DELETE CASCADE,
    user_id         INT NOT NULL REFERENCES public.users(user_id),
    order_id        INT NOT NULL REFERENCES public.orders(order_id) ON DELETE CASCADE,
    discount_amount NUMERIC(12,2) NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_coupon_redemptions_order UNIQUE (order_id)
);
CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_coupon_user ON public.coupon_redemptions(coupon_id, user_id);

INSERT INTO public.coupons (code, description, discount_type, discount_value, max_discount, min_order_amount, usage_limit, per_user_limit)
VALUES ('SHOEX10', 'Giảm 10% cho đơn từ 1 triệu, tối đa 300.000₫', 'percent', 10, 300000, 1000000, 500, 1)
ON CONFLICT (code) DO NOTHING;
INSERT INTO public.coupons (code, description, discount_type, discount_value, min_order_amount, usage_limit, per_user_limit)
VALUES ('GIAM200K', 'Giảm thẳng 200.000₫ cho đơn từ 3 triệu', 'fixed', 200000, 3000000, 200, 1)
ON CONFLICT (code) DO NOTHING;
INSERT INTO public.coupons (code, description, discount_type, discount_value, max_discount, min_order_amount, starts_at, ends_at, usage_limit, per_user_limit, is_flash_sale)
VALUES ('FLASH25', 'Flash sale: giảm 25%, tối đa 500.000₫, số lượng có hạn', 'percent', 25, 500000, 0,
        (NOW() AT TIME ZONE 'Asia/Ho_Chi_Minh') - INTERVAL '1 hour', (NOW() AT TIME ZONE 'Asia/Ho_Chi_Minh') + INTERVAL '3 days', 50, 1, TRUE)
ON CONFLICT (code) DO NOTHING;

COMMIT;
