from __future__ import annotations

from rest_framework import serializers

from .models import PurchaseInvoice, PurchaseItem, Supplier


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = "__all__"


class PurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)

    class Meta:
        model = PurchaseItem
        fields = [
            "id", "product", "product_name", "item_code", "raw_description",
            "unit", "unit_code", "quantity", "mrp", "unit_cost", "discount_pct",
            "discount_amt", "gst_rate", "taxable_value", "cgst", "sgst", "igst", "line_total",
        ]


class PurchaseInvoiceSerializer(serializers.ModelSerializer):
    items = PurchaseItemSerializer(many=True, read_only=True)

    class Meta:
        model = PurchaseInvoice
        fields = [
            "id", "purchase_number", "purchase_date", "invoice_number", "invoice_date",
            "po_number", "supplier_name", "supplier", "status", "invoice_type",
            "reverse_charge", "payment_method", "godown", "taxable_total",
            "cgst_total", "sgst_total", "igst_total", "cess_total", "discount_total",
            "freight", "round_off", "tcs_amount", "total_amount", "paid_amount",
            "raw_ocr_text", "ocr_engine", "created_at", "confirmed_at", "items",
        ]
