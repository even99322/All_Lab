"""Single-trace refinement within EP."""

from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from app.core.transform_store import TransformSpec, default_transforms

from app.palette import STATUS
from ..core.ep_scaling import FREQUENCY_UNITS, MODELS, Settings, analyze, prepare_trace, suggest_bounds
from ..core.ep_scaling_report import ScalingReport, format_report, write_csv
from ..cpaep.preprocess import NORMALISATIONS
from .ep_scaling_plot import EPScalingPlot


THEORY = """Theory and interpretation

Use the excitation frequency and the scattering channel that represents the zero under study. A first-order zero has amplitude proportional to f − f₀, so power scales as (f − f₀)². For a second-order zero, amplitude starts at order two and power scales as (f − f₀)⁴.

The models are the CPA-EP line family (the same as the standard analysis §4), written with the small-detuning coefficient A. With δ = f − f₀ (MHz), the pole pair p(δ) = (δ + iΓ)² − s², s = s_r + i·q·Γ, and u = δ²·|p(0)|/|p(δ)|:

Quadratic   P = P₀ + (1 + b₁δ) · A·u
Quartic     P = P₀ + (1 + b₁δ) · A·u²
Free        P = P₀ + (1 + b₁δ) · A·u^(n/2)
Mixed       P = P₀ + (1 + b₁δ) · (A₂·u + A₄·u²)

Near the zero u ≈ δ², so every model is the local law P₀ + A|δ|ⁿ; u saturates towards the poles, so the whole dip can be fitted (a bare power law over a finite window reads n too low). b₁ is the tilt of the line: real dips are not symmetric, and a symmetric model pulls f₀ to one side, after which the two sides read different n. s splits the pole pair. The bare law (u = δ²) is fitted too and kept unless the pole family is better by AICc (the report says which). For linear power P₀ is kept ≥ 0. The default range is ±1.5 half-depth widths around the dip.

The displayed center is in GHz. The fit uses MHz detuning internally. Compare residuals, AICc and BIC from the same samples.

Log–Log plots divide out the tilt and the poles: y = (P − P₀)/(1 + b₁δ) against δ_eff = √u, so the law is one straight line of slope n over the whole dip. σ is the noise of the samples themselves (from their second differences); points within 3σ of P₀ are hollow and left out of the slopes.

The window sweep repeats the free exponent fit on one trace at different half-widths, with Γ, s and b₁ held at the full-range fit. Look for a stable region with a narrow interval. An invalid window receives no numerical exponent.

Complex Taylor fits Re and Im together at the selected model’s center. A second-order zero is consistent with C₀ and C₁ close to zero and C₂ distinguishable from zero. Phase alignment rotates C₂ onto the real axis. Check for reference-plane and noise effects.

Raw / Original preserves the file values. As in the Viewer, the Transform is applied before the X and Y equations. Equations start with the file's frequency units and the selected Transform's Y values. For a power fit on complex S parameters, select Linear power (|S|²). The complex diagnostic uses the original complex amplitudes. Quartic scaling is one piece of evidence for a second-order zero."""

_SOURCE_UNITS = {unit.casefold(): value for unit, value in FREQUENCY_UNITS.items()}


def frequency_channels(experiment):
    return {name: meta for name, meta in experiment.vector_traces.items()
            if "freq" in (meta.x_name or "").casefold() or (meta.x_unit or "").strip().casefold() in _SOURCE_UNITS}


class _Signals(QObject):
    finished = Signal(int, object, str)


class _FitJob(QRunnable):
    def __init__(self, generation, trace, settings):
        super().__init__()
        self.generation, self.trace, self.settings = generation, trace, settings
        self.signals = _Signals()

    def run(self):
        try:
            result = analyze(self.trace, self.settings)
        except Exception as error:
            self.signals.finished.emit(self.generation, None, str(error))
        else:
            self.signals.finished.emit(self.generation, result, "")


