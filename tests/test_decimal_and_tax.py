"""Tests for exact Decimal financial & GST arithmetic."""

from __future__ import annotations

from decimal import Decimal

from apps.core.decimal_math import compute_gst_breakdown, quantize_money, quantize_qty, to_decimal


def test_decimal_avoids_float_precision_bugs():
    # Classic binary float failure 0.1 + 0.2 != 0.3
    total = quantize_money(to_decimal("0.10") + to_decimal("0.20"))
    assert total == Decimal("0.30")
    assert quantize_qty("1.2500") == Decimal("1.2500")


def test_gst_exclusive_and_inclusive_cgst_sgst_igst():
    # Exclusive 18% on 100.00 x 2
    ex = compute_gst_breakdown(unit_price="100.00", quantity="2", tax_rate_pct="18", gst_inclusive=False)
    assert ex["taxable_value"] == Decimal("200.00")
    assert ex["cgst"] == Decimal("18.00")
    assert ex["sgst"] == Decimal("18.00")
    assert ex["igst"] == Decimal("0.00")
    assert ex["total_tax"] == Decimal("36.00")
    assert ex["line_total"] == Decimal("236.00")

    # Inclusive 5% on 105.00 x 1
    inc = compute_gst_breakdown(unit_price="105.00", quantity="1", tax_rate_pct="5", gst_inclusive=True)
    assert inc["taxable_value"] == Decimal("100.00")
    assert inc["total_tax"] == Decimal("5.00")
    assert inc["cgst"] == Decimal("2.50")
    assert inc["sgst"] == Decimal("2.50")
    assert inc["line_total"] == Decimal("105.00")

    # Inter-state IGST on odd rounding tax
    igst = compute_gst_breakdown(unit_price="99.00", quantity="1", tax_rate_pct="18", gst_inclusive=False, inter_state=True)
    assert igst["igst"] == Decimal("17.82")
    assert igst["cgst"] == Decimal("0.00")
    assert igst["sgst"] == Decimal("0.00")
