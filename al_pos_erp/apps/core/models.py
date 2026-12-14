"""Core database models: User accounts/roles, BusinessProfile, and AuditLog."""

from __future__ import annotations

import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


ROLE_CHOICES = [
    ("administrator", "Administrator"),
    ("manager", "Manager"),
    ("cashier", "Cashier"),
    ("technician", "Technician"),
    ("waiter", "Waiter"),
]

ROLE_DEFAULT_PERMISSIONS = {
    "administrator": [
        "view_products", "edit_products", "delete_products",
        "view_sales", "create_sales", "apply_discount", "change_price", "refund_sale", "void_sale",
        "view_inventory", "adjust_stock", "repack_stock",
        "view_purchases", "create_purchases",
        "view_contacts", "edit_contacts",
        "view_accounts", "edit_accounts",
        "view_reports", "manage_users", "manage_settings", "manage_backup",
    ],
    "manager": [
        "view_products", "edit_products",
        "view_sales", "create_sales", "apply_discount", "change_price", "refund_sale", "void_sale",
        "view_inventory", "adjust_stock", "repack_stock",
        "view_purchases", "create_purchases",
        "view_contacts", "edit_contacts",
        "view_accounts", "edit_accounts",
        "view_reports", "manage_backup",
    ],
    "cashier": [
        "view_products", "view_sales", "create_sales", "view_inventory", "view_contacts",
    ],
    "technician": [
        "view_products", "edit_products", "view_inventory", "adjust_stock",
        "view_reports", "manage_settings", "manage_backup",
    ],
    "waiter": [
        "view_products", "create_sales",
    ],
}


class ErpUser(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=150, blank=True, default="")
    role = models.CharField(max_length=32, choices=ROLE_CHOICES, default="cashier")
    custom_permissions = models.BooleanField(default=False)
    permissions_list = models.JSONField(default=list, blank=True)
    rfid_badge_uid = models.CharField(max_length=64, unique=True, null=True, blank=True)

    class Meta:
        db_table = "erp_users"

    def effective_permissions(self) -> set[str]:
        if self.is_superuser or self.role == "administrator":
            return set(ROLE_DEFAULT_PERMISSIONS["administrator"])
        if self.custom_permissions:
            return set(self.permissions_list or [])
        return set(ROLE_DEFAULT_PERMISSIONS.get(self.role, []))

    def has_erp_perm(self, perm: str) -> bool:
        return self.is_active and perm in self.effective_permissions()


class BusinessProfile(models.Model):
    """Singleton active store configuration and dynamic industry preset state."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    shop_id = models.CharField(max_length=64, default="AL-SHOP-001")
    business_name = models.CharField(max_length=200, default="AL POS ERP Store")
    tagline = models.CharField(max_length=255, blank=True, default="")
    business_logo = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=64, blank=True, default="")
    email = models.CharField(max_length=120, blank=True, default="")
    address = models.TextField(blank=True, default="")
    gst_number = models.CharField(max_length=64, blank=True, default="")
    fssai_number = models.CharField(max_length=64, blank=True, default="")
    state_code = models.CharField(max_length=16, blank=True, default="32")
    currency_code = models.CharField(max_length=12, default="INR")
    currency_symbol = models.CharField(max_length=8, default="₹")
    business_upi_id = models.CharField(max_length=120, blank=True, default="")
    business_upi_name = models.CharField(max_length=120, blank=True, default="")
    min_margin_pct = models.DecimalField(max_digits=5, decimal_places=2, default="0.00")
    auto_backup_hours = models.PositiveSmallIntegerField(default=24)
    gst_inclusive = models.BooleanField(default=True)
    allow_negative_stock = models.BooleanField(default=False)
    business_mode = models.CharField(max_length=32, default="general_retail")
    enabled_features = models.JSONField(default=dict, blank=True)
    hardware_config = models.JSONField(default=dict, blank=True)
    theme = models.CharField(max_length=16, default="light")
    language = models.CharField(max_length=8, default="en")
    pos_layout = models.CharField(max_length=24, default="desktop")
    setup_completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "business_profile"


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(ErpUser, null=True, blank=True, on_delete=models.SET_NULL)
    username = models.CharField(max_length=150, blank=True, default="")
    action = models.CharField(max_length=80, db_index=True)
    entity_type = models.CharField(max_length=64, blank=True, default="")
    entity_id = models.CharField(max_length=64, blank=True, default="")
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
