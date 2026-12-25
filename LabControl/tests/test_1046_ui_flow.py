"""1.0.46：照實際量測流程改的介面——調好的設定帶進方案、輸出沒開先問、量完停在主數據、工具列一列、中文按鈕。"""
import time

import pytest

pytest.importorskip("PyQt6")

from labcontrol.scheme import build_catalog, live  # noqa: E402
from labcontrol.scheme.domain import adapt_template  # noqa: E402
from labcontrol.scheme.templates import load_template  # noqa: E402
from tests.test_domain_layout import lab, pump, win  # noqa: E402,F401


def _measure(scheme):
    return next(b for b in scheme.graph.nodes.values() if b.kind == "measure")


def _sweep(scheme):
    return next(b for b in scheme.graph.nodes.values() if b.kind == "set")


def _click(w):
    w.click()
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.processEvents()


# ---- 方案 ↔ 儀器現在的設定 ---------------------------------------------------------------------
def test_differences_and_take(lab):  # noqa: F811
    cat = build_catalog(lab)
    s = load_template("02_2d")
    s.ensure_graph()
    b = _measure(s)
    now = live.plan_values(s, cat, b.instrument)
    assert now["start_freq"] == pytest.approx(5.0198e9) and live.differences(s, cat, b.instrument, now) == []
    now.update(start_freq=5.0201e9, points=201, averages=0)                 # 平均關掉 = 1 次，不算不同
    diff = {d.key: str(d) for d in live.differences(s, cat, b.instrument, now)}
    assert set(diff) == {"start_freq", "points"}
    assert "5.0201 GHz（方案 5.0198 GHz）" in diff["start_freq"]
    assert live.take(s, cat, b.instrument, now) == 2
    assert b.settings["start_freq"] == "5.0201 GHz" and b.settings["points"] == 201
    assert live.differences(s, cat, b.instrument, now) == []
    # 方案沒用到這台：沒有東西可以比
    assert live.differences(s, cat, "nope", now) == [] and live.take(s, cat, "nope", now) == 0


def test_differences_when_watching_another_kind_of_trace(lab):  # noqa: F811
    """SHFQC+：即時圖看時域波形、方案量 S21 → 只說種類不同；帶進方案 = 改量波形。"""
    cat = build_catalog(lab)
    s = adapt_template(load_template("02_2d"), cat, "time")
    s.ensure_graph()
    b = _measure(s)
    m = cat.measurer(b.instrument)
    assert m.time_traces and not set(b.traces or m.traces[:1]) & set(m.time_traces)
    wave = m.time_traces[0]
    diff = live.differences(s, cat, b.instrument, {"center_freq": 5e9}, wave)
    assert [d.key for d in diff] == ["trace"]
    assert live.take(s, cat, b.instrument, {"center_freq": 5.1e9}, wave) >= 1
    assert b.traces == [wave] and live.differences(s, cat, b.instrument, {"center_freq": 5.1e9}, wave) == []


def test_swept_parameter_is_not_compared(lab):  # noqa: F811
    """方案自己在掃功率：儀器現在的功率不同是當然的。"""
    cat = build_catalog(lab)
    s = load_template("02_2d")
    s.ensure_graph()
    b = _measure(s)
    now = dict(live.plan_values(s, cat, b.instrument), power=-30.0)
    assert [d.key for d in live.differences(s, cat, b.instrument, now)] == ["power"]
    _sweep(s).target = f"{b.instrument}.power"
    assert live.differences(s, cat, b.instrument, now) == []


def test_outputs_off(lab):  # noqa: F811
    s = load_template("02_2d")
    s.ensure_graph()
    assert live.outputs_off(s, lab) == []                                     # 還沒連線：不知道就不說
    lab.connect_all()
    vna = _measure(s).instrument
    lab.parameter(f"{vna}.output").set(True)
    names = {n for n, _l, _m in live.outputs_off(s, lab)}
    assert vna not in names
    lab.parameter(f"{vna}.output").set(False)
    assert (vna, True) in {(n, m) for n, _l, m in live.outputs_off(s, lab)}


def test_start_writes_a_warning_when_rf_is_off(station):
    from labcontrol.measure.experiment import Experiment
    from tests.conftest import experiment_cfg

    station.connect(["VNA1"])
    logs = []
    station.bus.subscribe("log", lambda _t, p: logs.append(p["message"]))
    for on in (True, False):
        logs.clear()
        station.parameter("VNA1.output").set(on)
        exp = Experiment(station, experiment_cfg(158.60, 158.601))
        exp.create_runner(None).run()
        assert any("RF 輸出是關的" in m for m in logs) is not on


