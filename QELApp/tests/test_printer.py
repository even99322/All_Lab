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
        self.sock.sendto(text.encode("utf-8"), addr)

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
                self._say("ok X:0.0125 Y:0.0125 Z:0.0125 E:0.001434 T:Delta(1)/155/155/255/1 U:'UTF-8' '1'", addr)
            elif cmd == "M4002":
                self._say("ok V1.4.1RC50", addr)
            elif cmd == "M4000":
                d = "D:500/1000/1 T:600" if self.printing else "D:0/0/0 T:0"
                self._say(f"ok B:60/60 E1:180/210 X:1.5 Y:2 Z:3 F:100 {d}", addr)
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
            elif cmd == "M20":
                self._say("Begin file list", addr)
                for n, s in self.files.items():
                    self._say(f"{n} {s}", addr)
                self._say("End file list", addr)
                self._say(f"ok L:{len(self.files)}", addr)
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
                                                 "progress": 0, "elapsed_min": 0}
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
        assert br.once() == 2
        assert fake.received["cube.gcode"] == b"G28\nG1 X10\n" * 50 and fake.printing == "cube.gcode"
        assert br.once() == 2                                   # 把結果與狀態送回去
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
