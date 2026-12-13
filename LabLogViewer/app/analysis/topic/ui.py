"""Topic Analysis panels: shared calibration, BIC / dark state, Giant Spin Ensemble, Band Gap.

Each panel exposes ``center`` (plots and table), ``side`` (its settings) and ``bar`` (its actions) so the analysis
window can place them in its step layout. Work runs in the Qt thread pool and can be stopped.
"""

from __future__ import annotations

import csv
from pathlib import Path
from threading import Event

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QProgressBar, QPushButton, QRadioButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import core, ports, theory
from app.analysis.yig_fitting.cpaep.preprocess import dataset_from_experiment, frequency_channels, load_dataset
from app.analysis.yig_fitting.ui.plots import _CanvasWidget


# ---------------------------------------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------------------------------------
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    @Slot()
    def run(self):
        try:
            result = self.fn(lambda i, n: self.signals.progress.emit(int(i), int(n)))
        except core.Cancelled:
            self.signals.failed.emit("已中斷。")
            return
        except Exception as error:                      # noqa: BLE001 - shown to the user
            self.signals.failed.emit(str(error) or type(error).__name__)
            return
        self.signals.done.emit(result)


class Canvas(_CanvasWidget):
    """One matplotlib figure with the analysis window's copy / save / view-all tools.

    Drawing waits until the canvas is shown: a hidden canvas never queues a redraw that could outlive it."""

    def __init__(self, parent=None):
        super().__init__((8, 4.6), parent, tool_row=True)
        self._pending = None

    def showEvent(self, event):  # noqa: N802 - Qt API
        super().showEvent(event)
        self._render()

    def _render(self):
        if self._pending is None or not self.isVisible():
            return
        fn, self._pending = self._pending, None
        fn()
        self.apply_scientific_plot_appearance(self._plot_colors, draw=False)
        self.canvas.draw_idle()

    def draw(self, fn, title: str = ""):
        def paint():
            self.fig.clear()
            ax = self.fig.add_subplot(111)
            try:
                fn(ax)
            except Exception as error:                  # noqa: BLE001 - a plot never takes the panel down
                ax.text(0.5, 0.5, f"無法畫圖：{error}", ha="center", va="center", transform=ax.transAxes)
            if title:
                ax.set_title(title, fontsize=10)
            ax.grid(alpha=0.3)
            if ax.get_legend_handles_labels()[0]:
                ax.legend(fontsize=8)
            self.fig.tight_layout()
        self._pending = paint
        self._render()

    def draw_figure(self, fn):
        """Draw with the whole figure (several axes): ``fn(fig)``."""
        def paint():
            self.fig.clear()
            try:
                fn(self.fig)
            except Exception as error:                  # noqa: BLE001 - a plot never takes the panel down
                ax = self.fig.add_subplot(111)
                ax.text(0.5, 0.5, f"無法畫圖：{error}", ha="center", va="center", transform=ax.transAxes)
            self.fig.tight_layout()
        self._pending = paint
        self._render()

    def message(self, text: str):
        def paint():
            self.fig.clear()
            ax = self.fig.add_subplot(111)
            ax.axis("off")
            ax.text(0.5, 0.5, text, ha="center", va="center", wrap=True, transform=ax.transAxes)
        self._pending = paint
        self._render()


def _dspin(lo, hi, value, decimals=3, suffix="", step=None):
    sp = QDoubleSpinBox()
    sp.setRange(lo, hi)
    sp.setDecimals(decimals)
    sp.setValue(value)
    sp.setKeyboardTracking(False)
    if suffix:
        sp.setSuffix(suffix)
    if step:
        sp.setSingleStep(step)
    return sp


def _column(*widgets):
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.setContentsMargins(6, 6, 6, 6)
    for wdg in widgets:
        lay.addWidget(wdg)
    lay.addStretch()
    return page


def _table(headers):
    table = QTableWidget(0, len(headers))
    table.setProperty("lv_translate_cells", True)            # English interface: its Chinese texts in English
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    return table


def _fill(table, rows):
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if isinstance(value, float):
                value = "" if not np.isfinite(value) else f"{value:.6g}"
            table.setItem(r, c, QTableWidgetItem(str(value)))


