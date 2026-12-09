"""v1.0.11: portrait-screen layouts — plot on top, settings in columns below, landscape put back exactly."""

from __future__ import annotations

import os
import time

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test_viewer_portrait_two_columns_and_back(qapp):
    from app.gui.main_window import MainWindow

    viewer = MainWindow()
    viewer.resize(1080, 1800)
    viewer.show()
    _pump(qapp)
    form = viewer._controls_form_1d
    row_before = form.getWidgetPosition(viewer.plot_config_1d)[0]
    viewer._portrait_override = True
    viewer._update_orientation()
    _pump(qapp)
    assert viewer._portrait
    assert viewer.main_splitter.widget(0) is viewer.right_splitter          # plot first (on top)
    assert viewer.controls_right_stack.indexOf(viewer.plot_config_1d) >= 0
    assert not viewer.controls_right_column.isHidden()
    assert viewer.contentsMargins().bottom() > 0                             # blank band at the bottom
    viewer._portrait_override = False
    viewer._update_orientation()
    _pump(qapp)
    assert viewer.main_splitter.widget(0) is viewer.controls_panel
    assert form.getWidgetPosition(viewer.plot_config_1d)[0] == row_before
    assert viewer.controls_right_column.isHidden()
    assert viewer.contentsMargins().bottom() == 0
    viewer.close()


def test_browser_portrait_preview_on_top_and_back(qapp):
    from app.gui.browser_window import BrowserWindow

    browser = BrowserWindow()
    browser.resize(1080, 1800)
    browser.show()
    _pump(qapp)
    browser._portrait_override = True
    browser._update_orientation()
    _pump(qapp)
    assert browser._portrait_split.widget(0) is browser._preview_group
    assert browser.browser_splitter.isHidden()
    browser._portrait_override = False
    browser._update_orientation()
    _pump(qapp)
    assert browser.browser_splitter.count() == 3
    assert browser.browser_splitter.widget(1) is browser.data_group
    assert browser.preview_comment_splitter.widget(0) is browser._preview_group
    assert not browser.browser_splitter.isHidden()
    browser.close()


def test_portrait_margin_helper():
    from PySide6.QtWidgets import QApplication, QMainWindow

    from app.gui.portrait import PORTRAIT_BOTTOM_MARGIN, apply_portrait_margin

    QApplication.instance() or QApplication([])
    window = QMainWindow()
    apply_portrait_margin(window, True)
    assert window.contentsMargins().bottom() == PORTRAIT_BOTTOM_MARGIN
    apply_portrait_margin(window, False)
    assert window.contentsMargins().bottom() == 0


def test_3d_settings_groups_two_columns_and_back(qapp):
    from app.gui.main_window import MainWindow

    viewer = MainWindow()
    layout = viewer._nd_controls_layout
    groups = viewer._nd_groups
    assert list(groups) == ["data", "processing", "look", "color", "marks", "view", "advanced"]
    assert [layout.indexOf(box) for box in groups.values()] == list(range(7))
    viewer.set_nd_controls_portrait(True)
    left, right = viewer._nd_columns
    assert layout.indexOf(left) == 0 and layout.indexOf(right) == 1
    assert [left.layout().indexOf(groups[n]) for n in ("data", "processing", "marks", "advanced")] == [0, 1, 2, 3]
    assert [right.layout().indexOf(groups[n]) for n in ("look", "color", "view")] == [0, 1, 2]
    viewer.set_nd_controls_portrait(False)
    assert [layout.indexOf(box) for box in groups.values()] == list(range(7))
    assert layout.indexOf(left) < 0
    viewer.close()


def test_three_d_icon_default_5_and_old_3_moves_once(tmp_path):
    import json

    from app.settings.store import SettingsStore

    assert SettingsStore(tmp_path / "new.json").three_d_icon() == 5
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"general": {"three_d_icon": 3}}), encoding="utf-8")
    store = SettingsStore(old)
    assert store.three_d_icon() == 5                        # the old default becomes the new one
    store._payload["general"]["three_d_icon"] = 3           # chosen again after v1.0.11: kept
    store.save() if hasattr(store, "save") else None
    kept = tmp_path / "kept.json"
    kept.write_text(json.dumps({"general": {"three_d_icon": 3, "three_d_icon_v1011": True}}), encoding="utf-8")
    assert SettingsStore(kept).three_d_icon() == 3
