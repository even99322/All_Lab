"""SHFQC+ 的 QA 輸入範圍與輸出功率（純邏輯）。

兩個在儀器裡是各自獨立的設定。輸入範圍比輸出功率低時，線路裡沒有足夠的衰減就會過載（波形失真，也可能損壞輸入端），
所以預設讓輸入範圍跟著輸出功率，使用者自己設得比較低時先問。
"""
from __future__ import annotations

import math
from typing import Optional

IN_RANGE = (-50.0, 10.0)     # 輸入功率範圍（RF path），5 dB 一級


def db_step(v: float, lo: float, hi: float, up: bool = True) -> float:
    """取 5 dB 一級（up：不小於 v 的最小一級）並限制在範圍內。"""
    s = math.ceil(v / 5 - 1e-9) * 5 if up else round(v / 5) * 5
    return float(min(hi, max(lo, s)))


def match(power: float) -> float:
    """跟輸出功率一樣的輸入範圍（dBm）：不小於功率的最小一級。"""
    return db_step(float(power), *IN_RANGE)


def too_low(power: float, input_range: float) -> bool:
    """儀器實際用的輸入範圍（進位到 5 dB 一級）比輸出功率低。"""
    return db_step(float(input_range), *IN_RANGE) < float(power) - 1e-9


def paired(power: float, input_range: float) -> bool:
    """輸入範圍現在就是跟輸出一樣的那一級。"""
    return db_step(float(input_range), *IN_RANGE) == match(power)


def follow(old_power: float, input_range: float, new_power: float) -> Optional[float]:
    """改了輸出功率：輸入範圍本來跟輸出一樣 → 跟著改成這個值；使用者設成不一樣的 → None（不動）。"""
    return match(new_power) if paired(old_power, input_range) else None
