"""1.0.43：SHFQC+ driver（S21 頻譜量測、SG 通道連續波）。用 tests/fake_zhinst.py 代替 zhinst-toolkit。"""
from __future__ import annotations

import sys
import types

import numpy as np
import pytest

import labcontrol.drivers  # noqa: F401
from labcontrol.core.errors import ConfigError, InstrumentError
from labcontrol.drivers.zurich import shfqc as z

from tests.fake_zhinst import World


@pytest.fixture
def world(monkeypatch):
    w = World()
    pkg = types.ModuleType("zhinst")
    mod = w.module()
    pkg.toolkit = mod
    monkeypatch.setitem(sys.modules, "zhinst", pkg)
    monkeypatch.setitem(sys.modules, "zhinst.toolkit", mod)
    monkeypatch.setattr(z.time, "sleep", lambda s: w.sleeps.append(s))
    return w


def _dev(**kw):
    return z.SHFQC("SHFQC1", device="dev0001", host="192.0.2.10", interface="1GbE", **kw)


def test_plans():
    assert z.plan_power(-30) == (-30.0, 1.0)
    rng, gain = z.plan_power(-47)                      # 低於 -30 dBm：範圍 -30，用振幅補
    assert rng == -30 and 20 * np.log10(gain) == pytest.approx(-17)
    assert z.plan_power(-12) == (-10.0, pytest.approx(10 ** (-2 / 20)))
    with pytest.raises(ConfigError):
        z.plan_power(12)
    assert z.plan_center(5.0198e9, 5.0298e9) == 5.0e9
    assert z.plan_center(4.3e9, 5.3e9) == 4.8e9        # 整整 1 GHz：中心要剛好在中間
    assert z.plan_center(5.099e9, 5.101e9) in (5.0e9, 5.2e9)       # 200 MHz 一格（LabOne 24.10 起）
    with pytest.raises(ConfigError, match="4.8 GHz，或頻寬縮到 800 MHz"):
        z.plan_center(4.4e9, 5.4e9)
    assert z.plan_center(0.55e9, 0.56e9) == 1.0e9      # QA 合成器最低 1 GHz
    with pytest.raises(ConfigError):
        z.plan_center(4e9, 5.2e9)                       # 超過 1 GHz
    with pytest.raises(ConfigError):
        z.plan_center(0.05e9, 0.05e9, z.SG_SYNTH)


def test_connect_is_read_only(world):
    d = _dev()
    d.connect()
    dev = world.devices["dev0001"]
    assert dev.writes == [] and dev.interface == "1GbE" and world.sessions[0].host == "192.0.2.10"
    assert d.idn() == "Zurich Instruments,SHFQC,dev0001"
    assert sorted(d.channels) == [f"sg{i}" for i in range(1, 7)]
    assert d.channels["sg1"].parameters["freq"].get() == 5e9     # 合成器 5 GHz + 振盪器 0
    assert d.parameters["output"].get() is False


def test_connect_errors(world, monkeypatch):
    with pytest.raises(ConfigError, match="device"):
        z.SHFQC("SHFQC1").connect()
    with pytest.raises(InstrumentError, match="連不到"):
        z.SHFQC("SHFQC1", device="dev9999").connect()
    world.devices["dev0001"].compatible = False
    with pytest.raises(InstrumentError, match="版本不一致"):
        _dev().connect()
    monkeypatch.setitem(sys.modules, "zhinst.toolkit", None)
    with pytest.raises(ConfigError, match="zhinst"):
        _dev().connect()


