"""The recolour sweep (spec v0.6 section 8).

1.0.36：從讀檔程式（LabLogViewer/main/app/solara/transition.py）複製，改成 PyQt6。

1. Before the new colours are applied, each window's own old picture is put on a
   top layer, hiding the step-by-step restyling underneath.
2. Once applied, the new picture is taken and a soft bright band sweeps across
   along the light direction: behind it the new picture, ahead of it the old one.
   About 1.1 s, InOutSine.
3. Each frame only the area the band passes is repainted; the layer leaves a
   hole over the particle switch so it stays visible and usable.
"""

from __future__ import annotations

import math
import time

from PyQt6.QtCore import QElapsedTimer, QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPolygonF, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

DURATION_MS = 1100
BAND = 140.0                    # px width of the soft band


def _in_out_sine(t: float) -> float:
    return -(math.cos(math.pi * min(max(t, 0.0), 1.0)) - 1.0) / 2.0


class SweepLayer(QWidget):
    def __init__(self, window: QWidget, old_picture, direction: tuple[float, float], light_rgb):
        super().__init__(window)
        self.setObjectName("solaraSweep")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        # it always paints a whole picture: Qt then skips repainting the restyled widgets underneath (v1.0.11)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setGeometry(window.rect())
        self._old = old_picture
        self._new = None
        self._dir = direction
        self._light = light_rgb
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._last_band: QRect | None = None
        self.frame_ms: list[float] = []
        corners = [(0, 0), (self.width(), 0), (0, self.height()), (self.width(), self.height())]
        proj = [x * direction[0] + y * direction[1] for x, y in corners]
        self._lo, self._hi = min(proj) - BAND, max(proj) + BAND
        self._pos = self._lo
        holes = QRegion(self.rect())
        for switch in window.findChildren(QWidget, "solaraLightSwitch"):
            if switch.isVisible():
                holes = holes.subtracted(QRegion(QRect(switch.mapTo(window, switch.rect().topLeft()), switch.size())))
        self.setMask(holes)
        self.show()
        self.raise_()

    def start(self, new_picture) -> None:
        self._new = new_picture
        self._clock.start()
        self._timer.start()

    def _band_polygon(self, s: float, half: float) -> QPolygonF:
        """Strip of points whose projection on the direction lies in [s - half, s + half]."""
        dx, dy = self._dir
        px, py = -dy, dx                                  # along the band
        far = 4000.0
        return QPolygonF([QPointF(dx * (s - half) + px * far, dy * (s - half) + py * far),
                          QPointF(dx * (s + half) + px * far, dy * (s + half) + py * far),
                          QPointF(dx * (s + half) - px * far, dy * (s + half) - py * far),
                          QPointF(dx * (s - half) - px * far, dy * (s - half) - py * far)])

    def _behind_polygon(self, s: float) -> QPolygonF:
        return self._band_polygon((s + self._lo - 10) / 2, (s - self._lo + 10) / 2)

    def _tick(self) -> None:
        t = self._clock.elapsed() / DURATION_MS
        self._pos = self._lo + (self._hi - self._lo) * _in_out_sine(t)
        band = self._band_polygon(self._pos, BAND / 2 + 2).boundingRect().toAlignedRect().intersected(self.rect())
        dirty = band if self._last_band is None else band.united(self._last_band)
        self._last_band = band
        self.update(dirty)                                   # only where the band passes
        if t >= 1.0:
            self._timer.stop()
            self.hide()
            self.deleteLater()

    def paintEvent(self, event) -> None:  # noqa: N802
        started = time.perf_counter()
        painter = QPainter(self)
        painter.setClipRegion(event.region())
        painter.drawPixmap(0, 0, self._old)                 # ahead: the old look
        if self._new is not None:
            s = self._pos
            painter.save()
            painter.setClipRegion(event.region())
            behind = self._behind_polygon(s - BAND / 2)
            painter.setClipping(True)
            from PyQt6.QtGui import QPainterPath

            path = QPainterPath()
            path.addPolygon(behind)
            painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
            painter.drawPixmap(0, 0, self._new)             # behind: the new look
            painter.restore()
            steps = 8                                        # soft edge: the new picture fades in across the band
            for i in range(steps):
                a0 = s - BAND / 2 + BAND * i / steps
                strip = QPainterPath()
                strip.addPolygon(self._band_polygon(a0 + BAND / steps / 2, BAND / steps / 2 + 0.5))
                painter.save()
                painter.setClipRegion(event.region())
                painter.setClipPath(strip, Qt.ClipOperation.IntersectClip)
                painter.setOpacity(1.0 - (i + 0.5) / steps)
                painter.drawPixmap(0, 0, self._new)
                painter.restore()
            dx, dy = self._dir
            glow = QLinearGradient(QPointF(dx * (s - BAND / 2), dy * (s - BAND / 2)),
                                   QPointF(dx * (s + BAND / 2), dy * (s + BAND / 2)))
            r, g, b = self._light
            glow.setColorAt(0.0, QColor(int(r), int(g), int(b), 0))
            glow.setColorAt(0.5, QColor(int(r), int(g), int(b), 70))
            glow.setColorAt(1.0, QColor(int(r), int(g), int(b), 0))
            band = QPainterPath()
            band.addPolygon(self._band_polygon(s, BAND / 2))
            painter.fillPath(band, glow)
        painter.end()
        self.frame_ms.append((time.perf_counter() - started) * 1000.0)


_ACTIVE: list[SweepLayer] = []


def windows() -> list[QWidget]:
    app = QApplication.instance()
    if app is None:
        return []
    found = [w for w in app.topLevelWidgets() if w.isVisible() and not w.isMinimized() and w.width() > 0
             and w.inherits("QMainWindow")]
    active = app.activeWindow()
    found.sort(key=lambda w: w is not active)               # the window in use first
    return found


def begin_sweep(direction: tuple[float, float], light_rgb, reduce_motion: bool = False) -> list[SweepLayer]:
    layers = []
    for window in ([] if reduce_motion else windows()):
        try:
            for old in window.findChildren(SweepLayer):
                old.hide()
                old.deleteLater()
            picture = window.grab()
        except RuntimeError:
            continue
        layers.append(SweepLayer(window, picture, direction, light_rgb))
    _ACTIVE[:] = layers
    return layers


def finish_sweep(layers: list[SweepLayer]) -> None:
    """The new colours are in: take the new pictures and sweep them in."""
    for layer in layers:
        try:
            window = layer.parentWidget()
            layer.hide()                                     # take the new picture without the layer
            picture = window.grab()
            layer.show()
            layer.raise_()
            layer.start(picture)
        except RuntimeError:
            continue


def sweep(apply, direction: tuple[float, float], light_rgb, reduce_motion: bool = False) -> list[SweepLayer]:
    layers = begin_sweep(direction, light_rgb, reduce_motion)
    apply()
    finish_sweep(layers)
    return layers
