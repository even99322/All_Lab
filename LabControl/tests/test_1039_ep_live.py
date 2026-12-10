"""1.0.39：EP n 擬合移到即時數據——在那裡量背景（寫入背景參數 → 量 → 改回）、循環時量一筆擬合一筆。"""
from __future__ import annotations

import time

import numpy as np
import pytest

pytest.importorskip("PyQt6")
from PyQt6 import QtWidgets  # noqa: E402

from labcontrol.analysis.ep import synth  # noqa: E402
from labcontrol.analysis.ep.background import Background  # noqa: E402
from labcontrol.analysis.ep.power import deembed, fit_power  # noqa: E402

F0 = synth.F0


def G(f):
    return 0.4 * np.exp(1.1j) * np.exp(-2j * np.pi * (f - F0) * 60e-9) * (1 + 0.1 * np.sin((f - F0) / 3e6))


BG_F = np.linspace(F0 - 20e6, F0 + 20e6, 20001)
DATA_F = F0 + np.arange(-1.5e6, 1.5e6 + 1, 1.7e3)


def trace(gap, seed=1):
    zs = (F0 - gap / 2 + 0j, F0 + gap / 2 + 0j)
    return synth.add_noise(synth.response(DATA_F, zs, synth.POLES, 1.0), 2e-5, seed) * G(DATA_F)


def _wait(cond, timeout=60.0):
    app = QtWidgets.QApplication.instance()
    t = time.time()
    while time.time() - t < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_power_fit_with_interpolated_background():
    bg = Background(BG_F, G(BG_F))
    f, Sn, info = deembed(DATA_F, trace(0.0), bg)
    assert info["interpolated"]
    r = fit_power(f, Sn, 400e3)
    assert r["ok"] and abs(r["n"] - 4) < 0.2
    z = (F0 + 0j, F0 + 0.4e6 + 0.5e6j)
    S1 = synth.add_noise(synth.response(DATA_F, z, synth.POLES, 1.0), 2e-5, 2) * G(DATA_F)
    assert abs(fit_power(*deembed(DATA_F, S1, bg)[:2], 400e3)["n"] - 2) < 0.2
    assert deembed(DATA_F, S1, Background(BG_F[:9000], G(BG_F[:9000])))[1] is None     # 不外推


def test_wide_background_narrow_data_window():
    """背景 4.9–5.1 GHz（20001 點）、數據 4.95–4.99 GHz（10001 點）：插值去背，n 照樣對；插值誤差有估計。"""
    f0 = 4.97e9
    poles = (f0 - 0.9e6 + 0.6e6j, f0 + 0.9e6 + 0.7e6j)

    def chain(f):
        return 0.4 * np.exp(1.1j) * np.exp(-2j * np.pi * (f - 4.9e9) * 300e-9) * (1 + 0.1 * np.sin((f - 4.9e9) / 3e6))

    fbg = np.linspace(4.9e9, 5.1e9, 20001)
    f = np.linspace(4.95e9, 4.99e9, 10001)
    bg = Background(fbg, chain(fbg))
    for z, want in (((f0 + 0j, f0 + 0j), 4), ((f0 + 0j, f0 + 0.4e6 + 0.5e6j), 2)):
        S = synth.add_noise(synth.response(f, z, poles, 1.0), 2e-5, 1) * chain(f)
        ff, Sn, info = deembed(f, S, bg)
        assert info["interpolated"] and info["interp_err"] < 1e-3
        assert abs(info["bg_step_Hz"] - 10e3) < 1 and abs(info["data_step_Hz"] - 4e3) < 1
        assert abs(fit_power(ff, Sn, 400e3)["n"] - want) < 0.2
    # 背景太疏（201 點、1 MHz 間隔）＋相位轉很快：插值誤差變大，要能看出來
    sparse = np.linspace(4.9e9, 5.1e9, 201)
    fast = lambda f: np.exp(-2j * np.pi * (f - 4.9e9) * 300e-9)        # noqa: E731
    info = deembed(f, synth.response(f, (f0 + 0j, f0 + 0j), poles) * fast(f), Background(sparse, fast(sparse)))[2]
    assert info["interp_err"] > 1e-2


