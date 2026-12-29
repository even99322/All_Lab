"""1.0.68：3D 列印機——一次一個人拿使用權、代連電腦回報與拿指令、送檔、沒人用時放開印表機。"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

import labhub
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
    r = _call(u + "/api/printer", cookie=alice)[1]
    v = r["printers"][0]
    assert v["mine"] and v["lease"]["user"] == "alice" and not v["bridge_online"]
    assert r["version"] == labhub.__version__                    # 頁面用這個發現 Hub 更新過、自己是舊的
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
    assert code == 200 and p["want"] and p["ip"] == "192.0.2.50" and b["every"] == 1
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


# ---------------------------------------------------------------------------------------------- 1.0.83 遠端操作
ALL = ["home", "jog", "extrude", "temp", "fan", "speed", "flow", "motors_off", "gcode", "cancel_upload", "camera", "open_dir"]
ALICE = {"username": "alice", "display_name": "Alice"}


def _store(tmp_path, t=1000.0, **cfg):
    st = pr.PrinterStore(tmp_path)
    st.configure([{"id": "p200", "name": "P200", "ip": "192.0.2.50", "bridge": "PC-328", **cfg}])
    st.bridge("PC-328", {"caps": ALL}, t)
    st.take("p200", ALICE, True, False, t)
    return st


def _report(st, t, state, results=(), **rep):
    return st.bridge("PC-328", {"caps": ALL, "results": list(results),
                                "printers": {"p200": {"connected": True, "state": state, **rep}}}, t)


def test_remote_arguments_are_checked():
    a = pr.remote_args
    assert a("jog", {"x": 10, "junk": 1}, False) == {"x": 10}
    assert a("jog", {"x": 0, "y": 0, "abs": True}, False) == {"x": 0, "y": 0, "abs": True}
    assert a("temp", {"nozzle": 0}, False) == {"nozzle": 0} and a("temp", {"bed": 100}, False) == {"bed": 100}
    assert a("gcode", {"line": " g1 x10 f3000 "}, True) == {"line": "G1 X10 F3000"}
    for op, b, owner in (("jog", {}, False), ("jog", {"x": "1"}, False), ("jog", {"z": 201}, False),
                         ("jog", {"x": float("nan")}, False), ("temp", {"nozzle": 271}, False), ("temp", {"bed": 101}, False),
                         ("temp", {"nozzle": True}, False), ("temp", {}, False), ("extrude", {"mm": 0}, False),
                         ("extrude", {"mm": 51}, False), ("fan", {"value": 101}, False), ("speed", {"value": 5}, False),
                         ("flow", {"value": 200}, False), ("gcode", {"line": "M105"}, False),
                         ("gcode", {"line": "M105\nM112"}, True), ("gcode", {"line": "rm -rf"}, True)):
        with pytest.raises(Exception):
            a(op, b, owner)


def test_remote_needs_lease_and_new_bridge(hub):
    u, admin, alice = hub["url"], hub["admin"], hub["alice"]
    _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "192.0.2.50", "bridge": "PC-328",
                                                           "camera": "http://192.0.2.9/shot.jpg"}]}, admin)
    cmd = u + "/api/printer/p200/cmd"
    assert _call(cmd, "POST", {"op": "home"}, alice)[0] == 403                      # 沒有使用權
    _call(u + "/api/printer/p200/lease", "POST", {"take": True}, alice)
    code, r = _call(cmd, "POST", {"op": "home"}, alice)                             # 舊桌面版不會做
    assert code == 409 and "0.3.13" in r["error"]
    _call(u + "/api/printer/bridge", "POST", {"host": "PC-328", "caps": ALL}, alice)
    assert _call(cmd, "POST", {"op": "home"}, alice)[0] == 200
    assert _call(cmd, "POST", {"op": "temp", "nozzle": 300}, alice)[0] == 400
    assert _call(cmd, "POST", {"op": "gcode", "line": "M105"}, alice)[0] == 403     # 只有站長
    # 攝影機：網址只有站長看得到；畫面要是 JPEG
    v = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]
    assert "camera" not in v and v["has_camera"] and v["frame_t"] is None
    assert _call(u + "/api/printer", cookie=admin)[1]["printers"][0]["camera"] == "http://192.0.2.9/shot.jpg"
    f = u + "/api/printer/p200/frame"
    assert _call(f, cookie=alice)[0] == 404
    assert _call(f, "PUT", raw=b"<html>", cookie=alice)[0] == 400
    assert _call(f, "PUT", raw=b"\xff\xd8\xff\xe0abc", cookie=alice)[0] == 200
    assert _call(f, cookie=alice) == (200, b"\xff\xd8\xff\xe0abc")
    assert _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "ip": "192.0.2.50", "camera": "file:///etc/passwd"}]},
                 admin)[0] == 400


def test_stale_commands_never_run_later(tmp_path):
    st = _store(tmp_path)
    st.command("p200", "jog", ALICE, 1000, z=-50)
    assert [c["op"] for c in st.bridge("PC-328", {"caps": ALL}, 1010)["printers"][0]["commands"]] == ["jog"]
    # 代連電腦斷線一陣子才回來：作廢，不能突然動起來
    assert st.bridge("PC-328", {"caps": ALL}, 1010 + pr.CMD_TTL_S)["printers"][0]["commands"] == []
    assert not st.results["p200"][-1]["ok"] and "作廢" in st.results["p200"][-1]["msg"]
    # 排在送檔後面的是正常排隊，不算過期
    st.take("p200", ALICE, True, False, 2000)
    st.command("p200", "upload", ALICE, 2000, fid="x", name="a.gcode")
    st.command("p200", "temp", ALICE, 2001, bed=0)
    assert len(_report(st, 2300, {"nozzle": 20}, sending={"name": "a.gcode", "pct": 5})["printers"][0]["commands"]) == 2


def test_estop_and_cancel_clear_the_queue(tmp_path):
    st = _store(tmp_path)
    for op, kw in (("home", {}), ("jog", {"x": 1}), ("print", {"name": "a.gcode"})):
        st.command("p200", op, ALICE, 1000, **kw)
    st.command("p200", "estop", {"username": "bob"}, 1001)
    assert [c["op"] for c in st.queue["p200"]] == ["estop"]
    st.command("p200", "upload", ALICE, 1002, fid="x", name="a.gcode", print=True)
    st.command("p200", "cancel_upload", ALICE, 1003)
    assert "upload" not in [c["op"] for c in st.queue["p200"]]
    for _ in range(5):
        st.command("p200", "jog", ALICE, 1004, x=1)
    with pytest.raises(Exception):
        st.command("p200", "jog", ALICE, 1004, x=1)


def test_job_history_and_finish_notice(tmp_path):
    st = _store(tmp_path)
    c = st.command("p200", "print", ALICE, 1000, name="box.gcode")
    ok = [{"cid": c["cid"], "ok": True, "msg": "ok"}]
    _report(st, 1001, {"done": 0, "total": 0, "active": False, "printing": False}, ok)
    st.take("p200", ALICE, False, False, 1002)
    run = {"done": 990, "total": 1000, "active": True, "printing": True, "progress": 99, "file": "box.gcode"}
    assert _report(st, 5000, run)["printers"][0]["want"] is True           # 沒人看也繼續顧到印完
    idle = {"done": 0, "total": 0, "active": False, "printing": False}
    _report(st, 5010, idle)
    assert not st.events                                                    # 一次讀到不算，連續兩次才算結束
    _report(st, 5020, idle)
    assert st.events == [{"user": "alice", "title": "P200 列印完成", "body": "box.gcode", "tag": "printer-p200"}]
    h = pr.PrinterStore(tmp_path).history["p200"]                            # 重開 Hub 還在
    assert h[0]["result"] == "done" and h[0]["by"] == "Alice" and h[0]["end"] - h[0]["t"] == 4019
    assert _report(st, 5030, idle)["printers"][0]["want"] is False
    # 手動停止：記錄但不通知；從面板開始的不知道是誰，也不通知
    st.events.clear()
    _report(st, 6000, dict(run, progress=30, done=300))
    st.take("p200", ALICE, True, False, 6001)
    c = st.command("p200", "stop", ALICE, 6002)
    _report(st, 6003, idle, [{"cid": c["cid"], "ok": True}])
    _report(st, 6004, idle)
    assert st.history["p200"][-1]["result"] == "stopped" and not st.events


def test_forgotten_heater_is_turned_off(tmp_path):
    st = _store(tmp_path)
    c = st.command("p200", "temp", ALICE, 1000, nozzle=200)
    st.take("p200", ALICE, False, False, 1001)
    idle = {"nozzle": 200, "nozzle_target": 200, "bed": 25, "bed_target": 0, "active": False}
    assert _report(st, 1002, idle, [{"cid": c["cid"], "ok": True}])["printers"][0]["want"] is True
    assert _report(st, 1500, idle)["printers"][0]["commands"] == []
    t = 1001 + pr.HEAT_IDLE_S
    off = _report(st, t, idle)["printers"][0]["commands"]
    assert off[0]["op"] == "temp" and off[0]["nozzle"] == 0 and off[0]["bed"] == 0
    _report(st, t + 1, idle, [{"cid": off[0]["cid"], "ok": False, "msg": "逾時"}])       # 沒成功 → 之後再試
    assert _report(st, t + 70, idle)["printers"][0]["commands"][0]["nozzle"] == 0
    assert len(st.view({"username": "bob"}, t + 71)["printers"][0]["temps"]) >= 3


# ---------------------------------------------------------------------------------------------- 1.0.84 SD 卡資料夾
def test_paths_are_checked_part_by_part():
    assert pr.safe_path("03 模型/夾具.gcode") == "03 模型/夾具.gcode" and pr.safe_path("a.gcode") == "a.gcode"
    for bad in ("", "/a.gcode", "a//b", "a/", "a/../b", "../b", "a\\b/c", "a'/b", "/".join("abcdefg")):
        with pytest.raises(Exception):
            pr.safe_path(bad)


def test_folder_names_with_dots():
    assert pr.file_kind("夾具 V1.4", 0) == "dir" and pr.file_kind("2026.12.28", 0) == "dir"
    assert pr.file_kind("a.stl", 0) == "file" and pr.file_kind("a.3mf", 0) == "file" and pr.file_kind("夾具 V1.4", 9) == "file"


def test_open_a_folder_and_print_from_it(hub):
    u, admin, alice = hub["url"], hub["admin"], hub["alice"]
    _call(u + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "192.0.2.50", "bridge": "PC-328"}]}, admin)
    cmd = u + "/api/printer/p200/cmd"

    def bridge(caps=ALL, results=(), **rep):
        return _call(u + "/api/printer/bridge", "POST", {"host": "PC-328", "caps": caps, "results": list(results),
                                                         "printers": {"p200": {"connected": True, "files": top, **rep}}}, alice)[1]["printers"][0]
    top = [{"name": "03 模型", "size": 0}, {"name": "a.gcode", "size": 9}]
    _call(u + "/api/printer/p200/lease", "POST", {"take": True}, alice)
    bridge(caps=[x for x in ALL if x != "open_dir"])
    code, r = _call(cmd, "POST", {"op": "open_dir", "name": "03 模型"}, alice)           # 舊桌面版
    assert code == 409 and "0.3.14" in r["error"]
    assert _call(cmd, "POST", {"op": "print", "name": "03 模型/夾具.gcode"}, alice)[0] == 409
    bridge()
    for name in ("沒有", "a.gcode", "../x", "03 模型/裡面"):
        assert _call(cmd, "POST", {"op": "open_dir", "name": name}, alice)[0] == 400, name
    first = _call(cmd, "POST", {"op": "open_dir", "name": "03 模型"}, alice)[1]["command"]
    assert _call(cmd, "POST", {"op": "open_dir", "name": "03 模型"}, alice)[1]["command"]["cid"] == first["cid"]     # 連點兩下只讀一次
    dirs = {"03 模型": {"t": 5, "files": [{"name": "夾具.gcode", "size": 50}, {"name": "裡面", "size": 0}], "error": "", "probe": []},
            "../壞": {"files": []}}
    p = bridge(results=[{"cid": first["cid"], "ok": True, "msg": "2 個項目"}], dirs=dirs)
    assert p["commands"] == [] and p["analyze"] == ["a.gcode", "03 模型/夾具.gcode"]
    st = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]["status"]
    assert list(st["dirs"]) == ["03 模型"] and [(f["name"], f["kind"]) for f in st["dirs"]["03 模型"]["files"]] == [("裡面", "dir"), ("夾具.gcode", "gcode")]
    assert _call(cmd, "POST", {"op": "delete", "name": "03 模型/裡面"}, alice)[0] == 400
    assert _call(cmd, "POST", {"op": "open_dir", "name": "03 模型/裡面"}, alice)[0] == 200
    # 分析結果用完整路徑記：最上層同名的檔不會拿到別人的層數
    g = b";LAYER:0\nG1 Z0.2\nG1 X1 E1\n;LAYER:1\nG1 Z0.4\nG1 X2 E1\n"
    q = urllib.parse.quote("03 模型/夾具.gcode")
    code, r = _call(u + f"/api/printer/p200/gcode?name={q}", "PUT", raw=g, cookie=alice)
    assert code == 200 and r["layers"] == 2
    top.append({"name": "夾具.gcode", "size": 50})
    bridge(dirs=dirs)
    st = _call(u + "/api/printer", cookie=alice)[1]["printers"][0]["status"]
    assert "layers" in next(f for f in st["dirs"]["03 模型"]["files"] if f["name"] == "夾具.gcode")
    assert "layers" not in next(f for f in st["files"] if f["name"] == "夾具.gcode")


def test_running_file_is_matched_to_the_folder_it_was_started_from(tmp_path):
    st = _store(tmp_path)
    c = st.command("p200", "print", ALICE, 1000.0, name="03 模型/夾具.gcode")
    _report(st, 1001.0, {}, [{"cid": c["cid"], "ok": True}])
    _report(st, 1002.0, {"active": True, "done": 5, "total": 10, "file": "夾具.gcode"})             # 印表機只回報檔名
    assert st.status["p200"]["state"]["file"] == "03 模型/夾具.gcode" == st.jobs["p200"]["file"]
    _report(st, 1003.0, {"active": True, "done": 5, "total": 10, "file": ":/別的.gcode"})
    assert st.status["p200"]["state"]["file"] == "別的.gcode"
