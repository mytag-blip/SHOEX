/* ============================================================================
   SHOEX Migration (SQL Server - SHOEX_DB): Thanh toán online VNPay
   - Thêm bảng dbo.payment_transactions.
   - Cho phép orders.payment_method = 'VNPAY'.
   - Chạy an toàn nhiều lần (idempotent), không sửa dữ liệu có sẵn.
   ============================================================================ */
USE SHOEX_DB;
GO

IF OBJECT_ID(N'dbo.payment_transactions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.payment_transactions (
        txn_id INT IDENTITY(1,1) NOT NULL,
        order_id INT NOT NULL,
        provider NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_provider DEFAULT N'VNPAY',
        mode NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_mode DEFAULT N'demo',
        txn_ref NVARCHAR(50) NOT NULL,
        amount DECIMAL(12,2) NOT NULL,
        status NVARCHAR(20) NOT NULL CONSTRAINT df_payment_transactions_status DEFAULT N'PENDING',
        bank_code NVARCHAR(30) NULL,
        response_code NVARCHAR(10) NULL,
        provider_txn_no NVARCHAR(50) NULL,
        paid_at DATETIME2(3) NULL,
        created_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_created_at DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2(3) NOT NULL CONSTRAINT df_payment_transactions_updated_at DEFAULT SYSUTCDATETIME(),
        CONSTRAINT pk_payment_transactions PRIMARY KEY (txn_id),
        CONSTRAINT fk_payment_transactions_order_id FOREIGN KEY (order_id)
            REFERENCES dbo.orders(order_id) ON DELETE CASCADE,
        CONSTRAINT uq_payment_transactions_txn_ref UNIQUE (txn_ref),
        CONSTRAINT ck_payment_transactions_status CHECK (status IN (N'PENDING', N'PAID', N'FAILED', N'CANCELLED')),
        CONSTRAINT ck_payment_transactions_mode CHECK (mode IN (N'sandbox', N'demo')),
        CONSTRAINT ck_payment_transactions_amount_positive CHECK (amount > 0)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_payment_transactions_order_id' AND object_id = OBJECT_ID(N'dbo.payment_transactions'))
    CREATE INDEX ix_payment_transactions_order_id ON dbo.payment_transactions(order_id, txn_id DESC);
GO

/* Cho phép phương thức thanh toán online VNPAY (thay ràng buộc cũ COD / BANK_TRANSFER) */
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method'
           AND parent_object_id = OBJECT_ID(N'dbo.orders')
           AND definition NOT LIKE N'%VNPAY%')
    ALTER TABLE dbo.orders DROP CONSTRAINT ck_orders_payment_method;
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_orders_payment_method' AND parent_object_id = OBJECT_ID(N'dbo.orders'))
    ALTER TABLE dbo.orders ADD CONSTRAINT ck_orders_payment_method
        CHECK (payment_method IN (N'COD', N'BANK_TRANSFER', N'VNPAY'));
GO
