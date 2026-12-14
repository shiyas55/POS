# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH).parent
ERP_DIR = ROOT / "al_pos_erp"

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

hiddenimports = [
    "config.settings",
    "config.urls",
    "config.asgi",
    "config.wsgi",
    "channels",
    "daphne",
    "waitress",
    "serial.tools.list_ports",
    "barcode.ean",
    "barcode.codex",
    "al_license_manager.signer",
    "al_license_manager.keystore",
    "psycopg",
    "psycopg_binary",
    "pymysql",
    "MySQLdb",
    "mssql",
    "mssql.base",
    "pyodbc",
]

a = Analysis(
    [str(ERP_DIR / "desktop" / "launcher.py")],
    pathex=[str(ROOT), str(ERP_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["al_license_manager.gui", "al_license_manager.cli"],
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
