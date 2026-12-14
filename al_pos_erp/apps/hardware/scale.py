"""Digital weighing scale RS232/USB protocol parser, stable-weight detector, tare/net calculator & PLU sync."""

from __future__ import annotations

import csv
import io
import re
from decimal import Decimal
from typing import Iterable, Optional

from django.utils import timezone
from serial.tools import list_ports

from apps.core.decimal_math import quantize_qty, to_decimal
from apps.grocery.models import PluEntry
from .models import WeighingScaleConfig

FRAME_RE = re.compile(
    r"(?:(?P<status>ST|US|OL)\s*,\s*(?P<mode>GS|NT)\s*,\s*)?(?P<sign>[+-]?)\s*(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|lb)?",
    re.IGNORECASE,
)


class ScaleReadError(ValueError):
    """Raised when a raw scale frame cannot be parsed into a valid weight."""


def list_serial_ports() -> list[dict]:
    """Enumerate local OS serial & USB-CDC COM ports without opening any hardware handle."""
    ports = []
    for p in list_ports.comports():
        ports.append(
            {
                "device": p.device,
                "description": p.description or "",
                "hwid": p.hwid or "",
                "manufacturer": getattr(p, "manufacturer", "") or "",
            }
        )
    return ports


def parse_scale_frame(raw_frame: str, *, protocol: str = "generic_ascii", target_unit: str = "kg") -> dict:
    """
    Parse RS232/USB ASCII frames from Generic/Toledo/CAS/Essae scales into exact Decimal weights.
    Supports stable flag (ST vs US), overload rejection (OL), gross/net indicators, and g -> kg scaling.
    """
    text = (raw_frame or "").strip()
    if not text:
        raise ScaleReadError("Empty frame received from weighing scale.")
    if text.upper().startswith("OL"):
        raise ScaleReadError("Weighing scale reports overload (OL).")

    match = FRAME_RE.search(text)
    if not match:
        raise ScaleReadError(f"Unrecognized scale frame format: {text!r}")

    status_flag = (match.group("status") or "ST").upper()
    if status_flag == "OL":
        raise ScaleReadError("Weighing scale reports overload (OL).")

    sign = match.group("sign") or ""
    if sign == "-":
        raise ScaleReadError("Negative gross reading on scale; zero/tare the pan before weighing.")

    raw_weight = to_decimal(match.group("num"))
    unit = (match.group("unit") or target_unit or "kg").lower()

    if unit == "g" and target_unit == "kg":
        normalized_weight = quantize_qty(raw_weight / Decimal("1000"))
    elif unit == "kg" and target_unit == "g":
        normalized_weight = quantize_qty(raw_weight * Decimal("1000"))
    elif unit == "lb" and target_unit == "kg":
        normalized_weight = quantize_qty(raw_weight * Decimal("0.453592"))
    else:
        normalized_weight = quantize_qty(raw_weight)

    return {
        "stable": status_flag == "ST",
        "mode": (match.group("mode") or "GS").upper(),
        "weight": normalized_weight,
        "unit": target_unit,
        "protocol": protocol,
        "raw_frame": text,
    }


def evaluate_frames_with_tare(
    frames: Iterable[str],
    *,
    tare_weight="0.0000",
    protocol: str = "generic_ascii",
    target_unit: str = "kg",
    stable_required: int = 2,
) -> dict:
    """Detect stable weight across consecutive readings and compute exact Tare / Net weight."""
    tare = quantize_qty(to_decimal(tare_weight or "0"))
    if tare < 0:
        raise ScaleReadError("Tare weight cannot be negative.")

    parsed = []
    for f in frames:
        try:
            parsed.append(parse_scale_frame(f, protocol=protocol, target_unit=target_unit))
        except ScaleReadError:
            continue

    if not parsed:
        return {
            "connected": False,
            "stable": False,
            "gross_weight": "0.0000",
            "tare_weight": str(tare),
            "net_weight": "0.0000",
            "unit": target_unit,
            "manual_fallback": True,
            "message": "No valid readings received from scale. Use manual entry fallback.",
        }

    # Stable if any explicit ST frame appears at end OR last N consecutive weights match cleanly
    last = parsed[-1]
    recent = parsed[-max(1, stable_required) :]
    consecutive_match = len(recent) >= stable_required and len({r["weight"] for r in recent}) == 1
    is_stable = bool(last["stable"] or consecutive_match)
    gross = last["weight"]
    net = quantize_qty(max(Decimal("0.0000"), gross - tare))

    return {
        "connected": True,
        "stable": is_stable,
        "gross_weight": str(gross),
        "tare_weight": str(tare),
        "net_weight": str(net),
        "unit": target_unit,
        "raw_frame": last["raw_frame"],
        "manual_fallback": False,
        "message": "Stable reading captured." if is_stable else "Weight fluctuating — wait for ST or enter manually.",
    }


