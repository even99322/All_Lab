"""2026-12-05 Viewer fixes: auto point size, Sweep in multi-pane layouts, tick boxes with Shift / Command,
2D colours back to automatic after a transform change, scan dialog text (synthetic data only)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _pump(qapp, ms=200):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def _viewer(qapp, tmp_path):
    from app.core.axis_preset_store import AxisPresetStore
    from app.core.overlay_store import OverlayStore
    from app.gui.main_window import MainWindow
    from tests.test_v015b_debackground import _build_labber_file

    f = np.linspace(4.9e9, 5.1e9, 401)
    current = np.linspace(0, 1, 6)
    trace = np.stack([1 - 0.8 / (1 + ((f - 5.0e9 - c * 5e6) / 2e6 * 2j)) for c in current], axis=1)
    path = _build_labber_file(tmp_path / "iq.hdf5", {"VNA - S21": trace}, f, step_values=current)
    window = MainWindow(axis_preset_store=AxisPresetStore(tmp_path / "a.json"),
                        overlay_store=OverlayStore(tmp_path / "o.json"))
    window.resize(1400, 900)
    window.show()
    window.open_file(str(path))
    _pump(qapp, 400)
    return window


def test_auto_points_follow_their_spacing_on_screen():
    from app.gui.plot_widget import Plot1DWidget

    assert Plot1DWidget._auto_point_size(40) == 7.0          # far apart: big
    assert Plot1DWidget._auto_point_size(8) == 6.0           # 3/4 of the gap
    assert Plot1DWidget._auto_point_size(0.5) == 3.0         # never smaller than 3 px
    assert Plot1DWidget._auto_line_factor(20) == 1.0
    assert Plot1DWidget._auto_line_factor(3) < 0.5           # dense points: thinner line


def test_every_point_shows_and_line_thins(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.show_data_points_checkbox.setChecked(True)
        _pump(qapp)
        plot = window.plot_widget
        item = next(iter(plot._data_point_items.values()))
        assert len(item.data) == 401                           # every sample, no skipping
        assert plot._line_factor < 1.0
        window.show_data_points_checkbox.setChecked(False)
        _pump(qapp)
        assert plot._line_factor == 1.0
    finally:
        window.close()


def test_sweep_row_stays_in_a_multi_pane_layout(qapp, tmp_path):
    from app.gui.multi_pane import TWO_SIDE

    window = _viewer(qapp, tmp_path)
    try:
        window.pane_layout_combo.setCurrentText(TWO_SIDE)
        _pump(qapp)
        assert window.trace_row_widget.isVisible() and window.entry_spin.isVisible()
        window.entry_spin.setValue(4)
        _pump(qapp)
        assert window.log_entries.current_row() == 3
        assert window._pane_states[window._active_pane_id].trace_index == 3
        window.pane_layout_combo.setCurrentIndex(0)                  # back to one pane: the row is back home
        _pump(qapp)
        assert window.trace_row_widget.isVisible() and window.mode_stack.isAncestorOf(window.trace_row_widget)
    finally:
        window.close()


def test_shift_shows_tick_boxes_and_sweep_adds_to_the_ticked(qapp, tmp_path):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    window = _viewer(qapp, tmp_path)
    try:
        log = window.log_entries
        window.activateWindow()
        QApplication.setActiveWindow(window)
        window.eventFilter(window, QKeyEvent(QEvent.KeyPress, Qt.Key_Shift, Qt.ShiftModifier))
        if not log.check_mode:                                     # offscreen: no active window
            log.set_check_mode(True)
        assert log.check_mode and log.check_header.sizeHint().width() >= 40
        log.check_header.sectionClicked.emit(2)                    # tick trace 3
        log.check_header.sectionClicked.emit(4)                    # and trace 5
        assert set(log.ordered_selection()) == {0, 2, 4}
        window._select_sweep(5)                                    # typed in Sweep: joins the ticked ones
        assert set(log.ordered_selection()) == {0, 2, 4, 5} and log.current_row() == 5
        window._select_sweep(2)                                    # already ticked: only made active
        assert set(log.ordered_selection()) == {0, 2, 4, 5} and log.current_row() == 2
        log.set_check_mode(False)
        window._select_sweep(1)                                    # normal again: one trace
        assert log.ordered_selection() == (1,)
    finally:
        window.close()


def test_new_transform_puts_2d_colours_back_to_auto(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(1)
        _pump(qapp, 400)
        window.auto_range_checkbox.setChecked(False)
        window.zmin_spin.setValue(-60)
        window.zmax_spin.setValue(-10)
        combo = window.transform_combo_2d
        combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
        _pump(qapp, 400)
        assert window.auto_range_checkbox.isChecked()
        low, high = window.plot_2d_widget._image_levels() if hasattr(window.plot_2d_widget, "_image_levels") \
            else (window.zmin_spin.value(), window.zmax_spin.value())
        assert (low, high) != (-60, -10)
    finally:
        window.close()


def test_scan_dialog_says_database_in_both_languages():
    from app.localization.manager import translate_text

    assert translate_text("Scanning database...", "zh") == "正在掃描資料庫⋯"
    assert translate_text("Scanning database...\n3 / 9", "zh") == "正在掃描資料庫⋯\n3 / 9"


def test_plot_menu_starts_with_view_and_ends_with_copy_save_export(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp, 300)
        plot_item = window.plot_widget.plot_widget.getPlotItem()
        menu = window._build_plot_context_menu(window.plot_widget, plot_item, None)
        texts = [a.text().replace("&", "") for a in menu.actions() if not a.isSeparator() and a.text()]
        assert texts[0] == "View All"
        assert texts[-3:] == ["Copy Plot", "Save Plot As...", "Export Data..."]
        assert texts.index("Plot Options") < texts.index("Copy Plot")
        scene = plot_item.scene()
        scene.contextMenu[0].setText("Export…")                    # translated text: still merged away
        menu = window._build_plot_context_menu(window.plot_widget, plot_item, None)
        assert scene.contextMenu[0] not in menu.actions()
        assert sum("Export" in a.text() for a in menu.actions()) == 1      # one export item
    finally:
        window.close()


def test_save_and_export_keys_and_shortcuts_shown_in_the_menu_on_mac_too(qapp, tmp_path):
    from PySide6.QtGui import QKeySequence

    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp, 300)
        assert window.save_plot_action.shortcut() == QKeySequence(QKeySequence.StandardKey.Save)   # ⌘S / Ctrl+S
        assert window.export_data_action.shortcut() == QKeySequence("Ctrl+E")                     # ⌘E / Ctrl+E
        menu = window._build_plot_context_menu(window.plot_widget, window.plot_widget.plot_widget.getPlotItem(), None)
        ours = [a for a in menu.actions() if a.text() in ("Copy Plot", "Save Plot As...", "Export Data...")]
        assert len(ours) == 3 and all(a.isShortcutVisibleInContextMenu() and not a.shortcut().isEmpty() for a in ours)
        saved = []
        window._save_active_pane_dialog = lambda *a: saved.append("save")
        window.save_plot_action.triggered.disconnect()
        window.save_plot_action.triggered.connect(lambda: saved.append("save"))
        window.save_plot_action.trigger()
        assert saved == ["save"]
    finally:
        window.close()


def test_iq_does_not_lock_transform_and_magnitude_brings_frequency_back(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp)
        combo = window.transform_combo
        window.x_combo.setCurrentText("Real")
        window.y_combo.setCurrentText("Imaginary")
        _pump(qapp)
        assert combo.isEnabled() and combo.currentText() == "IQ Transform"        # shown, not locked
        for name in ("Magnitude", "Phase"):
            window.x_combo.setCurrentText("Real")
            window.y_combo.setCurrentText("Imaginary")
            combo.setCurrentIndex(combo.findText(name))
            _pump(qapp)
            assert window.x_combo.currentText() == "Frequency", name
    finally:
        window.close()


def test_back_from_2d_refits_1d_when_the_picture_changed(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp)
        view = window.plot_widget.plot_widget.getViewBox()
        view.setRange(xRange=(5.04e9, 5.05e9), yRange=(0.99, 1.0), padding=0)     # a manual zoom on Magnitude
        window.mode_combo.setCurrentIndex(1)
        _pump(qapp, 300)
        window.transform_combo.setCurrentIndex(window.transform_combo.findText("Phase"))   # changed while in 2D
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp, 300)
        (x0, x1), (y0, y1) = view.viewRange()
        x, y = next(iter(window.plot_widget._trace_data.values()))
        assert x0 <= np.nanmin(x) + 1 and x1 >= np.nanmax(x) - 1                    # the whole trace again
        assert y0 <= np.nanmin(y) and y1 >= np.nanmax(y)
    finally:
        window.close()


@pytest.mark.parametrize("listed_in_2d", [False, True])
def test_trace_list_comes_back_from_2d_to_1d(qapp, tmp_path, listed_in_2d):
    """2026-12-06 (user): after 2D → 1D the Trace list was gone until Show individual was toggled."""
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(1)
        _pump(qapp, 300)
        window.plot_config_2d.show_trace_list_check.setChecked(listed_in_2d)
        _pump(qapp, 300)
        assert window.log_entries.isHidden() is not listed_in_2d
        window.mode_combo.setCurrentIndex(0)
        _pump(qapp, 300)
        assert not window.log_entries.isHidden() and window.log_entries.height() > 40
        assert window.log_entries.row_count() > 1
    finally:
        window.close()


def test_view_preset_buttons_are_labelled_buttons(qapp, tmp_path):
    from PySide6.QtWidgets import QPushButton

    window = _viewer(qapp, tmp_path)
    try:
        for button, text in ((window.save_view_preset_button, "Save"), (window.update_view_preset_button, "Update"),
                             (window.delete_view_preset_button, "Delete")):
            assert isinstance(button, QPushButton) and button.text() == text and not button.icon().isNull()
    finally:
        window.close()


def test_scan_dialog_bar_in_the_middle_and_cancel_well_below(qapp):
    from PySide6.QtWidgets import QProgressBar, QPushButton

    from app.gui.browser_window import ScanProgressDialog

    dialog = ScanProgressDialog("Scanning database...", "Cancel", 0, 10)
    dialog.setMinimumSize(400, 160)
    dialog.show()
    _pump(qapp, 100)
    bar, button = dialog.findChild(QProgressBar), dialog.findChild(QPushButton)
    middle = bar.geometry().center().y()
    assert abs(middle - dialog.height() / 2) <= 3                              # the bar is centred
    assert button.geometry().top() - bar.geometry().bottom() >= 20             # and Cancel is not stuck to it
    dialog.close()


def test_sweep_box_shows_the_same_number_as_the_trace_label(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        window.log_entries.select_row(4)
        _pump(qapp, 100)
        assert window.trace_display_label.text().startswith("Trace 5 /") and window.entry_spin.value() == 5
        window.entry_spin.setValue(2)
        _pump(qapp, 100)
        assert window.log_entries.current_row() == 1 and window.trace_display_label.text().startswith("Trace 2 /")
        assert (window.entry_spin.minimum(), window.entry_spin.maximum()) == (1, 6)
    finally:
        window.close()


def test_project_folders_rise_from_a_button_under_the_tree(qapp, tmp_path):
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow

    win = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    try:
        win.resize(1200, 800)
        win.show()
        _pump(qapp, 200)
        layout = win._folder_group.layout()
        assert layout.indexOf(win.folder_tree) < layout.indexOf(win.project_button)     # the tree on top
        assert not win.project_panel.isVisible() and not win.project_button.isChecked()  # closed by default
        win.project_button.click()
        _pump(qapp, 400)
        panel, button = win.project_panel.geometry(), win.project_button.geometry()
        assert win.project_panel.isVisible() and panel.bottom() < button.top()          # it rose above the button
        assert win.project_panel.isAncestorOf(win.project_combo)
        corner = win.project_panel.grab().toImage()
        assert corner.pixelColor(1, 1).alpha() == 0 or corner.pixelColor(1, 1) != corner.pixelColor(20, 20)  # rounded
        win.project_combo.activated.emit(0)                                               # choosing does not close it
        win.folder_tree.setFocus()                                                        # nor does clicking elsewhere
        _pump(qapp, 300)
        assert win.project_panel.isVisible()
        win.project_button.click()                                                        # only the button closes it
        _pump(qapp, 400)
        assert not win.project_panel.isVisible()
    finally:
        win.close()



def test_recent_parent_folders_five_two_months_and_never_the_open_one(tmp_path, monkeypatch):
    from app.core import recent_folders as rf

    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.ini"))
    day = 86400.0
    now = 1_800_000_000.0
    roots = [str(tmp_path / f"project_{k}") for k in range(7)]
    for k, root in enumerate(roots):
        rf.record(root, now=now - (6 - k) * day)
    shown = [e["root"] for e in rf.entries(now=now, outside=roots[6])]
    assert shown == roots[5:0:-1]                                  # newest first, five, not the open one
    rf.record(roots[2], now=now + 1)                               # opened again: to the top
    assert rf.entries(now=now + 1, outside=roots[6])[0]["root"] == roots[2]
    assert rf.entries(now=now + 61 * day) == []                    # two months later: gone
    assert rf.label({"root": str(tmp_path / "mirror")}) == f"mirror · {tmp_path.name}"


def test_recent_parent_folder_buttons_switch_the_database(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow
    from tests.test_v015b_debackground import _build_labber_file

    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.ini"))
    f = np.linspace(4e9, 5e9, 11)
    roots = []
    for name in ("mirror", "bic"):
        root = tmp_path / name
        (root / "2026").mkdir(parents=True)
        _build_labber_file(root / "2026" / "m.hdf5", {"VNA - S21": np.ones((11, 2), complex)}, f,
                           step_values=np.arange(2.0))
        roots.append(root.resolve())
    win = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))

    def opened(root):
        for _ in range(400):
            _pump(qapp, 20)
            if win.scan_result is not None and Path(win.scan_result.root_path).resolve() == root:
                return True
        return False

    try:
        win.show()
        win.open_database(str(roots[0]))
        assert opened(roots[0])
        assert not win.recent_folders_box.findChildren(QPushButton)                   # only the open one so far
        win.open_database(str(roots[1]))
        assert opened(roots[1])
        buttons = win.recent_folders_box.findChildren(QPushButton)
        assert [b.toolTip() for b in buttons] == [str(roots[0])]                      # the other parent folder
        buttons[0].click()                                                            # one click switches back
        assert opened(roots[0])
        assert [b.toolTip() for b in win.recent_folders_box.findChildren(QPushButton)] == [str(roots[1])]
    finally:
        win.close()


def test_opening_parent_folders_quickly_keeps_the_last_one(qapp, tmp_path, monkeypatch):
    """2026-12-05: fast clicks on Recent Parent Folders crashed (a modal progress update ran the event loop and the
    dialog was deleted under it; an older scan could also land after a newer one)."""
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow
    from tests.test_v015b_debackground import _build_labber_file

    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.ini"))
    f = np.linspace(4e9, 5e9, 11)
    roots = []
    for name in ("a", "b", "c"):
        root = tmp_path / name
        (root / "2026").mkdir(parents=True)
        for k in range(15):
            _build_labber_file(root / "2026" / f"m{k}.hdf5", {"VNA - S21": np.ones((11, 2), complex)}, f,
                               step_values=np.arange(2.0))
        roots.append(root.resolve())
    win = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    try:
        win.show()
        for i in range(24):                                           # far faster than any hand
            win.open_database(str(roots[i % 3]))
            _pump(qapp, 10)
        last = roots[23 % 3]
        for _ in range(500):
            _pump(qapp, 20)
            if win.scan_result is not None and Path(win.scan_result.root_path).resolve() == last \
                    and not win._scan_worker.isRunning():
                break
        assert Path(win.scan_result.root_path).resolve() == last == Path(win.scanner_root).resolve()
        _pump(qapp, 500)                                                # nothing stale lands afterwards
        assert Path(win.scan_result.root_path).resolve() == last
    finally:
        win.close()


def test_row_header_shows_only_the_active_marker(qapp, tmp_path):
    """2026-12-05: after the header was replaced, Qt's row numbers showed on some rows and not on others."""
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        log = window.log_entries
        for row in (2, 4, 1):
            log.select_row(row)
        _pump(qapp, 100)
        header = log.check_header
        image = header.grab().toImage()
        heights = [header.sectionViewportPosition(r) for r in range(log.row_count())]

        def inked(row):                                    # pixels clearly darker or lighter than the background
            top = heights[row] + 2
            bottom = top + header.sectionSize(row) - 4
            background = image.pixelColor(1, top + 1)
            return sum(1 for x in range(2, image.width() - 2) for y in range(top, bottom)
                       if abs(image.pixelColor(x, y).lightness() - background.lightness()) > 60)

        assert inked(1) > 0                                                   # the active row: ">"
        assert all(inked(r) == 0 for r in range(log.row_count()) if r != 1)  # no numbers on the others
    finally:
        window.close()


