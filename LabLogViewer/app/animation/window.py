"""Animation Demo window (v1.1.0): how a signal moves through the sample, as an animation.

Four tabs (docs/animation-demo-plan.md):

* A  Pulse        — worked out from the measurement only (inverse Fourier transform of S21).
* B  Band gap     — Bloch unit-cell model (from Topic Analysis › Band Gap).
* C  EP           — coupled modes (from the EP §5 map fit).
* D  GSE          — giant-atom interference (from Topic Analysis › GSE).

Every picture says what it is based on (a label inside the figure, so exported videos carry it too). The window
lives in the analysis child process, like the fitting and 3D windows; plots on top, the shared play bar and the
settings below. Exported videos and frames are drawn on white by default.
"""

from __future__ import annotations

import csv
import io
import os
import time
from pathlib import Path

import numpy as np
from matplotlib.ticker import MaxNLocator
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSlider, QSpinBox,
    QSplitter, QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget,
)

from app.analysis.yig_fitting.ui.plots import _CanvasWidget

FPS = 30
GSE_NAME = "GSE"                         # the same in both languages
ZEROS, POLES = "zeros", "poles"
WHITE, SCREEN = "white", "screen"        # export background: white, or the plot colours shown on screen         # which matrix of the EP model (data of a combo box, not shown)
SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0)


def language() -> str:
    try:
        from app.localization import get_localization_manager

        return "en" if str(get_localization_manager().language).lower().startswith("en") else "zh"
    except Exception:  # noqa: BLE001 - no localizer (tests, command line)
        return "en"


def L(zh: str, en: str) -> str:  # noqa: N802 - short, used for texts drawn inside figures
    """Text drawn inside a figure (not a widget, so the interface translation does not reach it)."""
    return zh if language() == "zh" else en


def _plot_colors():
    try:
        from app.theme import WHITE_PLOT, get_theme_manager

        manager = get_theme_manager()
        return manager.plot_colors if manager is not None else WHITE_PLOT
    except Exception:  # noqa: BLE001
        from app.theme import WHITE_PLOT

        return WHITE_PLOT


class Canvas(_CanvasWidget):
    """One figure with the analysis tool row (view all, copy, save) and the theme's plot colours."""

    def __init__(self, figsize=(9, 4.2), parent=None):
        super().__init__(figsize, parent, tool_row=True)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def restyle(self) -> None:
        self.apply_scientific_plot_appearance(_plot_colors(), draw=False)

    def apply_scientific_plot_appearance(self, colors, *, draw=True):
        """Also the texts drawn in the plots (labels, titles over the drawings) — marked with ``foreground``."""
        for axis in self.fig.get_axes():
            for text in axis.texts:
                if getattr(text, "_lv_foreground", False):
                    text.set_color(colors.text)
        super().apply_scientific_plot_appearance(colors, draw=draw)


def foreground(text):
    """Mark a text drawn in a plot to follow the plot's text colour (dark on white, light on a dark theme)."""
    text._lv_foreground = True
    return text


def basis_label(figure, text: str, model: bool) -> None:
    """The fixed label in the top-left corner: measured or modelled (exported with the picture)."""
    for artist in list(getattr(figure, "_lv_basis", [])):
        artist.remove()
    colour = "#9a5b00" if model else "#1f6f43"
    label = figure.text(0.008, 0.985, text, ha="left", va="top", fontsize=8.5, color="white",
                        bbox=dict(boxstyle="round,pad=0.3", facecolor=colour, edgecolor="none", alpha=0.92))
    figure._lv_basis = [label]


# -- pages ------------------------------------------------------------------------------------------------------
class AnimationPage(QWidget):
    """One tab: a main plot on top, a side plot and read-out below it, its settings at the bottom."""

    changed = Signal()                     # frames or picture changed (the play bar re-reads frame_count)
    code = ""
    model = True

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window_ = window
        self.frame = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(self.splitter, 1)
        self.missing = QLabel()                        # shown instead of the plots while there is nothing to draw
        self.missing.setObjectName("animationMissing")
        self.missing.setWordWrap(True)
        self.missing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = self.missing.font()
        font.setPointSizeF(font.pointSizeF() * 1.25)
        self.missing.setFont(font)
        self.missing.hide()
        layout.addWidget(self.missing, 1)
        self.main = Canvas((10, 4.4))
        self.splitter.addWidget(self.main)
        lower = QWidget()
        row = QHBoxLayout(lower)
        row.setContentsMargins(0, 0, 0, 0)
        self.side = Canvas((6, 2.6))
        row.addWidget(self.side, 3)
        self.readout = QLabel()
        self.readout.setObjectName("animationReadout")
        self.readout.setWordWrap(True)
        self.readout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.readout.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.readout.setMinimumWidth(240)
        row.addWidget(self.readout, 2)
        self.splitter.addWidget(lower)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.settings = QGroupBox()
        self.form = QFormLayout(self.settings)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

    # what a page provides
    def basis(self) -> str:
        return ""

    def frame_count(self) -> int:
        return 1

    def set_frame(self, index: int) -> None:
        self.frame = int(index)

    def frame_rows(self) -> tuple[list[str], list[list]]:
        """The numbers of the current frame (Export Data)."""
        return [], []

    def figures(self) -> list:
        return [self.main.fig, self.side.fig]

    def show_missing(self, text: str | None) -> None:
        self.missing.setText(text or "")
        self.missing.setVisible(bool(text))
        self.splitter.setVisible(not text)


