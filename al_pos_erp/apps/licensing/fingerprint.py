"""Hardware-bound machine fingerprinting compatible with both AL1 and TK1 licenses."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
from functools import lru_cache
from pathlib import Path


def _read_machine_material(data_dir: Path) -> str:
    if sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            for line in res.stdout.splitlines():
                if '"IOPlatformUUID"' in line:
                    parts = line.split('"')
                    if len(parts) >= 4 and parts[3].strip():
                        return f"mac_uuid:{parts[3].strip()}"
        except Exception:
            pass
    elif os.name == "nt":
        ps_script = (
            "$a=@();"
            "$g=(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Cryptography' -ErrorAction SilentlyContinue).MachineGuid;"
            "if($g){$a+='win_guid:'+$g.Trim()};"
            "$b=Get-ItemProperty 'HKLM:\\HARDWARE\\DESCRIPTION\\System\\BIOS' -ErrorAction SilentlyContinue;"
            "foreach($f in @('SystemManufacturer','SystemProductName')){if($b.$f){$a+=$f+':'+$b.$f.Trim()}};"
            "$v=(Get-CimInstance Win32_LogicalDisk -Filter ('DeviceID=\"'+$env:SystemDrive+'\"') -ErrorAction SilentlyContinue).VolumeSerialNumber;"
            "if($v){$a+='vol:'+$v.Replace('-','').ToLower()};"
            "$a -join '|'"
        )
        try:
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    else:
        machine_id_file = Path("/etc/machine-id")
        if machine_id_file.exists():
            val = machine_id_file.read_text(encoding="utf-8").strip()
            if val:
                return f"linux_id:{val}"

    seed_file = data_dir / ".device_seed"
    if seed_file.exists():
        seed = seed_file.read_text(encoding="utf-8").strip()
    else:
        seed = uuid.uuid4().hex
        seed_file.parent.mkdir(parents=True, exist_ok=True)
        seed_file.write_text(seed, encoding="utf-8")
    return f"seed:{seed}"


@lru_cache(maxsize=8)
def get_device_hash(data_dir_str: str) -> str:
    """Compute stable 64-char SHA-256 hex digest matching Textile ERP / AL License Manager."""
    material = _read_machine_material(Path(data_dir_str))
    return hashlib.sha256(f"textile-erp-device-v1:{material}".encode("utf-8")).hexdigest()


def get_system_id(data_dir: Path) -> str:
    """Return 24-hex hyphenated Machine ID (e.g., 4B57-DBE9-D4B7-9D17-CF90-116F)."""
    digest = get_device_hash(str(Path(data_dir).resolve()))[:24].upper()
    return "-".join(digest[i : i + 4] for i in range(0, 24, 4))
