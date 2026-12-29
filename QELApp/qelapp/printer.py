"""0.3.8：3D 列印機代連（328 的 P200）；0.3.13：遠端操作與攝影機。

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

0.3.13 起可以遠端操作（一般 G-code，印表機沒在列印時才能移動）::

    G28               歸零（delta 三軸一起回到頂端）
    G90 / G1 X Y Z F  移動：一律換算成絕對座標再送，逾時重送也不會多走，而且每次都檢查範圍
    G92 E0 / G1 E F   進料、退料（噴頭要夠熱）
    M104 / M140 S     噴頭、熱床目標溫度；M106 S 風扇；M220 / M221 S 列印速度、出料比例；M84 放開馬達

安全限制在這裡（代連電腦）檢查，因為只有這裡拿得到「當下」的狀態；Hub 只先擋掉數字離譜的。

0.3.14：SD 卡的資料夾::

    M20 '<資料夾>'    列出資料夾裡的檔。公開的 ChiTu 資料只有不帶參數的 M20，所以第一次打開時照 DIR_STYLES 一種一種試，
                      回的清單跟最上層不一樣才算成功，之後都用那一種；資料夾裡的檔用「資料夾/檔名」列印、刪除、讀出

檔名的編碼不看 M4001 回報的（P200 沒回報，當成 GBK 會把 UTF-8 名稱變亂碼），看名稱本身；
送指令時用印表機當初回的原始位元組，看得到的檔就印得到、刪得掉。
"""
from __future__ import annotations

import json
import logging
import math
import re
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from . import __version__

log = logging.getLogger("qelapp.printer")
PORT = 3000
CHUNK = 256 * 5
# Hub 用這個知道這台桌面版會做哪些事（舊版沒回報 → 網頁把按鈕關掉並提示更新）
CAPS = ("home", "jog", "extrude", "temp", "fan", "speed", "flow", "motors_off", "gcode", "cancel_upload", "camera", "open_dir")
# 列出資料夾的寫法：（引號、路徑前面、路徑後面）。都是唯讀的 M20，試錯了也只是回錯誤或最上層的清單
DIR_STYLES = tuple((q, pre, end) for pre, end in (("", ""), ("/", ""), (":", ""), (":/", ""), ("", "/"), ("/", "/"))
                   for q in ("'", ""))
DIRS_KEEP = 8                     # 每台印表機記住最近打開的幾個資料夾
# P200 規格：成型 Ø200 × 200 mm（關門）、噴頭最高 270°C、熱床最高 100°C
R_MAX, Z_MAX = 100.0, 200.0
NOZZLE_MAX, BED_MAX = 270, 100
TOP_CLEAR = 40.0                  # delta 靠近頂端時水平移動會撞到滑軌頂端：離頂端這麼遠才能離開中心
EXTRUDE_MIN = 170                 # 噴頭低於這個溫度不能進退料
EXTRUDE_MAX_MM = 50.0
FRAME_MAX = 2 * 1024 * 1024
_QUERY = re.compile(r"^(M27|M105|M114|M115|M119|M400[0-6])$")
_LIVE_OK = re.compile(r"^(M104|M140|M106|M107|M220|M221)\b")
# 傳檔用的指令會打亂通訊；M8xxx 會改韌體設定
_FORBID = re.compile(r"^(M2[0-3]|M2[89]|M30|M300[01]|M60[34]\d|M8\d{3})\b")
_BAD = re.compile(r"error|\bcan(?:not|n?'t)\b|fail|not found|no such", re.I)        # 印表機的回覆裡有這些就是沒做到
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class PrinterError(RuntimeError):
    pass


class BusyError(PrinterError):
    """印表機被別台裝置連著。"""

    def __init__(self, ip: str) -> None:
        super().__init__(f"印表機被 {ip} 連著")
        self.ip = ip


class Aborted(PrinterError):
    """等待中被緊急停止或取消打斷。"""


def at_top(z: Any) -> bool:
    """歸零後 delta 會停在頂端（P200 實機回報約 255 mm，比成型高度 200 mm 高）。"""
    return isinstance(z, (int, float)) and Z_MAX * 0.75 <= z <= Z_MAX * 1.5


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
             elapsed_min=int(int(t.group(1)) / 60) if t else 0,
             # 0.3.13：有檔案在印（含剛開始加熱、還沒有進度的時候）→ 不能移動
             active=bool(total and done < total))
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


