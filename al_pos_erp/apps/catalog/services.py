"""Catalog business logic: default units, exact base-unit conversion, barcode lookup, and price history."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.db import transaction

from apps.core.decimal_math import quantize_qty, to_decimal
from .models import (
    PriceHistory,
    Product,
    ProductBarcode,
    ProductUnitConversion,
    ProductVariant,
    UnitOfMeasure,
)

BUILTIN_UNITS = [
    ("pcs", "Pieces", "count", None, Decimal("1.000000"), False),
    ("doz", "Dozen (12 pcs)", "count", "pcs", Decimal("12.000000"), False),
    ("g", "Gram", "weight", None, Decimal("1.000000"), True),
    ("kg", "Kilogram", "weight", "g", Decimal("1000.000000"), True),
    ("ml", "Millilitre", "volume", None, Decimal("1.000000"), True),
    ("l", "Litre", "volume", "ml", Decimal("1000.000000"), True),
    ("cm", "Centimetre", "length", None, Decimal("1.000000"), True),
    ("m", "Metre", "length", "cm", Decimal("100.000000"), True),
    ("pkt", "Packet", "pack", "pcs", Decimal("1.000000"), False),
    ("box", "Box", "pack", "pcs", Decimal("1.000000"), False),
    ("ctn", "Carton", "pack", "pcs", Decimal("1.000000"), False),
    ("roll", "Roll", "pack", "m", Decimal("1.000000"), True),
]


def ensure_default_units() -> None:
    by_code: dict[str, UnitOfMeasure] = {}
    for code, name, family, base_code, factor, allow_dec in BUILTIN_UNITS:
        base_obj = by_code.get(base_code) if base_code else None
        unit, _ = UnitOfMeasure.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "family": family,
                "base_unit": base_obj,
                "conversion_factor": factor,
                "allow_decimal": allow_dec,
                "is_builtin": True,
            },
        )
        by_code[code] = unit


def convert_quantity(
    *,
    quantity,
    from_unit: UnitOfMeasure,
    to_unit: UnitOfMeasure,
    product: Optional[Product] = None,
) -> Decimal:
    """Convert quantities across units cleanly using exact Decimal arithmetic (no floats)."""
    qty = to_decimal(quantity)
    if from_unit.id == to_unit.id:
        return quantize_qty(qty)

    # Check product-specific conversion ratios first when converting to/from product.base_unit
    if product is not None:
        if to_unit.id == product.base_unit_id:
            conv = ProductUnitConversion.objects.filter(product=product, from_unit=from_unit).first()
            if conv:
                return quantize_qty(qty * conv.factor_to_base)
        if from_unit.id == product.base_unit_id:
            conv = ProductUnitConversion.objects.filter(product=product, from_unit=to_unit).first()
            if conv:
                return (qty / conv.factor_to_base).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    def _to_root(unit: UnitOfMeasure) -> tuple[UnitOfMeasure, Decimal]:
        factor = Decimal("1")
        cur = unit
        seen = set()
        while cur.base_unit_id is not None:
            if cur.id in seen:
                raise ValueError("Circular unit definition detected.")
            seen.add(cur.id)
            factor = factor * cur.conversion_factor
            cur = cur.base_unit
        return cur, factor

    root_from, f_from = _to_root(from_unit)
    root_to, f_to = _to_root(to_unit)
    if root_from.id != root_to.id:
        raise ValueError(f"Incompatible unit families: cannot convert '{from_unit.code}' to '{to_unit.code}'.")

    in_root = qty * f_from
    return (in_root / f_to).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def lookup_by_barcode(code: str) -> Optional[dict]:
    """Resolve exact barcode across ProductBarcode, Product.primary_barcode, and ProductVariant.barcode."""
    clean = (code or "").strip()
    if not clean:
        return None
    pb = ProductBarcode.objects.select_related("product", "variant", "unit").filter(barcode=clean).first()
    if pb:
        return {"product": pb.product, "variant": pb.variant, "unit": pb.unit or pb.product.base_unit}
    variant = ProductVariant.objects.select_related("product", "product__base_unit").filter(barcode=clean).first()
    if variant:
        return {"product": variant.product, "variant": variant, "unit": variant.product.base_unit}
    prod = Product.objects.select_related("base_unit").filter(primary_barcode=clean).first()
    if prod:
        return {"product": prod, "variant": None, "unit": prod.base_unit}
    return None


@transaction.atomic
def record_price_history(
    product: Product,
    *,
    variant: Optional[ProductVariant] = None,
    user=None,
    reason: str = "Catalog update",
) -> PriceHistory:
    target = variant or product
    return PriceHistory.objects.create(
        product=product,
        variant=variant,
        changed_by=user if (user and getattr(user, "is_authenticated", False)) else None,
        purchase_price=target.purchase_price,
        retail_price=target.retail_price,
        wholesale_price=target.wholesale_price,
        mrp=target.mrp,
        gst_rate=product.gst_rate,
        reason=reason,
    )
