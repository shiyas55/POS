"""DRF serializers for core users, profile, presets, audit logs."""

from __future__ import annotations

from rest_framework import serializers

from .models import AuditLog, BusinessProfile, ErpUser


class ErpUserSerializer(serializers.ModelSerializer):
    effective_permissions = serializers.SerializerMethodField()

    class Meta:
        model = ErpUser
        fields = [
            "id",
            "username",
            "full_name",
            "role",
            "rfid_badge_uid",
            "is_active",
            "custom_permissions",
            "permissions_list",
            "effective_permissions",
            "date_joined",
        ]
        read_only_fields = ["id", "date_joined", "effective_permissions"]

    def get_effective_permissions(self, obj: ErpUser) -> list[str]:
        return sorted(obj.effective_permissions())


class BusinessProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessProfile
        fields = [
            "shop_id",
            "business_name",
            "tagline",
            "business_logo",
            "phone",
            "email",
            "address",
            "gst_number",
            "fssai_number",
            "state_code",
            "currency_code",
            "currency_symbol",
            "business_upi_id",
            "business_upi_name",
            "min_margin_pct",
            "auto_backup_hours",
            "gst_inclusive",
            "allow_negative_stock",
            "business_mode",
            "enabled_features",
            "hardware_config",
            "theme",
            "language",
            "pos_layout",
            "setup_completed",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "username", "action", "entity_type", "entity_id", "detail"]