# ---- 提示列 -----------------------------------------------------------------------------------
def test_connected_elsewhere_shows_up_and_settings_go_into_the_scheme(win):  # noqa: F811
    v, bar = win.live.vna, win.sync_bar
    assert v.b_connect.isVisible()                                             # 還沒連線：原地就有按鈕
    win.station.connect_all()                                                  # 從儀器伺服器或開始量測時連的
    assert pump(lambda: v.name and v.now, 5), "連線後右邊要自己出現"
    assert not v.b_connect.isVisible()
    points = int(_measure(win.doc.scheme).settings["points"])
    v.send(live.plan_values(win.doc.scheme, win.doc.catalog, v.name))
    assert pump(lambda: not bar.diffs, 5) and not bar.isVisible()
    v.send({"points": 201})
    assert pump(bar.isVisible, 5) and "點數 201" in bar.text.text()
    # 儀器 → 方案，可以復原
    _click(bar.b_take)
    assert _measure(win.doc.scheme).settings["points"] == 201 and not bar.isVisible()
    win.doc.undo()
    assert int(_measure(win.doc.scheme).settings["points"]) == points and bar.isVisible()
    # 先不管：同樣的不同不再出現，又改了才出現
    _click(bar.b_close)
    assert not bar.isVisible()
    v.read_params()
    pump(lambda: False, 0.4)
    assert not bar.isVisible()
    v.send({"points": 301})
    assert pump(bar.isVisible, 5)
    # 方案 → 儀器
    _click(bar.b_send)
    assert pump(lambda: not bar.isVisible() and v.now.get("points") == points, 5)
    assert v.edits["points"].text() == str(points)


def test_fill_current_value(win):  # noqa: F811
    from PyQt6 import QtWidgets

    b = _sweep(win.doc.scheme)
    btn = win.flow.record.findChild(QtWidgets.QToolButton, f"recordNow:{b.id}.start")
    assert btn is not None and win.flow.record.findChild(QtWidgets.QToolButton, f"recordNow:{b.id}.step") is None
    before = b.start
    _click(btn)
    assert pump(lambda: "還沒連線" in win.statusBar().currentMessage(), 3) and _sweep(win.doc.scheme).start == before
    win.station.connect_all()
    now = win.station.parameter(b.target).get() * 1e3
    win.doc.mutate(lambda s: setattr(_sweep(s), "start", 1.0))
    btn = win.flow.record.findChild(QtWidgets.QToolButton, f"recordNow:{b.id}.start")
    _click(btn)
    assert pump(lambda: float(_sweep(win.doc.scheme).start) == pytest.approx(now, abs=1e-3), 3)


# ---- 開始 → 量完 --------------------------------------------------------------------------------
def test_asks_before_measuring_with_rf_off(win, monkeypatch):  # noqa: F811
    from labcontrol.apps.qt.workbench import window

    asked, started = [], []
    answer = {"v": ""}
    monkeypatch.setattr(window, "choose", lambda _p, _t, text, options: asked.append((text, [k for k, _ in options])) or answer["v"])
    monkeypatch.setattr(win, "_start_local", lambda: started.append(1))
    win.station.connect_all()
    for n in win.station.instruments:                                          # 其他輸出都開著
        if "output" in win.station.instruments[n].parameters:
            win.station.parameter(f"{n}.output").set(True)
    win.start_measurement()
    assert started == [1] and not asked
    rf = win.station.parameter(f"{_measure(win.doc.scheme).instrument}.output")
    rf.set(False)
    win.start_measurement()
    assert started == [1] and "RF 輸出是關的" in asked[0][0] and asked[0][1] == ["on", "go"]      # 取消
    answer["v"] = "go"
    win.start_measurement()
    assert started == [1, 1] and not rf.get()
    answer["v"] = "on"
    win.start_measurement()
    assert pump(lambda: started == [1, 1, 1], 5) and rf.get()


