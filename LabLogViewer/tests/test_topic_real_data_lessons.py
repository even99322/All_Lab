"""Problems first seen on the lab's local measurement files, reproduced with synthetic data only."""

from __future__ import annotations

import numpy as np
import pytest

from app.analysis.topic import core


def _DS(f, values, sweep):
    from app.analysis.yig_fitting.cpaep.preprocess import Dataset

    return Dataset(f, values, True, np.asarray(sweep, float), "Current", "A", "VNA - S31", "synthetic")


def _flux_sweep(rng, n=200, f_lo=4e9, f_hi=6e9, points=1001, background_dip=None, exit_after=None):
    """One resonance moving linearly across the band on a rippled, static background."""
    f = np.linspace(f_lo, f_hi, points)
    sweep = np.linspace(0.08, 0.13, n)
    bg = (1 + 0.2 * np.sin(f / 37e6)) * np.exp(-2j * np.pi * f * 3e-9)
    if background_dip is not None:                       # a fixed, deep background feature
        bg = bg * (1 - 0.9 / (1 + 2j * (f - background_dip) / 4e6))
    cols = []
    for k, x in enumerate(sweep):
        f0 = f_lo + 0.05e9 + (f_hi - f_lo - 0.1e9) * k / (n - 1)
        if exit_after is not None and k >= exit_after:
            f0 = f_hi + 1e9                               # left the band
        s = core.notch_model(f, 1.0, [core.Mode(f0, 6.0, 1.5, 0.0)])
        cols.append(bg * s + 0.003 * (rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size)))
    return f, np.stack(cols, axis=1), sweep


def test_median_reference_removes_a_static_background():
    rng = np.random.default_rng(1)
    f, z, sweep = _flux_sweep(rng)
    cal = core.calibrate(_DS(f, z, sweep), "median")
    level = np.nanmedian(20 * np.log10(np.abs(cal.values)))
    assert abs(level) < 0.05 and "中位數當參考線" in cal.notes[0]


def test_bad_baseline_is_flagged():
    rng = np.random.default_rng(2)
    f, z, sweep = _flux_sweep(rng)
    z = z * np.where((f > 4.35e9) & (f < 5.65e9), 3.0, 1.0)[:, None]   # a plateau the wings cannot see
    cal = core.calibrate(_DS(f, z, sweep), "wings")
    assert any(n.startswith("警告：歸一化後的中位數") for n in cal.notes)


def test_path_tracking_keeps_the_branch_when_a_fixed_dip_wins_a_few_traces():
    rng = np.random.default_rng(7)
    f, z, sweep = _flux_sweep(rng)
    z[:, 60:75] *= (1 - 0.95 / (1 + 2j * (f[:, None] - 4.3e9) / 3e6))   # a deep feature in 15 traces only
    cal = core.calibrate(_DS(f, z, sweep), "wings")
    truth = 4.05e9 + 1.9e9 * np.arange(200) / 199
    assert np.nanmax(np.abs(cal.branch_hz - truth)) < 10e6 and np.isfinite(cal.branch_hz).all()


def test_median_reference_removes_a_fixed_dip_and_a_lost_branch_is_marked():
    rng = np.random.default_rng(3)
    f, z, sweep = _flux_sweep(rng, background_dip=4.86e9, exit_after=170)
    # the fixed dip is deeper than the resonance in every trace: only the median reference tells them apart
    cal = core.calibrate(_DS(f, z, sweep), "median")
    truth = 4.05e9 + 1.9e9 * np.arange(200) / 199
    found = np.isfinite(cal.branch_hz)
    assert found[:170].mean() > 0.95 and not found[175:].any()
    assert np.nanmax(np.abs(cal.branch_hz[:170] - truth[:170])) < 10e6
    assert any("追不到同一條共振分支" in n for n in cal.notes)


def test_unresolvable_close_delays_count_as_one_point():
    """A slow trend in coupling strength plus a mirror image 4.7 ns away: two resolvable points, not three."""
    f = np.linspace(4e9, 6e9, 300)
    x = f / 1e9
    trend = 1.0 + 0.6 * (x - 5)                          # coupling strength rising with frequency
    y = trend * np.abs(1 + 0.6 * np.exp(1j * (2 * np.pi * x * 4.7 + 0.3))) ** 2
    y = y + np.random.default_rng(4).normal(0, 0.01, y.size)
    res = core.fit_gse_multi(f, y, max_points=4)
    assert res.verdict == "多點干涉候選（2 點）", (res.verdict, [p.tau_ns for p in res.points])
    assert res.n_resolved == 2
    assert any("鏡像" in n for n in res.notes)


def test_dense_traces_are_thinned_but_keep_the_line_shape():
    f = np.linspace(5.0265e9, 5.0365e9, 10001)
    z = core.notch_model(f, 1.0, [core.Mode(5.031e9, 3.0, 2.0, 0.2), core.Mode(5.034e9, 1.2, 0.8, -0.3)])
    z = z + 0.002 * (np.random.default_rng(5).standard_normal(f.size) + 1j * np.random.default_rng(6).standard_normal(f.size))
    f2, z2 = core._thin(f, z)
    assert f2.size < 2500
    width_bins = 1.2e6 / (f2[1] - f2[0])
    assert width_bins >= 10
    lo, hi = core.fit_notch(f2, z2, 2).modes
    assert lo.f0_hz == pytest.approx(5.031e9, abs=20e3) and hi.kappa_mhz == pytest.approx(1.2, rel=0.05)
