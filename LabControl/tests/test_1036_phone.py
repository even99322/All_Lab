"""1.0.36：📱 手機控制（網頁面板 + 隨機碼 + 內網 QR code）、網頁上的「關閉時記住、開啟時升回去」。"""
import json
import os
import time
import urllib.error
import urllib.request

import pytest

from labcontrol.core import qr
from labcontrol.core import source_resume as sr
from labcontrol.core.grouping import GroupRamp
from labcontrol.testing.fake_scpi import fake_station

needs_qt = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")


@pytest.fixture
def st(monkeypatch):
    monkeypatch.setattr(sr, "default_rate", lambda: 2.0)               # 測試：2 A/s（實際預設 10 mA/s）
    s = fake_station()
    s.connect(["DC1", "DC2"])
    for n in ("DC1", "DC2"):
        rp = s.instruments[n].channels["ch1"].ramp_policy
        rp.max_jump, rp.rate = 0.01, 10.0
    sr.forget(s, ["DC1.ch1.level", "DC2.ch1.level"])
    yield s
    s.close()


def _req(url, body=None, cookie=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(
        {"Cookie": cookie} if cookie else {})})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read().decode(), resp.headers.get("Set-Cookie")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), None


def test_qr_shapes_and_limits():
    assert len(qr.encode("A")) == 21                                     # 版本 1
    assert len(qr.encode("http://192.168.50.12:5000/?k=Ab3_xY9z")) == 29  # 版本 3
    m = qr.encode("x" * 200)
    assert len(m) == 57 and all(len(r) == 57 for r in m)                 # 版本 10
    for (x, y) in ((0, 0), (56, 0), (0, 56)):                            # 三個角的定位圖案
        assert m[y][x]
    with pytest.raises(ValueError):
        qr.encode("x" * 400)


def test_token_and_phone_sees_desktop_power_off(st):
    from labcontrol.apps.web.server import PanelServer

    srv = PanelServer(st, host="127.0.0.1", port=0, token="tok123").start()
    try:
        base = f"http://127.0.0.1:{srv.port}"
        assert srv.panel.active == ["DC1", "DC2"]                         # 一開就列已連線的電源
        assert _req(base + "/")[0] == 403 and _req(base + "/api/get_currents")[0] == 403
        code, html, cookie = _req(base + "/?k=tok123")
        assert code == 200 and "pwr_DC1" in html and cookie and "lc_k=tok123" in cookie
        ck = "lc_k=tok123"
        # 1.0.41（使用者 2026-12-13）：手機上可以 ON / OFF，但要先確認——見 tests/test_1041_features.py
        assert "powerModal" in html and "pwroff_DC1" in html
        assert _req(base + "/api/power", {"dc_id": "DC1", "action": "off"})[0] == 403    # 沒有隨機碼
        assert st.instruments["DC1"].transport.s["out"]
        j = GroupRamp.jobs[sr.power_off(st, ["DC1.ch1.level"])]              # 電腦上關閉 → 手機看得到
        for _ in range(300):
            if j.done:
                break
            time.sleep(0.01)
        for _ in range(50):
            state = json.loads(_req(base + "/api/power_state", cookie=ck)[1])
            if state["outputs"].get("DC1") is False and state["outputs"].get("DC2") is not None:
                break
            time.sleep(0.1)
        assert state["outputs"]["DC1"] is False and state["outputs"]["DC2"] is True
        assert abs(state["remembered"]["DC1"]["level"] - 0.1586) < 1e-9
    finally:
        srv.stop()
    assert not srv.running


def test_lan_ips_are_private_only(monkeypatch):
    import socket

    from labcontrol.apps.web import server

    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (0, 0, 0, "", ("192.168.50.12", 0)), (0, 0, 0, "", ("100.114.33.20", 0)),
        (0, 0, 0, "", ("140.123.1.2", 0)), (0, 0, 0, "", ("127.0.0.1", 0)), (0, 0, 0, "", ("10.1.2.3", 0))])

    class S:
        def __init__(self, *a):
            pass

        def connect(self, *a):
            raise OSError

        def close(self):
            pass
    monkeypatch.setattr(socket, "socket", S)
    assert server.lan_ips() == ["192.168.50.12", "10.1.2.3"]             # VPN、外網、本機都不列


@needs_qt
def test_card_power_buttons_and_phone_toggle(st, monkeypatch):
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from labcontrol.apps.qt.live import phone_dialog
    from labcontrol.apps.qt.live.dc_panel import DCGroupsPanel
    from labcontrol.remote.backend import LocalBackend

    app = QtWidgets.QApplication.instance()

    def pump(sec):
        t = time.time()
        while time.time() - t < sec:
            app.processEvents()
            time.sleep(0.01)
    p = DCGroupsPanel()
    p.max_rate_mA_s = lambda: 100.0                                     # 100 mA/s：約 1.6 秒
    p.show()
    p.set_backend(LocalBackend(st), "t")
    pump(1.5)
    card = p.cards[0]
    assert card.b_out.text() == "⏻ 輸出 ON" and card.mode is not None and not card.mode.isEnabled()
    card.toggle_output()
    pump(0.4)
    assert card.state.text().startswith("降到 0 後關閉輸出")
    for _ in range(60):
        pump(0.2)
        if not any(st.instruments[n].transport.s["out"] for n in ("DC1", "DC2")) and not p.jobs:
            break
    p.poll()
    pump(0.8)
    assert card.b_out.text() == "⏻ 輸出 OFF" and card.mode.isEnabled()
    assert card.resume_note.isVisible() and "上次關閉" in card.resume_note.text()
    monkeypatch.setattr(p, "ask_resume", lambda c, mem: float(mem["level"]))
    card.toggle_output()
    for _ in range(60):
        pump(0.2)
        if all(st.instruments[n].transport.s["out"] for n in ("DC1", "DC2")) and not p.jobs:
            break
    assert abs(st.instruments["DC1"].transport.s["level"] - 0.1586) < 1e-9
    monkeypatch.setattr(phone_dialog, "setting", lambda k, d=None: 0 if k == "web.port" else
                        ("127.0.0.1" if k == "web.host" else d))
    p.b_phone.click()
    pump(0.5)
    srv = phone_dialog.server()
    assert srv is not None and srv.running and p.b_qr.isVisible() and p.b_phone.text() == "📱 手機控制：開"
    d = p._phone_dialog
    assert d is not None and all(f"?k={srv.token}" in u for u in d.urls)
    d.close()
    p.b_phone.click()
    pump(0.2)
    assert phone_dialog.server() is None and not p.b_qr.isVisible()
    p.close()
