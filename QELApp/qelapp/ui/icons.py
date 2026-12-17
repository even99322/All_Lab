"""側欄與工具列的線條圖示（24×24、stroke 2，跟 Hub 網頁的圖示風格一致）：用 QtSvg 畫成指定顏色的 QIcon。"""
from __future__ import annotations

from typing import Dict, Optional

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

PATHS: Dict[str, str] = {
    "live": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "magnet": '<path d="m6 15-4-4 6.75-6.77a7.79 7.79 0 0 1 11 11L13 22l-4-4 6.39-6.36a2.14 2.14 0 0 0-3-3L6 15"/>'
              '<path d="m5 8 4 4"/><path d="m12 15 4 4"/>',
    "setup": '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/>'
             '<line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/>'
             '<line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/>'
             '<line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/>'
             '<line x1="16" x2="16" y1="18" y2="22"/>',
    "data": '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
    "notebook": '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/>'
                '<polyline points="14 2 14 8 20 8"/><line x1="16" x2="8" y1="13" y2="13"/>'
                '<line x1="16" x2="8" y1="17" y2="17"/><line x1="10" x2="8" y1="9" y2="9"/>',
    "papers": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "gptexport": '<path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/>'
                 '<line x1="12" x2="12" y1="2" y2="15"/>',
    "network": '<path d="M5 13a10 10 0 0 1 14 0"/><path d="M8.5 16.5a5 5 0 0 1 7 0"/>'
               '<path d="M2 8.82a15 15 0 0 1 20 0"/><line x1="12" x2="12.01" y1="20" y2="20"/>',
    "printer": '<path d="M6 9V2h12v7"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
               '<rect x="6" y="14" width="12" height="8"/>',
    "licenses": '<circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/>',
    "home": '<path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 '
            '2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
    "install": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/>'
               '<line x1="12" x2="12" y1="15" y2="3"/>',
    "versions": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "publish": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/>'
               '<line x1="12" x2="12" y1="3" y2="15"/>',
    "website": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/>'
               '<path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    "notify": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "console": '<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/>',
    "admin": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
             '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "back": '<path d="m15 18-6-6 6-6"/>',
    "forward": '<path d="m9 18 6-6-6-6"/>',
    "reload": '<path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>',
    "external": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    "update": '<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
}


def _ratio() -> float:
    app = QGuiApplication.instance()
    scr = app.primaryScreen() if app is not None else None
    return max(1.0, scr.devicePixelRatio() if scr is not None else 1.0)


def pixmap(name: str, color: str, size: int = 18, width: float = 2.0) -> QPixmap:
    r = _ratio()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{PATHS.get(name, "")}</svg>')
    pm = QPixmap(int(size * r), int(size * r))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size * r, size * r))
    p.end()
    pm.setDevicePixelRatio(r)
    return pm


def icon(name: str, color: str, selected: Optional[str] = None, size: int = 18) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal)
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Active)
    ic.addPixmap(pixmap(name, selected or color, size), QIcon.Mode.Selected)
    return ic


def dot(color: str, size: int = 10) -> QIcon:
    r = _ratio()
    pm = QPixmap(int(size * r), int(size * r))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(1, 1, size * r - 2, size * r - 2))
    p.end()
    pm.setDevicePixelRatio(r)
    return QIcon(pm)


def avatar(text: str, bg: str, fg: str = "#ffffff", size: int = 28) -> QIcon:
    """使用者頭像：圓形底色＋名字的第一個字。"""
    r = _ratio()
    pm = QPixmap(int(size * r), int(size * r))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg))
    p.drawEllipse(QRectF(0, 0, size * r, size * r))
    f = QFont()
    f.setBold(True)
    f.setPixelSize(int(size * r * 0.46))
    p.setFont(f)
    p.setPen(QColor(fg))
    p.drawText(QRectF(0, 0, size * r, size * r), Qt.AlignmentFlag.AlignCenter, (text or "?")[:1].upper())
    p.end()
    pm.setDevicePixelRatio(r)
    return QIcon(pm)
