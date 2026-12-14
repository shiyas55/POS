"""Comprehensive automated tests for Channels WebSockets, QR pairing, RFID/NFC, ESL, UPI QR, KDS, OCR & Feature Gating."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from channels.testing import WebsocketCommunicator
from django.utils import timezone
from rest_framework.test import APIClient

from al_license_manager.keystore import create_vault, unlock_private_key
from al_license_manager.signer import sign_license
from apps.catalog.models import Product, ProductComponent, UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.grocery.models import PackagedStock
from apps.licensing.verifier import LicenseManagerService
from config.asgi import application as asgi_application


@pytest.mark.django_db(transaction=True)
def test_feature_gating_settings_and_license_permissions(tmp_path: Path, isolated_data_dir: Path, monkeypatch):
    vault = tmp_path / "dev.alvault"
    pub_pem = create_vault(vault, "DevPass#99")
    priv, _ = unlock_private_key(vault, "DevPass#99")
    monkeypatch.setenv("AL_POS_PUBLIC_KEY_PEM", pub_pem)

    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Feature Gate Store",
        "business_mode": "custom",
    }, format="json")

    # 1. Disable `upi_qr` via Business Settings -> /api/sales/upi-qr/ returns 403 while core billing continues working
    assert client.patch("/api/core/features/", {"integrations": {"upi_qr": False}}, format="json").status_code == 200
    assert client.post("/api/sales/upi-qr/", {"amount": "100.00"}, format="json").status_code == 403
    assert client.get("/api/catalog/products/").status_code == 200

    # Re-enable `upi_qr`
    assert client.patch("/api/core/features/", {"integrations": {"upi_qr": True}}, format="json").status_code == 200

    # 2. Activate license restricting `rfid_garments` out of enabled_modules -> 403 even if Settings had it ON
    sys_id = LicenseManagerService(isolated_data_dir).system_id
    lic = sign_license(
        priv,
        machine_id=sys_id,
        customer_name="Feature Gate Store",
        plan="annual",
        enabled_modules=["pos", "catalog", "upi_qr"],
    )
    assert client.post("/api/licensing/activate/", {"activation_key": lic["activation_key"]}, format="json").status_code == 200
    assert client.get("/api/hardware/rfid/").status_code == 403


@pytest.mark.django_db(transaction=True)
def test_upi_qr_verification_profit_protection_rfid_esl_and_pairing(isolated_data_dir: Path):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "owner",
        "password": "Password123!",
        "business_name": "Universal Retail Hub",
        "business_mode": "custom",
    }, format="json")
    client.patch("/api/core/profile/", {"business_upi_id": "shop@okaxis", "min_margin_pct": "10.00"}, format="json")
    ensure_default_units()
    pcs = UnitOfMeasure.objects.get(code="pcs")

    prod = client.post("/api/catalog/products/", {
        "name": "Designer Shirt",
        "sku": "SHIRT-01",
        "primary_barcode": "8905555000019",
        "product_type": "standard",
        "base_unit": str(pcs.id),
        "purchase_price": "500.00",
        "retail_price": "750.00",
        "stock_qty": "20.0000",
    }, format="json").json()
    pid = prod["id"]

    # Profit protection blocks selling below protected floor (500 + 10% = 550)
    below_floor = client.post("/api/sales/sales/", {
        "request_id": "SALE-PROFIT-BLOCK",
        "items": [{"product_id": pid, "unit_id": str(pcs.id), "gross_qty": "1", "unit_price": "520.00"}],
        "payments": [{"method": "Cash", "amount": "520.00"}],
    }, format="json")
    assert below_floor.status_code == 400
    assert "Profit protection" in below_floor.json()["detail"]

    # Generate UPI QR & require authorized UTR verification before checkout
    qr = client.post("/api/sales/upi-qr/", {"amount": "750.00"}, format="json")
    assert qr.status_code == 201
    intent_id = qr.json()["id"]
    assert qr.json()["upi_uri"].startswith("upi://pay?")

    unverified_sale = client.post("/api/sales/sales/", {
        "request_id": "SALE-UPI-1",
        "items": [{"product_id": pid, "unit_id": str(pcs.id), "gross_qty": "1"}],
        "payments": [{"method": "UPI", "amount": "750.00", "upi_intent_id": intent_id}],
    }, format="json")
    assert unverified_sale.status_code == 400

    ver = client.post(f"/api/sales/upi-qr/{intent_id}/verify/", {"utr_number": "UTR431988120045"}, format="json")
    assert ver.status_code == 200
    assert ver.json()["status"] == "verified"

    ok_sale = client.post("/api/sales/sales/", {
        "request_id": "SALE-UPI-1",
        "items": [{"product_id": pid, "unit_id": str(pcs.id), "gross_qty": "1"}],
        "payments": [{"method": "UPI", "amount": "750.00", "upi_intent_id": intent_id}],
    }, format="json")
    assert ok_sale.status_code == 201

    # RFID Garment Tag bind & EPC scan lookup
    rfid = client.post("/api/hardware/rfid/", {"epc_uid": "E28011700000020123456789", "product": pid}, format="json")
    assert rfid.status_code == 201
    rfid_hit = client.post("/api/hardware/rfid/", {"epc_uid": "e280-1170-0000-0201-2345-6789"}, format="json")
    assert rfid_hit.status_code == 200
    assert rfid_hit.json()["product_sku"] == "SHIRT-01"

    # Employee RFID/NFC badge authentication
    u_cashier = client.post("/api/core/users/", {
        "username": "staff_nfc",
        "password": "StaffPassword1!",
        "role": "cashier",
        "rfid_badge_uid": "04AABBCCDD",
    }, format="json")
    assert u_cashier.status_code == 201
    client.post("/api/core/auth/logout/")
    assert client.post("/api/core/auth/rfid-login/", {"badge_uid": "04aabbccdd"}, format="json").status_code == 200

    # Re-login as owner for QR device pairing & ESL offline queue test
    client.post("/api/core/auth/login/", {"username": "owner", "password": "Password123!"}, format="json")

    esl = client.post("/api/hardware/esl/", {"tag_id": "ESL-A12", "product": pid, "gateway_url": ""}, format="json")
    assert esl.status_code == 201
    assert esl.json()["sync_status"] == "queued_offline"

    pair = client.post("/api/hardware/pair/", {"name": "Warehouse Phone", "device_role": "mobile_scanner"}, format="json")
    assert pair.status_code == 201
    ptoken = pair.json()["pair_token"]
    assert "<svg" in pair.json()["qr_svg"]

    # Push mobile Wi-Fi barcode scan & check lightweight pages render
    client.post("/api/core/auth/logout/")
    mob_scan = client.post("/api/hardware/pair/mobile/", {"token": ptoken, "barcode": "8905555000019"}, format="json")
    assert mob_scan.status_code == 200
    assert mob_scan.json()["found"] is True
    assert client.get("/mobile/").status_code == 200
    assert client.get("/display/customer/").status_code == 200
    assert client.get("/display/tv/").status_code == 200
    assert client.get("/display/kds/").status_code == 200
    assert client.get("/display/tokens/").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_restaurant_kds_tokens_bom_deduction_smart_alerts_and_ocr_purchase(isolated_data_dir: Path):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "chef_admin",
        "password": "Password123!",
        "business_name": "Spice Bistro",
        "business_mode": "custom",
    }, format="json")
    ensure_default_units()
    litre = UnitOfMeasure.objects.get(code="l")
    ml = UnitOfMeasure.objects.get(code="ml")
    pcs = UnitOfMeasure.objects.get(code="pcs")

    # Ingredient Milk (10.0000 l) + Recipe Masala Chai (300ml per full cup)
    milk = Product.objects.create(name="Fresh Milk", sku="MILK-1", base_unit=litre, retail_price="60.00", purchase_price="45.00", stock_qty="10.0000", min_stock_qty="12.0000")
    chai = Product.objects.create(name="Masala Chai", sku="CHAI-1", product_type="recipe", base_unit=pcs, retail_price="30.00")
    ProductComponent.objects.create(parent=chai, component=milk, quantity=Decimal("300.0000"), unit=ml)

    tbl = client.post("/api/restaurant/tables/", {"table_code": "T-01", "floor": "Ground"}, format="json").json()
    kot = client.post("/api/restaurant/orders/", {
        "request_id": "KOT-IDEM-1",
        "table_id": tbl["id"],
        "items": [{"product_id": str(chai.id), "portion": "half", "quantity": "2"}],
    }, format="json")
    assert kot.status_code == 201
    # Half portion (0.5) x 2 qty x 300ml = 300ml = 0.3000 L deducted once -> 9.7000 L left!
    milk.refresh_from_db()
    assert milk.stock_qty == Decimal("9.7000")

    # Duplicate request_id must NOT deduct ingredients again
    dup_kot = client.post("/api/restaurant/orders/", {
        "request_id": "KOT-IDEM-1",
        "table_id": tbl["id"],
        "items": [{"product_id": str(chai.id), "portion": "half", "quantity": "2"}],
    }, format="json")
    assert dup_kot.status_code == 201
    milk.refresh_from_db()
    assert milk.stock_qty == Decimal("9.7000")

    assert client.patch(f"/api/restaurant/orders/{kot.json()['id']}/status/", {"status": "ready"}, format="json").status_code == 200

    # Create near-expiry PackagedStock batch & verify Smart Inventory alerts
    PackagedStock.objects.create(
        product=milk, unit=litre, pack_weight="1.0000", barcode="PKMILK01",
        batch_number="B-EXP", expiry_date=timezone.localdate() + timedelta(days=5),
        selling_price="60.00", mrp="65.00", qty_on_hand="4.0000",
    )
    smart = client.get("/api/intel/smart/").json()
    assert any(r["sku"] == "MILK-1" for r in smart["reorders"])
    assert any(e["barcode"] == "PKMILK01" for e in smart["expiry_alerts"])

    # Offline OCR purchase draft + manual verification confirms stock addition cleanly
    draft = client.post("/api/intel/ocr-purchases/", {
        "raw_text": "Vendor: Malabar Dairy\nInvoice: SUP-8821\nFresh Milk 5 kg 44.00",
    }, format="json")
    assert draft.status_code == 201
    assert draft.json()["status"] == "ocr_pending_verification"
    inv_id = draft.json()["id"]
    confirm = client.post(f"/api/intel/purchases/{inv_id}/confirm/", {
        "items": [{"product_id": str(milk.id), "quantity": "5.0000", "unit_cost": "44.00"}],
    }, format="json")
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "confirmed"
    milk.refresh_from_db()
    assert milk.stock_qty == Decimal("14.7000")


@pytest.mark.django_db(transaction=True)
def test_channels_websocket_auth_and_broadcast(isolated_data_dir: Path):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "wsadmin",
        "password": "Password123!",
        "business_name": "WS Store",
        "business_mode": "grocery",
    }, format="json")
    pair = client.post("/api/hardware/pair/", {"name": "WS Phone", "device_role": "mobile_scanner"}, format="json").json()

    async def _run_ws():
        # Unauthenticated private terminal group must be rejected
        bad = WebsocketCommunicator(asgi_application, "/ws/sync/terminals/")
        connected, code = await bad.connect()
        assert not connected or code == 4003
        await bad.disconnect()

        # Paired token connects cleanly to mobile_scans and exchanges real-time messages
        comm = WebsocketCommunicator(asgi_application, f"/ws/sync/mobile_scans/?token={pair['pair_token']}")
        ok, _ = await comm.connect()
        assert ok is True
        await comm.send_json_to({"type": "ping", "barcode": "8901234"})
        msg = await comm.receive_json_from()
        assert msg["barcode"] == "8901234"
        await comm.disconnect()

    asyncio.run(_run_ws())
