"""Tests for GST Purchase Vouchers, Suppliers, Sales Returns, and Desktop/Touch layout switching."""

from __future__ import annotations

from decimal import Decimal
import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Product, UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.inventory_intel.models import Supplier
from apps.sales.models import StockMovement


@pytest.mark.django_db(transaction=True)
def test_purchase_voucher_gst_freight_supplier_balance_and_sales_return(isolated_data_dir):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Kochi Electronics & Grocery",
        "business_mode": "general_retail",
    }, format="json")
    ensure_default_units()
    pcs = UnitOfMeasure.objects.get(code="pcs")

    # 1. Create Supplier
    sup = client.post("/api/intel/suppliers/", {
        "name": "Apex Electronics Distributors",
        "phone": "9895000001",
        "city": "Ernakulam",
        "gst_number": "32ABCDE1234F1Z5",
    }, format="json").json()

    # 2. Create Product
    tv = client.post("/api/catalog/products/", {
        "name": "TV-28 LED",
        "sku": "ECE10",
        "base_unit": str(pcs.id),
        "purchase_price": "10000.00",
        "retail_price": "14000.00",
        "mrp": "15000.00",
        "gst_rate": "12.00",
        "stock_qty": "10.0000",
    }, format="json").json()

    # 3. Intra-state Credit Purchase Voucher (2 x 10000 = 20000, 10% disc -> 18000 taxable, 6%+6% GST = 2160, +500 freight = 20660)
    pur = client.post("/api/intel/purchases/", {
        "request_id": "PUR-REQ-1",
        "supplier": sup["id"],
        "invoice_number": "INV-55",
        "invoice_type": "intra_state",
        "reverse_charge": True,
        "payment_method": "Credit",
        "godown": "Main Godown",
        "freight": "500.00",
        "round_off": "0.00",
        "tcs_amount": "0.00",
        "items": [{
            "product_id": tv["id"],
            "unit_id": str(pcs.id),
            "quantity": "2",
            "mrp": "16000.00",
            "unit_cost": "10000.00",
            "discount_pct": "10.00",
            "gst_rate": "12.00",
        }],
    }, format="json")
    assert pur.status_code == 201
    pdata = pur.json()
    assert Decimal(pdata["taxable_total"]) == Decimal("18000.00")
    assert Decimal(pdata["cgst_total"]) == Decimal("1080.00")
    assert Decimal(pdata["sgst_total"]) == Decimal("1080.00")
    assert Decimal(pdata["igst_total"]) == Decimal("0.00")
    assert Decimal(pdata["total_amount"]) == Decimal("20660.00")
    assert Product.objects.get(id=tv["id"]).stock_qty == Decimal("12.0000")
    assert Supplier.objects.get(id=sup["id"]).balance == Decimal("20660.00")

    # Idempotent retry does not double-add stock or balance
    pur_dup = client.post("/api/intel/purchases/", {
        "request_id": "PUR-REQ-1",
        "supplier": sup["id"],
        "invoice_number": "INV-55",
        "items": [{"product_id": tv["id"], "unit_id": str(pcs.id), "quantity": "2", "unit_cost": "10000.00"}],
    }, format="json")
    assert pur_dup.status_code == 201
    assert Product.objects.get(id=tv["id"]).stock_qty == Decimal("12.0000")

    # 4. Complete a Sale of 2 units, then process Sales Return of 1 unit (and reject returning 2 more!)
    sale = client.post("/api/sales/sales/", {
        "request_id": "SALE-FOR-RET-1",
        "customer_name": "Rahim",
        "items": [{"product_id": tv["id"], "unit_id": str(pcs.id), "gross_qty": "2"}],
        "payments": [{"method": "Cash", "amount": "28000.00"}],
    }, format="json")
    assert sale.status_code == 201
    assert Product.objects.get(id=tv["id"]).stock_qty == Decimal("10.0000")

    ret = client.post("/api/sales/returns/", {
        "request_id": "RET-REQ-1",
        "original_sale": sale.json()["id"],
        "invoice_type": "inter_state",
        "refund_method": "Cash",
        "reason": "Box damaged",
        "items": [{"product_id": tv["id"], "unit_id": str(pcs.id), "quantity": "1", "unit_price": "14000.00", "gst_rate": "12.00"}],
    }, format="json")
    assert ret.status_code == 201
    assert Decimal(ret.json()["igst_total"]) > Decimal("0.00")
    assert Product.objects.get(id=tv["id"]).stock_qty == Decimal("11.0000")
    assert StockMovement.objects.filter(product_id=tv["id"], kind="refund").exists()

    # Over-return blocked cleanly (sold 2, already returned 1, trying 2 more)
    over_ret = client.post("/api/sales/returns/", {
        "request_id": "RET-REQ-OVER",
        "original_sale": sale.json()["id"],
        "items": [{"product_id": tv["id"], "unit_id": str(pcs.id), "quantity": "2", "unit_price": "14000.00", "gst_rate": "12.00"}],
    }, format="json")
    assert over_ret.status_code == 400
    assert Product.objects.get(id=tv["id"]).stock_qty == Decimal("11.0000")

    # 5. Desktop <-> Touch Screen layout toggle in Settings
    assert client.patch("/api/core/profile/", {"pos_layout": "touch"}, format="json").json()["pos_layout"] == "touch"
    assert client.patch("/api/core/profile/", {"pos_layout": "desktop"}, format="json").json()["pos_layout"] == "desktop"
