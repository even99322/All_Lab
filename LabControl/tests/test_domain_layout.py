"""主視窗新版面：右上即時圖（一直讀，RF 開或關都讀）、右下電磁鐵控制＋參數、左下檔案設置、
「存檔的儀器設定」，以及「頻域 | 時域」開關（VNA / SHFQC+ 各自的方案、即時圖與參數）。"""
import os
import time

import pytest

from labcontrol import Station
from labcontrol.core.units import parse_quantity
from labcontrol.scheme import Block, Scheme, build_catalog, compile_scheme
from labcontrol.scheme.domain import FREQ, TIME, adapt_template, base_template, domain_of, measurers
from labcontrol.scheme.templates import load_template

LAB = {
    "simulate": True,
    "instruments": {
        "DC3": {"driver": "yokogawa.gs200", "address": "X", "sim": {"initial_level": 0.12}},
        "DC4": {"driver": "yokogawa.gs200", "address": "X", "sim": {"initial_level": 0.12}},
        "VNA1": {"driver": "rs.zna", "address": "X", "sim": {"coupled_to": ["magnet_A"], "sweep_time": 0}},
        "SHFQC1": {"driver": "zi.shfqc", "sim": {"sweep_time": 0}},
        "magnet_A": {"driver": "virtual.interleaved_pair", "group": "magnet", "sources": ["DC3", "DC4"]},
    },
}
gui = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")


@pytest.fixture
def lab():
    st = Station(LAB)
    st.sim_time_scale = 0.01
    yield st
    from labcontrol.measure import Runner

    Runner.stop_all(wait=10)
    st.close()


