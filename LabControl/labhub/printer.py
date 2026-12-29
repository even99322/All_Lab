"""1.0.68：3D 列印機（328 的 P200）——從平台看狀態、SD 卡、送檔列印。

P200 一次只讓一台裝置連線（Wi-Fi，UDP 3000），所以平台由「代連電腦」（328 一台開著桌面版的電腦）統一連印表機，
大家透過 Hub 排隊：同一時間只有一個人拿到「使用權」能送檔、開始 / 暫停 / 停止；其他人看得到狀態與誰在用。
沒有人在看、沒有人拿使用權、沒有待做的指令時，代連電腦會放開印表機，原本的 PingWifi 照樣可以連。

    GET  /printer                          → 網頁「3D 列印」
    GET  /api/printer                      → 每台印表機的狀態、SD 卡、誰有使用權、指令紀錄（有人在看 → 代連電腦連上）
    PUT  /api/printer/config               {printers: [{id?, name, ip, bridge}]}（站長；bridge = 代連電腦的電腦名稱或 IP）
    POST /api/printer/<id>/lease           {take: true|false, force?}（拿 / 放使用權；站長 force 可以搶）
    POST /api/printer/<id>/cmd             {op: refresh|print|pause|resume|stop|delete|estop, name?}
                                           （estop 緊急停止誰都可以按；其他要有使用權）
                                           1.0.83 遠端操作（代連電腦要桌面版 0.3.13）：home、jog {x?,y?,z?,abs?}、extrude {mm}、
                                           temp {nozzle?,bed?}、fan / speed / flow {value}、motors_off、cancel_upload、
                                           gcode {line}（站長）
                                           1.0.84：open_dir {name}（列出 SD 卡的資料夾，桌面版 0.3.14）；
                                           print、delete 的 name 可以是「資料夾/檔名」
    PUT  /api/printer/<id>/frame           代連電腦送攝影機畫面（JPEG，只留最新一張在記憶體）
    GET  /api/printer/<id>/frame           最新的攝影機畫面
    GET  /api/printer/<id>/thumb?name=     切片軟體放在 G-code 裡的預覽圖
    PUT  /api/printer/<id>/upload?name=&print=1   body = 檔案（要有使用權；代連電腦下載後送進 SD 卡）
    POST /api/printer/bridge               代連電腦（桌面版，登入的帳號）回報狀態、拿指令
    GET  /api/printer/file/<fid>           代連電腦下載要送的檔
    PUT  /api/printer/<id>/gcode?name=     代連電腦把 SD 卡上的 G-code 讀出來送來分析（1.0.81）
"""
from __future__ import annotations

import base64
import json
import math
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__, gcodeinfo
from .server import Handler, HubHTTPError, route

WANT_S = 90.0                 # 有人開著網頁：這段時間內代連電腦保持連線
LEASE_IDLE_S = 600.0          # 使用權 10 分鐘沒動作就自動放掉
BRIDGE_OFFLINE_S = 90.0
MAX_FILE = 256 * 1024 * 1024
MAX_FILES = 30
ANALYZE_MAX = 40 * 1024 * 1024
FILE_KEEP_S = 3 * 86400
OPS = ("refresh", "print", "pause", "resume", "stop", "delete", "estop")
# 1.0.83：遠端操作（P200：噴頭最高 270°C、熱床 100°C、成型 Ø200 × 200 mm）。位置相關的限制由代連電腦依當下狀態檢查
REMOTE_OPS = ("home", "jog", "extrude", "temp", "fan", "speed", "flow", "motors_off", "gcode", "cancel_upload", "open_dir")
LIMITS = {"nozzle": 270, "bed": 100, "radius": 100, "z": 200, "extrude": 50, "extrude_min_temp": 170}
FRONT_OPS = ("estop", "cancel_upload")     # 插到最前面
CMD_TTL_S = 90.0              # 這麼久還沒輪到就作廢：代連電腦離線一陣子回來，不能突然動起來
UPLOAD_TTL_S = 3600.0
HEAT_IDLE_S = 1800.0          # 從平台加熱後這麼久沒列印、也沒人操作 → 自動關掉加熱
JOB_START_S = 1800.0          # 送出列印後最多等這麼久開始（加熱）
JOB_LOST_S = 3 * 3600.0       # 列印中連不上印表機這麼久 → 不再追蹤
FRAME_MAX = 2 * 1024 * 1024
FRAME_KEEP_S = 30.0
TEMP_KEEP_S = 1800.0
META_KEEP = 150               # 記住幾個 G-code 的分析結果
DIRS_MAX, DIR_DEPTH = 8, 6    # 一台印表機最多記幾個打開過的資料夾、最深幾層
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_NAME = re.compile(r"^[^/\\\x00-\x1f'\"]{1,120}$")


def _s(v: Any, n: int = 120) -> str:
    return re.sub(r"[\x00-\x1f]", "", str(v or "")).strip()[:n]


def safe_name(name: Any) -> str:
    """SD 卡上的檔名：不能有路徑、引號、控制字元（指令是 M6030 '<檔名>'）。"""
    n = str(name or "").strip()
    if not _NAME.match(n) or n in (".", ".."):
        raise HubHTTPError(400, "檔名不合法（不能有 / \\ 引號，最多 120 字）")
    return n


def safe_path(name: Any) -> str:
    """1.0.84：「資料夾/檔名」，每一段都照檔名的規則檢查（所以不會有 ..、空的一段）。"""
    parts = str(name or "").split("/")
    if len(parts) > DIR_DEPTH:
        raise HubHTTPError(400, "資料夾太多層")
    return "/".join(safe_name(x) for x in parts)


