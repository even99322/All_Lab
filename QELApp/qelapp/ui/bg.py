"""在背景執行緒跑（網路請求），結果回到畫面執行緒。"""
from __future__ import annotations

import threading
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, pyqtSignal


class _Relay(QObject):
    done = pyqtSignal(object, object, object)       # 回呼、結果、錯誤

    def __init__(self) -> None:
        super().__init__()
        self.done.connect(self._call)

    @staticmethod
    def _call(cb: Callable, result: Any, err: Any) -> None:
        cb(result, err)


_RELAY: Optional[_Relay] = None


def run_bg(fn: Callable[[], Any], cb: Callable[[Any, Optional[BaseException]], None]) -> threading.Thread:
    """fn 在背景執行；完成後在畫面執行緒呼叫 cb(結果, 錯誤)。"""
    global _RELAY
    if _RELAY is None:
        _RELAY = _Relay()
    relay = _RELAY

    def work() -> None:
        try:
            r, e = fn(), None
        except BaseException as ex:  # noqa: BLE001
            r, e = None, ex
        try:
            relay.done.emit(cb, r, e)
        except RuntimeError:          # 程式正在結束
            pass
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t
