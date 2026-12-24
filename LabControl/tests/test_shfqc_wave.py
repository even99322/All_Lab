"""SHFQC+ 的時域波形（送脈衝、示波器記錄）：設定換算、寫進儀器的順序、解調、讓出儀器、模擬、估時。"""
from __future__ import annotations

import numpy as np
import pytest

import labcontrol.drivers  # noqa: F401
from labcontrol.core import live_reading
from labcontrol.core.errors import ConfigError, InstrumentBusy, InstrumentError
from labcontrol.core.registry import DRIVERS
from labcontrol.core.station import Station
from labcontrol.drivers.zurich import shfqc as z
from labcontrol.scheme.catalog import build_catalog
from labcontrol.scheme.compile import _measure_time
from labcontrol.scheme.model import Block

from tests.test_shfqc import _dev, world  # noqa: F401

WAVE = {"pulse_length": 2e-6, "record_length": 5e-6, "record_start": 0.0, "time_step": 10e-9, "shots": 100, "period": 20e-6}


def _connected(**kw):
    d = _dev(**kw)
    d.connect()
    d.configure(center_freq=5.03e9, power=-47, input_range=-20, **WAVE)
    return d


def test_plan_wave():
    w = z.plan_wave(WAVE)
    assert (w["n"], w["m"], w["pulse"], w["period"], w["shots"]) == (10000, 20, 4000, 40000, 100)
    assert w["t"].size == 500 and np.diff(w["t"]) == pytest.approx(10e-9)
    assert w["t"][0] == pytest.approx(4.75e-9)                              # 每一點 = 那 10 ns 的中間
    assert w["duration"] == pytest.approx(100 * 20e-6)
    # 週期比記錄短 → 自動加長，而且是 16 點的倍數
    w = z.plan_wave({**WAVE, "period": 1e-6, "record_start": 3e-6})
    assert w["period"] / z.FS >= 9e-6 and w["period"] % 16 == 0
    assert z.plan_wave({**WAVE, "record_length": 5.001e-6})["n"] % 16 == 0
    for bad, text in (({"pulse_length": 20e-6}, "脈衝長度"), ({"record_length": 40e-6}, "記錄長度"),
                      ({"record_length": 8e-9, "time_step": 1e-6}, "時間解析度")):
        with pytest.raises(ConfigError, match=text):
            z.plan_wave({**WAVE, **bad})
    assert z.plan_wave({**WAVE, "pulse_length": 20e-6}, long_pulse=True)["pulse"] == 40000      # 16W 選配


def test_wave_flat_part_equals_s21(world):  # noqa: F811
    """脈衝的平坦段 = 那個頻率的 S21（同一個基準：收到 / 送出）；沒有脈衝的時候是 0。"""
    d = _connected()
    dev = world.devices["dev0001"]
    y, t = d.acquire("WAVE"), d.x_axis("WAVE")
    assert (t.name, t.unit) == ("Time", "s") and t.values.size == y.size == 500
    want = 1 - world.eta / (1 + 2j * (5.03e9 - world.f0) / world.kappa)
    flat = y[(t.values > 0.3e-6) & (t.values < 2.1e-6)]
    assert np.abs(flat - want).max() < 1e-6                                 # 解調之後不會轉
    assert np.abs(y[t.values > 2.3e-6]).max() < 1e-9 and np.abs(y[t.values < 0.2e-6]).max() < 1e-9
    w = dict(dev.writes)
    assert dev.qachannels[0].centerfreq() == 5.0e9 and w["qa/oscs/0/freq"] == pytest.approx(30e6)
    assert 20 * np.log10(w["qa/oscs/0/gain"]) == pytest.approx(-17) and w["qa/output/range"] == -30
    assert "repeat (100)" in w["qa/generator/program"] and "playZero(39840)" in w["qa/generator/program"]
    assert w["scope/configure"]["avg"] == 100 and world.syncs == 1
    # 序列器要在示波器準備好之後才開始
    assert [p for p, _ in dev.writes][-1] == "qa/generator/enable"


def test_wave_only_writes_what_changed(world):  # noqa: F811
    d = _connected()
    dev = world.devices["dev0001"]
    d.acquire("WAVE")
    dev.writes.clear()
    d.acquire("WAVE")
    assert [p for p, _ in dev.writes] == ["qa/generator/enable"]            # 即時圖一直讀：只重新觸發
    d.parameters["pulse_length"].set(1e-6)
    d.acquire("WAVE")
    names = [p for p, _ in dev.writes]
    assert "qa/spectroscopy/envelope/wave" in names and "qa/generator/program" not in names
    # 掃過 S21（Sweeper 會換掉觸發與序列程式）→ 全部重寫，波形照樣對
    y0 = d.acquire("WAVE")
    d.acquire("S21")
    dev.writes.clear()
    assert np.allclose(d.acquire("WAVE"), y0)
    assert {"qa/generator/program", "qa/spectroscopy/envelope/enable", "scope/configure"} <= {p for p, _ in dev.writes}


def test_s21_and_wave_in_one_shot(world):  # noqa: F811
    d = _connected()
    got = d.acquire_many(["S21", "QA0", "WAVE"])
    assert list(got) == ["S21", "QA0", "WAVE"] and got["S21"] is got["QA0"]
    assert got["S21"].size == 501 and got["WAVE"].size == 500 and len(world.sweeper.runs) == 1
    assert d.x_axis("S21").unit == "Hz" and d.x_axis("WAVE").unit == "s"


