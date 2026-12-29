"""0.3.8：3D 列印機代連（P200，UDP 3000）——用一台假的 P200 測：連線、狀態、SD 卡、送檔（含重送）、列印、
被別台連著、沒人用時放開；以及跟真的 Hub 一起跑一輪。"""
from __future__ import annotations

import json
import socket
import struct
import threading
import time
import urllib.request

import pytest

from qelapp import printer as pr


class FakeP200:
    """照原廠 PingWifi 的通訊方式回答（只認一個連線的 IP；別人連 → connected by IP）。"""

    def __init__(self, drop_first_chunk_at=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.files = {"old part.gcode": 812097, "零件.gcode": 1200}
        self.owner = None
        self.other = None                 # 模擬 PingWifi 連著
        self.upload = None
        self.received = {}
        self.cmds = []
        self.printing = None
        self.paused = False
        self.drop = drop_first_chunk_at
        self.stopped = False
        self.contents = {}
        self.exp = None
        self.pos = [1.5, 2.0, 3.0]
        self.temp = {"E1": [180, 210], "B": [60, 60]}
        self.silent = set()               # 這些指令不回（模擬很久才做完）
        self.hello = "ok X:0.0125 Y:0.0125 Z:0.0125 E:0.001434 T:Delta(1)/155/155/255/1 U:'UTF-8' '1'"
        self.homing = []                  # 歸零後接下來幾次 M4000 怎麼回：None = 不回答，其他 = 回報這個 Z（真的位置之後才更新）
        self.lose = {}                    # 清單裡的這一行掉幾次（UDP 掉封包）
        self.folders = {}                 # 路徑 → {檔名: 大小}
        self.dir_cmd = None               # 這個韌體列資料夾的寫法，例如 "M20 '/%s'"；None = 不理會參數，一律回最上層
        threading.Thread(target=self._run, daemon=True).start()

    def _send_chunk(self, addr):
        name, data, off = self.exp
        chunk = data[off:off + pr.CHUNK]
        pkt = chunk + struct.pack("<I", off)
        x = 0
        for b in pkt:
            x ^= b
        self.sock.sendto(pkt + bytes([x, 0x83]), addr)
        self.exp[2] = off + len(chunk)

    def close(self):
        self.stopped = True
        self.sock.close()

    def _say(self, text, addr):
        try:
            self.sock.sendto(text.encode("utf-8"), addr)
        except OSError:
            if not self.stopped:                  # 測試結束、已經關掉的不算
                raise

    def _run(self):
        while not self.stopped:
            try:
                data, addr = self.sock.recvfrom(8192)
            except OSError:
                return
            if self.upload is not None and data.endswith(b"\x83") and len(data) >= 6:
                self._chunk(data, addr)
                continue
            cmd = data.decode("utf-8")
            self.cmds.append(cmd)
            if self.other and cmd == "M4000":
                self._say(f"connected by IP: {self.other}", addr)
                continue
            if cmd == "M4001":
                self.owner = addr
                self._say(self.hello, addr)
            elif cmd == "M4002":
                self._say("ok V1.4.1RC50", addr)
            elif cmd == "M4000":
                d = "D:500/1000/1 T:600" if self.printing else "D:0/0/0 T:0"
                (e, et), (b, bt) = self.temp["E1"], self.temp["B"]
                x, y, z = self.pos
                if self.homing and "G28" in self.cmds:
                    z = self.homing.pop(0)
                    if z is None:
                        continue
                self._say(f"ok B:{b}/{bt} E1:{e}/{et} X:{x:g} Y:{y:g} Z:{z:g} F:100 {d}", addr)
            elif cmd in self.silent:
                pass
            elif cmd == "G28":
                self.pos = [0.0, 0.0, 205.0]
                self._say("ok", addr)
            elif cmd.startswith("G1 "):
                for w in cmd.split()[1:]:
                    if w[0] in "XYZ":
                        self.pos["XYZ".index(w[0])] = float(w[1:])
                self._say("ok", addr)
            elif cmd[:4] in ("M104", "M140"):
                self.temp["E1" if cmd[:4] == "M104" else "B"][1] = int(cmd[6:])
                self._say("ok", addr)
            elif cmd in ("G90", "G92 E0", "M84", "M105") or cmd[:4] in ("M106", "M220", "M221"):
                self._say("ok", addr)
            elif cmd == "M22":
                self.exp = None
                self._say("ok", addr)
            elif cmd.startswith("M6032 '"):
                n = cmd[7:-1]
                data = self.contents.get(n, self.received.get(n))
                self.exp = [n, data, 0] if data is not None else None
                self.exp_sized = False
            elif cmd == "M3000" or cmd.startswith("M3001 I"):
                if self.exp is None:
                    self._say("ok L:0", addr)
                elif cmd == "M3000" and not self.exp_sized:
                    self.exp_sized = True
                    self._say(f"ok L:{len(self.exp[1])}", addr)
                else:
                    if cmd.startswith("M3001"):
                        self.exp[2] = int(cmd[7:])
                    self._send_chunk(addr)
            elif cmd == "M4006":
                self._say(f"ok '{self.printing or 'NONE'}'", addr)
            elif cmd.startswith("M20 ") and self.dir_cmd == "error":
                self._say("Error:M20 can't open dir", addr)
            elif cmd.startswith("M20"):
                files = self.files
                if self.dir_cmd and cmd != "M20":
                    files = next((f for d, f in self.folders.items() if cmd == self.dir_cmd % d), None)
                    if files is None:
                        self._say("Error:M20 can't open dir", addr)
                        continue
                self._say("Begin file list", addr)
                for n, s in files.items():
                    if self.lose.get(n):
                        self.lose[n] -= 1
                        continue
                    self._say(f"{n} {s}", addr)
                self._say("End file list", addr)
                self._say(f"ok L:{len(files)}", addr)
            elif cmd.startswith("M28 "):
                self.upload = [cmd[4:], bytearray(), 0]
                self._say("ok", addr)
            elif cmd == "M29":
                if self.upload:
                    self.received[self.upload[0]] = bytes(self.upload[1])
                    self.files[self.upload[0]] = len(self.upload[1])
                self.upload = None
                self._say("ok", addr)
            elif cmd.startswith("M6030 '"):
                self.printing = cmd[7:-1]
                self._say("ok", addr)
            elif cmd == "M25":
                self.paused = True
                self._say("ok", addr)
            elif cmd == "M24":
                self.paused = False
                self._say("ok", addr)
            elif cmd == "M33":
                self.printing = None
                self._say("ok", addr)
            elif cmd.startswith("M30 "):
                self.files.pop(cmd[4:], None)
                self._say("ok", addr)
            elif cmd == "M112":
                self.printing = None
            else:
                self._say("Error unknown", addr)

    def _chunk(self, data, addr):
        body, x = data[:-2], data[-2]
        chk = 0
        for b in body:
            chk ^= b
        payload, off = body[:-4], struct.unpack("<I", body[-4:])[0]
        if chk != x:
            self._say(f"resend {len(self.upload[1])},offset", addr)
            return
        if self.drop is not None and off == self.drop and not self.upload[2]:
            self.upload[2] = 1                          # 第一次收到這塊：假裝掉了，要從現在的位置重送
            self._say(f"resend {len(self.upload[1])},offset", addr)
            return
        if off != len(self.upload[1]):
            self._say(f"resend {len(self.upload[1])},offset", addr)
            return
        self.upload[1] += payload
        self._say(f"ok {off}", addr)


@pytest.fixture()
def fake():
    f = FakeP200()
    yield f
    f.close()


def _client(fake, **kw):
    return pr.P200("127.0.0.1", port=fake.port, timeout=1.0, **kw)


def test_connect_status_files_and_print(fake):
    c = _client(fake)
    try:
        info = c.connect()
        assert info["machine"] == "Delta(1)" and info["heads"] == 1 and info["encoding"] == "UTF-8"
        assert info["firmware"] == "V1.4.1RC50" and info["heat_bed"] is True
        st = c.status()
        assert st["nozzle"] == 180 and st["bed"] == 60 and not st["printing"]
        files = c.list_files()
        assert {f["name"]: f["size"] for f in files} == {"old part.gcode": 812097, "零件.gcode": 1200}
        c.print_file("零件.gcode")
        st = c.status()
        assert st["printing"] and st["progress"] == 50 and st["elapsed_min"] == 10
        assert c.current_file() == "零件.gcode"
        c.pause(), c.resume(), c.stop()
        assert fake.cmds[-3:] == ["M25", "M24", "M33"] and fake.printing is None
        c.delete("old part.gcode")
        assert "old part.gcode" not in fake.files
    finally:
        c.close()


def test_upload_in_chunks_with_resend(tmp_path):
    fake = FakeP200(drop_first_chunk_at=pr.CHUNK * 2)
    c = _client(fake)
    try:
        c.connect()
        data = bytes(range(256)) * 20 + b"G28\n"             # 跨好幾塊
        seen = []
        c.upload("box.gcode", data, progress=seen.append)
        assert fake.received["box.gcode"] == data
        assert seen and seen[-1] == 100.0
    finally:
        c.close()
        fake.close()


def test_busy_when_someone_else_is_connected(fake):
    fake.other = "192.0.2.77"
    c = _client(fake)
    try:
        with pytest.raises(pr.BusyError) as e:
            c.status()
        assert e.value.ip == "192.0.2.77"
    finally:
        c.close()


def test_parsers_tolerate_missing_fields():
    assert pr.parse_status("ok B:25 E1:24") == {"nozzle": 24, "bed": 25, "done": 0, "total": 0, "printing": False,
                                                 "progress": 0, "elapsed_min": 0, "active": False}
    assert pr.parse_info("ok")["encoding"] == "GBK"


def _call(url, method="GET", body=None, cookie=None, raw=None):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def test_bridge_with_the_real_hub(hub, fake):
    base = hub["base"]
    admin = "labhub_token=" + _call(base + "/api/platform/login", "POST", {"username": "admin", "password": "adminpw"})["token"]
    tok = admin.split("=", 1)[1]
    _call(base + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "127.0.0.1",
                                                               "bridge": "BRIDGE-PC"}]}, admin)
    clients = []

    def client(ip, logger=None):
        c = pr.P200(ip, port=fake.port, timeout=1.0, logger=logger)
        clients.append(c)
        return c
    br = pr.PrinterBridge(lambda: ([base], tok), host="bridge-pc", client=client)
    try:
        # 沒人在看：不連印表機
        fake.cmds.clear()
        hub_state_reset = _call(base + "/api/printer/bridge", "POST", {"host": "nobody"}, admin)
        assert hub_state_reset["printers"] == []
        # 有人拿使用權、送檔並列印 → 代連電腦連上、送檔、列印、回報
        _call(base + "/api/printer/p200/lease", "POST", {"take": True}, admin)
        _call(base + "/api/printer/p200/upload?name=cube.gcode&print=1", "PUT", raw=b"G28\nG1 X10\n" * 50, cookie=admin)
        assert br.once() == 1
        assert fake.received["cube.gcode"] == b"G28\nG1 X10\n" * 50 and fake.printing == "cube.gcode"
        assert br.once() == 1                                   # 把結果與狀態送回去
        v = _call(base + "/api/printer", cookie=admin)["printers"][0]
        assert v["status"]["connected"] and v["status"]["state"]["printing"]
        assert v["results"][0]["op"] == "upload" and v["results"][0]["ok"], v["results"]
        assert any(f["name"] == "cube.gcode" for f in v["status"]["files"])
        assert any("M4000" in line for line in v["status"]["log"])
        assert "代連" in br.describe()
        # 印完、印表機閒著：Hub 要分析 SD 卡上還沒分析過的 G-code → 代連電腦讀出來送去
        fake.printing = None
        fake.files = {"零件.gcode": 0}
        fake.contents["零件.gcode"] = (";LAYER:0\nG1 Z0.2\nG1 X1 E1\n;LAYER:1\nG1 Z0.4\nG1 X2 E1\n").encode()
        fake.files["零件.gcode"] = len(fake.contents["零件.gcode"])
        _call(base + "/api/printer/p200/cmd", "POST", {"op": "refresh"}, admin)
        for _ in range(4):
            br.once()
        assert "M6032 '零件.gcode'" in fake.cmds
        v = _call(base + "/api/printer", cookie=admin)["printers"][0]
        assert any("2 層" in line for line in v["status"]["log"]), v["status"]["log"][-5:]
        assert v["status"]["state"]["nozzle_target"] == 210
        # 被 PingWifi 連走：回報是誰
        fake.other = "192.0.2.88"
        br.once()
        br.once()
        v = _call(base + "/api/printer", cookie=admin)["printers"][0]
        assert v["status"]["by_other"] == "192.0.2.88" and not v["status"]["connected"]
    finally:
        br.stop()


