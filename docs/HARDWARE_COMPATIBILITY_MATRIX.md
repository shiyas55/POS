# AL POS ERP — Hardware Compatibility & Communication Matrix

> **Verification Policy:** AL POS ERP uses pluggable hardware adapter interfaces (`apps/hardware/adapters.py`, `apps/hardware/scale.py`) with automatic offline fallback. Only protocols tested directly or backed by OS drivers are listed; site verification with physical units should be logged before retail go-live.

| Category | Interface / Protocol | Status | Graceful Fallback When Disconnected |
| :--- | :--- | :--- | :--- |
| **Thermal Receipt Printers (58mm / 80mm)** | Windows Print Spooler (`WindowsSpoolerPrinterAdapter`), ESC/POS TCP/9100 (`NetworkEscPosZplPrinterAdapter`), ESC/POS Serial (`EscPosPayloadBuilder`) | Driver & ESC/POS byte-frame tested (`test_hardware_scale` / adapters) | Renders browser/PDF receipt preview cleanly; never crashes checkout |
| **Barcode Label Printers (30x20 .. 60x40 mm)** | Windows Spooler, ZPL Network (`zpl_network`), TSPL (`tspl_serial`), Printable SVG/PDF | Dynamic EAN-13/Code128 SVG & HTML preview verified | Opens physical-size print preview cleanly |
| **USB Barcode Scanners** | Keyboard-wedge HID (Enter/Tab suffix), Serial COM | Verified via POS & Grocery scan APIs | Manual SKU/name search always active |
| **Mobile Phone Wi-Fi Scanner & Inventory** | Lightweight LAN Web App (`/mobile/`) + QR pairing + Django Channels WebSocket | Tested end-to-end (QR SVG + pairing PIN + WebSocket) | HTTP REST polling fallback if WebSocket blocked |
| **Digital Weighing Scales** | RS232 Serial / USB-CDC (`pyserial`), Toledo 8217, CAS ER, Essae DS, Generic ASCII | ASCII frames (`ST`/`US`/`OL`, `g -> kg`), stability & tare tested | Automatically enables manual weight & quick-weight buttons |
| **RFID Garment Readers & NFC Employee Login** | Keyboard-wedge / Serial Hex EPC (`StandardHexRfidAdapter`) | EPC normalization, binding, cycle lookup & NFC UID login tested | Standard SKU scan & username/password login remain available |
| **Electronic Shelf Labels (ESL)** | Local HTTP LAN Gateway (`LocalHttpEslGatewayAdapter`) | Offline gateway queue fallback verified (`queued_offline`) | Queues price updates locally without blocking billing |
| **Customer, KDS, Token & Android TV Displays** | Browser/WebView over LAN + Django Channels WebSockets (`/display/*`) | WebSocket + HTTP snapshot views tested | 4s HTTP polling fallback automatically runs if WS closes |
| **Offline Invoice OCR** | Local `rapidocr-onnxruntime` / `tesseract` CLI + structured parser fallback | Structured extraction & mandatory manual verification tested | Direct text/manual line entry before stock posting |