class _Panel(QObject):
    """Common pieces: center tabs, side column, action bar with run / stop / progress / status / export."""

    def __init__(self, ctx, run_text, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.cancel = Event()
        self.job = None
        self.center = QTabWidget()
        self.run_button = QPushButton(run_text)
        self.run_button.setStyleSheet("font-weight: bold; padding: 5px;")
        self.stop_button = QPushButton("中斷")
        self.stop_button.setEnabled(False)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(180)
        self.progress.setVisible(False)
        self.status = QLabel("尚未執行。")
        self.export_button = QPushButton("匯出 CSV…")
        self.export_button.setEnabled(False)
        self.copy_button = QPushButton("複製摘要")
        self.copy_button.setEnabled(False)
        self.report_button = QPushButton("匯出 PDF 報告…")             # v1.1.0
        self.report_button.setEnabled(False)
        self.animation_button = QPushButton("送到動畫演示")             # v1.1.0: Animation Demo › B / D
        self.animation_button.hide()
        self.bar = QWidget()
        lay = QHBoxLayout(self.bar)
        lay.setContentsMargins(8, 4, 8, 6)
        for wdg in (self.run_button, self.stop_button, self.progress, self.status):
            lay.addWidget(wdg)
        lay.addStretch()
        lay.addWidget(self.animation_button)
        lay.addWidget(self.copy_button)
        lay.addWidget(self.export_button)
        lay.addWidget(self.report_button)
        self.verdict = QLabel("")
        self.verdict.setObjectName("topicVerdict")
        self.verdict.setStyleSheet("font-weight: 600;")
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.result_group = QGroupBox("結果")
        rl = QVBoxLayout(self.result_group)
        rl.addWidget(self.verdict)
        rl.addWidget(self.summary)
        self.run_button.clicked.connect(self.start)
        self.stop_button.clicked.connect(self.cancel.set)
        self.copy_button.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.summary_text()))
        self.export_button.clicked.connect(self.export)
        self.report_button.clicked.connect(self.export_report)
        self.animation_button.clicked.connect(self.send_to_animation)

    # -- running
    def start(self):
        if self.job is not None:
            return
        try:
            work = self.prepare()
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.cancel.clear()
        self.job = _Job(work)
        self.job.signals.done.connect(self._done)
        self.job.signals.failed.connect(self._failed)
        self.job.signals.progress.connect(self._progress)
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.status.setText("執行中⋯")
        QThreadPool.globalInstance().start(self.job)

    def _progress(self, i, n):
        if n > 0:
            self.progress.setRange(0, n)
            self.progress.setValue(i)

    def _finish(self):
        self.job = None
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.progress.setVisible(False)

    def _failed(self, text):
        self._finish()
        self.status.setText(text)

    def _done(self, result):
        self._finish()
        self.show_result(result)
        self.export_button.setEnabled(True)
        self.copy_button.setEnabled(True)
        self.report_button.setEnabled(True)
        self.animation_button.setVisible(self.animation_payload() is not None)

    def wait(self, timeout_ms=60000):
        """Tests: block until the running job ends."""
        from PySide6.QtCore import QCoreApplication, QElapsedTimer

        timer = QElapsedTimer()
        timer.start()
        while self.job is not None and timer.elapsed() < timeout_ms:
            QCoreApplication.processEvents()
            QThreadPool.globalInstance().waitForDone(20)
        QCoreApplication.processEvents()

    # -- to implement
    def prepare(self):
        raise NotImplementedError

    def show_result(self, result):
        raise NotImplementedError

    def summary_text(self) -> str:
        return f"{self.verdict.text()}\n{self.summary.text()}"

    def export_rows(self):
        return [], []

    def export(self):
        headers, rows = self.export_rows()
        if not rows:
            return
        start = str(Path(str(getattr(self.ctx.experiment, "source_path", ""))).with_suffix(".csv"))
        path, _ = QFileDialog.getSaveFileName(self.center, "匯出 CSV", start, "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            for line in self.ctx.provenance() + [self.verdict.text()] + self.summary.text().splitlines():
                writer.writerow([f"# {line}"])
            writer.writerow(headers)
            writer.writerows(rows)
            self._write_faq(writer)
        self.write_animation_result(path)
        self.status.setText(f"已匯出：{Path(path).name}")

    # -- Animation Demo (v1.1.0) ------------------------------------------------------------------------------
    def animation_payload(self) -> dict | None:
        """What the Animation Demo can show of this result (None: nothing)."""
        return None

    def send_to_animation(self):
        payload = self.animation_payload()
        if payload is None:
            return None
        owner = self.center.window()
        while owner is not None and not hasattr(owner, "send_to_animation"):
            owner = owner.parentWidget()
        return owner.send_to_animation(payload) if owner is not None else None

    def write_animation_result(self, beside: str) -> str | None:
        """``<name>_topic_result.json`` next to an exported file, for Animation Demo › Load Result…."""
        import json

        payload = self.animation_payload()
        if payload is None:
            return None
        target = Path(beside).with_name(Path(beside).stem + "_topic_result.json")
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(target)

    def report_target(self, folder: str, name: str, language: str) -> str:
        """Where the PDF goes: ``folder[/name]/[name_]專題分析報告_<kind>.pdf`` (never over an older one)."""
        import os

        from app.analysis.yig_fitting.controller import unique_path
        from app.analysis.yig_fitting.cpaep.report import prefixed
        from app.analysis.yig_fitting.report_lang import report_language

        from .report import file_name

        with report_language(language):
            sample = file_name(getattr(self, "kind", ""))
        base = os.path.join(folder, name) if name else folder
        return unique_path(os.path.join(base, prefixed(sample, name)))

    def export_report(self):
        """v1.1.0: the PDF report of this analysis — the export window asks folder, common name and language."""
        from app.analysis.yig_fitting.core.paths import default_output_dir
        from app.analysis.yig_fitting.ui.export_dialog import ExportDialog

        from .report import write_report

        source = str(getattr(self.ctx.experiment, "source_path", "") or "")
        default = default_output_dir(source or None)
        dialog = ExportDialog(self.center, report=True, default_folder=default, title="匯出 PDF 報告",
                              preview=lambda folder, name, language: self.report_target(folder or default, name,
                                                                                         language))
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        target = self.report_target(values["folder"], values["name"], values["language"] or "zh")
        try:
            write_report(self, target, values["language"] or "zh")
            self.write_animation_result(target)
        except Exception as error:  # noqa: BLE001 - a failed report must not take the analysis with it
            self.status.setText(f"PDF 報告失敗：{error}")
            return
        self.status.setText(f"已匯出：{Path(target).name}")

    def _write_faq(self, writer):
        """v1.1.0: the questions people ask about this analysis, after the data, as comment lines."""
        from app.analysis.yig_fitting.faq import topic_faq
        from app.analysis.yig_fitting.report_lang import T, program_language, report_language

        with report_language(program_language()):
            writer.writerow([])
            writer.writerow([f"# {T('常見問題', 'Frequently asked questions')}"])
            for question, answer in topic_faq(getattr(self, "kind", "") or "calib"):
                writer.writerow([T("# 問：", "# Q: ") + question])
                writer.writerow([f"#   {answer}"])


def _trace_on(experiment, channel, entry, f_hz, mask=None):
    """Complex trace of ``channel`` (one entry, or the average) interpolated to ``f_hz``; None if not complex."""
    ds = dataset_from_experiment(experiment, channel)
    if not ds.is_complex:
        return None
    vals = ds.values
    if entry is not None:
        z = vals[:, entry]
    else:
        use = mask if mask is not None and mask.size == vals.shape[1] and mask.any() else slice(None)
        z = np.nanmean(vals[:, use], axis=1)
    return np.interp(f_hz, ds.frequency_hz, np.real(z)) + 1j * np.interp(f_hz, ds.frequency_hz, np.imag(z))


def _port_combo(channels, special):
    """A channel picker: special entries first (label, data), then every frequency channel with its port meaning."""
    box = QComboBox()
    for label, data in special:
        box.addItem(label, data)
    for name in channels:
        info = ports.describe(name)
        box.addItem(f"{name}（{info}）" if info else name, name)
    return box


def _cal_label(ctx) -> str:
    return ports.s_label(ctx.cal.channel) if ctx.cal is not None else "S"


# ---------------------------------------------------------------------------------------------------------------
# shared calibration
# ---------------------------------------------------------------------------------------------------------------
class TopicContext(QObject):
    calibrated = Signal(object)

    def __init__(self, experiment, parent=None):
        super().__init__(parent)
        self.experiment = experiment
        self.channels = frequency_channels(experiment)
        self.cal: core.Calibrated | None = None
        self.latest: dict = {}                     # last result of each analysis (bic / gse / gap / combo)
        self.reference_path = ""
        self._settings = {}

    def snapshot(self, panel) -> dict:
        return dict(channel=panel.channel.currentData(), mode=panel.mode(), reference=self.reference_path,
                    delay=panel.remove_delay.isChecked(), exclude=panel.exclude.text(),
                    window_mhz=panel.window.value(), port=panel.port.text(), circulator=panel.circulator.text(),
                    mhz_per_unit=panel.mhz_per_unit.value())

    def build(self, settings, cancel, progress=None) -> core.Calibrated:
        channel = settings["channel"]
        if channel is None:
            raise ValueError("這份資料沒有以頻率為 X 軸的通道。")
        ds = dataset_from_experiment(self.experiment, channel)
        reference = None
        if settings["mode"] == "reference":
            if not settings["reference"]:
                raise ValueError("選了參考線校正，請先選擇參考線檔案。")
            reference = load_dataset(settings["reference"], channel if channel else None)
        exclude = core.parse_entries(settings["exclude"], ds.n_entries)
        window = settings["window_mhz"] * 1e6 if settings["window_mhz"] > 0 else None
        if progress:
            progress(0, 1)
        return core.calibrate(ds, settings["mode"], reference, settings["delay"], exclude, window, cancel)

    def provenance(self) -> list[str]:
        s = self._settings
        modes = {"reference": "參考線 S / S_ref", "environment": "背景振幅、相位與線路延遲", "wings": "兩側翼基線",
                 "median": "掃描中位數參考線",
                 "already": "資料已去背景"}
        return [f"來源：{getattr(self.experiment, 'source_path', '')}",
                f"通道：{s.get('channel', '')}　實體埠：{s.get('port', '')}　環行器：{s.get('circulator', '')}",
                f"校正：{modes.get(s.get('mode'), s.get('mode', ''))}"
                + (f"（{Path(s['reference']).name}）" if s.get("reference") else ""),
                f"排除 trace：{s.get('exclude') or '無'}"]

    def set_result(self, settings, cal):
        self._settings = settings
        self.cal = cal
        self.calibrated.emit(cal)


class CalibPanel(_Panel):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, "校正並追蹤分支", parent)
        self.channel = QComboBox()
        for name, meta in ctx.channels.items():
            info = ports.describe(name)
            extra = "、".join(x for x in (info, "" if meta.complex else "只有大小") if x)
            self.channel.addItem(f"{name}（{extra}）" if extra else name, name)
        self.port_info = QLabel("")
        self.port_info.setWordWrap(True)
        self.channel.currentIndexChanged.connect(lambda _i: self._update_port_info())
        self._update_port_info()
        self.sweep_label = QLabel(self._sweep_text())
        self.sweep_label.setWordWrap(True)
        data = QGroupBox("資料")
        fl = QFormLayout(data)
        fl.addRow("通道", self.channel)
        fl.addRow(self.port_info)
        fl.addRow("掃描", self.sweep_label)

        self.bg_reference = QRadioButton("參考線檔案 S / S_ref")
        # 1.1.2 (user, 2026-12-13): only EP uses the wings; the default here is the environment term (Probst 2015)
        self.bg_environment = QRadioButton("沒有參考線：背景振幅、相位與線路延遲（建議）")
        self.bg_environment.setToolTip("每條 trace 除以整體的 a·e^{iα}·e^{−2πifτ}（Probst et al. 2015 的環境模型），"
                                       "不做兩翼多項式；共振擬合會再擬合剩下的 a 與 τ。共振移動或阻帶很寬時也適用。")
        self.bg_wings = QRadioButton("沒有參考線：用兩側翼基線（EP 用，這裡不建議）")
        self.bg_median = QRadioButton("沒有參考線：用掃描的中位數 trace")
        self.bg_median.setToolTip("每個頻點取所有 trace 的中位數當參考線：背景固定、共振隨掃描移動（例如磁通掃描）時最好用；"
                                  "共振一直停在同一頻率時不適用")
        self.bg_already = QRadioButton("資料已去背景（_debg）")
        self.bg_group = QButtonGroup(self)
        for button in (self.bg_reference, self.bg_environment, self.bg_wings, self.bg_median, self.bg_already):
            self.bg_group.addButton(button)
        source = str(getattr(ctx.experiment, "source_path", "")).casefold()
        (self.bg_already if "debg" in source else self.bg_environment).setChecked(True)
        self.choose_reference = QPushButton("選擇參考線檔…")
        self.reference_label = QLabel("（未選擇）")
        self.remove_delay = QCheckBox("扣除殘餘線路延遲（側翼相位斜率）")
        bg = QGroupBox("背景歸一化")
        bl = QVBoxLayout(bg)
        for wdg in (self.bg_reference, self.choose_reference, self.reference_label, self.bg_environment, self.bg_wings,
                    self.bg_median,
                    self.bg_already,
                    self.remove_delay):
            bl.addWidget(wdg)

        self.exclude = QLineEdit()
        self.exclude.setPlaceholderText("例：3, 7-9（trace 編號）")
        self.window = _dspin(0, 1e5, 0, 3, " MHz")
        self.window.setToolTip("每條 trace 只在上一條的共振附近找；0 = 自動：在所有 trace 上找一條連續的分支（跳到固定背景凹陷或別的模態會被排除）")
        self.mhz_per_unit = _dspin(0, 1e9, 0, 6, " MHz／掃描單位")
        self.mhz_per_unit.setToolTip("把掃描值（例如電流）換成失諧 δ；0 = 不換算，直接用掃描值")
        track = QGroupBox("排除與分支追蹤")
        tl = QFormLayout(track)
        tl.addRow("排除 trace", self.exclude)
        tl.addRow("追蹤窗", self.window)
        tl.addRow("掃描 → 失諧", self.mhz_per_unit)

        self.port = QLineEdit()
        self.port.setPlaceholderText("例：埠 2 ← 埠 1")
        self.circulator = QLineEdit()
        self.circulator.setPlaceholderText("例：無")
        port_box = QGroupBox("物理埠與接法（匯出時記錄）")
        pl = QFormLayout(port_box)
        pl.addRow("裝置實體埠", self.port)
        pl.addRow("環行器接法", self.circulator)

        self.side = _column(data, bg, track, port_box, self.result_group)
        self.before_after = Canvas()
        self.branch_plot = Canvas()
        self.map_plot = Canvas()
        self.mask_plot = Canvas()
        self.notes = QLabel("")
        self.notes.setWordWrap(True)
        for canvas, title in ((self.before_after, "校正前後"), (self.map_plot, "校正後 2D"),
                              (self.branch_plot, "分支追蹤"), (self.mask_plot, "有效點遮罩")):
            canvas.message("按「校正並追蹤分支」。")
            self.center.addTab(canvas, title)
        self.choose_reference.clicked.connect(self._choose_reference)

    def _update_port_info(self):
        name = self.channel.currentData()
        if ports.is_reflection(name):
            text = (f"{ports.describe(name)}。共振模型相同，κ_ext 是該埠看到的耦合（單埠端耦合時為 2 倍單埠耦合率）；"
                    "GSE 耦合模型與 Bloch 色散需要透射通道（Sij，i ≠ j）。")
        elif ports.is_transmission(name):
            pr = ports.partners(self.ctx.channels, name)
            found = [ports.s_label(pr[k]) for k in ("s11", "s12", "s22") if pr.get(k)]
            text = f"{ports.describe(name)}。同一對埠的其他通道：" + ("、".join(found) if found else "沒有")
        else:
            text = "通道名稱不是 Sij：當成透射處理。"
        self.port_info.setText(text)

    def _sweep_text(self):
        axes = list(getattr(self.ctx.experiment, "step_axes", []) or [])
        if not axes:
            return "單條 trace"
        axis = axes[0]
        return f"{axis.channel.name}（{axis.channel.unit or '無單位'}）· {len(axis.values)} 點"

    def mode(self):
        if self.bg_reference.isChecked():
            return "reference"
        if self.bg_median.isChecked():
            return "median"
        if self.bg_environment.isChecked():
            return "environment"
        return "already" if self.bg_already.isChecked() else "wings"

    def _choose_reference(self):
        start = str(Path(str(getattr(self.ctx.experiment, "source_path", ""))).parent)
        path, _ = QFileDialog.getOpenFileName(self.center, "選擇參考線（無週期參考件／遠失諧）", start,
                                              "VNA data (*.nc *.hdf5 *.h5)")
        if path:
            self.ctx.reference_path = path
            self.reference_label.setText(Path(path).name)
            self.bg_reference.setChecked(True)

    def prepare(self):
        settings = self.ctx.snapshot(self)
        cancel = self.cancel
        self._pending = settings
        return lambda progress: self.ctx.build(settings, cancel, progress)

    def show_result(self, cal: core.Calibrated):
        self.ctx.set_result(self._pending, cal)
        x, label = cal.x_axis()
        f = cal.f_hz / 1e9
        tdb = cal.transmission_db()
        used = np.flatnonzero(cal.mask)

        def before_after(ax):
            raw = dataset_from_experiment(self.ctx.experiment, cal.channel).values
            with np.errstate(divide="ignore"):
                raw_db = 20 * np.log10(np.abs(raw)) if cal.is_complex else 10 * np.log10(np.abs(raw))
            j = int(used[len(used) // 2]) if used.size else 0
            ax.plot(f, raw_db[:, j], lw=1, label=f"原始（trace {j + 1}）")
            ax.plot(f, tdb[:, j], lw=1.4, label="校正後")
            ax.set(xlabel="頻率 (GHz)", ylabel="dB")

        def map_(ax):
            ax.pcolormesh(f, x, tdb.T, shading="auto", cmap="viridis")
            ok = np.isfinite(cal.branch_hz)
            ax.plot(cal.branch_hz[ok] / 1e9, x[ok], "w.", ms=3, label="追蹤的分支")
            ax.set(xlabel="頻率 (GHz)", ylabel=label)

        def branch(ax):
            ok = np.isfinite(cal.branch_hz)
            ax.plot(x[ok], cal.branch_hz[ok] / 1e9, ".-", ms=3, label="共振分支 f₀")
            ax.set(xlabel=label, ylabel="f₀ (GHz)")

        def mask(ax):
            ax.step(x, cal.mask.astype(int), where="mid")
            ax.set(xlabel=label, ylabel="1 = 使用、0 = 排除", ylim=(-0.2, 1.2))

        self.before_after.draw(before_after, "|S| 校正前後")
        self.map_plot.draw(map_, "校正後 |S| (dB)")
        self.branch_plot.draw(branch, "共振分支")
        self.mask_plot.draw(mask, "有效點遮罩")
        found = int(np.isfinite(cal.branch_hz).sum())
        self.verdict.setText("校正完成")
        self.summary.setText(f"使用 {int(cal.mask.sum())} / {cal.n_entries} 條 trace；追蹤到 {found} 個共振點。\n"
                             + "\n".join(cal.notes))
        self.status.setText("完成。BIC、GSE、Band Gap 會使用這份校正結果。")

    def export_rows(self):
        cal = self.ctx.cal
        if cal is None:
            return [], []
        x, label = cal.x_axis()
        rows = [[j + 1, float(x[j]), int(cal.mask[j]), float(cal.branch_hz[j] / 1e9)] for j in range(cal.n_entries)]
        return ["trace", label, "used", "f0 (GHz)"], rows


# ---------------------------------------------------------------------------------------------------------------
# analysis panels
# ---------------------------------------------------------------------------------------------------------------
class _AnalysisPanel(_Panel):
    """Uses the shared calibration; runs it first with the current settings when it has not been done."""

    def __init__(self, ctx, calib: CalibPanel, run_text, parent=None):
        super().__init__(ctx, run_text, parent)
        self.calib = calib
        self.result = None

    def _calibration(self, cancel, progress):
        if self.ctx.cal is not None:
            return self.ctx.cal, None
        settings = self.ctx.snapshot(self.calib)
        return self.ctx.build(settings, cancel, progress), settings

    kind = ""

    def _done(self, result):
        cal, settings, payload = result
        if settings is not None:
            self.calib._pending = settings
            self.calib.show_result(cal)
        super()._done(payload)
        if self.kind:
            self.ctx.latest[self.kind] = self.result
            source = getattr(self.ctx.experiment, "source_path", None)
            if source and self.result is not None:
                from app.pet.hooks import fit_done

                traces = next((len(getattr(self.result, name)) for name in ("x", "f_hz")
                               if getattr(self.result, name, None) is not None), 1)
                fit_done(self.kind, source, traces)                       # 1.1.0: fit EXP (topic analysis)

    def params(self) -> dict:
        """This step's settings, read on the GUI thread (also used by Combined Analysis)."""
        return {}

    def compute(self, cal, params, cancel, progress, extra=None):
        raise NotImplementedError

    def prepare(self):
        cancel, params = self.cancel, self.params()

        def work(progress):
            cal, settings = self._calibration(cancel, progress)
            return cal, settings, self.compute(cal, params, cancel, progress)
        return work


class BICPanel(_AnalysisPanel):
    kind = "bic"

    def __init__(self, ctx, calib, parent=None):
        super().__init__(ctx, calib, "追蹤兩分支並找候選", parent)
        model = QGroupBox("模型")
        ml = QVBoxLayout(model)
        note = QLabel("每條 trace 用兩個 notch 模態（複數振幅與相位一起擬合）。f₀ − iκ/2 為複極點，"
                      "κ_ext 是輻射到波導的部分。")
        note.setWordWrap(True)
        ml.addWidget(note)
        self.kint = _dspin(0, 1e4, 0, 4, " MHz")
        self.kint.setToolTip("單顆 YIG 的內耗線寬；0 = 沒有基準（只給 κ_rad 上限）")
        self.visibility = _dspin(0, 1, 0.15, 3)
        self.drop = _dspin(0.01, 1, 0.2, 3)
        self.drop.setToolTip("κ_ext 降到該分支典型值的這個比例以下，才算候選")
        self.min_r2 = _dspin(0, 1, 0.8, 3)
        judge = QGroupBox("內耗基準與判讀")
        jl = QFormLayout(judge)
        jl.addRow("κ_int（單顆量測）", self.kint)
        jl.addRow("可見度門檻", self.visibility)
        jl.addRow("降幅門檻", self.drop)
        jl.addRow("最低 R²", self.min_r2)
        self.side = _column(model, judge, self.result_group)
        self.freq_plot, self.width_plot, self.vis_plot, self.pole_plot = Canvas(), Canvas(), Canvas(), Canvas()
        self.table = _table(["trace", "x", "f 下 (GHz)", "f 上 (GHz)", "κ 下", "κ 上", "κ_ext 下", "κ_ext 上",
                             "可見度 下", "可見度 上", "R²"])
        for wdg, title in ((self.freq_plot, "分支頻率"), (self.width_plot, "線寬 vs 失諧"), (self.vis_plot, "可見度"),
                           (self.pole_plot, "複極點"), (self.table, "結果表")):
            if isinstance(wdg, Canvas):
                wdg.message("需要「資料與校正」：按上方按鈕會用目前的校正設定先校正。")
            self.center.addTab(wdg, title)

    def params(self):
        return dict(kint=self.kint.value() or None, vis=self.visibility.value(), drop=self.drop.value(),
                    min_r2=self.min_r2.value(), conv=self.calib.mhz_per_unit.value() or None)

    def compute(self, cal, p, cancel, progress, extra=None):
        fits = core.fit_entries(cal, 2, progress=progress, cancel=cancel)
        return core.analyze_bic(cal, fits, p["kint"], p["vis"], p["drop"], p["conv"], p["min_r2"])

    def show_result(self, res: core.BICResult):
        self.result = res
        x = res.x

        def freq(ax):
            ax.plot(x, res.f_lo / 1e6, ".-", ms=3, label="下分支")
            ax.plot(x, res.f_hi / 1e6, ".-", ms=3, label="上分支")
            ax.set(xlabel=res.x_label, ylabel="頻率 (MHz)")

        def width(ax):
            ax.plot(x, res.k_lo, "-", label="κ 下（總）")
            ax.plot(x, res.k_hi, "-", label="κ 上（總）")
            ax.plot(x, res.ke_lo, ".", ms=4, label="κ_ext 下")
            ax.plot(x, res.ke_hi, ".", ms=4, label="κ_ext 上")
            if self.kint.value():
                ax.axhline(self.kint.value(), ls="--", lw=1, label="κ_int 基準")
            if res.candidate:
                ax.plot([res.candidate["x"]], [res.candidate["kext_mhz"]], "o", mfc="none", ms=12, mew=2, label="候選")
            ax.set(xlabel=res.x_label, ylabel="線寬 (MHz)")

        def vis(ax):
            ax.plot(x, res.vis_lo, label="下分支")
            ax.plot(x, res.vis_hi, label="上分支")
            ax.axhline(self.visibility.value(), ls="--", lw=1, label="可辨識門檻")
            ax.set(xlabel=res.x_label, ylabel="可見度 κ_ext/κ", ylim=(0, 1.1))

        def pole(ax):
            ax.plot(res.f_lo / 1e6, -res.k_lo / 2, ".", label="下分支")
            ax.plot(res.f_hi / 1e6, -res.k_hi / 2, ".", label="上分支")
            ax.set(xlabel="Re f_pole (MHz)", ylabel="Im f_pole = −κ/2 (MHz)")

        self.freq_plot.draw(freq, "兩分支頻率")
        self.width_plot.draw(width, "線寬")
        self.vis_plot.draw(vis, "耦合可見度")
        self.pole_plot.draw(pole, "複極點 f₀ − iκ/2")
        rows = [[j + 1, float(x[j]), float(res.f_lo[j] / 1e9), float(res.f_hi[j] / 1e9), float(res.k_lo[j]),
                 float(res.k_hi[j]), float(res.ke_lo[j]), float(res.ke_hi[j]), float(res.vis_lo[j]),
                 float(res.vis_hi[j]), float(res.r2[j])] for j in range(x.size)]
        _fill(self.table, rows)
        self.verdict.setText(res.verdict)
        lines = []
        if res.candidate:
            c = res.candidate
            lines.append(f"{c['branch']}，x = {c['x']:.4g}，f = {c['f_hz'] / 1e9:.6g} GHz")
            lines.append(f"κ_tot = {c['kappa_mhz']:.4g} MHz；κ_ext = {c['kext_mhz']:.4g} MHz（典型 {c['typical_kext_mhz']:.4g}）")
            lines.append(f"κ_rad 上限 < {c['krad_upper_mhz']:.4g} MHz")
            if "kappa_minus_kint_mhz" in c:
                lines.append(f"κ_tot − κ_int = {c['kappa_minus_kint_mhz']:.4g} MHz")
        self.summary.setText("\n".join(lines + res.notes))
        self.status.setText("完成。")

    def export_rows(self):
        if self.result is None:
            return [], []
        headers = [self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        rows = [[self.table.item(r, c).text() if self.table.item(r, c) else "" for c in range(self.table.columnCount())]
                for r in range(self.table.rowCount())]
        return headers, rows


class GSEPanel(_AnalysisPanel):
    kind = "gse"

    def __init__(self, ctx, calib, parent=None):
        super().__init__(ctx, calib, "擬合線寬干涉", parent)
        self.n_gse = QSpinBox()
        self.n_gse.setRange(1, 12)
        self.n_gse.setToolTip("同時出現在頻譜上的 GSE（共振）數量；每個 GSE 各自擬合自己的耦合點")
        self.half = _dspin(0.01, 1e5, 20, 3, " MHz")
        self.half.setToolTip("每個共振在 ± 這個寬度內擬合；太靠近的共振會一起擬合")
        self.tau_max = _dspin(0.01, 1e4, 20, 3, " ns")
        self.min_explained = _dspin(0, 1, 0.5, 2)
        fit = QGroupBox("GSE 與擬合")
        fl = QFormLayout(fit)
        fl.addRow("GSE 數量", self.n_gse)
        fl.addRow("擬合半寬", self.half)
        fl.addRow("τ 搜尋上限", self.tau_max)
        fl.addRow("最少解釋比例", self.min_explained)

        self.points_mode = QComboBox()
        self.points_mode.addItem("自動（1 到上限，AICc 選擇）", "auto")
        self.points_mode.addItem("指定點數", "fixed")
        self.max_points = QSpinBox()
        self.max_points.setRange(1, 10)
        self.max_points.setValue(5)
        self.max_points.setToolTip("自動選點數時試到這個上限；點數越多越慢")
        self.n_points = QSpinBox()
        self.n_points.setRange(1, 10)
        self.n_points.setValue(2)
        self.n_points.setEnabled(False)
        self.spacing = QComboBox()
        self.spacing.addItem("任意間距", False)
        self.spacing.addItem("等距", True)
        pts = QGroupBox("耦合點")
        pl = QFormLayout(pts)
        pl.addRow("點數", self.points_mode)
        pl.addRow("上限", self.max_points)
        pl.addRow("指定點數", self.n_points)
        pl.addRow("間距", self.spacing)
        note = QLabel("κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|²。延遲是相對第一個耦合點的差，分不出順序與鏡像。")
        note.setWordWrap(True)
        pl.addRow(note)
        self.points_mode.currentIndexChanged.connect(
            lambda _i: (self.n_points.setEnabled(self.points_mode.currentData() == "fixed"),
                        self.max_points.setEnabled(self.points_mode.currentData() == "auto")))

        self.positions = QLineEdit()
        self.positions.setPlaceholderText("例：0, 3.2, 7.1; 0, 2.5（mm，每個 GSE 用分號隔開）")
        self.velocity = _dspin(0, 1, 0, 3, " c")
        geo = QGroupBox("幾何（選填）")
        gl = QFormLayout(geo)
        gl.addRow("耦合點位置", self.positions)
        gl.addRow("群速", self.velocity)
        self.exclude_gap = QCheckBox("排除阻帶內的點（用 Band Gap 最近一次的結果）")
        gl.addRow(self.exclude_gap)

        self.coupled = QCheckBox("擬合 GSE 之間的耦合模型")
        self.coupled.setToolTip("兩個以上 GSE、複數資料：把各自的耦合點放到同一條波導上，一起擬合整張透射（Sij）圖，"
                                "求相干耦合 g、集體耗散 Γ_coll 與拓撲（分開／巢狀／交織）")
        self.offset_lo = _dspin(-1e4, 1e4, 0, 3, " ns")
        self.offset_hi = _dspin(-1e4, 1e4, 0, 3, " ns")
        for sp in (self.offset_lo, self.offset_hi):
            sp.setToolTip("其他 GSE 相對 GSE 1 的位置搜尋範圍（延遲）；「到」不大於「自」時自動（耦合點跨度的兩倍）")
        self.coupled_window = _dspin(0.01, 1e5, 30, 3, " MHz")
        self.coupled_window.setToolTip("每條 trace 只用各共振 ± 這個寬度內的頻點")
        self.mirror = QCheckBox("也試鏡像排列")
        self.mirror.setChecked(True)
        cpl = QGroupBox("GSE 之間的耦合（巢狀／交織）")
        cl = QFormLayout(cpl)
        cl.addRow(self.coupled)
        cl.addRow("位置範圍 自", self.offset_lo)
        cl.addRow("到", self.offset_hi)
        cl.addRow("頻點半寬", self.coupled_window)
        cl.addRow(self.mirror)
        cnote = QLabel("模型：Kockum 等 PRL 120, 140404 (2018)。g = Σ√(γγ)/2·sin φ、Γ_coll = Σ√(γγ)·cos φ，"
                       "φ = 2πf·|τ_jn − τ_km|。只有交織排列能有 g ≠ 0 而各自 Γ = 0（無退相干交互作用）。")
        cnote.setWordWrap(True)
        cl.addRow(cnote)
        self.side = _column(fit, pts, geo, cpl, self.result_group)
        self.k_plot, self.model_plot, self.point_plot, self.period_plot = Canvas(), Canvas(), Canvas(), Canvas()
        self.rate_plot, self.layout_plot, self.map_compare = Canvas(), Canvas(), Canvas()
        self.table = _table(["GSE", "耦合點", "τ (ns)", "± τ", "a (√MHz)", "± a", "φ (rad)"])
        self.data_table = _table(["GSE", "trace", "f₀ (GHz)", "κ_tot (MHz)", "κ_ext (MHz)"])
        for wdg, title in ((self.k_plot, "輻射線寬 vs 頻率"), (self.model_plot, "點數比較"), (self.point_plot, "耦合點"),
                           (self.period_plot, "週期圖"), (self.table, "耦合點表"), (self.data_table, "共振資料"),
                           (self.rate_plot, "耦合係數"), (self.layout_plot, "耦合拓撲"), (self.map_compare, "耦合模型 vs 資料")):
            if isinstance(wdg, Canvas):
                wdg.message("需要「資料與校正」：按上方按鈕會用目前的校正設定先校正。")
            self.center.addTab(wdg, title)
        for canvas in (self.rate_plot, self.layout_plot, self.map_compare):
            canvas.message("勾選「擬合 GSE 之間的耦合模型」（GSE 數量 ≥ 2）後執行。")

    def params(self):
        fixed = self.points_mode.currentData() == "fixed"
        gap = self.ctx.latest.get("gap")
        return dict(n_gse=self.n_gse.value(), half=self.half.value() * 1e6, tau_max=self.tau_max.value(),
                    explained=self.min_explained.value(), n_points=self.n_points.value() if fixed else None,
                    max_points=self.max_points.value(), equal=bool(self.spacing.currentData()),
                    positions=core.parse_positions(self.positions.text()), velocity=self.velocity.value() or None,
                    exclude=gap.bands if self.exclude_gap.isChecked() and gap is not None else None,
                    coupled=self.coupled.isChecked(), mirror=self.mirror.isChecked(),
                    window=self.coupled_window.value() * 1e6,
                    offsets=(self.offset_lo.value(), self.offset_hi.value())
                    if self.offset_hi.value() > self.offset_lo.value() else None)

    def compute(self, cal, p, cancel, progress, extra=None):
        exclude = extra if extra is not None else p["exclude"]
        if p["n_gse"] == 1:
            fits = core.fit_entries(cal, 1, p["half"], progress=progress, cancel=cancel)
        else:
            fits = core.fit_entries_windowed(cal, p["n_gse"], p["half"], progress=progress, cancel=cancel)
        res = core.analyze_gse(cal, fits, p["n_gse"], positions_mm=p["positions"], cancel=cancel,
                               n_points=p["n_points"], max_points=p["max_points"], equal_spacing=p["equal"],
                               tau_max_ns=p["tau_max"], velocity_fraction=p["velocity"],
                               min_explained=p["explained"], exclude_bands=exclude)
        res.coupled, res.coupled_error, res.cal = None, "", cal
        if p.get("coupled"):
            if ports.is_reflection(cal.channel):
                res.coupled_error = f"耦合模型用側耦合波導的透射：{ports.s_label(cal.channel)} 是反射通道，請改用 Sij（i ≠ j）。"
            elif p["n_gse"] < 2:
                res.coupled_error = "耦合模型需要 GSE 數量 ≥ 2。"
            else:
                try:
                    res.coupled = theory.fit_coupled(cal, theory.modes_from_gse(res, cal), window_hz=p["window"],
                                                     offset_range_ns=p["offsets"], try_mirror=p["mirror"],
                                                     progress=progress, cancel=cancel)
                except core.Cancelled:
                    raise
                except ValueError as error:
                    res.coupled_error = f"耦合模型：{error}"
        return res

    def animation_payload(self):
        """The coupling points (and the coupling model), for Animation Demo › D."""
        res = getattr(self, "result", None)
        if res is None:
            return None
        from app.animation.gse import model_from_gse

        try:
            source = str(getattr(self.ctx.experiment, "source_path", "") or "")
            return model_from_gse(res, Path(source).name).to_dict()
        except ValueError:
            return None

    def show_result(self, res: core.MultiGSEResult):
        self.result = res

        def kplot(ax):
            for br in res.branches:
                f, k = br["f_hz"], br["kext"]
                ok = np.isfinite(f) & np.isfinite(k)
                line = ax.plot(f[ok] / 1e9, k[ok], ".", label=f"GSE {br['index'] + 1} κ_ext")[0]
                fit = br["fit"]
                if fit.points and ok.any():
                    grid = np.linspace(np.nanmin(f[ok]), np.nanmax(f[ok]), 800)
                    ax.plot(grid / 1e9, fit.model(grid), "-", color=line.get_color(), alpha=0.8,
                            label=f"GSE {br['index'] + 1} 模型（{fit.n_points} 點）")
            ax.set(xlabel="共振頻率 (GHz)", ylabel="輻射線寬 κ_ext (MHz)")

        def models(ax):
            for br in res.branches:
                c = br["fit"].candidates
                if c:
                    ax.plot([x["n"] for x in c], [x["aicc"] for x in c], "o-", label=f"GSE {br['index'] + 1}")
                    ax.plot([br["fit"].n_points], [next(x["aicc"] for x in c if x["n"] == br["fit"].n_points)], "s",
                            mfc="none", ms=12, mew=2)
            ax.set(xlabel="耦合點數 N", ylabel="AICc（越小越好；方框 = 選用）")

        def points(ax):
            for br in res.branches:
                pts = br["fit"].points
                if pts:
                    ax.stem([pt.tau_ns for pt in pts], [pt.amplitude for pt in pts], label=f"GSE {br['index'] + 1}",
                            linefmt=f"C{br['index']}-", markerfmt=f"C{br['index']}o", basefmt=" ")
            for b, geo in enumerate([br["fit"].tau_geometry_ns for br in res.branches]):
                if geo:
                    for t in geo:
                        ax.axvline(t, ls=":", color=f"C{b}", lw=1)
            ax.set(xlabel="相對延遲 τ (ns)（虛線 = 幾何）", ylabel="耦合強度 a (√MHz)")

        def period(ax):
            for br in res.branches:
                fit = br["fit"]
                if fit.taus_ns.size:
                    ax.plot(fit.taus_ns, fit.power, lw=1, label=f"GSE {br['index'] + 1}")
            ax.set(xlabel="延遲差 τ (ns)", ylabel="週期功率")

        self.k_plot.draw(kplot, "輻射線寬隨共振頻率")
        self.model_plot.draw(models, "耦合點數比較")
        self.point_plot.draw(points, "各耦合點的延遲與強度")
        self.period_plot.draw(period, "週期圖（峰 = 耦合點之間的延遲差）")
        rows, data = [], []
        for br in res.branches:
            for k, pt in enumerate(br["fit"].points):
                rows.append([br["index"] + 1, k + 1, pt.tau_ns, pt.se.get("tau_ns", float("nan")), pt.amplitude,
                             pt.se.get("amplitude", float("nan")), pt.phase])
            for j in range(br["f_hz"].size):
                data.append([br["index"] + 1, j + 1, float(br["f_hz"][j] / 1e9), float(br["kappa"][j]), float(br["kext"][j])])
        _fill(self.table, rows)
        _fill(self.data_table, data)
        self.verdict.setText(res.verdict)
        lines = []
        for br in res.branches:
            fit = br["fit"]
            if fit.points:
                lines.append(f"GSE {br['index'] + 1}：{fit.n_points} 點"
                             + (f"（可分辨 {fit.n_resolved} 個）" if fit.n_resolved and fit.n_resolved < fit.n_points else "")
                             + "，τ = " + "、".join(f"{pt.tau_ns:.4g}" for pt in fit.points)
                             + f" ns；解釋 {fit.explained:.0%}")
            lines.extend(fit.notes)
        for c in res.coupling:
            lines.append(f"GSE {c['pair'][0] + 1}–{c['pair'][1] + 1}：最小分裂 {c['split_mhz']:.4g} MHz（trace {c['index'] + 1}），"
                         f"該處線寬 {c['kappa_lo']:.3g} / {c['kappa_hi']:.3g} MHz")
        cres = getattr(res, "coupled", None)
        if cres is not None:
            self._show_coupled(cres, res.cal)
            self.verdict.setText(f"{res.verdict}｜耦合模型：{cres.verdict}")
            lines.append("【耦合模型】" + cres.verdict)
            for m_i, mode in enumerate(cres.modes):
                lines.append(f"GSE {m_i + 1}：τ = " + "、".join(f"{t:.4g}" for t in mode.points_ns) + " ns；γ = "
                             + "、".join(f"{g:.3g}" for g in mode.gammas_mhz) + f" MHz；κ_int = {mode.kint_mhz:.3g} MHz")
            lines.extend(cres.notes)
        else:
            text = getattr(res, "coupled_error", "") or "勾選「擬合 GSE 之間的耦合模型」（GSE 數量 ≥ 2）後執行。"
            for canvas in (self.rate_plot, self.layout_plot, self.map_compare):
                canvas.message(text)
            if getattr(res, "coupled_error", ""):
                lines.append(res.coupled_error)
        self.summary.setText("\n".join(lines + res.notes))
        self.status.setText("完成。")

    def _show_coupled(self, cres, cal):
        f = cres.curves["f_hz"] / 1e9
        rs = cres.curves["rates"]
        k = len(cres.modes)

        def rate(ax):
            for j in range(k):
                ax.plot(f, [r["gamma"][j] for r in rs], lw=1.2, label=f"Γ_{j + 1}（各自輻射）")
            for (j, l) in cres.topologies:
                ax.plot(f, [r["g"][(j, l)] for r in rs], "--", lw=1.4, label=f"g_{j + 1}{l + 1}（相干耦合）")
                ax.plot(f, [r["coll"][(j, l)] for r in rs], ":", lw=1.4, label=f"Γ_coll,{j + 1}{l + 1}（集體耗散）")
            if cres.crossing:
                ax.axvline(cres.crossing["f_hz"] / 1e9, color="0.5", lw=1, label="裸頻率交叉")
            ax.axhline(0, color="0.7", lw=0.8)
            ax.set(xlabel="頻率 (GHz)", ylabel="MHz")

        def layout(ax):
            for j, mode in enumerate(cres.modes):
                y = k - j
                pts = sorted(mode.points_ns)
                ax.plot(pts, [y] * len(pts), "o", ms=9, color=f"C{j}", label=f"GSE {j + 1}")
                for a_, b_ in zip(pts[:-1], pts[1:]):
                    xs = np.linspace(a_, b_, 40)
                    ax.plot(xs, y + 0.35 * np.sin(np.pi * (xs - a_) / max(b_ - a_, 1e-12)), color=f"C{j}", lw=1.2)
                for t in pts:
                    ax.plot([t, t], [0.4, y], color=f"C{j}", lw=0.8, alpha=0.6)
            allp = [t for m in cres.modes for t in m.points_ns]
            ax.axhline(0.4, color="0.3", lw=2)
            ax.set(xlabel="沿波導的延遲 τ (ns)", ylim=(0, k + 0.8), xlim=(min(allp) - 0.5, max(allp) + 0.5))
            ax.set_yticks([])
            names = "；".join(f"{a + 1}–{b + 1} {theory.TOPOLOGY_ZH[t]}" for (a, b), t in cres.topologies.items())
            ax.text(0.01, 0.03, names, transform=ax.transAxes, fontsize=9)

        self.rate_plot.draw(rate, "耦合係數隨頻率（Kockum Eq. 2）")
        self.layout_plot.draw(layout, "耦合點排列與拓撲" + ("（無法區分，見摘要）" if cres.ambiguous else ""))
        sweep, label = cal.x_axis()
        model = np.empty(cal.values.shape, complex)
        fc = float(np.mean(cal.f_hz))
        for j in range(cal.n_entries):
            model[:, j] = theory.coupled_s21(cal.f_hz, sweep[j], cres.modes, cres.a, cres.tau_bg_ns, fc, cres.conj)
        with np.errstate(divide="ignore"):
            data_db, model_db = 20 * np.log10(np.abs(cal.values)), 20 * np.log10(np.abs(model))
        lo, hi = np.nanpercentile(data_db[np.isfinite(data_db)], [2, 99.5])
        extent = [float(sweep.min()), float(sweep.max()), cal.f_hz.min() / 1e9, cal.f_hz.max() / 1e9]

        def maps(fig):
            a1 = fig.add_subplot(1, 2, 1)
            a2 = fig.add_subplot(1, 2, 2, sharex=a1, sharey=a1)
            for ax, z, t in ((a1, data_db, f"資料 |{ports.s_label(cal.channel)}/S_ref| (dB)"), (a2, model_db, f"耦合模型（R² = {cres.r2:.3f}）")):
                ax.imshow(z, origin="lower", aspect="auto", extent=extent, vmin=lo, vmax=hi, cmap="viridis")
                ax.set(title=t, xlabel=label, ylabel="頻率 (GHz)")

        self.map_compare.draw_figure(maps)

    def export_rows(self):
        if self.result is None:
            return [], []
        headers = [self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        rows = [[self.table.item(r, c).text() if self.table.item(r, c) else "" for c in range(self.table.columnCount())]
                for r in range(self.table.rowCount())]
        return headers, rows


class GapPanel(_AnalysisPanel):
    kind = "gap"

    def __init__(self, ctx, calib, parent=None):
        super().__init__(ctx, calib, "找阻帶", parent)
        self.entry = QSpinBox()
        self.entry.setRange(0, 100000)
        self.entry.setSpecialValueText("全部平均")
        self.threshold = _dspin(-300, 50, -10, 2, " dB")
        self.min_width = _dspin(0, 1e6, 50, 3, " MHz")
        band = QGroupBox("阻帶")
        bl = QFormLayout(band)
        bl.addRow("Trace", self.entry)
        bl.addRow("門檻", self.threshold)
        bl.addRow("最小連續頻寬", self.min_width)
        self.reflection = _port_combo(ctx.channels, [("自動（輸入端反射 S_jj）", "auto"), ("（不疊加）", None)])
        self.reflection.setToolTip("透射通道 Sij（埠 j → i）的輸入端反射是 S_jj；自動會找同一台儀器的那個通道")
        refl = QGroupBox("反射通道（選填）")
        rl = QFormLayout(refl)
        rl.addRow("通道", self.reflection)
        self.cells = QSpinBox()
        self.cells.setRange(0, 100000)
        self.cells.setSpecialValueText("未填")
        self.period = _dspin(0, 1e6, 0, 4, " mm")
        per = QGroupBox("週期（選填）")
        pl = QFormLayout(per)
        pl.addRow("週期數 N", self.cells)
        pl.addRow("週期 a", self.period)
        note = QLabel("有 N 時畫每單胞衰減，並可做 Bloch 色散。")
        note.setWordWrap(True)
        pl.addRow(note)

        self.bloch = QCheckBox("擬合單胞模型並算 Bloch 色散")
        self.bloch.setToolTip("用轉移矩陣（ABCD）單胞模型擬合 N 個單胞的透射大小 |Sij|；cos(k·a) = (A + D)/2 給出 Bloch 相位與禁帶")
        self.cell_model = QComboBox()
        for key, label in theory.CELL_MODELS.items():
            self.cell_model.addItem(label, key)
        self.cell_starts = {}
        self.cell_pages = QTabWidget()
        self.cell_pages.tabBar().setVisible(False)
        for key in theory.CELL_MODELS:
            page = QWidget()
            fl = QFormLayout(page)
            fl.setContentsMargins(0, 0, 0, 0)
            boxes = {}
            for name, label, default in theory.CELL_PARAMS[key]:
                sp = _dspin(0, 1e6, default, 4)
                sp.setToolTip("起始值；擬合在 ×/÷ 範圍內做全域搜尋（損耗 0–0.05）")
                fl.addRow(label, sp)
                boxes[name] = sp
            self.cell_starts[key] = boxes
            self.cell_pages.addTab(page, key)
        self.cell_model.currentIndexChanged.connect(self.cell_pages.setCurrentIndex)
        self.reverse = _port_combo(ctx.channels, [("自動（S_ji）", "auto"), ("不用（假設互易）", None)])
        self.out_refl = _port_combo(ctx.channels, [("自動（S_ii）", "auto"), ("不用（假設對稱）", None)])
        self.reverse.setToolTip("反向透射（埠 i → j）。沒有時假設互易：S_ji = S_ij")
        self.out_refl.setToolTip("輸出端反射。沒有時假設結構對稱：S_ii = S_jj")
        self.search_span = _dspin(1.2, 20, 3, 2, " ×")
        self.search_span.setToolTip("每個參數在 起始值 ÷ 這個倍數 到 × 這個倍數 之間搜尋")
        blo = QGroupBox("Bloch 色散（單胞模型）")
        bl2 = QFormLayout(blo)
        bl2.addRow(self.bloch)
        bl2.addRow("單胞模型", self.cell_model)
        bl2.addRow(self.cell_pages)
        bl2.addRow("搜尋範圍", self.search_span)
        bl2.addRow("反向透射", self.reverse)
        bl2.addRow("輸出端反射", self.out_refl)
        bnote = QLabel("需要週期數 N 與透射通道 Sij（埠 j → i，任意兩埠）。輸入端反射 S_jj 是複數資料時，另外直接由量測求 "
                       "Bloch 相位；有 S_ji、S_ii 時一起用，沒有時假設互易、對稱。參考面要在結構兩端。"
                       "依據：Pozar《Microwave Engineering》第 8 章。")
        bnote.setWordWrap(True)
        bl2.addRow(bnote)
        self.side = _column(band, refl, per, blo, self.result_group)
        self.gap_plot, self.rt_plot, self.cell_plot = Canvas(), Canvas(), Canvas()
        self.bloch_plot, self.cellfit_plot = Canvas(), Canvas()
        self.table = _table(["阻帶", "下緣 (GHz)", "上緣 (GHz)", "頻寬 (MHz)", "最低 (dB)", "平均 (dB)", "延伸到邊緣"])
        for wdg, title in ((self.gap_plot, "阻帶"), (self.rt_plot, "反射／透射"), (self.cell_plot, "每單胞衰減"),
                           (self.table, "結果表"), (self.bloch_plot, "Bloch 色散"), (self.cellfit_plot, "單胞模型擬合")):
            if isinstance(wdg, Canvas):
                wdg.message("需要「資料與校正」：按上方按鈕會用目前的校正設定先校正。")
            self.center.addTab(wdg, title)
        for canvas in (self.bloch_plot, self.cellfit_plot):
            canvas.message("填入週期數 N，勾選「擬合單胞模型並算 Bloch 色散」後執行。")

    def params(self):
        return dict(entry=self.entry.value() - 1 if self.entry.value() > 0 else None, thr=self.threshold.value(),
                    width=self.min_width.value() * 1e6, cells=self.cells.value() or None,
                    refl=self.reflection.currentData(), bloch=self.bloch.isChecked(),
                    reverse=self.reverse.currentData(), out_refl=self.out_refl.currentData(),
                    model=self.cell_model.currentData(), span=self.search_span.value(),
                    start={k: sp.value() for k, sp in self.cell_starts[self.cell_model.currentData()].items()})

    def compute(self, cal, p, cancel, progress, extra=None):
        entry = p["entry"]
        if entry is not None and not 0 <= entry < cal.n_entries:
            raise ValueError(f"Trace 編號超出範圍（1–{cal.n_entries}）。")
        pr = ports.partners(self.ctx.channels, cal.channel)

        def resolve(choice, key):
            return pr.get(key) if choice == "auto" else choice

        refl_name = resolve(p["refl"], "s11")
        refl = refl_complex = None
        if refl_name:
            ds = dataset_from_experiment(self.ctx.experiment, refl_name)
            power = np.abs(ds.values) ** 2 if ds.is_complex else np.abs(np.asarray(ds.values, float))
            pw = power[:, entry] if entry is not None else np.nanmean(power, axis=1)
            with np.errstate(divide="ignore"):
                refl = np.interp(cal.f_hz, ds.frequency_hz, 10 * np.log10(pw))
            refl_complex = _trace_on(self.ctx.experiment, refl_name, entry, cal.f_hz)
        res = core.analyze_gap(cal, entry, p["thr"], p["width"], p["cells"], refl)
        res.channel, res.reflection_channel = cal.channel, refl_name
        if ports.is_reflection(cal.channel):
            res.notes.append(f"目前通道 {ports.s_label(cal.channel)} 是反射：阻帶以「低於門檻」判定是針對透射的，"
                             "反射通道上阻帶會是高反射。請改用透射 Sij（i ≠ j）。")
        res.bloch, res.bloch_error = None, ""
        if p.get("bloch"):
            if not p["cells"]:
                res.bloch_error = "Bloch 色散需要週期數 N。"
            elif ports.is_reflection(cal.channel):
                res.bloch_error = f"Bloch 色散要用透射通道（Sij，i ≠ j）；{ports.s_label(cal.channel)} 是反射。"
            else:
                s11 = refl_complex
                s21 = s12 = s22 = None
                if s11 is not None:
                    s21 = _trace_on(self.ctx.experiment, cal.channel, entry, cal.f_hz, cal.mask)
                    rev, out = resolve(p.get("reverse"), "s12"), resolve(p.get("out_refl"), "s22")
                    s12 = _trace_on(self.ctx.experiment, rev, entry, cal.f_hz, cal.mask) if rev else None
                    s22 = _trace_on(self.ctx.experiment, out, entry, cal.f_hz, cal.mask) if out else None
                    names = dict(s11=ports.s_label(refl_name), s21=ports.s_label(cal.channel),
                                 s12=ports.s_label(rev) if rev else None, s22=ports.s_label(out) if out else None)
                    pair = ports.sparam_ports(cal.channel)
                    if pair:
                        i, j = pair
                        names = {k: v or d for (k, v), d in zip(names.items(),
                                                                (f"S{j}{j}", f"S{i}{j}", f"S{j}{i}", f"S{i}{i}"))}
                else:
                    names = None
                try:
                    res.bloch = theory.fit_bloch(cal.f_hz, res.t_db, p["cells"], p["model"], p["start"],
                                                 s11 if s21 is not None else None, s21, res.bands,
                                                 span=p["span"], cancel=cancel, s22=s22, s12=s12, port_names=names)
                except core.Cancelled:
                    raise
                except ValueError as error:
                    res.bloch_error = f"Bloch：{error}"
        return res

    def animation_payload(self):
        """The Bloch unit-cell fit, for Animation Demo › B (only when it was fitted)."""
        res = getattr(self, "result", None)
        if res is None or getattr(res, "bloch", None) is None:
            return None
        from app.animation.bloch import model_from_gap

        source = str(getattr(self.ctx.experiment, "source_path", "") or "")
        return model_from_gap(res, Path(source).name).to_dict()

    def show_result(self, res: core.GapResult):
        self.result = res
        f = res.f_hz / 1e9
        lbl = ports.s_label(getattr(res, "channel", None) or (self.ctx.cal.channel if self.ctx.cal else None))
        rlbl = ports.s_label(getattr(res, "reflection_channel", None)) if getattr(res, "reflection_channel", None) else "反射"

        def gap(ax):
            ax.plot(f, res.t_db, lw=1, label=f"|{lbl}/S_ref|")
            ax.axhline(res.threshold_db, ls="--", lw=1, label="門檻")
            for band in res.bands:
                ax.axvspan(band["lo_hz"] / 1e9, band["hi_hz"] / 1e9, alpha=0.15)
            ax.set(xlabel="頻率 (GHz)", ylabel=f"20 log₁₀|{lbl}/S_ref| (dB)")

        def rt(ax):
            ax.plot(f, res.t_db, lw=1, label=f"透射 {lbl}")
            if res.reflection_db is not None:
                ax.plot(f, res.reflection_db, lw=1, label=f"反射 {rlbl}")
            for band in res.bands:
                ax.axvspan(band["lo_hz"] / 1e9, band["hi_hz"] / 1e9, alpha=0.15)
            ax.set(xlabel="頻率 (GHz)", ylabel="dB")

        self.gap_plot.draw(gap, "週期結構的傳輸譜")
        self.rt_plot.draw(rt, "反射／透射")
        if res.per_cell_db is not None:
            self.cell_plot.draw(lambda ax: (ax.plot(f, res.per_cell_db, lw=1, label=f"N = {res.n_cells}"),
                                            ax.set(xlabel="頻率 (GHz)", ylabel="每單胞衰減 (dB/cell)")),
                                "每單胞衰減 −T_dB / N")
        else:
            self.cell_plot.message("填入週期數 N 後顯示每單胞衰減。")
        _fill(self.table, [[k + 1, b["lo_hz"] / 1e9, b["hi_hz"] / 1e9, b["width_hz"] / 1e6, b["min_db"], b["mean_db"],
                            "是" if b["open_lo"] or b["open_hi"] else ""] for k, b in enumerate(res.bands)])
        self.verdict.setText(res.verdict)
        lines = [f"{b['lo_hz'] / 1e9:.5g}–{b['hi_hz'] / 1e9:.5g} GHz，寬 {b['width_hz'] / 1e6:.4g} MHz，最低 {b['min_db']:.3g} dB"
                 for b in res.bands]
        bres = getattr(res, "bloch", None)
        if bres is not None:
            self._show_bloch(bres, res)
            self.verdict.setText(f"{res.verdict}｜{bres.verdict}")
            labels = {k: l for k, l, _d in theory.CELL_PARAMS[bres.model]}
            lines.append("【Bloch】" + bres.verdict)
            lines.append("；".join(f"{labels[k]} = {v:.5g}" + (f" ± {bres.se[k]:.2g}" if k in bres.se else "")
                                  for k, v in bres.params.items()))
            lines.extend(f"模型禁帶：{g['lo_hz'] / 1e9:.5g}–{g['hi_hz'] / 1e9:.5g} GHz，最大衰減 {g['max_np']:.3g} Np/cell"
                         for g in bres.gaps)
            lines.extend(bres.notes)
        else:
            text = getattr(res, "bloch_error", "") or "填入週期數 N，勾選「擬合單胞模型並算 Bloch 色散」後執行。"
            for canvas in (self.bloch_plot, self.cellfit_plot):
                canvas.message(text)
            if getattr(res, "bloch_error", ""):
                lines.append(res.bloch_error)
        self.summary.setText("\n".join(lines + res.notes))
        self.status.setText("完成。")

    def _show_bloch(self, bres, res):
        f = bres.f_hz / 1e9

        def disp(fig):
            a1 = fig.add_subplot(1, 2, 1)
            a2 = fig.add_subplot(1, 2, 2, sharey=a1)
            a1.plot(np.real(bres.ka) / np.pi, f, lw=1.4, label="模型 Re(k·a)/π")
            if bres.measured_ka is not None:
                fold = np.mod(np.real(bres.measured_ka), 2 * np.pi)
                fold = np.where(fold > np.pi, 2 * np.pi - fold, fold)
                a1.plot(fold / np.pi, f, ".", ms=2, label="量測（由 S 參數直接求）")
            a2.plot(np.imag(bres.ka), f, lw=1.4, label="模型 Im(k·a)")
            if bres.measured_ka is not None:
                a2.plot(np.imag(bres.measured_ka), f, ".", ms=2, label="量測")
            for g in bres.gaps:
                for ax in (a1, a2):
                    ax.axhspan(g["lo_hz"] / 1e9, g["hi_hz"] / 1e9, alpha=0.12, color="C3")
            for band in res.bands:
                a2.axhline(band["lo_hz"] / 1e9, ls=":", color="0.4", lw=0.8)
                a2.axhline(band["hi_hz"] / 1e9, ls=":", color="0.4", lw=0.8)
            a1.set(xlabel="Re(k·a)/π（第一布里淵區）", ylabel="頻率 (GHz)", xlim=(0, 1), title="Bloch 色散")
            a2.set(xlabel="Im(k·a)（Np / 單胞）", title="禁帶衰減（紅 = 模型禁帶，點線 = 量測阻帶）")
            for ax in (a1, a2):
                ax.grid(alpha=0.3)
                ax.legend(fontsize=8)

        def cellfit(ax):
            ax.plot(f, bres.measured_db, lw=1, label=f"量測 |{ports.s_label(getattr(res, 'channel', None))}/S_ref|")
            ax.plot(f, bres.model_s21_db, lw=1.2, label=f"單胞模型 × N = {bres.n_cells}（R² = {bres.r2_db:.3f}）")
            for g in bres.gaps:
                ax.axvspan(g["lo_hz"] / 1e9, g["hi_hz"] / 1e9, alpha=0.12, color="C3")
            ax.set(xlabel="頻率 (GHz)", ylabel="dB")

        self.bloch_plot.draw_figure(disp)
        self.cellfit_plot.draw(cellfit, f"單胞模型：{theory.CELL_MODELS[bres.model]}")

    def export_rows(self):
        if self.result is None:
            return [], []
        res = self.result
        headers = ["f (GHz)", "T (dB)"] + (["R (dB)"] if res.reflection_db is not None else []) + \
                  (["每單胞衰減 (dB/cell)"] if res.per_cell_db is not None else [])
        rows = []
        for i in range(res.f_hz.size):
            row = [res.f_hz[i] / 1e9, res.t_db[i]]
            if res.reflection_db is not None:
                row.append(res.reflection_db[i])
            if res.per_cell_db is not None:
                row.append(res.per_cell_db[i])
            rows.append(row)
        return headers, rows


class ComboPanel(_AnalysisPanel):
    """Any two or more of BIC, GSE and Band Gap on the same calibration, with cross-checks."""
    kind = "combo"

    def __init__(self, ctx, calib, analyses: dict, parent=None):
        super().__init__(ctx, calib, "執行組合分析", parent)
        self.analyses = analyses                  # name → panel (its own step's settings are used)
        self.choice = {}
        pick = QGroupBox("組合項目")
        pl = QVBoxLayout(pick)
        for name, label in (("gap", "Band Gap"), ("gse", "Giant Spin Ensemble"), ("bic", "BIC／暗態")):
            box = QCheckBox(label)
            box.setChecked(name in ("gap", "gse"))
            self.choice[name] = box
            pl.addWidget(box)
        self.exclude_gap = QCheckBox("GSE 擬合排除阻帶內的點")
        self.exclude_gap.setChecked(True)
        pl.addWidget(self.exclude_gap)
        note = QLabel("每一項沿用它自己那一步的設定；先算 Band Gap，再把阻帶交給 GSE 與 BIC 做交叉檢查。")
        note.setWordWrap(True)
        pl.addWidget(note)
        self.side = _column(pick, self.result_group)
        self.overview = Canvas()
        self.checks = _table(["", "交叉檢查"])
        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setAlignment(self.details.alignment())
        detail_page = _column(self.details)
        for wdg, title in ((self.overview, "頻率總覽"), (self.checks, "交叉檢查"), (detail_page, "各項結果")):
            if isinstance(wdg, Canvas):
                wdg.message("勾選兩項以上，按「執行組合分析」。")
            self.center.addTab(wdg, title)

    def params(self):
        chosen = [n for n, box in self.choice.items() if box.isChecked()]
        if len(chosen) < 2:
            raise ValueError("組合分析至少要勾選兩項。")
        return dict(chosen=chosen, exclude=self.exclude_gap.isChecked(),
                    each={n: self.analyses[n].params() for n in chosen})

    def compute(self, cal, p, cancel, progress, extra=None):
        parts = {}
        if "gap" in p["chosen"]:
            parts["gap"] = self.analyses["gap"].compute(cal, p["each"]["gap"], cancel, progress)
        if "gse" in p["chosen"]:
            bands = parts["gap"].bands if p["exclude"] and "gap" in parts else None
            parts["gse"] = self.analyses["gse"].compute(cal, p["each"]["gse"], cancel, progress, bands)
        if "bic" in p["chosen"]:
            parts["bic"] = self.analyses["bic"].compute(cal, p["each"]["bic"], cancel, progress)
        return core.combine(parts.get("gap"), parts.get("gse"), parts.get("bic"))

    def show_result(self, res: core.ComboResult):
        self.result = res
        gap, gse, bic = res.parts.get("gap"), res.parts.get("gse"), res.parts.get("bic")

        def overview(ax):
            handles = []
            if gap is not None:
                handles += ax.plot(gap.f_hz / 1e9, gap.t_db, lw=1, color="C0", label=f"透射 |{_cal_label(self.ctx)}/S_ref| (dB)")
                for band in gap.bands:
                    ax.axvspan(band["lo_hz"] / 1e9, band["hi_hz"] / 1e9, alpha=0.12, color="C0")
                ax.set_ylabel("透射 (dB)")
            if gse is not None:
                ax2 = ax.twinx() if gap is not None else ax
                for br in gse.branches:
                    f, k = br["f_hz"], br["kext"]
                    ok = np.isfinite(f) & np.isfinite(k)
                    handles += ax2.plot(f[ok] / 1e9, k[ok], ".", color=f"C{br['index'] + 1}", label=f"GSE {br['index'] + 1} κ_ext")
                    fit = br["fit"]
                    if fit.points and ok.any():
                        grid = np.linspace(np.nanmin(f[ok]), np.nanmax(f[ok]), 800)
                        handles += ax2.plot(grid / 1e9, fit.model(grid), "-", color=f"C{br['index'] + 1}", alpha=0.7,
                                            label=f"GSE {br['index'] + 1} 模型")
                ax2.set_ylabel("輻射線寬 (MHz)")
            if bic is not None and bic.candidate is not None:
                handles.append(ax.axvline(bic.candidate["f_hz"] / 1e9, ls="--", color="C3", label="暗態候選"))
            ax.set_xlabel("頻率 (GHz)")
            if handles:
                ax.legend(handles=handles, fontsize=8, loc="best")

        self.overview.draw(overview, "頻率總覽：" + " + ".join(
            {"gap": "Band Gap", "gse": "GSE", "bic": "BIC"}[k] for k in res.parts))
        marks = {"ok": "✓", "warn": "!", "info": "·"}
        _fill(self.checks, [[marks.get(c["level"], ""), c["text"]] for c in res.checks])
        lines = []
        for name, part in res.parts.items():
            label = {"gap": "Band Gap", "gse": "GSE", "bic": "BIC／暗態"}[name]
            lines.append(f"【{label}】{part.verdict}")
            lines.extend("　" + n for n in getattr(part, "notes", [])[-3:])
        self.details.setText("\n".join(lines))
        warn = sum(c["level"] == "warn" for c in res.checks)
        self.verdict.setText(f"組合：{len(res.parts)} 項、{len(res.checks)} 項交叉檢查" + (f"（{warn} 項要注意）" if warn else ""))
        self.summary.setText("\n".join([c["text"] for c in res.checks] + res.notes))
        self.status.setText("完成。")
        for name, part in res.parts.items():           # the single steps show the same numbers
            self.ctx.latest[name] = part

    def export_rows(self):
        if self.result is None:
            return [], []
        return ["等級", "交叉檢查"], [[c["level"], c["text"]] for c in self.result.checks]


class TopicPanels(QObject):
    """The four Topic Analysis panels sharing one calibration."""

    def __init__(self, experiment, parent=None):
        super().__init__(parent)
        self.ctx = TopicContext(experiment, self)
        self.calib = CalibPanel(self.ctx, self)
        self.bic = BICPanel(self.ctx, self.calib, self)
        self.gse = GSEPanel(self.ctx, self.calib, self)
        self.gap = GapPanel(self.ctx, self.calib, self)
        self.combo = ComboPanel(self.ctx, self.calib, {"bic": self.bic, "gse": self.gse, "gap": self.gap}, self)
        for panel in (self.bic, self.gse, self.gap, self.combo):
            self.ctx.calibrated.connect(lambda _cal, p=panel: p.status.setText("校正已更新；按執行重新分析。")
                                        if p.result is not None else None)

    def panels(self):
        return (self.calib, self.bic, self.gse, self.gap, self.combo)

    def cancel_all(self):
        for panel in self.panels():
            panel.cancel.set()
