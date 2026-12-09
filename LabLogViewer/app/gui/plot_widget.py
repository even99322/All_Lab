"""
app/gui/plot_widget.py — Phase 5A

Basic 1D plot widget wrapping pyqtgraph (spec §X.A). Takes already-
computed numpy arrays (x, y) plus axis labels — knows nothing about
Experiment/ChannelManager/HDF5 at all, so it stays reusable for the
2D/heatmap plot widget added in a later phase.
"""

from __future__ import annotations

from contextlib import contextmanager
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QVBoxLayout, QWidget

from app.palette import TRACE_DEFAULT
from app.core.trace_overlay import SEQUENTIAL, build_trace_styles, readable_on
from app.theme import WHITE_PLOT

pg.setConfigOptions(antialias=True, background="w", foreground="k")


class _TraceViewBox(pg.ViewBox):
    view_all_fitted = Signal(object)
    synced_auto_x_range: tuple[float, float] | None = None

    def autoRange(self, padding=None, items=None, item=None):
        if padding is not None or items is not None or item is not None:
            return super().autoRange(padding=padding, items=items, item=item)
        self.synced_auto_x_range = None
        self.setAutoPan(x=False, y=False)
        self.setAutoVisible(x=False, y=False)
        self.enableAutoRange()
        self.updateAutoRange()
        self.view_all_fitted.emit(self)

    def set_synced_auto_x_range(self, low: float, high: float) -> None:
        self.synced_auto_x_range = (low, high)
        self.setAutoPan(x=False)
        self.setRange(xRange=(low, high), padding=0, disableAutoRange=False)

    def childrenBounds(self, frac=None, orthoRange=(None, None), items=None):
        bounds = super().childrenBounds(frac=frac, orthoRange=orthoRange, items=items)
        if self.synced_auto_x_range is not None and items is None:
            bounds[0] = list(self.synced_auto_x_range)
        return bounds

    def suggestPadding(self, axis):
        if axis == self.XAxis and self.synced_auto_x_range is not None:
            return 0.0
        return super().suggestPadding(axis)


