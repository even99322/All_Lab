"""Display the shared EP scaling plots in the analysis workspace."""

from app.theme import get_theme_manager

from ..core.ep_scaling_plot import draw_diagnostic
from .plots import _CanvasWidget


class EPScalingPlot(_CanvasWidget):
    def __init__(self, parent=None):
        super().__init__((8, 5), parent)
        self.fig.set_layout_engine("constrained")
        manager = get_theme_manager()
        if manager is not None:
            self.apply_scientific_plot_appearance(manager.plot_colors)
            manager.scientific_plot_appearance_changed.connect(self._appearance_changed)

    def _appearance_changed(self, _appearance):
        self.apply_scientific_plot_appearance(get_theme_manager().plot_colors)

    def draw_diagnostics(self, trace, result, mode, show_all, show_residual, rotate):
        draw_diagnostic(self.fig, trace, result, mode, show_all, show_residual, rotate)
        self.toolbar.update()
        self.apply_scientific_plot_appearance(self._plot_colors)
