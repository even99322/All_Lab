"""SHFQC+：SG 同步脈衝、頻譜（SPEC）、10 MHz 參考時鐘、外部觸發、觸發輸出、過載寫進資料檔。"""
from __future__ import annotations

import numpy as np
import pytest

import labcontrol.drivers  # noqa: F401
from labcontrol.core.errors import ConfigError, InstrumentError
from labcontrol.core.station import Station
from labcontrol.drivers.zurich import shfqc as z
from labcontrol.scheme.catalog import build_catalog
from labcontrol.scheme.compile import _measure_time, compile_scheme
from labcontrol.scheme.model import Block, Scheme

from tests.test_shfqc import _dev, world  # noqa: F401
from tests.test_shfqc_wave import _connected


# ---- SG 同步脈衝 -----------------------------------------------------------------------------
@pytest.mark.parametrize("delay", [0.0, 0.5e-9, 7.5e-9, 8e-9, 17e-9, 300.5e-9, -0.5e-9, -100e-9, -1.2345e-6])
def test_plan_sg_puts_the_pulse_where_asked(delay):
    env = np.ones(20, complex)
    lead = z.sg_lead([delay, 0.0])
    gap, w = z.plan_sg(env, delay, lead)
    assert w.size % 16 == 0 and w.size >= 32 and gap % 16 == 0 and (gap == 0 or gap >= 32)
    assert lead % 16 == 0 and (lead == 0 or lead >= 32)
    first = gap + int(np.nonzero(w)[0][0]) - lead
    assert first == round(delay * z.FS) and int(np.count_nonzero(w)) == 20


def _pump(d, key="sg1", **kw):
    ch = d.channels[key]
    for k, v in {"freq": 5.03e9, "power": -20, "mode": "pulse", "waveform": "square(L)", "pulse_length": 200e-9, "output": True,
                 **kw}.items():
        ch.parameters[k].set(v)
    return ch


def test_sg_pulse_is_in_step_with_the_qa_pulse(world):  # noqa: F811
    """延遲、相位、功率、頻率都要對：假示波器只有在 AWG 的程式、觸發來源、波形、調變全部寫對時才看得到 SG 的脈衝。"""
    d = _connected()
    world.eta = 0.0                                     # 樣品全穿透：QA 的脈衝 = 1
    alone = d.acquire("WAVE")
    t = d.x_axis("WAVE").values
    ch = _pump(d, delay=2.5e-6, phase=30.0)
    y = d.acquire("WAVE") - alone
    on = (t > 224e-9 + 2.5e-6 + 20e-9) & (t < 224e-9 + 2.7e-6 - 20e-9)
    assert np.abs(y[(t < 2.7e-6) | (t > 2.95e-6)]).max() < 1e-9
    a = np.abs(y[on])
    assert a.max() - a.min() < 1e-6 and 20 * np.log10(a.mean()) == pytest.approx(-20 - (-47), abs=0.01)     # 以 QA 的 −47 dBm 為基準
    first = np.angle(y[on].mean(), deg=True)
    ch.parameters["phase"].set(120.0)
    y = d.acquire("WAVE") - alone
    assert (np.angle(y[on].mean(), deg=True) - first + 180) % 360 - 180 == pytest.approx(90, abs=0.01)
    dev = world.devices["dev0001"]
    assert not any("sines/0/i/enable" in p and v for p, v in dev.writes[-60:])                 # 連續波要關
    ch.parameters["delay"].set(-0.3e-6)                 # 比 QA 早：QA 的觸發往後挪
    y = d.acquire("WAVE") - alone
    n = np.nonzero(np.abs(y) > 1e-6)[0]
    assert t[n[-1]] == pytest.approx(224e-9 - 0.1e-6, abs=11e-9) and "setTrigger(2)" in dev.qachannels[0].generator.program


