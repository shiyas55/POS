"""Core REST API views: bootstrap/setup, session auth, business modes, users, i18n, backup."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import connection, transaction
from django.middleware.csrf import get_token
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.services import ensure_default_units
from apps.licensing.verifier import LicenseError, LicenseManagerService
from .db_engines import (
    SUPPORTED_DB_PROVIDERS,
    DatabaseConfigError,
    configure_and_migrate_database,
    detect_local_db_services,
    load_saved_db_config,
    redact_db_config,
    test_database_connection,
)
from .features import FEATURE_KEYS, get_feature_matrix
from .i18n import get_translations
from .models import AuditLog, ErpUser
from .permissions import require_feature, require_perm
from .presets import BUSINESS_MODES
from .serializers import AuditLogSerializer, BusinessProfileSerializer, ErpUserSerializer
from .services import (
    apply_business_mode,
    create_verified_backup,
    detect_legacy_pos_db,
    get_or_create_profile,
    import_legacy_pos_db,
    list_backups,
    log_audit,
    verify_and_restore_backup,
)


class BootstrapStatusView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        get_token(request)
        profile = get_or_create_profile()
        has_admin = ErpUser.objects.exists()
        lic = LicenseManagerService().status()
        legacy_path = detect_legacy_pos_db()
        lang = request.query_params.get("lang") or profile.language or "en"
        return Response(
            {
                "needs_setup": not (has_admin and profile.setup_completed),
                "authenticated": bool(request.user and request.user.is_authenticated),
                "user": ErpUserSerializer(request.user).data if request.user.is_authenticated else None,
                "profile": BusinessProfileSerializer(profile).data,
                "license": lic,
                "business_modes": list(BUSINESS_MODES.values()),
                "feature_matrix": get_feature_matrix(profile, lic),
                "translations": get_translations(lang),
                "legacy_db_detected": str(legacy_path) if legacy_path else None,
                "db_vendor": connection.vendor,
                "database": redact_db_config(load_saved_db_config(settings.DATA_DIR)),
                "database_providers": SUPPORTED_DB_PROVIDERS,
                "local_db_services": detect_local_db_services(),
            }
        )


class InitialSetupView(APIView):
    """First-run wizard completion: creates admin account, shop profile, industry preset & optional license."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        if ErpUser.objects.exists() and get_or_create_profile().setup_completed:
            return Response({"detail": "Initial setup has already been completed."}, status=status.HTTP_400_BAD_REQUEST)

        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        full_name = (request.data.get("full_name") or username or "Administrator").strip()
        business_name = (request.data.get("business_name") or "").strip()
        business_mode = (request.data.get("business_mode") or "general_retail").strip()
        shop_id = (request.data.get("shop_id") or "AL-SHOP-001").strip()
        phone = (request.data.get("phone") or "").strip()
        gst_number = (request.data.get("gst_number") or "").strip()
        language = (request.data.get("language") or "en").strip()
        activation_key = (request.data.get("activation_key") or "").strip()
        import_legacy = bool(request.data.get("import_legacy", False))

        if not username or len(password) < 6:
            return Response(
                {"detail": "Admin username and password (minimum 6 characters) are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not business_name:
            return Response({"detail": "Business / Shop name is required."}, status=status.HTTP_400_BAD_REQUEST)
        if business_mode not in BUSINESS_MODES:
            return Response({"detail": f"Invalid business mode '{business_mode}'."}, status=status.HTTP_400_BAD_REQUEST)

        if activation_key:
            try:
                LicenseManagerService().activate(activation_key, business_name)
            except LicenseError as exc:
                return Response({"detail": f"License activation failed: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

        db_cfg = request.data.get("database_config")
        if isinstance(db_cfg, dict) and db_cfg.get("provider"):
            try:
                configure_and_migrate_database(db_cfg, data_dir=settings.DATA_DIR, migrate_existing_data=False)
            except DatabaseConfigError as exc:
                return Response({"detail": f"Database setup failed: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            ensure_default_units()
            user = ErpUser.objects.create_user(
                username=username,
                password=password,
                full_name=full_name,
                role="administrator",
                is_staff=True,
                is_superuser=True,
            )
            profile = get_or_create_profile()
            profile.shop_id = shop_id
            profile.business_name = business_name
            profile.phone = phone
            profile.gst_number = gst_number
            profile.language = language if language in ("en", "ml") else "en"
            profile.setup_completed = True
            profile.save()
            apply_business_mode(business_mode, user=user)

        if import_legacy:
            legacy_path = detect_legacy_pos_db()
            if legacy_path:
                import_legacy_pos_db(legacy_path, user=user)

        login(request, user)
        log_audit("initial_setup_completed", user=user, detail={"mode": business_mode})
        return Response(
            {
                "user": ErpUserSerializer(user).data,
                "profile": BusinessProfileSerializer(get_or_create_profile()).data,
                "license": LicenseManagerService().status(),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if not user or not user.is_active:
            log_audit("login_failed", detail={"username": username})
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)
        login(request, user)
        log_audit("login_success", user=user)
        return Response({"user": ErpUserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            log_audit("logout", user=request.user)
        logout(request)
        return Response({"ok": True})


class BusinessProfileView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.IsAuthenticated()]
        return [require_perm("manage_settings")()]

    def get(self, request):
        return Response(BusinessProfileSerializer(get_or_create_profile()).data)

    def patch(self, request):
        profile = get_or_create_profile()
        requested_mode = request.data.get("business_mode")
        if requested_mode and requested_mode != profile.business_mode:
            try:
                profile = apply_business_mode(requested_mode, user=request.user)
            except (ValueError, PermissionError) as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        serializer = BusinessProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit("profile_updated", user=request.user, entity_type="BusinessProfile", entity_id="1")
        return Response(serializer.data)


class BusinessModesView(APIView):
    def get(self, request):
        return Response({"modes": list(BUSINESS_MODES.values())})


class UserListCreateView(APIView):
    permission_classes = [require_perm("manage_users")]

    def get(self, request):
        users = ErpUser.objects.order_by("username")
        return Response(ErpUserSerializer(users, many=True).data)

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        role = request.data.get("role") or "cashier"
        if not username or len(password) < 6:
            return Response({"detail": "Username and password (min 6 chars) required."}, status=status.HTTP_400_BAD_REQUEST)
        if ErpUser.objects.filter(username=username).exists():
            return Response({"detail": "Username already exists."}, status=status.HTTP_400_BAD_REQUEST)
        badge = (request.data.get("rfid_badge_uid") or "").strip() or None
        user = ErpUser.objects.create_user(
            username=username,
            password=password,
            full_name=(request.data.get("full_name") or "").strip(),
            role=role,
            rfid_badge_uid=badge,
            custom_permissions=bool(request.data.get("custom_permissions", False)),
            permissions_list=request.data.get("permissions_list") or [],
            is_superuser=(role == "administrator"),
            is_staff=(role == "administrator"),
        )
        log_audit("user_created", user=request.user, entity_type="ErpUser", entity_id=str(user.id), detail={"username": username, "role": role})
        return Response(ErpUserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [require_perm("manage_users")]

    def patch(self, request, pk):
        user = ErpUser.objects.get(pk=pk)
        if "rfid_badge_uid" in request.data:
            user.rfid_badge_uid = (request.data.get("rfid_badge_uid") or "").strip() or None
        if "role" in request.data:
            user.role = request.data["role"]
            user.is_superuser = user.role == "administrator"
            user.is_staff = user.role == "administrator"
        if "is_active" in request.data:
            user.is_active = bool(request.data["is_active"])
        user.save()
        log_audit("user_updated", user=request.user, entity_type="ErpUser", entity_id=str(user.id))
        return Response(ErpUserSerializer(user).data)


class RfidNfcLoginView(APIView):
    """Employee badge tap login (RFID/NFC UID) gated by Business Settings & License."""

    permission_classes = [permissions.AllowAny, require_feature("rfid_nfc_auth")]

    def post(self, request):
        badge_uid = (request.data.get("badge_uid") or "").strip().upper()
        if not badge_uid:
            return Response({"detail": "RFID/NFC badge UID is required."}, status=status.HTTP_400_BAD_REQUEST)
        user = ErpUser.objects.filter(rfid_badge_uid__iexact=badge_uid, is_active=True).first()
        if not user:
            log_audit("rfid_login_failed", detail={"badge_uid": badge_uid})
            return Response({"detail": "Unrecognized or inactive RFID/NFC badge."}, status=status.HTTP_401_UNAUTHORIZED)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        log_audit("rfid_login_success", user=user, detail={"badge_uid": badge_uid})
        return Response({"user": ErpUserSerializer(user).data})


class FeatureMatrixView(APIView):
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.IsAuthenticated()]
        return [require_perm("manage_settings")()]

    def get(self, request):
        return Response({"features": get_feature_matrix()})

    def patch(self, request):
        profile = get_or_create_profile()
        updates = request.data.get("integrations")
        if not isinstance(updates, dict):
            return Response({"detail": "Provide 'integrations' toggle dictionary."}, status=status.HTTP_400_BAD_REQUEST)
        ef = dict(profile.enabled_features or {})
        integ = dict(ef.get("integrations") or {})
        for k, v in updates.items():
            if k in FEATURE_KEYS:
                integ[k] = bool(v)
        ef["integrations"] = integ
        profile.enabled_features = ef
        profile.save(update_fields=["enabled_features", "updated_at"])
        log_audit("features_toggled", user=request.user, detail={"updates": updates})
        return Response({"features": get_feature_matrix(profile)})


class BackupListCreateView(APIView):
    permission_classes = [require_perm("manage_backup")]

    def get(self, request):
        return Response({"backups": list_backups(), "backup_dir": str(settings.BACKUP_DIR)})

    def post(self, request):
        dest = (request.data.get("dest_dir") or "").strip()
        info = create_verified_backup(Path(dest) if dest else None, user=request.user)
        return Response(info, status=status.HTTP_201_CREATED)


class BackupRestoreView(APIView):
    permission_classes = [require_perm("manage_backup")]

    def post(self, request):
        filename = (request.data.get("filename") or "").strip()
        if not filename:
            return Response({"detail": "Backup filename is required."}, status=status.HTTP_400_BAD_REQUEST)
        path = (Path(settings.BACKUP_DIR) / Path(filename).name).resolve()
        try:
            res = verify_and_restore_backup(path, user=request.user)
            return Response(res)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class AuditLogView(APIView):
    permission_classes = [require_perm("view_reports")]

    def get(self, request):
        qs = AuditLog.objects.all()[:200]
        return Response(AuditLogSerializer(qs, many=True).data)


def _check_db_admin_access(request, view) -> Response | None:
    if ErpUser.objects.exists() and get_or_create_profile().setup_completed:
        if not request.user or not request.user.is_authenticated:
            return Response({"detail": "Authentication required to manage database settings."}, status=status.HTTP_401_UNAUTHORIZED)
        if not require_perm("manage_settings")().has_permission(request, view):
            return Response({"detail": "Insufficient permission to manage database settings."}, status=status.HTTP_403_FORBIDDEN)
    return None


class DatabaseStatusView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        denied = _check_db_admin_access(request, self)
        if denied:
            return denied
        return Response({
            "active_vendor": connection.vendor,
            "config": redact_db_config(load_saved_db_config(settings.DATA_DIR)),
            "providers": SUPPORTED_DB_PROVIDERS,
            "local_services": detect_local_db_services(),
        })


class DatabaseTestView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        denied = _check_db_admin_access(request, self)
        if denied:
            return denied
        try:
            res = test_database_connection(request.data, existing_cfg=load_saved_db_config(settings.DATA_DIR))
            return Response(res)
        except DatabaseConfigError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class DatabaseConfigureView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        denied = _check_db_admin_access(request, self)
        if denied:
            return denied
        migrate_data = bool(request.data.get("migrate_existing_data", False))
        try:
            res = configure_and_migrate_database(
                request.data,
                data_dir=settings.DATA_DIR,
                migrate_existing_data=migrate_data,
            )
            if request.user and request.user.is_authenticated:
                log_audit("database_configured", user=request.user, detail={"provider": res["provider"], "created": res["database_created"]})
            return Response(res)
        except DatabaseConfigError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
