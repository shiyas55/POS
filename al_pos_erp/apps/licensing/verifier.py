"""Ed25519 license verification, clock-rollback protection, and read-only expiry handling."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.conf import settings

from al_license_manager.signer import ALL_BUSINESS_MODES, ALL_MODULES, FILE_FORMAT, TOKEN_PREFIX, decode_and_verify
from .fingerprint import get_device_hash, get_system_id

TERP_EPOCH = 1735689600
KEYS_DIR = Path(__file__).resolve().parent / "keys"
TRIAL_DAYS = 14
CLOCK_SKEW_TOLERANCE_SEC = 300


class LicenseError(Exception):
    """Raised when license input, signature, device, or clock validation fails."""


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _anchor_seal(device_hash: str, first_run: int, high_water: int, issued: int) -> str:
    raw = f"AL-ANCHOR-V1:{device_hash}:{first_run}:{high_water}:{issued}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _state_seal(device_hash: str, first_run: int, high_water: int, issued: int, token: str, customer: str) -> str:
    raw = f"AL-STATE-V1:{device_hash}:{first_run}:{high_water}:{issued}:{token}:{customer}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_embedded_al_public_pem() -> str:
    override = os.environ.get("AL_POS_PUBLIC_KEY_PEM", "").strip()
    if override and os.environ.get("AL_POS_ALLOW_TEST_KEY_OVERRIDE") == "1":
        return override
    pem_path = KEYS_DIR / "al_public_key.pem"
    if pem_path.exists():
        return pem_path.read_text(encoding="utf-8")
    return ""


def load_embedded_terp_public_pem() -> str:
    return (KEYS_DIR / "terp_public_key.pem").read_text(encoding="utf-8")


def _verify_tk1_token(token: str, device_hash: str, pem: str) -> dict:
    if not token.startswith("TK1-"):
        raise LicenseError("Activation key must start with AL1- or TK1-.")
    try:
        raw = _b64u_decode(token[4:])
    except Exception as exc:
        raise LicenseError("Invalid TK1 activation key encoding.") from exc
    if len(raw) != 88:
        raise LicenseError("Invalid TK1 activation key length.")

    pub = serialization.load_pem_public_key(pem.encode("ascii"))
    if not isinstance(pub, Ed25519PublicKey):
        raise LicenseError("Invalid Textile ERP public key.")
    try:
        pub.verify(raw[24:], b"TERP-KEY-V1:" + raw[:24])
    except InvalidSignature as exc:
        raise LicenseError("TK1 activation signature is invalid.") from exc

    version, permanent_flag = raw[0], raw[1]
    machine_hex = raw[2:14].hex()
    if version != 1 or permanent_flag > 1 or machine_hex != device_hash[:24]:
        raise LicenseError("TK1 activation key belongs to a different machine or version.")

    issued_offset, expiry_offset = struct.unpack(">II", raw[14:22])
    issued_at = TERP_EPOCH + issued_offset
    expires_at = None if permanent_flag == 1 else (TERP_EPOCH + expiry_offset)
    if expires_at is not None and expires_at < issued_at:
        raise LicenseError("Invalid TK1 license validity window.")

    return {
        "v": 1,
        "format": "TK1",
        "license_id": f"TK1-{machine_hex[:8].upper()}-{issued_at}",
        "plan": "lifetime" if permanent_flag == 1 else "custom",
        "issued_at": issued_at,
        "activation_date": datetime.fromtimestamp(issued_at, tz=timezone.utc).strftime("%Y-%m-%d"),
        "expires_at": expires_at,
        "expiry_date": datetime.fromtimestamp(expires_at, tz=timezone.utc).strftime("%Y-%m-%d") if expires_at else None,
        "machine_id": device_hash[:24].upper(),
        "customer": {"name": ""},
        "allowed_modes": ["all"],
        "enabled_modules": list(ALL_MODULES),
        "terminal_limit": 1,
        "transfer_count": 0,
    }


def parse_and_verify_input(raw_input: str, device_hash: str) -> tuple[str, dict]:
    """Verify either an AL1-/.alposlic license or a legacy TK1-/.terplic license."""
    text = (raw_input or "").strip()
    if not text:
        raise LicenseError("Please enter an activation key or select a license file.")

    customer_name_hint = ""
    extracted_token = text

    if text.startswith("{"):
        try:
            doc = json.loads(text)
        except Exception as exc:
            raise LicenseError("License JSON file is malformed.") from exc
        customer_name_hint = (
            (doc.get("customer") if isinstance(doc.get("customer"), str) else "")
            or doc.get("shop")
            or doc.get("owner")
            or ""
        ).strip()
        extracted_token = (
            doc.get("activation_key") or doc.get("key") or doc.get("token") or ""
        ).strip()
        if not extracted_token and doc.get("format") == FILE_FORMAT:
            # Verify raw JSON payload+signature document directly
            al_pem = load_embedded_al_public_pem()
            if not al_pem:
                raise LicenseError("AL License public key is not configured in this build.")
            payload = decode_and_verify(text, al_pem)
            if payload.get("machine_id", "").upper() != device_hash[:24].upper():
                raise LicenseError("License belongs to a different Machine ID.")
            return text, payload

    # Handle keys copied with surrounding prose (e.g., WhatsApp snippets)
    for prefix in (TOKEN_PREFIX, "TK1-"):
        idx = extracted_token.find(prefix)
        if idx != -1:
            candidate = extracted_token[idx:].split()[0].strip("\"'")
            extracted_token = candidate
            break

    if extracted_token.startswith(TOKEN_PREFIX):
        al_pem = load_embedded_al_public_pem()
        if not al_pem:
            raise LicenseError("AL License public key is not configured in this build.")
        try:
            payload = decode_and_verify(extracted_token, al_pem)
        except Exception as exc:
            raise LicenseError(str(exc)) from exc
        if payload.get("machine_id", "").upper() != device_hash[:24].upper():
            raise LicenseError("License belongs to a different Machine ID.")
        payload["format"] = "AL1"
        return extracted_token, payload

    if extracted_token.startswith("TK1-"):
        payload = _verify_tk1_token(extracted_token, device_hash, load_embedded_terp_public_pem())
        if customer_name_hint:
            payload["customer"] = {"name": customer_name_hint}
        return extracted_token, payload

    raise LicenseError("Unrecognized license format. Expected AL1- / .alposlic or TK1- / .terplic.")


class LicenseManagerService:
    """Stateful offline license storage with anti-rollback anchor & read-only grace mode."""

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = Path(data_dir or settings.DATA_DIR).resolve()
        self.state_path = self.data_dir / "license_state.json"
        self.anchor_path = self.data_dir / ".sys_state"
        self.device_hash = get_device_hash(str(self.data_dir))
        self.system_id = get_system_id(self.data_dir)

    def _load_or_init(self) -> dict:
        now = int(time.time())
        anchor = None
        if self.anchor_path.exists():
            try:
                anchor = json.loads(self.anchor_path.read_text(encoding="utf-8"))
                expected = _anchor_seal(
                    self.device_hash,
                    int(anchor["first_run"]),
                    int(anchor["high_water"]),
                    int(anchor["issued"]),
                )
                if anchor.get("seal") != expected:
                    raise LicenseError("System license anchor integrity check failed.")
            except LicenseError:
                raise
            except Exception as exc:
                raise LicenseError("System license anchor is unreadable.") from exc

        if self.state_path.exists():
            try:
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise LicenseError("License state file is damaged.") from exc
            expected_seal = _state_seal(
                self.device_hash,
                int(state.get("first_run", now)),
                int(state.get("high_water", now)),
                int(state.get("issued", 0)),
                state.get("token", ""),
                state.get("customer", ""),
            )
            if state.get("seal") and state.get("seal") != expected_seal:
                raise LicenseError("License state failed tamper check.")
        else:
            # Optional non-destructive import if upgrading from legacy Offline POS Pro folder
            legacy_file = self.data_dir / "license.json"
            legacy = {}
            if legacy_file.exists():
                try:
                    legacy = json.loads(legacy_file.read_text(encoding="utf-8"))
                except Exception:
                    legacy = {}
            state = {
                "token": legacy.get("token", ""),
                "first_run": int(legacy.get("first_run") or (anchor["first_run"] if anchor else now)),
                "high_water": int(legacy.get("high_water") or (anchor["high_water"] if anchor else now)),
                "issued": int(legacy.get("issued") or (anchor["issued"] if anchor else 0)),
                "customer": legacy.get("customer", ""),
                "history": [],
            }

        if anchor:
            state["first_run"] = min(int(state["first_run"]), int(anchor["first_run"]))
            state["high_water"] = max(int(state["high_water"]), int(anchor["high_water"]))
            state["issued"] = max(int(state["issued"]), int(anchor["issued"]))

        state.setdefault("history", [])
        self._save(state)
        return state

    def _save(self, state: dict) -> None:
        state["seal"] = _state_seal(
            self.device_hash,
            int(state["first_run"]),
            int(state["high_water"]),
            int(state["issued"]),
            state.get("token", ""),
            state.get("customer", ""),
        )
        _atomic_write_json(self.state_path, state)
        anchor = {
            "first_run": int(state["first_run"]),
            "high_water": int(state["high_water"]),
            "issued": int(state["issued"]),
            "seal": _anchor_seal(
                self.device_hash,
                int(state["first_run"]),
                int(state["high_water"]),
                int(state["issued"]),
            ),
        }
        _atomic_write_json(self.anchor_path, anchor)

    def status(self) -> dict:
        now = int(time.time())
        try:
            state = self._load_or_init()
        except LicenseError as exc:
            return {
                "active": False,
                "read_only": True,
                "mode": "tampered",
                "error": str(exc),
                "system_id": self.system_id,
                "clock_ok": False,
                "allowed_modes": [],
                "enabled_modules": [],
                "terminal_limit": 1,
                "history": [],
            }

        clock_ok = (now + CLOCK_SKEW_TOLERANCE_SEC) >= int(state["high_water"])
        state["high_water"] = max(int(state["high_water"]), now)
        self._save(state)

        verified_payload: Optional[dict] = None
        verify_error = ""
        if state.get("token"):
            try:
                _, verified_payload = parse_and_verify_input(state["token"], self.device_hash)
            except LicenseError as exc:
                verify_error = str(exc)

        if verified_payload:
            expires_at = verified_payload.get("expires_at")
            is_expired = expires_at is not None and now > int(expires_at)
            active = clock_ok and not is_expired and not verify_error
            mode = "activated" if active else ("clock_rollback" if not clock_ok else "expired")
            allowed_modes = verified_payload.get("allowed_modes") or ["all"]
            if "all" in allowed_modes:
                resolved_modes = list(ALL_BUSINESS_MODES)
            else:
                resolved_modes = list(allowed_modes)
            enabled_modules = verified_payload.get("enabled_modules") or list(ALL_MODULES)
            terminal_limit = int(verified_payload.get("terminal_limit") or 1)
            license_id = verified_payload.get("license_id", "")
            plan = verified_payload.get("plan", "custom")
            customer = state.get("customer") or (verified_payload.get("customer", {}).get("name") or "")
        else:
            expires_at = int(state["first_run"]) + TRIAL_DAYS * 86400
            is_expired = now > expires_at
            active = clock_ok and not is_expired and not verify_error
            mode = "trial" if active else ("clock_rollback" if not clock_ok else "expired")
            resolved_modes = list(ALL_BUSINESS_MODES)
            enabled_modules = list(ALL_MODULES)
            terminal_limit = 1
            license_id = "EVALUATION-TRIAL"
            plan = "demo"
            customer = state.get("customer") or "Evaluation Trial"

        days_remaining = None if expires_at is None else max(0, (int(expires_at) - now + 86399) // 86400)
        expiry_warning = (days_remaining is not None and days_remaining <= 15) or not active

        return {
            "active": active,
            "read_only": not active,
            "mode": mode,
            "error": verify_error or ("" if clock_ok else "System clock rollback detected. Restore accurate date/time."),
            "system_id": self.system_id,
            "license_id": license_id,
            "plan": plan,
            "customer": customer,
            "issued_at": verified_payload.get("issued_at") if verified_payload else state["first_run"],
            "expires_at": datetime.fromtimestamp(expires_at, tz=timezone.utc).isoformat() if expires_at else None,
            "days_remaining": days_remaining,
            "permanent": expires_at is None,
            "clock_ok": clock_ok,
            "expiry_warning": expiry_warning,
            "allowed_modes": resolved_modes,
            "enabled_modules": list(enabled_modules),
            "terminal_limit": terminal_limit,
            "history": state.get("history", []),
        }

    def activate(self, raw_input: str, customer_name: str = "") -> dict:
        state = self._load_or_init()
        token, payload = parse_and_verify_input(raw_input, self.device_hash)
        now = int(time.time())

        issued = int(payload.get("issued_at") or 0)
        expires_at = payload.get("expires_at")
        if issued < int(state.get("issued", 0)):
            raise LicenseError("A newer license key has already been activated on this machine.")
        if issued > now + CLOCK_SKEW_TOLERANCE_SEC:
            raise LicenseError("License activation date is in the future. Check system clock.")
        if expires_at is not None and int(expires_at) < now:
            raise LicenseError("This license key has already expired.")

        resolved_customer = (
            (customer_name or "").strip()
            or (payload.get("customer", {}).get("name") if isinstance(payload.get("customer"), dict) else "")
            or state.get("customer")
            or "Licensed Customer"
        )
        state["token"] = token
        state["issued"] = issued
        state["customer"] = resolved_customer
        history_entry = {
            "activated_at": datetime.now(timezone.utc).isoformat(),
            "license_id": payload.get("license_id", ""),
            "format": payload.get("format", "AL1"),
            "plan": payload.get("plan", "custom"),
            "expiry_date": payload.get("expiry_date"),
            "customer": resolved_customer,
            "terminal_limit": payload.get("terminal_limit", 1),
        }
        history = [h for h in state.get("history", []) if h.get("license_id") != history_entry["license_id"]]
        history.insert(0, history_entry)
        state["history"] = history[:50]
        self._save(state)
        return self.status()
