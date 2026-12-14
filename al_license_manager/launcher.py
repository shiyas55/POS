"""Top-level entry point for PyInstaller-frozen AL_License_Manager.exe."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _bootstrap_paths() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = str(Path(sys._MEIPASS))
        if meipass not in sys.path:
            sys.path.insert(0, meipass)
    else:
        root = str(Path(__file__).resolve().parent.parent)
        if root not in sys.path:
            sys.path.insert(0, root)


def run() -> int:
    _bootstrap_paths()
    if "--smoke-test" in sys.argv:
        trace_dir = Path(os.environ.get("AL_POS_DATA_DIR") or ".")
        try:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            import tempfile
            from PySide6.QtWidgets import QApplication
            from al_license_manager.gui import LicenseManagerWindow

            app = QApplication.instance() or QApplication([])
            with tempfile.TemporaryDirectory() as tmp:
                win = LicenseManagerWindow(
                    vault_path=Path(tmp) / "vault.alvault",
                    history_path=Path(tmp) / "history.json",
                )
                assert win.tabs.count() == 3
                win.close()
            app.quit()
            trace_dir.mkdir(parents=True, exist_ok=True)
            (trace_dir / "lm_smoke_status.txt").write_text("LM_SMOKE_OK\n", encoding="utf-8")
            return 0
        except BaseException:
            trace_dir.mkdir(parents=True, exist_ok=True)
            (trace_dir / "lm_smoke_traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
            return 1

    from al_license_manager.gui import main

    return main()


if __name__ == "__main__":
    raise SystemExit(run())
