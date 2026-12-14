"""Tests for single-EXE parity modules (Customers, Expenses, Void, Financial Reports, Shop Logo, Legacy pos.db import)
and selective bought-feature bundles in AL License Manager."""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from al_license_manager.keystore import create_vault, unlock_private_key
from al_license_manager.signer import FEATURE_BUNDLES, sign_license
from apps.catalog.models import Product, UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.core.services import import_legacy_pos_db
from apps.inventory_intel.models import Supplier
from apps.licensing.verifier import LicenseManagerService
from apps.sales.models import Customer, Expense


@pytest.mark.django_db(transaction=True)
def test_selective_feature_bundle_gating_on_activation(tmp_path: Path, isolated_data_dir: Path, monkeypatch):
    vault = tmp_path / "dev.alvault"
    pub_pem = create_vault(vault, "DevVault#2026")
    priv, _ = unlock_private_key(vault, "DevVault#2026")
    monkeypatch.setenv("AL_POS_PUBLIC_KEY_PEM", pub_pem)

    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Malabar Retail",
        "business_mode": "general_retail",
    }, format="json")

    sys_id = LicenseManagerService(isolated_data_dir).system_id

    # Issue key ONLY with Core Retail POS bundle (excludes repacking, scale_integration, restaurant_kds, smart_inventory)
    core_bundle = FEATURE_BUNDLES["core_pos"]
    core_lic = sign_license(
        priv,
        machine_id=sys_id,
        customer_name="Malabar Retail",
        plan="annual",
        allowed_modes=core_bundle["modes"],
        enabled_modules=core_bundle["modules"],
    )
    act = client.post("/api/licensing/activate/", {"activation_key": core_lic["activation_key"]}, format="json")
    assert act.status_code == 200
    assert "customers" in act.data["enabled_modules"]
    assert "repacking" not in act.data["enabled_modules"]

    # Bought feature works:
    assert client.get("/api/sales/customers/").status_code == 200
    assert client.get("/api/sales/expenses/").status_code == 200

    # Unbought features are blocked with 403 until bought:
    assert client.get("/api/grocery/repacks/").status_code == 403
    assert client.post("/api/restaurant/tables/", {"table_code": "T-1"}, format="json").status_code == 403
    assert client.get("/api/intel/smart/").status_code == 403

    # Upgrade to Enterprise All bundle unlocks them immediately without reinstalling:
    ent_bundle = FEATURE_BUNDLES["enterprise_all"]
    ent_lic = sign_license(
        priv,
        machine_id=sys_id,
        customer_name="Malabar Retail",
        plan="annual",
        allowed_modes=ent_bundle["modes"],
        enabled_modules=ent_bundle["modules"],
    )
    up = client.post("/api/licensing/activate/", {"activation_key": ent_lic["activation_key"]}, format="json")
    assert up.status_code == 200
    assert client.get("/api/grocery/repacks/").status_code == 200
    assert client.post("/api/restaurant/tables/", {"table_code": "T-1"}, format="json").status_code == 201
    assert client.get("/api/intel/smart/").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_customers_expenses_void_reports_and_logo_parity(isolated_data_dir: Path):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Sunrise Mart",
        "business_mode": "general_retail",
    }, format="json")
    ensure_default_units()
    pcs = UnitOfMeasure.objects.get(code="pcs")

    # Shop logo persistence
    logo_uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    prof = client.patch("/api/core/profile/", {"business_logo": logo_uri}, format="json")
    assert prof.status_code == 200
    assert prof.json()["business_logo"] == logo_uri

    # Customer creation + payment reduction
    cu = client.post("/api/sales/customers/", {
        "name": "Rahul Traders",
        "phone": "9847000011",
        "credit_limit": "5000.00",
        "balance": "1200.00",
    }, format="json")
    assert cu.status_code == 201
    cid = cu.json()["id"]
    pay = client.post(f"/api/sales/customers/{cid}/payment/", {"amount": "450.00"}, format="json")
    assert pay.status_code == 200
    assert Decimal(pay.json()["balance"]) == Decimal("750.00")

    # Expenses creation & aggregation
    ex = client.post("/api/sales/expenses/", {
        "name": "Shop Rent",
        "category": "Rent",
        "amount": "200.00",
        "payment_method": "cash",
    }, format="json")
    assert ex.status_code == 201
    exp_list = client.get("/api/sales/expenses/").json()
    assert Decimal(exp_list["daily_total"]) == Decimal("200.00")
    assert Decimal(exp_list["monthly_total"]) == Decimal("200.00")
    assert exp_list["category_totals"][0] == {"category": "Rent", "total": "200.00"}

    # Sale -> Financial Report -> Void -> Stock Restored
    prod = client.post("/api/catalog/products/", {
        "name": "Cotton Shirt",
        "sku": "SHIRT-01",
        "base_unit": str(pcs.id),
        "purchase_price": "300.00",
        "retail_price": "500.00",
        "gst_rate": "0.00",
        "stock_qty": "10.0000",
    }, format="json").json()

    s1 = client.post("/api/sales/sales/", {
        "request_id": "SALE-PARITY-1",
        "customer_name": "Rahul Traders",
        "items": [{"product_id": prod["id"], "unit_id": str(pcs.id), "quantity": "2"}],
        "payments": [{"method": "cash", "amount": "1000.00"}],
    }, format="json")
    assert s1.status_code == 201
    assert Product.objects.get(id=prod["id"]).stock_qty == Decimal("8.0000")

    rep = client.get("/api/sales/reports/").json()
    assert Decimal(rep["gross_sales"]) == Decimal("1000.00")
    assert Decimal(rep["cogs"]) == Decimal("600.00")
    assert Decimal(rep["expenses_total"]) == Decimal("200.00")
    assert Decimal(rep["net_profit"]) == Decimal("200.00")  # 1000 - 600 - 200

    # Void sale restores stock cleanly
    voided = client.post(f"/api/sales/sales/{s1.json()['id']}/void/", {"reason": "Test void"}, format="json")
    assert voided.status_code == 200
    assert voided.json()["status"] == "void"
    assert Product.objects.get(id=prod["id"]).stock_qty == Decimal("10.0000")


