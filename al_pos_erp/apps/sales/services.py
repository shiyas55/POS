"""Atomic checkout, stock deduction/adjustment, and voiding services."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product, ProductVariant, UnitOfMeasure
from apps.catalog.services import convert_quantity
from apps.core.decimal_math import compute_gst_breakdown, quantize_money, quantize_qty, to_decimal
from apps.core.services import get_or_create_profile, log_audit
from apps.grocery.models import PackagedStock
from apps.realtime.broadcaster import broadcast_event
from .models import Sale, SaleItem, SalePayment, SalesReturn, SalesReturnItem, StockMovement, UpiPaymentIntent


class SaleValidationError(ValueError):
    """Raised when sale quantities, weights, stock availability, or payments are invalid."""


def _next_invoice_number() -> str:
    prefix = f"INV-{timezone.now().strftime('%Y%m%d')}-"
    last = Sale.objects.filter(invoice_number__startswith=prefix).order_by("-invoice_number").first()
    if not last:
        return f"{prefix}0001"
    try:
        seq = int(last.invoice_number.split("-")[-1]) + 1
    except ValueError:
        seq = Sale.objects.count() + 1
    return f"{prefix}{seq:04d}"


@transaction.atomic
def finalize_sale(
    *,
    items: list[dict],
    payments: list[dict],
    cashier=None,
    request_id: Optional[str] = None,
    customer_name: str = "Walk-in Customer",
    invoice_discount="0.00",
    inter_state: bool = False,
    allow_below_cost_override: bool = False,
    note: str = "",
) -> Sale:
    """
    Atomically validate weights/quantities, lock stock rows, check negative-stock guards,
    compute exact Decimal GST/totals, persist Sale + SaleItems + StockMovements, and prevent duplicates.
    """
    req_id = (request_id or "").strip() or str(uuid.uuid4())
    existing = Sale.objects.prefetch_related("items", "payments").filter(request_id=req_id).first()
    if existing:
        return existing

    if not items:
        raise SaleValidationError("Cannot complete checkout with an empty cart.")
    if not payments:
        raise SaleValidationError("At least one payment entry is required.")

    profile = get_or_create_profile()
    allow_negative = bool(profile.allow_negative_stock)
    inv_discount = quantize_money(to_decimal(invoice_discount))
    if inv_discount < 0:
        raise SaleValidationError("Invoice discount cannot be negative.")

    prepared_lines = []
    locked_products: dict = {}
    locked_variants: dict = {}
    locked_packs: dict = {}
    cum_prod_need: dict = {}
    cum_var_need: dict = {}
    cum_pkg_need: dict = {}
    subtotal_taxable = Decimal("0.00")
    cgst_sum = Decimal("0.00")
    sgst_sum = Decimal("0.00")
    igst_sum = Decimal("0.00")
    tax_sum = Decimal("0.00")
    line_disc_sum = Decimal("0.00")
    gross_lines_total = Decimal("0.00")

    for row in items:
        pid = row["product_id"]
        if str(pid) not in locked_products:
            locked_products[str(pid)] = Product.objects.select_for_update().select_related("base_unit").get(id=pid)
        prod = locked_products[str(pid)]

        variant = None
        if row.get("variant_id"):
            vid = str(row["variant_id"])
            if vid not in locked_variants:
                locked_variants[vid] = ProductVariant.objects.select_for_update().get(id=vid, product=prod)
            variant = locked_variants[vid]

        pkg = None
        if row.get("packaged_stock_id"):
            pkid = str(row["packaged_stock_id"])
            if pkid not in locked_packs:
                locked_packs[pkid] = PackagedStock.objects.select_for_update().select_related("unit").get(
                    id=pkid, product=prod
                )
            pkg = locked_packs[pkid]

        unit = UnitOfMeasure.objects.get(id=row["unit_id"]) if row.get("unit_id") else prod.base_unit
        gross_qty = quantize_qty(to_decimal(row.get("gross_qty", row.get("quantity", "0"))))
        tare_qty = quantize_qty(to_decimal(row.get("tare_qty", "0")))
        if gross_qty <= 0:
            raise SaleValidationError(f"Quantity / gross weight for '{prod.name}' must be positive.")
        if tare_qty < 0:
            raise SaleValidationError(f"Tare weight for '{prod.name}' cannot be negative.")
        net_qty = quantize_qty(gross_qty - tare_qty)
        if net_qty <= 0:
            raise SaleValidationError(f"Net weight for '{prod.name}' (Gross {gross_qty} - Tare {tare_qty}) must be > 0.")

        if not (prod.allow_fractional_qty or unit.allow_decimal or prod.is_variable_weight or pkg is not None):
            if net_qty != net_qty.to_integral_value():
                raise SaleValidationError(f"Product '{prod.name}' ({unit.code}) requires whole numbers.")

        # Compute exact stock deduction in product.base_unit BEFORE pricing so g/ml/cm sub-units never lose precision
        if pkg is not None:
            deduction_qty = net_qty
            cum_pkg_need[pkg.id] = quantize_qty(cum_pkg_need.get(pkg.id, Decimal("0.0000")) + deduction_qty)
            if not allow_negative and pkg.qty_on_hand < cum_pkg_need[pkg.id]:
                raise SaleValidationError(
                    f"Insufficient packaged stock for '{prod.name}' ({pkg.barcode}): available {pkg.qty_on_hand}, needed {cum_pkg_need[pkg.id]}."
                )
            base_deducted = deduction_qty
            pricing_qty = net_qty
        elif prod.product_type == "service":
            base_deducted = Decimal("0.0000")
            pricing_qty = net_qty
        else:
            base_deducted = convert_quantity(quantity=net_qty, from_unit=unit, to_unit=prod.base_unit, product=prod)
            if base_deducted <= 0:
                raise SaleValidationError(f"Converted stock deduction for '{prod.name}' must be positive.")
            if variant is not None:
                cum_var_need[variant.id] = quantize_qty(cum_var_need.get(variant.id, Decimal("0.0000")) + base_deducted)
                if not allow_negative and variant.stock_qty < cum_var_need[variant.id]:
                    raise SaleValidationError(
                        f"Insufficient stock for variant '{variant.variant_name}': available {variant.stock_qty}, needed {cum_var_need[variant.id]}."
                    )
            else:
                cum_prod_need[prod.id] = quantize_qty(cum_prod_need.get(prod.id, Decimal("0.0000")) + base_deducted)
                if not allow_negative and prod.stock_qty < cum_prod_need[prod.id]:
                    raise SaleValidationError(
                        f"Insufficient stock for '{prod.name}': available {prod.stock_qty} {prod.base_unit.code}, needed {cum_prod_need[prod.id]} {prod.base_unit.code}."
                    )
            pricing_qty = base_deducted

        unit_price = quantize_money(
            to_decimal(
                row.get("unit_price")
                if row.get("unit_price") is not None
                else (pkg.selling_price if pkg is not None else (variant.retail_price if variant else prod.retail_price))
            )
        )
        if unit_price < 0:
            raise SaleValidationError(f"Unit price for '{prod.name}' cannot be negative.")
        disc_amt = quantize_money(to_decimal(row.get("discount_amount", "0")))
        if disc_amt < 0:
            raise SaleValidationError("Line discount cannot be negative.")

        # Profit protection check: block below-cost or sub-threshold margin sales unless authorized override
        cost_basis = variant.purchase_price if variant else prod.purchase_price
        if cost_basis > 0 and prod.product_type != "service":
            can_override = allow_below_cost_override and bool(
                cashier and getattr(cashier, "has_erp_perm", None) and cashier.has_erp_perm("change_price")
            )
            eff_price = unit_price - (disc_amt / pricing_qty if pricing_qty > 0 else Decimal("0.00"))
            min_allowed = quantize_money(cost_basis * (Decimal("1") + (to_decimal(profile.min_margin_pct) / Decimal("100"))))
            if eff_price < min_allowed and not can_override:
                raise SaleValidationError(
                    f"Profit protection: '{prod.name}' selling price ({eff_price:.2f}) is below protected cost/margin floor ({min_allowed:.2f})."
                )

        # Support price-embedded exact total override while keeping exact Decimal tax split
        total_override = row.get("line_total_override")
        if total_override is not None and total_override != "":
            target_total = quantize_money(to_decimal(total_override))
            gst = compute_gst_breakdown(
                unit_price=target_total,
                quantity="1.0000",
                tax_rate_pct=prod.gst_rate,
                gst_inclusive=True,
                inter_state=inter_state,
                discount_amount=disc_amt,
            )
        else:
            gst = compute_gst_breakdown(
                unit_price=unit_price,
                quantity=pricing_qty,
                tax_rate_pct=prod.gst_rate,
                gst_inclusive=prod.gst_inclusive,
                inter_state=inter_state,
                discount_amount=disc_amt,
            )

        subtotal_taxable += gst["taxable_value"]
        cgst_sum += gst["cgst"]
        sgst_sum += gst["sgst"]
        igst_sum += gst["igst"]
        tax_sum += gst["total_tax"]
        line_disc_sum += disc_amt
        gross_lines_total += gst["line_total"]

        prepared_lines.append(
            {
                "product": prod,
                "variant": variant,
                "packaged_stock": pkg,
                "unit": unit,
                "gross_qty": gross_qty,
                "tare_qty": tare_qty,
                "net_qty": net_qty,
                "base_deducted": base_deducted,
                "unit_price": unit_price,
                "discount_amount": disc_amt,
                "gst": gst,
                "barcode_scanned": (row.get("barcode_scanned") or "").strip(),
                "scan_mode": (row.get("scan_mode") or "standard").strip(),
            }
        )

    grand_total = max(Decimal("0.00"), quantize_money(gross_lines_total - inv_discount))

    paid_sum = Decimal("0.00")
    normalized_payments = []
    for p in payments:
        amt = quantize_money(to_decimal(p.get("amount", "0")))
        if amt <= 0:
            raise SaleValidationError("Payment amount must be positive.")
        method = (p.get("method") or "Cash").strip()
        if p.get("upi_intent_id"):
            intent = UpiPaymentIntent.objects.select_for_update().filter(id=p["upi_intent_id"]).first()
            if not intent or intent.status != "verified":
                raise SaleValidationError("UPI payment must be verified with an authorized UTR/RRN reference before finalizing checkout.")
            if intent.amount != amt:
                raise SaleValidationError(f"UPI verified amount ({intent.amount}) does not match payment amount ({amt}).")
        paid_sum += amt
        normalized_payments.append((method, amt))

    if paid_sum < grand_total:
        raise SaleValidationError(f"Insufficient payment: total {grand_total}, paid {paid_sum}.")

    change_due = quantize_money(paid_sum - grand_total)
    invoice_no = _next_invoice_number()

    sale = Sale.objects.create(
        invoice_number=invoice_no,
        request_id=req_id,
        cashier=cashier if (cashier and getattr(cashier, "is_authenticated", False)) else None,
        customer_name=(customer_name or "Walk-in Customer").strip(),
        subtotal=quantize_money(subtotal_taxable),
        discount_total=quantize_money(line_disc_sum + inv_discount),
        tax_total=quantize_money(tax_sum),
        cgst_total=quantize_money(cgst_sum),
        sgst_total=quantize_money(sgst_sum),
        igst_total=quantize_money(igst_sum),
        total=grand_total,
        paid_amount=quantize_money(paid_sum),
        change_due=change_due,
        status="paid",
        note=note,
    )

    for pl in prepared_lines:
        prod = pl["product"]
        variant = pl["variant"]
        pkg = pl["packaged_stock"]
        base_deducted = pl["base_deducted"]

        SaleItem.objects.create(
            sale=sale,
            product=prod,
            variant=variant,
            packaged_stock=pkg,
            sku=variant.sku if variant else prod.sku,
            name=f"{prod.name} ({variant.variant_name})" if variant else prod.name,
            barcode_scanned=pl["barcode_scanned"],
            scan_mode=pl["scan_mode"],
            unit=pl["unit"],
            unit_code=pl["unit"].code,
            gross_qty=pl["gross_qty"],
            tare_qty=pl["tare_qty"],
            net_qty=pl["net_qty"],
            base_qty_deducted=base_deducted,
            unit_price=pl["unit_price"],
            discount_amount=pl["discount_amount"],
            taxable_value=pl["gst"]["taxable_value"],
            cgst=pl["gst"]["cgst"],
            sgst=pl["gst"]["sgst"],
            igst=pl["gst"]["igst"],
            total=pl["gst"]["line_total"],
        )

        if pkg is not None:
            pkg.qty_on_hand = quantize_qty(pkg.qty_on_hand - base_deducted)
            pkg.save(update_fields=["qty_on_hand"])
            StockMovement.objects.create(
                product=prod,
                packaged_stock=pkg,
                user=cashier if (cashier and getattr(cashier, "is_authenticated", False)) else None,
                kind="sale",
                reference=sale.invoice_number,
                qty_delta=-base_deducted,
                balance_after=pkg.qty_on_hand,
                note=f"Packaged sale ({pkg.barcode})",
            )
        elif prod.product_type != "service":
            if variant is not None:
                variant.stock_qty = quantize_qty(variant.stock_qty - base_deducted)
                variant.save(update_fields=["stock_qty"])
                bal = variant.stock_qty
            else:
                prod.stock_qty = quantize_qty(prod.stock_qty - base_deducted)
                prod.save(update_fields=["stock_qty", "updated_at"])
                bal = prod.stock_qty
            StockMovement.objects.create(
                product=prod,
                user=cashier if (cashier and getattr(cashier, "is_authenticated", False)) else None,
                kind="sale",
                reference=sale.invoice_number,
                qty_delta=-base_deducted,
                balance_after=bal,
                note=f"POS sale ({pl['net_qty']} {pl['unit'].code}, mode={pl['scan_mode']})",
            )

    for method, amt in normalized_payments:
        SalePayment.objects.create(sale=sale, method=method, amount=amt)

    log_audit(
        "sale_completed",
        user=cashier,
        entity_type="Sale",
        entity_id=str(sale.id),
        detail={"invoice": sale.invoice_number, "total": str(sale.total), "items": len(prepared_lines)},
    )
    broadcast_event("terminals", "sale_completed", {"invoice_number": sale.invoice_number, "total": str(sale.total)})
    broadcast_event("customer_display", "sale_completed", {"invoice_number": sale.invoice_number, "total": str(sale.total), "change_due": str(sale.change_due)})
    return sale


@transaction.atomic
def adjust_stock(*, product_id, qty_delta, reason: str = "Stock adjustment", user=None) -> StockMovement:
    prod = Product.objects.select_for_update().select_related("base_unit").get(id=product_id)
    delta = quantize_qty(to_decimal(qty_delta))
    if delta == 0:
        raise SaleValidationError("Adjustment quantity cannot be zero.")
    new_bal = quantize_qty(prod.stock_qty + delta)
    profile = get_or_create_profile()
    if not profile.allow_negative_stock and new_bal < 0:
        raise SaleValidationError(f"Adjustment would make stock negative ({new_bal}) for '{prod.name}'.")
    prod.stock_qty = new_bal
    prod.save(update_fields=["stock_qty", "updated_at"])
    mv = StockMovement.objects.create(
        product=prod,
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        kind="adjustment",
        reference="ADJ",
        qty_delta=delta,
        balance_after=new_bal,
        note=reason,
    )
    log_audit("stock_adjusted", user=user, entity_type="Product", entity_id=str(prod.id), detail={"delta": str(delta), "balance": str(new_bal)})
    return mv


@transaction.atomic
def create_sales_return(
    *,
    items: list[dict],
    original_sale_id: Optional[str] = None,
    customer_name: str = "Walk-in Customer",
    invoice_type: str = "intra_state",
    refund_method: str = "Cash",
    round_off="0.00",
    reason: str = "Customer return",
    request_id: Optional[str] = None,
    cashier=None,
) -> SalesReturn:
    """Create atomic Sales Return voucher restoring stock and recording exact GST refund."""
    req_id = (request_id or "").strip() or str(uuid.uuid4())
    existing = SalesReturn.objects.prefetch_related("items").filter(request_id=req_id).first()
    if existing:
        return existing
    if not items:
        raise SaleValidationError("Sales return must contain at least one item.")

    orig_sale = None
    if original_sale_id:
        orig_sale = Sale.objects.prefetch_related("items").get(id=original_sale_id)

    inter_state = invoice_type == "inter_state"
    taxable_sum = Decimal("0.00")
    cgst_sum = Decimal("0.00")
    sgst_sum = Decimal("0.00")
    igst_sum = Decimal("0.00")
    lines_total = Decimal("0.00")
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
            raise SaleValidationError(f"Return quantity for '{prod.name}' must be > 0.")

        base_restore = convert_quantity(quantity=qty, from_unit=unit, to_unit=prod.base_unit, product=prod)
        if orig_sale is not None:
            sold_qty = sum((si.base_qty_deducted for si in orig_sale.items.all() if str(si.product_id) == pid), Decimal("0.0000"))
            prior_ret = sum(
                (
                    convert_quantity(quantity=ri.quantity, from_unit=ri.unit, to_unit=prod.base_unit, product=prod)
                    for r in orig_sale.returns.prefetch_related("items__unit").all()
                    for ri in r.items.all()
                    if str(ri.product_id) == pid
                ),
                Decimal("0.0000"),
            )
            if prior_ret + base_restore > sold_qty:
                raise SaleValidationError(f"Return qty ({base_restore}) exceeds remaining returnable sold qty for '{prod.name}'.")

        rate = quantize_money(to_decimal(row.get("unit_price", prod.retail_price)))
        gst_rate = to_decimal(row.get("gst_rate", prod.gst_rate))
        gst = compute_gst_breakdown(
            unit_price=rate,
            quantity=base_restore,
            tax_rate_pct=gst_rate,
            gst_inclusive=prod.gst_inclusive,
            inter_state=inter_state,
        )
        taxable_sum += gst["taxable_value"]
        cgst_sum += gst["cgst"]
        sgst_sum += gst["sgst"]
        igst_sum += gst["igst"]
        lines_total += gst["line_total"]
        prepared.append({"product": prod, "unit": unit, "qty": qty, "base_restore": base_restore, "rate": rate, "gst_rate": gst_rate, "gst": gst})

    ret_seq = SalesReturn.objects.count() + 1
    ret_no = f"SR-{timezone.now().strftime('%Y%m%d')}-{ret_seq:04d}"
    while SalesReturn.objects.filter(return_number=ret_no).exists():
        ret_seq += 1
        ret_no = f"SR-{timezone.now().strftime('%Y%m%d')}-{ret_seq:04d}"

    round_dec = quantize_money(to_decimal(round_off))
    total_refund = max(Decimal("0.00"), quantize_money(lines_total + round_dec))

    sr = SalesReturn.objects.create(
        return_number=ret_no,
        request_id=req_id,
        original_sale=orig_sale,
        cashier=cashier if (cashier and getattr(cashier, "is_authenticated", False)) else None,
        customer_name=(orig_sale.customer_name if orig_sale else customer_name or "Walk-in Customer").strip(),
        invoice_type=invoice_type,
        refund_method=refund_method,
        reason=reason,
        taxable_total=quantize_money(taxable_sum),
        cgst_total=quantize_money(cgst_sum),
        sgst_total=quantize_money(sgst_sum),
        igst_total=quantize_money(igst_sum),
        round_off=round_dec,
        total_refund=total_refund,
    )

    for pl in prepared:
        prod = pl["product"]
        SalesReturnItem.objects.create(
            sales_return=sr,
            product=prod,
            unit=pl["unit"],
            sku=prod.sku,
            name=prod.name,
            quantity=pl["qty"],
            unit_price=pl["rate"],
            gst_rate=pl["gst_rate"],
            taxable_value=pl["gst"]["taxable_value"],
            cgst=pl["gst"]["cgst"],
            sgst=pl["gst"]["sgst"],
            igst=pl["gst"]["igst"],
            line_total=pl["gst"]["line_total"],
        )
        if prod.product_type != "service":
            prod.stock_qty = quantize_qty(prod.stock_qty + pl["base_restore"])
            prod.save(update_fields=["stock_qty", "updated_at"])
            StockMovement.objects.create(
                product=prod,
                user=cashier if (cashier and getattr(cashier, "is_authenticated", False)) else None,
                kind="refund",
                reference=ret_no,
                qty_delta=pl["base_restore"],
                balance_after=prod.stock_qty,
                note=f"Sales Return ({reason})",
            )

    log_audit("sales_return_created", user=cashier, entity_type="SalesReturn", entity_id=str(sr.id), detail={"return_number": ret_no, "refund": str(total_refund)})
    return sr


@transaction.atomic
def void_sale(*, sale_id, reason: str = "Voided by manager", user=None) -> Sale:
    """Void a completed sale atomically, restoring bulk or packaged inventory and preserving audit history."""
    sale = Sale.objects.select_for_update().prefetch_related("items__product", "items__packaged_stock").get(id=sale_id)
    if sale.status == "void":
        raise SaleValidationError(f"Invoice '{sale.invoice_number}' is already voided.")

    for item in sale.items.all():
        if item.packaged_stock_id:
            pkg = PackagedStock.objects.select_for_update().get(id=item.packaged_stock_id)
            pkg.qty_on_hand = quantize_qty(pkg.qty_on_hand + item.base_qty_deducted)
            pkg.active = True
            pkg.save(update_fields=["qty_on_hand", "active"])
            StockMovement.objects.create(
                product_id=item.product_id,
                packaged_stock=pkg,
                user=user if (user and getattr(user, "is_authenticated", False)) else None,
                kind="refund",
                reference=sale.invoice_number,
                qty_delta=item.base_qty_deducted,
                balance_after=pkg.qty_on_hand,
                note=f"Void sale restore ({reason})",
            )
        elif item.product.product_type != "service":
            prod = Product.objects.select_for_update().get(id=item.product_id)
            prod.stock_qty = quantize_qty(prod.stock_qty + item.base_qty_deducted)
            prod.save(update_fields=["stock_qty", "updated_at"])
            StockMovement.objects.create(
                product=prod,
                user=user if (user and getattr(user, "is_authenticated", False)) else None,
                kind="refund",
                reference=sale.invoice_number,
                qty_delta=item.base_qty_deducted,
                balance_after=prod.stock_qty,
                note=f"Void sale restore ({reason})",
            )

    sale.status = "void"
    sale.note = (sale.note + f" | VOID: {reason}").strip(" |")
    sale.save(update_fields=["status", "note"])
    log_audit("sale_voided", user=user, entity_type="Sale", entity_id=str(sale.id), detail={"invoice": sale.invoice_number, "reason": reason})
    return sale