@pytest.fixture
def win(lab, tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.live import vna_panel
    from labcontrol.apps.qt.workbench import LabControlWindow

    # 每個測試自己的 live_ui.json：上次用的介面、trace 不互相影響
    monkeypatch.setattr(vna_panel, "lab_path", lambda *p: tmp_path.joinpath(*p))
    w = LabControlWindow(lab, load_template("02_2d"))
    w.resize(1500, 950)
    w.show()
    QtWidgets.QApplication.processEvents()
    yield w
    w.doc.dirty = False
    w._domain_docs.clear()
    w.close()
    QtWidgets.QApplication.processEvents()


def pump(cond, s=10.0):
    from PyQt6 import QtWidgets

    t = time.time()
    while time.time() - t < s:
        QtWidgets.QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def measure(doc):
    return next(b for b in doc.scheme.flat() if b.kind == "measure")


# ---- 領域規則（不用 Qt）------------------------------------------------------------------------------
def test_template_for_time_domain(lab):
    cat = build_catalog(lab)
    assert [m.ref for m in measurers(cat, FREQ)] == ["VNA1"] and [m.ref for m in measurers(cat, TIME)] == ["SHFQC1"]
    s = load_template("02_2d")
    assert domain_of(s, cat) == FREQ
    assert adapt_template(s, cat, FREQ) is s and s.template == "02_2d"
    adapt_template(s, cat, TIME)
    m = next(b for b in s.flat() if b.kind == "measure")
    assert m.instrument == "SHFQC1" and m.traces == ["S21"] and domain_of(s, cat) == TIME
    # 頻率範圍、點數沿用；功率用 SHFQC 的預設（不沿用 VNA 的 -10 dBm）
    assert parse_quantity(m.settings["center_freq"], "Hz") == pytest.approx(5.0248e9)
    assert parse_quantity(m.settings["span"], "Hz") == pytest.approx(10e6)
    assert m.settings["points"] == 501 and m.settings["power"] == "-30 dBm" and "start_freq" not in m.settings
    assert s.template == "02_2d.time" and base_template(s.template) == "02_2d"      # 專案範本分開存
    assert compile_scheme(s, cat).ok
    wide = adapt_template(load_template("06_flux"), cat, TIME)                       # 2 GHz → SHFQC 一次最多 1 GHz
    assert compile_scheme(wide, cat).ok


def test_domain_of_unknown_or_no_instrument(lab):
    cat = build_catalog(lab)
    assert domain_of(Scheme("空的"), cat) is None
    other = Scheme("別台的", [Block("measure", instrument="SHFQC9", settings={"integration_time": "10 us"})])
    assert domain_of(other, cat) == TIME
    only_vna = Station({**LAB, "instruments": {k: v for k, v in LAB["instruments"].items() if k != "SHFQC1"}})
    try:
        assert adapt_template(load_template("02_2d"), build_catalog(only_vna), TIME) is None
    finally:
        only_vna.close()


# ---- 版面 ----------------------------------------------------------------------------------------
@gui
def test_layout_positions(win):
    from PyQt6 import QtCore

    def rect(w):
        return QtCore.QRect(w.mapTo(win, QtCore.QPoint(0, 0)), w.size())

    live = win.live
    flow, files = rect(win.flow), rect(win.files)
    plot, dc, params = rect(live.vna), rect(live.dc), rect(live.vna.params_box)
    assert flow.right() < plot.left() and plot.bottom() < dc.top()                     # 右上：即時圖
    assert files.top() > flow.bottom() and files.right() < dc.left()                   # 左下：檔案設置
    assert dc.right() < params.left() and abs(dc.top() - params.top()) < 80            # 右下：電磁鐵控制 | 參數
    assert win.minimumSizeHint().width() <= 1300                                       # 筆電螢幕放得下


@gui
def test_popout_and_back(win):
    live = win.live
    assert live.docked and live.dc.window() is win and live.vna.params_box.window() is win
    win.popout_live()
    assert win.live_window.isVisible() and not live.docked
    assert all(w.window() is win.live_window for w in (live.dc, live.vna, live.vna.params_box))
    assert live.dc.isVisible() and live.vna.isVisible()
    assert all(s.currentIndex() == 1 for s in live._slots)                             # 主視窗顯示「放回這裡」
    live._slots[0].b_back.click()
    assert not win.live_window.isVisible() and live.docked and live.vna.window() is win
    win.show_channels()
    assert win.channels_window.isVisible() and win.chan_stack.isVisible()


# ---- 即時圖一直讀 ----------------------------------------------------------------------------------
@gui
def test_live_trace_keeps_reading_with_rf_on_or_off(win, monkeypatch):
    vna = win.live.vna
    reads = []
    real = win.live.backend.vna_traces
    monkeypatch.setattr(win.live.backend, "vna_traces", lambda *a: (reads.append(1), real(*a))[1])
    win.station.connect(["VNA1"])
    vna.reload()
    assert pump(lambda: vna.cont.isChecked() and len(reads) >= 3)                      # 連上就自動開始
    monkeypatch.setattr("labcontrol.apps.qt.live.vna_panel.RF_CHECK_S", 0.0)
    win.station.parameter("VNA1.output").set(False)                                    # 前面板關掉 RF
    assert pump(lambda: not vna.rf.isChecked() and "關" in vna.rf_state.text())
    n = len(reads)
    assert pump(lambda: len(reads) >= n + 3) and vna.cont.isChecked()                  # 照樣一直讀
    assert win.station.parameter("VNA1.output").get() is False                         # 讀取不會去開 RF
    # 量測中暫停，結束後自動恢復
    win.live.set_busy(True)
    assert not vna.cont.isChecked()
    win.live.set_busy(False)
    n = len(reads)
    assert vna.cont.isChecked() and pump(lambda: len(reads) >= n + 2)
    # 使用者自己取消「循環」→ 不再自動打開
    vna.cont.click()
    win.live.set_busy(True)
    win.live.set_busy(False)
    assert not vna.cont.isChecked()


@gui
def test_live_trace_retries_after_error(win, monkeypatch):
    monkeypatch.setattr("labcontrol.apps.qt.live.vna_panel.AUTO_RETRY_MS", 100)
    vna, msgs, state = win.live.vna, [], {"bad": True, "n": 0}
    real = win.live.backend.vna_traces

    def flaky(*a):
        state["n"] += 1
        if state["bad"]:
            raise RuntimeError("通訊逾時")
        return real(*a)
    monkeypatch.setattr(win.live.backend, "vna_traces", flaky)
    vna.message.connect(msgs.append)
    win.station.connect(["VNA1"])
    vna.reload()
    assert pump(lambda: state["n"] >= 3)
    assert sum("通訊逾時" in m for m in msgs) == 1                                       # 同一個錯誤只說一次
    state["bad"] = False
    assert pump(lambda: vna.last is not None and vna.cont.isChecked())


@gui
def test_remote_node_is_not_read_automatically(win):
    """遠端節點：每一條都經過 Hub，不自動一直讀；使用者可以自己勾「循環」。"""
    from labcontrol.remote.backend import LocalBackend

    class Far(LocalBackend):
        remote = True
    win.station.connect(["VNA1"])
    vna = win.live.vna
    win.remote_mirror = win.station
    win.set_live_backend(Far(win.station), "node:X", "節點 X")
    assert pump(lambda: vna.params) and not pump(lambda: vna.cont.isChecked(), 0.5)
    vna.cont.click()
    assert pump(lambda: vna.last is not None)


# ---- 存檔的儀器設定 ----------------------------------------------------------------------------------
@gui
def test_record_panel_matches_what_is_saved(win):
    rec, doc = win.flow.record, win.doc
    dc = next(b for b in doc.scheme.flat() if b.kind == "set")
    vna = measure(doc)
    rows = dict(rec.rows)
    assert {f"{dc.id}.start", f"{dc.id}.stop", f"{dc.id}.step", f"{vna.id}.settings.start_freq",
            f"{vna.id}.settings.power", f"{vna.id}.settings.averages"} <= set(rows)
    # 直接改 = 改方案
    rows[f"{dc.id}.start"].setValue(110.0)
    assert doc.node(dc.id).start == pytest.approx(110.0)
    rows[f"{vna.id}.settings.start_freq"].setValue(5.02)
    assert parse_quantity(doc.node(vna.id).settings["start_freq"], "Hz") == pytest.approx(5.02e9)
    # 在別的地方改 → 這裡跟著變
    doc.mutate(lambda s: setattr(s.graph.nodes[dc.id], "stop", 140.0))
    assert dict(rec.rows)[f"{dc.id}.stop"].value() == pytest.approx(140.0)
    # 其餘的清單 = 量測時寫進檔案的 snapshot（方案已經設定的不重複列）
    win.station.connect_all()
    snap = win.station.snapshot(["magnet_A", "VNA1"])
    saved = {f"{n}.{k}" for n, d in snap.items() for k in d["parameters"]} | \
        {f"{n}.{c}.{k}" for n, d in snap.items() for c, ps in d.get("channels", {}).items() for k in ps}
    in_scheme = {f"VNA1.{k}" for k in vna.settings}
    assert set(rec.values) == saved - in_scheme
    rec.refresh()
    assert pump(lambda: rec.values["DC3.ch1.level"].text() == "120 mA" and rec.values["VNA1.output"].text() == "開")


@gui
def test_record_panel_edits_every_kind_of_setting(win):
    win.set_domain(TIME)
    m = measure(win.doc)
    rows = dict(win.flow.record.rows)
    assert rows[f"{m.id}.settings.average_mode"].currentText() == "sequential"
    rows[f"{m.id}.settings.average_mode"].setCurrentText("cyclic")
    rows[f"{m.id}.settings.integration_time"].setValue(50.0)
    s = win.doc.node(m.id).settings
    assert s["average_mode"] == "cyclic" and parse_quantity(s["integration_time"], "s") == pytest.approx(50e-6)
    assert win.doc.result.ok


# ---- 頻域 / 時域 -------------------------------------------------------------------------------------
@gui
def test_switch_domain(win):
    sw, vna = win.domain_switch, win.live.vna
    # 開關在明暗切換的右邊
    bar = next(tb for tb in win._toolbars if sw.parentWidget() is tb)
    assert bar.widgetForAction(win.act_theme).geometry().right() < sw.geometry().left()
    win.station.connect_all()
    vna.reload()
    assert pump(lambda: vna.name == "VNA1" and vna.last is not None)
    freq_scheme = win.doc.scheme
    dc = next(b for b in freq_scheme.flat() if b.kind == "set")
    win.doc.mutate(lambda s: setattr(s.graph.nodes[dc.id], "start", 101.0))
    sw.buttons[TIME].click()
    assert win.domain.key == TIME and measure(win.doc).instrument == "SHFQC1" and win.doc.result.ok
    assert [m.ref for m in win.doc.measurers()] == ["SHFQC1"]
    assert pump(lambda: vna.name == "SHFQC1" and vna.last is not None and vna.cont.isChecked())
    # 參數是 QA 的，不是同名的 SG 通道
    assert vna.rf_param["ref"] == "SHFQC1.output" and vna.params["power"]["ref"] == "SHFQC1.power"
    assert {"center_freq", "span", "input_range", "integration_time"} <= set(vna.edits)
    assert list(vna.sbtn) == ["S21"] and not vna.b_ep.isVisible()
    # 切回來：原本的方案、未儲存的修改、復原紀錄都在
    sw.buttons[FREQ].click()
    assert win.doc.scheme is freq_scheme and win.doc.dirty and win.doc.node(dc.id).start == 101.0
    win.doc.undo()
    assert win.doc.node(dc.id).start == 100.0
    assert pump(lambda: vna.name == "VNA1" and vna.cont.isChecked())
    assert vna.ui.load()["domain"] == FREQ                                             # 記住上次用的介面


@gui
def test_scheme_opens_in_its_own_domain(win, monkeypatch):
    s = adapt_template(load_template("01_single_shot"), win.doc.catalog, TIME)
    win._load_scheme(s, None)
    assert win.domain.key == TIME and win.doc.scheme is s
    win.project_sync.load_template("02_2d")                                            # 時域選範本 → SHFQC 版
    assert measure(win.doc).instrument == "SHFQC1" and win.doc.scheme.template == "02_2d.time"
    win._load_scheme(load_template("01_single_shot"), None)
    assert win.domain.key == FREQ and measure(win.doc).instrument == "VNA1"
    # 量測中不能切
    monkeypatch.setattr(type(win.monitor), "busy", property(lambda self: True))
    assert not win.set_domain(TIME) and win.domain.key == FREQ and win.domain_switch.buttons[FREQ].isChecked()
    monkeypatch.undo()


@gui
def test_close_asks_about_the_other_domain(win, monkeypatch):
    from PyQt6 import QtWidgets

    win.doc.mutate(lambda s: setattr(s, "name", "改過"))
    win.set_domain(TIME)
    win.doc.dirty = False
    asked = []
    No = QtWidgets.QMessageBox.StandardButton.No
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(lambda p, t, text, *a: asked.append(text) or No))
    win.close()
    assert win.isVisible() and len(asked) == 1 and "頻域" in asked[0] and "改過" in asked[0]


@gui
def test_measure_in_time_domain(win, tmp_path):
    s = Scheme("shfqc", [Block("set", target="magnet_A", mode="sweep", start=120, stop=120.01, step=0.005, unit="mA",
                               children=[Block("measure", instrument="SHFQC1", traces=["S21"], settings={"points": 51})])],
               output={"formats": ["netcdf"], "file_name": "q.nc", "root": str(tmp_path)})
    win.doc.dirty = False
    win._load_scheme(s, None)
    assert win.domain.key == TIME and win.doc.result.ok, win.doc.result.issues
    win.station.connect_all()
    win.live.vna.reload()
    assert pump(lambda: win.live.vna.cont.isChecked())
    win.start_measurement()
    assert pump(lambda: win.monitor.runner is not None and not win.monitor.busy, 30)
    assert pump(lambda: list(tmp_path.rglob("q.nc")), 10)
    assert pump(lambda: win.live.vna.cont.isChecked())                                 # 量完自動恢復即時讀取
