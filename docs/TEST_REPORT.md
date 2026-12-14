# AL POS ERP — Automated & Integration Test Report

## Executed Automated Checks (Latest Run)
- **Command**: `.venv/bin/pytest -v`
- **Result**: **28 passed, 1 skipped** in `7.20s`
- **Django Check**: `AL_POS_DATA_DIR=/tmp/al_pos_dbchk3 .venv/bin/python al_pos_erp/manage.py check` → `System check identified no issues (0 silenced).`
- **Frontend JS Validation**: `node --check al_pos_erp/apps/pos_ui/static/pos_ui/app.js` → exited `0`.

## Passing Test Coverage
1. **Offline Ed25519 Licensing & Security** (`tests/test_licensing.py`, 4 passed):
   - Encrypted developer vault creation/unlock/passphrase rotation (`PBKDF2-HMAC-SHA256` + `AES-256-GCM`), rejecting tampered keys and mismatched Machine IDs.
   - Backward compatibility verified for legacy Textile ERP `TK1-` signed keys.
   - Expired license enforces HTTP `403 license_read_only` on mutating writes while preserving read access and verified backups.
2. **Feature & License Gating** (`tests/test_integrations_hub.py::test_feature_gating_settings_and_license_permissions`, passed):
   - Verified disabling `upi_qr` in Business Settings blocks `/api/sales/upi-qr/` with HTTP `403` without affecting core billing/catalog.
   - Verified license restriction omitting `rfid_garments` overrides Business Settings and blocks `/api/hardware/rfid/` cleanly.
3. **Grocery Universal Weight Engine, Labels & Repacking** (`tests/test_grocery_weight_engine.py`, 3 passed):
   - Single product + common barcode (`requires_weight_prompt: true`), fixed-weight pack barcode, variable-weight EAN-13 (`21...`), price-embedded EAN-13 (`22...`), bad check-digit/zero-weight rejection, tare/net subtraction, `g -> kg` / `ml -> l` conversion, duplicate `request_id` idempotency, split-line cumulative negative-stock rollback, bulk-to-packaged repacking + reversal, and dynamic SVG label round-trip scanning.
4. **Weighing Scale & Hardware Integration** (`tests/test_hardware_scale.py`, 2 passed):
   - RS232/Toledo/CAS/Essae ASCII parsing, gram-to-kg normalization, overload/negative frame rejection, consecutive stability detection, tare/net calculation, missing COM port graceful manual fallback, and PLU CSV sync payload generation.
5. **Channels WebSocket, QR Pairing, UPI, RFID, ESL, KDS & OCR** (`tests/test_integrations_hub.py`, 4 passed):
   - `WebsocketCommunicator` ASGI tests verifying rejection of unauthenticated terminal streams (`4003`), paired token WebSocket messaging, QR SVG pairing, mobile LAN scan push, `/mobile/`, `/display/customer|tv|kds|tokens/` page rendering, UPI QR + UTR verification, Profit Protection floor enforcement, RFID garment EPC lookup, NFC employee tap login, ESL `queued_offline` gateway fallback, restaurant KOT/Token half-portion recipe BOM deduction without duplicates, smart reorder/expiry alerts, and offline OCR purchase draft + manual verification.
6. **Core ERP, Multi-DB Engines, Decimal/GST, Backups & Legacy Migration** (`tests/test_database_engines.py`, `tests/test_decimal_and_tax.py`, `tests/test_business_modes.py`, `tests/test_universal_products.py`, `tests/test_auth_and_backup.py`, `tests/test_ui_and_server.py`, `tests/test_purchase_and_returns.py`, `tests/test_single_exe_parity.py`):
   - Multi-database engine support & auto-setup validation (`PostgreSQL` [Recommended], `Microsoft SQL Server / MSSQL`, `MySQL / MariaDB`, `SQLite`), password redaction, SQL identifier sanitization, portable `db_dump.json` inside SHA-256 backups, exact `Decimal` money/qty & CGST/SGST/IGST math, all 10 business mode presets switching non-destructively, Malayalam/English translations, custom unit conversions, immutable `PriceHistory`, GST purchase vouchers + freight + supplier balances + sales returns, selective bought-feature bundle gating on activation (`core_pos` vs `enterprise_all`), Customers & credit payment, Expenses aggregation, Sale Void stock restoration, Net Profit & GST reports, Shop Logo persistence, full legacy `Offline POS Pro` SQLite `pos.db` import, password hashing, RBAC, and live Waitress HTTP `/api/core/bootstrap/`.

## Skipped / Pending Hardware & Windows Execution
- **Skipped locally**: `tests/test_qt_smoke.py::test_al_license_manager_gui_and_launcher_imports` skipped because `PySide6-WebEngine` wheel download was interrupted by network connectivity inside `.venv`.
- **Requires Windows Runner / Target Machine**: PyInstaller (`al_pos_erp.spec`, `al_license_manager.spec`), Inno Setup 6 (`AL_POS_ERP_Setup.iss`), clean Windows 10/11 install tests, and site certification against physical ESC/POS, TSPL/ZPL, UHF RFID, ESL, and RS232 scale hardware.