def test_sg_pulse_only_reloads_what_changed(world):  # noqa: F811
    d = _connected()
    ch = _pump(d)
    dev = world.devices["dev0001"]
    d.acquire("WAVE")
    dev.writes.clear()
    d.acquire("WAVE")
    assert [p for p, _ in dev.writes] == ["qa/generator/enable"]
    ch.parameters["phase"].set(10.0)                    # 相位不用重載
    ch.parameters["pulse_length"].set(208e-9)
    dev.writes.clear()
    d.acquire("WAVE")
    names = [p for p, _ in dev.writes]
    assert "sg0/awg/waves" in names and dev.sgchannels[0].awg.enable()
    ch.parameters["mode"].set("cw")                     # 改回連續波：序列器停、調變關、正弦開
    sg = dev.sgchannels[0]
    assert not sg.awg.enable() and not sg.awg.modulation.enable() and sg.sines[0].i.enable()
    d.acquire("WAVE")
    assert "setTrigger(3)" not in dev.qachannels[0].generator.program


def test_sg_pulse_stretches_the_period(world):  # noqa: F811
    d = _connected()
    _pump(d, delay=30e-6)
    d.acquire("WAVE")
    prog = world.devices["dev0001"].qachannels[0].generator.program
    assert int(prog.split("playZero(")[2].split(")")[0]) / z.FS > 30.2e-6
    with pytest.raises(ConfigError):
        d.channels["sg1"].parameters["waveform"].set("gauss(5000)")


# ---- 頻譜 -----------------------------------------------------------------------------------
SPEC = {"spec_span": 10e6, "rbw": 50e3, "spec_averages": 20}


def test_spectrum_reads_the_power_and_sends_nothing(world):  # noqa: F811
    d = _dev()
    d.connect()
    world.tones = [(5.0261e9, -60.0), (5.0235e9, -75.0)]
    d.configure(center_freq=5.0248e9, power=-10, input_range=-20, output=False, **SPEC)
    v, x = d.acquire("SPEC"), d.x_axis("SPEC")
    assert x.unit == "Hz" and x.values.size == v.size == 401 and x.values[0] == pytest.approx(5.0198e9)
    dbm = 20 * np.log10(np.abs(v))
    assert dbm.max() == pytest.approx(-60, abs=0.1) and x.values[dbm.argmax()] == pytest.approx(5.0261e9, abs=1)
    assert dbm[np.argmin(np.abs(x.values - 5.0235e9))] == pytest.approx(-75, abs=0.5)
    log = dict(world.sweeper_log)
    assert log["sweep/oscillator_gain"] == 0.0 and log["sweep/psd"] is True and log["average/integration_time"] == 20e-6
    assert not world.devices["dev0001"].qachannels[0].output.on()             # 輸出開關照原本的
    d.configure(span=10e6, points=11)
    s21 = d.acquire("S21")
    assert dict(world.sweeper_log)["sweep/psd"] is False and np.abs(s21).max() == pytest.approx(1, abs=0.2)
    with pytest.raises(ConfigError, match="點"):
        d.configure(spec_span=1e9, rbw=1e3)


def test_spectrum_estimate_and_unit(world):  # noqa: F811
    st = Station.from_lab(simulate=True)
    st.connect(["SHFQC1"])
    cat = build_catalog(st)
    b = Block("measure", instrument="SHFQC1", traces=["SPEC"], settings={"spec_span": "10 MHz", "rbw": "50 kHz", "spec_averages": 100})
    assert 401 * 100 / 50e3 <= _measure_time(b, cat) <= 1.0                # 401 點 × 100 次 ÷ RBW，再加每點換頻率
    assert compile_scheme(Scheme("s", [b, Block("save")]), cat).ok
    st.close()


