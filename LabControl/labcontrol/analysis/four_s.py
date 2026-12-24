"""四個 S 參數一起算：兩個 port 同時輸入時最多能吸收多少、要用什麼輸入、零點各在哪裡。

    [b1]   [Sii Sij] [a1]
    [b2] = [Sji Sjj] [a2]

同樣的總輸入功率，出來的功率比例最小是 σmin²、最大是 σmax²（σ = S 矩陣的奇異值）：

    最多吸收（兩邊同調輸入）  1 − σmin²        只從 port i 輸入  1 − |Sii|² − |Sji|²
    該用的輸入                σmin 對應的右奇異向量：port j 要送 port i 的幾 dB、差幾度

σmin = 0（完全吸收）等於 det S = 0，所以雙通道的 CPAEP 看的是 det S 的兩個零點，不是任何一個 Sij 的。det S 跟 Sij
是同樣形式的式子（極點相同），用同一個擬合（analysis/zeros.py）。每個 Sij 自己的零點也一起列出來：反射與透射的零點
在不同的地方，單看一個會以為是 EP。

四個 S 參數要在同一個校正面上（VNA 做過雙埠校正）。沒有校正時 σmax 可能超過 1（不可能的增益），這裡會提醒。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..core.errors import LabControlError
from ..core.sparams import ports_of
from . import zeros

DET = "det S"
#: 被動元件不會放大；超過這個值（1 = 0 dB）就是校正有問題
MAX_GAIN = 1.03
#: 兩邊的輸入差這麼多 dB 以上：等於只從一邊輸入
ONE_SIDED = 40.0


class FourSError(LabControlError):
    pass


def pairs(names: Sequence[str]) -> List[Tuple[int, int]]:
    """這些通道湊得齊四個 S 參數的 port 組合：[(1, 2), …]。"""
    have = {p for p in (ports_of(n) for n in names) if p}
    ports = sorted({p for pp in have for p in pp})
    return [(a, b) for i, a in enumerate(ports) for b in ports[i + 1:]
            if {(a, a), (a, b), (b, a), (b, b)} <= have]


def names_of(pair: Tuple[int, int]) -> List[str]:
    a, b = pair
    return [f"S{a}{a}", f"S{b}{a}", f"S{a}{b}", f"S{b}{b}"]


@dataclass
class FourS:
    pair: Tuple[int, int]
    f: np.ndarray                      # Hz
    s: Dict[str, np.ndarray]           # 四個 S 參數
    out_min: np.ndarray                # σmin²、σmax²：同調輸入時出來的功率比例
    out_max: np.ndarray
    single: Tuple[np.ndarray, np.ndarray]     # 只從 port a / port b 輸入的吸收率
    ratio_db: np.ndarray               # σmin 的輸入：port b ÷ port a（振幅，dB）
    phase_deg: np.ndarray              # port b − port a
    det: np.ndarray
    fits: Dict[str, zeros.ZeroFit]     # det S 與每個 Sij 的零點（擬合不出來的不在裡面）
    failed: Dict[str, str]             # 擬合不出來的原因

    @property
    def best(self) -> int:
        """吸收最多的那一點。"""
        return int(np.argmin(self.out_min))

    @property
    def absorbed(self) -> float:
        return 1.0 - float(self.out_min[self.best])

    @property
    def gain(self) -> bool:
        """有不可能的增益 → 沒有校正。"""
        return bool(np.sqrt(np.percentile(self.out_max, 90)) > MAX_GAIN)


def analyze(f: Sequence[float], data: Mapping[str, np.ndarray], pair: Optional[Tuple[int, int]] = None,
            half: Optional[float] = None, names: Optional[Sequence[str]] = None) -> FourS:
    """data：{"S11": 複數…}。half：擬合只用吸收最多那一點左右各這麼寬（Hz）。names：只找這幾個的零點（None = 全部，() = 不找）。"""
    by_ports = {ports_of(n): np.asarray(z, complex) for n, z in data.items() if ports_of(n)}
    if pair is None:
        got = pairs(list(data))
        if not got:
            raise FourSError("要同時量四個 S 參數：例如 S11、S21、S12、S22")
        pair = got[0]
    a, b = pair
    f = np.asarray(f, float)
    need = {"aa": (a, a), "ba": (b, a), "ab": (a, b), "bb": (b, b)}
    missing = [f"S{i}{j}" for i, j in need.values() if (i, j) not in by_ports]
    if missing:
        raise FourSError(f"少了 {'、'.join(missing)}：四個 S 參數要一起量")
    z = {k: by_ports[p] for k, p in need.items()}
    if any(v.shape != f.shape for v in z.values()):
        raise FourSError("四個 S 參數的點數跟頻率不一樣長")
    if not all(np.isfinite(v).all() for v in z.values()):
        raise FourSError("四個 S 參數裡有缺資料（NaN）")
    m = np.stack([np.stack([z["aa"], z["ab"]], axis=-1), np.stack([z["ba"], z["bb"]], axis=-1)], axis=-2)
    _u, sv, vh = np.linalg.svd(m)
    v = np.conj(vh[:, 1, :])                                   # σmin 的輸入（a 的振幅, b 的振幅）
    ratio = np.abs(v[:, 1]) / np.maximum(np.abs(v[:, 0]), 1e-15)
    det = z["aa"] * z["bb"] - z["ab"] * z["ba"]
    s = dict(zip(names_of(pair), (z["aa"], z["ba"], z["ab"], z["bb"])))
    r = FourS(pair, f, s, sv[:, 1] ** 2, sv[:, 0] ** 2,
              (1 - np.abs(z["aa"]) ** 2 - np.abs(z["ba"]) ** 2, 1 - np.abs(z["bb"]) ** 2 - np.abs(z["ab"]) ** 2),
              20 * np.log10(np.maximum(ratio, 1e-15)), np.degrees(np.angle(v[:, 1] * np.conj(v[:, 0]))), det, {}, {})
    on = np.ones(f.size, bool) if not half else np.abs(f - f[r.best]) <= half
    for name, y in {DET: det, **s}.items():
        if names is not None and name not in names:
            continue
        try:
            r.fits[name] = zeros.fit_zeros(f[on], y[on])
        except LabControlError as e:
            r.failed[name] = str(e)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as e:
            r.failed[name] = f"算不出來：{e}"
    return r


def summary(r: FourS) -> Tuple[str, ...]:
    a, b = r.pair
    i = r.best
    db = float(r.ratio_db[i])
    use = (f"輸入要 port {b} = port {a} {db:+.2f} dB、相位差 {r.phase_deg[i]:+.1f}°" if abs(db) < ONE_SIDED
           else f"只要從 port {b if db > 0 else a} 輸入（另一邊不用送）")
    out = [f"兩邊一起輸入最多吸收 {100 * r.absorbed:.2f}%（{r.f[i] / 1e9:.6f} GHz，出來的剩 "
           f"{10 * math.log10(max(float(r.out_min[i]), 1e-15)):.1f} dB）",
           use,
           f"只從 port {a} 吸收 {100 * r.single[0][i]:.1f}%、只從 port {b} {100 * r.single[1][i]:.1f}%"]
    if r.gain:
        out.insert(0, f"⚠ 出來的功率比進去的多（{10 * math.log10(float(r.out_max.max())):.1f} dB）：VNA 沒有做雙埠校正，下面的比例不可信")
    return tuple(out)


def zero_rows(r: FourS) -> List[Tuple[str, str]]:
    """每個量的零點各在哪裡：[(名稱, 說明)…]，det S 在最前面。"""
    out = []
    for name in (DET, *r.s):
        if name in r.fits:
            out.append((name, "，".join(zeros.summary(r.fits[name]))))
        elif name in r.failed:
            out.append((name, f"⚠ {r.failed[name]}"))
    return out
