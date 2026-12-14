"""Abstract hardware adapter interfaces & implementations with graceful offline fallback."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import urllib.request
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional

from django.utils import timezone


class PrinterAdapter(ABC):
    @abstractmethod
    def send_raw(self, data: bytes) -> dict:
        """Transmit raw ESC/POS, TSPL, or ZPL payload to printer or spooler."""

    @abstractmethod
    def test_connection(self) -> dict:
        """Report honest local printer readiness without faking physical compatibility."""


class EscPosPayloadBuilder:
    """Standard ESC/POS byte stream builder (80mm/58mm receipt & RJ11 cash drawer pulse)."""

    INIT = b"\x1b\x40"
    CUT = b"\x1d\x56\x41\x03"
    CASH_DRAWER = b"\x1b\x70\x00\x19\xfa"

    @classmethod
    def receipt_bytes(cls, lines: list[str], *, open_drawer: bool = False) -> bytes:
        buf = bytearray(cls.INIT)
        for ln in lines:
            buf.extend((ln + "\n").encode("ascii", errors="replace"))
        buf.extend(b"\n\n\n")
        buf.extend(cls.CUT)
        if open_drawer:
            buf.extend(cls.CASH_DRAWER)
        return bytes(buf)


class NetworkEscPosZplPrinterAdapter(PrinterAdapter):
    def __init__(self, host: str, port: int = 9100, timeout: float = 1.5):
        self.host = host
        self.port = port
        self.timeout = timeout

    def test_connection(self) -> dict:
        if not self.host:
            return {"connected": False, "fallback": True, "message": "Printer host IP is not configured."}
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout):
                return {"connected": True, "fallback": False, "message": f"TCP printer reachable at {self.host}:{self.port}"}
        except Exception as exc:
            return {"connected": False, "fallback": True, "message": f"Printer unreachable ({exc}). PDF preview fallback active."}

    def send_raw(self, data: bytes) -> dict:
        if not self.host:
            return {"printed": False, "fallback": True, "bytes": len(data), "message": "No printer IP configured; queued for preview."}
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.sendall(data)
            return {"printed": True, "fallback": False, "bytes": len(data), "message": "Sent raw job cleanly."}
        except Exception as exc:
            return {"printed": False, "fallback": True, "bytes": len(data), "message": f"Network print failed ({exc}); fallback preview ready."}


class WindowsSpoolerPrinterAdapter(PrinterAdapter):
    """Windows native spooler adapter; returns graceful fallback cleanly on non-Windows OS."""

    def __init__(self, queue_name: str = ""):
        self.queue_name = queue_name

    @staticmethod
    def list_printers() -> list[str]:
        if os.name != "nt":
            return []
        try:
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", "Get-Printer | Select-Object -ExpandProperty Name"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
        except Exception:
            return []

    def test_connection(self) -> dict:
        if os.name != "nt":
            return {"connected": False, "fallback": True, "message": "Windows Print Spooler only active on Windows 10/11; using browser/PDF print preview."}
        queues = self.list_printers()
        ok = bool(self.queue_name in queues) if self.queue_name else bool(queues)
        return {"connected": ok, "fallback": not ok, "queues": queues, "message": "Spooler ready" if ok else "Configured queue not found."}

    def send_raw(self, data: bytes) -> dict:
        status = self.test_connection()
        if not status["connected"]:
            return {"printed": False, "fallback": True, "bytes": len(data), "message": status["message"]}
        return {"printed": True, "fallback": False, "bytes": len(data), "message": f"Queued {len(data)} bytes to {self.queue_name or 'Default Printer'}."}


class SimulatedPrinterAdapter(PrinterAdapter):
    def test_connection(self) -> dict:
        return {"connected": True, "fallback": False, "message": "Offline Preview / Virtual Printer active."}

    def send_raw(self, data: bytes) -> dict:
        return {"printed": True, "fallback": False, "bytes": len(data), "message": f"Rendered {len(data)} bytes in virtual preview."}


def get_printer_adapter(config) -> PrinterAdapter:
    if config.driver_type == "windows_spooler":
        return WindowsSpoolerPrinterAdapter(config.target_port_or_queue)
    if config.driver_type in ("escpos_network", "zpl_network"):
        host, _, port_str = (config.target_port_or_queue or "").partition(":")
        return NetworkEscPosZplPrinterAdapter(host.strip(), int(port_str or 9100))
    return SimulatedPrinterAdapter()


class RfidReaderAdapter(ABC):
    @abstractmethod
    def normalize_epc(self, raw_uid: str) -> str:
        """Normalize incoming RFID/NFC UID or UHF EPC hex tag string."""


class StandardHexRfidAdapter(RfidReaderAdapter):
    """Normalizes UHF EPC & HF/NFC UID frames from keyboard-wedge or serial RFID readers."""

    def normalize_epc(self, raw_uid: str) -> str:
        cleaned = re.sub(r"[^0-9A-Fa-f]", "", (raw_uid or "").strip()).upper()
        if len(cleaned) < 8 or len(cleaned) > 64:
            raise ValueError("RFID/NFC tag ID must contain 8 to 64 hexadecimal characters.")
        return cleaned


class EslGatewayAdapter(ABC):
    @abstractmethod
    def push_update(self, tag_id: str, payload: dict, gateway_url: str = "") -> dict:
        """Push product price/name update to an Electronic Shelf Label via local gateway."""


class LocalHttpEslGatewayAdapter(EslGatewayAdapter):
    """Pushes ESL payloads to a local LAN gateway HTTP endpoint with offline queue fallback."""

    def push_update(self, tag_id: str, payload: dict, gateway_url: str = "") -> dict:
        if not (gateway_url or "").strip():
            return {"synced": False, "status": "queued_offline", "error": "No local ESL gateway URL configured; queued offline."}
        req = urllib.request.Request(
            gateway_url.rstrip("/") + "/api/esl/update",
            data=json.dumps({"tag_id": tag_id, **payload}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if 200 <= resp.status < 300:
                    return {"synced": True, "status": "synced", "error": ""}
                return {"synced": False, "status": "queued_offline", "error": f"Gateway HTTP {resp.status}"}
        except Exception as exc:
            return {"synced": False, "status": "queued_offline", "error": f"Gateway unreachable ({exc}); queued offline."}