class Card:
    """SD 卡上名稱的原始位元組、能打開資料夾的寫法。連線會斷會重連，這些要留著，所以跟連線分開放。"""

    def __init__(self) -> None:
        self.raw: Dict[str, bytes] = {}
        self.utf8 = False                                      # 看過 UTF-8 的中文名稱 → 新檔名也用 UTF-8
        self.style: Optional[Tuple[str, str, str]] = None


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
        self.card = Card()
        self.probe: List[str] = []             # 最近一次打開資料夾：試了什麼、印表機回什麼

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _enc(self, text: str) -> bytes:
        try:
            return text.encode("utf-8" if self.card.utf8 else self.encoding)
        except (LookupError, UnicodeEncodeError):
            return text.encode("utf-8", "replace")

    def _dec(self, b: bytes) -> str:
        """先試 UTF-8：UTF-8 的中文常常也是「合法」的 GBK，先用 GBK 解會變亂碼；反過來幾乎不會。"""
        for enc in ("utf-8", self.encoding, "gbk", "big5"):
            try:
                return b.decode(enc)
            except (LookupError, UnicodeDecodeError):
                continue
        return b.decode("latin-1")

    def _path(self, name: str) -> bytes:
        """檔名或「資料夾/檔名」→ 送給印表機的位元組：清單上看過的用原始位元組。"""
        return b"/".join(self.card.raw.get(x) or self._enc(x) for x in name.split("/"))

    def _file_cmd(self, before: str, name: str, after: str = "") -> bytes:
        prefix = self.card.style[1] if self.card.style and "/" in name else ""
        return (before + prefix).encode() + self._path(name) + after.encode()

    def _drain(self) -> None:
        self.sock.settimeout(0.05)
        try:
            while True:
                self.sock.recvfrom(4096)
        except OSError:
            pass
        finally:
            self.sock.settimeout(self.timeout)

    def send(self, cmd: Union[str, bytes]) -> None:
        data = cmd if isinstance(cmd, bytes) else self._enc(cmd)
        self.sock.sendto(data, self.addr)
        self.logger("-> " + self._dec(data))

    def recv(self, timeout: Optional[float] = None) -> str:
        return self._dec(self._recv(timeout)).strip()

    def _recv(self, timeout: Optional[float] = None) -> bytes:
        self.sock.settimeout(timeout or self.timeout)
        try:
            data, _ = self.sock.recvfrom(4096)
        except socket.timeout:
            raise PrinterError("印表機沒有回應（逾時）") from None
        finally:
            self.sock.settimeout(self.timeout)
        self.logger("<- " + self._dec(data).strip()[:200])
        return data

    def ask(self, cmd: Union[str, bytes], retries: int = 2, timeout: Optional[float] = None, expect: str = "",
            tick: Optional[Callable[[], bool]] = None) -> str:
        """送一個指令、等一個回覆。expect：不符合的回覆（前一個指令遲到的 ok）跳過；
        tick：等很久的指令每秒問一次要不要中斷。"""
        with self.lock:
            last: Optional[Exception] = None
            for _ in range(retries + 1):
                self._drain()
                self.send(cmd)
                deadline = time.monotonic() + (timeout or self.timeout)
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        last = PrinterError("印表機沒有回應（逾時）")
                        break
                    try:
                        r = self.recv(min(left, 1.0) if tick else left)
                    except PrinterError as e:
                        last = e
                        if tick and tick():
                            raise Aborted("被中斷") from None
                        continue
                    m = re.search(r"connected by IP:\s*([\d.]+)", r)
                    if m:
                        raise BusyError(m.group(1))
                    if expect and not re.search(expect, r):
                        continue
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
        return parse_status(self.ask("M4000", expect=r"\b(?:B|E1):"))

    def current_file(self) -> str:
        r = self.ask("M4006")
        parts = r.split("'")
        return parts[1] if len(parts) >= 3 else ""

    @staticmethod
    def _row(line: bytes) -> Optional[Tuple[bytes, int]]:
        """清單的一行「<名稱> <大小>」；不是的話回 None。"""
        name, _, size = line.strip(b" \t\r\n\0").rpartition(b" ")
        name = name.strip()
        if not name or not size.isdigit() or re.fullmatch(rb"ok(?: [A-Z]:.*)?|error[^.]*", name, re.I):
            return None
        return name, int(size)

    def _entries(self, rows: Dict[bytes, int], inside: bool = False) -> List[Dict[str, Any]]:
        """原始清單 → [{name, size, dir?}]，順便記住每個名稱的原始位元組。inside：資料夾裡的只留最後一段名稱。"""
        out: Dict[str, Dict[str, Any]] = {}
        for raw, size in rows.items():
            folder = raw.endswith(b"/")
            raw = raw.rstrip(b"/")
            if inside:
                raw = raw.rsplit(b"/", 1)[-1]
            name = self._dec(raw).strip()
            if name in ("", ".", ".."):
                continue
            if any(b > 127 for b in raw):
                try:
                    raw.decode("utf-8")
                    self.card.utf8 = True
                except UnicodeDecodeError:
                    pass
            self.card.raw[name] = raw
            out[name] = {"name": name, "size": size, **({"dir": True} if folder else {})}
        return [out[n] for n in sorted(out)]

    def list_files(self) -> List[Dict[str, Any]]:
        """M20：一行一個檔（可能分好幾個封包），最後 ok L:<幾個>。"""
        with self.lock:
            self._drain()
            self.send("M20")
            files: Dict[bytes, int] = {}
            expect = None
            deadline = time.time() + 15
            while time.time() < deadline:
                try:
                    msg = self._recv(timeout=3)
                except PrinterError:
                    if expect is not None and len(files) >= expect:
                        break
                    self.send("M20")
                    continue
                for line in msg.splitlines():
                    m = re.match(rb"\s*ok L:\s*(\d+)", line)
                    row = self._row(line)
                    if m:
                        expect = int(m.group(1))
                    elif row:
                        files[row[0]] = row[1]
                if expect is not None and len(files) >= expect:
                    break
            return self._entries(files)

    dir_wait = 1.5                             # 列資料夾時，這麼久沒有下一個封包就當作回完了

    def _ask_dir(self, cmd: bytes, tick: Optional[Callable[[], bool]]) -> Tuple[Optional[Dict[bytes, int]], str, bool]:
        """送一次 M20，回（清單，印表機怎麼回的，清單完不完整）；回的不是清單就是（None，…）。
        UDP 會掉封包：完全沒回應、或項目比印表機說的少，就再問一次補上。"""
        said = "沒有回應"
        rows: Dict[bytes, int] = {}
        expect: Optional[int] = None
        for _ in range(2):
            if tick and tick():
                raise Aborted("被中斷")
            self._drain()
            self.send(cmd)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and (expect is None or len(rows) < expect):
                try:
                    msg = self._recv(timeout=self.dir_wait)
                except PrinterError:
                    break
                text = self._dec(msg).strip()
                m = re.search(r"connected by IP:\s*([\d.]+)", text)
                if m:
                    raise BusyError(m.group(1))
                if said == "沒有回應":
                    said = text[:60] or "空白"
                for line in msg.splitlines():
                    m2, row = re.match(rb"\s*ok L:\s*(\d+)", line), self._row(line)
                    if m2:
                        expect = int(m2.group(1))
                    elif row:
                        rows[row[0]] = row[1]
                    elif re.match(rb"\s*error", line, re.I) and not rows:
                        return None, text[:60], True
            if expect is not None and len(rows) >= expect:
                return rows, f"{len(rows)} 個項目", True
            if said != "沒有回應" and expect is None and not rows:
                return None, said, True                    # 回了別的東西，不是清單
        if expect is None and not rows:
            return None, said, False
        return rows, f"{len(rows)} 個項目（印表機說有 {'?' if expect is None else expect} 個）", False

    def list_dir(self, path: str, tick: Optional[Callable[[], bool]] = None) -> List[Dict[str, Any]]:
        """列出一個資料夾。還不知道韌體收哪種寫法就一種一種試（見 DIR_STYLES）。"""
        with self.lock:
            self.probe = []
            known, empty = self.card.style, False
            top: Dict[bytes, int] = {}
            if known is None:
                got, said, _ = self._ask_dir(b"M20", tick)
                if not got:
                    raise PrinterError(f"讀不到 SD 卡最上層（{said}），請再試一次")
                top = got
                self._entries(top)                 # 先記住名稱的原始位元組，路徑才會送對
            for style in (known,) if known else DIR_STYLES:
                q, pre, end = style
                cmd = f"M20 {q}{pre}".encode() + self._path(path) + f"{end}{q}".encode()
                rows, said, full = self._ask_dir(cmd, tick)
                # 不理會參數的韌體會回最上層的清單；可能剛好掉了一兩行，所以不只比「完全一樣」
                same = bool(top and rows) and (rows.keys() == top.keys() or (
                    len(rows.keys() & top.keys()) * 2 > len(rows) and (not full or self._path(path) in rows)))
                self.probe.append(f"{self._dec(cmd)}：{'跟最上層一樣' if same else said}")
                if rows is None or same:
                    continue
                if not rows and known is None:
                    empty = True                   # 可能真的是空的，也可能是看不懂：繼續試
                    continue
                self.card.style = style
                return self._entries(rows, inside=True)
            if known:
                raise PrinterError(f"印表機沒有列出這個資料夾（{said}）")
            raise PrinterError("印表機說這個資料夾是空的；如果裡面有檔，就是韌體不支援從網路讀資料夾" if empty else
                               "這台印表機的韌體沒有回傳資料夾內容")

    def upload(self, name: str, data: bytes, progress: Callable[[float], None] = lambda p: None,
               cancel: Callable[[], bool] = lambda: False) -> None:
        with self.lock:
            self._drain()
            self.send(self._file_cmd("M28 ", name))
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
                self.send(self._file_cmd("M30 ", name))
                raise

    def export(self, name: str, limit: int = 40 * 1024 * 1024, cancel: Callable[[], bool] = lambda: False) -> bytes:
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
            self.send(self._file_cmd("M6032 '", name, "'"))
            buf = bytearray()
            ask_next, misses = True, 0
            try:
                while True:
                    if cancel():
                        raise Aborted("有人要操作印表機，先不讀")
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
        return self.ask(self._file_cmd("M6030 '", name, "'"))

    def pause(self) -> str:
        return self.ask("M25")

    def resume(self) -> str:
        return self.ask("M24")

    def stop(self) -> str:
        return self.ask("M33")

    def delete(self, name: str) -> str:
        return self.ask(self._file_cmd("M30 ", name))

    def estop(self) -> None:
        with self.lock:
            self.send("M112")                      # 不等回覆

    # ---- 0.3.13 遠端操作 -------------------------------------------------------------------------
    def home(self, tick: Optional[Callable[[], bool]] = None, timeout: float = 60.0) -> Dict[str, Any]:
        """G28，等到噴頭停在頂端。有的韌體馬上回 ok、有的做完才回，歸零中也可能不回答或還回報舊位置，都要等到底。
        回傳最後的狀態（等到最後都不在頂端，也交給呼叫的人判斷）。"""
        t0 = time.monotonic()
        try:
            self.ask("G28", retries=0, timeout=timeout, tick=tick)
        except (Aborted, BusyError):
            raise
        except PrinterError:
            pass                                    # 沒回 ok：下面看位置
        prev: Any = None
        st: Dict[str, Any] = {}
        while time.monotonic() - t0 < timeout + 30:
            if tick and tick():
                raise Aborted("被中斷")
            try:
                st = self.status()
            except BusyError:
                raise
            except PrinterError:
                prev = None                             # 歸零中不回答：繼續等
                continue
            pos = (st.get("x"), st.get("y"), st.get("z"))
            if pos == prev and at_top(st.get("z")) and time.monotonic() - t0 >= self.settle:
                return st
            if pos == prev and time.monotonic() - t0 >= timeout:
                return st                               # 停很久了，但不在頂端
            prev = pos
            time.sleep(self.settle / 3)
        raise PrinterError("歸零太久沒完成，請到印表機旁邊看一下")

    settle = 3.0

    def move_to(self, x: float, y: float, z: float, feed: int, tick: Optional[Callable[[], bool]] = None) -> str:
        self.ask("G90")
        return self.ask(f"G1 X{x:.2f} Y{y:.2f} Z{z:.2f} F{feed}", retries=0, timeout=20, tick=tick)

    def extrude(self, mm: float, tick: Optional[Callable[[], bool]] = None) -> str:
        self.ask("G90")
        self.ask("G92 E0")
        try:
            return self.ask(f"G1 E{mm:.1f} F300", retries=0, timeout=25, tick=tick)
        finally:
            self.ask("G92 E0")


