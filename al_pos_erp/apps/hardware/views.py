"""Hardware, QR pairing, mobile LAN scan bridge, RFID garment cycle count, ESL & Promo TV views."""

from __future__ import annotations

import base64
import io
import secrets
import socket

import qrcode
from qrcode.image.svg import SvgPathImage
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.core.permissions import require_feature, require_perm
from apps.core.services import log_audit
from apps.grocery.barcode_parser import resolve_scanned_barcode
from apps.realtime.broadcaster import broadcast_event
from .adapters import EscPosPayloadBuilder, LocalHttpEslGatewayAdapter, StandardHexRfidAdapter, WindowsSpoolerPrinterAdapter, get_printer_adapter
from .models import EslTag, PairedDevice, PrinterConfig, PromoSlide, RfidGarmentTag, WeighingScaleConfig
from .scale import export_scale_plu_sync, list_serial_ports, read_from_configured_scale
from .serializers import (
    EslTagSerializer,
    PairedDeviceSerializer,
    PrinterConfigSerializer,
    PromoSlideSerializer,
    RfidGarmentTagSerializer,
    WeighingScaleConfigSerializer,
)


def _get_or_create_default_scale() -> WeighingScaleConfig:
    cfg = WeighingScaleConfig.objects.filter(active=True).first()
    return cfg or WeighingScaleConfig.objects.create()


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def _make_qr_svg(text: str) -> str:
    img = qrcode.make(text, image_factory=SvgPathImage, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


class ScaleConfigView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("manage_settings")()]

    def get(self, request):
        cfg = _get_or_create_default_scale()
        return Response({"config": WeighingScaleConfigSerializer(cfg).data, "ports": list_serial_ports()})

    def patch(self, request):
        cfg = _get_or_create_default_scale()
        ser = WeighingScaleConfigSerializer(cfg, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response({"config": ser.data, "ports": list_serial_ports()})


class ScaleReadTestView(APIView):
    permission_classes = [require_perm("view_products"), require_feature("scale_integration")]

    def post(self, request):
        cfg = _get_or_create_default_scale()
        return Response(read_from_configured_scale(cfg, tare_weight=request.data.get("tare_weight", "0"), simulated_frames=request.data.get("simulated_frames")))


class ScalePluSyncView(APIView):
    permission_classes = [require_perm("edit_products"), require_feature("scale_integration")]

    def post(self, request):
        return Response(export_scale_plu_sync())


class PrinterListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("manage_settings")()]

    def get(self, request):
        return Response({
            "printers": PrinterConfigSerializer(PrinterConfig.objects.all(), many=True).data,
            "windows_queues": WindowsSpoolerPrinterAdapter.list_printers(),
        })

    def post(self, request):
        ser = PrinterConfigSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj = ser.save()
        return Response(PrinterConfigSerializer(obj).data, status=status.HTTP_201_CREATED)


class PrinterTestView(APIView):
    permission_classes = [require_perm("view_products")]

    def post(self, request, pk):
        cfg = PrinterConfig.objects.get(pk=pk)
        adapter = get_printer_adapter(cfg)
        payload = EscPosPayloadBuilder.receipt_bytes(["AL POS ERP HARDWARE TEST", f"Printer: {cfg.name}"], open_drawer=cfg.open_cash_drawer)
        res = adapter.send_raw(payload)
        return Response({"test": adapter.test_connection(), "job": res})


class PairedDeviceListCreateView(APIView):
    """Create QR pairing tokens for mobile scanners, inventory counters, waiter tabs & displays."""

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [require_perm("view_products")()]
        return [require_perm("manage_settings")(), require_feature("mobile_scanner")()]

    def get(self, request):
        return Response(PairedDeviceSerializer(PairedDevice.objects.filter(active=True), many=True).data)

    def post(self, request):
        name = (request.data.get("name") or "Mobile Device").strip()
        role = request.data.get("device_role") or "mobile_scanner"
        token = secrets.token_urlsafe(18)
        pin = str(secrets.randbelow(900000) + 100000)
        dev = PairedDevice.objects.create(name=name, device_role=role, pair_token=token, pair_pin=pin, paired_by=request.user)
        host = request.get_host()
        if host.startswith("127.0.0.1") or host.startswith("localhost"):
            port = host.split(":")[1] if ":" in host else "8000"
            host = f"{_detect_lan_ip()}:{port}"
        pair_url = f"http://{host}/mobile/?pair={token}"
        qr_svg = _make_qr_svg(pair_url)
        data = PairedDeviceSerializer(dev).data
        data["pair_url"] = pair_url
        data["qr_svg"] = qr_svg
        data["qr_data_uri"] = "data:image/svg+xml;base64," + base64.b64encode(qr_svg.encode("utf-8")).decode("ascii")
        log_audit("device_pair_created", user=request.user, entity_type="PairedDevice", entity_id=str(dev.id), detail={"role": role})
        return Response(data, status=status.HTTP_201_CREATED)


