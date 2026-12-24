"""工具列的「頻域 | 時域」開關（明暗切換的右邊）：兩個按鈕選一個，看得出目前在哪一邊。"""
from __future__ import annotations

from typing import Dict

from PyQt6 import QtWidgets
from PyQt6.QtCore import pyqtSignal

from ....scheme.domain import DOMAINS
from .. import theme


class DomainSwitch(QtWidgets.QFrame):
    chosen = pyqtSignal(str)                 # 使用者按了哪一個（freq / time）

    def __init__(self, current: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("domainSwitch")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: Dict[str, QtWidgets.QPushButton] = {}
        for key, d in DOMAINS.items():
            b = QtWidgets.QPushButton(d.label)
            b.setObjectName("domainButton")
            b.setCheckable(True)
            b.setToolTip(d.tip)
            b.clicked.connect(lambda _c, key=key: self.chosen.emit(key))
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
        self.set_current(current)
        theme.on_change(self, DomainSwitch._style)

    def _style(self) -> None:
        self.setStyleSheet(
            f"#domainSwitch {{ border:1px solid {theme.c('border')}; border-radius:8px; }}"
            f"#domainButton {{ border:none; border-radius:6px; padding:3px 12px; background:transparent;"
            f" color:{theme.c('muted')}; }}"
            f"#domainButton:checked {{ background:{theme.c('accent')}; color:white; font-weight:600; }}"
            f"#domainButton:disabled:!checked {{ color:{theme.c('disabled')}; }}")

    def set_current(self, key: str) -> None:
        self.buttons[key].setChecked(True)
