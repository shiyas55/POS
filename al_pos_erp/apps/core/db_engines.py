"""Unified multi-database engine setup, auto-creation, migration & driver support (PostgreSQL, SQL Server, MySQL, SQLite)."""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")

SUPPORTED_DB_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "postgresql",
        "label": "PostgreSQL Server",
        "badge": "Recommended",
        "recommended": True,
        "default_port": "5432",
        "default_user": "postgres",
        "default_name": "al_pos_erp",
        "description": "Best performance, strict ACID row locking, multi-terminal LAN support, automatic DB creation.",
    },
    {
        "id": "sqlserver",
        "label": "Microsoft SQL Server (MSSQL)",
        "badge": "SQL Server",
        "recommended": False,
        "default_port": "1433",
        "default_user": "sa",
        "default_name": "al_pos_erp",
        "description": "Connects via ODBC (SQL Authentication or Windows Trusted Connection) and auto-creates DB.",
    },
    {
        "id": "mysql",
        "label": "MySQL / MariaDB Server",
        "badge": "MySQL",
        "recommended": False,
        "default_port": "3306",
        "default_user": "root",
        "default_name": "al_pos_erp",
        "description": "Uses pure-Python PyMySQL driver in utf8mb4 strict transactional mode with automatic DB creation.",
    },
    {
        "id": "sqlite",
        "label": "SQLite (Built-in Offline)",
        "badge": "Zero-Config",
        "recommended": False,
        "default_port": "",
        "default_user": "",
        "default_name": "al_pos_erp.db",
        "description": "Embedded single-PC file database requiring no separate database installation.",
    },
]

_PROVIDER_DEFAULTS = {p["id"]: p for p in SUPPORTED_DB_PROVIDERS}


class DatabaseConfigError(ValueError):
    """Raised when database configuration, connection, or migration fails."""


def install_mysql_driver_shim() -> None:
    """Register PyMySQL as MySQLdb so Django 6's MySQL backend works cross-platform without C compilation."""
    try:
        import pymysql  # type: ignore

        pymysql.install_as_MySQLdb()
        if getattr(pymysql, "version_info", (0,)) < (2, 2, 7):
            pymysql.version_info = (2, 2, 7, "final", 0)
            pymysql.__version__ = "2.2.7"
    except ImportError:
        pass


def normalize_db_config(raw: dict | None, existing: dict | None = None) -> dict:
    """Validate and normalize a database engine configuration dictionary."""
    raw = dict(raw or {})
    prev = dict(existing or {})
    provider = str(raw.get("provider") or prev.get("provider") or "sqlite").strip().lower()
    if provider not in _PROVIDER_DEFAULTS:
        raise DatabaseConfigError(f"Unsupported database provider '{provider}'.")

    if provider == "sqlite":
        return {"provider": "sqlite", "name": "al_pos_erp.db"}

    meta = _PROVIDER_DEFAULTS[provider]
    name = str(raw.get("name") or prev.get("name") or meta["default_name"]).strip()
    if not DB_NAME_RE.match(name):
        raise DatabaseConfigError("Database name must contain only letters, numbers, and underscores (max 64 chars).")

    host = str(raw.get("host") or prev.get("host") or "127.0.0.1").strip()
    port = str(raw.get("port") or prev.get("port") or meta["default_port"]).strip()
    if port and not port.isdigit():
        raise DatabaseConfigError("Database port must be a valid TCP port number.")

    trusted = bool(raw.get("trusted_connection", prev.get("trusted_connection", False)))
    user = str(raw.get("user") if "user" in raw else prev.get("user", meta["default_user"])).strip()
    # Keep existing password if blank/omitted during settings update unless explicitly cleared
    password = str(raw.get("password") if raw.get("password") not in (None, "") else prev.get("password", ""))

    cfg = {
        "provider": provider,
        "host": host or "127.0.0.1",
        "port": port or meta["default_port"],
        "name": name,
        "user": "" if (provider == "sqlserver" and trusted) else (user or meta["default_user"]),
        "password": "" if (provider == "sqlserver" and trusted) else password,
    }
    if provider == "sqlserver":
        cfg["trusted_connection"] = trusted
        cfg["odbc_driver"] = str(
            raw.get("odbc_driver") or prev.get("odbc_driver") or "ODBC Driver 18 for SQL Server"
        ).strip()
    return cfg


