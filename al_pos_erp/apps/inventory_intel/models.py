"""Purchase invoices (with OCR draft status), Suppliers, and Mobile Inventory Count records."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.catalog.models import Product, UnitOfMeasure


class Supplier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160, unique=True)
    phone = models.CharField(max_length=48, blank=True, default="")
    city = models.CharField(max_length=80, blank=True, default="")
    gst_number = models.CharField(max_length=32, blank=True, default="")
    address = models.TextField(blank=True, default="")
    balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "suppliers"
        ordering = ["name"]


class PurchaseInvoice(models.Model):
    STATUS_CHOICES = [
        ("ocr_pending_verification", "OCR Draft (Needs Manual Verification)"),
        ("draft", "Draft"),
        ("confirmed", "Confirmed & Stock Posted"),
    ]
    INVOICE_TYPES = [("intra_state", "Intra State Invoice"), ("inter_state", "Inter State Invoice")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase_number = models.CharField(max_length=48, blank=True, default="", db_index=True)
    request_id = models.CharField(max_length=80, null=True, blank=True, unique=True)
    purchase_date = models.DateField(null=True, blank=True)
    invoice_number = models.CharField(max_length=64, db_index=True)
    invoice_date = models.DateField(null=True, blank=True)
    po_number = models.CharField(max_length=64, blank=True, default="")
    supplier_name = models.CharField(max_length=160, blank=True, default="")
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="draft")
    invoice_type = models.CharField(max_length=24, choices=INVOICE_TYPES, default="intra_state")
    reverse_charge = models.BooleanField(default=False)
    payment_method = models.CharField(max_length=32, default="Cash")
    godown = models.CharField(max_length=80, blank=True, default="Main Godown")
    taxable_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    cgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    cess_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    freight = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    round_off = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tcs_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    raw_ocr_text = models.TextField(blank=True, default="")
    ocr_engine = models.CharField(max_length=48, blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "purchase_invoices"
        ordering = ["-created_at"]


class PurchaseItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(PurchaseInvoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.PROTECT)
    item_code = models.CharField(max_length=64, blank=True, default="")
    raw_description = models.CharField(max_length=200)
    unit = models.ForeignKey(UnitOfMeasure, null=True, blank=True, on_delete=models.SET_NULL)
    quantity = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("1.0000"))
    mrp = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    discount_amt = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    taxable_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "purchase_items"