class PairedDeviceVerifyAndPushScanView(APIView):
    """Lightweight LAN mobile endpoint using pair token (no desktop password needed once QR-paired)."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        token = (request.query_params.get("token") or "").strip()
        pin = (request.query_params.get("pin") or "").strip()
        dev = PairedDevice.objects.filter(active=True).filter(pair_token=token).first() if token else None
        if not dev and pin:
            dev = PairedDevice.objects.filter(active=True, pair_pin=pin).first()
        if not dev:
            return Response({"detail": "Invalid or expired pairing QR/PIN."}, status=status.HTTP_401_UNAUTHORIZED)
        dev.last_seen_at = timezone.now()
        dev.save(update_fields=["last_seen_at"])
        return Response({"device": PairedDeviceSerializer(dev).data})

    def post(self, request):
        token = (request.data.get("token") or "").strip()
        code = (request.data.get("barcode") or "").strip()
        dev = PairedDevice.objects.filter(pair_token=token, active=True).first()
        if not dev:
            return Response({"detail": "Unpaired mobile device."}, status=status.HTTP_401_UNAUTHORIZED)
        if not code:
            return Response({"detail": "Barcode is required."}, status=status.HTTP_400_BAD_REQUEST)
        dev.last_seen_at = timezone.now()
        dev.save(update_fields=["last_seen_at"])
        hit = resolve_scanned_barcode(code)
        broadcast_event(
            "mobile_scans",
            "remote_barcode_scan",
            {
                "device": dev.name,
                "device_role": dev.device_role,
                "barcode": code,
                "found": bool(hit),
                "product_name": hit["product"].name if hit else None,
                "sku": hit["product"].sku if hit else None,
            },
        )
        return Response({
            "ok": True,
            "barcode": code,
            "found": bool(hit),
            "product_name": hit["product"].name if hit else None,
            "retail_price": str(hit["unit_price"]) if hit else None,
        })


class RfidGarmentView(APIView):
    def get_permissions(self):
        return [require_perm("view_products")(), require_feature("rfid_garments")()]

    def get(self, request):
        return Response(RfidGarmentTagSerializer(RfidGarmentTag.objects.select_related("product", "variant").all()[:300], many=True).data)

    def post(self, request):
        adapter = StandardHexRfidAdapter()
        try:
            epc = adapter.normalize_epc(request.data.get("epc_uid", ""))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Lookup mode when 'product' is omitted (inventory cycle count or POS scan)
        if not request.data.get("product"):
            tag = RfidGarmentTag.objects.select_related("product", "variant").filter(epc_uid=epc).first()
            if not tag:
                return Response({"detail": f"RFID tag '{epc}' is not registered."}, status=status.HTTP_404_NOT_FOUND)
            tag.save(update_fields=["last_seen_at"])
            return Response(RfidGarmentTagSerializer(tag).data)

        tag, _ = RfidGarmentTag.objects.update_or_create(
            epc_uid=epc,
            defaults={
                "product_id": request.data["product"],
                "variant_id": request.data.get("variant") or None,
                "status": request.data.get("status", "in_stock"),
            },
        )
        return Response(RfidGarmentTagSerializer(tag).data, status=status.HTTP_201_CREATED)


class EslGatewayView(APIView):
    permission_classes = [require_perm("edit_products"), require_feature("esl_gateway")]

    def get(self, request):
        return Response(EslTagSerializer(EslTag.objects.select_related("product").all(), many=True).data)

    def post(self, request):
        action = request.data.get("action") or "bind_and_sync"
        adapter = LocalHttpEslGatewayAdapter()
        if action == "sync_all":
            tags = list(EslTag.objects.select_related("product").all())
            results = []
            for tag in tags:
                res = adapter.push_update(
                    tag.tag_id,
                    {"name": tag.product.name, "price": str(tag.product.retail_price), "unit": tag.product.base_unit.code},
                    tag.gateway_url,
                )
                tag.sync_status = res["status"]
                tag.last_error = res["error"]
                if res["synced"]:
                    tag.last_synced_price = tag.product.retail_price
                    tag.last_synced_name = tag.product.name
                    tag.last_synced_at = timezone.now()
                tag.save()
                results.append({"tag_id": tag.tag_id, **res})
            return Response({"results": results})

        prod = Product.objects.select_related("base_unit").get(id=request.data["product"])
        tag, _ = EslTag.objects.update_or_create(
            tag_id=request.data["tag_id"].strip(),
            defaults={"product": prod, "gateway_url": request.data.get("gateway_url", "").strip()},
        )
        res = adapter.push_update(
            tag.tag_id,
            {"name": prod.name, "price": str(prod.retail_price), "unit": prod.base_unit.code},
            tag.gateway_url,
        )
        tag.sync_status = res["status"]
        tag.last_error = res["error"]
        if res["synced"]:
            tag.last_synced_price = prod.retail_price
            tag.last_synced_name = prod.name
            tag.last_synced_at = timezone.now()
        tag.save()
        return Response(EslTagSerializer(tag).data, status=status.HTTP_201_CREATED)


class PromoSlideView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [require_perm("edit_products")(), require_feature("promo_tv_display")()]

    def get(self, request):
        return Response(PromoSlideSerializer(PromoSlide.objects.select_related("product").filter(active=True), many=True).data)

    def post(self, request):
        ser = PromoSlideSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        slide = ser.save()
        broadcast_event("tv_display", "promo_updated", PromoSlideSerializer(slide).data)
        return Response(PromoSlideSerializer(slide).data, status=status.HTTP_201_CREATED)
