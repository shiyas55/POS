"""DRF serializers for grocery rules, PLU, packaged batches, repacking, and labels."""

from __future__ import annotations

from rest_framework import serializers

from .models import (
    BarcodeParsingRule,
    LabelTemplate,
    PackagedStock,
    PluEntry,
    RepackBatch,
    RepackOutputLine,
)


class BarcodeParsingRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = BarcodeParsingRule
        fields = "__all__"


class PluEntrySerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    retail_price = serializers.DecimalField(source="product.retail_price", max_digits=14, decimal_places=2, read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = PluEntry
        fields = [
            "id", "plu_code", "product", "product_name", "product_sku", "retail_price",
            "variant", "unit", "unit_code", "tare_weight", "price_override",
            "shelf_life_days", "department_code", "active", "last_synced_at",
        ]


class PackagedStockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = PackagedStock
        fields = [
            "id", "product", "product_name", "unit", "unit_code", "pack_weight",
            "barcode", "batch_number", "packed_date", "expiry_date", "selling_price",
            "mrp", "qty_on_hand", "legal_metrology_note", "active", "created_at",
        ]


class RepackOutputLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = RepackOutputLine
        fields = ["id", "packaged_stock", "pack_weight", "packet_count", "total_weight", "packet_barcode"]


class RepackBatchSerializer(serializers.ModelSerializer):
    bulk_product_name = serializers.CharField(source="bulk_product.name", read_only=True)
    unit_code = serializers.CharField(source="bulk_product.base_unit.code", read_only=True)
    outputs = RepackOutputLineSerializer(many=True, read_only=True)

    class Meta:
        model = RepackBatch
        fields = [
            "id", "batch_number", "request_id", "bulk_product", "bulk_product_name", "unit_code",
            "bulk_qty_used", "total_packaged_qty", "wastage_qty", "packaging_cost",
            "status", "note", "created_at", "reversed_at", "reversal_reason", "outputs",
        ]


class LabelTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabelTemplate
        fields = "__all__"
