from __future__ import annotations

from rest_framework import serializers

from .models import DiningTable, KitchenOrder, KitchenOrderItem


class DiningTableSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiningTable
        fields = "__all__"


class KitchenOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = KitchenOrderItem
        fields = ["id", "product", "item_name", "portion", "quantity", "modifiers", "kitchen_station", "note"]


class KitchenOrderSerializer(serializers.ModelSerializer):
    table_code = serializers.CharField(source="table.table_code", read_only=True)
    items = KitchenOrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = KitchenOrder
        fields = [
            "id", "kot_number", "token_number", "request_id", "order_type",
            "table", "table_code", "customer_name", "status", "notes",
            "ingredient_deducted", "created_at", "items",
        ]
