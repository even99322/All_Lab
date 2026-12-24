"""時域介面的「S21 | 時域」：即時圖右上角的開關、參數與記憶、量測方塊選時域波形、實際量測存檔。"""
import numpy as np
import pytest

from labcontrol.scheme import Block, Scheme
from labcontrol.scheme.domain import FREQ, TIME

from tests.test_domain_layout import gui, lab, measure, pump, win  # noqa: F401

S21, WAVE = "s21", "time"


def _live(win):  # noqa: F811
    win.set_domain(TIME)
    win.station.connect_all()
    vna = win.live.vna
    vna.reload()
    assert pump(lambda: vna.name == "SHFQC1" and vna.last is not None and vna.cont.isChecked())
    return vna


def _unit(vna):
    return vna.last[3] if vna.last else None


@gui
def test_mode_switch(win):  # noqa: F811
    vna = win.live.vna
    assert not vna.mode_switch.isVisible()                                  # 頻域（VNA）沒有這個開關
    vna = _live(win)
    sw = vna.mode_switch
    assert sw.isVisible() and sw.buttons[S21].isChecked() and _unit(vna) == "Hz"
    # 在圖的右上角
    right = vna.plots.mapToGlobal(vna.plots.rect().topRight()).x()
    assert right - sw.mapToGlobal(sw.rect().topRight()).x() < 40
    sw.buttons[WAVE].click()
    assert pump(lambda: _unit(vna) == "s" and vna.cont.isChecked())         # 換過去照樣一直讀
    assert vna.name == "SHFQC1" and vna.trace() == "WAVE" and list(vna.last[2]) == ["WAVE"]
    assert {"pulse_length", "record_length", "time_step", "shots", "period", "center_freq", "power"} <= set(vna.edits)
    assert not {"span", "points", "averages", "integration_time"} & set(vna.edits)
    assert not vna.vbtn["smith"].isVisible() and not vna.b_center.isVisible()
    assert "脈衝" in win.plot_panel.findChild(type(vna.rate), "panelsub").text()
    # 看的是什麼跟量測方案無關
    assert measure(win.doc).traces == ["S21"] and not win.doc.dirty
    # 改參數 → 圖跟著變
    vna.edits["record_length"].setText("8 us")
    vna._mark("record_length")
    vna.apply()
    assert pump(lambda: vna.last is not None and np.max(vna.last[1]) > 7.9e-6)
    sw.buttons[S21].click()
    assert pump(lambda: _unit(vna) == "Hz") and "span" in vna.edits and "pulse_length" not in vna.edits
    assert vna.vbtn["smith"].isVisible() and "掃頻" in win.plot_panel.findChild(type(vna.rate), "panelsub").text()
    win.set_domain(FREQ)
    assert not sw.isVisible() and pump(lambda: vna.name == "VNA1")


@gui
def test_each_mode_keeps_its_own_traces(win):  # noqa: F811
    vna = _live(win)
    vna.set_views(["db", "phase"])
    vna.x_expr.setText("x/1e9")
    vna._math_changed()
    vna.mode_switch.buttons[WAVE].click()
    assert pump(lambda: _unit(vna) == "s") and vna.groups == [["WAVE:amp", "WAVE:i", "WAVE:q"]]
    assert vna.x_expr.text() == "" and not vna.plots.math.active            # 頻率用的軸運算不套到時間
    vna.set_views(["re", "fft"])                                             # VNA 的格式名稱 → 換成時域的（I）
    vna.mode_switch.buttons[S21].click()
    assert pump(lambda: _unit(vna) == "Hz") and vna.selected_views() == ["S21:db", "S21:phase"]
    assert vna.x_expr.text() == "x/1e9" and vna.plots.math.active
    vna.mode_switch.buttons[WAVE].click()
    assert pump(lambda: _unit(vna) == "s") and vna.selected_views() == ["WAVE:i", "WAVE:fft"]
    assert vna.ui.load()["shfqc_mode"] == WAVE                               # 下次開還是時域
    # 切到頻域再回來也還在
    win.set_domain(FREQ)
    win.set_domain(TIME)
    assert vna.is_wave and pump(lambda: vna.name == "SHFQC1" and _unit(vna) == "s")


@gui
def test_old_node_without_wave(win, monkeypatch):  # noqa: F811
    """遠端節點的 Lab Control 還是舊版：沒有時域波形 → 開關停用、留在 S21。"""
    vna = win.live.vna
    vna.mode = WAVE
    real = type(vna.backend).vnas

    def old(self, *a, **kw):
        out = real(self, *a, **kw)
        for d in out:
            d.pop("time_traces", None)
            d["traces"] = [t for t in d.get("traces") or [] if t != "WAVE"]
        return out
    monkeypatch.setattr(type(vna.backend), "vnas", old)
    vna = _live(win)
    assert vna.mode == S21 and not vna.mode_switch.buttons[WAVE].isEnabled() and _unit(vna) == "Hz"


