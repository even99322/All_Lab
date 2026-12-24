"""1.0.45：手動參數與人工步驟的畫面（流程圖方塊、設定視窗、「存檔的儀器設定」、量測監控的提示列）。"""
import pytest

from labcontrol.scheme import Block, Scheme
from labcontrol.scheme.catalog import MANUAL
from tests.test_domain_layout import gui, lab, pump, win  # noqa: F401


def height_scheme():
    m = Block("measure", instrument="VNA1", traces=["S21"], settings={"points": 51})
    loop = Block("set", target=MANUAL, mode="sweep", axis_name="YIG 高度", unit="mm", start=1.0, stop=2.0, points=2,
                 prompt="轉千分尺", children=[m])
    return Scheme(name="h", blocks=[loop, Block("save", formats=["netcdf"])])


@gui
def test_blocks_and_dialog(win):  # noqa: F811
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt.workbench.dialogs import ManualDialog
    from labcontrol.apps.qt.workbench.graph_view import describe

    doc = win.doc
    b = doc.add_node({"kind": "set", "target": MANUAL, "mode": "fixed"}, after="start")
    title, sub, badge, _ = describe(doc, b.id, doc.node(b.id))
    assert title == "人工步驟" and "停下來" in sub and "✋" in badge and doc.result.ok
    dlg = ManualDialog(win, doc.node(b.id))
    ok = dlg.bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
    assert ok.isEnabled() and not dlg.form.isRowVisible(dlg.points) and dlg.form.isRowVisible(dlg.value)
    dlg.r_loop.setChecked(True)
    assert not ok.isEnabled() and dlg.form.isRowVisible(dlg.points)              # 還沒填要調什麼、範圍
    dlg.name.setCurrentText("YIG 高度")
    dlg.unit.setCurrentText("mm")
    dlg.start.setText("1")
    dlg.stop.setText("3")
    dlg.points.setValue(3)
    assert ok.isEnabled() and "1、2、3 mm" in dlg.info.text()
    dlg.points.setValue(21)
    assert "1、1.1、1.2…3 mm" in dlg.info.text()
    dlg.prompt.setText("轉千分尺")
    r = dlg.result_block()
    assert (r.mode, r.start, r.stop, r.points, r.unit, r.prompt) == ("sweep", 1.0, 3.0, 21, "mm", "轉千分尺")
    dlg.r_once.setChecked(True)
    dlg.value.setText("abc")
    assert not ok.isEnabled()
    dlg.value.setText("")
    r = dlg.result_block()
    assert r.mode == "fixed" and r.value is None and r.axis_name == "YIG 高度"
    s = doc.add_node({"kind": "set", "target": MANUAL, "mode": "sweep"})
    title, sub, _, _ = describe(doc, s.id, doc.node(s.id))
    assert title == "手動掃描" and "YIG 高度" in sub and "5 個值" in sub


@gui
def test_manual_parameters_panel(win):  # noqa: F811
    rec = win.flow.record
    rec.add_manual()
    name, value, unit = rec.manual[0]
    assert (name.text(), value.text(), unit.text()) == ("YIG 高度", "", "mm")
    assert "manual" not in (win.doc.result.config or {})                          # 沒填值：不存
    value.setText("2.35")
    value.editingFinished.emit()
    rec.add_manual()
    rec.add_manual()
    assert [m["name"] for m in win.doc.scheme.manual] == ["YIG 高度", "相位", "樣品"]
    rec.manual[2][1].setText("A1")
    rec.commit_edits()                                                            # 打完沒按 Enter 就開始量也算數
    assert win.doc.result.config["manual"] == [{"name": "YIG 高度", "value": 2.35, "unit": "mm"},
                                               {"name": "樣品", "value": "A1", "unit": ""}]
    rec.remove_manual(1)
    assert pump(lambda: len(rec.manual) == 2)
    assert [m["name"] for m in win.doc.scheme.manual] == ["YIG 高度", "樣品"]
    win.doc.undo()                                                                # 復原：畫面跟著回來
    assert len(rec.manual) == 3 and rec.manual[1][0].text() == "相位"


@gui
def test_monitor_asks_and_records(win, tmp_path):  # noqa: F811
    pytest.importorskip("h5netcdf")
    from labcontrol.measure.experiment import Experiment
    from labcontrol.scheme import compile_scheme

    mon = win.monitor
    res = compile_scheme(height_scheme(), win.doc.catalog)
    exp = Experiment(win.station, res.config)
    mon.run(exp, exp.plan_output(root=tmp_path))
    assert pump(lambda: mon._step is not None)
    assert "第 1 點，YIG 高度調到 1 mm，轉千分尺" in mon.step_text.text()
    assert mon.step_value.text() == "1" and mon.step_unit.text() == "mm" and not mon.step_bar.isHidden()
    assert mon.b_pause.text() == "▶ 繼續"
    assert pump(lambda: bool(mon.last_shot))                                      # 等的時候曲線照樣在動
    import numpy as np

    assert not np.isfinite(mon.heat).any()                                        # 但不當成數據畫進影像
    mon.step_value.setText("一公分")
    mon.b_step.click()
    assert mon._step is not None and mon.b_step.isEnabled() and "要填數字" in mon.log.toPlainText()
    mon.step_value.setText("1.05")
    mon.b_step.click()
    assert not mon.b_step.isEnabled()
    assert pump(lambda: mon._step is not None and mon._step["index"] == 1)
    assert mon.step_value.text() == "2" and mon.b_step.isEnabled()
    mon.b_pause.click()                                                           # 「繼續」= 就是欄位裡的值
    assert pump(lambda: not mon.busy) and pump(lambda: mon.step_bar.isHidden())
    ds = mon.runner.dataset
    assert [r.setpoints["YIG 高度"] for r in ds.records] == [1.05, 2.0]
    assert np.isfinite(mon.heat).any()
