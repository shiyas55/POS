# AL POS ERP — Stage 1 Architecture & Module Overview

**AL POS ERP** is a modular-monolith offline desktop ERP built with **Python 3.14**, **Django 6 / Django REST Framework**, **PySide6 + Qt WebEngine**, **SQLite** (single-PC default with WAL mode + foreign keys) and **PostgreSQL** (optional multi-terminal LAN mode).

## Legacy Preservation
- The completed **Offline POS Pro v1.0.0** (React + TypeScript + Tauri 2 + Rust + SQLite/SQL Server) codebase is preserved in [`legacy-offline-pos-pro/`](../legacy-offline-pos-pro/) and at git tag `v1.0.0`.
- An automatic non-destructive SQLite importer (`apps.core.services.import_legacy_pos_db`) can migrate categories and products from an existing `%APPDATA%\com.offlinepos.pro\pos.db` without altering the legacy database file.

## Repository Layout
```
al_pos_erp/
  manage.py
  config/                     # Django settings (SQLite + PostgreSQL), URLs, WSGI
  apps/
    core/                     # Auth & RBAC, BusinessMode presets (10 industries), Decimal/GST math, EN/ML i18n, AuditLog, SHA-256 backups
    licensing/                # Offline Ed25519 verification (AL1-/.alposlic + legacy TK1-/.terplic), fingerprint, anti-rollback & read-only lock
    catalog/                  # Universal Product Engine (11 types, 12+ units, variants, multi-barcodes, customer prices, PriceHistory)
    pos_ui/                   # Compact desktop ERP interface (Light/Dark, EN/ML, Setup Wizard, Login, Dashboard, Catalog, Licensing, Backup)
  desktop/
    launcher.py               # Embedded Waitress HTTP server (127.0.0.1) + maximized PySide6 QWebEngineView + F11 fullscreen

al_license_manager/           # Separate developer-only licensing tool (PySide6 GUI + CLI)
  keystore.py                 # PBKDF2-HMAC-SHA256 (600k iter) + AES-256-GCM encrypted Ed25519 vault at rest
  signer.py                   # Signs AL1- tokens and .alposlic files, supports renewals & machine transfers
  history.py                  # Persistent issued license history log
  gui.py                      # Developer desktop application
  cli.py                      # Headless CLI authority tool
```

## Stage Roadmap
- **Stage 1 (Completed)**: Core modular monolith, 10 dynamic Business Mode presets, Universal Product Engine (Decimal math, 11 types, unit conversions, variants, multi-barcodes, customer pricing, price history), Offline Licensing + AL License Manager, Light/Dark UI, EN/ML localization, verified backups, and PySide6 desktop shell.
- **Stage 2**: Full POS Billing, Split Payments, Hold/Resume, Thermal/A4 Printing Engine, Custom Barcode & Label Designer.
- **Stage 3**: Grocery Bulk-to-Packet Repacking Engine, Variable/Price-Embedded Barcodes, Expiry/Batch Ledgers.
- **Stage 4**: Restaurant Table/Floor Management, KOT Routing, Modifiers & Recipe BOM Deduction.
- **Stage 5**: Purchases, Credit Ledgers, Accounting Cashbook, GST Reports & Multi-terminal LAN PostgreSQL Hardening.
- **Stage 6**: Windows PyInstaller + Inno Setup Packaging, Clean Win10/11 & Hardware Matrix Verification.
