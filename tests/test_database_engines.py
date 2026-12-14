"""Tests for multi-database engine selection (PostgreSQL, SQL Server, MySQL, SQLite), security, and portable backups."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.core.db_engines import (
    DatabaseConfigError,
    SUPPORTED_DB_PROVIDERS,
    build_django_db_dict,
    normalize_db_config,
    redact_db_config,
)


def test_supported_database_providers_and_config_builders(tmp_path: Path):
    ids = [p["id"] for p in SUPPORTED_DB_PROVIDERS]
    assert ids == ["postgresql", "sqlserver", "mysql", "sqlite"]
    assert SUPPORTED_DB_PROVIDERS[0]["recommended"] is True

    pg = normalize_db_config({"provider": "postgresql", "host": "192.168.1.5", "port": "5432", "name": "shop_db", "user": "postgres", "password": "secret"})
    pg_dict = build_django_db_dict(pg, tmp_path)
    assert pg_dict["ENGINE"] == "django.db.backends.postgresql"
    assert pg_dict["NAME"] == "shop_db"
    assert redact_db_config(pg)["password_set"] is True
    assert "password" not in redact_db_config(pg)

    my = normalize_db_config({"provider": "mysql", "host": "127.0.0.1", "name": "shop_mysql", "user": "root", "password": "pw"})
    my_dict = build_django_db_dict(my, tmp_path)
    assert my_dict["ENGINE"] == "django.db.backends.mysql"
    assert my_dict["OPTIONS"]["charset"] == "utf8mb4"

    ms = normalize_db_config({"provider": "sqlserver", "host": "localhost\\SQLEXPRESS", "name": "shop_mssql", "trusted_connection": True})
    ms_dict = build_django_db_dict(ms, tmp_path)
    assert ms_dict["ENGINE"] == "mssql"
    assert "Trusted_Connection=yes" in ms_dict["OPTIONS"]["extra_params"]
    assert "USER" not in ms_dict

    with pytest.raises(DatabaseConfigError):
        normalize_db_config({"provider": "postgresql", "name": "bad; DROP DATABASE x;"})


@pytest.mark.django_db(transaction=True)
def test_database_endpoints_bootstrap_auth_and_portable_backup(isolated_data_dir: Path):
    client = APIClient()

    boot = client.get("/api/core/bootstrap/").json()
    assert boot["database"]["provider"] == "sqlite"
    assert len(boot["database_providers"]) == 4
    assert "postgresql_running" in boot["local_db_services"]

    # During first-run setup, testing SQLite config succeeds cleanly
    test_sqlite = client.post("/api/core/database/test/", {"provider": "sqlite"}, format="json")
    assert test_sqlite.status_code == 200
    assert test_sqlite.json()["ok"] is True

    # Invalid server connection returns clean 400 error (not 500)
    bad_conn = client.post("/api/core/database/test/", {
        "provider": "postgresql",
        "host": "127.0.0.1",
        "port": "59999",
        "name": "al_pos_erp",
        "user": "postgres",
        "password": "x",
    }, format="json")
    assert bad_conn.status_code == 400

    # Complete setup with SQLite
    setup_res = client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "DB Test Mart",
        "business_mode": "grocery",
        "database_config": {"provider": "sqlite"},
    }, format="json")
    assert setup_res.status_code == 201

    # Unauthenticated access to database settings is blocked once setup completes
    anon = APIClient()
    assert anon.get("/api/core/database/").status_code == 401
    assert anon.post("/api/core/database/configure/", {"provider": "sqlite"}, format="json").status_code == 401

    # Portable backup includes db_dump.json alongside al_pos_erp.db
    bk = client.post("/api/core/backup/", {}, format="json")
    assert bk.status_code == 201
    archive = Path(bk.json()["path"])
    with zipfile.ZipFile(archive, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "db_dump.json" in names
        assert "al_pos_erp.db" in names
