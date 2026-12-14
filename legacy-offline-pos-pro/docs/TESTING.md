# Testing Documentation — Offline POS Pro

## Automated Test Suites

### 1. Rust Core & Database Suite (`src-tauri/tests/core.rs`)
Run with:
```bash
npm run test:core
# On macOS when multiple Xcode/CLT SDKs exist:
SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk cargo test --manifest-path src-tauri/Cargo.toml
```

Covers:
1. `fresh_setup_auth_and_permissions` — First-run setup lock, Argon2id password hashing, role enforcement, disabled-user session rejection.
2. `cash_split_payment_idempotency_and_stock` — Split Cash + Card checkout, change calculation, `request_id` idempotency, atomic stock decrement.
3. `failed_sale_rolls_back_all_lines_and_finances` — Transaction rollback on insufficient stock, card overpayment, or underpayment.
4. `refunds_are_cumulative_atomic_and_cannot_over_return` — Cumulative partial returns preserving exact net/tax/cost and stock restoration.
5. `supplier_purchase_and_credit_payment` — Purchase receipt, supplier balance, customer credit sale, partial credit return, settlement.
6. `holds_import_constraints_backup_restore_and_restart` — Hold/resume sales, SQLite backup, integrity-checked restore, session invalidation, persistent restart.
7. `duplicate_barcodes_rollback_import` — Atomic CSV import rollback on duplicate barcode constraint.
8. `integer_money_and_printer_validation` — Fixed-point minor-unit rounding, tax extraction, ESC/POS control byte rejection, TSPL output.
9. `textile_activation_compatible_signature_and_device_binding` — `TK1-` Ed25519 signature verification and hardware ID binding.
10. `technician_role_custom_permissions_override_and_void_sale` — Technician access, custom per-user permissions, manager `authorize` override token, `void_sale` stock restoration, `bulk_stock`, and safe `delete_product`.
11. `drawer_and_label_template_commands` — Cash drawer ESC/POS pulse, ZPL darkness/speed/bar-width generation, and `barcode_templates` persistence.

### 2. End-to-End Playwright UI Suite (`tests/workflows.spec.ts`)
Run with:
```bash
npm run test:ui
```
Covers fresh setup/login, Desktop SKU/barcode search (`Enter`), `F4` quantity modal, `F10` split payment checkout, persisted receipt verification, partial item return, Touch layout grid & `F9` held sales, all 16 navigation screens, product creation + EAN-13 barcode generation, label preview, inventory adjustment, supplier purchase, tax report, backup creation, responsive `1024x768` viewport, and light/dark themes.

### 3. Windows Hardware & Installer Verification Checklist
To verify physical hardware and packaging on Windows 10/11:
- Run `Offline_POS_Pro_1.0.0_x64-setup.exe` on a clean 64-bit Windows machine and verify `MSSQL$OFFLINEPOS` service starts on `127.0.0.1:14335`.
- Test **Settings → Printing → Detect Windows printers** with an installed 58 mm / 80 mm ESC/POS receipt printer and a TSPL/ZPL label printer (`Print test receipt`, **Cash drawer**, and **Direct thermal print**).
- Scan an EAN-13 label printed from **Price tags** with a USB barcode scanner in both `Enter` and `Tab` suffix modes.
