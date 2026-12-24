"""SHFQC+ 脈衝波形的描述 ↔ 取樣點（core/waveform.py），以及寫進儀器、模擬、流程圖檢查。"""
from __future__ import annotations

import numpy as np
import pytest

import labcontrol.drivers  # noqa: F401
from labcontrol.core import waveform as wf
from labcontrol.core.errors import ConfigError
from labcontrol.core.station import Station
from labcontrol.drivers.zurich import shfqc as z
from labcontrol.scheme.catalog import build_catalog
from labcontrol.scheme.compile import _measure_time, compile_scheme
from labcontrol.scheme.model import Block, Scheme

from tests.test_shfqc import world  # noqa: F401
from tests.test_shfqc_wave import WAVE, _connected


def test_shapes():
    y = wf.compile_waveform("square(200); zero(100, amp=1); square(100, amp=0.5, phase=90)", 1e-6)
    assert y.size == 800                                                    # 0.5 ns 一點
    assert np.allclose(y[:400], 1) and np.allclose(y[400:600], 0) and np.allclose(y[600:], 0.5j)
    assert wf.compile_waveform("square(L/2)", 2e-6).size == 2000            # L = 脈衝長度
    assert wf.compile_waveform("square(101)", 2e-6).size == 204             # 202 點 → 補到 4 的倍數
    g = wf.compile_waveform("gauss(200)", 1e-6).real
    assert g.argmax() in (199, 200) and g[0] < 0.01 and np.allclose(g, g[::-1])
    f = wf.compile_waveform("flattop(400, rise=50)", 1e-6).real
    assert np.allclose(f[100:700], 1) and f[0] < 0.05 and np.all(np.diff(f[:100]) > 0) and np.allclose(f, f[::-1])
    r = wf.compile_waveform("ramp(100, amp=0.2, to=0.8)", 1e-6).real
    assert r[0] == pytest.approx(0.2, abs=0.01) and r[-1] == pytest.approx(0.8, abs=0.01)
    d = wf.compile_waveform("square(100, freq=20)", 1e-6)
    assert np.angle(d[25] / d[0]) / (2 * np.pi * 12.5e-9) == pytest.approx(20e6)
    e = wf.compile_waveform('expr(500, f="exp(-t/100)*(1+0j)")', 1e-6)
    assert abs(e[200]) == pytest.approx(np.exp(-100.25 / 100))


def test_limits_and_bad_input():
    assert wf.compile_waveform("square(2048)", 1e-6).size == wf.MAX_POINTS
    for text, why in (("square(2050)", "最多 4096 點"), ("square(100, amp=1.2)", "不能超過 1"), ("zero(100)", "全部是 0"),
                      ("sin(100)", "不認得"), ("square(100", "寫法有誤"), ("square(100, sigma=3)", "沒有「sigma」"),
                      ("square(M)", "只能用數字"), ("square(0)", "太短"), ("flattop(100, rise=80)", "上升時間"),
                      ('expr(100, f="1/(t-t)")', "不是數字"), ('expr(100, f="q")', "只能用"), ('data(3, "abc")', "壞了")):
        with pytest.raises(ConfigError, match=why):
            wf.compile_waveform(text, 1e-6)


@pytest.mark.parametrize("text", ["square(__import__('os').system('x'))", 'expr(100, f="().__class__")', "import os",
                                  'expr(100, f="__import__(\'os\')")', "square(*[1])", 'expr(100, f="exp(t, out=t)")',
                                  "square(open('x'))", 'expr(100, f="9**9**9**9")'])
def test_never_runs_code(text):
    """方案是別人給的檔案：波形裡只能有白名單的函式與四則運算。"""
    with pytest.raises(ConfigError):
        wf.compile_waveform(text, 1e-6)


def test_text_round_trip():
    for _name, _doc, text in wf.PRESETS:
        segs = wf.parse(text)
        assert wf.parse(wf.to_text(segs)) == segs
        assert wf.compile_waveform(text, 2e-6).size <= wf.MAX_POINTS
    assert wf.is_plain_square(wf.parse("")) and not wf.is_plain_square(wf.parse("square(L, amp=0.5)"))
    assert wf.describe("square(200); zero(100); gauss(1500)", 1e-6) == "方波 200 ns → 空白 100 ns → 高斯 1.5 µs"


def test_csv_like_labone():
    y = 0.8 * np.exp(1j * np.linspace(0, 6, 1000))
    assert np.allclose(wf.read_csv(wf.write_csv(y)), y, atol=1e-5)
    assert np.allclose(wf.read_csv("I,Q\n0.5, 0.1\n0.3;0\n"), [0.5 + 0.1j, 0.3])
    assert np.allclose(wf.read_csv("0.5\n0.5+0.5j\n0.1 0.2\n"), [0.5, 0.5 + 0.5j, 0.1 + 0.2j])
    s = wf.to_text([wf.data_segment(y)])                                    # 取樣點放進描述裡：存檔自己就完整
    assert np.allclose(wf.compile_waveform(s, 1e-6), y, atol=1e-4)
    for text, why in (("1.5\n", "1 以內"), ("0.1\nabc\n", "第 2 行"), ("0.1\n" * 5000, "最多 4096"), ("", "沒有波形")):
        with pytest.raises(ConfigError, match=why):
            wf.read_csv(text)