def redact_db_config(cfg: dict) -> dict:
    """Return a frontend-safe summary without exposing plaintext passwords."""
    provider = cfg.get("provider", "sqlite")
    out = {
        "provider": provider,
        "host": cfg.get("host", "127.0.0.1"),
        "port": cfg.get("port", ""),
        "name": cfg.get("name", "al_pos_erp.db"),
        "user": cfg.get("user", ""),
        "password_set": bool(cfg.get("password")),
        "trusted_connection": bool(cfg.get("trusted_connection", False)),
        "odbc_driver": cfg.get("odbc_driver", "ODBC Driver 18 for SQL Server"),
    }
    return out


def load_saved_db_config(data_dir: Path) -> dict:
    """Load persisted database.json from DATA_DIR (or fallback to env/sqlite)."""
    cfg_path = Path(data_dir) / "database.json"
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                return cfg
        except Exception:
            pass
    return {"provider": os.environ.get("AL_POS_DB_PROVIDER", "sqlite")}


def build_django_db_dict(cfg: dict, data_dir: Path) -> dict:
    """Convert normalized database.json config into Django DATABASES['default'] settings."""
    provider = (cfg.get("provider") or "sqlite").lower()

    if provider == "postgresql":
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": cfg.get("name") or os.environ.get("AL_POS_PG_NAME", "al_pos_erp"),
            "USER": cfg.get("user") or os.environ.get("AL_POS_PG_USER", "postgres"),
            "PASSWORD": cfg.get("password") or os.environ.get("AL_POS_PG_PASSWORD", ""),
            "HOST": cfg.get("host") or os.environ.get("AL_POS_PG_HOST", "127.0.0.1"),
            "PORT": str(cfg.get("port") or os.environ.get("AL_POS_PG_PORT", "5432")),
            "CONN_MAX_AGE": 60,
        }

    if provider == "mysql":
        install_mysql_driver_shim()
        return {
            "ENGINE": "django.db.backends.mysql",
            "NAME": cfg.get("name") or "al_pos_erp",
            "USER": cfg.get("user") or "root",
            "PASSWORD": cfg.get("password") or "",
            "HOST": cfg.get("host") or "127.0.0.1",
            "PORT": str(cfg.get("port") or "3306"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }

    if provider == "sqlserver":
        driver = cfg.get("odbc_driver") or "ODBC Driver 18 for SQL Server"
        extra = "TrustServerCertificate=yes;Encrypt=optional"
        if cfg.get("trusted_connection"):
            extra += ";Trusted_Connection=yes"
        db_dict: dict[str, Any] = {
            "ENGINE": "mssql",
            "NAME": cfg.get("name") or "al_pos_erp",
            "HOST": cfg.get("host") or "127.0.0.1",
            "PORT": str(cfg.get("port") or "1433"),
            "OPTIONS": {
                "driver": driver,
                "extra_params": extra,
            },
        }
        if not cfg.get("trusted_connection"):
            db_dict["USER"] = cfg.get("user") or "sa"
            db_dict["PASSWORD"] = cfg.get("password") or ""
        return db_dict

    return {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(Path(data_dir) / "al_pos_erp.db"),
        "OPTIONS": {"timeout": 20},
    }


def _probe_port(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def detect_local_db_services() -> dict[str, Any]:
    """Quick non-blocking local port scan so first-run setup detects running DB servers on this machine."""
    return {
        "postgresql_running": _probe_port("127.0.0.1", 5432),
        "sqlserver_running": _probe_port("127.0.0.1", 1433),
        "mysql_running": _probe_port("127.0.0.1", 3306),
        "sqlite_available": True,
    }


def _sqlserver_conn_str(cfg: dict, database: str = "master") -> str:
    driver = cfg.get("odbc_driver") or "ODBC Driver 18 for SQL Server"
    server = cfg["host"]
    if cfg.get("port") and "\\" not in server and "," not in server:
        server = f"{server},{cfg['port']}"
    parts = [f"DRIVER={{{driver}}}", f"SERVER={server}", f"DATABASE={database}", "TrustServerCertificate=yes", "Encrypt=optional"]
    if cfg.get("trusted_connection"):
        parts.append("Trusted_Connection=yes")
    else:
        parts.append(f"UID={cfg.get('user', 'sa')}")
        parts.append(f"PWD={cfg.get('password', '')}")
    return ";".join(parts)


def test_database_connection(raw_cfg: dict, existing_cfg: dict | None = None) -> dict:
    """Verify server credentials and check whether the target database already exists."""
    cfg = normalize_db_config(raw_cfg, existing=existing_cfg)
    provider = cfg["provider"]

    if provider == "sqlite":
        return {"ok": True, "provider": "sqlite", "server_version": sqlite3.sqlite_version, "database_exists": True}

    if provider == "postgresql":
        try:
            import psycopg
        except ImportError as exc:
            raise DatabaseConfigError("psycopg driver is not installed.") from exc
        try:
            with psycopg.connect(
                host=cfg["host"],
                port=int(cfg["port"]),
                user=cfg["user"],
                password=cfg["password"],
                dbname="postgres",
                connect_timeout=4,
            ) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT version()")
                    ver = str(cur.fetchone()[0]).split(",")[0]
                    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (cfg["name"],))
                    exists = cur.fetchone() is not None
            return {"ok": True, "provider": "postgresql", "server_version": ver, "database_exists": exists}
        except Exception as exc:
            raise DatabaseConfigError(f"PostgreSQL connection failed: {exc}") from exc

    if provider == "mysql":
        try:
            import pymysql  # type: ignore
        except ImportError as exc:
            raise DatabaseConfigError("PyMySQL driver is not installed.") from exc
        try:
            conn = pymysql.connect(
                host=cfg["host"],
                port=int(cfg["port"]),
                user=cfg["user"],
                password=cfg["password"],
                charset="utf8mb4",
                connect_timeout=4,
            )
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT VERSION()")
                    ver = str(cur.fetchone()[0])
                    cur.execute("SHOW DATABASES LIKE %s", (cfg["name"],))
                    exists = cur.fetchone() is not None
            finally:
                conn.close()
            return {"ok": True, "provider": "mysql", "server_version": f"MySQL/MariaDB {ver}", "database_exists": exists}
        except Exception as exc:
            raise DatabaseConfigError(f"MySQL connection failed: {exc}") from exc

    if provider == "sqlserver":
        try:
            import pyodbc  # type: ignore
        except ImportError as exc:
            raise DatabaseConfigError("pyodbc driver is not installed.") from exc
        try:
            with pyodbc.connect(_sqlserver_conn_str(cfg, "master"), timeout=4) as conn:
                cur = conn.cursor()
                cur.execute("SELECT @@VERSION")
                ver = str(cur.fetchone()[0]).splitlines()[0][:80]
                cur.execute("SELECT DB_ID(?)", (cfg["name"],))
                exists = cur.fetchone()[0] is not None
            return {"ok": True, "provider": "sqlserver", "server_version": ver, "database_exists": exists}
        except Exception as exc:
            raise DatabaseConfigError(f"SQL Server connection failed: {exc}") from exc

    raise DatabaseConfigError(f"Unsupported provider '{provider}'.")


def ensure_database_exists(cfg: dict) -> bool:
    """Create target database automatically if it does not yet exist; returns True if newly created."""
    provider = cfg["provider"]
    db_name = cfg["name"]
    if provider == "sqlite":
        return False
    if not DB_NAME_RE.match(db_name):
        raise DatabaseConfigError("Unsafe database name.")

    if provider == "postgresql":
        import psycopg

        with psycopg.connect(
            host=cfg["host"],
            port=int(cfg["port"]),
            user=cfg["user"],
            password=cfg["password"],
            dbname="postgres",
            connect_timeout=5,
            autocommit=True,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                if cur.fetchone():
                    return False
                cur.execute(f'CREATE DATABASE "{db_name}"')
                return True

    if provider == "mysql":
        import pymysql  # type: ignore

        conn = pymysql.connect(
            host=cfg["host"],
            port=int(cfg["port"]),
            user=cfg["user"],
            password=cfg["password"],
            charset="utf8mb4",
            connect_timeout=5,
            autocommit=True,
        )
        try:
            with conn.cursor() as cur:
                cur.execute("SHOW DATABASES LIKE %s", (db_name,))
                if cur.fetchone():
                    return False
                cur.execute(f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
                return True
        finally:
            conn.close()

    if provider == "sqlserver":
        import pyodbc  # type: ignore

        with pyodbc.connect(_sqlserver_conn_str(cfg, "master"), timeout=5, autocommit=True) as conn:
            cur = conn.cursor()
            cur.execute("SELECT DB_ID(?)", (db_name,))
            if cur.fetchone()[0] is not None:
                return False
            cur.execute(f"CREATE DATABASE [{db_name}]")
            return True

    return False


def configure_and_migrate_database(
    raw_cfg: dict,
    *,
    data_dir: Path,
    migrate_existing_data: bool = False,
) -> dict:
    """Auto-create target SQL database, persist DATA_DIR/database.json, apply Django migrations & optionally copy existing data."""
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connections

    cfg_path = Path(data_dir) / "database.json"
    existing_cfg = {}
    if cfg_path.exists():
        try:
            existing_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            existing_cfg = {}

    cfg = normalize_db_config(raw_cfg, existing=existing_cfg)
    test_info = test_database_connection(cfg, existing_cfg=existing_cfg)

    if cfg["provider"] == "sqlite" and connections["default"].vendor == "sqlite" and not migrate_existing_data:
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "provider": "sqlite",
            "database_created": False,
            "server_version": test_info.get("server_version", ""),
            "migrated_existing_data": False,
            "config": redact_db_config(cfg),
        }

    created_db = ensure_database_exists(cfg)

    snapshot_path: Path | None = None
    tmp_dir_obj = None
    if migrate_existing_data:
        import io

        tmp_dir_obj = tempfile.TemporaryDirectory(prefix="al_pos_db_mig_")
        snapshot_path = Path(tmp_dir_obj.name) / "migration_dump.json"
        dump_buf = io.StringIO()
        call_command(
            "dumpdata",
            exclude=["contenttypes", "sessions", "admin.logentry"],
            natural_foreign=True,
            natural_primary=True,
            stdout=dump_buf,
            verbosity=0,
        )
        snapshot_path.write_text(dump_buf.getvalue(), encoding="utf-8")

    prev_db_dict = dict(settings.DATABASES["default"])
    prev_cfg_bytes = cfg_path.read_bytes() if cfg_path.exists() else None
    new_db_dict = build_django_db_dict(cfg, data_dir)

    try:
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        try:
            os.chmod(cfg_path, 0o600)
        except OSError:
            pass

        connections.close_all()
        settings.DATABASES["default"] = new_db_dict
        connections.databases["default"] = new_db_dict
        if "default" in connections:
            del connections["default"]

        # Trigger clean Django migration on the newly selected backend
        call_command("migrate", interactive=False, verbosity=0)

        if snapshot_path and snapshot_path.exists():
            call_command("loaddata", str(snapshot_path), verbosity=0)
    except Exception as exc:
        connections.close_all()
        settings.DATABASES["default"] = prev_db_dict
        connections.databases["default"] = prev_db_dict
        if "default" in connections:
            del connections["default"]
        if prev_cfg_bytes is not None:
            cfg_path.write_bytes(prev_cfg_bytes)
        elif cfg_path.exists():
            cfg_path.unlink()
        raise DatabaseConfigError(f"Failed to configure database '{cfg['name']}': {exc}") from exc
    finally:
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()

    return {
        "ok": True,
        "provider": cfg["provider"],
        "database_created": created_db,
        "server_version": test_info.get("server_version", ""),
        "migrated_existing_data": bool(snapshot_path),
        "config": redact_db_config(cfg),
    }