class Motion:
    """這次連線期間知道的位置：歸零過沒有、頂端多高、最後要它去哪裡。"""

    def __init__(self) -> None:
        self.homed = False
        self.top = Z_MAX
        self.target: Optional[Tuple[float, float, float]] = None
        self.t = 0.0

    def forget(self, homed: bool = False) -> None:
        self.homed = self.homed and homed
        self.target = None

    def base(self, st: Dict[str, Any], now: float) -> Tuple[float, float, float]:
        """連續按的時候印表機回報的位置還沒跟上，用剛送出的目標；隔久了就以印表機回報的為準。"""
        if self.target is not None and now - self.t < 15:
            return self.target
        if any(not isinstance(st.get(k), (int, float)) for k in "xyz"):
            raise PrinterError("印表機沒有回報目前位置，不能移動")
        return float(st["x"]), float(st["y"]), float(st["z"])

    def plan(self, st: Dict[str, Any], cmd: Dict[str, Any], now: float) -> Tuple[float, float, float]:
        """算出要去的絕對座標；超出範圍就說明原因，不送。"""
        if not self.homed:
            raise PrinterError("請先按「歸零」：剛連上時不確定噴頭實際位置")
        cur = self.base(st, now)
        out = []
        for i, k in enumerate("xyz"):
            v = cmd.get(k)
            if v is None:
                out.append(cur[i])
                continue
            v = float(v)
            if not math.isfinite(v):
                raise PrinterError("移動距離不對")
            out.append(v if cmd.get("abs") else cur[i] + v)
        x, y, z = out
        r = math.hypot(x, y)
        if r > R_MAX + 0.01:
            raise PrinterError(f"會超出成型範圍（離中心 {r:.0f} mm，最多 {R_MAX:.0f} mm）")
        if z < 0:
            raise PrinterError(f"會撞到熱床（Z 會到 {z:.1f} mm）")
        if z > self.top + 0.01:
            raise PrinterError(f"已經到頂端了（最高 {self.top:.0f} mm）")
        if r > 0.5 and z > self.top - TOP_CLEAR:
            raise PrinterError(f"離頂端太近不能離開中心，請先把 Z 降到 {self.top - TOP_CLEAR:.0f} mm 以下"
                               if math.hypot(cur[0], cur[1]) <= 0.5 else "要再往上請先回中心")
        return x, y, z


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
        self.cards: Dict[str, Card] = {}
        self.dirs: Dict[str, Dict[str, Dict[str, Any]]] = {}        # pid → 資料夾 → {t, files, error, probe}
        self.no_dir_read: Dict[str, float] = {}                     # 讀不出資料夾裡的檔：先別一直試
        self.mine: List[str] = []
        self.analyzed: Dict[str, float] = {}
        self.motion: Dict[str, Motion] = {}
        self.paused: Dict[str, Tuple[float, Optional[int]]] = {}    # 印表機不回報暫停：自己記（時間, 停下來時的進度）
        self.last_state: Dict[str, Dict[str, Any]] = {}
        self.cams: Dict[str, Tuple[str, str]] = {}                  # pid → (快照網址, Hub)
        self.cam_error: Dict[str, str] = {}
        self._cam_thread: Optional[threading.Thread] = None
        self._pulse_t = 0.0
        self._pending: List[Dict[str, Any]] = []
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
        body = {"host": self.host, "ips": self._ips(), "caps": CAPS, "printers": self.reports, "results": self.results}
        resp = self._call(body)
        if resp is None:
            self.cams = {}
            return 60.0
        self.results = []
        self.reports = {}
        items = resp.get("printers") or []
        self.mine = [str(p.get("name") or p.get("id")) for p in items]
        self.cams = {str(p.get("id")): (str(p["camera"]), resp["_base"]) for p in items if p.get("camera")}
        if self.cams and self._cam_thread is None:
            self._cam_thread = threading.Thread(target=self._cam_loop, name="qel-printer-cam", daemon=True)
            self._cam_thread.start()
        for p in items:
            pid = str(p.get("id"))
            if p.get("want"):
                self.reports[pid] = self._serve(pid, p, resp["_base"])
            else:
                c = self.conns.pop(pid, None)          # 沒人用：放開印表機
                if c is not None:
                    c.close()
                self.motion.pop(pid, None)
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
                c.card = self.cards.setdefault(pid, Card())
                self.motion[pid] = Motion()            # 重新連上：中間可能關過機，位置不算數
                c.info = c.connect()                   # type: ignore[attr-defined]
                self.last_list.pop(pid, None)
            rep["info"] = getattr(c, "info", {})
            rep["log"] = list(self.logs.get(pid, []))
            rep["state"], rep["files"] = self.last_state.get(pid), self.files.get(pid, [])
            rep["dirs"] = self.dirs.setdefault(pid, {})
            self._pending = []
            for cmd in p.get("commands") or []:
                self.results.append(self._run(c, cmd, base, rep, pid))
                stop = [x for x in self._pending if x.get("op") == "estop"]
                if stop:                               # 做到一半有人按緊急停止：馬上做，剩下的都不做
                    self.results += [self._run(c, x, base, rep, pid) for x in stop]
                    break
            st = self._track(pid, c.status())
            if st.get("printing"):
                try:
                    st["file"] = c.current_file()
                except PrinterError:
                    pass
            rep["state"] = self.last_state[pid] = st
            if time.time() - self.last_list.get(pid, 0) > 120:
                self.files[pid] = c.list_files()
                self.last_list[pid] = time.time()
                tops = {f["name"] for f in self.files[pid]}
                for d in [d for d in self.dirs[pid] if d.split("/")[0] not in tops]:      # 換了一張卡、資料夾不見了
                    del self.dirs[pid][d]
            rep["files"] = self.files.get(pid, [])
            if not st.get("printing") and not st.get("active") and not p.get("commands"):
                self._analyze_one(c, pid, p, base)
            rep["connected"] = True
            self.error = ""
        except BusyError as e:
            rep.update(by_other=e.ip, error=str(e))
            self.conns.pop(pid, None)
            self.motion.pop(pid, None)
            if c is not None:
                c.close()
        except (PrinterError, OSError) as e:
            rep["error"] = str(e)
            self.error = str(e)
            self.conns.pop(pid, None)
            self.motion.pop(pid, None)
            if c is not None:
                c.close()
        if self.cam_error.get(pid):
            rep["cam_error"] = self.cam_error[pid]
        rep["log"] = list(self.logs.get(pid, []))
        return rep

    def _track(self, pid: str, st: Dict[str, Any]) -> Dict[str, Any]:
        """補上印表機不回報的：暫停了沒、歸零過沒、最高可以到哪。"""
        p = self.paused.get(pid)
        if p is not None:
            done = int(st.get("done") or 0)
            if not st.get("active"):
                self.paused.pop(pid, None)
            elif p[1] is None:
                if time.time() - p[0] > 20:            # 先讓印表機把緩衝裡的動作做完
                    self.paused[pid] = (p[0], done)
            elif done > p[1]:                          # 進度又往前 → 有人在面板上按了繼續
                self.paused.pop(pid, None)
        st["paused"] = pid in self.paused
        mo = self.motion.get(pid)
        st["homed"] = bool(mo and mo.homed)
        if mo and mo.homed:
            st["top"] = mo.top
        return st

    def _pulse(self, pid: str, base: str, rep: Dict[str, Any]) -> List[Dict[str, Any]]:
        """做很久的事（送檔、歸零、讀檔）的中間：每 2 秒把進度告訴 Hub，順便看有沒有緊急停止或取消。"""
        if time.monotonic() - self._pulse_t >= 2:
            self._pulse_t = time.monotonic()
            sent = list(self.results)
            body = {"host": self.host, "ips": [], "caps": CAPS, "results": sent,
                    "printers": {pid: dict(rep, connected=True, log=list(self.logs.get(pid, [])))}}
            try:
                resp = self._call(body)
            except Exception:  # noqa: BLE001
                resp = None
            if resp is not None:
                del self.results[:len(sent)]           # 就地刪：外面的迴圈正要往同一個清單加
                mine = [x for x in resp.get("printers") or [] if str(x.get("id")) == pid]
                self._pending = list(mine[0].get("commands") or []) if mine else []
        return self._pending

    # ---- 攝影機 ----------------------------------------------------------------------------------
    def _grab(self, url: str) -> bytes:
        """拿一張 JPEG：快照網址直接就是一張；MJPEG 串流就讀到第一張完整的為止。"""
        if not url.lower().startswith(("http://", "https://")):
            raise ValueError("攝影機網址要是 http:// 或 https://")
        with _NO_PROXY.open(urllib.request.Request(url, headers={"User-Agent": "QELApp"}), timeout=5) as r:
            buf = b""
            t0 = time.monotonic()
            while len(buf) < FRAME_MAX and time.monotonic() - t0 < 8:
                part = r.read1(65536)
                if not part:
                    break
                buf += part
                a = buf.find(b"\xff\xd8\xff")
                if a >= 0 and "multipart" in (r.headers.get("Content-Type") or ""):
                    b = buf.find(b"\xff\xd9", a)
                    if b > 0:
                        return buf[a:b + 2]
        if not buf.startswith(b"\xff\xd8\xff"):
            raise ValueError("攝影機回的不是 JPEG 圖")
        return buf

    def _cam_loop(self) -> None:
        while not self._stop.is_set():
            for pid, (url, base) in list(self.cams.items()):
                try:
                    data = self._grab(url)
                    _, token = self.hub()
                    req = urllib.request.Request(f"{base}/api/printer/{pid}/frame", data=data, method="PUT",
                                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg"})
                    with _NO_PROXY.open(req, timeout=10):
                        pass
                    self.cam_error.pop(pid, None)
                except Exception as e:  # noqa: BLE001
                    self.cam_error[pid] = str(e)[:150] or type(e).__name__
            self._stop.wait(1.5)

    def _analyze_one(self, c: P200, pid: str, p: Dict[str, Any], base: str) -> None:
        """0.3.11：印表機閒著時，把一個 Hub 還沒分析過的 G-code 從 SD 卡讀出來送去分析（算層數、高度、時間）。"""
        for name in p.get("analyze") or []:
            if "/" in name and time.time() - self.no_dir_read.get(pid, 0) < 3600:
                continue
            key = f"{pid}/{name}"
            if time.time() - self.analyzed.get(key, 0) < 3600:
                continue
            self.analyzed[key] = time.time()
            say = self._log(pid)
            say(f"讀取 {name} 給 Hub 分析層數與時間…")
            try:
                data = c.export(str(name), cancel=lambda: bool(self._pulse(pid, base, {
                    "info": getattr(c, "info", {}), "state": self.last_state.get(pid), "files": self.files.get(pid, []),
                    "dirs": self.dirs.get(pid, {})})))
            except BusyError:
                raise
            except Aborted as e:
                self.analyzed.pop(key, None)           # 等一下閒著再讀
                say(f"{name}：{e}")
                return
            except (PrinterError, OSError) as e:
                if "/" in name:
                    self.no_dir_read[pid] = time.time()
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

    def _run(self, c: P200, cmd: Dict[str, Any], base: str, rep: Dict[str, Any], pid: str = "") -> Dict[str, Any]:
        op, name, cid = str(cmd.get("op")), str(cmd.get("name") or ""), cmd.get("cid")

        def halt(*ops: str) -> bool:
            return any(x.get("op") in ops and x.get("cid") != cid for x in self._pulse(pid, base, rep))
        try:
            msg = self._do(c, op, name, cmd, base, rep, pid, halt)
            return {"cid": cid, "ok": not _BAD.search(str(msg)), "msg": str(msg)[:200]}
        except BusyError:
            raise
        except Exception as e:  # noqa: BLE001
            return {"cid": cid, "ok": False, "msg": str(e)[:200]}
        finally:
            rep.pop("sending", None)

    @staticmethod
    def _idle(c: P200, what: str) -> Dict[str, Any]:
        st = c.status()
        if st.get("active"):
            raise PrinterError(f"正在列印，不能{what}")
        return st

    def _open_dir(self, c: P200, pid: str, path: str, tick: Optional[Callable[[], bool]] = None) -> int:
        """讀一個資料夾並記下來（失敗也記：網頁要說明原因）。"""
        dirs = self.dirs.setdefault(pid, {})
        files: List[Dict[str, Any]] = []
        failed: Optional[PrinterError] = None
        try:
            files = c.list_dir(path, tick=tick)
        except (BusyError, Aborted):
            raise
        except PrinterError as e:
            failed = e
        dirs.pop(path, None)
        dirs[path] = {"t": time.time(), "files": files, "error": str(failed or ""), "probe": list(c.probe)}
        for old in list(dirs)[:-DIRS_KEEP]:
            del dirs[old]
        if failed:
            raise failed
        return len(files)

    def _only_one(self, pid: str, name: str, what: str) -> None:
        """資料夾裡的檔跟最上層同名：韌體如果不理會資料夾那一段，就會動到最上層那個，所以不做。"""
        base = name.rpartition("/")[2].lower()
        if "/" in name and any(str(f["name"]).lower() == base for f in self.files.get(pid, [])):
            raise PrinterError(f"最上層也有同名的檔，怕{what}錯，請先把其中一個改名")

    def _do(self, c: P200, op: str, name: str, cmd: Dict[str, Any], base: str, rep: Dict[str, Any], pid: str,
            halt: Callable[..., bool]) -> str:
        mo = self.motion.setdefault(pid, Motion())

        def stopped() -> bool:
            return halt("estop")

        def val(lo: float, hi: float, key: str = "value") -> int:
            v = float(cmd.get(key))                    # type: ignore[arg-type]
            if not lo <= v <= hi:                      # NaN 也會在這裡被擋
                raise PrinterError(f"數值要在 {lo:g} 到 {hi:g} 之間")
            return int(round(v))
        if op == "estop":
            c.estop()
            mo.forget()
            self.paused.pop(pid, None)
            return "已送出緊急停止"
        if op == "pause":
            msg = c.pause()
            if "error" not in msg.lower():
                self.paused[pid] = (time.time(), None)
            return msg
        if op in ("resume", "stop"):
            msg = c.resume() if op == "resume" else c.stop()
            if "error" not in msg.lower():
                self.paused.pop(pid, None)
            mo.forget(homed=True)
            return msg
        if op == "print":
            self._idle(c, "再開始另一個檔")
            self._only_one(pid, name, "印")
            self.paused.pop(pid, None)
            mo.forget(homed=True)
            return c.print_file(name)
        if op == "delete":
            if c.status().get("active") and c.current_file().rpartition("/")[2] == name.rpartition("/")[2]:
                raise PrinterError("這個檔正在印，不能刪")        # 印表機可能只回報檔名、不含資料夾
            self._only_one(pid, name, "刪")
            msg = c.delete(name)
            self.last_list.clear()
            if "/" in name:
                try:
                    self._open_dir(c, pid, name.rpartition("/")[0], stopped)
                except (BusyError, Aborted):
                    raise
                except PrinterError:
                    pass                               # 刪除的結果比較重要；清單的錯誤網頁看得到
            return msg
        if op == "refresh":
            self.last_list.clear()
            return "重新讀取 SD 卡"
        if op == "open_dir":
            if c.card.style is None:                   # 要試好幾種寫法，不要在列印中試
                self._idle(c, "第一次打開資料夾")
            return f"{self._open_dir(c, pid, name, stopped)} 個項目"
        if op == "cancel_upload":
            return "已取消送檔"
        if op == "upload":
            self._idle(c, "送檔")
            data = self._download(base, str(cmd.get("fid")))
            rep["sending"] = {"name": name, "pct": 0}
            c.upload(name, data, progress=lambda pct: rep.__setitem__("sending", {"name": name, "pct": round(pct, 1)}),
                     cancel=lambda: halt("estop", "cancel_upload"))
            rep.pop("sending", None)
            self.last_list.clear()
            msg = f"已送進 SD 卡（{len(data):,} bytes）"
            if cmd.get("print"):
                if halt("estop", "cancel_upload"):
                    raise Aborted(msg + "；沒有開始列印（被取消）")
                mo.forget(homed=True)
                msg += "；" + c.print_file(name)
            return msg
        # ---- 0.3.13 遠端操作
        if op == "home":
            self._idle(c, "歸零")
            mo.forget()
            z = c.home(tick=stopped).get("z")
            if not at_top(z):
                raise PrinterError(f"歸零後印表機回報 Z = {z}，不像在頂端；為了安全先不開放移動")
            mo.homed, mo.top = True, float(z)
            return f"已歸零（Z {z:g} mm）"
        if op == "jog":
            st = self._idle(c, "移動")
            now = time.time()
            x, y, z = mo.plan(st, cmd, now)
            mo.target, mo.t = (x, y, z), now
            only_z = cmd.get("x") is None and cmd.get("y") is None
            msg = c.move_to(x, y, z, 1800 if only_z else 3000, tick=stopped)
            return f"移到 X{x:g} Y{y:g} Z{z:g}" if "error" not in msg.lower() else msg
        if op == "extrude":
            st = self._idle(c, "進退料")
            mm = float(cmd.get("mm"))                  # type: ignore[arg-type]
            if not 0 < abs(mm) <= EXTRUDE_MAX_MM:
                raise PrinterError(f"一次最多 {EXTRUDE_MAX_MM:g} mm")
            if (st.get("nozzle") or 0) < EXTRUDE_MIN:
                raise PrinterError(f"噴頭要先加熱到 {EXTRUDE_MIN}°C 以上（現在 {st.get('nozzle', '?')}°C）")
            msg = c.extrude(mm, tick=stopped)
            return f"{'進料' if mm > 0 else '退料'} {abs(mm):g} mm" if "error" not in msg.lower() else msg
        if op == "temp":
            done = []
            if cmd.get("nozzle") is not None:
                v = val(0, NOZZLE_MAX, "nozzle")
                done.append((f"M104 S{v}", f"噴頭 {v}°C"))
            if cmd.get("bed") is not None:
                v = val(0, BED_MAX, "bed")
                done.append((f"M140 S{v}", f"熱床 {v}°C"))
            for g, _ in done:
                r = c.ask(g)
                if "error" in r.lower():
                    return r
            return "目標溫度：" + "、".join(t for _, t in done)
        if op == "fan":
            v = val(0, 100)
            r = c.ask(f"M106 S{round(v * 255 / 100)}")
            return f"風扇 {v}%" if "error" not in r.lower() else r
        if op in ("speed", "flow"):
            v = val(10, 300) if op == "speed" else val(50, 150)
            r = c.ask(f"{'M220' if op == 'speed' else 'M221'} S{v}")
            return f"{'列印速度' if op == 'speed' else '出料'} {v}%" if "error" not in r.lower() else r
        if op == "motors_off":
            self._idle(c, "放開馬達")
            mo.forget()
            return c.ask("M84")
        if op == "gcode":
            line = str(cmd.get("line") or "").strip().upper()
            if not re.fullmatch(r"[GMT]\d{1,5}(?: [A-Z]-?[\d.]*)*", line) or _FORBID.match(line):
                raise PrinterError("這個指令不能從這裡送")
            if not _QUERY.match(line):
                if not _LIVE_OK.match(line):
                    self._idle(c, "送這個指令")
                    mo.forget()                        # 可能改了座標：要重新歸零才能用移動按鈕
            return c.ask(line, retries=0, timeout=20, tick=stopped)
        raise PrinterError(f"不認得的指令 {op}")

    def _loop(self) -> None:
        self._stop.wait(10)
        while not self._stop.is_set():
            try:
                every = self.once()
            except Exception:  # noqa: BLE001
                log.exception("3D 列印機代連")
                every = 30.0
            self._stop.wait(max(1.0, every))
