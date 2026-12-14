"""REST views for Smart Inventory insights, Mobile inventory count, and Offline OCR Purchase verification."""

from __future__ import annotations

from decimal import Decimal
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.core.decimal_math import quantize_qty, to_decimal
from apps.core.permissions import require_feature, require_perm
from apps.hardware.models import PairedDevice
from apps.sales.services import adjust_stock
from .intelligence import compute_smart_inventory_report
from .models import PurchaseInvoice, Supplier
from .ocr_engine import confirm_purchase_invoice, create_ocr_purchase_draft
from .purchase_service import PurchaseValidationError, save_purchase_voucher
from .serializers import PurchaseInvoiceSerializer, SupplierSerializer


class SmartInventoryReportView(APIView):
    permission_classes = [require_perm("view_inventory"), require_feature("smart_inventory")]

    def get(self, request):
        exp_days = int(request.query_params.get("expiry_days") or 30)
        dead_days = int(request.query_params.get("dead_stock_days") or 60)
        return Response(compute_smart_inventory_report(expiry_days=exp_days, dead_stock_days=dead_days))


class OcrPurchaseListCreateView(APIView):
    permission_classes = [require_perm("create_purchases"), require_feature("ocr_invoice")]

    def get(self, request):
        qs = PurchaseInvoice.objects.prefetch_related("items__product").all()[:50]
        return Response(PurchaseInvoiceSerializer(qs, many=True).data)

    def post(self, request):
        img_bytes = None
        if "file" in request.FILES:
            img_bytes = request.FILES["file"].read()
        raw_text = request.data.get("raw_text", "")
        inv = create_ocr_purchase_draft(image_bytes=img_bytes, raw_text=raw_text, user=request.user)
        return Response(PurchaseInvoiceSerializer(inv).data, status=status.HTTP_201_CREATED)


class PurchaseConfirmView(APIView):
    permission_classes = [require_perm("create_purchases"), require_feature("ocr_invoice")]

    def post(self, request, pk):
        try:
            inv = confirm_purchase_invoice(
                invoice_id=pk,
                verified_items=request.data.get("items"),
                user=request.user,
            )
            return Response(PurchaseInvoiceSerializer(inv).data)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class MobileInventoryCountView(APIView):
    """Submit physical stock count from QR-paired mobile inventory web app or desktop."""

    permission_classes = [permissions.AllowAny, require_feature("mobile_inventory")]

    def post(self, request):
        pair_token = (request.data.get("pair_token") or request.headers.get("X-Pair-Token") or "").strip()
        is_authed = bool(request.user and request.user.is_authenticated and request.user.has_erp_perm("adjust_stock"))
        if not is_authed and pair_token:
            is_authed = PairedDevice.objects.filter(pair_token=pair_token, active=True).exists()
        if not is_authed:
            return Response({"detail": "Authorized user or paired mobile device required."}, status=status.HTTP_401_UNAUTHORIZED)

        prod = Product.objects.get(id=request.data["product_id"])
        counted = quantize_qty(to_decimal(request.data["counted_qty"]))
        delta = quantize_qty(counted - prod.stock_qty)
        if delta == 0:
            return Response({"ok": True, "delta": "0.0000", "new_stock": str(prod.stock_qty)})
        mv = adjust_stock(
            product_id=prod.id,
            qty_delta=delta,
            reason=request.data.get("reason") or "Mobile inventory count reconciliation",
            user=request.user if request.user.is_authenticated else None,
        )
        return Response({"ok": True, "delta": str(delta), "new_stock": str(mv.balance_after)})


class SupplierListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_purchases")()]
        return [require_perm("create_purchases")()]

    def get(self, request):
        return Response(SupplierSerializer(Supplier.objects.all(), many=True).data)

    def post(self, request):
        ser = SupplierSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        sup = ser.save()
        return Response(SupplierSerializer(sup).data, status=status.HTTP_201_CREATED)


class PurchaseVoucherListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_purchases")()]
        return [require_perm("create_purchases")()]

    def get(self, request):
        qs = PurchaseInvoice.objects.select_related("supplier").prefetch_related("items__product", "items__unit").all()[:100]
        return Response(PurchaseInvoiceSerializer(qs, many=True).data)

    def post(self, request):
        try:
            inv = save_purchase_voucher(
                items=request.data.get("items") or [],
                invoice_number=request.data.get("invoice_number", ""),
                supplier_id=request.data.get("supplier") or None,
                supplier_name=request.data.get("supplier_name", ""),
                purchase_date=request.data.get("purchase_date") or None,
                invoice_date=request.data.get("invoice_date") or None,
                po_number=request.data.get("po_number", ""),
                invoice_type=request.data.get("invoice_type", "intra_state"),
                reverse_charge=bool(request.data.get("reverse_charge", False)),
                payment_method=request.data.get("payment_method", "Credit"),
                godown=request.data.get("godown", "Main Godown"),
                freight=request.data.get("freight", "0.00"),
                round_off=request.data.get("round_off", "0.00"),
                tcs_amount=request.data.get("tcs_amount", "0.00"),
                cess_total=request.data.get("cess_total", "0.00"),
                paid_amount=request.data.get("paid_amount"),
                request_id=request.data.get("request_id"),
                user=request.user,
            )
            return Response(PurchaseInvoiceSerializer(inv).data, status=status.HTTP_201_CREATED)
        except (PurchaseValidationError, Exception) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
