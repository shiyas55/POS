"""Independent Business Settings & Offline License permission gating for advanced ERP integrations."""

from __future__ import annotations

from apps.licensing.verifier import LicenseManagerService

ADVANCED_FEATURES = [
    {"key": "pos", "label": "POS Billing & Sales", "offline": True},
    {"key": "catalog", "label": "Universal Product Engine", "offline": True},
    {"key": "repacking", "label": "Grocery Bulk Repacking & Batches", "offline": True},
    {"key": "purchases", "label": "Purchase Entry & Suppliers", "offline": True},
    {"key": "sales_return", "label": "Sales Returns & Credit Notes", "offline": True},
    {"key": "customers", "label": "Customer Credit & Ledgers", "offline": True},
    {"key": "expenses", "label": "Expense Management", "offline": True},
    {"key": "reports", "label": "Financial, Profit & GST Reports", "offline": True},
    {"key": "label_designer", "label": "Universal Barcode & Sticker Designer", "offline": True},
    {"key": "packing_station", "label": "Automatic Weighing & Packing Station", "offline": True},
    {"key": "scale_integration", "label": "Digital Weighing Scale (USB / RS232)", "offline": True},
    {"key": "mobile_scanner", "label": "Mobile Wi-Fi Barcode Scanner & QR Pairing", "offline": True},
    {"key": "mobile_inventory", "label": "Mobile Inventory Counting & Lookup", "offline": True},
    {"key": "customer_display", "label": "Customer-Facing Secondary Display", "offline": True},
    {"key": "promo_tv_display", "label": "Local Android TV Promotional Display", "offline": True},
    {"key": "restaurant_kds", "label": "Kitchen Display, Waiter Mobile & Digital Tokens", "offline": True},
    {"key": "rfid_garments", "label": "RFID Garment Tagging & Cycle Count", "offline": True},
    {"key": "esl_gateway", "label": "Electronic Shelf Label (ESL) Local Gateway", "offline": True},
    {"key": "rfid_nfc_auth", "label": "Employee RFID / NFC Badge Login", "offline": True},
    {"key": "upi_qr", "label": "UPI QR Generation & Authorized Verification", "offline": True},
    {"key": "smart_inventory", "label": "Reorder, Expiry, Dead Stock & Profit Protection", "offline": True},
    {"key": "ocr_invoice", "label": "Offline OCR Purchase Invoice Entry", "offline": True},
    {"key": "ws_sync", "label": "Real-Time Multi-Terminal WebSocket Sync", "offline": True},
    {"key": "auto_backup", "label": "Automated Scheduled Backups & Integrity Checks", "offline": True},
]

FEATURE_KEYS = {f["key"] for f in ADVANCED_FEATURES}


def _check_license_allows(feature_key: str, lic_status: dict) -> bool:
    if not lic_status.get("active"):
        return False
    modules = lic_status.get("enabled_modules") or []
    if "all" in modules:
        return True
    return feature_key in modules


def get_feature_matrix(profile=None, lic_status: dict | None = None) -> dict[str, dict]:
    """Evaluate every advanced integration against both BusinessProfile toggles and active license."""
    from .services import get_or_create_profile

    prof = profile or get_or_create_profile()
    lic = lic_status or LicenseManagerService().status()
    toggles = (prof.enabled_features or {}).get("integrations", {})

    matrix: dict[str, dict] = {}
    for feat in ADVANCED_FEATURES:
        k = feat["key"]
        setting_on = bool(toggles.get(k, True))
        lic_on = _check_license_allows(k, lic)
        matrix[k] = {
            "key": k,
            "label": feat["label"],
            "offline": feat["offline"],
            "enabled_in_settings": setting_on,
            "allowed_by_license": lic_on,
            "active": setting_on and lic_on,
        }
    return matrix


def is_feature_active(feature_key: str) -> tuple[bool, str]:
    matrix = get_feature_matrix()
    info = matrix.get(feature_key)
    if not info:
        return True, ""
    if not info["allowed_by_license"]:
        return False, f"Feature '{info['label']}' is not enabled in the active offline license."
    if not info["enabled_in_settings"]:
        return False, f"Feature '{info['label']}' is disabled in Business Settings."
    return True, ""
