"""Offline Ed25519 license creation, renewal, transfer, and inspection for AL POS ERP."""

from __future__ import annotations

import base64
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .keystore import VaultError, format_machine_id, normalize_machine_id

TOKEN_PREFIX = "AL1-"
SIGNATURE_DOMAIN = b"AL-POS-ERP-LIC-V1:"
FILE_FORMAT = "al-pos-erp-license-v1"

LICENSE_PLANS = {
    "demo": {"label": "Demo (14 Days)", "days": 14},
    "monthly": {"label": "Monthly (30 Days)", "days": 30},
    "annual": {"label": "Annual (365 Days)", "days": 365},
    "multi_year": {"label": "Multi-Year (1095 Days / 3 Years)", "days": 1095},
    "lifetime": {"label": "Lifetime (No Expiry)", "days": None},
    "custom": {"label": "Custom Duration", "days": 90},
}

ALL_BUSINESS_MODES = (
    "grocery",
    "textiles",
    "general_retail",
    "restaurant",
    "bakery",
    "electronics",
    "hardware",
    "wholesale",
    "stationery",
    "custom",
)

ALL_MODULES = (
    "pos",
    "catalog",
    "repacking",
    "textile",
    "restaurant",
    "purchases",
    "sales_return",
    "inventory",
    "customers",
    "suppliers",
    "expenses",
    "accounts",
    "reports",
    "barcode",
    "hardware",
    "backup",
    "multi_terminal",
    "label_designer",
    "packing_station",
    "scale_integration",
    "mobile_scanner",
    "mobile_inventory",
    "customer_display",
    "promo_tv_display",
    "restaurant_kds",
    "rfid_garments",
    "esl_gateway",
    "rfid_nfc_auth",
    "upi_qr",
    "smart_inventory",
    "ocr_invoice",
    "ws_sync",
    "auto_backup",
)

FEATURE_BUNDLES = {
    "core_pos": {
        "label": "Core Retail POS",
        "modes": ["general_retail", "stationery", "electronics", "hardware"],
        "modules": ["pos", "catalog", "purchases", "sales_return", "inventory", "customers", "suppliers", "expenses", "reports", "barcode", "backup"],
    },
    "grocery_pro": {
        "label": "Grocery + Scale + Repacking",
        "modes": ["grocery", "bakery", "general_retail"],
        "modules": [
            "pos", "catalog", "repacking", "purchases", "sales_return", "inventory",
            "customers", "suppliers", "expenses", "reports", "barcode", "hardware", "backup",
            "label_designer", "packing_station", "scale_integration", "upi_qr", "smart_inventory",
        ],
    },
    "textile_pro": {
        "label": "Textile + RFID + Labels",
        "modes": ["textiles", "general_retail", "wholesale"],
        "modules": [
            "pos", "catalog", "textile", "purchases", "sales_return", "inventory",
            "customers", "suppliers", "expenses", "reports", "barcode", "hardware", "backup",
            "label_designer", "rfid_garments", "upi_qr", "smart_inventory",
        ],
    },
    "restaurant_pro": {
        "label": "Restaurant + KDS + Tokens",
        "modes": ["restaurant", "bakery"],
        "modules": [
            "pos", "catalog", "restaurant", "restaurant_kds", "purchases", "inventory",
            "expenses", "reports", "hardware", "backup", "customer_display", "upi_qr", "ws_sync",
        ],
    },
    "enterprise_all": {
        "label": "Full Enterprise (All Features)",
        "modes": ["all"],
        "modules": list(ALL_MODULES),
    },
}


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64u_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


