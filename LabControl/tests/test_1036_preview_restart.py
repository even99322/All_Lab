"""流程圖「▶ 預覽執行」：停止後要能重新開始（也包括預覽中流程圖重建、播完後 1.5 秒內再按 ▶）。"""
import os
import time

import pytest


@pytest.fixture
def qapp():
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    if os.environ.get("QT_QPA_PLATFORM") != "offscreen" and not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("需要 Qt 顯示環境")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def panel(qapp, tmp_path):
    from labcontrol.apps.qt.workbench import LabControlWindow
    from labcontrol.apps.qt.workbench.graph_view import FlowPanel
    from labcontrol.core.station import Station
    from tests.conftest import SIM_LAB

    st = Station(SIM_LAB)
    w = LabControlWindow(st, None, root=str(tmp_path / "data"))
    p = w.findChildren(FlowPanel)[0]
    if not _has_steps(p):
        pytest.skip("預設方案沒有可預覽的步驟")
    yield p
    p.preview.stop()
    w.doc.dirty = False
    w.close()
    st.close()


def _has_steps(p) -> bool:
    from labcontrol.scheme.preview import preview_steps

    return len(preview_steps(p.doc.graph)) > 2


def _pump(seconds: float) -> None:
    from PyQt6 import QtWidgets

    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def _play_a_bit(p) -> None:
    p.preview.set_speed("快")
    p._preview_clicked()                                   # ▶
    assert p.preview.running and p.b_preview.text().startswith("⏹")
    _pump(0.6)                                             # 光點、光暈、圈數都畫出來
    assert p.preview.glows or p.preview.dot is not None


def test_stop_then_start_again(panel):
    _play_a_bit(panel)
    panel._preview_clicked()                               # ⏹
    assert not panel.preview.running and panel.b_preview.text().startswith("▶")
    _play_a_bit(panel)                                     # 再 ▶：要能重新開始


def test_restart_after_the_flowchart_was_rebuilt_during_preview(panel):
    """流程圖重建（scene.clear）把預覽的圖形刪掉 → 以前 stop() 在這裡 RuntimeError、狀態沒重設，之後永遠開不了。"""
    _play_a_bit(panel)
    panel.view.rebuild()                                   # 預覽中流程圖重建
    panel._preview_clicked()                               # ⏹（碰到已刪除的圖形）
    assert not panel.preview.running and panel.b_preview.text().startswith("▶")
    _play_a_bit(panel)


def test_pressing_play_right_after_it_finished_is_not_cut_off(panel):
    """播完後 1.5 秒才清掉：這段時間內再按 ▶，新的預覽不能被舊的清除停掉。"""
    pv = panel.preview
    pv.set_speed("快")
    pv.start()
    while pv.timer.isActive():                             # 快轉到播完
        pv._next()
    assert pv.end_timer.isActive() and pv.running
    panel._preview_clicked()                               # 這時按鈕還是 ⏹：按下 = 停止
    assert not pv.running and not pv.end_timer.isActive()
    panel._preview_clicked()                               # ▶ 重新開始
    _pump(1.8)                                             # 超過舊的 1.5 秒
    assert pv.running
