from __future__ import annotations

from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import require_feature, require_perm
from apps.hardware.models import PairedDevice
from .models import DiningTable, KitchenOrder
from .serializers import DiningTableSerializer, KitchenOrderSerializer
from .services import KitchenOrderError, create_kitchen_order, update_kot_status


class DiningTableListCreateView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [require_perm("manage_settings")(), require_feature("restaurant_kds")()]

    def get(self, request):
        return Response(DiningTableSerializer(DiningTable.objects.all(), many=True).data)

    def post(self, request):
        ser = DiningTableSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(DiningTableSerializer(ser.save()).data, status=status.HTTP_201_CREATED)


class KitchenOrderListCreateView(APIView):
    """KDS + Waiter Mobile Order endpoint (supports ERP user OR QR-paired waiter_tab token)."""

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [require_feature("restaurant_kds")()]

    def get(self, request):
        qs = KitchenOrder.objects.select_related("table").prefetch_related("items").all()[:100]
        return Response(KitchenOrderSerializer(qs, many=True).data)

    def post(self, request):
        pair_token = (request.data.get("pair_token") or request.headers.get("X-Pair-Token") or "").strip()
        is_authed = bool(request.user and request.user.is_authenticated)
        if not is_authed and pair_token:
            is_authed = PairedDevice.objects.filter(pair_token=pair_token, active=True).exists()
        if not is_authed:
            return Response({"detail": "Authentication or valid paired waiter device token required."}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            order = create_kitchen_order(
                items=request.data.get("items") or [],
                order_type=request.data.get("order_type", "dine_in"),
                table_id=request.data.get("table_id") or None,
                customer_name=request.data.get("customer_name", ""),
                notes=request.data.get("notes", ""),
                request_id=request.data.get("request_id"),
                waiter=request.user if request.user.is_authenticated else None,
            )
            return Response(KitchenOrderSerializer(order).data, status=status.HTTP_201_CREATED)
        except KitchenOrderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class KitchenOrderStatusView(APIView):
    permission_classes = [permissions.AllowAny, require_feature("restaurant_kds")]

    def patch(self, request, pk):
        try:
            order = update_kot_status(
                order_id=pk,
                status_value=request.data.get("status", ""),
                user=request.user if request.user.is_authenticated else None,
            )
            return Response(KitchenOrderSerializer(order).data)
        except KitchenOrderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