def canonical_payload_bytes(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def generate_license_id(now: Optional[datetime] = None) -> str:
    ts = (now or datetime.now(timezone.utc)).strftime("%Y%m%d")
    suffix = secrets.token_hex(4).upper()
    return f"AL-{ts}-{suffix}"


def sign_license(
    private_key: Ed25519PrivateKey,
    *,
    machine_id: str,
    customer_name: str,
    plan: str = "annual",
    valid_days: Optional[int] = None,
    customer_phone: str = "",
    customer_email: str = "",
    shop_code: str = "",
    allowed_modes: Optional[Iterable[str]] = None,
    enabled_modules: Optional[Iterable[str]] = None,
    terminal_limit: int = 1,
    license_id: Optional[str] = None,
    activation_dt: Optional[datetime] = None,
    transfer_count: int = 0,
    replaces_license_id: Optional[str] = None,
    notes: str = "",
) -> dict:
    """Create and Ed25519-sign a license key (AL1-...) and .alposlic document."""
    if plan not in LICENSE_PLANS:
        raise VaultError(f"Unsupported license plan '{plan}'.")
    if not (customer_name or "").strip():
        raise VaultError("Customer / shop name is required.")
    if terminal_limit < 1 or terminal_limit > 500:
        raise VaultError("Terminal limit must be between 1 and 500.")

    norm_machine = normalize_machine_id(machine_id)
    now_dt = (activation_dt or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)

    if plan == "lifetime":
        resolved_days = None
    else:
        default_days = LICENSE_PLANS[plan]["days"]
        resolved_days = int(valid_days if valid_days is not None else default_days)
        if resolved_days < 1 or resolved_days > 3650:
            raise VaultError("License duration must be between 1 and 3650 days.")

    expires_dt = None if resolved_days is None else now_dt + timedelta(days=resolved_days)

    modes_list = list(dict.fromkeys(allowed_modes or ["all"]))
    for m in modes_list:
        if m != "all" and m not in ALL_BUSINESS_MODES:
            raise VaultError(f"Unknown business mode '{m}'.")

    modules_list = list(dict.fromkeys(enabled_modules or ALL_MODULES))
    for mod in modules_list:
        if mod not in ALL_MODULES:
            raise VaultError(f"Unknown module '{mod}'.")

    payload = {
        "v": 1,
        "license_id": license_id or generate_license_id(now_dt),
        "plan": plan,
        "issued_at": int(now_dt.timestamp()),
        "activation_date": now_dt.strftime("%Y-%m-%d"),
        "expiry_date": expires_dt.strftime("%Y-%m-%d") if expires_dt else None,
        "expires_at": int(expires_dt.timestamp()) if expires_dt else None,
        "machine_id": norm_machine,
        "customer": {
            "name": customer_name.strip(),
            "phone": (customer_phone or "").strip(),
            "email": (customer_email or "").strip(),
            "shop_code": (shop_code or "").strip(),
        },
        "allowed_modes": modes_list,
        "enabled_modules": modules_list,
        "terminal_limit": int(terminal_limit),
        "transfer_count": int(transfer_count),
        "replaces_license_id": replaces_license_id,
        "notes": (notes or "").strip(),
    }

    payload_bytes = canonical_payload_bytes(payload)
    signature = private_key.sign(SIGNATURE_DOMAIN + payload_bytes)
    token = TOKEN_PREFIX + _b64u_encode(payload_bytes + signature)

    license_document = {
        "format": FILE_FORMAT,
        "license_id": payload["license_id"],
        "activation_key": token,
        "payload": payload,
        "signature": _b64u_encode(signature),
        "customer": payload["customer"]["name"],
        "machine_id": format_machine_id(norm_machine),
    }
    return {
        "activation_key": token,
        "license_document": license_document,
        "payload": payload,
        "signature": _b64u_encode(signature),
    }


def renew_license(
    private_key: Ed25519PrivateKey,
    previous_payload: dict,
    *,
    plan: str = "annual",
    valid_days: Optional[int] = None,
    terminal_limit: Optional[int] = None,
    allowed_modes: Optional[Iterable[str]] = None,
    enabled_modules: Optional[Iterable[str]] = None,
    notes: str = "",
) -> dict:
    """Issue a renewal linked to an earlier license ID while preserving machine & customer."""
    customer = previous_payload.get("customer", {})
    return sign_license(
        private_key,
        machine_id=previous_payload["machine_id"],
        customer_name=customer.get("name", ""),
        customer_phone=customer.get("phone", ""),
        customer_email=customer.get("email", ""),
        shop_code=customer.get("shop_code", ""),
        plan=plan,
        valid_days=valid_days,
        allowed_modes=allowed_modes or previous_payload.get("allowed_modes"),
        enabled_modules=enabled_modules or previous_payload.get("enabled_modules"),
        terminal_limit=terminal_limit or int(previous_payload.get("terminal_limit", 1)),
        transfer_count=int(previous_payload.get("transfer_count", 0)),
        replaces_license_id=previous_payload.get("license_id"),
        notes=notes or f"Renewal of {previous_payload.get('license_id')}",
    )


def transfer_license(
    private_key: Ed25519PrivateKey,
    previous_payload: dict,
    *,
    new_machine_id: str,
    plan: Optional[str] = None,
    valid_days: Optional[int] = None,
    notes: str = "",
) -> dict:
    """Transfer a customer license to a replacement machine fingerprint."""
    customer = previous_payload.get("customer", {})
    prev_expires = previous_payload.get("expires_at")
    resolved_plan = plan or previous_payload.get("plan", "custom")
    if resolved_plan != "lifetime" and valid_days is None:
        if prev_expires:
            remaining_sec = max(86400, int(prev_expires) - int(datetime.now(timezone.utc).timestamp()))
            valid_days = max(1, (remaining_sec + 86399) // 86400)
            resolved_plan = "custom"
        else:
            valid_days = LICENSE_PLANS.get(resolved_plan, {}).get("days") or 365

    return sign_license(
        private_key,
        machine_id=new_machine_id,
        customer_name=customer.get("name", ""),
        customer_phone=customer.get("phone", ""),
        customer_email=customer.get("email", ""),
        shop_code=customer.get("shop_code", ""),
        plan=resolved_plan,
        valid_days=valid_days,
        allowed_modes=previous_payload.get("allowed_modes"),
        enabled_modules=previous_payload.get("enabled_modules"),
        terminal_limit=int(previous_payload.get("terminal_limit", 1)),
        transfer_count=int(previous_payload.get("transfer_count", 0)) + 1,
        replaces_license_id=previous_payload.get("license_id"),
        notes=notes or f"Machine transfer from {previous_payload.get('license_id')}",
    )


def decode_and_verify(raw_input: str, public_key_pem: str) -> dict:
    """Decode and verify an AL1- token or .alposlic JSON document against the public key."""
    text = (raw_input or "").strip()
    if not text:
        raise VaultError("License key or file content is empty.")

    token = text
    if text.startswith("{"):
        doc = json.loads(text)
        token = (doc.get("activation_key") or doc.get("key") or doc.get("token") or "").strip()
        if not token and isinstance(doc.get("payload"), dict) and doc.get("signature"):
            payload = doc["payload"]
            sig_bytes = _b64u_decode(doc["signature"])
            payload_bytes = canonical_payload_bytes(payload)
            pub = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
            assert isinstance(pub, Ed25519PublicKey)
            try:
                pub.verify(sig_bytes, SIGNATURE_DOMAIN + payload_bytes)
            except InvalidSignature as exc:
                raise VaultError("Invalid license signature.") from exc
            return payload

    if not token.startswith(TOKEN_PREFIX):
        raise VaultError("License key must start with AL1-.")
    try:
        raw = _b64u_decode(token[len(TOKEN_PREFIX) :])
    except Exception as exc:
        raise VaultError("License key encoding is invalid.") from exc
    if len(raw) <= 64:
        raise VaultError("License key payload is incomplete.")

    payload_bytes, sig_bytes = raw[:-64], raw[-64:]
    pub = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
    if not isinstance(pub, Ed25519PublicKey):
        raise VaultError("Configured verification key is not Ed25519.")
    try:
        pub.verify(sig_bytes, SIGNATURE_DOMAIN + payload_bytes)
    except InvalidSignature as exc:
        raise VaultError("License signature verification failed.") from exc

    payload = json.loads(payload_bytes.decode("utf-8"))
    if int(payload.get("v", 0)) != 1:
        raise VaultError("Unsupported license version.")
    return payload
