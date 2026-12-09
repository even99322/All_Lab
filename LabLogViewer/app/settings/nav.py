"""Settings window navigation: categories, page icons and the search index.

Pages are grouped by situation (Oryvelqa v0.28e logic): Workspace, Plots &
Analysis, System & Advanced, About & Diagnostics, Desktop Pet. The search index
is built from what the pages show right now (titles, labels, options, help and
tool tips in the current language) plus a few common synonyms.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QCheckBox, QComboBox, QGroupBox, QLabel, QLineEdit, QRadioButton, QSlider, QSpinBox,
    QStyledItemDelegate, QWidget,
)

# (category, [(page, title, icon)])
CATEGORIES = (                     # v1.1.0: About & Diagnostics first in the list (user, 2026-12-09)
    ("About & Diagnostics", (("about", "Diagnostics & About", "info"),)),
    ("Workspace", (("appearance", "Appearance & Language", "palette"),
                   ("files", "Files & Storage", "folder"),
                   ("personal", "Personalization", "brush"),
                   ("shortcuts", "Keyboard Shortcuts", "keyboard"))),
    ("Plots & Analysis", (("three_d", "3D & Plots", "cube"),)),
    ("System & Advanced", (("performance", "System performance", "cpu"),)),
    ("Desktop Pet", (("pet", "Desktop Pet", "paw"),)),
)
PAGE_INDENT = 20                                   # page rows sit this far right of their category title
INDENT_ROLE = Qt.ItemDataRole.UserRole + 1
# The order the pages are built in (the page stack); the list on the left follows CATEGORIES.
PAGES = ("appearance", "files", "personal", "shortcuts", "three_d", "performance", "about", "pet")
assert set(PAGES) == {page for _category, pages in CATEGORIES for page, _title, _icon in pages}
ALIASES = {"general": "appearance", "debug": "about"}        # names used before v2.2
SYNONYMS = {
    "gpu": ("graphics", "opengl", "顯示卡", "繪圖"), "theme": ("solara", "glass", "dark", "light", "主題", "深色", "淺色"),
    "language": ("english", "中文", "語言"), "cpu": ("thread", "core", "核心", "執行緒"),
    "plot": ("chart", "figure", "圖表"), "reset": ("restore", "default", "重設", "預設"),
}


class IndentDelegate(QStyledItemDelegate):
    """Draws a row (its highlight, icon and text) shifted right by the item's INDENT_ROLE pixels."""

    def paint(self, painter, option, index):
        indent = int(index.data(INDENT_ROLE) or 0)
        if indent:
            option.rect.setLeft(option.rect.left() + indent)
        super().paint(painter, option, index)


def page_info(page: str) -> tuple[str, str, str]:
    for category, pages in CATEGORIES:
        for name, title, icon in pages:
            if name == page:
                return category, title, icon
    raise KeyError(page)


