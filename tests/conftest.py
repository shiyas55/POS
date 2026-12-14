"""Pytest configuration isolating every test run into its own temporary AL_POS_DATA_DIR."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest


# Ensure Django test startup writes into an isolated temporary folder rather than the host user data dir.
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="al_pos_pytest_"))
os.environ["AL_POS_DATA_DIR"] = str(_TEST_ROOT)
os.environ["AL_POS_ALLOW_TEST_KEY_OVERRIDE"] = "1"


@pytest.fixture
def isolated_data_dir(tmp_path: Path, settings, monkeypatch) -> Path:
    data_dir = tmp_path / "app_data"
    backup_dir = data_dir / "backups"
    data_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    settings.DATA_DIR = data_dir
    settings.BACKUP_DIR = backup_dir
    monkeypatch.setenv("AL_POS_DATA_DIR", str(data_dir))
    return data_dir
