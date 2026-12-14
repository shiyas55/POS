"""Core ERP business services: preset switching, audit logging, legacy migration, and verified backups."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.db import connection, transaction

from apps.licensing.verifier import LicenseManagerService
from .decimal_math import quantize_money, quantize_qty
from .models import AuditLog, BusinessProfile, ErpUser
from .presets import BUSINESS_MODES, get_preset


def log_audit(
    action: str,
    *,
    user: Optional[ErpUser] = None,
    entity_type: str = "",
    entity_id: str = "",
    detail: Optional[dict] = None,
) -> AuditLog:
    return AuditLog.objects.create(
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        username=getattr(user, "username", "") if (user and getattr(user, "is_authenticated", False)) else "",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id or ""),
        detail=detail or {},
    )


def get_or_create_profile() -> BusinessProfile:
    profile, _ = BusinessProfile.objects.get_or_create(id=1)
    if not profile.enabled_features:
        preset = get_preset(profile.business_mode)
        profile.enabled_features = {
            "menus": preset["menus"],
            "dashboard_widgets": preset["dashboard_widgets"],
            "product_fields": preset["product_fields"],
            "billing": preset["billing"],
            "reports": preset["reports"],
            "default_units": preset["default_units"],
        }
        profile.hardware_config = dict(preset["hardware"])
        profile.save()
    return profile


@transaction.atomic
def apply_business_mode(mode_id: str, *, user: Optional[ErpUser] = None, feature_overrides: Optional[dict] = None) -> BusinessProfile:
    """Switch business mode preset dynamically without deleting any existing ERP records."""
    if mode_id not in BUSINESS_MODES:
        raise ValueError(f"Unsupported business mode '{mode_id}'.")

    lic = LicenseManagerService().status()
    allowed = lic.get("allowed_modes") or []
    if allowed and "all" not in allowed and mode_id not in allowed:
        raise PermissionError(f"Current license does not allow business mode '{mode_id}'.")

    profile = get_or_create_profile()
    preset = get_preset(mode_id)
    prev_mode = profile.business_mode

    features = {
        "menus": list(preset["menus"]),
        "dashboard_widgets": list(preset["dashboard_widgets"]),
        "product_fields": list(preset["product_fields"]),
        "billing": dict(preset["billing"]),
        "reports": list(preset["reports"]),
        "default_units": list(preset["default_units"]),
    }
    if feature_overrides:
        for k, v in feature_overrides.items():
            features[k] = v

    profile.business_mode = mode_id
    profile.enabled_features = features
    profile.hardware_config = {**preset["hardware"], **(profile.hardware_config or {})}
    profile.save()

    log_audit(
        "business_mode_changed",
        user=user,
        entity_type="BusinessProfile",
        entity_id="1",
        detail={"from": prev_mode, "to": mode_id},
    )
    return profile


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_verified_backup(dest_dir: Optional[Path] = None, *, user: Optional[ErpUser] = None) -> dict:
    """Create a zip backup containing portable DB dump + SQLite snapshot (if SQLite) + config + SHA-256 manifest."""
    import io
    from django.core.management import call_command

    target_dir = Path(dest_dir or settings.BACKUP_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archive_path = target_dir / f"al_pos_backup_{ts}.zip"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        manifest_files: dict[str, str] = {}

        dump_path = tmp_dir / "db_dump.json"
        dump_buf = io.StringIO()
        call_command(
            "dumpdata",
            exclude=["contenttypes", "sessions"],
            natural_foreign=True,
            natural_primary=True,
            stdout=dump_buf,
            verbosity=0,
        )
        dump_path.write_text(dump_buf.getvalue(), encoding="utf-8")
        manifest_files["db_dump.json"] = _sha256_file(dump_path)

        if connection.vendor == "sqlite":
            snap_db = tmp_dir / "al_pos_erp.db"
            connection.ensure_connection()
            dst_conn = sqlite3.connect(str(snap_db))
            try:
                connection.connection.backup(dst_conn)
            finally:
                dst_conn.close()
            check_conn = sqlite3.connect(str(snap_db))
            try:
                res = check_conn.execute("PRAGMA integrity_check;").fetchone()
                if not res or res[0] != "ok":
                    raise RuntimeError("Backup SQLite integrity check failed.")
            finally:
                check_conn.close()
            manifest_files["al_pos_erp.db"] = _sha256_file(snap_db)

        for fname in ("license_state.json", "database.json"):
            src = Path(settings.DATA_DIR) / fname
            if src.exists():
                copied = tmp_dir / fname
                shutil.copy2(src, copied)
                manifest_files[fname] = _sha256_file(copied)

        manifest = {
            "version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "db_vendor": connection.vendor,
            "files": manifest_files,
        }
        (tmp_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_dir / "manifest.json", arcname="manifest.json")
            for rel in manifest_files:
                zf.write(tmp_dir / rel, arcname=rel)

    log_audit("backup_created", user=user, entity_type="Backup", entity_id=archive_path.name)
    return {
        "filename": archive_path.name,
        "path": str(archive_path),
        "size": archive_path.stat().st_size,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def list_backups() -> list[dict]:
    bdir = Path(settings.BACKUP_DIR)
    if not bdir.exists():
        return []
    items = []
    for p in sorted(bdir.glob("al_pos_backup_*.zip"), reverse=True):
        stat = p.stat()
        items.append(
            {
                "filename": p.name,
                "path": str(p),
                "size": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            }
        )
    return items


def verify_and_restore_backup(archive_path: Path, *, user: Optional[ErpUser] = None) -> dict:
    """Verify SHA-256 checksums and SQLite integrity before restoring; saves a pre-restore safety backup."""
    archive_path = Path(archive_path)
    if not archive_path.exists():
        raise FileNotFoundError(f"Backup archive not found: {archive_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with zipfile.ZipFile(archive_path, "r") as zf:
            if "manifest.json" not in zf.namelist():
                raise ValueError("Invalid backup archive: missing manifest.json")
            for member in zf.namelist():
                if member.startswith("/") or ".." in Path(member).parts:
                    raise ValueError("Unsafe path inside backup archive.")
            zf.extractall(tmp_dir)

        manifest = json.loads((tmp_dir / "manifest.json").read_text(encoding="utf-8"))
        for rel, expected_hash in manifest.get("files", {}).items():
            target = tmp_dir / rel
            if not target.exists():
                raise ValueError(f"Missing file '{rel}' in backup archive.")
            if _sha256_file(target) != expected_hash:
                raise ValueError(f"Checksum mismatch for '{rel}' — backup may be corrupted.")

        if connection.vendor == "sqlite" and "al_pos_erp.db" in manifest.get("files", {}):
            restored_db = tmp_dir / "al_pos_erp.db"
            check_conn = sqlite3.connect(str(restored_db))
            try:
                res = check_conn.execute("PRAGMA integrity_check;").fetchone()
                if not res or res[0] != "ok":
                    raise ValueError("Restored SQLite database failed integrity_check.")
            finally:
                check_conn.close()

            safety = create_verified_backup(user=user)
            db_name = str(connection.settings_dict.get("NAME", ""))
            if db_name == ":memory:" or db_name.startswith("file:memorydb"):
                src_conn = sqlite3.connect(str(restored_db))
                try:
                    connection.ensure_connection()
                    src_conn.backup(connection.connection)
                finally:
                    src_conn.close()
            else:
                connection.close()
                live_db = Path(db_name)
                shutil.copy2(restored_db, live_db)
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(live_db) + suffix)
                    if sidecar.exists():
                        sidecar.unlink()
            log_audit(
                "backup_restored",
                user=user,
                entity_type="Backup",
                entity_id=archive_path.name,
                detail={"safety_backup": safety["filename"]},
            )
            return {"restored": archive_path.name, "safety_backup": safety["filename"]}

        if "db_dump.json" in manifest.get("files", {}):
            from django.core.management import call_command

            safety = create_verified_backup(user=user)
            call_command("flush", interactive=False, verbosity=0)
            call_command("loaddata", str(tmp_dir / "db_dump.json"), verbosity=0)
            log_audit(
                "backup_restored",
                user=user,
                entity_type="Backup",
                entity_id=archive_path.name,
                detail={"safety_backup": safety["filename"], "engine": connection.vendor},
            )
            return {"restored": archive_path.name, "safety_backup": safety["filename"]}

    raise ValueError("Backup contains no compatible database snapshot for restore.")


def detect_legacy_pos_db() -> Optional[Path]:
    """Locate an existing Offline POS Pro v1.0.0 SQLite database without modifying it."""
    candidates = []
    if os.name == "nt" and os.environ.get("APPDATA"):
        candidates.append(Path(os.environ["APPDATA"]) / "com.offlinepos.pro" / "pos.db")
    elif os.environ.get("AL_POS_LEGACY_DB"):
        candidates.append(Path(os.environ["AL_POS_LEGACY_DB"]))
    else:
        candidates.append(Path.home() / "Library" / "Application Support" / "com.offlinepos.pro" / "pos.db")
        candidates.append(Path.home() / ".local" / "share" / "com.offlinepos.pro" / "pos.db")
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    return None


@transaction.atomic
def import_legacy_pos_db(legacy_db_path: Path, *, user: Optional[ErpUser] = None) -> dict:
    """Safely migrate categories, products, customers, suppliers, and expenses from legacy Offline POS Pro pos.db."""
    from datetime import date as date_cls

    from apps.catalog.models import Category, Product, ProductBarcode, UnitOfMeasure
    from apps.catalog.services import ensure_default_units
    from apps.inventory_intel.models import Supplier
    from apps.sales.models import Customer, Expense

    legacy_db_path = Path(legacy_db_path)
    if not legacy_db_path.exists():
        raise FileNotFoundError(f"Legacy database not found: {legacy_db_path}")

    ensure_default_units()
    pcs_unit = UnitOfMeasure.objects.get(code="pcs")

    src = sqlite3.connect(f"{legacy_db_path.resolve().as_uri()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    imported_cats = 0
    imported_products = 0
    imported_customers = 0
    imported_suppliers = 0
    imported_expenses = 0
    try:
        tables = {
            r["name"]
            for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        cat_map: dict[str, Category] = {}
        if "categories" in tables:
            for row in src.execute("SELECT id, name, color FROM categories").fetchall():
                cat, created = Category.objects.get_or_create(
                    name=row["name"],
                    defaults={"color": row["color"] or "#219dd3"},
                )
                cat_map[str(row["id"])] = cat
                if created:
                    imported_cats += 1

        if "products" in tables:
            for row in src.execute(
                "SELECT name, sku, barcode, category_id, description, cost, price, tax_bp, stock, min_stock, unit, brand, color, active, service FROM products"
            ).fetchall():
                if Product.objects.filter(sku=row["sku"]).exists():
                    continue
                unit_code = (row["unit"] or "pcs").strip().lower()
                unit_obj = UnitOfMeasure.objects.filter(code__iexact=unit_code).first() or pcs_unit
                cost = quantize_money(Decimal(row["cost"] or 0) / Decimal("100"))
                price = quantize_money(Decimal(row["price"] or 0) / Decimal("100"))
                gst = (Decimal(row["tax_bp"] or 0) / Decimal("100")).quantize(Decimal("0.01"))
                stock = quantize_qty(Decimal(row["stock"] or 0) / Decimal("1000"))
                min_stock = quantize_qty(Decimal(row["min_stock"] or 0) / Decimal("1000"))

                prod = Product.objects.create(
                    name=row["name"],
                    sku=row["sku"],
                    primary_barcode=(row["barcode"] or "").strip() or None,
                    category=cat_map.get(str(row["category_id"])) if row["category_id"] else None,
                    description=row["description"] or "",
                    brand=row["brand"] or "",
                    product_type="service" if row["service"] else "standard",
                    base_unit=unit_obj,
                    purchase_price=cost,
                    retail_price=price,
                    wholesale_price=price,
                    mrp=price,
                    gst_rate=gst,
                    stock_qty=stock,
                    min_stock_qty=min_stock,
                    color=row["color"] or "#219dd3",
                    active=bool(row["active"]),
                )
                if prod.primary_barcode:
                    ProductBarcode.objects.get_or_create(
                        barcode=prod.primary_barcode,
                        defaults={"product": prod, "unit": unit_obj, "is_primary": True},
                    )
                imported_products += 1

        if "customers" in tables:
            for row in src.execute(
                "SELECT name, phone, email, address, tax_number, credit_limit, balance FROM customers"
            ).fetchall():
                cust_name = (row["name"] or "").strip()
                if not cust_name or Customer.objects.filter(name=cust_name, phone=row["phone"] or "").exists():
                    continue
                Customer.objects.create(
                    name=cust_name,
                    phone=row["phone"] or "",
                    email=row["email"] or "",
                    address=row["address"] or "",
                    gst_number=row["tax_number"] or "",
                    credit_limit=quantize_money(Decimal(row["credit_limit"] or 0) / Decimal("100")),
                    balance=quantize_money(Decimal(row["balance"] or 0) / Decimal("100")),
                )
                imported_customers += 1

        if "suppliers" in tables:
            for row in src.execute(
                "SELECT name, phone, address, tax_number, balance FROM suppliers"
            ).fetchall():
                sup_name = (row["name"] or "").strip()
                if not sup_name or Supplier.objects.filter(name=sup_name).exists():
                    continue
                Supplier.objects.create(
                    name=sup_name,
                    phone=row["phone"] or "",
                    address=row["address"] or "",
                    gst_number=row["tax_number"] or "",
                    balance=quantize_money(Decimal(row["balance"] or 0) / Decimal("100")),
                )
                imported_suppliers += 1

        if "expenses" in tables:
            for row in src.execute(
                "SELECT name, category, amount, date, description, method FROM expenses"
            ).fetchall():
                amt = quantize_money(Decimal(row["amount"] or 0) / Decimal("100"))
                if amt <= 0:
                    continue
                raw_date = str(row["date"] or "")[:10]
                try:
                    parsed_date = date_cls.fromisoformat(raw_date)
                except ValueError:
                    parsed_date = date_cls.today()
                Expense.objects.create(
                    name=row["name"] or "Imported Expense",
                    category=row["category"] or "General",
                    amount=amt,
                    date=parsed_date,
                    payment_method=row["method"] or "cash",
                    description=row["description"] or "",
                    created_by=user,
                )
                imported_expenses += 1
    finally:
        src.close()

    log_audit(
        "legacy_import",
        user=user,
        entity_type="Migration",
        detail={
            "source": str(legacy_db_path),
            "categories": imported_cats,
            "products": imported_products,
            "customers": imported_customers,
            "suppliers": imported_suppliers,
            "expenses": imported_expenses,
        },
    )
    return {
        "categories_imported": imported_cats,
        "products_imported": imported_products,
        "customers_imported": imported_customers,
        "suppliers_imported": imported_suppliers,
        "expenses_imported": imported_expenses,
    }
