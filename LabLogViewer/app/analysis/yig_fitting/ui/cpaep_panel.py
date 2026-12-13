"""EP tab of the YIG Mirror Analysis window.

Laid out as four numbered steps so a new user can go top to bottom:
  ① data  ② background  ③ analyses  ④ run → verdict table first, then figures and report.
Numerical analysis runs locally in a background thread.
"""

from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from html import escape
from pathlib import Path
from threading import Event

import time

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QProgressBar, QPushButton, QRadioButton,
    QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from ..cpaep.config import LABELS, CPAEPConfig
from ..cpaep.pipeline import run_trace_selection
from ..cpaep.preprocess import Calibration, dataset_from_experiment, frequency_channels, load_dataset
from ..cpaep.progress import AnalysisCancelled, cancellation_scope, checkpoint
from ..cpaep import report as cpaep_report
from ..report_lang import program_language, report_language, results_made_in

VERDICT_TEXT = {"PASS": "通過", "WARN": "警告", "FAIL": "不通過", "INCONCLUSIVE": "無法判斷"}

HELP = """<b>怎麼用</b><ol>
<li>① 選通道。掃描可自動選擇、手動勾選，或從 Viewer 帶入。目前選取多條時，§4 會逐條擬合。</li>
<li>② 背景：檔名含 <i>debg</i> 的資料選「已去背景」；否則選參考線檔（兩顆 YIG 都失諧的 _bg 檔）；
都沒有才用「側翼基線」。</li>
<li>③ §4 四次方擬合一定會做。整張圖擬合（§5）與 W 形合併（§6）需要二維掃描，較慢。
自動選擇時，§5 可用擬合結果選出最接近 EP 的掃描。多 Trace 擬合時，§5／§6 共用第一條成功的 Trace 進行一次整體分析。
「預期配置」：CPAEP 選 LR、RSMEP 選 LA，不確定就用自動。</li>
<li>④ 按「執行分析」。可用「中斷」停止本輪。完成後從結果選單切換 Trace，或匯出各條報告。</li>
</ol>所有門檻都在「進階設定」，預設值即規格書數值。"""


class _Signals(QObject):
    progress = Signal(int, object, float)
    finished = Signal(int, object, str, bool)


class _Job(QRunnable):
    def __init__(self, generation, kwargs, reference_path, cancellation, language="zh"):
        super().__init__()
        self.generation, self.kwargs, self.reference_path = generation, kwargs, reference_path
        self.cancellation = cancellation
        self.language = language                       # v1.1.0: notes and checks in the report language
        self.signals = _Signals()

    def run(self):
        with report_language(self.language):
            self._run()

    def _run(self):
        try:
            with cancellation_scope(self.cancellation.is_set):
                if self.reference_path:
                    self.kwargs["reference"] = load_dataset(self.reference_path)
                checkpoint()
                result = run_trace_selection(
                    progress=lambda m, frac: self.signals.progress.emit(self.generation, m, frac), **self.kwargs)
        except AnalysisCancelled:
            self.signals.finished.emit(self.generation, None, "", True)
        except Exception as error:  # surfaced in the status line
            self.signals.finished.emit(self.generation, None, str(error), False)
        else:
            self.signals.finished.emit(self.generation, result, "", False)


class _ExportSignals(QObject):
    finished = Signal(object, str)


class _BatchExport(QRunnable):
    def __init__(self, results, target, language="zh", prefix="", made_in="zh"):
        super().__init__()
        self.results = results
        self.target = target
        self.language, self.prefix, self.made_in = language, prefix, made_in
        self.signals = _ExportSignals()

    def run(self):
        try:
            with report_language(self.language), results_made_in(self.made_in):
                cpaep_report.export_trace_run(self.results, self.target, prefix=self.prefix)
        except Exception as error:
            self.signals.finished.emit(None, str(error))
        else:
            self.signals.finished.emit(self.target, "")


