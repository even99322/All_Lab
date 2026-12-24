"""分段開關：幾個選項選一個，看得出目前在哪一邊（工具列「頻域 | 時域」、即時圖「S21 | 時域 | 頻譜」）。"""
from __future__ import annotations

from typing import Dict, Iterable, Tuple

from PyQt6 import QtWidgets
from PyQt6.QtCore import pyqtSignal

from . import theme


class Segmented(QtWidgets.QFrame):
    chosen = pyqtSignal(str)                 # 使用者按了哪一個

    def __init__(self, items: Iterable[Tuple[str, str, str]], current: str, name: str, parent=None) -> None:
        """items：(key, 按鈕文字, 提示)；name：objectName。"""
        super().__init__(parent)
        self.setObjectName(name)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: Dict[str, QtWidgets.QPushButton] = {}
        for key, text, tip in items:
            b = QtWidgets.QPushButton(text)
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c, key=key: self.chosen.emit(key))
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
        self.set_current(current)
        theme.on_change(self, Segmented._style)

    def _style(self) -> None:
        self.setStyleSheet(
            f"#{self.objectName()} {{ border:1px solid {theme.c('border')}; border-radius:8px; }}"
            f"#segment {{ border:none; border-radius:6px; padding:3px 12px; background:transparent;"
            f" color:{theme.c('muted')}; }}"
            f"#segment:checked {{ background:{theme.c('accent')}; color:white; font-weight:600; }}"
            f"#segment:disabled:!checked {{ color:{theme.c('disabled')}; }}")

    def set_current(self, key: str) -> None:
        self.buttons[key].setChecked(True)
