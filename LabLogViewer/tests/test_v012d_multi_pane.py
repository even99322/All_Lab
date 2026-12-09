"""v0.12D Multi-Pane Viewer acceptance tests."""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core.axis_preset_store import AxisPresetStore
from app.core.mark_model import POINT_MARK, RANGE
from app.core.overlay_store import OverlayStore
from app.gui.main_window import MainWindow
from app.gui.multi_pane import (
    FOUR_PANES, ONE_PANE, THREE_PANES, TWO_SIDE, TWO_STACKED,
)
from tests.real_data import BIG_FILE
from tests.test_nd_slice_synthetic import _build_synthetic_labber_file


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _window(tmp_path, qapp):
    window = MainWindow(
        axis_preset_store=AxisPresetStore(tmp_path / "axis.json"),
        overlay_store=OverlayStore(tmp_path / "overlays.json"),
    )
    window.show()
    window.open_file(str(BIG_FILE))
    qapp.processEvents()
    return window


def test_first_1d_trace_is_visible_after_switching_a_2d_pane(qapp, tmp_path):
    path = tmp_path / "frequency_sweep.hdf5"
    frequency = np.linspace(5e9, 5.01e9, 21)
    _build_synthetic_labber_file(path, [("Current", "mA", np.arange(151.0, 155.0))], frequency)
    window = MainWindow()
    try:
        window.show()
        window.open_file(str(path))
        window.mode_combo.setCurrentIndex(1)
        window.pane_layout_combo.setCurrentText(TWO_SIDE)
        qapp.processEvents()
        frame = window._pane_frames[1]
        assert frame.plot_2d._grid is not None
        assert not frame.plot_1d._trace_data

        window.mode_combo.setCurrentIndex(0)
        qapp.processEvents()
        x, y = next(iter(frame.plot_1d._trace_data.values()))
        view = frame.plot_1d.plot_widget.getViewBox()
        (x_min, x_max), (y_min, y_max) = view.viewRange()
        assert np.array_equal(x, frequency)
        assert x_min <= x.min() and x_max >= x.max()
        assert y_min <= y.min() and y_max >= y.max()

        view.setRange(xRange=(x[3], x[-4]), yRange=(y[3], y[-4]), padding=0)
        zoom = np.array(view.viewRange())
        window.mode_combo.setCurrentIndex(1)
        qapp.processEvents()
        window.mode_combo.setCurrentIndex(0)
        qapp.processEvents()
        assert view.viewRange() == pytest.approx(zoom)

        # An older session could already have saved the empty 0–1 viewport.
        other = window._pane_frames[2]
        assert not other.plot_1d._trace_data
        window._apply_pane_state_payload(window._pane_states[2], {
            "plot_mode": 0, "x_range": [0, 1], "y_range": [0, 1],
        })
        window._render_multi_panes()
        (x_min, x_max), _ = other.plot_1d.plot_widget.getViewBox().viewRange()
        assert x_min <= frequency[0] and x_max >= frequency[-1]
    finally:
        window.close()


def test_view_all_fits_data_and_layout_changes_keep_manual_zoom(qapp, tmp_path):
    path = tmp_path / "frequency_sweep.hdf5"
    frequency = np.linspace(5e9, 5.01e9, 21)
    _build_synthetic_labber_file(path, [("Current", "mA", np.arange(151.0, 155.0))], frequency)
    window = MainWindow()
    try:
        window.resize(1200, 800)
        window.show()
        window.open_file(str(path))
        qapp.processEvents()
        surface = window.plot_widget.plot_widget
        view = surface.getViewBox()
        full_y = view.viewRange()[1]
        window._mark_overlays[0].show_range_preview(5.5e9)
        view.setXRange(frequency[6], frequency[14], padding=0)
        menu = window._build_plot_context_menu(surface, surface.getPlotItem(), None)
        next(action for action in menu.actions() if action.text() == "View All").trigger()
        x_min, x_max = view.viewRange()[0]
        assert x_min <= frequency[0] and frequency[-1] <= x_max < 5.02e9

        view.setRange(xRange=(frequency[4], frequency[14]), yRange=full_y, padding=0)
        single_range = np.array(view.viewRange())
        window.pane_layout_combo.setCurrentText(TWO_SIDE)
        for _ in range(3):
            qapp.processEvents()
        first = window._pane_frames[1].plot_1d.plot_widget.getViewBox()
        second = window._pane_frames[2].plot_1d.plot_widget.getViewBox()
        assert first.viewRange() == pytest.approx(single_range)
        assert second.viewRange()[0][0] <= frequency[0] <= frequency[-1] <= second.viewRange()[0][1]

        low, high = second.viewRange()[1]
        second.setRange(xRange=(frequency[7], frequency[16]),
                        yRange=(low + (high - low) / 5, high), padding=0)
        second_range = np.array(second.viewRange())
        window.pane_layout_combo.setCurrentText(TWO_STACKED)
        for _ in range(3):
            qapp.processEvents()
        assert second.viewRange() == pytest.approx(second_range)

        window.pane_layout_combo.setCurrentText(ONE_PANE)
        qapp.processEvents()
        assert view.viewRange() == pytest.approx(single_range)
    finally:
        window.close()


