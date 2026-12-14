"""REST fallback polling & display state endpoints alongside WebSockets."""

from __future__ import annotations

from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import require_feature
from .broadcaster import broadcast_event, get_latest_events


class RealtimeEventsView(APIView):
    """Fetch buffered real-time events or publish cart/display snapshot."""

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated(), require_feature("ws_sync")()]

    def get(self, request, group: str):
        return Response({"group": group, "events": get_latest_events(group)})

    def post(self, request, group: str):
        event_type = request.data.get("type") or "state_update"
        payload = request.data.get("payload") or {}
        broadcast_event(group, event_type, payload)
        return Response({"ok": True, "group": group, "type": event_type})