@gui
def test_measure_dialog_shows_only_what_is_used(win):  # noqa: F811
    from PyQt6.QtCore import Qt

    from labcontrol.apps.qt.workbench.dialogs import MeasureDialog

    win.set_domain(TIME)
    b = measure(win.doc)
    d = MeasureDialog(win, win.doc, b)
    items = {d.traces.item(i).data(Qt.ItemDataRole.UserRole): d.traces.item(i) for i in range(d.traces.count())}
    assert list(items) == ["S21", "WAVE", "SPEC"] and items["WAVE"].text() == "WAVE（時域波形）"
    assert "points" in d._fields and "pulse_length" not in d._fields
    items["WAVE"].setCheckState(Qt.CheckState.Checked)
    assert {"points", "pulse_length", "shots"} <= set(d._fields)             # 兩種都量 → 兩種設定都要
    items["S21"].setCheckState(Qt.CheckState.Unchecked)
    assert "points" not in d._fields and d._fields["pulse_length"][1].value() == pytest.approx(1.0)     # 預設 1 µs
    d._fields["pulse_length"][1].setValue(3.0)
    out = d.result_block()
    assert out.traces == ["WAVE"] and out.settings["pulse_length"] == "3 us" and "points" not in out.settings
    win.doc.mutate(lambda s: (setattr(s.graph.nodes[b.id], "traces", out.traces),
                              setattr(s.graph.nodes[b.id], "settings", out.settings)))
    assert win.doc.result.ok, win.doc.result.issues
    keys = {k.split(".settings.")[1] for k, _w in win.flow.record.rows if ".settings." in k}
    assert "pulse_length" in keys and "points" not in keys                   # 「存檔的儀器設定」也只列用得到的
    from labcontrol.apps.qt.workbench.graph_view import describe

    text = describe(win.doc, b.id, win.doc.node(b.id))[1]
    assert "脈衝 3 µs" in text and "點" not in text.split("每點")[0]


@gui
def test_measure_wave_and_save(win, tmp_path):  # noqa: F811
    """方塊同時量 S21 與時域波形：一起存進檔案，各自的橫軸；監看視窗兩種都畫得出來。"""
    import xarray as xr

    s = Scheme("wave", [Block("set", target="magnet_A", mode="sweep", start=120, stop=120.01, step=0.005, unit="mA",
                              children=[Block("measure", instrument="SHFQC1", traces=["S21", "WAVE"],
                                              settings={"points": 51, "pulse_length": "1 us", "record_length": "2 us",
                                                        "time_step": "20 ns", "shots": 10,
                                                        "waveform": "gauss(L); zero(100)"})])],
               output={"formats": ["netcdf"], "file_name": "w.nc", "root": str(tmp_path)})
    win.doc.dirty = False
    win._load_scheme(s, None)
    assert win.domain.key == TIME and win.doc.result.ok, win.doc.result.issues
    win.station.connect_all()
    win.start_measurement()
    assert pump(lambda: win.monitor.runner is not None and not win.monitor.busy, 30)
    assert pump(lambda: list(tmp_path.rglob("w.nc")), 10)
    ds = xr.open_dataset(list(tmp_path.rglob("w.nc"))[0])
    try:
        names = [str(n) for n in ds.variables]
        wave = next(n for n in names if "WAVE" in n and ds[n].ndim >= 2)
        tdim = next(str(x) for x in ds[wave].dims if "time" in str(x).lower())
        assert ds.sizes[tdim] == 100 and ds[tdim].attrs["units"] == "s"
        assert float(ds[tdim][-1]) == pytest.approx(2e-6 - 10e-9, rel=0.01)
        assert any("S21" in n for n in names) and 51 in ds.sizes.values()
        assert "gauss(L); zero(100)" in str(ds.attrs)                         # 送出的波形跟著資料檔，之後能重現
    finally:
        ds.close()
    mon = win.monitor
    assert mon.vec_names and {n.split(" ")[-1] for n in mon.vec_names} >= {"S21", "WAVE"} or len(mon.vec_names) == 2
    row = next(it for n, it in mon.ch_rows.items() if "WAVE" in n)
    mon._on_table_click(row, 0)                                               # 點「WAVE」→ 換成畫時域波形
    assert mon.x_unit == "s" and len(mon.x) == 100
    k = mon.traces.active
    assert k.endswith(":amp") and mon.fmtbar.buttons["integ"].isVisibleTo(mon) and not mon.fmtbar.buttons["db"].isVisibleTo(mon)
    cv = mon.traces.cell_for(k).canvas
    assert cv.last[3] == "s" and cv.data[k][0].size == 100
    s21 = next(n for n in mon.vec_names if "S21" in n)
    mon.traces.add_trace(s21, "db")                                           # 旁邊再放 S21：各用自己的橫軸
    mon._draw(mon.last_shot, mon.last_index, {})
    k2 = f"{s21}:db"
    assert mon.traces.active == k2 and mon.fmtbar.buttons["smith"].isVisibleTo(mon)      # 換到 S21：VNA 的格式鍵
    assert mon.traces.cell_for(k2).canvas.last[3] == "Hz" and mon.traces.cell_for(k2).canvas.data[k2][0].size == 51


@gui
def test_debackground_of_wave_compiles(win):  # noqa: F811
    """時域波形的去背是相減（analysis/debackground.py）：跟 S21 一樣可以用，不用警告。"""
    from labcontrol.scheme import build_catalog, compile_scheme

    def scheme(trace):
        m = {"instrument": "SHFQC1", "traces": [trace], "settings": {}}
        return Scheme("d", [Block("set", target="magnet_A", mode="sweep", start=120, stop=120.01, step=0.005, unit="mA",
                                  children=[Block("measure", **m)]),
                            Block("save"), Block("set", target="magnet_A", value=0.0, unit="mA"), Block("measure", **m),
                            Block("save"), Block("debg")])
    cat = build_catalog(win.station)
    for t in ("S21", "WAVE", "SPEC"):
        res = compile_scheme(scheme(t), cat)
        assert not [i.message for i in res.issues if i.level == "error"] and res.debg is not None
        assert not any("去背" in i.message for i in res.issues)
