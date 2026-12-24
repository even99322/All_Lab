"""1.0.82：電腦瀏覽器不再開 Hub 的功能頁，改用平台桌面版（QELApp）。

桌面版、Android 版顯示的就是這些網頁，手機瀏覽器（iPhone）也照舊，所以頁面都還在，只有「電腦瀏覽器」會看到
「請改用桌面版」。站長登入後不受影響（桌面版打不開時的救援）；下載、設備登記、登入頁任何人都能開。

模式（data/webui.json，控制台「裝置」切換）：
    on    照舊，電腦瀏覽器可以用
    hint  提示改用桌面版，可以按「暫時用網頁開啟」（12 小時）
    off   只提示，不能暫時開啟

這裡只決定顯示哪個畫面，不是權限：看得到什麼資料仍由登入帳號決定（server.py 的 check）。
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
from http import cookies
from pathlib import Path
from typing import Any

from .server import STATIC, Handler, _safe_next, route

MODES = {"on": "電腦瀏覽器照舊可用", "hint": "提示改用桌面版，可暫時開啟", "off": "電腦瀏覽器不能開"}
DEFAULT = "hint"
OPEN_S = 12 * 3600
C_OPEN, C_TOUCH = "qel_web", "qel_touch"
PAGES = re.compile(r"/(?:portal|nodes|data|m|m/data|live|magnet|setup|install|network|notebook|notify|printer|publish|"
                   r"licenses|gptexport|versions|website)/?")


def _file(hub: Any) -> Path:
    return Path(hub.cfg.data_dir) / "webui.json"


def mode(hub: Any) -> str:
    m = getattr(hub, "_webui", None)
    if m is None:
        try:
            m = json.loads(_file(hub).read_text(encoding="utf-8")).get("mode")
        except (OSError, ValueError, AttributeError):
            m = None
        m = hub._webui = m if m in MODES else DEFAULT
    return m


def set_mode(hub: Any, m: str) -> None:
    f = _file(hub)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": m}), encoding="utf-8")
    os.replace(tmp, f)
    hub._webui = m


def is_desktop_browser(ua: str) -> bool:
    """電腦上的一般瀏覽器：桌面版（QtWebEngine）、Android 版、手機、程式（不是 Mozilla/…）都不算。"""
    if not ua.startswith("Mozilla/") or "QtWebEngine" in ua or "QELApp" in ua:
        return False
    return "Mobile" not in ua and any(x in ua for x in ("Windows NT", "Macintosh", "X11;", "CrOS"))


def _has_cookie(h: Handler, name: str) -> bool:
    try:
        return name in cookies.SimpleCookie(h.headers.get("Cookie", ""))
    except cookies.CookieError:
        return False


def intercept(h: Handler, path: str) -> bool:
    """電腦瀏覽器開功能頁 → 顯示「請改用桌面版」，回傳 True。"""
    if path != "/" and not PAGES.fullmatch(path):
        return False
    m = mode(h.hub)
    if m == "on" or not is_desktop_browser(h.headers.get("User-Agent", "")) or _has_cookie(h, C_TOUCH):
        return False
    if h.user().get("owner") or (m == "hint" and _has_cookie(h, C_OPEN)):
        return False
    if path == "/":
        h._redirect("/get")
        return True
    page = (STATIC / "useapp.html").read_text(encoding="utf-8")
    nxt = html.escape(urllib.parse.quote(urllib.parse.urlsplit(h.path).path, safe="/"))
    h._html(page.replace("{{next}}", nxt).replace("{{open_display}}", "" if m == "hint" else "hidden"))
    return True


@route("GET", r"/web/(open|touch)", auth=False)
def _open(h: Handler, what: str) -> None:
    """open：暫時用網頁開啟；touch：iPad 的 Safari 自稱 Mac，由頁面判斷是觸控裝置後走這裡。"""
    name, age = (C_TOUCH, 365 * 86400) if what == "touch" else (C_OPEN, OPEN_S)
    h._redirect(_safe_next(h._query().get("next", "/portal")),
                {"Set-Cookie": f"{name}=1; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax"})
