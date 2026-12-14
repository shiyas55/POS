-- Migration 003: Purchase payment method tracking
ALTER TABLE purchases ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Cash';
INSERT OR IGNORE INTO schema_version(version) VALUES(3);