def test_measure_with_background_ends_on_the_main_result(win, monkeypatch, tmp_path):  # noqa: F811
    from labcontrol.scheme import background as bg

    assert bg.enabled(win.doc.scheme)

    def small(s):
        b = _sweep(s)
        b.points, b.step, b.settle = 5, None, 0
        _measure(s).settings["points"] = 51
        s.output["root"] = str(tmp_path / "data")
    win.doc.mutate(small)
    m = win.monitor
    win.start_measurement()
    states, seen = [], []
    t0 = time.time()
    while not m.saved and time.time() - t0 < 40:
        pump(lambda: False, 0.03)
        if not states or states[-1] != m.busy:
            states.append(m.busy)
        if m.busy and "量測中" in win.run_btn.text():
            seen.append(win.run_btn.text())
    assert m.saved and states in ([True, False], [True]), "主量測與背景之間不能變成可以開始"
    assert seen and all(t.startswith("📈 量測中 ") and t.endswith("%") for t in seen)
    names = [p.name for p in m.saved]
    assert len(names) == 3 and any("_bg" in n for n in names) and any("_debg" in n for n in names)
    # 畫面回到主數據（5 個電流），不是背景那一條
    assert m.heat.shape == (51, 5) and m.progress.maximum() == 5 and m.progress.value() == 5
    assert m.done_bar.isVisibleTo(m) and names[0] in m.done_text.text()
    # 下一步
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.workbench import window
    from labcontrol.integrations import lablogviewer

    got = []
    monkeypatch.setattr(window, "open_folder", lambda p: got.append(("folder", str(p))))
    monkeypatch.setattr(win, "open_batch", lambda p="": got.append(("batch", p)))
    monkeypatch.setattr(lablogviewer, "open_file", lambda p, info=None: got.append(("view", str(p))) or "sent")
    for what in ("folder", "batch", "view"):
        _click(m.findChild(QtWidgets.QPushButton, f"monitorDone_{what}"))
    main = str(m.saved[0])
    assert got == [("folder", str(m.saved[0].parent)), ("batch", main), ("view", main)]
    assert pump(lambda: win.run_btn.text() == window.RUN_TEXT, 3)


def test_closing_waits_until_the_file_is_written(win, monkeypatch, tmp_path):  # noqa: F811
    """量測中關閉：已量到的點要存好才結束（以前寫檔的執行緒會被切斷，或根本沒開始存）。"""
    from labcontrol.measure.experiment import Experiment

    def small(s):
        b = _sweep(s)
        b.points, b.step, b.settle = 400, None, 0.02
        _measure(s).settings["points"] = 51
        s.output["root"] = str(tmp_path / "data")
    win.doc.mutate(small)
    real = Experiment.export

    def slow(self, *a, **k):
        time.sleep(0.5)
        return real(self, *a, **k)
    monkeypatch.setattr(Experiment, "export", slow)
    win.start_measurement()
    assert pump(lambda: win.monitor.progress.value() > 2, 15)
    from PyQt6 import QtWidgets

    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes))
    win.close()
    files = list((tmp_path / "data").rglob("*.nc"))
    assert len(files) == 1 and not win.monitor.busy, files                       # 主數據有存，沒有接著量背景
    import xarray as xr

    with xr.open_dataset(files[0], engine="h5netcdf") as ds:
        assert ds.sizes


def test_run_button_opens_the_monitor_while_measuring(win, monkeypatch):  # noqa: F811
    opened = []
    with monkeypatch.context() as m:
        m.setattr(type(win.monitor), "busy", property(lambda self: True))
        m.setattr(win, "show_measure_window", lambda: opened.append(1))
        m.setattr(win, "_start_local", lambda: pytest.fail("量測中不能再開始"))
        win._show_run_state()
        assert win.act_run.isEnabled() and "量測中" in win.act_run.text()
        win.act_run.trigger()
        assert opened


def test_readout_uses_units(win):  # noqa: F811
    import numpy as np

    hv = win.monitor.heat_plot
    hv.setLabel("bottom", "Frequency", "Hz")
    hv.setLabel("left", "Average Current", "mA")
    hv.reset(np.linspace(5.02e9, 5.03e9, 11), np.linspace(100, 150, 6), (11, 6))
    hv.show_heat(np.zeros((11, 6)), latest=5)
    assert "Frequency 5.025 GHz" in hv.readout.text and "Average Current 150 mA" in hv.readout.text


