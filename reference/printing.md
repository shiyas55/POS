# Reference Printing Architecture

## 1. Windows Native Spooler Integration
- Implemented in Rust (`src-tauri/src/printing/windows.rs`) using `winspool.drv` (`OpenPrinterW`, `StartDocPrinterW`, `StartPagePrinter`, `WritePrinter` with `RAW` datatype, `EndPagePrinter`, `EndDocPrinter`, `ClosePrinter`).
- Installed Windows printers are discovered via PowerShell `Get-Printer` (`Name`, `DriverName`, `PortName`).
- Cross-platform / non-Windows fallback: full `window.print()` print preview and Save-as-PDF stylesheets (`@media print`).

## 2. Thermal Receipt Printing (ESC/POS)
- Supports **58 mm** and **80 mm** paper widths.
- Sends `ESC @` (`0x1B 0x40`) init, sanitized ASCII lines, feed, `GS V 0` (`0x1D 0x56 0x00`) full cut, and optional cash drawer pulse `ESC p 0 25 250` (`0x1B 0x70 0x00 0x19 0xFA`).
- Dedicated `open_drawer` backend command enables the POS `Cash drawer` action button directly.

## 3. Barcode Label Printing (TSPL & ZPL + Sheet PDF)
- Supports **Code 128**, **EAN-13**, **EAN-8**, **UPC-A**, and **QR Code** in live preview (`JsBarcode` + `qrcode`).
- Label presets: `38 x 25 mm`, `50 x 25 mm`, `50 x 30 mm`, `60 x 40 mm`, `100 x 50 mm`, and `Custom`.
- Controls matching `06-price-tags.jpg`:
  - Paper size (`A4` sheet vs `Roll` thermal), page width/height, Top/Left/Right/Bottom margins, row & column gaps, column count, font size, barcode height, barcode width, printer darkness/density, and print speed.
  - Display toggles: Business name, Product name, Price, Tax-inclusive price indicator, SKU, Barcode, Borders.
  - Saved custom layouts persisted in `barcode_templates`.
- Direct thermal drivers:
  - **TSPL** (Xprinter, TSC, TVS): `SIZE`, `GAP`, `DENSITY`, `SPEED`, `DIRECTION 1`, `CLS`, `TEXT`, `BARCODE`, `PRINT`.
  - **ZPL** (Zebra): `^XA`, `^MD` (darkness), `^PR` (speed), `^PW`, `^LL`, `^BY` (barcode width), `^BCN` (Code 128), `^FD`, `^PQ`, `^XZ`.
