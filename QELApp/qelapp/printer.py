"""0.3.8：3D 列印機代連（328 的 P200）。

P200 用 Wi-Fi 的 UDP 3000 埠收純文字 G-code 指令，一次只讓一台裝置連線（別台在連時回「connected by IP: …」）。
Hub 設定好「代連電腦」之後，那台電腦的桌面版：

* 有人在平台上看、拿了使用權、或有待做的指令 → 連上印表機，每 2 秒讀狀態，照順序做指令（送檔、列印、暫停…）；
* 都沒有 → 放開印表機（不再送指令），原本的 PingWifi 照樣可以連。

指令（從原廠 PingWifi 讀出來的）::

    M4001             連線：回 ok X:<步距> Y:… Z:… E:… T:<機型>/<X 行程>/<Y>/<Z>/<噴頭數> U:'<編碼>' '<熱床>'
    M4002             韌體版本
    M4000             狀態：ok B:<熱床> E1:<噴頭> X:… Y:… Z:… F:<風扇> D:<已印>/<總共>/…T:<秒>
                      （被別台連著時回 connected by IP: <ip>）
    M4006             正在印的檔：… '<檔名>' …
    M20               SD 卡清單：一行一個「<檔名> <大小>」，最後 ok L:<幾個>
    M28 <檔名>        開新檔 → 一塊一塊送（資料 ＋ 位移 <I ＋ XOR 檢查碼 ＋ 0x83），每塊回 ok 或要求從某個位移重送；M29 結束
    M6030 '<檔名>'    列印；M25 暫停、M24 繼續、M33 停止、M30 <檔名> 刪除、M112 緊急停止
"""
from __future__ import annotations

import json
import logging
import re
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__

log = logging.getLogger("qelapp.printer")
PORT = 3000
CHUNK = 256 * 5
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class PrinterError(RuntimeError):
    pass


class BusyError(PrinterError):
    """印表機被別台裝置連著。"""

    def __init__(self, ip: str) -> None:
        super().__init__(f"印表機被 {ip} 連著")
        self.ip = ip


def _num(rx: str, text: str) -> Optional[float]:
    m = re.search(rx, text)
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    return int(v) if v.is_integer() else round(v, 1)


def parse_status(text: str) -> Dict[str, Any]:
    """M4000 的回覆 → {nozzle, bed, fan, x, y, z, done, total, progress, elapsed_min, printing}。"""
    s: Dict[str, Any] = {"nozzle": _num(r"\bE1:\s*(-?[\d.]+)", text), "bed": _num(r"\bB:\s*(-?[\d.]+)", text),
                         # 0.3.11：目標溫度（B:現在/目標 E1:現在/目標）
                         "nozzle_target": _num(r"\bE1:\s*-?[\d.]+\s*/\s*(-?[\d.]+)", text),
                         "bed_target": _num(r"\bB:\s*-?[\d.]+\s*/\s*(-?[\d.]+)", text),
                         "fan": _num(r"\bF:\s*(-?[\d.]+)", text), "x": _num(r"\bX:\s*(-?[\d.]+)", text),
                         "y": _num(r"\bY:\s*(-?[\d.]+)", text), "z": _num(r"\bZ:\s*(-?[\d.]+)", text)}
    m = re.search(r"D:\s*(\d+)/(\d+)", text)
    done, total = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    t = re.search(r"T:\s*(\d+)", text.split("D:", 1)[1]) if "D:" in text else None
    s.update(done=done, total=total, printing=bool(total and done),
             progress=int(done * 100 / total) if total else 0,
             elapsed_min=int(int(t.group(1)) / 60) if t else 0)
    return {k: v for k, v in s.items() if v is not None}


def parse_info(text: str) -> Dict[str, Any]:
    """M4001 的回覆 → {machine, heads, encoding, heat_bed, stroke}。"""
    out: Dict[str, Any] = {}
    m = re.search(r"T:([^/\s]*)/([\d.]+)/([\d.]+)/([\d.]+)/(\d+)", text)
    if m:
        out.update(machine=m.group(1), stroke=f"{m.group(2)}×{m.group(3)}×{m.group(4)}", heads=int(m.group(5)))
    m = re.search(r"U:\s*'([^']+)'", text)
    out["encoding"] = m.group(1) if m else "GBK"
    m = re.search(r"U:\s*'[^']+'\s*'([^']*)'", text)
    if m:
        out["heat_bed"] = "1" in m.group(1)
    return out


