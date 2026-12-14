"""Hardware models: WeighingScale, PrinterConfig, PairedDevice, RfidGarmentTag, EslTag, PromoSlide."""

from __future__ import annotations

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.catalog.models import Product, ProductVariant


class WeighingScaleConfig(models.Model):
    CONNECTION_CHOICES = [
        ("serial_rs232", "RS232 Serial COM Port"),
        ("usb_cdc", "USB Virtual COM (USB-CDC)"),
        ("usb_hid", "USB HID Scale / Keyboard"),
        ("simulated", "Offline Test / Simulated Scale"),
    ]
    PROTOCOL_CHOICES = [
        ("generic_ascii", "Generic ASCII (ST,GS,+000.000kg)"),
        ("toledo_8217", "Mettler Toledo 8217 / SICS"),
        ("cas_er", "CAS ER / CL Series"),
        ("essae_ds", "Essae DS / SI Series"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, default="Counter Weighing Scale")
    connection_mode = models.CharField(max_length=24, choices=CONNECTION_CHOICES, default="simulated")
    port_name = models.CharField(max_length=64, blank=True, default="COM3")
    baud_rate = models.PositiveIntegerField(default=9600)
    data_bits = models.PositiveSmallIntegerField(default=8)
    parity = models.CharField(max_length=4, default="N")
    stop_bits = models.PositiveSmallIntegerField(default=1)
    protocol = models.CharField(max_length=24, choices=PROTOCOL_CHOICES, default="generic_ascii")
    stable_readings_required = models.PositiveSmallIntegerField(default=2)
    timeout_ms = models.PositiveIntegerField(default=1200)
    default_unit = models.CharField(max_length=8, default="kg")
    allow_manual_fallback = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "weighing_scale_configs"


class PrinterConfig(models.Model):
    ROLE_CHOICES = [
        ("receipt", "Thermal Receipt Printer"),
        ("label", "Barcode Sticker / Label Printer"),
        ("kitchen", "Kitchen KOT Printer"),
        ("a4", "A4 / A5 Document Printer"),
    ]
    DRIVER_CHOICES = [
        ("windows_spooler", "Windows Native Printer Spooler"),
        ("escpos_serial", "ESC/POS Serial / USB COM"),
        ("escpos_network", "ESC/POS LAN TCP (9100)"),
        ("tspl_serial", "TSPL Barcode Printer"),
        ("zpl_network", "ZPL Zebra Network / USB"),
        ("simulated", "Offline PDF / Print Preview Fallback"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=24, choices=ROLE_CHOICES, default="receipt")
    driver_type = models.CharField(max_length=24, choices=DRIVER_CHOICES, default="simulated")
    target_port_or_queue = models.CharField(max_length=160, blank=True, default="")
    paper_width_mm = models.PositiveSmallIntegerField(default=80)
    open_cash_drawer = models.BooleanField(default=False)
    is_default = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "printer_configs"


class PairedDevice(models.Model):
    """QR-paired LAN devices: mobile scanners, mobile inventory counters, waiter tabs, displays."""

    ROLE_CHOICES = [
        ("mobile_scanner", "Mobile Wi-Fi Barcode Scanner"),
        ("mobile_inventory", "Mobile Inventory Counter"),
        ("waiter_tab", "Waiter Mobile Ordering"),
        ("customer_display", "Customer Secondary Display"),
        ("kds_screen", "Kitchen Display System"),
        ("tv_display", "Android TV Promo Display"),
        ("token_board", "Digital Token Board"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    device_role = models.CharField(max_length=32, choices=ROLE_CHOICES)
    pair_token = models.CharField(max_length=64, unique=True, db_index=True)
    pair_pin = models.CharField(max_length=12)
    paired_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "paired_devices"
        ordering = ["-created_at"]


class RfidGarmentTag(models.Model):
    """UHF/HF RFID EPC tag bound to garment products/variants for textile cycle counting."""

    STATUS_CHOICES = [("in_stock", "In Stock"), ("sold", "Sold"), ("transferred", "Transferred")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    epc_uid = models.CharField(max_length=64, unique=True, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="rfid_tags")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="in_stock")
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "rfid_garment_tags"


class EslTag(models.Model):
    """Electronic Shelf Label (ESL) mapping pushed via configurable local LAN gateways."""

    SYNC_CHOICES = [("pending", "Pending"), ("synced", "Synced"), ("queued_offline", "Queued (Gateway Offline)")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tag_id = models.CharField(max_length=64, unique=True, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="esl_tags")
    gateway_url = models.CharField(max_length=255, blank=True, default="")
    last_synced_price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    last_synced_name = models.CharField(max_length=200, blank=True, default="")
    sync_status = models.CharField(max_length=24, choices=SYNC_CHOICES, default="pending")
    last_error = models.CharField(max_length=255, blank=True, default="")
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "esl_tags"


class PromoSlide(models.Model):
    """Local Android TV promotional board items."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=255, blank=True, default="")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    promo_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    duration_sec = models.PositiveSmallIntegerField(default=8)
    sort_order = models.PositiveSmallIntegerField(default=10)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "promo_slides"
        ordering = ["sort_order", "title"]
