"""Catalog models using exact Decimal fields for all prices, taxes, unit factors, and stock quantities."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


PRODUCT_TYPE_CHOICES = [
    ("standard", "Standard Product"),
    ("variant", "Variant Product (Size/Colour/Design)"),
    ("loose", "Loose / Bulk Product"),
    ("packaged", "Packaged Product"),
    ("weighted", "Weighted Product (Scale)"),
    ("length", "Length-Based Product (Metre/Roll)"),
    ("serialized", "Serialized / IMEI Product"),
    ("service", "Service (Non-Stock)"),
    ("bundle", "Bundle Pack"),
    ("composite", "Composite Product"),
    ("recipe", "Recipe / Menu Item"),
]

UNIT_FAMILY_CHOICES = [
    ("count", "Count / Pieces"),
    ("weight", "Weight"),
    ("volume", "Volume"),
    ("length", "Length"),
    ("pack", "Pack / Container"),
    ("custom", "Custom"),
]


class UnitOfMeasure(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=80)
    family = models.CharField(max_length=24, choices=UNIT_FAMILY_CHOICES, default="custom")
    base_unit = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="derived_units")
    conversion_factor = models.DecimalField(max_digits=16, decimal_places=6, default=Decimal("1.000000"))
    allow_decimal = models.BooleanField(default=True)
    is_builtin = models.BooleanField(default=False)

    class Meta:
        db_table = "units_of_measure"
        ordering = ["family", "code"]

    def clean(self) -> None:
        if self.conversion_factor <= 0:
            raise ValidationError("Conversion factor must be positive.")


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120, unique=True)
    color = models.CharField(max_length=16, default="#219dd3")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children")
    default_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    hsn_sac = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        db_table = "categories"
        ordering = ["name"]


class Brand(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        db_table = "brands"
        ordering = ["name"]


class Product(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200, db_index=True)
    name_ml = models.CharField(max_length=200, blank=True, default="")
    sku = models.CharField(max_length=64, unique=True)
    primary_barcode = models.CharField(max_length=80, null=True, blank=True, unique=True)
    product_type = models.CharField(max_length=24, choices=PRODUCT_TYPE_CHOICES, default="standard", db_index=True)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    brand_ref = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    brand = models.CharField(max_length=120, blank=True, default="")
    hsn_sac = models.CharField(max_length=32, blank=True, default="")
    description = models.TextField(blank=True, default="")

    base_unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT, related_name="products_as_base")
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    gst_inclusive = models.BooleanField(default=True)

    mrp = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    purchase_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    retail_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    stock_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))
    min_stock_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))

    track_batches = models.BooleanField(default=False)
    track_serials = models.BooleanField(default=False)
    is_variable_weight = models.BooleanField(default=False)
    allow_fractional_qty = models.BooleanField(default=False)
    inventory_mode = models.CharField(
        max_length=16,
        choices=[("bulk_only", "Bulk Only"), ("packaged", "Packaged Only"), ("hybrid", "Bulk + Packaged")],
        default="bulk_only",
    )
    plu_code = models.CharField(max_length=16, null=True, blank=True, unique=True)
    default_tare_qty = models.DecimalField(max_digits=12, decimal_places=4, default=Decimal("0.0000"))
    quick_weight_presets = models.JSONField(default=list, blank=True)
    age_restriction = models.PositiveSmallIntegerField(default=0)
    color = models.CharField(max_length=16, default="#219dd3")
    extra_attributes = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"
        ordering = ["name"]


class ProductVariant(models.Model):
    """Per-variant SKU, barcode, pricing, and stock for Textiles/Apparel/Retail."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    variant_name = models.CharField(max_length=160)
    sku = models.CharField(max_length=64, unique=True)
    barcode = models.CharField(max_length=80, null=True, blank=True, unique=True)
    size = models.CharField(max_length=48, blank=True, default="")
    colour = models.CharField(max_length=48, blank=True, default="")
    design = models.CharField(max_length=64, blank=True, default="")
    fabric = models.CharField(max_length=64, blank=True, default="")
    attributes = models.JSONField(default=dict, blank=True)
    mrp = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    purchase_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    retail_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    stock_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0.0000"))
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "product_variants"
        ordering = ["variant_name"]


class ProductBarcode(models.Model):
    """Supports multiple barcodes per product/variant and pack-specific barcodes."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="barcodes")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.CASCADE, related_name="barcodes")
    unit = models.ForeignKey(UnitOfMeasure, null=True, blank=True, on_delete=models.SET_NULL)
    barcode = models.CharField(max_length=80, unique=True, db_index=True)
    fixed_weight_qty = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    price_override = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    package_sku = models.CharField(max_length=64, blank=True, default="")
    label_note = models.CharField(max_length=64, blank=True, default="")
    is_primary = models.BooleanField(default=False)

    class Meta:
        db_table = "product_barcodes"


class ProductUnitConversion(models.Model):
    """Product-specific unit conversions (e.g., 1 box = 12 pcs, 1 roll = 25 m)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="unit_conversions")
    from_unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)
    factor_to_base = models.DecimalField(max_digits=16, decimal_places=6)
    retail_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "product_unit_conversions"
        unique_together = [("product", "from_unit")]


class ProductCustomerPrice(models.Model):
    """Customer-specific negotiated price or customer-group pricing tier."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="customer_prices")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.CASCADE)
    customer_code = models.CharField(max_length=64, db_index=True)
    customer_name = models.CharField(max_length=160)
    price = models.DecimalField(max_digits=14, decimal_places=2)
    min_qty = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("1.0000"))

    class Meta:
        db_table = "product_customer_prices"
        unique_together = [("product", "variant", "customer_code", "min_qty")]


class ProductComponent(models.Model):
    """Bill-of-materials for bundles, composite packs, and restaurant/bakery recipes."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parent = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="components")
    component = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="used_in_bundles")
    quantity = models.DecimalField(max_digits=16, decimal_places=4)
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT)

    class Meta:
        db_table = "product_components"
        unique_together = [("parent", "component")]


class PriceHistory(models.Model):
    """Immutable audit trail of every pricing change on a product or variant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="price_history")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.SET_NULL)
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    purchase_price = models.DecimalField(max_digits=14, decimal_places=2)
    retail_price = models.DecimalField(max_digits=14, decimal_places=2)
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2)
    mrp = models.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2)
    reason = models.CharField(max_length=160, blank=True, default="")

    class Meta:
        db_table = "price_history"
        ordering = ["-changed_at"]
