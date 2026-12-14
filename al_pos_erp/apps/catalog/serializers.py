"""DRF serializers for Universal Product Engine."""

from __future__ import annotations

from rest_framework import serializers

from .models import (
    Brand,
    Category,
    PriceHistory,
    Product,
    ProductBarcode,
    ProductComponent,
    ProductCustomerPrice,
    ProductUnitConversion,
    ProductVariant,
    UnitOfMeasure,
)


class UnitOfMeasureSerializer(serializers.ModelSerializer):
    base_unit_code = serializers.CharField(source="base_unit.code", read_only=True)

    class Meta:
        model = UnitOfMeasure
        fields = ["id", "code", "name", "family", "base_unit", "base_unit_code", "conversion_factor", "allow_decimal", "is_builtin"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "color", "parent", "default_gst_rate", "hsn_sac"]


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name"]


class ProductBarcodeSerializer(serializers.ModelSerializer):
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = ProductBarcode
        fields = ["id", "barcode", "variant", "unit", "unit_code", "fixed_weight_qty", "price_override", "package_sku", "label_note", "is_primary"]


class ProductVariantSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductVariant
        fields = [
            "id", "variant_name", "sku", "barcode", "size", "colour", "design", "fabric",
            "attributes", "mrp", "purchase_price", "retail_price", "wholesale_price", "stock_qty", "active",
        ]


class ProductUnitConversionSerializer(serializers.ModelSerializer):
    from_unit_code = serializers.CharField(source="from_unit.code", read_only=True)

    class Meta:
        model = ProductUnitConversion
        fields = ["id", "from_unit", "from_unit_code", "factor_to_base", "retail_price", "wholesale_price"]


class ProductCustomerPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductCustomerPrice
        fields = ["id", "variant", "customer_code", "customer_name", "price", "min_qty"]


class ProductComponentSerializer(serializers.ModelSerializer):
    component_name = serializers.CharField(source="component.name", read_only=True)
    component_sku = serializers.CharField(source="component.sku", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = ProductComponent
        fields = ["id", "component", "component_name", "component_sku", "quantity", "unit", "unit_code"]


class PriceHistorySerializer(serializers.ModelSerializer):
    changed_by_username = serializers.CharField(source="changed_by.username", read_only=True)

    class Meta:
        model = PriceHistory
        fields = ["id", "changed_at", "changed_by_username", "variant", "purchase_price", "retail_price", "wholesale_price", "mrp", "gst_rate", "reason"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    base_unit_code = serializers.CharField(source="base_unit.code", read_only=True)
    barcodes = ProductBarcodeSerializer(many=True, read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)
    unit_conversions = ProductUnitConversionSerializer(many=True, read_only=True)
    customer_prices = ProductCustomerPriceSerializer(many=True, read_only=True)
    components = ProductComponentSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "name_ml", "sku", "primary_barcode", "product_type",
            "category", "category_name", "brand_ref", "brand", "hsn_sac", "description",
            "base_unit", "base_unit_code", "gst_rate", "gst_inclusive",
            "mrp", "purchase_price", "retail_price", "wholesale_price",
            "stock_qty", "min_stock_qty", "track_batches", "track_serials",
            "is_variable_weight", "allow_fractional_qty", "inventory_mode",
            "plu_code", "default_tare_qty", "quick_weight_presets",
            "age_restriction", "color", "extra_attributes", "active",
            "barcodes", "variants", "unit_conversions", "customer_prices", "components",
            "created_at", "updated_at",
        ]
