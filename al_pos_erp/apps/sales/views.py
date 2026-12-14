"""REST API views for POS checkout, sales history, held sales, and stock movements."""

from __future__ import annotations

import base64
import io
import secrets
from decimal import Decimal
from urllib.parse import urlencode

import qrcode
from django.utils import timezone
from qrcode.image.svg import SvgPathImage
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.decimal_math import quantize_money, to_decimal
from apps.core.permissions import require_feature, require_perm
from apps.core.services import get_or_create_profile, log_audit
from apps.realtime.broadcaster import broadcast_event
from .models import Customer, Expense, HeldSale, Sale, SalesReturn, StockMovement, UpiPaymentIntent
from .serializers import CustomerSerializer, ExpenseSerializer, HeldSaleSerializer, SaleSerializer, SalesReturnSerializer, StockMovementSerializer
from .services import SaleValidationError, adjust_stock, create_sales_return, finalize_sale, void_sale


class SaleListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_sales")()]
        return [require_perm("create_sales")()]

    def get(self, request):
        qs = Sale.objects.select_related("cashier").prefetch_related("items", "payments").all()[:100]
        return Response(SaleSerializer(qs, many=True).data)

    def post(self, request):
        try:
            sale = finalize_sale(
                items=request.data.get("items") or [],
                payments=request.data.get("payments") or [],
                cashier=request.user,
                request_id=request.data.get("request_id"),
                customer_name=request.data.get("customer_name", "Walk-in Customer"),
                invoice_discount=request.data.get("invoice_discount", "0.00"),
                inter_state=bool(request.data.get("inter_state", False)),
                allow_below_cost_override=bool(request.data.get("allow_below_cost_override", False)),
                note=request.data.get("note", ""),
            )
            return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)
        except SaleValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class SalesReturnListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_sales")()]
        return [require_perm("refund_sale")()]

    def get(self, request):
        qs = SalesReturn.objects.prefetch_related("items__unit").all()[:100]
        return Response(SalesReturnSerializer(qs, many=True).data)

    def post(self, request):
        try:
            sr = create_sales_return(
                items=request.data.get("items") or [],
                original_sale_id=request.data.get("original_sale") or None,
                customer_name=request.data.get("customer_name", "Walk-in Customer"),
                invoice_type=request.data.get("invoice_type", "intra_state"),
                refund_method=request.data.get("refund_method", "Cash"),
                round_off=request.data.get("round_off", "0.00"),
                reason=request.data.get("reason", "Customer return"),
                request_id=request.data.get("request_id"),
                cashier=request.user,
            )
            return Response(SalesReturnSerializer(sr).data, status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class SaleVoidView(APIView):
    permission_classes = [require_perm("void_sale")]

    def post(self, request, pk):
        try:
            sale = void_sale(sale_id=pk, reason=request.data.get("reason", "Voided"), user=request.user)
            return Response(SaleSerializer(sale).data)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class CustomerListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_contacts")()]
        return [require_perm("edit_contacts")()]

    def get(self, request):
        return Response(CustomerSerializer(Customer.objects.filter(active=True), many=True).data)

    def post(self, request):
        ser = CustomerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(CustomerSerializer(ser.save()).data, status=status.HTTP_201_CREATED)


class CustomerPaymentView(APIView):
    permission_classes = [require_perm("edit_contacts")]

    def post(self, request, pk):
        cust = Customer.objects.get(pk=pk)
        amt = quantize_money(to_decimal(request.data.get("amount", "0")))
        if amt <= 0:
            return Response({"detail": "Payment amount must be positive."}, status=status.HTTP_400_BAD_REQUEST)
        cust.balance = max(Decimal("0.00"), quantize_money(cust.balance - amt))
        cust.save(update_fields=["balance"])
        log_audit("customer_payment", user=request.user, entity_type="Customer", entity_id=str(cust.id), detail={"amount": str(amt)})
        return Response(CustomerSerializer(cust).data)


class ExpenseListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_reports")()]
        return [require_perm("edit_accounts")()]

    def get(self, request):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        items = list(Expense.objects.select_related("created_by").all()[:200])
        daily = sum((e.amount for e in items if e.date == today), Decimal("0.00"))
        monthly = sum((e.amount for e in items if e.date >= month_start), Decimal("0.00"))
        cats: dict[str, Decimal] = {}
        for e in items:
            cats[e.category] = cats.get(e.category, Decimal("0.00")) + e.amount
        return Response({
            "items": ExpenseSerializer(items, many=True).data,
            "daily_total": str(quantize_money(daily)),
            "monthly_total": str(quantize_money(monthly)),
            "category_totals": [{"category": k, "total": str(quantize_money(v))} for k, v in sorted(cats.items())],
        })

    def post(self, request):
        data = request.data.copy()
        data.setdefault("date", timezone.localdate().isoformat())
        ser = ExpenseSerializer(data=data)
        ser.is_valid(raise_exception=True)
        obj = ser.save(created_by=request.user)
        log_audit("expense_created", user=request.user, entity_type="Expense", entity_id=str(obj.id), detail={"amount": str(obj.amount)})
        return Response(ExpenseSerializer(obj).data, status=status.HTTP_201_CREATED)


class FinancialReportsView(APIView):
    permission_classes = [require_perm("view_reports")]

    def get(self, request):
        from apps.catalog.models import Product

        today = timezone.localdate()
        sales = list(Sale.objects.prefetch_related("items__product", "payments").filter(status="paid"))
        returns = list(SalesReturn.objects.all())
        expenses = list(Expense.objects.all())

        gross_sales = sum((s.total for s in sales), Decimal("0.00"))
        cgst = sum((s.cgst_total for s in sales), Decimal("0.00"))
        sgst = sum((s.sgst_total for s in sales), Decimal("0.00"))
        igst = sum((s.igst_total for s in sales), Decimal("0.00"))
        cogs = Decimal("0.00")
        for s in sales:
            for it in s.items.all():
                cogs += quantize_money(it.base_qty_deducted * it.product.purchase_price)

        refunds_total = sum((r.total_refund for r in returns), Decimal("0.00"))
        expenses_total = sum((e.amount for e in expenses), Decimal("0.00"))
        today_sales = sum((s.total for s in sales if timezone.localtime(s.created_at).date() == today), Decimal("0.00"))

        pay_split: dict[str, Decimal] = {}
        for s in sales:
            for p in s.payments.all():
                pay_split[p.method] = pay_split.get(p.method, Decimal("0.00")) + p.amount

        stock_val = sum((quantize_money(p.stock_qty * p.purchase_price) for p in Product.objects.filter(active=True).exclude(product_type="service")), Decimal("0.00"))
        net_profit = quantize_money(gross_sales - refunds_total - cogs - expenses_total)

        return Response({
            "sales_count": len(sales),
            "today_sales": str(quantize_money(today_sales)),
            "gross_sales": str(quantize_money(gross_sales)),
            "refunds_total": str(quantize_money(refunds_total)),
            "cogs": str(quantize_money(cogs)),
            "expenses_total": str(quantize_money(expenses_total)),
            "net_profit": str(net_profit),
            "gst_summary": {"cgst": str(quantize_money(cgst)), "sgst": str(quantize_money(sgst)), "igst": str(quantize_money(igst))},
            "payment_methods": [{"method": k, "total": str(quantize_money(v))} for k, v in sorted(pay_split.items())],
            "stock_valuation": str(quantize_money(stock_val)),
        })


class UpiQrGenerateView(APIView):
    permission_classes = [require_perm("create_sales"), require_feature("upi_qr")]

    def post(self, request):
        profile = get_or_create_profile()
        vpa = (request.data.get("vpa") or profile.business_upi_id or "").strip()
        if not vpa or "@" not in vpa:
            return Response({"detail": "Configure a valid Business UPI ID (e.g., shop@upi) in Business Settings."}, status=status.HTTP_400_BAD_REQUEST)
        amount = quantize_money(to_decimal(request.data.get("amount", "0")))
        if amount <= 0:
            return Response({"detail": "UPI payment amount must be positive."}, status=status.HTTP_400_BAD_REQUEST)
        payee = (request.data.get("payee_name") or profile.business_upi_name or profile.business_name).strip()
        ref = f"UPI{timezone.now().strftime('%Y%m%d%H%M%S')}{secrets.token_hex(2).upper()}"
        upi_uri = "upi://pay?" + urlencode({"pa": vpa, "pn": payee, "tr": ref, "tn": f"{profile.shop_id} POS", "am": f"{amount:.2f}", "cu": "INR"})
        img = qrcode.make(upi_uri, image_factory=SvgPathImage, box_size=8, border=2)
        buf = io.BytesIO()
        img.save(buf)
        svg = buf.getvalue().decode("utf-8")
        intent = UpiPaymentIntent.objects.create(reference=ref, amount=amount, vpa=vpa, payee_name=payee, upi_uri=upi_uri, qr_svg=svg)
        qr_data_uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
        broadcast_event("customer_display", "upi_qr_show", {"intent_id": str(intent.id), "reference": ref, "amount": f"{amount:.2f}", "vpa": vpa, "qr_data_uri": qr_data_uri})
        return Response({"id": str(intent.id), "reference": ref, "amount": f"{amount:.2f}", "vpa": vpa, "upi_uri": upi_uri, "qr_data_uri": qr_data_uri, "status": intent.status}, status=status.HTTP_201_CREATED)


class UpiQrVerifyView(APIView):
    permission_classes = [require_perm("create_sales"), require_feature("upi_qr")]

    def post(self, request, pk):
        utr = (request.data.get("utr_number") or "").strip()
        if len(utr) < 6 or not utr.isalnum():
            return Response({"detail": "Valid UTR / RRN transaction reference (min 6 alphanumeric chars) is required to authorize UPI payment."}, status=status.HTTP_400_BAD_REQUEST)
        intent = UpiPaymentIntent.objects.get(pk=pk)
        if intent.status == "verified":
            return Response({"id": str(intent.id), "status": intent.status, "utr_number": intent.utr_number})
        intent.status = "verified"
        intent.utr_number = utr.upper()
        intent.verified_by = request.user
        intent.verified_at = timezone.now()
        intent.save()
        log_audit("upi_payment_verified", user=request.user, entity_type="UpiPaymentIntent", entity_id=str(intent.id), detail={"ref": intent.reference, "utr": intent.utr_number, "amount": str(intent.amount)})
        broadcast_event("customer_display", "upi_qr_verified", {"intent_id": str(intent.id), "reference": intent.reference, "utr": intent.utr_number})
        return Response({"id": str(intent.id), "reference": intent.reference, "status": intent.status, "utr_number": intent.utr_number})


class HeldSaleListCreateView(APIView):
    permission_classes = [require_perm("create_sales")]

    def get(self, request):
        return Response(HeldSaleSerializer(HeldSale.objects.all(), many=True).data)

    def post(self, request):
        ser = HeldSaleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        held = ser.save(cashier=request.user)
        return Response(HeldSaleSerializer(held).data, status=status.HTTP_201_CREATED)


class HeldSaleDeleteView(APIView):
    permission_classes = [require_perm("create_sales")]

    def delete(self, request, pk):
        HeldSale.objects.filter(id=pk).delete()
        return Response({"ok": True})


class StockMovementListAdjustView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_inventory")()]
        return [require_perm("adjust_stock")()]

    def get(self, request):
        qs = StockMovement.objects.select_related("product", "product__base_unit", "user").all()[:200]
        return Response(StockMovementSerializer(qs, many=True).data)

    def post(self, request):
        try:
            mv = adjust_stock(
                product_id=request.data["product_id"],
                qty_delta=request.data["qty_delta"],
                reason=request.data.get("reason", "Manual adjustment"),
                user=request.user,
            )
            return Response(StockMovementSerializer(mv).data, status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class SalesReturnListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_sales")()]
        return [require_perm("refund_sale")()]

    def get(self, request):
        qs = SalesReturn.objects.prefetch_related("items__unit").all()[:100]
        return Response(SalesReturnSerializer(qs, many=True).data)

    def post(self, request):
        try:
            sr = create_sales_return(
                items=request.data.get("items") or [],
                original_sale_id=request.data.get("original_sale") or None,
                customer_name=request.data.get("customer_name", "Walk-in Customer"),
                invoice_type=request.data.get("invoice_type", "intra_state"),
                refund_method=request.data.get("refund_method", "Cash"),
                round_off=request.data.get("round_off", "0.00"),
                reason=request.data.get("reason", "Customer return"),
                request_id=request.data.get("request_id"),
                cashier=request.user,
            )
            return Response(SalesReturnSerializer(sr).data, status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class SaleVoidView(APIView):
    permission_classes = [require_perm("void_sale")]

    def post(self, request, pk):
        try:
            sale = void_sale(sale_id=pk, reason=request.data.get("reason", "Voided"), user=request.user)
            return Response(SaleSerializer(sale).data)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class CustomerListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_contacts")()]
        return [require_perm("edit_contacts")()]

    def get(self, request):
        return Response(CustomerSerializer(Customer.objects.filter(active=True), many=True).data)

    def post(self, request):
        ser = CustomerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(CustomerSerializer(ser.save()).data, status=status.HTTP_201_CREATED)


class CustomerPaymentView(APIView):
    permission_classes = [require_perm("edit_contacts")]

    def post(self, request, pk):
        cust = Customer.objects.get(pk=pk)
        amt = quantize_money(to_decimal(request.data.get("amount", "0")))
        if amt <= 0:
            return Response({"detail": "Payment amount must be positive."}, status=status.HTTP_400_BAD_REQUEST)
        cust.balance = max(Decimal("0.00"), quantize_money(cust.balance - amt))
        cust.save(update_fields=["balance"])
        log_audit("customer_payment", user=request.user, entity_type="Customer", entity_id=str(cust.id), detail={"amount": str(amt)})
        return Response(CustomerSerializer(cust).data)


class ExpenseListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_reports")()]
        return [require_perm("edit_accounts")()]

    def get(self, request):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        items = list(Expense.objects.select_related("created_by").all()[:200])
        daily = sum((e.amount for e in items if e.date == today), Decimal("0.00"))
        monthly = sum((e.amount for e in items if e.date >= month_start), Decimal("0.00"))
        cats: dict[str, Decimal] = {}
        for e in items:
            cats[e.category] = cats.get(e.category, Decimal("0.00")) + e.amount
        return Response({
            "items": ExpenseSerializer(items, many=True).data,
            "daily_total": str(quantize_money(daily)),
            "monthly_total": str(quantize_money(monthly)),
            "category_totals": [{"category": k, "total": str(quantize_money(v))} for k, v in sorted(cats.items())],
        })

    def post(self, request):
        data = request.data.copy()
        data.setdefault("date", timezone.localdate().isoformat())
        ser = ExpenseSerializer(data=data)
        ser.is_valid(raise_exception=True)
        obj = ser.save(created_by=request.user)
        log_audit("expense_created", user=request.user, entity_type="Expense", entity_id=str(obj.id), detail={"amount": str(obj.amount)})
        return Response(ExpenseSerializer(obj).data, status=status.HTTP_201_CREATED)


class FinancialReportsView(APIView):
    permission_classes = [require_perm("view_reports")]

    def get(self, request):
        from apps.catalog.models import Product

        today = timezone.localdate()
        sales = list(Sale.objects.prefetch_related("items__product", "payments").filter(status="paid"))
        returns = list(SalesReturn.objects.all())
        expenses = list(Expense.objects.all())

        gross_sales = sum((s.total for s in sales), Decimal("0.00"))
        cgst = sum((s.cgst_total for s in sales), Decimal("0.00"))
        sgst = sum((s.sgst_total for s in sales), Decimal("0.00"))
        igst = sum((s.igst_total for s in sales), Decimal("0.00"))
        cogs = Decimal("0.00")
        for s in sales:
            for it in s.items.all():
                cogs += quantize_money(it.base_qty_deducted * it.product.purchase_price)

        refunds_total = sum((r.total_refund for r in returns), Decimal("0.00"))
        expenses_total = sum((e.amount for e in expenses), Decimal("0.00"))
        today_sales = sum((s.total for s in sales if timezone.localtime(s.created_at).date() == today), Decimal("0.00"))

        pay_split: dict[str, Decimal] = {}
        for s in sales:
            for p in s.payments.all():
                pay_split[p.method] = pay_split.get(p.method, Decimal("0.00")) + p.amount

        stock_val = sum((quantize_money(p.stock_qty * p.purchase_price) for p in Product.objects.filter(active=True).exclude(product_type="service")), Decimal("0.00"))
        net_profit = quantize_money(gross_sales - refunds_total - cogs - expenses_total)

        return Response({
            "sales_count": len(sales),
            "today_sales": str(quantize_money(today_sales)),
            "gross_sales": str(quantize_money(gross_sales)),
            "refunds_total": str(quantize_money(refunds_total)),
            "cogs": str(quantize_money(cogs)),
            "expenses_total": str(quantize_money(expenses_total)),
            "net_profit": str(net_profit),
            "gst_summary": {"cgst": str(quantize_money(cgst)), "sgst": str(quantize_money(sgst)), "igst": str(quantize_money(igst))},
            "payment_methods": [{"method": k, "total": str(quantize_money(v))} for k, v in sorted(pay_split.items())],
            "stock_valuation": str(quantize_money(stock_val)),
        })
