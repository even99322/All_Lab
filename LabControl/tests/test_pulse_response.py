"""脈衝判讀（core/pulse_response.py）與頻率梳（core/spectrum.py）：用已知的 S(f) 算出波形，再看找不找得回零點。"""
import numpy as np
import pytest

from labcontrol.core import pulse_response as pr
from labcontrol.core import spectrum as sp
from labcontrol.core import waveform as wf

FS = wf.FS


def rec(text, s, snr_db=60.0, gain=0.3j, leak=0.0, dt=2e-9, length=3e-6, delay=0.224e-6, seed=0):
    """送 text 這個波形、樣品的反射是 s(f)（f：相對載波 MHz，e^{+iωt} 慣例）→ (t, z, 送出的取樣點)。"""
    env = wf.compile_waveform(text, 2e-6)
    n = 1 << 14
    x = np.zeros(n, complex)
    d = int(round(delay * FS))
    x[d:d + env.size] = env
    f = np.fft.fftfreq(n, 1 / FS) / 1e6
    y = np.fft.ifft(np.fft.fft(x) * (np.asarray(s(f)) + leak)) * gain
    m = int(round(dt * FS))
    z = y[:int(length * FS) // m * m].reshape(-1, m).mean(axis=1)
    t = (np.arange(z.size) * m + (m - 1) / 2) / FS
    rng = np.random.default_rng(seed)
    noise = 10 ** (-snr_db / 20) / np.sqrt(2) * (rng.normal(size=z.size) + 1j * rng.normal(size=z.size))
    return t, z + noise, env


def poles(f):
    return (f - 3.1j) * (f - 1.8j)


def ep(f):
    return f ** 2 / poles(f)                       # 兩個零點重合在載波


def split(f):
    return (f - 0.9) * (f + 0.9) / poles(f)        # 兩個零點相距 1.8 MHz


def one(f):
    return f / (f - 1.7j)                          # 單零點


def flat(f):
    return np.ones_like(f, dtype=complex)


@pytest.mark.parametrize("text", ["gauss(1600, sigma=200)", "ramp(1500, amp=0, to=1)", "chirp(2000, start=-8, stop=8)"])
def test_finds_the_zeros(text):
    _t, ref, env = rec(text, flat, seed=9)
    for use in (None, ref):                        # 有、沒有「沒有 YIG」的參考都要對
        t, z, _e = rec(text, split)
        r = pr.analyze(t, z, env, use)
        assert r.resolved and abs(r.gap - 1.8e6) < 5 * r.gap_err and r.gap_err < 0.1e6
        assert [v.real for v in r.zeros] == [pytest.approx(-0.9e6, abs=0.1e6), pytest.approx(0.9e6, abs=0.1e6)]
        assert "還沒重合" in pr.verdict(r)
        t, z, _e = rec(text, ep)
        r = pr.analyze(t, z, env, use)
        assert not r.resolved and r.gap_max < 0.5e6 and "分不開" in pr.verdict(r) and "候選" in pr.verdict(r)
        t, z, _e = rec(text, one)
        r = pr.analyze(t, z, env, use)
        assert "單零點" in pr.verdict(r) and min(abs(v) for v in r.zeros) < 0.05e6
        assert "沒有零點" in pr.verdict(pr.analyze(*rec(text, flat)[:2], env, use))
    assert pr.analyze(t, z, env, ref).s0 < -40 and any("|S|" in x for x in pr.summary(pr.analyze(t, z, env, ref)))


def test_lobes_of_a_gaussian():
    for s, want in ((flat, 1), (one, 2), (ep, 3)):
        t, z, env = rec("gauss(1600, sigma=200)", s, 70)
        assert pr.analyze(t, z, env).lobes == want
    t, z, env = rec("ramp(1500, amp=0, to=1)", ep, 70)
    assert pr.analyze(t, z, env).lobes == 0        # 不是高斯：不數


def test_leak_pulls_the_zeros_apart_until_it_is_subtracted():
    """循環器漏訊 −20 dB：重合的零點看起來分開；扣掉「50 Ω」那條之後才是真的。"""
    text, L = "gauss(1600, sigma=200)", 0.1
    t, raw, env = rec(text, ep, leak=L)
    _t, bare, _e = rec(text, flat, leak=L, seed=1)
    _t, leak, _e = rec(text, lambda f: 0 * f, leak=L, seed=2)
    assert pr.analyze(t, raw, env, bare).resolved
    r = pr.analyze(t, raw - leak, env, bare - leak)
    assert not r.resolved and r.gap_max < 0.5e6


def test_noisy_data_does_not_claim_two_separate_zeros():
    for seed in range(4):
        t, z, env = rec("rise(1500, tau=150)", ep, 40, seed=seed)
        r = pr.analyze(t, z, env)
        assert not r.resolved and np.isfinite(r.gap_max)


def test_says_why_it_cannot_read():
    t, z, env = rec("square(1000)", ep)
    with pytest.raises(pr.ResponseFailed, match="太窄"):
        pr.analyze(t, z, env)
    t, z, env = rec("square(400, freq=60)", ep)
    with pytest.raises(pr.ResponseFailed, match="載波上"):
        pr.analyze(t, z, env)
    with pytest.raises(pr.ResponseFailed, match="參考"):
        pr.analyze(t, z, env, z[:-1])
    with pytest.raises(pr.ResponseFailed, match="太短"):
        pr.analyze(t[:10], z[:10], env)
    t, z, env = rec("gauss(1600, sigma=200)", ep, length=2e-6)
    with pytest.raises(pr.ResponseFailed, match="至少 2.2 µs"):     # 尾巴被切掉
        pr.analyze(t, z, env)


# ---- 頻率梳 ------------------------------------------------------------------------------
RBW, C = 50e3, 5.0248e9


def spec(lines, averages=100, floor=-103.0, center=C, seed=0):
    f = center + np.linspace(-10e6, 10e6, 801)
    mw = np.full(f.size, 10 ** (floor / 10)) + sum((10 ** (p / 10) * np.sinc((f - a) / RBW) ** 2 for a, p in lines), 0.0)
    return sp.find_comb(f, mw * np.random.default_rng(seed).gamma(averages, 1 / averages, f.size), RBW, averages)


def test_comb_spacing():
    c = spec([(C + k * 1.2345e6, -30 - 8 * abs(k)) for k in range(-5, 6) if k != 2])       # 少一根也可以
    assert c.is_comb and len(c.teeth) == 10 and abs(c.spacing - 1.2345e6) < 5 * c.spacing_err < 0.01e6
    assert c.strongest[0] == pytest.approx(C, abs=5e3) and 10 * np.log10(c.strongest[1]) == pytest.approx(-30, abs=1)
    assert "10 根等間隔" in sp.summary(c)[0]


def test_one_strong_line_is_not_a_comb():
    """單頻線的旁瓣間隔剛好是 RBW，不能當成梳齒。"""
    for off in (0.0, 13e3, 25e3):
        c = spec([(C + off, -20)])
        assert len(c.lines) == 1 and not c.is_comb
    c = spec([(C, -20), (C + 1.234e6, -40)])
    assert len(c.lines) == 2 and not c.is_comb


def test_unevenly_spaced_lines_and_noise():
    assert not spec([(C + d, -50) for d in (-7.1e6, -3.3e6, 1.7e6, 4.9e6, 8.8e6)]).is_comb
    for n in (1, 10, 100):
        assert not any(spec([], n, seed=s).lines for s in range(20))
    c = spec([(5.0e9, -60), (5.003e9, -50)], center=5.0e9)                  # 合成器中心那條多半是儀器自己的
    assert len(c.instrument) == 1 and "合成器中心" in sp.summary(c)[-1] and sp.summary(c)[0].startswith("1 條")
