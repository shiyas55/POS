from __future__ import annotations

from rest_framework import serializers

from .models import EslTag, PairedDevice, PrinterConfig, PromoSlide, RfidGarmentTag, WeighingScaleConfig


class WeighingScaleConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = WeighingScaleConfig
        fields = "__all__"


class PrinterConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrinterConfig
        fields = "__all__"


class PairedDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = PairedDevice
        fields = ["id", "name", "device_role", "pair_token", "pair_pin", "created_at", "last_seen_at", "active"]


class RfidGarmentTagSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    retail_price = serializers.DecimalField(source="product.retail_price", max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = RfidGarmentTag
        fields = ["id", "epc_uid", "product", "product_name", "product_sku", "retail_price", "variant", "status", "last_seen_at"]


class EslTagSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    retail_price = serializers.DecimalField(source="product.retail_price", max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = EslTag
        fields = [
            "id", "tag_id", "product", "product_name", "retail_price", "gateway_url",
            "last_synced_price", "last_synced_name", "sync_status", "last_error", "last_synced_at",
        ]


class PromoSlideSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = PromoSlide
        fields = ["id", "title", "subtitle", "product", "product_name", "promo_price", "duration_sec", "sort_order", "active"]
