"""Offline OCR invoice text extraction & parser requiring manual verification before stock posting."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Optional

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product
from apps.core.decimal_math import quantize_money, quantize_qty, to_decimal
from apps.core.services import log_audit
from apps.sales.models import StockMovement
from .models import PurchaseInvoice, PurchaseItem, Supplier

LINE_ITEM_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9 \-_/\.]{2,60}?)\s+(?P<qty>\d+(?:\.\d+)?)\s*(?:kg|g|l|ml|pcs|box)?\s*[x@*]?\s*(?P<rate>\d+(?:\.\d+)?)(?:\s+(?P<total>\d+(?:\.\d+)?))?$",
    re.IGNORECASE,
)


def extract_text_offline(image_bytes: Optional[bytes] = None, fallback_text: str = "") -> tuple[str, str]:
    """
    Extract text locally using offline OCR engines (RapidOCR or Tesseract CLI) when available,
    returning `(text, engine_name)` without external cloud calls.
    """
    if fallback_text.strip():
        return fallback_text.strip(), "direct_text"

    if not image_bytes:
        return "", "empty"

    # 1. Try rapidocr_onnxruntime if installed in environment
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        engine = RapidOCR()
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(image_bytes)
            tmp_path = tf.name
        try:
            res, _ = engine(tmp_path)
            lines = [row[1] for row in (res or []) if len(row) >= 2]
            if lines:
                return "\n".join(lines), "rapidocr_offline"
        finally:
            os.unlink(tmp_path)
    except Exception:
        pass

    # 2. Try local tesseract binary if installed
    tess = shutil.which("tesseract")
    if tess:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(image_bytes)
            tmp_path = tf.name
        try:
            proc = subprocess.run([tess, tmp_path, "stdout"], capture_output=True, text=True, timeout=15, check=False)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip(), "tesseract_offline"
        finally:
            os.unlink(tmp_path)

    return "", "manual_review_required"


def parse_invoice_text(raw_text: str) -> dict:
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    supplier_name = ""
    invoice_no = f"OCR-{timezone.now().strftime('%Y%m%d%H%M%S')}"
    parsed_items = []

    for ln in lines:
        low = ln.lower()
        if low.startswith("supplier:") or low.startswith("vendor:") or low.startswith("from:"):
            supplier_name = ln.split(":", 1)[1].strip()
            continue
        if low.startswith("invoice") and ":" in ln:
            cand = ln.split(":", 1)[1].strip()
            if cand:
                invoice_no = cand[:64]
            continue

        m = LINE_ITEM_RE.match(ln)
        if m:
            name = m.group("name").strip()
            qty = quantize_qty(to_decimal(m.group("qty")))
            rate = quantize_money(to_decimal(m.group("rate")))
            total = quantize_money(to_decimal(m.group("total")) if m.group("total") else (qty * rate))
            matched_prod = Product.objects.filter(name__iexact=name).first() or Product.objects.filter(sku__iexact=name).first()
            parsed_items.append(
                {
                    "product": matched_prod,
                    "raw_description": name,
                    "quantity": qty,
                    "unit_cost": rate,
                    "line_total": total,
                }
            )

    return {
        "supplier_name": supplier_name or "OCR Unverified Vendor",
        "invoice_number": invoice_no,
        "items": parsed_items,
    }


@transaction.atomic
def create_ocr_purchase_draft(*, image_bytes: Optional[bytes] = None, raw_text: str = "", user=None) -> PurchaseInvoice:
    text, engine = extract_text_offline(image_bytes=image_bytes, fallback_text=raw_text)
    parsed = parse_invoice_text(text)

    total = sum((it["line_total"] for it in parsed["items"]), Decimal("0.00"))
    inv = PurchaseInvoice.objects.create(
        invoice_number=parsed["invoice_number"],
        supplier_name=parsed["supplier_name"],
        status="ocr_pending_verification",
        total_amount=quantize_money(total),
        raw_ocr_text=text,
        ocr_engine=engine,
        created_by=user if (user and getattr(user, "is_authenticated", False)) else None,
    )
    for it in parsed["items"]:
        prod = it["product"]
        PurchaseItem.objects.create(
            invoice=inv,
            product=prod,
            unit=prod.base_unit if prod else None,
            raw_description=it["raw_description"],
            quantity=it["quantity"],
            unit_cost=it["unit_cost"],
            line_total=it["line_total"],
        )
    log_audit("ocr_purchase_draft_created", user=user, entity_type="PurchaseInvoice", entity_id=str(inv.id), detail={"engine": engine, "items": len(parsed["items"])})
    return inv


@transaction.atomic
def confirm_purchase_invoice(*, invoice_id, verified_items: Optional[list[dict]] = None, user=None) -> PurchaseInvoice:
    """Manually verify & confirm a purchase draft, posting exact Decimal stock additions atomically."""
    inv = PurchaseInvoice.objects.select_for_update().get(id=invoice_id)
    if inv.status == "confirmed":
        raise ValueError("Purchase invoice is already confirmed.")

    if verified_items is not None:
        inv.items.all().delete()
        for row in verified_items:
            prod = Product.objects.select_related("base_unit").get(id=row["product_id"])
            qty = quantize_qty(to_decimal(row["quantity"]))
            cost = quantize_money(to_decimal(row["unit_cost"]))
            if qty <= 0 or cost < 0:
                raise ValueError("Verified purchase quantity must be > 0 and cost >= 0.")
            PurchaseItem.objects.create(
                invoice=inv,
                product=prod,
                unit=prod.base_unit,
                raw_description=row.get("raw_description") or prod.name,
                quantity=qty,
                unit_cost=cost,
                line_total=quantize_money(qty * cost),
            )

    items = list(inv.items.select_related("product", "product__base_unit").all())
    if not items:
        raise ValueError("Purchase invoice has no line items.")
    for item in items:
        if item.product is None:
            raise ValueError(f"Line item '{item.raw_description}' must be mapped to a catalog product before confirming.")

    total = Decimal("0.00")
    for item in items:
        prod = Product.objects.select_for_update().get(id=item.product_id)
        prod.stock_qty = quantize_qty(prod.stock_qty + item.quantity)
        if item.unit_cost > 0:
            prod.purchase_price = item.unit_cost
        prod.save(update_fields=["stock_qty", "purchase_price", "updated_at"])
        total += item.line_total
        StockMovement.objects.create(
            product=prod,
            user=user if (user and getattr(user, "is_authenticated", False)) else None,
            kind="purchase",
            reference=inv.invoice_number,
            qty_delta=item.quantity,
            balance_after=prod.stock_qty,
            note=f"Confirmed purchase from {inv.supplier_name or 'Supplier'}",
        )

    inv.total_amount = quantize_money(total)
    inv.status = "confirmed"
    inv.confirmed_at = timezone.now()
    inv.save(update_fields=["total_amount", "status", "confirmed_at"])
    log_audit("purchase_confirmed", user=user, entity_type="PurchaseInvoice", entity_id=str(inv.id), detail={"invoice": inv.invoice_number, "total": str(inv.total_amount)})
    return inv