@pytest.mark.django_db(transaction=True)
def test_import_legacy_pos_db_all_tables(tmp_path: Path, isolated_data_dir: Path):
    db_path = tmp_path / "pos.db"
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE categories (id TEXT PRIMARY KEY, name TEXT, color TEXT);
        CREATE TABLE products (id TEXT PRIMARY KEY, name TEXT, sku TEXT, barcode TEXT, category_id TEXT, description TEXT, cost INTEGER, price INTEGER, tax_bp INTEGER, stock INTEGER, min_stock INTEGER, unit TEXT, brand TEXT, color TEXT, active INTEGER, service INTEGER);
        CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT, phone TEXT, email TEXT, address TEXT, tax_number TEXT, credit_limit INTEGER, balance INTEGER);
        CREATE TABLE suppliers (id TEXT PRIMARY KEY, name TEXT, phone TEXT, email TEXT, address TEXT, tax_number TEXT, balance INTEGER);
        CREATE TABLE expenses (id TEXT PRIMARY KEY, name TEXT, category TEXT, amount INTEGER, date TEXT, description TEXT, method TEXT, user_id TEXT);
        INSERT INTO categories VALUES ('c1', 'Garments', '#111111');
        INSERT INTO products VALUES ('p1', 'Silk Saree', 'SILK1', '8901112223334', 'c1', '', 50000, 90000, 500, 12000, 2000, 'pcs', 'Kanchi', '#219dd3', 1, 0);
        INSERT INTO customers VALUES ('cu1', 'Anitha', '9995001122', '', 'Calicut', '32ABC', 1000000, 250000);
        INSERT INTO suppliers VALUES ('su1', 'Loom House', '9846002211', '', 'Surat', '24XYZ', 450000);
        INSERT INTO expenses VALUES ('ex1', 'Electricity', 'Utilities', 150000, '2026-12-01', 'Monthly power', 'cash', 'u1');
    """)
    conn.commit()
    conn.close()

    res = import_legacy_pos_db(db_path)
    assert res == {
        "categories_imported": 1,
        "products_imported": 1,
        "customers_imported": 1,
        "suppliers_imported": 1,
        "expenses_imported": 1,
    }
    assert Product.objects.get(sku="SILK1").retail_price == Decimal("900.00")
    assert Customer.objects.get(name="Anitha").balance == Decimal("2500.00")
    assert Supplier.objects.get(name="Loom House").balance == Decimal("4500.00")
    assert Expense.objects.get(name="Electricity").amount == Decimal("1500.00")
