"""Configurable EAN-13 variable-weight, price-embedded, fixed-pack & common barcode parsing engine."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from apps.catalog.models import Product, ProductBarcode, ProductVariant, UnitOfMeasure
from apps.core.decimal_math import quantize_money, quantize_qty, to_decimal
from .models import BarcodeParsingRule, PackagedStock, PluEntry


class BarcodeParseError(ValueError):
    """Raised when a scanned barcode matches a dynamic rule or format but is malformed or invalid."""


def compute_ean13_check_digit(twelve_digits: str) -> str:
    """Compute the standard GS1 EAN-13 check digit from the first 12 digits."""
    if len(twelve_digits) != 12 or not twelve_digits.isdigit():
        raise BarcodeParseError("EAN-13 base payload must contain exactly 12 digits.")
    total = 0
    for idx, ch in enumerate(twelve_digits):
        d = int(ch)
        total += d if idx % 2 == 0 else d * 3
    return str((10 - (total % 10)) % 10)


def validate_ean13(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    return compute_ean13_check_digit(code[:12]) == code[12]


def ensure_default_barcode_rules() -> None:
    defaults = [
        {
            "name": "Standard Variable Weight EAN-13 (21)",
            "prefix": "21",
            "barcode_length": 13,
            "rule_kind": "variable_weight",
            "plu_start": 2,
            "plu_length": 5,
            "value_start": 7,
            "value_length": 5,
            "value_divisor": Decimal("1000.000000"),
            "target_unit_code": "kg",
            "verify_check_digit": True,
            "priority": 10,
            "active": True,
        },
        {
            "name": "Standard Price Embedded EAN-13 (22)",
            "prefix": "22",
            "barcode_length": 13,
            "rule_kind": "price_embedded",
            "plu_start": 2,
            "plu_length": 5,
            "value_start": 7,
            "value_length": 5,
            "value_divisor": Decimal("100.000000"),
            "target_unit_code": "kg",
            "verify_check_digit": True,
            "priority": 20,
            "active": True,
        },
    ]
    for item in defaults:
        BarcodeParsingRule.objects.get_or_create(prefix=item["prefix"], rule_kind=item["rule_kind"], defaults=item)


def build_variable_weight_ean13(prefix: str, plu_code: str, weight_qty, divisor=Decimal("1000")) -> str:
    """Encode a product PLU + exact weight into a valid 13-digit EAN-13 barcode."""
    p = "".join(c for c in (plu_code or "") if c.isdigit()).zfill(5)[-5:]
    w_dec = to_decimal(weight_qty)
    if w_dec <= 0:
        raise BarcodeParseError("Weight must be greater than zero.")
    scaled = int((w_dec * to_decimal(divisor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if scaled <= 0 or scaled > 99999:
        raise BarcodeParseError("Weight exceeds 5-digit EAN-13 capacity (0.001 to 99.999).")
    pref = (prefix or "21")[:2].zfill(2)
    base12 = f"{pref}{p}{scaled:05d}"
    return base12 + compute_ean13_check_digit(base12)


def build_price_embedded_ean13(prefix: str, plu_code: str, total_price, divisor=Decimal("100")) -> str:
    """Encode a product PLU + exact total price into a valid 13-digit EAN-13 barcode."""
    p = "".join(c for c in (plu_code or "") if c.isdigit()).zfill(5)[-5:]
    price_dec = quantize_money(total_price)
    if price_dec <= 0:
        raise BarcodeParseError("Price must be greater than zero.")
    scaled = int((price_dec * to_decimal(divisor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if scaled <= 0 or scaled > 99999:
        raise BarcodeParseError("Embedded price exceeds 5-digit EAN-13 capacity (max 999.99).")
    pref = (prefix or "22")[:2].zfill(2)
    base12 = f"{pref}{p}{scaled:05d}"
    return base12 + compute_ean13_check_digit(base12)


def _resolve_plu(plu_digits: str) -> tuple[Product, Optional[ProductVariant], UnitOfMeasure, Decimal, Optional[Decimal]]:
    plu = PluEntry.objects.select_related("product", "product__base_unit", "variant", "unit").filter(
        plu_code=plu_digits, active=True
    ).first()
    if plu:
        return plu.product, plu.variant, plu.unit, plu.tare_weight, plu.price_override

    stripped = plu_digits.lstrip("0") or "0"
    plu = PluEntry.objects.select_related("product", "product__base_unit", "variant", "unit").filter(
        plu_code=stripped, active=True
    ).first()
    if plu:
        return plu.product, plu.variant, plu.unit, plu.tare_weight, plu.price_override

    prod = Product.objects.select_related("base_unit").filter(plu_code__in=[plu_digits, stripped], active=True).first()
    if prod:
        return prod, None, prod.base_unit, prod.default_tare_qty, None
    raise BarcodeParseError(f"PLU '{plu_digits}' is not mapped to any active product.")


def resolve_scanned_barcode(raw_code: str) -> Optional[dict]:
    """
    Universal offline barcode resolver supporting:
    1. Fixed-weight packaged stock batches (PackagedStock) & fixed-weight ProductBarcode
    2. Dynamic EAN-13 variable-weight barcodes (rule prefix e.g. 21)
    3. Dynamic EAN-13 price-embedded barcodes (rule prefix e.g. 22)
    4. Single common weight-based barcode -> sets requires_weight_prompt=True
    5. Standard & variant barcodes -> quantity=1
    """
    code = (raw_code or "").strip()
    if not code:
        raise BarcodeParseError("Barcode is empty.")

    # 1. Exact packaged batch barcode (separate packaged inventory from repacking)
    pack = PackagedStock.objects.select_related("product", "product__base_unit", "unit").filter(
        barcode=code, active=True
    ).first()
    if pack:
        return {
            "scan_mode": "fixed_pack",
            "requires_weight_prompt": False,
            "product": pack.product,
            "variant": None,
            "packaged_stock": pack,
            "unit": pack.unit,
            "quantity": Decimal("1.0000"),
            "pack_weight": pack.pack_weight,
            "tare_weight": Decimal("0.0000"),
            "unit_price": pack.selling_price,
            "line_total_override": pack.selling_price,
            "barcode_scanned": code,
        }

    # 2. Exact fixed-weight or multi-barcode entry in ProductBarcode
    pb = ProductBarcode.objects.select_related("product", "product__base_unit", "variant", "unit").filter(
        barcode=code
    ).first()
    if pb:
        prod = pb.product
        unit = pb.unit or prod.base_unit
        if pb.fixed_weight_qty is not None:
            qty = quantize_qty(pb.fixed_weight_qty)
            if qty <= 0:
                raise BarcodeParseError("Fixed package weight must be positive.")
            rate = pb.price_override if pb.price_override is not None else (
                pb.variant.retail_price if pb.variant else prod.retail_price
            )
            return {
                "scan_mode": "fixed_pack",
                "requires_weight_prompt": False,
                "product": prod,
                "variant": pb.variant,
                "packaged_stock": None,
                "unit": unit,
                "quantity": qty,
                "pack_weight": qty,
                "tare_weight": Decimal("0.0000"),
                "unit_price": rate,
                "line_total_override": None if pb.price_override is None else pb.price_override,
                "barcode_scanned": code,
            }
        requires_prompt = bool(prod.is_variable_weight or prod.product_type in ("loose", "weighted", "length"))
        return {
            "scan_mode": "common_weight_prompt" if requires_prompt else "standard",
            "requires_weight_prompt": requires_prompt,
            "product": prod,
            "variant": pb.variant,
            "packaged_stock": None,
            "unit": unit,
            "quantity": Decimal("1.0000"),
            "pack_weight": None,
            "tare_weight": prod.default_tare_qty,
            "unit_price": pb.price_override if pb.price_override is not None else (
                pb.variant.retail_price if pb.variant else prod.retail_price
            ),
            "line_total_override": None,
            "barcode_scanned": code,
        }

    # 3. Direct variant or primary product barcode
    var = ProductVariant.objects.select_related("product", "product__base_unit").filter(barcode=code, active=True).first()
    if var:
        return {
            "scan_mode": "standard",
            "requires_weight_prompt": False,
            "product": var.product,
            "variant": var,
            "packaged_stock": None,
            "unit": var.product.base_unit,
            "quantity": Decimal("1.0000"),
            "pack_weight": None,
            "tare_weight": Decimal("0.0000"),
            "unit_price": var.retail_price,
            "line_total_override": None,
            "barcode_scanned": code,
        }

    prod = Product.objects.select_related("base_unit").filter(primary_barcode=code, active=True).first()
    if prod:
        requires_prompt = bool(prod.is_variable_weight or prod.product_type in ("loose", "weighted", "length"))
        return {
            "scan_mode": "common_weight_prompt" if requires_prompt else "standard",
            "requires_weight_prompt": requires_prompt,
            "product": prod,
            "variant": None,
            "packaged_stock": None,
            "unit": prod.base_unit,
            "quantity": Decimal("1.0000"),
            "pack_weight": None,
            "tare_weight": prod.default_tare_qty,
            "unit_price": prod.retail_price,
            "line_total_override": None,
            "barcode_scanned": code,
        }

    # 4. Dynamic rule-based variable-weight / price-embedded EAN-13 parsing
    ensure_default_barcode_rules()
    rules = list(BarcodeParsingRule.objects.filter(active=True).order_by("priority", "-prefix"))
    for rule in rules:
        if len(code) == rule.barcode_length and code.startswith(rule.prefix):
            if not code.isdigit():
                raise BarcodeParseError("Weight/price barcode must contain digits only.")
            if rule.verify_check_digit and not validate_ean13(code):
                raise BarcodeParseError(f"Invalid EAN-13 check digit on barcode '{code}'.")
            plu_end = rule.plu_start + rule.plu_length
            val_end = rule.value_start + rule.value_length
            if val_end > len(code) - (1 if rule.verify_check_digit else 0):
                raise BarcodeParseError(f"Barcode parsing rule '{rule.name}' slice exceeds barcode length.")
            plu_raw = code[rule.plu_start : plu_end]
            val_raw = code[rule.value_start : val_end]
            if not plu_raw.isdigit() or not val_raw.isdigit():
                raise BarcodeParseError("Malformed PLU or numeric field in barcode.")

            prod, variant, unit, tare, price_ovr = _resolve_plu(plu_raw)
            target_unit = UnitOfMeasure.objects.filter(code=rule.target_unit_code).first() or unit
            unit_rate = price_ovr if price_ovr is not None else (variant.retail_price if variant else prod.retail_price)

            raw_number = Decimal(int(val_raw))
            if raw_number <= 0:
                raise BarcodeParseError("Embedded weight/price in barcode must be greater than zero.")
            scaled_val = raw_number / to_decimal(rule.value_divisor)

            if rule.rule_kind == "variable_weight":
                weight = quantize_qty(scaled_val)
                if weight <= 0:
                    raise BarcodeParseError("Decoded weight must be positive.")
                return {
                    "scan_mode": "variable_weight",
                    "requires_weight_prompt": False,
                    "product": prod,
                    "variant": variant,
                    "packaged_stock": None,
                    "unit": target_unit,
                    "quantity": weight,
                    "pack_weight": weight,
                    "tare_weight": Decimal("0.0000"),
                    "unit_price": unit_rate,
                    "line_total_override": None,
                    "barcode_scanned": code,
                    "rule_name": rule.name,
                }
            else:
                embedded_total = quantize_money(scaled_val)
                if embedded_total <= 0:
                    raise BarcodeParseError("Decoded embedded price must be positive.")
                if unit_rate <= 0:
                    raise BarcodeParseError(f"Product '{prod.name}' needs a positive unit price for price-embedded billing.")
                derived_weight = (embedded_total / unit_rate).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                if derived_weight <= 0:
                    derived_weight = Decimal("0.0001")
                return {
                    "scan_mode": "price_embedded",
                    "requires_weight_prompt": False,
                    "product": prod,
                    "variant": variant,
                    "packaged_stock": None,
                    "unit": target_unit,
                    "quantity": derived_weight,
                    "pack_weight": derived_weight,
                    "tare_weight": Decimal("0.0000"),
                    "unit_price": unit_rate,
                    "line_total_override": embedded_total,
                    "barcode_scanned": code,
                    "rule_name": rule.name,
                }

    return None
