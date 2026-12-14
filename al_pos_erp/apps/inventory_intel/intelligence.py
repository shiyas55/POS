"""Smart Inventory analytics: Reorder suggestions, Expiry alerts, Dead stock detection, Profit protection."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Product
from apps.core.decimal_math import quantize_money, quantize_qty, to_decimal
from apps.core.services import get_or_create_profile
from apps.grocery.models import PackagedStock
from apps.sales.models import SaleItem


def compute_smart_inventory_report(*, expiry_days: int = 30, dead_stock_days: int = 60) -> dict:
    today = timezone.localdate()
    profile = get_or_create_profile()

    # 1. Reorder suggestions
    low_items = Product.objects.select_related("base_unit").filter(
        active=True,
        min_stock_qty__gt=0,
        stock_qty__lte=F("min_stock_qty"),
    ).exclude(product_type="service")
    reorders = []
    for p in low_items:
        target = quantize_qty(max(p.min_stock_qty * Decimal("2"), p.min_stock_qty + Decimal("1")))
        suggested = quantize_qty(max(Decimal("1.0000"), target - p.stock_qty))
        reorders.append({
            "product_id": str(p.id),
            "sku": p.sku,
            "name": p.name,
            "unit": p.base_unit.code,
            "stock_qty": str(p.stock_qty),
            "min_stock_qty": str(p.min_stock_qty),
            "suggested_order_qty": str(suggested),
            "estimated_cost": str(quantize_money(suggested * p.purchase_price)),
        })

    # 2. Expiry alerts
    cutoff_exp = today + timedelta(days=expiry_days)
    expiring_qs = PackagedStock.objects.select_related("product", "unit").filter(
        active=True,
        qty_on_hand__gt=0,
        expiry_date__isnull=False,
        expiry_date__lte=cutoff_exp,
    ).order_by("expiry_date")
    expiry_alerts = [
        {
            "packaged_id": str(b.id),
            "product_name": b.product.name,
            "barcode": b.barcode,
            "batch_number": b.batch_number,
            "qty_on_hand": str(b.qty_on_hand),
            "expiry_date": b.expiry_date.isoformat(),
            "days_left": (b.expiry_date - today).days,
            "expired": b.expiry_date < today,
        }
        for b in expiring_qs
    ]

    # 3. Dead stock detection
    cutoff_sales = timezone.now() - timedelta(days=dead_stock_days)
    recently_sold_ids = set(
        SaleItem.objects.filter(sale__created_at__gte=cutoff_sales, sale__status="paid").values_list("product_id", flat=True)
    )
    dead_qs = Product.objects.select_related("base_unit").filter(
        active=True,
        stock_qty__gt=0,
    ).exclude(product_type="service").exclude(id__in=recently_sold_ids)
    dead_stock = [
        {
            "product_id": str(p.id),
            "sku": p.sku,
            "name": p.name,
            "stock_qty": str(p.stock_qty),
            "unit": p.base_unit.code,
            "stock_value": str(quantize_money(p.stock_qty * p.purchase_price)),
        }
        for p in dead_qs[:100]
    ]

    # 4. Profit protection summary
    min_margin = to_decimal(profile.min_margin_pct)
    margin_risks = []
    for p in Product.objects.filter(active=True, purchase_price__gt=0).exclude(product_type="service"):
        floor = quantize_money(p.purchase_price * (Decimal("1") + (min_margin / Decimal("100"))))
        if p.retail_price < floor:
            margin_risks.append({
                "product_id": str(p.id),
                "sku": p.sku,
                "name": p.name,
                "purchase_price": str(p.purchase_price),
                "retail_price": str(p.retail_price),
                "required_floor": str(floor),
            })

    return {
        "reorders": reorders,
        "expiry_alerts": expiry_alerts,
        "dead_stock": dead_stock,
        "profit_risks": margin_risks,
    }
