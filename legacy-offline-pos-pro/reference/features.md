# Aronium Pro & Master Prompt Feature Parity

| Area | Feature | Status / Notes |
|---|---|---|
| POS UI | Desktop keyboard mode + Touch product-grid mode | Implemented with instant toggle & persisted default |
| POS UI | Search modes (All, Barcode, SKU, Name) + USB scanner Enter/Tab | Implemented |
| POS UI | Hold/Resume (`F9`), Transfer (`F7`), Void (`F8`), Comment, Cash drawer | Implemented |
| POS UI | Manager PIN/password override for restricted actions | Implemented (`authorize` backend command) |
| Payment | Cash, Card, UPI, Bank transfer, Gift Card, Credit, Other, Split | Implemented with keypad, exact, change, Rounds |
| Products | Details, Price & tax, Stock & supplier, Comments, Image & colour | Implemented + Default qty, Age restriction, EAN-13 gen |
| Products | CSV import/export, Bulk stock update, Safe delete / archive | Implemented |
| Barcodes | Code 128, EAN-13, EAN-8, UPC-A, QR + Presets + Custom templates | Implemented + TSPL/ZPL darkness, speed, bar width |
| Inventory | Live stock, Adjustments, Movement history, Valuation, Negative stock | Implemented |
| Purchases | Atomic PO creation, supplier balance, cost update, payments | Implemented |
| Contacts | Customers (credit limit, balance, history, payments) & Suppliers | Implemented |
| Sales | Filterable Documents view, item breakdown, reprint, partial refund, void | Implemented |
| Reports | Daily, Weekly, Monthly, Annual, Product, Category, Cashier, Profit, Tax, Payments, Purchases, Inventory, Low-stock, Expenses | Implemented + CSV & PDF print |
| Expenses | Record expenses + Daily, Monthly, and Category totals | Implemented |
| Users | Admin, Manager, Cashier, Technician + Granular per-user permissions | Implemented with Argon2id & Rust command enforcement |
| Licensing | Textile ERP `TK1-` Ed25519 offline key activation + 30-day trial | Implemented |
| Database | SQLite (WAL) + SQL Server Express (`OFFLINEPOS` auto-install) | Implemented + Auto daily backup & validated restore |