def test_status_targets_and_export(fake):
    c = _client(fake)
    try:
        c.connect()
        st = c.status()
        assert st["nozzle"] == 180 and st["nozzle_target"] == 210 and st["bed"] == 60 and st["bed_target"] == 60
        data = (";LAYER:0\nG1 Z0.2\nG1 X1 E1\n" * 200).encode()
        fake.contents["零件.gcode"] = data
        assert c.export("零件.gcode") == data                        # 好幾塊
        fake.contents["小.gcode"] = b"G28\n"
        assert c.export("小.gcode") == b"G28\n"
        with pytest.raises(pr.PrinterError):
            c.export("沒有.gcode")
        time.sleep(0.2)
        assert fake.cmds[-1] == "M22"
    finally:
        c.close()


def test_bridge_reports_its_ips():
    br = pr.PrinterBridge(lambda: (["http://127.0.0.1:9"], "t"), host="x")
    ips = br._ips()
    assert isinstance(ips, list) and all(not i.startswith(("127.", "169.254.")) for i in ips)


# ---------------------------------------------------------------------------------------------- 0.3.13 遠端操作
class Rig:
    """直接對代連的 _run 下指令（不經 Hub）。"""

    def __init__(self, fake, monkeypatch):
        monkeypatch.setattr(pr.P200, "settle", 0.06)
        self.fake = fake
        self.br = pr.PrinterBridge(lambda: ([], ""), host="x")
        self.c = _client(fake)
        self.c.connect()
        fake.cmds.clear()

    def __call__(self, op, **kw):
        r = self.br._run(self.c, {"op": op, "cid": "c1", **kw}, "", {}, "p200")
        return r["ok"], r["msg"]

    def sent(self):
        out = [c for c in self.fake.cmds if c != "M4000"]
        self.fake.cmds.clear()
        return out


