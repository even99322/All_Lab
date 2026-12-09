"""Compare Traces > Resonance-matched comparison (v1.0.11).

The standalone phase-compare tool inside the Viewer: one reference file against one or more other
files, matched by each trace's own resonance dip (not by current), with the tool's sensitivity
screen, an optional known-delay check, and the tool's files on Export. The calculation is
app.core.phase_compare / app.core.delay_compare (the tool's code, unchanged).

Layout kept small: reference, files to compare, channel, two everyday parameters; everything else
is folded under "Advanced" and "Known delay". Analysis and export run on a background thread.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from app.core import delay_compare, difference_model, resonance_params
from app.localization.manager import translate_for_display as _t
from app.core import phase_compare as pc

VIEWS = (("Centre phase difference", "center"), ("Phase difference map", "map"),
         ("What differs (delay, gain, ripple)", "breakdown"), ("Resonance parameters", "parameters"),
         ("Method sensitivity", "sensitivity"), ("Residual after known delay", "delay"))
FILE_COLORS = ("#0A84FF", "#FF9F0A", "#30D158", "#FF453A", "#BF5AF2", "#64D2FF")
SCREENED = "#23795b"
COMPUTED = "#929ba4"


def parse_bands(text: str) -> list[list[float]]:
    """'4.730-4.740; 5.1-5.2' -> [[4.73, 4.74], [5.1, 5.2]] (GHz)."""
    bands = []
    for part in text.replace("\n", ";").replace(",", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        pieces = [p.strip() for p in part.replace("–", "-").replace("~", "-").split("-") if p.strip()]
        if len(pieces) != 2:
            raise ValueError(f'Cannot read the band "{part}"; write it as 4.730-4.740')
        bands.append([float(pieces[0]), float(pieces[1])])
    return bands


def _one_band(text: str):
    bands = parse_bands(text)
    if len(bands) > 1:
        raise ValueError("Give only one band here.")
    return tuple(bands[0]) if bands else None


class _Signals(QObject):
    done = Signal(int, object, str)            # generation, payload, error


class _Job(QRunnable):
    def __init__(self, generation: int, work, signals: _Signals):
        super().__init__()
        self.generation, self.work, self.signals = generation, work, signals

    def run(self) -> None:
        try:
            self.signals.done.emit(self.generation, self.work(), "")
        except (ValueError, KeyError, OSError, FileExistsError) as error:
            self.signals.done.emit(self.generation, None, str(error))
        except Exception as error:                               # never escape the thread
            self.signals.done.emit(self.generation, None, f"{type(error).__name__}: {error}")


def _collapsible(title: str, content: QWidget) -> QToolButton:
    button = QToolButton()
    button.setText(title)
    button.setCheckable(True)
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setArrowType(Qt.ArrowType.RightArrow)
    content.setVisible(False)

    def toggled(on: bool) -> None:
        button.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        content.setVisible(on)

    button.toggled.connect(toggled)
    return button


class ResonanceComparePanel(QWidget):
    """Reference vs other files, matched by resonance frequency."""

    def __init__(self, window):
        super().__init__()
        self.window = window                                     # the CompareWindow (files, cache)
        self.results: list[dict] = []
        self._generation = 0
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _Signals()
        self._signals.done.connect(self._finished)
        self._pending_kind = ""

        outer = QHBoxLayout(self)
        side_host = QWidget()
        side_host.setFixedWidth(360)
        side = QVBoxLayout(side_host)
        side.setContentsMargins(0, 0, 0, 0)

        form = QFormLayout()
        self.reference_combo = QComboBox()
        self.reference_combo.setObjectName("resonanceReference")
        self.others_list = QListWidget()
        self.others_list.setObjectName("resonanceOthers")
        self.others_list.setMaximumHeight(96)
        self.channel_combo = QComboBox()
        self.f0_step = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=1000.0, value=5.0, suffix=" MHz")
        self.window_spin = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=1000.0, value=20.0, suffix=" MHz")
        self.f0_step.setToolTip("Spacing of the common resonance frequencies (output sampling, not an error bar)")
        self.window_spin.setToolTip("Half width of the detuning window around each resonance")
        form.addRow("Reference", self.reference_combo)
        form.addRow("Compare with", self.others_list)
        form.addRow("Channel", self.channel_combo)
        form.addRow("Resonance spacing", self.f0_step)
        form.addRow("Detuning half-window", self.window_spin)
        side.addLayout(form)

        # Advanced (folded)
        advanced = QWidget()
        adv = QFormLayout(advanced)
        adv.setContentsMargins(12, 0, 0, 0)
        self.search_band = QLineEdit(placeholderText="whole band, e.g. 4.5-5.5")
        self.f0_range = QLineEdit(placeholderText="all shared, e.g. 4.5-5.5")
        self.exclude = QLineEdit(placeholderText="e.g. 4.730-4.740; 5.1-5.2")
        self.detuning_step = QLineEdit(placeholderText="automatic")
        self.min_amplitude = QDoubleSpinBox(decimals=4, minimum=0.0001, maximum=10.0, value=0.05)
        self.max_neighbor = QDoubleSpinBox(decimals=1, minimum=0.1, maximum=180.0, value=60.0, suffix=" °")
        self.max_sensitivity = QDoubleSpinBox(decimals=2, minimum=0.01, maximum=180.0, value=2.0, suffix=" °")
        self.auto_exclude = QCheckBox("Flag non-monotone resonance regions")
        self.auto_exclude.setChecked(True)
        adv.addRow("Dip search band (GHz)", self.search_band)
        adv.addRow("Output range (GHz)", self.f0_range)
        adv.addRow("Excluded bands (GHz)", self.exclude)
        adv.addRow("Detuning step (MHz)", self.detuning_step)
        adv.addRow("Minimum amplitude", self.min_amplitude)
        adv.addRow("Neighbour phase limit", self.max_neighbor)
        adv.addRow("Sensitivity limit", self.max_sensitivity)
        adv.addRow(self.auto_exclude)
        self.advanced_button = _collapsible("Advanced", advanced)
        side.addWidget(self.advanced_button)
        side.addWidget(advanced)

        # Known delay (folded)
        delays = QWidget()
        self.delay_form = QFormLayout(delays)
        self.delay_form.setContentsMargins(12, 0, 0, 0)
        self.delay_note = QLabel("Fill the delay set for every file to check how much of the phase "
                                 "difference it explains (leave empty to skip).")
        self.delay_note.setWordWrap(True)
        self.delay_form.addRow(self.delay_note)
        self.delay_edits: dict[str, QLineEdit] = {}
        self.delay_button = _collapsible("Known delay", delays)
        side.addWidget(self.delay_button)
        side.addWidget(delays)

        buttons = QHBoxLayout()
        self.open_button = QPushButton("Open file...")
        self.run_button = QPushButton("Analyze")
        self.run_button.setObjectName("resonanceAnalyze")
        self.export_button = QPushButton("Export...")
        self.export_button.setEnabled(False)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.export_button)
        side.addLayout(buttons)

        results = QFormLayout()
        self.pair_combo = QComboBox()
        self.view_combo = QComboBox()
        for text, value in VIEWS:
            self.view_combo.addItem(text, value)
        results.addRow("Result", self.pair_combo)
        results.addRow("Show", self.view_combo)
        self._results_form = results
        side.addLayout(results)
        self.summary = QLabel("")
        self.summary.setObjectName("resonanceSummary")
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        side.addWidget(self.summary)
        side.addStretch(1)
        outer.addWidget(side_host)

        self.graph = pg.GraphicsLayoutWidget()
        self.graph.setBackground("w")
        outer.addWidget(self.graph, 1)

        self.reference_combo.currentIndexChanged.connect(self.refresh_files)
        self.open_button.clicked.connect(window.open_file_dialog)
        self.run_button.clicked.connect(self.analyze)
        self.export_button.clicked.connect(self.export)
        self.pair_combo.currentIndexChanged.connect(self.show_result)
        self.view_combo.currentIndexChanged.connect(self.show_result)
        self.refresh_files()

    # ---- files ---------------------------------------------------------------

    def refresh_files(self, *_args) -> None:
        """Reference / compare-with / channel / delay rows follow the window's open files."""
        files = self.window.files
        current = self.reference_combo.currentData()
        checked = {self.others_list.item(i).data(Qt.ItemDataRole.UserRole)
                   for i in range(self.others_list.count())
                   if self.others_list.item(i).checkState() == Qt.CheckState.Checked}
        self.reference_combo.blockSignals(True)
        self.reference_combo.clear()
        for key, (label, _exp) in files.items():
            self.reference_combo.addItem(label, key)
        index = self.reference_combo.findData(current)
        self.reference_combo.setCurrentIndex(max(index, 0) if self.reference_combo.count() else -1)
        self.reference_combo.blockSignals(False)
        reference = self.reference_combo.currentData()
        self._known = getattr(self, "_known", set())
        self.others_list.clear()
        for key, (label, _exp) in files.items():
            if key == reference:
                continue
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            new = key not in self._known                     # a newly opened file starts ticked
            item.setCheckState(Qt.CheckState.Checked if (new or key in checked) else Qt.CheckState.Unchecked)
            self.others_list.addItem(item)
        channel = self.channel_combo.currentText()
        self.channel_combo.clear()
        experiment = self.window.experiment_at(reference)
        if experiment is not None:
            names = pc.complex_channels(experiment)
            self.channel_combo.addItems(names)
            if channel in names:                             # else the first complex channel stays chosen
                self.channel_combo.setCurrentText(channel)
        old = {key: edit.text() for key, edit in self.delay_edits.items()}
        while self.delay_form.rowCount() > 1:
            self.delay_form.removeRow(1)
        self.delay_edits = {}
        for key, (label, _exp) in files.items():
            edit = QLineEdit(old.get(key, ""), placeholderText="ns")
            self.delay_edits[key] = edit
            self.delay_form.addRow(label[:28], edit)
        self._known = set(files)
        self.run_button.setEnabled(reference is not None and self.others_list.count() > 0)

    def _selected_others(self) -> list:
        return [self.others_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.others_list.count())
                if self.others_list.item(i).checkState() == Qt.CheckState.Checked]

    def _delay(self, key):
        text = self.delay_edits.get(key).text().strip() if key in self.delay_edits else ""
        return float(text) if text else None

    def config(self, other_key=None) -> pc.CompareConfig:
        step_text = self.detuning_step.text().strip()
        cfg = pc.CompareConfig(
            f0_step_mhz=self.f0_step.value(), window_mhz=self.window_spin.value(),
            detuning_step_mhz=float(step_text) if step_text else None,
            f0_range_ghz=_one_band(self.f0_range.text()), search_band_ghz=_one_band(self.search_band.text()),
            min_amplitude=self.min_amplitude.value(), max_neighbor_phase_deg=self.max_neighbor.value(),
            max_sensitivity_deg=self.max_sensitivity.value(), exclude_ghz=parse_bands(self.exclude.text()),
            no_auto_exclude=not self.auto_exclude.isChecked(),
            channel=self.channel_combo.currentText(),
            first_label=self.window.files.get(self.reference_combo.currentData(), ("first",))[0])
        if other_key is not None:
            cfg.second_label = self.window.files.get(other_key, ("second",))[0]
        cfg.validate()
        return cfg

    # ---- analysis -------------------------------------------------------------

    def analyze(self) -> None:
        reference = self.reference_combo.currentData()
        others = self._selected_others()
        if reference is None or not others:
            self.summary.setText("Open at least two files and tick the ones to compare.")
            return
        try:
            configs = {key: self.config(key) for key in others}
            delays = {key: self._delay(key) for key in [reference, *others]}
        except ValueError as error:
            self.summary.setText(str(error))
            return
        channel = self.channel_combo.currentText()
        experiments = {key: self.window.cached_experiment(key) for key in [reference, *others]}

        band = configs[others[0]].search_band_ghz

        def work():
            first = pc.sweep_from_experiment(experiments[reference], channel)
            search = None if band is None else (band[0] * 1e9, band[1] * 1e9)
            parameters = [(self.window.files[reference][0], resonance_params.trace_parameters(first, search_band=search))]
            results = []
            for key in others:
                second = pc.sweep_from_experiment(experiments[key], channel)
                cfg = configs[key]
                result = pc.analyze(first, second, cfg)
                entry = {"key": key, "cfg": cfg, "result": result, "first": first, "second": second, "delay": None}
                if delays.get(reference) is not None and delays.get(key) is not None:
                    cfg.delay_first_ns, cfg.delay_second_ns = delays[reference], delays[key]
                    try:
                        entry["delay"] = delay_compare.evaluate(result, (delays[key] - delays[reference]) * 1e-9)
                    except ValueError as error:
                        entry["delay_error"] = str(error)
                known = ((delays[key] - delays[reference]) * 1e-9
                         if delays.get(reference) is not None and delays.get(key) is not None else None)
                try:                                     # stage 2: delay (estimated unless known), gain, ripple
                    entry["breakdown"] = difference_model.explain(result, known_delay_s=known)
                except ValueError as error:
                    entry["breakdown_error"] = str(error)
                parameters.append((self.window.files[key][0],
                                   resonance_params.trace_parameters(second, search_band=search)))
                results.append(entry)
            for entry in results:
                entry["parameters"] = parameters         # stage 3: the same table for every pair
            return results

        self._start("analyze", work)

    def _start(self, kind: str, work) -> None:
        self._generation += 1
        self._pending_kind = kind
        self.run_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.summary.setText("Analyzing…" if kind == "analyze" else "Exporting…")
        self._pool.start(_Job(self._generation, work, self._signals))

    def _finished(self, generation: int, payload, error: str) -> None:
        if generation != self._generation:
            return
        self.run_button.setEnabled(True)
        if payload is None:
            self.export_button.setEnabled(bool(self.results))
            self.summary.setText(error)
            return
        if self._pending_kind == "export":
            self.export_button.setEnabled(True)
            self.summary.setText("Exported:\n" + "\n".join(str(p) for p in payload))
            return
        self.results = payload
        self.export_button.setEnabled(bool(payload))
        self.pair_combo.blockSignals(True)
        self.pair_combo.clear()
        for entry in self.results:
            self.pair_combo.addItem(f"{entry['cfg'].second_label} − {entry['cfg'].first_label}")
        self.pair_combo.blockSignals(False)
        self._results_form.setRowVisible(self.pair_combo, len(self.results) > 1)
        self.show_result()

    # ---- display --------------------------------------------------------------

    def show_result(self, *_args) -> None:
        self.graph.clear()
        if not self.results:
            return
        entry = self.results[max(0, self.pair_combo.currentIndex())]
        r, cfg = entry["result"], entry["cfg"]
        f = r["f0"] / 1e9
        zero = len(r["detuning"]) // 2
        view = self.view_combo.currentData()
        if view == "delay" and entry.get("delay") is None:
            view = "center"
        if view == "breakdown" and entry.get("breakdown") is None:
            view = "center"
        if view in ("breakdown", "parameters"):
            self._show_stacked(entry, view)
            self.summary.setText(self._summary_text(entry))
            return
        if view == "center":
            plot = self.graph.addPlot()
            plot.plot(f, r["phase"][zero], pen=pg.mkPen(COMPUTED, width=1))
            plot.plot(f, r["screened_phase"][zero], pen=None, symbol="o", symbolSize=4,
                      symbolBrush=SCREENED, symbolPen=None)
            plot.setLabel("left", f"{cfg.second_label} − {cfg.first_label} (deg)")
            plot.setYRange(-180, 180)
        elif view == "map":
            plot = self.graph.addPlot()
            image = pg.ImageItem(np.nan_to_num(r["screened_phase"].T, nan=np.nan))
            detuning = r["detuning"] / 1e6
            image.setRect(f[0], detuning[0], max(f[-1] - f[0], 1e-9), max(detuning[-1] - detuning[0], 1e-9))
            finite = r["screened_phase"][np.isfinite(r["screened_phase"])]
            limit = float(np.quantile(np.abs(finite), 0.98)) if finite.size else 1.0
            image.setLevels((-max(limit, 1e-3), max(limit, 1e-3)))
            image.setColorMap(pg.colormap.get("RdBu_r", source="matplotlib"))
            plot.addItem(image)
            bar = pg.ColorBarItem(values=(-max(limit, 1e-3), max(limit, 1e-3)), colorMap=image.getColorMap(),
                                  interactive=False, label="deg")
            bar.setImageItem(image, insert_in=plot)
            plot.setLabel("left", _t("Detuning (MHz)"))
        elif view == "sensitivity":
            plot = self.graph.addPlot()
            plot.setLogMode(y=True)
            plot.plot(f, np.maximum(r["sensitivity"][zero], 1e-4), pen=pg.mkPen("#34658c", width=1.5))
            plot.addLine(y=np.log10(cfg.max_sensitivity_deg), pen=pg.mkPen("#ae6342", style=Qt.PenStyle.DashLine))
            plot.setLabel("left", _t("Largest change between methods (deg)"))
        else:
            d = entry["delay"]
            plot = self.graph.addPlot()
            residual = np.where(d["valid"][d["center_row"]], np.rad2deg(d["residual_global"][d["center_row"]]), np.nan)
            plot.plot(f, residual, pen=None, symbol="o", symbolSize=4, symbolBrush="#34658c", symbolPen=None)
            plot.addLine(y=0, pen=pg.mkPen(COMPUTED))
            plot.setLabel("left", _t("Residual after the known delay (deg)"))
        plot.showGrid(x=True, y=True, alpha=0.2)
        plot.getAxis("left").enableAutoSIPrefix(False)
        plot.setLabel("bottom", _t("Matched resonance frequency (GHz)"))
        self.summary.setText(self._summary_text(entry))

    def _show_stacked(self, entry, view: str) -> None:
        f = entry["result"]["f0"] / 1e9
        if view == "breakdown":
            d = entry["breakdown"]
            phase = self.graph.addPlot(row=0, col=0)
            gain = self.graph.addPlot(row=1, col=0)
            gain.setXLink(phase)
            phase.plot(f, d["centre_phase_residual_deg"], pen=None, symbol="o", symbolSize=4,
                       symbolBrush="#34658c", symbolPen=None)
            phase.addLine(y=0, pen=pg.mkPen(COMPUTED))
            phase.setLabel("left", _t("Phase left after delay and offset (deg)"))
            gain.plot(f, d["centre_gain_db"], pen=None, symbol="o", symbolSize=4, symbolBrush="#ae6342", symbolPen=None)
            g_mean, slope, f_mean = d["gain_fit_line_db"]
            line_f = np.array([f[0], f[-1]])
            gain.plot(line_f, g_mean + slope * (line_f - f_mean / 1e9), pen=pg.mkPen("#5f6b77", width=1.5))
            gain.setLabel("left", _t("Gain difference (dB)"))
            plots = (phase, gain)
        else:
            names = (("f0_hz", 1e-9, "Resonance frequency (GHz)"), ("width_hz", 1e-6, "Linewidth (MHz)"),
                     ("depth_db", 1.0, "Dip depth (dB)"))
            plots = []
            for row, (key, scale, title) in enumerate(names):
                plot = self.graph.addPlot(row=row, col=0)
                if row == 0:
                    plot.addLegend(offset=(10, 10))
                else:
                    plot.setXLink(plots[0])
                for index, (label, params) in enumerate(entry["parameters"]):
                    values = params[key] * scale
                    plot.plot(np.arange(values.size), values, pen=pg.mkPen(FILE_COLORS[index % len(FILE_COLORS)],
                                                                             width=1.5),
                              symbol="o", symbolSize=3, symbolBrush=FILE_COLORS[index % len(FILE_COLORS)],
                              symbolPen=None, name=label if row == 0 else None)
                plot.setLabel("left", _t(title))
                plots.append(plot)
        for plot in plots:
            plot.showGrid(x=True, y=True, alpha=0.2)
            plot.getAxis("left").enableAutoSIPrefix(False)        # dB and degrees: no "×0.001" scaling
        plots[-1].setLabel("bottom", _t("Matched resonance frequency (GHz)") if view == "breakdown" else _t("Trace"))

    @staticmethod
    def _summary_text(entry) -> str:
        s = entry["result"]["summary"]
        c = s["screened_center"]
        lines = [f"{s['screened_center_count']} / {s['total_center_count']} resonance centres pass the screen."]
        if c.get("n"):
            lines.append(f"|Δφ| median {c['abs_median_deg']:.3g}°, 90th percentile {c['abs_p90_deg']:.3g}°.")
        if entry.get("delay") is not None:
            st = entry["delay"]["stats"]
            lines.append(f"Known delay: residual RMS {st['no_delay_removed_global_offset']['rms_deg']:.3g}° → "
                         f"{st['delay_removed_global_offset']['rms_deg']:.3g}°.")
        elif entry.get("delay_error"):
            lines.append(entry["delay_error"])
        if entry.get("breakdown") is not None:
            lines += difference_model.summary_lines(entry["breakdown"])
        elif entry.get("breakdown_error"):
            lines.append(entry["breakdown_error"])
        lines.append("Screening is a sensitivity check, not a confidence interval.")
        return "\n".join(lines)

    # ---- export ---------------------------------------------------------------

    def export(self) -> None:
        if not self.results:
            return
        folder = QFileDialog.getExistingDirectory(self, "Export to folder")
        if not folder:
            return
        overwrite = False
        names = [Path(folder) / f"phase_{index + 1}_difference_by_frequency.csv" for index in range(len(self.results))]
        if any(path.exists() for path in names):
            answer = QMessageBox.question(self, "Export", "Results already exist in this folder. Replace them?")
            if answer != QMessageBox.StandardButton.Yes:
                return
            overwrite = True
        results = list(self.results)

        def work():
            written = []
            for index, entry in enumerate(results):
                cfg = entry["cfg"]
                cfg.output_dir, cfg.prefix, cfg.overwrite = folder, f"phase_{index + 1}", overwrite
                paths = pc.save_outputs(entry["result"], entry["first"], entry["second"], cfg)
                if entry.get("delay") is not None:
                    paths.update(delay_compare.run(entry["result"], cfg)[1])
                written.extend(paths.values())
            return written

        self._start("export", work)

    def shutdown(self) -> None:
        self._generation += 1
        self._pool.clear()
        self._pool.waitForDone(30000)