class PulsePage(AnimationPage):
    """A. Pulse through the sample, from the measured S only.

    v1.1.0 (2026-12-06): the reflected pulse (S11, the input port's reflection) beside the transmitted one, and a
    second trace beside the first ("Compare with trace", e.g. at the EP and away from it), all on one clock.
    """

    code = "A"
    model = False
    MODES = ("Single trace", "Sweep map", "3D surface")
    THROUGH, REFLECTED = "through", "reflected"
    COLOURS = {THROUGH: "#1f77b4", REFLECTED: "#2ca02c"}

    def __init__(self, window, parent=None):
        super().__init__(window, parent)
        self.result = None
        self.results: dict = {}                  # (kind, slot) -> PulseResult; slot 0 = Trace, 1 = compared
        self.dataset = None
        self.reflection_set = None
        self.channel = QComboBox()
        self.reflection = QComboBox()
        self.mode = QComboBox()
        for name in self.MODES:
            self.mode.addItem(name, name)
        self.trace = QSpinBox()
        self.trace.setRange(1, 1)
        self.compare = QCheckBox("Compare with trace")
        self.trace_b = QSpinBox()
        self.trace_b.setRange(1, 1)
        self.trace_b.setEnabled(False)
        compare_row = QWidget()
        compare_line = QHBoxLayout(compare_row)
        compare_line.setContentsMargins(0, 0, 0, 0)
        compare_line.addWidget(self.compare)
        compare_line.addWidget(self.trace_b)
        compare_line.addStretch(1)
        self.center = QDoubleSpinBox()
        self.center.setDecimals(4)
        self.center.setRange(0, 1e4)
        self.center.setSuffix(" GHz")
        self.bandwidth = QDoubleSpinBox()
        self.bandwidth.setDecimals(1)
        self.bandwidth.setRange(0.1, 1e6)
        self.bandwidth.setSuffix(" MHz")
        self.window_kind = QComboBox()
        for kind, text in (("hann", "Hann"), ("kaiser", "Kaiser"), ("none", "None")):
            self.window_kind.addItem(text, kind)
        self.span = QDoubleSpinBox()
        self.span.setDecimals(1)
        self.span.setRange(0, 1e6)
        self.span.setSuffix(" ns")
        self.span.setSpecialValueText("Auto")
        self.form.addRow("Channel", self.channel)
        self.form.addRow("Reflection", self.reflection)
        self.form.addRow("View", self.mode)
        self.form.addRow("Trace", self.trace)
        self.form.addRow("", compare_row)
        self.form.addRow("Pulse centre", self.center)
        self.form.addRow("Pulse bandwidth", self.bandwidth)
        self.form.addRow("Window function", self.window_kind)
        self.form.addRow("Time shown", self.span)
        self._fill_channels()
        self.channel.currentIndexChanged.connect(self._load)
        self.reflection.currentIndexChanged.connect(self._load_reflection)
        for control in (self.center, self.bandwidth, self.span):
            control.editingFinished.connect(self._compute)
        self.window_kind.currentIndexChanged.connect(self._compute)
        self.trace.valueChanged.connect(self._compute)
        self.trace_b.valueChanged.connect(self._compute)
        self.compare.toggled.connect(self.trace_b.setEnabled)
        self.compare.toggled.connect(self._compute)
        self.mode.currentIndexChanged.connect(self._compute)
        self._load()

    # data
    def _complex_channels(self) -> dict:
        from app.analysis.yig_fitting.cpaep.preprocess import frequency_channels

        experiment = self.window_.experiment
        channels = frequency_channels(experiment) if experiment is not None else {}
        return {name: meta for name, meta in channels.items() if meta.complex}

    def _fill_channels(self) -> None:
        for name in self._complex_channels():
            self.channel.addItem(name, name)
        wanted = self.window_.start.get("channel")
        index = self.channel.findData(wanted) if wanted else -1
        if index >= 0:
            self.channel.setCurrentIndex(index)
        self._fill_reflections()

    def _fill_reflections(self) -> None:
        """"None" and every complex channel; the input port's reflection (S_jj of S_ij) is picked by itself."""
        from app.analysis.topic import ports

        channels = self._complex_channels()
        blocked = self.reflection.blockSignals(True)
        self.reflection.clear()
        self.reflection.addItem("None", None)
        for name in channels:
            if name != self.channel.currentData():
                self.reflection.addItem(name, name)
        partner = ports.partners(channels, self.channel.currentData()).get("s11")
        if partner and partner != self.channel.currentData():
            self.reflection.setCurrentIndex(max(0, self.reflection.findData(partner)))
        self.reflection.blockSignals(blocked)

    def _load(self) -> None:
        from app.analysis.yig_fitting.cpaep.preprocess import dataset_from_experiment

        self.dataset = None
        name = self.channel.currentData()
        if not name:
            self.show_missing(L("這份資料沒有以頻率為 X 軸的複數通道（需要相位）。",
                                "This file has no complex channel with frequency on X (a phase is needed)."))
            self._draw_empty()
            return
        try:
            self.dataset = dataset_from_experiment(self.window_.experiment, name)
        except ValueError as error:
            self.show_missing(str(error))
            self._draw_empty()
            return
        self.show_missing(None)
        ds = self.dataset
        for spin, value in ((self.trace, int(self.window_.start.get("entry", 0)) + 1),
                            (self.trace_b, min(ds.n_entries, int(self.window_.start.get("entry", 0)) + 2))):
            spin.blockSignals(True)
            spin.setRange(1, ds.n_entries)
            spin.setValue(min(ds.n_entries, value))
            spin.blockSignals(False)
        for control, value in ((self.center, 0.5 * (ds.frequency_hz[0] + ds.frequency_hz[-1]) / 1e9),
                               (self.bandwidth, 0.5 * (ds.frequency_hz[-1] - ds.frequency_hz[0]) / 1e6)):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        many = ds.n_entries > 1
        for index in (1, 2):
            self.mode.model().item(index).setEnabled(many)
        if not many and self.mode.currentIndex() > 0:
            self.mode.setCurrentIndex(0)
        self.compare.setEnabled(many)
        if not many:
            self.compare.setChecked(False)
        self._fill_reflections()
        self._load_reflection()

    def _load_reflection(self, *_args) -> None:
        from app.analysis.yig_fitting.cpaep.preprocess import dataset_from_experiment

        self.reflection_set = None
        name = self.reflection.currentData()
        if name and self.dataset is not None:
            try:
                candidate = dataset_from_experiment(self.window_.experiment, name)
                if candidate.n_entries == self.dataset.n_entries:     # the same sweep, trace for trace
                    self.reflection_set = candidate
            except ValueError:
                self.reflection_set = None
        self._compute()

    def _compute(self) -> None:
        from .pulse import propagate

        ds = self.dataset
        if ds is None:
            return
        mode = self.mode.currentIndex()
        whole = mode > 0
        slots = [self.trace.value() - 1]
        if not whole and self.compare.isChecked() and self.compare.isEnabled():
            slots.append(self.trace_b.value() - 1)
        sources = [(self.THROUGH, ds)]
        if self.reflection_set is not None and mode < 2:
            sources.append((self.REFLECTED, self.reflection_set))
        self.results = {}
        try:
            for kind, source in sources:
                for slot, entry in enumerate(slots):
                    values = source.values if whole else source.values[:, entry]
                    self.results[(kind, slot)] = propagate(
                        source.frequency_hz, values, center_hz=self.center.value() * 1e9,
                        bandwidth_hz=self.bandwidth.value() * 1e6, window=self.window_kind.currentData())
        except ValueError as error:
            self.result = None
            self.show_missing(str(error))
            self._draw_empty()
            return
        self.result = self.results[(self.THROUGH, 0)]
        self._slots = slots
        self.trace.setEnabled(not whole)
        self._time_range = self._shown_times()
        self.frame = 0
        self._build()
        self.changed.emit()

    def _shown_times(self) -> tuple[float, float]:
        r = self.result
        if self.span.value() > 0:
            return -0.25 * self.span.value(), 0.75 * self.span.value()
        late = []
        for res in self.results.values():
            out = res.output if res.output.ndim == 1 else res.output.max(axis=0)
            loud = np.flatnonzero(out > 0.01)
            late.append(res.t_ns[loud[-1]] if loud.size else float(np.max(res.peak_delay_ns)))
            late.append(float(np.max(res.peak_delay_ns)))
        return -3 * r.resolution_ns, max(late) + 3 * r.resolution_ns

    def _slice(self, res) -> slice:
        lo, hi = self._time_range
        keep = np.flatnonzero((res.t_ns >= lo) & (res.t_ns <= hi))
        return slice(int(keep[0]), int(keep[-1]) + 1) if keep.size > 1 else slice(None)

    @property
    def _time_slice(self) -> slice:                     # the transmitted pulse of the first trace (exports)
        return self._slice(self.result)

    # pictures
    def basis(self) -> str:
        if self.reflection_set is not None:
            return L("量測反推：S21／S11 反傅立葉轉換（未加模型）",
                     "From the measurement: inverse Fourier transform of S21 / S11 (no model)")
        return L("量測反推：S21 反傅立葉轉換（未加模型）", "From the measurement: inverse Fourier transform of S21 (no model)")

    def _draw_empty(self) -> None:
        for canvas in (self.main, self.side):
            canvas.fig.clear()
            canvas.restyle()
            canvas.canvas.draw_idle()
        self.readout.setText("")
        self.result = None
        self.results = {}
        self.changed.emit()

    def frame_count(self) -> int:
        r = self.result
        if r is None:
            return 1
        if r.is_map:
            return int(r.output.shape[0])
        return int(min(self._times().size, 300))

    def _times(self):
        return self.result.t_ns[self._time_slice]

    def _kinds(self) -> list[str]:
        return [k for k in (self.THROUGH, self.REFLECTED) if (k, 0) in self.results]

    def _title(self, kind: str, slot: int) -> str:
        what = L("穿透 " + self.dataset.channel.split(" - ")[-1], "Through " + self.dataset.channel.split(" - ")[-1]) \
            if kind == self.THROUGH else \
            L("反射 " + self.reflection_set.channel.split(" - ")[-1], "Reflected " + self.reflection_set.channel.split(" - ")[-1])
        return f"{what} · Trace {self._slots[slot] + 1}" if len(self._slots) > 1 else what

    def _build(self) -> None:
        fig = self.main.fig
        fig.clear()
        mode = self.mode.currentIndex()
        kinds = self._kinds()
        self._panels = []
        if mode == 0:
            rows, cols = len(kinds), len(self._slots)
            first = None
            for i, kind in enumerate(kinds):
                for j in range(cols):
                    res = self.results[(kind, j)]
                    part = self._slice(res)
                    t = res.t_ns[part]
                    ax = fig.add_subplot(rows, cols, i * cols + j + 1, sharex=first)
                    first = first or ax
                    ax.plot(t, res.incident[part], color="#9aa3ad", lw=1.0, label=L("送入的脈衝", "Pulse sent in"))
                    line, = ax.plot([], [], color=self.COLOURS[kind], lw=1.8,
                                    label=L("穿過樣品後", "After the sample") if kind == self.THROUGH
                                    else L("反射回來", "Reflected"))
                    cursor = ax.axvline(t[0], color="#d62728", lw=1)
                    dot, = ax.plot([], [], "o", color="#d62728", ms=6)
                    ax.set_xlim(t[0], t[-1])
                    ax.set_ylim(0, max(1.0, float(np.max(res.output[part]))) * 1.08)
                    ax.set_title(self._title(kind, j), fontsize=9)
                    if i == rows - 1:
                        ax.set_xlabel(L("時間 (ns)", "Time (ns)"))
                    if j == 0:
                        ax.set_ylabel(L("包絡（送入峰值 = 1）", "Envelope (sent in = 1)"))
                    ax.legend(loc="upper right", fontsize=7)
                    ax.grid(True)
                    self._panels.append((res, part, line, cursor, dot))
        elif mode == 1:
            ds = self.dataset
            sweep = ds.sweep if ds.sweep is not None else np.arange(ds.n_entries, dtype=float)
            self._sweep_lines = []
            for j, kind in enumerate(kinds):
                res = self.results[(kind, 0)]
                part = self._slice(res)
                t = res.t_ns[part]
                image = 20 * np.log10(np.maximum(res.output[:, part], 1e-6))
                ax = fig.add_subplot(1, len(kinds), j + 1)
                mesh = ax.pcolormesh(t, sweep, image, shading="auto", cmap="viridis",
                                     vmin=max(image.max() - 50, image.min()), vmax=image.max())
                fig.colorbar(mesh, ax=ax, label="|y(t)| (dB)")
                ax.plot(res.peak_delay_ns, sweep, color="white", lw=1, ls="--", label=L("峰值延遲", "Peak delay"))
                self._sweep_lines.append(ax.axhline(sweep[0], color="#ff5a5a", lw=1.4))
                ax.set_title(self._title(kind, 0), fontsize=9)
                ax.set_xlabel(L("時間 (ns)", "Time (ns)"))
                if j == 0:
                    ax.set_ylabel(f"{ds.sweep_name or L('掃描', 'Sweep')} ({ds.sweep_unit})" if ds.sweep_unit
                                  else (ds.sweep_name or L("掃描序號", "Sweep entry")))
                ax.legend(loc="upper right", fontsize=8)
        else:
            res = self.result
            ds = self.dataset
            part = self._time_slice
            t = res.t_ns[part]
            sweep = ds.sweep if ds.sweep is not None else np.arange(ds.n_entries, dtype=float)
            image = 20 * np.log10(np.maximum(res.output[:, part], 1e-6))
            ax = fig.add_subplot(111, projection="3d")
            tt, ss = np.meshgrid(t, sweep)
            step = max(1, t.size // 160)
            ax.plot_surface(tt[:, ::step], ss[:, ::step], np.clip(image[:, ::step], image.max() - 50, None),
                            cmap="viridis", linewidth=0, antialiased=False, alpha=0.9)
            self._surface_line, = ax.plot([], [], [], color="#ff5a5a", lw=2)
            ax.set_xlabel(L("時間 (ns)", "Time (ns)"))
            ax.set_ylabel(ds.sweep_name or L("掃描", "Sweep"))
            ax.set_zlabel("dB")
            self._surface = (t, sweep, np.clip(image, image.max() - 50, None))
            ax.set_box_aspect((2.2, 1.2, 0.7))
            fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
            ax.view_init(elev=28, azim=-60)
        if mode != 2:
            fig.tight_layout(rect=(0, 0, 1, 0.94))
        basis_label(fig, self.basis(), model=False)
        self.main.restyle()
        self._build_side()
        self.set_frame(0)

    def _build_side(self) -> None:
        fig = self.side.fig
        fig.clear()
        ax = fig.add_subplot(111)
        r = self.result
        f = r.f_hz / 1e9
        self._side_lines = {}
        for kind in self._kinds():
            res = self.results[(kind, 0)]
            s = res.s if res.s.ndim == 1 else res.s[min(self.frame, res.s.shape[0] - 1)]
            name = (self.dataset.channel if kind == self.THROUGH else self.reflection_set.channel).split(" - ")[-1]
            self._side_lines[kind], = ax.plot(res.f_hz / 1e9, 20 * np.log10(np.maximum(np.abs(s), 1e-9)),
                                              color=self.COLOURS[kind], lw=1, label=f"|{name}|")
        ax.set_xlabel(L("頻率 (GHz)", "Frequency (GHz)"))
        ax.set_ylabel("dB")
        spec = ax.twinx()
        spec.fill_between(f, 0, r.spectrum, color="#ff7f0e", alpha=0.18)
        spec.set_ylim(0, 1.05)
        spec.set_yticks([])
        ax.set_title(L("|S| 與脈衝頻譜（橘）", "|S| and the pulse spectrum (orange)"), fontsize=9)
        ax.legend(loc="lower left", fontsize=7)
        ax.grid(True)
        fig.tight_layout()
        self.side.restyle()

    def set_frame(self, index: int) -> None:
        r = self.result
        if r is None:
            self.main.canvas.draw_idle()
            return
        index = max(0, min(int(index), self.frame_count() - 1))
        self.frame = index
        mode = self.mode.currentIndex()
        now = None
        if mode == 0:
            for res, part, line, cursor, dot in self._panels:
                t = res.t_ns[part]
                out = res.output[part]
                k = int(round(index * (t.size - 1) / max(self.frame_count() - 1, 1)))
                line.set_data(t[: k + 1], out[: k + 1])
                cursor.set_xdata([t[k], t[k]])
                dot.set_data([t[k]], [out[k]])
                now = t[k] if now is None else now
        else:
            ds = self.dataset
            sweep = ds.sweep if ds.sweep is not None else np.arange(ds.n_entries, dtype=float)
            if mode == 1:
                for line in self._sweep_lines:
                    line.set_ydata([sweep[index], sweep[index]])
            else:
                t, sw, image = self._surface
                self._surface_line.set_data_3d(t, np.full(t.size, sw[index]), image[index])
            for kind, line in self._side_lines.items():
                res = self.results[(kind, 0)]
                line.set_ydata(20 * np.log10(np.maximum(np.abs(res.s[index]), 1e-9)))
            self.side.canvas.draw_idle()
        self._readout(now)
        self.main.canvas.draw_idle()

    def _readout(self, now) -> None:
        r = self.result
        i = self.frame if r.is_map else None

        def pick(values):
            return float(values[i] if i is not None else values)

        lines = []
        if now is not None:
            lines.append(L(f"時間 t = {now:.3f} ns", f"Time t = {now:.3f} ns"))
        else:
            ds = self.dataset
            value = ds.sweep[i] if ds.sweep is not None else i + 1
            lines.append(L(f"第 {i + 1} 條：{ds.sweep_name} = {value:.6g} {ds.sweep_unit}",
                           f"Trace {i + 1}: {ds.sweep_name} = {value:.6g} {ds.sweep_unit}"))
        for slot in range(len(self._slots) if i is None else 1):
            prefix = f"Trace {self._slots[slot] + 1}: " if len(self._slots) > 1 else ""
            through = self.results[(self.THROUGH, slot)]
            lines.append(prefix + L(f"穿透峰值延遲 {pick(through.peak_delay_ns):.3f} ns，穿過的能量 {pick(through.transmitted) * 100:.1f} %",
                                    f"through: peak delay {pick(through.peak_delay_ns):.3f} ns, energy {pick(through.transmitted) * 100:.1f} %"))
            reflected = self.results.get((self.REFLECTED, slot))
            if reflected is not None:
                lines.append(prefix + L(f"反射峰值延遲 {pick(reflected.peak_delay_ns):.3f} ns，反射的能量 {pick(reflected.transmitted) * 100:.1f} %",
                                        f"reflected: peak delay {pick(reflected.peak_delay_ns):.3f} ns, energy {pick(reflected.transmitted) * 100:.1f} %"))
        lines += [L(f"時間解析度 ≈ 1/頻寬 = {r.resolution_ns:.3f} ns", f"Time resolution ≈ 1/bandwidth = {r.resolution_ns:.3f} ns"),
                  L(f"時間窗 = 1/頻點間距 = {r.window_ns:.1f} ns", f"Time window = 1/frequency step = {r.window_ns:.1f} ns")]
        if any("wrap" in res.warnings for res in self.results.values()):
            lines.append(L("⚠ 時間窗兩端仍有訊號：較晚的回波會折回來（頻點間距太大）。",
                           "⚠ Signal at both ends of the time window: late echoes wrap around (frequency step too large)."))
        if self.reflection.currentData() and self.reflection_set is None:
            lines.append(L("⚠ 反射通道和穿透通道的掃描條數不同，沒有一起畫。",
                           "⚠ The reflection channel has a different number of traces; it is not drawn."))
        self.readout.setText("\n".join(lines))

    def frame_rows(self):
        r = self.result
        if r is None:
            return [], []
        part = self._time_slice
        t = r.t_ns[part]
        headers, columns = ["time_ns", "incident"], [t, r.incident[part]]
        for (kind, slot), res in sorted(self.results.items()):
            out = res.output[self.frame] if res.is_map else res.output
            values = out[self._slice(res)]
            if values.size != t.size:
                continue
            suffix = f"_trace{self._slots[slot] + 1}" if len(self._slots) > 1 else ""
            headers.append(f"{kind}{suffix}")
            columns.append(values)
        return headers, [list(row) for row in zip(*columns)]


class LoadablePage(AnimationPage):
    """A model page: built on a finished fit, sent from its window or loaded from its result file."""

    needs = ("", "")
    file_filter = "JSON (*.json)"

    def __init__(self, window, parent=None):
        super().__init__(window, parent)
        self.model_data = None
        self.load_button = QPushButton("Load Result...")
        self.load_button.clicked.connect(self.load_file)
        self.form.addRow(self.load_button)
        self.show_missing(self.needs_text())

    def needs_text(self) -> str:
        return L(f"需要先完成「{self.needs[0]}」，再按結果區的「送到動畫演示」，或按下方「載入結果…」。",
                 f"Finish \"{self.needs[1]}\" first, then press \"Send to Animation Demo\" in its result, "
                 "or Load Result… below.")

    def load_file(self) -> bool:
        import json

        path, _ = QFileDialog.getOpenFileName(self, "Load Result", self.window_._default_folder(), self.file_filter)
        if not path:
            return False
        try:
            self.receive(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as error:
            QMessageBox.warning(self, "Load Result", str(error))
            return False
        return True

    def receive(self, data) -> None:
        raise NotImplementedError


class EPPage(LoadablePage):
    """C. EP: energy exchange of the two modes, and the Riemann surface (coupled-mode model of the §5 fit)."""

    code = "C"
    needs = ("EP 擬合 §5 二維圖擬合", "EP fit §5 map fit")
    VIEWS = ("Energy exchange", "Riemann surface")

    def __init__(self, window, parent=None):
        super().__init__(window, parent)
        self.model = None
        self.evolution = None
        self.surface = None
        self.view = QComboBox()
        for name in self.VIEWS:
            self.view.addItem(name, name)
        self.matrix = QComboBox()
        self.matrix.addItem("Zeros (H_RZ: the EP measured)", ZEROS)
        self.matrix.addItem("Poles (H_res: free decay)", POLES)
        self.delta = QDoubleSpinBox()
        self.delta.setDecimals(3)
        self.delta.setRange(-1e5, 1e5)
        self.delta.setSuffix(" MHz")
        self.delta_slider = QSlider(Qt.Orientation.Horizontal)
        self.delta_slider.setRange(-300, 300)
        self.to_ep = QPushButton("Go to EP")
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.delta)
        line.addWidget(self.delta_slider, 1)
        line.addWidget(self.to_ep)
        self.gamma2 = QDoubleSpinBox()                    # crossing the EP the other way: YIG 2's loss
        self.gamma2.setDecimals(3)
        self.gamma2.setRange(0.0, 1e5)
        self.gamma2.setSuffix(" MHz")
        self.gamma2_reset = QPushButton("Fitted value")
        g_row = QWidget()
        g_line = QHBoxLayout(g_row)
        g_line.setContentsMargins(0, 0, 0, 0)
        g_line.addWidget(self.gamma2)
        g_line.addWidget(self.gamma2_reset)
        g_line.addStretch(1)
        self.form.insertRow(0, "View", self.view)
        self.form.insertRow(1, "Matrix", self.matrix)
        self.form.insertRow(2, "Detuning Δ21", row)
        self.form.insertRow(3, "Loss γ2 of YIG 2", g_row)
        # 2026-12-06: a second detuning beside the first, on one clock (e.g. at the EP and away from it)
        self.compare = QCheckBox("Compare with Δ21")
        self.delta_b = QDoubleSpinBox()
        self.delta_b.setDecimals(3)
        self.delta_b.setRange(-1e5, 1e5)
        self.delta_b.setSuffix(" MHz")
        self.delta_b.setEnabled(False)
        c_row = QWidget()
        c_line = QHBoxLayout(c_row)
        c_line.setContentsMargins(0, 0, 0, 0)
        c_line.addWidget(self.compare)
        c_line.addWidget(self.delta_b)
        c_line.addStretch(1)
        self.form.insertRow(4, "", c_row)
        self.compare.toggled.connect(self.delta_b.setEnabled)
        self.compare.toggled.connect(self._rebuild)
        self.delta_b.editingFinished.connect(self._rebuild)
        self.evolution_b = None
        self.gamma2.editingFinished.connect(self._rebuild)
        self.gamma2_reset.clicked.connect(self._reset_gamma2)
        self.view.currentIndexChanged.connect(self._rebuild)
        self.matrix.currentIndexChanged.connect(self._rebuild)
        self.delta.editingFinished.connect(self._delta_typed)
        self.delta_slider.valueChanged.connect(self._delta_slid)
        self.to_ep.clicked.connect(self._go_to_ep)

    def receive(self, data) -> None:
        from .ep import EPModel

        self.model = data if isinstance(data, EPModel) else EPModel.from_dict(data)
        self.show_missing(None)
        self.delta.blockSignals(True)
        self.delta.setValue(self.model.delta_ep)
        self.delta.blockSignals(False)
        self.gamma2.blockSignals(True)
        self.gamma2.setValue(self.model.values["g2"])
        self.gamma2.blockSignals(False)
        self.delta_b.blockSignals(True)
        self.delta_b.setValue(self.model.delta_ep + 1.5 * self.model.rate_scale())    # away from the EP
        self.delta_b.blockSignals(False)
        self._sync_slider()
        self._rebuild()

    def _reset_gamma2(self) -> None:
        if self.model is not None:
            self.gamma2.setValue(self.model.values["g2"])
            self._rebuild()

    # detuning
    def _span(self) -> float:
        return 3.0 * self.model.rate_scale()

    def _sync_slider(self) -> None:
        offset = (self.delta.value() - self.model.delta_ep) / self._span()
        self.delta_slider.blockSignals(True)
        self.delta_slider.setValue(int(round(max(-1, min(1, offset)) * 300)))
        self.delta_slider.blockSignals(False)

    def _delta_typed(self) -> None:
        if self.model is not None:
            self._sync_slider()
            self._rebuild()

    def _delta_slid(self, value: int) -> None:
        if self.model is None:
            return
        self.delta.blockSignals(True)
        self.delta.setValue(self.model.delta_ep + value / 300 * self._span())
        self.delta.blockSignals(False)
        self._rebuild()

    def _go_to_ep(self) -> None:
        if self.model is not None:
            self.delta.setValue(self.model.delta_ep)
            self._delta_typed()

    # pictures
    def basis(self) -> str:
        return L("模型模擬：兩模耦合（參數來自 EP §5 二維圖擬合）", "Model simulation: two coupled modes (parameters from the EP §5 map fit)")

    def frame_count(self) -> int:
        if self.model is None:
            return 1
        return 240 if self.view.currentIndex() == 0 else int(self.surface.loop.shape[0]) if self.surface else 1

    def _rebuild(self) -> None:
        if self.model is None:
            return
        from .ep import default_duration, evolve, riemann

        index = 1 if self.matrix.currentData() == ZEROS else 0
        if self.view.currentIndex() == 0:
            self.surface = None
            t = np.linspace(0, default_duration(self.model), 240)
            h = self.model.matrices(self.delta.value(), self.gamma2.value())[index]
            self.evolution = evolve(h, t, scale=self.model.rate_scale())
            self.evolution_b = None
            if self.compare.isChecked():
                h_b = self.model.matrices(self.delta_b.value(), self.gamma2.value())[index]
                self.evolution_b = evolve(h_b, t, scale=self.model.rate_scale())
            self._build_exchange()
        else:
            self.surface = riemann(self.model, self.matrix.currentData(), n=60)
            self._build_surface()
        self.frame = 0
        self.changed.emit()
        self.set_frame(0)

    def _build_exchange(self) -> None:
        from matplotlib.patches import Circle

        fig = self.main.fig
        fig.clear()
        columns = [(self.evolution, self.delta.value())]
        if self.evolution_b is not None:
            columns.append((self.evolution_b, self.delta_b.value()))
        if len(columns) == 1:
            grid = fig.add_gridspec(1, 2, width_ratios=(1, 1.6))
            places = [(grid[0, 0], grid[0, 1])]
        else:                                               # two detunings: balls above, curves below, side by side
            grid = fig.add_gridspec(2, 2, height_ratios=(1.3, 1.5))
            places = [(grid[0, 0], grid[1, 0]), (grid[0, 1], grid[1, 1])]
        self._columns = []
        for (e, delta), (ball_place, curve_place) in zip(columns, places):
            balls = fig.add_subplot(ball_place)
            balls.set_xlim(-1.6, 1.6) if len(columns) == 1 else balls.set_xlim(-1.35, 1.35)
            balls.set_ylim(-1.1, 1.25)
            balls.set_aspect("equal")
            balls.axis("off")
            balls.plot([-0.8, 0.8], [0, 0], color="#8a8f98", lw=2, ls=(0, (4, 3)))
            balls.text(0, 0.12, "g", ha="center", fontsize=10, color="#8a8f98")
            circles = [Circle((-0.8, 0), 0.4, color="#1f77b4", alpha=0.85),
                       Circle((0.8, 0), 0.4, color="#d62728", alpha=0.85)]
            for ball in circles:
                balls.add_patch(ball)
            foreground(balls.text(-0.8, -0.85, "YIG 1", ha="center", fontsize=9))
            foreground(balls.text(0.8, -0.85, "YIG 2", ha="center", fontsize=9))
            title = self._regime_name(e)
            if len(columns) > 1:
                title = f"Δ21 = {delta:.3g} MHz\n{title}"
            foreground(balls.text(0, 1.05, title, ha="center", va="bottom",
                                  fontsize=10 if len(columns) == 1 else 8.5, weight="bold"))
            ax = fig.add_subplot(curve_place)
            ax.plot(e.t_us, e.share[:, 0], color="#1f77b4", lw=1.0, alpha=0.35)
            ax.plot(e.t_us, e.share[:, 1], color="#d62728", lw=1.0, alpha=0.35)
            lines = [ax.plot([], [], color="#1f77b4", lw=2, label="YIG 1")[0],
                     ax.plot([], [], color="#d62728", lw=2, label="YIG 2")[0]]
            cursor = ax.axvline(0, color="#555", lw=1)
            ax.set_xlim(e.t_us[0], e.t_us[-1])
            ax.set_ylim(-0.02, 1.05)
            ax.set_xlabel(L("時間 (μs)", "Time (μs)"))
            ax.set_ylabel(L("能量分配（共同衰減已扣除）", "Energy share\n(shared decay removed)"), fontsize=8)
            ax.legend(loc="upper right", fontsize=7)
            ax.grid(True)
            self._columns.append((e, circles, lines, cursor))
        self._balls, self._share_lines = self._columns[0][1], self._columns[0][2]
        fig.tight_layout(rect=(0, 0, 1, 0.93))
        basis_label(fig, self.basis(), model=True)
        self.main.restyle()
        self._build_eigen_side()

    def _regime_name(self, e=None) -> str:
        e = self.evolution if e is None else e
        if e is None:
            return ""
        if e.regime == "at":
            return L("在 EP：不振盪（t·e^(−γt)）", "At the EP: no oscillation (t·e^(−γt))")
        period = 1.0 / max(abs(e.split.real), 1e-12)
        if e.regime == "below":
            return L(f"離開 EP（實部分開為主）：能量以 {period:.3g} μs 週期交換",
                     f"Off the EP (real parts split): energy trades with a {period:.3g} μs period")
        return L("離開 EP（虛部分開為主）：一個模存活較久", "Off the EP (imaginary parts split): one mode outlives the other")

    def _build_eigen_side(self) -> None:
        m = self.model
        index = 1 if self.matrix.currentData() == ZEROS else 0
        grid = m.delta_ep + np.linspace(-1, 1, 301) * self._span()
        eig = np.array([np.sort_complex(np.linalg.eigvals(m.matrices(d, self.gamma2.value())[index])) for d in grid])
        fig = self.side.fig
        fig.clear()
        ax = fig.add_subplot(121)
        ax.plot(grid, eig.real - m.values["f1"], color="#1f77b4", lw=1)
        ax.set_title(L("Re λ − f1 (MHz)", "Re λ − f1 (MHz)"), fontsize=9)
        ax.axvline(m.delta_ep, color="#9a5b00", ls=":", lw=1)
        self._side_cursor = [ax.axvline(self.delta.value(), color="#d62728", lw=1)]
        ax.set_xlabel("Δ21 (MHz)")
        ax.grid(True)
        bx = fig.add_subplot(122)
        bx.plot(grid, eig.imag, color="#d62728", lw=1)
        bx.set_title(L("Im λ (MHz)", "Im λ (MHz)"), fontsize=9)
        bx.axvline(m.delta_ep, color="#9a5b00", ls=":", lw=1)
        self._side_cursor.append(bx.axvline(self.delta.value(), color="#d62728", lw=1))
        bx.set_xlabel("Δ21 (MHz)")
        bx.grid(True)
        for axis in (ax, bx):                          # a short panel: only the outer two ticks, so they never overlap
            lo, hi = axis.get_ylim()
            ticks = [t for t in MaxNLocator(4).tick_values(lo, hi) if lo <= t <= hi]
            if len(ticks) >= 2:
                axis.set_yticks([ticks[0], ticks[-1]])
        fig.tight_layout()
        self.side.restyle()
        self.side.canvas.draw_idle()

    def _build_surface(self) -> None:
        s = self.surface
        fig = self.main.fig
        fig.clear()
        ax = fig.add_subplot(111, projection="3d")
        dd, gg = np.meshgrid(s.delta, s.g2)
        f1 = self.model.values["f1"]
        ax.plot_surface(dd, gg, s.lower.real - f1, cmap="Blues", alpha=0.55, linewidth=0, antialiased=False)
        ax.plot_surface(dd, gg, s.upper.real - f1, cmap="Reds", alpha=0.55, linewidth=0, antialiased=False)
        self._loop_points = [ax.plot([], [], [], "o", color=c, ms=8)[0] for c in ("#08306b", "#67000d")]
        self._loop_trails = [ax.plot([], [], [], color=c, lw=2)[0] for c in ("#08306b", "#67000d")]
        ax.set_xlabel("Δ21 (MHz)")
        ax.set_ylabel("γ2 (MHz)")
        ax.set_zlabel("Re λ − f1 (MHz)")
        ax.set_box_aspect((1.6, 1.2, 0.8))
        ax.view_init(elev=24, azim=-55)
        fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
        basis_label(fig, self.basis(), model=True)
        self.main.restyle()
        side = self.side.fig
        side.clear()
        bx = side.add_subplot(111)
        bx.plot(s.loop[:, 0], s.loop[:, 1], color="#8a8f98", lw=1)
        bx.plot([self.model.delta_ep], [self.model.values["g2"]], "*", color="#9a5b00", ms=12,
                label=L("EP（擬合）", "EP (fit)"))
        self._loop_dot, = bx.plot([], [], "o", color="#d62728", ms=7)
        bx.set_xlabel("Δ21 (MHz)")
        bx.set_ylabel("γ2 (MHz)")
        bx.set_title(L("繞 EP 的路徑", "Path around the EP"), fontsize=9)
        bx.legend(loc="upper right", fontsize=8)
        bx.grid(True)
        side.tight_layout()
        self.side.restyle()
        self.side.canvas.draw_idle()

    def set_frame(self, index: int) -> None:
        if self.model is None:
            return
        index = max(0, min(int(index), self.frame_count() - 1))
        self.frame = index
        if self.view.currentIndex() == 0 and self.evolution is not None:
            for e, circles, lines, cursor in self._columns:            # every column on the same clock
                for j, (ball, line) in enumerate(zip(circles, lines)):
                    ball.set_radius(0.08 + 0.5 * np.sqrt(max(e.share[index, j], 0)))
                    line.set_data(e.t_us[: index + 1], e.share[: index + 1, j])
                cursor.set_xdata([e.t_us[index]] * 2)
        elif self.surface is not None:
            s = self.surface
            f1 = self.model.values["f1"]
            for j in range(2):
                self._loop_points[j].set_data_3d([s.loop[index, 0]], [s.loop[index, 1]],
                                                 [s.loop_values[index, j].real - f1])
                self._loop_trails[j].set_data_3d(s.loop[: index + 1, 0], s.loop[: index + 1, 1],
                                                 s.loop_values[: index + 1, j].real - f1)
            self._loop_dot.set_data([s.loop[index, 0]], [s.loop[index, 1]])
            self.side.canvas.draw_idle()
        self._readout()
        self.main.canvas.draw_idle()

    def _readout(self) -> None:
        m = self.model
        lines = []
        if self.view.currentIndex() == 0 and self.evolution is not None:
            e = self.evolution
            lam = np.sort_complex(e.eigen)
            lines += [L(f"時間 t = {e.t_us[self.frame]:.4f} μs", f"Time t = {e.t_us[self.frame]:.4f} μs"),
                      L(f"Δ21 = {self.delta.value():.3f} MHz（EP 在 {m.delta_ep:.3f}）",
                        f"Δ21 = {self.delta.value():.3f} MHz (EP at {m.delta_ep:.3f})"),
                      self._regime_name(),
                      L(f"本徵值差 λ+ − λ− = {e.split.real:.4g} {e.split.imag:+.4g}i MHz",
                        f"Eigenvalue split λ+ − λ− = {e.split.real:.4g} {e.split.imag:+.4g}i MHz"),
                      (L(f"實際總能量（含共同衰減，起始 1）：{e.total[self.frame]:.3g}",
                         f"Total energy as it really is (shared decay included, start 1): {e.total[self.frame]:.3g}")
                       if self.matrix.currentData() == POLES else
                       L("零點矩陣不是自由演化：只看兩個模之間的能量分配。",
                         "The zeros matrix is not a free evolution: only the sharing between the modes is shown."))]
            if self.evolution_b is not None:
                b = self.evolution_b
                lines.append(L(f"對照 Δ21 = {self.delta_b.value():.3f} MHz：{self._regime_name(b)}",
                               f"Compared Δ21 = {self.delta_b.value():.3f} MHz: {self._regime_name(b)}"))
            if abs(self.gamma2.value() - m.values["g2"]) > 1e-9:
                lines.append(L(f"γ2 已改為 {self.gamma2.value():.3g} MHz（擬合值 {m.values['g2']:.3g}）",
                               f"γ2 changed to {self.gamma2.value():.3g} MHz (fitted {m.values['g2']:.3g})"))
        elif self.surface is not None:
            s = self.surface
            turns = self.frame / (s.loop.shape[0] / 2)
            lines += [L(f"繞 EP 第 {turns:.2f} 圈", f"Loop {turns:.2f} around the EP"),
                      L("繞一圈：兩個本徵值互換；繞兩圈：回到原狀。",
                        "One loop swaps the two eigenvalues; two loops bring them back.")]
        lines += [L(f"擬合：{m.geometry}，χ²_red = {m.chi2_red:.3g}，判定 {m.overall}",
                    f"Fit: {m.geometry}, χ²_red = {m.chi2_red:.3g}, verdict {m.overall}")]
        if m.overall and m.overall != "PASS":
            lines.append(L("⚠ EP 分析的結論不是「通過」：這組參數下不一定真的到達 EP，動畫是最接近的情形。",
                           "⚠ The EP analysis did not pass: these parameters may not reach the EP; the animation "
                           "shows the closest case."))
        self.readout.setText("\n".join(lines))

    def frame_rows(self):
        if self.evolution is None or self.view.currentIndex() != 0:
            if self.surface is None:
                return [], []
            s = self.surface
            return (["delta_MHz", "gamma2_MHz", "Re_lambda1", "Im_lambda1", "Re_lambda2", "Im_lambda2"],
                    [[a, b, v1.real, v1.imag, v2.real, v2.imag] for (a, b), (v1, v2) in zip(s.loop, s.loop_values)])
        e = self.evolution
        headers = ["time_us", "share_YIG1", "share_YIG2", "total_energy"]
        columns = [e.t_us, e.share[:, 0], e.share[:, 1], e.total]
        if self.evolution_b is not None:
            headers += ["compared_share_YIG1", "compared_share_YIG2"]
            columns += [self.evolution_b.share[:, 0], self.evolution_b.share[:, 1]]
        return headers, [list(row) for row in zip(*columns)]


class BandGapPage(LoadablePage):
    """B. Band gap: the wave inside the N cells (Bloch unit-cell model of Topic Analysis › Band Gap)."""

    code = "B"
    needs = ("專題分析 › Band Gap（Bloch 色散）", "Topic Analysis › Band Gap (Bloch)")
    VIEWS = ("Single frequency", "Frequency sweep", "Pulse", "3D surface")
    CYCLE = 48                                         # frames per wave period (single frequency)
    SWEEP = 160                                        # frequencies (sweep and 3D)

    def __init__(self, window, parent=None):
        super().__init__(window, parent)
        self.model = None
        self.view = QComboBox()
        for name in self.VIEWS:
            self.view.addItem(name, name)
        self.freq = QDoubleSpinBox()
        self.freq.setDecimals(4)
        self.freq.setRange(0, 1e4)
        self.freq.setSuffix(" GHz")
        self.freq_slider = QSlider(Qt.Orientation.Horizontal)
        self.freq_slider.setRange(0, 1000)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.freq)
        line.addWidget(self.freq_slider, 1)
        self.bandwidth = QDoubleSpinBox()
        self.bandwidth.setDecimals(1)
        self.bandwidth.setRange(1, 1e6)
        self.bandwidth.setSuffix(" MHz")
        self.form.insertRow(0, "View", self.view)
        self.form.insertRow(1, "Frequency", row)
        self.form.insertRow(2, "Pulse bandwidth", self.bandwidth)
        self.view.currentIndexChanged.connect(self._rebuild)
        self.freq.editingFinished.connect(self._freq_typed)
        self.freq_slider.valueChanged.connect(self._freq_slid)
        self.bandwidth.editingFinished.connect(self._rebuild)

    def receive(self, data) -> None:
        from .bloch import BlochModel

        self.model = data if isinstance(data, BlochModel) else BlochModel.from_dict(data)
        m = self.model
        self.show_missing(None)
        centre = 0.5 * (m.f_lo_hz + m.f_hi_hz)
        if m.model_gaps:                                # start at the edge of the first gap: the most telling
            centre = float(m.model_gaps[0]["lo_hz"])
        # a pulse much shorter than the trip through the N cells, so it is seen moving
        delay_ns = m.n_cells * (m.params.get("tau1_ns", 0) + m.params.get("tau2_ns", 0) + m.params.get("tau_ns", 0))
        bandwidth = min((m.f_hi_hz - m.f_lo_hz) / 2, max(4e9 / max(delay_ns, 1e-3), (m.f_hi_hz - m.f_lo_hz) / 8))
        for control, value in ((self.freq, centre / 1e9), (self.bandwidth, bandwidth / 1e6)):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        self._sync_slider()
        self._rebuild()

    def basis(self) -> str:
        return L("模型模擬：Bloch 單胞模型（參數來自 Band Gap 擬合）", "Model simulation: Bloch unit cell (parameters from the Band Gap fit)")

    # frequency
    def _sync_slider(self) -> None:
        m = self.model
        frac = (self.freq.value() * 1e9 - m.f_lo_hz) / max(m.f_hi_hz - m.f_lo_hz, 1)
        self.freq_slider.blockSignals(True)
        self.freq_slider.setValue(int(round(max(0, min(1, frac)) * 1000)))
        self.freq_slider.blockSignals(False)

    def _freq_typed(self) -> None:
        if self.model is not None:
            self._sync_slider()
            self._rebuild()

    def _freq_slid(self, value: int) -> None:
        if self.model is None:
            return
        m = self.model
        self.freq.blockSignals(True)
        self.freq.setValue((m.f_lo_hz + value / 1000 * (m.f_hi_hz - m.f_lo_hz)) / 1e9)
        self.freq.blockSignals(False)
        self._rebuild()

    def frame_count(self) -> int:
        if self.model is None:
            return 1
        view = self.view.currentIndex()
        return self.CYCLE if view == 0 else (self._pulse[0].size if view == 2 else self.SWEEP)

    def _rebuild(self) -> None:
        from .bloch import dispersion, field_at, pulse

        if self.model is None:
            return
        m = self.model
        view = self.view.currentIndex()
        self._disp = dispersion(m)
        if view == 0:
            self._field = field_at(m, self.freq.value() * 1e9)
        elif view == 2:
            self._pulse = pulse(m, self.freq.value() * 1e9, self.bandwidth.value() * 1e6)
        else:
            self._sweep_f = np.linspace(m.f_lo_hz, m.f_hi_hz, self.SWEEP)
            self._sweep = [field_at(m, f) for f in self._sweep_f]
        self._build()
        self.frame = 0
        self.changed.emit()
        self.set_frame(0)

    def _structure(self, ax, top: float) -> None:
        """The cells drawn under the wave: alternating blocks (step) or one load per cell."""
        from matplotlib.patches import Rectangle

        m = self.model
        for n in range(m.n_cells):
            if m.model == "step":
                t1 = m.params["tau1_ns"] / (m.params["tau1_ns"] + m.params["tau2_ns"])
                ax.add_patch(Rectangle((n, -top * 1.18), t1, top * 0.08, color="#9aa3ad", alpha=0.7, lw=0))
                ax.add_patch(Rectangle((n + t1, -top * 1.18), 1 - t1, top * 0.08, color="#5b6670", alpha=0.7, lw=0))
            else:
                ax.plot([n + 0.5], [-top * 1.14], marker="|", ms=12, color="#5b6670")
            ax.axvline(n, color="#c9ced4", lw=0.6, zorder=0)
        ax.axvline(m.n_cells, color="#c9ced4", lw=0.6, zorder=0)

    def _build(self) -> None:
        m = self.model
        fig = self.main.fig
        fig.clear()
        view = self.view.currentIndex()
        if view == 3:
            ax = fig.add_subplot(111, projection="3d")
            x = self._sweep[0].x_cells
            amp = np.array([np.abs(fd.voltage) for fd in self._sweep])
            xx, ff = np.meshgrid(x, self._sweep_f / 1e9)
            ax.plot_surface(xx, ff, amp, cmap="viridis", linewidth=0, antialiased=False, alpha=0.9)
            self._surface_line, = ax.plot([], [], [], color="#ff5a5a", lw=2)
            self._surface = (x, amp)
            ax.set_xlabel(L("位置（單胞）", "Position (cells)"))
            ax.set_ylabel(L("頻率 (GHz)", "Frequency (GHz)"))
            ax.set_zlabel("|V|")
            ax.set_box_aspect((2.2, 1.2, 0.7))
            ax.view_init(elev=28, azim=-60)
            fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
        else:
            ax = fig.add_subplot(111)
            top = 1.0
            if view == 0:
                fd = self._field
                top = max(1.0, float(np.max(np.abs(fd.voltage))))
                ax.plot(fd.x_cells, np.abs(fd.voltage), color="#9aa3ad", lw=1, ls="--", label=L("包絡 |V|", "Envelope |V|"))
                ax.plot(fd.x_cells, -np.abs(fd.voltage), color="#9aa3ad", lw=1, ls="--")
                self._wave, = ax.plot([], [], color="#1f77b4", lw=1.8, label=L("電壓 Re V(x, t)", "Voltage Re V(x, t)"))
            elif view == 1:
                top = max(1.0, max(float(np.max(np.abs(fd.voltage))) for fd in self._sweep))
                self._wave, = ax.plot([], [], color="#1f77b4", lw=1.8, label="|V(x)|")
            else:
                t, x, env = self._pulse
                top = max(1.0, float(np.max(env)))
                self._wave, = ax.plot([], [], color="#1f77b4", lw=1.8, label=L("脈衝包絡", "Pulse envelope"))
            self._structure(ax, top)
            ax.set_xlim(0, m.n_cells)
            ax.set_ylim(-top * 1.22, top * 1.08)
            ax.set_xlabel(L("位置（單胞，輸入在左、匹配負載在右）", "Position (cells; input on the left, matched load on the right)"))
            ax.set_ylabel(L("電壓（入射波振幅 = 1）", "Voltage (incident wave = 1)"))
            ax.legend(loc="upper right", fontsize=8)
            ax.grid(True, axis="y")
            fig.tight_layout(rect=(0, 0, 1, 0.94))
        basis_label(fig, self.basis(), model=True)
        self.main.restyle()
        self._build_side()

    def _build_side(self) -> None:
        f, ka = self._disp
        m = self.model
        fig = self.side.fig
        fig.clear()
        ax = fig.add_subplot(111)
        ax.plot(f / 1e9, np.real(ka) / np.pi, color="#1f77b4", lw=1.2, label="Re(k·a)/π")
        ax.plot(f / 1e9, np.imag(ka), color="#d62728", lw=1.2, label="Im(k·a) (Np)")
        for gap in m.model_gaps:
            ax.axvspan(gap["lo_hz"] / 1e9, gap["hi_hz"] / 1e9, color="#d62728", alpha=0.10)
        for band in m.measured_bands:
            ax.axvspan(band["lo_hz"] / 1e9, band["hi_hz"] / 1e9, fill=False, hatch="..", edgecolor="#8a8f98", lw=0)
        if self.view.currentIndex() == 2:
            lo, hi = (self.freq.value() * 1e3 - self.bandwidth.value() / 2) / 1e3, (self.freq.value() * 1e3 + self.bandwidth.value() / 2) / 1e3
            ax.axvspan(lo, hi, color="#ff7f0e", alpha=0.18)
        self._side_cursor = ax.axvline(self.freq.value(), color="#555", lw=1)
        ax.set_xlabel(L("頻率 (GHz)", "Frequency (GHz)"))
        ax.set_title(L("色散（紅底：模型禁帶；點：量測阻帶）", "Dispersion (red: model gaps; dots: measured stop bands)"), fontsize=9)
        ax.legend(loc="upper right", fontsize=7)
        ax.grid(True)
        fig.tight_layout()
        self.side.restyle()
        self.side.canvas.draw_idle()

    def set_frame(self, index: int) -> None:
        if self.model is None:
            return
        index = max(0, min(int(index), self.frame_count() - 1))
        self.frame = index
        view = self.view.currentIndex()
        if view == 0:
            fd = self._field
            phase = np.exp(2j * np.pi * index / self.CYCLE)
            self._wave.set_data(fd.x_cells, np.real(fd.voltage * phase))
        elif view == 1:
            fd = self._sweep[index]
            self._wave.set_data(fd.x_cells, np.abs(fd.voltage))
            self._side_cursor.set_xdata([self._sweep_f[index] / 1e9] * 2)
            self.side.canvas.draw_idle()
        elif view == 2:
            t, x, env = self._pulse
            self._wave.set_data(x, env[index])
        else:
            x, amp = self._surface
            f = self._sweep_f[index] / 1e9
            self._surface_line.set_data_3d(x, np.full(x.size, f), amp[index])
            self._side_cursor.set_xdata([f, f])
            self.side.canvas.draw_idle()
        self._readout()
        self.main.canvas.draw_idle()

    def _readout(self) -> None:
        from .bloch import field_at

        m = self.model
        view = self.view.currentIndex()
        if view in (1, 3):
            f = self._sweep_f[self.frame]
            fd = self._sweep[self.frame]
        else:
            f = self.freq.value() * 1e9
            fd = self._field if view == 0 else field_at(m, f)
        in_gap = any(g["lo_hz"] <= f <= g["hi_hz"] for g in m.model_gaps)
        lines = [L(f"頻率 {f / 1e9:.4f} GHz：{'禁帶內' if in_gap else '通帶'}",
                   f"Frequency {f / 1e9:.4f} GHz: {'inside a gap' if in_gap else 'pass band'}"),
                 L(f"每格衰減 Im(k·a) = {fd.ka.imag:.3g} Np；Bloch 相位 Re(k·a)/π = {fd.ka.real / np.pi:.3g}",
                   f"Decay per cell Im(k·a) = {fd.ka.imag:.3g} Np; Bloch phase Re(k·a)/π = {fd.ka.real / np.pi:.3g}"),
                 L(f"穿透 |S21| = {abs(fd.s21):.3g}，反射 |S11| = {abs(fd.s11):.3g}",
                   f"Through |S21| = {abs(fd.s21):.3g}, reflected |S11| = {abs(fd.s11):.3g}")]
        if view == 2:
            lines.insert(0, L(f"時間 t = {self._pulse[0][self.frame]:.3f} ns", f"Time t = {self._pulse[0][self.frame]:.3f} ns"))
        lines.append(L(f"單胞模型 {m.model}，N = {m.n_cells}，擬合 R² = {m.r2_db:.3f}",
                       f"Cell model {m.model}, N = {m.n_cells}, fit R² = {m.r2_db:.3f}"))
        if not m.r2_db >= 0.9:
            lines.append(L("⚠ 單胞模型與量測不符（R² < 0.9）：動畫僅供參考。",
                           "⚠ The cell model does not match the measurement (R² < 0.9): the animation is only indicative."))
        self.readout.setText("\n".join(lines))

    def frame_rows(self):
        if self.model is None:
            return [], []
        view = self.view.currentIndex()
        if view == 2:
            t, x, env = self._pulse
            return ["position_cells", "envelope"], [[a, b] for a, b in zip(x, env[self.frame])]
        fd = self._sweep[self.frame] if view in (1, 3) else self._field
        return (["position_cells", "Re_V", "Im_V", "abs_V"],
                [[a, v.real, v.imag, abs(v)] for a, v in zip(fd.x_cells, fd.voltage)])


