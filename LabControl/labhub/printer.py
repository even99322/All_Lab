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
    PUT  /api/printer/<id>/upload?name=&print=1   body = 檔案（要有使用權；代連電腦下載後送進 SD 卡）
    POST /api/printer/bridge               代連電腦（桌面版，登入的帳號）回報狀態、拿指令
    GET  /api/printer/file/<fid>           代連電腦下載要送的檔
    PUT  /api/printer/<id>/gcode?name=     代連電腦把 SD 卡上的 G-code 讀出來送來分析（1.0.81）
"""
from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import gcodeinfo
from .server import Handler, HubHTTPError, route

WANT_S = 90.0                 # 有人開著網頁：這段時間內代連電腦保持連線
LEASE_IDLE_S = 600.0          # 使用權 10 分鐘沒動作就自動放掉
BRIDGE_OFFLINE_S = 90.0
MAX_FILE = 256 * 1024 * 1024
MAX_FILES = 30
ANALYZE_MAX = 40 * 1024 * 1024
FILE_KEEP_S = 3 * 86400
OPS = ("refresh", "print", "pause", "resume", "stop", "delete", "estop")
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
            for k in sorted(self.meta, key=lambda k: self.meta[k].get("t", 0))[:-60]:
                self.meta.pop(k, None)
            try:
                tmp = self.meta_file.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.meta, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.meta_file)
            except OSError:
                pass

    def _to_analyze(self, pid: str, now: float) -> List[str]:
        """1.0.81：SD 卡上還沒分析過的 G-code（代連電腦在印表機閒著時讀出來給 Hub 分析，最多 40 MB）。"""
        out = []
        for f in (self.status.get(pid) or {}).get("files") or []:
            if f.get("kind") != "gcode" or not 0 < int(f.get("size") or 0) <= ANALYZE_MAX:
                continue
            m = self._meta_for(f["name"])
            if m and abs(int(m.get("size") or 0) - int(f["size"])) <= max(64, int(f["size"]) // 100):
                continue
            tried = self.analyze_tried.get(f"{pid}/{f['name']}")
            if tried is not None and now - tried < 3600:
                continue
            out.append(f["name"])
        return out[:3]

    def _meta_for(self, name: str) -> Optional[Dict[str, Any]]:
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
        tmp.write_text(json.dumps({"printers": self.printers, "lease": self.lease, "uploads": self.uploads},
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
            out[pid] = {"name": _s(x.get("name"), 60) or pid, "ip": ip, "bridge": _s(x.get("bridge"), 64)}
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
        if op not in OPS and op != "upload":
            raise HubHTTPError(400, f"不認得的指令 {op}")
        if op != "estop":
            self.need_lease(pid, user, now)
        c = {"cid": secrets.token_hex(6), "op": op, "by": _s(user.get("display_name") or user.get("username"), 60),
             "t": now, **{k: v for k, v in args.items() if v is not None}}
        with self.lock:
            q = self.queue.setdefault(pid, [])
            if op == "estop":
                q.insert(0, c)                         # 緊急停止插到最前面
            else:
                if len(q) >= 20:
                    raise HubHTTPError(429, "待做的指令太多，請等代連電腦做完")
                q.append(c)
            self.wanted[pid] = max(self.wanted.get(pid, 0), now + WANT_S)
        return c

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
        out = []
        with self.lock:
            done = {str(r.get("cid")): r for r in (body.get("results") or []) if isinstance(r, dict)}
            reports = body.get("printers") if isinstance(body.get("printers"), dict) else {}
            for pid, p in mine.items():
                self.bridge_seen[pid] = now
                rep = reports.get(pid)
                if isinstance(rep, dict):
                    state = rep.get("state") if isinstance(rep.get("state"), dict) else None
                    if state is not None:
                        state = dict(state)
                        _targets(state, rep.get("log"))
                        if isinstance(state.get("nozzle"), (int, float)) or isinstance(state.get("bed"), (int, float)):
                            h = self.temps.setdefault(pid, [])
                            h.append((now, state.get("nozzle"), state.get("bed")))
                            del h[:-40]
                        rep = dict(rep, state=state)
                    self.status[pid] = {"t": now, "connected": bool(rep.get("connected")),
                                        "by_other": _s(rep.get("by_other"), 64), "error": _s(rep.get("error"), 300),
                                        "info": _clean(rep.get("info")), "state": _clean(rep.get("state")),
                                        "files": _files(rep.get("files")), "sending": _clean(rep.get("sending")),
                                        "log": [_s(x, 300) for x in (rep.get("log") or [])[-60:]]}
                q = self.queue.get(pid, [])
                for c in list(q):
                    r = done.get(c["cid"])
                    if r is not None:
                        q.remove(c)
                        res = self.results.setdefault(pid, [])
                        res.append({**c, "ok": bool(r.get("ok")), "msg": _s(r.get("msg"), 300), "done": now})
                        del res[:-30]
                want = now < self.wanted.get(pid, 0) or bool(self.holder(pid, now)) or bool(q)
                out.append({"id": pid, "ip": p["ip"], "name": p["name"], "want": want,
                            "commands": [dict(c) for c in q[:5]], "analyze": self._to_analyze(pid, now)})
        return {"printers": out, "every": 2 if any(x["want"] for x in out) else (15 if out else 60)}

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
                st = self.status.get(pid) or {}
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
                items.append({"id": pid, **p, "job": job, "bridge_online": now - self.bridge_seen.get(pid, 0) < BRIDGE_OFFLINE_S,
                              "status": st or None, "stale": bool(st) and now - st.get("t", 0) > 30,
                              "lease": {k: ls[k] for k in ("user", "name", "since")} if ls else None,
                              "mine": bool(ls and ls["user"] == user.get("username")),
                              "queue": [{k: c.get(k) for k in ("cid", "op", "name", "by", "t")} for c in self.queue.get(pid, [])],
                              "results": list(reversed(self.results.get(pid, [])))[:15]})
        return {"printers": items, "owner": bool(user.get("owner")), "me": user.get("username", "")}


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
    system（電腦或手機自己寫的隱藏檔、系統資料夾）。印表機回的資料夾是大小 0、沒有副檔名。"""
    base = name.rstrip("/").rsplit("/", 1)[-1]
    low = base.lower()
    if base.startswith(".") or low in _SYSTEM:
        return "system"
    if is_dir or name.endswith("/") or size < 0:
        return "dir"
    if low.endswith(GCODE_EXT):
        return "gcode"
    if size == 0 and "." not in base:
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
    name = safe_name(b["name"]) if op in ("print", "delete") else None
    if op in ("print", "delete") and not name:
        raise HubHTTPError(400, "要指定檔名")
    if op in ("print", "delete"):
        listed = {f["name"]: f for f in (store(h).status.get(pid) or {}).get("files") or []}
        kind = (listed.get(name) or {}).get("kind") or file_kind(name, 1)
        if op == "print" and kind != "gcode":
            raise HubHTTPError(400, "只能列印 .gcode 檔（資料夾、STL 之類的檔不能直接印）")
        if op == "delete" and kind in ("dir", "system"):
            raise HubHTTPError(400, "資料夾和系統檔不能從這裡刪，請用讀卡機")
    c = store(h).command(pid, op, _user(h), time.time(), name=name)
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
    if not name.lower().endswith((".gcode", ".gco", ".g", ".tz")):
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
    name = safe_name(h._query().get("name"))
    listed = {f["name"] for f in (st.status.get(pid) or {}).get("files") or []}
    if name not in listed:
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
    h._json(store(h).bridge(str(b.get("host") or ""), b, time.time(), h.ip))


@route("GET", r"/api/printer/file/([0-9a-f]{16})", auth="user")
def _file(h: Handler, fid: str) -> None:
    p = store(h).file_path(fid)
    if p is None:
        raise HubHTTPError(404, "沒有這個檔（超過 3 天會自動刪掉）")
    h._send_file(p, "application/octet-stream")
