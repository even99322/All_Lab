import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
DATA = Path(__file__).resolve().parents[2] / "Data" / "tset"
FILES = [DATA / "0828 X1 Flux-dep.hdf5", DATA / "0828 4~6GHz BG.hdf5"]


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.skipif(not all(f.exists() for f in FILES), reason="project sample data missing")
def test_two_files_overlay_difference_and_stacked(qapp):
    from app.gui.compare_window import CompareWindow
    w = CompareWindow()
    assert w.open_path(str(FILES[0])) and w.open_path(str(FILES[1]))
    assert len(w.files) == 2
    w.rows[1].file_combo.setCurrentIndex(1)
    for view in ("overlay", "stacked", "difference", "ratio"):
        w.view_combo.setCurrentIndex(w.view_combo.findData(view))
        w.redraw_now()
    for xm in ("native", "overlap", "index", "fixed_step"):
        w.x_mode_combo.setCurrentIndex(w.x_mode_combo.findData(xm))
        w.redraw_now()
    w.close()


@pytest.mark.skipif(not FILES[0].exists(), reason="project sample data missing")
def test_one_file_many_quantities_with_two_y_axes(qapp):
    from app.gui.compare_window import CompareWindow
    w = CompareWindow()
    w.open_path(str(FILES[0]))
    while len(w.rows) < 3:
        w.add_row()
    names = [w.rows[0].channel_combo.itemText(i) for i in range(w.rows[0].channel_combo.count())]
    vec = [n for n in names if w.rows[0].experiment.channels[n].is_vector]
    if not vec:
        pytest.skip("no vector channel")
    for i, r in enumerate(w.rows):
        r.channel_combo.setCurrentText(vec[0])
    for r, q in zip(w.rows, ("magnitude", "phase_deg", "real")):
        r.transform_combo.setCurrentText(q)
    w.redraw_now()
    assert w.graph.ci.items  # a plot was created
    w.y_mode_combo.setCurrentIndex(w.y_mode_combo.findData("minmax"))
    w.redraw_now()
    w.close()


def test_main_window_has_compare_entry(qapp):
    from app.gui.main_window import MainWindow
    m = MainWindow()
    assert m.compare_action.isEnabled()
    m._open_compare_window()
    assert m._compare_window is not None
    m._compare_window.close()
    m.close()
    m.deleteLater()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def test_compare_plot_follows_scientific_plot_appearance(qapp):
    from PySide6.QtGui import QColor
    from app.gui.compare_window import CompareWindow
    from app.theme import DARK_PLOT, WHITE_PLOT
    w = CompareWindow()
    w.show()
    qapp.processEvents()
    for colors in (DARK_PLOT, WHITE_PLOT):
        w.graph.apply_scientific_plot_appearance(colors)
        assert w.graph.backgroundBrush().color() == QColor(colors.plot_background)
    w.close()


def test_glass_recaptures_after_theme_change(qapp):
    from PySide6.QtWidgets import QMainWindow
    from app.gui.glass import GlassToolBar
    from app.theme import current_theme_colors
    win = QMainWindow()
    bar = GlassToolBar("t", win)
    win.addToolBar(bar)
    win.show()
    qapp.processEvents()
    bar.apply_lablog_theme(current_theme_colors())
    assert bar._glass_followup.isActive()
    win.close()


def test_legend_text_is_visible_on_dark_plot(qapp):
    import numpy as np
    from app.gui.compare_window import _ComparePlots
    from app.theme import DARK_PLOT
    graph = _ComparePlots()
    plot = graph.addPlot()
    legend = plot.addLegend()
    plot.plot(np.arange(3), np.arange(3), name="abc")
    graph.apply_scientific_plot_appearance(DARK_PLOT)
    html = legend.items[0][1].item.toHtml().lower()
    assert "color:" + str(DARK_PLOT.text).lower() in html


def _synthetic_file(tmp_path):
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin

    f = np.linspace(4.9e9, 5.1e9, 2001)
    cur = np.linspace(0, 10, 21)
    z = 1 - 0.8 / (1 + 2j * (f[None, :] - (5.0e9 + 2e6 * cur[:, None])) / 3e6)
    sweep = Sweep("synthetic compare", [Axis("Current", "mA", cur)], [Chan("VNA - S21", "", z, "VNA", "Frequency", "Hz", f)])
    return write_labber_builtin(sweep, tmp_path / "compare.hdf5")


def _wait(qapp, window, seconds=10.0):
    import time

    end = time.monotonic() + seconds
    while (window._pending or window._loading) and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()


def test_background_read_reads_each_channel_once_and_newest_request_wins(qapp, tmp_path):
    """v1.0.11: reads run off the GUI thread through a cache; a burst of changes draws once."""
    from app.gui.compare_window import CompareWindow

    w = CompareWindow()
    assert w.open_path(str(_synthetic_file(tmp_path)))
    _wait(qapp, w)
    assert w.graph.ci.items and not w._loading
    cached = w.cached_experiment(w.rows[0].file_combo.currentData())
    reads = []
    original = cached.experiment.get_full_nd_array
    cached.experiment.get_full_nd_array = lambda *a, **k: reads.append(a) or original(*a, **k)
    row = w.rows[0]
    for index in range(row.x_combo.count()):                 # X axis changes: no new file reads
        row.x_combo.setCurrentIndex(index)
        w.redraw_now()
    for spin in row.dim_spins.values():
        for value in (1, 2, 3):
            spin.setValue(value)
    generation = w._generation
    for _ in range(20):                                     # a burst of 20 changes ...
        w.schedule_plot()
    _wait(qapp, w)
    assert w._generation == generation + 1                  # ... gives one background read
    assert reads == []                                      # all served from the cache
    w.close()