def test_wave_live_reading_keeps_output_off(world):  # noqa: F811
    d = _dev()
    d.connect()
    writes = world.devices["dev0001"].writes
    with live_reading():
        assert np.abs(d.acquire("WAVE")).max() < 1e-9
    assert ("qa/output/on", 1) not in writes and ("qa/input/on", 1) in writes
    assert np.abs(d.acquire("WAVE")).max() > 0.05                           # 正式量測才會自動開輸出


def test_wave_gives_way_and_times_out(world, monkeypatch):  # noqa: F811
    d = _connected()
    dev = world.devices["dev0001"]
    dev.scopes[0].stuck = True
    monkeypatch.setattr(type(d), "taken_by_other", lambda self: True)
    with pytest.raises(InstrumentBusy, match="讓出"):
        d.acquire("WAVE")
    assert dev.qachannels[0].generator.enable() == 0 and dev.scopes[0].enable() == 0      # 停乾淨才讓出去
    monkeypatch.setattr(type(d), "taken_by_other", lambda self: False)
    clock = iter(range(0, 10000, 3))
    monkeypatch.setattr(z.time, "monotonic", lambda: next(clock))
    with pytest.raises(InstrumentError, match="等不到觸發"):
        d.acquire("WAVE")
    dev.scopes[0].stuck = False
    dev.writes.clear()
    assert np.abs(d.acquire("WAVE")).max() > 0.05 and ("qa/mode", "spectroscopy") in dev.writes     # 失敗後全部重寫


def test_long_pulse_option(world):  # noqa: F811
    with pytest.raises(ConfigError, match="脈衝長度"):
        _connected().configure(pulse_length=20e-6, record_length=30e-6)
    world.devices["dev0001"].options = "QA16CH\n16W"
    d = _connected()
    d.configure(pulse_length=20e-6, record_length=30e-6)
    assert d.acquire("WAVE").size == 3000


def test_wave_needs_no_span(world):  # noqa: F811
    """只量波形時，S21 的 span / 點數不影響（頻率靠近範圍邊緣也可以）。"""
    d = _connected()
    d.configure(center_freq=8.45e9, span=1e6)
    assert d.acquire("WAVE").size == 500


def test_labber_settings_of_wave():
    vals = {"power": -47, "center_freq": 5.03e9, "input_range": -20, "output": True, **WAVE}
    got = {r[0]: (r[1], r[2]) for r in z.SHFQC.labber_settings_for("WAVE", vals, None, {})}
    assert got["Pulse length"] == (2e-6, "s") and got["# of waveform averages"][0] == 100 and "Span" not in got
    assert got["WAVE - Enabled"][0] == 1.0


def test_sim_wave_shows_ring_up_and_down():
    sim = DRIVERS.get("sim.shfqc")("S", real_driver="zi.shfqc", noise=0.0, eta=0.8, kappa=1e6, sweep_time=0)
    f0 = sim.f0
    sim.configure(center_freq=f0, span=10e6, points=1001, power=-30, **{**WAVE, "pulse_length": 4e-6, "record_length": 8e-6})
    y, t = np.abs(sim.acquire("WAVE")), sim.x_axis("WAVE").values
    assert sim.x_axis("WAVE").unit == "s" and y.size == t.size == 800
    assert y[t < 0.2e-6].max() < 1e-9                                       # 訊號還沒到
    s21 = np.abs(sim.acquire("S21")).min()
    first, flat = y[(t > 0.23e-6) & (t < 0.26e-6)].mean(), y[(t > 3.8e-6) & (t < 4.2e-6)].mean()
    assert flat == pytest.approx(s21, rel=0.05) and first > 2 * flat        # 腔還沒填滿 → 大部分直接通過；穩態 = S21
    after = y[t > 4.23e-6]
    assert after[0] > 0.3 * first and after[-1] < 0.01 * after[0]           # 脈衝結束後腔裡漏出來的，慢慢衰減


def test_catalog_and_estimate():
    cat = build_catalog(Station.from_lab(simulate=True))
    m = cat.measurer("SHFQC1")
    assert m.traces == ["S21", "WAVE", "SPEC"] and m.time_traces == ["WAVE"] and m.trace_labels["WAVE"] == "時域波形"
    s21, wave = m.defaults_for(["S21"]), m.defaults_for(["WAVE"])
    assert "points" in s21 and "pulse_length" not in s21 and "pulse_length" in wave and "points" not in wave
    assert {"center_freq", "power", "input_range"} <= set(s21) & set(wave)
    assert m.defaults_for(["QA0"]) == s21 and m.defaults_for(["S21", "WAVE", "SPEC"]) == m.defaults
    vna = cat.measurer("VNA1")
    assert vna.time_traces == [] and vna.defaults_for(["S21"]) == vna.defaults
    st = {"shots": 50000, "period": "20 us", "pulse_length": "2 us", "record_length": "5 us", "record_start": "0 us",
          "time_step": "10 ns"}
    t_wave = _measure_time(Block("measure", instrument="SHFQC1", traces=["WAVE"], settings=st), cat)
    t_s21 = _measure_time(Block("measure", instrument="SHFQC1", traces=["S21"], settings={}), cat)
    both = _measure_time(Block("measure", instrument="SHFQC1", traces=["S21", "WAVE"], settings=st), cat)
    assert t_wave == pytest.approx(1.0, abs=0.3) and both == pytest.approx(t_wave + t_s21)


def test_overload_is_reported(world):  # noqa: F811
    d = _connected()
    dev = world.devices["dev0001"]
    p = d.parameters["overload"]
    assert p.get() == "" and not p.settable
    dev.qachannels[0].input.overrangecount(3)
    assert p.get() == "輸入"
    dev.qachannels[0].output.overrangecount(1)
    assert p.get() == "輸入、輸出"
