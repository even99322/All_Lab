"""SHFQC+ 的輸入範圍比輸出功率低時先問（套用設定、改量測方塊、開始量測共用）。"""
from __future__ import annotations

from typing import List, Optional

from PyQt6 import QtWidgets

from ...core import qa_range
from ...scheme.compile import LowInput

MATCH, KEEP = "match", "keep"
#: 這次開著程式期間選過「照樣用」的 (儀器, 功率, 輸入範圍)：同一組不再問
_kept: set = set()


def _key(x: LowInput) -> tuple:
    return x.instrument, round(x.power, 3), round(x.input_range, 3)


def choose(*args) -> str:
    from .workbench.dialogs import choose as real

    return real(*args)


def ask(parent: Optional[QtWidgets.QWidget], low: List[LowInput]) -> str:
    """→ MATCH（改成跟輸出一樣）、KEEP（照樣用；沒有要問的也是）、空字串（取消）。"""
    low = list({_key(x): x for x in low if _key(x) not in _kept}.values())
    if not low:
        return KEEP
    lines = [f"{x.label} 的 QA 輸出是 {x.power:g} dBm，輸入範圍只有 {x.input_range:g} dBm。" for x in low]
    need = max(x.power - x.input_range for x in low)
    text = "\n".join(lines) + (f"\n\n從輸出到輸入的線路，衰減不到 {need:g} dB 的話，輸入會過載："
                               "波形失真，也可能損壞儀器。")
    options = []
    if all(x.fixable for x in low):
        to = "、".join(dict.fromkeys(f"{qa_range.match(x.power):g} dBm" for x in low))
        options.append((MATCH, f"輸入範圍改成 {to}（跟輸出一樣）"))
    options.append((KEEP, "衰減夠，照樣用"))
    what = choose(parent, "輸入範圍比輸出功率低", text, options)
    if what == KEEP:
        _kept.update(_key(x) for x in low)
    return what


def check(parent: Optional[QtWidgets.QWidget], instrument: str, power: float, rng: float, label: str = "SHFQC+") -> Optional[float]:
    """要寫進儀器的功率與輸入範圍 → 該用的輸入範圍（沒有太低、或照樣用就是原來的）；取消 → None。"""
    if not qa_range.too_low(power, rng):
        return rng
    what = ask(parent, [LowInput(instrument, label, power, rng)])
    return qa_range.match(power) if what == MATCH else rng if what else None
