"""1.0.36：提示音（條件觸發）。

Windows：標準函式庫 winsound（不用另外裝套件）——叮咚 / 嗶用 Beep 在背景執行緒播，系統提示音用 MessageBeep。
其他系統：QApplication.beep()（系統提示音），每 0.4 秒一次。
"""
from __future__ import annotations

import logging
import sys
import threading
import time

from PyQt6 import QtCore, QtWidgets

log = logging.getLogger(__name__)

#: 樣式 → [(頻率 Hz, 毫秒)]；0 Hz = 停頓
PATTERNS = {"chime": [(988, 160), (784, 320), (0, 220)], "beep": [(1200, 180), (0, 200)]}


def play(style: str = "chime", repeat: int = 3) -> None:
    """不會卡住介面；同時觸發多次會各自播放。"""
    repeat = max(1, min(20, int(repeat or 1)))
    if sys.platform == "win32":
        threading.Thread(target=_win, args=(style, repeat), name="labcontrol-sound", daemon=True).start()
        return
    for k in range(repeat):
        QtCore.QTimer.singleShot(400 * k, QtWidgets.QApplication.beep)


def _win(style: str, repeat: int) -> None:
    try:
        import winsound
    except ImportError:  # pragma: no cover
        return
    try:
        for _ in range(repeat):
            if style == "system":
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                time.sleep(0.6)
                continue
            for hz, ms in PATTERNS.get(style, PATTERNS["chime"]):
                if hz:
                    winsound.Beep(hz, ms)
                else:
                    time.sleep(ms / 1000)
    except Exception:  # noqa: BLE001 —— 沒有音效裝置之類：不影響量測
        log.debug("提示音播放失敗", exc_info=True)
