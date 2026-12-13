"""每一點的時間分解（測試版）：量測執行緒在每一點開始時 reset()，驅動程式在量測中用 span() 記下
各段花的時間（例如 VNA 等掃描完成、讀數據、等通訊鎖），Runner 在這一點結束時 take() 收回。

只在呼叫 reset() 的執行緒（量測執行緒）累計；其他執行緒（即時數據、遠端）呼叫 span() 不會記到。
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Dict, Iterator, Optional

_tl = threading.local()


def reset() -> None:
    _tl.d = {}


def add(key: str, seconds: float) -> None:
    d: Optional[Dict[str, float]] = getattr(_tl, "d", None)
    if d is not None:
        d[key] = d.get(key, 0.0) + seconds


def take() -> Dict[str, float]:
    d = getattr(_tl, "d", None) or {}
    _tl.d = None
    return d


@contextmanager
def span(key: str) -> Iterator[None]:
    t = time.perf_counter()
    try:
        yield
    finally:
        add(key, time.perf_counter() - t)
