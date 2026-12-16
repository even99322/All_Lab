"""打包後的自我檢查（CI 在安裝好的程式上跑）：套件、圖示、設定資料夾、通道邏輯、內嵌網頁能載入並執行 JavaScript、
Hub 頁面的注入（隱藏導覽列、當成已安裝的 App）。不連網路。結果寫到 --out（UTF-8），失敗回傳 1。"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from typing import List, Tuple

from . import __version__


def run(out: str = "") -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    results: List[Tuple[str, bool, str]] = []

    def step(name: str, fn) -> None:
        try:
            detail = fn() or ""
            results.append((name, True, str(detail)))
        except Exception as e:  # noqa: BLE001
            results.append((name, False, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"))

    def config() -> str:
        from .config import Settings, home

        os.environ.setdefault("QELAPP_HOME", tempfile.mkdtemp(prefix="qelapp-selftest-"))
        s = Settings()
        s.save()
        return f"{home()}；通道 {[c['url'] for c in s['channels']]}"
    step("設定資料夾", config)

    def secret() -> str:
        from .secret import seal, unseal

        v = seal("token-測試")
        assert unseal(v) == "token-測試"
        return v.split(":")[0]
    step("登入資料加密", secret)

    def channels() -> str:
        from .channels import ChannelManager
        from .hub import HubError

        alive = {"http://b": True}

        def ping(url, timeout):
            if alive.get(url):
                return {"version": "x", "ms": 1.0}
            raise HubError(0, "down")
        cm = ChannelManager([{"key": "lan", "name": "330", "url": "http://a"},
                             {"key": "vpn", "name": "VPN", "url": "http://b"}], ping=ping)
        assert cm.start().new == "vpn"
        alive["http://a"] = True
        cm.check()
        assert cm.better == "lan"
        return "自動選擇與切換"
    step("通道邏輯", channels)

    def monitor() -> str:                               # 0.3.0：打包版要收進流量監看與 psutil
        import psutil

        from .monitor import _netmeter_path, aedt_status

        _netmeter_path()
        from netmeter import __version__ as nmv
        from netmeter import agent, counters, flows

        assert agent.Agent and flows.make
        s = counters.read()
        aedt_status()
        return f"流量監看 {nmv}；psutil {psutil.__version__}；網卡 {len(s.get('ifaces') or {})} 張"
    step("背景監控", monitor)

    def web() -> str:
        from PyQt6.QtCore import QEventLoop, QTimer
        from PyQt6.QtWidgets import QApplication

        from .ui.main import app_icon
        from .ui.web import View, make_profile

        app = QApplication.instance() or QApplication(sys.argv[:1] or ["qelapp"])  # noqa: F841
        assert not app_icon().isNull(), "沒有圖示"
        from .ui import icons

        assert not icons.pixmap("live", "#1971c2").toImage().isNull(), "選單圖示畫不出來（QtSvg）"
        prof = make_profile(None, tempfile.mkdtemp(prefix="qelapp-web-"))
        v = View(prof, lambda u: True)
        v.resize(400, 300)
        loop = QEventLoop()
        res = {}

        def loaded(ok):
            res["ok"] = ok
            v.page().runJavaScript(
                "[navigator.standalone, getComputedStyle(document.querySelector('.qel-nav')).display,"
                " window.qelDesktop && window.qelDesktop.version]",
                lambda r: (res.__setitem__("js", r), loop.quit()))
        v.loadFinished.connect(loaded)
        v.setHtml("<html><head></head><body><div class='qel-nav'>nav</div><p>量子工程</p></body></html>")
        QTimer.singleShot(30000, loop.quit)
        t0 = time.time()
        loop.exec()
        js = res.get("js")
        assert res.get("ok"), "網頁沒有載入"
        assert js and js[0] is True and js[1] == "none" and js[2] == __version__, f"注入結果不對：{js}"
        v.deleteLater()
        return f"QtWebEngine 載入 {time.time() - t0:.1f} 秒"
    step("內嵌網頁", web)

    ok = all(r[1] for r in results)
    lines = [f"QELApp {__version__} self-test：{'通過' if ok else '失敗'}"]
    lines += [f"{'✔' if r[1] else '✘'} {r[0]}：{r[2]}" for r in results]
    text = "\n".join(lines) + "\n"
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    try:
        sys.stdout.write(text)
    except (UnicodeEncodeError, AttributeError, OSError):
        pass
    return 0 if ok else 1
