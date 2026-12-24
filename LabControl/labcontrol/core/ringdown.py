"""脈衝結束後的衰減：複數指數擬合 → 腔的壽命、κ、Q、共振頻率離載波多遠。

解調後的波形在脈衝結束後是 z(t) = A·exp[(−1/τ + i2πΔ)(t − t0)]：振幅以 τ 衰減，Δ = 共振頻率 − 載波。
κ/2π = 1/(πτ)（跟 S21 上的線寬同一個量），光子壽命 1/κ = τ/2，Q = f0 ÷ (κ/2π)。

兩個模態（兩顆 YIG、腔＋YIG）用 fit_two：兩個指數相加，得到兩個頻率、兩個 τ；包絡會起伏，起伏週期 = 1 ÷ 分裂。
兩個極點重合（極點的 EP）時不是指數，是 (A + Bt)·exp(−t/τ)：fit_merged。best() 三種都試，選資料支持的最簡單的那一種。
這裡看到的是**極點**；CPAEP / RSMEP 是**零點**重合，要看脈衝期間的回波（core/pulse_response.py）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple, Union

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


@dataclass
class TwoModes:
    """兩個複數極點。merged：分不開（A + Bt 的形狀），兩個 τ、Δ 一樣。"""
    t0: float
    t1: float
    amp: Tuple[complex, complex]        # merged：(A, B)，B 是每秒
    tau: Tuple[float, float]            # 依 Δ 由小到大
    tau_err: Tuple[float, float]
    delta: Tuple[float, float]
    delta_err: Tuple[float, float]
    r2: float
    merged: bool = False

    @property
    def split(self) -> float:
        """兩個模態差多少（Hz）。"""
        return abs(self.delta[1] - self.delta[0])

    @property
    def split_err(self) -> float:
        return math.hypot(*self.delta_err)

    @property
    def period(self) -> float:
        """能量來回一次多久（s）；分不開 → inf。"""
        return 1 / self.split if self.split > 0 else float("inf")

    def curve(self, t: np.ndarray) -> np.ndarray:
        x = np.asarray(t, float) - self.t0
        r = [-1 / a + 2j * np.pi * d for a, d in zip(self.tau, self.delta)]
        if self.merged:
            return (self.amp[0] + self.amp[1] * x) * np.exp(r[0] * x)
        return self.amp[0] * np.exp(r[0] * x) + self.amp[1] * np.exp(r[1] * x)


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


# ---- 兩個模態 --------------------------------------------------------------------------------
def _window(t: np.ndarray, z: np.ndarray, t0: float, t1: Optional[float], least: int):
    t, z = np.asarray(t, float), np.asarray(z, complex)
    on = (t >= t0) & (t <= (t[-1] if t1 is None else t1)) & np.isfinite(z)
    if int(on.sum()) < least:
        raise FitFailed(f"範圍裡只有 {int(on.sum())} 點，兩個模態至少要 {least} 點：時間解析度調細或記錄長度加長")
    x, y = t[on] - t[on][0], z[on]
    if np.abs(y).max() <= 0:
        raise FitFailed("範圍裡沒有訊號")
    return t[on], x, y


def _pencil(x: np.ndarray, y: np.ndarray, order: int = 2) -> np.ndarray:
    """matrix pencil：直接從資料算出 order 個複數速率（1/s），當起始值。"""
    step = max(1, x.size // 240)
    y = y[:y.size // step * step].reshape(-1, step).mean(axis=1)
    dt = (x[1] - x[0]) * step
    k = y.size // 3
    h = np.lib.stride_tricks.sliding_window_view(y, k + 1)
    _u, _s, vh = np.linalg.svd(h, full_matrices=False)
    v = vh[:order].T
    lam = np.linalg.eigvals(np.linalg.pinv(v[:-1]) @ v[1:])
    lam = np.where(np.abs(lam) > 0, lam, 1e-12)
    return np.log(np.abs(lam)) / dt + 1j * np.angle(lam) / dt


def _solve(x: np.ndarray, y: np.ndarray, basis, p0, scale: float):
    """basis(p) → 各項（欄）；振幅每次用線性最小平方直接算。→ (p, 振幅, 殘差平方和, 誤差)"""
    from scipy.optimize import least_squares

    top = float(np.abs(y).max())

    def amps(p):
        b = basis(p)
        c, *_ = np.linalg.lstsq(b, y, rcond=None)
        return b, c

    def resid(p):
        with np.errstate(all="ignore"):
            b = basis(p)
            if not np.isfinite(b).all():
                return np.full(2 * y.size, 1e3)
            c, *_ = np.linalg.lstsq(b, y, rcond=None)
            r = (y - b @ c) / top
        return np.concatenate([r.real, r.imag])
    try:
        s = least_squares(resid, np.asarray(p0, float) / scale, method="lm" if 2 * y.size >= len(p0) else "trf",
                          max_nfev=400)
        _b, c = amps(s.x)
    except (ValueError, np.linalg.LinAlgError) as e:
        raise FitFailed(f"擬合失敗：{e}") from e
    left = float(np.sum(s.fun ** 2))
    try:
        cov = np.linalg.inv(s.jac.T @ s.jac) * left / max(2 * y.size - len(p0) - 2 * c.size, 1)
        err = np.sqrt(np.clip(np.diag(cov), 0, None)) * scale
    except np.linalg.LinAlgError:
        err = np.full(len(p0), float("nan"))
    return s.x * scale, c, left, err, 1 - left / float(np.sum(np.abs(y / top) ** 2))


def fit_two(t: np.ndarray, z: np.ndarray, t0: float, t1: Optional[float] = None) -> TwoModes:
    """兩個指數相加。參數 = 兩個複數速率（衰減、角頻率）。"""
    tt, x, y = _window(t, z, t0, t1, 16)
    r0 = _pencil(x, y)
    unit = 1 / max(x[-1], 1e-12)                                  # 速率的尺度
    if abs(r0[0] - r0[1]) < 0.05 * unit:
        r0 = r0 + np.array([-0.5j, 0.5j]) * unit

    def basis(p):
        p = np.asarray(p) * unit
        return np.exp(np.outer(x, [p[0] + 1j * p[1], p[2] + 1j * p[3]]))
    p, c, _left, e, r2 = _solve(x, y, basis, [r0[0].real, r0[0].imag, r0[1].real, r0[1].imag], unit)
    rate, w, er, ew = -p[[0, 2]], p[[1, 3]] / (2 * np.pi), e[[0, 2]], e[[1, 3]] / (2 * np.pi)
    if not (rate > 0).all() or (1 / rate).max() > 20 * x[-1]:
        raise FitFailed("分不出兩個會衰減的模態：訊號太小、記錄太短，或只有一個模態")
    if not (np.isfinite(e).all() and (er < 0.5 * rate).all()):
        raise FitFailed("兩個模態的誤差太大：波形平均加多，或只有一個模態")
    o = np.argsort(w)
    tau = 1 / rate
    return TwoModes(float(tt[0]), float(tt[-1]), tuple(complex(v) for v in c[o]), tuple(float(v) for v in tau[o]),
                    tuple(float(v) for v in (tau ** 2 * er)[o]), tuple(float(v) for v in w[o]),
                    tuple(float(v) for v in ew[o]), r2)


def fit_merged(t: np.ndarray, z: np.ndarray, t0: float, t1: Optional[float] = None) -> TwoModes:
    """(A + Bt)·exp：兩個極點重合。"""
    tt, x, y = _window(t, z, t0, t1, 12)
    r0 = complex(np.mean(_pencil(x, y)))
    unit = 1 / max(x[-1], 1e-12)

    def basis(p):
        p = np.asarray(p) * unit
        b = np.exp((p[0] + 1j * p[1]) * x)
        return np.stack([b, x * unit * b], axis=1)
    p, c, _left, e, r2 = _solve(x, y, basis, [r0.real, r0.imag], unit)
    if p[0] >= 0 or not np.isfinite(e).all():
        raise FitFailed("這一段看不出衰減")
    tau, te = -1 / p[0], e[0] / p[0] ** 2
    if not te < 0.3 * tau or tau > 20 * x[-1]:
        raise FitFailed("這一段看不出衰減：訊號太小（波形平均加多、功率加大）或範圍不對")
    d, de = p[1] / (2 * np.pi), e[1] / (2 * np.pi)
    return TwoModes(float(tt[0]), float(tt[-1]), (complex(c[0]), complex(c[1] * unit)), (float(tau),) * 2, (float(te),) * 2,
                    (float(d),) * 2, (float(de),) * 2, r2, True)


#: 每種模型幾個實參數（振幅算進去）；選模型用的門檻：BIC 至少好這麼多才換成比較複雜的
_N_PARAMS = {"one": 4, "merged": 6, "two": 8}
_BIC_GAIN = 10.0
MODELS = {"auto": "自動", "one": "一個模態", "two": "兩個模態"}


def _bic(r: Union[Ringdown, TwoModes], t: np.ndarray, z: np.ndarray) -> float:
    t, z = np.asarray(t, float), np.asarray(z, complex)
    on = (t >= r.t0) & (t <= r.t1) & np.isfinite(z)
    n = 2 * int(on.sum())
    left = float(np.sum(np.abs(z[on] - r.curve(t[on])) ** 2))
    k = "one" if isinstance(r, Ringdown) else "merged" if r.merged else "two"
    return n * math.log(max(left, 1e-300) / n) + _N_PARAMS[k] * math.log(n)


def best(t: np.ndarray, z: np.ndarray, t0: float, t1: Optional[float] = None,
         model: str = "auto") -> Union[Ringdown, TwoModes]:
    """model：one / two / auto。auto 從最簡單的開始，資料明顯支持（BIC 差 > 10）才換成比較複雜的。"""
    if model == "one":
        return fit(t, z, t0, t1)
    got: List[Union[Ringdown, TwoModes]] = []
    first: Optional[FitFailed] = None
    for fn in ((fit, fit_merged, fit_two) if model == "auto" else (fit_merged, fit_two)):
        try:
            got.append(fn(t, z, t0, t1))
        except FitFailed as e:
            first = first or e
    if not got:
        raise first or FitFailed("擬合失敗")
    pick, score = got[0], _bic(got[0], t, z)
    for r in got[1:]:
        b = _bic(r, t, z)
        if b < score - _BIC_GAIN:
            pick, score = r, b
    return pick


def _si(v: float, err: float, scale: float, unit: str) -> str:
    v, err = v / scale, err / scale
    if not math.isfinite(err) or err <= 0:
        return f"{v:.4g} {unit}"
    dec = min(6, max(0, -int(math.floor(math.log10(err)))))             # 誤差留一位
    return f"{v:.{dec}f} ± {err:.{dec}f} {unit}"


def _hz(v: float, err: float) -> str:
    s, u = (1e3, "kHz") if abs(v) < 1e6 else (1e6, "MHz")
    return _si(v, err, s, u)


def summary(r: Union[Ringdown, TwoModes], carrier: float) -> Tuple[str, ...]:
    """給人看的結果。"""
    if isinstance(r, TwoModes):
        if r.merged:
            return ("兩個極點在目前的訊噪比下分不開：(A＋Bt)·e^(−t/τ)", f"τ = {_si(r.tau[0], r.tau_err[0], 1e-9, 'ns')}（振幅）",
                    f"共振 − 載波 = {_hz(r.delta[0], r.delta_err[0])}")
        out = [f"模態 {k + 1}：{_hz(r.delta[k], r.delta_err[k])}，τ = {_si(r.tau[k], r.tau_err[k], 1e-9, 'ns')}" for k in (0, 1)]
        return (*out, f"分裂 = {_hz(r.split, r.split_err)}", f"能量來回一次 = {r.period * 1e9:.4g} ns",
                f"同頻時的耦合 = 分裂 ÷ 2 = {_hz(r.split / 2, r.split_err / 2)}")
    ts, tu = (1e-9, "ns") if r.tau < 1e-6 else (1e-6, "µs")
    k = r.kappa
    ks, ku = (1e3, "kHz") if k < 1e6 else (1e6, "MHz")
    ds, du = (1e3, "kHz") if abs(r.delta) < 1e6 else (1e6, "MHz")
    return (f"τ = {_si(r.tau, r.tau_err, ts, tu)}（振幅）", f"光子壽命 1/κ = {r.lifetime / ts:.4g} {tu}",
            f"κ/2π = {_si(k, k * r.tau_err / r.tau, ks, ku)}", f"Q = {r.q(carrier):.4g}",
            f"共振 − 載波 = {_si(r.delta, r.delta_err, ds, du)}")
