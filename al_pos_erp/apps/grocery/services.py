"""Atomic bulk-to-packaged repacking, reversal, and PLU synchronization services."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product, ProductBarcode, UnitOfMeasure
from apps.core.decimal_math import quantize_money, quantize_qty, to_decimal
from apps.core.services import get_or_create_profile, log_audit
from apps.sales.models import StockMovement
from .barcode_parser import build_variable_weight_ean13, compute_ean13_check_digit
from .models import PackagedStock, PluEntry, RepackBatch, RepackOutputLine


class RepackError(ValueError):
    """Raised when a bulk-to-package conversion or reversal violates stock or data integrity rules."""


def ensure_product_plu(product: Product) -> Optional[PluEntry]:
    if not (product.plu_code or "").strip():
        return None
    plu_clean = product.plu_code.strip()
    entry, _ = PluEntry.objects.update_or_create(
        plu_code=plu_clean,
        defaults={
            "product": product,
            "unit": product.base_unit,
            "tare_weight": product.default_tare_qty,
            "active": product.active,
        },
    )
    return entry


def _generate_packet_barcode(product: Product, pack_weight: Decimal, unit_code: str, batch_no: str, idx: int) -> str:
    # Deterministic, unique, scannable EAN-13 if PLU exists and fits, else unique Code128 batch-pack code
    if product.plu_code and unit_code in ("kg", "l", "m"):
        try:
            candidate = build_variable_weight_ean13("21", product.plu_code, pack_weight)
            if not PackagedStock.objects.filter(barcode=candidate).exists() and not ProductBarcode.objects.filter(barcode=candidate).exists():
                return candidate
        except Exception:
            pass
    base = f"PK{product.sku[:8].upper()}{batch_no[-6:]}{idx}"
    clean = "".join(c for c in base if c.isalnum())
    while PackagedStock.objects.filter(barcode=clean).exists() or ProductBarcode.objects.filter(barcode=clean).exists():
        clean += "1"
    return clean


@transaction.atomic
def execute_repack(
    *,
    bulk_product_id,
    outputs: list[dict],
    wastage_qty="0",
    packaging_cost="0",
    request_id: Optional[str] = None,
    note: str = "",
    packed_date: Optional[date] = None,
    user=None,
) -> RepackBatch:
    """
    Atomically convert bulk inventory into packaged stock batches.
    Example: 50 kg bulk Sugar -> 10 x 1 kg + 10 x 2 kg + 0 wastage => leaves 20 kg bulk & creates packaged batches.
    Prevents duplicate execution (via request_id), negative bulk stock, and invalid weights.
    """
    if request_id:
        existing = RepackBatch.objects.filter(request_id=request_id).first()
        if existing:
            return existing

    if not outputs:
        raise RepackError("At least one packaged output size is required.")

    bulk_product = Product.objects.select_for_update().select_related("base_unit").get(id=bulk_product_id)
    if bulk_product.product_type == "service":
        raise RepackError("Cannot repack a non-stock service product.")

    wastage = quantize_qty(to_decimal(wastage_qty))
    if wastage < 0:
        raise RepackError("Wastage quantity cannot be negative.")
    pkg_cost = quantize_money(to_decimal(packaging_cost))
    if pkg_cost < 0:
        raise RepackError("Packaging cost cannot be negative.")

    pack_date = packed_date or timezone.localdate()
    profile = get_or_create_profile()
    total_packaged = Decimal("0.0000")
    normalized_lines = []

    for idx, line in enumerate(outputs, start=1):
        pw = quantize_qty(to_decimal(line.get("pack_weight")))
        cnt = quantize_qty(to_decimal(line.get("packet_count")))
        if pw <= 0 or cnt <= 0:
            raise RepackError("Pack weight and packet count must both be greater than zero.")
        line_weight = quantize_qty(pw * cnt)
        total_packaged += line_weight

        unit = bulk_product.base_unit
        if line.get("unit_id"):
            unit = UnitOfMeasure.objects.get(id=line["unit_id"])
            from apps.catalog.services import convert_quantity
            line_base_weight = convert_quantity(quantity=line_weight, from_unit=unit, to_unit=bulk_product.base_unit, product=bulk_product)
            pack_in_base = convert_quantity(quantity=pw, from_unit=unit, to_unit=bulk_product.base_unit, product=bulk_product)
            # Re-accumulate exact base-unit total when output unit is e.g. g while bulk is kg
            total_packaged = total_packaged - line_weight + line_base_weight
            line_weight = line_base_weight
        else:
            pack_in_base = pw

        selling_price = line.get("selling_price")
        if selling_price is None or selling_price == "":
            selling_price = quantize_money(pack_in_base * bulk_product.retail_price)
        else:
            selling_price = quantize_money(to_decimal(selling_price))
        mrp = quantize_money(to_decimal(line.get("mrp") or selling_price))
        expiry_days = int(line.get("expiry_days") or 0)
        exp_date = (pack_date + timedelta(days=expiry_days)) if expiry_days > 0 else None

        normalized_lines.append(
            {
                "idx": idx,
                "pack_weight": pw,
                "unit": unit,
                "packet_count": cnt,
                "total_weight": line_weight,
                "selling_price": selling_price,
                "mrp": mrp,
                "expiry_date": exp_date,
                "barcode": (line.get("barcode") or "").strip(),
                "legal_metrology_note": (line.get("legal_metrology_note") or "").strip(),
            }
        )

    bulk_used = quantize_qty(total_packaged + wastage)
    if bulk_used <= 0:
        raise RepackError("Total bulk quantity used must be positive.")

    if bulk_product.stock_qty < bulk_used:
        raise RepackError(
            f"Insufficient bulk stock for '{bulk_product.name}': available {bulk_product.stock_qty} {bulk_product.base_unit.code}, needed {bulk_used}."
        )

    batch_no = f"RPK-{timezone.now().strftime('%Y%m%d%H%M%S')}-{str(bulk_product.id)[:6].upper()}"
    while RepackBatch.objects.filter(batch_number=batch_no).exists():
        batch_no += "X"

    bulk_product.stock_qty = quantize_qty(bulk_product.stock_qty - bulk_used)
    if bulk_product.inventory_mode == "bulk_only":
        bulk_product.inventory_mode = "hybrid"
    bulk_product.save(update_fields=["stock_qty", "inventory_mode", "updated_at"])

    batch = RepackBatch.objects.create(
        batch_number=batch_no,
        request_id=request_id or batch_no,
        bulk_product=bulk_product,
        bulk_qty_used=bulk_used,
        total_packaged_qty=quantize_qty(total_packaged),
        wastage_qty=wastage,
        packaging_cost=pkg_cost,
        status="completed",
        note=note,
        created_by=user if (user and getattr(user, "is_authenticated", False)) else None,
    )

    StockMovement.objects.create(
        product=bulk_product,
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        kind="repack_out",
        reference=batch.batch_number,
        qty_delta=-bulk_used,
        balance_after=bulk_product.stock_qty,
        note=f"Bulk stock converted to packaged batches ({total_packaged} + {wastage} wastage)",
    )

    for nl in normalized_lines:
        code = nl["barcode"] or _generate_packet_barcode(
            bulk_product, nl["pack_weight"], nl["unit"].code, batch.batch_number, nl["idx"]
        )
        legal_note = nl["legal_metrology_note"] or (
            f"Net Wt: {nl['pack_weight'].normalize()} {nl['unit'].code} | Packed: {pack_date} | {profile.business_name}"
        )
        pkg = PackagedStock.objects.create(
            product=bulk_product,
            unit=nl["unit"],
            pack_weight=nl["pack_weight"],
            barcode=code,
            batch_number=batch.batch_number,
            packed_date=pack_date,
            expiry_date=nl["expiry_date"],
            selling_price=nl["selling_price"],
            mrp=nl["mrp"],
            qty_on_hand=nl["packet_count"],
            legal_metrology_note=legal_note,
        )
        RepackOutputLine.objects.create(
            repack_batch=batch,
            packaged_stock=pkg,
            pack_weight=nl["pack_weight"],
            packet_count=nl["packet_count"],
            total_weight=nl["total_weight"],
            packet_barcode=code,
        )
        StockMovement.objects.create(
            product=bulk_product,
            packaged_stock=pkg,
            user=user if (user and getattr(user, "is_authenticated", False)) else None,
            kind="repack_in",
            reference=batch.batch_number,
            qty_delta=nl["packet_count"],
            balance_after=pkg.qty_on_hand,
            note=f"Created {nl['packet_count']} x {nl['pack_weight']} {nl['unit'].code} packets ({code})",
        )

    log_audit(
        "repack_executed",
        user=user,
        entity_type="RepackBatch",
        entity_id=str(batch.id),
        detail={"batch_number": batch.batch_number, "bulk_used": str(bulk_used), "outputs": len(normalized_lines)},
    )
    return batch


@transaction.atomic
def reverse_repack(*, repack_batch_id, reason: str = "Repack reversal", user=None) -> RepackBatch:
    """Atomically reverse a completed repacking transaction, guarding against sold packet negative stock."""
    batch = RepackBatch.objects.select_for_update().select_related("bulk_product").get(id=repack_batch_id)
    if batch.status == "reversed":
        raise RepackError(f"Repack batch '{batch.batch_number}' is already reversed.")

    bulk_product = Product.objects.select_for_update().get(id=batch.bulk_product_id)
    lines = list(batch.outputs.select_related("packaged_stock").all())

    for line in lines:
        pkg = PackagedStock.objects.select_for_update().get(id=line.packaged_stock_id)
        if pkg.qty_on_hand < line.packet_count:
            raise RepackError(
                f"Cannot reverse '{batch.batch_number}': only {pkg.qty_on_hand} packets left of {pkg.barcode} (created {line.packet_count})."
            )

    for line in lines:
        pkg = PackagedStock.objects.select_for_update().get(id=line.packaged_stock_id)
        pkg.qty_on_hand = quantize_qty(pkg.qty_on_hand - line.packet_count)
        if pkg.qty_on_hand == 0:
            pkg.active = False
        pkg.save(update_fields=["qty_on_hand", "active"])
        StockMovement.objects.create(
            product=bulk_product,
            packaged_stock=pkg,
            user=user if (user and getattr(user, "is_authenticated", False)) else None,
            kind="repack_reverse",
            reference=batch.batch_number,
            qty_delta=-line.packet_count,
            balance_after=pkg.qty_on_hand,
            note=f"Reversed repack packets ({reason})",
        )

    bulk_product.stock_qty = quantize_qty(bulk_product.stock_qty + batch.bulk_qty_used)
    bulk_product.save(update_fields=["stock_qty", "updated_at"])
    StockMovement.objects.create(
        product=bulk_product,
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        kind="repack_reverse",
        reference=batch.batch_number,
        qty_delta=batch.bulk_qty_used,
        balance_after=bulk_product.stock_qty,
        note=f"Restored bulk stock from repack reversal ({reason})",
    )

    batch.status = "reversed"
    batch.reversed_at = timezone.now()
    batch.reversed_by = user if (user and getattr(user, "is_authenticated", False)) else None
    batch.reversal_reason = reason
    batch.save(update_fields=["status", "reversed_at", "reversed_by", "reversal_reason"])

    log_audit(
        "repack_reversed",
        user=user,
        entity_type="RepackBatch",
        entity_id=str(batch.id),
        detail={"batch_number": batch.batch_number, "restored_bulk": str(batch.bulk_qty_used), "reason": reason},
    )
    return batch
