"""SHFQC+ 即時圖的「頻譜」模式、參考相減、脈衝判讀、找梳齒、衰減模型、觸發設定。"""
import numpy as np
import pytest

from labcontrol.apps.qt.live.wave_tools import LEAK, NO_YIG

from tests.test_domain_layout import gui, lab, measure, pump, win  # noqa: F401
from tests.test_wave_gui import S21, WAVE, _live, _unit
from tests.test_wave_tools_gui import _wave_live

SPEC = "spec"


def _set(vna, **kw):
    """填表單、套用，等到圖是用新設定量的。"""
    for k, v in kw.items():
        e = vna.edits[k]
        (e.setCurrentText if hasattr(e, "setCurrentText") else e.setText)(v)
        vna._mark(k)
    vna.apply()
    assert pump(lambda: not vna.dirty)


# ---- 頻譜 -----------------------------------------------------------------------------------
@gui
def test_spectrum_mode_and_comb(win):  # noqa: F811
    vna = _live(win)
    inst = win.station["SHFQC1"]
    vna.mode_switch.buttons[SPEC].click()
    assert pump(lambda: vna.last is not None and list(vna.last[2]) == ["SPEC"] and _unit(vna) == "Hz")
    assert vna.selected_views() == ["SPEC:dbm"] and tuple(f for f, b in vna.vbtn.items() if b.isVisible()) == ("dbm", "nw")
    assert {"spec_span", "rbw", "spec_averages", "center_freq"} <= set(vna.edits) and not {"points", "pulse_length"} & set(vna.edits)
    assert vna.comb.button.isVisible() and not vna.decay.button.isVisible() and not vna.refs.button.isVisible()
    vna.comb.button.click()
    assert pump(lambda: vna.comb.result is not None) and not vna.comb.result.is_comb
    ch = inst.channels["sg1"]                               # 開泵浦：長出頻率梳
    ch.parameters["freq"].set(inst.parameters["center_freq"].get())
    ch.parameters["power"].set(5.0)
    ch.parameters["output"].set(True)
    _set(vna, rbw="20 kHz", spec_averages="50")
    assert pump(lambda: vna.comb.result.is_comb), vna.comb.label.text()
    assert "間隔" in vna.comb.label.text() and len(vna.comb._marks) == 1
    vna.mode_switch.buttons[S21].click()                    # 各模式記自己的圖
    assert pump(lambda: vna.last is not None and list(vna.last[2]) == ["S21"]) and vna.selected_views() == ["S21:db"]
    assert not vna.comb.row.isVisible() and not vna.comb._marks
    vna.mode_switch.buttons[SPEC].click()
    assert pump(lambda: vna.last is not None and list(vna.last[2]) == ["SPEC"]) and vna.ui.load()["shfqc_mode"] == SPEC


@gui
def test_node_without_spectrum(win, monkeypatch):  # noqa: F811
    """遠端節點的 Lab Control 有時域、沒有頻譜 → 只停用「頻譜」。"""
    vna = win.live.vna
    vna.mode = SPEC
    real = type(vna.backend).vnas

    def old(self, *a, **kw):
        out = real(self, *a, **kw)
        for d in out:
            d.pop("power_traces", None)
            d["traces"] = [t for t in d.get("traces") or [] if t != "SPEC"]
        return out
    monkeypatch.setattr(type(vna.backend), "vnas", old)
    vna = _live(win)
    assert vna.mode == S21 and not vna.mode_switch.buttons[SPEC].isEnabled() and vna.mode_switch.buttons[WAVE].isEnabled()


@gui
def test_spectrum_in_the_scheme(win, tmp_path):  # noqa: F811
    """量測方塊選頻譜：說明文字、即時監看的格式、存檔的單位。"""
    from labcontrol.apps.qt.workbench.graph_view import describe

    _live(win)
    b = measure(win.doc)
    win.doc.mutate(lambda s: (setattr(s.graph.nodes[b.id], "traces", ["SPEC"]),
                              setattr(s.graph.nodes[b.id], "settings", {"spec_span": "10 MHz", "rbw": "50 kHz"})))
    text = describe(win.doc, b.id, win.doc.node(b.id))[1]
    assert "頻譜" in text and "10 MHz" in text
    assert not [i.message for i in win.doc.result.issues if i.level == "error"]


