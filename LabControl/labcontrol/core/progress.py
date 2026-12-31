"""儀器讀一條曲線的進度：量到第幾點、過了多久、還要多久（給畫面顯示；讀的時候不碰儀器）。

driver 開始讀時建立一個 ReadProgress 放在 ``Instrument.read_progress``，用 ``with`` 包住量測那一段；
讀完之後留著（``active`` 是 False），``elapsed`` 就是這次量了多久。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

#: 比這個短的讀取不顯示進度（秒）：一直重複讀的時候才不會閃
SHOW_S = 1.0


@dataclass
class ReadProgress:
    what: str                                # 掃頻 / 頻譜 / 時域
    expect: float                            # 預計要多久（s，只算儀器量測）
    points: int = 0                          # 一條有幾點（時域：0）
    averages: int = 1
    waiting: str = ""                        # 超過預計時間還沒好，是在等什麼
    done: int = 0                            # 儀器回報量完幾次（點 × 平均）；時域沒有這個數字
    total: int = 0
    started: float = field(default_factory=lambda: time.monotonic())
    finished: Optional[float] = None

    def __enter__(self) -> "ReadProgress":
        self.started, self.finished = time.monotonic(), None
        return self

    def __exit__(self, *_exc) -> None:
        self.finished = time.monotonic()

    @property
    def active(self) -> bool:
        return self.finished is None

    def update(self, done: int, total: int) -> None:
        self.done, self.total = int(done), int(total)

    @property
    def elapsed(self) -> float:
        return (time.monotonic() if self.finished is None else self.finished) - self.started

    @property
    def fraction(self) -> float:
        """0–1。儀器有回報就用回報的，沒有就用時間算（最多 99%：還沒讀到就不算完）。"""
        if self.total > 0 and self.done > 0:
            return min(1.0, self.done / self.total)
        return min(0.99, self.elapsed / self.expect) if self.expect > 0 else 0.0

    @property
    def left(self) -> Optional[float]:
        """還要幾秒；已經超過預計時間、儀器也沒有回報 → None。"""
        frac, t = self.fraction, self.elapsed
        if self.total > 0 and self.done > 0:
            # 一開始回報的點數太少，用預計時間；量到 5% 以後用實際的速度
            return t * (1 - frac) / frac if frac >= 0.05 else self.expect * (1 - frac)
        return self.expect - t if t < self.expect else None

    @property
    def visible(self) -> bool:
        return max(self.expect, self.elapsed) >= SHOW_S

    def text(self) -> str:
        left = self.left
        tail = f"，剩 {seconds(left)}" if left is not None else ""
        if self.points:
            n = f"{self.points} 點" + (f" × {self.averages} 次平均" if self.averages > 1 else "")
            if self.total > 0 and self.done > 0:
                n = f"{self.done}/{self.total} 點" if self.averages <= 1 else f"{self.done}/{self.total}，{n}"
            return f"{self.what} {self.fraction:.0%}（{n}）{tail}"
        if left is None:
            return f"{self.what} 已讀 {seconds(self.elapsed)}（預計 {seconds(self.expect)}）" + \
                (f"，{self.waiting}" if self.waiting else "")
        return f"{self.what} {seconds(self.elapsed)} / {seconds(self.expect)}{tail}"


def seconds(t: float) -> str:
    """3.2 s、1:05、1:02:03"""
    t = max(0.0, float(t))
    if t < 60:
        return f"{t:.1f} s"
    s = int(round(t))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"
