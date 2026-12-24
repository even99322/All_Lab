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


def _two(split, tau=(60e-9, 90e-9), noise=0.0, seed=0, amps=(0.5, 0.35j)):
    t = (np.arange(1200) + 0.5) * 1e-9
    r = np.random.default_rng(seed)
    z = amps[0] * np.exp((-1 / tau[0] - 1j * np.pi * split) * t) + amps[1] * np.exp((-1 / tau[1] + 1j * np.pi * split) * t)
    return t, z + noise * (r.normal(size=t.size) + 1j * r.normal(size=t.size)) / np.sqrt(2)


def test_two_modes_give_the_splitting():
    """兩顆 YIG 耦合：兩個頻率、兩個 τ；包絡起伏的週期 = 1 ÷ 分裂。"""
    t, z = _two(8e6, noise=2e-3)
    r = rd.best(t, z, 0.0)
    assert isinstance(r, rd.TwoModes) and not r.merged
    assert abs(r.split - 8e6) < 5 * r.split_err and r.split_err < 0.1e6
    assert r.tau == (pytest.approx(60e-9, rel=0.05), pytest.approx(90e-9, rel=0.05)) and r.delta[0] < r.delta[1]
    assert r.period == pytest.approx(125e-9, rel=0.02) and np.abs(r.curve(t) - z).max() < 0.02
    text = "　".join(rd.summary(r, 5e9))
    assert "分裂" in text and "MHz" in text and "模態 2" in text


def test_picks_the_simplest_model_the_data_supports():
    t = (np.arange(1200) + 0.5) * 1e-9
    rng = np.random.default_rng(1)
    noise = 1e-3 * (rng.normal(size=t.size) + 1j * rng.normal(size=t.size))
    one = 0.6 * np.exp((-1 / 80e-9 + 2j * np.pi * 1e6) * t) + noise
    assert isinstance(rd.best(t, one, 0.0), rd.Ringdown)
    ep = (0.5 + 0.5 * t / 60e-9) * np.exp(-t / 60e-9) + noise              # 極點重合：先不變、再衰減，不是指數
    r = rd.best(t, ep, 0.0)
    assert isinstance(r, rd.TwoModes) and r.merged and r.tau[0] == pytest.approx(60e-9, rel=0.02) and r.split == 0
    assert "分不開" in rd.summary(r, 5e9)[0] and np.abs(r.curve(t) - ep).max() < 0.02
    assert isinstance(rd.best(t, ep, 0.0, model="one"), rd.Ringdown)        # 指定模型就用那個


def test_noise_is_not_two_modes():
    for seed in range(8):
        rng = np.random.default_rng(seed)
        t = (np.arange(1200) + 0.5) * 1e-9
        z = 1e-3 * (rng.normal(size=t.size) + 1j * rng.normal(size=t.size))
        for model in rd.MODELS:
            with pytest.raises(rd.FitFailed):
                rd.best(t, z, 0.0, model=model)
