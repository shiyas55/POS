from __future__ import annotations

from rest_framework import serializers

from .models import Customer, Expense, HeldSale, Sale, SaleItem, SalePayment, SalesReturn, SalesReturnItem, StockMovement


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = "__all__"


class ExpenseSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "name", "category", "amount", "date", "payment_method", "description", "created_by_name", "created_at"]


class StockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_code = serializers.CharField(source="product.base_unit.code", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            "id", "product", "product_name", "unit_code", "packaged_stock", "username",
            "created_at", "kind", "reference", "qty_delta", "balance_after", "note",
        ]


class SaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaleItem
        fields = [
            "id", "product", "variant", "packaged_stock", "sku", "name",
            "barcode_scanned", "scan_mode", "unit_code", "gross_qty", "tare_qty",
            "net_qty", "base_qty_deducted", "unit_price", "discount_amount",
            "taxable_value", "cgst", "sgst", "igst", "total",
        ]


class SalePaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SalePayment
        fields = ["id", "method", "amount"]


class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)
    payments = SalePaymentSerializer(many=True, read_only=True)
    cashier_name = serializers.CharField(source="cashier.username", read_only=True)

    class Meta:
        model = Sale
        fields = [
            "id", "invoice_number", "request_id", "cashier_name", "customer_name",
            "created_at", "subtotal", "discount_total", "tax_total",
            "cgst_total", "sgst_total", "igst_total", "total", "paid_amount",
            "change_due", "status", "note", "items", "payments",
        ]


class HeldSaleSerializer(serializers.ModelSerializer):
    class Meta:
        model = HeldSale
        fields = ["id", "label", "payload", "created_at"]


class SalesReturnItemSerializer(serializers.ModelSerializer):
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = SalesReturnItem
        fields = ["id", "product", "unit", "unit_code", "sku", "name", "quantity", "unit_price", "gst_rate", "taxable_value", "cgst", "sgst", "igst", "line_total"]


class SalesReturnSerializer(serializers.ModelSerializer):
    items = SalesReturnItemSerializer(many=True, read_only=True)

    class Meta:
        model = SalesReturn
        fields = [
            "id", "return_number", "request_id", "original_sale", "customer_name",
            "invoice_type", "refund_method", "reason", "taxable_total",
            "cgst_total", "sgst_total", "igst_total", "round_off", "total_refund",
            "created_at", "items",
        ]
