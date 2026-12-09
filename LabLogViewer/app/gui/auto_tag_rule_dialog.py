"""Manage Tags > Automatic Tag rules: the list and the editor of one rule (v1.0.11)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from app.core.auto_tag_rules import AutoTagRule, EntryText, builtin_rules, preview
from app.core.tag_store import TagStore

FIELD_LABELS = {"file": "File name", "log": "Log name", "path": "Path", "comment": "Comment"}
MODE_LABELS = {"contains": "Contains", "word": "Whole word", "regex": "Regular expression"}


def _t(text: str) -> str:
    from app.localization.manager import translate_for_display

    return translate_for_display(text)


def rule_summary(rule: AutoTagRule) -> str:
    keywords = ", ".join(rule.keywords[:2]) or "—"
    if len(rule.keywords) > 2:
        keywords += f" +{len(rule.keywords) - 2}"
    where = ", ".join(_t(FIELD_LABELS[f]) for f in rule.fields)
    case = " · Aa" if rule.case_sensitive else ""
    shipped = f"({_t('built-in')}) " if rule.builtin and not rule.edited else (
        f"({_t('built-in, edited')}) " if rule.builtin else "")
    return f"{shipped}{keywords}  →  {', '.join(rule.tags) or '—'}\n      {where} · {_t(MODE_LABELS[rule.mode])}{case}"


class AutoTagRuleDialog(QDialog):
    """Edit one rule. ``rule`` is changed in place on OK."""

    def __init__(self, rule: AutoTagRule, tags: list[str], parent=None):
        super().__init__(parent)
        self.rule = rule
        self.setWindowTitle("Automatic Tag Rule")
        self.resize(460, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.keywords_edit = QLineEdit(", ".join(rule.keywords))
        self.keywords_edit.setPlaceholderText("e.g. CPAEP (several: separate with commas)")
        form.addRow("Keyword", self.keywords_edit)
        where = QWidget()
        where_row = QHBoxLayout(where)
        where_row.setContentsMargins(0, 0, 0, 0)
        self.field_checks = {}
        for key, label in FIELD_LABELS.items():
            check = QCheckBox(label)
            check.setChecked(key in rule.fields)
            self.field_checks[key] = check
            where_row.addWidget(check)
        where_row.addStretch(1)
        form.addRow("Look in", where)
        self.mode_combo = QComboBox()
        for key, label in MODE_LABELS.items():
            self.mode_combo.addItem(label, key)
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(rule.mode)))
        form.addRow("Match", self.mode_combo)
        self.case_check = QCheckBox("Case-sensitive")
        self.case_check.setChecked(rule.case_sensitive)
        form.addRow("", self.case_check)
        self.enabled_check = QCheckBox("Rule is on")
        self.enabled_check.setChecked(rule.enabled)
        form.addRow("", self.enabled_check)
        layout.addLayout(form)

        layout.addWidget(QLabel("Tags to add"))
        self.tag_list = QListWidget()
        tags = [n for n in tags if n in rule.tags] + [n for n in tags if n not in rule.tags]   # chosen ones first
        for name in tags:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in rule.tags else Qt.CheckState.Unchecked)
            self.tag_list.addItem(item)
        layout.addWidget(self.tag_list, 1)

        test = QGroupBox("Try it")
        test_layout = QFormLayout(test)
        self.test_edit = QLineEdit()
        self.test_edit.setPlaceholderText("A file name, log name, path or comment")
        self.test_result = QLabel("")
        test_layout.addRow("Text", self.test_edit)
        test_layout.addRow("", self.test_result)
        layout.addWidget(test)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for signal in (self.keywords_edit.textChanged, self.test_edit.textChanged):
            signal.connect(self._update_test)
        self.mode_combo.currentIndexChanged.connect(self._update_test)
        self.case_check.toggled.connect(self._update_test)
        for check in self.field_checks.values():
            check.toggled.connect(self._update_test)
        self._update_test()

    def edited_rule(self) -> AutoTagRule:
        tags = [self.tag_list.item(i).text() for i in range(self.tag_list.count())
                if self.tag_list.item(i).checkState() == Qt.CheckState.Checked]
        keywords = [k.strip() for k in self.keywords_edit.text().split(",") if k.strip()]
        if self.mode_combo.currentData() == "regex":          # a regular expression may hold commas
            keywords = [self.keywords_edit.text().strip()] if self.keywords_edit.text().strip() else []
        return AutoTagRule(keywords=keywords, tags=tags,
                           fields=[key for key, check in self.field_checks.items() if check.isChecked()],
                           mode=self.mode_combo.currentData(), case_sensitive=self.case_check.isChecked(),
                           enabled=self.enabled_check.isChecked(), builtin=self.rule.builtin,
                           edited=self.rule.edited, id=self.rule.id)

    def _update_test(self, *_args) -> None:
        rule = self.edited_rule()
        problem = rule.problem() if rule.keywords else "Enter a keyword."
        text = self.test_edit.text()
        if not text:
            self.test_result.setText("")
        elif problem and problem != "Choose the Tags to add.":
            self.test_result.setText(_t(problem))
        else:
            probe = AutoTagRule(**{**rule.to_dict(), "tags": rule.tags or ["?"], "builtin": "", "edited": False})
            sample = EntryText(relative_path=text, log_name=text, file_name=text, comment=text)
            self.test_result.setText(_t("Matches") if preview(probe, sample) else _t("No match"))
        self.note.setText(_t("A file whose Tags you set by hand keeps them; rules only fill in Tags for the others.")
                          if not self.rule.builtin else
                          _t("Built-in rule: as shipped it also matches the measurement settings (Flux) and "
                             "the sweep description. Editing it makes it match only as shown here."))

    def accept(self) -> None:
        rule = self.edited_rule()
        problem = rule.problem()
        if problem:
            QMessageBox.warning(self, "Rule not saved", problem)
            return
        unchanged = (self.rule.builtin and not self.rule.edited
                     and {k: v for k, v in rule.to_dict().items() if k not in ("enabled", "edited")}
                     == {k: v for k, v in self.rule.to_dict().items() if k not in ("enabled", "edited")})
        for key, value in rule.to_dict().items():
            setattr(self.rule, key, value)
        if self.rule.builtin and not unchanged:
            self.rule.edited = True
        super().accept()


class AutoTagRulesPanel(QGroupBox):
    """The rules section of Manage Tags. ``changed`` fires after every saved change."""

    changed = Signal()

    def __init__(self, tag_store: TagStore, parent=None):
        super().__init__("Automatic Tag rules", parent)
        self.tag_store = tag_store
        layout = QVBoxLayout(self)
        hint = QLabel("When a keyword is seen, these Tags are added. Applied when a folder is scanned.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.rule_list = QListWidget()
        self.rule_list.itemChanged.connect(self._on_item_changed)
        self.rule_list.currentItemChanged.connect(self._sync_buttons)
        self.rule_list.itemDoubleClicked.connect(lambda _item: self.edit_selected())
        layout.addWidget(self.rule_list, 1)
        row = QHBoxLayout()
        self.add_button = QPushButton("Add Rule...")
        self.edit_button = QPushButton("Edit...")
        self.delete_button = QPushButton("Delete")
        self.reset_button = QPushButton("Reset")
        self.add_button.clicked.connect(self.add_rule)
        self.edit_button.clicked.connect(self.edit_selected)
        self.delete_button.clicked.connect(self.delete_selected)
        self.reset_button.clicked.connect(self.reset_selected)
        for button in (self.add_button, self.edit_button, self.delete_button, self.reset_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.rules = tag_store.auto_rules()
        self._refresh()

    def _refresh(self, select_id: str | None = None) -> None:
        self.rule_list.blockSignals(True)
        self.rule_list.clear()
        for rule in self.rules:
            item = QListWidgetItem(rule_summary(rule))
            item.setData(Qt.ItemDataRole.UserRole, rule.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if rule.enabled else Qt.CheckState.Unchecked)
            item.setToolTip(", ".join(rule.keywords) + "\n" + _t("Tick to switch the rule on or off; double-click to edit."))
            self.rule_list.addItem(item)
            if rule.id == select_id:
                self.rule_list.setCurrentItem(item)
        self.rule_list.blockSignals(False)
        self._sync_buttons()

    def _selected(self) -> AutoTagRule | None:
        item = self.rule_list.currentItem()
        if item is None:
            return None
        return next((rule for rule in self.rules if rule.id == item.data(Qt.ItemDataRole.UserRole)), None)

    def _sync_buttons(self, *_args) -> None:
        rule = self._selected()
        self.edit_button.setEnabled(rule is not None)
        self.delete_button.setEnabled(rule is not None and not rule.builtin)
        self.reset_button.setEnabled(rule is not None and bool(rule.builtin) and rule.edited)

    def _save(self, select_id: str | None = None) -> None:
        self.tag_store.set_auto_rules(self.rules)
        self.rules = self.tag_store.auto_rules()
        self._refresh(select_id)
        self.changed.emit()

    def reload(self) -> None:
        """After a Tag was renamed / deleted (the rules follow it)."""
        current = self._selected()
        self.rules = self.tag_store.auto_rules()
        self._refresh(current.id if current else None)

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        rule = next((r for r in self.rules if r.id == item.data(Qt.ItemDataRole.UserRole)), None)
        if rule is None:
            return
        enabled = item.checkState() == Qt.CheckState.Checked
        if rule.enabled != enabled:
            rule.enabled = enabled
            self._save(rule.id)

    def _edit(self, rule: AutoTagRule) -> bool:
        dialog = AutoTagRuleDialog(rule, self.tag_store.list_tags(), self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def add_rule(self) -> None:
        rule = AutoTagRule(keywords=[], tags=[])
        if self._edit(rule):
            self.rules.append(rule)
            self._save(rule.id)

    def edit_selected(self) -> None:
        rule = self._selected()
        if rule is not None and self._edit(rule):
            self._save(rule.id)

    def delete_selected(self) -> None:
        rule = self._selected()
        if rule is None or rule.builtin:
            return
        answer = QMessageBox.question(self, "Delete Rule", f"Delete the rule for {', '.join(rule.keywords)}?",
                                      QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.rules = [r for r in self.rules if r.id != rule.id]
            self._save()

    def reset_selected(self) -> None:
        rule = self._selected()
        if rule is None or not rule.builtin:
            return
        shipped = next(r for r in builtin_rules() if r.builtin == rule.builtin)
        shipped.enabled = rule.enabled
        self.rules = [shipped if r.id == rule.id else r for r in self.rules]
        self._save(shipped.id)
