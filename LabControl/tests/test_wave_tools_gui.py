"""時域介面的波形編輯視窗、時域分析格式、衰減擬合。"""
import numpy as np
import pytest

from labcontrol.core import waveform as wf
from labcontrol.scheme.domain import TIME

from tests.test_domain_layout import gui, lab, measure, pump, win  # noqa: F401
from tests.test_wave_gui import S21, WAVE, _live, _unit


def _wave_live(win):  # noqa: F811
    vna = _live(win)
    vna.mode_switch.buttons[WAVE].click()
    assert pump(lambda: _unit(vna) == "s")
    return vna


# ---- 編輯視窗 -----------------------------------------------------------------------------------
@gui
def test_editor_table_and_text_stay_in_step(win):  # noqa: F811
    from labcontrol.apps.qt.live.wave_editor import AMP, EXTRA, KIND, LEN, WaveEditor

    d = WaveEditor("", 2e-6, win)
    assert d.text() == "square(L)" and d.table.rowCount() == 1 and d.wave.size == 4000 and "L = 脈衝長度 = 2 µs" in d.status.text()
    d.add_segment("gauss")
    assert d.text() == "square(L); gauss(200)" and not d.b_ok.isEnabled()        # 4400 點：擋下來
    assert "最多 4096 點" in d.status.text() and d.curves[0].xData.size > 4000       # 太長也看得到
    d.table.cellWidget(0, LEN).setText("300")
    d.table.cellWidget(0, LEN).textEdited.emit("300")
    d.table.cellWidget(0, AMP).setValue(0.5)
    assert d.text() == "square(300, amp=0.5); gauss(200)" and d.b_ok.isEnabled() and d.status.text().startswith("1000 / 4096 點")
    e = d.table.cellWidget(1, EXTRA).findChild(type(d.line))
    e.setText("30")
    e.textEdited.emit("30")
    assert d.text().endswith("gauss(200, sigma=30)")
    # 換種類、移動、複製、刪除
    d.table.selectRow(1)
    d.move_segment(-1)
    assert d.text() == "gauss(200, sigma=30); square(300, amp=0.5)"
    kind = d.table.cellWidget(0, KIND)
    kind.setCurrentIndex(kind.findData("flattop"))
    assert pump(lambda: d.table.cellWidget(0, EXTRA).findChild(type(d.line)).text() == "20")
    assert d.text() == "flattop(200); square(300, amp=0.5)"
    d.copy_segment()
    assert d.text().count("flattop") == 2
    d.delete_segment()
    d.delete_segment()
    assert d.table.rowCount() == 1 and not d.b_del.isEnabled()
    # 直接打文字：表格跟著變；打錯 → 說原因、不能套用、表格不動
    d.line.setText("zero(100); expr(400, f=\"exp(-t/80)\", freq=5)")
    d.line.textEdited.emit(d.line.text())
    assert d.table.rowCount() == 2 and d.b_ok.isEnabled()
    d.line.setText("sqare(100)")
    d.line.textEdited.emit(d.line.text())
    assert "不認得" in d.status.text() and not d.b_ok.isEnabled() and d.table.rowCount() == 2
    for b, (_n, _t, text) in zip(d.preset_buttons, wf.PRESETS):
        b.click()
        assert d.text() == text and d.b_ok.isEnabled()
    d.close()


@gui
def test_editor_files_and_my_waveforms(win, tmp_path):  # noqa: F811
    from labcontrol.apps.qt.live.wave_editor import WaveEditor

    d = WaveEditor("gauss(400, phase=30)", 2e-6, win)
    y = np.array(d.wave)
    d.export_csv(str(tmp_path / "w.csv"))
    d.set_text("square(100)")
    assert d.import_csv(str(tmp_path / "w.csv")) and np.allclose(d.wave, y, atol=1e-4)
    assert d.import_csv(str(tmp_path / "w.csv"), append=True) and d.table.rowCount() == 2 and d.wave.size == 1600
    d.set_text("square(50); zero(50)")
    d.save_mine("雙段")
    assert WaveEditor("", 2e-6, win).mine.load() == {"雙段": "square(50); zero(50)"}
    d.delete_mine("雙段")
    assert d.mine.load() == {}
    d.close()


