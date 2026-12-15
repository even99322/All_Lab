"""程式進入點。

    QELApp.exe                   開視窗（已經開著 → 叫出原本的視窗）
    QELApp.exe --minimized       開機自動啟動用：只放在系統匣
    QELApp.exe --self-test [--out 檔]   打包後的自我檢查（CI 用）
    QELApp.exe --diagnose [--out 檔]    連線診斷：每個通道的 TCP 與 /api/ping（0.2.3）
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import APP_NAME, WIN_APP_ID, WIN_MUTEX, __version__

_MUTEX = None


def _flags(software: bool) -> None:
    """QtWebEngine 的 Chromium 參數：要在建立 QApplication 之前設好。"""
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").split()
    if software and "--disable-gpu" not in flags:
        flags += ["--disable-gpu", "--disable-gpu-compositing"]
    if hasattr(os, "geteuid") and os.geteuid() == 0 and "--no-sandbox" not in flags:   # Linux root（CI 容器）
        flags.append("--no-sandbox")
    if flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)


def _single_instance(app) -> Optional[object]:
    """同一個使用者只開一個：已經開著 → 通知它顯示視窗，自己結束（回傳 None）。"""
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket

    name = f"qelapp-{os.environ.get('USERNAME') or os.environ.get('USER') or 'user'}"
    s = QLocalSocket()
    s.connectToServer(name)
    if s.waitForConnected(300):
        s.write(b"show\n")
        s.waitForBytesWritten(300)
        s.disconnectFromServer()
        return None
    QLocalServer.removeServer(name)
    server = QLocalServer(app)
    server.listen(name)
    return server


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="QELApp", description=APP_NAME)
    ap.add_argument("--minimized", action="store_true", help="只放在系統匣")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--diagnose", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)

    from .config import Settings

    settings = Settings()
    _flags(bool(settings["software_render"]))
    if args.diagnose:
        from .diagnose import run as diag

        return diag(args.out)
    if args.self_test:
        from .selftest import run

        return run(args.out)

    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WIN_APP_ID)
        except (AttributeError, OSError):
            pass
    import PyQt6.QtWebEngineWidgets  # noqa: F401 （要在建立 QApplication 之前載入）
    from PyQt6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("CCUQEL")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    server = _single_instance(app)
    if server is None:
        return 0
    if sys.platform.startswith("win"):
        global _MUTEX
        try:
            import ctypes

            _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, WIN_MUTEX)   # 程式結束時 Windows 自動放掉
        except (AttributeError, OSError):
            pass

    from .ui.main import MainWindow, app_icon

    app.setWindowIcon(app_icon())
    win = MainWindow(settings)

    def on_conn() -> None:
        c = server.nextPendingConnection()
        if c is not None:
            c.readyRead.connect(lambda: (c.readAll(), win.show_front()))
    server.newConnection.connect(on_conn)
    if not args.minimized:
        win.show()
    win.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