class Plot1DWidget(QWidget):
    def __init__(self, parent=None, *, auto_fit_traces: bool = False):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.plot_widget = pg.PlotWidget(viewBox=_TraceViewBox() if auto_fit_traces else None)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.legend = self.plot_widget.addLegend(offset=(8, 8))
        self.legend.hide()
        layout.addWidget(self.plot_widget)

        self._curve = None
        self._curves: dict[int, pg.PlotDataItem] = {}
        self._data_point_items: dict[int, pg.ScatterPlotItem] = {}
        self._curve_widths: dict[int, float] = {}
        self._line_factor = 1.0          # lines get thinner when dense data points are shown (Auto)
        self._trace_data: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self._trace_colors: dict[int, QColor] = {}
        self._active_trace: int | None = None
        self._color_mode = SEQUENTIAL
        self._show_data_points = False
        self._point_size_mode = "Auto"
        self._manual_point_size = 4.0
        self._plot_colors = WHITE_PLOT
        self.plot_widget.getPlotItem().getViewBox().sigRangeChanged.connect(
            lambda *_args: self.refresh_data_points()
        )
        # 1.0.1: the axes keep a cached picture of themselves; a trace switch that does not change an axis no longer
        # redraws its tick labels (the slow part of a redraw on Windows)
        from PySide6.QtWidgets import QGraphicsItem

        for name in ("left", "bottom", "right", "top"):
            axis = self.plot_widget.getPlotItem().getAxis(name)
            if axis is not None:
                axis.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)

    def plot(self, x: np.ndarray, y: np.ndarray, *, x_label: str = "", y_label: str = "",
             title: str = "", name: str = "") -> None:
        self.plot_traces(
            {0: (x, y)}, active_trace=0, x_label=x_label, y_label=y_label,
            title=title, trace_labels={0: name}, auto_range=True,
        )

    def plot_traces(
        self,
        traces: dict[int, tuple[np.ndarray, np.ndarray]],
        *,
        active_trace: int | None,
        x_label: str = "",
        y_label: str = "",
        title: str = "",
        trace_labels: dict[int, str] | None = None,
        color_mode: str = SEQUENTIAL,
        auto_range: bool = False,
    ) -> tuple[int, ...]:
        """Render valid traces while reusing each trace's PlotDataItem."""
        view = self.plot_widget.getViewBox()
        if isinstance(view, _TraceViewBox):
            view.synced_auto_x_range = None
        ordered = tuple(traces)
        styles = build_trace_styles(ordered, active_trace, color_mode)
        valid: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        for trace, (x_values, y_values) in traces.items():
            x = np.asarray(x_values, dtype=float).reshape(-1)
            y = np.asarray(y_values, dtype=float).reshape(-1)
            if x.size != y.size:
                continue
            finite = np.isfinite(x) & np.isfinite(y)
            x, y = x[finite], y[finite]
            if not x.size:
                continue
            valid[trace] = (x, y)

        spare = [self._curves.pop(trace) for trace in tuple(self._curves) if trace not in valid]
        for trace in valid:                     # 1.0.1: switching traces reuses the curve (no remove / add)
            if trace not in self._curves and spare:
                self._curves[trace] = spare.pop()
        for curve in spare:
            self.plot_widget.removeItem(curve)
        for trace in tuple(self._data_point_items):
            if trace not in valid:
                self.plot_widget.removeItem(self._data_point_items.pop(trace))

        for trace, (x, y) in valid.items():
            curve = self._curves.get(trace)
            if curve is None:
                curve = pg.PlotDataItem()
                curve.setClipToView(True)
                curve.setDownsampling(auto=True, method="peak")
                self.plot_widget.addItem(curve)
                self._curves[trace] = curve
            style = styles[trace]
            color = QColor(*readable_on(style.color, self._plot_colors.plot_background))
            color.setAlphaF(style.opacity)
            self._trace_colors[trace] = color
            curve.setData(x, y)
            self._curve_widths[trace] = style.width
            curve.setPen(pg.mkPen(color=color, width=style.width * self._line_factor))
            curve.setZValue(style.z)

        self._trace_data = valid
        self._active_trace = active_trace
        self._color_mode = color_mode
        self._curve = self._curves.get(active_trace)
        if self._curve is None and valid:
            self._curve = self._curves[next(iter(valid))]

        self._update_legend(tuple(valid), active_trace, trace_labels or {})
        item = self.plot_widget.getPlotItem()        # 1.0.1: unchanged labels are not set again (axis redraw)
        if getattr(item.getAxis("bottom"), "labelText", None) != x_label:
            self.plot_widget.setLabel("bottom", x_label)
        if getattr(item.getAxis("left"), "labelText", None) != y_label:
            self.plot_widget.setLabel("left", y_label)
        if getattr(getattr(item, "titleLabel", None), "text", None) != title:
            self.plot_widget.setTitle(title, color=self._plot_colors.text)   # readable on any plot background
        if auto_range:
            self.plot_widget.autoRange()
        self.refresh_data_points()
        return tuple(valid)

    def restore_trace_ranges(self, x_range, y_range) -> None:
        """Restore locked axes and fit the rest to the current traces."""
        view = self.plot_widget.getViewBox()
        if x_range is not None or y_range is not None:
            view.setRange(xRange=x_range, yRange=y_range, padding=0)
        x_auto, y_auto = map(bool, view.autoRangeEnabled())
        if x_auto != (x_range is None) or y_auto != (y_range is None):
            view.enableAutoRange(x=x_range is None, y=y_range is None)
        view.updateAutoRange()

    def set_data_points(self, visible: bool, size_mode: str = "Auto", manual_size: float = 4.0) -> None:
        """Configure real-sample point rendering without changing curve data."""
        self._show_data_points = bool(visible)
        self._point_size_mode = "Manual" if size_mode == "Manual" else "Auto"
        self._manual_point_size = max(1.0, min(float(manual_size), 12.0))
        self.refresh_data_points()

    # 2026-12-05: Auto sizes points from their spacing on screen, so every sample shows without zooming in.
    AUTO_MIN, AUTO_MAX = 3.0, 7.0

    @classmethod
    def _auto_point_size(cls, spacing_px: float) -> float:
        """Diameter for samples ``spacing_px`` apart on screen: 3/4 of the gap, between 3 and 7 px."""
        return float(min(cls.AUTO_MAX, max(cls.AUTO_MIN, 0.75 * spacing_px)))

    @staticmethod
    def _auto_line_factor(spacing_px: float) -> float:
        """Lines thin out as points get dense, so the points stay visible on the line."""
        if spacing_px >= 12:
            return 1.0
        return float(max(0.4, spacing_px / 12))

    def _plot_width_px(self) -> float:
        view = self.plot_widget.getPlotItem().getViewBox()
        return float(max(view.width(), self.plot_widget.width() * 0.8, 1.0))

    def _visible_sample_positions(self, x: np.ndarray) -> np.ndarray:
        if not x.size:
            return np.array([], dtype=int)
        low, high = sorted(self.plot_widget.getPlotItem().getViewBox().viewRange()[0])
        return np.flatnonzero((x >= low) & (x <= high))

    def _visible_point_indices(self, x: np.ndarray) -> np.ndarray:
        positions = self._visible_sample_positions(x)
        if not positions.size:
            return positions
        # Every sample while they are at least ~1 px apart; denser than that they merge anyway, so keep the
        # screen responsive with about one real sample per pixel.
        budget = max(80, int(self._plot_width_px()))
        stride = max(1, int(np.ceil(positions.size / budget)))
        selected = positions[::stride]
        if selected[-1] != positions[-1]:
            selected = np.append(selected, positions[-1])
        return selected

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if self._show_data_points and self._point_size_mode != "Manual":
            self.refresh_data_points()                 # the spacing on screen changed

    def _apply_line_factor(self, factor: float) -> None:
        if abs(factor - self._line_factor) < 0.02:
            return
        self._line_factor = factor
        for trace, curve in self._curves.items():
            width = self._curve_widths.get(trace)
            color = self._trace_colors.get(trace)
            if width is not None and color is not None:
                curve.setPen(pg.mkPen(color=color, width=width * factor))

    def refresh_data_points(self) -> None:
        """Update only scatter items from cached displayed arrays; no I/O."""
        if not self._show_data_points:
            for item in self._data_point_items.values():
                item.hide()
            self._apply_line_factor(1.0)
            return
        width_px = self._plot_width_px()
        densest = 0.0
        for trace, (x, y) in self._trace_data.items():
            indices = self._visible_point_indices(x)
            item = self._data_point_items.get(trace)
            if item is None:
                item = pg.ScatterPlotItem(symbol="o", pen=None)
                self.plot_widget.addItem(item, ignoreBounds=True)
                self._data_point_items[trace] = item
            color = self._trace_colors.get(trace, QColor(TRACE_DEFAULT))
            visible_count = self._visible_sample_positions(x).size
            spacing = width_px / max(visible_count - 1, 1)
            densest = max(densest, 1.0 / max(spacing, 1e-9))
            size = (self._manual_point_size if self._point_size_mode == "Manual"
                    else self._auto_point_size(spacing))
            item.setData(x=x[indices], y=y[indices], size=size, brush=pg.mkBrush(color))
            item.setZValue(30)
            item.show()
        auto = self._point_size_mode != "Manual" and densest > 0
        self._apply_line_factor(self._auto_line_factor(1.0 / densest) if auto else 1.0)

    def update_active_trace(self, active_trace: int | None) -> None:
        """Move emphasis without replacing or reloading any curve data."""
        if not self._trace_data:
            return
        styles = build_trace_styles(tuple(self._trace_data), active_trace, self._color_mode)
        for trace, curve in self._curves.items():
            if trace not in styles:
                continue
            style = styles[trace]
            color = QColor(*readable_on(style.color, self._plot_colors.plot_background))
            color.setAlphaF(style.opacity)
            self._trace_colors[trace] = color
            self._curve_widths[trace] = style.width
            curve.setPen(pg.mkPen(color=color, width=style.width * self._line_factor))
            curve.setZValue(style.z)
        self._active_trace = active_trace
        self._curve = self._curves.get(active_trace, self._curve)
        self.refresh_data_points()

    def _update_legend(
        self, traces: tuple[int, ...], active_trace: int | None, labels: dict[int, str]
    ) -> None:
        self.legend.clear()
        if len(traces) <= 1:
            self.legend.hide()
            return
        self.legend.show()
        if len(traces) <= 8:
            for trace in traces:
                label = labels.get(trace) or f"Trace {trace + 1}"
                if trace == active_trace:
                    label += " (Active)"
                self.legend.addItem(self._curves[trace], label)
            return
        first, last = traces[0] + 1, traces[-1] + 1
        active = f"Trace {active_trace + 1}" if active_trace is not None else "None"
        representative = self._curves.get(active_trace, self._curves[traces[0]])
        self.legend.addItem(
            representative,
            f"{len(traces)} traces · {first}–{last} · Active: {active}",
        )

    def clear(self) -> None:
        for curve in tuple(self._curves.values()):
            self.plot_widget.removeItem(curve)
        self._curves.clear()
        for item in tuple(self._data_point_items.values()):
            self.plot_widget.removeItem(item)
        self._data_point_items.clear()
        self._trace_data.clear()
        self._trace_colors.clear()
        self._curve = None
        self.legend.clear()
        self.legend.hide()
        self.plot_widget.setTitle("")

    def apply_scientific_plot_appearance(self, colors) -> None:
        """Restyle scientific plot chrome without changing the plotted data."""
        self._plot_colors = colors
        self.plot_widget.setBackground(colors.plot_background)
        plot_item = self.plot_widget.getPlotItem()
        for axis in plot_item.axes.values():
            axis_item = axis["item"]
            axis_item.setPen(colors.secondary)
            axis_item.setTextPen(colors.text)
            label = getattr(axis_item, "label", None)
            if label is not None and hasattr(label, "setColor"):
                label.setColor(colors.text)
        set_legend_color = getattr(self.legend, "setLabelTextColor", None)
        if callable(set_legend_color):
            set_legend_color(colors.text)
        title = getattr(plot_item, "titleLabel", None)
        if title is not None and hasattr(title, "setAttr"):
            title.setAttr("color", colors.text)
            if getattr(title, "text", ""):
                title.setText(title.text, color=colors.text)      # recolour the title already shown
        for axis_name in ("bottom", "left", "top", "right"):
            axis_item = plot_item.getAxis(axis_name)
            if axis_item is not None:
                axis_item.setGrid(75)
        if self._trace_data and self._curves:
            self.update_active_trace(self._active_trace)    # trace pens stay readable on the new background
        self.plot_widget.update()

    @contextmanager
    def temporary_scientific_plot_appearance(self, colors):
        previous = self._plot_colors
        self.apply_scientific_plot_appearance(colors)
        try:
            yield
        finally:
            self.apply_scientific_plot_appearance(previous)
