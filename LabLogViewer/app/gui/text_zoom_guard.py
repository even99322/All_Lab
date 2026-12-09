"""Scrolling text never changes its size (v1.1.0).

Qt's text views (QTextEdit, QTextBrowser, QPlainTextEdit) zoom the font on Ctrl + wheel (Command + wheel on
a Mac) and some react to a pinch. On a trackpad a scroll easily arrives with that modifier still held, or
with a little pinch in it, so What's New and other text shrank while it was being scrolled. Here such a
wheel event is sent on as a plain scroll and a pinch on text is ignored; plots and 3D views are untouched.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QTextEdit, QWidget

_ZOOM_KEYS = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier


def _text_view(widget) -> QWidget | None:
    if not isinstance(widget, QWidget):
        return None
    if isinstance(widget, (QTextEdit, QPlainTextEdit)):
        return widget
    parent = widget.parentWidget()
    if isinstance(parent, (QTextEdit, QPlainTextEdit)) and widget is parent.viewport():
        return parent
    return None


class TextZoomGuard(QObject):
    def eventFilter(self, watched, event):  # noqa: N802 - Qt API spelling
        kind = event.type()
        if kind == QEvent.Type.Wheel:
            if not event.modifiers() & _ZOOM_KEYS or _text_view(watched) is None:
                return False
            plain = QWheelEvent(event.position(), event.globalPosition(), event.pixelDelta(), event.angleDelta(),
                                event.buttons(), event.modifiers() & ~_ZOOM_KEYS, event.phase(),
                                event.inverted(), event.source())
            QApplication.sendEvent(watched, plain)       # the same scroll, without the zoom key
            return True
        if kind == QEvent.Type.NativeGesture and _text_view(watched) is not None:
            return event.gestureType() in (Qt.NativeGestureType.ZoomNativeGesture,
                                           Qt.NativeGestureType.SmartZoomNativeGesture)
        return False


_guard: TextZoomGuard | None = None


def install_text_zoom_guard(app) -> TextZoomGuard:
    global _guard
    if _guard is None:
        _guard = TextZoomGuard(app)
        app.installEventFilter(_guard)
    return _guard
