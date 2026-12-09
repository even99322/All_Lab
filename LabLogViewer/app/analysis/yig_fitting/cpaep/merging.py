"""Spec §6: W-shaped merging of the two absorption dips across Δ21 = 0.

Each trace's dips (zeros) are detected in the smoothed dB trace.  The sum of
the two zero frequencies equals f1 + f2 (trace of H_Z), so traces with two
dips also give an estimate of f2(I) → the §2.4 current→frequency conversion
used by §5 when no separate calibration is available.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks

from .config import CPAEPConfig
from .fit_map import sqrt_scaling
from .fit_quartic import PASS, WARN, Check
from .preprocess import Calibration, fit_calibration, smooth
from .progress import checkpoint
from ..report_lang import T


@dataclass
class MergingResult:
    current: np.ndarray
    dips: list[np.ndarray]           # dip frequencies per trace (MHz)
    spacing: np.ndarray              # 0 when merged into one dip, nan when none
    delta: np.ndarray                # Δ21 (MHz) or |I − I0| (sweep units) when no calibration
    delta_is_frequency: bool
    calibration: Calibration | None
    f1: float
    fit: dict
    check: Check | None
    warnings: list[str] = field(default_factory=list)


def detect_dips(f, r, cfg: CPAEPConfig, around: float | None = None, half_width: float | None = None):
    checkpoint()
    db = 10 * np.log10(np.clip(smooth(r, cfg.smooth_points), 1e-300, None))
    peaks, props = find_peaks(-db, prominence=cfg.dip_prominence_db)
    if around is not None and half_width is not None:
        keep = np.abs(f[peaks] - around) <= half_width
        peaks, prom = peaks[keep], props["prominences"][keep]
    else:
        prom = props["prominences"]
    order = np.argsort(prom)[::-1][:2]
    return np.sort(f[peaks[order]])


def analyse_merging(f_mhz, current, r_map, cfg: CPAEPConfig, f1: float, gamma: float,
                    calibration: Calibration | None = None, kappa1: float | None = None) -> MergingResult:
    warnings = []
    current = np.asarray(current, float)
    dips = [detect_dips(f_mhz, r_map[:, j], cfg, f1, cfg.map_window_gamma * gamma) for j in range(r_map.shape[1])]
    counts = np.array([d.size for d in dips])
    spacing = np.array([d[1] - d[0] if d.size == 2 else (0.0 if d.size == 1 else np.nan) for d in dips])

    if calibration is None:
        two = counts == 2
        if two.sum() >= 3:
            f2 = np.array([d.sum() - f1 for d in dips if d.size == 2])
            try:
                calibration = fit_calibration(current[two], f2, T("§6 凹陷追蹤：f2 ≈ (凹陷1 + 凹陷2) − f1",
                                                                 "§6 dip tracking: f2 ≈ (dip 1 + dip 2) − f1"))
            except (ValueError, np.linalg.LinAlgError) as error:
                warnings.append(T(f"無法由凹陷追蹤得到換算：{error}", f"No conversion from dip tracking: {error}"))
        else:
            warnings.append(T("雙凹陷的掃描少於 3 條，無法估計電流→頻率換算。",
                              "Fewer than 3 two-dip sweeps; the current → frequency conversion cannot be estimated."))

    if calibration is not None:
        delta = calibration(current) - f1
        is_freq = True
    else:
        i0 = current[int(np.nanargmin(np.where(counts == 1, np.abs(spacing), np.inf)))] if np.any(counts == 1) else current[current.size // 2]
        delta = current - i0
        is_freq = False
        warnings.append(T("沒有換算係數：橫軸改用 |I − I0|（指數 α 不受線性換算影響）。",
                          "No conversion: the x axis uses |I − I0| instead (the exponent α is unaffected by a linear conversion)."))

    use = (counts == 2) & np.isfinite(spacing)
    if kappa1 and is_freq:
        small = use & (np.abs(delta) < max(cfg.sqrt_range_kappa, 1.0) * 2 * kappa1)
        if small.sum() >= cfg.merging_min_points:
            use = small
    fit = sqrt_scaling(np.abs(delta[use]), np.abs(spacing[use]), cfg)
    check = None
    if fit["n"] >= cfg.merging_min_points:
        a, tol = cfg.sqrt_alpha
        ok = abs(fit["alpha"] - a) <= tol and fit["d_aic"] >= cfg.sqrt_aic_min
        check = Check(T("W 形合併：凹陷間距 ∝ |Δ21|^α", "W-shape merging: dip spacing ∝ |Δ21|^α"),
                      T(f"α = {fit['alpha']:.3f} ± {fit['alpha_err']:.2g}（{fit['n']} 條）；"
                        f"ΔAIC(α=1 − α自由) = {fit['d_aic']:.1f}",
                        f"α = {fit['alpha']:.3f} ± {fit['alpha_err']:.2g} ({fit['n']} sweeps); "
                        f"ΔAIC(α=1 − α free) = {fit['d_aic']:.1f}"),
                      T(f"α = {a:g} ± {tol:g} 且 ΔAIC ≥ {cfg.sqrt_aic_min:g}", f"α = {a:g} ± {tol:g} and ΔAIC ≥ {cfg.sqrt_aic_min:g}"),
                      PASS if ok else WARN,
                      T(f"合併成單一凹陷的掃描：{int((counts == 1).sum())} 條",
                        f"Sweeps merged into one dip: {int((counts == 1).sum())}"))
    else:
        warnings.append(T(f"可用於間距擬合的雙凹陷掃描只有 {fit['n']} 條（需 ≥ {cfg.merging_min_points}）。",
                          f"Only {fit['n']} two-dip sweeps for the spacing fit (needs ≥ {cfg.merging_min_points})."))
    return MergingResult(current, dips, spacing, delta, is_freq, calibration, f1, fit, check, warnings)
