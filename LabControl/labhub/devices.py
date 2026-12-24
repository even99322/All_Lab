"""1.0.82：電腦的憑證（data/device_tokens.json）與控制代理的密鑰（data/agent_key）。只用標準函式庫。

三種憑證，都不是人的帳號：

* **量測電腦的 token**（``d_…``）：站長在控制台「裝置」為每台量測電腦各建一組，填進那台 Lab Control 的
  ``remote.token``。可以單獨停用、換新；只能用在量測需要的功能。Hub 只存雜湊值。
* **共用 token**（compose 的 ``LABHUB_TOKEN``）：以前全部電腦共用的那一組。過渡期仍可用，這裡記下
  還有誰在用；大家都換好後站長把它關掉（隨時可以再打開）。
* **回報憑證**（``r_…``）：桌面版、流量監看、HFSS 工具各自產生一組，回報時放在 ``X-QEL-Device-Key``。
  桌面版登入帳號後自動核准，其他由站長核准。另一間實驗室路由器的連線設定只給站長指定「可以代讀」的電腦。

控制代理的密鑰由 Hub 或控制代理先啟動的那個產生，兩邊讀同一個檔案。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("labhub.devices")

KEY_HEADER = "X-QEL-Device-Key"
AGENT_KEY = "agent_key"
AGENT_KEY_USED = "agent_key.used"            # 有這個檔 = Hub 已經改用密鑰，控制代理不再接受共用 token
RECENT_S = 7 * 86400                          # 「還在用」= 最近 7 天
KEEP_S = 60 * 86400                           # 這麼久沒出現的紀錄就清掉（不含量測電腦的 token）
SAVE_EVERY = 30.0
MAX_REPORTERS = 400
MAX_SEEN = 400

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
REPORT_KEY_RE = re.compile(r"r_[A-Za-z0-9_-]{24,80}")
#: 量測電腦的 token 在「任何登入都可以」的網址裡，只能用這些（量測專用的網址不受限）
DEVICE_PATHS = ("/api/platform/", "/api/files")


class DeviceError(ValueError):
    """操作不合法（Hub 轉成 400）。"""


def _hash(tok: str) -> str:
    return hashlib.sha256(tok.encode("utf-8")).hexdigest()       # token 本身就是長亂數，不需要加鹽


def _s(v: Any, n: int = 60) -> str:
    return re.sub(r"[\x00-\x1f]", "", str(v or ""))[:n]


def new_report_key() -> str:
    return "r_" + secrets.token_urlsafe(24)


# ---- 控制代理的密鑰 --------------------------------------------------------------------
def agent_key(data_dir: Any, create: bool = True) -> str:
    """data/agent_key：沒有就建一個（O_EXCL：Hub 與控制代理同時建也只會有一份）。讀不到、建不了 → ""。"""
    f = Path(data_dir) / AGENT_KEY
    for _ in range(2):
        try:
            s = f.read_text(encoding="utf-8").strip()
            if len(s) >= 32:
                return s
        except OSError:
            pass
        if not create:
            return ""
        try:
            fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            time.sleep(0.05)                                      # 另一邊正在寫
            continue
        except OSError:
            return ""
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(secrets.token_hex(32))
    return ""


class Guard:
    """同一個 IP 在 window 秒內試錯 n 次 → 暫時不再比對。"""

    def __init__(self, n: int = 10, window: float = 300.0, now: Callable[[], float] = time.time) -> None:
        self.n, self.window, self.now = n, window, now
        self._d: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def locked(self, ip: str) -> int:
        """還要等幾分鐘；0 = 沒有鎖。"""
        with self._lock:
            t = self.now()
            v = [x for x in self._d.get(ip, []) if t - x < self.window]
            if v:
                self._d[ip] = v
            else:
                self._d.pop(ip, None)
            return int((self.window - (t - v[0])) // 60) + 1 if len(v) >= self.n else 0

    def fail(self, ip: str) -> None:
        with self._lock:
            if len(self._d) > 2000:
                self._d.clear()
            self._d.setdefault(ip, []).append(self.now())

    def ok(self, ip: str) -> None:
        with self._lock:
            self._d.pop(ip, None)


# ---- 量測電腦與回報電腦 -----------------------------------------------------------------
class DeviceStore:
    def __init__(self, data_dir: Any, now: Callable[[], float] = time.time) -> None:
        self.path = Path(data_dir) / "device_tokens.json"
        self.now = now
        self.lock = threading.RLock()
        self.guard = Guard(now=now)                                # 網頁登入頁輸入共用 token 的次數限制
        self._dirty = False
        self._saved = 0.0
        d: Any = {}
        if self.path.exists():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):                          # 壞掉就留著原檔，不要默默蓋掉
                log.exception("讀不到 %s：先當成沒有任何裝置憑證", self.path)
                try:
                    os.replace(self.path, self.path.with_suffix(".bad"))
                except OSError:
                    pass
        d = d if isinstance(d, dict) else {}
        self.tokens: Dict[str, Dict[str, Any]] = dict(d.get("tokens") or {})
        self.shared: Dict[str, Any] = {"enabled": True, "seen": {}, **(d.get("shared") or {})}
        self.reporters: Dict[str, Dict[str, Any]] = dict(d.get("reporters") or {})
        self.plain: Dict[str, Dict[str, Any]] = dict(d.get("plain") or {})
        self.strict = bool(d.get("strict"))

    # ---- 存檔 ----
    def save(self, force: bool = False) -> None:
        with self.lock:
            if not self._dirty or (not force and self.now() - self._saved < SAVE_EVERY):
                return
            self._prune()
            data = json.dumps({"tokens": self.tokens, "shared": self.shared, "reporters": self.reporters,
                               "plain": self.plain, "strict": self.strict}, ensure_ascii=False)
            tmp = self.path.with_suffix(".tmp")
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, self.path)
            self._dirty = False
            self._saved = self.now()

    def _changed(self) -> None:
        self._dirty = True
        self.save(force=True)

    def _prune(self) -> None:
        old = self.now() - KEEP_S
        for d in (self.plain, self.shared["seen"]):
            for k in [k for k, v in d.items() if v.get("last", 0) < old]:
                del d[k]
        for k in [k for k, v in self.reporters.items() if v.get("last", 0) < old and not v.get("collector")]:
            del self.reporters[k]

    @staticmethod
    def _cap(d: Dict[str, Dict[str, Any]], n: int, keep: Callable[[Dict[str, Any]], bool] = lambda v: False) -> None:
        """太多筆（有人亂送）→ 丟掉最舊的；keep 的不丟。"""
        while len(d) >= n:
            k = min((k for k, v in d.items() if not keep(v)), key=lambda k: d[k].get("last", 0), default=None)
            if k is None:
                return
            del d[k]

    # ---- 量測電腦的 token ----
    def issue(self, name: str, by: str) -> Tuple[Dict[str, Any], str]:
        """為一台電腦建 token；同名的已經有 → 換新（舊的立刻失效）。token 只有這一次看得到。"""
        name = str(name or "").strip()
        if not NAME_RE.fullmatch(name):
            raise DeviceError("量測電腦名稱請用英文、數字、- 或 _（例如 LAB-A）")
        tok = "d_" + secrets.token_urlsafe(24)
        with self.lock:
            did = next((k for k, v in self.tokens.items() if v["name"].lower() == name.lower()), "") or secrets.token_hex(5)
            self.tokens[did] = {"name": name, "hash": _hash(tok), "created": self.now(), "by": _s(by), "last": 0,
                                "ip": "", "disabled": False}
            self._changed()
            return dict(self.tokens[did], id=did), tok

    def token_info(self, did: str) -> Dict[str, Any]:
        t = self.tokens.get(did)
        if t is None:
            raise DeviceError("沒有這台電腦")
        return t

    def set_disabled(self, did: str, disabled: bool) -> str:
        with self.lock:
            t = self.token_info(did)
            t["disabled"] = bool(disabled)
            self._changed()
            return t["name"]

    def remove(self, did: str) -> str:
        with self.lock:
            name = self.token_info(did)["name"]
            del self.tokens[did]
            self._changed()
            return name

    def check_token(self, given: str, ip: str = "") -> Tuple[Optional[Dict[str, Any]], str]:
        """→ ({id, name}, "") 或 (None, 原因)。"""
        h = _hash(given)
        with self.lock:
            for did, t in self.tokens.items():
                if hmac.compare_digest(t["hash"], h):
                    if t.get("disabled"):
                        return None, f"「{t['name']}」的 token 已被站長停用"
                    t["last"], t["ip"] = self.now(), ip
                    self._dirty = True
                    return {"id": did, "name": t["name"]}, ""
        return None, "這台電腦的 token 已經換新或刪除，請向站長要新的"

    # ---- 共用 token ----
    def shared_ok(self, ip: str, path: str = "") -> bool:
        with self.lock:
            if not self.shared["enabled"]:
                return False
            seen = self.shared["seen"]
            if ip not in seen:
                self._cap(seen, MAX_SEEN)
            m = re.match(r"/api/nodes/([^/]+)", path or "")
            s = seen.setdefault(ip, {"node": ""})
            s["last"] = self.now()
            if m:
                s["node"] = _s(m.group(1), 40)
            self._dirty = True
            return True

    def shared_recent(self) -> List[Dict[str, Any]]:
        t = self.now() - RECENT_S
        with self.lock:
            return sorted(({"ip": k, **v} for k, v in self.shared["seen"].items() if v.get("last", 0) >= t),
                          key=lambda x: -x["last"])

    def set_shared(self, enabled: bool, force: bool = False) -> None:
        with self.lock:
            if not enabled and not force and self.shared_recent():
                raise DeviceError(f"最近 7 天還有 {len(self.shared_recent())} 個位址在用共用 token，關掉後它們會連不上")
            self.shared["enabled"] = bool(enabled)
            self._changed()

    # ---- 回報電腦 ----
    def report(self, key: str, kind: str, ip: str = "", **info: Any) -> Dict[str, Any]:
        """一次回報：→ {state: none（沒帶憑證）/ pending（等核准）/ ok, collector: 可不可以代讀路由器}。"""
        key = str(key or "").strip()
        host = _s(info.get("host"))
        meta = {"host": host, "user": _s(info.get("user"), 40), "version": _s(info.get("version"), 40), "ip": _s(ip, 60)}
        with self.lock:
            self._dirty = True
            if not REPORT_KEY_RE.fullmatch(key):
                k = f"{host or ip}|{kind}"
                if k not in self.plain:
                    self._cap(self.plain, MAX_SEEN)
                self.plain[k] = {**meta, "kind": kind, "last": self.now()}
                return {"state": "none", "collector": False}
            r = self._reporter(key)
            r.update({k: v for k, v in meta.items() if v}, last=self.now())
            if kind not in r["kinds"]:
                r["kinds"].append(kind)
            if info.get("nm_id"):
                r["nm_id"] = _s(info["nm_id"], 40)
            self.plain.pop(f"{host or ip}|{kind}", None)               # 這台更新好了
            return {"state": r["state"], "collector": bool(r["state"] == "ok" and r.get("collector"))}

    def _reporter(self, key: str) -> Dict[str, Any]:
        h = _hash(key)
        for r in self.reporters.values():
            if hmac.compare_digest(r["hash"], h):
                return r
        self._cap(self.reporters, MAX_REPORTERS, keep=lambda v: v.get("state") == "ok")
        r = {"hash": h, "state": "pending", "by": "", "collector": False, "first": self.now(), "last": self.now(),
             "kinds": [], "host": "", "user": "", "version": "", "ip": "", "nm_id": ""}
        self.reporters[secrets.token_hex(5)] = r
        return r

    def enroll(self, key: str, username: str, owner: bool = False, host: str = "") -> Dict[str, Any]:
        """桌面版登入後：用帳號核准這台的回報憑證。站長登入的電腦同時可以代讀路由器。"""
        if not REPORT_KEY_RE.fullmatch(str(key or "")):
            raise DeviceError("回報憑證格式不對")
        with self.lock:
            r = self._reporter(key)
            if r["state"] == "blocked":
                raise DeviceError("這台電腦的回報已被站長停用")
            if r["state"] != "ok":
                r.update(state="ok", by=_s(username))
            if host:
                r["host"] = _s(host)
            if owner:
                r["collector"] = True
            self._changed()
            return {"state": r["state"], "collector": bool(r["collector"])}

    def set_reporter(self, rid: str, state: Optional[str] = None, collector: Optional[bool] = None,
                     by: str = "") -> Dict[str, Any]:
        with self.lock:
            r = self.reporters.get(rid)
            if r is None:
                raise DeviceError("沒有這台電腦")
            if state is not None:
                if state not in ("ok", "pending", "blocked"):
                    raise DeviceError("狀態不對")
                r.update(state=state, by=_s(by))
            if collector is not None:
                r["collector"] = bool(collector)
                if collector and r["state"] != "ok":
                    r.update(state="ok", by=_s(by))
            self._changed()
            return dict(r, id=rid)

    def approve_all(self, by: str) -> int:
        with self.lock:
            n = 0
            for r in self.reporters.values():
                if r["state"] == "pending":
                    r.update(state="ok", by=_s(by))
                    n += 1
            if n:
                self._changed()
            return n

    def plain_recent(self) -> List[Dict[str, Any]]:
        t = self.now() - RECENT_S
        with self.lock:
            return sorted((dict(v) for v in self.plain.values() if v.get("last", 0) >= t), key=lambda x: -x["last"])

    def set_strict(self, strict: bool, force: bool = False) -> None:
        """True = 不收沒有核准的回報。"""
        with self.lock:
            left = len(self.plain_recent())
            if strict and not force and left:
                raise DeviceError(f"最近 7 天還有 {left} 筆沒帶憑證的回報，打開後那些電腦的用量與授權狀態就不會更新")
            self.strict = bool(strict)
            self._changed()

    # ---- 給控制台 ----
    def view(self) -> Dict[str, Any]:
        with self.lock:
            toks = [dict({k: v for k, v in t.items() if k != "hash"}, id=did) for did, t in self.tokens.items()]
            reps = [dict({k: v for k, v in r.items() if k != "hash"}, id=rid) for rid, r in self.reporters.items()]
            return {"tokens": sorted(toks, key=lambda x: x["name"].lower()),
                    "shared": {"enabled": bool(self.shared["enabled"]), "seen": self.shared_recent()},
                    "reporters": sorted(reps, key=lambda x: (x["state"] != "pending", x["host"].lower())),
                    "plain": self.plain_recent(), "strict": self.strict}
