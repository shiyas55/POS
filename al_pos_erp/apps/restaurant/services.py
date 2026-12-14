"""KOT creation, single-pass recipe BOM ingredient deduction & WebSocket KDS/Token broadcast."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Product, ProductComponent
from apps.catalog.services import convert_quantity
from apps.core.decimal_math import quantize_qty, to_decimal
from apps.core.services import log_audit
from apps.realtime.broadcaster import broadcast_event
from apps.sales.models import StockMovement
from .models import DiningTable, KitchenOrder, KitchenOrderItem


class KitchenOrderError(ValueError):
    """Raised on duplicate or invalid kitchen order requests."""


def _next_kot_and_token() -> tuple[str, int]:
    today = timezone.localdate().strftime("%Y%m%d")
    prefix = f"KOT-{today}-"
    count_today = KitchenOrder.objects.filter(kot_number__startswith=prefix).count() + 1
    while KitchenOrder.objects.filter(kot_number=f"{prefix}{count_today:04d}").exists():
        count_today += 1
    return f"{prefix}{count_today:04d}", 100 + count_today


@transaction.atomic
def create_kitchen_order(
    *,
    items: list[dict],
    order_type: str = "dine_in",
    table_id: Optional[str] = None,
    customer_name: str = "",
    notes: str = "",
    request_id: Optional[str] = None,
    waiter=None,
) -> KitchenOrder:
    """Create KOT atomically with idempotency, half/full recipe BOM deduction, and KDS/Token push."""
    req_id = (request_id or "").strip() or str(uuid.uuid4())
    existing = KitchenOrder.objects.prefetch_related("items").filter(request_id=req_id).first()
    if existing:
        return existing

    if not items:
        raise KitchenOrderError("Kitchen order must include at least one item.")

    table = None
    if table_id:
        table = DiningTable.objects.select_for_update().get(id=table_id)
        table.status = "occupied"
        table.save(update_fields=["status"])

    kot_no, token_no = _next_kot_and_token()
    order = KitchenOrder.objects.create(
        kot_number=kot_no,
        token_number=token_no,
        request_id=req_id,
        order_type=order_type,
        table=table,
        waiter=waiter if (waiter and getattr(waiter, "is_authenticated", False)) else None,
        customer_name=(customer_name or "").strip(),
        notes=(notes or "").strip(),
        status="pending",
    )

    locked_ingredients: dict = {}
    for row in items:
        prod = Product.objects.select_related("base_unit").get(id=row["product_id"])
        qty = quantize_qty(to_decimal(row.get("quantity", "1")))
        if qty <= 0:
            raise KitchenOrderError("Order item quantity must be positive.")
        portion = row.get("portion", "full")
        if portion not in ("full", "half"):
            portion = "full"

        KitchenOrderItem.objects.create(
            order=order,
            product=prod,
            item_name=prod.name,
            portion=portion,
            quantity=qty,
            modifiers=row.get("modifiers") or [],
            kitchen_station=row.get("kitchen_station") or "Main Kitchen",
            note=row.get("note", ""),
        )

        # Deduct configured recipe BOM ingredients once inside transaction
        if prod.product_type == "recipe":
            portion_factor = Decimal("0.5") if portion == "half" else Decimal("1")
            comps = ProductComponent.objects.select_related("component", "component__base_unit", "unit").filter(parent=prod)
            for comp in comps:
                cid = str(comp.component_id)
                if cid not in locked_ingredients:
                    locked_ingredients[cid] = Product.objects.select_for_update().select_related("base_unit").get(id=cid)
                ing = locked_ingredients[cid]
                needed = convert_quantity(
                    quantity=quantize_qty(comp.quantity * qty * portion_factor),
                    from_unit=comp.unit,
                    to_unit=ing.base_unit,
                    product=ing,
                )
                ing.stock_qty = quantize_qty(ing.stock_qty - needed)
                ing.save(update_fields=["stock_qty", "updated_at"])
                StockMovement.objects.create(
                    product=ing,
                    user=waiter if (waiter and getattr(waiter, "is_authenticated", False)) else None,
                    kind="sale",
                    reference=kot_no,
                    qty_delta=-needed,
                    balance_after=ing.stock_qty,
                    note=f"Recipe BOM deduction for {prod.name} ({portion})",
                )

    order.ingredient_deducted = True
    order.save(update_fields=["ingredient_deducted"])

    payload = {
        "id": str(order.id),
        "kot_number": order.kot_number,
        "token_number": order.token_number,
        "order_type": order.order_type,
        "table": table.table_code if table else None,
        "status": order.status,
    }
    broadcast_event("kds", "kot_created", payload)
    broadcast_event("token_display", "token_updated", payload)
    log_audit("kot_created", user=waiter, entity_type="KitchenOrder", entity_id=str(order.id), detail=payload)
    return order


@transaction.atomic
def update_kot_status(*, order_id, status_value: str, user=None) -> KitchenOrder:
    order = KitchenOrder.objects.select_for_update().select_related("table").get(id=order_id)
    valid = {"pending", "preparing", "ready", "served", "cancelled"}
    if status_value not in valid:
        raise KitchenOrderError(f"Invalid KOT status '{status_value}'.")
    order.status = status_value
    order.save(update_fields=["status", "updated_at"])
    if status_value in ("served", "cancelled") and order.table:
        order.table.status = "available"
        order.table.save(update_fields=["status"])
    payload = {
        "id": str(order.id),
        "kot_number": order.kot_number,
        "token_number": order.token_number,
        "status": order.status,
        "table": order.table.table_code if order.table else None,
    }
    broadcast_event("kds", "kot_updated", payload)
    broadcast_event("token_display", "token_updated", payload)
    return order
