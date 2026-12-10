"""1.0.37：EP n 次方擬合視窗——先去背（背景頻點不同就插值）、擬合谷底 |S|² ∝ |f − f0|ⁿ、n 對電流。"""
from __future__ import annotations

import time
import warnings
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("PyQt6")
from PyQt6 import QtWidgets  # noqa: E402

from labcontrol.analysis.ep import synth  # noqa: E402
from labcontrol.analysis.ep.background import Background  # noqa: E402
from labcontrol.analysis.ep.power import deembed, fit_power  # noqa: E402
from labcontrol.core.events import EventBus  # noqa: E402

F0 = synth.F0


def G(f):
    """量測鏈（增益、延遲、漣波）：背景要把它除掉。"""
    return 0.4 * np.exp(1.1j) * np.exp(-2j * np.pi * (f - F0) * 60e-9) * (1 + 0.1 * np.sin((f - F0) / 3e6))


BG_F = np.linspace(F0 - 20e6, F0 + 20e6, 20001)          # 電流 0、大範圍、點數多
DATA_F = F0 + np.arange(-1.5e6, 1.5e6 + 1, 1.7e3)       # 頻點跟背景對不齊


def trace(gap, seed=1):
    zs = (F0 - gap / 2 + 0j, F0 + gap / 2 + 0j)
    return synth.add_noise(synth.response(DATA_F, zs, synth.POLES, 1.0), 2e-5, seed) * G(DATA_F)


def _wait(cond, timeout=30.0):
    app = QtWidgets.QApplication.instance()
    t = time.time()
    while time.time() - t < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_power_fit_needs_background_and_interpolates():
    bg = Background(BG_F, G(BG_F))
    f, Sn, info = deembed(DATA_F, trace(0.0), bg)
    assert info["interpolated"]
    r = fit_power(f, Sn, 400e3)
    assert r["ok"] and abs(r["n"] - 4) < 0.2 and abs(r["n_left"] - 4) < 0.3 and abs(r["n_right"] - 4) < 0.3
    z = (F0 + 0j, F0 + 0.4e6 + 0.5e6j)                       # 簡單零點
    S1 = synth.add_noise(synth.response(DATA_F, z, synth.POLES, 1.0), 2e-5, 2) * G(DATA_F)
    r1 = fit_power(*deembed(DATA_F, S1, bg)[:2], 400e3)
    assert r1["ok"] and abs(r1["n"] - 2) < 0.2
    # 沒去背：增益漣波與延遲還在；背景沒涵蓋 → 不外推
    narrow = Background(BG_F[:9000], G(BG_F[:9000]))
    assert deembed(DATA_F, S1, narrow)[1] is None


@pytest.fixture
def win():
    if QtWidgets.QApplication.instance() is None:
        pytest.skip("沒有 QApplication")
    from labcontrol.apps.qt.workbench.ep_panel import EPWindow

    bus = EventBus()
    w = EPWindow(bus=bus)
    yield w, bus
    w.shutdown()


def test_window_requires_background_then_fits_n_per_current(win, tmp_path):
    w, bus = win
    ch = SimpleNamespace(name="S21", vector=True, complex=True, x_values=DATA_F)
    bus.publish("run.started", run_id="r1", dataset=SimpleNamespace(channels=[ch],
                                                                    axes=[SimpleNamespace(name="magnet_X2", unit="A")]))
    assert _wait(lambda: w.cur_axis.currentText() == "magnet_X2")
    # 1.0.38：視窗關著（隱藏）不收、不擬合
    bus.publish("point.shot", run_id="r1", index=0, setpoints={"magnet_X2": 0.1626}, shot={"S21": trace(300e3, 1)})
    time.sleep(0.5)
    QtWidgets.QApplication.processEvents()
    assert not w.frames and w.current is None
    w.show()
    bus.publish("point.shot", run_id="r1", index=0, setpoints={"magnet_X2": 0.1626}, shot={"S21": trace(300e3, 1)})
    assert _wait(lambda: w.current is not None)
    assert "背景" in w.current["error"] and not w.history          # 沒背景不擬合
    # 背景檔（labcontrol .nc，兩條 → 平均），頻點跟數據不同
    xr = pytest.importorskip("xarray")
    ds = xr.Dataset({"S21": (("rep", "frequency"), np.stack([G(BG_F), G(BG_F)]))},
                    coords={"rep": ("rep", np.array([0.0, 1.0]), {"units": "", "si_units": "", "si_scale": 1.0}),
                            "frequency": ("frequency", BG_F, {"units": "Hz"})},
                    attrs={"schema": "labcontrol-nc/1", "labcontrol": "{}"})
    p = tmp_path / "bg.nc"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ds.to_netcdf(p, engine="h5netcdf", invalid_netcdf=True)
    w.load_background(p, average=True)
    assert w.bg is not None and w.bg.note == "2 條平均"
    assert _wait(lambda: w.history)                                  # 用最新一條重算
    for k, gap in enumerate((150e3, 40e3, 0.0)):
        bus.publish("point.shot", run_id="r1", index=k + 1, setpoints={"magnet_X2": 0.1627 + k * 1e-5},
                    shot={"S21": trace(gap, k + 2)})
        assert _wait(lambda k=k: w.history and abs(w.history[-1]["I_A"] - (0.1627 + k * 1e-5)) < 1e-12)
    last = w.history[-1]
    assert abs(last["n"] - 4) < 0.25 and "n = " in w.nlabel.text()
    assert w.history[1]["warning"] and not last["warning"]           # 兩個分開的谷：n 不可靠，要提醒
    out = w.export(tmp_path)
    assert (out / "n_results.csv").read_text(encoding="utf-8").startswith("time,I_A,n,")
    assert (out / "background.npz").exists() and (out / "frames_raw.npz").exists()
