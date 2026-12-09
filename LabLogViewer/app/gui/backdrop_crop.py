"""Crop a background picture to a screen's shape (v1.0.11, Settings › Appearance › Background picture).

The frame keeps the screen's width : height. Drag inside it to move it, drag a corner to resize it, or use
the scroll wheel. The darkened part is left out. The result is [x, y, w, h] as fractions of the picture.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

HANDLE = 12
MIN_SIZE = 24          # picture pixels


class CropCanvas(QWidget):
    changed = Signal()

    def __init__(self, image: QImage, aspect: float, parent=None):
        super().__init__(parent)
        self.setObjectName("backdropCropCanvas")
        self.setMinimumSize(420, 300)
        self.setMouseTracking(True)
        self.image = image
        self.aspect = max(0.05, float(aspect))
        self.crop = self._largest()
        self._drag = None

    def _largest(self) -> QRectF:
        w, h = self.image.width(), self.image.height()
        if w / h > self.aspect:
            cw, ch = h * self.aspect, h
        else:
            cw, ch = w, w / self.aspect
        return QRectF((w - cw) / 2, (h - ch) / 2, cw, ch)

    # picture <-> widget
    def _view(self) -> tuple[float, QPointF]:
        w, h = self.image.width(), self.image.height()
        scale = min((self.width() - 16) / w, (self.height() - 16) / h)
        origin = QPointF((self.width() - w * scale) / 2, (self.height() - h * scale) / 2)
        return scale, origin

    def to_widget(self, rect: QRectF) -> QRectF:
        scale, origin = self._view()
        return QRectF(origin.x() + rect.x() * scale, origin.y() + rect.y() * scale,
                      rect.width() * scale, rect.height() * scale)

    def to_picture(self, point: QPointF) -> QPointF:
        scale, origin = self._view()
        return QPointF((point.x() - origin.x()) / scale, (point.y() - origin.y()) / scale)

    def fraction(self) -> list[float]:
        w, h = self.image.width(), self.image.height()
        c = self.crop
        return [c.x() / w, c.y() / h, c.width() / w, c.height() / h]

    def set_fraction(self, value) -> None:
        if not value:
            return
        w, h = self.image.width(), self.image.height()
        x, y, cw, ch = value
        rect = QRectF(x * w, y * h, cw * w, ch * h)
        if abs(rect.width() / max(rect.height(), 1e-9) - self.aspect) < 0.02:
            self.crop = rect
            self.update()

    def _fit(self, rect: QRectF) -> QRectF:
        """Keep the frame inside the picture, at the screen's shape."""
        w, h = self.image.width(), self.image.height()
        width = max(MIN_SIZE, min(rect.width(), w, h * self.aspect))
        height = width / self.aspect
        x = min(max(rect.x(), 0.0), w - width)
        y = min(max(rect.y(), 0.0), h - height)
        return QRectF(x, y, width, height)

    def _corner_at(self, pos: QPointF):
        frame = self.to_widget(self.crop)
        for name, corner in (("tl", frame.topLeft()), ("tr", frame.topRight()),
                             ("bl", frame.bottomLeft()), ("br", frame.bottomRight())):
            if abs(pos.x() - corner.x()) <= HANDLE and abs(pos.y() - corner.y()) <= HANDLE:
                return name
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        pos = event.position()
        corner = self._corner_at(pos)
        if corner is not None:
            self._drag = ("corner", corner, QRectF(self.crop))
        elif self.to_widget(self.crop).contains(pos):
            self._drag = ("move", self.to_picture(pos), QRectF(self.crop))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        pos = event.position()
        if self._drag is None:
            corner = self._corner_at(pos)
            cursor = Qt.CursorShape.SizeFDiagCursor if corner in ("tl", "br") else \
                Qt.CursorShape.SizeBDiagCursor if corner in ("tr", "bl") else \
                Qt.CursorShape.SizeAllCursor if self.to_widget(self.crop).contains(pos) else Qt.CursorShape.ArrowCursor
            self.setCursor(cursor)
            return
        kind, info, start = self._drag
        point = self.to_picture(pos)
        if kind == "move":
            self.crop = self._fit(start.translated(point - info))
        else:
            anchor = {"tl": start.bottomRight(), "tr": start.bottomLeft(),
                      "bl": start.topRight(), "br": start.topLeft()}[info]
            width = max(abs(point.x() - anchor.x()), abs(point.y() - anchor.y()) * self.aspect, MIN_SIZE)
            height = width / self.aspect
            x = anchor.x() - width if info in ("tl", "bl") else anchor.x()
            y = anchor.y() - height if info in ("tl", "tr") else anchor.y()
            fitted = self._fit(QRectF(x, y, width, height))
            self.crop = fitted
        self.update()
        self.changed.emit()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt API spelling
        self._drag = None

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        factor = 0.95 if event.angleDelta().y() > 0 else 1.05
        centre = self.crop.center()
        width = self.crop.width() * factor
        rect = QRectF(centre.x() - width / 2, centre.y() - width / self.aspect / 2, width, width / self.aspect)
        self.crop = self._fit(rect)
        self.update()
        self.changed.emit()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API spelling
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        picture = self.to_widget(QRectF(0, 0, self.image.width(), self.image.height()))
        painter.drawImage(picture, self.image)
        frame = self.to_widget(self.crop)
        outside = QPainterPath()
        outside.setFillRule(Qt.FillRule.OddEvenFill)
        outside.addRect(picture)
        outside.addRect(frame)
        painter.fillPath(outside, QColor(0, 0, 0, 130))
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
        for k in (1, 2):                                          # rule of thirds
            x = frame.left() + frame.width() * k / 3
            y = frame.top() + frame.height() * k / 3
            painter.drawLine(QPointF(x, frame.top()), QPointF(x, frame.bottom()))
            painter.drawLine(QPointF(frame.left(), y), QPointF(frame.right(), y))
        painter.setPen(QPen(QColor(255, 255, 255), 1.6))
        painter.drawRect(frame)
        painter.setBrush(QColor(255, 255, 255))
        for corner in (frame.topLeft(), frame.topRight(), frame.bottomLeft(), frame.bottomRight()):
            painter.drawRect(QRectF(corner.x() - 4, corner.y() - 4, 8, 8))
        painter.end()


class CropDialog(QDialog):
    def __init__(self, image: QImage, aspect: float, heading: str, parent=None, initial=None):
        super().__init__(parent)
        self.setObjectName("backdropCropDialog")
        self.setWindowTitle("Crop Background Picture")
        self.resize(820, 600)
        layout = QVBoxLayout(self)
        self.heading = QLabel(heading)
        self.heading.setWordWrap(True)
        layout.addWidget(self.heading)
        hint = QLabel("Drag the frame to move it, drag a corner or scroll to resize it. "
                      "The darkened part is left out.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.canvas = CropCanvas(image, aspect)
        self.canvas.set_fraction(initial)
        layout.addWidget(self.canvas, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Use This Crop")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        layout.addLayout(row)

    def fraction(self) -> list[float]:
        return self.canvas.fraction()


def crop_picture(image: QImage, aspect: float, heading: str, parent=None, initial=None) -> list[float] | None:
    dialog = CropDialog(image, aspect, heading, parent, initial)
    return dialog.fraction() if dialog.exec() == QDialog.DialogCode.Accepted else None