def nav_icon(kind: str, color: QColor, size: int = 18, dpr: float = 2.0) -> QIcon:
    """Single-colour line icons drawn in code (no image files)."""
    pixmap = QPixmap(int(size * dpr), int(size * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    s = size
    if kind == "palette":
        path = QPainterPath()
        path.addEllipse(QRectF(2.5, 2.5, s - 5, s - 5))
        p.drawPath(path)
        for x, y in ((6, 7), (9, 5.5), (12, 7), (12.5, 10.5)):
            p.drawEllipse(QPointF(x, y), 0.9, 0.9)
    elif kind == "folder":
        path = QPainterPath(QPointF(2.5, 5))
        for x, y in ((7, 5), (8.5, 6.5), (15.5, 6.5), (15.5, 14), (2.5, 14)):
            path.lineTo(QPointF(x, y))
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "brush":
        p.drawLine(QPointF(4, 14), QPointF(12.5, 5.5))
        p.drawEllipse(QPointF(13.5, 4.5), 1.6, 1.6)
        p.drawLine(QPointF(3, 15), QPointF(5, 13))
    elif kind == "keyboard":
        p.drawRoundedRect(QRectF(2, 5, 14, 9), 2, 2)
        for x in (5, 8, 11):
            p.drawPoint(QPointF(x, 8))
        p.drawLine(QPointF(6, 11), QPointF(12, 11))
    elif kind == "cube":
        top = [QPointF(9, 2.5), QPointF(15, 5.5), QPointF(9, 8.5), QPointF(3, 5.5)]
        p.drawPolygon(top)
        p.drawLine(QPointF(3, 5.5), QPointF(3, 12.5))
        p.drawLine(QPointF(15, 5.5), QPointF(15, 12.5))
        p.drawLine(QPointF(9, 8.5), QPointF(9, 15.5))
        p.drawLine(QPointF(3, 12.5), QPointF(9, 15.5))
        p.drawLine(QPointF(15, 12.5), QPointF(9, 15.5))
    elif kind == "cpu":
        p.drawRoundedRect(QRectF(4.5, 4.5, 9, 9), 1.5, 1.5)
        p.drawRect(QRectF(7, 7, 4, 4))
        for t in (6.5, 9, 11.5):
            p.drawLine(QPointF(t, 2), QPointF(t, 4.5))
            p.drawLine(QPointF(t, 13.5), QPointF(t, 16))
            p.drawLine(QPointF(2, t), QPointF(4.5, t))
            p.drawLine(QPointF(13.5, t), QPointF(16, t))
    elif kind == "info":
        p.drawEllipse(QRectF(2.5, 2.5, s - 5, s - 5))
        p.drawLine(QPointF(9, 8), QPointF(9, 12.5))
        p.drawPoint(QPointF(9, 5.6))
    elif kind == "paw":
        p.drawEllipse(QPointF(9, 11.5), 3.2, 2.6)
        for x, y in ((5, 7.5), (7.5, 5), (10.5, 5), (13, 7.5)):
            p.drawEllipse(QPointF(x, y), 1.2, 1.4)
    elif kind == "search":
        p.drawEllipse(QPointF(8, 8), 4.5, 4.5)
        p.drawLine(QPointF(11.3, 11.3), QPointF(15, 15))
    p.end()
    return QIcon(pixmap)


def control_entries(page_widget: QWidget):
    """(label, widget) of every control on a page, in reading order, with the text the user sees."""
    entries = []
    for widget in page_widget.findChildren(QWidget):
        if not widget.isVisibleTo(page_widget):
            continue
        texts = []
        if isinstance(widget, QGroupBox):
            texts.append(widget.title())
        elif isinstance(widget, (QAbstractButton, QCheckBox, QRadioButton)):
            texts.append(widget.text())
        elif isinstance(widget, QLabel):
            if widget.pixmap() is None or widget.pixmap().isNull():
                texts.append(widget.text())
        elif isinstance(widget, QComboBox):
            texts.extend(widget.itemText(i) for i in range(widget.count()))
        elif isinstance(widget, (QLineEdit,)):
            texts.append(widget.placeholderText())
        elif isinstance(widget, (QSlider, QSpinBox)):
            texts.append(widget.accessibleName())
        tip = widget.toolTip()
        texts = [t.replace("&", "").strip() for t in texts if t and t.strip()]
        if not texts and not tip:
            continue
        label = texts[0] if texts else tip
        if len(label) > 90 or "<" in label:
            continue
        entries.append((label, " ".join(texts + [tip]), widget))
    return entries


def matches(haystack: str, query: str) -> bool:
    """Every word of the query must appear (synonyms count)."""
    text = haystack.lower()
    for word in query.lower().split():
        options = (word, *SYNONYMS.get(word, ()))
        if not any(option.lower() in text for option in options):
            return False
    return True


__all__ = ["CATEGORIES", "PAGES", "PAGE_INDENT", "INDENT_ROLE", "IndentDelegate", "ALIASES", "page_info", "nav_icon", "control_entries", "matches", "math"]