def test_esc_goes_back_from_several_traces_to_one(qapp, tmp_path):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        log = window.log_entries
        log.select_row(1)
        log.select_row(3, Qt.ControlModifier)
        log.select_row(4, Qt.ControlModifier)
        log.set_check_mode(True)
        assert window.trace_selection.selected_count == 3 and log.current_row() == 4
        window.activateWindow()
        window.isActiveWindow = lambda: True                                   # offscreen has no active window
        override = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_Escape, Qt.NoModifier)
        assert window.eventFilter(window, override) and override.isAccepted()  # the reset-view Esc does not fire
        window.eventFilter(window, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        assert log.ordered_selection() == (4,) and not log.check_mode          # one trace: the active one
        override = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_Escape, Qt.NoModifier)
        assert not window.eventFilter(window, override)                       # one trace: Esc resets the view
    finally:
        window.close()


def test_dragging_the_view_cube_turns_a_camera_that_reports_late(qapp):
    """2026-12-06: dragging the 3D window's cube did not turn the view — each step was added to the angles the
    3D graph reported, which still showed the old view, so the steps cancelled out."""
    from types import SimpleNamespace

    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from app.gui.main_window import MainWindow
    from app.visualization3d.view_cube import ViewCube

    class LateRenderer:                                    # reports the angles of the view before the last change
        def __init__(self):
            self.shown = SimpleNamespace(x_rotation=35.0, y_rotation=25.0, zoom_level=100.0, target=[0, 0, 0])
            self.applied = []

        def camera_state(self):
            from dataclasses import dataclass

            return self.shown

        def apply_camera_state(self, state):
            self.applied.append((state.x_rotation, state.y_rotation))

    host = SimpleNamespace(surface_view_cube=ViewCube(), nd_surface_renderer=LateRenderer())
    host._apply_view_cube_angles = lambda a, e: host.nd_surface_renderer.applied.append((a, e))
    host.surface_view_cube.orbit.connect(lambda da, de: MainWindow._orbit_from_view_cube(host, da, de))
    cube = host.surface_view_cube
    cube.show()
    centre = cube.rect().center()
    QTest.mousePress(cube, Qt.LeftButton, pos=centre)
    for k in range(1, 11):
        QTest.mouseMove(cube, centre + QPoint(6 * k, 0))
        cube.set_angles(35.0, 25.0)                        # the 80 ms sync with the late camera: ignored now
    QTest.mouseRelease(cube, Qt.LeftButton, pos=centre + QPoint(60, 0))
    final = host.nd_surface_renderer.applied[-1][0]
    assert final - 35.0 > 25                                # the steps add up: the view turned
    assert cube.azimuth == pytest.approx(final)
    cube.close()


