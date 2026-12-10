# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/cpaep/preprocess.py 複製，請勿直接修改。
"""Spec §2 pre-processing: data bridge, reference normalisation, delay,
current→frequency conversion, sweep direction and noise estimates.

The Viewer's own reader (``app.core.labber_parser.load_experiment`` and
``Experiment.get_data``) is reused unchanged; nothing here modifies it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from .config import CPAEPConfig
from .progress import checkpoint
from .report_lang import BiDict, T

NORMALISATIONS = BiDict({
    "reference": ("參考線 S / S_ref", "Reference trace S / S_ref"),
    "already": ("資料已去背景（_debg）", "Background already removed (_debg)"),
    "wings": ("兩側翼多項式基線（無參考線時）", "Polynomial baseline from both wings (no reference)"),
})


@dataclass
class Dataset:
    """One complex (or power-only) VNA map: frequency × sweep entry."""

    frequency_hz: np.ndarray            # (N,)
    values: np.ndarray                  # (N, M) complex S, or real |S|² if not complex
    is_complex: bool
    sweep: np.ndarray | None            # (M,) sweep values (current) or None
    sweep_name: str = ""
    sweep_unit: str = ""
    channel: str = ""
    source: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def n_entries(self) -> int:
        return int(self.values.shape[1])

    @property
    def f_mhz(self) -> np.ndarray:
        return self.frequency_hz / 1e6

    def power(self) -> np.ndarray:
        return np.abs(self.values) ** 2 if self.is_complex else np.asarray(self.values, dtype=float)

    def subset(self, entries) -> "Dataset":
        entries = np.asarray(entries)
        return replace(self, values=self.values[:, entries],
                       sweep=None if self.sweep is None else self.sweep[entries], notes=list(self.notes))


# --------------------------------------------------------------------------
# Bridge from the Viewer's Experiment
# --------------------------------------------------------------------------
def frequency_channels(experiment) -> dict:
    return {name: meta for name, meta in experiment.vector_traces.items()
            if "freq" in (meta.x_name or "").casefold() or (meta.x_unit or "").strip().casefold() in ("hz", "khz", "mhz", "ghz")}


_UNIT = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}


def dataset_from_experiment(experiment, channel: str | None = None) -> Dataset:
    channels = frequency_channels(experiment)
    if not channels:
        raise ValueError(T("這份資料沒有以頻率為 X 軸的 VNA 通道。", "This file has no VNA channel with frequency on X."))
    if channel is None:
        channel = next((n for n, m in channels.items() if m.complex), next(iter(channels)))
    meta = channels[channel]
    scale = _UNIT.get((meta.x_unit or "Hz").strip().casefold())
    if scale is None:
        raise ValueError(T(f"不支援的頻率單位 {meta.x_unit}", f"Unsupported frequency unit {meta.x_unit}"))
    freq = np.asarray(meta.x_values, dtype=float).reshape(-1) * scale
    values = np.asarray(experiment.get_data(channel, transform="raw"))
    if values.ndim == 1:
        values = values[:, None]
    is_complex = np.iscomplexobj(values)
    notes = []
    if not is_complex:
        unit = (meta.channel.unit or "").casefold()
        if "db" in unit:
            values = 10 ** (np.asarray(values, float) / 10)
            notes.append(T("通道只有 dB 幅度：已換成線性功率；無相位，§5 二維複數擬合無法進行。",
                           "The channel has dB magnitude only: converted to linear power; without phase the §5 complex 2D fit cannot run."))
        else:
            notes.append(T("通道不是複數：只能做 §4 功率擬合，§5 二維複數擬合無法進行。",
                           "The channel is not complex: only the §4 power fit is possible; the §5 complex 2D fit cannot run."))
    sweep = name = unit = None
    axes = list(experiment.step_axes)
    if axes:
        axis = axes[0]
        name, unit = axis.channel.name, axis.channel.unit or ""
        try:
            sweep = np.asarray(experiment.get_step_values(name), dtype=float).reshape(-1)
        except Exception:
            sweep = np.asarray(axis.values, dtype=float).reshape(-1)
        if len(axes) > 1:
            notes.append(T(f"資料有 {len(axes)} 個掃描軸；只使用第一個（{name}）。", f"The data have {len(axes)} sweep axes; only the first ({name}) is used."))
        if sweep.size >= values.shape[1]:
            if sweep.size > values.shape[1]:
                notes.append(T(f"量測未完成：只有 {values.shape[1]}/{sweep.size} 條掃描。", f"Unfinished measurement: only {values.shape[1]}/{sweep.size} sweeps."))
            sweep = sweep[: values.shape[1]]
        else:
            sweep = None
    ds = Dataset(freq, values.astype(complex if is_complex else float), bool(is_complex), sweep,
                 name or "", unit or "", channel, str(getattr(experiment, "display_name", "")), notes)
    order = np.argsort(freq)
    if np.any(np.diff(order) < 0):
        ds.frequency_hz, ds.values = freq[order], ds.values[order]
    return ds


def load_dataset(path: str, channel: str | None = None) -> Dataset:
    from app.core.labber_parser import load_experiment

    experiment = load_experiment(path)
    try:
        return dataset_from_experiment(experiment, channel)
    finally:
        try:
            experiment.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def smooth(y: np.ndarray, points: int) -> np.ndarray:
    points = int(points) | 1
    if points < 3 or y.size < points + 2:
        return np.asarray(y, dtype=float)
    from scipy.signal import savgol_filter

    return savgol_filter(np.asarray(y, dtype=float), points, 2, axis=0, mode="interp")


def wing_mask(f: np.ndarray, fraction: float) -> np.ndarray:
    n = f.size
    w = max(5, int(round(n * fraction)))
    mask = np.zeros(n, bool)
    mask[:w] = mask[-w:] = True
    return mask


def robust_sigma(x: np.ndarray) -> float:
    """σ from second differences (removes smooth trends), MAD-based."""
    x = np.asarray(x, dtype=float)
    if x.size < 5:
        return float("nan")
    d2 = x[2:] - 2 * x[1:-1] + x[:-2]
    return float(1.4826 * np.median(np.abs(d2 - np.median(d2))) / np.sqrt(6.0))


# --------------------------------------------------------------------------
# §2.2 normalisation and §2.3 delay
# --------------------------------------------------------------------------
@dataclass
class Normalised:
    dataset: Dataset          # values are S_norm (or R_norm when not complex)
    mode: str
    tau_us: np.ndarray        # removed residual delay per entry (μs, f in MHz)
    notes: list[str]


def _interp_complex(f_new, f_old, values):
    return np.interp(f_new, f_old, values.real) + 1j * np.interp(f_new, f_old, values.imag)


def estimate_delay(f_mhz: np.ndarray, s: np.ndarray, mask: np.ndarray) -> float:
    """Common phase slope of the wings → τ (μs).

    Each contiguous wing is unwrapped on its own and gets its own offset, so
    the ±2π winding through the resonance never leaks into the slope.
    """
    idx = np.flatnonzero(mask)
    runs = [r for r in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1) if r.size >= 3]
    if not runs or sum(r.size for r in runs) < 6:
        return 0.0
    rows, ys = [], []
    for k, r in enumerate(runs):
        block = np.zeros((r.size, 1 + len(runs)))
        block[:, 0] = f_mhz[r]
        block[:, 1 + k] = 1.0
        rows.append(block)
        ys.append(np.unwrap(np.angle(s[r])))
    coef = np.linalg.lstsq(np.vstack(rows), np.concatenate(ys), rcond=None)[0]
    return float(-coef[0] / (2 * np.pi))


def normalise(ds: Dataset, mode: str, reference: Dataset | None = None,
              config: CPAEPConfig | None = None, remove_delay: bool = False) -> Normalised:
    cfg = config or CPAEPConfig()
    notes = list(ds.notes)
    f = ds.f_mhz
    values = ds.values.copy()
    if mode == "reference":
        if reference is None:
            raise ValueError(T("選了參考線歸一化，但沒有提供參考線檔案。", "Reference normalisation is chosen, but no reference file was given."))
        ref = reference.values[:, 0]
        if reference.is_complex != ds.is_complex:
            raise ValueError(T("參考線與資料必須同為複數或同為功率。", "The reference and the data must both be complex or both be power."))
        if reference.frequency_hz.shape != ds.frequency_hz.shape or not np.allclose(reference.frequency_hz, ds.frequency_hz):
            lo, hi = reference.frequency_hz.min(), reference.frequency_hz.max()
            if ds.frequency_hz.min() < lo or ds.frequency_hz.max() > hi:
                raise ValueError(T("參考線的頻率範圍沒有涵蓋資料頻率範圍。", "The reference does not cover the frequency range of the data."))
            ref = (_interp_complex(ds.frequency_hz, reference.frequency_hz, ref) if ds.is_complex
                   else np.interp(ds.frequency_hz, reference.frequency_hz, ref))
            notes.append(T("參考線頻率格點不同：已內插到資料格點。", "The reference has a different frequency grid: interpolated onto the data grid."))
        if np.any(ref == 0):
            raise ValueError(T("參考線含 0，無法相除。", "The reference contains 0 and cannot divide."))
        values = values / ref[:, None]
        notes.append(T(f"參考線歸一化：S / S_ref（{reference.source}）。", f"Reference normalisation: S / S_ref ({reference.source})."))
    elif mode == "wings":
        wings = wing_mask(f, cfg.wing_fraction)
        x = (f - f.mean()) / max(np.ptp(f), 1e-12)
        order = int(cfg.baseline_order)
        for j in range(values.shape[1]):
            checkpoint()
            col = values[:, j]
            if ds.is_complex:
                mag = np.polyval(np.polyfit(x[wings], np.log(np.abs(col[wings])), order), x)
                ph = np.polyval(np.polyfit(x[wings], np.unwrap(np.angle(col))[wings], order), x)
                values[:, j] = col / np.exp(mag + 1j * ph)
            else:
                values[:, j] = col / np.polyval(np.polyfit(x[wings], col[wings], order), x)
        notes.append(T(f"沒有參考線：以兩側翼（各 {cfg.wing_fraction:.0%} 頻寬）{order} 階多項式當基線（幅度與相位）。"
                       "此法假設兩側翼已遠離共振，結論的基線不確定度較大。",
                       f"No reference: a polynomial of order {order} over both wings ({cfg.wing_fraction:.0%} of the span "
                       "each) is the baseline (magnitude and phase). This assumes the wings are far from resonance; "
                       "the baseline uncertainty of the conclusion is larger."))
    elif mode == "already":
        notes.append(T("資料標示為已去背景，直接使用（未再歸一化）。", "The data are marked as background-removed and used as they are (not normalised again)."))
    else:
        raise ValueError(T(f"未知的歸一化方式 {mode}", f"Unknown normalisation {mode}"))
    if ds.is_complex and not remove_delay and mode != "wings":
        notes.append(T("線路延遲：不從側翼斜率扣除（共振的 1/δ 相位尾巴會造成偏差），改在 §5 整體擬合與 §4 複數檢定中以 τ 參數擬合。",
                       "Line delay: not removed from the wing slope (the 1/δ phase tail of the resonance would bias it); "
                       "it is fitted as τ in the §5 global fit and the §4 complex check."))

    tau = np.zeros(values.shape[1])
    # Off by default: with only ~±10Γ of span the resonance's 1/δ phase tail
    # biases a wing slope.  τ is a fit parameter in §5 and in the §4 complex check.
    if ds.is_complex and remove_delay and mode != "wings":
        wings = wing_mask(f, cfg.wing_fraction)
        tau[:] = estimate_delay(f, np.mean(values, axis=1), wings)
        values = values * np.exp(2j * np.pi * (f - f.mean())[:, None] * tau[None, :])
        notes.append(T(f"線路延遲：由側翼相位斜率估計殘餘 τ = {tau[0] * 1e3:.4g} ns 並扣除。",
                       f"Line delay: residual τ = {tau[0] * 1e3:.4g} ns estimated from the wing phase slope and removed."))
    out = replace(ds, values=values, notes=notes)
    return Normalised(out, mode, tau, notes)


# --------------------------------------------------------------------------
# §2.4 sweep direction and current → frequency conversion
# --------------------------------------------------------------------------
def sweep_segments(sweep: np.ndarray | None) -> tuple[list[np.ndarray], str]:
    """Split a sweep into monotonic runs; warn when it goes back and forth."""
    if sweep is None or sweep.size < 2:
        return [np.arange(0 if sweep is None else sweep.size)], ""
    step = np.sign(np.diff(sweep))
    for i in range(1, step.size):          # carry direction through repeated values
        if step[i] == 0:
            step[i] = step[i - 1]
    nonzero = step[step != 0]
    if nonzero.size == 0 or np.all(nonzero == nonzero[0]):
        return [np.arange(sweep.size)], ""
    # step[i] is the move from point i to i+1; a change at i means point i is a turnaround.
    turns = [i for i in range(1, step.size) if step[i] != 0 and step[i - 1] != 0 and step[i] != step[i - 1]]
    bounds = [0] + [t + 1 for t in turns] + [sweep.size]
    segments = [np.arange(a, b) for a, b in zip(bounds[:-1], bounds[1:]) if b - a > 1]
    return segments, T(f"掃描軸含來回掃描（{len(segments)} 段）：電磁鐵可能有遲滯，已分段，只用第一段。"
                       " 請分別分析每一段。",
                       f"The sweep goes back and forth ({len(segments)} segments): the magnet may have hysteresis; "
                       "it is split and only the first segment is used. Analyse each segment separately.")


@dataclass(frozen=True)
class Calibration:
    """f_res = c·I + f_off (+ c2·I²) in MHz per sweep unit."""

    c: float
    f_off: float
    c2: float = 0.0
    c_err: float = float("nan")
    f_off_err: float = float("nan")
    order: int = 1
    source: str = ""

    def __call__(self, current):
        current = np.asarray(current, dtype=float)
        return self.c * current + self.f_off + self.c2 * current ** 2


def fit_calibration(current, f_res_mhz, source="", allow_quadratic=True) -> Calibration:
    current, f = np.asarray(current, float), np.asarray(f_res_mhz, float)
    ok = np.isfinite(current) & np.isfinite(f)
    current, f = current[ok], f[ok]
    if current.size < 3:
        raise ValueError(T("電流換算至少需要 3 個共振位置。", "The current conversion needs at least 3 resonance positions."))
    fits = []
    for order in (1, 2) if allow_quadratic and current.size >= 5 else (1,):
        coef, cov = np.polyfit(current, f, order, cov=True) if current.size > order + 2 else (np.polyfit(current, f, order), None)
        rss = float(np.sum((np.polyval(coef, current) - f) ** 2))
        n = current.size
        aic = n * np.log(max(rss / n, 1e-300)) + 2 * (order + 1)
        fits.append((aic, order, coef, cov))
    aic, order, coef, cov = min(fits, key=lambda t: t[0])
    err = np.sqrt(np.diag(cov)) if cov is not None else np.full(order + 1, np.nan)
    if order == 1:
        return Calibration(float(coef[0]), float(coef[1]), 0.0, float(err[0]), float(err[1]), 1, source)
    return Calibration(float(coef[1]), float(coef[2]), float(coef[0]), float(err[1]), float(err[2]), 2,
                       source + T("（AIC 選擇二次項）", " (AIC chose the quadratic term)"))


# --------------------------------------------------------------------------
# §2.5 noise
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Noise:
    sigma_c: float        # per-component σ of complex S (nan if power only)
    sigma_r_far: float    # σ of R in the far region
    source: str

    def sigma_r(self, r_level):
        """σ_R for |S + n|² with complex Gaussian n:  4σ²R + 4σ⁴ (+ far floor if no phase)."""
        r = np.clip(np.asarray(r_level, float), 0, None)
        if np.isfinite(self.sigma_c) and self.sigma_c > 0:
            return np.sqrt(4 * self.sigma_c ** 2 * r + 4 * self.sigma_c ** 4)
        return np.full_like(r, self.sigma_r_far)


def estimate_noise(f_mhz, s_or_r, far_mask, is_complex) -> Noise:
    far_mask = np.asarray(far_mask, bool)
    if far_mask.sum() < 8:
        far_mask = wing_mask(f_mhz, 0.15)
    # Second differences on each contiguous far segment.
    idx = np.flatnonzero(far_mask)
    runs = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    if is_complex:
        parts = [np.concatenate([s_or_r[r].real, s_or_r[r].imag]) for r in runs if r.size >= 5]
        sig = np.nanmedian([robust_sigma(s_or_r[r].real) for r in runs if r.size >= 5] +
                           [robust_sigma(s_or_r[r].imag) for r in runs if r.size >= 5]) if parts else np.nan
        r_far = np.abs(s_or_r) ** 2
        sr = np.nanmedian([robust_sigma(r_far[r]) for r in runs if r.size >= 5])
        return Noise(float(sig), float(sr), T(f"遠離共振區 {far_mask.sum()} 點的二階差分（複數實虛部）", f"second differences of {far_mask.sum()} points far from resonance (complex real and imaginary parts)"))
    sr = np.nanmedian([robust_sigma(s_or_r[r]) for r in runs if r.size >= 5])
    return Noise(float("nan"), float(sr), T(f"遠離共振區 {far_mask.sum()} 點的二階差分（只有功率）", f"second differences of {far_mask.sum()} points far from resonance (power only)"))
