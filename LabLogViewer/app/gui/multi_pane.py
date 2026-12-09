"""Session-only Multi-Pane canvases and independent visualization state."""

from __future__ import annotations

from app.palette import PANE

from dataclasses import dataclass, field

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QPushButton, QStackedWidget, QVBoxLayout

from app.core.mark_model import MarkManager
from app.core.plot_config import PlotConfig
from app.gui.mark_overlay import MarkOverlay
from app.gui.plot_2d_widget import DEFAULT_COLORMAP, Plot2DWidget
from app.gui.plot_widget import Plot1DWidget


ONE_PANE = "1 Pane"
TWO_SIDE = "2 Panes · Side by Side"
TWO_STACKED = "2 Panes · Stacked"
THREE_PANES = "3 Panes"
FOUR_PANES = "4 Panes · 2 × 2"
PANE_LAYOUTS = (ONE_PANE, TWO_SIDE, TWO_STACKED, THREE_PANES, FOUR_PANES)


@dataclass
class PaneState:
    pane_id: int
    plot_mode: int = 0
    x_axis: dict | None = None
    y_axis: dict | None = None
    transform_name: str = "Magnitude"
    db: bool = False
    unwrap: bool = False
    show_data_points: bool = False
    point_size_mode: str = "Auto"
    manual_point_size: float = 4.0
    trace_index: int = 0
    z_name: str = ""
    grid_x_name: str = ""
    grid_y_name: str = ""
    grid_transform: str = "magnitude_db"
    colormap: str = DEFAULT_COLORMAP
    auto_color: bool = True
    color_min: float = 0.0
    color_max: float = 1.0
    x_range: tuple[float, float] | None = None
    y_range: tuple[float, float] | None = None
    x_formula: str = ""
    y_formula: str = ""
    formula_enabled: bool = False
    config: PlotConfig = field(default_factory=PlotConfig)
    fixed_indices: dict = field(default_factory=dict)
    mark_managers: dict[int, MarkManager] = field(
        default_factory=lambda: {0: MarkManager(), 1: MarkManager()}
    )


class PaneFrame(QFrame):
    """One lightweight plot surface with stable session identity."""

    activated = Signal(int)
    view_range_changed = Signal(int, object, object)
    hover_moved = Signal(int, float, float, float)

    def __init__(self, pane_id: int, parent=None):
        super().__init__(parent)
        self.pane_id = int(pane_id)
        self.setObjectName(f"paneFrame{self.pane_id}")
        # Splitter layouts deliberately permit temporarily tiny panes; users
        # can drag a neighbour large for close inspection without a hard grid.
        self.setMinimumSize(1, 1)
        layout = QVBoxLayout(self)
        self._frame_layout = layout
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self.header = QPushButton(f"Pane {self.pane_id}")
        self.header.setFlat(True)
        self.header.setMaximumHeight(24)
        self.header.clicked.connect(lambda: self.activated.emit(self.pane_id))
        layout.addWidget(self.header)
        self.stack = QStackedWidget()
        self.plot_1d = Plot1DWidget(auto_fit_traces=True)
        self.plot_2d = Plot2DWidget()
        self.stack.addWidget(self.plot_1d)
        self.stack.addWidget(self.plot_2d)
        layout.addWidget(self.stack, 1)
        self.mark_overlays = {
            0: MarkOverlay(self.plot_1d.plot_widget.getPlotItem(), self.plot_1d.plot_widget),
            1: MarkOverlay(self.plot_2d.plot_item, self.plot_2d.graphics_widget),
        }
        self.plot_1d.plot_widget.scene().sigMouseClicked.connect(
            lambda *_: self.activated.emit(self.pane_id)
        )
        self.plot_2d.graphics_widget.scene().sigMouseClicked.connect(
            lambda *_: self.activated.emit(self.pane_id)
        )
        self.plot_2d.hover_moved.connect(
            lambda x, y, z: self.hover_moved.emit(self.pane_id, x, y, z)
        )
        self.plot_1d.plot_widget.getViewBox().sigRangeChanged.connect(
            lambda _view, ranges, changed: self._forward_view_range(0, ranges, changed)
        )
        self.plot_2d.view_box.sigRangeChanged.connect(
            lambda _view, ranges, changed: self._forward_view_range(1, ranges, changed)
        )
        self._active = False
        self.set_active(False)

    def _forward_view_range(self, mode, ranges, changed) -> None:
        if self.stack.currentIndex() == mode:
            self.view_range_changed.emit(self.pane_id, ranges, changed)

    def apply_scientific_plot_appearance(self, colors=None) -> None:
        if colors is not None:
            self._plot_colors = colors
        self.set_active(self._active)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        colors = getattr(self, "_plot_colors", None)
        dark = colors is not None and QColor(colors.plot_background).lightness() < 128
        if colors is None:
            frame_bg = PANE["active_background"] if active else PANE["inactive_background"]
            border = PANE["active_border"] if active else PANE["inactive_border"]
            title = PANE["active_title"] if active else PANE["inactive_title"]
        else:
            frame_bg = colors.panel if active else colors.plot_background
            border = ("#60a5fa" if dark else PANE["active_border"]) if active else colors.border
            title = ("#93c5fd" if dark else PANE["active_title"]) if active else colors.secondary
        self.setStyleSheet(
            "QFrame#paneFrame%d { border: %dpx solid %s; background: %s; }"
            "QPushButton { %scolor: %s; background: transparent; border: none; }"
            % (self.pane_id, 2 if active else 1, border, frame_bg, "font-weight: 600; " if active else "", title)
        )

    def set_mode(self, mode: int) -> None:
        is_2d = int(mode) == 1
        self.stack.setCurrentIndex(1 if is_2d else 0)
        if is_2d:
            self._frame_layout.setContentsMargins(1, 1, 1, 1)
            self._frame_layout.setSpacing(0)
            self.header.setMaximumHeight(22)
        else:
            self._frame_layout.setContentsMargins(3, 3, 3, 3)
            self._frame_layout.setSpacing(2)
            self.header.setMaximumHeight(24)

    def set_title(self, detail: str) -> None:
        self.header.setText(f"Pane {self.pane_id} · {detail}")

    def clear(self) -> None:
        self.plot_1d.clear()
        self.plot_2d.clear()
        for overlay in self.mark_overlays.values():
            overlay.clear()
