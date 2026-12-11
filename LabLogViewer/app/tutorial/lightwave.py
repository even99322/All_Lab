"""The light wave that points at the next thing to click (v1.1.0 beginner tutorial).

Particles in concentric rings spread out from the target and fade, one ring about every 1.2 s; the target's
outline breathes; the rest of the window is dimmed (about 55 %). Only the target takes clicks.

The light is its own transparent window laid over the target's window (clicks pass through it; a filter keeps the
clicks outside the target from reaching the window). Drawn this way the window under it is never painted again for
the animation — the system composes the two — which keeps the tutorial light (about 5 ms a frame instead of about 20
on a Retina screen with Solara). While another window of the program is in front (a dialog the step opened) the light
steps aside. With the system's "reduce motion" on, no rings spread — only the dimming and a steady outline.
"""

from __future__ import annotations

import math
import time

import numpy as np

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QWidget

DIM = 140                      # alpha of the dimming (≈ 55 %)
RING_EVERY = 1.2               # s between two rings
RING_LIFE = 2.6                # s a ring lives
RING_REACH = 150               # px a ring travels beyond the target
DOTS = 120                     # particles per ring (2026-12-06: denser)
TRAIL = ((0.0, 1.0, 1.0), (-9.0, 0.55, 0.75), (-18.0, 0.28, 0.55))   # rows of a ring: (offset px, alpha, size)
PAD = 5                        # px between the target and its outline


def light_colour() -> QColor:
    """The colour of the light: Solara's light source (warm by day, cold white by moonlight), else the accent."""
    try:
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        if manager is not None and manager.solara_on:
            from app.solara.engine import engine

            r, g, b = engine().state.light[:3]
            colour = QColor(int(r), int(g), int(b))
            if colour.lightness() < 150:                    # keep it a light against the dimming
                colour = colour.lighter(160)
            return colour
        if manager is not None:
            return QColor(manager.colors.accent)
    except Exception:  # noqa: BLE001 - no theme (tests, command line)
        pass
    return QColor("#7DB7FF")


def _reduce_motion() -> bool:
    try:
        from app.solara.motion import reduce_motion

        return reduce_motion()
    except Exception:  # noqa: BLE001
        return False