def test_driver_sends_the_waveform(world):  # noqa: F811
    d = _connected()
    dev = world.devices["dev0001"]
    d.parameters["waveform"].set("square(500); zero(200); square(300, amp=0.5, phase=90)")
    y, t = d.acquire("WAVE"), d.x_axis("WAVE").values
    env = dict(dev.writes)["qa/spectroscopy/envelope/wave"]
    assert np.allclose(env, wf.compile_waveform("square(500); zero(200); square(300, amp=0.5, phase=90)", 1e-6))
    want = 1 - world.eta / (1 + 2j * (5.03e9 - world.f0) / world.kappa)
    ns = (t - t[np.abs(y) > 0.3 * abs(want)][0]) * 1e9
    assert np.allclose(y[(ns > 20) & (ns < 480)], want)
    assert np.allclose(y[(ns > 520) & (ns < 680)], 0)
    assert np.allclose(y[(ns > 720) & (ns < 980)], 0.5j * want)
    dev.writes.clear()
    d.acquire("WAVE")
    assert [p for p, _ in dev.writes] == ["qa/generator/enable"]            # 波形沒變：不重寫
    d.parameters["waveform"].set("square(3000)")
    with pytest.raises(ConfigError, match="4096"):
        d.acquire("WAVE")


def test_only_a_plain_square_may_be_longer():
    assert z.plan_wave({**WAVE, "pulse_length": 10e-6})["pulse"] == 20000    # 頻譜模式的 envelope 可以到 32 kSa
    with pytest.raises(ConfigError, match="4096"):
        z.plan_wave({**WAVE, "pulse_length": 10e-6, "waveform": "flattop(L)"})


def _station():
    st = Station.from_lab(simulate=True)
    st.sim_time_scale = 0.0
    st.connect_all()
    return st


def test_simulated_response_to_a_shaped_pulse():
    st = _station()
    d = st["SHFQC1"]
    d.noise = 0
    d.configure(center_freq=5.0e9, power=-30, **WAVE)                       # 離共振很遠：收到的 = 送出的
    d.parameters["waveform"].set("square(500, amp=0.4); square(500, amp=0.8)")
    y, t = d.acquire("WAVE"), d.x_axis("WAVE").values * 1e9 - 224
    a = np.abs(y[(t > 200) & (t < 480)]).mean(), np.abs(y[(t > 700) & (t < 980)]).mean()
    assert a[1] / a[0] == pytest.approx(2, rel=0.02) and np.abs(y[t < -20]).max() < 1e-9
    st.close()


def _scheme(sweep_length=False, **settings):
    m = Block(kind="measure", instrument="SHFQC1", traces=["WAVE"], settings=settings)
    if not sweep_length:
        return Scheme(name="t", blocks=[m])
    return Scheme(name="t", blocks=[Block(kind="set", mode="sweep", target="SHFQC1.pulse_length", start=0.5, stop=2.0, points=4, unit="us",
                                          children=[m])])


def test_scheme_checks_the_waveform_before_running():
    st = _station()
    cat = build_catalog(st)

    def errors(sch, level="error"):
        return [i.message for i in compile_scheme(sch, cat).issues if i.level == level]

    assert not errors(_scheme(waveform="gauss(1000)"))
    assert any("4096" in e for e in errors(_scheme(waveform="gauss(3000)")))
    assert any("沒有用到 L" in w for w in errors(_scheme(True, waveform="gauss(1000)"), "warning"))
    assert not errors(_scheme(True, waveform="gauss(L)"))
    assert any("4096" in e for e in errors(_scheme(True, waveform="gauss(L*2)")))    # 最長的那一點才超過
    m = Block(kind="measure", instrument="SHFQC1", traces=["WAVE"],
              settings={"waveform": "square(2000)", "period": "1 us", "record_length": "1 us", "shots": 1000})
    assert _measure_time(m, cat) >= 2e-3                                    # 週期至少跟波形一樣長
    st.close()


def test_rise_and_chirp():
    """指數上升：每 τ 變大 e 倍、最後到 1；掃頻脈衝：頭尾在設定的頻率、相位連續。"""
    r = wf.compile_waveform("rise(1500, tau=150)", 1e-6)
    assert r.size == 3000 and abs(r[-1]) == pytest.approx(1, abs=0.01)
    assert abs(r[2000]) / abs(r[1700]) == pytest.approx(np.e, rel=1e-6)
    c = wf.compile_waveform("chirp(2000, start=-8, stop=8)", 1e-6)
    f = np.diff(np.unwrap(np.angle(c[50:-50]))) * wf.FS / (2 * np.pi)
    assert c.size == 4000 and np.abs(c).max() <= 1 + 1e-9 and (np.diff(f) > 0).all()
    assert f[0] == pytest.approx(-8e6, abs=0.3e6) and f[-1] == pytest.approx(8e6, abs=0.3e6)
    for text in ("rise(1500, tau=0)", "rise(1500, tau=-5)"):
        with pytest.raises(ConfigError):
            wf.compile_waveform(text, 1e-6)
    for name, _doc, text in wf.PRESETS:
        assert np.abs(wf.compile_waveform(text, 1e-6)).max() <= 1 + 1e-9, name
