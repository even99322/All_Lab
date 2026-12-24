"""一條複數 S 參數 → 兩個零點、兩個極點與它們相距多少（即時圖、整批分析、四個 S 參數共用）。

    S(f) = A·e^{−2πifτ}·(f − z1)(f − z2) / ((f − p1)(f − p2))

線路延遲、整體增益一起擬合，所以沒有去背也能用；加上去的漏訊不行，要先扣（analysis/leak.py）。
看不出第二個模態時改用一個零點、一個極點的式子（BIC 差 10 以上才算看得出來）。

慣例 e^{+iωt}（VNA）：極點虛部 > 0；零點虛部 > 0 = 損耗比耦合大（欠耦合）、< 0 = 過耦合、0 = 在實頻率軸上（完全吸收）。
CPAEP／RSMEP = 兩個零點重合，而且重合在實頻率軸上。一次擬合約 0.05 秒。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from ..core.errors import LabControlError
from .ep import fit as epfit
from .ep.metrics import model_metrics

NAN = float("nan")
MIN_POINTS = 20
#: 一個起點最多疊代幾次（一般 20 次以內就收斂，多的是在磨最後幾位）
MAX_NFEV = 100
#: 殘差 ÷ |S| 超過這個值：式子跟資料對不起來，不要採用
MAX_RESIDUAL = 0.1
#: 離實軸多近算「在實軸上」（Hz；誤差比它大時用誤差）
ON_AXIS = 10e3


class ZerosFailed(LabControlError):
    pass


@dataclass
class ZeroFit:
    f: np.ndarray                      # 擬合用的頻率（Hz）與資料
    s: np.ndarray
    fit: np.ndarray
    zeros: List[complex]               # 由低到高（Hz）；虛部見模組說明
    poles: List[complex]
    zero_err: float                    # 一個零點時的標準誤差（兩個時看 gap、center）
    center: complex                    # 零點中心
    center_err: Tuple[float, float]    # 實部、虛部
    gap: float                         # 兩個零點相距（分不開時 NaN）
    gap_err: float
    gap_max: float                     # 相距的上限（2σ）；只有一個零點時 NaN
    residual: float                    # 殘差 ÷ |S|

    @property
    def single(self) -> bool:
        """只看得出一個零點。"""
        return len(self.zeros) == 1

    @property
    def apart(self) -> bool:
        return math.isfinite(self.gap)

    @property
    def on_axis(self) -> bool:
        """零點中心在實頻率軸上（誤差內）。"""
        return abs(self.center.imag) < max(ON_AXIS, 2 * self.center_err[1] if math.isfinite(self.center_err[1]) else 0.0)

    @property
    def inside(self) -> List[complex]:
        """在頻率範圍內的零點（離實軸也不超過範圍的一半）；其他的只是用來描述背景的彎曲。"""
        half = (self.f[-1] - self.f[0]) / 2
        return [z for z in self.zeros if self.f[0] <= z.real <= self.f[-1] and abs(z.imag) <= half]

    @property
    def bad(self) -> str:
        """不要採用的原因（沒有 → 空字串）。"""
        if self.residual > MAX_RESIDUAL:
            return "擬合跟資料差很多（多於兩個模態或背景不平），不要採用"
        return "有零點落在範圍外" if len(self.inside) < len(self.zeros) else ""

    @property
    def dip(self) -> Tuple[float, float]:
        """谷底：(頻率, dB)。"""
        i = int(np.argmin(np.abs(self.s)))
        return float(self.f[i]), 20 * math.log10(max(abs(self.s[i]), 1e-15))

    def verdict(self) -> str:
        if self.single:
            return "一個零點"
        return "兩個零點分開" if self.apart else "兩個零點分不開"


def fit_zeros(f: np.ndarray, s: np.ndarray) -> ZeroFit:
    f, s = np.asarray(f, float), np.asarray(s, complex)
    if f.size < MIN_POINTS:
        raise ZerosFailed(f"範圍內只有 {f.size} 點，至少要 {MIN_POINTS} 點")
    if not np.isfinite(s).all():
        raise ZerosFailed("這一條有缺資料（NaN）")
    if not np.abs(s).max() > 0:
        raise ZerosFailed("這一條全是 0")
    f0, half = (f[0] + f[-1]) / 2, (f[-1] - f[0]) / 2
    scale = float(np.median(np.abs(s))) or float(np.abs(s).max())
    x, y = (f - f0) / half, s / scale
    two = epfit.fit_free(x, y, n_starts=3, max_nfev=MAX_NFEV, exact=True)
    if two is None or not two.converged:
        raise ZerosFailed("擬合沒有收斂：把頻率範圍縮到谷底附近")
    one = epfit.fit_one_one(x, y, max_nfev=MAX_NFEV, exact=True)
    n = 2 * f.size

    def bic(m) -> float:
        return n * math.log(max(m.cost, 1e-300) / n) + m.n_params * math.log(n)
    single = one is not None and one.converged and bic(one) < bic(two) + 10
    mf = one if single else two
    m = model_metrics(mf, f0, half)
    zs, ps = (sorted((complex(r) for r in m[k]), key=lambda c: c.real) for k in ("zeros_Hz", "poles_Hz"))
    fit = mf.predict() * scale
    resid = float(np.sqrt(np.mean(np.abs(fit - s) ** 2)) / np.sqrt(np.mean(np.abs(s) ** 2)))
    if single:
        e = NAN
        if mf.cov is not None:                                       # z = −a0/a1
            sd = np.sqrt(np.clip(np.diag(mf.cov), 0, None))
            a1, a0 = complex(mf.params[1], mf.params[2]), complex(mf.params[3], mf.params[4])
            e = half * math.hypot(math.hypot(sd[3], sd[4]) / abs(a1), abs(a0) / abs(a1) ** 2 * math.hypot(sd[1], sd[2])) / math.sqrt(2)
        return ZeroFit(f, s, fit, zs, ps, e, zs[0], (e, e), NAN, NAN, NAN, resid)
    u = m.get("uncertainty") or {}
    top, low = u.get("zero_gap_upper_Hz", NAN), u.get("zero_gap_lower_Hz", NAN)
    apart = math.isfinite(low) and low > 0
    return ZeroFit(f, s, fit, zs, ps, NAN, complex(m["zero_centroid_Hz"]),
                   (u.get("centroid_real_sd_Hz", NAN), u.get("centroid_imag_sd_Hz", NAN)),
                   m["zero_gap_Hz"] if apart else NAN, (top - low) / 4 if apart else NAN, top, resid)     # 上下限各是 2σ


def window(f: np.ndarray, s: np.ndarray, half: Optional[float]) -> np.ndarray:
    """只留谷底左右各 half（Hz）；None 或 0 → 整條。回傳遮罩。"""
    f = np.asarray(f, float)
    if not half:
        return np.ones(f.size, bool)
    return np.abs(f - f[int(np.argmin(np.abs(s)))]) <= half


def mhz(v: float, err: float = NAN) -> str:
    """MHz，位數看誤差：0.82 ± 0.01。"""
    if math.isfinite(err) and err > 0:
        d = min(5, max(2, 1 - math.floor(math.log10(err / 1e6))))
        return f"{v / 1e6:.{d}f} ± {max(err / 1e6, 10.0 ** -d):.{d}f}"
    return f"{v / 1e6:.3f}"


def side(z: complex, err: float) -> str:
    """零點在實軸哪一邊的意思。"""
    if abs(z.imag) < max(ON_AXIS, 2 * err if math.isfinite(err) else 0.0):
        return "在實軸上"
    return "欠耦合" if z.imag > 0 else "過耦合"


def summary(r: ZeroFit) -> Tuple[str, ...]:
    """一行結果：先講相距多少、離實軸多遠，再列零點。"""
    if r.residual > 0.7:
        return ("幾乎只有雜訊，看不出零點",)
    if r.residual > MAX_RESIDUAL:
        return (f"⚠ {r.bad}（殘差 {100 * r.residual:.0f}%）",)
    if len(r.inside) < len(r.zeros):
        if not r.inside:
            return ("範圍內沒有零點",)
        z = r.inside[0]
        return (f"範圍內只有一個零點：{z.real / 1e9:.6f} GHz", f"離實軸 {mhz(z.imag)} MHz（{side(z, NAN)}）")
    im = f"離實軸 {mhz(r.center.imag, r.center_err[1])} MHz（{side(r.center, r.center_err[1])}）"
    if r.single:
        out = [f"看得出一個零點：{r.center.real / 1e9:.6f} GHz", im]
    elif r.apart:
        out = [f"兩個零點相距 {mhz(r.gap, r.gap_err)} MHz", f"中心{im}"]
        out += [f"零點 {i}：{z.real / 1e9:.6f} GHz，虛部 {mhz(z.imag)} MHz" for i, z in enumerate(r.zeros, 1)]
    else:
        out = [f"兩個零點分不開（相距不到 {mhz(r.gap_max)} MHz）", f"中心 {r.center.real / 1e9:.6f} GHz，{im}"]
        if r.on_axis:
            out[0] += "，而且在實軸上：可能是 EP"
    return tuple(out)