class _TracePicker(QDialog):
    def __init__(self, count, selected, sweep, unit, parent):
        super().__init__(parent)
        self.setWindowTitle("選取 Trace")
        self.resize(375, 450)
        self.selected = set(selected)
        layout = QVBoxLayout(self)
        self.items = QListWidget()
        self.items.setUniformItemSizes(True)
        for entry in range(count):
            label = f"Trace {entry + 1}"
            if entry < len(sweep):
                label += f"  ·  {sweep[entry]} {unit}".rstrip()
            item = QListWidgetItem(label, self.items)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setCheckState(Qt.CheckState.Checked if entry in self.selected else Qt.CheckState.Unchecked)
        layout.addWidget(self.items)
        actions = QHBoxLayout()
        select_all = QPushButton("全選")
        clear = QPushButton("清除")
        self.count = QLabel()
        actions.addWidget(select_all)
        actions.addWidget(clear)
        actions.addStretch()
        actions.addWidget(self.count)
        layout.addLayout(actions)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.items.itemChanged.connect(self._item_changed)
        select_all.clicked.connect(lambda: self._set_all(True))
        clear.clicked.connect(lambda: self._set_all(False))
        self._update_count()

    def _item_changed(self, item):
        entry = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            self.selected.add(entry)
        else:
            self.selected.discard(entry)
        self._update_count()

    def _set_all(self, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.items.blockSignals(True)
        for index in range(self.items.count()):
            self.items.item(index).setCheckState(state)
        self.items.blockSignals(False)
        self.selected = set(range(self.items.count())) if checked else set()
        self._update_count()

    def _update_count(self):
        self.count.setText(f"已選 {len(self.selected)} 條")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.selected))


TEXT_CHOICES = {
    "pole_model": ("general", "double"),
    "expected_geometry": ("auto", "LR", "LA"),
    "phase_convention": ("auto", "model", "conjugate"),
}


class SettingsDialog(QDialog):
    """Form for every CPAEPConfig field (thresholds, windows, seed, run sizes)."""

    def __init__(self, config: CPAEPConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle("進階設定（判斷門檻與擬合參數）")
        self.config = config
        outer = QVBoxLayout(self)
        scroll = QScrollArea(widgetResizable=True)
        body = QWidget()
        form = QFormLayout(body)
        self.editors = {}
        for f in fields(CPAEPConfig):
            value = getattr(config, f.name)
            if isinstance(value, bool):
                editor = QCheckBox(checked=value)
            elif isinstance(value, int):
                editor = QSpinBox(minimum=0, maximum=2_147_483_647, value=value)   # the seed is 8 digits
            elif isinstance(value, str):                    # v1.0.11: text choices (crashed with :g before)
                editor = QComboBox()
                editor.addItems(TEXT_CHOICES.get(f.name, (value,)))
                if editor.findText(value) < 0:
                    editor.addItem(value)
                editor.setCurrentText(value)
            else:
                text = ", ".join(f"{v:g}" for v in value) if isinstance(value, tuple) else f"{value:g}"
                editor = QLineEdit(text)
            self.editors[f.name] = editor
            with report_language(program_language()):           # the interface's language, not the report's
                label = LABELS.get(f.name, f.name)
            form.addRow(label, editor)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel |
                                   QDialogButtonBox.StandardButton.RestoreDefaults)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._defaults)
        outer.addWidget(buttons)
        self.resize(520, 640)

    def _defaults(self):
        self.config = CPAEPConfig()
        self.done(2)

    def result_config(self) -> CPAEPConfig:
        changes = {}
        for name, editor in self.editors.items():
            current = getattr(self.config, name)
            if isinstance(editor, QCheckBox):
                changes[name] = editor.isChecked()
            elif isinstance(editor, QSpinBox):
                changes[name] = editor.value()
            elif isinstance(editor, QComboBox):
                changes[name] = editor.currentText()
            elif isinstance(current, tuple):
                changes[name] = tuple(float(x) for x in editor.text().replace("，", ",").split(",") if x.strip())
            else:
                changes[name] = float(editor.text())
        return self.config.with_changes(**changes)