@pytest.fixture()
def rig(fake, monkeypatch):
    r = Rig(fake, monkeypatch)
    yield r
    r.c.close()


def test_move_only_after_homing_and_inside_the_volume(rig):
    ok, msg = rig("jog", x=10)
    assert not ok and "歸零" in msg and rig.sent() == []
    assert rig("home")[0] and rig.sent() == ["G28"]
    ok, msg = rig("jog", x=10)                                  # delta 在頂端不能離開中心
    assert not ok and "165" in msg and rig.sent() == []
    assert not rig("jog", z=1)[0] and rig.sent() == []           # 已經在頂端
    assert rig("jog", z=-50)[0] and rig.sent() == ["G90", "G1 X0.00 Y0.00 Z155.00 F1800"]
    assert rig("jog", x=50)[0] and rig("jog", y=50)[0]           # 連續按：從上一個目標接著算，送的都是絕對座標
    assert rig.sent()[-1] == "G1 X50.00 Y50.00 Z155.00 F3000"
    assert not rig("jog", x=50)[0] and not rig("jog", z=-155.1)[0] and not rig("jog", z=20)[0]
    assert not rig("jog", x=float("nan"))[0]
    assert rig.sent() == []
    assert rig("jog", x=0, y=0, abs=True)[0] and rig.fake.pos == [0, 0, 155]
    assert rig("motors_off")[0] and not rig("jog", z=-1)[0]       # 放開馬達後位置不算數