class P200:
    """跟一台 P200 講話（UDP，一問一答；同一時間只有一個執行緒用）。"""

    def __init__(self, ip: str, port: int = PORT, timeout: float = 3.0, logger: Optional[Callable[[str], None]] = None):
        self.addr = (ip, port)
        self.timeout = timeout
        self.encoding = "UTF-8"
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)
        self.logger = logger or (lambda s: None)
        self.lock = threading.Lock()

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _enc(self, cmd: str) -> bytes:
        try:
            return cmd.encode(self.encoding)
        except (LookupError, UnicodeEncodeError):
            return cmd.encode("utf-8", "replace")

    def _dec(self, b: bytes) -> str:
        for enc in (self.encoding, "utf-8", "gbk", "big5"):
            try:
                return b.decode(enc)
            except (LookupError, UnicodeDecodeError):
                continue
        return b.decode("latin-1")

    def _drain(self) -> None:
        self.sock.settimeout(0.05)
        try:
            while True:
                self.sock.recvfrom(4096)
        except OSError:
            pass
        finally:
            self.sock.settimeout(self.timeout)

    def send(self, cmd: str) -> None:
        self.sock.sendto(self._enc(cmd), self.addr)
        self.logger("-> " + cmd)

    def recv(self, timeout: Optional[float] = None) -> str:
        self.sock.settimeout(timeout or self.timeout)
        try:
            data, _ = self.sock.recvfrom(4096)
        except socket.timeout:
            raise PrinterError("印表機沒有回應（逾時）") from None
        finally:
            self.sock.settimeout(self.timeout)
        text = self._dec(data).strip()
        self.logger("<- " + text[:200])
        return text

    def ask(self, cmd: str, retries: int = 2) -> str:
        with self.lock:
            last: Optional[Exception] = None
            for _ in range(retries + 1):
                self._drain()
                self.send(cmd)
                try:
                    r = self.recv()
                except PrinterError as e:
                    last = e
                    continue
                m = re.search(r"connected by IP:\s*([\d.]+)", r)
                if m:
                    raise BusyError(m.group(1))
                return r
            raise last or PrinterError("印表機沒有回應")

    # ---- 指令 ------------------------------------------------------------------------------------
    def connect(self) -> Dict[str, Any]:
        info = parse_info(self.ask("M4001"))
        self.encoding = info.get("encoding") or "UTF-8"
        try:
            ver = self.ask("M4002")
            m = re.search(r"(V[\d.]+\S*)", ver)
            info["firmware"] = m.group(1) if m else ver[:40]
        except PrinterError:
            pass
        return info

    def status(self) -> Dict[str, Any]:
        return parse_status(self.ask("M4000"))

    def current_file(self) -> str:
        r = self.ask("M4006")
        parts = r.split("'")
        return parts[1] if len(parts) >= 3 else ""

    def list_files(self) -> List[Dict[str, Any]]:
        """M20：一行一個檔（可能分好幾個封包），最後 ok L:<幾個>。"""
        with self.lock:
            self._drain()
            self.send("M20")
            files: Dict[str, int] = {}
            expect = None
            deadline = time.time() + 15
            while time.time() < deadline:
                try:
                    msg = self.recv(timeout=3)
                except PrinterError:
                    if expect is not None and len(files) >= expect:
                        break
                    self.send("M20")
                    continue
                for line in msg.splitlines():
                    line = line.strip()
                    if not line or "file list" in line.lower():
                        continue
                    m = re.match(r"ok L:\s*(\d+)", line)
                    if m:
                        expect = int(m.group(1))
                        continue
                    name, _, size = line.rpartition(" ")
                    if name and size.isdigit():
                        files[name] = int(size)
                if expect is not None and len(files) >= expect:
                    break
            return [{"name": n, "size": s} for n, s in sorted(files.items())]

    def upload(self, name: str, data: bytes, progress: Callable[[float], None] = lambda p: None,
               cancel: Callable[[], bool] = lambda: False) -> None:
        with self.lock:
            self._drain()
            self.send(f"M28 {name}")
            if "ok" not in self.recv(timeout=5):
                self.send("M29")
                raise PrinterError("印表機沒辦法建立這個檔（SD 卡滿了？檔名不行？）")
            off = 0
            try:
                while True:
                    if cancel():
                        raise PrinterError("取消了")
                    chunk = data[off:off + CHUNK]
                    pkt = chunk + struct.pack("<I", off)
                    x = 0
                    for b in pkt:
                        x ^= b
                    pkt += bytes([x, 0x83])
                    for attempt in range(11):
                        self.sock.sendto(pkt, self.addr)
                        try:
                            data_r, _ = self.sock.recvfrom(4096)
                        except socket.timeout:
                            if attempt == 10:
                                raise PrinterError("送檔逾時") from None
                            continue
                        r = self._dec(data_r)
                        if "ok" in r:
                            break
                        m = re.search(r"(\d+)\s*,\s*offset", r)        # 印表機要從某個位移重送
                        if m:
                            off = int(m.group(1))
                            chunk = b""
                            break
                    else:
                        raise PrinterError("送檔失敗")
                    if not chunk and off >= len(data):
                        break
                    off += len(chunk)
                    progress(min(100.0, off * 100.0 / max(1, len(data))))
                self.send("M29")
                try:
                    self.recv(timeout=3)
                except PrinterError:
                    pass
            except Exception:
                self.send("M29")
                self.send(f"M30 {name}")
                raise

    def export(self, name: str, limit: int = 40 * 1024 * 1024) -> bytes:
        """0.3.11：把 SD 卡上的檔讀回來（原廠 PingWifi 的「匯出」）：
        M22 → M6032 '<檔名>' → M3000 拿下一塊（第一次先回 ok L:<大小>），每塊 = 資料 ＋ 位移 <I ＋ XOR ＋ 0x83，
        檢查碼錯就 M3001 I<位移> 重拿，一塊不滿 1280 bytes 就是最後一塊；結束再 M22。"""
        with self.lock:
            self._drain()
            self.send("M22")
            try:
                self.recv(timeout=3)
            except PrinterError:
                pass
            self.send(f"M6032 '{name}'")
            buf = bytearray()
            ask_next, misses = True, 0
            try:
                while True:
                    if ask_next:
                        self.send("M3000")
                    ask_next = True
                    self.sock.settimeout(3)
                    try:
                        msg, _ = self.sock.recvfrom(4096)
                    except socket.timeout:
                        misses += 1
                        if misses > 10:
                            raise PrinterError("讀檔逾時") from None
                        self.send(f"M3001 I{len(buf)}")
                        ask_next = False
                        continue
                    finally:
                        self.sock.settimeout(self.timeout)
                    if msg[-1:] == b"\x83" and len(msg) >= 6:
                        body = msg[:-6]
                        x = 0
                        for b in body + struct.pack("<I", len(buf)):
                            x ^= b
                        if msg[-2] != x:
                            self.send(f"M3001 I{len(buf)}")
                            ask_next = False
                            continue
                        buf += body
                        misses = 0
                        if len(buf) > limit:
                            raise PrinterError("檔案太大")
                        if len(msg) < CHUNK + 6:
                            return bytes(buf)
                        continue
                    t = self._dec(msg).strip()
                    if re.search(r"connected by IP", t):
                        raise BusyError(t.split(":")[-1].strip())
                    m = re.search(r"ok L:\s*(\d+)", t)
                    if m:
                        if int(m.group(1)) == 0:
                            raise PrinterError("印表機說這個檔是空的或找不到")
                        self.send(f"M3001 I{len(buf)}")      # 拿到大小 → 從位移 0 開始拿（跟原廠一樣）
                    elif "error" in t.lower() or "fail" in t.lower():
                        raise PrinterError("印表機回：" + t[:80])
                    ask_next = False
            finally:
                self.send("M22")

    def print_file(self, name: str) -> str:
        return self.ask(f"M6030 '{name}'")

    def pause(self) -> str:
        return self.ask("M25")

    def resume(self) -> str:
        return self.ask("M24")

    def stop(self) -> str:
        return self.ask("M33")

    def delete(self, name: str) -> str:
        return self.ask(f"M30 {name}")

    def estop(self) -> None:
        with self.lock:
            self.send("M112")                      # 不等回覆