def read_from_configured_scale(
    config: WeighingScaleConfig,
    *,
    tare_weight="0.0000",
    simulated_frames: Optional[list[str]] = None,
) -> dict:
    """
    Read live weight from serial RS232 / USB-CDC scale hardware, falling back gracefully on disconnect.
    Never claims hardware connected when port cannot be opened.
    """
    if simulated_frames is not None:
        return evaluate_frames_with_tare(
            simulated_frames,
            tare_weight=tare_weight,
            protocol=config.protocol,
            target_unit=config.default_unit,
            stable_required=config.stable_readings_required,
        )

    if config.connection_mode == "simulated":
        return evaluate_frames_with_tare(
            ["ST,GS,+001.250kg", "ST,GS,+001.250kg"],
            tare_weight=tare_weight,
            protocol=config.protocol,
            target_unit=config.default_unit,
            stable_required=config.stable_readings_required,
        )

    if config.connection_mode in ("serial_rs232", "usb_cdc"):
        import serial

        parity_map = {
            "N": serial.PARITY_NONE,
            "E": serial.PARITY_EVEN,
            "O": serial.PARITY_ODD,
        }
        timeout_sec = max(0.2, float(config.timeout_ms) / 1000.0)
        try:
            with serial.Serial(
                port=config.port_name,
                baudrate=config.baud_rate,
                bytesize=config.data_bits,
                parity=parity_map.get(config.parity, serial.PARITY_NONE),
                stopbits=config.stop_bits,
                timeout=timeout_sec,
            ) as ser:
                frames = []
                for _ in range(max(2, config.stable_readings_required + 1)):
                    line = ser.readline().decode("ascii", errors="ignore").strip()
                    if line:
                        frames.append(line)
                res = evaluate_frames_with_tare(
                    frames,
                    tare_weight=tare_weight,
                    protocol=config.protocol,
                    target_unit=config.default_unit,
                    stable_required=config.stable_readings_required,
                )
                return res
        except Exception as exc:
            return {
                "connected": False,
                "stable": False,
                "gross_weight": "0.0000",
                "tare_weight": str(quantize_qty(to_decimal(tare_weight or "0"))),
                "net_weight": "0.0000",
                "unit": config.default_unit,
                "manual_fallback": True,
                "message": f"Scale port '{config.port_name}' unavailable ({exc}). Manual entry fallback active.",
            }

    return {
        "connected": False,
        "stable": False,
        "gross_weight": "0.0000",
        "tare_weight": str(quantize_qty(to_decimal(tare_weight or "0"))),
        "net_weight": "0.0000",
        "unit": config.default_unit,
        "manual_fallback": True,
        "message": "USB-HID keyboard scale listens directly in input field; use manual weight entry as fallback.",
    }


def export_scale_plu_sync() -> dict:
    """Export all active PLUs in universal CSV format for weighing scale memory upload and mark sync time."""
    entries = list(PluEntry.objects.select_related("product", "unit").filter(active=True).order_by("plu_code"))
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["PLU", "SKU", "ProductName", "PricePerUnit", "Unit", "TareWeight", "ShelfLifeDays", "Department"])
    now = timezone.now()
    for e in entries:
        price = e.price_override if e.price_override is not None else e.product.retail_price
        writer.writerow([e.plu_code, e.product.sku, e.product.name, str(price), e.unit.code, str(e.tare_weight), e.shelf_life_days, e.department_code])
    PluEntry.objects.filter(id__in=[e.id for e in entries]).update(last_synced_at=now)
    return {"count": len(entries), "synced_at": now.isoformat(), "csv_payload": buf.getvalue()}