def test_nothing_moves_while_printing(rig):
    assert rig("home")[0]
    rig.fake.printing = "a.gcode"
    rig.sent()
    for op, kw in (("home", {}), ("jog", {"z": -10}), ("extrude", {"mm": 5}), ("motors_off", {}), ("print", {"name": "b.gcode"}),
                   ("gcode", {"line": "G1 X10"}), ("delete", {"name": "a.gcode"})):
        ok, msg = rig(op, **kw)
        assert not ok and "印" in msg, op
    assert [c for c in rig.sent() if c != "M4006"] == []
    assert rig("temp", nozzle=215)[0] and rig("fan", value=50)[0] and rig("speed", value=120)[0] and rig("flow", value=95)[0]
    assert rig.sent() == ["M104 S215", "M106 S128", "M220 S120", "M221 S95"]


def test_extrude_needs_a_hot_nozzle(rig):
    assert rig("extrude", mm=-5)[0] and rig.sent() == ["G90", "G92 E0", "G1 E-5.0 F300", "G92 E0"]
    rig.fake.temp["E1"][0] = 100
    ok, msg = rig("extrude", mm=5)
    assert not ok and "170" in msg and rig.sent() == []
    assert not rig("temp", nozzle=271)[0] and not rig("temp", bed=101)[0] and rig.sent() == []