# ---------------------------------------------------------------------------------------------- 代連
class PrinterBridge:
    """背景執行緒：問 Hub「這台是不是代連電腦」，是的話照 Hub 說的連印表機、做指令、回報狀態。"""

    def __init__(self, hub: Callable[[], Tuple[List[str], str]], host: str = "",
                 client: Callable[..., P200] = P200) -> None:
        self.hub = hub
        self.host = host or socket.gethostname()
        self.client = client
        self.conns: Dict[str, P200] = {}
        self.reports: Dict[str, Dict[str, Any]] = {}
        self.results: List[Dict[str, Any]] = []
        self.logs: Dict[str, deque] = {}
        self.last_list: Dict[str, float] = {}
        self.files: Dict[str, List[Dict[str, Any]]] = {}
        self.mine: List[str] = []
        self.analyzed: Dict[str, float] = {}
        self.error = ""
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="qel-printer", daemon=True)
            self._thread.start()

    def stop(self, wait: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(wait)
        for c in self.conns.values():
            c.close()

    def describe(self) -> str:
        if not self.mine:
            return ""
        return "3D 列印機代連：" + "、".join(self.mine) + (f"（{self.error}）" if self.error else "")

    def _call(self, body: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        hubs, token = self.hub()
        if not token:
            return None
        for base in hubs:
            req = urllib.request.Request(base.rstrip("/") + "/api/printer/bridge", method="POST",
                                         data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                         headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}",
                                                  "User-Agent": f"QELApp/{__version__}"})
            try:
                with _NO_PROXY.open(req, timeout=10) as r:
                    d = json.loads(r.read() or b"{}")
                    d["_base"] = base.rstrip("/")
                    return d
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404):
                    return None                    # 沒登入、Hub 太舊：不做事
            except (OSError, ValueError):
                continue
        return None

    def _download(self, base: str, fid: str) -> bytes:
        _, token = self.hub()
        req = urllib.request.Request(f"{base}/api/printer/file/{fid}", headers={"Authorization": f"Bearer {token}"})
        with _NO_PROXY.open(req, timeout=120) as r:
            return r.read()

    def _log(self, pid: str) -> Callable[[str], None]:
        q = self.logs.setdefault(pid, deque(maxlen=60))
        return lambda s: q.append(time.strftime("%H:%M:%S ") + s)

    def _ips(self) -> List[str]:
        """這台電腦的 IPv4（不含 127.x、169.254.x），讓站長在設定填 IP 也對得上。"""
        out: List[str] = []
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                out.append(str(info[4][0]))
        except OSError:
            pass
        hubs, _ = self.hub()
        for base in hubs[:3]:                      # 連到 Hub 用的那張網卡
            host = urllib.parse.urlsplit(base).hostname or ""
            if not host:
                continue
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
                    sk.connect((host, 9))
                    out.append(sk.getsockname()[0])
            except OSError:
                pass
        seen: List[str] = []
        for ip in out:
            if ip not in seen and not ip.startswith(("127.", "169.254.", "0.")):
                seen.append(ip)
        return seen[:16]

    def once(self) -> float:
        body = {"host": self.host, "ips": self._ips(), "printers": self.reports, "results": self.results}
        resp = self._call(body)
        if resp is None:
            return 60.0
        self.results = []
        self.reports = {}
        items = resp.get("printers") or []
        self.mine = [str(p.get("name") or p.get("id")) for p in items]
        for p in items:
            pid = str(p.get("id"))
            if p.get("want"):
                self.reports[pid] = self._serve(pid, p, resp["_base"])
            else:
                c = self.conns.pop(pid, None)          # 沒人用：放開印表機
                if c is not None:
                    c.close()
                self.reports[pid] = {"connected": False, "log": list(self.logs.get(pid, []))}
        for pid in [k for k in self.conns if k not in {str(p.get("id")) for p in items}]:
            self.conns.pop(pid).close()
        return float(resp.get("every") or 15)

    def _serve(self, pid: str, p: Dict[str, Any], base: str) -> Dict[str, Any]:
        rep: Dict[str, Any] = {"connected": False}
        c = self.conns.get(pid)
        try:
            if c is None or c.addr[0] != p.get("ip"):
                if c is not None:
                    c.close()
                c = self.conns[pid] = self.client(str(p.get("ip")), logger=self._log(pid))
                c.info = c.connect()                   # type: ignore[attr-defined]
                self.last_list.pop(pid, None)
            rep["info"] = getattr(c, "info", {})
            for cmd in p.get("commands") or []:
                self.results.append(self._run(c, cmd, base, rep))
            st = c.status()
            if st.get("printing"):
                try:
                    st["file"] = c.current_file()
                except PrinterError:
                    pass
            rep["state"] = st
            if time.time() - self.last_list.get(pid, 0) > 120:
                self.files[pid] = c.list_files()
                self.last_list[pid] = time.time()
            rep["files"] = self.files.get(pid, [])
            if not st.get("printing") and not p.get("commands"):
                self._analyze_one(c, pid, p, base)
            rep["connected"] = True
            self.error = ""
        except BusyError as e:
            rep.update(by_other=e.ip, error=str(e))
            self.conns.pop(pid, None)
            if c is not None:
                c.close()
        except (PrinterError, OSError) as e:
            rep["error"] = str(e)
            self.error = str(e)
            self.conns.pop(pid, None)
            if c is not None:
                c.close()
        rep["log"] = list(self.logs.get(pid, []))
        return rep

    def _analyze_one(self, c: P200, pid: str, p: Dict[str, Any], base: str) -> None:
        """0.3.11：印表機閒著時，把一個 Hub 還沒分析過的 G-code 從 SD 卡讀出來送去分析（算層數、高度、時間）。"""
        for name in p.get("analyze") or []:
            key = f"{pid}/{name}"
            if time.time() - self.analyzed.get(key, 0) < 3600:
                continue
            self.analyzed[key] = time.time()
            say = self._log(pid)
            say(f"讀取 {name} 給 Hub 分析層數與時間…")
            try:
                data = c.export(str(name))
            except BusyError:
                raise
            except (PrinterError, OSError) as e:
                say(f"讀不到 {name}：{e}")
                return
            _, token = self.hub()
            req = urllib.request.Request(
                f"{base}/api/printer/{pid}/gcode?name={urllib.parse.quote(str(name))}", data=data, method="PUT",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream",
                         "User-Agent": f"QELApp/{__version__}"})
            try:
                with _NO_PROXY.open(req, timeout=120) as r:
                    d = json.loads(r.read() or b"{}")
                say(f"{name}：{d.get('layers') or 0} 層、高度 {d.get('height') or '?'} mm")
            except (OSError, ValueError) as e:
                say(f"送去分析失敗：{e}")
            return                                 # 一次只讀一個，別佔著印表機太久

    def _run(self, c: P200, cmd: Dict[str, Any], base: str, rep: Dict[str, Any]) -> Dict[str, Any]:
        op, name, cid = str(cmd.get("op")), str(cmd.get("name") or ""), cmd.get("cid")
        try:
            if op == "estop":
                c.estop()
                msg = "已送出緊急停止"
            elif op == "pause":
                msg = c.pause()
            elif op == "resume":
                msg = c.resume()
            elif op == "stop":
                msg = c.stop()
            elif op == "print":
                msg = c.print_file(name)
            elif op == "delete":
                msg = c.delete(name)
                self.last_list.clear()
            elif op == "refresh":
                self.last_list.clear()
                msg = "重新讀取 SD 卡"
            elif op == "upload":
                data = self._download(base, str(cmd.get("fid")))
                rep["sending"] = {"name": name, "pct": 0}
                c.upload(name, data, progress=lambda pct: rep.__setitem__("sending", {"name": name, "pct": pct}))
                rep.pop("sending", None)
                self.last_list.clear()
                msg = f"已送進 SD 卡（{len(data):,} bytes）"
                if cmd.get("print"):
                    msg += "；" + c.print_file(name)
            else:
                return {"cid": cid, "ok": False, "msg": f"不認得的指令 {op}"}
            return {"cid": cid, "ok": "error" not in str(msg).lower(), "msg": str(msg)[:200]}
        except BusyError:
            raise
        except Exception as e:  # noqa: BLE001
            rep.pop("sending", None)
            return {"cid": cid, "ok": False, "msg": str(e)[:200]}

    def _loop(self) -> None:
        self._stop.wait(10)
        while not self._stop.is_set():
            try:
                every = self.once()
            except Exception:  # noqa: BLE001
                log.exception("3D 列印機代連")
                every = 30.0
            self._stop.wait(max(1.0, every))
