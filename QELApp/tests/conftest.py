"""測試：真的 Hub（LabControl/labhub，同一個 repo）＋測試用論文庫（LabControl/tests/fake_paperlib.py）。"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LABCONTROL = ROOT.parent / "LabControl"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if hasattr(os, "geteuid") and os.geteuid() == 0:
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QELAPP_NO_MONITOR", "1")          # 0.3.0：主視窗不要開背景監控（test_monitor 另外測）

TOKEN = "device-test-token"


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("QELAPP_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("QELAPP_HUBS", raising=False)


@pytest.fixture(scope="session")
def hub(tmp_path_factory):
    """{base, base2（同一個 Hub、另一個主機名：模擬第二條通道）, paperlib, paperlib2, token}"""
    if not (LABCONTROL / "labhub").is_dir():
        pytest.skip("沒有 LabControl/labhub（Hub 的原始碼）")
    sys.path.insert(0, str(LABCONTROL))
    from labhub.server import Config, make_server
    from tests import fake_paperlib

    psrv, _, purl = fake_paperlib.start()
    port_pl = psrv.server_address[1]
    publics = f"http://127.0.0.1:{port_pl},http://localhost:{port_pl}"
    srv, _state = make_server(Config(tmp_path_factory.mktemp("hub"), token=TOKEN, paperlib_url=purl,
                                     paperlib_public=publics), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    yield {"base": f"http://127.0.0.1:{port}", "base2": f"http://localhost:{port}",
           "paperlib": f"http://127.0.0.1:{port_pl}", "paperlib2": f"http://localhost:{port_pl}", "token": TOKEN}
    srv.shutdown()
    psrv.shutdown()
