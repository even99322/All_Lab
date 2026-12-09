"""Compare Traces > Resonance-matched comparison: resonance parameters per trace (v1.0.11, stage 3).

Model-free, so it works for any dip: for every trace of a RawSweep (frequency x trace),
  f0     the deepest |S|² minimum, refined with the 3-point parabola (same as the matching);
  width  full width at half depth of |S|² between the off-resonance level (median of the trace)
         and the minimum, from linear interpolation at the two crossings;
  depth  the dip depth in dB: 10·log10(off-resonance |S|² / minimum |S|²).
Traces without a clear dip (crossing missing, depth < min_depth_db) give NaN.
"""

from __future__ import annotations

import numpy as np

MIN_DEPTH_DB = 1.0


def trace_parameters(raw, min_depth_db: float = MIN_DEPTH_DB, search_band=None) -> dict:
    """Arrays (one value per trace): f0_hz, width_hz, depth_db."""
    power = np.asarray(raw.power, dtype=float)
    n_freq, n_traces = power.shape
    frequency = raw.start_hz + np.arange(n_freq) * raw.step_hz
    lo, hi = 0, n_freq
    if search_band is not None:
        inside = np.flatnonzero((frequency >= search_band[0]) & (frequency <= search_band[1]))
        if inside.size >= 7:
            lo, hi = int(inside[0]), int(inside[-1]) + 1
    f0 = np.full(n_traces, np.nan)
    width = np.full(n_traces, np.nan)
    depth = np.full(n_traces, np.nan)
    for j in range(n_traces):
        p = power[lo:hi, j]
        if not np.isfinite(p).all() or p.size < 7:
            continue
        k = int(np.argmin(p))
        base = float(np.median(p))
        minimum = float(p[k])
        if minimum <= 0 or base <= minimum:
            continue
        d = 10 * np.log10(base / minimum)
        if d < min_depth_db:
            continue
        off = 0.0
        if 0 < k < p.size - 1:
            curvature = p[k - 1] - 2 * p[k] + p[k + 1]
            if curvature > 0:
                off = float(np.clip(0.5 * (p[k - 1] - p[k + 1]) / curvature, -0.5, 0.5))
                refined = minimum - 0.25 * (p[k - 1] - p[k + 1]) * off   # the parabola's own minimum
                if 0 < refined < minimum:
                    d = 10 * np.log10(base / refined)
        half = (base + minimum) / 2
        left = np.flatnonzero(p[:k] >= half)
        right = np.flatnonzero(p[k:] >= half)
        if left.size == 0 or right.size == 0:
            continue
        i0 = int(left[-1])                       # p[i0] >= half > p[i0+1]
        i1 = k + int(right[0])                   # p[i1-1] < half <= p[i1]
        x_left = i0 + (p[i0] - half) / (p[i0] - p[i0 + 1])
        x_right = (i1 - 1) + (half - p[i1 - 1]) / (p[i1] - p[i1 - 1])
        f0[j] = frequency[lo] + (k + off) * raw.step_hz
        width[j] = (x_right - x_left) * raw.step_hz
        depth[j] = d
    return {"f0_hz": f0, "width_hz": width, "depth_db": depth}
