"""脈衝結束後的衰減：複數指數擬合 → 腔的壽命、κ、Q、共振頻率離載波多遠。

解調後的波形在脈衝結束後是 z(t) = A·exp[(−1/τ + i2πΔ)(t − t0)]：振幅以 τ 衰減，Δ = 共振頻率 − 載波。
κ/2π = 1/(πτ)（跟 S21 上的線寬同一個量），光子壽命 1/κ = τ/2，Q = f0 ÷ (κ/2π)。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .errors import LabControlError

MIN_POINTS = 6


class FitFailed(LabControlError):
    pass


@dataclass
class Ringdown:
    t0: float                    # 擬合的範圍（s）
    t1: float
    amp: complex                 # t0 時的值
    tau: float                   # 振幅衰減到 1/e 的時間（s）
    tau_err: float
    delta: float                 # 共振頻率 − 載波（Hz）
    delta_err: float
    r2: float

    @property
    def kappa(self) -> float:
        """κ/2π（Hz）。"""
        return 1 / (math.pi * self.tau)

    @property
    def lifetime(self) -> float:
        """能量（光子）壽命 1/κ（s）。"""
        return self.tau / 2

    def q(self, carrier: float) -> float:
        return (carrier + self.delta) / self.kappa

    def curve(self, t: np.ndarray) -> np.ndarray:
        return self.amp * np.exp((-1 / self.tau + 2j * np.pi * self.delta) * (np.asarray(t, float) - self.t0))


def tail_start(t: np.ndarray, z: np.ndarray, pulse_s: Optional[float]) -> float:
    """衰減從哪裡開始：脈衝長度 ＋ 0.05–0.7 µs（訊號經過儀器內部與線路的延遲）之間變化最快的地方之後一點。

    不知道脈衝長度 → 整段裡最後一個明顯的變化。"""
    t, z = np.asarray(t, float), np.asarray(z)
    if t.size < MIN_POINTS:
        return float(t[0]) if t.size else 0.0
    d, dt = np.abs(np.diff(z)), (t[-1] - t[0]) / (t.size - 1)
    if pulse_s is None:
        look = np.ones(d.size, bool)
    else:
        look = (t[1:] >= pulse_s + 0.05e-6) & (t[1:] <= pulse_s + 0.7e-6)
    if not look.any():
        return float(t[0]) if pulse_s is None or t[0] > pulse_s else float(t[-1])
    big = look & (d > 0.3 * d[look].max())
    i = int(np.nonzero(big)[0][-1]) + 1
    if d[look].max() < 4 * np.median(d):                     # 沒有明顯的邊：用一般的內部延遲
        return float((pulse_s or 0.0) + 0.25e-6)
    return float(t[i] + dt)


def fit(t: np.ndarray, z: np.ndarray, t0: float, t1: Optional[float] = None) -> Ringdown:
    """在 [t0, t1] 擬合。沒有衰減的訊號（太小、太短、不是指數）→ FitFailed，說明原因。"""
    from scipy.optimize import least_squares

    t, z = np.asarray(t, float), np.asarray(z, complex)
    on = (t >= t0) & (t <= (t[-1] if t1 is None else t1)) & np.isfinite(z)
    n = int(on.sum())
    if n < MIN_POINTS:
        raise FitFailed(f"範圍裡只有 {n} 點：把記錄長度加長（要比脈衝多幾個 τ）或時間解析度調細")
    x, y = t[on] - t[on][0], z[on]
    span, dt = x[-1], x[1] - x[0]
    top = np.abs(y).max()
    if top <= 0:
        raise FitFailed("範圍裡沒有訊號")
    # 起始值：大小還在 1/e 以上的那段有多長、相鄰兩點的平均相位差
    below = np.nonzero(np.abs(y) < np.abs(y[:3]).mean() / math.e)[0]
    tau0 = max(x[below[0]] if below.size else span, dt)
    head = max(3, min(n, int(3 * tau0 / dt) + 1))
    delta0 = float(np.angle(np.sum(y[1:head] * np.conj(y[:head - 1])))) / (2 * np.pi * dt)

    def basis(p) -> np.ndarray:
        return np.exp((-math.exp(-p[0]) / tau0 + 2j * np.pi * (delta0 + p[1] / tau0)) * x)

    def resid(p) -> np.ndarray:                              # 振幅是線性的：每次直接算最好的那個
        b = basis(p)
        r = y - np.vdot(b, y) / np.vdot(b, b).real * b
        return np.concatenate([r.real, r.imag]) / top
    try:
        s = least_squares(resid, [0.0, 0.0], bounds=([-5, -np.inf], [5, np.inf]), x_scale=[1.0, 0.1], max_nfev=200)
    except (ValueError, np.linalg.LinAlgError) as e:
        raise FitFailed(f"擬合失敗：{e}") from e
    b = basis(s.x)
    amp = complex(np.vdot(b, y) / np.vdot(b, b).real)
    tau, delta = tau0 * math.exp(s.x[0]), delta0 + s.x[1] / tau0
    left = float(np.sum(s.fun ** 2))
    r2 = 1 - left / float(np.sum(np.abs(y / top) ** 2))
    if tau > 20 * span or tau < 0.3 * dt:
        raise FitFailed("衰減太慢，這一段幾乎沒有變小：記錄長度加長" if tau > span else "衰減太快：時間解析度調細")
    try:
        cov = np.linalg.inv(s.jac.T @ s.jac) * left / max(2 * n - 4, 1)
        e_tau, e_delta = tau * math.sqrt(cov[0, 0]), math.sqrt(cov[1, 1]) / tau0
    except (np.linalg.LinAlgError, ValueError):
        e_tau = e_delta = float("nan")
    if not e_tau < 0.3 * tau:
        raise FitFailed("這一段看不出指數衰減：訊號太小（波形平均加多、功率加大）或範圍不對")
    return Ringdown(float(t[on][0]), float(t[on][-1]), amp, tau, e_tau, delta, e_delta, r2)


def _si(v: float, err: float, scale: float, unit: str) -> str:
    v, err = v / scale, err / scale
    if not math.isfinite(err) or err <= 0:
        return f"{v:.4g} {unit}"
    dec = min(6, max(0, -int(math.floor(math.log10(err)))))             # 誤差留一位
    return f"{v:.{dec}f} ± {err:.{dec}f} {unit}"


def summary(r: Ringdown, carrier: float) -> Tuple[str, ...]:
    """給人看的結果。"""
    ts, tu = (1e-9, "ns") if r.tau < 1e-6 else (1e-6, "µs")
    k = r.kappa
    ks, ku = (1e3, "kHz") if k < 1e6 else (1e6, "MHz")
    ds, du = (1e3, "kHz") if abs(r.delta) < 1e6 else (1e6, "MHz")
    return (f"τ = {_si(r.tau, r.tau_err, ts, tu)}（振幅）", f"光子壽命 1/κ = {r.lifetime / ts:.4g} {tu}",
            f"κ/2π = {_si(k, k * r.tau_err / r.tau, ks, ku)}", f"Q = {r.q(carrier):.4g}",
            f"共振 − 載波 = {_si(r.delta, r.delta_err, ds, du)}")
