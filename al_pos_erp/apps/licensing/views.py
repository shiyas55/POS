"""REST API views for offline license status and activation."""

from __future__ import annotations

from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasErpPermission
from .verifier import LicenseError, LicenseManagerService


class LicenseStatusView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(LicenseManagerService().status())


class LicenseActivateView(APIView):
    """Allow activation during initial setup OR by authenticated admin/manager with manage_settings."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from apps.core.models import ErpUser

        has_users = ErpUser.objects.exists()
        if has_users:
            if not request.user or not request.user.is_authenticated:
                return Response({"detail": "Authentication required to update license."}, status=status.HTTP_401_UNAUTHORIZED)
            if not HasErpPermission("manage_settings").has_permission(request, self):
                return Response({"detail": "Insufficient permission to activate license."}, status=status.HTTP_403_FORBIDDEN)

        raw_key = request.data.get("activation_key") or request.data.get("key") or ""
        customer = request.data.get("customer", "")
        if "file" in request.FILES:
            raw_key = request.FILES["file"].read().decode("utf-8", errors="replace")

        try:
            res = LicenseManagerService().activate(raw_key, customer)
            return Response(res)
        except LicenseError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