def test_s21_like_a_vna(world):
    d = _dev()
    d.connect()
    d.configure(center_freq=5.0248e9, span=10e6, points=201, power=-47, input_range=-20,
                averages=4, integration_time=50e-6)
    dev = world.devices["dev0001"]
    assert ("qa/output/on", 1) in dev.writes and ("qa/input/on", 1) in dev.writes
    z21 = d.acquire("S21")
    x = d.x_axis("S21").values
    assert x[0] == pytest.approx(5.0198e9) and x[-1] == pytest.approx(5.0298e9) and z21.size == 201
    # 正規化後：遠離共振 ≈ 1（0 dB），共振處 ≈ 1 - η
    assert abs(z21[0]) == pytest.approx(1.0, abs=0.01) and abs(z21[100]) == pytest.approx(0.1, abs=0.01)
    run = world.sweeper.runs[-1]
    assert run["device_center"] == 5.0e9 and run["device_in"] == -20 and run["device_out"] == -30
    assert run["sleeps_before"] == [0.5]                # 換中心頻率 / 範圍後等 0.5 秒才量
    sw = world.sweeper
    assert sw.sweep.start_freq() == pytest.approx(19.8e6) and sw.sweep.stop_freq() == pytest.approx(29.8e6)
    assert 20 * np.log10(sw.sweep.oscillator_gain()) == pytest.approx(-17)
    assert sw.average.num_averages() == 4 and sw.average.integration_time() == 50e-6
    assert sw.average.mode() == "sequential" and sw.rf.channel() == 0
    # 同樣設定再量、只改 span：不用再等；改功率換範圍：要等
    d.parameters["span"].set(20e6)
    d.acquire()
    assert world.sleeps == [0.5]
    d.parameters["power"].set(-22)
    d.acquire("QA0")                                     # 舊方案的 QA0 = S21
    assert world.sleeps == [0.5, 0.5] and world.sweeper.runs[-1]["device_out"] == -20
    with pytest.raises(ConfigError):
        d.acquire("S11")


def test_live_reading_never_turns_output_on(world):
    """只是看即時曲線：QA 輸出關著就照關著讀；量測才會自動開。頻率軸跟著新的設定。"""
    from labcontrol.core import live_reading

    d = _dev()
    d.connect()
    writes = world.devices["dev0001"].writes
    with live_reading():
        assert np.abs(d.acquire("S21")).max() < 1e-3                  # 沒有輸出 → 只有雜訊，但讀得到
    assert d.parameters["output"].get() is False and ("qa/output/on", 1) not in writes
    assert ("qa/input/on", 1) in writes                               # 接收端要開
    d.parameters["center_freq"].set(5.5e9)
    assert d.x_axis().values.mean() == pytest.approx(5.5e9)
    d.acquire("S21")
    assert d.parameters["output"].get() is True


def test_bad_settings_fail_before_measuring(world):
    d = _dev()
    d.connect()
    with pytest.raises(Exception, match="超出允許範圍"):
        d.configure(center_freq=5e9, span=1.2e9)
    with pytest.raises(ConfigError, match="不在 SHFQC 的範圍"):
        d.configure(center_freq=8.4e9, span=0.5e9)        # 8.15–8.65 GHz：合成器最高 8 GHz ± 0.5
    with pytest.raises(Exception):
        d.configure(foo=1)


def test_close_only_turns_off_what_it_turned_on(world):
    d = _dev()
    d.connect()
    d.configure(center_freq=5e9, span=1e6, points=11)
    d.close()
    dev = world.devices["dev0001"]
    assert dev.writes[-2:] == [("qa/output/on", 0), ("qa/input/on", 0)]
    dev.qachannels[0].output.on(1)
    dev.writes.clear()
    d2 = _dev()
    d2.connect()
    d2.close()
    assert dev.writes == []                              # 本來就開著的：不關


def test_center_frequency_the_instrument_changed_is_an_error(world):
    """LabOne 自己把中心頻率改成別的值（步進跟程式不同）→ 不能照原本的頻率軸畫下去。"""
    d = _dev()
    d.connect()
    qa = world.devices["dev0001"].qachannels[0]
    qa.input.rflfpath(0)                                 # 有人在 LabOne 切到 LF path
    d.configure(center_freq=5.1e9, span=10e6)
    d.acquire("S21")
    assert qa.centerfreq() in (5.0e9, 5.2e9) and qa.input.rflfpath() == 1 and qa.output.rflfpath() == 1
    x = d.x_axis("S21").values
    assert abs(world.sweeper.runs[-1]["device_center"] + world.sweeper.sweep.start_freq() - x[0]) < 1
    type(qa.centerfreq).grid, old = 400e6, type(qa.centerfreq).grid
    try:
        d.configure(center_freq=5.4e9)
        with pytest.raises(InstrumentError, match="實際是"):
            d.acquire("S21")
    finally:
        type(qa.centerfreq).grid = old
    d.acquire("S21")                                     # 之後正常：會重新寫一次中心頻率


