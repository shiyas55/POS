"""Atomic GST purchase voucher creation with unit conversion, freight/TCS/round-off & supplier ledger."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product, UnitOfMeasure
from apps.catalog.services import convert_quantity
from apps.core.decimal_math import compute_gst_breakdown, quantize_money, quantize_qty, to_decimal
from apps.core.services import log_audit
from apps.sales.models import StockMovement
from .models import PurchaseInvoice, PurchaseItem, Supplier


class PurchaseValidationError(ValueError):
    """Raised when purchase voucher data or quantities are invalid."""


def _next_purchase_number() -> str:
    seq = PurchaseInvoice.objects.filter(purchase_number__startswith="PUR-").count() + 1
    while PurchaseInvoice.objects.filter(purchase_number=f"PUR-{seq:06d}").exists():
        seq += 1
    return f"PUR-{seq:06d}"


@transaction.atomic
def save_purchase_voucher(
    *,
    items: list[dict],
    invoice_number: str = "",
    supplier_id: Optional[str] = None,
    supplier_name: str = "",
    purchase_date=None,
    invoice_date=None,
    po_number: str = "",
    invoice_type: str = "intra_state",
    reverse_charge: bool = False,
    payment_method: str = "Credit",
    godown: str = "Main Godown",
    freight="0.00",
    round_off="0.00",
    tcs_amount="0.00",
    cess_total="0.00",
    paid_amount=None,
    request_id: Optional[str] = None,
    user=None,
) -> PurchaseInvoice:
    """Create & confirm a GST Purchase Voucher atomically, updating stock, cost/MRP & supplier balance."""
    req_id = (request_id or "").strip() or str(uuid.uuid4())
    existing = PurchaseInvoice.objects.prefetch_related("items").filter(request_id=req_id).first()
    if existing:
        return existing

    if not items:
        raise PurchaseValidationError("Purchase voucher requires at least one product line.")

    supplier = None
    if supplier_id:
        supplier = Supplier.objects.select_for_update().get(id=supplier_id)
    resolved_supplier_name = (supplier.name if supplier else supplier_name or "Cash Supplier").strip()

    inter_state = invoice_type == "inter_state"
    taxable_sum = Decimal("0.00")
    cgst_sum = Decimal("0.00")
    sgst_sum = Decimal("0.00")
    igst_sum = Decimal("0.00")
    disc_sum = Decimal("0.00")

    locked_prods: dict = {}
    prepared = []

    for row in items:
        pid = str(row["product_id"])
        if pid not in locked_prods:
            locked_prods[pid] = Product.objects.select_for_update().select_related("base_unit").get(id=pid)
        prod = locked_prods[pid]

        unit = UnitOfMeasure.objects.get(id=row["unit_id"]) if row.get("unit_id") else prod.base_unit
        qty = quantize_qty(to_decimal(row.get("quantity", "0")))
        if qty <= 0:
            raise PurchaseValidationError(f"Purchase quantity for '{prod.name}' must be > 0.")

        rate = quantize_money(to_decimal(row.get("unit_cost", prod.purchase_price)))
        mrp = quantize_money(to_decimal(row.get("mrp", prod.mrp)))
        if rate < 0 or mrp < 0:
            raise PurchaseValidationError("Purchase rate and MRP cannot be negative.")

        disc_pct = to_decimal(row.get("discount_pct", "0"))
        disc_amt_input = to_decimal(row.get("discount_amt", "0"))
        gross_line = quantize_money(rate * qty)
        if disc_pct > 0 and disc_amt_input == 0:
            disc_amt = quantize_money(gross_line * disc_pct / Decimal("100"))
        else:
            disc_amt = quantize_money(disc_amt_input)

        gst_rate = to_decimal(row.get("gst_rate", prod.gst_rate))
        gst = compute_gst_breakdown(
            unit_price=rate,
            quantity=qty,
            tax_rate_pct=gst_rate,
            gst_inclusive=False,
            inter_state=inter_state,
            discount_amount=disc_amt,
        )

        base_add = convert_quantity(quantity=qty, from_unit=unit, to_unit=prod.base_unit, product=prod)
        taxable_sum += gst["taxable_value"]
        cgst_sum += gst["cgst"]
        sgst_sum += gst["sgst"]
        igst_sum += gst["igst"]
        disc_sum += disc_amt

        prepared.append(
            {
                "product": prod,
                "unit": unit,
                "qty": qty,
                "base_add": base_add,
                "rate": rate,
                "mrp": mrp,
                "disc_pct": disc_pct,
                "disc_amt": disc_amt,
                "gst_rate": gst_rate,
                "gst": gst,
                "description": (row.get("raw_description") or prod.name).strip(),
            }
        )

    freight_dec = quantize_money(to_decimal(freight))
    round_dec = quantize_money(to_decimal(round_off))
    tcs_dec = quantize_money(to_decimal(tcs_amount))
    cess_dec = quantize_money(to_decimal(cess_total))
    net_payable = quantize_money(taxable_sum + cgst_sum + sgst_sum + igst_sum + cess_dec + freight_dec + tcs_dec + round_dec)

    if paid_amount is None or paid_amount == "":
        paid_dec = Decimal("0.00") if payment_method == "Credit" else net_payable
    else:
        paid_dec = quantize_money(to_decimal(paid_amount))

    pur_no = _next_purchase_number()
    today = timezone.localdate()
    inv = PurchaseInvoice.objects.create(
        purchase_number=pur_no,
        request_id=req_id,
        purchase_date=purchase_date or today,
        invoice_number=(invoice_number or pur_no).strip(),
        invoice_date=invoice_date or today,
        po_number=(po_number or "").strip(),
        supplier=supplier,
        supplier_name=resolved_supplier_name,
        status="confirmed",
        invoice_type=invoice_type,
        reverse_charge=bool(reverse_charge),
        payment_method=payment_method,
        godown=(godown or "Main Godown").strip(),
        taxable_total=quantize_money(taxable_sum),
        cgst_total=quantize_money(cgst_sum),
        sgst_total=quantize_money(sgst_sum),
        igst_total=quantize_money(igst_sum),
        cess_total=cess_dec,
        discount_total=quantize_money(disc_sum),
        freight=freight_dec,
        round_off=round_dec,
        tcs_amount=tcs_dec,
        total_amount=net_payable,
        paid_amount=paid_dec,
        ocr_engine="voucher_grid",
        created_by=user if (user and getattr(user, "is_authenticated", False)) else None,
        confirmed_at=timezone.now(),
    )

    for pl in prepared:
        prod = pl["product"]
        PurchaseItem.objects.create(
            invoice=inv,
            product=prod,
            item_code=prod.sku,
            raw_description=pl["description"],
            unit=pl["unit"],
            quantity=pl["qty"],
            mrp=pl["mrp"],
            unit_cost=pl["rate"],
            discount_pct=pl["disc_pct"],
            discount_amt=pl["disc_amt"],
            gst_rate=pl["gst_rate"],
            taxable_value=pl["gst"]["taxable_value"],
            cgst=pl["gst"]["cgst"],
            sgst=pl["gst"]["sgst"],
            igst=pl["gst"]["igst"],
            line_total=pl["gst"]["line_total"],
        )
        prod.stock_qty = quantize_qty(prod.stock_qty + pl["base_add"])
        if pl["rate"] > 0:
            prod.purchase_price = pl["rate"]
        if pl["mrp"] > 0:
            prod.mrp = pl["mrp"]
        prod.save(update_fields=["stock_qty", "purchase_price", "mrp", "updated_at"])
        StockMovement.objects.create(
            product=prod,
            user=user if (user and getattr(user, "is_authenticated", False)) else None,
            kind="purchase",
            reference=pur_no,
            qty_delta=pl["base_add"],
            balance_after=prod.stock_qty,
            note=f"Purchase {inv.invoice_number} from {resolved_supplier_name}",
        )

    balance_delta = quantize_money(net_payable - paid_dec)
    if supplier and balance_delta != 0:
        supplier.balance = quantize_money(supplier.balance + balance_delta)
        supplier.save(update_fields=["balance"])

    log_audit("purchase_voucher_saved", user=user, entity_type="PurchaseInvoice", entity_id=str(inv.id), detail={"purchase_number": pur_no, "total": str(net_payable)})
    return inv
