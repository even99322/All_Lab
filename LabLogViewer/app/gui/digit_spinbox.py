"""Spin box whose wheel / ↑↓ step the digit you point at, and that ignores the wheel until clicked.

* Select some digits → the step is the place of the LAST (smallest) selected digit: in ``1.325`` selecting
  ``325`` steps 0.001, selecting ``13`` steps 0.1. The selection stays on the same place while stepping.
* No selection → the digit left of the cursor (cursor at the start → the first digit), like an instrument knob.
* Shift → ten times that step.
* The wheel does nothing until the box has been clicked (focus); before that it scrolls the panel, so moving
  the mouse over the settings never changes a value by accident. Esc leaves the box.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QApplication, QDoubleSpinBox

_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)")


def digit_places(text: str) -> tuple[int, int, dict[int, int]]:
    """(start, end, {text index: place}) of the number in ``text``; place 0 = units, -1 = tenths …"""
    m = _NUM.search(text or "")
    if not m:
        return -1, -1, {}
    start, end = m.span()
    num = m.group(0)
    point = num.find(".")
    point = len(num) if point < 0 else point
    places = {}
    for i, ch in enumerate(num):
        if ch.isdigit():
            places[start + i] = (point - i - 1) if i < point else -(i - point)
    return start, end, places


def target_place(text: str, cursor: int, sel_start: int = -1, sel_len: int = 0) -> int | None:
    """Place to step: the smallest selected digit, else the digit left of the cursor, else the first digit."""
    _s, _e, places = digit_places(text)
    if not places:
        return None
    if sel_start >= 0 and sel_len > 0:
        chosen = [i for i in places if sel_start <= i < sel_start + sel_len]
        if chosen:
            return places[max(chosen)]
    left = [i for i in places if i < cursor]
    return places[max(left)] if left else places[min(places)]


def index_of_place(text: str, place: int) -> int | None:
    """Text index of the digit at ``place`` in ``text`` (None when the number has no such digit)."""
    _s, _e, places = digit_places(text)
    for i, p in places.items():
        if p == place:
            return i
    return None


class DigitSpinBox(QDoubleSpinBox):
    """QDoubleSpinBox with digit stepping and a wheel that needs a click first."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLocale(QLocale.c())                 # "1234.5": no group separators, "." always
        self.setGroupSeparatorShown(False)
        self.setKeyboardTracking(False)             # typing applies on Enter / leaving the box
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)   # the wheel alone never gives focus
        self.setAccelerated(False)
        self._wheel = 0

    # -- wheel guard ---------------------------------------------------------------------------
    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self.hasFocus() or self.isReadOnly():
            event.ignore()                          # let the panel scroll
            return
        self._wheel += event.angleDelta().y()
        steps = int(self._wheel / 120)
        if steps:
            self._wheel -= steps * 120
            self.stepBy(steps)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.key() == Qt.Key.Key_Escape:
            self.clearFocus()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._wheel = 0
        super().focusOutEvent(event)

    # -- digit stepping ------------------------------------------------------------------------
    def stepBy(self, steps: int) -> None:  # noqa: N802 - Qt API
        if self.isReadOnly() or not steps:
            return
        edit = self.lineEdit()
        text = edit.text()
        had_selection = edit.hasSelectedText()
        sel_len = len(edit.selectedText()) if had_selection else 0
        place = target_place(text, edit.cursorPosition(),
                             edit.selectionStart() if had_selection else -1, sel_len)
        if place is None:
            place = -self.decimals() if self.decimals() else 0
        place = max(place, -self.decimals())
        step = 10.0 ** place
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            step *= 10.0
        value = round(self.value() + steps * step, self.decimals())
        value = min(max(value, self.minimum()), self.maximum())
        if math.isclose(value, self.value(), rel_tol=0.0, abs_tol=10.0 ** -(self.decimals() + 2)):
            return
        self.setValue(value)
        self._restore(place, had_selection, sel_len)

    def _restore(self, place: int, had_selection: bool, sel_len: int) -> None:
        edit = self.lineEdit()
        text = edit.text()
        idx = index_of_place(text, place)
        if idx is None:
            _s, _e, places = digit_places(text)
            if not places:
                return
            idx = min(places)
        if had_selection:
            start = max(0, idx + 1 - sel_len)
            edit.setSelection(start, idx + 1 - start)
        else:
            edit.setCursorPosition(idx + 1)