def test_read_errors_become_notes_and_close_waits_for_the_read(qapp, tmp_path):
    from app.gui.compare_window import CompareWindow

    w = CompareWindow()
    w.open_path(str(_synthetic_file(tmp_path)))
    _wait(qapp, w)
    cached = w.cached_experiment(w.rows[0].file_combo.currentData())
    cached.cache.clear()
    cached.experiment.get_full_nd_array = lambda *a, **k: (_ for _ in ()).throw(ValueError("broken read"))
    w.schedule_plot()
    _wait(qapp, w)
    assert "broken read" in w.note_label.text()
    w.schedule_plot()
    w._redraw()                                             # a read is running when the window closes
    w.close()
    assert w._pool.activeThreadCount() == 0


def test_reopening_compare_right_after_closing_gives_a_new_window(qapp):
    from PySide6.QtCore import QCoreApplication, QEvent

    from app.gui.main_window import MainWindow

    m = MainWindow()
    m._open_compare_window()
    first = m._compare_window
    first.close()                                           # deleteLater has not run yet
    m._open_compare_window()
    assert m._compare_window is not first and m._compare_window.isVisible()
    m._compare_window.close()
    m.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def _resonance_file(tmp_path, name, shift=0.0, phase=0.0):
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin

    f = 4.9e9 + np.arange(1501) * 2e5
    current = np.arange(40, dtype=float)
    centers = np.linspace(4.95e9, 5.10e9, 40) + shift
    z = (1 - .6 / (1 + 1j * (f[None, :] - centers[:, None]) / 3e6)) * np.exp(1j * np.deg2rad(phase))
    sweep = Sweep(name, [Axis("Current", "mA", current)], [Chan("VNA - S21", "", z, "VNA", "Frequency", "Hz", f)])
    return write_labber_builtin(sweep, tmp_path / f"{name}.hdf5")


def test_reference_complex_ratio_and_resonance_alignment(qapp, tmp_path):
    """v1.0.11: comparisons are against a chosen reference; complex ratio; X aligned on each dip."""
    from app.gui.compare_window import CompareWindow

    w = CompareWindow()
    assert w.open_path(str(_resonance_file(tmp_path, "a"))) and w.open_path(str(_resonance_file(tmp_path, "b", 3e5, 12)))
    w.add_row()
    for row, file_index in zip(w.rows, (0, 1, 1)):
        row.file_combo.setCurrentIndex(file_index)
        row.transform_combo.setCurrentText("magnitude_db")
    w.rows[2].dim_spins["Current"].setValue(5)
    assert w.reference_combo.count() == 3
    w.view_combo.setCurrentIndex(w.view_combo.findData("complex_ratio"))
    assert w._options_form.isRowVisible(w.reference_combo)
    w.x_mode_combo.setCurrentIndex(w.x_mode_combo.findData("resonance"))
    w.redraw_now()
    plots = [item for item in w.graph.ci.items if hasattr(item, "listDataItems")]
    assert len(plots) == 2 and len(plots[0].listDataItems()) == 2      # |R| and phase, one curve per other trace
    phase = plots[1].listDataItems()[0].getData()[1]                      # same trace index, aligned on the dip
    assert np.nanmax(np.abs(phase - 12.0)) < 1.0
    w.reference_combo.setCurrentIndex(1)
    w.view_combo.setCurrentIndex(w.view_combo.findData("difference"))
    w.redraw_now()
    assert len([i for i in w.graph.ci.items if hasattr(i, "listDataItems")][0].listDataItems()) == 2
    w.view_combo.setCurrentIndex(w.view_combo.findData("overlay"))
    assert not w._options_form.isRowVisible(w.reference_combo)           # only shown where it is used
    w.close()


def test_resonance_matched_tab_analyzes_and_exports(qapp, tmp_path, monkeypatch):
    import time

    from PySide6.QtWidgets import QFileDialog

    from app.gui.compare_window import CompareWindow

    w = CompareWindow()
    w.open_path(str(_resonance_file(tmp_path, "first")))
    w.open_path(str(_resonance_file(tmp_path, "second", 3e5, 12)))
    panel = w.resonance
    assert panel.reference_combo.count() == 2 and panel.others_list.count() == 1
    assert panel.channel_combo.currentText() == "VNA - S21"
    panel.window_spin.setValue(5.0)
    panel.f0_step.setValue(2.0)

    def wait():
        end = time.monotonic() + 60
        while not panel.run_button.isEnabled() and time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.01)
        qapp.processEvents()

    panel.analyze()
    wait()
    assert len(panel.results) == 1, panel.summary.text()
    zero = len(panel.results[0]["result"]["detuning"]) // 2
    centre = panel.results[0]["result"]["phase"][zero]
    assert np.nanmax(np.abs(centre - 12.0)) < 0.5 and "pass the screen" in panel.summary.text()
    entry = panel.results[0]
    assert entry["breakdown"]["delay_estimated"] and abs(entry["breakdown"]["offset_deg"] - 12.0) < 0.5
    assert [label for label, _p in entry["parameters"]] == ["first.hdf5", "second.hdf5"]
    f0 = entry["parameters"][1][1]["f0_hz"] - entry["parameters"][0][1]["f0_hz"]
    assert np.nanmedian(f0) == pytest.approx(3e5, abs=3e4)               # the second file's dips are 0.3 MHz up
    for index in range(panel.view_combo.count()):
        panel.view_combo.setCurrentIndex(index)                          # every view draws
        assert panel.graph.ci.items
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path / "out"))
    (tmp_path / "out").mkdir()
    panel.export()
    wait()
    assert (tmp_path / "out" / "phase_1_difference_by_frequency.csv").is_file(), panel.summary.text()
    assert (tmp_path / "out" / "phase_1_difference_frequency_matched.hdf5").is_file()
    w.close()