# ---- 時鐘與觸發 --------------------------------------------------------------------------------
def test_reference_clock(world, monkeypatch):  # noqa: F811
    d = _connected()
    ref = world.devices["dev0001"].system.clocks.referenceclock
    d.parameters["ref_clock"].set("external")
    assert ref.in_.source() == 1 and d.parameters["ref_status"].get() == "外部時鐘 10 MHz，已鎖定"
    d.parameters["ref_out"].set(True)
    assert ref.out.enable() == 1 and ref.out.freq() == 10e6
    d.parameters["ref_clock"].set("internal")
    world.ref_ok = False                                # 沒接線：改回內部並說明
    with pytest.raises(InstrumentError, match="Ref In"):
        d.parameters["ref_clock"].set("external")
    assert ref.in_.source() == 0 and d.parameters["ref_clock"].get() == "internal"


def test_external_trigger(world, monkeypatch):  # noqa: F811
    d = _connected()
    d.configure(trigger="external", trigger_level=1.2, shots=10)
    world.ext_trigger = True
    y = d.acquire("WAVE")
    qa = world.devices["dev0001"].qachannels[0]
    assert np.abs(y).max() > 0.5 and qa.triggers[0].level() == 1.2 and qa.generator.auxtriggers[0].channel() == "chan0trigin0"
    assert "waitDigTrigger(1)" in qa.generator.program
    world.ext_trigger = False                           # 沒有訊號：說清楚要檢查什麼
    clock = [0.0]
    monkeypatch.setattr(z.time, "monotonic", lambda: clock.__setitem__(0, clock[0] + 1) or clock[0])
    with pytest.raises(InstrumentError, match="Trig In A"):
        d.acquire("WAVE")


def test_trigger_out(world):  # noqa: F811
    d = _connected()
    m = world.devices["dev0001"].qachannels[0].markers[0]
    d.parameters["trigger_out"].set(True)
    assert m.source() == "chan0seqtrig0"
    d.parameters["trigger_out"].set(False)
    assert m.source() == "swtrig0"


# ---- 過載寫進資料檔、時域去背 -----------------------------------------------------------------------


def test_overload_goes_into_the_file():
    from types import SimpleNamespace

    from labcontrol.data.dataset import Dataset
    from labcontrol.measure.procedures import TraceSweep

    ds, said = Dataset("t", [], []), []
    ctx = SimpleNamespace(dataset=ds, log=lambda text, *_a: said.append(text))
    r = SimpleNamespace(ref="SHFQC1", trace="WAVE", name="WAVE")
    TraceSweep._note_overload(None, ctx, r, SimpleNamespace(last_overload=""))
    assert "overload" not in ds.metadata
    for _ in range(2):
        TraceSweep._note_overload(None, ctx, r, SimpleNamespace(last_overload="輸入"))
    assert ds.metadata["overload"] == [{"point": 0, "trace": "WAVE", "where": "輸入"}] * 2 and len(said) == 1


def test_driver_remembers_overload(world):  # noqa: F811
    d = _connected()
    d.acquire("WAVE")
    assert d.last_overload == ""
    world.devices["dev0001"].qachannels[0].input.overrangecount(2)
    d.acquire("S21")
    assert d.last_overload == "輸入"


def test_time_domain_background_is_subtracted():
    from labcontrol.analysis.debackground import debackground_dataset
    from labcontrol.data.dataset import ChannelSpec, Dataset, PointRecord

    t, f = np.linspace(0, 1e-6, 5), np.linspace(5e9, 5.1e9, 5)
    chans = [ChannelSpec("WAVE", vector=True, complex=True, x_unit="s", x_values=t),
             ChannelSpec("S21", vector=True, complex=True, x_unit="Hz", x_values=f)]

    def ds(w, s):
        d = Dataset("d", [], chans)
        d.add(PointRecord(0, {}, [{"WAVE": np.asarray(w, complex), "S21": np.asarray(s, complex)}]))
        return d
    out = debackground_dataset(ds([0, 1, 2, 3, 0], [2] * 5), ds([0, 1, 1, 1, 0], [4j] * 5))
    got = out.records[0].data
    assert np.allclose(got["WAVE"], [0, 0, 1, 2, 0]) and np.allclose(got["S21"], -0.5j)
    assert out.metadata["debackground"]["subtracted"] == ["WAVE"]
