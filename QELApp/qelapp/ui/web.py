"""內嵌網頁：共用一個 QWebEngineProfile（cookie 放 Hub 與論文庫的登入），把 Hub 頁面當成「已安裝的 App」顯示。

* 頁面建立時讓 navigator.standalone = true：Hub 的頁面就不再顯示「把平台裝成 App」「改用 https」之類的提示；
* 隱藏 Hub 自己的導覽列（左側選單取代）與「這台電腦還沒裝流量監看」橫幅；
* 不是 Hub / 論文庫的網址、另開視窗的連結 → 用系統瀏覽器開；lablogviewer:// 之類 → 交給系統（開讀檔程式）；
* 下載 → 問存到哪裡。
"""
from __future__ import annotations

import os
import urllib.parse
from typing import Callable, Iterable, Optional

from PyQt6.QtCore import QDateTime, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtNetwork import QNetworkCookie
from PyQt6.QtWebEngineCore import (QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile,
                                   QWebEngineScript)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QFileDialog, QWidget

from .. import __version__
from ..config import home

HUB_COOKIE = "labhub_token"
PL_COOKIE = "plsession"

def app_js(device: str = "", name: str = "") -> str:
    """0.3.1：window.qelDesktop 帶這台的代號與名稱（Hub「通知」頁用來設定桌面版的通知）。"""
    import json

    info = json.dumps({"version": __version__, "device": device, "name": name}, ensure_ascii=False)
    return ("(function(){try{Object.defineProperty(navigator,'standalone',{get:function(){return true}});}catch(e){}"
            "try{localStorage.setItem('qel.installed','1');}catch(e){}"
            f"window.qelDesktop={info};}})();")


APP_JS = app_js()

HIDE_CSS = ".qel-nav,#qel-nm,#appbar,#httpsbar,#nav-install{display:none!important}"
# 頁面一建立就加樣式（不會看到 Hub 導覽列閃一下）：那時還沒有 <html>，等它出現再加；DocumentReady 再補一次。
CSS_JS = """(function(){function add(){if(document.getElementById('qelapp-css'))return true;
var r=document.head||document.documentElement;if(!r)return false;var s=document.createElement('style');
s.id='qelapp-css';s.textContent=%r;r.appendChild(s);return true;}
if(!add()){new MutationObserver(function(m,o){if(add())o.disconnect();}).observe(document,{childList:true,subtree:true});}
})();""" % HIDE_CSS


def make_profile(parent=None, storage: Optional[str] = None, device: str = "", name: str = "") -> QWebEngineProfile:
    """storage 給了（測試、自我檢查）→ 另一個名稱的 profile：同一個程式裡兩個同名 profile 會讓 QtWebEngine 當掉。"""
    import hashlib

    name = "qelapp" if not storage else "qelapp-" + hashlib.sha1(storage.encode()).hexdigest()[:10]
    prof = QWebEngineProfile(name, parent)
    path = storage or str(home() / "web")
    prof.setPersistentStoragePath(path)
    prof.setCachePath(path + "/cache")
    prof.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
    prof.setHttpUserAgent(prof.httpUserAgent() + f" QELApp/{__version__}")
    for sname, src, point in (("qelapp-app", app_js(device, name) + CSS_JS, QWebEngineScript.InjectionPoint.DocumentCreation),
                              ("qelapp-css", CSS_JS, QWebEngineScript.InjectionPoint.DocumentReady)):
        sc = QWebEngineScript()
        sc.setName(sname)
        sc.setSourceCode(src)
        sc.setInjectionPoint(point)
        sc.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        sc.setRunsOnSubFrames(False)
        prof.scripts().insert(sc)
    return prof


def set_cookie(prof: QWebEngineProfile, base: str, name: str, value: str, days: int = 30) -> None:
    c = QNetworkCookie(name.encode(), value.encode())
    c.setPath("/")
    c.setHttpOnly(True)
    c.setExpirationDate(QDateTime.currentDateTime().addDays(days))
    host = urllib.parse.urlsplit(base).hostname or ""
    c.setDomain(host)
    prof.cookieStore().setCookie(c, QUrl(base))


class Page(QWebEnginePage):
    """navigate(url) 由視窗決定：Hub / 論文庫的網址 → 這個程式裡開；其他 → 系統瀏覽器。"""
    open_internal = pyqtSignal(QUrl)

    def __init__(self, profile: QWebEngineProfile, is_ours: Callable[[QUrl], bool], parent=None) -> None:
        super().__init__(profile, parent)
        self.is_ours = is_ours
        self.section_of: Optional[Callable[[QUrl], str]] = None     # 網址 → 左側選單項目（視窗設定）

    def acceptNavigationRequest(self, url: QUrl, kind, main_frame: bool) -> bool:  # noqa: N802
        if url.scheme() not in ("http", "https", "about", "data", "blob", "qrc"):
            QDesktopServices.openUrl(url)                     # lablogviewer://、mailto: …
            return False
        if main_frame and kind == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            if not self.is_ours(url):
                QDesktopServices.openUrl(url)
                return False
            if self.section_of is not None:                  # 點到別的選單項目的頁面 → 換到那個項目
                to, here = self.section_of(url), self.section_of(self.url())
                if to and here and to != here:
                    self.open_internal.emit(url)
                    return False
        return super().acceptNavigationRequest(url, kind, main_frame)

    def createWindow(self, kind):  # noqa: N802
        """target=_blank：Hub / 論文庫的頁面在程式裡開（換到對應的選單），其他用系統瀏覽器。"""
        catcher = _Catcher(self.profile(), self)
        catcher.caught.connect(self._route)
        return catcher

    def _route(self, url: QUrl) -> None:
        if self.is_ours(url):
            self.open_internal.emit(url)
        else:
            QDesktopServices.openUrl(url)


class _Catcher(QWebEnginePage):
    caught = pyqtSignal(QUrl)

    def acceptNavigationRequest(self, url: QUrl, kind, main_frame: bool) -> bool:  # noqa: N802
        if main_frame and not url.isEmpty() and url.scheme() != "about":
            self.caught.emit(url)
            self.deleteLater()
            return False
        return True


class View(QWebEngineView):
    def __init__(self, profile: QWebEngineProfile, is_ours: Callable[[QUrl], bool], parent: QWidget = None) -> None:
        super().__init__(parent)
        self.setPage(Page(profile, is_ours, self))


def hook_downloads(prof: QWebEngineProfile, parent: QWidget) -> None:
    def ask(d: QWebEngineDownloadRequest) -> None:
        name = d.downloadFileName() or "download"
        from PyQt6.QtCore import QStandardPaths

        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or ""
        path, _ = QFileDialog.getSaveFileName(parent, "存檔", os.path.join(folder, name))
        if not path:
            d.cancel()
            return
        d.setDownloadDirectory(os.path.dirname(path) or ".")
        d.setDownloadFileName(os.path.basename(path))
        d.accept()
    prof.downloadRequested.connect(ask)


def host_matcher(hosts_fn: Callable[[], Iterable[str]]) -> Callable[[QUrl], bool]:
    def ours(url: QUrl) -> bool:
        return url.scheme() in ("http", "https") and (url.host() or "") in set(hosts_fn())
    return ours