class GSEPage(LoadablePage):
    """D. Giant atom / GSE: the waves of the coupling points and their interference (Topic Analysis › GSE)."""

    code = "D"
    needs = ("專題分析 › Giant Spin Ensemble", "Topic Analysis › Giant Spin Ensemble")
    VIEWS = ("Single frequency", "Frequency sweep")
    CYCLE = 48
    SWEEP = 200
    COLOURS = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd")

    def __init__(self, window, parent=None):
        super().__init__(window, parent)
        self.model = None
        self.view = QComboBox()
        for name in self.VIEWS:
            self.view.addItem(name, name)
        self.branch = QComboBox()
        self.freq = QDoubleSpinBox()
        self.freq.setDecimals(4)
        self.freq.setRange(0, 1e4)
        self.freq.setSuffix(" GHz")
        self.freq_slider = QSlider(Qt.Orientation.Horizontal)
        self.freq_slider.setRange(0, 1000)
        self.to_dark = QPushButton("Darkest frequency")
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.freq)
        line.addWidget(self.freq_slider, 1)
        line.addWidget(self.to_dark)
        self.form.insertRow(0, "View", self.view)
        self.form.insertRow(1, "GSE", self.branch)
        self.form.insertRow(2, "Frequency", row)
        self.view.currentIndexChanged.connect(self._rebuild)
        self.branch.currentIndexChanged.connect(self._branch_changed)
        self.freq.editingFinished.connect(self._freq_typed)
        self.freq_slider.valueChanged.connect(self._freq_slid)
        self.to_dark.clicked.connect(self._go_dark)

    def receive(self, data) -> None:
        from .gse import GSEModel

        self.model = data if isinstance(data, GSEModel) else GSEModel.from_dict(data)
        self.show_missing(None)
        self.branch.blockSignals(True)
        self.branch.clear()
        for index in range(len(self.model.branches)):
            self.branch.addItem(f"{GSE_NAME} {index + 1}", index)
        self.branch.blockSignals(False)
        self._branch_changed()

    @property
    def current(self):
        return self.model.branches[max(0, self.branch.currentIndex())]

    def _range(self):
        b = self.current
        if b.f_hz.size >= 2:
            lo, hi = float(b.f_hz.min()), float(b.f_hz.max())
        else:
            centre = float(b.f_hz[0]) if b.f_hz.size else 5e9
            lo, hi = centre - 0.25e9, centre + 0.25e9
        pad = 0.05 * (hi - lo)
        return lo - pad, hi + pad

    def _branch_changed(self, *_args) -> None:
        if self.model is None:
            return
        lo, hi = self._range()
        self.freq.blockSignals(True)
        self.freq.setValue((lo + hi) / 2e9)
        self.freq.blockSignals(False)
        self._sync_slider()
        self._rebuild()

    def _sync_slider(self) -> None:
        lo, hi = self._range()
        frac = (self.freq.value() * 1e9 - lo) / max(hi - lo, 1)
        self.freq_slider.blockSignals(True)
        self.freq_slider.setValue(int(round(max(0, min(1, frac)) * 1000)))
        self.freq_slider.blockSignals(False)

    def _freq_typed(self) -> None:
        if self.model is not None:
            self._sync_slider()
            self._rebuild()

    def _freq_slid(self, value: int) -> None:
        if self.model is None:
            return
        lo, hi = self._range()
        self.freq.blockSignals(True)
        self.freq.setValue((lo + value / 1000 * (hi - lo)) / 1e9)
        self.freq.blockSignals(False)
        self._rebuild()

    def _go_dark(self) -> None:
        """The frequency in the range where the points cancel best (smallest κ_rad of the model)."""
        if self.model is None:
            return
        lo, hi = self._range()
        grid = np.linspace(lo, hi, 4001)
        self.freq.setValue(float(grid[np.argmin(self.current.krad(grid))]) / 1e9)
        self._freq_typed()

    def basis(self) -> str:
        return L("模型模擬：巨原子多點干涉（參數來自 GSE 擬合）", "Model simulation: giant-atom interference (parameters from the GSE fit)")

    def frame_count(self) -> int:
        if self.model is None:
            return 1
        return self.CYCLE if self.view.currentIndex() == 0 else self.SWEEP

    def _rebuild(self) -> None:
        from .gse import wave

        if self.model is None:
            return
        if self.view.currentIndex() == 0:
            self._wave = wave(self.current, self.freq.value() * 1e9)
        else:
            lo, hi = self._range()
            self._sweep_f = np.linspace(lo, hi, self.SWEEP)
            self._sweep = [wave(self.current, f) for f in self._sweep_f]
        self._build()
        self.frame = 0
        self.changed.emit()
        self.set_frame(0)

    def _build(self) -> None:
        fig = self.main.fig
        fig.clear()
        ax = fig.add_subplot(111)
        w = self._wave if self.view.currentIndex() == 0 else self._sweep[0]
        top = max(1e-6, float(np.max([np.max(np.abs(x.field)) for x in
                                      ([self._wave] if self.view.currentIndex() == 0 else self._sweep)])))
        if self.view.currentIndex() == 0:
            ax.plot(w.x_ns, np.abs(w.field), color="#9aa3ad", lw=1, ls="--", label=L("包絡", "Envelope"))
            ax.plot(w.x_ns, -np.abs(w.field), color="#9aa3ad", lw=1, ls="--")
            self._line, = ax.plot([], [], color="#1f77b4", lw=1.6, label=L("波 Re E(x, t)", "Wave Re E(x, t)"))
        else:
            self._line, = ax.plot([], [], color="#1f77b4", lw=1.6, label="|E(x)|")
        ax.axhline(0, color="#5b6670", lw=2.5, alpha=0.5, zorder=0)                # the waveguide
        b = self.current
        biggest = max(p[0] for p in b.points) or 1
        for index, (a, tau, _phi) in enumerate(b.points):
            ax.plot([tau], [0], "o", ms=6 + 14 * a / biggest, color=self.COLOURS[0], alpha=0.85, zorder=5)
            foreground(ax.annotate(f"{index + 1}", (tau, 0), textcoords="offset points", xytext=(0, -18),
                                   ha="center", fontsize=8))
        modes = self.model.modes()
        if modes and len(modes) >= 2:                                             # the other GSE's points
            for j, mode in enumerate(modes):
                if j == self.branch.currentIndex():
                    continue
                offset = mode.points_ns[0] - modes[self.branch.currentIndex()].points_ns[0] + b.points[0][1]
                for tau in mode.points_ns:
                    ax.plot([tau - mode.points_ns[0] + offset], [0], "s", ms=8, color=self.COLOURS[(j + 1) % 4],
                            alpha=0.6, zorder=4, label=None)
        ax.set_xlim(w.x_ns[0], w.x_ns[-1])
        ax.set_ylim(-top * 1.15, top * 1.15)
        ax.set_xlabel(L("沿波導的位置（以延遲表示，ns；相對第一個耦合點）",
                        "Position along the line (as delay, ns; relative to the first coupling point)"))
        ax.set_ylabel(L("場（任意單位）", "Field (arbitrary units)"))
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(True, axis="x")
        fig.tight_layout(rect=(0, 0, 1, 0.94))
        basis_label(fig, self.basis(), model=True)
        self.main.restyle()
        self._build_side()

    def _build_side(self) -> None:
        b = self.current
        lo, hi = self._range()
        grid = np.linspace(lo, hi, 800)
        fig = self.side.fig
        fig.clear()
        ax = fig.add_subplot(111)
        if b.f_hz.size:
            ax.plot(b.f_hz / 1e9, b.krad_mhz, "o", ms=3, color="#8a8f98", label=L("量測 κ_ext", "Measured κ_ext"))
        ax.plot(grid / 1e9, b.krad(grid), color="#1f77b4", lw=1.2, label=L("模型 κ_rad", "Model κ_rad"))
        self._side_cursor = ax.axvline(self.freq.value(), color="#d62728", lw=1)
        ax.set_xlabel(L("頻率 (GHz)", "Frequency (GHz)"))
        ax.set_ylabel("MHz")
        ax.set_title(L("輻射線寬與干涉", "Radiative width and interference"), fontsize=9)
        ax.legend(loc="upper right", fontsize=7)
        ax.grid(True)
        fig.tight_layout()
        self.side.restyle()
        self.side.canvas.draw_idle()

    def set_frame(self, index: int) -> None:
        if self.model is None:
            return
        index = max(0, min(int(index), self.frame_count() - 1))
        self.frame = index
        if self.view.currentIndex() == 0:
            w = self._wave
            self._line.set_data(w.x_ns, np.real(w.field * np.exp(-2j * np.pi * index / self.CYCLE)))
            f = self.freq.value() * 1e9
        else:
            w = self._sweep[index]
            self._line.set_data(w.x_ns, np.abs(w.field))
            f = self._sweep_f[index]
            self._side_cursor.set_xdata([f / 1e9] * 2)
            self.side.canvas.draw_idle()
        self._readout(w, f)
        self.main.canvas.draw_idle()

    def _readout(self, w, f) -> None:
        from .gse import rates_at

        b = self.current
        krad = float(b.krad(f))
        peak = float(np.max(b.krad(np.linspace(*self._range(), 800)))) or 1.0
        lines = [L(f"頻率 {f / 1e9:.4f} GHz", f"Frequency {f / 1e9:.4f} GHz"),
                 L(f"κ_rad = {krad:.4g} MHz（最大值的 {krad / peak * 100:.0f} %）",
                   f"κ_rad = {krad:.4g} MHz ({krad / peak * 100:.0f} % of the largest)"),
                 L(f"{len(b.points)} 個耦合點；延遲：", f"{len(b.points)} coupling points; delays: ")
                 + ", ".join(f"{p[1]:.3g} ns" for p in b.points)]
        if krad < 0.1 * peak:
            lines.append(L("各點的波在這裡互相抵消：幾乎不輻射（暗態）。",
                           "The waves of the points cancel here: almost no radiation (dark state)."))
        rates = rates_at(self.model, f)
        if rates is not None:
            g = abs(next(iter(rates["g"].values()), 0.0))
            coll = next(iter(rates["coll"].values()), 0.0)
            topo = ", ".join(f"{k}: {v}" for k, v in self.model.topologies.items())
            lines.append(L(f"兩個 GSE：g = {g:.3g} MHz，Γ_coll = {coll:.3g} MHz（拓撲 {topo}）",
                           f"Two GSEs: g = {g:.3g} MHz, Γ_coll = {coll:.3g} MHz (topology {topo})"))
        lines.append(L("點的順序與鏡像無法由線寬決定：這是其中一種排列。",
                       "The order and mirror image of the points cannot be told from the linewidth: one arrangement."))
        self.readout.setText("\n".join(lines))

    def frame_rows(self):
        if self.model is None:
            return [], []
        w = self._wave if self.view.currentIndex() == 0 else self._sweep[self.frame]
        return (["position_ns", "Re_E", "Im_E", "abs_E"],
                [[a, v.real, v.imag, abs(v)] for a, v in zip(w.x_ns, w.field)])


