"""Restaurant models: DiningTable, KitchenOrder, KitchenOrderItem."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.catalog.models import Product


class DiningTable(models.Model):
    STATUS_CHOICES = [("available", "Available"), ("occupied", "Occupied"), ("billed", "Billed")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    floor = models.CharField(max_length=64, default="Main Hall")
    table_code = models.CharField(max_length=32, unique=True)
    seats = models.PositiveSmallIntegerField(default=4)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="available")

    class Meta:
        db_table = "dining_tables"
        ordering = ["floor", "table_code"]


class KitchenOrder(models.Model):
    ORDER_TYPES = [("dine_in", "Dine-In"), ("takeaway", "Takeaway"), ("delivery", "Delivery")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("preparing", "Preparing"),
        ("ready", "Ready"),
        ("served", "Served"),
        ("cancelled", "Cancelled"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kot_number = models.CharField(max_length=48, unique=True)
    token_number = models.PositiveIntegerField(db_index=True)
    request_id = models.CharField(max_length=80, unique=True)
    order_type = models.CharField(max_length=16, choices=ORDER_TYPES, default="dine_in")
    table = models.ForeignKey(DiningTable, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    waiter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    customer_name = models.CharField(max_length=120, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending")
    ingredient_deducted = models.BooleanField(default=False)
    notes = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "kitchen_orders"
        ordering = ["-created_at"]


class KitchenOrderItem(models.Model):
    PORTIONS = [("full", "Full"), ("half", "Half")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(KitchenOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    item_name = models.CharField(max_length=200)
    portion = models.CharField(max_length=16, choices=PORTIONS, default="full")
    quantity = models.DecimalField(max_digits=12, decimal_places=4, default=Decimal("1.0000"))
    modifiers = models.JSONField(default=list, blank=True)
    kitchen_station = models.CharField(max_length=48, default="Main Kitchen")
    note = models.CharField(max_length=160, blank=True, default="")

    class Meta:
        db_table = "kitchen_order_items"
