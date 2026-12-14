"""REST API views for Universal Product Engine."""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import require_perm
from apps.core.services import log_audit
from .models import (
    Category,
    PriceHistory,
    Product,
    ProductBarcode,
    ProductCustomerPrice,
    ProductUnitConversion,
    ProductVariant,
    UnitOfMeasure,
)
from .serializers import (
    CategorySerializer,
    PriceHistorySerializer,
    ProductBarcodeSerializer,
    ProductCustomerPriceSerializer,
    ProductSerializer,
    ProductUnitConversionSerializer,
    ProductVariantSerializer,
    UnitOfMeasureSerializer,
)
from .services import convert_quantity, ensure_default_units, lookup_by_barcode, record_price_history


class UnitListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("edit_products")()]

    def get(self, request):
        ensure_default_units()
        return Response(UnitOfMeasureSerializer(UnitOfMeasure.objects.all(), many=True).data)

    def post(self, request):
        ensure_default_units()
        ser = UnitOfMeasureSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        unit = ser.save(is_builtin=False)
        return Response(UnitOfMeasureSerializer(unit).data, status=status.HTTP_201_CREATED)


class UnitConvertView(APIView):
    permission_classes = [require_perm("view_products")]

    def post(self, request):
        try:
            qty = request.data.get("quantity", "1")
            from_unit = UnitOfMeasure.objects.get(id=request.data["from_unit"])
            to_unit = UnitOfMeasure.objects.get(id=request.data["to_unit"])
            prod = None
            if request.data.get("product"):
                prod = Product.objects.select_related("base_unit").get(id=request.data["product"])
            result = convert_quantity(quantity=qty, from_unit=from_unit, to_unit=to_unit, product=prod)
            return Response({"quantity": str(result), "unit_code": to_unit.code})
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class CategoryListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("edit_products")()]

    def get(self, request):
        return Response(CategorySerializer(Category.objects.all(), many=True).data)

    def post(self, request):
        ser = CategorySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cat = ser.save()
        log_audit("category_created", user=request.user, entity_type="Category", entity_id=str(cat.id), detail={"name": cat.name})
        return Response(CategorySerializer(cat).data, status=status.HTTP_201_CREATED)


class ProductListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("edit_products")()]

    def get(self, request):
        ensure_default_units()
        q = (request.query_params.get("q") or "").strip()
        ptype = (request.query_params.get("product_type") or "").strip()
        cat_id = (request.query_params.get("category") or "").strip()
        qs = Product.objects.select_related("category", "base_unit").prefetch_related(
            "barcodes", "variants", "unit_conversions", "customer_prices", "components"
        )
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(name_ml__icontains=q)
                | Q(sku__icontains=q)
                | Q(primary_barcode__icontains=q)
                | Q(hsn_sac__icontains=q)
                | Q(barcodes__barcode__icontains=q)
                | Q(variants__sku__icontains=q)
                | Q(variants__barcode__icontains=q)
            ).distinct()
        if ptype:
            qs = qs.filter(product_type=ptype)
        if cat_id:
            qs = qs.filter(category_id=cat_id)
        return Response(ProductSerializer(qs[:300], many=True).data)

    def post(self, request):
        ensure_default_units()
        data = request.data.copy()
        if not data.get("base_unit"):
            pcs = UnitOfMeasure.objects.filter(code="pcs").first()
            if pcs:
                data["base_unit"] = str(pcs.id)
        if not (data.get("primary_barcode") or "").strip():
            data["primary_barcode"] = None
        if "plu_code" in data and not (data.get("plu_code") or "").strip():
            data["plu_code"] = None
        if data.get("product_type") in ("loose", "weighted", "length") or data.get("is_variable_weight"):
            data.setdefault("allow_fractional_qty", True)
            if not data.get("quick_weight_presets"):
                data["quick_weight_presets"] = ["0.100", "0.250", "0.500", "1.000", "2.000", "5.000"]

        ser = ProductSerializer(data=data)
        ser.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                prod = ser.save()
                if prod.primary_barcode:
                    ProductBarcode.objects.create(
                        product=prod,
                        unit=prod.base_unit,
                        barcode=prod.primary_barcode,
                        is_primary=True,
                        label_note="Primary",
                    )
                for extra_code in request.data.get("extra_barcodes", []) or []:
                    if isinstance(extra_code, dict):
                        code = str(extra_code.get("barcode") or "").strip()
                        if code:
                            ProductBarcode.objects.create(
                                product=prod,
                                unit_id=extra_code.get("unit") or prod.base_unit_id,
                                barcode=code,
                                fixed_weight_qty=extra_code.get("fixed_weight_qty"),
                                price_override=extra_code.get("price_override"),
                                package_sku=extra_code.get("package_sku", ""),
                                label_note=extra_code.get("label_note", ""),
                            )
                    else:
                        code = str(extra_code).strip()
                        if code and code != prod.primary_barcode:
                            ProductBarcode.objects.create(product=prod, unit=prod.base_unit, barcode=code)
                for fb in request.data.get("fixed_barcodes", []) or []:
                    code = str(fb.get("barcode") or "").strip()
                    if code:
                        ProductBarcode.objects.create(
                            product=prod,
                            unit_id=fb.get("unit") or prod.base_unit_id,
                            barcode=code,
                            fixed_weight_qty=fb.get("fixed_weight_qty"),
                            price_override=fb.get("price_override"),
                            package_sku=fb.get("package_sku", ""),
                            label_note=fb.get("label_note", "Fixed pack"),
                        )
                if prod.plu_code:
                    from apps.grocery.services import ensure_product_plu
                    ensure_product_plu(prod)
                for v in request.data.get("variants", []) or []:
                    ProductVariant.objects.create(
                        product=prod,
                        variant_name=v.get("variant_name") or f"{v.get('size', '')} {v.get('colour', '')}".strip() or prod.name,
                        sku=v["sku"],
                        barcode=(v.get("barcode") or "").strip() or None,
                        size=v.get("size", ""),
                        colour=v.get("colour", ""),
                        design=v.get("design", ""),
                        fabric=v.get("fabric", ""),
                        attributes=v.get("attributes") or {},
                        mrp=v.get("mrp", prod.mrp),
                        purchase_price=v.get("purchase_price", prod.purchase_price),
                        retail_price=v.get("retail_price", prod.retail_price),
                        wholesale_price=v.get("wholesale_price", prod.wholesale_price),
                        stock_qty=v.get("stock_qty", 0),
                    )
                for uc in request.data.get("unit_conversions", []) or []:
                    ProductUnitConversion.objects.create(
                        product=prod,
                        from_unit_id=uc["from_unit"],
                        factor_to_base=uc["factor_to_base"],
                        retail_price=uc.get("retail_price"),
                        wholesale_price=uc.get("wholesale_price"),
                    )
                for cp in request.data.get("customer_prices", []) or []:
                    ProductCustomerPrice.objects.create(
                        product=prod,
                        customer_code=cp["customer_code"],
                        customer_name=cp["customer_name"],
                        price=cp["price"],
                        min_qty=cp.get("min_qty", 1),
                    )
                record_price_history(prod, user=request.user, reason="Initial product price")
                log_audit("product_created", user=request.user, entity_type="Product", entity_id=str(prod.id), detail={"sku": prod.sku, "name": prod.name})
        except IntegrityError as exc:
            return Response({"detail": f"Duplicate SKU or barcode: {exc}"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ProductSerializer(prod).data, status=status.HTTP_201_CREATED)


class ProductDetailView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        if self.request.method == "DELETE":
            return [require_perm("delete_products")()]
        return [require_perm("edit_products")()]

    def get(self, request, pk):
        prod = Product.objects.select_related("category", "base_unit").prefetch_related(
            "barcodes", "variants", "unit_conversions", "customer_prices", "components"
        ).get(pk=pk)
        data = ProductSerializer(prod).data
        data["price_history"] = PriceHistorySerializer(prod.price_history.all()[:50], many=True).data
        return Response(data)

    def patch(self, request, pk):
        prod = Product.objects.get(pk=pk)
        old_prices = (prod.purchase_price, prod.retail_price, prod.wholesale_price, prod.mrp, prod.gst_rate)
        data = request.data.copy()
        if "primary_barcode" in data and not (data.get("primary_barcode") or "").strip():
            data["primary_barcode"] = None
        if "plu_code" in data and not (data.get("plu_code") or "").strip():
            data["plu_code"] = None
        ser = ProductSerializer(prod, data=data, partial=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            prod = ser.save()
            if prod.plu_code:
                from apps.grocery.services import ensure_product_plu
                ensure_product_plu(prod)
            new_prices = (prod.purchase_price, prod.retail_price, prod.wholesale_price, prod.mrp, prod.gst_rate)
            if new_prices != old_prices:
                record_price_history(prod, user=request.user, reason=request.data.get("price_reason", "Updated product price"))
            log_audit("product_updated", user=request.user, entity_type="Product", entity_id=str(prod.id), detail={"sku": prod.sku})
        return Response(ProductSerializer(prod).data)

    def delete(self, request, pk):
        prod = Product.objects.get(pk=pk)
        prod.active = False
        prod.save(update_fields=["active", "updated_at"])
        log_audit("product_archived", user=request.user, entity_type="Product", entity_id=str(prod.id), detail={"sku": prod.sku})
        return Response({"ok": True, "archived": True})


class BarcodeLookupView(APIView):
    permission_classes = [require_perm("view_products")]

    def get(self, request):
        code = request.query_params.get("code", "")
        hit = lookup_by_barcode(code)
        if not hit:
            return Response({"detail": "Barcode not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "product": ProductSerializer(hit["product"]).data,
                "variant": ProductVariantSerializer(hit["variant"]).data if hit["variant"] else None,
                "unit": UnitOfMeasureSerializer(hit["unit"]).data,
            }
        )


class ProductSubResourceView(APIView):
    """Attach additional barcodes, unit conversions, variants, or customer prices cleanly."""

    permission_classes = [require_perm("edit_products")]

    def post(self, request, pk, resource: str):
        prod = Product.objects.get(pk=pk)
        if resource == "barcodes":
            ser = ProductBarcodeSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            obj = ser.save(product=prod)
            return Response(ProductBarcodeSerializer(obj).data, status=status.HTTP_201_CREATED)
        if resource == "unit-conversions":
            ser = ProductUnitConversionSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            obj = ser.save(product=prod)
            return Response(ProductUnitConversionSerializer(obj).data, status=status.HTTP_201_CREATED)
        if resource == "customer-prices":
            ser = ProductCustomerPriceSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            obj = ser.save(product=prod)
            return Response(ProductCustomerPriceSerializer(obj).data, status=status.HTTP_201_CREATED)
        if resource == "variants":
            ser = ProductVariantSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            obj = ser.save(product=prod)
            return Response(ProductVariantSerializer(obj).data, status=status.HTTP_201_CREATED)
        return Response({"detail": "Unknown sub-resource."}, status=status.HTTP_404_NOT_FOUND)
