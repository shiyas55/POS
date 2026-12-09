-- Migration 002: Granular permissions, Technician role, Aronium product & sales fields
ALTER TABLE users ADD COLUMN custom_permissions INTEGER NOT NULL DEFAULT 0;
ALTER TABLE products ADD COLUMN default_quantity INTEGER NOT NULL DEFAULT 1000;
ALTER TABLE products ADD COLUMN age_restriction INTEGER NOT NULL DEFAULT 0;
ALTER TABLE products ADD COLUMN comments TEXT NOT NULL DEFAULT '';
ALTER TABLE sales ADD COLUMN rounding INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN void_reason TEXT NOT NULL DEFAULT '';
INSERT OR IGNORE INTO roles(id, name) VALUES('technician', 'Technician');
INSERT OR IGNORE INTO schema_version(version) VALUES(2);