class LightWave(QWidget):
    """Lies over its window; dims it, leaves a hole over ``target`` and sends light waves out of it."""

    BLOCKED = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
               QEvent.Type.Wheel, QEvent.Type.ContextMenu)

    def __init__(self, window: QWidget):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName("tutorialLightWave")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._window = window
        self._target: QWidget | None = None
        self._hole = QRect()
        self._start = time.monotonic()
        self.still = _reduce_motion()
        self.colour = light_colour()
        self.companions: list = []                     # windows of the tutorial itself (the card): never "another"
        self._sprites: dict = {}                       # the dot pictures, by size and colour
        self._last_bands = QRegion()
        self._stopped = False
        self.paused = False                            # the steps are being played in another process
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        window.installEventFilter(self)
        QApplication.instance().installEventFilter(self)          # clicks outside the target are kept away
        self._keep_above(window)
        self._follow()
        self.show()
        self._timer.start()

    def _keep_above(self, window: QWidget) -> None:
        """Windows: let ``window`` own the light, so the system keeps the light above it.

        A parentless tool window floats above the program's windows on macOS, but on Windows it is an ordinary
        window: as soon as the window under it is raised or clicked (every step raises it) it covers the light —
        the tutorial then showed its card with no dimming and no particle rings. An owned window always stays
        above its owner (the card is owned by the home window the same way)."""
        import sys

        if sys.platform != "win32":
            return
        try:
            self.winId()                                          # the native window, before it is shown
            own, owner = self.windowHandle(), window.window().windowHandle()
            if own is not None and owner is not None:
                own.setTransientParent(owner)
        except RuntimeError:
            pass

    # -- target ----------------------------------------------------------------------------------------
    def point_at(self, target: QWidget | None) -> None:
        self._target = target
        self._start = time.monotonic()
        self.colour = light_colour()
        self._update_hole()
        self.update()

    def hole(self) -> QRect:
        return QRect(self._hole)

    def blocks(self, global_pos) -> bool:
        """Would a click at ``global_pos`` (on the light's window) be kept away?"""
        local = self._window.mapFromGlobal(global_pos)
        return self.isVisible() and self._window.rect().contains(local) and not self._hole.contains(local)

    def _update_hole(self) -> None:
        hole = QRect()
        target = self._target
        try:
            if target is not None and target.isVisible():
                shown = target.visibleRegion().boundingRect()      # only the part not scrolled or clipped away
                if shown.isEmpty():
                    shown = target.rect()
                top_left = target.mapTo(self._window, shown.topLeft())
                hole = QRect(top_left, shown.size()).intersected(self._window.rect())
        except RuntimeError:                                # the target was deleted
            self._target = None
        if hole != self._hole:
            self._hole = hole
            self.update()

    def _follow(self) -> None:
        """Lie exactly over the window's content (it may be moved or resized)."""
        try:
            area = QRect(self._window.mapToGlobal(QPoint(0, 0)), self._window.size())
        except RuntimeError:
            return
        if self.geometry() != area:
            self.setGeometry(area)

    def _wanted(self) -> bool:
        """Shown while its window is shown and no other window of the program is in front of it."""
        if self.paused:
            return False
        try:
            if not self._window.isVisible() or self._window.isMinimized():
                return False
        except RuntimeError:
            return False
        active = QApplication.activeWindow()
        return active is None or active is self._window or active is self or active in self.companions

    def _tick(self) -> None:
        if self._stopped:
            return
        wanted = self._wanted()
        if wanted != self.isVisible():
            self.setVisible(wanted)
            for companion in self.companions:
                try:
                    companion.raise_()
                except RuntimeError:
                    pass
        if not wanted:
            return
        self._follow()
        self._update_hole()                       # repaints everything only when the target moved
        if self.still or self._hole.isEmpty():
            return
        # only the bands the rings are in now and were in a frame ago (and the breathing outline)
        bands = self._ring_bands()
        region = bands.united(self._last_bands)
        outline = self._hole.adjusted(-PAD - 3, -PAD - 3, PAD + 3, PAD + 3)
        region = region.united(QRegion(outline).subtracted(QRegion(self._hole.adjusted(-PAD + 3, -PAD + 3,
                                                                                       PAD - 3, PAD - 3))))
        self._last_bands = bands
        # one rectangle: a transparent window flushes a single rectangle faster than many bands (macOS)
        self.update(region.boundingRect().intersected(self.rect()))

    def _ring_bands(self) -> QRegion:
        """Where the rings' dots are this frame: for each ring a frame-shaped band (wider at the rounded corners)."""
        hole = QRectF(self._hole)
        now = time.monotonic() - self._start
        base_x = hole.width() / 2 + PAD
        base_y = hole.height() / 2 + PAD
        centre = hole.center()
        region = QRegion()
        first = math.floor((now - RING_LIFE) / RING_EVERY) + 1
        for k in range(max(first, 0), math.floor(now / RING_EVERY) + 1):
            age = (now - k * RING_EVERY) / RING_LIFE
            if not 0.0 <= age < 1.0:
                continue
            head = RING_REACH * (1 - (1 - age) ** 2)
            ahead = RING_REACH * (1 - (1 - min(1.0, age + 0.05)) ** 2)         # where it will be next frame
            out_x, out_y = base_x + ahead + 6, base_y + ahead + 6
            inner = min(base_x + head, base_y + head) * 0.19 + 30          # the corners curve inwards
            outer = QRect(int(centre.x() - out_x), int(centre.y() - out_y), int(2 * out_x) + 1, int(2 * out_y) + 1)
            core = outer.adjusted(int(inner), int(inner), -int(inner), -int(inner))
            band = QRegion(outer)
            if core.width() > 0 and core.height() > 0:
                band = band.subtracted(QRegion(core))
            region = region.united(band)
        return region

    def eventFilter(self, watched, event):  # noqa: N802 - Qt API spelling
        kind = event.type()
        if watched is self._window and kind in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
            self._follow()
            self._update_hole()
            return False
        if kind in self.BLOCKED and isinstance(watched, QWidget) and not self._stopped:
            try:
                inside = watched.window() is self._window
            except RuntimeError:
                return False
            if inside:
                position = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else \
                    event.globalPos()
                if self.blocks(position):
                    return True                       # only the glowing target takes clicks
        return False

    def stop(self) -> None:
        self._stopped = True
        self._timer.stop()
        for owner in (self._window, QApplication.instance()):
            try:
                owner.removeEventFilter(self)
            except RuntimeError:
                pass
        self.hide()
        self.deleteLater()

    # -- painting --------------------------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt API spelling
        painter = QPainter(self)
        # the dimming: a plain fill of what is being painted, the target left clear
        painter.setClipRegion(event.region().subtracted(QRegion(self._hole)))
        for rect in event.region():
            painter.fillRect(rect, QColor(0, 0, 0, DIM))
        painter.setClipping(False)
        hole = QRectF(self._hole)
        if hole.isEmpty():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic() - self._start
        colour = QColor(self.colour)
        # the outline breathes (a 2 s breath); still with reduce motion
        breath = 1.0 if self.still else 0.55 + 0.45 * (0.5 + 0.5 * math.sin(now * math.pi))
        colour.setAlphaF(0.95 * breath)
        painter.setPen(QPen(colour, 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(hole.adjusted(-PAD, -PAD, PAD, PAD), 8, 8)
        if self.still:
            return
        # rings of particles: they start at the outline and spread out, fading. Each dot is a small picture drawn
        # once (per size and colour) and stamped at its place: far cheaper than drawing round points each frame.
        centre = hole.center()
        base_x = hole.width() / 2 + PAD
        base_y = hole.height() / 2 + PAD
        outline = hole.adjusted(-PAD, -PAD, PAD, PAD)
        ratio = self.devicePixelRatioF()
        first = math.floor((now - RING_LIFE) / RING_EVERY) + 1
        for k in range(max(first, 0), math.floor(now / RING_EVERY) + 1):
            age = (now - k * RING_EVERY) / RING_LIFE
            if not 0.0 <= age < 1.0:
                continue
            head = RING_REACH * (1 - (1 - age) ** 2)        # fast at first, slowing down
            fade = (1 - age) ** 1.6
            for row, (offset, row_alpha, row_size) in enumerate(TRAIL):     # a ring and its fainter trail
                grow = max(0.0, head + offset)
                radius = 3.0 * (1 - 0.45 * age) * row_size
                sprite = self._dot(radius, ratio)
                half = sprite.width() / ratio / 2
                painter.setOpacity(0.9 * fade * row_alpha)
                ux, uy = _directions(0.35 * k + row * math.pi / DOTS)
                # a rounded rectangle grown outwards (superellipse), so wide targets get a wide wave
                xs = centre.x() + (base_x + grow) * ux
                ys = centre.y() + (base_y + grow) * uy
                keep = ~((xs >= outline.left()) & (xs <= outline.right())
                         & (ys >= outline.top()) & (ys <= outline.bottom()))
                for x, y in zip((xs[keep] - half).tolist(), (ys[keep] - half).tolist()):
                    painter.drawPixmap(QPointF(x, y), sprite)
        painter.setOpacity(1.0)

    def _dot(self, radius: float, ratio: float) -> QPixmap:
        key = (round(radius * 2) / 2, self.colour.rgba(), ratio)       # half-pixel steps
        sprite = self._sprites.get(key)
        if sprite is None:
            size = max(2, math.ceil(2 * key[0] * ratio) + 2)
            sprite = QPixmap(size, size)
            sprite.fill(Qt.GlobalColor.transparent)
            dot = QPainter(sprite)
            dot.setRenderHint(QPainter.RenderHint.Antialiasing)
            dot.setPen(Qt.PenStyle.NoPen)
            dot.setBrush(self.colour)
            dot.drawEllipse(QRectF(1, 1, size - 2, size - 2))
            dot.end()
            sprite.setDevicePixelRatio(ratio)
            if len(self._sprites) > 64:
                self._sprites.clear()
            self._sprites[key] = sprite
        return sprite


_DIRECTIONS: dict = {}


def _directions(spin: float):
    """Unit superellipse directions of the ring's dots (cached by the spin, which repeats)."""
    key = round(spin % (2 * math.pi), 4)
    found = _DIRECTIONS.get(key)
    if found is None:
        angles = key + 2 * np.pi * np.arange(DOTS) / DOTS
        cx, sy = np.cos(angles), np.sin(angles)
        found = (np.sign(cx) * np.abs(cx) ** 0.6, np.sign(sy) * np.abs(sy) ** 0.6)
        if len(_DIRECTIONS) > 512:
            _DIRECTIONS.clear()
        _DIRECTIONS[key] = found
    return found
