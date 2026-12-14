"""Django settings for AL POS ERP (offline single-terminal SQLite & multi-terminal PostgreSQL LAN)."""

from __future__ import annotations

import json
import os
import secrets
import sys
from pathlib import Path

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS).resolve()
    REPO_ROOT = BASE_DIR
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    REPO_ROOT = BASE_DIR.parent
for _p in (str(BASE_DIR), str(REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def resolve_data_dir() -> Path:
    env_dir = os.environ.get("AL_POS_DATA_DIR", "").strip()
    if env_dir:
        path = Path(env_dir).expanduser().resolve()
    elif "pytest" in sys.modules:
        import tempfile
        path = Path(tempfile.gettempdir()) / "al_pos_erp_test_data"
    elif os.name == "nt":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        path = Path(appdata) / "ALPOSERP"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "ALPOSERP"
    else:
        path = Path.home() / ".local" / "share" / "ALPOSERP"
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = resolve_data_dir()
BACKUP_DIR = DATA_DIR / "backups"
LOG_DIR = DATA_DIR / "logs"
MEDIA_ROOT = DATA_DIR / "media"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("AL_POS_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_file = DATA_DIR / ".django_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if len(val) >= 32:
            return val
    val = secrets.token_urlsafe(64)
    secret_file.write_text(val, encoding="utf-8")
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return val


def load_database_config() -> dict:
    db_cfg_file = DATA_DIR / "database.json"
    if db_cfg_file.exists():
        try:
            cfg = json.loads(db_cfg_file.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                return cfg
        except Exception:
            pass
    return {"provider": os.environ.get("AL_POS_DB_PROVIDER", "sqlite")}


SECRET_KEY = _load_or_create_secret_key()
DEBUG = os.environ.get("AL_POS_DEBUG", "0") == "1"
LAN_MODE = os.environ.get("AL_POS_LAN_MODE", "0") == "1"

ALLOWED_HOSTS = ["*"] if LAN_MODE else ["127.0.0.1", "localhost", "testserver"]

INSTALLED_APPS = [
    "daphne",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "channels",
    "apps.core.apps.CoreConfig",
    "apps.licensing.apps.LicensingConfig",
    "apps.catalog.apps.CatalogConfig",
    "apps.grocery.apps.GroceryConfig",
    "apps.sales.apps.SalesConfig",
    "apps.hardware.apps.HardwareConfig",
    "apps.realtime.apps.RealtimeConfig",
    "apps.restaurant.apps.RestaurantConfig",
    "apps.inventory_intel.apps.InventoryIntelConfig",
    "apps.pos_ui.apps.PosUiConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.licensing.middleware.LicenseEnforcementMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [str(BASE_DIR / "apps" / "pos_ui" / "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer",
    }
}

from apps.core.db_engines import build_django_db_dict

_db_cfg = load_database_config()
DATABASES = {
    "default": build_django_db_dict(_db_cfg, DATA_DIR),
}

AUTH_USER_MODEL = "core.ErpUser"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = str(DATA_DIR / "staticfiles")
MEDIA_URL = "/media/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "al_pos_erp.log"),
            "maxBytes": 2 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "standard",
        },
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {"handlers": ["file", "console"], "level": "INFO"},
}
