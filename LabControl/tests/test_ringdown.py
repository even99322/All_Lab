"""脈衝結束後的衰減擬合（core/ringdown.py）。"""
import numpy as np
import pytest

from labcontrol.core import ringdown as rd

LATENCY = 224e-9


def _wave(tau, delta, noise=0.0, pulse=2e-6, seed=0, n=500, dt=10e-9):
    t = (np.arange(n) + 0.5) * dt
    on, off = LATENCY, LATENCY + pulse
    s = -1 / tau + 2j * np.pi * delta
    up = (t >= on) * (1 - 0.8 * (1 - np.exp(s * np.maximum(t - on, 0))))
    down = -0.8 * np.exp(s * np.maximum(t - off, 0))
    r = np.random.default_rng(seed)
    return t, np.where(t < off, up, down) + noise * (r.normal(size=n) + 1j * r.normal(size=n))


@pytest.mark.parametrize("tau,delta,noise", [(300e-9, 0.4e6, 0.01), (80e-9, -3e6, 0.003), (1.2e-6, 0.0, 0.02),
                                             (300e-9, 0.0, 0.15)])
def test_finds_the_decay(tau, delta, noise):
    t, z = _wave(tau, delta, noise)
    t0 = rd.tail_start(t, z, 2e-6)
    assert LATENCY + 2e-6 <= t0 <= LATENCY + 2e-6 + 40e-9
    r = rd.fit(t, z, t0)
    assert abs(r.tau - tau) < 5 * r.tau_err and r.tau_err < 0.15 * tau
    assert abs(r.delta - delta) < 5 * r.delta_err
    assert r.kappa == pytest.approx(1 / (np.pi * r.tau)) and r.lifetime == pytest.approx(r.tau / 2)
    assert r.q(5e9) == pytest.approx((5e9 + r.delta) * np.pi * r.tau)
    assert np.allclose(r.curve(np.array([r.t0])), r.amp)
    assert "±" in rd.summary(r, 5e9)[0]


def test_says_why_it_cannot_fit():
    t, z = _wave(300e-9, 0.0)
    with pytest.raises(rd.FitFailed, match="點"):
        rd.fit(t, z, 4.97e-6)
    rng = np.random.default_rng(3)
    with pytest.raises(rd.FitFailed, match="看不出"):
        rd.fit(t, rng.normal(size=t.size) + 1j * rng.normal(size=t.size), 2.3e-6)
    with pytest.raises(rd.FitFailed):                                         # 沒有衰減
        rd.fit(t, np.ones(t.size, complex), 1e-6)
    with pytest.raises(rd.FitFailed, match="沒有訊號"):
        rd.fit(t, np.zeros(t.size, complex), 1e-6)