def test_heatmap_color_controls_keep_zoom_and_swapping_axes_fits_grid(qapp, tmp_path):
    path = tmp_path / "frequency_sweep.hdf5"
    frequency = np.linspace(5e9, 5.01e9, 21)
    current = np.arange(151.0, 155.0)
    _build_synthetic_labber_file(path, [("Current", "mA", current)], frequency)
    window = MainWindow()
    try:
        window.show()
        window.open_file(str(path))
        window.mode_combo.setCurrentIndex(1)
        qapp.processEvents()
        view = window.plot_2d_widget.view_box
        view.setRange(xRange=(frequency[5], frequency[15]), yRange=(152, 153), padding=0)
        zoom = np.array(view.viewRange())
        window.full_range_button.click()
        window.auto_range_button.click()
        assert view.viewRange() == pytest.approx(zoom)

        window.pane_layout_combo.setCurrentText(TWO_SIDE)
        frame = window._pane_frames[1]
        assert frame.plot_2d.view_box.viewRange() == pytest.approx(zoom)
        window.swap_axes_2d_button.click()
        (x_min, x_max), (y_min, y_max) = frame.plot_2d.view_box.viewRange()
        assert x_min <= current[0] <= current[-1] <= x_max
        assert y_min <= frequency[0] <= frequency[-1] <= y_max

        frame.plot_2d.view_box.setRange(xRange=(152, 153), yRange=(frequency[5], frequency[15]), padding=0)
        swapped_zoom = np.array(frame.plot_2d.view_box.viewRange())
        window.pane_layout_combo.setCurrentText(ONE_PANE)
        assert window.mode_stack.currentIndex() == 1
        assert view.viewRange() == pytest.approx(swapped_zoom)
    finally:
        window.close()