@gui
def test_edited_waveform_goes_to_the_instrument_and_the_scheme(win):  # noqa: F811
    from labcontrol.apps.qt.live.wave_editor import WaveEdit, WaveField

    vna = _wave_live(win)
    f = vna.edits["waveform"]
    assert isinstance(f, WaveField) and f.text() == "square(L)" and f.preview.wave.size == 4000
    vna.edits["pulse_length"].setText("1")
    assert f.preview.wave.size == 2000                                        # 縮圖跟著脈衝長度
    f.edit.choose("square(300); zero(300); square(300, amp=0.5)")             # = 編輯視窗按「套用」
    inst = win.station["SHFQC1"]
    assert pump(lambda: inst.parameters["waveform"].get().startswith("square(300)") and not vna.dirty)
    assert pump(lambda: (np.abs(vna.last[2]["WAVE"]) > 1e-4).sum() > 40)

    # 量測方塊：同一個欄位；「存檔的儀器設定」也能開編輯視窗
    from labcontrol.apps.qt.workbench.dialogs import MeasureDialog

    b = measure(win.doc)
    win.doc.mutate(lambda s: (setattr(s.graph.nodes[b.id], "traces", ["WAVE"]), setattr(s.graph.nodes[b.id], "settings", {})))
    d = MeasureDialog(win, win.doc, win.doc.node(b.id))
    w = d._fields["waveform"][1]
    assert isinstance(w, WaveField) and w.text() == "square(L)"
    w.edit.choose("gauss(L)")
    out = d.result_block()
    assert out.settings["waveform"] == "gauss(L)"
    win.doc.mutate(lambda s: setattr(s.graph.nodes[b.id], "settings", out.settings))
    row = next(x for k, x in win.flow.record.rows if k.endswith(".settings.waveform"))
    assert isinstance(row, WaveEdit) and row.text() == "gauss(L)" and row.length() == pytest.approx(2e-6)
    row.choose("gauss(3000)")
    assert win.doc.node(b.id).settings["waveform"] == "gauss(3000)"
    assert any("4096" in i.message for i in win.doc.result.issues)            # 流程圖馬上說太長
    row.choose("flattop(500)")
    from labcontrol.apps.qt.workbench.graph_view import describe

    assert "平頂高斯 500 ns" in describe(win.doc, b.id, win.doc.node(b.id))[1]


# ---- 時域的分析格式 -------------------------------------------------------------------------------
def test_time_formats():
    from labcontrol.apps.qt.live.traces import TIME_FORMATS, can_overlay, normalize_groups, view_data

    t = np.arange(400) * 10e-9
    z = np.where((t > 0.5e-6) & (t < 3e-6), 0.5 * np.exp(2j * np.pi * 2e6 * t), 0)
    out = {f: view_data(f, t, z) for f in TIME_FORMATS}
    assert out["amp"][1].max() == pytest.approx(0.5) and out["pow"][1].max() == pytest.approx(-6.02, abs=0.01)
    assert np.nanmedian(out["ifreq"][1]) == pytest.approx(2.0) and np.isnan(out["ifreq"][1][:40]).all()     # 沒訊號：不畫
    f, db = out["fft"]
    assert f[np.argmax(db)] == pytest.approx(2e6, abs=0.1e6)
    ph = out["tphase"][1]
    assert np.nanmax(ph) - np.nanmin(ph) == pytest.approx(360 * 2e6 * 2.5e-6, rel=0.02)                    # 連續，不跳 360°
    flat = view_data("integ", t, np.full(400, 0.5 + 0j))[1]
    assert flat[-1] == pytest.approx(0.5 * 4000)                                                         # 0.5 × 4000 ns
    for fmt in TIME_FORMATS:                                                                             # 空的 / 太短：不會出錯
        view_data(fmt, np.array([]), np.array([]))
        view_data(fmt, t[:2], z[:2])
        view_data(fmt, t, np.zeros(400, complex))
    assert not can_overlay(["WAVE:amp", "WAVE:fft"]) and can_overlay(["WAVE:amp", "WAVE:i", "WAVE:tphase"])
    assert normalize_groups([["WAVE:amp", "WAVE:fft"]]) == [["WAVE:amp"], ["WAVE:fft"]]


