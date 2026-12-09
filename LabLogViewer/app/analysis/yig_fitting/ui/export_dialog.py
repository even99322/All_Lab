"""Export settings asked at the moment of exporting (v1.1.0).

Every export of the fitting tool (single / continuous / location / global CSV, the summary report and the EP
export) opens this small window: the folder, an optional common name (folder + start of every file name) and,
for reports, the report language. A preview line shows what will be written. The answers are remembered and
offered again next time; the automatic saves of the fitting window use the last folder and name.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

KEYS = {"folder": "analysis/export_folder", "name": "analysis/export_name", "language": "analysis/report_language"}


def remembered() -> dict:
    """{"folder", "name", "language"} from the last export (language defaults to the program's)."""
    from ..report_lang import normalise, program_language

    values = {"folder": "", "name": "", "language": program_language()}
    try:
        from app.core.prefs import prefs

        store = prefs()
        values["folder"] = str(store.value(KEYS["folder"], "") or "")
        values["name"] = str(store.value(KEYS["name"], "") or "")
        saved = store.value(KEYS["language"], "")
        if saved:
            values["language"] = normalise(saved)
    except Exception:  # noqa: BLE001 - no preferences: the defaults
        pass
    return values


def remember(folder: str, name: str, language: str | None) -> None:
    try:
        from app.core.prefs import prefs

        store = prefs()
        store.setValue(KEYS["folder"], folder)
        store.setValue(KEYS["name"], name)
        if language:
            store.setValue(KEYS["language"], language)
    except Exception:  # noqa: BLE001
        pass


class ExportDialog(QDialog):
    """Folder, common name and (for reports) language; ``preview(folder, name, language)`` -> text."""

    def __init__(self, parent=None, *, report=False, default_folder="", preview=None, title="Export",
                 auto_saves=None, settings_buttons=None):
        super().__init__(parent)
        self.setObjectName("analysisExportDialog")
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self._preview = preview
        self._default_folder = default_folder
        saved = remembered()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        layout.addLayout(form)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        self.folder = QLineEdit(saved["folder"] or default_folder)
        self.folder.setObjectName("exportFolder")
        self.folder.setPlaceholderText(default_folder or "Blank uses fit_results beside the source Data.")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        line.addWidget(self.folder, 1)
        line.addWidget(browse)
        form.addRow(QLabel("Folder"), row)
        self.name = QLineEdit(saved["name"])
        self.name.setObjectName("exportCommonName")
        self.name.setPlaceholderText("Optional: folder and file names start with it")
        form.addRow(QLabel("Common name"), self.name)
        self.language = QComboBox()
        self.language.setObjectName("exportReportLanguage")
        from ..report_lang import LANGUAGE_NAMES

        for code, label in LANGUAGE_NAMES.items():
            self.language.addItem(label, code)
        self.language.setCurrentIndex(max(0, self.language.findData(saved["language"])))
        self.language_label = QLabel("Report language")
        form.addRow(self.language_label, self.language)
        self.language.setVisible(report)
        self.language_label.setVisible(report)
        self.report = report
        # v1.1.0: the former "Settings & Output" row lives here — automatic saves and the fit settings file
        self.auto_checks = []
        if auto_saves:
            from PySide6.QtWidgets import QCheckBox

            for source in auto_saves:                       # mirror the fitting window's boxes, live
                box = QCheckBox(source.text())
                box.setChecked(source.isChecked())
                box.toggled.connect(source.setChecked)
                form.addRow(QLabel(""), box)
                self.auto_checks.append(box)
        if settings_buttons:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            save, load = settings_buttons
            for text, action in (("Save Settings", save), ("Load Settings", load)):
                button = QPushButton(text)
                button.clicked.connect(lambda _checked=False, act=action: act())
                line.addWidget(button)
            line.addStretch(1)
            form.addRow(QLabel("Fit settings"), row)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("exportPreview")
        self.preview_label.setWordWrap(True)
        self.preview_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview_label.setStyleSheet("color: palette(placeholder-text);")
        layout.addWidget(self.preview_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for signal in (self.folder.textChanged, self.name.textChanged, self.language.currentIndexChanged):
            signal.connect(lambda *_: self._update_preview())
        self._update_preview()

    def values(self) -> dict:
        from ..cpaep.report import clean_prefix

        return {"folder": self.folder.text().strip() or self._default_folder,
                "name": clean_prefix(self.name.text()),
                "language": self.language.currentData() if self.report else None}

    def _browse(self):
        start = self.folder.text().strip() or self._default_folder or os.path.expanduser("~")
        chosen = QFileDialog.getExistingDirectory(self, "Select Fit Results Folder", start)
        if chosen:
            self.folder.setText(chosen)

    def _update_preview(self):
        if self._preview is None:
            self.preview_label.setText("")
            return
        values = self.values()
        try:
            text = self._preview(values["folder"], values["name"], values["language"] or "zh")
        except Exception:  # noqa: BLE001 - a preview never blocks the export
            text = ""
        self.preview_label.setText(f"→ {text}" if text else "")

    def accept(self):
        values = self.values()
        remember(self.folder.text().strip(), values["name"], values["language"])
        super().accept()
