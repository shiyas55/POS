"""PySide6 + Qt WebEngine desktop launcher for AL POS ERP (zero manual terminal needed)."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path


def _ensure_paths() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = str(Path(sys._MEIPASS))
        if meipass not in sys.path:
            sys.path.insert(0, meipass)
    else:
        erp_root = Path(__file__).resolve().parent.parent
        repo_root = erp_root.parent
        for p in (str(erp_root), str(repo_root)):
            if p not in sys.path:
                sys.path.insert(0, p)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def _find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 6.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def _run_smoke_test() -> int:
    trace_dir = Path(os.environ.get("AL_POS_DATA_DIR") or ".")
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _ensure_paths()
        import django
        from django.core.management import call_command

        django.setup()
        call_command("migrate", interactive=False, verbosity=0)

        from django.test import Client
        from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
        from PySide6.QtWidgets import QApplication
        import rest_framework  # noqa: F401
        import config.asgi  # noqa: F401
        import config.wsgi  # noqa: F401

        client = Client()
        r_root = client.get("/")
        assert r_root.status_code == 200, f"GET / returned {r_root.status_code}"
        r_js = client.get("/static/pos_ui/app.js")
        assert r_js.status_code == 200, f"GET /static/pos_ui/app.js returned {r_js.status_code}"
        r_boot = client.get("/api/core/bootstrap/")
        assert r_boot.status_code == 200, f"GET /api/core/bootstrap/ returned {r_boot.status_code}"

        app = QApplication.instance() or QApplication([])
        app.quit()
        trace_dir.mkdir(parents=True, exist_ok=True)
        (trace_dir / "smoke_status.txt").write_text("AL_POS_ERP_SMOKE_OK\n", encoding="utf-8")
        return 0
    except BaseException:
        trace_dir.mkdir(parents=True, exist_ok=True)
        err = traceback.format_exc()
        (trace_dir / "smoke_traceback.txt").write_text(err, encoding="utf-8")
        return 1


def main() -> int:
    if "--smoke-test" in sys.argv or os.environ.get("AL_POS_SMOKE_TEST") == "1":
        return _run_smoke_test()

    _ensure_paths()
    import django
    from django.core.management import call_command
    from waitress import create_server
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QKeySequence, QShortcut
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QMainWindow

    class AlPosWindow(QMainWindow):
        def __init__(self, url: str):
            super().__init__()
            self.setWindowTitle("AL POS ERP")
            self.view = QWebEngineView(self)
            self.view.setUrl(QUrl(url))
            self.setCentralWidget(self.view)

            fs_shortcut = QShortcut(QKeySequence("F11"), self)
            fs_shortcut.activated.connect(self._toggle_fullscreen)

        def _toggle_fullscreen(self) -> None:
            if self.isFullScreen():
                self.showMaximized()
            else:
                self.showFullScreen()

    django.setup()
    call_command("migrate", interactive=False, verbosity=0)

    from config.asgi import application as asgi_app
    from config.wsgi import application as wsgi_app

    host = "0.0.0.0" if os.environ.get("AL_POS_LAN_MODE") == "1" else "127.0.0.1"
    port = int(os.environ.get("AL_POS_PORT", "0")) or _find_free_port("127.0.0.1")

    use_asgi = os.environ.get("AL_POS_USE_ASGI", "1") == "1"
    server = None
    if use_asgi:
        try:
            from daphne.server import Server as DaphneServer  # type: ignore

            asgi_srv = DaphneServer(
                application=asgi_app,
                endpoints=[f"tcp:port={port}:interface={host}"],
                signal_handlers=False,
            )
            thread = threading.Thread(target=asgi_srv.run, daemon=True)
            thread.start()
            if _wait_for_port(port, timeout=6.0):
                server = asgi_srv
            else:
                try:
                    asgi_srv.stop()
                except Exception:
                    pass
                server = None
        except Exception:
            server = None

    if server is None:
        w_server = create_server(wsgi_app, host=host, port=port, threads=8)
        stopping = threading.Event()

        def _serve() -> None:
            try:
                w_server.run()
            except OSError:
                if not stopping.is_set():
                    raise

        thread = threading.Thread(target=_serve, daemon=True)
        thread.start()
        _wait_for_port(port, timeout=6.0)

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("AL POS ERP")
    win = AlPosWindow(f"http://127.0.0.1:{port}/")
    win.showMaximized()

    exit_code = qt_app.exec()
    if server is None:
        stopping.set()
        w_server.task_dispatcher.shutdown()
        w_server.close()
    else:
        try:
            server.stop()
        except Exception:
            pass
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
