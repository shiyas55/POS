"""Comprehensive automated tests for universal weight-based billing, barcodes, labels, repacking & atomic stock."""

from __future__ import annotations

from decimal import Decimal
import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Product, UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.grocery.barcode_parser import (
    build_price_embedded_ean13,
    build_variable_weight_ean13,
    validate_ean13,
)
from apps.grocery.models import PackagedStock, RepackBatch
from apps.sales.models import Sale, StockMovement


@pytest.mark.django_db(transaction=True)
def test_common_barcode_fixed_pack_variable_and_price_embedded_billing(isolated_data_dir):
    client = APIClient()
    assert client.post("/api/core/setup/", {
        "username": "cashier_mgr",
        "password": "Password123!",
        "business_name": "Malabar Supermart",
        "business_mode": "grocery",
    }, format="json").status_code == 201

    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")
    g = UnitOfMeasure.objects.get(code="g")
    litre = UnitOfMeasure.objects.get(code="l")
    ml = UnitOfMeasure.objects.get(code="ml")

    # 1. Single product + single common barcode supporting unlimited fractional weights + fixed-weight barcodes
    r_sugar = client.post("/api/catalog/products/", {
        "name": "White Sugar",
        "sku": "SUGAR-BULK",
        "primary_barcode": "8901111000015",
        "plu_code": "00101",
        "product_type": "loose",
        "base_unit": str(kg.id),
        "retail_price": "48.00",
        "wholesale_price": "44.00",
        "mrp": "52.00",
        "gst_rate": "5.00",
        "stock_qty": "100.0000",
        "is_variable_weight": True,
        "allow_fractional_qty": True,
        "default_tare_qty": "0.0200",
        "fixed_barcodes": [
            {"barcode": "8901111000503", "fixed_weight_qty": "0.5000", "label_note": "500g fixed pack"}
        ],
    }, format="json")
    assert r_sugar.status_code == 201
    sugar_id = r_sugar.json()["id"]

    # 2. Litre / millilitre loose product
    r_oil = client.post("/api/catalog/products/", {
        "name": "Coconut Oil",
        "sku": "OIL-01",
        "primary_barcode": "8902222000012",
        "product_type": "loose",
        "base_unit": str(litre.id),
        "retail_price": "240.00",
        "gst_rate": "5.00",
        "stock_qty": "25.0000",
        "is_variable_weight": True,
    }, format="json")
    assert r_oil.status_code == 201
    oil_id = r_oil.json()["id"]

    # Scanning common weight barcode triggers automatic weight-entry popup flag
    scan_common = client.get("/api/grocery/scan/?code=8901111000015")
    assert scan_common.status_code == 200
    assert scan_common.json()["requires_weight_prompt"] is True
    assert scan_common.json()["scan_mode"] == "common_weight_prompt"
    assert len(scan_common.json()["product"]["quick_weight_presets"]) >= 4

    # Scanning fixed-weight pack barcode adds exact weight directly without prompt
    scan_fixed = client.get("/api/grocery/scan/?code=8901111000503")
    assert scan_fixed.status_code == 200
    assert scan_fixed.json()["requires_weight_prompt"] is False
    assert scan_fixed.json()["scan_mode"] == "fixed_pack"
    assert Decimal(scan_fixed.json()["quantity"]) == Decimal("0.5000")

    # Variable-weight EAN-13 (21 + PLU 00101 + 01450 -> 1.4500 kg)
    vw_code = build_variable_weight_ean13("21", "00101", "1.450")
    assert validate_ean13(vw_code)
    scan_vw = client.get(f"/api/grocery/scan/?code={vw_code}")
    assert scan_vw.status_code == 200
    assert scan_vw.json()["scan_mode"] == "variable_weight"
    assert Decimal(scan_vw.json()["quantity"]) == Decimal("1.4500")

    # Price-embedded EAN-13 (22 + PLU 00101 + 07200 -> Rs 72.00 @ 48/kg = 1.5000 kg)
    pe_code = build_price_embedded_ean13("22", "00101", "72.00")
    assert validate_ean13(pe_code)
    scan_pe = client.get(f"/api/grocery/scan/?code={pe_code}")
    assert scan_pe.status_code == 200
    assert scan_pe.json()["scan_mode"] == "price_embedded"
    assert Decimal(scan_pe.json()["line_total_override"]) == Decimal("72.00")
    assert Decimal(scan_pe.json()["quantity"]) == Decimal("1.5000")

    # Bad EAN-13 check digit & zero weight rejected cleanly
    corrupt_vw = vw_code[:-1] + ("0" if vw_code[-1] != "0" else "1")
    assert client.get(f"/api/grocery/scan/?code={corrupt_vw}").status_code == 400
    zero_vw = build_variable_weight_ean13("21", "00101", "0.001")[:7] + "00000"
    from apps.grocery.barcode_parser import compute_ean13_check_digit
    zero_vw += compute_ean13_check_digit(zero_vw)
    assert client.get(f"/api/grocery/scan/?code={zero_vw}").status_code == 400

    # Complete atomic checkout mixing fractional weights (tare+net, gram-to-kg, variable EAN-13, ml-to-l)
    checkout_payload = {
        "request_id": "REQ-WEIGHT-001",
        "items": [
            # Gross 2.550 kg - Tare 0.050 kg = 2.5000 kg sugar
            {"product_id": sugar_id, "unit_id": str(kg.id), "gross_qty": "2.550", "tare_qty": "0.050", "scan_mode": "common_weight_prompt"},
            # 500 g = 0.5000 kg sugar
            {"product_id": sugar_id, "unit_id": str(g.id), "gross_qty": "500", "tare_qty": "0", "scan_mode": "common_weight_prompt"},
            # Variable weight EAN-13 = 1.4500 kg sugar
            {"product_id": sugar_id, "unit_id": str(kg.id), "gross_qty": scan_vw.json()["quantity"], "tare_qty": "0", "barcode_scanned": vw_code, "scan_mode": "variable_weight"},
            # 250 ml oil = 0.2500 l
            {"product_id": oil_id, "unit_id": str(ml.id), "gross_qty": "250", "tare_qty": "0", "scan_mode": "common_weight_prompt"},
        ],
        "payments": [{"method": "Cash", "amount": "500.00"}],
    }
    sale_res = client.post("/api/sales/sales/", checkout_payload, format="json")
    assert sale_res.status_code == 201
    # Sugar deducted = 2.5000 + 0.5000 + 1.4500 = 4.4500 -> remaining 95.5500
    assert Product.objects.get(id=sugar_id).stock_qty == Decimal("95.5500")
    assert Product.objects.get(id=oil_id).stock_qty == Decimal("24.7500")
    balances = list(
        StockMovement.objects.filter(product_id=sugar_id, kind="sale").order_by("created_at").values_list("balance_after", flat=True)
    )
    assert balances == [Decimal("97.5000"), Decimal("97.0000"), Decimal("95.5500")]

    # Cumulative split-line over-sell must roll back atomically (60 + 60 = 120 > 95.55)
    split_over = client.post("/api/sales/sales/", {
        "request_id": "REQ-SPLIT-OVER",
        "items": [
            {"product_id": sugar_id, "unit_id": str(kg.id), "gross_qty": "60.0000", "tare_qty": "0"},
            {"product_id": sugar_id, "unit_id": str(kg.id), "gross_qty": "60.0000", "tare_qty": "0"},
        ],
        "payments": [{"method": "Cash", "amount": "6000.00"}],
    }, format="json")
    assert split_over.status_code == 400
    assert Product.objects.get(id=sugar_id).stock_qty == Decimal("95.5500")

    # Duplicate request_id MUST NOT deduct stock twice!
    dup_res = client.post("/api/sales/sales/", checkout_payload, format="json")
    assert dup_res.status_code == 201
    assert dup_res.json()["id"] == sale_res.json()["id"]
    assert Product.objects.get(id=sugar_id).stock_qty == Decimal("95.5500")
    assert Sale.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_repack_packaged_inventory_no_double_deduction_and_negative_guard(isolated_data_dir):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Kochi Provisions",
        "business_mode": "grocery",
    }, format="json")
    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")

    prod_res = client.post("/api/catalog/products/", {
        "name": "Jaggery Powder",
        "sku": "JAG-50",
        "plu_code": "00205",
        "product_type": "loose",
        "base_unit": str(kg.id),
        "retail_price": "90.00",
        "stock_qty": "50.0000",
        "is_variable_weight": True,
    }, format="json")
    pid = prod_res.json()["id"]

    # Convert 10x1kg + 10x2kg + 0.5kg wastage = 30.5kg used -> 19.5000kg bulk remaining!
    rpk = client.post("/api/grocery/repacks/", {
        "request_id": "RPK-REQ-1",
        "bulk_product": pid,
        "wastage_qty": "0.5000",
        "packaging_cost": "45.00",
        "outputs": [
            {"pack_weight": "1.0000", "packet_count": "10", "expiry_days": 90},
            {"pack_weight": "2.0000", "packet_count": "10", "expiry_days": 90},
        ],
    }, format="json")
    assert rpk.status_code == 201
    batch_id = rpk.json()["id"]
    assert Product.objects.get(id=pid).stock_qty == Decimal("19.5000")
    packs = list(PackagedStock.objects.filter(product_id=pid).order_by("pack_weight"))
    assert len(packs) == 2
    assert packs[0].qty_on_hand == Decimal("10.0000")
    assert packs[1].qty_on_hand == Decimal("10.0000")

    # Scan & sell 2 of the 1kg packets: deducts packaged batch ONLY (bulk remains 19.5000)
    scan_pkg = client.get(f"/api/grocery/scan/?code={packs[0].barcode}")
    assert scan_pkg.status_code == 200
    assert scan_pkg.json()["scan_mode"] == "fixed_pack"
    pkg_sale = client.post("/api/sales/sales/", {
        "request_id": "SALE-PKG-1",
        "items": [{
            "product_id": pid,
            "packaged_stock_id": str(packs[0].id),
            "unit_id": str(kg.id),
            "gross_qty": "2.0000",
            "tare_qty": "0",
            "barcode_scanned": packs[0].barcode,
            "scan_mode": "fixed_pack",
        }],
        "payments": [{"method": "UPI", "amount": "200.00"}],
    }, format="json")
    assert pkg_sale.status_code == 201
    packs[0].refresh_from_db()
    assert packs[0].qty_on_hand == Decimal("8.0000")
    assert Product.objects.get(id=pid).stock_qty == Decimal("19.5000")

    # Reversing a batch whose packets were already partially sold must be rejected!
    rev_fail = client.post(f"/api/grocery/repacks/{batch_id}/reverse/", {"reason": "test"}, format="json")
    assert rev_fail.status_code == 400

    # A clean unsold batch reverses cleanly and restores bulk stock
    rpk2 = client.post("/api/grocery/repacks/", {
        "request_id": "RPK-REQ-2",
        "bulk_product": pid,
        "outputs": [{"pack_weight": "5.0000", "packet_count": "2"}],
    }, format="json")
    assert Product.objects.get(id=pid).stock_qty == Decimal("9.5000")
    assert client.post(f"/api/grocery/repacks/{rpk2.json()['id']}/reverse/", {"reason": "Damaged bags"}, format="json").status_code == 200
    assert Product.objects.get(id=pid).stock_qty == Decimal("19.5000")
    assert RepackBatch.objects.get(id=rpk2.json()["id"]).status == "reversed"

    # Negative stock atomic rollback test: trying to sell 50kg when only 19.5kg left fails cleanly
    over_sale = client.post("/api/sales/sales/", {
        "request_id": "SALE-NEG-TEST",
        "items": [{"product_id": pid, "unit_id": str(kg.id), "gross_qty": "50.0000", "tare_qty": "0"}],
        "payments": [{"method": "Cash", "amount": "5000.00"}],
    }, format="json")
    assert over_sale.status_code == 400
    assert Product.objects.get(id=pid).stock_qty == Decimal("19.5000")


