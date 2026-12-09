"""1.0.36：條件觸發的介面（設定視窗、「執行」分頁、量測監控）。"""
import os
import time

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")

CFG = {"enabled": True, "action": "manual", "combine": "all", "same_point": False, "confirm": 1,
       "sound": False, "retain": True,
       "conditions": [{"channel": "S21", "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"},
                      {"channel": "S21", "quantity": "polar", "where": "any", "op": "<", "value": "1 µ",
                       "center": [0, 0]}],
       "auto_end": {"enabled": True, "until": "count", "count": 3, "then": "auto"}}


def _pump(sec=0.2):
    from PyQt6 import QtWidgets

    t0 = time.time()
    while time.time() - t0 < sec:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


@pytest.fixture
def app():
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(station, app):
    from labcontrol.apps.qt.workbench import LabControlWindow
    from labcontrol.scheme import Scheme

    w = LabControlWindow(station, Scheme("t"))
    w.resize(1500, 950)
    w.show()
    app.processEvents()
    yield w
    w.doc.dirty = False
    if w.monitor.runner is not None:
        w.monitor.runner.stop()
        w.monitor.runner.wait(20)
    w.close()
    app.processEvents()


def test_dialog_roundtrip_and_validation(app):
    from labcontrol.apps.qt.trigger_dialog import LATEST, TriggerDialog
    from labcontrol.measure.conditions import TriggerSpec

    LATEST.update(shot=None, xmap={})
    dlg = TriggerDialog(CFG, ["S21", "S11"])
    out = dlg.config()
    a, b = TriggerSpec.from_config(out), TriggerSpec.from_config(CFG)
    assert a.to_config()["conditions"] == b.to_config()["conditions"]
    assert a.auto_end and a.end_count == 3 and a.then == "auto" and a.retain
    assert dlg.group.table.table.rowCount() == 2
    assert dlg.end_box.isEnabled()
    dlg.act["pause"].setChecked(True)
    assert not dlg.manual_box.isEnabled()                 # 暫停 / 停止：手動步進的選項灰掉
    dlg.act["manual"].setChecked(True)
    dlg.group.table.table.cellWidget(0, 4).setText("很大")  # 數值寫錯
    dlg._recompute()
    assert not dlg.b_ok.isEnabled() and "⚠" in dlg.err.text()
    dlg.group.table.table.cellWidget(0, 4).setText("-20 dB")
    dlg._recompute()
    assert dlg.b_ok.isEnabled()
    # 範圍內 / ≈ 的寫法
    t = dlg.group.table
    t.add_row({"channel": "S21", "quantity": "phase", "where": "at", "at": "5.1 GHz", "op": "near",
               "value": "10", "tol": "2"})
    t.add_row({"channel": "S21", "quantity": "lin", "where": "range", "range": ["5.0 GHz", "5.1 GHz"],
               "op": "between", "value": ["0.1", "0.2"]})
    c = t.conditions()
    assert c[2]["value"] == "10" and c[2]["tol"] == "2" and c[2]["at"] == "5.1 GHz"
    assert c[3]["value"] == ["0.1", "0.2"] and c[3]["range"] == "5.0 GHz, 5.1 GHz"
    assert TriggerSpec.from_config({**dlg.config(), "conditions": c}) is not None
    dlg.deleteLater()


def test_dialog_preview_uses_latest_shot(app):
    from labcontrol.apps.qt.trigger_dialog import LATEST, TriggerDialog

    x = np.linspace(5e9, 5.1e9, 101)
    z = np.full(101, 0.5, complex)
    z[40] = 0.6e-6
    LATEST.update(shot={"S21": z}, xmap={"S21": x})
    dlg = TriggerDialog(CFG, ["S21"])
    assert "會觸發" in dlg.verdict.text()
    assert "µ" in dlg.group.table.table.cellWidget(1, 7).text()
    LATEST.update(shot={"S21": np.full(101, 0.5, complex)})
    dlg._recompute()
    assert "不會觸發" in dlg.verdict.text()
    LATEST.update(shot=None, xmap={})
    dlg.deleteLater()


def test_run_tab_section_and_check(win, monkeypatch):
    from labcontrol.apps.qt import trigger_dialog
    from labcontrol.scheme import Block, Scheme

    s = Scheme("t", [Block("set", target="pair", mode="sweep", start=158.60, stop=158.601, step=0.0005, unit="mA",
                           children=[Block("measure", instrument="VNA1", traces=["S21"], settings={"points": 101})])])
    win.doc.replace_scheme(s)
    f = win.files
    assert not f.trig_on.isChecked() and "還沒有設定條件" in f.trig_sum.text()
    monkeypatch.setattr(trigger_dialog, "edit_triggers", lambda *a, **k: dict(CFG))
    f.trig_on.setChecked(True)                    # 沒有條件 → 直接開設定視窗
    assert win.doc.scheme.run["triggers"]["conditions"] == CFG["conditions"]
    assert f.trig_on.isChecked() and "進入手動步進" in f.trig_sum.text() and "量滿 3 筆" in f.trig_sum.text()
    assert win.monitor.b_trig.isChecked() and win.monitor.b_trig.text() == "🎯 條件觸發：開"
    f.trig_on.setChecked(False)
    assert win.doc.scheme.run["triggers"]["enabled"] is False and "（關閉）" in f.trig_sum.text()
    assert not win.monitor.b_trig.isChecked()
    # 通道不在量測裡 → 檢查分頁報錯
    bad = dict(CFG, conditions=[dict(CFG["conditions"][0], channel="S11")])
    win.doc.mutate(lambda sc: sc.run.__setitem__("triggers", bad))
    assert not win.doc.result.ok
    assert any("S11" in i.message for i in win.doc.result.issues)


