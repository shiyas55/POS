"""Thread-safe broadcast helpers from Django ORM/REST handlers into Channels groups & HTTP fallback queue."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any

# Offline fallback ring buffers per group so polling/SSE/non-WS kiosks never lose updates cleanly
_BUFFER_LOCK = Lock()
_EVENT_BUFFERS: dict[str, deque] = {}


def broadcast_event(group_name: str, event_type: str, payload: dict[str, Any]) -> None:
    """Publish real-time updates to WebSocket clients (when ws_sync is active) and local state ring buffer."""
    envelope = {
        "group": group_name,
        "type": event_type,
        "payload": payload,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    with _BUFFER_LOCK:
        buf = _EVENT_BUFFERS.setdefault(group_name, deque(maxlen=50))
        buf.append(envelope)

    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer is not None:
            async_to_sync(layer.group_send)(
                f"al_{group_name}",
                {"type": "erp.message", "data": envelope},
            )
    except Exception:
        # Graceful degradation if channel layer unavailable during tests/CLI
        pass


def get_latest_events(group_name: str, limit: int = 20) -> list[dict]:
    with _BUFFER_LOCK:
        buf = list(_EVENT_BUFFERS.get(group_name, []))
    return buf[-limit:]
