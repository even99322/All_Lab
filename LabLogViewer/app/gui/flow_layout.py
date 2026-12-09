"""A layout that wraps to the next line when there is no room (v1.0.6: project / sub-project combo boxes, one per level to the right, wrapping to the next line)."""
from __future__ import annotations

from typing import List

from PySide6 import QtCore, QtWidgets


class FlowLayout(QtWidgets.QLayout):
    def __init__(self, parent=None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: List[QtWidgets.QLayoutItem] = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    # v1.1.0: toolbar rows that wrap (no row may force the window wider than the screen) ----------------
    def insertWidget(self, index: int, widget) -> None:  # noqa: N802 - QBoxLayout spelling
        """Put ``widget`` before item ``index`` (QBoxLayout-compatible; index < 0 appends)."""
        self.addChildWidget(widget)
        item = QtWidgets.QWidgetItem(widget)
        self._items.insert(index if 0 <= index <= len(self._items) else len(self._items), item)
        self.invalidate()

    def addSpacing(self, size: int) -> None:  # noqa: N802 - QBoxLayout spelling
        self.addItem(QtWidgets.QSpacerItem(int(size), 0, QtWidgets.QSizePolicy.Policy.Fixed,
                                           QtWidgets.QSizePolicy.Policy.Minimum))

    def addStretch(self, _stretch: int = 0) -> None:  # noqa: N802 - QBoxLayout spelling
        """A wrapping row is already left-aligned: nothing to add."""

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do(QtCore.QRect(0, 0, width, 0), test=True)

    def setGeometry(self, rect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do(rect, test=False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        s = QtCore.QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QtCore.QSize(m.left() + m.right(), m.top() + m.bottom())

    def rows(self, width: int) -> List[List[int]]:
        """Indices of the items on each row for a given width (used by tests)."""
        out: List[List[int]] = []
        x, row = 0, []
        for i, it in enumerate(self._items):
            if it.widget() is not None and not it.widget().isVisible() and not it.widget().isVisibleTo(
                    it.widget().parentWidget()):
                continue
            w = it.sizeHint().width()
            if row and x + w > width:
                out.append(row)
                x, row = 0, []
            row.append(i)
            x += w + self._spacing
        if row:
            out.append(row)
        return out

    def _do(self, rect, test: bool) -> int:
        """Lay the items out line by line; items of one line are centred vertically on it (v1.1.0: toolbar
        rows mix icon buttons and combo boxes), and a spacing item never starts a line."""
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        lines, line, x = [], [], r.x()
        for it in self._items:
            wid = it.widget()
            if wid is not None and wid.isHidden():
                continue
            hint = it.sizeHint()
            spacer = it.spacerItem() is not None
            if line and x + hint.width() > r.right() + 1:
                lines.append(line)
                line, x = [], r.x()
            if spacer and not line:
                continue
            line.append((it, hint))
            x += hint.width() + self._spacing
        if line:
            lines.append(line)
        y = r.y()
        for index, line in enumerate(lines):
            while line and line[-1][0].spacerItem() is not None:
                line = line[:-1]
            line_h = max((hint.height() for _it, hint in line), default=0)
            if not test:
                x = r.x()
                for it, hint in line:
                    it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y + (line_h - hint.height()) // 2), hint))
                    x += hint.width() + self._spacing
            y += line_h + (self._spacing if index < len(lines) - 1 else 0)
        return y - rect.y() + m.bottom()


class WrapRow(QtWidgets.QWidget):
    """A toolbar row that wraps (v1.1.0): exactly as tall as its lines at its current width.

    Unlike a height-for-width widget it never makes the window's minimum height grow (Qt would size such a
    row for its narrowest width: one item per line), so a window stays usable on any full screen.
    """

    def __init__(self, parent=None, spacing: int = 6) -> None:
        super().__init__(parent)
        self.flow = FlowLayout(self, spacing=spacing)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self._last_height = -1

    def _lines_height(self) -> int:
        width = self.width() if self.width() > 1 else max(self.flow.minimumSize().width(), 640)
        return self.flow.heightForWidth(width)

    def sizeHint(self):  # noqa: N802
        return QtCore.QSize(self.flow.minimumSize().width(), self._lines_height())

    def minimumSizeHint(self):  # noqa: N802
        return QtCore.QSize(self.flow.minimumSize().width(), self._lines_height())

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return False

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        height = self._lines_height()
        if height != self._last_height:
            self._last_height = height
            self.updateGeometry()

    def event(self, event) -> bool:
        if event.type() == QtCore.QEvent.Type.LayoutRequest:   # an item was shown / hidden / re-labelled
            self.updateGeometry()
        return super().event(event)
