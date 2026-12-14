"""Persistent issued license history registry for AL License Manager."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import List


def default_manager_dir() -> Path:
    return Path.home() / ".al_license_manager"


def default_vault_path() -> Path:
    return default_manager_dir() / "al_signing_vault.alvault"


def default_history_path() -> Path:
    return default_manager_dir() / "issued_licenses.json"


def load_history(history_path: Path) -> List[dict]:
    path = Path(history_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def record_issue(history_path: Path, issued: dict, *, action: str = "issue") -> List[dict]:
    path = Path(history_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    items = load_history(path)
    payload = issued["payload"]
    entry = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "license_id": payload["license_id"],
        "plan": payload["plan"],
        "customer": payload["customer"],
        "machine_id": payload["machine_id"],
        "activation_date": payload["activation_date"],
        "expiry_date": payload["expiry_date"],
        "terminal_limit": payload["terminal_limit"],
        "allowed_modes": payload["allowed_modes"],
        "enabled_modules": payload["enabled_modules"],
        "transfer_count": payload.get("transfer_count", 0),
        "replaces_license_id": payload.get("replaces_license_id"),
        "activation_key": issued["activation_key"],
        "payload": payload,
    }
    items.insert(0, entry)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return items
