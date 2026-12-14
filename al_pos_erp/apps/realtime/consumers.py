"""Django Channels WebSocket consumer for terminals, customer displays, KDS, tokens, TV & mobile pairing."""

from __future__ import annotations

import json
from channels.generic.websocket import AsyncWebsocketConsumer


ALLOWED_GROUPS = {"terminals", "customer_display", "kds", "token_display", "tv_display", "mobile_scans"}


class ErpSyncConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        group = self.scope["url_route"]["kwargs"].get("group", "terminals")
        if group not in ALLOWED_GROUPS and not group.startswith("pair_"):
            await self.close(code=4004)
            return

        # Require authenticated ERP session OR valid paired device token when running over LAN
        user = self.scope.get("user")
        query = self.scope.get("query_string", b"").decode("utf-8", errors="ignore")
        token = ""
        for part in query.split("&"):
            if part.startswith("token="):
                token = part.split("=", 1)[1]

        is_authed = bool(user and getattr(user, "is_authenticated", False))
        if not is_authed and token:
            from asgiref.sync import sync_to_async
            from apps.hardware.models import PairedDevice

            is_authed = await sync_to_async(
                PairedDevice.objects.filter(pair_token=token, active=True).exists
            )()

        if not is_authed and group not in ("customer_display", "tv_display", "token_display"):
            await self.close(code=4003)
            return

        self.group_name = f"al_{group}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            msg = json.loads(text_data)
        except Exception:
            return
        await self.channel_layer.group_send(
            self.group_name,
            {"type": "erp.message", "data": msg},
        )

    async def erp_message(self, event):
        await self.send(text_data=json.dumps(event["data"]))
