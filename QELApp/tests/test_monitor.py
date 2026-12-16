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


def test_leaves_reporting_to_a_running_old_netmeter(tmp_path):
    class H(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.readline()
            self.wfile.write(b'{"version": "1.0.12"}\n')

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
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
