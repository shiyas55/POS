# Reference UI Components

Observed from `reference/screenshots/01-payment-dialog.jpg` through `06-price-tags.jpg`:

## Design System
- **Themes**: Dark theme default (`#202225` / `#2c2f33` panels, `#22a5db` Aronium cyan accent, `#4f9954` green payment action, `#cf393e` red void/delete action) + Light theme (`#eef1f4` / `#fff`).
- **Density**: Compact business-oriented tables, tabular numerals (`font-variant-numeric: tabular-nums`), `1px` crisp borders, zero heavy animations.

## Core Reusable Components
- `AppSidebar` & `NavigationMenu`: Icon-first navigation rail with divider separating Register (`/`) from Management modules.
- `AppHeader`: Breadcrumb, register status indicator, clock, active operator badge, lock button.
- `DataTable`: Sticky header with cyan bottom accent (`#218fb8`), single-click row selection (`#1c9dcc`), right-aligned numeric columns.
- `SearchInput` / `SearchBox`: Instant search with clear button and keyboard focus support.
- `BarcodeInput`: Multi-mode search bar (`All`, `Barcode`, `SKU`, `Name`) with configurable `Enter` or `Tab` scanner suffix handling.
- `ProductCard` & `ProductGrid`: Touch-mode product catalog with category filter tabs, color-coded top border (`3px`), product visual/photo, price, and stock badge.
- `ShoppingCart`: Left-pane cart table (`Product name`, `Quantity`, `Price`, `Amount`), customer selector, sale note, held sales switcher, subtotal/tax/discount/grand total summary.
- `PaymentDialog`: Split-screen checkout matching `01-payment-dialog.jpg` — order summary & customer selector on left; top action bar (`Cancel`, `Discount`, `Rounds`, `Customer`), payment method tiles (`Cash`, `Card`, `UPI`, `Bank transfer`, `Gift Card`, `Credit`, `Other`), split payment lines, numeric keypad, exact amount & change calculation.
- `ProductForm`: Tabbed modal matching `02-new-product-modal.jpg` (`Details`, `Price & tax`, `Stock & supplier`, `Comments`, `Image & colour`), with `Default quantity`, `Service (not using stock)`, `Age restriction`, and EAN-13 `Generate` action.
- `CustomerForm` / `SupplierForm`: Contact details, tax registration number, credit limit, and outstanding balance management.
- `ReceiptPreview`: 58mm / 80mm thermal paper preview with print / PDF export and direct ESC/POS print button.
- `BarcodeLabelPreview`: A4 / Roll live preview matching `06-price-tags.jpg` with saved templates, margins, row/column spacing, barcode types, font/barcode sizing, and darkness/speed options.
- `ConfirmationDialog`, `Notification`, `LoadingState`: Accessible modals (`Escape` close, focus trap), bottom-center status toast, and spinner states.
