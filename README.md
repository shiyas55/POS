# Offline POS Pro

**Offline POS Pro** is a 100% offline, single-computer Windows Point of Sale (POS) desktop application inspired by Aronium Pro, built with **React 19**, **Vite**, **TypeScript**, **Tauri 2**, **Rust**, **SQLite**, and optional **Microsoft SQL Server Express**.

## Key Capabilities
- **Dual POS Layouts**: Instant toggle between **Desktop (keyboard-first)** and **Touch (category & product tile grid)** modes.
- **Barcode & Scanner Support**: USB keyboard-wedge scanners (`Enter` or `Tab` suffix), search by name/SKU/barcode, EAN-13 generation, Code 128 / EAN-13 / EAN-8 / UPC-A / QR preview and printing.
- **Checkout & Payments**: Cash, Card, UPI, Bank transfer, Gift Card, Credit (customer limit checked), Other, Split payments, Rounds adjustment, keypad, exact amount, and change calculation inside atomic DB transactions.
- **Security & Roles**: Argon2id password hashing, 4 roles (`Administrator`, `Technician`, `Manager`, `Cashier`), granular per-user permissions, and inline Manager Authorization Override (`authorize`) for discounts, price edits, returns, and voids.
- **Textile ERP-Compatible Offline Licensing**: Ed25519 `TK1-` key verification (`TERP-KEY-V1` / `textile-erp-device-v1`) bound to local hardware `System ID`, plus 30-day offline evaluation trial.
- **Thermal & Label Printing**: Direct Windows spooler (`winspool.drv`) ESC/POS receipt printing (`58 mm` / `80 mm`), cash drawer kick (`open_drawer`), TSPL & ZPL barcode label printing with darkness/speed/gap/width controls, saved label layouts, and PDF print preview.
- **Inventory, Purchasing, Contacts & Accounting**: Stock movements audit trail, bulk stock updates, supplier purchases, customer credit/payments, supplier balances, operating expenses (daily/monthly/category totals), and 15 built-in reports with CSV & PDF export.
- **Backup & Windows Installer**: Daily automatic startup backups, integrity-checked SQLite restore, and an NSIS Windows installer (`Offline_POS_Pro_1.0.0_x64-setup.exe`) that silently installs and configures SQL Server Express (`OFFLINEPOS`).

## Project Structure
- `src/` — React 19 + TypeScript UI (`components/`, `context/`, `hooks/`, `layouts/`, `modules/`, `pages/`, `services/`, `utils/`, `styles/`)
- `src-tauri/` — Tauri 2 + Rust backend (`commands` via `App::call`, `database/`, `printing/`, `security/`, `migrations/`)
- `installer/` — Windows NSIS wrapper (`full-setup.nsi`, `setup-sqlserver.ps1`, `vendor-manifest.json`)
- `reference/` — Aronium Pro UI & workflow reference documentation and screenshots
- `docs/` — Installation guide, user manual, testing guide, and UI verification screenshots
- `tests/` — Playwright end-to-end UI workflow suite

## Development Commands
```bash
npm install
npm run build        # TypeScript check + Vite production bundle
npm run dev          # Start local Rust backend bridge + Vite UI (http://127.0.0.1:1420)
npm run test:core    # Run Rust backend unit & integration tests
npm run test:ui      # Run Playwright end-to-end UI tests
```

## Windows Installer Build (on Windows 10/11)
```powershell
./scripts/build-windows.ps1 -IncludeSqlServer
```
Output installer path: `src-tauri/target/release/bundle/Offline_POS_Pro_1.0.0_x64-setup.exe`.

See [Installation Guide](docs/INSTALLATION.md), [User Manual](docs/USER_MANUAL.md), and [Testing Documentation](docs/TESTING.md).
