"""Settings > Shortcuts (v2.1.6): change the Viewer's single-key shortcuts."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QKeySequenceEdit, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from app.core import shortcuts


class ShortcutsPage(QWidget):
    def __init__(self, localizer, parent=None) -> None:
        super().__init__(parent)
        self.localizer = localizer
        layout = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        self.edits: dict[str, QKeySequenceEdit] = {}
        self.labels: dict[str, QLabel] = {}
        for action, _default in shortcuts.ACTIONS:
            edit = QKeySequenceEdit()
            edit.setObjectName(f"shortcut_{action}")
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            edit.editingFinished.connect(lambda a=action: self._edited(a))
            edit.keySequenceChanged.connect(lambda _seq, a=action: self._cleared(a))
            off = QToolButton()
            off.setText("×")
            off.setToolTip("Turn this shortcut off")
            off.clicked.connect(lambda _c=False, a=action: self._turn_off(a))
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(edit, 1)
            row_layout.addWidget(off)
            label = QLabel()
            self.form.addRow(label, row)
            self.edits[action] = edit
            self.labels[action] = label
        self.warning = QLabel()
        self.warning.setObjectName("shortcutConflicts")
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("color: #d9822b;")
        layout.addWidget(self.warning)
        buttons = QHBoxLayout()
        self.reset_button = QPushButton()
        self.reset_button.setObjectName("shortcutsReset")
        self.reset_button.clicked.connect(self._reset)
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addStretch(1)
        self.retranslate()
        self.load()

    def retranslate(self) -> None:
        text = self.localizer.text
        self.title.setText(text("shortcut.page_hint"))
        for action, label in self.labels.items():
            label.setText(text(f"shortcut.{action}"))
        self.reset_button.setText(text("shortcut.reset"))
        self._show_conflicts()

    def load(self) -> None:
        for action, key in shortcuts.bindings().items():
            with QSignalBlocker(self.edits[action]):
                self.edits[action].setKeySequence(QKeySequence(key))
        self._show_conflicts()

    RESERVED = {"Space", "Return", "Enter", "Tab", "Backspace", "Del", "Delete", "Up", "Down", "Left", "Right"}

    def _edited(self, action: str) -> None:
        from PySide6.QtWidgets import QMessageBox

        seq = self.edits[action].keySequence().toString()
        if seq == shortcuts.key_for(action):
            return
        if seq in self.RESERVED:                         # the system / text fields need these keys
            QMessageBox.information(self, "Reserved key",
                                    f"{seq} is reserved by the system and text fields; choose another key.")
            self.load()
            return
        owner = next((other for other, key in shortcuts.bindings().items()
                      if other != action and key and seq and key.casefold() == seq.casefold()), None)
        if owner is not None:
            if not self.ask_replace(owner, seq):
                self.load()                               # keep the original: undo this edit
                return
            shortcuts.set_key(owner, "")                  # replace: the other command lets go of the key
        shortcuts.set_key(action, seq)
        self.load()
        self._show_conflicts()

    def ask_replace(self, owner: str, seq: str) -> bool:
        """The key is taken: True = give it to this command (Replace), False = Keep the original."""
        from PySide6.QtWidgets import QMessageBox

        text = self.localizer.text
        box = QMessageBox(QMessageBox.Icon.Question, "Shortcut in use",
                          f"{seq} is already used by “{text(f'shortcut.{owner}')}”.", parent=self)
        replace = box.addButton("Replace", QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton("Keep the original", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is replace

    def filter(self, query: str) -> None:
        """Show only the commands whose name or key contains ``query``."""
        query = query.strip().casefold()
        for action, edit in self.edits.items():
            label = self.labels[action]
            visible = not query or query in label.text().casefold() or \
                query in edit.keySequence().toString().casefold()
            self.form.setRowVisible(label, visible)

    def _cleared(self, action: str) -> None:
        if self.edits[action].keySequence().isEmpty() and shortcuts.key_for(action):
            shortcuts.set_key(action, "")
            self._show_conflicts()

    def _turn_off(self, action: str) -> None:
        with QSignalBlocker(self.edits[action]):
            self.edits[action].clear()
        shortcuts.set_key(action, "")
        self._show_conflicts()

    def _reset(self) -> None:
        shortcuts.reset()
        self.load()

    def _show_conflicts(self) -> None:
        text = self.localizer.text
        clashes = shortcuts.conflicts()
        if not clashes:
            self.warning.setText("")
            return
        rows = [f"{key.upper()}: " + ", ".join(text(f"shortcut.{a}") for a in actions)
                for key, actions in clashes.items()]
        self.warning.setText(text("shortcut.conflict") + "\n" + "\n".join(rows))
