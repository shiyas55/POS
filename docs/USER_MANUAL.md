# User Manual — Offline POS Pro

## 1. Point of Sale (Register)
- **Layouts**: Switch between **Desktop** (keyboard tiles + quick-pay strip) and **Touch** (category tabs + visual product grid) from the top bar.
- **Scanning & Search (`F3`)**: Switch search modes (`All`, `Barcode`, `SKU`, `Name`). USB barcode scanners act as keyboard-wedge input (`Enter` or `Tab` suffix configurable in Settings).
- **Cart Controls**:
  - Click a line and press `F4` (or double-click) to edit quantity, price, or line discount.
  - `F2`: Invoice discount.
  - `F9`: Hold current sale with a label/table name.
  - `F7`: Transfer / swap with held orders.
  - `F8`: New sale / Void unsaved order.
  - **Cash drawer**: Sends an ESC/POS drawer-kick pulse to the configured receipt printer.
- **Manager Authorization Override**: If a Cashier clicks **Discount**, edits price, **Return items**, or **Void sale**, an inline **Manager authorization** prompt allows an Administrator or Manager to enter credentials to authorize that single operation without signing out the Cashier.

## 2. Payment & Checkout (`F10` / `F12`)
- Supported methods: **Cash**, **Card**, **UPI**, **Bank transfer**, **Gift Card**, **Other**, and **Credit** (requires selecting a customer within credit limit).
- Click **Split payment** to divide the total across up to 10 payment lines.
- Click **Rounds** to round the payable total to the nearest whole unit.
- Use the on-screen keypad or **Exact amount**, then click **Complete payment**. Inventory is deducted atomically only once the sale is committed.

## 3. Products, Categories & Inventory
- **Products**: Add/edit via tabbed form (`Details`, `Price & tax`, `Stock & supplier`, `Comments`, `Image & colour`). Supports **Generate** EAN-13 barcode, **Default quantity** per scan, **Service** toggle, and **Age restriction** verification.
- **CSV & Bulk Stock**: Export or import CSV files (duplicate barcodes roll back safely). Use **Bulk stock** to reconcile multiple items in one atomic transaction.
- **Inventory**: Track live stock, low-stock alerts, cost valuation, single-item adjustments, and full per-product **Stock history**.

## 4. Price Tags & Barcode Printing
- Supports **Code 128**, **EAN-13**, **EAN-8**, **UPC-A**, and **QR Code**.
- Configure Paper size (`A4` or `Roll`), presets (`38×25`, `50×25`, `50×30`, `60×40`, `100×50 mm`, or custom), Top/Bottom/Left/Right margins, row/column gaps, columns, font/barcode sizes, and TSPL/ZPL **Darkness** & **Speed**.
- Save and reload reusable layouts under **Saved layouts**.

## 5. Sales, Returns, Purchases, Customers & Suppliers
- **Sales & returns**: Filter by invoice/customer/cashier, date range, and status (`paid`, `unpaid`, `partially refunded`, `refunded`, `voided`). Reprint receipts, process cumulative partial **Return items**, or **Void sale** with audit reason.
- **Purchases**: Receive stock from suppliers, update product cost, and track unpaid supplier balances.
- **Customers & Suppliers**: Maintain contact details, tax numbers, transaction history, and record credit/balance payments.

## 6. Reports, Expenses, Users & Backups
- **Reports**: View 15 reports including Daily/Weekly/Monthly/Annual sales, Profit report, Tax, Payments, By product/category/cashier, Purchases, Inventory, Low stock, and Expenses; export CSV or Print/Save PDF.
- **Expenses**: Track daily totals, monthly totals, and category totals.
- **Users & Roles**: Assign `Administrator`, `Technician`, `Manager`, or `Cashier`, or customize individual permissions per user.
- **Database Backup**: Automatic daily backups on startup; manual backup and validated SQLite restore (`RESTORE` confirmation + safety backup before overwriting).
