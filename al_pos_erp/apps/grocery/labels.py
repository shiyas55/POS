"""Integrated Weight Barcode & Label Studio: calculates price, generates scannable EAN-13/Code128 SVG & printable PDF."""

from __future__ import annotations

import base64
import html
import io
from datetime import timedelta
from decimal import Decimal
from typing import Optional

import barcode as python_barcode
from barcode.writer import SVGWriter
from django.utils import timezone

from apps.catalog.models import Product
from apps.core.decimal_math import quantize_money, quantize_qty, to_decimal
from apps.core.services import get_or_create_profile
from .barcode_parser import (
    BarcodeParseError,
    build_price_embedded_ean13,
    build_variable_weight_ean13,
    ensure_default_barcode_rules,
)
from .models import BarcodeParsingRule, LabelTemplate


def ensure_default_label_templates() -> None:
    defaults = [
        {"name": "30 x 20 mm Compact Weigh Label", "width_mm": Decimal("30.00"), "height_mm": Decimal("20.00"), "barcode_format": "ean13_weight", "font_size_pt": 7, "is_default": False},
        {"name": "40 x 30 mm Supermarket Pack Label", "width_mm": Decimal("40.00"), "height_mm": Decimal("30.00"), "barcode_format": "ean13_weight", "font_size_pt": 8, "is_default": False},
        {"name": "50 x 25 mm Standard Grocery Label", "width_mm": Decimal("50.00"), "height_mm": Decimal("25.00"), "barcode_format": "ean13_weight", "font_size_pt": 8, "is_default": True},
        {"name": "50 x 30 mm Legal Metrology Pack Label", "width_mm": Decimal("50.00"), "height_mm": Decimal("30.00"), "barcode_format": "ean13_weight", "font_size_pt": 9, "is_default": False},
        {"name": "60 x 40 mm Retail & FSSAI Label", "width_mm": Decimal("60.00"), "height_mm": Decimal("40.00"), "barcode_format": "code128", "font_size_pt": 10, "is_default": False},
    ]
    for tpl in defaults:
        LabelTemplate.objects.get_or_create(name=tpl["name"], defaults=tpl)


def render_barcode_svg(code: str, fmt: str = "ean13") -> str:
    """Generate a real scannable SVG barcode (EAN-13 or Code 128) using python-barcode."""
    buf = io.BytesIO()
    writer_opts = {
        "module_width": 0.25,
        "module_height": 8.5,
        "quiet_zone": 2.0,
        "font_size": 7,
        "text_distance": 3.0,
        "write_text": True,
    }
    if fmt in ("ean13", "ean13_weight", "ean13_price") and len(code) == 13 and code.isdigit():
        cls = python_barcode.get_barcode_class("ean13")
        bc = cls(code[:12], writer=SVGWriter())
    else:
        cls = python_barcode.get_barcode_class("code128")
        bc = cls(code, writer=SVGWriter())
    bc.write(buf, options=writer_opts)
    return buf.getvalue().decode("utf-8")


