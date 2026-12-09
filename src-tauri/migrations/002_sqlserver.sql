-- Migration 002 (SQL Server): Granular permissions, Technician role, Aronium product & sales fields
IF COL_LENGTH(N'users', N'custom_permissions') IS NULL
    ALTER TABLE users ADD custom_permissions BIGINT NOT NULL DEFAULT 0;
IF COL_LENGTH(N'products', N'default_quantity') IS NULL
    ALTER TABLE products ADD default_quantity BIGINT NOT NULL DEFAULT 1000;
IF COL_LENGTH(N'products', N'age_restriction') IS NULL
    ALTER TABLE products ADD age_restriction BIGINT NOT NULL DEFAULT 0;
IF COL_LENGTH(N'products', N'comments') IS NULL
    ALTER TABLE products ADD comments NVARCHAR(MAX) NOT NULL DEFAULT '';
IF COL_LENGTH(N'sales', N'rounding') IS NULL
    ALTER TABLE sales ADD rounding BIGINT NOT NULL DEFAULT 0;
IF COL_LENGTH(N'sales', N'void_reason') IS NULL
    ALTER TABLE sales ADD void_reason NVARCHAR(MAX) NOT NULL DEFAULT '';
IF NOT EXISTS (SELECT 1 FROM roles WHERE id=N'technician')
    INSERT INTO roles(id, name) VALUES(N'technician', N'Technician');
IF NOT EXISTS (SELECT 1 FROM schema_version WHERE version=2)
    INSERT INTO schema_version(version) VALUES(2);
