"""外觀：跟著作業系統的深色 / 淺色（Hub 網頁也是跟系統），側欄、橫幅、選單用同一組顏色。

QELAPP_THEME=dark / light 可以強制（測試、截圖用）。
"""
from __future__ import annotations

import os
from typing import Dict

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication

DARK: Dict[str, str] = {
    "name": "dark", "side": "#15171b", "line": "#262a31", "page": "#111317", "text": "#c9ced5", "strong": "#f1f3f5",
    "muted": "#7a828d", "hover": "#1f2228", "sel_bg": "#1c3049", "sel_text": "#e7f3ff", "accent": "#4dabf7",
    "btn": "#1c7ed6", "btn_text": "#ffffff", "ok": "#40c057", "vpn": "#cc5de8", "bad": "#ff6b6b",
    "info_bg": "#11263a", "info_fg": "#a5d8ff", "err_bg": "#3a1618", "err_fg": "#ffa8a8", "menu": "#1b1e24",
    "avatar": "#1c7ed6",
}
LIGHT: Dict[str, str] = {
    "name": "light", "side": "#ffffff", "line": "#e2e5e9", "page": "#f3f4f6", "text": "#3d444c", "strong": "#16191d",
    "muted": "#8a929b", "hover": "#f1f3f5", "sel_bg": "#e7f1fb", "sel_text": "#1864ab", "accent": "#1971c2",
    "btn": "#1971c2", "btn_text": "#ffffff", "ok": "#2b8a3e", "vpn": "#9c36b5", "bad": "#e03131",
    "info_bg": "#e7f5ff", "info_fg": "#1864ab", "err_bg": "#fff5f5", "err_fg": "#c92a2a", "menu": "#ffffff",
    "avatar": "#1971c2",
}


def is_dark() -> bool:
    env = os.environ.get("QELAPP_THEME", "").lower()
    if env in ("dark", "light"):
        return env == "dark"
    app = QGuiApplication.instance()
    if app is None:
        return False
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:                                   # Qt 6.5 以前
        return app.palette().window().color().lightness() < 128


def current() -> Dict[str, str]:
    return DARK if is_dark() else LIGHT


def sidebar_css(t: Dict[str, str]) -> str:
    return f"""
#side{{background:{t['side']};border-right:1px solid {t['line']}}}
#brand{{color:{t['strong']};font-size:15px;font-weight:700}}
#brandsub{{color:{t['muted']};font-size:11px}}
#nav{{background:transparent;color:{t['text']};border:none;outline:0;font-size:14px}}
#nav::item{{padding:0 10px;border-radius:8px;margin:1px 10px;height:34px}}
#nav::item:selected{{background:{t['sel_bg']};color:{t['sel_text']};font-weight:600}}
#nav::item:hover:!selected{{background:{t['hover']};color:{t['strong']}}}
#nav QScrollBar:vertical{{width:6px;background:transparent}}
#nav QScrollBar::handle:vertical{{background:{t['line']};border-radius:3px;min-height:30px}}
#nav QScrollBar::add-line, #nav QScrollBar::sub-line{{height:0}}
#tool QToolButton{{border:none;border-radius:7px;padding:5px}}
#tool QToolButton:hover{{background:{t['hover']}}}
#tool QToolButton:disabled{{background:transparent}}
#foot{{border-top:1px solid {t['line']}}}
#foot QToolButton{{border:none;border-radius:8px;padding:6px 8px;color:{t['text']};text-align:left;font-size:13px}}
#foot QToolButton:hover{{background:{t['hover']}}}
#foot QToolButton::menu-indicator{{image:none;width:0}}
#hubver{{color:{t['muted']};font-size:11px;padding:0 10px}}
#update{{background:{t['btn']};color:{t['btn_text']};border:none;border-radius:8px;padding:7px 10px;font-weight:600}}
#update:hover{{background:{t['accent']}}}
QProgressBar#prog{{border:none;background:{t['line']};border-radius:2px;max-height:4px}}
QProgressBar#prog::chunk{{background:{t['accent']};border-radius:2px}}
"""


def loading_css(t: Dict[str, str]) -> str:
    return (f"QProgressBar#loading{{border:none;background:{t['page']};max-height:3px}}"
            f"QProgressBar#loading::chunk{{background:{t['accent']}}}")


def banner_css(t: Dict[str, str], kind: str) -> str:
    bg, fg = (t["err_bg"], t["err_fg"]) if kind == "error" else (t["info_bg"], t["info_fg"])
    return (f"QFrame#banner{{background:{bg};border:none;border-bottom:1px solid {t['line']}}}"
            f"QLabel{{color:{fg};background:transparent;font-size:13px}}"
            f"QPushButton{{background:{t['btn']};color:{t['btn_text']};border:none;border-radius:6px;padding:4px 12px}}"
            f"QPushButton:hover{{background:{t['accent']}}}"
            f"QToolButton{{color:{fg};border:none;background:transparent;font-size:14px;padding:0 4px}}")


def menu_css(t: Dict[str, str]) -> str:
    return (f"QMenu{{background:{t['menu']};color:{t['text']};border:1px solid {t['line']};padding:5px}}"
            f"QMenu::item{{padding:6px 22px 6px 26px;border-radius:5px}}"
            f"QMenu::item:selected{{background:{t['sel_bg']};color:{t['sel_text']}}}"
            f"QMenu::item:disabled{{color:{t['muted']}}}"
            f"QMenu::separator{{height:1px;background:{t['line']};margin:4px 6px}}"
            f"QMenu::indicator{{width:14px;height:14px;left:4px}}")
