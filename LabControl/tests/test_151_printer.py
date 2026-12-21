"""1.0.68：3D 列印機——一次一個人拿使用權、代連電腦回報與拿指令、送檔、沒人用時放開印表機。"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from labhub import printer as pr


def _call(url, method="GET", body=None, cookie=None, raw=None):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as r:
            b = r.read()
            try:
                return r.status, json.loads(b or b"{}")
            except ValueError:
                return r.status, b
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@pytest.fixture()
def hub(tmp_path):
    from labhub.server import Config, make_server
    from tests import fake_paperlib

    psrv, _, purl = fake_paperlib.start()
    srv, state = make_server(Config(tmp_path / "hub", token="dev", paperlib_url=purl), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def login(u, pw):
        return "labhub_token=" + _call(url + "/api/platform/login", "POST", {"username": u, "password": pw})[1]["token"]
    yield {"url": url, "admin": login("admin", "adminpw"), "alice": login("alice", "alicepw"), "state": state}
    srv.shutdown()
    psrv.shutdown()


def test_lease_commands_bridge_and_upload(hub):
    u, admin, alice = hub["url"], hub["admin"], hub["alice"]
    # 設定（站長）
    assert _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "192.0.2.50",
                                                                   "bridge": "PC-328"}]}, alice)[0] == 403
    assert _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "ip": "300.1.1.1"}]}, admin)[0] == 400
    code, r = _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "192.0.2.50",
                                                                      "bridge": "PC-328"}]}, admin)
    assert code == 200 and r["printers"]["p200"]["bridge"] == "PC-328"
    # 沒有使用權不能下指令；緊急停止誰都可以
    assert _call(u + "/api/printer/p200/cmd", "POST", {"op": "pause"}, alice)[0] == 403
    assert _call(u + "/api/printer/p200/cmd", "POST", {"op": "estop"}, alice)[0] == 200
    # alice 拿使用權；admin（不強制）拿不到；admin 強制可以收回
    assert _call(u + "/api/printer/p200/lease", "POST", {"take": True}, alice)[0] == 200
    code, r = _call(u + "/api/printer/p200/lease", "POST", {"take": True}, admin)
    assert code == 409 and "在使用" in r["error"]
    v = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]
    assert v["mine"] and v["lease"]["user"] == "alice" and not v["bridge_online"]
    assert _call(u + "/api/printer/p200/cmd", "POST", {"op": "print", "name": "../x.gcode"}, alice)[0] == 400
    assert _call(u + "/api/printer/p200/cmd", "POST", {"op": "print", "name": "a'b.gcode"}, alice)[0] == 400
    code, r = _call(u + "/api/printer/p200/cmd", "POST", {"op": "print", "name": "part.gcode"}, alice)
    assert code == 200
    # 送檔：只能 G-code
    assert _call(u + "/api/printer/p200/upload?name=x.exe", "PUT", raw=b"MZ", cookie=alice)[0] == 400
    code, r = _call(u + "/api/printer/p200/upload?name=box.gcode&print=1", "PUT", raw=b"G28\nG1 X1\n", cookie=alice)
    assert code == 200 and r["command"]["op"] == "upload" and r["command"]["print"] is True
    fid = r["command"]["fid"]
    # 不是這台的代連電腦：沒有印表機
    assert _call(u + "/api/printer/bridge", "POST", {"host": "OTHER-PC"}, alice)[1]["printers"] == []
    # 代連電腦：拿到要連、緊急停止排第一、再來是列印與送檔
    code, b = _call(u + "/api/printer/bridge", "POST", {"host": "pc-328"}, alice)
    p = b["printers"][0]
    assert code == 200 and p["want"] and p["ip"] == "192.0.2.50" and b["every"] == 2
    assert [c["op"] for c in p["commands"]] == ["estop", "print", "upload"]
    up = p["commands"][2]
    st, data = _call(u + f"/api/printer/file/{up['fid']}", cookie=alice)
    assert st == 200 and data == b"G28\nG1 X1\n" and up["fid"] == fid
    # 回報結果與狀態
    _call(u + "/api/printer/bridge", "POST", {"host": "PC-328", "printers": {"p200": {
        "connected": True, "state": {"printing": True, "progress": 42, "nozzle": 210, "bed": 60, "file": "part.gcode"},
        "files": [{"name": "part.gcode", "size": 1234}], "log": ["-> M4000", "<- ok B:60"]}},
        "results": [{"cid": c["cid"], "ok": True, "msg": "ok"} for c in p["commands"]]}, alice)
    v = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]
    assert v["bridge_online"] and v["status"]["state"]["progress"] == 42 and v["queue"] == []
    assert [x["op"] for x in v["results"]][:3] == ["upload", "print", "estop"]
    assert v["status"]["files"] == [{"name": "part.gcode", "size": 1234, "kind": "gcode", "dir": False}]
    # SD 卡上有資料夾（大小 0、沒副檔名）、STL、系統檔：資料夾不能印也不能刪，STL 不能印
    _call(u + "/api/printer/bridge", "POST", {"host": "PC-328", "printers": {"p200": {
        "connected": True, "files": [{"name": "Alice", "size": 0}, {"name": "LOST.DIR", "size": 0},
                                     {"name": "holder.stl", "size": 4000}, {"name": "part.gcode", "size": 1234}]}}}, alice)
    v = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]
    assert [(f["name"], f["kind"]) for f in v["status"]["files"]] == [
        ("Alice", "dir"), ("part.gcode", "gcode"), ("holder.stl", "file"), ("LOST.DIR", "system")]
    for op, name in (("print", "Alice"), ("delete", "Alice"), ("print", "holder.stl"), ("delete", "LOST.DIR")):
        assert _call(u + "/api/printer/p200/cmd", "POST", {"op": op, "name": name}, alice)[0] == 400, (op, name)
    assert _call(u + "/api/printer/p200/cmd", "POST", {"op": "delete", "name": "holder.stl"}, alice)[0] == 200
    # 放開使用權
    assert _call(u + "/api/printer/p200/lease", "POST", {"take": False}, alice)[0] == 200
    assert _call(u + "/api/printer", cookie=admin)[1]["printers"][0]["lease"] is None
    # 頁面
    req = urllib.request.Request(u + "/printer", headers={"Cookie": alice})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as r:
        page = r.read().decode()
    assert "3D 列印" in page and 'href="/printer"' in page


def test_bridge_lets_go_of_the_printer_when_nobody_uses_it(tmp_path):
    st = pr.PrinterStore(tmp_path)
    st.configure([{"id": "p200", "name": "P200", "ip": "192.0.2.50", "bridge": "PC-328"}])
    t = 1000.0
    assert st.bridge("PC-328", {}, t)["printers"][0]["want"] is False        # 沒人看：放開（PingWifi 可以連）
    st.view({"username": "alice"}, t)                                         # 有人開網頁
    assert st.bridge("PC-328", {}, t + 10)["printers"][0]["want"] is True
    assert st.bridge("PC-328", {}, t + pr.WANT_S + 1)["printers"][0]["want"] is False
    st.take("p200", {"username": "alice"}, True, False, t + 200)              # 拿了使用權：保持連著
    assert st.bridge("PC-328", {}, t + 300)["printers"][0]["want"] is True
    assert st.bridge("PC-328", {}, t + 200 + pr.LEASE_IDLE_S + 1)["printers"][0]["want"] is False   # 10 分鐘沒動作
    assert st.lease == {}


def test_names_are_safe_for_the_printer_command():
    assert pr.safe_name("零件 A.gcode") == "零件 A.gcode"
    for bad in ("", "a/b.gcode", "a\\b", "x'y", 'x"y', "a\nb", "x" * 121):
        with pytest.raises(Exception):
            pr.safe_name(bad)


def test_bridge_can_be_given_as_an_ip(tmp_path):
    st = pr.PrinterStore(tmp_path)
    st.configure([{"id": "p200", "name": "P200", "ip": "192.0.2.50", "bridge": " 192.0.2.11 "}])
    assert st.bridge("SOME-PC", {}, 100.0)["printers"] == []                       # 名稱對不上
    assert st.bridge("SOME-PC", {"ips": ["192.0.2.11"]}, 100.0)["printers"][0]["id"] == "p200"   # 桌面版回報的 IP
    st.bridge_seen.clear()
    assert st.bridge("SOME-PC", {}, 100.0, "192.0.2.11")["printers"][0]["id"] == "p200"         # 舊版：來源 IP
    assert st.view({"username": "a"}, 101.0)["printers"][0]["bridge_online"]
    assert st.bridge("SOME-PC", {"ips": "192.0.2.11"}, 100.0)["printers"] == []     # 格式不對就不算


def test_sd_card_entries_are_classified():
    k = pr.file_kind
    assert k("Prints", 0) == "dir" and k("Bob", 0) == "dir" and k("folder/", 0) == "dir"
    assert k("System Volume Information", 0) == "system" and k(".Spotlight-V100", 0) == "system"
    assert k("._notes", 4096) == "system" and k("LOST.DIR", 0) == "system"
    assert k("PING 200(0.4)_holder_1H_20g.gcode", 1500000) == "gcode" and k("EMPTY.GCODE", 0) == "gcode"
    assert k("YIG holder (dimer).stl", 24000) == "file" and k("README", 12) == "file"
    out = pr._files([{"name": "<DIR> New folder", "size": 0}, {"name": "D", "size": 4294967295}])
    assert [(f["name"], f["kind"]) for f in out] == [("D", "dir"), ("New folder", "dir")]
