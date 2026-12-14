"""Exact Decimal financial and inventory arithmetic helpers (never uses binary floats)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY_Q = Decimal("0.01")
QTY_Q = Decimal("0.0001")
RATE_Q = Decimal("0.0001")
ZERO = Decimal("0")
HUNDRED = Decimal("100")


def to_decimal(value, default: Decimal = ZERO) -> Decimal:
    """Safely parse string/int/Decimal values into exact Decimal without float rounding drift."""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError("Boolean value cannot be converted to Decimal.")
    if isinstance(value, float):
        # Convert strictly through string representation rather than raw binary representation
        return Decimal(str(value))
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal number: {value!r}") from exc


def quantize_money(amount) -> Decimal:
    return to_decimal(amount).quantize(MONEY_Q, rounding=ROUND_HALF_UP)


def quantize_qty(quantity) -> Decimal:
    return to_decimal(quantity).quantize(QTY_Q, rounding=ROUND_HALF_UP)


def compute_gst_breakdown(
    *,
    unit_price,
    quantity,
    tax_rate_pct,
    gst_inclusive: bool = False,
    inter_state: bool = False,
    discount_amount=ZERO,
) -> dict[str, Decimal]:
    """Compute exact taxable amount, CGST/SGST/IGST split, and line total using Decimal."""
    price = to_decimal(unit_price)
    qty = quantize_qty(quantity)
    rate = to_decimal(tax_rate_pct)
    disc = quantize_money(discount_amount)

    gross_before_disc = quantize_money(price * qty)
    after_disc = max(ZERO, gross_before_disc - disc)

    if rate <= ZERO:
        return {
            "taxable_value": after_disc,
            "cgst": ZERO,
            "sgst": ZERO,
            "igst": ZERO,
            "total_tax": ZERO,
            "line_total": after_disc,
        }

    divisor = Decimal("1") + (rate / HUNDRED)
    if gst_inclusive:
        taxable = (after_disc / divisor).quantize(MONEY_Q, rounding=ROUND_HALF_UP)
        total_tax = quantize_money(after_disc - taxable)
        line_total = after_disc
    else:
        taxable = after_disc
        total_tax = (taxable * rate / HUNDRED).quantize(MONEY_Q, rounding=ROUND_HALF_UP)
        line_total = quantize_money(taxable + total_tax)

    if inter_state:
        cgst = ZERO
        sgst = ZERO
        igst = total_tax
    else:
        cgst = (total_tax / Decimal("2")).quantize(MONEY_Q, rounding=ROUND_HALF_UP)
        sgst = quantize_money(total_tax - cgst)
        igst = ZERO

    return {
        "taxable_value": taxable,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "total_tax": total_tax,
        "line_total": line_total,
    }
