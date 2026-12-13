"""1.1.2 (2026-12-13): Topic calibration — only EP uses the wings; the default is the environment term.

Synthetic data only: a resonance that moves across the sweep, behind a line with gain, phase and cable delay."""

from __future__ import annotations

import numpy as np

from app.analysis.topic import core


def _data(n_f=801, n_s=21, tau_ns=8.0, a=0.3 * np.exp(0.7j)):
    f = np.linspace(4.9e9, 5.1e9, n_f)
    sweep = np.linspace(0, 1, n_s)
    centres = 4.92e9 + 0.16e9 * sweep                   # moves through the whole span, wings included
    kappa, kext = 6.0, 3.0                              # MHz
    s = np.ones((n_f, n_s), complex)
    for j, f0 in enumerate(centres):
        s[:, j] = 1 - kext / (kappa + 2j * (f - f0) / 1e6)
    env = a * np.exp(-2j * np.pi * (f - f.mean()) * tau_ns * 1e-9)
    return f, sweep, centres, s * env[:, None]


def _ds(f, z, sweep):
    from app.analysis.yig_fitting.cpaep.preprocess import Dataset

    return Dataset(f, z, True, np.asarray(sweep, float), "Current", "mA", "VNA - S21", "synthetic")


def test_environment_mode_removes_gain_phase_and_delay_only():
    f, sweep, centres, z = _data()
    out = core.environment_normalise(f, z, True)
    far = np.abs(f[:, None] - centres[None, :]) > 50e6
    assert np.allclose(np.abs(out[far]), 1.0, atol=0.02)                 # background ≈ 1 everywhere off resonance
    assert np.allclose(np.angle(out[far]), 0.0, atol=0.05)


def test_environment_mode_keeps_the_dip_depth_even_at_the_edges():
    f, sweep, centres, z = _data()
    env = core.environment_normalise(f, z, True)
    for j in (0, len(sweep) - 1):                     # the dip sits in a wing here
        i = int(np.argmin(np.abs(f - centres[j])))
        assert abs(abs(env[i, j]) - 0.5) < 0.05        # 1 − κ_ext/κ = 0.5 at resonance


def test_calibrate_environment_and_the_wings_warning():
    f, sweep, centres, z = _data()
    cal = core.calibrate(_ds(f, z, sweep), "environment")
    assert cal.mode == "environment"
    assert any("Probst" in note for note in cal.notes)
    wings = core.calibrate(_ds(f, z, sweep), "wings")
    assert any("EP 分析用" in note for note in wings.notes)
