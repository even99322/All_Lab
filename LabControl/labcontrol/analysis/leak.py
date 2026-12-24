"""循環器漏訊校正：把「port 1 直接漏到 port 2」的訊號從 S21 裡扣掉。

單埠接法（port 1 → 循環器 → 樣品 → 循環器 → port 2）量到的是

    S = L + T·Γ / (1 − M·Γ)

    L  漏訊：沒有經過樣品就到 port 2 的部分            Γ  樣品真正的反射（要的）
    T  去程與回程的損耗、相位、延遲                    M  來源匹配：樣品反射又被循環器彈回樣品的比例

漏訊加進來之後曲線的形狀完全合理，只有零點被搬走，光靠擬合看不出來，一定要另外量。樣品那一端換接已知的東西各量一條：

    50 Ω（Γ = 0） → L        短路（Γ = −1）、開路（Γ = +1） → T、M        沒有 YIG（磁場移開） → 當成 1

一定要有 50 Ω 那一條：S − L 的零點就是 Γ 的零點（T、M 只改高低與極點），所以只量它就能把零點放回原位。
其他的有哪幾條就算到哪裡（how() 說明用了什麼）：
    ＋短路＋開路      L、T、M 都有 → 反射率 |Γ| 也準
    ＋短路或開路      M 當成 0
    ＋沒有 YIG        (S − L) ÷ (沒有 YIG − L)；跟上面的一起有時，結果再除以它的反射 → 只剩 YIG 自己的 r
短路加開路取平均也能估 L，但會混進 T·M（循環器匹配 −20 dB 時就跟 −20 dB 的漏訊一樣大），所以不用。

L、T、M 只在量過的頻率範圍內插值（不外推），插值前先拿掉線路延遲造成的相位轉動。
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..core.errors import LabControlError

LOAD, SHORT, OPEN, BARE = "load", "short", "open", "bare"
#: 要量的標準件（依建議的順序）
KINDS = {LOAD: "50 Ω（匹配負載）", SHORT: "短路", OPEN: "開路", BARE: "沒有 YIG（磁場移開）"}
_GAMMA = {SHORT: -1.0, OPEN: 1.0}
SCHEMA = "labcontrol-leak/1"


class LeakError(LabControlError):
    pass


@dataclass
class Standard:
    """量過的一條標準件。"""

    f: np.ndarray
    s: np.ndarray
    info: Dict[str, Any] = field(default_factory=dict)       # time、averages、settings…

    def __post_init__(self) -> None:
        f, s = np.asarray(self.f, float), np.asarray(self.s, complex)
        if f.ndim != 1 or f.shape != s.shape or f.size < 2:
            raise LeakError("校正用的曲線至少要 2 點，而且頻率與資料一樣長")
        if not (np.isfinite(f).all() and np.isfinite(s).all()):
            raise LeakError("校正用的曲線有缺資料（NaN）")
        order = np.argsort(f, kind="stable")
        self.f, self.s = f[order], s[order]
        if np.any(np.diff(self.f) <= 0):
            raise LeakError("校正用的曲線有重複的頻率")

    def at(self, f: np.ndarray) -> np.ndarray:
        """插值到 f（先確認過在範圍內）。"""
        if f.shape == self.f.shape and np.allclose(f, self.f, rtol=0, atol=1e-3):
            return self.s
        turn = np.angle(np.sum(self.s[1:] * np.conj(self.s[:-1])))            # 相鄰兩點平均轉多少 = 線路延遲
        per_hz = turn / float(np.median(np.diff(self.f)))
        flat = self.s * np.exp(-1j * per_hz * (self.f - self.f[0]))
        out = np.interp(f, self.f, flat.real) + 1j * np.interp(f, self.f, flat.imag)
        return out * np.exp(1j * per_hz * (f - self.f[0]))


@dataclass
class Terms:
    """某些頻率上的 L、T、M、沒有 YIG 時的反射（沒有就 None）。"""

    L: np.ndarray
    T: Optional[np.ndarray]
    M: Optional[np.ndarray]
    bare: Optional[np.ndarray]

    def apply(self, s: np.ndarray) -> np.ndarray:
        d = np.asarray(s, complex) - self.L
        if self.T is not None:
            d = d / (self.T + self.M * d) if self.M is not None else d / self.T
        return d / self.bare if self.bare is not None else d


class LeakCal:
    """一組校正。parameter：校正的是哪個 S 參數（只對它有效）。"""

    def __init__(self, parameter: str = "S21", name: str = "") -> None:
        self.parameter, self.name = parameter, name
        self.standards: Dict[str, Standard] = {}

    def add(self, kind: str, f: Any, s: Any, **info: Any) -> None:
        if kind not in KINDS:
            raise LeakError(f"不認得的標準件「{kind}」")
        info.setdefault("time", time.strftime("%Y-%m-%d %H:%M:%S"))
        self.standards[kind] = Standard(f, s, info)

    # ---- 能做到哪裡 --------------------------------------------------------------------------
    @property
    def ready(self) -> bool:
        return LOAD in self.standards

    @property
    def absolute(self) -> bool:
        """結果是不是反射率（|r| 可以跟 1 比）；只有 50 Ω 時不是。"""
        return self.ready and any(k in self.standards for k in (SHORT, OPEN, BARE))

    def how(self) -> str:
        have = self.standards
        if not self.ready:
            return "還不能用：先量「50 Ω」那一條"
        if SHORT in have and OPEN in have:
            text = "漏訊、線路損耗、來源匹配都校正"
        elif SHORT in have or OPEN in have:
            text = "扣漏訊與線路損耗（來源匹配當成理想）"
        elif BARE in have:
            return "扣漏訊，再除以沒有 YIG 的那一條"
        else:
            return "只扣漏訊：零點的位置已經可信，高低還不是反射率"
        return text + ("，再除以沒有 YIG 時的反射" if BARE in have else "")

    def range(self) -> Tuple[float, float]:
        """每一條都有量到的頻率範圍。"""
        if not self.standards:
            raise LeakError("還沒有量任何標準件")
        return max(d.f[0] for d in self.standards.values()), min(d.f[-1] for d in self.standards.values())

    def covers(self, f: Any) -> bool:
        f = np.asarray(f, float)
        lo, hi = self.range()
        tol = 0.01 * max(float(np.median(np.diff(d.f))) for d in self.standards.values())
        return bool(f.size) and float(f.min()) >= lo - tol and float(f.max()) <= hi + tol

    # ---- 計算 --------------------------------------------------------------------------------
    def terms(self, f: Any) -> Terms:
        if not self.ready:
            raise LeakError(self.how())
        f = np.asarray(f, float)
        if not self.covers(f):
            lo, hi = self.range()
            raise LeakError(f"校正只量了 {lo / 1e9:.6g}–{hi / 1e9:.6g} GHz，現在的範圍超出去了：用現在的範圍重新量一次標準件")
        got = {k: d.at(f) for k, d in self.standards.items()}
        L = got[LOAD]
        T: Optional[np.ndarray] = None
        M: Optional[np.ndarray] = None
        ref = {k: got[k] - L for k in _GAMMA if k in got}
        if len(ref) == 2:                                           # a = −T/(1+M)、b = T/(1−M)
            a, b = ref[SHORT], ref[OPEN]
            M = (a + b) / _nonzero(b - a, "短路與開路量到的一樣")
            T = -a * (1 + M)
        elif ref:
            k, d = next(iter(ref.items()))
            T = d / _GAMMA[k]
        if T is not None:
            _nonzero(T, "標準件的反射跟漏訊一樣大")
        out = Terms(L, T, M, None)
        if BARE in got:
            bare = out.apply(got[BARE])
            out.bare = _nonzero(bare, "「沒有 YIG」跟漏訊一樣")
        return out

    def apply(self, f: Any, s: Any) -> np.ndarray:
        """量到的 S → 扣掉漏訊之後的反射。"""
        return self.terms(f).apply(np.asarray(s))

    def leak(self, f: Any) -> np.ndarray:
        """漏訊 L（跟量到的 S 同單位）。"""
        return self.terms(f).L

    def isolation_db(self) -> Optional[Tuple[float, float]]:
        """漏訊比全反射低幾 dB：(中位數, 最差的頻率)；沒有全反射的標準件 → None。"""
        if not self.absolute:
            return None
        d = next(self.standards[k] for k in KINDS if k in self.standards)
        lo, hi = self.range()
        f = d.f[(d.f >= lo) & (d.f <= hi)]
        if f.size < 2:
            return None
        t = self.terms(f)
        full = np.abs(t.T) if t.T is not None else np.abs(t.bare)
        db = 20 * np.log10(np.maximum(full, 1e-15) / np.maximum(np.abs(t.L), 1e-15))
        return float(np.median(db)), float(db.min())

    def summary(self) -> str:
        if not self.standards:
            return "還沒有量任何標準件"
        if not self.ready:
            return self.how()
        try:
            lo, hi = self.range()
            iso = self.isolation_db()
        except LeakError as e:
            return str(e)
        text = f"{self.parameter}，{lo / 1e9:.6g}–{hi / 1e9:.6g} GHz：{self.how()}"
        if iso is not None:
            text += f"。漏訊比全反射低 {iso[0]:.1f} dB（最差的頻率 {iso[1]:.1f} dB）"
        return text

    # ---- 存讀 --------------------------------------------------------------------------------
    def save(self, path: str | Path) -> Path:
        path = Path(path)
        if path.suffix.lower() != ".npz":
            path = path.with_name(path.name + ".npz")
        path.parent.mkdir(parents=True, exist_ok=True)
        head = {"schema": SCHEMA, "parameter": self.parameter, "name": self.name or path.stem,
                "standards": {k: d.info for k, d in self.standards.items()}}
        arrays = {f"{k}_{n}": v for k, d in self.standards.items() for n, v in (("f", d.f), ("s", d.s))}
        tmp = path.with_name(path.name + ".part")
        with open(tmp, "wb") as fh:
            np.savez_compressed(fh, head=np.array(json.dumps(head, ensure_ascii=False, default=str)), **arrays)
        tmp.replace(path)
        return path

    @classmethod
    def load(cls, path: str | Path) -> "LeakCal":
        path = Path(path)
        try:
            with np.load(path, allow_pickle=False) as z:
                head = json.loads(str(z["head"]))
                if head.get("schema") != SCHEMA:
                    raise ValueError("schema")
                cal = cls(str(head.get("parameter") or "S21"), str(head.get("name") or path.stem))
                for k, info in (head.get("standards") or {}).items():
                    if k in KINDS:
                        cal.standards[k] = Standard(z[f"{k}_f"], z[f"{k}_s"], dict(info or {}))
        except LeakError:
            raise
        except Exception as e:  # noqa: BLE001 — 不是校正檔、壞掉的檔
            raise LeakError(f"{path.name} 不是漏訊校正檔，或檔案壞了") from e
        return cal


def _nonzero(a: np.ndarray, why: str) -> np.ndarray:
    top = float(np.abs(a).max()) if a.size else 0.0
    if not math.isfinite(top) or top <= 0 or float(np.abs(a).min()) < 1e-6 * top:
        raise LeakError(f"校正算不出來：{why}，請重新量標準件")
    return a


def cal_files(folder: Path) -> List[Path]:
    """存過的校正（新的在前）。"""
    try:
        return sorted(folder.glob("*.npz"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
