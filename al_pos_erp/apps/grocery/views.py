"""REST API views for grocery PLU, barcode rules, barcode scanning, repacking, and weight label studio."""

from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.core.permissions import require_feature, require_perm
from apps.core.services import log_audit
from .barcode_parser import BarcodeParseError, ensure_default_barcode_rules, resolve_scanned_barcode
from .labels import ensure_default_label_templates, generate_weight_label
from .models import BarcodeParsingRule, LabelTemplate, PackagedStock, PluEntry, RepackBatch
from .serializers import (
    BarcodeParsingRuleSerializer,
    LabelTemplateSerializer,
    PackagedStockSerializer,
    PluEntrySerializer,
    RepackBatchSerializer,
)
from .services import RepackError, execute_repack, reverse_repack


class BarcodeRuleListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("manage_settings")()]

    def get(self, request):
        ensure_default_barcode_rules()
        return Response(BarcodeParsingRuleSerializer(BarcodeParsingRule.objects.all(), many=True).data)

    def post(self, request):
        ser = BarcodeParsingRuleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        rule = ser.save()
        return Response(BarcodeParsingRuleSerializer(rule).data, status=status.HTTP_201_CREATED)


class BarcodeScanResolveView(APIView):
    """Universal scanner endpoint: resolves standard, fixed-pack, variable-weight EAN-13, price-embedded EAN-13 & common weighted barcodes."""

    permission_classes = [require_perm("view_products")]

    def get(self, request):
        code = request.query_params.get("code", "")
        try:
            hit = resolve_scanned_barcode(code)
        except BarcodeParseError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if not hit:
            return Response({"detail": f"Barcode '{code}' not recognized."}, status=status.HTTP_404_NOT_FOUND)

        prod = hit["product"]
        return Response(
            {
                "scan_mode": hit["scan_mode"],
                "requires_weight_prompt": hit["requires_weight_prompt"],
                "barcode_scanned": hit["barcode_scanned"],
                "product": {
                    "id": str(prod.id),
                    "name": prod.name,
                    "name_ml": prod.name_ml,
                    "sku": prod.sku,
                    "product_type": prod.product_type,
                    "inventory_mode": prod.inventory_mode,
                    "allow_fractional_qty": prod.allow_fractional_qty,
                    "is_variable_weight": prod.is_variable_weight,
                    "base_unit": str(prod.base_unit_id),
                    "base_unit_code": prod.base_unit.code,
                    "retail_price": str(prod.retail_price),
                    "wholesale_price": str(prod.wholesale_price),
                    "gst_rate": str(prod.gst_rate),
                    "gst_inclusive": prod.gst_inclusive,
                    "stock_qty": str(prod.stock_qty),
                    "default_tare_qty": str(prod.default_tare_qty),
                    "quick_weight_presets": prod.quick_weight_presets or ["0.100", "0.250", "0.500", "1.000", "2.000", "5.000"],
                    "plu_code": prod.plu_code,
                },
                "variant": (
                    {"id": str(hit["variant"].id), "variant_name": hit["variant"].variant_name, "sku": hit["variant"].sku}
                    if hit["variant"]
                    else None
                ),
                "packaged_stock": PackagedStockSerializer(hit["packaged_stock"]).data if hit["packaged_stock"] else None,
                "unit": {"id": str(hit["unit"].id), "code": hit["unit"].code, "name": hit["unit"].name},
                "quantity": str(hit["quantity"]),
                "tare_weight": str(hit["tare_weight"]),
                "unit_price": str(hit["unit_price"]),
                "line_total_override": str(hit["line_total_override"]) if hit["line_total_override"] is not None else None,
                "rule_name": hit.get("rule_name"),
            }
        )


class PluListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("edit_products")()]

    def get(self, request):
        qs = PluEntry.objects.select_related("product", "unit").all()
        return Response(PluEntrySerializer(qs, many=True).data)

    def post(self, request):
        data = request.data.copy()
        if not data.get("unit") and data.get("product"):
            prod = Product.objects.select_related("base_unit").get(id=data["product"])
            data["unit"] = str(prod.base_unit_id)
        ser = PluEntrySerializer(data=data)
        ser.is_valid(raise_exception=True)
        entry = ser.save()
        # Keep product.plu_code synchronized cleanly
        if entry.product.plu_code != entry.plu_code:
            Product.objects.filter(id=entry.product_id).update(plu_code=entry.plu_code)
        log_audit("plu_saved", user=request.user, entity_type="PluEntry", entity_id=str(entry.id), detail={"plu": entry.plu_code})
        return Response(PluEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class PackagedStockListView(APIView):
    permission_classes = [require_perm("view_inventory")]

    def get(self, request):
        qs = PackagedStock.objects.select_related("product", "unit").all()[:200]
        return Response(PackagedStockSerializer(qs, many=True).data)


class RepackListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_inventory")(), require_feature("repacking")()]
        return [require_perm("repack_stock")(), require_feature("repacking")()]

    def get(self, request):
        qs = RepackBatch.objects.select_related("bulk_product", "bulk_product__base_unit").prefetch_related("outputs").all()[:100]
        return Response(RepackBatchSerializer(qs, many=True).data)

    def post(self, request):
        try:
            batch = execute_repack(
                bulk_product_id=request.data["bulk_product"],
                outputs=request.data.get("outputs") or [],
                wastage_qty=request.data.get("wastage_qty", "0"),
                packaging_cost=request.data.get("packaging_cost", "0"),
                request_id=request.data.get("request_id"),
                note=request.data.get("note", ""),
                user=request.user,
            )
            return Response(RepackBatchSerializer(batch).data, status=status.HTTP_201_CREATED)
        except (RepackError, KeyError, ValueError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RepackReverseView(APIView):
    permission_classes = [require_perm("repack_stock")]

    def post(self, request, pk):
        try:
            batch = reverse_repack(
                repack_batch_id=pk,
                reason=request.data.get("reason", "Manual reversal"),
                user=request.user,
            )
            return Response(RepackBatchSerializer(batch).data)
        except RepackError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class LabelTemplateListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("edit_products")()]

    def get(self, request):
        ensure_default_label_templates()
        return Response(LabelTemplateSerializer(LabelTemplate.objects.all(), many=True).data)

    def post(self, request):
        ser = LabelTemplateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        tpl = ser.save()
        return Response(LabelTemplateSerializer(tpl).data, status=status.HTTP_201_CREATED)


class WeightLabelGenerateView(APIView):
    permission_classes = [require_perm("view_products")]

    def post(self, request):
        try:
            result = generate_weight_label(
                product_id=request.data["product_id"],
                weight_qty=request.data["weight_qty"],
                tare_qty=request.data.get("tare_qty", "0"),
                template_id=request.data.get("template_id"),
                barcode_format=request.data.get("barcode_format"),
                shelf_life_days=request.data.get("shelf_life_days"),
                custom_width_mm=request.data.get("custom_width_mm"),
                custom_height_mm=request.data.get("custom_height_mm"),
            )
            return Response(result)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