# ---- 工具列、檔案設置、儲存 ----------------------------------------------------------------------
def test_toolbar_folds_window_buttons_before_wrapping(win, monkeypatch):  # noqa: F811
    win.resize(1366, 728)
    pump(lambda: False, 0.2)
    assert win._fold_act.isVisible() and not any(a.isVisible() for a in win._window_acts)
    assert not any(win.toolBarBreak(tb) for tb in win._toolbars), "筆電寬度要維持一列"
    menu = win._toolbars[0].widgetForAction(win._fold_act).menu()
    assert [a.text() for a in menu.actions()] == [a.text() for a in win._window_acts]
    menu.actions()[2].trigger()                                                 # 儀器參數
    assert win.channels_window.isVisible()
    win.channels_window.close()
    win.resize(2600, 900)
    pump(lambda: False, 0.2)
    assert not win._fold_act.isVisible() and all(a.isVisible() for a in win._window_acts)


def test_rarely_changed_file_fields_are_folded(win):  # noqa: F811
    f = win.files
    assert f.where.isVisible() and not f.root.isVisible() and not f.pattern.isVisible()
    assert ".nc" in f.b_more.text() and "同名另存新檔" in f.b_more.text()
    f.collision.setCurrentIndex(f.collision.findData("overwrite"))
    assert "同名會覆寫" in f.b_more.text()
    _click(f.b_more)
    assert f.root.isVisible() and f.collision.isVisible()


def test_error_text_jumps_to_the_problem(win):  # noqa: F811
    win.doc.mutate(lambda s: setattr(_sweep(s), "target", "nope.level"))          # 沒有這台儀器
    assert not win.doc.result.ok
    win.files.setCurrentIndex(0)
    for label in (win.flow.summary, win.status):
        win.files.setCurrentIndex(0)
        assert "個錯誤" in label.text() and "href" in label.text()
        label.linkActivated.emit("issues")
        assert win.files.currentIndex() == 2
    bad = next(i.block_id for i in win.doc.result.issues if i.level == "error")
    assert not bad or win.doc.selected == bad


def test_unsaved_scheme_can_be_saved_on_the_way_out(win, monkeypatch, tmp_path):  # noqa: F811
    from PyQt6 import QtWidgets

    B = QtWidgets.QMessageBox.StandardButton
    path = tmp_path / "my.scheme.yaml"
    win.doc.path = str(path)
    for answer, go_on, saved in ((B.Cancel, False, False), (B.Discard, True, False), (B.Save, True, True)):
        win.doc.mutate(lambda s: setattr(s, "name", f"n{answer.value}"))
        monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: answer))
        assert win._confirm_discard() is go_on and path.exists() is saved
    assert not win.doc.dirty
    # 存過的出現在「最近的方案」
    win._fill_recent()
    assert [a.toolTip() for a in win.recent_menu.actions()] == [str(path.resolve())]
    path.unlink()
    win._fill_recent()
    assert not win.recent_menu.actions()[0].isEnabled()


def test_layout_is_remembered(win, monkeypatch):  # noqa: F811
    monkeypatch.setattr(win, "restoreGeometry", lambda raw: len(raw) or pytest.fail("沒有記視窗大小"))     # 無視窗環境的螢幕只有 800×800
    sp = win._splitters["main"]
    win._save_layout()
    assert "window" not in win.live.vna.ui.load()                               # 沒有 restore 過（測試、自我檢查）不記
    win.restore_layout()
    sp.setSizes([500, 900])
    want = sp.sizes()
    win._save_layout()
    sp.setSizes([900, 500])
    assert sp.sizes() != want
    win.restore_layout()
    assert sp.sizes() == want


def test_auto_connect_switch(win, monkeypatch):  # noqa: F811
    saved = {}
    monkeypatch.setattr(win, "_save_setting", lambda k, v: saved.update({k: v}) or True)
    assert not win.act_auto.isChecked()
    win.act_auto.setChecked(True)
    assert saved == {"server.auto_connect": ["*"]}
    win.act_auto.setChecked(False)
    assert saved == {"server.auto_connect": []}


def test_dialog_buttons_are_chinese():
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import zh

    app = QtWidgets.QApplication.instance()
    assert zh.install(app)
    try:
        B = QtWidgets.QMessageBox.StandardButton
        box = QtWidgets.QMessageBox()
        box.setStandardButtons(B.Ok | B.Cancel | B.Save | B.Discard)
        texts = [box.button(b).text().split("(")[0] for b in (B.Ok, B.Cancel, B.Save, B.Discard)]
        assert "取消" in texts and "儲存" in texts and not any(t.strip("&").isascii() for t in texts if t != "OK"), texts
    finally:
        app.removeTranslator(zh._translator)
        zh._translator = None
