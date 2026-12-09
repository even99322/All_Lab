"""SkyWash: a click-through layer of sky light over the interface (spec v0.6 section 6).

A soft radial light from the light's position (strength 0.16-0.22): warm upper
left in the morning, near the top centre at noon, orange-gold on the right and
along the horizon at sunset. At night a moon with a halo and 14 fixed stars in
the top band, plus (v1.1.0) a small cluster of white stars around the moon. Document areas (plots, 2D maps, previews, 3D views, anything marked
``solaraDocument``) are cut out with a mask, so their colours never change; the
mask is rebuilt only when one of those areas moves, resizes, shows or hides.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget

from app.solara.engine import engine

STARS = 14
MOON_STARS = 26


def is_document(widget: QWidget) -> bool:
    """Areas that keep their own colours: scientific plots, images, 3D, previews."""
    if widget.property("solaraDocument"):
        return True
    for klass in type(widget).__mro__:
        name = klass.__name__
        module = klass.__module__
        if name in ("GraphicsView", "PlotWidget", "ImageView", "GraphicsLayoutWidget") and module.startswith("pyqtgraph"):
            return True
        if name == "FigureCanvasBase" and module.startswith("matplotlib"):
            return True
        if name in ("QOpenGLWidget", "QQuickWidget", "QVTKOpenGLNativeWidget"):
            return True
    return False


def star_positions():
    """Fixed stars: x = (i * 0.6180339) mod 1, y = ((i * 0.4142135 + 0.13) mod 1) * 0.22."""
    return [((i * 0.6180339) % 1.0, ((i * 0.4142135 + 0.13) % 1.0) * 0.22) for i in range(1, STARS + 1)]


def moon_stars():
    """Stars around the moon (v1.1.0): (dx, dy, radius, alpha, glow) on a golden-angle spiral, kept clear of
    the moon's disc and halo core, smaller and fainter the farther out."""
    stars = []
    for i in range(1, MOON_STARS + 1):
        angle = math.radians(i * 137.508 + 20.0)
        spread = math.sqrt(i / MOON_STARS)
        distance = 28.0 + 190.0 * spread
        dx, dy = distance * math.cos(angle) * 1.6, distance * math.sin(angle) * 0.38   # a wide, flat band
        twinkle = (i * 0.6180339) % 1.0
        radius = 0.75 + 0.85 * twinkle * (1.0 - 0.35 * spread)
        alpha = int(150 + 95 * twinkle * (1.0 - 0.4 * spread))
        stars.append((dx, dy, radius, alpha, twinkle > 0.72))
    return stars