class CPAEPPanel(QWidget):
    refine_viewer_requested = Signal()
    refine_trace_requested = Signal(object)

    def __init__(self, experiment, viewer_selection, parent=None):
        super().__init__(parent)
        self.setObjectName("cpaepPanel")
        self.experiment = experiment
        self.viewer_selection = viewer_selection
        self.channels = frequency_channels(experiment)
        self.config = CPAEPConfig()
        self.bundle = None
        self.trace_run = None
        self.figures = {}
        self.reference_path = ""
        self.generation = 0
        self.busy = self.active = self.exporting = False
        self.cancellation = None
        self.trace_choices = {}
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        controls = QWidget()
        left = QVBoxLayout(controls)

        data = QGroupBox("① 資料")
        form = QFormLayout(data)
        self.channel = QComboBox()
        for name, meta in self.channels.items():
            self.channel.addItem(name + ("" if meta.complex else "（只有幅度）"), name)
        self.trace_mode = QComboBox()
        self.trace_mode.addItem("自動選擇（最深、最平）", "auto")
        self.trace_mode.addItem("跟隨 Viewer 選取", "viewer")
        self.trace_mode.addItem("指定 Trace", "manual")
        self.choose_traces = QPushButton("選取 Trace…", enabled=False)
        self.import_traces = QPushButton("從 Viewer 帶入")
        self.refine_viewer = QPushButton("精調 Viewer 的 Trace…", enabled=bool(self.channels))
        self.trace_summary = QLabel(wordWrap=True)
        trace_buttons = QHBoxLayout()
        trace_buttons.addWidget(self.choose_traces)
        trace_buttons.addWidget(self.import_traces)
        form.addRow("通道", self.channel)
        form.addRow("掃描", self.trace_mode)
        form.addRow(trace_buttons)
        form.addRow(self.trace_summary)
        form.addRow(self.refine_viewer)
        left.addWidget(data)

        bg = QGroupBox("② 背景歸一化")
        bl = QVBoxLayout(bg)
        self.bg_group = QButtonGroup(self)
        self.bg_already = QRadioButton("資料已去背景（_debg）")
        self.bg_reference = QRadioButton("參考線檔案 S / S_ref")
        self.bg_wings = QRadioButton("沒有參考線：用兩側翼基線")
        for i, button in enumerate((self.bg_already, self.bg_reference, self.bg_wings)):
            self.bg_group.addButton(button, i)
            bl.addWidget(button)
        row = QHBoxLayout()
        self.reference_label = QLabel("（未選擇）", wordWrap=True)
        self.reference_button = QPushButton("選擇…")
        row.addWidget(self.reference_label, 1)
        row.addWidget(self.reference_button)
        bl.addLayout(row)
        name = str(getattr(self.experiment, "display_name", "")).casefold()
        (self.bg_already if "debg" in name else self.bg_wings).setChecked(True)
        left.addWidget(bg)

        sections = QGroupBox("③ 分析")
        sl = QVBoxLayout(sections)
        self.do_quartic = QCheckBox("§4 |S|² 四次方擬合（必做）", checked=True, enabled=False)
        self.do_merging = QCheckBox("§6 W 形合併（二維資料）")
        self.do_map = QCheckBox("§5 整張圖整體擬合（較慢）")
        for box in (self.do_quartic, self.do_merging, self.do_map):
            sl.addWidget(box)
        self.geometry = QComboBox()
        self.geometry.addItem("自動判斷（LR 與 LA 比 AIC）", "auto")
        self.geometry.addItem("LR：CPAEP（YIG1 在 antinode、YIG2 在 node）", "LR")
        self.geometry.addItem("LA：RSMEP（兩顆都在 antinode）", "LA")
        self.geometry.setToolTip("§5 用哪個配置判斷 EP 條件。選定後若另一個配置明顯較好，模型比較會判 FAIL。")
        geo_row = QFormLayout()
        geo_row.addRow("預期配置", self.geometry)
        sl.addLayout(geo_row)
        self.cal_auto = QCheckBox("電流→頻率換算自動估計", checked=True)
        self.cal_c = QDoubleSpinBox(decimals=6, minimum=-1e9, maximum=1e9, enabled=False, suffix=" MHz/單位")
        self.cal_off = QDoubleSpinBox(decimals=4, minimum=-1e9, maximum=1e9, enabled=False, suffix=" MHz")
        cal = QFormLayout()
        cal.addRow(self.cal_auto)
        cal.addRow("c", self.cal_c)
        cal.addRow("f_off", self.cal_off)
        sl.addLayout(cal)
        left.addWidget(sections)
        self.input_groups = (data, bg, sections)

        self.run_button = QPushButton("④ 執行分析")
        self.run_button.setMinimumHeight(34)
        self.cancel_button = QPushButton("中斷", enabled=False)
        self.cancel_button.setMinimumHeight(34)
        run_row = QHBoxLayout()
        run_row.addWidget(self.run_button, 1)
        run_row.addWidget(self.cancel_button)
        left.addLayout(run_row)
        self.export_button = QPushButton("匯出結果資料夾…", enabled=False)
        self.settings_button = QPushButton("進階設定…")
        self.progress_bar = QProgressBar(minimum=0, maximum=1000, value=0, textVisible=True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setVisible(False)
        self.elapsed = QLabel("", wordWrap=True)
        self.status = QLabel("", wordWrap=True)
        for widget in (self.progress_bar, self.elapsed, self.status,
                       self.export_button, self.settings_button):
            left.addWidget(widget)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self._tick)
        self.started_at = 0.0
        self.fraction = 0.0
        self.last_move = 0.0
        help_label = QLabel(HELP, wordWrap=True)
        help_label.setTextFormat(Qt.TextFormat.RichText)
        left.addWidget(help_label)
        left.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(controls)
        scroll.setMinimumWidth(320)
        outer.addWidget(scroll)

        right = QSplitter(Qt.Orientation.Vertical)
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 0, 0, 0)
        self.result_picker = QComboBox()
        self.result_picker.setAccessibleName("選擇 Trace 擬合結果")
        self.result_picker.hide()
        result_row = QHBoxLayout()
        result_row.addWidget(self.result_picker, 1)
        self.refine_trace = QPushButton("精調這條 Trace…")
        self.refine_trace.hide()
        result_row.addWidget(self.refine_trace)
        self.to_animation = QPushButton("送到動畫演示")            # v1.1.0: Animation Demo › C
        self.to_animation.hide()
        result_row.addWidget(self.to_animation)
        tv.addLayout(result_row)
        self.summary = QLabel("尚未執行。", wordWrap=True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        tv.addWidget(self.summary)
        self.table = QTableWidget(0, 5)
        self.table.setProperty("lv_translate_cells", True)     # English interface: its Chinese texts in English
        self.table.setHorizontalHeaderLabels(["分析", "項目", "結果", "判斷", "備註"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        tv.addWidget(self.table)
        right.addWidget(top)
        self.tabs = QTabWidget()
        self.report = QTextBrowser()
        right.addWidget(self.tabs)
        right.setSizes([320, 520])
        outer.addWidget(right, 1)

        self.trace_mode.currentIndexChanged.connect(self._trace_mode_changed)
        self.channel.currentIndexChanged.connect(self._channel_changed)
        self.choose_traces.clicked.connect(self._choose_traces)
        self.import_traces.clicked.connect(self._import_traces)
        self.result_picker.currentIndexChanged.connect(self._select_result)
        self.refine_viewer.clicked.connect(self.refine_viewer_requested)
        self.refine_trace.clicked.connect(self._refine_current)
        self.to_animation.clicked.connect(self.send_to_animation)
        self.reference_button.clicked.connect(self._choose_reference)
        self.cal_auto.toggled.connect(lambda auto: (self.cal_c.setEnabled(not auto), self.cal_off.setEnabled(not auto)))
        self.run_button.clicked.connect(self.run)
        self.cancel_button.clicked.connect(self.cancel)
        self.export_button.clicked.connect(self._export)
        self.settings_button.clicked.connect(self._settings)
        self._channel_changed()

    def _channel_changed(self, *_):
        meta = self.channels.get(self.channel.currentData())
        two_d = self._entry_count(self.channel.currentData()) >= 5
        complex_ = bool(meta and meta.complex)
        self.do_merging.setEnabled(two_d)
        self.do_map.setEnabled(two_d and complex_)
        self.do_map.setToolTip("" if complex_ else "需要複數（實部+虛部）資料")
        if not two_d:
            self.do_merging.setChecked(False)
        if not two_d or not complex_:
            self.do_map.setChecked(False)
        self._trace_mode_changed()

    def _trace_mode_changed(self, *_):
        mode = self.trace_mode.currentData()
        self.choose_traces.setEnabled(mode == "manual" and self.channel.currentData() is not None)
        self.trace_summary.setVisible(mode != "auto")
        if mode == "viewer":
            self.trace_summary.setText("執行時讀取 Viewer 目前選取的 Trace。")
        elif mode == "manual":
            entries = self.trace_choices.get(self.channel.currentData(), ())
            listed = "、".join(str(entry + 1) for entry in entries[:6])
            self.trace_summary.setText(f"已選 {len(entries)} 條 · {listed}{'…' if len(entries) > 6 else ''}"
                                       if entries else "請選取要擬合的 Trace。")

    def _entry_count(self, channel):
        return max(1, int(self.channels[channel].n_entries or 1)) if channel in self.channels else 0

    def _choose_traces(self):
        channel = self.channel.currentData()
        sweep, unit = (), ""
        axes = self.experiment.step_axes
        if axes:
            axis = axes[0]
            unit = axis.channel.unit or ""
            sweep = axis.values
        dialog = _TracePicker(self._entry_count(channel), self.trace_choices.get(channel, ()),
                              sweep, unit, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.trace_choices[channel] = tuple(sorted(dialog.selected))
            self._trace_mode_changed()

    def _viewer_entries(self):
        channel, entries = self.viewer_selection()
        if channel not in self.channels:
            raise ValueError("Viewer 目前的通道無法做頻率擬合。請在 Viewer 選擇頻率通道。")
        if not entries or any(not 0 <= entry < self._entry_count(channel) for entry in entries):
            raise ValueError("Viewer 選取中含有超出這個通道量測範圍的 Trace。")
        return channel, tuple(entries)

    def _import_traces(self):
        try:
            channel, entries = self._viewer_entries()
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.trace_choices[channel] = entries
        self.channel.setCurrentIndex(self.channel.findData(channel))
        self.trace_mode.setCurrentIndex(self.trace_mode.findData("manual"))
        self._trace_mode_changed()
        self.status.setText(f"已從 Viewer 帶入 {len(entries)} 條 Trace。")

    def _choose_reference(self):
        start = str(Path(str(getattr(self.experiment, "source_path", ""))).parent)
        path, _ = QFileDialog.getOpenFileName(self, "選擇參考線（兩顆 YIG 都失諧）", start,
                                              "VNA data (*.nc *.hdf5 *.h5)")
        if path:
            self.reference_path = path
            self.reference_label.setText(Path(path).name)
            self.bg_reference.setChecked(True)

    def _settings(self):
        dialog = SettingsDialog(self.config, self)
        code = dialog.exec()
        if code == 2:
            self.config = CPAEPConfig()
        elif code == QDialog.DialogCode.Accepted:
            try:
                self.config = dialog.result_config()
            except ValueError as error:
                QMessageBox.warning(self, "進階設定", f"數值格式錯誤：{error}")

    # ------------------------------------------------------------- running
    def set_active(self, active):
        self.active = active

    def run(self):
        if self.busy or self.exporting:
            return
        channel = self.channel.currentData()
        if channel is None:
            self.status.setText("這份資料沒有以頻率為 X 軸的通道。")
            return
        entries = None
        source = self.trace_mode.currentData()
        if source == "manual":
            entries = self.trace_choices.get(channel, ())
            if not entries:
                self.status.setText("請先選取要擬合的 Trace。")
                return
        elif source == "viewer":
            try:
                channel, entries = self._viewer_entries()
            except ValueError as error:
                self.status.setText(str(error))
                return
            self.channel.setCurrentIndex(self.channel.findData(channel))
        mode = {0: "already", 1: "reference", 2: "wings"}[self.bg_group.checkedId()]
        if mode == "reference" and not self.reference_path:
            self.status.setText("請先選擇參考線檔案，或改用其他背景方式。")
            return
        try:
            dataset = dataset_from_experiment(self.experiment, channel)
        except Exception as error:
            self.status.setText(f"讀取資料失敗：{error}")
            return
        if entries and any(entry >= dataset.n_entries for entry in entries):
            self.status.setText("選取中含有超出這個通道已量測範圍的 Trace。")
            return
        sections = ["quartic"]
        if self.do_merging.isChecked():
            sections.append("merging")
        if self.do_map.isChecked():
            sections.append("map")
        calibration = None if self.cal_auto.isChecked() else Calibration(self.cal_c.value(), self.cal_off.value(),
                                                                         source="使用者輸入")
        cfg = self.config.with_changes(expected_geometry=self.geometry.currentData())
        kwargs = dict(dataset=dataset, cfg=cfg, normalisation=mode, entries=entries,
                      sections=tuple(sections), calibration=calibration)
        self.generation += 1
        self.cancellation = Event()
        self.busy = True
        self.run_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.settings_button.setEnabled(False)
        for group in self.input_groups:
            group.setEnabled(False)
        self.export_button.setEnabled(False)
        self.refine_trace.setEnabled(False)
        self.status.setText("分析中 …")
        self.started_at = self.last_move = time.monotonic()
        self.fraction = 0.0
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self._tick()
        self.clock.start()
        self.run_language = self._report_language()
        job = _Job(self.generation, kwargs, self.reference_path if mode == "reference" else "",
                   self.cancellation, self.run_language)
        job.signals.progress.connect(self._progress, Qt.ConnectionType.QueuedConnection)
        job.signals.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def cancel(self):
        if self.cancellation is not None and not self.cancellation.is_set():
            self.cancellation.set()
            self.cancel_button.setEnabled(False)
            self.status.setText("正在中斷擬合 …")

    @Slot(int, object, float)
    def _progress(self, generation, message, fraction):
        if generation != self.generation or self.cancellation is None or self.cancellation.is_set():
            return
        if message:
            self.status.setText(message)
        if fraction > self.fraction:
            self.fraction = fraction
            self.last_move = time.monotonic()
            self.progress_bar.setValue(int(round(fraction * 1000)))

    @staticmethod
    def _clock_text(seconds):
        seconds = int(max(seconds, 0))
        return f"{seconds // 60}:{seconds % 60:02d}"

    def _tick(self):
        """Runs every second even when a long step reports nothing, so the panel never looks frozen."""
        now = time.monotonic()
        spent = now - self.started_at
        text = f"已執行 {self._clock_text(spent)}"
        stopping = self.cancellation is not None and self.cancellation.is_set()
        if self.fraction >= 0.05 and not stopping:
            text += f"　預估剩餘約 {self._clock_text(spent * (1 - self.fraction) / self.fraction)}"
        if now - self.last_move > 20 and not stopping:
            text += f"　（這一步較久，仍在計算中：已 {int(now - self.last_move)} 秒）"
        self.elapsed.setText(text)

    @Slot(int, object, str, bool)
    def _finished(self, generation, result, error, cancelled):
        if generation != self.generation:
            return
        cancelled = cancelled or (self.cancellation is not None and self.cancellation.is_set())
        self.busy = False
        self.run_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.settings_button.setEnabled(True)
        for group in self.input_groups:
            group.setEnabled(True)
        self.clock.stop()
        self._tick()
        self.cancellation = None
        self.export_button.setEnabled(self.bundle is not None)
        self.refine_trace.setEnabled(True)
        if cancelled:
            self.progress_bar.hide()
            self.status.setText("已中斷，保留上次完成的結果。" if self.bundle else "已中斷擬合。")
            return
        if result is None:
            self.progress_bar.hide()
            self.status.setText(f"失敗：{error}")
            return
        failures = [f"Trace {entry + 1}：{reason}" for entry, reason in result.failures.items()]
        if not result.results:
            self.progress_bar.hide()
            self.status.setText("沒有 Trace 完成擬合。" + "；".join(failures))
            return
        self.progress_bar.setValue(1000)
        self.trace_run = result
        self.result_picker.blockSignals(True)
        self.result_picker.clear()
        for bundle in result.results:
            label = f"Trace {bundle.entry + 1} · {bundle.quartic.overall}"
            if result.is_batch and (bundle.map is not None or bundle.merging is not None):
                label += " · 整體分析"
            self.result_picker.addItem(label)
        self.result_picker.blockSignals(False)
        self.result_picker.setVisible(result.is_batch)
        self.status.setText(f"完成 {len(result.results)} 條 Trace（{result.elapsed_s} 秒）。" +
                            (f" 未完成：{'；'.join(failures)}" if failures else ""))
        self._select_result(0)
        self.export_button.setEnabled(True)
        source = getattr(self.experiment, "source_path", None)
        if source:
            from app.pet.hooks import fit_done

            entries = sorted(bundle.entry for bundle in result.results)
            fit_done("ep", source, len(entries), ",".join(str(e) for e in entries[:50]))   # 1.1.0: fit EXP

    def _select_result(self, index):
        if self.trace_run and 0 <= index < len(self.trace_run.results):
            self.bundle = self.trace_run.results[index]
            self._show(self.bundle)

    def _refine_current(self):
        if self.bundle is not None and not (self.busy or self.exporting):
            self.refine_trace_requested.emit(self.bundle)

    def attach_scaling(self, channel, entry, snapshot):
        if self.trace_run is None or self.busy or self.exporting:
            return False
        for bundle in self.trace_run.results:
            if bundle.entry == entry and bundle.dataset.channel == channel:
                bundle.scaling_report = snapshot
                if bundle is self.bundle:
                    self._show_summary(bundle)
                    with report_language(self._bundle_language()):
                        self.report.setMarkdown(cpaep_report.report_markdown(bundle))
                return True
        return False

    # ------------------------------------------------------------- display
    def _show_summary(self, bundle):
        parts = []
        for name, result in (("§4 四次方", bundle.quartic), ("§5 二維圖", bundle.map)):
            if result is not None:
                color = cpaep_report.VERDICT_COLORS[result.overall]
                parts.append(f"<b>{name}：<span style='color:{color}'>{result.overall}（{VERDICT_TEXT[result.overall]}）</span></b>")
                if result is bundle.map:                    # 2026-12-13: which geometry, and how sure
                    from ..cpaep.fit_map import geometry_reading

                    parts.append(escape(f"配置：{geometry_reading(result)}"))
        if bundle.errors:
            parts.extend(escape(reason) for reason in bundle.errors.values())
        if bundle.scaling_report is not None:
            parts.append("已加入單條精調")
        conclusion = bundle.quartic.conclusion if bundle.quartic else ""
        self.summary.setText("　".join(parts) + f"<br>{conclusion}")

    def send_to_animation(self):
        """The §5 fit of this result to the Animation Demo window (C: energy exchange and Riemann surface)."""
        from app.animation.ep import model_from_bundle

        if self.bundle is None:
            return None
        try:
            model = model_from_bundle(self.bundle)
        except ValueError as error:
            self.status.setText(str(error))
            return None
        owner = self.window()
        while owner is not None and not hasattr(owner, "send_to_animation"):
            owner = owner.parentWidget()
        if owner is None:
            return None
        return owner.send_to_animation(model.to_dict())

    def _show(self, bundle):
        self.refine_trace.show()
        self.to_animation.setVisible(getattr(bundle, "map", None) is not None)
        self._show_summary(bundle)
        rows = cpaep_report.all_checks(bundle)
        self.table.setRowCount(len(rows))
        for i, (section, check) in enumerate(rows):
            for j, text in enumerate((section, check.item, check.value, VERDICT_TEXT[check.verdict], check.note)):
                item = QTableWidgetItem(text)
                item.setToolTip(f"通過條件：{check.rule}")
                if j == 3:
                    item.setForeground(QColor(cpaep_report.VERDICT_COLORS[check.verdict]))
                self.table.setItem(i, j, item)
        self.table.resizeRowsToContents()

        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            if widget is not self.report:
                widget.deleteLater()
        self.figures = cpaep_report.figures(bundle)
        titles = {"fig_quartic_fit": "四次方擬合", "fig_loglog_slope": "log-log 斜率", "fig_profile_n": "χ²(n) profile",
                  "fig_residuals": "殘差", "fig_W_merging": "W 形合併", "fig_map_fit": "二維擬合",
                  "fig_complex_plane": "零點/極點", "fig_sqrt_scaling": "根號行為"}
        for name, fig in self.figures.items():
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            canvas = FigureCanvasQTAgg(fig)
            lay.addWidget(NavigationToolbar2QT(canvas, page))
            lay.addWidget(canvas, 1)
            self.tabs.addTab(page, titles.get(name, name))
        with report_language(self._bundle_language()):
            self.report.setMarkdown(cpaep_report.report_markdown(bundle))
        self.tabs.addTab(self.report, "報告")

    # -- v1.1.0: the fitting window's Output settings (report language, common name, folder) -------------
    def _window_option(self, name, default):
        window = self.window()
        getter = getattr(window, name, None)
        try:
            return getter() if callable(getter) else default
        except Exception:  # noqa: BLE001 - a stand-alone panel (tests) has no such window
            return default

    def _report_language(self) -> str:
        from ..report_lang import program_language

        return self._window_option("report_language", program_language())

    def _bundle_language(self) -> str:
        return getattr(self, "run_language", None) or self._report_language()

    def _ask_export(self, start, name):
        """The fitting window's export window (folder, common name, report language)."""
        from ..cpaep.report import PDF_NAMES, prefixed

        def preview(folder, common, language):
            base = Path(folder or start) / (common or f"EP_{name or 'result'}")
            return str(base / prefixed(PDF_NAMES[language], common))

        ask = getattr(self.window(), "ask_export", None)
        if ask is not None:
            return ask(report=True, default_folder=start, preview=preview, title="EP 匯出")
        from .export_dialog import ExportDialog                 # a panel on its own (tests)

        dialog = ExportDialog(self, report=True, default_folder=start, preview=preview, title="EP 匯出")
        return dialog.values() if dialog.exec() == ExportDialog.DialogCode.Accepted else None

    def _export(self):
        if self.bundle is None or self.busy or self.exporting:
            return
        start = str(Path(str(getattr(self.experiment, "source_path", ""))).parent)
        source = Path(str(self.bundle.dataset.source))
        name = source.stem if source.suffix.lower() in (".nc", ".hdf5", ".h5") else source.name
        answer = self._ask_export(start, name)
        if answer is None:
            return
        path, common, language = answer["folder"] or start, answer["name"], answer["language"] or "zh"
        # A result analysed in the other language is translated sentence by sentence (nothing is re-run).
        self._write_export(path, common, language, name)

    def _write_export(self, path, common, language, name=None):
        if name is None:
            source = Path(str(self.bundle.dataset.source))
            name = source.stem if source.suffix.lower() in (".nc", ".hdf5", ".h5") else source.name
        if self.trace_run.is_batch:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = Path(path) / (common or f"EP_{name or 'result'}_{'多Trace' if language == 'zh' else 'traces'}_{stamp}")
            self.exporting = True
            self.run_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.refine_trace.setEnabled(False)
            self.status.setText(f"正在匯出 {len(self.trace_run.results)} 條 Trace …")
            job = _BatchExport(self.trace_run, target, language, common, self._bundle_language())
            job.signals.finished.connect(self._export_finished, Qt.ConnectionType.QueuedConnection)
            QThreadPool.globalInstance().start(job)
            return
        target = Path(path) / (common or f"EP_{name or 'result'}")
        try:
            with report_language(language), results_made_in(self._bundle_language()):
                target = cpaep_report.export(self.bundle, target, self.figures, prefix=common)
        except Exception as error:
            QMessageBox.warning(self, "匯出", str(error))
            return
        self.status.setText(f"已匯出到 {target}")

    @Slot(object, str)
    def _export_finished(self, target, error):
        self.exporting = False
        self.run_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self.refine_trace.setEnabled(True)
        if target is None:
            self.status.setText(f"匯出失敗：{error}")
        else:
            self.status.setText(f"已匯出到 {target}")