# -- export --------------------------------------------------------------------------------------------------------
class VideoDialog(QDialog):
    """Folder, common name, format, frame rate, length, size, background (white by default)."""

    def __init__(self, parent, default_folder: str, background: str = "white"):
        super().__init__(parent)
        from app.analysis.yig_fitting.ui.export_dialog import remembered

        self.setWindowTitle("Export Video")
        self.setMinimumWidth(460)
        saved = remembered()
        form = QFormLayout(self)
        folder_row = QWidget()
        row = QHBoxLayout(folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.folder = QLineEdit(saved["folder"] or default_folder)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        form.addRow("Folder", folder_row)
        self.name = QLineEdit(saved["name"])
        self.name.setPlaceholderText("Optional: folder and file names start with it")
        form.addRow("Common name", self.name)
        self.format = QComboBox()
        self.format.addItems(("MP4", "GIF"))
        form.addRow("Format", self.format)
        self.fps = QComboBox()
        for value in (15, 30, 60):
            self.fps.addItem(f"{value} fps", value)
        self.fps.setCurrentIndex(1)
        form.addRow("Frame rate", self.fps)
        self.seconds = QDoubleSpinBox()
        self.seconds.setRange(1, 120)
        self.seconds.setValue(8)
        self.seconds.setSuffix(" s")
        form.addRow("Length", self.seconds)
        self.size = QComboBox()
        self.size.addItems(("720p", "1080p"))
        self.size.setCurrentIndex(1)
        form.addRow("Size", self.size)
        self.background = QComboBox()
        self.background.addItem("White", WHITE)
        self.background.addItem("Same as the screen", SCREEN)
        self.background.setCurrentIndex(max(0, self.background.findData(background)))
        form.addRow("Background", self.background)
        note = QLabel("The basis label (measured / model) is always included.")
        note.setWordWrap(True)
        form.addRow("", note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder", self.folder.text())
        if folder:
            self.folder.setText(folder)

    def _accept(self):
        from app.analysis.yig_fitting.ui.export_dialog import remember

        remember(self.folder.text().strip(), self.name.text().strip(), None)
        self.accept()


def figure_frame(figure, height_px: int, white: bool) -> np.ndarray:
    """Render ``figure`` to an RGB array ``height_px`` high (even width and height, for MP4)."""
    from app.analysis.yig_fitting.cpaep.report import white_figures

    width_in, height_in = figure.get_size_inches()
    dpi = height_px / height_in
    buffer = io.BytesIO()
    context = white_figures([figure]) if white else _nothing()
    with context:
        figure.savefig(buffer, format="rgba", dpi=dpi, facecolor="white" if white else figure.get_facecolor())
    w, h = int(round(width_in * dpi)), int(round(height_in * dpi))
    image = np.frombuffer(buffer.getvalue(), np.uint8)
    h = image.size // (4 * w)
    image = image[: w * h * 4].reshape(h, w, 4)[..., :3]
    return image[: h - h % 2, : w - w % 2]


class _nothing:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


# -- window ---------------------------------------------------------------------------------------------------------
class AnimationWindow(QMainWindow):
    closed = Signal()

    TABS = (("A", "脈衝傳播", "Pulse"), ("B", "Band gap 波傳", "Band gap"), ("C", "EP 能量交換", "EP"),
            ("D", "GSE 多點干涉", "GSE"))

    def __init__(self, viewer, start: dict | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("animationDemoWindow")
        self.viewer = viewer
        self.experiment = getattr(viewer, "experiment", None)
        self.start = dict(start or {})
        self.setWindowTitle(self._title())
        self.resize(1280, 900)
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(8, 6, 8, 6)
        self.tabs = QTabBar()
        self.tabs.setObjectName("animationTabs")
        self.tabs.setExpanding(False)
        for _tab in self.TABS:
            self.tabs.addTab("")
        self._name_tabs()
        outer.addWidget(self.tabs)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.pages = [PulsePage(self),
                      BandGapPage(self),
                      EPPage(self),
                      GSEPage(self)]
        self.settings_stack = QStackedWidget()
        for page in self.pages:
            self.stack.addWidget(page)
            box = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(page.settings)
            self.settings_stack.addWidget(box)
            page.changed.connect(lambda p=page: self._page_changed(p))
        outer.addWidget(self._build_play_bar())
        self.settings_toggle = QToolButton()
        self.settings_toggle.setText("Settings")
        self.settings_toggle.setCheckable(True)
        self.settings_toggle.setChecked(True)
        self.settings_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.settings_toggle.setArrowType(Qt.ArrowType.DownArrow)
        self.settings_toggle.toggled.connect(self._toggle_settings)
        bottom = QHBoxLayout()
        bottom.addWidget(self.settings_toggle)
        bottom.addStretch(1)
        bottom.addWidget(QLabel("Export background"))
        self.export_background = QComboBox()             # white (default) or the same as the plots on screen
        self.export_background.setObjectName("animationExportBackground")
        self.export_background.addItem("White", WHITE)
        self.export_background.addItem("Same as the screen", SCREEN)
        bottom.addWidget(self.export_background)
        self.export_video_button = QPushButton("Export Video...")
        self.export_frame_button = QPushButton("Export Frame...")
        self.export_data_button = QPushButton("Export Data...")
        for button in (self.export_video_button, self.export_frame_button, self.export_data_button):
            bottom.addWidget(button)
        outer.addLayout(bottom)
        outer.addWidget(self.settings_stack)
        self.export_video_button.clicked.connect(self.export_video)
        self.export_frame_button.clicked.connect(self.export_frame)
        self.export_data_button.clicked.connect(self.export_data)
        self.tabs.currentChanged.connect(self._show_page)
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / FPS))
        self._timer.timeout.connect(self._tick)
        self._position = 0.0
        for keys, slot in ((Qt.Key.Key_Space, self.toggle_play), (Qt.Key.Key_Left, lambda: self.step(-1)),
                           (Qt.Key.Key_Right, lambda: self.step(1)),
                           (QKeySequence.StandardKey.Save, self.export_frame),
                           (QKeySequence("Ctrl+E"), self.export_video)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(slot)
        self._show_page(0)
        try:
            from app.localization import get_localization_manager

            get_localization_manager().language_changed.connect(self._language_changed)
        except Exception:  # noqa: BLE001 - no localizer (tests, command line)
            pass

    def _language_changed(self, *_args) -> None:
        """Figure texts and tab names are written in the program language: redraw them."""
        self._name_tabs()
        for page in self.pages:
            if getattr(page, "result", None) is not None and hasattr(page, "_build"):
                page._build()
            elif isinstance(page, (EPPage, BandGapPage, GSEPage)) and page.model is not None:
                page._rebuild()
            elif isinstance(page, LoadablePage) and page.missing.isVisibleTo(page):
                page.show_missing(page.needs_text())

    def _name_tabs(self) -> None:
        for index, (code, zh, en) in enumerate(self.TABS):
            self.tabs.setTabText(index, f"{code}  {L(zh, en)}")

    def changeEvent(self, event):  # noqa: N802 - Qt API
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.LanguageChange and hasattr(self, "tabs"):
            self._name_tabs()
        super().changeEvent(event)

    def receive(self, data) -> None:
        """A fit result sent from its window ("Send to Animation Demo"): show it on its tab."""
        kind = data.get("kind") if isinstance(data, dict) else getattr(data, "kind", "ep")
        index = {"ep": 2, "bloch": 1, "gse": 3}.get(kind, 2)
        self.pages[index].receive(data)
        self.tabs.setCurrentIndex(index)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _title(self) -> str:
        name = Path(str(getattr(self.experiment, "source_path", "") or "")).name
        return f"Animation Demo (Beta) — {name}" if name else "Animation Demo (Beta)"

    # play bar
    def _build_play_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("animationPlayBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 4, 0, 4)
        self.play_button = QPushButton("Play")
        self.play_button.setObjectName("animationPlay")
        self.restart_button = QPushButton("Restart")
        self.back_button = QToolButton()
        self.back_button.setText("◀")
        self.forward_button = QToolButton()
        self.forward_button.setText("▶")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("animationTime")
        self.frame_label = QLabel("1 / 1")
        self.frame_label.setMinimumWidth(80)
        self.speed = QComboBox()
        for value in SPEEDS:
            self.speed.addItem(f"{value:g}×", value)
        self.speed.setCurrentIndex(SPEEDS.index(1.0))
        self.loop = QCheckBox("Loop")
        self.loop.setChecked(True)
        for widget in (self.play_button, self.restart_button, self.back_button, self.forward_button):
            row.addWidget(widget)
        row.addWidget(self.slider, 1)
        row.addWidget(self.frame_label)
        row.addWidget(QLabel("Speed"))
        row.addWidget(self.speed)
        row.addWidget(self.loop)
        self.play_button.clicked.connect(self.toggle_play)
        self.restart_button.clicked.connect(lambda: self.slider.setValue(0))
        self.back_button.clicked.connect(lambda: self.step(-1))
        self.forward_button.clicked.connect(lambda: self.step(1))
        self.slider.valueChanged.connect(self._slider_moved)
        return bar

    @property
    def page(self) -> AnimationPage:
        return self.pages[self.stack.currentIndex()]

    def _show_page(self, index: int) -> None:
        self.pause()
        self.stack.setCurrentIndex(index)
        self.settings_stack.setCurrentIndex(index)
        self._page_changed(self.page)

    def _toggle_settings(self, shown: bool) -> None:
        self.settings_stack.setVisible(shown)
        self.settings_toggle.setArrowType(Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow)

    def _page_changed(self, page: AnimationPage) -> None:
        if page is not self.page:
            return
        count = page.frame_count()
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, count - 1))
        self.slider.setValue(min(page.frame, count - 1))
        self.slider.blockSignals(False)
        self._position = float(self.slider.value())
        self._update_label()
        ready = count > 1
        for widget in (self.play_button, self.restart_button, self.back_button, self.forward_button, self.slider,
                       self.export_video_button):
            widget.setEnabled(ready)

    def _update_label(self) -> None:
        self.frame_label.setText(f"{self.slider.value() + 1} / {self.slider.maximum() + 1}")

    def _slider_moved(self, value: int) -> None:
        self._position = float(value)
        self.page.set_frame(value)
        self._update_label()

    def step(self, delta: int) -> None:
        self.pause()
        self.slider.setValue(max(0, min(self.slider.maximum(), self.slider.value() + delta)))

    def toggle_play(self) -> None:
        if self._timer.isActive():
            self.pause()
        elif self.slider.maximum() > 0:
            if self.slider.value() >= self.slider.maximum():
                self.slider.setValue(0)
            self._last = time.monotonic()
            self._timer.start()
            self.play_button.setText("Pause")

    def pause(self) -> None:
        self._timer.stop()
        if hasattr(self, "play_button"):
            self.play_button.setText("Play")

    def _tick(self) -> None:
        now = time.monotonic()
        elapsed, self._last = now - self._last, now
        frames = self.slider.maximum() + 1
        # one pass through every frame takes about 8 s at 1×, whatever the number of frames
        self._position += elapsed * frames / 8.0 * float(self.speed.currentData())
        if self._position > self.slider.maximum():
            if self.loop.isChecked():
                self._position = 0.0
            else:
                self._position = float(self.slider.maximum())
                self.pause()
        self.slider.setValue(int(self._position))

    # export
    def _default_folder(self) -> str:
        from app.analysis.yig_fitting.core.paths import default_output_dir

        return default_output_dir(str(getattr(self.experiment, "source_path", "") or "") or None)

    def _target(self, folder: str, name: str, suffix: str) -> str:
        from app.analysis.yig_fitting.controller import unique_path
        from app.analysis.yig_fitting.cpaep.report import prefixed

        base = os.path.join(folder, name) if name else folder
        os.makedirs(base, exist_ok=True)
        stem = Path(str(getattr(self.experiment, "source_path", "") or "animation")).stem
        file = f"{stem}_animation_{self.page.code}{suffix}"
        return unique_path(os.path.join(base, prefixed(file, name)))

    def export_video(self) -> str | None:
        page = self.page
        if page.frame_count() < 2:
            return None
        dialog = VideoDialog(self, self._default_folder(), self.export_background.currentData())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return self.write_video(dialog.folder.text().strip() or self._default_folder(), dialog.name.text().strip(),
                                dialog.format.currentText(), int(dialog.fps.currentData()), dialog.seconds.value(),
                                720 if dialog.size.currentText() == "720p" else 1080, dialog.background.currentData() == WHITE)

    def write_video(self, folder, name, kind, fps, seconds, height, white) -> str:
        from app.core.animation_export import encode_mp4

        self.pause()
        page = self.page
        count = page.frame_count()
        total = max(2, int(round(fps * seconds)))
        keep = page.frame
        path = self._target(folder, name, ".gif" if kind == "GIF" else ".mp4")
        figure = page.main.fig

        def frames():
            for k in range(total):
                page.set_frame(int(round(k * (count - 1) / (total - 1))))
                yield figure_frame(figure, height, white)

        try:
            if kind == "GIF":
                from PIL import Image

                images = [Image.fromarray(frame) for frame in frames()]
                images[0].save(path, save_all=True, append_images=images[1:], loop=0,
                               duration=max(20, int(round(1000 / fps))))
            else:
                encode_mp4(frames(), path, fps=fps)
        finally:
            page.set_frame(keep)
        return path

    def export_frame(self) -> str | None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Frame", self._target(self._default_folder(), "", ".png"),
                                              "PNG (*.png);;PDF (*.pdf)")
        if not path:
            return None
        from app.analysis.yig_fitting.cpaep.report import white_figures

        figure = self.page.main.fig
        if self.export_background.currentData() == WHITE:
            with white_figures([figure]):
                figure.savefig(path, dpi=200, facecolor="white")
        else:
            figure.savefig(path, dpi=200, facecolor=figure.get_facecolor())     # as on the screen
        return path

    def export_data(self) -> str | None:
        headers, rows = self.page.frame_rows()
        if not rows:
            return None
        path, _ = QFileDialog.getSaveFileName(self, "Export Data", self._target(self._default_folder(), "", ".csv"),
                                              "CSV (*.csv)")
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([f"# {self.page.basis()}"])
            writer.writerow(headers)
            writer.writerows(rows)
        return path

    def closeEvent(self, event):  # noqa: N802 - Qt API
        self.pause()
        super().closeEvent(event)
        self.closed.emit()
