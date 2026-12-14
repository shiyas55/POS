"""Role and granular permission enforcement for DRF views."""

from __future__ import annotations

from rest_framework.permissions import BasePermission


class HasErpPermission(BasePermission):
    """Require an authenticated user whose role or custom permissions include `perm`."""

    def __init__(self, perm: str):
        self.perm = perm

    def __call__(self):
        # Support DRF instantiating permission classes cleanly via class factories or instances
        return self

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return hasattr(user, "has_erp_perm") and user.has_erp_perm(self.perm)


def require_perm(perm: str):
    """Return a DRF permission subclass bound to `perm` so DRF's `[cls()]` works natively."""
    return type(
        f"Perm_{perm}",
        (HasErpPermission,),
        {"__init__": lambda self: HasErpPermission.__init__(self, perm)},
    )


class HasFeatureEnabled(BasePermission):
    """Enforce Business Settings toggle AND offline License module entitlement."""

    message = "This integration module is disabled in Business Settings or not permitted by the license."

    def __init__(self, feature_key: str):
        self.feature_key = feature_key

    def __call__(self):
        return self

    def has_permission(self, request, view) -> bool:
        from .features import is_feature_active

        ok, reason = is_feature_active(self.feature_key)
        if not ok:
            self.message = reason
        return ok


def require_feature(feature_key: str):
    return type(
        f"Feat_{feature_key}",
        (HasFeatureEnabled,),
        {"__init__": lambda self: HasFeatureEnabled.__init__(self, feature_key)},
    )