class SkyWash(QWidget):
    def __init__(self, window: QWidget):
        super().__init__(window)
        self.setObjectName("solaraSkyWash")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._window = window
        self._documents: list[QWidget] = []
        self._mask_dirty = True
        self._mask_key = None
        self.mask_builds = 0
        self.paint_ms: list[float] = []
        self._raise_timer = QTimer(self)
        self._raise_timer.setSingleShot(True)
        self._raise_timer.timeout.connect(self._to_top)
        self._mask_timer = QTimer(self)
        self._mask_timer.setSingleShot(True)
        self._mask_timer.timeout.connect(self._rebuild_mask)
        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self._rebuild_mask()
        self.show()
        self.raise_()

    # -- keeping on top and following geometry --------------------------------------------------
    def eventFilter(self, obj: QObject, event) -> bool:  # noqa: N802
        kind = event.type()
        if obj is self._window:
            if kind == QEvent.Type.Resize:
                self.setGeometry(self._window.rect())
                self.invalidate_mask()
            elif kind in (QEvent.Type.ChildAdded, QEvent.Type.LayoutRequest):
                self._raise_timer.start(0)
                self.invalidate_mask()
        elif kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self.invalidate_mask()                               # a document area changed
        return False

    def _to_top(self) -> None:
        overlay = self._window.findChild(QWidget, "solaraSweep")
        self.raise_()
        if overlay is not None and overlay.isVisible():
            overlay.raise_()

    def invalidate_mask(self) -> None:
        self._mask_dirty = True
        self._mask_timer.start(30)

    def _rebuild_mask(self) -> None:
        if not self._mask_dirty:
            return
        self._mask_dirty = False
        found = [w for w in self._window.findChildren(QWidget) if is_document(w)]
        for widget in found:
            if widget not in self._documents:
                widget.installEventFilter(self)
        self._documents = found
        rects = []
        for widget in found:
            if not widget.isVisibleTo(self._window):
                continue
            top_left = widget.mapTo(self._window, widget.rect().topLeft())
            rects.append(QRect(top_left, widget.size()))
        key = (self.size().width(), self.size().height(), tuple(r.getRect() for r in rects))
        if key == self._mask_key:
            return
        self._mask_key = key
        region = QRegion(self.rect())
        for rect in rects:
            region = region.subtracted(QRegion(rect))
        self.setMask(region)
        self.mask_builds += 1

    def document_rects(self) -> list[QRect]:
        return [QRect(*r) for r in (self._mask_key[2] if self._mask_key else ())]

    # -- painting ---------------------------------------------------------------------------------
    def light_point(self, state) -> QPointF:
        w, h = self.width(), self.height()
        x = 0.5 + 0.5 * math.sin(math.radians(state.azimuth))
        y = -0.06 + 0.42 * (1.0 - min(max(state.elevation, 0.0), 66.0) / 66.0)
        return QPointF(x * w, y * h)

    def paintEvent(self, event) -> None:  # noqa: N802
        light = engine()
        if not light.active:
            return
        started = time.perf_counter()
        state = light.state
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRegion(event.region())
        w, h = self.width(), self.height()
        center = self.light_point(state)
        strength = 0.16 + 0.06 * min(max(state.power, 0.0), 1.0)
        r, g, b = state.light
        radius = max(w, h) * (0.95 if not state.moon else 0.75)
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, QColor(r, g, b, int(255 * strength)))
        glow.setColorAt(0.35, QColor(r, g, b, int(255 * strength * 0.42)))
        glow.setColorAt(1.0, QColor(r, g, b, 0))
        painter.fillRect(self.rect(), glow)
        if not state.moon and state.raw_elevation < 22.0:
            # low sun: a band of orange-gold along the horizon on the sun's side
            band = QRadialGradient(QPointF(center.x(), h * 0.55), max(w, h) * 0.7)
            a = int(255 * 0.10 * (1.0 - state.raw_elevation / 22.0))
            band.setColorAt(0.0, QColor(255, 170, 90, a))
            band.setColorAt(1.0, QColor(255, 170, 90, 0))
            painter.fillRect(self.rect(), band)
        if state.moon:
            moon = QPointF(center.x(), max(center.y(), 26.0))
            halo = QRadialGradient(moon, 70)
            halo.setColorAt(0.0, QColor(214, 226, 255, 34))      # faint: controls under it stay readable
            halo.setColorAt(1.0, QColor(214, 226, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(moon, 70, 70)
            painter.setBrush(QColor(236, 242, 255, 46))
            painter.drawEllipse(moon, 9, 9)
            painter.setBrush(QColor(r, g, b, 0))
            for x, y in star_positions():
                painter.setBrush(QColor(236, 242, 255, 90))
                painter.drawEllipse(QPointF(x * w, 6 + y * h), 0.9, 0.9)
            for dx, dy, size, alpha, glow in moon_stars():        # white stars near the moon (v1.1.0)
                point = QPointF(moon.x() + dx, moon.y() + dy)
                if not (2.0 < point.y() < 6 + 0.24 * h and 2.0 < point.x() < w - 2.0):   # sky band only
                    continue
                if glow:
                    shine = QRadialGradient(point, 5.0)
                    shine.setColorAt(0.0, QColor(255, 255, 255, 70))
                    shine.setColorAt(1.0, QColor(255, 255, 255, 0))
                    painter.setBrush(shine)
                    painter.drawEllipse(point, 5.0, 5.0)
                painter.setBrush(QColor(255, 255, 255, alpha))
                painter.drawEllipse(point, size, size)
        painter.end()
        self.paint_ms.append((time.perf_counter() - started) * 1000.0)
        if len(self.paint_ms) > 400:
            del self.paint_ms[:200]


class _Installer(QObject):
    """Adds a SkyWash to every main window and dialog when it first shows."""

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and obj.inherits("QMainWindow") and obj.findChild(SkyWash, "solaraSkyWash") is None \
                and not obj.property("solaraNoSky"):
            SkyWash(obj)
        return False


_INSTALLER: _Installer | None = None


def install_skywash(app) -> None:
    global _INSTALLER
    if _INSTALLER is None:
        _INSTALLER = _Installer(app)
        app.installEventFilter(_INSTALLER)
