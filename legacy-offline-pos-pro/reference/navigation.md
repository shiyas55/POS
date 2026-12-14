# Reference Navigation Architecture

Based on the Aronium Pro reference screenshots (`reference/screenshots/03-management-documents.jpg`, `05-pos-desktop.jpg`) and Offline POS Pro's 16-module specification:

## Window & Shell Structure
- **Default Window**: `1440 x 900` (minimum `1024 x 680`), desktop-first grid shell.
- **Top Window Bar**: `30px` height showing app title, workspace mode, and offline database provider (`SQLite` or `SQL Server`).
- **Collapsible Sidebar (`AppSidebar`)**: `62px` icon-only rail expanding to `205px` with labels.
- **Header (`AppHeader`)**: `65px` height showing section breadcrumb (`Register` / `Management`), active screen title, register badge (`REGISTER 01`), local date/time, active user avatar & role, and Lock/Sign-out button.
- **Status Bar**: `25px` height showing local persistence status, business name, licence state, and app version.

## Primary Modules & Routes
| # | Module | Route | Roles / Permissions |
|---|---|---|---|
| 1 | Point of Sale | `/` | All authenticated users |
| 2 | Dashboard | `/dashboard` | Admin, Manager, Technician, or `view_reports` |
| 3 | Sales & Returns (Documents) | `/sales` | All with `view_sales` (void/refund require permission or manager override) |
| 4 | Products | `/products` | All with `view_products` |
| 5 | Categories | `/categories` | Admin, Manager, Technician, or `edit_products` |
| 6 | Inventory | `/inventory` | Admin, Manager, Technician, or `inventory` |
| 7 | Purchases | `/purchases` | Admin, Manager, or `purchases` |
| 8 | Customers | `/customers` | All with `customers` |
| 9 | Suppliers | `/suppliers` | Admin, Manager, or `purchases` |
| 10 | Barcode / Price Tags | `/barcodes` | All with `print` / `view_products` |
| 11 | Receipts | `/receipts` | All with `view_sales` |
| 12 | Expenses | `/expenses` | Admin, Manager, or `expenses` |
| 13 | Reports | `/reports` | Admin, Manager, Technician, or `view_reports` |
| 14 | Users & Roles | `/users` | Admin, Technician, or `manage_users` |
| 15 | Settings | `/settings` | Admin, Technician, or `configure_settings` |
| 16 | Database Backup | `/backup` | Admin, Manager (backup), Technician (backup/restore) |

## Keyboard Shortcuts (POS Register)
- `F2`: Invoice Discount (or Manager Override prompt)
- `F3`: Focus Product/Barcode Search Input
- `F4`: Edit Selected Item Quantity
- `F7`: Transfer / Move Held Order
- `F8`: New Sale / Void Unsaved Order
- `F9`: Hold / Save Current Sale
- `F10`: Open Payment Dialog
- `F12`: Quick Cash Payment
- `Delete`: Remove Selected Cart Line