@pytest.mark.django_db(transaction=True)
def test_integrated_weight_label_generator_roundtrip(isolated_data_dir):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Fresh Greens",
        "business_mode": "grocery",
    }, format="json")
    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")
    p = client.post("/api/catalog/products/", {
        "name": "Cardamom Green",
        "sku": "CARD-1",
        "plu_code": "00310",
        "product_type": "weighted",
        "base_unit": str(kg.id),
        "retail_price": "1600.00",
        "stock_qty": "15.0000",
    }, format="json").json()

    lbl = client.post("/api/grocery/weight-label/", {
        "product_id": p["id"],
        "weight_qty": "0.260",
        "tare_qty": "0.010",
        "barcode_format": "ean13_weight",
        "shelf_life_days": 180,
    }, format="json")
    assert lbl.status_code == 200
    data = lbl.json()
    assert Decimal(data["net_weight"]) == Decimal("0.2500")
    assert Decimal(data["selling_price"]) == Decimal("400.00")
    assert "<svg" in data["svg_xml"]
    assert "physical-label" in data["label_html"]

    # Round-trip scan the printed dynamic label barcode!
    rescanned = client.get(f"/api/grocery/scan/?code={data['barcode']}")
    assert rescanned.status_code == 200
    assert Decimal(rescanned.json()["quantity"]) == Decimal("0.2500")
    assert rescanned.json()["product"]["sku"] == "CARD-1"