def generate_weight_label(
    *,
    product_id,
    weight_qty,
    tare_qty="0",
    template_id: Optional[str] = None,
    barcode_format: Optional[str] = None,
    packed_date=None,
    shelf_life_days: Optional[int] = None,
    custom_width_mm: Optional[Decimal] = None,
    custom_height_mm: Optional[Decimal] = None,
) -> dict:
    """Compute net weight, selling price, scannable dynamic barcode, and physical-size printable label HTML/SVG."""
    ensure_default_barcode_rules()
    ensure_default_label_templates()

    product = Product.objects.select_related("base_unit").get(id=product_id)
    gross = quantize_qty(to_decimal(weight_qty))
    tare = quantize_qty(to_decimal(tare_qty or "0"))
    if tare < 0:
        raise BarcodeParseError("Tare weight cannot be negative.")
    net = quantize_qty(gross - tare)
    if net <= 0:
        raise BarcodeParseError("Net weight (Gross - Tare) must be greater than zero.")

    unit_rate = product.retail_price
    selling_price = quantize_money(net * unit_rate)
    if selling_price <= 0:
        raise BarcodeParseError("Calculated selling price must be greater than zero.")

    tpl = (
        LabelTemplate.objects.filter(id=template_id).first()
        if template_id
        else LabelTemplate.objects.filter(is_default=True).first()
    ) or LabelTemplate.objects.first()

    resolved_fmt = barcode_format or (tpl.barcode_format if tpl else "ean13_weight")
    plu = (product.plu_code or "".join(c for c in product.sku if c.isdigit()) or "1").zfill(5)[-5:]

    if resolved_fmt == "ean13_weight":
        rule = BarcodeParsingRule.objects.filter(rule_kind="variable_weight", active=True).order_by("priority").first()
        prefix = rule.prefix if rule else "21"
        divisor = rule.value_divisor if rule else Decimal("1000")
        barcode_value = build_variable_weight_ean13(prefix, plu, net, divisor=divisor)
    elif resolved_fmt == "ean13_price":
        rule = BarcodeParsingRule.objects.filter(rule_kind="price_embedded", active=True).order_by("priority").first()
        prefix = rule.prefix if rule else "22"
        divisor = rule.value_divisor if rule else Decimal("100")
        barcode_value = build_price_embedded_ean13(prefix, plu, selling_price, divisor=divisor)
    else:
        w_tag = str(int((net * Decimal("1000")).quantize(Decimal("1")))).zfill(4)
        barcode_value = f"{product.sku[:10].upper()}-W{w_tag}"

    svg_xml = render_barcode_svg(barcode_value, fmt=resolved_fmt)
    svg_data_uri = "data:image/svg+xml;base64," + base64.b64encode(svg_xml.encode("utf-8")).decode("ascii")

    profile = get_or_create_profile()
    pk_date = packed_date or timezone.localdate()
    days = int(shelf_life_days) if shelf_life_days is not None else 0
    exp_date = (pk_date + timedelta(days=days)) if days > 0 else None

    w_mm = to_decimal(custom_width_mm or (tpl.width_mm if tpl else "50.00"))
    h_mm = to_decimal(custom_height_mm or (tpl.height_mm if tpl else "30.00"))
    font_pt = tpl.font_size_pt if tpl else 8

    # Construct physical-size print-ready HTML label
    shop_line = f"<div class='lbl-shop'>{html.escape(profile.business_name)}</div>" if (not tpl or tpl.show_shop_name) else ""
    fssai_line = f"<span>FSSAI: {html.escape(profile.fssai_number)}</span>" if ((not tpl or tpl.show_fssai) and profile.fssai_number) else ""
    rate_line = f"<span>Rate: {html.escape(profile.currency_symbol)}{unit_rate}/{html.escape(product.base_unit.code)}</span>" if (not tpl or tpl.show_unit_rate) else ""
    wt_line = f"<strong>Net Wt: {net.normalize()} {html.escape(product.base_unit.code)}</strong>" if (not tpl or tpl.show_weight) else ""
    price_line = f"<strong class='lbl-price'>{html.escape(profile.currency_symbol)}{selling_price}</strong>" if (not tpl or tpl.show_total_price) else ""
    dates_line = ""
    if (not tpl or tpl.show_packed_date):
        dates_line += f"<span>PKD: {pk_date.isoformat()}</span>"
    if exp_date and (not tpl or tpl.show_expiry_date):
        dates_line += f"<span>EXP: {exp_date.isoformat()}</span>"

    label_html = (
        f"<div class='physical-label' style='width:{w_mm}mm;height:{h_mm}mm;padding:1.5mm;border:1px solid #222;"
        f"font-family:sans-serif;font-size:{font_pt}pt;display:flex;flex-direction:column;justify-content:space-between;background:#fff;color:#000;'>"
        f"{shop_line}"
        f"<div style='font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>{html.escape(product.name)}</div>"
        f"<div style='display:flex;justify-content:space-between;gap:4px;'>{wt_line}{price_line}</div>"
        f"<div style='display:flex;justify-content:space-between;font-size:0.85em;color:#333;'>{rate_line}<span>PLU:{html.escape(plu)}</span></div>"
        f"<div style='text-align:center;line-height:1;'><img src='{svg_data_uri}' style='max-width:100%;max-height:{max(Decimal('9'), h_mm - Decimal('16'))}mm;' alt='{html.escape(barcode_value)}'/></div>"
        f"<div style='display:flex;justify-content:space-between;font-size:0.78em;'>{dates_line}{fssai_line}</div>"
        f"</div>"
    )

    return {
        "product_id": str(product.id),
        "product_name": product.name,
        "sku": product.sku,
        "plu": plu,
        "unit_code": product.base_unit.code,
        "gross_weight": str(gross),
        "tare_weight": str(tare),
        "net_weight": str(net),
        "unit_rate": str(unit_rate),
        "selling_price": str(selling_price),
        "barcode": barcode_value,
        "barcode_format": resolved_fmt,
        "svg_data_uri": svg_data_uri,
        "svg_xml": svg_xml,
        "packed_date": pk_date.isoformat(),
        "expiry_date": exp_date.isoformat() if exp_date else None,
        "width_mm": str(w_mm),
        "height_mm": str(h_mm),
        "template_id": str(tpl.id) if tpl else None,
        "label_html": label_html,
    }
