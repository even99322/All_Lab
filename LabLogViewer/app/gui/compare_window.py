"""Compare Traces: overlay, difference or ratio of 1D traces from one or several HDF5 files.

Read-only: files are opened with the normal reader and nothing is ever written back.

v1.0.11: traces are read on a background thread (one at a time, newest request wins) through a
byte-limited cache, so the window never freezes while a large file is read, and changing the X
axis, an index, the view or the X / Y handling does not read the file again. Changes are
gathered for 150 ms before a redraw."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from app.core import compare as cmp
from app.core.cache import CachedExperiment, LRUDataCache
from app.core.data_model import Experiment, SliceError
from app.core.hdf5_reader import HDF5ReadError
from app.core.labber_parser import load_experiment
from app.plotting.complex_transform import VALID_TRANSFORMS

COLORS = ("#0A84FF", "#FF9F0A", "#30D158", "#FF453A", "#BF5AF2", "#64D2FF")
MAX_TRACES = 6
VIEWS = (("Overlay", "overlay"), ("Stacked (own X axes)", "stacked"),
         ("Difference (− reference)", "difference"), ("Ratio (÷ reference)", "ratio"),
         ("Complex ratio S ÷ S reference", "complex_ratio"))
X_MODES = (("Native X values", "native"), ("Shared X range", "overlap"),
           ("Ignore X values (shape only)", "index"), ("Fixed step", "fixed_step"),
           ("Align by resonance (detuning)", "resonance"))
REDRAW_DELAY_MS = 150
CACHE_BYTES = 384 * 1024 * 1024          # full channel arrays kept for this window (oldest dropped first)
Y_MODES = (("Y as measured", "none"), ("Scale to 0 … 1", "minmax"),
           ("Zero mean, unit spread", "zscore"), ("Divide by largest |Y|", "max"))


def _label(name: str, unit: str | None) -> str:
    return f"{name} ({unit})" if unit else name


def _range_for(values):
    low = min(float(np.min(v)) for v in values)
    high = max(float(np.max(v)) for v in values)
    if high == low:
        padding = max(abs(low)*0.05, 1.0)
        return low-padding, high+padding
    return low, high


class _SecondaryAxis(pg.AxisItem):
    """A second Y scale in the same ViewBox, so both traces share X."""

    def __init__(self, primary_range, secondary_range):
        self.primary_origin = primary_range[0]
        self.secondary_origin = secondary_range[0]
        self.ratio = ((secondary_range[1]-secondary_range[0]) /
                      (primary_range[1]-primary_range[0]))
        super().__init__(orientation="right")
        self.enableAutoSIPrefix(False)

    def to_plot(self, values):
        return self.primary_origin + (values-self.secondary_origin)/self.ratio

    def from_plot(self, values):
        return self.secondary_origin + (values-self.primary_origin)*self.ratio

    def tickValues(self, minVal, maxVal, size):  # noqa: N802 - pyqtgraph API
        return [(spacing/self.ratio, [self.to_plot(value) for value in values])
                for spacing, values in super().tickValues(self.from_plot(minVal), self.from_plot(maxVal), size)]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 - pyqtgraph API
        return super().tickStrings([self.from_plot(value) for value in values], scale, spacing*self.ratio)


class _ComparePlots(pg.GraphicsLayoutWidget):
    """Plot area that follows Settings > Appearance > Scientific Plot Appearance like every other plot."""

    def __init__(self):
        super().__init__()
        from app.theme import WHITE_PLOT
        self._colors = WHITE_PLOT
        self.setBackground(self._colors.plot_background)

    def apply_scientific_plot_appearance(self, colors=None) -> None:
        if colors is not None:
            self._colors = colors
        colors = self._colors
        self.setBackground(colors.plot_background)
        for item in self.ci.items:
            if not isinstance(item, pg.PlotItem):
                continue
            for name in ("bottom", "left", "top", "right"):
                axis = item.getAxis(name)
                axis.setPen(colors.secondary)
                axis.setTextPen(colors.text)
                label = getattr(axis, "label", None)
                if label is not None and hasattr(label, "setColor"):
                    label.setColor(colors.text)
                axis.setGrid(75)
            if item.legend is not None:
                item.legend.setLabelTextColor(colors.text)
                for _sample, label in item.legend.items:
                    label.setText(label.text)
            if hasattr(item.titleLabel, "setAttr"):
                item.titleLabel.setAttr("color", colors.text)
        self.update()


class _TraceRow(QGroupBox):
    """One trace: which file, channel, quantity (I/Q/phase...), X dimension and the fixed positions."""

    def __init__(self, window: "CompareWindow", number: int):
        super().__init__(f"Trace {number}")
        self.window = window
        self.number = number
        self.dim_spins: dict[str, QSpinBox] = {}
        form = QFormLayout(self)
        self.file_combo = QComboBox()
        self.channel_combo = QComboBox()
        self.transform_combo = QComboBox()
        self.x_combo = QComboBox()
        self.dims_host = QWidget()
        self.dims_form = QFormLayout(self.dims_host)
        self.dims_form.setContentsMargins(0, 0, 0, 0)
        form.addRow("File", self.file_combo)
        form.addRow("Channel", self.channel_combo)
        form.addRow("Quantity", self.transform_combo)
        form.addRow("X axis", self.x_combo)
        form.addRow(self.dims_host)
        self.file_combo.currentIndexChanged.connect(self._file_changed)
        self.channel_combo.currentIndexChanged.connect(self._channel_changed)
        self.x_combo.currentIndexChanged.connect(self._x_changed)
        self.transform_combo.currentIndexChanged.connect(window.schedule_plot)
        self.refresh_files()

    @property
    def experiment(self) -> Experiment | None:
        return self.window.experiment_at(self.file_combo.currentData())

    def refresh_files(self) -> None:
        current = self.file_combo.currentData()
        self.file_combo.blockSignals(True)
        self.file_combo.clear()
        for key, (name, _exp) in self.window.files.items():
            self.file_combo.addItem(name, key)
        index = self.file_combo.findData(current)
        self.file_combo.setCurrentIndex(max(index, 0) if self.file_combo.count() else -1)
        self.file_combo.blockSignals(False)
        self._file_changed()

    def _file_changed(self) -> None:
        experiment = self.experiment
        previous = self.channel_combo.currentText()
        self.channel_combo.blockSignals(True)
        self.channel_combo.clear()
        if experiment is not None:
            names = [n for n in experiment.log_channel_names if n in experiment.channels]
            self.channel_combo.addItems(names)
            if previous in names:
                self.channel_combo.setCurrentText(previous)
        self.channel_combo.blockSignals(False)
        self._channel_changed()

    def _channel_changed(self) -> None:
        experiment, channel = self.experiment, self.channel_combo.currentText()
        self.transform_combo.blockSignals(True)
        previous = self.transform_combo.currentText()
        self.transform_combo.clear()
        self.x_combo.blockSignals(True)
        self.x_combo.clear()
        self._dims = []
        if experiment is not None and channel:
            info = experiment.channels[channel]
            self.transform_combo.addItems(
                [t for t in VALID_TRANSFORMS if t != "raw"] if info.is_vector or info.is_complex else ["raw"])
            if previous in [self.transform_combo.itemText(i) for i in range(self.transform_combo.count())]:
                self.transform_combo.setCurrentText(previous)
            try:
                self._dims = experiment.list_dimensions(channel)
            except Exception:
                self._dims = []
            self.x_combo.addItems([d.name for d in self._dims])
        self.transform_combo.blockSignals(False)
        self.x_combo.blockSignals(False)
        self._x_changed()

    def _x_changed(self) -> None:
        while self.dims_form.rowCount():
            self.dims_form.removeRow(0)
        self.dim_spins = {}
        x_name = self.x_combo.currentText()
        for dim in self._dims:
            if dim.name == x_name or dim.size < 2:
                continue
            spin = QSpinBox()
            spin.setRange(0, dim.size - 1)
            spin.setToolTip(f"{dim.name}: 0 … {dim.size - 1}")
            spin.valueChanged.connect(self.window.schedule_plot)
            self.dim_spins[dim.name] = spin
            self.dims_form.addRow(f"{dim.name} index", spin)
        self.window.schedule_plot()

    def request(self) -> dict:
        """What to read (GUI thread only): plain values a worker thread can use safely."""
        experiment, channel = self.experiment, self.channel_combo.currentText()
        if experiment is None or not channel:
            raise cmp.CompareError("Choose a file and a channel for every trace.")
        return {"key": self.file_combo.currentData(), "file": self.file_combo.currentText(), "complex": False,
                "channel": channel, "x": self.x_combo.currentText(),
                "fixed": {name: spin.value() for name, spin in self.dim_spins.items()},
                "transform": self.transform_combo.currentText() or "raw"}

    def read_trace(self) -> cmp.Trace:
        """Synchronous read (kept for scripts and tests); the window itself reads in the background."""
        return load_trace(self.request(), self.window.cached_experiment(self.file_combo.currentData()))


def load_trace(request: dict, experiment) -> cmp.Trace:
    """Read one trace (any thread). ``experiment`` is normally a CachedExperiment, so the whole channel is
    read from the file once and every later X axis / index / view change only re-indexes it in memory."""
    if experiment is None:
        raise cmp.CompareError("The file of a trace is no longer open.")
    channel, transform, fixed = request["channel"], request["transform"], request["fixed"]
    try:
        data = experiment.get_nd_slice(channel, request["x"], None, fixed, transform)
    except SliceError as error:
        raise cmp.CompareError(str(error)) from error
    name = f"{request['file']} · {channel} · {transform}"
    if fixed:
        name += " @ " + ", ".join(f"{k}#{v}" for k, v in fixed.items())
    unit = {"magnitude_db": "dB", "phase_deg": "deg", "phase_rad": "rad"}.get(transform, data.z_unit)
    z = None
    if request.get("complex"):                          # complex ratio / resonance alignment need the raw S
        raw = experiment.get_nd_slice(channel, request["x"], None, fixed, "raw") if transform != "raw" else data
        values = np.asarray(raw.y_values)
        z = values if np.iscomplexobj(values) else None
    return cmp.Trace(np.asarray(data.x_values, float), np.asarray(np.real(data.y_values), float),
                     data.x_name, data.x_unit, channel, unit, name, z)


class _FileCache:
    """The window's shared LRU cache seen through one file's namespace (keys never collide across files)."""

    def __init__(self, cache: LRUDataCache, namespace):
        self._cache, self._namespace = cache, namespace

    def get(self, key):
        return self._cache.get((self._namespace, key))

    def put(self, key, value) -> None:
        self._cache.put((self._namespace, key), value)

    def clear(self) -> None:
        self._cache.clear()


class _LoadSignals(QObject):
    done = Signal(int, object, str)          # generation, traces (or None), error text


class _LoadJob(QRunnable):
    """Reads every trace of one redraw; a newer redraw makes this result obsolete."""

    def __init__(self, generation: int, requests: list, experiments: dict, signals: _LoadSignals):
        super().__init__()
        self.generation, self.requests, self.experiments, self.signals = generation, requests, experiments, signals

    def run(self) -> None:
        try:
            traces = [load_trace(request, self.experiments.get(request["key"])) for request in self.requests]
            self.signals.done.emit(self.generation, traces, "")
        except (cmp.CompareError, HDF5ReadError, OSError) as error:
            self.signals.done.emit(self.generation, None, str(error))
        except Exception as error:                       # never let a read error escape the thread
            self.signals.done.emit(self.generation, None, f"{type(error).__name__}: {error}")


class CompareWindow(QMainWindow):
    def __init__(self, experiment: Experiment | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Compare Traces (Beta)")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(1180, 760)
        self.files: dict[str, tuple[str, Experiment]] = {}
        self._owned: list[Experiment] = []
        self.rows: list[_TraceRow] = []
        self._pending = False
        self._closed = False
        self._cache = LRUDataCache(CACHE_BYTES)
        self._cached: dict[str, CachedExperiment] = {}
        self._generation = 0
        self._loading = False
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)                  # one read at a time; the newest result is drawn
        self._load_signals = _LoadSignals()
        self._load_signals.done.connect(self._loaded)
        self._redraw_timer = QTimer(self)
        self._redraw_timer.setSingleShot(True)
        self._redraw_timer.setInterval(REDRAW_DELAY_MS)
        self._redraw_timer.timeout.connect(self._redraw)
        # Child timers only: they die with the window (a singleShot with a callable fired after the window was
        # deleted and crashed the process in testing).
        self._loading_timer = QTimer(self)
        self._loading_timer.setSingleShot(True)
        self._loading_timer.setInterval(300)
        self._loading_timer.timeout.connect(self._show_loading)

        # v1.0.11: two tabs share the open files: trace comparison and the resonance-matched comparison
        self.tabs = QTabWidget()
        self.tabs.setObjectName("compareTabs")
        self.setCentralWidget(self.tabs)
        central = QWidget()
        self.tabs.addTab(central, "Trace comparison")
        outer = QHBoxLayout(central)
        side_host = QWidget()
        side = QVBoxLayout(side_host)
        side_host.setFixedWidth(360)

        buttons = QHBoxLayout()
        self.open_button = QPushButton("Open file...")
        self.add_button = QPushButton("Add trace")
        self.remove_button = QPushButton("Remove last trace")
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        side.addLayout(buttons)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.rows_host = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.addStretch(1)
        scroll.setWidget(self.rows_host)
        side.addWidget(scroll, 1)

        options = QGroupBox("Comparison")
        opt = QFormLayout(options)
        self.view_combo = QComboBox()
        for text, value in VIEWS:
            self.view_combo.addItem(text, value)
        self.x_mode_combo = QComboBox()
        for text, value in X_MODES:
            self.x_mode_combo.addItem(text, value)
        self.y_mode_combo = QComboBox()
        for text, value in Y_MODES:
            self.y_mode_combo.addItem(text, value)
        self.step_spin = QDoubleSpinBox()
        self.step_spin.setDecimals(9)
        self.step_spin.setRange(1e-12, 1e12)
        self.step_spin.setValue(1.0)
        self.link_x_check = QCheckBox("Link X axes in stacked view")
        self.link_x_check.setChecked(True)
        self.reference_combo = QComboBox()              # v1.0.11: difference / ratios are taken against it
        self.reference_combo.setObjectName("compareReference")
        opt.addRow("Reference", self.reference_combo)
        opt.addRow("View", self.view_combo)
        opt.addRow("X handling", self.x_mode_combo)
        opt.addRow("Step", self.step_spin)
        opt.addRow("Y handling", self.y_mode_combo)
        opt.addRow(self.link_x_check)
        self._options_form = opt
        side.addWidget(options)
        self.note_label = QLabel("")
        self.note_label.setObjectName("compareNotes")
        self.note_label.setWordWrap(True)
        side.addWidget(self.note_label)
        outer.addWidget(side_host)

        self.plot_host = QWidget()
        self.plot_layout = QVBoxLayout(self.plot_host)
        self.plot_layout.setContentsMargins(0, 0, 0, 0)
        self.graph = _ComparePlots()
        self.plot_layout.addWidget(self.graph)
        outer.addWidget(self.plot_host, 1)

        self.open_button.clicked.connect(self.open_file_dialog)
        self.add_button.clicked.connect(self.add_row)
        self.remove_button.clicked.connect(self.remove_row)
        for combo in (self.view_combo, self.x_mode_combo, self.y_mode_combo):
            combo.currentIndexChanged.connect(self.schedule_plot)
        self.step_spin.valueChanged.connect(self.schedule_plot)
        self.x_mode_combo.currentIndexChanged.connect(self._sync_enabled)
        self.view_combo.currentIndexChanged.connect(self._sync_enabled)
        self._sync_enabled()
        self.link_x_check.toggled.connect(self.schedule_plot)
        self.reference_combo.currentIndexChanged.connect(self.schedule_plot)

        if experiment is not None:
            source = str(experiment.source_path)
            try:
                # A compare window can outlive the file selected in its Viewer.
                independent = load_experiment(source) if Path(source).is_file() else None
            except (OSError, ValueError, HDF5ReadError):
                independent = None
            self.add_experiment(independent if independent is not None else experiment,
                                own=independent is not None)
        from app.gui.compare_resonance_panel import ResonanceComparePanel

        self.resonance = ResonanceComparePanel(self)
        self.tabs.addTab(self.resonance, "Resonance-matched comparison")
        self.add_row()
        self.add_row()
        if len(self.rows) == 2 and self.rows[0].channel_combo.count() > 1:
            self.rows[1].channel_combo.setCurrentIndex(1)
        self.schedule_plot()

    def _sync_enabled(self, *_args) -> None:
        """Only the options that apply are shown (v1.0.11: hidden, not greyed out)."""
        view = self.view_combo.currentData()
        self._options_form.setRowVisible(self.step_spin, self.x_mode_combo.currentData() == "fixed_step")
        self._options_form.setRowVisible(self.link_x_check, view == "stacked")
        self._options_form.setRowVisible(self.reference_combo, view in ("difference", "ratio", "complex_ratio"))

    # ---- files ---------------------------------------------------------------

    def experiment_at(self, key) -> Experiment | None:
        item = self.files.get(key)
        return item[1] if item else None

    def cached_experiment(self, key) -> CachedExperiment | None:
        experiment = self.experiment_at(key)
        if experiment is None:
            return None
        cached = self._cached.get(key)
        if cached is None or cached.experiment is not experiment:
            # one byte budget for the window, but every file keeps its own keys
            cached = self._cached[key] = CachedExperiment(experiment, _FileCache(self._cache, key))
        return cached

    def add_experiment(self, experiment: Experiment, own: bool = True) -> str:
        key = experiment.data_identity or experiment.source_path
        if key in self.files:
            if own and self.files[key][1] is not experiment:
                experiment.close()
            return key
        name = Path(experiment.source_path).name
        names = [n for n, _ in self.files.values()]
        label = name if name not in names else f"{name} ({len(names) + 1})"
        self.files[key] = (label, experiment)
        if own:
            self._owned.append(experiment)
        for row in self.rows:
            row.refresh_files()
        if getattr(self, "resonance", None) is not None:
            self.resonance.refresh_files()
        return key

    def open_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open measurement log", "", "Measurement logs (*.hdf5 *.h5 *.nc);;All files (*)")
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        try:
            experiment = load_experiment(path)
        except Exception as error:
            QMessageBox.warning(self, "Cannot open file", f"{type(error).__name__}: {error}")
            return False
        self.add_experiment(experiment)
        return True

    # ---- rows ----------------------------------------------------------------

    def add_row(self) -> None:
        if len(self.rows) >= MAX_TRACES:
            return
        row = _TraceRow(self, len(self.rows) + 1)
        if self.rows and self.rows[-1].file_combo.currentData() is not None:
            row.file_combo.setCurrentIndex(self.rows[-1].file_combo.currentIndex())
        self.rows.append(row)
        self.rows_layout.insertWidget(self.rows_layout.count() - 1, row)
        from app.localization import get_localization_manager

        manager = get_localization_manager()
        if manager is not None:
            manager.retranslate_tree(row)                # a row added while the window is open speaks its language
        self._sync_references()
        self.schedule_plot()

    def remove_row(self) -> None:
        if len(self.rows) <= 1:
            return
        row = self.rows.pop()
        self.rows_layout.removeWidget(row)
        row.deleteLater()
        self._sync_references()
        self.schedule_plot()

    def _sync_references(self) -> None:
        current = max(0, self.reference_combo.currentIndex())
        self.reference_combo.blockSignals(True)
        self.reference_combo.clear()
        for row in self.rows:
            self.reference_combo.addItem(row.title(), row.number - 1)      # the row's own title
        self.reference_combo.setCurrentIndex(min(current, len(self.rows) - 1))
        self.reference_combo.blockSignals(False)

    def _needs_complex(self) -> bool:
        return (self.view_combo.currentData() == "complex_ratio"
                or self.x_mode_combo.currentData() == "resonance")

    # ---- plotting --------------------------------------------------------------

    def schedule_plot(self, *_args) -> None:
        if self._closed:
            return
        self._pending = True
        self._redraw_timer.start()                       # restart: a burst of changes gives one redraw

    def _redraw(self) -> None:
        """Start reading the traces in the background; _loaded draws them."""
        self._pending = False
        if self._closed:
            return
        try:
            requests = [dict(row.request(), complex=self._needs_complex()) for row in self.rows]
        except cmp.CompareError as error:
            self.note_label.setText(str(error))
            return
        experiments = {request["key"]: self.cached_experiment(request["key"]) for request in requests}
        self._generation += 1
        self._loading = True
        self._loading_timer.start()
        self._pool.start(_LoadJob(self._generation, requests, experiments, self._load_signals))

    def redraw_now(self) -> None:
        """Read and draw at once on this thread (scripts and tests)."""
        self._redraw_timer.stop()
        self._pending = False
        self._generation += 1
        try:
            traces = [load_trace(dict(row.request(), complex=self._needs_complex()),
                                 self.cached_experiment(row.file_combo.currentData())) for row in self.rows]
        except (cmp.CompareError, HDF5ReadError, OSError) as error:
            self.note_label.setText(str(error))
            return
        self._loading = False
        self._draw_traces(traces)

    def _show_loading(self) -> None:
        if self._loading and not self._closed:
            self.note_label.setText("Reading data…")

    def _loaded(self, generation: int, traces, error: str) -> None:
        if self._closed or generation != self._generation:
            return                                       # a newer request is on its way
        self._loading = False
        if traces is None:
            self.note_label.setText(error)
            return
        self._draw_traces(traces)

    def _draw_traces(self, traces: list) -> None:
        self.graph.clear()
        try:
            notes = self._draw(traces)
        except cmp.CompareError as error:
            self.note_label.setText(str(error))
            return
        except (ValueError, FloatingPointError) as error:       # e.g. a trace with no finite values
            self.note_label.setText(f"Cannot draw these traces: {error}")
            return
        finally:
            self.graph.apply_scientific_plot_appearance()
        self.note_label.setText("\n".join(notes))

    def _grid_for(self, traces: list[cmp.Trace], x_mode: str):
        """Per-trace (x, y) after the chosen X handling; native keeps the measured X."""
        if x_mode == "native":
            return [cmp._clean(t) for t in traces], False, []
        first = traces[0]
        out, notes, is_index = [], [], x_mode == "index"
        if x_mode == "index":
            n = max(cmp._clean(t)[0].size for t in traces)
            grid = np.linspace(0.0, 1.0, n)
            for t in traces:
                x, y = cmp._clean(t)
                out.append((grid, np.interp(grid, np.linspace(0.0, 1.0, x.size), y)))
            notes.append("X values ignored: every trace is stretched to the same length.")
            return out, True, notes
        low = max(cmp._clean(t)[0][0] for t in traces)
        high = min(cmp._clean(t)[0][-1] for t in traces)
        if not high > low:
            raise cmp.CompareError("The traces have no X range in common. Use 'Ignore X values' "
                                   "or 'Native X values'.")
        if x_mode == "fixed_step":
            step = self.step_spin.value()
            count = int(np.floor((high - low) / step + 1e-9)) + 1
            if count < 2:
                raise cmp.CompareError("The step is larger than the shared X range.")
            if count > 2_000_000:
                raise cmp.CompareError("The step is too small: it would create more than 2 million points.")
            grid = low + step * np.arange(count)
        else:
            x0 = cmp._clean(first)[0]
            grid = x0[(x0 >= low) & (x0 <= high)]
            if grid.size < 2:
                grid = np.linspace(low, high, 2)
        for t in traces:
            x, y = cmp._clean(t)
            out.append((grid, np.interp(grid, x, y)))
        return out, False, notes

    def _draw(self, traces: list[cmp.Trace]) -> list[str]:
        view = self.view_combo.currentData()
        x_mode = self.x_mode_combo.currentData()
        y_mode = self.y_mode_combo.currentData()
        notes: list[str] = []
        if x_mode == "resonance":
            traces = [cmp.align_by_resonance(t) for t in traces]
            notes.append("X: detuning from each trace's own deepest dip.")
            x_mode = "overlap"
        reference_index = min(max(self.reference_combo.currentIndex(), 0), len(traces) - 1)
        reference = traces[reference_index]
        others = [(i, t) for i, t in enumerate(traces) if i != reference_index]
        for _i, other in others:
            notes += [n for n in cmp.compatibility_notes(reference, other) if n not in notes]
        if view in ("difference", "ratio", "complex_ratio") and not others:
            raise cmp.CompareError("Comparing with the reference needs at least two traces.")
        if view == "complex_ratio":
            magnitude_plot = self.graph.addPlot(row=0, col=0)
            phase_plot = self.graph.addPlot(row=1, col=0)
            phase_plot.setXLink(magnitude_plot)
            x_title = _label(reference.x_label, reference.x_unit)
            self._style(magnitude_plot, x_title, "|S ÷ S ref| (dB)")
            self._style(phase_plot, x_title, "Phase of S ÷ S ref (deg)")
            magnitude_plot.addLegend(offset=(10, 10))
            for i, other in others:
                x, db, phase = cmp.complex_ratio(reference, other)
                pen = pg.mkPen(COLORS[i % len(COLORS)], width=2)
                magnitude_plot.plot(x, db, pen=pen, name=other.name)
                phase_plot.plot(x, phase, pen=pen)
            for plot in (magnitude_plot, phase_plot):
                plot.addLine(y=0, pen=pg.mkPen("#8E8E93", style=Qt.PenStyle.DashLine))
            return notes
        if view in ("difference", "ratio"):
            mode = "overlap" if x_mode == "native" else x_mode
            plot = self.graph.addPlot()
            plot.addLegend(offset=(10, 10))
            x_is_index = False
            for i, other in others:
                aligned = cmp.align(other, reference, mode, step=self.step_spin.value())
                notes += [n for n in aligned.notes if n not in notes]
                x_is_index = aligned.x_is_index
                plot.plot(aligned.x, cmp.combine(aligned, view, y_mode), pen=pg.mkPen(COLORS[i % len(COLORS)], width=2),
                          name=other.name)
            self._style(plot, "Position (0 … 1)" if x_is_index else _label(reference.x_label, reference.x_unit),
                        ("Difference" if view == "difference" else "Ratio") + (
                            f" ({reference.y_unit})" if view == "difference" and y_mode == "none" and reference.y_unit else ""))
            if view == "difference":
                plot.addLine(y=0, pen=pg.mkPen("#8E8E93", style=Qt.PenStyle.DashLine))
            return notes
        pairs, is_index, extra = self._grid_for(traces, x_mode)
        notes += extra
        ys = [cmp.normalise(y, y_mode) for _x, y in pairs]
        xs = [x for x, _y in pairs]
        x_title = "Position (0 … 1)" if is_index else _label(traces[0].x_label, traces[0].x_unit)
        if view == "stacked":
            previous = None
            for i, (t, x, y) in enumerate(zip(traces, xs, ys)):
                plot = self.graph.addPlot(row=i, col=0)
                self._style(plot, x_title if is_index else _label(t.x_label, t.x_unit),
                            _label(t.y_label, t.y_unit if y_mode == "none" else None))
                plot.plot(x, y, pen=pg.mkPen(COLORS[i % len(COLORS)], width=2))
                plot.setTitle(t.name)
                if previous is not None and self.link_x_check.isChecked():
                    plot.setXLink(previous)
                previous = plot
            return notes
        units = []
        for t in traces:
            u = t.y_unit or ""
            if u not in units:
                units.append(u)
        if y_mode != "none":
            units = [""]
        if len(units) > 2:
            raise cmp.CompareError("The traces have more than two different Y units. "
                                   "Choose a Y handling that scales them, or compare fewer quantities.")
        secondary = None
        if len(units) == 2:
            primary_values = [y for t, y in zip(traces, ys) if (t.y_unit or "") == units[0]]
            secondary_values = [y for t, y in zip(traces, ys) if (t.y_unit or "") == units[1]]
            secondary = _SecondaryAxis(_range_for(primary_values), _range_for(secondary_values))
        plot = self.graph.addPlot(axisItems={"right": secondary} if secondary is not None else None)
        self._style(plot, x_title, _label("", units[0]) if y_mode == "none" and units[0] else
                    ("Scaled Y" if y_mode != "none" else "Y"))
        plot.addLegend(offset=(10, 10))
        if secondary is not None:
            plot.showAxis("right")
            secondary.setLabel(units[1] or "Y")
        for i, (t, x, y) in enumerate(zip(traces, xs, ys)):
            pen = pg.mkPen(COLORS[i % len(COLORS)], width=2)
            if secondary is not None and (t.y_unit or "") == units[1]:
                y = secondary.to_plot(y)
            plot.plot(x, y, pen=pen, name=t.name)
        return notes

    @staticmethod
    def _style(plot, x_title: str, y_title: str) -> None:
        from app.localization.manager import translate_for_display

        plot.showGrid(x=True, y=True, alpha=0.25)
        plot.setLabel("bottom", translate_for_display(x_title))
        plot.setLabel("left", translate_for_display(y_title))

    def closeEvent(self, event) -> None:
        self._closed = True
        self._loading_timer.stop()
        if getattr(self, "resonance", None) is not None:
            self.resonance.shutdown()                    # an analysis / export in progress ends first
        self._redraw_timer.stop()
        self._pool.clear()
        self._pool.waitForDone(10000)                   # a read in progress finishes before files close
        self._cache.clear()
        self._cached.clear()
        self.graph.clear()
        for experiment in self._owned:
            try:
                experiment.close()
            except Exception:
                pass
        self._owned.clear()
        super().closeEvent(event)