@gui
def test_format_keys_follow_the_domain(win):  # noqa: F811
    from labcontrol.apps.qt.live.traces import FREQ_FORMATS, TIME_FORMATS

    vna = _wave_live(win)

    def shown():
        return tuple(f for f, b in vna.vbtn.items() if b.isVisible())
    assert shown() == TIME_FORMATS and vna.selected_views() == ["WAVE:amp", "WAVE:i", "WAVE:q"]
    vna.vbtn["fft"].click()                                                   # 振幅 → FFT：橫軸不同，自己一張
    assert vna.groups == [["WAVE:i", "WAVE:q"], ["WAVE:fft"]]
    assert pump(lambda: "WAVE:fft" in vna.plots.cell_for("WAVE:fft").canvas.data)
    cv = vna.plots.cell_for("WAVE:fft").canvas
    x = cv.data["WAVE:fft"][0]
    assert x[0] < 0 < x[-1] and "載波" in cv.plot.getAxis("bottom").labelText and cv.xunit == "Δ"
    other = vna.plots.cell_for("WAVE:i").canvas
    r0 = other.vb.viewRange()[0]
    cv.plot.setXRange(-5e6, 5e6)                                              # 縮放頻譜不會動到時間軸
    assert other.vb.viewRange()[0] == pytest.approx(r0)
    cv.add_marker(1e6)
    assert "+1 MHz" in cv.readout.text()
    vna.mode_switch.buttons[S21].click()
    assert pump(lambda: _unit(vna) == "Hz") and shown() == FREQ_FORMATS


@gui
def test_decay_fit(win):  # noqa: F811
    vna = _wave_live(win)
    inst = win.station["SHFQC1"]
    vna.edits["power"].setText("-20")
    vna.edits["shots"].setText("20000")
    vna.edits["center_freq"].setText(f"{(inst._resonance(inst._current()) - 0.3e6) / 1e9:.7f}")
    for k in ("power", "shots", "center_freq"):
        vna._mark(k)
    vna.apply()
    assert pump(lambda: not vna.dirty) and vna.decay.button.isVisible() and not vna.decay.row.isVisible()
    vna.decay.button.click()
    assert pump(lambda: vna.decay.result is not None and abs(vna.decay.result.delta - 0.3e6) < 0.02e6)
    r = vna.decay.result
    assert r.kappa == pytest.approx(inst.kappa * 1.005, rel=0.03) and "κ/2π" in vna.decay.label.text()
    curve = vna.decay._curves["WAVE:amp"]
    assert curve.xData[0] == pytest.approx(r.t0) and len(vna.decay._regions) == 1
    # 拖範圍 → 用自己的範圍；改回自動
    vna.decay._regions[0].setRegion((3e-6, 4e-6))
    assert vna.decay.range == pytest.approx((3e-6, 4e-6)) and vna.decay.b_auto.isEnabled()
    assert vna.decay.result is None or vna.decay.result.t0 >= 3e-6
    vna.decay.b_auto.click()
    assert vna.decay.range is None and vna.decay.result.t0 < 2.5e-6
    # 換格式（圖重建）後還在；FFT、IQ 圖上不畫範圍
    vna.set_views(["pow", "fft", "iqp"])
    assert pump(lambda: set(vna.decay._curves) == {"WAVE:pow"}) and len(vna.decay._regions) == 1
    vna.mode_switch.buttons[S21].click()
    assert not vna.decay.button.isVisible() and not vna.decay.row.isVisible() and not vna.decay._items


@gui
def test_overload_warning(win):  # noqa: F811
    vna = _wave_live(win)
    assert not vna.over_label.isVisible()
    win.station["SHFQC1"]._s["overload"] = "輸入"
    assert pump(lambda: vna.over_label.isVisible()) and "輸入過載" in vna.over_label.text() and "功率" in vna.over_label.toolTip()
    win.station["SHFQC1"]._s["overload"] = ""
    assert pump(lambda: not vna.over_label.isVisible())