# ---- 參考、脈衝判讀 --------------------------------------------------------------------------------
@gui
def test_reference_and_pulse_reading(win, monkeypatch):  # noqa: F811
    vna = _wave_live(win)
    inst = win.station["SHFQC1"]
    real = inst._resonance
    _set(vna, power="-20", shots="20000", waveform="gauss(1600, sigma=200)", record_length="3", time_step="2",
         center_freq=f"{real(inst._current()) / 1e9:.7f}")
    vna.pulse_read.button.click()
    assert pump(lambda: vna.pulse_read.result is not None) and "沒有參考" in vna.pulse_read.label.text()
    # 磁場移開（共振跑掉）→ 記成「沒有 YIG」→ 圖上減掉它
    monkeypatch.setattr(inst, "_resonance", lambda _i: 1e9)
    full = 10 ** (inst.baseline_db / 20)

    def tail():                                             # 脈衝結束很久之後：有 YIG 才還有尾巴
        _s, t, z = vna.refs.now
        return float(np.abs(z[t > 2.2e-6]).mean()) / full
    assert tail() > 0.05 and pump(lambda: tail() < 0.01)
    vna.refs.store(NO_YIG)
    assert vna.refs.subtract == NO_YIG and "減沒有 YIG" in vna.refs.button.text()
    assert pump(lambda: np.abs(vna.plots.last[2]["WAVE"]).max() < 0.05 * full)
    assert np.abs(vna.last[2]["WAVE"]).max() > 0.9 * full            # 量到的資料本身不變
    monkeypatch.setattr(inst, "_resonance", real)
    assert pump(lambda: np.abs(vna.plots.last[2]["WAVE"]).max() > 0.2 * full)
    assert pump(lambda: vna.pulse_read.result is not None and vna.pulse_read.result.referenced)
    r = vna.pulse_read.result
    assert min(abs(z.real) for z in r.zeros) < 0.1e6 and "沒有 YIG 的參考" in vna.pulse_read.label.text(), vna.pulse_read.label.text()
    vna.pulse_read.b_plot.click()
    w = vna.pulse_read.window
    assert w.isVisible() and len(w.data.xData) == r.f.size and w.marks
    w.close()
    assert pump(lambda: vna.pulse_read.window is None)
    # 漏訊另外記；切換圖上減的
    vna.refs.store(LEAK)
    vna.refs.set_subtract(NO_YIG)
    vna.refs._fill()
    assert [a.text() for a in vna.refs.menu.actions() if a.isChecked()] == ["圖上減掉：沒有 YIG（磁場移開）"]
    # 改了波形：參考不能用 → 說一聲、不減
    said = []
    vna.message.connect(said.append)
    _set(vna, pulse_length="0.5", waveform="square(L)")
    assert pump(lambda: vna.refs.subtract == "" and any("重新記" in s for s in said))
    vna.refs.clear()
    assert not vna.refs.refs
    vna.mode_switch.buttons[S21].click()
    assert not vna.pulse_read.row.isVisible() and not vna.refs.button.isVisible()


@gui
def test_pulse_reading_says_why_not(win):  # noqa: F811
    vna = _wave_live(win)
    _set(vna, waveform="gauss(1600, sigma=200)", record_length="2")
    vna.pulse_read.button.click()
    assert pump(lambda: "記錄長度至少" in vna.pulse_read.label.text()) and vna.pulse_read.result is None


# ---- 衰減模型、觸發 -------------------------------------------------------------------------------
@gui
def test_decay_model_menu(win):  # noqa: F811
    from PyQt6 import QtWidgets

    vna = _wave_live(win)
    inst = win.station["SHFQC1"]
    _set(vna, power="-20", shots="20000", center_freq=f"{(inst._resonance(inst._current()) - 0.3e6) / 1e9:.7f}")
    vna.decay.button.click()
    assert pump(lambda: vna.decay.result is not None)
    box = vna.decay.row.findChild(QtWidgets.QComboBox, "decayFitModel")
    before = vna.decay.label.text()
    for i in range(box.count()):                            # 每一種都算得出來或說原因，不會留舊的
        box.setCurrentIndex(i)
        box.activated.emit(i)
        assert vna.decay.result is not None or vna.decay.label.text() != before


@gui
def test_trigger_setting(win):  # noqa: F811
    vna = _wave_live(win)
    inst = win.station["SHFQC1"]
    e = vna.edits["trigger"]
    assert [e.itemText(i) for i in range(e.count())] == ["internal", "external"]
    _set(vna, trigger="external", trigger_level="1.5")
    assert pump(lambda: inst.parameters["trigger"].get() == "external" and inst.parameters["trigger_level"].get() == 1.5)
    inst.parameters["trigger"].set("internal")               # 別的地方改了 → 表單跟著
    vna.read_params()
    assert pump(lambda: vna.edits["trigger"].currentText() == "internal")
