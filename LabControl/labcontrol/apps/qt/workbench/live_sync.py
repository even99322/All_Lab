"""流程圖上方的提示：即時面板調好的設定跟方案不同時說清楚，按一下帶進方案（或反過來把方案套到儀器看）。

開始量測時方案會把自己的設定寫進儀器；沒有這個提示的話，在右邊調好的頻率範圍會被方案裡舊的範圍蓋掉。
"""
from __future__ import annotations

from typing import List, Optional

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....scheme import live as compare
from .. import theme
from ..live.vna_panel import KINDS
from .doc import WorkbenchDoc

#: 一行裡最多寫幾項，其他的放在提示
SHOWN = 2


class LiveSyncBar(QtWidgets.QFrame):
    message = pyqtSignal(str)

    def __init__(self, doc: WorkbenchDoc, vna, parent=None) -> None:
        super().__init__(parent)
        self.doc, self.vna = doc, vna
        self.diffs: List[compare.Difference] = []
        self._hidden_for: Optional[str] = None            # 按 ✕ 的那一組不同：再有別的不同才又出現
        self.setObjectName("liveSync")
        theme.on_change(self, lambda w: w.setStyleSheet(
            f"#liveSync{{{theme.tint('warn', padding='4px 6px')}}} #liveSync QLabel{{background:transparent;}}"))
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(6)
        self.text = QtWidgets.QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.b_take = QtWidgets.QPushButton("帶進方案")
        self.b_take.setObjectName("liveSyncTake")
        self.b_take.setProperty("primary", True)
        self.b_take.clicked.connect(self.take)
        self.b_send = QtWidgets.QPushButton("改用方案的")
        self.b_send.setObjectName("liveSyncSend")
        self.b_send.clicked.connect(self.send)
        self.b_close = QtWidgets.QToolButton()
        self.b_close.setText("✕")
        self.b_close.setAutoRaise(True)
        self.b_close.setToolTip("先不管（設定又不一樣時才會再出現）")
        self.b_close.clicked.connect(self._dismiss)
        lay.addWidget(self.text, 1)
        for b in (self.b_take, self.b_send, self.b_close):
            lay.addWidget(b)
        self.hide()
        vna.settings_read.connect(self.update_diffs)
        vna.mode_changed.connect(self.update_diffs)
        doc.changed.connect(lambda _o: self.update_diffs())

    def _key(self) -> str:
        return "|".join(f"{d.key}={d.now}/{d.plan}" for d in self.diffs)

    def update_diffs(self) -> None:
        v = self.vna
        self.diffs = [] if v.busy or not v.now or not v.name else \
            compare.differences(self.doc.scheme, self.doc.catalog, v.name, v.now, v.trace())
        on = bool(self.diffs) and self._key() != self._hidden_for
        if on:
            what = KINDS[v.kind][0]
            if self.diffs[0].key == "trace":
                self.text.setText(f"即時圖看的是{self.diffs[0].now}，方案量的是 {self.diffs[0].plan}")
                self.b_take.setText("方案也量這個")
                self.b_take.setToolTip("量測方塊改成量現在看的這一種，設定用儀器現在的值")
            else:
                self.text.setText(f"{what} 現在的設定跟方案不同：" + "、".join(str(d) for d in self.diffs[:SHOWN])
                                  + (f"…共 {len(self.diffs)} 項" if len(self.diffs) > SHOWN else ""))
                self.b_take.setText("帶進方案")
                self.b_take.setToolTip(f"方案改成 {what} 現在的設定。\n不改的話，開始量測時 {what} 會換成方案裡的值")
            self.b_send.setVisible(self.diffs[0].key != "trace")
            self.b_send.setToolTip(f"把方案的設定寫進 {what}，在即時圖先看看")
            self.text.setToolTip("\n".join(str(d) for d in self.diffs))
        self.setVisible(on)

    def take(self) -> None:
        v = self.vna
        n = self.doc.mutate(lambda s: compare.take(s, self.doc.catalog, v.name, v.now, v.trace()))
        self.message.emit(f"✔ 方案已改成 {KINDS[v.kind][0]} 現在的設定（{n} 項；Ctrl+Z 可以復原）")
        self.update_diffs()

    def send(self) -> None:
        v = self.vna
        v.send(compare.plan_values(self.doc.scheme, self.doc.catalog, v.name, v.trace()))

    def _dismiss(self) -> None:
        self._hidden_for = self._key()
        self.hide()
        QtCore.QTimer.singleShot(0, self.update_diffs)
