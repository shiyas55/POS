"""Grocery models: BarcodeParsingRule, PluEntry, PackagedStock, RepackBatch, LabelTemplate."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.catalog.models import Product, ProductVariant, UnitOfMeasure


class BarcodeParsingRule(models.Model):
    """Configurable rules for EAN-13 variable-weight and price-embedded barcodes."""

    RULE_KIND_CHOICES = [
        ("variable_weight", "Variable Weight Embedded (EAN-13)"),
        ("price_embedded", "Price Embedded (EAN-13)"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=8, db_index=True)
    barcode_length = models.PositiveSmallIntegerField(default=13)
    rule_kind = models.CharField(max_length=24, choices=RULE_KIND_CHOICES, default="variable_weight")
    plu_start = models.PositiveSmallIntegerField(default=2)
    plu_length = models.PositiveSmallIntegerField(default=5)
    value_start = models.PositiveSmallIntegerField(default=7)
    value_length = models.PositiveSmallIntegerField(default=5)
    value_divisor = models.DecimalField(max_digits=14, decimal_places=6, default=Decimal("1000.000000"))
    target_unit_code = models.CharField(max_length=16, default="kg")
    verify_check_digit = models.BooleanField(default=True)
    priority = models.PositiveSmallIntegerField(default=10)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "barcode_parsing_rules"
        ordering = ["priority", "prefix"]


class PluEntry(models.Model):
    """Weighing scale PLU (Price Look-Up) registry linked to catalog products."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plu_code = models.CharField(max_length=16, unique=True, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="plu_entries")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.SET_NULL)
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)
    tare_weight = models.DecimalField(max_digits=12, decimal_places=4, default=Decimal("0.0000"))
    price_override = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    shelf_life_days = models.PositiveIntegerField(default=0)
    department_code = models.CharField(max_length=16, blank=True, default="01")
    active = models.BooleanField(default=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "plu_entries"
        ordering = ["plu_code"]


class PackagedStock(models.Model):
    """Distinct packaged stock SKU/batch created via bulk-to-package repacking or direct pack entry."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="packaged_batches")
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)
    pack_weight = models.DecimalField(max_digits=16, decimal_places=4)
    barcode = models.CharField(max_length=80, unique=True, db_index=True)
    batch_number = models.CharField(max_length=64, db_index=True)
    packed_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    selling_price = models.DecimalField(max_digits=14, decimal_places=2)
    mrp = models.DecimalField(max_digits=14, decimal_places=2)
    qty_on_hand = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))
    legal_metrology_note = models.CharField(max_length=255, blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "packaged_stock"
        ordering = ["-created_at"]


class RepackBatch(models.Model):
    """Atomic bulk-to-packaged conversion header supporting reversal."""

    STATUS_CHOICES = [("completed", "Completed"), ("reversed", "Reversed")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch_number = models.CharField(max_length=64, unique=True)
    request_id = models.CharField(max_length=80, unique=True)
    bulk_product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="repack_batches")
    bulk_qty_used = models.DecimalField(max_digits=16, decimal_places=4)
    total_packaged_qty = models.DecimalField(max_digits=16, decimal_places=4)
    wastage_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))
    packaging_cost = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="completed")
    note = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_repacks")
    created_at = models.DateTimeField(auto_now_add=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reversed_repacks")
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "repack_batches"
        ordering = ["-created_at"]


class RepackOutputLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repack_batch = models.ForeignKey(RepackBatch, on_delete=models.CASCADE, related_name="outputs")
    packaged_stock = models.ForeignKey(PackagedStock, on_delete=models.PROTECT, related_name="repack_lines")
    pack_weight = models.DecimalField(max_digits=16, decimal_places=4)
    packet_count = models.DecimalField(max_digits=16, decimal_places=4)
    total_weight = models.DecimalField(max_digits=16, decimal_places=4)
    packet_barcode = models.CharField(max_length=80)

    class Meta:
        db_table = "repack_output_lines"


class LabelTemplate(models.Model):
    """Editable physical-size barcode label template for grocery packs & scale tags."""

    FORMAT_CHOICES = [
        ("ean13_weight", "EAN-13 Variable Weight"),
        ("ean13_price", "EAN-13 Price Embedded"),
        ("code128", "Code 128 Dynamic"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    width_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("50.00"))
    height_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("30.00"))
    barcode_format = models.CharField(max_length=24, choices=FORMAT_CHOICES, default="ean13_weight")
    show_shop_name = models.BooleanField(default=True)
    show_product_name = models.BooleanField(default=True)
    show_weight = models.BooleanField(default=True)
    show_unit_rate = models.BooleanField(default=True)
    show_total_price = models.BooleanField(default=True)
    show_packed_date = models.BooleanField(default=True)
    show_expiry_date = models.BooleanField(default=True)
    show_fssai = models.BooleanField(default=True)
    show_plu = models.BooleanField(default=True)
    font_size_pt = models.PositiveSmallIntegerField(default=9)
    is_default = models.BooleanField(default=False)

    class Meta:
        db_table = "label_templates"
        ordering = ["name"]