def _number(b: Dict[str, Any], key: str, lo: float, hi: float, what: str) -> float:
    v = b.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise HubHTTPError(400, f"{what}要在 {lo:g} 到 {hi:g} 之間")
    return v


def remote_args(op: str, b: Dict[str, Any], owner: bool) -> Dict[str, Any]:
    """1.0.83：檢查遠端操作的參數，只留用得到的。"""
    L = LIMITS
    if op == "jog":
        out: Dict[str, Any] = {k: _number(b, k, -L["z"], L["z"], "移動距離") for k in ("x", "y", "z") if b.get(k) is not None}
        if not out:
            raise HubHTTPError(400, "要指定往哪個方向移動")
        return dict(out, abs=True) if b.get("abs") else out
    if op == "extrude":
        mm = _number(b, "mm", -L["extrude"], L["extrude"], "長度")
        if not mm:
            raise HubHTTPError(400, "長度不能是 0")
        return {"mm": mm}
    if op == "temp":
        out = {k: _number(b, k, 0, L[k], what) for k, what in (("nozzle", "噴頭溫度"), ("bed", "熱床溫度"))
               if b.get(k) is not None}
        if not out:
            raise HubHTTPError(400, "要指定溫度")
        return out
    if op == "fan":
        return {"value": _number(b, "value", 0, 100, "風扇")}
    if op == "speed":
        return {"value": _number(b, "value", 10, 300, "列印速度")}
    if op == "flow":
        return {"value": _number(b, "value", 50, 150, "出料比例")}
    if op == "gcode":
        if not owner:
            raise HubHTTPError(403, "只有站長可以直接送 G-code")
        line = str(b.get("line") or "").strip().upper()
        if not re.fullmatch(r"[GMT]\d{1,5}(?: [A-Z]-?[\d.]*)*", line) or len(line) > 100:
            raise HubHTTPError(400, "G-code 格式不對（一次一行，例如 M105 或 G1 X10 F3000）")
        return {"line": line}
    return {}


def _active(st: Dict[str, Any]) -> bool:
    """有檔案正在印（含剛開始、還沒有進度）。舊版桌面版沒回報 active，用進度算。"""
    if isinstance(st.get("active"), bool):
        return st["active"]
    done, total = st.get("done") or 0, st.get("total") or 0
    return bool(total and done < total) or bool(st.get("printing") and not total)


