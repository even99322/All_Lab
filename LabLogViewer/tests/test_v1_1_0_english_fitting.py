"""v1.1.0: the English interface of the fitting window has no Chinese left (synthetic data only).

Topic Analysis, the EP panel and some plots are written in Chinese in the code; in English they are shown through
app/localization/zh_source.py. This test opens every step in English, runs a Band Gap analysis, opens the EP
dialogs, and scans every label, button, tip, drop-down item, tab, table and plot text for Chinese.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

LANGUAGE_NAMES = {"中文"}            # language names are shown in their own language on purpose


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _chinese_left(root, manager) -> dict:
    from matplotlib.text import Text
    from PySide6.QtWidgets import (
        QAbstractButton, QAbstractSpinBox, QComboBox, QGroupBox, QLabel, QLineEdit, QListWidget, QPlainTextEdit,
        QTableWidget, QTabWidget, QTextEdit, QTreeWidget, QWidget,
    )

    from app.localization.zh_source import has_chinese, zh_to_en

    found = {}

    def note(where, text):
        if has_chinese(text) and text not in LANGUAGE_NAMES:
            found.setdefault(text, where)

    for widget in [root, *root.findChildren(QWidget)]:
        if widget is not root and not widget.isVisibleTo(root):
            continue
        where = f"{type(widget).__name__}:{widget.objectName()}"
        if isinstance(widget, (QLabel, QAbstractButton)):
            note(where, widget.text())
        if isinstance(widget, QAbstractSpinBox):
            for name in ("suffix", "prefix", "specialValueText"):
                if hasattr(widget, name):
                    note(f"{where}:{name}", getattr(widget, name)())
        if isinstance(widget, QListWidget):
            for row in range(widget.count()):
                note(where + ":list", widget.item(row).text())
        if isinstance(widget, QTreeWidget):
            header = widget.headerItem()
            for column in range(header.columnCount()):
                note(where + ":tree-header", header.text(column))
        for action in widget.actions():
            note(where + ":action", action.text())
            note(where + ":action-tip", action.toolTip())
        if isinstance(widget, QGroupBox):
            note(where, widget.title())
        if widget.toolTip():
            note(where + ":tip", widget.toolTip())
        if isinstance(widget, QLineEdit):
            note(where + ":placeholder", widget.placeholderText())
        if isinstance(widget, QComboBox):
            for index in range(widget.count()):
                text = widget.itemText(index)
                if text not in LANGUAGE_NAMES:
                    note(where + ":item", manager._translated(text))
        if isinstance(widget, QTabWidget):
            for index in range(widget.count()):
                note(where + ":tab", widget.tabText(index))
        if isinstance(widget, QTableWidget):
            for column in range(widget.columnCount()):
                item = widget.horizontalHeaderItem(column)
                note(where + ":header", item.text() if item else "")
            for row in range(min(widget.rowCount(), 60)):
                for column in range(widget.columnCount()):
                    item = widget.item(row, column)
                    if item is not None:
                        note(where + ":cell", item.text())
                        note(where + ":cell-tip", item.toolTip())
        if isinstance(widget, (QTextEdit, QPlainTextEdit)):
            note(where + ":text", widget.toPlainText())
        if widget.isWindow():
            note(where + ":title", widget.windowTitle())
        for figure in {id(f): f for f in (getattr(widget, "fig", None), getattr(widget, "figure", None))
                       if f is not None and hasattr(f, "findobj")}.values():
            for text in figure.findobj(Text):
                note(where + ":plot", zh_to_en(text.get_text()))        # what the draw hook shows in English
    return found


def test_fitting_window_in_english_has_no_chinese(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog

    import tests.test_topic_analysis as topic
    from app.localization import initialize_localization

    manager = initialize_localization(qapp)
    before = manager.language
    manager.set_language("en")
    rng = np.random.default_rng(7)
    f, z, sweep = topic._gap_data(rng)
    window, viewer = topic._window(topic._experiment(f, z, sweep, source=str(tmp_path / "gap_debg.nc")))
    found = {}
    try:
        qapp.processEvents()
        for step in ("single", "batch", "phase", "global", "calib", "ep", "bic", "gse", "gap", "combo"):
            window.show_step(step)
            qapp.processEvents()
            found.update(_chinese_left(window, manager))
        window.show_step("gap")
        panel = window.topic.gap
        panel.run_button.click()
        panel.wait(180000)
        for _ in range(5):
            qapp.processEvents()
        assert panel.result is not None, panel.status.text()
        found.update(_chinese_left(window, manager))
        window.show_step("ep")
        window.ep_workspace.setCurrentWidget(window.ep_scaling)
        qapp.processEvents()
        found.update(_chinese_left(window, manager))
        window.ep_workspace.setCurrentWidget(window.cpaep)
        dialogs = []

        def scanned_exec(dialog):
            dialog.show()
            qapp.processEvents()
            found.update(_chinese_left(dialog, manager))
            dialogs.append(type(dialog).__name__)
            return 0

        monkeypatch.setattr(QDialog, "exec", scanned_exec)
        window.cpaep.settings_button.click()                     # Advanced settings
        window.cpaep.trace_mode.setCurrentIndex(window.cpaep.trace_mode.findData("manual"))
        window.cpaep.choose_traces.click()                       # trace picker
        window.ask_export(report=True, default_folder=str(tmp_path))     # the export window
        assert {"SettingsDialog", "_TracePicker", "ExportDialog"} <= set(dialogs)
    finally:
        topic._close(window, viewer)
        manager.set_language(before)
    assert found == {}, "\n".join(f"{text!r} @ {where}" for text, where in found.items())


def test_every_chinese_interface_string_has_english():
    """Every Chinese string literal in the fitting interface code (docstrings aside) translates fully."""
    import ast
    import re
    from pathlib import Path

    from app.localization.zh_source import ZH_EN, ZH_PATTERNS, has_chinese, zh_to_en

    root = Path(__file__).resolve().parents[1]
    files = [*root.glob("app/analysis/topic/*.py"), root / "app/analysis/yig_fitting/ui/cpaep_panel.py",
             root / "app/analysis/yig_fitting/ui/ep_scaling.py", root / "app/analysis/yig_fitting/ui/plots.py",
             root / "app/gui/yig_fitting_window.py"]
    patterns = {chinese for chinese, _ in ZH_PATTERNS}
    missing = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {id(node.value) for node in ast.walk(tree)
                      if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}
        inside = set()
        paired = set()                  # T("中文", "English") gives its own English: not an interface string
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "T" and len(node.args) == 2:
                paired.update(id(sub) for sub in ast.walk(node.args[0]))
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr) and id(node) in paired:
                continue
            if isinstance(node, ast.JoinedStr):
                parts = []
                for value in node.values:
                    if isinstance(value, ast.Constant):
                        inside.add(id(value))
                        parts.append(value.value)
                    else:
                        parts.append("{}")
                template = "".join(parts)
                if re.search("[\u4e00-\u9fff]", template) and template not in patterns:
                    missing.append(f"{path.name}:{node.lineno} f{template!r}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings \
                    and id(node) not in inside and id(node) not in paired and re.search("[\u4e00-\u9fff]", node.value):
                if node.value not in ZH_EN and has_chinese(zh_to_en(node.value)):
                    missing.append(f"{path.name}:{node.lineno} {node.value!r}")
    assert missing == []
