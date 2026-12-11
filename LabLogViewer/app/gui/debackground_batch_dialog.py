"""Batch De-background (1.1.0, 2026-12-11): many Targets, each with its own Background.

Every row is checked like the single De-background window (same core, same checks). A row
that does not match its Background is marked ✕ with the reason, unticked and skipped; the
others are generated one after another in a worker thread. Choosing another Background for
a row checks it again. The summary lists what was skipped and why.

Nothing is opened on the window's thread: rows show at once (Backgrounds pre-selected by
name and time, marked "Auto-selected"), the checks follow in the background.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QProgressBar, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from app.core.debackground import (
    DeBackgroundCancelled, inspect_debackground, output_suffix_for, process_debackground,
)
from app.core.database_scanner import LogEntry
from app.gui.data_picker_dialog import DataPickerDialog
from app.localization.manager import translate_for_display as _t

COL_TARGET, COL_BACKGROUND, COL_CHANNEL, COL_STATUS = range(4)


@dataclass
class BatchRow:
    target: str
    uid: int = 0
    background: str | None = None
    auto: bool = False                 # the Background was pre-selected, not chosen by hand
    state: str = "pending"             # pending / checking / ok / mismatch / done / failed / skipped
    reason: str = ""
    channel: str | None = None
    generation: int = 0
    output: str | None = None
    item: QTreeWidgetItem | None = field(default=None, repr=False)

    @property
    def output_path(self) -> Path:
        target = Path(self.target)
        return target.with_name(f"{target.stem}_debg{output_suffix_for(target)}")


def mismatch_reason(inspection) -> str:
    """The first check that failed, as "label: detail" (English; translated where it is shown)."""
    for check in inspection.checks:
        if check.status != "ok":
            return f"{check.label}: {check.detail}"
    return "Not compatible."


def _reason_for_display(reason: str) -> str:
    label, sep, detail = reason.partition(": ")
    if not sep:
        return _t(reason)
    return f"{_t(label)}{'：' if _t(label) != label else ': '}{_t(detail)}"


class _Relay(QObject):
    inspected = Signal(int, int, object, str)        # row index, generation, inspection | None, error
    row_progress = Signal(int, int, str)             # row index, percent, message
    row_done = Signal(int, str, str)                 # row index, "done" / "failed" / "cancelled", output or error
    finished = Signal()


class BatchDeBackgroundDialog(QDialog):
    processing_stopped = Signal()

    def __init__(self, browser, targets: list[LogEntry], suggest=None):
        super().__init__(browser)
        self.browser = browser
        self._suggest = suggest                       # entry -> BackgroundSuggestion | None (instant)
        self.setWindowTitle("BATCH DE-BACKGROUND")
        self.setWindowModality(Qt.NonModal)
        self.resize(1000, 520)
        self.setMinimumSize(640, 420)
        self.rows: list[BatchRow] = []
        self._next_uid = 0
        self._job_order: list[int] = []
        self._relay = _Relay(self)
        self._relay.inspected.connect(self._on_inspected, Qt.ConnectionType.QueuedConnection)
        self._relay.row_progress.connect(self._on_row_progress, Qt.ConnectionType.QueuedConnection)
        self._relay.row_done.connect(self._on_row_done, Qt.ConnectionType.QueuedConnection)
        self._relay.finished.connect(self._on_batch_finished, Qt.ConnectionType.QueuedConnection)
        self._cancel_event: threading.Event | None = None
        self._processing = False
        self._close_when_cancelled = False
        self._skipped_existing: list[str] = []
        self._outputs: list[str] = []
        self._summary_shown = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        self.hint_label = QLabel(
            "Each Target is divided by its own Background. Rows that do not match are marked ✕ and skipped.")
        self.hint_label.setWordWrap(True)
        root.addWidget(self.hint_label)

        self.table = QTreeWidget()
        self.table.setObjectName("batchDebackgroundTable")
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setHeaderLabels(["Target", "Background", "S Parameter", "Status"])
        header = self.table.header()
        header.setStretchLastSection(True)
        for column in (COL_TARGET, COL_BACKGROUND):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(COL_TARGET, 220)
        self.table.setColumnWidth(COL_BACKGROUND, 330)
        self.table.setColumnWidth(COL_CHANNEL, 90)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._sync_buttons)
        root.addWidget(self.table, 1)

        edit_row = QHBoxLayout()
        self.add_button = QPushButton("Add Data…")
        self.add_button.clicked.connect(self._add_target)
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(self._remove_selected)
        self.background_button = QPushButton("Choose Background…")
        self.background_button.setObjectName("batchDebackgroundChooseBackground")
        self.background_button.clicked.connect(self._choose_background)
        self.auto_button = QPushButton("Auto-select Background")
        self.auto_button.clicked.connect(self._auto_background)
        for button in (self.add_button, self.remove_button, self.background_button, self.auto_button):
            edit_row.addWidget(button)
        edit_row.addStretch(1)
        root.addLayout(edit_row)

        self.status_label = QLabel("")
        self.status_label.setObjectName("batchDebackgroundStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.hide()
        root.addWidget(self.progress_bar)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.cancel_button = QPushButton("Close")
        self.cancel_button.clicked.connect(self._cancel_or_close)
        actions.addWidget(self.cancel_button)
        self.generate_button = QPushButton("Generate")
        self.generate_button.setObjectName("batchDebackgroundGenerate")
        self.generate_button.clicked.connect(self._generate)
        actions.addWidget(self.generate_button)
        root.addLayout(actions)

        for entry in targets:
            self._add_row(entry)
        self._check(self.rows)
        self._sync_buttons()

    # -- rows ----------------------------------------------------------------------------------------
    def _add_row(self, entry: LogEntry) -> BatchRow | None:
        path = entry.absolute_path
        if entry.status != "ok" or any(row.target == path for row in self.rows):
            return None
        self._next_uid += 1
        row = BatchRow(path, uid=self._next_uid)
        suggestion = self._suggest(entry) if self._suggest is not None else None
        if suggestion is not None:
            row.background, row.auto = suggestion.background_path, True
        item = QTreeWidgetItem()
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        row.item = item
        self.rows.append(row)
        blocked = self.table.blockSignals(True)
        try:
            self.table.addTopLevelItem(item)
        finally:
            self.table.blockSignals(blocked)
        self._render(row)
        return row

    def _render(self, row: BatchRow) -> None:
        item = row.item
        if item is None:
            return
        blocked = self.table.blockSignals(True)
        try:
            item.setText(COL_TARGET, Path(row.target).name)
            item.setToolTip(COL_TARGET, row.target)
            if row.background:
                name = Path(row.background).name
                item.setText(COL_BACKGROUND, f"{name}  ({_t('Auto-selected')})" if row.auto else name)
                item.setToolTip(COL_BACKGROUND, row.background)
            else:
                item.setText(COL_BACKGROUND, _t("Not selected"))
                item.setToolTip(COL_BACKGROUND, "")
            item.setText(COL_CHANNEL, row.channel or "")
            status = {
                "pending": _t("Waiting"), "checking": _t("Checking…"), "ok": "✓ " + _t("Ready"),
                "mismatch": "✕ " + _reason_for_display(row.reason),
                "done": "✓ " + _t("Done"), "failed": "✕ " + _reason_for_display(row.reason),
                "skipped": "– " + _reason_for_display(row.reason),
                "running": _t("Generating…"),
            }.get(row.state, row.state)
            item.setText(COL_STATUS, status)
            item.setToolTip(COL_STATUS, status)
            usable = row.state == "ok"
            if row.state in ("mismatch", "failed"):
                item.setCheckState(COL_TARGET, Qt.CheckState.Unchecked)
                item.setForeground(COL_STATUS, QColor("#d0453a"))
            elif row.state in ("ok", "done"):
                item.setForeground(COL_STATUS, QColor("#2f9e55"))
            else:
                item.setData(COL_STATUS, Qt.ItemDataRole.ForegroundRole, None)
            if row.state == "checking" or item.data(COL_TARGET, Qt.ItemDataRole.CheckStateRole) is None:
                item.setCheckState(COL_TARGET, Qt.CheckState.Unchecked)
            flags = item.flags()
            if usable and not self._processing:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            else:
                flags &= ~Qt.ItemFlag.ItemIsUserCheckable
            item.setFlags(flags)
            for column in (COL_TARGET, COL_BACKGROUND, COL_CHANNEL):
                if row.state == "mismatch":
                    item.setForeground(column, QColor("#8a8a8a"))
                else:
                    item.setData(column, Qt.ItemDataRole.ForegroundRole, None)
        finally:
            self.table.blockSignals(blocked)

    def _row_by_uid(self, uid: int) -> BatchRow | None:
        return next((row for row in self.rows if row.uid == uid), None)

    def _selected_rows(self) -> list[BatchRow]:
        items = set(map(id, self.table.selectedItems()))
        return [row for row in self.rows if row.item is not None and id(row.item) in items]

    def checked_rows(self) -> list[BatchRow]:
        return [row for row in self.rows if row.state == "ok" and row.item is not None
                and row.item.checkState(COL_TARGET) == Qt.CheckState.Checked]

    # -- checks (worker thread) ------------------------------------------------------------------------
    def _check(self, rows: list[BatchRow]) -> None:
        self._summary_shown = False
        jobs = []
        for row in rows:
            row.generation += 1
            row.channel = None
            if not row.background:
                row.state, row.reason = "mismatch", "Background: No Background in the same folder; choose one."
            else:
                row.state, row.reason = "checking", ""
                jobs.append((row.uid, row.generation, row.target, row.background))
            self._render(row)
        self._sync_buttons()
        if not jobs:
            return
        relay = self._relay

        def work():
            for index, generation, target, background in jobs:
                inspection, error = None, ""
                try:
                    inspection = inspect_debackground(target, background, None)
                except Exception as exc:                   # a bad file only marks its own row
                    error = str(exc)
                try:
                    relay.inspected.emit(index, generation, inspection, error)
                except RuntimeError:
                    return                                 # the window was closed meanwhile

        threading.Thread(target=work, name="llv-batch-debg-check", daemon=True).start()

    def _on_inspected(self, index: int, generation: int, inspection, error: str) -> None:
        row = self._row_by_uid(index)
        if row is None or generation != row.generation:
            return                                         # the Background was changed meanwhile
        if inspection is None:
            row.state, row.reason = "mismatch", f"Target: {error}" if error else "Not compatible."
        elif inspection.can_generate:
            row.state, row.reason, row.channel = "ok", "", inspection.selected_channel
            if row.item is not None:                       # a row that passes is ticked
                blocked = self.table.blockSignals(True)
                row.item.setCheckState(COL_TARGET, Qt.CheckState.Checked)
                self.table.blockSignals(blocked)
        else:
            row.state, row.reason, row.channel = "mismatch", mismatch_reason(inspection), inspection.selected_channel
        self._render(row)
        self._sync_buttons()

    # -- editing -------------------------------------------------------------------------------------
    def _add_target(self) -> None:
        result = self.browser.scan_result
        if result is None:
            return
        beside = self.rows[-1].target if self.rows else None
        picker = DataPickerDialog(result, "Select Target Data", parent=self, start_beside=beside)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selected_entry is not None:
            row = self._add_row(picker.selected_entry)
            if row is not None:
                self._check([row])

    def _remove_selected(self) -> None:
        if self._processing:
            return
        for row in self._selected_rows():
            index = self.table.indexOfTopLevelItem(row.item)
            if index >= 0:
                self.table.takeTopLevelItem(index)
            row.item = None
            row.generation += 1
        self.rows = [row for row in self.rows if row.item is not None]
        self._sync_buttons()

    def _choose_background(self) -> None:
        rows = self._selected_rows()
        result = self.browser.scan_result
        if not rows or result is None or self._processing:
            return
        picker = DataPickerDialog(result, "Select Background Data", preselected_path=rows[0].background,
                                  parent=self, start_beside=rows[0].target)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selected_entry is not None:
            self.set_background(rows, picker.selected_entry.absolute_path)

    def set_background(self, rows: list[BatchRow], path: str | None, *, auto: bool = False) -> None:
        """Use this Background for these rows and check them again."""
        for row in rows:
            row.background, row.auto = path, auto and path is not None
        self._check(rows)

    def _auto_background(self) -> None:
        if self._processing or self._suggest is None:
            return
        entries = {entry.absolute_path: entry for entry in (self.browser.scan_result.entries
                                                             if self.browser.scan_result else [])}
        for row in self._selected_rows():
            entry = entries.get(row.target)
            suggestion = self._suggest(entry) if entry is not None else None
            self.set_background([row], suggestion.background_path if suggestion else None, auto=True)

    def apply_suggestion(self, suggestion) -> None:
        """A confirmed Background arrived (Browser matcher): use it for a row still on its auto pick."""
        if suggestion is None or self._processing:
            return
        for row in self.rows:
            if row.target == suggestion.target_path and row.auto and row.background != suggestion.background_path \
                    and row.state != "ok":
                self.set_background([row], suggestion.background_path, auto=True)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column == COL_TARGET:
            self._sync_buttons()

    def _sync_buttons(self) -> None:
        busy = self._processing
        selected = bool(self._selected_rows())
        self.add_button.setEnabled(not busy)
        self.remove_button.setEnabled(not busy and selected)
        self.background_button.setEnabled(not busy and selected)
        self.auto_button.setEnabled(not busy and selected and self._suggest is not None)
        count = len(self.checked_rows())
        self.generate_button.setText(f"Generate ({count})" if count else "Generate")
        self.generate_button.setEnabled(not busy and count > 0)
        if busy or self._summary_shown:
            return
        checking = sum(row.state in ("checking", "pending") for row in self.rows)
        mismatched = sum(row.state == "mismatch" for row in self.rows)
        if checking:
            self.status_label.setText(f"Checking {checking} of {len(self.rows)} Data…")
        elif mismatched:
            self.status_label.setText(
                f"{mismatched} Data do not match their Background and will be skipped (✕). "
                "Choose another Background for a row to check it again.")
        else:
            self.status_label.setText(f"{count} Data ready.")

    # -- generate ------------------------------------------------------------------------------------
    def _generate(self) -> None:
        rows = self.checked_rows()
        if not rows or self._processing:
            return
        existing = [row for row in rows if row.output_path.exists()]
        overwrite = False
        self._skipped_existing = []
        if existing:
            box = QMessageBox(self)
            box.setWindowTitle("Output already exists")
            box.setText(f"{len(existing)} of the outputs already exist.")
            box.setInformativeText("\n".join(row.output_path.name for row in existing[:8])
                                   + ("\n…" if len(existing) > 8 else ""))
            replace = box.addButton("Overwrite All", QMessageBox.ButtonRole.DestructiveRole)
            skip = box.addButton("Skip Existing", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(skip)
            box.exec()
            clicked = box.clickedButton()
            if clicked is replace:
                overwrite = True
            elif clicked is skip:
                for row in existing:
                    row.state, row.reason = "skipped", "Output already exists."
                    self._skipped_existing.append(row.target)
                    self._render(row)
                rows = [row for row in rows if row not in existing]
            else:
                return
        if not rows:
            self._show_summary()
            return
        self._processing = True
        self._outputs = []
        self._cancel_event = threading.Event()
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.cancel_button.setText("Cancel Processing")
        journal = getattr(self, "operation_journal", None)
        if callable(journal):
            journal(f"Batch De-background started ({len(rows)} Data)")
        self._job_order = [row.uid for row in rows]
        jobs = [(row.uid, row.target, row.background, row.channel, str(row.output_path)) for row in rows]
        for row in rows:
            row.state = "pending"
            self._render(row)
        self._sync_buttons()
        relay, cancel, total = self._relay, self._cancel_event, len(jobs)

        def work():
            for done, (index, target, background, channel, output) in enumerate(jobs):
                if cancel.is_set():
                    break

                def progress(value, message, _done=done):
                    try:
                        relay.row_progress.emit(index, int((_done * 100 + value) / total), message)
                    except RuntimeError:
                        pass

                try:
                    relay.row_progress.emit(index, int(done * 100 / total), "")
                    result = process_debackground(target, background, channel, output, overwrite=overwrite,
                                                  cancel_event=cancel, progress=progress)
                    relay.row_done.emit(index, "done", str(result))
                except DeBackgroundCancelled:
                    relay.row_done.emit(index, "cancelled", "")
                    break
                except RuntimeError as error:
                    if "already deleted" in str(error):
                        return
                    relay.row_done.emit(index, "failed", str(error))
                except Exception as error:                 # one failure does not stop the others
                    relay.row_done.emit(index, "failed", str(error))
            try:
                relay.finished.emit()
            except RuntimeError:
                pass

        threading.Thread(target=work, name="llv-batch-debg", daemon=True).start()

    def _on_row_progress(self, index: int, percent: int, message: str) -> None:
        self.progress_bar.setValue(max(0, min(100, percent)))
        row = self._row_by_uid(index)
        if row is None or self._cancel_event is None or self._cancel_event.is_set():
            return
        if row.state == "pending":
            row.state = "running"
            self._render(row)
        position = self._job_order.index(index) + 1 if index in self._job_order else 0
        self.status_label.setText(f"Generating {Path(row.target).name} ({position} / {len(self._job_order)})…")

    def _on_row_done(self, index: int, outcome: str, detail: str) -> None:
        row = self._row_by_uid(index)
        if row is None:
            return
        if outcome == "done":
            row.state, row.output = "done", detail
            self._outputs.append(detail)
        elif outcome == "failed":
            row.state, row.reason = "failed", f"Failed: {detail}"
        else:
            row.state, row.reason = "skipped", "Cancelled."
        self._render(row)

    def _on_batch_finished(self) -> None:
        self._processing = False
        for row in self.rows:
            if row.state in ("pending", "running"):
                row.state, row.reason = "skipped", "Cancelled."
            self._render(row)
        self.progress_bar.setValue(100)
        self.cancel_button.setText("Done")
        self.cancel_button.setEnabled(True)
        self._sync_buttons()
        self._show_summary()
        if self._outputs:
            self.browser._on_debackground_batch_completed(list(self._outputs))
        if self._close_when_cancelled:
            self.processing_stopped.emit()
            QTimer.singleShot(0, self.close)

    def summary(self) -> tuple[list[BatchRow], list[BatchRow]]:
        done = [row for row in self.rows if row.state == "done"]
        skipped = [row for row in self.rows if row.state in ("mismatch", "failed", "skipped")
                   or (row.state == "ok" and row.item is not None
                       and row.item.checkState(COL_TARGET) != Qt.CheckState.Checked)]
        return done, skipped

    def _show_summary(self) -> None:
        self._summary_shown = True
        done, skipped = self.summary()
        lines = [_t(f"{len(done)} completed, {len(skipped)} skipped.")]
        for row in skipped:
            reason = row.reason if row.state != "ok" else "Unticked."
            lines.append(f"• {Path(row.target).name} — {_reason_for_display(reason)}")
        self.status_label.setText("\n".join(lines))

    # -- closing ---------------------------------------------------------------------------------------
    def _cancel_or_close(self) -> None:
        if self._processing and self._cancel_event is not None:
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("Cancelling safely…")
            return
        self.close()

    @property
    def is_processing(self) -> bool:
        return self._processing

    def cancel_for_shutdown(self) -> None:
        self._close_when_cancelled = True
        if self._processing and self._cancel_event is not None:
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("Cancelling safely before application shutdown…")
        else:
            self.processing_stopped.emit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._processing and self._cancel_event is not None:
            self._close_when_cancelled = True
            self._cancel_event.set()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("Cancelling safely before closing…")
            event.ignore()
            return
        event.accept()
