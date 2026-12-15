"""兩條通道（實驗室內網、VPN）的選擇與切換。不用 Qt，方便測試。

規則：
* 自動模式（prefer = "auto"）：通道清單的順序就是優先順序（實驗室內網在前）。啟動時兩條同時試，選最前面連得到的。
* 目前的通道連續 FAIL_LIMIT 次連不上 → 換到下一條連得到的（切換）。
* 目前走的不是第一優先（例如在 VPN），但第一優先又連得到了 → 不自動切（切換會重新載入網頁，正在寫的實驗記錄會不見），
  回報 better = 那條，畫面上顯示「實驗室內網可用，切換」讓使用者按。
* 固定模式（prefer = 某個 key）：只用那一條，不切換。
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .hub import HubError, ping as _ping

FAIL_LIMIT = 2
PROBE_TIMEOUT = 3.0           # 0.2.3：2 → 3 秒（328 經校內路由、剛開機網路還沒好）


@dataclass
class Channel:
    key: str
    name: str
    url: str


@dataclass
class Status:
    ok: bool = False
    ms: Optional[float] = None
    error: str = ""
    checked: float = 0.0
    hub: str = ""
    fails: int = 0


@dataclass
class Change:
    old: Optional[str]
    new: Optional[str]
    reason: str = ""


class ChannelManager:
    def __init__(self, channels: List[Dict[str, str]], prefer: str = "auto", last: str = "",
                 ping: Callable[[str, float], Dict] = _ping, now: Callable[[], float] = time.time) -> None:
        self.channels: List[Channel] = [Channel(c["key"], c["name"], c["url"]) for c in channels]
        self.prefer = prefer if prefer in self.keys() else "auto"
        self.last = last
        self._ping = ping
        self._now = now
        self.lock = threading.Lock()
        self.status: Dict[str, Status] = {c.key: Status() for c in self.channels}
        self.current: Optional[str] = None
        self.better: Optional[str] = None

    # ---- 查詢 -------------------------------------------------------------------------
    def keys(self) -> List[str]:
        return [c.key for c in self.channels]

    def channel(self, key: Optional[str]) -> Optional[Channel]:
        return next((c for c in self.channels if c.key == key), None)

    @property
    def base(self) -> str:
        c = self.channel(self.current)
        return c.url if c else ""

    def name(self, key: Optional[str] = None) -> str:
        c = self.channel(key if key is not None else self.current)
        return c.name if c else "離線"

    def order(self) -> List[str]:
        if self.prefer != "auto":
            return [self.prefer]
        return self.keys()

    def hosts(self) -> List[str]:
        """所有通道的主機（內嵌網頁用來判斷「是不是 Hub 的網址」）。"""
        import urllib.parse

        return [urllib.parse.urlsplit(c.url).hostname or "" for c in self.channels]

    # ---- 偵測 -------------------------------------------------------------------------
    def probe(self, key: str) -> Status:
        c = self.channel(key)
        st = self.status.setdefault(key, Status())
        ok, ms, err, hub = False, None, "連不上", ""
        for attempt in range(2):                         # 0.2.3：失敗馬上再試一次（第一個封包常常要等 ARP / 路由）
            try:
                r = self._ping(c.url, PROBE_TIMEOUT)
                ok, ms, err, hub = True, r.get("ms"), "", str(r.get("version") or "")
                break
            except HubError as e:
                err = str(e) or "連不上"
            except Exception as e:  # noqa: BLE001 - 任何錯誤都要記下來，不要讓偵測的執行緒死掉
                err = f"{type(e).__name__}: {e}"
        with self.lock:
            st.ok, st.ms, st.error, st.checked, st.hub = ok, ms, err, self._now(), hub
            st.fails = 0 if ok else st.fails + 1
        return st

    def probe_all(self, keys: Optional[List[str]] = None) -> Dict[str, Status]:
        keys = keys or self.order()
        ts = [threading.Thread(target=self.probe, args=(k,), daemon=True) for k in keys]
        for t in ts:
            t.start()
        for t in ts:
            t.join(PROBE_TIMEOUT * 2 + 3)
        return {k: self.status[k] for k in keys}

    def _first_ok(self, exclude: Optional[str] = None) -> Optional[str]:
        return next((k for k in self.order() if k != exclude and self.status[k].ok), None)

    def start(self) -> Change:
        """啟動：所有通道一起試，選第一優先中連得到的。"""
        self.probe_all()
        old = self.current
        self.current = self._first_ok()
        self.better = None
        if self.current:
            self.last = self.current
        return Change(old, self.current, "start")

    def check(self) -> Optional[Change]:
        """定期呼叫（例如每 10 秒）：目前的通道還在嗎？要不要換？回傳切換（沒換 → None）。"""
        if self.current is None:
            ch = self.start()
            return ch if ch.new else None
        st = self.probe(self.current)
        if not st.ok:
            if st.fails < FAIL_LIMIT:
                return None
            others = [k for k in self.order() if k != self.current]
            if others:
                self.probe_all(others)
            new = self._first_ok(exclude=self.current)
            old, self.current = self.current, new
            self.better = None
            if new:
                self.last = new
            return Change(old, new, "lost")
        # 目前連得上；如果不是第一優先，看看第一優先回來了沒
        first = self.order()[0]
        if first != self.current:
            self.better = first if self.probe(first).ok else None
        else:
            self.better = None
        return None

    def switch(self, key: str) -> Change:
        """使用者按「切換」或選了某一條：確認連得上才換。"""
        st = self.probe(key)
        if not st.ok:
            raise HubError(0, f"{self.name(key)} 連不上：{st.error}")
        old, self.current = self.current, key
        self.last = key
        self.better = None
        return Change(old, key, "user")

    def set_prefer(self, prefer: str) -> None:
        self.prefer = prefer if prefer in self.keys() else "auto"

    def describe(self, detail: bool = False) -> str:
        """detail = True：連不上的寫出原因與位址（登入視窗、設定）。"""
        parts = []
        for c in self.channels:
            st = self.status[c.key]
            if not st.checked:
                parts.append(f"{c.name}：未偵測")
            elif st.ok:
                parts.append(f"{c.name}：✓ {st.ms:.0f} ms" if st.ms is not None else f"{c.name}：✓")
            elif detail:
                parts.append(f"{c.name}：✗ {st.error or '連不上'}（{c.url}）")
            else:
                parts.append(f"{c.name}：✗")
        return ("\n" if detail else "　").join(parts)
