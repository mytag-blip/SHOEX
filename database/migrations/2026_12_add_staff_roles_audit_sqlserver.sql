/* ============================================================================
   SHOEX Migration (SQL Server - SHOEX_DB): Phân quyền nhân viên & nhật ký thao tác
   - users.role chấp nhận thêm 'staff_warehouse' (kho) và 'staff_support' (CSKH).
   - Thêm bảng dbo.admin_audit_logs.
   - Chạy an toàn nhiều lần (idempotent), không sửa dữ liệu có sẵn.
   ============================================================================ */
USE SHOEX_DB;
GO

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