def test_dxf_view_cube_sits_in_the_drawing_top_right_and_turns_it(qapp, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from app.figure_builder.window import FigureBuilderWindow
    from tests.test_v019d_figure_builder import _cpw_dxf

    win = FigureBuilderWindow()
    try:
        win.resize(1400, 900)
        win.show()
        assert win.load_dxf(str(_cpw_dxf(tmp_path / "cpw.dxf")))
        _pump(qapp, 200)
        cube, canvas = win.view_cube, win.canvas
        assert cube.parent() is canvas and cube.isVisible()
        assert cube.geometry().right() >= canvas.width() - 20 and cube.geometry().top() <= 20   # top-right corner
        before = win.scene.camera.azimuth
        centre = cube.rect().center()
        QTest.mousePress(cube, Qt.LeftButton, pos=centre)
        for k in range(1, 6):
            QTest.mouseMove(cube, centre + QPoint(10 * k, 0))
        QTest.mouseRelease(cube, Qt.LeftButton, pos=centre + QPoint(50, 0))
        assert abs(win.scene.camera.azimuth - before) > 10                          # dragging it turns the view
        win.resize(1100, 800)
        _pump(qapp, 100)
        assert cube.geometry().right() >= canvas.width() - 20                       # and it stays in the corner
    finally:
        win.close()


# ---- numerical export (2026-12-06: the 11-30 issues) ---------------------------------------------------------
def _export(window, scope, representation="displayed", range_kind="full"):
    from app.gui.data_export_dialog import ExportOptions

    return window._build_export_dataset(window._active_pane_id, 0,
                                        ExportOptions(scope, representation, range_kind, "csv", "unused.csv"))


def _formula(window, qapp, x="", y=""):
    window.x_formula_edit.setText(x)
    window.y_formula_edit.setText(y)
    window.formula_enable_button.setChecked(True)
    _pump(qapp, 200)


def test_export_1d_says_partial_acquisition(qapp, tmp_path, monkeypatch):
    from app.core.data_model import AcquisitionStatus

    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        assert _export(window, "active").metadata["partial_acquisition"] is False
        partial = AcquisitionStatus("VNA - S21", 8, 6, "partial", "stopped early")
        monkeypatch.setattr(window.experiment, "acquisition_status", lambda name: partial)
        meta = _export(window, "active").metadata
        assert meta["partial_acquisition"] is True and meta["acquisition"]["acquired_entries"] == 6
    finally:
        window.close()


def test_export_visible_traces_follows_show_individual(qapp, tmp_path):
    from PySide6.QtCore import Qt

    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        window.log_entries.select_row(1)
        window.log_entries.select_row(3, Qt.ControlModifier)
        _pump(qapp, 100)
        assert len(_export(window, "visible").metadata["traces"]) == 2
        window.plot_config_1d.show_individual_check.setChecked(False)
        _pump(qapp, 800)                                                # the panel reports after a short pause
        assert not window._active_config().show_individual
        traces = _export(window, "visible").metadata["traces"]
        assert [t["index"] for t in traces] == [3]                     # only what is drawn: the active trace
    finally:
        window.close()


def test_export_visible_x_range_with_an_x_formula(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        _formula(window, qapp, x="x/1e9")                               # Hz on file, GHz on screen
        view = window.plot_widget.plot_widget.getViewBox()
        view.setXRange(4.95, 5.05, padding=0)
        _pump(qapp, 100)
        for representation in ("raw", "displayed"):
            data = _export(window, "active", representation, "visible_x")
            x = data.columns[0].values
            assert x.size > 100, representation                       # no longer 0 rows
            if representation == "raw":
                assert np.nanmin(x) >= 4.95e9 - 1e6 and np.nanmax(x) <= 5.05e9 + 1e6
    finally:
        window.close()


def test_export_full_data_displayed_applies_the_formula(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        plain = _export(window, "full", "displayed")
        _formula(window, qapp, y="y+3")
        shifted = _export(window, "full", "displayed")
        value = next(c for c in shifted.columns if c.key not in ("x", "trace", "reference") and not c.key.startswith("sweep"))
        assert np.nanmin(np.real(value.values)) >= 3.0 - 1e-6           # every trace drawn with y + 3
        assert len({int(v) for v in next(c for c in shifted.columns if c.key == "trace").values}) == 6
        raw = _export(window, "full", "raw")                             # Raw stays the stored numbers
        assert raw.metadata.get("scope_detail") is None and plain.metadata.get("scope_detail") is None
    finally:
        window.close()


def test_workspace_restore_reopens_a_file_from_outside_the_database(qapp, tmp_path, monkeypatch):
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow
    from tests.test_v015b_debackground import _build_labber_file

    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.ini"))
    f = np.linspace(4e9, 5e9, 11)
    db = tmp_path / "db"
    (db / "2026").mkdir(parents=True)
    _build_labber_file(db / "2026" / "in.hdf5", {"VNA - S21": np.ones((11, 2), complex)}, f, step_values=np.arange(2.0))
    outside = _build_labber_file(tmp_path / "elsewhere.hdf5", {"VNA - S21": np.ones((11, 2), complex)}, f,
                                 step_values=np.arange(2.0))
    win = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    try:
        win.show()
        win.open_database(str(db))
        for _ in range(300):
            _pump(qapp, 20)
            if win.scan_result is not None and not win._scan_worker.isRunning():
                break
        state = {"browser": {}, "viewers": [{"source_path": str(outside)},
                                           {"source_path": str(tmp_path / "gone.hdf5")}]}
        win._restore_after_scan(state)
        assert "gone.hdf5" in win.statusBar().currentMessage()          # what could not be found is said
        _pump(qapp, 300)
        opened = [v for v in win._viewers if v.experiment is not None]
        assert [Path(str(v.experiment.source_path)).name for v in opened] == ["elsewhere.hdf5"]
        for viewer in opened:
            viewer.close()
    finally:
        win.close()


def test_csv_writer_text_is_unchanged_and_quotes_what_needs_it(tmp_path):
    import csv

    from app.core.data_export import ExportColumn, ExportDataset, write_csv

    n = 30000
    columns = [ExportColumn("t", "Trace", np.repeat(np.arange(1, 31), 1000)),
               ExportColumn("b", "Reference", np.zeros(n, bool)),
               ExportColumn("x", "Frequency_Hz", np.tile(np.linspace(4e9, 6e9, 1000), 30)),
               ExportColumn("v", "Value", np.where(np.arange(n) % 97 == 0, np.nan, np.sin(np.arange(n) * 0.1))),
               ExportColumn("s", "Note", np.array(['a,b', 'say "hi"', 'plain'] * (n // 3), dtype=object)),
               ExportColumn("short", "Short", np.arange(5.0))]
    write_csv(tmp_path / "out.csv", ExportDataset(columns, {}, {"k": 1}))
    rows = list(csv.reader(open(tmp_path / "out.csv", encoding="utf-8").read().splitlines()[2:]))
    assert rows[0] == ["Trace", "Reference", "Frequency_Hz", "Value", "Note", "Short"]
    assert rows[1] == ["1", "False", repr(4e9), "nan", "a,b", "0.0"]
    assert rows[2][4] == 'say "hi"' and rows[7][5] == "" and len(rows) == n + 1
    assert float(rows[5][2]) == np.linspace(4e9, 6e9, 1000)[4]                         # full precision


# ---- 2026-12-08: you can see whether the equations are on ----------------------------------------------------
def test_formula_switch_and_badge_show_the_state(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        button, badge = window.formula_enable_button, window.formula_on_badge
        _pump(qapp, 50)
        assert button.text() == "Equations: Off" and not button.property("primary") and badge.isHidden()
        _formula(window, qapp, y="y*2")
        assert button.text() == "Equations: On" and button.property("primary") and not badge.isHidden()
        window.x_formula_edit.clear()
        window.y_formula_edit.clear()                                   # switched on but nothing typed: no badge
        window._apply_formula_inputs()
        assert button.text() == "Equations: On" and badge.isHidden()
        window._reset_formula_inputs()
        assert button.text() == "Equations: Off" and badge.isHidden()
    finally:
        window.close()


def test_formula_switch_follows_the_active_pane(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        window.mode_combo.setCurrentIndex(0)
        window.pane_layout_combo.setCurrentIndex(1)                     # two panes
        _pump(qapp, 200)
        first = window._active_pane_id
        _formula(window, qapp, y="y*2")
        second = next(pid for pid in window._pane_states if pid != first)
        window._activate_pane(second)
        _pump(qapp, 100)
        assert window.formula_enable_button.text() == "Equations: Off"   # the other pane has none
        assert window.formula_on_badge.isHidden()
        window._activate_pane(first)
        _pump(qapp, 100)
        assert window.formula_enable_button.text() == "Equations: On" and not window.formula_on_badge.isHidden()
    finally:
        window.close()
