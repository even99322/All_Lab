"""View cube for the 3D window (v1.0.11): a small cube that turns with the camera.

* faces 上 下 前 後 左 右; a ring around the base marked 北 東 南 西 (前 = 南, as on a map seen from the south)
* click a face -> look straight at it; an edge -> the 45 degree view between two faces; a corner -> the
  isometric view of that corner (26 views); the region under the mouse is highlighted
* drag the cube -> orbit; drag the ring -> turn around the vertical only; click a ring letter -> look from
  that side at the current height
* the camera moves to a clicked view smoothly (about a quarter of a second)

Angles are the 3D renderers' own: azimuth (camera X rotation) 0 = front, +90 = left, -90 = right, 180 =
behind; elevation (camera Y rotation) 0 = level, 90 = straight down. The renderers allow elevation 0-90,
so the views from below are clamped to level.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

# face: (normal, right, up, label) — right / up as seen from outside, so the label reads correctly
FACES = {
    "top": ((0, 1, 0), (1, 0, 0), (0, 0, -1), "上"),
    "bottom": ((0, -1, 0), (1, 0, 0), (0, 0, 1), "下"),
    "front": ((0, 0, 1), (1, 0, 0), (0, 1, 0), "前"),
    "back": ((0, 0, -1), (-1, 0, 0), (0, 1, 0), "後"),
    "right": ((1, 0, 0), (0, 0, -1), (0, 1, 0), "右"),
    "left": ((-1, 0, 0), (0, 0, 1), (0, 1, 0), "左"),
}
COMPASS = (("南", (0, 0, 1)), ("東", (1, 0, 0)), ("北", (0, 0, -1)), ("西", (-1, 0, 0)))
ENGLISH = {"上": "Top", "下": "Bottom", "前": "Front", "後": "Back", "左": "Left", "右": "Right",
           "北": "N", "東": "E", "南": "S", "西": "W"}
EDGE = 0.22                 # share of a face (each side) that counts as its edge / corner
RING_RADIUS = 1.02
RING_WIDTH = 0.20
MIN_ELEVATION, MAX_ELEVATION = 0.0, 90.0


def _text(label: str) -> str:
    """The Chinese label in Chinese, English words otherwise."""
    try:
        from app.localization.manager import get_localization_manager

        if str(get_localization_manager().language).lower().startswith("zh"):
            return label
    except Exception:
        return label
    return ENGLISH.get(label, label)


def _transform(function, quad):
    """QTransform.squareToQuad / quadToSquare: PySide returns the transform (or (ok, transform))."""
    result = function(quad)
    if isinstance(result, tuple):
        ok, result = result
        return result if ok else None
    return result


def view_direction(azimuth: float, elevation: float) -> np.ndarray:
    """Unit vector from the scene centre towards the camera."""
    a, e = math.radians(azimuth), math.radians(elevation)
    return np.array([-math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])


def angles_for(direction) -> tuple[float, float]:
    """(azimuth, elevation) of a camera looking at the centre from ``direction``."""
    x, y, z = (float(v) for v in direction)
    length = math.sqrt(x * x + y * y + z * z) or 1.0
    elevation = math.degrees(math.asin(max(-1.0, min(1.0, y / length))))
    azimuth = 0.0 if abs(x) < 1e-9 and abs(z) < 1e-9 else math.degrees(math.atan2(-x, z))
    return azimuth, max(MIN_ELEVATION, min(MAX_ELEVATION, elevation))


def _basis(azimuth: float, elevation: float):
    d = view_direction(azimuth, elevation)
    a = math.radians(azimuth)
    right = np.array([math.cos(a), 0.0, math.sin(a)])
    up = np.cross(d, right)
    return d, right, up


class ViewCube(QWidget):
    """Emits ``view_requested(azimuth, elevation)`` for a clicked view (the caller animates the camera via
    ``animate_to``) and ``orbit(d_azimuth, d_elevation)`` while dragged."""

    view_requested = Signal(float, float)
    orbit = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("viewCube")
        self.setMouseTracking(True)
        self.setFixedSize(176, 176)
        self.azimuth, self.elevation = 35.0, 25.0
        self._hover = None
        self._press = None
        self._dragging = False
        self._drag_ring = False
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(260)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._on_animation)
        self._from = self._to = (35.0, 25.0)
        self.apply_angles = None            # callable(azimuth, elevation) that moves the real camera

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(150, 150)

    # -- camera ------------------------------------------------------------------------------------
    def set_angles(self, azimuth: float, elevation: float) -> None:
        """Follow the real camera (called while it moves). Not while the cube itself is being dragged or turning:
        a camera that reports its angles late would pull the cube back (2026-12-06)."""
        if self._animation.state() == QVariantAnimation.State.Running or self._dragging:
            return
        if abs(azimuth - self.azimuth) > 1e-3 or abs(elevation - self.elevation) > 1e-3:
            self.azimuth, self.elevation = float(azimuth), float(elevation)
            self.update()

    def animate_to(self, azimuth: float, elevation: float) -> None:
        start_a = self.azimuth
        delta = (azimuth - start_a + 180.0) % 360.0 - 180.0          # the short way round
        self._from, self._to = (start_a, self.elevation), (start_a + delta, elevation)
        self._animation.stop()
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.start()

    def _on_animation(self, t) -> None:
        t = float(t)
        a = self._from[0] + (self._to[0] - self._from[0]) * t
        e = self._from[1] + (self._to[1] - self._from[1]) * t
        self.azimuth, self.elevation = ((a + 180.0) % 360.0) - 180.0, e
        if callable(self.apply_angles):
            self.apply_angles(self.azimuth, self.elevation)
        self.update()

    # -- geometry ----------------------------------------------------------------------------------
    def _scale(self) -> tuple[QPointF, float]:
        side = min(self.width(), self.height())
        return QPointF(self.width() / 2.0, self.height() / 2.0 - side * 0.04), side / (2.0 * (RING_RADIUS + RING_WIDTH) + 0.15)

    def _project(self, point, basis) -> QPointF:
        _d, right, up = basis
        centre, scale = self._scale()
        p = np.asarray(point, dtype=float)
        return QPointF(centre.x() + float(p @ right) * scale, centre.y() - float(p @ up) * scale)

    def _face_point(self, name: str, u: float, v: float):
        normal, right, up, _ = FACES[name]
        return 0.5 * np.array(normal) + (u - 0.5) * np.array(right) + (0.5 - v) * np.array(up)

    def _visible_faces(self, basis):
        d = basis[0]
        return [name for name, (normal, *_rest) in FACES.items() if float(np.dot(normal, d)) > 1e-3]

    def _region_at(self, pos: QPointF):
        """('face' | 'edge' | 'corner', direction) under the mouse, or ('ring', compass vector / None)."""
        basis = _basis(self.azimuth, self.elevation)
        for name in self._visible_faces(basis):
            quad = QPolygonF([self._project(self._face_point(name, u, v), basis)
                              for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))])
            if not quad.containsPoint(pos, Qt.FillRule.OddEvenFill):
                continue
            inverse = _transform(QTransform.quadToSquare, quad)
            if inverse is None:
                continue
            u, v = inverse.map(pos).x(), inverse.map(pos).y()
            normal, right, up, _ = FACES[name]
            direction = np.array(normal, dtype=float)
            parts = 1
            if u < EDGE:
                direction -= right; parts += 1
            elif u > 1 - EDGE:
                direction += right; parts += 1
            if v < EDGE:
                direction += up; parts += 1
            elif v > 1 - EDGE:
                direction -= up; parts += 1
            kind = ("face", "edge", "corner")[parts - 1]
            return kind, tuple(direction), (name, u, v)
        ring = self._ring_hit(pos, basis)
        if ring is not None:
            return ring
        return None

    def _ring_points(self, radius: float, basis, steps: int = 96):
        return [self._project((radius * math.cos(t), -0.5, radius * math.sin(t)), basis)
                for t in np.linspace(0, 2 * math.pi, steps, endpoint=False)]

    def _ring_hit(self, pos: QPointF, basis):
        outer = QPolygonF(self._ring_points(RING_RADIUS + RING_WIDTH / 2, basis))
        inner = QPolygonF(self._ring_points(RING_RADIUS - RING_WIDTH / 2, basis))
        if not outer.containsPoint(pos, Qt.FillRule.OddEvenFill) or inner.containsPoint(pos, Qt.FillRule.OddEvenFill):
            return None
        for _label, vector in COMPASS:
            spot = self._project(np.array(vector, dtype=float) * RING_RADIUS + np.array([0, -0.5, 0]), basis)
            if math.hypot(spot.x() - pos.x(), spot.y() - pos.y()) < 12:
                return "ring", vector, None
        return "ring", None, None

    # -- painting ----------------------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        from app.theme import current_theme_colors

        colors = current_theme_colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        basis = _basis(self.azimuth, self.elevation)
        d = basis[0]
        text = QColor(colors.text)
        border = QColor(colors.border)
        accent = QColor(colors.accent)
        dark = QColor(colors.window).lightness() < 128
        # ring (drawn first: the cube stands on it)
        outer = self._ring_points(RING_RADIUS + RING_WIDTH / 2, basis)
        inner = self._ring_points(RING_RADIUS - RING_WIDTH / 2, basis)
        ring = QPainterPath()
        ring.addPolygon(QPolygonF(outer + outer[:1]))
        ring.addPolygon(QPolygonF(inner + inner[:1]))
        ring.setFillRule(Qt.FillRule.OddEvenFill)
        ring_fill = QColor(colors.control if not dark else colors.alternate)
        ring_fill.setAlpha(220)
        hovered_ring = self._hover is not None and self._hover[0] == "ring"
        painter.fillPath(ring, QColor(accent.red(), accent.green(), accent.blue(), 70) if hovered_ring else ring_fill)
        painter.strokePath(ring, QPen(border, 1.0))
        font = QFont(self.font())
        font.setPixelSize(max(9, int(self._scale()[1] * 0.26)))
        font.setBold(True)
        painter.setFont(font)
        for label, vector in COMPASS:
            spot = self._project(np.array(vector, dtype=float) * RING_RADIUS + np.array([0, -0.5, 0]), basis)
            facing = float(np.dot(vector, [d[0], 0.0, d[2]]))
            colour = QColor(text)
            colour.setAlphaF(0.55 + 0.45 * max(0.0, facing))
            hot = hovered_ring and self._hover[1] is not None and tuple(self._hover[1]) == tuple(vector)
            painter.setPen(accent if hot else colour)
            painter.drawText(QRectF(spot.x() - 12, spot.y() - 10, 24, 20), Qt.AlignmentFlag.AlignCenter, _text(label))
        # cube faces
        light = np.array([-0.35, 0.8, 0.5])
        light /= np.linalg.norm(light)
        base = QColor(colors.panel)
        for name in sorted(self._visible_faces(basis), key=lambda n: float(np.dot(FACES[n][0], d))):
            normal, right, up, label = FACES[name]
            corners = [self._project(self._face_point(name, u, v), basis) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
            quad = QPolygonF(corners)
            path = QPainterPath()
            path.addPolygon(quad)
            path.closeSubpath()
            shade = 0.80 + 0.20 * max(0.0, float(np.dot(normal, light)))
            fill = QColor.fromHsvF(base.hsvHueF() if base.hsvHueF() >= 0 else 0.0, base.hsvSaturationF(),
                                   min(1.0, base.valueF() * shade) if not dark else min(1.0, 0.25 + 0.35 * shade))
            painter.fillPath(path, fill)
            self._paint_hover(painter, name, corners, accent)
            painter.strokePath(path, QPen(border, 1.1))
            transform = _transform(QTransform.squareToQuad, quad)
            if transform is not None:
                painter.save()
                painter.setTransform(transform, True)
                label_font = QFont(self.font())
                label_font.setPixelSize(40 if _text(label) == label else 24)
                label_font.setBold(True)
                painter.setFont(label_font)
                painter.scale(1 / 100.0, 1 / 100.0)
                painter.setPen(text)
                painter.drawText(QRectF(0, 0, 100, 100), Qt.AlignmentFlag.AlignCenter, _text(label))
                painter.restore()
        painter.end()

    def _paint_hover(self, painter: QPainter, name: str, corners, accent: QColor) -> None:
        hover = self._hover
        if hover is None or hover[0] == "ring" or hover[2] is None:
            return
        face, u, v = hover[2]
        if face != name:
            return
        def band(value):
            return (0.0, EDGE) if value < EDGE else (1 - EDGE, 1.0) if value > 1 - EDGE else (EDGE, 1 - EDGE)
        (u0, u1), (v0, v1) = band(u), band(v)
        transform = _transform(QTransform.squareToQuad, QPolygonF(corners))
        if transform is None:
            return
        cell = transform.map(QPolygonF([QPointF(u0, v0), QPointF(u1, v0), QPointF(u1, v1), QPointF(u0, v1)]))
        path = QPainterPath()
        path.addPolygon(cell)
        path.closeSubpath()
        painter.fillPath(path, QColor(accent.red(), accent.green(), accent.blue(), 110))

    # -- mouse -------------------------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()
            self._dragging = False
            hit = self._region_at(event.position())
            self._drag_ring = hit is not None and hit[0] == "ring"
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position()
        if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            dx, dy = pos.x() - self._press.x(), pos.y() - self._press.y()
            if not self._dragging and math.hypot(dx, dy) > 3:
                self._dragging = True
                self._animation.stop()
            if self._dragging:
                self._press = pos
                self.orbit.emit(dx * 1.2, 0.0 if self._drag_ring else dy * 1.2)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        hover = self._region_at(pos)
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover is not None else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        dragged, self._press = self._dragging, None
        self._dragging = False
        self.unsetCursor()
        if dragged:
            return
        hit = self._region_at(event.position())
        if hit is None:
            return
        if hit[0] == "ring":
            if hit[1] is None:
                return
            azimuth, _ = angles_for(hit[1])
            self.view_requested.emit(azimuth, self.elevation)
            return
        azimuth, elevation = angles_for(hit[1])
        if abs(hit[1][0]) < 1e-9 and abs(hit[1][2]) < 1e-9:
            azimuth = 0.0                                   # straight down: front at the bottom
        self.view_requested.emit(azimuth, elevation)

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        if self._hover is not None:
            self._hover = None
            self.update()