class PrinterStore:
    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir) / "printer.json"
        self.files_dir = Path(data_dir) / "printer"
        self.lock = threading.Lock()
        d = self._load()
        self.printers: Dict[str, Dict[str, Any]] = dict(d.get("printers") or {})
        self.lease: Dict[str, Dict[str, Any]] = dict(d.get("lease") or {})
        self.uploads: Dict[str, Dict[str, Any]] = dict(d.get("uploads") or {})
        self.status: Dict[str, Dict[str, Any]] = {}
        self.queue: Dict[str, List[Dict[str, Any]]] = {}
        self.results: Dict[str, List[Dict[str, Any]]] = {}
        self.wanted: Dict[str, float] = {}
        self.bridge_seen: Dict[str, float] = {}
        self.temps: Dict[str, List[Any]] = {}           # 1.0.81：最近的溫度（算加熱還要多久）
        self.analyze_tried: Dict[str, float] = {}
        # 1.0.83
        self.jobs: Dict[str, Dict[str, Any]] = dict(d.get("jobs") or {})           # 正在印的那一件
        self.history: Dict[str, List[Dict[str, Any]]] = dict(d.get("history") or {})
        self.caps: Dict[str, List[str]] = {}
        self.last_done: Dict[str, float] = {}           # 上一個指令做完的時間（算排隊的指令過期沒）
        self.heat_on: Dict[str, float] = {}             # 從平台開的加熱：最後一次有人操作的時間
        self.frames: Dict[str, Any] = {}                # pid → (時間, JPEG)
        self.events: List[Dict[str, str]] = []          # 要通知誰（路由那邊送）
        # 1.0.80：經平台送的 G-code 分析（每層位置、切片估計時間），用檔名查；檔案本身 3 天後刪，分析留著
        self.meta_file = Path(data_dir) / "printer_meta.json"
        try:
            m = json.loads(self.meta_file.read_text(encoding="utf-8"))
            self.meta: Dict[str, Dict[str, Any]] = m if isinstance(m, dict) else {}
        except (OSError, ValueError):
            self.meta = {}

    def analyze_upload(self, name: str, path: Path, now: float) -> None:
        try:
            info = gcodeinfo.analyze(path)
        except OSError:
            return
        with self.lock:
            self.meta[name] = dict(info, t=now)
            for k in sorted(self.meta, key=lambda k: self.meta[k].get("t", 0))[:-META_KEEP]:
                self.meta.pop(k, None)
            try:
                tmp = self.meta_file.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.meta, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.meta_file)
            except OSError:
                pass

    def _to_analyze(self, pid: str, now: float) -> List[str]:
        """1.0.81：SD 卡上還沒分析過的 G-code（代連電腦在印表機閒著時讀出來給 Hub 分析，最多 40 MB）。
        1.0.84：打開過的資料夾裡的也算，名稱是「資料夾/檔名」。"""
        out = []
        for name, f in self._listed(pid).items():
            if f.get("kind") != "gcode" or not 0 < int(f.get("size") or 0) <= ANALYZE_MAX:
                continue
            m = self._meta_for(name)
            if m and abs(int(m.get("size") or 0) - int(f["size"])) <= max(64, int(f["size"]) // 100):
                continue
            tried = self.analyze_tried.get(f"{pid}/{name}")
            if tried is not None and now - tried < 3600:
                continue
            out.append(name)
            if len(out) == 3:
                break
        return out

    def _listed(self, pid: str) -> Dict[str, Dict[str, Any]]:
        """清單上看得到的每一個項目：完整路徑 → 項目（最上層、打開過的資料夾）。"""
        st = self.status.get(pid) or {}
        out = {f["name"]: f for f in st.get("files") or []}
        for d, x in (st.get("dirs") or {}).items():
            out.update({f"{d}/{f['name']}": f for f in x["files"]})
        return out

    def _full_name(self, pid: str, st: Dict[str, Any]) -> None:
        """印表機回報正在印的檔可能只有檔名、或路徑前面多了 : 和 /：換成平台送出列印時的完整路徑。"""
        name = str(st.get("file") or "").lstrip(":/")
        sent = str((self.jobs.get(pid) or {}).get("file") or "")
        if name and "/" in sent and sent.lower().endswith("/" + name.rpartition("/")[2].lower()):
            st["file"] = sent
        elif name:
            st["file"] = name

    def _meta_for(self, name: str) -> Optional[Dict[str, Any]]:
        """用完整路徑找分析結果（不同資料夾可能有同名的檔）。"""
        if not name:
            return None
        if name in self.meta:
            return self.meta[name]
        low = name.lower()
        return next((v for k, v in self.meta.items() if k.lower() == low), None)

    def _load(self) -> Dict[str, Any]:
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"printers": self.printers, "lease": self.lease, "uploads": self.uploads,
                                   "jobs": self.jobs, "history": self.history},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.file)

    # ---- 設定 ------------------------------------------------------------------------------------
    def configure(self, items: Any) -> Dict[str, Dict[str, Any]]:
        if not isinstance(items, list) or len(items) > 10:
            raise HubHTTPError(400, "printers 要是清單（最多 10 台）")
        out: Dict[str, Dict[str, Any]] = {}
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                continue
            pid = _s(x.get("id"), 32).lower() or f"p{i + 1}"
            if not _ID.match(pid):
                raise HubHTTPError(400, f"代號 {pid} 不合法（英數字、- _）")
            ip = _s(x.get("ip"), 64)
            if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", ip) or any(int(p) > 255 for p in ip.split(".")):
                raise HubHTTPError(400, f"{pid} 的 IP 不對")
            cam = _s(x.get("camera"), 300)
            if cam and not re.match(r"https?://[^\s/]+", cam, re.I):
                raise HubHTTPError(400, f"{pid} 的攝影機網址要是 http:// 開頭的快照或 MJPEG 網址")
            out[pid] = {"name": _s(x.get("name"), 60) or pid, "ip": ip, "bridge": _s(x.get("bridge"), 64), "camera": cam}
        with self.lock:
            self.printers = out
            for pid in list(self.lease):
                if pid not in out:
                    self.lease.pop(pid, None)
            self.save()
        return out

    def get(self, pid: str) -> Dict[str, Any]:
        p = self.printers.get(pid)
        if p is None:
            raise HubHTTPError(404, "沒有這台印表機")
        return p

    # ---- 使用權 ----------------------------------------------------------------------------------
    def holder(self, pid: str, now: float) -> Optional[Dict[str, Any]]:
        ls = self.lease.get(pid)
        if ls and now - float(ls.get("last") or 0) > LEASE_IDLE_S:
            self.lease.pop(pid, None)
            ls = None
        return ls

    def take(self, pid: str, user: Dict[str, Any], take: bool, force: bool, now: float) -> Optional[Dict[str, Any]]:
        self.get(pid)
        uname = str(user.get("username") or "")
        with self.lock:
            cur = self.holder(pid, now)
            if not take:
                if cur and (cur["user"] == uname or (force and user.get("owner"))):
                    self.lease.pop(pid, None)
                    self.save()
                return self.lease.get(pid)
            if cur and cur["user"] != uname and not (force and user.get("owner")):
                raise HubHTTPError(409, f"{cur.get('name') or cur['user']} 正在使用，請等他放開（10 分鐘沒動作會自動放開）")
            self.lease[pid] = {"user": uname, "name": _s(user.get("display_name") or uname, 60),
                               "since": now if not cur or cur["user"] != uname else cur.get("since", now), "last": now}
            self.save()
            return self.lease[pid]

    def need_lease(self, pid: str, user: Dict[str, Any], now: float) -> None:
        with self.lock:
            cur = self.holder(pid, now)
            if not cur or cur["user"] != user.get("username"):
                raise HubHTTPError(403, "要先按「我要使用」拿到使用權" + (f"（目前是 {cur['name']} 在用）" if cur else ""))
            cur["last"] = now

    # ---- 指令 ------------------------------------------------------------------------------------
    def command(self, pid: str, op: str, user: Dict[str, Any], now: float, **args: Any) -> Dict[str, Any]:
        self.get(pid)
        if op not in OPS and op not in REMOTE_OPS and op != "upload":
            raise HubHTTPError(400, f"不認得的指令 {op}")
        if op != "estop":
            self.need_lease(pid, user, now)
        have = self.caps.get(pid, [])
        if (op == "open_dir" or "/" in str(args.get("name") or "")) and "open_dir" not in have:
            raise HubHTTPError(409, "代連電腦還沒連上，或桌面版太舊（打開資料夾要 0.3.14 以上）")
        if op in REMOTE_OPS and op not in have:
            raise HubHTTPError(409, "代連電腦還沒連上，或桌面版太舊（遠端操作要 0.3.13 以上）")
        c = {"cid": secrets.token_hex(6), "op": op, "by": _s(user.get("display_name") or user.get("username"), 60),
             "user": _s(user.get("username"), 64), "t": now, **{k: v for k, v in args.items() if v is not None}}
        with self.lock:
            q = self.queue.setdefault(pid, [])
            same = [x for x in q if op == "open_dir" == x["op"] and x.get("name") == args.get("name")]
            if same:                                   # 連點兩下：已經在讀了
                return same[0]
            if pid in self.heat_on or any(float(args.get(k) or 0) > 0 for k in ("nozzle", "bed")):
                self.heat_on[pid] = now                # 開了加熱，或開著加熱時還有人在操作
            if op == "estop":
                for x in list(q):                      # 排隊中的都不做了
                    self._finish(pid, x, False, "因為緊急停止而取消", now)
                self.heat_on.pop(pid, None)
            if op == "cancel_upload":
                for x in [x for x in q if x["op"] == "upload"]:
                    self._finish(pid, x, False, "取消了", now)
            if op in FRONT_OPS:
                q.insert(0, c)
            else:
                if op == "jog" and sum(x["op"] == "jog" for x in q) >= 5:
                    raise HubHTTPError(429, "前面的移動還沒做完，請稍等")
                if len(q) >= 20:
                    raise HubHTTPError(429, "待做的指令太多，請等代連電腦做完")
                q.append(c)
            self.wanted[pid] = max(self.wanted.get(pid, 0), now + WANT_S)
        return c

    def _finish(self, pid: str, c: Dict[str, Any], ok: bool, msg: str, now: float) -> None:
        """指令做完（或作廢）：移到紀錄，順便更新「誰在印什麼」。"""
        q = self.queue.get(pid, [])
        if c in q:
            q.remove(c)
        res = self.results.setdefault(pid, [])
        res.append({**c, "ok": ok, "msg": _s(msg, 300), "done": now})
        del res[:-30]
        self.last_done[pid] = now
        op = c["op"]
        if ok and (op == "print" or op == "upload" and c.get("print")):
            self._close_job(pid, now, "ended")
            self.jobs[pid] = {"file": c.get("name") or "", "by": c.get("by") or "", "user": c.get("user") or "",
                              "t": now, "seen": now, "started": False, "progress": 0, "stopped": False}
            self.heat_on.pop(pid, None)                # 之後由列印檔自己控制溫度
            self.save()
        elif ok and op in ("stop", "estop") and pid in self.jobs:
            self.jobs[pid]["stopped"] = True
        elif not ok and c.get("auto"):
            self.heat_on[pid] = now - HEAT_IDLE_S + 60  # 自動關加熱沒成功：一分鐘後再試

    def _expire(self, pid: str, now: float) -> None:
        q = self.queue.get(pid, [])
        if not q or ((self.status.get(pid) or {}).get("sending") and now - self.bridge_seen.get(pid, 0) < 30):
            return                                     # 正在送檔：後面的指令是在正常排隊
        since = self.last_done.get(pid, 0)
        for c in list(q):
            ttl = UPLOAD_TTL_S if c["op"] == "upload" else CMD_TTL_S
            if now - max(float(c["t"]), since) > ttl:
                self._finish(pid, c, False, "等太久沒有執行，已作廢（代連電腦或印表機沒連上）", now)

    def _close_job(self, pid: str, now: float, result: str) -> None:
        j = self.jobs.pop(pid, None)
        if not j or not j.get("started"):
            return
        h = self.history.setdefault(pid, [])
        h.append({"file": j["file"], "by": j["by"], "t": j["t"], "end": now, "result": result,
                  "progress": j.get("progress") or 0})
        del h[:-50]
        name = (self.printers.get(pid) or {}).get("name") or pid
        if j.get("user") and result in ("done", "ended"):
            title = f"{name} 列印完成" if result == "done" else f"{name} 列印結束（{j.get('progress') or 0}%）"
            self.events.append({"user": j["user"], "title": title, "body": j["file"], "tag": f"printer-{pid}"})

    def _track_job(self, pid: str, st: Dict[str, Any], now: float) -> None:
        """從狀態看列印開始與結束。連續兩次都說沒在印才算結束（避免漏掉一個欄位就誤判）。"""
        j = self.jobs.get(pid)
        if _active(st):
            if j is None:
                if not st.get("done"):
                    return
                j = self.jobs[pid] = {"file": "", "by": "", "user": "", "started": False, "stopped": False,
                                      "t": now - float(st.get("elapsed_min") or 0) * 60}
            j["file"] = _s(st.get("file"), 200) or j["file"]
            j["progress"] = int(st.get("progress") or 0)
            j["idle"], j["seen"] = 0, now
            if not j["started"]:
                j["started"] = True
                self.save()
            self.heat_on.pop(pid, None)
            return
        if j is None:
            return
        if not j["started"]:
            if now - j["t"] > JOB_START_S:
                self.jobs.pop(pid, None)
                self.save()
            return
        j["idle"] = int(j.get("idle") or 0) + 1
        full = bool(st.get("total")) and st.get("done") == st.get("total")
        if j["idle"] >= 2:
            done = full or int(j.get("progress") or 0) >= 98
            if full:
                j["progress"] = 100
            self._close_job(pid, now, "stopped" if j.get("stopped") else "done" if done else "ended")
            self.save()

    def add_upload(self, pid: str, name: str, data_path: Path, size: int, user: Dict[str, Any], now: float,
                   then_print: bool) -> Dict[str, Any]:
        fid = secrets.token_hex(8)
        d = self.files_dir / fid
        d.mkdir(parents=True, exist_ok=True)
        shutil.move(str(data_path), str(d / "data"))
        threading.Thread(target=self.analyze_upload, args=(name, d / "data", now), daemon=True,
                         name="gcode-info").start()
        with self.lock:
            self.uploads[fid] = {"pid": pid, "name": name, "bytes": size, "t": now,
                                 "by": _s(user.get("display_name") or user.get("username"), 60)}
            self._trim(now)
            self.save()
        return self.command(pid, "upload", user, now, fid=fid, name=name, bytes=size, print=bool(then_print))

    def _trim(self, now: float) -> None:
        old = sorted(self.uploads.items(), key=lambda kv: kv[1].get("t", 0))
        for fid, u in old:
            if now - float(u.get("t") or 0) > FILE_KEEP_S or len(self.uploads) > MAX_FILES:
                self.uploads.pop(fid, None)
                shutil.rmtree(self.files_dir / fid, ignore_errors=True)

    def file_path(self, fid: str) -> Optional[Path]:
        if not re.fullmatch(r"[0-9a-f]{16}", fid or "") or fid not in self.uploads:
            return None
        p = self.files_dir / fid / "data"
        return p if p.is_file() else None

    # ---- 代連電腦 --------------------------------------------------------------------------------
    def bridge(self, host: str, body: Dict[str, Any], now: float, src_ip: str = "") -> Dict[str, Any]:
        # 1.0.78：代連電腦可以填電腦名稱或它的 IP；桌面版 0.3.10 起會回報自己的 IP，舊版只回報名稱，
        # 這時用連線的來源 IP（Hub 跟代連電腦在同一個網路才看得到）
        names = {_s(host, 64).lower()} | {_s(x, 64) for x in (body.get("ips") or [])[:16] if isinstance(x, str)}
        if src_ip:
            names.add(_s(src_ip, 64))
        names.discard("")
        mine = {pid: p for pid, p in self.printers.items()
                if p.get("bridge") and p["bridge"].strip().lower() in names}
        out: List[Dict[str, Any]] = []
        every: List[int] = []
        caps = body.get("caps")
        with self.lock:
            done = {str(r.get("cid")): r for r in (body.get("results") or []) if isinstance(r, dict)}
            reports = body.get("printers") if isinstance(body.get("printers"), dict) else {}
            for pid, p in mine.items():
                self.bridge_seen[pid] = now
                self.caps[pid] = [_s(x, 20) for x in caps[:40]] if isinstance(caps, list) else []
                rep = reports.get(pid)
                q = self.queue.setdefault(pid, [])
                for c in list(q):
                    r = done.get(c["cid"])
                    if r is not None:
                        self._finish(pid, c, bool(r.get("ok")), str(r.get("msg") or ""), now)
                if isinstance(rep, dict):
                    state = rep.get("state") if isinstance(rep.get("state"), dict) else None
                    if state is not None:
                        state = dict(state)
                        _targets(state, rep.get("log"))
                        self._full_name(pid, state)
                        self._sample(pid, state, now)
                        if rep.get("connected"):
                            self._track_job(pid, state, now)
                        rep = dict(rep, state=state)
                    self.status[pid] = {"t": now, "connected": bool(rep.get("connected")),
                                        "by_other": _s(rep.get("by_other"), 64), "error": _s(rep.get("error"), 300),
                                        "info": _clean(rep.get("info")), "state": _clean(rep.get("state")),
                                        "files": _files(rep.get("files")), "dirs": _dirs(rep.get("dirs")), "sending": _clean(rep.get("sending")),
                                        "cam_error": _s(rep.get("cam_error"), 200),
                                        "log": [_s(x, 300) for x in (rep.get("log") or [])[-60:]]}
                self._expire(pid, now)
                if pid in self.jobs and now - float(self.jobs[pid].get("seen") or 0) > JOB_LOST_S:
                    self._close_job(pid, now, "lost")  # 印表機關機或一直連不上：不再盯
                    self.save()
                ls = self.holder(pid, now)
                heat = self.heat_on.get(pid)
                if heat is not None and now - heat > HEAT_IDLE_S:
                    self.heat_on.pop(pid, None)
                    q.append({"cid": secrets.token_hex(6), "op": "temp", "by": "自動（沒人操作）", "user": "", "t": now,
                              "nozzle": 0, "bed": 0, "auto": True})
                watched = now < self.wanted.get(pid, 0)
                # 1.0.83：平台上開始的列印、開著的加熱，沒人看也要繼續顧（印完通知、逾時關加熱）
                caring = pid in self.jobs and bool(self.jobs[pid].get("user")) or pid in self.heat_on
                want = watched or bool(ls) or bool(q) or caring
                out.append({"id": pid, "ip": p["ip"], "name": p["name"], "want": want,
                            "camera": p.get("camera", "") if watched else "",
                            "commands": [dict(c) for c in q[:5]], "analyze": self._to_analyze(pid, now)})
                every.append(1 if ls or q else 2 if watched else 10 if want else 15)
        return {"printers": out, "every": min(every) if every else 60}

    def _sample(self, pid: str, st: Dict[str, Any], now: float) -> None:
        vals = [st.get(k) if isinstance(st.get(k), (int, float)) else None
                for k in ("nozzle", "bed", "nozzle_target", "bed_target")]
        if vals[0] is None and vals[1] is None:
            return
        h = self.temps.setdefault(pid, [])
        h.append((now, *vals))
        while h and now - h[0][0] > TEMP_KEEP_S:
            h.pop(0)

    def _curve(self, pid: str) -> List[List[Any]]:
        """溫度曲線：每 10 秒留一點（最後一點一定留）。"""
        out: List[List[Any]] = []
        h = self.temps.get(pid) or []
        for i, x in enumerate(h):
            if not out or x[0] - out[-1][0] >= 10 or i == len(h) - 1:
                out.append([round(x[0]), *x[1:]])
        return out

    def _file_info(self, f: Dict[str, Any], folder: str = "") -> Dict[str, Any]:
        m = self._meta_for(folder + f["name"]) if f.get("kind") == "gcode" else None
        if not m:
            return f
        return dict(f, time_s=m.get("time_total") or gcodeinfo.time_from_name(f["name"]), height=m.get("height"),
                    layers=len(m.get("layers") or []) or None, filament_g=m.get("filament_g"),
                    filament_m=m.get("filament_m"), thumb=bool(m.get("thumb")))

    # ---- 攝影機 ----------------------------------------------------------------------------------
    def put_frame(self, pid: str, data: bytes, now: float) -> None:
        if not data.startswith(b"\xff\xd8\xff"):
            raise HubHTTPError(400, "要是 JPEG 圖")
        with self.lock:
            self.frames[pid] = (now, data)

    def frame(self, pid: str, now: float) -> Optional[bytes]:
        f = self.frames.get(pid)
        return f[1] if f and now - f[0] < FRAME_KEEP_S else None

    # ---- 網頁 ------------------------------------------------------------------------------------
    def view(self, user: Dict[str, Any], now: float, mark_wanted: bool = True) -> Dict[str, Any]:
        items = []
        with self.lock:
            for pid, p in self.printers.items():
                if mark_wanted:
                    self.wanted[pid] = max(self.wanted.get(pid, 0), now + WANT_S)
                ls = self.holder(pid, now)
                if ls and ls["user"] == user.get("username"):
                    ls["last"] = now
                st = dict(self.status.get(pid) or {})
                if st:
                    st["files"] = [self._file_info(f) for f in st.get("files") or []]
                    st["dirs"] = {d: dict(x, files=[self._file_info(f, d + "/") for f in x["files"]])
                                  for d, x in (st.get("dirs") or {}).items()}
                cur = self.jobs.get(pid) or {}
                stt = st.get("state") or {}
                job = gcodeinfo.estimate(self._meta_for(str(stt.get("file") or "")), stt, str(stt.get("file") or "")) \
                    if stt.get("printing") else {}
                if stt.get("printing") and not job.get("layers") and not self._meta_for(str(stt.get("file") or "")):
                    job["no_info"] = True
                if job.get("remaining_s") is not None:
                    job["eta"] = int(now + job["remaining_s"])
                hist = self.temps.get(pid) or []
                heat = {}
                for k, i in (("nozzle", 1), ("bed", 2)):
                    tgt = stt.get(k + "_target")
                    if isinstance(tgt, (int, float)) and tgt > 0:
                        e = gcodeinfo.heat_eta([(x[0], x[i]) for x in hist if isinstance(x[i], (int, float))], tgt)
                        heat[k] = {"target": tgt, "eta_s": e}
                if heat:
                    job["heat"] = heat
                fr = self.frames.get(pid)
                pub = {k: v for k, v in p.items() if k != "camera" or user.get("owner")}      # 攝影機網址只給站長看
                fmeta = self._meta_for(str(stt.get("file") or "")) or {}
                items.append({"id": pid, **pub, "has_camera": bool(p.get("camera")),
                              "frame_t": fr[0] if fr and now - fr[0] < FRAME_KEEP_S else None,
                              "caps": self.caps.get(pid, []), "temps": self._curve(pid), "active": _active(stt),
                              "thumb": bool(fmeta.get("thumb")),
                              "started_by": cur.get("by") or "", "waiting": bool(cur) and not cur.get("started"),
                              "history": list(reversed(self.history.get(pid, [])))[:30], "job": job, "bridge_online": now - self.bridge_seen.get(pid, 0) < BRIDGE_OFFLINE_S,
                              "status": st or None, "stale": bool(st) and now - st.get("t", 0) > 30,
                              "lease": {k: ls[k] for k in ("user", "name", "since")} if ls else None,
                              "mine": bool(ls and ls["user"] == user.get("username")),
                              "queue": [{k: v for k, v in c.items() if k not in ("user", "fid")} for c in self.queue.get(pid, [])],
                              "results": [{k: v for k, v in c.items() if k not in ("user", "fid")}
                                          for c in reversed(self.results.get(pid, [])[-15:])]})
        return {"printers": items, "version": __version__, "limits": LIMITS, "now": now, "owner": bool(user.get("owner")), "me": user.get("username", "")}