class EPScalingPanel(QWidget):
    back_requested = Signal()

    def __init__(self, experiment, viewer_selection, parent=None, *, transforms=None, attach_report=None,
                 reference=None):
        super().__init__(parent)
        self.setObjectName("epScalingPanel")
        self.experiment = experiment
        self.viewer_selection = viewer_selection
        self.reference = reference or (lambda: None)     # the §4 result shown in the standard analysis (v1.1.0)
        self.attach_report = attach_report
        self.transforms = default_transforms() if transforms is None else transforms
        self.channels = frequency_channels(experiment)
        self.trace = self.result = self.raw = None
        self.quartic_bundle = None
        self.formulas = ("", "")
        self.frequency_seeded = False
        self.active = self.started = self.busy = False
        self.generation = 0
        self.timer = QTimer(self, interval=180, singleShot=True)
        self.timer.timeout.connect(self._run)
        self._build()

    @staticmethod
    def _combo(entries):
        box = QComboBox()
        for key, label in entries.items():
            box.addItem(label, key)
        return box

    @staticmethod
    def _frequency_box():
        box = QDoubleSpinBox()
        box.setDecimals(10)
        box.setRange(-1e5, 1e5)
        box.setSingleStep(0.0001)
        box.setSuffix(" GHz")
        box.setKeyboardTracking(False)
        return box

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        controls = QWidget()
        left = QVBoxLayout(controls)
        if self.attach_report is not None:
            self.back = QPushButton("返回標準分析")
            self.back.clicked.connect(self.back_requested)
            left.addWidget(self.back)
        self.enabled = QCheckBox("Enable EP Scaling Fitting", checked=True)
        left.addWidget(self.enabled)
        data = QGroupBox("Single trace")
        data_form = QFormLayout(data)
        self.channel = self._combo({name: name for name in self.channels})
        self.entry = QSpinBox(minimum=1, maximum=1, keyboardTracking=False)
        self.from_viewer = QPushButton("Use Viewer Trace")
        self.use_ep_input = QCheckBox("使用 §4 背景處理後的資料")
        self.use_ep_input.hide()
        self.standard_result = QLabel(wordWrap=True)
        self.standard_result.hide()
        # v1.1.0: which trace this is against the one §4 chose — a trace a little off the EP reads n ≠ 4
        self.trace_note = QLabel(wordWrap=True)
        self.trace_note.setObjectName("epTraceNote")
        # wrap to the column instead of widening it (a long note must not run past the settings' edge)
        self.trace_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.trace_note.setMinimumWidth(1)
        self.trace_note.hide()
        self.transform = self._combo({"raw": "Raw / Original", "power": "Linear power (|S|²)"})
        for spec in self.transforms:
            self.transform.insertItem(self.transform.count() - 1, spec.name, spec)
        self.db = QCheckBox("dB")
        self.unwrap = QCheckBox("Unwrap Phase")
        modifiers = QHBoxLayout()
        modifiers.addWidget(self.db)
        modifiers.addWidget(self.unwrap)
        data_form.addRow("Channel", self.channel)
        data_form.addRow("Trace number", self.entry)
        data_form.addRow(self.from_viewer)
        data_form.addRow(self.use_ep_input)
        data_form.addRow(self.standard_result)
        data_form.addRow(self.trace_note)
        data_form.addRow("Transform", self.transform)
        data_form.addRow(modifiers)
        left.addWidget(data)

        formulas = QGroupBox("X / Y equations")
        form = QFormLayout(formulas)
        self.equations = QCheckBox("Enable equations", checked=True)
        self.x_formula = QLineEdit(placeholderText="e.g. x / 1e9")
        self.y_formula = QLineEdit(placeholderText="e.g. y / 0.01")
        self.x_unit = self._combo({"source": "Same as source", **{unit: unit for unit in FREQUENCY_UNITS}})
        self.y_is_power = QCheckBox("Y represents linear power")
        self.y_is_power.setToolTip("Mark the displayed Y values as power, without converting them.")
        form.addRow(self.equations)
        form.addRow("X =", self.x_formula)
        form.addRow("X output unit", self.x_unit)
        form.addRow("Y =", self.y_formula)
        form.addRow(self.y_is_power)
        self.input_units = QLabel("Blank equations keep the selected Transform's values.", wordWrap=True)
        form.addRow(self.input_units)
        left.addWidget(formulas)

        fit_options = QGroupBox("Fit options")
        form = QFormLayout(fit_options)
        self.start, self.stop, self.center = (self._frequency_box() for _ in range(3))
        self.auto = QCheckBox("Auto center initial value", checked=True)
        self.fixed = QCheckBox("Fix center")
        self.center.setEnabled(False)
        self.fixed.setEnabled(False)
        self.offset = self._combo({False: "Free offset", True: "Fixed zero"})
        self.primary = self._combo(MODELS)
        self.primary.setCurrentIndex(self.primary.findData("free"))
        self.noise = QLineEdit(placeholderText="Optional, e.g. 1e-7")
        self.exclude_noise = QCheckBox("Exclude below floor from fit")
        self.taylor = QCheckBox("Complex Taylor verification")
        form.addRow("Start", self.start)
        form.addRow("Stop", self.stop)
        form.addRow(self.auto)
        form.addRow("Center initial", self.center)
        form.addRow(self.fixed)
        form.addRow("Offset", self.offset)
        form.addRow("Diagnostic model", self.primary)
        form.addRow("Noise floor (Y units)", self.noise)
        form.addRow(self.exclude_noise)
        form.addRow(self.taylor)
        left.addWidget(fit_options)
        self.run = QPushButton("Fit Trace")
        self.export = QPushButton("Export CSV…", enabled=False)
        self.add_to_report = QPushButton("加入這條報告", enabled=False)
        self.add_to_report.setToolTip("把目前的精調結果加入同通道、同一條 Trace 的 EP 標準分析報告。")
        self.add_to_report.setVisible(self.attach_report is not None)
        left.addWidget(self.run)
        left.addWidget(self.export)
        left.addWidget(self.add_to_report)
        self.status = QLabel("", wordWrap=True)
        left.addWidget(self.status)
        left.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(controls)
        scroll.setMinimumWidth(300)
        outer.addWidget(scroll)
        # v1.1.0: the settings column is never narrower than its widest row (no cut-off text or buttons)
        self._controls_scroll = scroll
        controls.installEventFilter(self)
        QTimer.singleShot(0, self._fit_controls_width)

        right = QSplitter(Qt.Orientation.Vertical)
        above = QWidget()
        av = QVBoxLayout(above)
        av.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.view = self._combo({"linear": "Linear Plot", "log": "Log–Log Plot",
                                  "windows": "Exponent vs. Fitting Window", "complex": "Complex Taylor"})
        self.show_all = QCheckBox("All curves", checked=True)
        self.residual = QCheckBox("Residuals", checked=True)
        self.phase = QCheckBox("Align C₂ phase")
        for widget in (self.view, self.show_all, self.residual, self.phase):
            row.addWidget(widget)
        row.addStretch()
        av.addLayout(row)
        self.plot = EPScalingPlot(above)
        av.addWidget(self.plot, 1)
        right.addWidget(above)
        details = QTabWidget()
        self.report = QPlainTextEdit(readOnly=True)
        details.addTab(self.report, "Results")
        details.addTab(QPlainTextEdit(THEORY, readOnly=True), "Theory")
        right.addWidget(details)
        right.setSizes([530, 270])
        outer.addWidget(right, 1)

        self.channel.currentIndexChanged.connect(self._channel_changed)
        self.from_viewer.clicked.connect(self.use_viewer_trace)
        self.entry.valueChanged.connect(self._entry_changed)
        self.use_ep_input.toggled.connect(self._input_changed)
        self.auto.toggled.connect(self._auto_changed)
        self.transform.currentIndexChanged.connect(self._transform_changed)
        self.equations.toggled.connect(self._x_changed)
        self.x_formula.editingFinished.connect(self._x_changed)
        self.x_unit.currentIndexChanged.connect(self._x_changed)
        for signal in (self.enabled.toggled, self.fixed.toggled, self.exclude_noise.toggled, self.taylor.toggled,
                       self.start.valueChanged, self.stop.valueChanged, self.center.valueChanged,
                       self.offset.currentIndexChanged, self.primary.currentIndexChanged,
                       self.db.toggled, self.unwrap.toggled, self.y_is_power.toggled, self.noise.editingFinished,
                       self.y_formula.editingFinished, self.run.clicked):
            signal.connect(self._queue)
        for signal in (self.view.currentIndexChanged, self.show_all.toggled, self.residual.toggled, self.phase.toggled):
            signal.connect(self._render)
        self.export.clicked.connect(self._export)
        self.add_to_report.clicked.connect(self._attach)
        self._transform_changed()

    def set_active(self, active):
        self.active = active
        if active and not self.started:
            self.started = True
            self.use_viewer_trace()
        elif active and self.result is None:
            self._queue()
        elif not active:
            self.timer.stop()

    def use_viewer_trace(self):
        try:
            channel, entry = self.viewer_selection()
        except ValueError as error:
            self.status.setText(str(error))
            return False
        index = self.channel.findData(channel)
        if channel is not None and index < 0:
            self.status.setText("請先在 Viewer 選擇以頻率為 X 軸的通道。")
            return False
        self.started = True
        self._set_quartic_bundle(None)
        if index < 0 and self.channels:
            index = next((i for i in range(self.channel.count()) if "S11" in self.channel.itemText(i).upper()), 0)
        self.channel.blockSignals(True)
        self.channel.setCurrentIndex(index)
        self.channel.blockSignals(False)
        self._channel_changed(entry=entry)
        return True

    def use_quartic_trace(self, bundle):
        self.started = True
        channel = self.channel.findData(bundle.dataset.channel)
        if channel < 0:
            return
        self.channel.blockSignals(True)
        self.channel.setCurrentIndex(channel)
        self.channel.blockSignals(False)
        self._channel_changed(entry=bundle.entry)
        self._set_quartic_bundle(bundle)
        self.x_formula.clear()
        self.y_formula.clear()
        self.x_unit.setCurrentIndex(self.x_unit.findData("source"))
        self.y_is_power.setChecked(False)
        self.use_ep_input.blockSignals(True)
        self.use_ep_input.setChecked(True)
        self.use_ep_input.blockSignals(False)
        self._input_changed()

    def _set_quartic_bundle(self, bundle):
        self.quartic_bundle = bundle
        self.use_ep_input.setVisible(bundle is not None)
        self.standard_result.setVisible(bundle is not None)
        if bundle is None:
            self.use_ep_input.setChecked(False)
        else:
            q = bundle.quartic
            n = q.reference.fits["free"].values["n"]
            self.standard_result.setText(f"§4 · Trace {bundle.entry + 1} · n = {n:.4g} · {q.overall}")

    def _input_changed(self, *_):
        if self.use_ep_input.isChecked() and self.quartic_bundle is not None:
            complex_input = self.quartic_bundle.quartic.s is not None
            self.transform.setEnabled(complex_input)
            self.transform.setCurrentIndex(self.transform.findData("power" if complex_input else "raw"))
        else:
            meta = self.channels.get(self.channel.currentData())
            self.transform.setEnabled(bool(meta and meta.complex))
        self.raw = None
        self.frequency_seeded = False
        self._update_trace_note()
        self._queue()

    def _channel_changed(self, _index=None, *, entry=0):
        meta = self.channels.get(self.channel.currentData())
        self.entry.blockSignals(True)
        self.entry.setMaximum(max(1, meta.n_entries) if meta else 1)
        self.entry.setValue(min(max(0, entry) + 1, self.entry.maximum()))
        self.entry.blockSignals(False)
        is_complex = bool(meta and meta.complex)
        self.transform.setEnabled(is_complex)
        if not is_complex:
            self.transform.setCurrentIndex(0)
        self.frequency_seeded = False
        self._entry_changed()

    def _entry_changed(self, *_):
        bundle = self.quartic_bundle
        if bundle is not None and (bundle.entry != self.entry.value() - 1
                                   or bundle.dataset.channel != self.channel.currentData()):
            self._set_quartic_bundle(None)
        self.raw = None
        self._update_trace_note()
        self._queue()

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.LayoutRequest and obj is self._controls_scroll.widget():
            QTimer.singleShot(0, self._fit_controls_width)
        return super().eventFilter(obj, event)

    def _fit_controls_width(self):
        scroll = getattr(self, "_controls_scroll", None)
        if scroll is None or scroll.widget() is None:
            return
        bar = scroll.verticalScrollBar().sizeHint().width()
        needed = max(300, scroll.widget().minimumSizeHint().width() + bar + 2 * scroll.frameWidth())
        if scroll.minimumWidth() != needed:
            scroll.setMinimumWidth(needed)

    def _update_trace_note(self):
        """Say when this is not the trace §4 analysed, or not its background-processed data (v1.1.0)."""
        try:
            reference = self.reference()
        except Exception:  # noqa: BLE001 - the standard analysis may be mid-run or gone
            reference = None
        entry = self.entry.value() - 1
        text = ""
        if reference is not None and reference.dataset.channel == self.channel.currentData():
            n = reference.quartic.reference.fits["free"].values["n"]
            if reference.entry != entry:
                text = (f"⚠ 這是 Trace {entry + 1}；§4 分析的是 Trace {reference.entry + 1}（n = {n:.3g}）。"
                        "離 EP 稍遠的 Trace，零點會分開，n 會偏離 4。")
            elif not (self.use_ep_input.isChecked() and self.quartic_bundle is not None):
                text = (f"這是 §4 分析的同一條 Trace {entry + 1}（n = {n:.3g}），但用的是原始資料，沒有 §4 的背景處理。"
                        "要比對 §4，請在結果區按「精調這條 Trace…」。")
        self.trace_note.setText(text)
        self.trace_note.setStyleSheet("color: %s;" % STATUS["warning"] if text.startswith("⚠") else "")
        self.trace_note.setVisible(bool(text))

    def _auto_changed(self, auto):
        self.center.setEnabled(not auto)
        self.fixed.setEnabled(not auto)
        if auto:
            self.fixed.setChecked(False)
        self._queue()

    def _transform_changed(self, *_):
        spec = self.transform.currentData()
        self.db.setEnabled(isinstance(spec, TransformSpec) and spec.base == "magnitude")
        self.unwrap.setEnabled(isinstance(spec, TransformSpec) and spec.base in ("phase_deg", "phase_rad"))
        self.db.setChecked(self.db.isEnabled() and spec.db)
        self.unwrap.setChecked(self.unwrap.isEnabled() and spec.unwrap)
        self._queue()

    def _x_changed(self, *_):
        self.frequency_seeded = False
        self._queue()

    def _queue(self, *_):
        self.generation += 1
        self.result = None
        self.export.setEnabled(False)
        self.add_to_report.setEnabled(False)
        if self.active:
            self.timer.start()

    def _prepare(self):
        channel = self.channel.currentData()
        if channel is None:
            raise ValueError("Open a VNA trace with a frequency axis in the Viewer.")
        meta = self.channels[channel]
        if self.use_ep_input.isChecked() and self.quartic_bundle is not None:
            q = self.quartic_bundle.quartic
            source_unit, value_unit = "MHz", "linear power" if q.s is None else ""
            if self.raw is None:
                self.raw = (q.f_mhz, q.r if q.s is None else q.s)
        else:
            units = {unit.casefold(): unit for unit in FREQUENCY_UNITS}
            source_unit = units.get((meta.x_unit or "Hz").strip().casefold())
            if source_unit is None:
                raise ValueError(f"Unsupported frequency unit {meta.x_unit}.")
            value_unit = meta.channel.unit
            if self.raw is None:
                self.raw = (meta.x_values,
                            self.experiment.get_data(channel, transform="raw", entry_slice=self.entry.value() - 1))
        self.input_units.setText(f"x starts in {source_unit}. y is the value after Transform. Blank keeps each axis.")
        self.formulas = ((self.x_formula.text(), self.y_formula.text()) if self.equations.isChecked() else ("", ""))
        spec = self.transform.currentData()
        if isinstance(spec, TransformSpec):
            spec = TransformSpec(spec.name, spec.base, self.db.isChecked(), self.unwrap.isChecked())
        return prepare_trace(*self.raw, transform=spec, frequency_unit=source_unit, value_unit=value_unit,
                             x_formula=self.formulas[0], y_formula=self.formulas[1],
                             x_unit=None if self.x_unit.currentData() == "source" else self.x_unit.currentData(),
                             y_is_power=self.y_is_power.isChecked())

    def _seed_range(self):
        finite = np.isfinite(self.trace.frequency) & np.isfinite(self.trace.values)
        f, y = self.trace.frequency[finite], self.trace.values[finite]
        if len(f) < 2 or np.ptp(f) <= 0:
            raise ValueError("A frequency trace needs at least two distinct finite samples.")
        center = float(f[np.argmin(np.abs(y) if np.iscomplexobj(y) else y)])
        f = np.sort(f)
        i = np.searchsorted(f, center)
        wings = max(12, len(f) // 7)
        first = min(max(i - wings, 0), max(len(f) - 2 * wings - 1, 0))
        last = min(first + 2 * wings, len(f) - 1)
        start, stop = f[first], f[last]
        if not np.iscomplexobj(y):
            dip = suggest_bounds(self.trace.frequency, self.trace.values)
            if dip is not None:                   # v1.1.0: ±1.5 half-depth widths of the dip, not a share of samples
                start, stop, center = dip
        if self.use_ep_input.isChecked() and self.quartic_bundle is not None and not self.formulas[0].strip():
            q = self.quartic_bundle.quartic
            samples = q.f_mhz[q.reference.mask]
            start, stop = samples.min() * 1e6, samples.max() * 1e6
            center = q.reference.fits["free"].values["f0"] * 1e6
        for box, value in ((self.start, start), (self.stop, stop), (self.center, center)):
            box.blockSignals(True)
            box.setValue(value / 1e9)
            box.blockSignals(False)
        self.frequency_seeded = True

    def _initial_center(self):
        if not self.auto.isChecked():
            return self.center.value() * 1e9
        if self.use_ep_input.isChecked() and self.quartic_bundle is not None and not self.formulas[0].strip():
            center = self.quartic_bundle.quartic.reference.fits["free"].values["f0"] * 1e6
            if self.start.value() * 1e9 <= center <= self.stop.value() * 1e9:
                return center
        return None

    def _run(self):
        if not self.active or self.busy:
            return
        try:
            self.trace = self._prepare()
            if not self.frequency_seeded:
                self._seed_range()
        except (ValueError, OSError, KeyError, RuntimeError) as error:
            self.trace = None
            self._finish(self.generation, None, str(error))
            return
        self._render()
        if not self.enabled.isChecked():
            self.status.setText("Showing one trace · fitting disabled")
            self.report.clear()
            return
        if np.iscomplexobj(self.trace.values):
            self.view.setCurrentIndex(self.view.findData("linear"))
            self.status.setText("Showing Re and Im. Select a real-valued Transform or Y equation to fit.")
            self.report.clear()
            return
        try:
            noise = float(self.noise.text()) if self.noise.text().strip() else None
            if noise is not None and not np.isfinite(noise):
                raise ValueError("Noise floor must be a finite value in the displayed Y units.")
            if self.exclude_noise.isChecked() and noise is None:
                raise ValueError("Enter a noise floor before excluding samples below it.")
        except ValueError as error:
            self._finish(self.generation, None, str(error))
            return
        settings = Settings((self.start.value() * 1e9, self.stop.value() * 1e9),
                            self._initial_center(),
                            self.fixed.isChecked(), self.offset.currentData(), noise, self.exclude_noise.isChecked(),
                            self.primary.currentData(), self.taylor.isChecked())
        self.status.setText("Fitting trace and testing window sensitivity…")
        self.report.clear()
        self.busy = True
        job = _FitJob(self.generation, self.trace, settings)
        job.signals.finished.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    @Slot(int, object, str)
    def _finish(self, generation, result, error):
        self.busy = False
        if generation != self.generation:
            if self.active:
                self.timer.start()
            return
        self.result = result
        self.status.setText(error or (f"{len(result.fits)} models · {int(result.used.sum())} fitted points"
                                     if result else "No result"))
        if not result:
            self.report.setPlainText(error)
        self.export.setEnabled(result is not None)
        self.add_to_report.setEnabled(bool(result and result.fits))
        if result and self.auto.isChecked() and result.fits.get(result.settings.primary):
            self.center.blockSignals(True)
            self.center.setValue(result.fits[result.settings.primary].center / 1e9)
            self.center.blockSignals(False)
        self._render()

    def _source(self):
        return f"{self.experiment.display_name} · {self.channel.currentText()} · Trace #{self.entry.value()}"

    def _input_source(self):
        if self.use_ep_input.isChecked() and self.quartic_bundle is not None:
            method = self.quartic_bundle.normalisation
            from ..report_lang import program_language, report_language

            with report_language(program_language()):           # the interface's language, not the report's
                return f"§4 背景處理 · {NORMALISATIONS.get(method, method)}"
        return "Viewer 原始資料"

    def _render(self, *_):
        self.plot.draw_diagnostics(self.trace, self.result, self.view.currentData(), self.show_all.isChecked(),
                                   self.residual.isChecked(), self.phase.isChecked())
        if self.result:
            self.report.setPlainText(format_report(self.trace, self.result, self._report_source(), self.formulas,
                                                  self.phase.isChecked()))

    def _report_source(self):
        return f"{self._source()} · {self._input_source()}"

    def _attach(self):
        if self.attach_report is None or self.result is None or not self.result.fits:
            return
        snapshot = ScalingReport(self.trace, self.result, self._source(), self._input_source(), self.formulas,
                                 self.phase.isChecked())
        added = self.attach_report(self.channel.currentData(), self.entry.value() - 1, snapshot)
        if added:
            self.status.setText(f"已加入 Trace {self.entry.value()} 的報告，下次匯出會包含這次精調。")
        else:
            self.status.setText("請先完成同一通道、同一條 Trace 的 EP 標準分析，再加入報告。")

    def _export(self):
        if self.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export EP Scaling Fit", "ep_scaling.csv", "CSV (*.csv)")
        if path:
            target = Path(path)
            try:
                from ..report_lang import program_language, report_language

                with report_language(program_language()):
                    write_csv(target if target.suffix else target.with_suffix(".csv"), self.trace, self.result,
                              self._report_source(), self.formulas, self.phase.isChecked(), faq=True)
            except OSError as error:
                QMessageBox.warning(self, "Export EP Scaling Fit", str(error))
