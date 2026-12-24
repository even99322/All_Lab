"""0.3.0：背景監控——內嵌流量監看回報到真的 Hub、沿用舊流量監看的裝置代號、舊的還在就交給它；HFSS 回報。"""
from __future__ import annotations

import json
import socket
import socketserver
import threading
import time
import urllib.request

from qelapp import __version__
from qelapp.monitor import HfssMonitor, NetMonitor, adopt_old_state, version_tag


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(hub, path):
    req = urllib.request.Request(hub["base"] + path, headers={"Authorization": f"Bearer {hub['token']}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=5) as r:
        return json.loads(r.read())


class Sampler:
    def __init__(self):
        self.n = 0

    def __call__(self):
        self.n += 1
        return {"t": time.time(), "boot": "b1",
                "ifaces": {"eth0": {"rx": 1000 * self.n, "tx": 500 * self.n, "ips": ["192.168.50.77"]}}}


def _wait(cond, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def test_netmonitor_reports_to_hub_as_desktop_app(hub, tmp_path):
    mon = NetMonitor(lambda: ["http://127.0.0.1:1", hub["base"]], data=tmp_path / "nm", port=_free_port(), old_port=0,
                     sampler=Sampler())
    mon.start()
    try:
        assert _wait(lambda: (mon.status().get("last_report") or {}).get("ok")), mon.status()
        st = mon.status()
        assert st["state"] == "running" and st["on_net"] and st["id"].startswith("nm-")
        assert "監看中" in mon.describe()
        pcs = _get(hub, "/api/netusage")["pcs"]
        me = next(p for p in pcs if p["key"] == st["id"])
        assert me["version"] == version_tag() == f"QELApp {__version__}"
    finally:
        mon.stop()
    assert mon.status()["state"] == "stopped" and (tmp_path / "nm" / "state.json").exists()


def test_adopts_the_old_netmeter_device_id(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    (old / "state.json").write_text(json.dumps({"id": "nm-0123456789abcdef", "days": {}}), encoding="utf-8")
    dst = tmp_path / "new"
    assert adopt_old_state(dst, [tmp_path / "missing", old])
    assert json.loads((dst / "state.json").read_text(encoding="utf-8"))["id"] == "nm-0123456789abcdef"
    assert not adopt_old_state(dst, [old])                      # 已經有了：不覆蓋


def _old_server(reply):
    class H(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.readline()
            self.wfile.write((json.dumps(reply()) + "\n").encode())

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_old_reporting_needs_a_recent_good_report():
    from qelapp.monitor import old_reporting

    now = time.time()
    assert old_reporting({"last_report": {"time": now - 60, "ok": True}}, now)
    assert not old_reporting({"last_report": {"time": now - 3600, "ok": True}}, now)      # 很久沒回報
    assert not old_reporting({"last_report": {"time": now - 60, "ok": False}}, now)       # 回報失敗
    assert not old_reporting({"version": "1.0.5"}, now)                                   # 太舊、沒有這個欄位


def test_takes_over_from_an_old_netmeter_that_is_not_reporting(tmp_path, hub):
    srv = _old_server(lambda: {"version": "1.0.5", "last_report": {"time": time.time() - 7200, "ok": True}})
    mon = NetMonitor(lambda: [hub["base"]], data=tmp_path / "nm", port=_free_port(), old_port=srv.server_address[1],
                     sampler=Sampler())
    mon.start()
    try:
        assert _wait(lambda: mon.status()["state"] == "running")
        assert mon.old_silent
    finally:
        mon.stop()
        srv.shutdown()
        srv.server_close()


def test_leaves_reporting_to_a_running_old_netmeter(tmp_path):
    srv = _old_server(lambda: {"version": "1.0.12", "last_report": {"time": time.time() - 30, "ok": True}})
    mon = NetMonitor(lambda: [], data=tmp_path / "nm", port=_free_port(), old_port=srv.server_address[1],
                     sampler=Sampler())
    mon.start()
    try:
        assert _wait(lambda: mon.status()["state"] == "old")
        assert mon.agent is None and "1.0.12" in mon.describe()
    finally:
        mon.stop()
        srv.shutdown()
        srv.server_close()


def test_hfss_monitor_reports_aedt_and_skips_pcs_without_ansys(hub):
    m = HfssMonitor(lambda: [hub["base"]], present=lambda: True,
                    status_fn=lambda: {"running": True, "count": 1, "since": time.time() - 60})
    assert m.once() is not None and m.last["ok"] and "開著" in m.describe()
    items = _get(hub, "/api/hfss/usage")["items"]
    me = next(x for x in items if x["version"] == version_tag())
    assert me["using"] and me["source"] == "qelapp"
    m.stop()                                                     # 結束：馬上告訴 Hub 離線
    me = next(x for x in _get(hub, "/api/hfss/usage")["items"] if x["key"] == me["key"])
    assert not me["online"]

    none = HfssMonitor(lambda: [hub["base"]], present=lambda: False)
    assert none.once() is None and not none.active and "沒有 Ansys" in none.describe()


LMLOG = """ 0:00:25 (lmgrd) TIMESTAMP 12/16/2026
 9:14:52 (ansyslmd) OUT: "elec_solve_hfss" alice@LABPC1  
 9:14:52 (ansyslmd) OUT: "elec_solve_level1" alice@LABPC1  (4 licenses)
10:05:00 (ansyslmd) DENIED: "elec_solve_hfss" bob@LABPC2  (Licensed number of users already reached. (-4,342))
"""


def test_license_server_log_shows_who_borrows(hub, tmp_path):
    """0.3.5：授權伺服器那台的桌面版讀 FlexNet 紀錄檔：誰借出、還回、沒借到 → Hub 的授權頁。"""
    from qelapp.monitor import LmLogParser, LmLogWatcher

    log = tmp_path / "license.log"
    log.write_text(LMLOG, encoding="utf-8")
    w = LmLogWatcher(lambda: [hub["base"]], find=lambda: [str(log)], server=lambda: True)
    assert w.once() == 3
    d = _get(hub, "/api/hfss/lmlog")
    cur = {(c["user"], c["feature"]): c["count"] for c in d["current"]}
    assert cur == {("alice", "elec_solve_hfss"): 1, ("alice", "elec_solve_level1"): 4}
    assert d["events"][0]["kind"] == "DENIED" and "already reached" in d["events"][0]["msg"]
    with open(log, "a", encoding="utf-8") as f:                       # 還回
        f.write('10:30:00 (ansyslmd) IN: "elec_solve_hfss" alice@LABPC1  \n')
    assert w.once() == 1 and w.once() == 0                             # 只送新的行
    d = _get(hub, "/api/hfss/lmlog")
    assert [c["feature"] for c in d["current"]] == ["elec_solve_level1"] and d["server"]["online"]
    # 過午夜：時間往回跳 → 日期加一天
    p = LmLogParser()
    evs = p.feed('23:59:50 (ansyslmd) OUT: "a" u@h  \n 0:00:10 (ansyslmd) IN: "a" u@h  \n')
    assert 0 < evs[1]["t"] - evs[0]["t"] < 60
    # 不是授權伺服器：不做事
    assert LmLogWatcher(lambda: [hub["base"]], find=lambda: [str(log)], server=lambda: False).once() is None


def test_enroll_after_login_and_reports_carry_the_key(hub, tmp_path, monkeypatch):
    """0.3.12：登入後用帳號核准這台的回報憑證；流量與 HFSS 回報都帶同一組。"""
    from qelapp import monitor as m

    monkeypatch.setattr(m, "home", lambda: tmp_path)
    monkeypatch.setenv("QELNETMETER_HOME", str(tmp_path / "netmeter"))
    key = m.device_key()
    assert key.startswith("r_") and m.device_key() == key
    who = [["http://127.0.0.1:1", hub["base"]], ""]
    en = m.DeviceEnroll(lambda: tuple(who))
    assert en.once() is False                                   # 還沒登入
    who[1] = m._post(hub["base"] + "/api/platform/login", {"username": "alice", "password": "alicepw"}, 5.0)["token"]
    assert en.once() is True and en.once() is False             # 送一次就好
    r = m._post(hub["base"] + "/api/netusage/report", {"id": "nm-abc12345", "host": "PC", "days": {}}, 5.0)
    assert r["credential"] == "ok"
    from netmeter import hub as nm_hub

    assert nm_hub.report([hub["base"]], {"id": "nm-abc12345", "host": "PC", "days": {}})[1]["credential"] == "ok"


def test_enroll_with_old_hub_waits(tmp_path, monkeypatch):
    import urllib.error

    from qelapp import monitor as m

    n = []

    def post(url, *a, **k):
        n.append(url)
        raise urllib.error.HTTPError(url, 404, "x", {}, None)
    monkeypatch.setattr(m, "home", lambda: tmp_path)
    monkeypatch.setattr(m, "_post", post)
    en = m.DeviceEnroll(lambda: (["http://h"], "u_x"))
    assert en.once() is False and en.once() is False and len(n) == 1        # 不會一直打
