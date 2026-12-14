# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
ERP_DIR = ROOT / "al_pos_erp"
for _p in (str(ERP_DIR), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

datas = [
    (str(ERP_DIR / "apps" / "pos_ui" / "templates"), "apps/pos_ui/templates"),
    (str(ERP_DIR / "apps" / "pos_ui" / "static"), "apps/pos_ui/static"),
    (str(ERP_DIR / "apps" / "licensing" / "keys"), "apps/licensing/keys"),
    (str(ERP_DIR / "apps" / "core" / "migrations"), "apps/core/migrations"),
    (str(ERP_DIR / "apps" / "catalog" / "migrations"), "apps/catalog/migrations"),
    (str(ERP_DIR / "apps" / "grocery" / "migrations"), "apps/grocery/migrations"),
    (str(ERP_DIR / "apps" / "sales" / "migrations"), "apps/sales/migrations"),
    (str(ERP_DIR / "apps" / "hardware" / "migrations"), "apps/hardware/migrations"),
    (str(ERP_DIR / "apps" / "restaurant" / "migrations"), "apps/restaurant/migrations"),
    (str(ERP_DIR / "apps" / "inventory_intel" / "migrations"), "apps/inventory_intel/migrations"),
]
for pkg in (
    "django",
    "rest_framework",
    "autobahn",
    "daphne",
    "channels",
    "twisted",
    "barcode",
    "reportlab",
    "qrcode",
    "psycopg_binary",
    "tzdata",
):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

hiddenimports = (
    [
        "config.settings",
        "config.urls",
        "config.asgi",
        "config.wsgi",
        "al_license_manager.signer",
        "al_license_manager.keystore",
        "serial.tools.list_ports",
        "MySQLdb",
        "pyodbc",
        "PIL.Image",
    ]
    + collect_submodules("apps")
    + collect_submodules("config")
    + collect_submodules("desktop")
    + collect_submodules("apps.core")
    + collect_submodules("apps.licensing")
    + collect_submodules("apps.catalog")
    + collect_submodules("apps.grocery")
    + collect_submodules("apps.sales")
    + collect_submodules("apps.hardware")
    + collect_submodules("apps.realtime")
    + collect_submodules("apps.restaurant")
    + collect_submodules("apps.inventory_intel")
    + collect_submodules("apps.pos_ui")
    + collect_submodules("django")
    + collect_submodules("asgiref")
    + collect_submodules("sqlparse")
    + collect_submodules("rest_framework")
    + collect_submodules("channels")
    + collect_submodules("daphne")
    + collect_submodules("autobahn")
    + collect_submodules("twisted")
    + collect_submodules("waitress")
    + collect_submodules("django.contrib.auth")
    + collect_submodules("django.contrib.contenttypes")
    + collect_submodules("django.contrib.sessions")
    + collect_submodules("django.contrib.staticfiles")
    + collect_submodules("barcode")
    + collect_submodules("qrcode")
    + collect_submodules("reportlab")
    + collect_submodules("psycopg")
    + collect_submodules("pymysql")
    + collect_submodules("mssql")
    + collect_submodules("cryptography")
    + collect_submodules("cffi")
    + collect_submodules("pycparser")
    + collect_submodules("ujson")
    + collect_submodules("zope")
)

a = Analysis(
    [str(ERP_DIR / "desktop" / "launcher.py")],
    pathex=[str(ROOT), str(ERP_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["al_license_manager.gui", "al_license_manager.cli", "al_license_manager.launcher"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AL_POS_ERP",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AL_POS_ERP",
)