@pytest.mark.parametrize("layout", [ONE_PANE, TWO_SIDE])
def test_trace_jump_fits_auto_axes_and_keeps_manual_axes(qapp, tmp_path, layout):
    path = tmp_path / "frequency_sweep.hdf5"
    frequency = np.linspace(5e9, 5.01e9, 21)
    _build_synthetic_labber_file(path, [("Current", "mA", np.arange(151.0, 155.0))], frequency)
    window = MainWindow()
    try:
        window.show()
        window.open_file(str(path))
        window.mode_combo.setCurrentIndex(0)
        window.pane_layout_combo.setCurrentText(layout)
        qapp.processEvents()
        plot = window.plot_widget if layout == ONE_PANE else window._pane_frames[1].plot_1d
        surface = plot.plot_widget
        view = surface.getViewBox()

        def select_trace(index):
            window.entry_spin.setValue(index + 1)
            QTest.qWait(40)

        def assert_all_y(index):
            _, values = plot._trace_data[index]
            y_min, y_max = view.viewRange()[1]
            assert y_min <= values.min() <= values.max() <= y_max

        if layout == TWO_SIDE:
            other = window._pane_frames[2].plot_1d.plot_widget.getViewBox()
            other.getMenu(None).ctrl[1].manualRadio.click()

        select_trace(3)
        assert_all_y(3)
        assert view.viewRange()[0][0] <= frequency[0] <= frequency[-1] <= view.viewRange()[0][1]
        if layout == TWO_SIDE:
            assert not other.autoRangeEnabled()[1]
            window.sync_x_checkbox.setChecked(True)

        x_limits = (frequency[6], frequency[14])
        view.setXRange(*x_limits, padding=0)
        select_trace(0)
        assert view.viewRange()[0] == pytest.approx(x_limits)
        assert_all_y(0)
        if layout == TWO_SIDE:
            assert other.viewRange()[0] == view.viewRange()[0]
        snapshot = window.session_state()
        assert snapshot["pane"]["states"]["1"]["y_range"] is None

        y_limits = tuple(view.viewRange()[1])
        view.setYRange(*y_limits, padding=0)
        select_trace(3)
        assert view.viewRange()[0] == pytest.approx(x_limits)
        assert view.viewRange()[1] == pytest.approx(y_limits)

        assert window.restore_session_state(snapshot)
        select_trace(3)
        assert view.viewRange()[0] == pytest.approx(x_limits)
        assert_all_y(3)

        menu = window._build_plot_context_menu(surface, surface.getPlotItem(), 1 if layout == TWO_SIDE else None)
        next(action for action in menu.actions() if action.text() == "View All").trigger()
        QTest.qWait(40)
        if layout == TWO_SIDE:
            assert other.autoRangeEnabled()[0]
            assert other.viewRange()[0] == view.viewRange()[0]
            assert not other.autoRangeEnabled()[1]
        select_trace(0)
        assert_all_y(0)
        assert view.viewRange()[0][0] <= frequency[0] <= frequency[-1] <= view.viewRange()[0][1]
    finally:
        window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_single_pane_default_and_all_fixed_layouts(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    assert window.pane_layout_combo.currentText() == ONE_PANE
    assert window.multi_pane_splitter.isHidden()
    assert not window.mode_stack.isHidden()
    for name, count in ((TWO_SIDE, 2), (TWO_STACKED, 2),
                        (THREE_PANES, 3), (FOUR_PANES, 4)):
        window.pane_layout_combo.setCurrentText(name)
        qapp.processEvents()
        assert not window.multi_pane_splitter.isHidden()
        assert sum(not window._pane_frames[index].isHidden()
                   for index in range(1, count + 1)) == count
        assert tuple(window._pane_states)[:count] == tuple(range(1, count + 1))
    window.pane_layout_combo.setCurrentText(ONE_PANE)
    assert window.multi_pane_splitter.isHidden()
    assert not window.mode_stack.isHidden()
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_active_pane_controls_and_independent_magnitude_phase_iq(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(THREE_PANES)
    window._activate_pane(1)
    window.transform_combo.setCurrentText("Magnitude")
    window.db_checkbox.setChecked(True)
    window._activate_pane(2)
    window.transform_combo.setCurrentText("Phase")
    window.unwrap_checkbox.setChecked(True)
    window._activate_pane(3)
    iq_index = window.axis_preset_combo.findText("IQ Transform")
    assert iq_index >= 0
    window.axis_preset_combo.setCurrentIndex(iq_index)
    window._capture_active_pane_state()

    assert window._pane_states[1].transform_name == "Magnitude"
    assert window._pane_states[1].db
    assert window._pane_states[2].transform_name == "Phase"
    assert window._pane_states[2].unwrap
    assert window._pane_states[3].x_axis["transform_key"] == "imag"
    assert window._pane_states[3].y_axis["transform_key"] == "real"

    window._activate_pane(2)
    assert window.active_pane_label.text() == "Active Pane: 2"
    assert window.transform_combo.currentText() == "Phase"
    assert window._pane_frames[2].styleSheet() != window._pane_frames[1].styleSheet()
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_trace_sync_on_and_off_preserve_independent_trace_state(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    assert window.sync_trace_checkbox.isChecked()
    window.log_entries.select_row(29)
    assert window._pane_states[1].trace_index == 29
    assert window._pane_states[2].trace_index == 29

    window.sync_trace_checkbox.setChecked(False)
    window._activate_pane(2)
    window.log_entries.select_row(39)
    assert window._pane_states[1].trace_index == 29
    assert window._pane_states[2].trace_index == 39
    window._activate_pane(1)
    assert window._pane_states[1].trace_index == 29
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_x_sync_only_for_compatible_1d_axes(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(THREE_PANES)
    window.sync_x_checkbox.setChecked(True)
    window._pane_states[2].x_axis = dict(window._pane_states[1].x_axis)
    window._on_pane_x_range_changed(1, 5.020e9, 5.025e9)
    assert window._pane_states[2].x_range == pytest.approx((5.020e9, 5.025e9))
    old_iq = window._pane_states[3].x_range
    window._on_pane_x_range_changed(1, 5.021e9, 5.024e9)
    assert window._pane_states[3].x_range == old_iq
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_marks_are_pane_local_and_survive_active_switch(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    first = window._pane_states[1].mark_managers[0]
    second = window._pane_states[2].mark_managers[0]
    first.add_at_trace_position(100)
    first.add_range(5.021e9, 5.023e9)
    window._render_multi_panes()
    assert len(first.objects()) == 2
    assert len(second.objects()) == 0
    window._activate_pane(2)
    second.add_at_trace_position(200)
    window._refresh_mark_ui()
    assert len(first.marks()) == 1 and len(second.marks()) == 1
    assert first.marks()[0].sample_index != second.marks()[0].sample_index
    window._activate_pane(1)
    assert window._current_mark_manager() is first
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real 1D/2D fixture unavailable")
def test_1d_and_2d_coexist_with_independent_color_state(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    window._activate_pane(2)
    window.mode_combo.setCurrentIndex(1)
    window.auto_range_checkbox.setChecked(False)
    window.zmin_spin.setValue(-65.0)
    window.zmax_spin.setValue(-15.0)
    window._render_multi_panes()
    assert window._pane_frames[1].stack.currentIndex() == 0
    assert window._pane_frames[1].plot_1d._trace_data
    assert window._pane_frames[2].stack.currentIndex() == 1
    assert window._pane_frames[2].plot_2d._grid is not None
    assert window._pane_frames[2].plot_2d._z_min == pytest.approx(-65.0)
    assert window._pane_frames[2].plot_2d._z_max == pytest.approx(-15.0)
    window._activate_pane(1)
    assert window.mode_combo.currentIndex() == 0
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_multitrace_reference_visibility_and_saved_overlay_survive(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.log_entries.select_row(9)
    window.log_entries.select_row(19, Qt.ControlModifier)
    window.log_entries.select_row(29, Qt.ControlModifier)
    window.trace_selection.set_visible(29, False)
    window.trace_selection.set_reference(9)
    assert window._save_overlay("Pane compatibility")
    saved = window.overlay_store.get(window._current_data_key(), "Pane compatibility")
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    assert window._apply_overlay(saved)
    window._render_multi_panes()
    assert window.trace_selection.ordered_selection() == (9, 19, 29)
    assert window.trace_selection.visible_selection() == (9, 19)
    assert window.trace_selection.reference_trace == 9
    assert set(window._pane_frames[1].plot_1d._trace_data) == {9, 19}
    assert set(window._pane_frames[2].plot_1d._trace_data) == {9, 19}
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_maximize_active_pane_restores_layout_and_state(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(FOUR_PANES)
    window._activate_pane(3)
    before = {index: state.transform_name for index, state in window._pane_states.items()}
    window.maximize_plot_button.setChecked(True)
    qapp.processEvents()
    assert window._multi_pane_maximized
    assert not window._pane_frames[3].isHidden()
    assert all(window._pane_frames[index].isHidden() for index in (1, 2, 4))
    window.maximize_plot_button.setChecked(False)
    qapp.processEvents()
    assert not window._multi_pane_maximized
    assert all(not window._pane_frames[index].isHidden() for index in range(1, 5))
    assert before == {index: state.transform_name for index, state in window._pane_states.items()}
    assert window._active_pane_id == 3
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_two_pane_creation_reuses_cached_data(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    before = window.cached.cache.stats()["misses"]
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    qapp.processEvents()
    after_first = window.cached.cache.stats()["misses"]
    window._render_multi_panes()
    after_second = window.cached.cache.stats()["misses"]
    assert after_second == after_first
    assert after_first - before <= 1
    window.close()


@pytest.mark.skipif(not BIG_FILE.exists(), reason="Real pane fixture unavailable")
def test_point_marks_sync_across_panes(qapp, tmp_path):
    window = _window(tmp_path, qapp)
    window.pane_layout_combo.setCurrentText(TWO_SIDE)
    window._activate_pane(2)
    window.transform_combo.setCurrentText("Phase")
    window._render_multi_panes()
    window._activate_pane(1)
    first = window._pane_states[1].mark_managers[0]
    second = window._pane_states[2].mark_managers[0]
    mark = first.add_at_trace_position(100)
    window.sync_point_marks_checkbox.setChecked(True)
    assert [m.sample_index for m in second.marks()] == [mark.sample_index]
    assert second.marks()[0].y != mark.y
    window._move_mark(0, mark.number, first.marks()[0].x, first.marks()[0].y)
    first.move_to_trace_position(mark.number, 150)
    window._sync_point_marks(0)
    assert second.marks()[0].sample_index == first.marks()[0].sample_index
    first.delete(mark.number)
    window._sync_point_marks(0)
    assert second.marks() == []
    window.sync_point_marks_checkbox.setChecked(False)
    first.add_at_trace_position(10)
    window._sync_point_marks(0)
    assert second.marks() == []
    window.close()
