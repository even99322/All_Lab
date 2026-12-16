"""1.0.62：授權伺服器那台的 FlexNet 紀錄（Ansys License Manager 的 license.log / ansyslmd.log）。

授權伺服器那台電腦開著量子工程平台桌面版（0.3.5 起）時，桌面版每 15 秒把紀錄檔新增的行送來：

    POST /api/hfss/lmlog   {host, events: [{t, kind, feature, user, host, count, msg}]}   （不用登入，只收固定欄位）
    GET  /api/hfss/lmlog   → {server: {host, ip, seen}, current: [...], events: [...]}       （登入的人）

kind：OUT（借出）、IN（還回）、DENIED（沒借到：授權用完、版本不對…）、QUEUED、UNSUPPORTED。
lmstat 只看得到「現在」；紀錄檔連誰什麼時候借、什麼時候還、誰沒借到都有——沒用模擬工具、直接開 AEDT 的人也在裡面。
「目前借出」= 從紀錄裡 OUT 減 IN（授權伺服器重開時清空）。存在 data/hfss_lmlog.json（最多 3000 筆）。
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_EVENTS = 3000
KINDS = ("OUT", "IN", "DENIED", "QUEUED", "UNSUPPORTED", "RESTART")


def _s(v: Any, n: int) -> str:
    return re.sub(r"[\x00-\x1f]", " ", str(v if v is not None else ""))[:n]


class LmLog:
    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir) / "hfss_lmlog.json"
        self.lock = threading.Lock()
        self.events: List[Dict[str, Any]] = []
        self.server: Dict[str, Any] = {}
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            self.events = [e for e in d.get("events") or [] if isinstance(e, dict)][-MAX_EVENTS:]
            self.server = d.get("server") or {}
        except (OSError, ValueError):
            pass
        self._seen = {self._key(e) for e in self.events[-500:]}

    @staticmethod
    def _key(e: Dict[str, Any]) -> tuple:
        return (round(float(e.get("t") or 0)), e.get("kind"), e.get("feature"), e.get("user"), e.get("host"))

    def _save(self) -> None:
        tmp = self.file.with_suffix(f".{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps({"server": self.server, "events": self.events}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.file)
        except OSError:
            pass

    def ingest(self, b: Dict[str, Any], ip: str) -> int:
        host = _s(b.get("host"), 64)
        if not host:
            raise ValueError("缺少 host")
        evs = b.get("events") if isinstance(b.get("events"), list) else []
        now = time.time()
        n = 0
        with self.lock:
            for e in evs[:500]:
                if not isinstance(e, dict) or e.get("kind") not in KINDS:
                    continue
                try:
                    t = float(e.get("t") or now)
                    cnt = max(1, min(int(e.get("count") or 1), 999))
                except (TypeError, ValueError):
                    continue
                if t > now + 600 or t < now - 40 * 86400:
                    t = now
                ev = {"t": t, "kind": e["kind"], "feature": _s(e.get("feature"), 60), "user": _s(e.get("user"), 64),
                      "host": _s(e.get("host"), 64), "count": cnt, "msg": _s(e.get("msg"), 160)}
                k = self._key(ev)
                if k in self._seen:
                    continue
                self._seen.add(k)
                self.events.append(ev)
                n += 1
            self.events.sort(key=lambda e: e["t"])
            del self.events[:-MAX_EVENTS]
            if len(self._seen) > 5000:
                self._seen = {self._key(e) for e in self.events[-500:]}
            self.server = {"host": host, "ip": _s(ip, 60), "seen": now, "file": _s(b.get("file"), 200),
                           "version": _s(b.get("version"), 40)}
            self._save()
        return n

    def current(self) -> List[Dict[str, Any]]:
        """目前借出：從最後一次授權伺服器重開之後，OUT 減 IN。"""
        open_: Dict[tuple, Dict[str, Any]] = {}
        for e in self.events:
            if e["kind"] == "RESTART":
                open_.clear()
                continue
            k = (e["feature"], e["user"], e["host"])
            if e["kind"] == "OUT":
                o = open_.setdefault(k, {"feature": e["feature"], "user": e["user"], "host": e["host"], "count": 0,
                                         "since": e["t"]})
                o["count"] += e["count"]
            elif e["kind"] == "IN" and k in open_:
                open_[k]["count"] -= e["count"]
                if open_[k]["count"] <= 0:
                    open_.pop(k)
        return sorted(open_.values(), key=lambda o: o["since"])

    def view(self, labels: Optional[Dict[str, str]] = None, limit: int = 300) -> Dict[str, Any]:
        labels = labels or {}
        with self.lock:
            evs = list(self.events[-limit:])
            cur = self.current()
            srv = dict(self.server)

        def who(x: Dict[str, Any]) -> Dict[str, Any]:
            key = f"{x['host'].lower()}@{x['user'].lower()}"
            return dict(x, key=key, label=labels.get(key, ""))
        if srv:
            srv["online"] = time.time() - float(srv.get("seen") or 0) < 120
        return {"server": srv, "current": [who(x) for x in cur], "events": [who(x) for x in reversed(evs)]}
