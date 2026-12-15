/* ============================================================================
   SHOEX Migration (PostgreSQL / Supabase): Phân quyền nhân viên & nhật ký thao tác
   - users.role chấp nhận thêm 'staff_warehouse' (kho) và 'staff_support' (CSKH).
   - Thêm bảng admin_audit_logs.
   - Chạy an toàn nhiều lần (idempotent).
   ============================================================================ */
BEGIN;

ALTER TABLE public.users DROP CONSTRAINT IF EXISTS ck_users_role;
ALTER TABLE public.users ADD CONSTRAINT ck_users_role
    CHECK (role IN ('customer', 'admin', 'staff_warehouse', 'staff_support'));

CREATE TABLE IF NOT EXISTS public.admin_audit_logs (
    audit_id    SERIAL PRIMARY KEY,
    user_id     INT REFERENCES public.users(user_id) ON DELETE SET NULL,
    user_email  VARCHAR(150) NOT NULL DEFAULT '',
    role        VARCHAR(20)  NOT NULL DEFAULT '',
    method      VARCHAR(10)  NOT NULL,
    path        VARCHAR(300) NOT NULL,
    entity      VARCHAR(40),
    entity_id   VARCHAR(40),
    action      VARCHAR(40),
    outcome     VARCHAR(20)  NOT NULL CHECK (outcome IN ('success', 'error', 'denied')),
    status_code INT NOT NULL,
    detail      VARCHAR(500),
    ip_address  VARCHAR(45),
    created_at  TIMESTAMP NOT NULL DEFAULT (NOW() AT TIME ZONE 'Asia/Ho_Chi_Minh')
);
CREATE INDEX IF NOT EXISTS ix_admin_audit_logs_user_email ON public.admin_audit_logs(user_email);

COMMIT;
