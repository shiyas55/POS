"""Tests for encrypted developer vault, Ed25519 AL1/TK1 licensing, clock rollback, and read-only mode."""

from __future__ import annotations

import json
import struct
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from rest_framework.test import APIClient

from al_license_manager.keystore import (
    VaultError,
    create_vault,
    normalize_machine_id,
    rotate_passphrase,
    unlock_private_key,
)
from al_license_manager.signer import decode_and_verify, renew_license, sign_license, transfer_license
from apps.licensing.fingerprint import get_device_hash, get_system_id
from apps.licensing.verifier import LicenseError, LicenseManagerService


def test_encrypted_vault_lifecycle(tmp_path: Path):
    vault = tmp_path / "dev.alvault"
    pub_pem = create_vault(vault, "StrongDevPass#2026")
    assert "BEGIN PUBLIC KEY" in pub_pem

    # Private key must be encrypted at rest, never stored in plaintext PEM
    raw_blob = vault.read_text(encoding="utf-8")
    assert "BEGIN PRIVATE KEY" not in raw_blob

    with pytest.raises(VaultError):
        unlock_private_key(vault, "WrongPassphrase")

    priv, loaded_pem = unlock_private_key(vault, "StrongDevPass#2026")
    assert loaded_pem == pub_pem

    rotate_passphrase(vault, "StrongDevPass#2026", "NewStrongPass#2027")
    with pytest.raises(VaultError):
        unlock_private_key(vault, "StrongDevPass#2026")
    priv2, _ = unlock_private_key(vault, "NewStrongPass#2027")
    assert priv2 is not None


def test_al1_issue_verify_renew_transfer_and_tamper_rejection(tmp_path: Path, isolated_data_dir: Path, monkeypatch):
    vault = tmp_path / "dev.alvault"
    pub_pem = create_vault(vault, "DevSecret#123")
    priv, _ = unlock_private_key(vault, "DevSecret#123")
    monkeypatch.setenv("AL_POS_PUBLIC_KEY_PEM", pub_pem)

    svc = LicenseManagerService(isolated_data_dir)
    sys_id = svc.system_id
    assert len(normalize_machine_id(sys_id)) == 24

    issued = sign_license(
        priv,
        machine_id=sys_id,
        customer_name="Kochi Fresh Mart",
        plan="annual",
        allowed_modes=["grocery", "bakery"],
        terminal_limit=3,
    )
    status = svc.activate(issued["activation_key"])
    assert status["active"] is True
    assert status["read_only"] is False
    assert status["mode"] == "activated"
    assert status["terminal_limit"] == 3
    assert status["allowed_modes"] == ["grocery", "bakery"]
    assert len(status["history"]) == 1

    # Tampered activation key fails signature check
    bad_key = issued["activation_key"][:-4] + ("AAAA" if not issued["activation_key"].endswith("AAAA") else "BBBB")
    with pytest.raises(LicenseError):
        svc.activate(bad_key)

    # Different machine key fails machine fingerprint check
    other = sign_license(priv, machine_id="AAAA-BBBB-CCCC-DDDD-EEEE-FFFF", customer_name="Other", plan="monthly")
    with pytest.raises(LicenseError):
        svc.activate(other["activation_key"])

    # Renewal preserves customer & links previous license_id
    renewed = renew_license(priv, issued["payload"], plan="lifetime")
    status2 = svc.activate(json.dumps(renewed["license_document"]))
    assert status2["permanent"] is True
    assert status2["mode"] == "activated"
    assert len(status2["history"]) == 2

    # Transfer increments transfer_count and targets replacement machine
    transferred = transfer_license(priv, issued["payload"], new_machine_id="1111-2222-3333-4444-5555-6666")
    assert transferred["payload"]["transfer_count"] == 1
    assert transferred["payload"]["machine_id"] == "111122223333444455556666"


def test_tk1_legacy_format_compatibility(isolated_data_dir: Path, monkeypatch):
    """Ensure legacy Textile ERP TK1- key structure verifies cleanly against embedded/test Ed25519 key."""
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    monkeypatch.setattr("apps.licensing.verifier.load_embedded_terp_public_pem", lambda: pub_pem)

    svc = LicenseManagerService(isolated_data_dir)
    dev_bytes = bytes.fromhex(svc.device_hash[:24])
    now = int(time.time())
    issued_off = max(0, now - 1735689600 - 10)
    exp_off = issued_off + 30 * 86400
    header = bytes([1, 0]) + dev_bytes + struct.pack(">II", issued_off, exp_off) + b"\x00\x00"
    sig = priv.sign(b"TERP-KEY-V1:" + header)
    import base64
    tk1 = "TK1-" + base64.urlsafe_b64encode(header + sig).decode("ascii").rstrip("=")

    res = svc.activate(tk1, "Legacy Textile Shop")
    assert res["active"] is True
    assert res["mode"] == "activated"
    assert res["customer"] == "Legacy Textile Shop"


@pytest.mark.django_db(transaction=True)
def test_expired_license_enforces_readonly_preserving_data_and_backups(tmp_path: Path, isolated_data_dir: Path, monkeypatch):
    vault = tmp_path / "dev.alvault"
    pub_pem = create_vault(vault, "DevSecret#123")
    priv, _ = unlock_private_key(vault, "DevSecret#123")
    monkeypatch.setenv("AL_POS_PUBLIC_KEY_PEM", pub_pem)

    # First complete setup while trial is active
    client = APIClient()
    r = client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Star Traders",
        "business_mode": "general_retail",
    }, format="json")
    assert r.status_code == 201

    # Simulate an expired license activated earlier, plus clock rollback scenario
    past_start = datetime.now(timezone.utc) - timedelta(days=40)
    expired_lic = sign_license(
        priv,
        machine_id=get_system_id(isolated_data_dir),
        customer_name="Star Traders",
        plan="monthly",
        valid_days=30,
        activation_dt=past_start,
    )
    svc = LicenseManagerService(isolated_data_dir)
    state = svc._load_or_init()
    state["token"] = expired_lic["activation_key"]
    state["issued"] = expired_lic["payload"]["issued_at"]
    svc._save(state)
    assert svc.status()["read_only"] is True

    # Mutating product API calls must be blocked (403 read_only), while GET & backups still succeed!
    denied = client.post("/api/catalog/categories/", {"name": "Blocked Cat"}, format="json")
    assert denied.status_code == 403
    assert denied.json()["code"] == "license_read_only"

    allowed_read = client.get("/api/catalog/products/")
    assert allowed_read.status_code == 200

    allowed_backup = client.post("/api/core/backup/", {}, format="json")
    assert allowed_backup.status_code == 201
