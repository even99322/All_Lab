"""Qt 自己的文字（對話框的 OK / Cancel / Yes / No、輸入框右鍵的複製貼上…）換成繁體中文。

用 PyQt6 附的 qtbase_zh_TW.qm；打包時 PyInstaller 會一起帶進去，自我檢查（--self-test）會確認它在。
"""
from __future__ import annotations

from PyQt6 import QtCore

_translator = None


def install(app: QtCore.QCoreApplication) -> bool:
    """裝一次；回傳有沒有裝成功（找不到翻譯檔時維持英文，不影響操作）。"""
    global _translator
    if _translator is not None:
        return True
    t = QtCore.QTranslator(app)
    if not t.load("qtbase_zh_TW", QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)):
        return False
    _translator = t
    return app.installTranslator(t)
