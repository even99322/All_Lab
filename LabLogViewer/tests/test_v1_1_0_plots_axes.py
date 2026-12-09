"""v1.1.0: report figures on white, plot tool rows one row high, X axis back from IQ (synthetic data only)."""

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


def test_report_figures_are_white_and_screen_colours_come_back(qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from matplotlib.figure import Figure

    import app.theme as theme
    from app.analysis.yig_fitting.cpaep.report import white_figures

    dark = theme.DARK_PLOT if hasattr(theme, "DARK_PLOT") else None
    if dark is None:
        pytest.skip("no dark plot colours")
    monkeypatch.setattr(theme, "_DEFAULT_MANAGER", SimpleNamespace(plot_colors=dark))
    figure = Figure()
    figure.add_subplot().plot([0, 1], [0, 1])
    theme._theme_matplotlib_figure(SimpleNamespace(figure=figure), dark)      # as shown in a dark theme
    with white_figures([figure]):
        figure.savefig(tmp_path / "f.png")
        assert figure.get_facecolor()[:3] == (1.0, 1.0, 1.0)
    from PIL import Image

    assert Image.open(tmp_path / "f.png").convert("RGB").getpixel((2, 2)) == (255, 255, 255)
    assert figure.get_facecolor()[:3] != (1.0, 1.0, 1.0)                      # back to the screen colours


def test_plot_tool_row_stays_one_row_high(qapp):
    from PySide6.QtWidgets import QWidget, QVBoxLayout

    from app.analysis.topic.ui import Canvas

    host = QWidget()
    layout = QVBoxLayout(host)
    canvas = Canvas()
    layout.addWidget(canvas)
    host.resize(900, 700)
    host.show()
    qapp.processEvents()
    assert canvas.tool_row.height() <= 48
    assert canvas.canvas.height() >= canvas.height() - 60                     # the plot takes the rest
    host.close()


def _viewer(tmp_path):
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
    window.open_file(str(path))
    for _ in range(50):
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        time.sleep(0.01)
    return window


@pytest.mark.parametrize("before", ["Frequency", "Current"])
def test_x_axis_returns_after_iq_chosen_by_hand(qapp, tmp_path, before):
    window = _viewer(tmp_path)
    try:
        window.x_combo.setCurrentText(before)
        window.x_combo.setCurrentText("Real")                 # IQ by hand: X = Real, Y = Imaginary
        window.y_combo.setCurrentText("Imaginary")
        assert window._is_iq_plot()
        for name in ("Magnitude", "Phase", "Real", "Imaginary"):
            window.transform_combo.setCurrentIndex(window.transform_combo.findText(name))
            assert window.x_combo.currentText() == before, name
            assert not window._is_iq_plot()
        window.transform_combo.setCurrentIndex(window.transform_combo.findText("IQ Transform"))
        assert window._is_iq_plot()
        window.transform_combo.setCurrentIndex(window.transform_combo.findText("Magnitude"))
        assert window.x_combo.currentText() == before
    finally:
        window.close()
