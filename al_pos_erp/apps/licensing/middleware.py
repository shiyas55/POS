"""Enforce read-only mode when license is expired or clock-tampered without blocking backups/exports."""

from __future__ import annotations

from django.http import JsonResponse

from .verifier import LicenseManagerService

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
ALWAYS_ALLOWED_PREFIXES = (
    "/api/core/auth/",
    "/api/core/bootstrap/",
    "/api/core/backup/",
    "/api/licensing/",
)


class LicenseEnforcementMiddleware:
    """Block mutating business writes in read-only expired mode while keeping data, exports & backups accessible."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method not in SAFE_METHODS and request.path.startswith("/api/"):
            if not any(request.path.startswith(p) for p in ALWAYS_ALLOWED_PREFIXES):
                status = LicenseManagerService().status()
                if status.get("read_only"):
                    return JsonResponse(
                        {
                            "detail": status.get("error")
                            or "License expired or inactive. Read-only mode allows viewing records, exporting reports, and backups; activate a valid license to record new transactions.",
                            "code": "license_read_only",
                            "license_mode": status.get("mode"),
                        },
                        status=403,
                    )
        return self.get_response(request)