def test_sg_continuous_wave(world):
    d = _dev()
    d.connect()
    dev = world.devices["dev0001"]
    sg1, sg2 = d.channels["sg1"], d.channels["sg2"]
    sg1.parameters["freq"].set(6.05e9)
    sg1.parameters["power"].set(-27)
    sg1.parameters["output"].set(True)
    synth = dev.synthesizers[1].centerfreq()
    assert synth in (6.0e9, 6.2e9)
    assert dev.sgchannels[0].oscs[0].freq() == pytest.approx(6.05e9 - synth)
    assert dev.sgchannels[0].output.range() == -25
    s0 = dev.sgchannels[0].sines[0]
    assert 20 * np.log10(s0.i.cos.amplitude()) == pytest.approx(-2) and s0.q.sin.amplitude() == s0.i.cos.amplitude()
    assert s0.i.enable() == 1 and s0.q.enable() == 1 and dev.sgchannels[0].output.on() == 1
    assert sg1.parameters["freq"].get() == 6.05e9
    # SG2 跟 SG1 共用合成器：SG1 開著時 SG2 只能在中心 ±500 MHz
    sg2.parameters["freq"].set(6.3e9)
    assert dev.synthesizers[1].centerfreq() == synth
    with pytest.raises(ConfigError, match="共用"):
        sg2.parameters["freq"].set(7.5e9)
    assert sg2.parameters["freq"].get() == 6.3e9         # 失敗時不改
    sg1.parameters["output"].set(False)
    sg2.parameters["freq"].set(7.5e9)                    # SG1 關掉之後可以換合成器中心
    assert dev.synthesizers[1].centerfreq() in (7.4e9, 7.6e9)
    # SG3 用另一個合成器，不受影響
    d.channels["sg3"].parameters["freq"].set(3e9)
    assert dev.synthesizers[2].centerfreq() == 3e9 and dev.synthesizers[1].centerfreq() in (7.4e9, 7.6e9)


def test_fewer_sg_channels(world):
    world.devices["dev0001"] = type(world.devices["dev0001"])("dev0001", n_sg=2)
    d = _dev()
    d.connect()
    d.channels["sg2"].parameters["freq"].set(5.2e9)
    with pytest.raises(ConfigError, match="只有 2 個"):
        d.channels["sg3"].parameters["output"].set(True)


def test_labber_settings_and_sim():
    from labcontrol.core.registry import DRIVERS

    rows = z.SHFQC.labber_settings_for("S21", {"power": -47, "center_freq": 5.0248e9, "span": 10e6, "points": 11,
                                               "averages": 2, "integration_time": 1e-5, "input_range": -20,
                                               "output": True}, None, {})
    got = {r[0]: r[1] for r in rows}
    assert got["Output range"] == -30 and got["Synthesizer frequency"] == 5e9 and got["S21 - Enabled"] == 1.0
    sim = DRIVERS.get("sim.shfqc")("S", real_driver="zi.shfqc", sim={})
    assert sim.trace_list() == ["S21", "WAVE", "SPEC"] and sorted(sim.channels) == [f"sg{i}" for i in range(1, 7)]
    sim.configure(center_freq=5.0248e9, span=10e6, points=11, power=-30)
    assert sim.acquire("QA0").shape == (11,)
    sim.channels["sg2"].parameters["power"].set(-20)
    assert sim.channels["sg2"].parameters["power"].get() == -20


def test_sg_parameters_in_catalog():
    from labcontrol.core.station import Station
    from labcontrol.scheme.catalog import build_catalog

    st = Station.from_lab(simulate=True)
    cat = build_catalog(st)
    refs = {t.ref for t in cat.targets}
    assert {"SHFQC1.sg1.freq", "SHFQC1.sg6.power", "SHFQC1.sg3.output"} & refs >= {"SHFQC1.sg1.freq", "SHFQC1.sg6.power"}
    assert cat.measurer("SHFQC1").traces == ["S21", "WAVE", "SPEC"]


def test_add_dialog_takes_the_serial():
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.server.add_dialog import AddInstrumentDialog
    from tests.test_server import fake_station

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    dlg = AddInstrumentDialog(fake_station())
    dlg.select_driver("zi.shfqc")
    assert not dlg.b_scan.isEnabled() and dlg.address.isEnabled()
    dlg.address.setEditText("DEV12345@192.0.2.5")
    assert dlg.options() == {"driver": "zi.shfqc", "device": "dev12345", "host": "192.0.2.5"}
    dlg.address.setEditText("TCPIP0::192.0.2.5::INSTR")
    with pytest.raises(ValueError, match="序號"):
        dlg.options()
    dlg.select_driver("rs.zna")
    assert dlg.b_scan.isEnabled()
