"""Tests for Universal Product Engine: 11 types, Decimal unit conversions, multi-barcodes, variants, price history, legacy migration."""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import PRODUCT_TYPE_CHOICES, Product, ProductUnitConversion, UnitOfMeasure
from apps.catalog.services import convert_quantity, ensure_default_units
from apps.core.services import import_legacy_pos_db


@pytest.mark.django_db
def test_unit_conversions_and_universal_product_crud(isolated_data_dir):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Metro Traders",
        "business_mode": "custom",
    }, format="json")

    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")
    g = UnitOfMeasure.objects.get(code="g")
    pcs = UnitOfMeasure.objects.get(code="pcs")
    box = UnitOfMeasure.objects.get(code="box")

    assert convert_quantity(quantity="2.5", from_unit=kg, to_unit=g) == Decimal("2500.0000")
    assert convert_quantity(quantity="750", from_unit=g, to_unit=kg) == Decimal("0.7500")

    # Create a variant Textile product with extra barcodes, box conversion, and customer-specific price
    resp = client.post("/api/catalog/products/", {
        "name": "Cotton Kurta",
        "name_ml": "കോട്ടൺ കുർത്ത",
        "sku": "KURTA-001",
        "primary_barcode": "8901234560011",
        "product_type": "variant",
        "base_unit": str(pcs.id),
        "hsn_sac": "6204",
        "purchase_price": "450.00",
        "retail_price": "799.00",
        "wholesale_price": "650.00",
        "mrp": "899.00",
        "gst_rate": "5.00",
        "stock_qty": "24.0000",
        "extra_barcodes": ["ALT-KURTA-BOX"],
        "unit_conversions": [
            {"from_unit": str(box.id), "factor_to_base": "12.000000", "retail_price": "9200.00"}
        ],
        "variants": [
            {"variant_name": "Blue / L", "sku": "KURTA-001-BL", "barcode": "8901234560028", "size": "L", "colour": "Blue", "retail_price": "799.00", "stock_qty": "10.0000"}
        ],
        "customer_prices": [
            {"customer_code": "VIP-01", "customer_name": "Calicut Silks", "price": "625.00", "min_qty": "5.0000"}
        ],
    }, format="json")
    assert resp.status_code == 201
    prod_id = resp.json()["id"]
    prod = Product.objects.get(id=prod_id)

    # Product-specific box -> pcs conversion
    assert convert_quantity(quantity="3", from_unit=box, to_unit=pcs, product=prod) == Decimal("36.0000")

    # Barcode lookup resolves both primary, alternate, and variant barcodes
    assert client.get("/api/catalog/barcode-lookup/?code=8901234560011").status_code == 200
    assert client.get("/api/catalog/barcode-lookup/?code=ALT-KURTA-BOX").status_code == 200
    var_hit = client.get("/api/catalog/barcode-lookup/?code=8901234560028")
    assert var_hit.status_code == 200
    assert var_hit.json()["variant"]["sku"] == "KURTA-001-BL"

    # Price edit automatically records immutable PriceHistory
    client.patch(f"/api/catalog/products/{prod_id}/", {"retail_price": "849.00", "price_reason": "Season update"}, format="json")
    detail = client.get(f"/api/catalog/products/{prod_id}/").json()
    assert len(detail["price_history"]) == 2
    assert detail["price_history"][0]["retail_price"] == "849.00"

    # All 11 required product types exist
    assert len(PRODUCT_TYPE_CHOICES) == 11


@pytest.mark.django_db
def test_non_destructive_legacy_pos_db_import(tmp_path: Path, isolated_data_dir):
    legacy = tmp_path / "pos.db"
    conn = sqlite3.connect(str(legacy))
    conn.execute("CREATE TABLE categories (id TEXT PRIMARY KEY, name TEXT, color TEXT)")
    conn.execute(
        "CREATE TABLE products (id TEXT PRIMARY KEY, name TEXT, sku TEXT, barcode TEXT, category_id TEXT, description TEXT, cost INT, price INT, tax_bp INT, stock INT, min_stock INT, unit TEXT, brand TEXT, color TEXT, active INT, service INT)"
    )
    conn.execute("INSERT INTO categories VALUES ('c1', 'Spices', '#16a34a')")
    conn.execute(
        "INSERT INTO products VALUES ('p1', 'Black Pepper', 'PEP-1', '890999900001', 'c1', '', 40000, 55000, 500, 12500, 2000, 'kg', 'Malabar', '#16a34a', 1, 0)"
    )
    conn.commit()
    conn.close()

    res = import_legacy_pos_db(legacy)
    assert res["categories_imported"] == 1
    assert res["products_imported"] == 1
    p = Product.objects.get(sku="PEP-1")
    assert p.retail_price == Decimal("550.00")
    assert p.stock_qty == Decimal("12.5000")
    assert p.base_unit.code == "kg"
