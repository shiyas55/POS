# Reference Workflows

## 1. POS Billing (Desktop & Touch)
1. Operator scans a barcode (USB keyboard-wedge ending in `Enter` or `Tab`) or searches by name/SKU (`F3`).
2. Item is added using its configured `Default quantity` (or `1`). Age-restricted products display a visible verification prompt.
3. Operator can adjust quantity (`F4`), apply item/invoice discount (`F2`), edit unit price (with permission or inline Manager Override), add receipt comment, or hold the sale (`F9`) / transfer (`F7`).
4. Pressing `F10` (or quick-pay `F12 Cash` / `Card` / `UPI`) opens Payment.

## 2. Payment & Atomic Checkout
1. Supports single or split payments across `Cash`, `Card`, `UPI`, `Bank transfer`, `Gift Card`, `Other`, and `Credit` (requires customer within credit limit).
2. `Rounds` action adjusts payable total to nearest whole unit (auditable rounding adjustment).
3. Overpayment is permitted only for `Cash` tender (calculates change to return).
4. Checkout runs inside a single serialized database transaction with idempotent `request_id`: inserts `sales`, `sale_items`, `sale_payments`, decrements `products.stock`, writes `stock_movements`, updates customer credit balance if applicable, removes consumed `held_sales`, and logs an audit entry.

## 3. Management • Documents (Sales & Returns)
- Matches `03-management-documents.jpg` & `04-stock-history.jpg`:
  - Master-detail layout: filtered list of sales documents on top, `Document items` breakdown below.
  - Filter by invoice/customer/cashier/product, date range, payment status, and payment method.
  - Actions: `Print / Preview`, `Export CSV`, `Return items` (cumulative partial refunds preserving exact proportional net/tax/cost and restoring inventory), and `Void sale` (authorized cancellation restoring stock and reversing credit without deleting the transaction).

## 4. Purchasing, Inventory & Stock History
- Purchases receive supplier items atomically (`purchases`, `purchase_items`, `stock_movements`, supplier `balance` update, latest cost update).
- Inventory supports single-item adjustments, bulk stock updates, low-stock filtering, valuation, and per-product Stock History (`04-stock-history.jpg`).

## 5. Offline Licensing & Technician Setup
- Uses Textile ERP-compatible `TK1-` Ed25519 signed keys bound to hardware `System ID` (`TERP-KEY-V1:` / `textile-erp-device-v1:`).
- Includes a 30-day offline trial with clock high-water verification.
- `Technician` role provides dedicated support access for hardware, printer, SQL Server / backup / restore, and offline key activation without exposing unrelated business financials if restricted.
