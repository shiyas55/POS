"""Tests for role permissions, password security, audit logging, and SHA-256 verified backups."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Category
from apps.core.models import AuditLog, ErpUser
from apps.core.services import verify_and_restore_backup


@pytest.mark.django_db(transaction=True)
def test_auth_roles_permissions_and_backup_restore(isolated_data_dir: Path):
    client = APIClient()
    r = client.post("/api/core/setup/", {
        "username": "owner",
        "password": "StrongPassword1!",
        "business_name": "Kochi Bakery",
        "business_mode": "bakery",
    }, format="json")
    assert r.status_code == 201

    owner = ErpUser.objects.get(username="owner")
    # Passwords must be securely hashed, never stored in plaintext
    assert owner.password != "StrongPassword1!"
    assert "$" in owner.password

    # Create cashier user and verify RBAC blocks settings/backup edits
    u_resp = client.post("/api/core/users/", {
        "username": "cashier1",
        "password": "CashierPass1!",
        "role": "cashier",
    }, format="json")
    assert u_resp.status_code == 201

    client.post("/api/core/auth/logout/")
    assert client.post("/api/core/auth/login/", {"username": "cashier1", "password": "CashierPass1!"}, format="json").status_code == 200
    assert client.post("/api/core/backup/", {}, format="json").status_code == 403
    assert client.patch("/api/core/profile/", {"business_name": "Hacked"}, format="json").status_code == 403

    # Log back in as owner, add data, create backup, mutate data, restore backup cleanly
    client.post("/api/core/auth/login/", {"username": "owner", "password": "StrongPassword1!"}, format="json")
    client.post("/api/catalog/categories/", {"name": "Cakes"}, format="json")
    assert Category.objects.filter(name="Cakes").exists()

    bk = client.post("/api/core/backup/", {}, format="json")
    assert bk.status_code == 201
    archive_path = Path(bk.json()["path"])
    assert archive_path.exists()

    # Create another category AFTER backup, then restore backup and confirm pre-backup state is restored
    client.post("/api/catalog/categories/", {"name": "AfterBackupOnly"}, format="json")
    assert Category.objects.filter(name="AfterBackupOnly").exists()

    rst = client.post("/api/core/backup/restore/", {"filename": bk.json()["filename"]}, format="json")
    assert rst.status_code == 200
    assert Category.objects.filter(name="Cakes").exists()
    assert not Category.objects.filter(name="AfterBackupOnly").exists()
    assert AuditLog.objects.filter(action="initial_setup_completed").exists()
    assert AuditLog.objects.filter(action="backup_restored").exists()

    # Tampered zip archive fails SHA-256 verification cleanly
    bad_zip = isolated_data_dir / "backups" / "corrupt.zip"
    with zipfile.ZipFile(archive_path, "r") as zin, zipfile.ZipFile(bad_zip, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "al_pos_erp.db":
                data = b"corrupted" + data[9:]
            zout.writestr(item, data)
    with pytest.raises(ValueError, match="Checksum mismatch"):
        verify_and_restore_backup(bad_zip)