def test_run_from_window_auto_end(win, tmp_path):
    """視窗開始量測：每一點都觸發（min dB < 0 一定成立）→ 自動結束量滿 3 筆 → 回到自動。"""
    from labcontrol.scheme import Block, Scheme

    cfg = dict(CFG, conditions=[{"channel": "S21", "quantity": "db", "where": "min", "op": "<", "value": "0 dB"}])
    s = Scheme("run", [Block("set", target="pair", mode="sweep", start=158.60, stop=158.601, step=0.0005, unit="mA",
                             children=[Block("measure", instrument="VNA1", traces=["S21"],
                                             settings={"points": 101})])],
               output={"formats": ["hdf5"], "file_name": "w.hdf5", "root": str(tmp_path)}, run={"triggers": cfg})
    win.doc.replace_scheme(s)
    assert win.doc.result.ok, win.doc.result.issues
    win.start_measurement()
    t0 = time.time()
    while win.monitor.busy and time.time() - t0 < 30:
        _pump(0.05)
    _pump(0.5)
    r = win.monitor.runner
    assert r.state.value == "finished"
    assert [len(x.shots) for x in r.dataset.records] == [3, 3, 3]
    assert all(x.notes["trigger"]["end"] == "量滿 3 筆" for x in r.dataset.records)
    assert win.monitor.manual_row.isHidden() and not win.monitor.chk_manual.isChecked()
    assert "自動結束" in win.monitor.trig_bar.text()


def test_monitor_follows_trigger_events(win):
    m = win.monitor
    m.set_trigger_config(CFG, ["S21"])
    bus = win.station.bus
    bus.publish("run.trigger", run_id="x", index=4, setpoints={}, action="manual", text="S21 ✓", sound=False,
                result={"ok": True, "x": 5.02e9, "parts": []}, retain=True, auto_end=False)
    _pump()
    assert m.chk_manual.isChecked() and not m.manual_row.isHidden() and m.chk_retain.isChecked()
    assert "第 5 點" in m.trig_bar.text() and "進入手動步進" in m.trig_bar.text()
    assert m.b_once.isEnabled()
    bus.publish("run.trigger", run_id="x", index=6, setpoints={}, action="manual", text="", sound=False,
                result={}, retain=True, auto_end=True)
    bus.publish("trigger.end", run_id="x", index=6, count=2, until="leave", target=3, run=1, text="離開 ✓", done=False)
    _pump()
    assert not m.b_once.isEnabled() and "離開目標" in m.trig_bar.text() and "1 / 3" in m.trig_bar.text()
    bus.publish("trigger.end", run_id="x", index=6, count=9, done=True, end="離開目標（連續 3 筆）", then="auto")
    _pump()
    assert m.manual_row.isHidden() and not m.chk_retain.isChecked() and m.b_once.isEnabled()


def test_trigger_manual_is_not_carried_to_next_run(win):
    m = win.monitor
    m.set_trigger_config(CFG, ["S21"])
    bus = win.station.bus
    bus.publish("run.trigger", run_id="x", index=1, setpoints={}, action="manual", text="", sound=False,
                result={}, retain=True, auto_end=False)
    _pump()
    assert m.chk_manual.isChecked()
    bus.publish("run.finished", run_id="x", dataset=None, status="aborted", error=None)
    _pump()
    assert not m.chk_manual.isChecked() and m.manual_row.isHidden()      # 下一次量測從自動開始
    m.chk_manual.setChecked(True)                                         # 使用者自己勾的：保留
    bus.publish("run.finished", run_id="x", dataset=None, status="finished", error=None)
    _pump()
    assert m.chk_manual.isChecked()
    m.chk_manual.setChecked(False)


def test_trigger_marker_cleared_when_point_committed(win):
    from labcontrol.data.dataset import PointRecord

    m = win.monitor
    m.set_trigger_config(CFG, ["S21"])
    win.station.bus.publish("run.trigger", run_id="x", index=3, setpoints={}, action="pause", text="", sound=False,
                            result={"parts": [{"quantity": "db", "x": 5.03e9}, {"quantity": "polar", "x": 5.02e9}]})
    _pump()
    assert m._trig_x == 5.02e9                         # Polar 條件的頻率優先
    win.station.bus.publish("point.committed", run_id="x", record=PointRecord(3, {}, [{}]), n=4)
    _pump()
    assert m._trig_x is None and m._trig_index is None
