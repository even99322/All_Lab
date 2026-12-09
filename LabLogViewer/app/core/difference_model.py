"""Compare Traces > Resonance-matched comparison: what makes two runs differ (v1.0.11, stage 2).

Input is a resonance-matched comparison (app.core.phase_compare.analyze): at matched points the
complex ratio R = S_second / S_first is known on absolute frequency f = f0 + detuning. It is
explained, in order, by

1. a group-delay difference      phase  -2*pi*f*dtau   (the known value when given, else estimated)
2. a constant phase offset       phi0
3. a gain difference             |R| in dB: constant + linear slope in f
4. a ripple (standing wave)      the strongest periodic component left over in f; its period P gives
                                 a round-trip time 1/P (a reflection about c*v/(2P) away)

Each step reports how much of the variation it removes. Descriptive only: no confidence intervals,
and a ripple can also be a real feature of the sample.

Note on the gain: the matching interpolates complex S between neighbouring traces; when a large delay
turns the phase between them, the interpolated magnitude is slightly low (about 0.16 dB at 50 ns with
1.2 MHz trace spacing), so a gain difference between runs with different delays carries that bias.
"""

from __future__ import annotations

import numpy as np

DELAY_SEARCH_NS = 500.0          # estimated delays are searched within ±this
MIN_POINTS = 20


def _weighted_rms(x, w):
    return float(np.sqrt(np.sum(w * x * x) / np.sum(w))) if np.sum(w) > 0 else float("nan")


def _coherence(u, f, w, taus):
    """|Σ w·u·exp(+i2πfτ)| / Σw for every τ (u is the unit phasor of R)."""
    return np.abs(np.exp(2j * np.pi * np.outer(taus, f)) @ (w * u)) / np.sum(w)


def estimate_delay(f, u, w, search_ns: float = DELAY_SEARCH_NS) -> float:
    """Δτ (s) that best straightens the phase of u, by maximising the phasor coherence: a coarse grid
    over ±search_ns, then two refinements. Model: u ≈ exp(i(φ0 − 2πfΔτ))."""
    span = float(np.max(f) - np.min(f))
    if span <= 0:
        return 0.0
    step = 1.0 / (8.0 * span)
    limit = search_ns * 1e-9
    count = int(min(40001, 2 * limit / step + 1))
    taus = np.linspace(-limit, limit, max(count, 3))
    best = taus[np.argmax(_coherence(u, f, w, taus))]
    for _ in range(2):
        width = (taus[1] - taus[0]) * 2
        taus = np.linspace(best - width, best + width, 81)
        best = taus[np.argmax(_coherence(u, f, w, taus))]
    return float(best)


def _ripple(f, residual, w):
    """Strongest periodic component of a residual on (sorted) frequency: (period_Hz, amplitude, power share)."""
    from scipy.signal import lombscargle

    # matched points repeat absolute frequencies (f0 + detuning overlap): average them first, on a
    # grid of 1/4 of the finest spacing
    order = np.argsort(f)
    f, residual, w = f[order], residual[order], w[order]
    gaps = np.diff(f)
    positive = gaps[gaps > 0]
    if positive.size == 0:
        return None
    resolution = max(np.quantile(positive, 0.1) / 4, 1.0)
    keys = np.round(f / resolution).astype(np.int64)
    unique, inverse = np.unique(keys, return_inverse=True)
    wsum = np.bincount(inverse, weights=w)
    residual = np.bincount(inverse, weights=w * residual) / wsum
    f = np.bincount(inverse, weights=w * f) / wsum
    w = wsum
    span = f[-1] - f[0]
    df = np.median(np.diff(f)) if f.size > 2 else span
    if span <= 0 or df <= 0 or f.size < MIN_POINTS:
        return None
    # periods from 4 samples up to half the span
    periods = np.geomspace(max(4 * df, span / 2000), span / 2, 600)
    omegas = 2 * np.pi / periods
    centered = residual - np.average(residual, weights=w)
    power = lombscargle(f - f[0], centered, omegas, normalize=False)
    k = int(np.argmax(power))
    period = float(periods[k])
    phase = 2 * np.pi * (f - f[0]) / period
    design = np.column_stack([np.cos(phase), np.sin(phase)])
    coef, *_ = np.linalg.lstsq(design * np.sqrt(w)[:, None], centered * np.sqrt(w), rcond=None)
    fitted = design @ coef
    total = np.sum(w * centered ** 2)
    share = float(1 - np.sum(w * (centered - fitted) ** 2) / total) if total > 0 else 0.0
    return {"period_hz": period, "amplitude": float(np.hypot(*coef)), "variance_explained": share,
            "round_trip_ns": float(1e9 / period)}


