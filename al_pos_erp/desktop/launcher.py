"""PySide6 + Qt WebEngine desktop launcher for AL POS ERP (zero manual terminal needed)."""

from __future__ import annotations

import os
import socket
import sys
import threading
from pathlib import Path

from django.core.management import call_command
from waitress import create_server


def _ensure_paths() -> None:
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


def main() -> int:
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

    _ensure_paths()
    import django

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
            server = asgi_srv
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
