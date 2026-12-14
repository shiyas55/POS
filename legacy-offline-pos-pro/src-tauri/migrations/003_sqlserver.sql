-- Migration 003 (SQL Server): Purchase payment method tracking
IF COL_LENGTH(N'purchases', N'payment_method') IS NULL
    ALTER TABLE purchases ADD payment_method NVARCHAR(255) NOT NULL DEFAULT 'Cash';
IF NOT EXISTS (SELECT 1 FROM schema_version WHERE version=3)
    INSERT INTO schema_version(version) VALUES(3);