def explain(result: dict, known_delay_s: float | None = None) -> dict:
    """Break the matched difference into delay, offset, gain (+slope) and ripple. ``result`` comes from
    phase_compare.analyze (uses 'first', 'second', 'f0', 'detuning', 'mask')."""
    a, b = np.asarray(result["first"]), np.asarray(result["second"])
    f_abs = result["f0"][None, :] + result["detuning"][:, None]
    valid = np.asarray(result["mask"], bool) & np.isfinite(a) & np.isfinite(b) & (np.abs(a) > 0) & (np.abs(b) > 0)
    if valid.sum() < MIN_POINTS:
        raise ValueError("Too few screened points (<20) to break the difference down. "
                         "Relax the sensitivity limit or the minimum amplitude.")
    f = f_abs[valid]
    ratio = b[valid] / a[valid]
    w = np.minimum(np.abs(a[valid]), np.abs(b[valid])) ** 2
    u = ratio / np.abs(ratio)

    # phase: offset only, then delay + offset
    phi_offset_only = np.angle(np.sum(w * u))
    before = np.angle(u * np.exp(-1j * phi_offset_only))
    estimated = known_delay_s is None
    dtau = estimate_delay(f, u, w) if estimated else float(known_delay_s)
    turned = u * np.exp(2j * np.pi * f * dtau)
    phi0 = float(np.angle(np.sum(w * turned)))
    after = np.angle(turned * np.exp(-1j * phi0))
    rms_before, rms_after = _weighted_rms(np.rad2deg(before), w), _weighted_rms(np.rad2deg(after), w)

    # gain in dB: constant, then a linear slope in frequency (per GHz)
    gain = 20 * np.log10(np.abs(ratio))
    g_mean = float(np.average(gain, weights=w))
    x = (f - np.average(f, weights=w)) / 1e9
    slope = float(np.sum(w * x * (gain - g_mean)) / np.sum(w * x * x)) if np.sum(w * x * x) > 0 else 0.0
    gain_residual = gain - g_mean - slope * x
    g_rms_before = _weighted_rms(gain - g_mean, w)
    g_rms_after = _weighted_rms(gain_residual, w)

    ripple_phase = _ripple(f, np.rad2deg(after), w)
    ripple_gain = _ripple(f, gain_residual, w)

    def share(before_rms, after_rms):
        return float(1 - (after_rms / before_rms) ** 2) if before_rms and np.isfinite(before_rms) else float("nan")

    zero = len(result["detuning"]) // 2
    centre_valid = valid[zero]
    centre_after = np.full(result["f0"].shape, np.nan)
    centre_gain = np.full(result["f0"].shape, np.nan)
    if centre_valid.any():
        rc = b[zero, centre_valid] / a[zero, centre_valid]
        fc = result["f0"][centre_valid]
        centre_after[centre_valid] = np.rad2deg(np.angle(rc / np.abs(rc) * np.exp(2j * np.pi * fc * dtau - 1j * phi0)))
        centre_gain[centre_valid] = 20 * np.log10(np.abs(rc))
    return {
        "n_points": int(valid.sum()),
        "delay_ns": dtau * 1e9, "delay_estimated": estimated,
        "offset_deg": float(np.rad2deg(phi0)),
        "phase_rms_offset_only_deg": rms_before, "phase_rms_after_delay_deg": rms_after,
        "phase_variance_explained_by_delay": share(rms_before, rms_after),
        "gain_db": g_mean, "gain_at_ghz": float(np.average(f, weights=w)) / 1e9, "gain_slope_db_per_ghz": slope,
        "gain_rms_db_before": g_rms_before, "gain_rms_db_after_slope": g_rms_after,
        "gain_variance_explained_by_slope": share(g_rms_before, g_rms_after),
        "ripple_phase": ripple_phase, "ripple_gain": ripple_gain,
        "centre_phase_residual_deg": centre_after, "centre_gain_db": centre_gain,
        "gain_fit_line_db": (g_mean, slope, float(np.average(f, weights=w))),
    }


def summary_lines(d: dict) -> list[str]:
    lines = [f"Delay {'estimated' if d['delay_estimated'] else 'given'}: Δτ = {d['delay_ns']:.4g} ns, "
             f"offset {d['offset_deg']:.3g}°.",
             f"Phase RMS: {d['phase_rms_offset_only_deg']:.3g}° → {d['phase_rms_after_delay_deg']:.3g}° after the delay.",
             f"Gain: {d['gain_db']:+.3g} dB at {d['gain_at_ghz']:.4g} GHz, slope {d['gain_slope_db_per_ghz']:+.3g} dB/GHz, "
             f"RMS left {d['gain_rms_db_after_slope']:.3g} dB."]
    ripple = d.get("ripple_phase")
    if ripple and ripple["variance_explained"] > 0.2:
        lines.append(f"Ripple in phase: period {ripple['period_hz'] / 1e6:.3g} MHz "
                     f"(round trip {ripple['round_trip_ns']:.3g} ns), ±{ripple['amplitude']:.2g}°, "
                     f"{100 * ripple['variance_explained']:.0f}% of what is left.")
    return lines
