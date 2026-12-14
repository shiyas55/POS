"""Integration tests for served desktop HTML/CSS/JS UI and Waitress WSGI startup."""

from __future__ import annotations

import threading
import urllib.request

import pytest
from django.test import Client
from waitress import create_server

from desktop.launcher import _find_free_port


@pytest.mark.django_db
def test_pos_ui_root_and_static_assets_render(isolated_data_dir, settings):
    settings.DEBUG = False
    client = Client()
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "AL POS ERP" in html
    assert "app.js" in html
    assert "app.css" in html
    assert client.get("/static/pos_ui/app.js").status_code == 200
    assert client.get("/static/pos_ui/app.css").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_waitress_local_http_bootstrap_smoke(isolated_data_dir):
    from config.wsgi import application

    port = _find_free_port("127.0.0.1")
    server = create_server(application, host="127.0.0.1", port=port, threads=4)
    stopping = threading.Event()

    def _serve():
        try:
            server.run()
        except OSError:
            if not stopping.is_set():
                raise

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/core/bootstrap/", timeout=5) as resp:
            assert resp.status == 200
            body = resp.read().decode("utf-8")
            assert '"needs_setup":true' in body or '"needs_setup": true' in body
    finally:
        stopping.set()
        server.task_dispatcher.shutdown()
        server.close()