def test_raw_gcode_cannot_break_transfers_or_settings(rig):
    assert rig("gcode", line="m105")[0] and rig.sent() == ["M105"]
    for line in ("M28 x.gcode", "M29", "M3000", "M6032", "M8000 I1", "M105\nG28", "M30 a"):
        assert not rig("gcode", line=line)[0], line
    assert rig.sent() == []


def test_home_that_ends_somewhere_odd_does_not_unlock_moves(rig):
    rig.fake.silent.add("G28")                                    # 沒回應、位置也沒到頂端
    c_home = rig.c.home
    rig.c.home = lambda tick=None: c_home(tick=tick, timeout=0.3)
    ok, msg = rig("home")
    assert not ok and "不像在頂端" in msg and not rig("jog", z=-1)[0]
    assert rig.fake.cmds.count("G28") == 1                        # 歸零不重送


def test_home_waits_while_the_printer_is_silent_or_reports_the_old_position(rig):
    """韌體馬上回 ok、升到頂端的途中不回答或還回報舊位置：以前會當成失敗，移動按鈕一直不能按。"""
    rig.c.timeout = 0.05
    rig.fake.homing = [3.0] * 5 + [None] * 7 + [80.0] * 4
    assert rig("home") == (True, "已歸零（Z 205 mm）") and rig.fake.homing == []
    assert rig("jog", z=-50)[0]


def test_pause_is_remembered(rig):
    rig.fake.printing = "a.gcode"
    assert rig("pause")[0]
    assert rig.br._track("p200", rig.c.status())["paused"] is True
    assert rig("resume")[0]
    assert rig.br._track("p200", rig.c.status())["paused"] is False
    rig.br.paused["p200"] = (time.time() - 60, 400)               # 在面板上按了繼續：進度又往前
    assert rig.br._track("p200", rig.c.status())["paused"] is False


def test_estop_interrupts_an_upload(hub, fake):
    base = hub["base"]
    admin = "labhub_token=" + _call(base + "/api/platform/login", "POST", {"username": "admin", "password": "adminpw"})["token"]
    _call(base + "/api/printer/config", "PUT", {"printers": [{"id": "p200", "name": "P200", "ip": "127.0.0.1",
                                                               "bridge": "BRIDGE-PC"}]}, admin)
    br = pr.PrinterBridge(lambda: ([base], admin.split("=", 1)[1]), host="bridge-pc",
                          client=lambda ip, logger=None: pr.P200(ip, port=fake.port, timeout=1.0, logger=logger))
    fake.printing = None
    try:
        _call(base + "/api/printer/p200/lease", "POST", {"take": True}, admin)
        _call(base + "/api/printer/p200/upload?name=big.gcode&print=1", "PUT", raw=b"G1 X10\n" * 20000, cookie=admin)
        real, seen = br._call, []

        def call(body):                                           # 送檔途中回報進度時，網頁上有人按了緊急停止
            if (body["printers"].get("p200") or {}).get("sending") and not seen:
                seen.append(body)
                _call(base + "/api/printer/p200/cmd", "POST", {"op": "estop"}, admin)
            return real(body)
        br._call = call
        br._pulse_t = 0
        br.once()
        time.sleep(0.2)
        assert seen and fake.printing is None and "M112" in fake.cmds
        assert "M30 big.gcode" in fake.cmds and not any(c.startswith("M6030") for c in fake.cmds)
        br.once()
        assert fake.cmds.count("M112") == 1                       # 不會再做一次
        v = _call(base + "/api/printer", cookie=admin)["printers"][0]
        assert v["queue"] == [] and v["results"][0]["op"] == "estop" and v["results"][0]["ok"]
    finally:
        br.stop()