class FakeVNA:
    """即時數據用的 backend：VNA 參數讀寫＋依目前設定產生 trace（帶量測鏈的增益與延遲）。"""

    def __init__(self):
        self.v = {"VNA1.start_freq": F0 - 1.5e6, "VNA1.stop_freq": F0 + 1.5e6, "VNA1.points": 1765,
                  "VNA1.if_bw": 1000.0, "VNA1.power": -10.0}
        self.sets = []
        self.reads = 0
        self.gap = 0.0

    def get(self, refs):
        return {r: (self.v[r], "") for r in refs if r in self.v}

    def set(self, ref, val):
        self.sets.append((ref, val))
        self.v[ref] = val
        return val

    def vna_traces(self, name, srcs, create):
        self.reads += 1
        f = np.linspace(self.v["VNA1.start_freq"], self.v["VNA1.stop_freq"], int(self.v["VNA1.points"]))
        if f[-1] - f[0] > 10e6:                                      # 背景：寬頻、沒有共振
            S = G(f) * (1 + 0j)
        else:
            zs = (F0 - self.gap / 2 + 0j, F0 + self.gap / 2 + 0j)
            S = synth.add_noise(synth.response(f, zs, synth.POLES, 1.0), 2e-5, self.reads) * G(f)
        time.sleep(0.01)
        return f, {s: S for s in srcs}, "Hz"


@pytest.fixture
def live(monkeypatch, tmp_path):
    if QtWidgets.QApplication.instance() is None:
        pytest.skip("沒有 QApplication")
    import labcontrol.apps.qt.live.ep_window as epw
    from labcontrol.apps.qt.live.vna_panel import VNAPanel

    monkeypatch.setattr(epw, "lab_path", lambda *p: tmp_path.joinpath(*p))
    panel = VNAPanel()
    be = FakeVNA()
    panel.backend = be
    panel.vna.addItem("VNA1", "VNA1")
    panel.params = {k: {"ref": f"VNA1.{k}", "settable": True, "kind": "float", "unit": u, "display_unit": d}
                    for k, u, d in (("start_freq", "Hz", "GHz"), ("stop_freq", "Hz", "GHz"), ("points", "", ""),
                                    ("if_bw", "Hz", "Hz"), ("power", "dBm", "dBm"))}
    panel._build_form()
    panel.read_params()
    assert _wait(lambda: panel.edits["start_freq"].text() not in ("", "—"))
    panel.current_provider = lambda: [("電流源1", 0.0), ("電流源2", 0.0)]
    panel.open_ep()
    w = epw._WINDOW
    yield panel, be, w
    panel.cont.setChecked(False)
    w.hide()
    epw._WINDOW = None


def test_measure_background_restores_vna_settings(live):
    panel, be, w = live
    assert abs(float(w.bg_edit["start_freq"].text()) * 1e9 - (F0 - 4.5e6)) < 1      # 用目前 VNA 範圍、往外加寬
    w.bg_edit["start_freq"].setText(f"{(F0 - 20e6) / 1e9:.6f}")
    w.bg_edit["stop_freq"].setText(f"{(F0 + 20e6) / 1e9:.6f}")
    w.bg_edit["points"].setText("20001")
    w.bg_avg.setValue(3)
    before = dict(be.v)
    w.measure_background(confirm=False)
    assert _wait(lambda: w.bg is not None)
    assert w.bg.frequency_Hz.size == 20001 and abs(w.bg.frequency_Hz[0] - (F0 - 20e6)) < 1
    assert be.reads == 3                                                         # 平均 3 次
    assert be.v == before                                                        # 量完改回原本設定
    assert ("VNA1.points", 20001) in be.sets
    saved = list((w._prefs_path.parent / "ep" / "backgrounds").glob("BG_*.npz"))
    assert len(saved) == 1
    z = np.load(saved[0])
    assert z["S_bg"].dtype == np.complex128 and z["frequency_Hz"].size == 20001
    assert not panel.busy and panel.b_read.isEnabled()


def test_loop_measures_one_fits_one(live):
    panel, be, w = live
    w.set_background(Background(BG_F, G(BG_F)), "bg")
    be.gap = 0.0
    panel.interval.setValue(0.0)
    panel.cont.setChecked(True)
    seen = []
    assert _wait(lambda: seen.append(panel.rate.text()) or w.count >= 4, 90)
    assert any("擬合" in t for t in seen)                                       # 狀態列：讀取＋擬合時間
    panel.cont.setChecked(False)
    _wait(lambda: not panel._reading and not w._busy_fit, 20)
    assert w.skipped == 0 and w.count == len(w.frames)                        # 每一條都擬合了（沒有跳過）
    assert all(abs(e["n"] - 4) < 0.3 for e in w.history)
    assert "n = " in w.nlabel.text()
    out = w.export(w._prefs_path.parent / "out")
    assert (out / "n_results.csv").read_text(encoding="utf-8").startswith("time,index,current_name,I_A,mode,n,")


def test_no_background_no_fit_and_hidden_window_gets_nothing(live):
    panel, be, w = live
    panel.read_trace()
    assert _wait(lambda: w.current is not None)
    assert "背景" in w.current["error"] and not w.history
    n = len(w.frames)
    w.hide()
    panel.read_trace()
    assert _wait(lambda: be.reads >= 2)
    _wait(lambda: False, 0.5)
    assert len(w.frames) == n                                                  # 關掉（隱藏）就不收
