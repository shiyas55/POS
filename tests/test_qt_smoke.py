"""Offscreen Qt smoke tests for AL License Manager GUI and desktop launcher imports."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


def test_al_license_manager_gui_and_launcher_imports(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qtwidgets = pytest.importorskip("PySide6.QtWidgets")
    from al_license_manager.gui import LicenseManagerWindow
    from desktop.launcher import _find_free_port

    app = qtwidgets.QApplication.instance() or qtwidgets.QApplication([])
    win = LicenseManagerWindow(
        vault_path=tmp_path / "vault.alvault",
        history_path=tmp_path / "history.json",
    )
    assert "AL License Manager" in win.windowTitle()
    assert win.tabs.count() == 3
    win.close()
    app.quit()

    port = _find_free_port("127.0.0.1")
    assert isinstance(port, int) and port > 0