def test_camera_snapshot_and_mjpeg(fake):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    jpg = b"\xff\xd8\xff\xe0" + b"a" * 5000 + b"\xff\xd9"

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            if self.path == "/shot.jpg":
                self.send_header("Content-Type", "image/jpeg")
                self.end_headers()
                self.wfile.write(jpg)
            elif self.path == "/stream":
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=b")
                self.end_headers()
                for _ in range(3):
                    self.wfile.write(b"--b\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
            else:
                self.end_headers()
                self.wfile.write(b"<html>")

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    br = pr.PrinterBridge(lambda: ([], ""), host="x")
    try:
        assert br._grab(url + "/shot.jpg") == jpg and br._grab(url + "/stream") == jpg
        for bad in (url + "/login", "file:///etc/passwd"):
            with pytest.raises(ValueError):
                br._grab(bad)
    finally:
        srv.shutdown()


# ---------------------------------------------------------------------------------------------- 0.3.14 SD 卡資料夾
def _card(fake, dir_cmd):
    """跟使用者的 SD 卡一樣：M4001 沒回報編碼、名稱其實是 UTF-8。"""
    fake.hello = "ok X:0.0125 Y:0.0125 Z:0.0125 E:0.001434 T:Delta(1)/155/155/255/1"
    fake.files = {"01 軟體-SoftWare": 0, "03 數位模型-Digital Model": 0, "ok 測試.gcode": 700, "cube.gcode": 900}
    fake.folders = {"03 數位模型-Digital Model": {"夾具.gcode": 5000, "cube.gcode": 800, "舊版 V1.4": 0},
                    "03 數位模型-Digital Model/舊版 V1.4": {"底座.gcode": 321}, "01 軟體-SoftWare": {}}
    fake.dir_cmd = dir_cmd


def _names(files):
    return {f["name"]: f["size"] for f in files}


def test_utf8_names_are_not_read_as_gbk(fake):
    _card(fake, None)
    c = _client(fake)
    try:
        assert c.connect()["encoding"] == "GBK"                       # 沒回報就當 GBK：以前會把「軟體」解成「杌熼珨」
        assert _names(c.list_files()) == fake.files
        c.print_file("ok 測試.gcode")
        assert fake.printing == "ok 測試.gcode"                       # 送出去的也是原本的位元組
        assert c._file_cmd("M28 ", "新檔.gcode") == "M28 新檔.gcode".encode("utf-8")
    finally:
        c.close()


def test_gbk_names_go_back_as_the_same_bytes(fake):
    c = _client(fake)
    try:
        c.encoding = "GBK"
        raw = "零件盒.gcode".encode("gbk")
        assert [f["name"] for f in c._entries({raw: 10, b"a.gcode": 1})] == ["a.gcode", "零件盒.gcode"]
        assert c._file_cmd("M30 ", "零件盒.gcode") == b"M30 " + raw and not c.card.utf8
    finally:
        c.close()


@pytest.mark.parametrize("dir_cmd", ["M20 '%s'", "M20 %s", "M20 '/%s'", "M20 :/%s", "M20 /%s/"])
def test_folder_syntax_is_found_and_remembered(fake, monkeypatch, dir_cmd):
    monkeypatch.setattr(pr.P200, "dir_wait", 0.3)
    _card(fake, dir_cmd)
    c = _client(fake)
    try:
        c.connect()
        c.list_files()
        d = "03 數位模型-Digital Model"
        assert _names(c.list_dir(d)) == fake.folders[d]
        fake.cmds.clear()
        assert _names(c.list_dir(d + "/舊版 V1.4")) == {"底座.gcode": 321}
        assert fake.cmds == [dir_cmd % (d + "/舊版 V1.4")]            # 記住了：不再一種一種試
        assert c.list_dir("01 軟體-SoftWare") == []                   # 寫法已確定：空的就是真的空的
        prefix = c.card.style[1]
        c.print_file(d + "/夾具.gcode")
        assert fake.printing == prefix + d + "/夾具.gcode"
        c.print_file("cube.gcode")
        assert fake.printing == "cube.gcode"                          # 最上層的檔照舊
    finally:
        c.close()


@pytest.mark.parametrize("dir_cmd, said", [(None, "跟最上層一樣"), ("error", "can't open dir")])
def test_firmware_without_folders_says_so(fake, monkeypatch, dir_cmd, said):
    monkeypatch.setattr(pr.P200, "dir_wait", 0.3)
    _card(fake, dir_cmd)
    c = _client(fake)
    try:
        c.connect()
        with pytest.raises(pr.PrinterError, match="沒有回傳資料夾內容"):
            c.list_dir("01 軟體-SoftWare")
        assert len(c.probe) == len(pr.DIR_STYLES) and all(said in x for x in c.probe) and c.card.style is None
    finally:
        c.close()


@pytest.mark.parametrize("dir_cmd", [None, "M20 %s"])
def test_lost_packets_do_not_look_like_a_folder(fake, monkeypatch, dir_cmd):
    """最上層的清單掉了一行，不能被當成「跟最上層不一樣 → 是資料夾的內容」；資料夾少一行要補問。"""
    monkeypatch.setattr(pr.P200, "dir_wait", 0.2)
    _card(fake, dir_cmd)
    d = "03 數位模型-Digital Model"
    c = _client(fake)
    try:
        c.connect()
        fake.lose = {"cube.gcode": 2, "夾具.gcode": 1}
        if dir_cmd:
            assert _names(c.list_dir(d)) == fake.folders[d]
        else:
            with pytest.raises(pr.PrinterError, match="沒有回傳資料夾內容"):
                c.list_dir(d)
    finally:
        c.close()


def test_empty_answer_is_not_taken_as_success(fake, monkeypatch):
    monkeypatch.setattr(pr.P200, "dir_wait", 0.3)
    _card(fake, "M20 '%s'")
    c = _client(fake)
    try:
        with pytest.raises(pr.PrinterError, match="空的"):
            c.list_dir("01 軟體-SoftWare")
        assert c.card.style is None
    finally:
        c.close()


def test_folder_commands_through_the_bridge(fake, rig, monkeypatch):
    monkeypatch.setattr(pr.P200, "dir_wait", 0.3)
    _card(fake, "M20 '%s'")
    d = "03 數位模型-Digital Model"
    rig.br.files["p200"] = rig.c.list_files()
    fake.printing = "x.gcode"                                         # 列印中不試寫法
    assert "正在列印" in rig("open_dir", name=d)[1] and not rig.br.dirs.get("p200")
    fake.printing = None
    assert rig("open_dir", name=d) == (True, "3 個項目")
    got = rig.br.dirs["p200"][d]
    assert _names(got["files"]) == fake.folders[d] and not got["error"]
    # 最上層有同名的檔：韌體若不理會資料夾會弄錯，所以不印也不刪
    for op in ("print", "delete"):
        ok, msg = rig(op, name=d + "/cube.gcode")
        assert not ok and "同名" in msg
    assert fake.printing is None
    assert rig("print", name=d + "/夾具.gcode")[0] and fake.printing == d + "/夾具.gcode"
    fake.printing = "夾具.gcode"                                      # 印表機只回報檔名
    assert "正在印" in rig("delete", name=d + "/夾具.gcode")[1]
    fake.printing = None
    rig.sent()
    assert rig("delete", name=d + "/夾具.gcode")[0]
    assert rig.sent() == [f"M30 {d}/夾具.gcode", f"M20 '{d}'"]        # 刪完重新列
    # 打不開的資料夾：原因與試過的指令留給網頁
    ok, msg = rig("open_dir", name="沒有這個")
    bad = rig.br.dirs["p200"]["沒有這個"]
    assert not ok and bad["error"] == msg and "can't open dir" in bad["probe"][0]


def test_printer_replies_that_mean_failure():
    for s in ("Error:1", "can't open file", "cannot open", "File not found", "open fail"):
        assert pr._BAD.search(s), s
    for s in ("ok", "ok N:0", "已送出緊急停止", "significant"):
        assert not pr._BAD.search(s), s
