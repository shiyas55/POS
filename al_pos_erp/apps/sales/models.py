"""StockMovement, Sale, SaleItem, SalePayment, and HeldSale models."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.catalog.models import Product, ProductVariant, UnitOfMeasure


class StockMovement(models.Model):
    KIND_CHOICES = [
        ("opening", "Opening Stock"),
        ("sale", "POS Sale Deduction"),
        ("purchase", "Purchase Receipt"),
        ("adjustment", "Manual Stock Adjustment"),
        ("repack_out", "Repack Bulk Consumption"),
        ("repack_in", "Repack Package Output"),
        ("repack_reverse", "Repack Reversal"),
        ("refund", "Sales Return / Void"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_movements")
    packaged_stock = models.ForeignKey("grocery.PackagedStock", null=True, blank=True, on_delete=models.SET_NULL, related_name="movements")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    kind = models.CharField(max_length=24, choices=KIND_CHOICES, db_index=True)
    reference = models.CharField(max_length=80, blank=True, default="")
    qty_delta = models.DecimalField(max_digits=16, decimal_places=4)
    balance_after = models.DecimalField(max_digits=16, decimal_places=4)
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "stock_movements"
        ordering = ["-created_at"]


class Sale(models.Model):
    STATUS_CHOICES = [
        ("paid", "Paid"),
        ("partial", "Partial / Credit"),
        ("void", "Voided"),
        ("refunded", "Refunded"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice_number = models.CharField(max_length=64, unique=True, db_index=True)
    request_id = models.CharField(max_length=80, unique=True)
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="sales")
    customer_name = models.CharField(max_length=160, blank=True, default="Walk-in Customer")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    cgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=14, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2)
    change_due = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="paid")
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "sales"
        ordering = ["-created_at"]


class SaleItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.SET_NULL)
    packaged_stock = models.ForeignKey("grocery.PackagedStock", null=True, blank=True, on_delete=models.SET_NULL)
    sku = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    barcode_scanned = models.CharField(max_length=80, blank=True, default="")
    scan_mode = models.CharField(max_length=32, default="standard")
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)
    unit_code = models.CharField(max_length=24)
    gross_qty = models.DecimalField(max_digits=16, decimal_places=4)
    tare_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))
    net_qty = models.DecimalField(max_digits=16, decimal_places=4)
    base_qty_deducted = models.DecimalField(max_digits=16, decimal_places=4)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    taxable_value = models.DecimalField(max_digits=14, decimal_places=2)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "sale_items"


class SalePayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=32)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "sale_payments"


class HeldSale(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=120)
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "held_sales"
        ordering = ["-created_at"]


class UpiPaymentIntent(models.Model):
    """Offline UPI QR intent and cashier-authorized UTR/RRN payment verification record."""

    STATUS_CHOICES = [("pending", "Pending"), ("verified", "Verified"), ("cancelled", "Cancelled")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=64, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    vpa = models.CharField(max_length=120)
    payee_name = models.CharField(max_length=120)
    upi_uri = models.TextField()
    qr_svg = models.TextField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending")
    utr_number = models.CharField(max_length=64, blank=True, default="")
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "upi_payment_intents"
        ordering = ["-created_at"]


class SalesReturn(models.Model):
    """Atomic customer Sales Return / Credit Note voucher restoring inventory & GST cleanly."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    return_number = models.CharField(max_length=64, unique=True, db_index=True)
    request_id = models.CharField(max_length=80, unique=True)
    original_sale = models.ForeignKey(Sale, null=True, blank=True, on_delete=models.SET_NULL, related_name="returns")
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    customer_name = models.CharField(max_length=160, blank=True, default="Walk-in Customer")
    invoice_type = models.CharField(max_length=24, default="intra_state")
    refund_method = models.CharField(max_length=32, default="Cash")
    reason = models.CharField(max_length=255, blank=True, default="")
    taxable_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    cgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    round_off = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_refund = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sales_returns"
        ordering = ["-created_at"]


class SalesReturnItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sales_return = models.ForeignKey(SalesReturn, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)
    sku = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=16, decimal_places=4)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    taxable_value = models.DecimalField(max_digits=14, decimal_places=2)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "sales_return_items"


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160, db_index=True)
    phone = models.CharField(max_length=48, blank=True, default="")
    email = models.CharField(max_length=120, blank=True, default="")
    address = models.TextField(blank=True, default="")
    city = models.CharField(max_length=80, blank=True, default="")
    gst_number = models.CharField(max_length=32, blank=True, default="")
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "customers"
        ordering = ["name"]


class Expense(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=80, default="General", db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(db_index=True)
    payment_method = models.CharField(max_length=32, default="Cash")
    description = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "expenses"
        ordering = ["-date", "-created_at"]