_TGT = re.compile(r"\b(B|E1):\s*(-?[\d.]+)\s*/\s*(-?[\d.]+)")


def _targets(state: Dict[str, Any], log: Any) -> None:
    """1.0.81：目標溫度。M4000 回的是「B:現在/目標 E1:現在/目標」；桌面版 0.3.11 起直接回報，
    舊版只回報現在溫度，從通訊紀錄最後一筆 M4000 的回覆讀。"""
    if "nozzle_target" in state and "bed_target" in state:
        return
    for line in reversed(log if isinstance(log, list) else []):
        found = {k: (float(c), float(t)) for k, c, t in _TGT.findall(str(line))}
        if found:
            for key, k in (("bed", "B"), ("nozzle", "E1")):
                if k in found:
                    cur, tgt = found[k]
                    state.setdefault(key + "_target", int(tgt) if tgt.is_integer() else tgt)
            return


def _clean(v: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(v, dict):
        return None
    out: Dict[str, Any] = {}
    for k, x in list(v.items())[:30]:
        k = _s(k, 30)
        if isinstance(x, bool) or isinstance(x, (int, float)) and abs(x) < 1e12:
            out[k] = x
        elif isinstance(x, str):
            out[k] = _s(x, 200)
    return out


GCODE_EXT = (".gcode", ".gco", ".gc", ".g")
_SYSTEM = {"system volume information", "lost.dir", "$recycle.bin", "found.000", "android", "dcim"}
_DIR_MARK = re.compile(r"^(?:<DIR>|\[DIR\]|DIR:)\s*|\s+(?:<DIR>|\[DIR\])$", re.I)


def file_kind(name: str, size: int, is_dir: bool = False) -> str:
    """1.0.79：SD 卡清單只有「名稱 大小」，分出 gcode（可以印）、file（其他檔）、dir（資料夾）、
    system（電腦或手機自己寫的隱藏檔、系統資料夾）。印表機回的資料夾是大小 0、沒有副檔名（「V1.4」的 .4 不算）。"""
    base = name.rstrip("/").rsplit("/", 1)[-1]
    low = base.lower()
    if base.startswith(".") or low in _SYSTEM:
        return "system"
    if is_dir or name.endswith("/") or size < 0:
        return "dir"
    if low.endswith(GCODE_EXT):
        return "gcode"
    if size == 0 and not re.search(r"\.(?=\d*[a-z])[a-z0-9]{1,5}$", low):
        return "dir"
    return "file"


def _files(v: Any) -> List[Dict[str, Any]]:
    out = []
    for f in (v or [])[:500] if isinstance(v, list) else []:
        if isinstance(f, dict) and f.get("name"):
            try:
                size = int(f.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            name = _s(f["name"], 200)
            marked = bool(_DIR_MARK.search(name))
            name = _DIR_MARK.sub("", name).strip() or name
            if size == 4294967295:
                size = -1
            kind = file_kind(name, size, bool(f.get("dir")) or marked)
            out.append({"name": name.rstrip("/") or name, "size": max(0, size), "kind": kind,
                        "dir": kind in ("dir", "system")})
    order = {"dir": 0, "gcode": 1, "file": 2, "system": 3}
    return sorted(out, key=lambda f: (order[f["kind"]], f["name"].lower()))


def _dirs(v: Any) -> Dict[str, Dict[str, Any]]:
    """1.0.84：代連電腦回報打開過的資料夾 → {路徑: {t, files, error, probe}}。"""
    out: Dict[str, Dict[str, Any]] = {}
    for d, x in list(v.items())[-DIRS_MAX:] if isinstance(v, dict) else []:
        try:
            path = safe_path(d)
        except HubHTTPError:
            continue
        if isinstance(x, dict):
            t = x.get("t")
            probe = x.get("probe")
            out[path] = {"t": t if isinstance(t, (int, float)) and math.isfinite(t) else 0, "files": _files(x.get("files")),
                         "error": _s(x.get("error"), 200),
                         "probe": [_s(p, 300) for p in probe[:20]] if isinstance(probe, list) else []}
    return out


def store(h: Handler) -> PrinterStore:
    st = getattr(h.hub, "printer_store", None)
    if st is None:
        st = h.hub.printer_store = PrinterStore(h.hub.cfg.data_dir)
    return st


def _user(h: Handler) -> Dict[str, Any]:
    u = h.user()
    if not u.get("username"):
        raise HubHTTPError(403, "要用實驗室帳號登入")
    return u


# ---------------------------------------------------------------------------------------------- 路由
@route("GET", r"/printer/?", auth="any")
def _page(h: Handler) -> None:
    from .web_nav import page

    page(h, "printer.html", "printer")


@route("GET", r"/api/printer", auth="any")
def _view(h: Handler) -> None:
    h._json(store(h).view(h.user(), time.time()))


@route("PUT", r"/api/printer/config", auth="owner")
def _config(h: Handler) -> None:
    b = h._json_body() or {}
    out = store(h).configure(b.get("printers"))
    try:
        h.hub.platform.audit(h.user().get("username", ""), "printer-config", ",".join(out))
    except Exception:  # noqa: BLE001
        pass
    h._json({"ok": True, "printers": out})


@route("POST", r"/api/printer/([a-z0-9_-]+)/lease", auth="any")
def _lease(h: Handler, pid: str) -> None:
    b = h._json_body() or {}
    ls = store(h).take(pid, _user(h), bool(b.get("take", True)), bool(b.get("force")), time.time())
    h._json({"ok": True, "lease": ls})


@route("POST", r"/api/printer/([a-z0-9_-]+)/cmd", auth="any")
def _cmd(h: Handler, pid: str) -> None:
    b = h._json_body() or {}
    op = _s(b.get("op"), 20)
    name = safe_path(b.get("name")) if op in ("print", "delete", "open_dir") else None
    if name:
        kind = (store(h)._listed(pid).get(name) or {}).get("kind") or file_kind(name, 1)
        if op == "open_dir" and kind != "dir":
            raise HubHTTPError(400, "SD 卡清單裡沒有這個資料夾，請先回最上層重新讀取")
        if op == "print" and kind != "gcode":
            raise HubHTTPError(400, "只能列印 .gcode 檔（資料夾、STL 之類的檔不能直接印）")
        if op == "delete" and kind in ("dir", "system"):
            raise HubHTTPError(400, "資料夾和系統檔不能從這裡刪，請用讀卡機")
    u = _user(h)
    extra = remote_args(op, b, bool(u.get("owner"))) if op in REMOTE_OPS else {}
    c = store(h).command(pid, op, u, time.time(), name=name, **extra)
    h._json({"ok": True, "command": c})


@route("PUT", r"/api/printer/([a-z0-9_-]+)/upload", auth="any")
def _upload(h: Handler, pid: str) -> None:
    st = store(h)
    st.get(pid)
    u = _user(h)
    now = time.time()
    st.need_lease(pid, u, now)
    q = h._query()
    name = safe_name(q.get("name"))
    if not name.lower().endswith(GCODE_EXT + (".tz",)):
        raise HubHTTPError(400, "只能送 G-code（.gcode）")
    n = h._length()
    if n <= 0 or n > MAX_FILE:
        raise HubHTTPError(413, f"檔案大小要在 1 byte 到 {MAX_FILE >> 20} MB 之間")
    tmp_dir = st.files_dir / "_in"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / secrets.token_hex(8)
    got = 0
    with open(tmp, "wb") as f:
        while got < n:
            chunk = h.rfile.read(min(1 << 20, n - got))
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
    if got != n:
        tmp.unlink(missing_ok=True)
        raise HubHTTPError(400, "上傳中斷，請重新上傳")
    c = st.add_upload(pid, name, tmp, n, u, now, q.get("print") in ("1", "true", "yes"))
    h._json({"ok": True, "command": c})


@route("PUT", r"/api/printer/([a-z0-9_-]+)/gcode", auth="user")
def _gcode(h: Handler, pid: str) -> None:
    """1.0.81：代連電腦把 SD 卡上的 G-code 讀出來送來分析（只存分析結果，不留檔案）。"""
    st = store(h)
    st.get(pid)
    name = safe_path(h._query().get("name"))
    if name not in st._listed(pid):
        raise HubHTTPError(400, "SD 卡清單裡沒有這個檔")
    st.analyze_tried[f"{pid}/{name}"] = time.time()
    n = h._length()
    if n <= 0 or n > ANALYZE_MAX:
        raise HubHTTPError(413, "檔案太大")
    tmp_dir = st.files_dir / "_in"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / secrets.token_hex(8)
    got = 0
    try:
        with open(tmp, "wb") as f:
            while got < n:
                chunk = h.rfile.read(min(1 << 20, n - got))
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
        if got != n:
            raise HubHTTPError(400, "上傳中斷")
        st.analyze_upload(name, tmp, time.time())
    finally:
        tmp.unlink(missing_ok=True)
    m = st.meta.get(name) or {}
    h._json({"ok": True, "layers": len(m.get("layers") or []), "height": m.get("height")})


@route("POST", r"/api/printer/bridge", auth="user")
def _bridge(h: Handler) -> None:
    b = h._json_body() or {}
    st = store(h)
    out = st.bridge(str(b.get("host") or ""), b, time.time(), h.ip)
    while st.events:                                   # 1.0.83：印完通知開始列印的那個人
        e = st.events.pop(0)
        try:
            from .notify import notifier

            notifier(h).notify_user(e["user"], "printer", e["title"], e["body"], url="/printer", tag=e["tag"])
        except Exception:  # noqa: BLE001
            pass
    h._json(out)


def _image(h: Handler, data: Optional[bytes]) -> None:
    if not data:
        raise HubHTTPError(404, "沒有圖")
    h.send_response(200)
    h.send_header("Content-Type", "image/png" if data.startswith(b"\x89PNG") else "image/jpeg")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Cache-Control", "no-store")
    h.send_header("Content-Length", str(len(data)))
    h.end_headers()
    h.wfile.write(data)


@route("PUT", r"/api/printer/([a-z0-9_-]+)/frame", auth="user")
def _put_frame(h: Handler, pid: str) -> None:
    st = store(h)
    if not st.get(pid).get("camera"):
        raise HubHTTPError(400, "這台沒有設定攝影機")
    n = h._length()
    if n <= 0 or n > FRAME_MAX:
        raise HubHTTPError(413, "畫面太大")
    st.put_frame(pid, h.rfile.read(n), time.time())
    h._json({"ok": True})


@route("GET", r"/api/printer/([a-z0-9_-]+)/frame", auth="any")
def _get_frame(h: Handler, pid: str) -> None:
    _image(h, store(h).frame(pid, time.time()))


@route("GET", r"/api/printer/([a-z0-9_-]+)/thumb", auth="any")
def _thumb(h: Handler, pid: str) -> None:
    m = store(h)._meta_for(str(h._query().get("name") or "")) or {}
    try:
        data = base64.b64decode(m.get("thumb") or "")
    except ValueError:
        data = b""
    _image(h, data)


@route("GET", r"/api/printer/file/([0-9a-f]{16})", auth="user")
def _file(h: Handler, fid: str) -> None:
    p = store(h).file_path(fid)
    if p is None:
        raise HubHTTPError(404, "沒有這個檔（超過 3 天會自動刪掉）")
    h._send_file(p, "application/octet-stream")
