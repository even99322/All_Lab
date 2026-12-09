"""v1.1.0: a matplotlib canvas themed directly (the EP / Topic Analysis result tabs) is redrawn on a
theme change, so the screen does not keep the previous colours (bug 2026-12-07: Solara switched from
night to day while EP results were open; the plots stayed on the night colour)."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from app.palette import PLOT_WHITE as WHITE_PLOT
from app.theme import ScientificPlotColors, _theme_matplotlib_figure

NIGHT = ScientificPlotColors(background="#11182B", panel="#11182B", text="#E0E0E0",
                             secondary="#A0A0A0", border="#404040")


def _pixel(canvas):
    return "#%02x%02x%02x" % tuple(np.asarray(canvas.buffer_rgba())[2, 2][:3])


def test_raw_canvas_is_redrawn_and_suptitle_follows_text():
    app = QApplication.instance() or QApplication([])
    figure = Figure(figsize=(3, 2))
    figure.subplots().plot([0, 1], [0, 1])
    figure.suptitle("Quartic test")
    canvas = FigureCanvasQTAgg(figure)
    canvas.resize(300, 200)
    canvas.show()
    _theme_matplotlib_figure(canvas, NIGHT)
    for _ in range(5):
        app.processEvents()
    assert _pixel(canvas) == "#11182b"
    _theme_matplotlib_figure(canvas, WHITE_PLOT)      # no Show event, no resize: only the theme changes
    for _ in range(5):
        app.processEvents()
    assert _pixel(canvas) == WHITE_PLOT.background.lower()
    assert figure._suptitle.get_color() == WHITE_PLOT.text
    canvas.close()
