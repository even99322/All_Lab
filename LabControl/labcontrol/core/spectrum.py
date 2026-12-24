"""頻譜的譜線與頻率梳：找出高過雜訊底的峰，看它們是不是等間隔。

每一格的功率是「積分 1/RBW 這麼久」量出來的，一條很強的單頻線會在旁邊留下 sinc² 的旁瓣（間隔剛好是 RBW，很像頻率梳）。
所以從最強的線開始找，已經找到的線旁邊要高過它的旁瓣才算新的線。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

#: 線要高過雜訊底多少 dB；旁瓣的估計再放寬幾倍；最多找幾條
FLOOR_DB, SIDE_MARGIN, MAX_LINES = 8.0, 3.0, 60


@dataclass
class Comb:
    lines: List[Tuple[float, float]]           # (頻率 Hz, 功率 mW)，頻率由小到大
    floor: float                               # 每一格的雜訊底（mW）
    rbw: float
    spacing: float = float("nan")              # 梳齒間隔（Hz）
    spacing_err: float = float("nan")
    teeth: List[int] = field(default_factory=list)      # 哪幾條線在等間隔的格子上（lines 的索引）
    instrument: List[int] = field(default_factory=list)  # 落在合成器中心的線：多半是儀器自己的

    @property
    def is_comb(self) -> bool:
        return len(self.teeth) >= 3

    @property
    def strongest(self) -> Tuple[float, float]:
        return max(self.lines, key=lambda v: v[1]) if self.lines else (float("nan"), 0.0)


def _dbm(mw: float) -> float:
    return 10 * math.log10(max(mw, 1e-30))


def find_lines(f: np.ndarray, mw: np.ndarray, rbw: float, averages: int = 100) -> Tuple[List[Tuple[float, float]], float]:
    """→ ([(頻率, 功率)…], 雜訊底)。averages：功率平均幾次（次數少時雜訊的起伏大，門檻要高一點）。"""
    f, mw = np.asarray(f, float), np.asarray(mw, float)
    ok = np.isfinite(mw)
    f, mw = f[ok], mw[ok]
    if f.size < 5:
        return [], float("nan")
    floor = float(np.median(mw))
    n = max(1, int(averages))
    limit = np.full(f.size, floor * max(10 ** (FLOOR_DB / 10), 1 + 6 / math.sqrt(n) + 14 / n))
    out: List[Tuple[float, float]] = []
    left = mw.copy()
    while len(out) < MAX_LINES:
        i = int(np.argmax(np.where(left > limit, left, -np.inf)))
        if not left[i] > limit[i]:
            break
        near = np.abs(f - f[i]) <= 0.75 * rbw
        w = mw[near]
        f0, p0 = float(np.sum(f[near] * w) / np.sum(w)), float(w.max())
        out.append((f0, p0))
        d = np.abs(f - f0) / rbw
        side = np.where(d < 1.2, np.inf, SIDE_MARGIN * p0 / (np.pi * np.maximum(d, 0.5)) ** 2)
        limit = limit + side
    return sorted(out), floor


def _grid(x: np.ndarray, w: np.ndarray, gap: float, tol: float):
    """間隔是 gap 左右時，哪些線在格子上。以最強的線為 0，用最小平方修正間隔。→ (在格子上的索引, 間隔, 誤差)"""
    k0 = int(np.argmax(w))
    on, err, base = np.zeros(x.size, bool), float("nan"), x[k0]
    for _ in range(4):
        k = np.round((x - base) / gap)
        off = np.abs(x - base - k * gap)
        on = off <= tol
        uniq = np.unique(k[on])
        if uniq.size < 3:
            return [], gap, err
        A = np.stack([np.ones(int(on.sum())), k[on]], axis=1)
        sol, *_ = np.linalg.lstsq(A, x[on], rcond=None)
        base, gap = float(sol[0]), float(sol[1])
        r = x[on] - A @ sol
        s = math.sqrt(float(np.sum(r ** 2)) / max(int(on.sum()) - 2, 1) + (0.05 * tol) ** 2)
        err = s / math.sqrt(float(np.sum((k[on] - k[on].mean()) ** 2)))
    return list(np.nonzero(on)[0]), gap, err


def find_comb(f: np.ndarray, mw: np.ndarray, rbw: float, averages: int = 100, synth_grid: float = 200e6) -> Comb:
    lines, floor = find_lines(f, mw, rbw, averages)
    out = Comb(lines, floor, rbw)
    out.instrument = [i for i, (v, _p) in enumerate(lines) if abs(v - round(v / synth_grid) * synth_grid) < rbw]
    use = [i for i in range(len(lines)) if i not in out.instrument]
    if len(use) < 3:
        return out
    x, w = np.array([lines[i][0] for i in use]), np.array([lines[i][1] for i in use])
    tol = 0.4 * rbw
    best: Tuple[int, float, list, float] = (0, 0.0, [], float("nan"))
    for gap in sorted({round(float(d), 3) for d in np.diff(x)}):
        if gap < 1.5 * rbw:
            continue
        on, g, err = _grid(x, w, gap, tol)
        slots = (x[on].max() - x[on].min()) / g + 1 if on else 0
        if len(on) >= 3 and len(on) >= 0.5 * slots and (len(on), g) > best[:2]:    # 一半以上的格子有線才算，不然間隔小就一定對得上
            best = (len(on), g, on, err)
    if best[0]:
        out.teeth, out.spacing, out.spacing_err = [use[i] for i in best[2]], best[1], best[3]
    return out


def summary(c: Comb) -> Tuple[str, ...]:
    if not c.lines:
        return ("沒有高過雜訊底的譜線",)
    f0, p0 = c.strongest
    real = len(c.lines) - len(c.instrument)
    if c.is_comb:
        u, s = ("MHz", 1e6) if c.spacing >= 1e6 else ("kHz", 1e3)
        head = f"頻率梳：{len(c.teeth)} 根等間隔，間隔 {c.spacing / s:.6g} ± {c.spacing_err / s:.2g} {u}"
        if real > len(c.teeth):
            head += f"（另外 {real - len(c.teeth)} 條不在格子上）"
    else:
        head = f"{real} 條譜線，沒有等間隔的梳齒"
    out = [head, f"最強 {f0 / 1e9:.7g} GHz，{_dbm(p0):.1f} dBm", f"雜訊底 {_dbm(c.floor):.1f} dBm（每格 {c.rbw / 1e3:.4g} kHz）"]
    if c.instrument:
        out.append("合成器中心（200 MHz 的倍數）那一條多半是儀器自己的訊號")
    return tuple(out)
