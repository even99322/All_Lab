"""G3 continuous corners — Oryvelqa's control rule (spec v0.6 section 5).

1.0.36：從讀檔程式（LabLogViewer/main/app/solara/geometry.py）複製，改成 PyQt6。

One corner is a degree-7 Bézier with the normalised control points

    (0,0) (0.22,0) (0.48,0) (0.76,0) (1,0.24) (1,0.52) (1,0.78) (1,1)

The first four points lie on the incoming straight edge and the last four on the
outgoing one, so at both joins the tangent continues and the curvature and its
change along the arc are zero. The curve is scaled by the corner scale and
mirrored to all four corners.

Corner scale: buttons min(13, 0.42 w, 0.42 h); other controls min(10, 0.42 w, 0.42 h).
"""

from __future__ import annotations

from functools import lru_cache
from math import comb

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QPainterPath

CONTROL = ((0.0, 0.0), (0.22, 0.0), (0.48, 0.0), (0.76, 0.0), (1.0, 0.24), (1.0, 0.52), (1.0, 0.78), (1.0, 1.0))
SAMPLES = 24


def bezier(t: float) -> tuple[float, float]:
    n = len(CONTROL) - 1
    x = y = 0.0
    for i, (px, py) in enumerate(CONTROL):
        b = comb(n, i) * (t ** i) * ((1 - t) ** (n - i))
        x += b * px
        y += b * py
    return x, y


def derivative(t: float, order: int = 1) -> tuple[float, float]:
    """Derivative of the corner curve (for tests: tangent and curvature at the joins)."""
    points = list(CONTROL)
    n = len(points) - 1
    factor = 1.0
    for k in range(order):
        points = [((points[i + 1][0] - points[i][0]), (points[i + 1][1] - points[i][1])) for i in range(len(points) - 1)]
        factor *= (n - k)
    m = len(points) - 1
    x = y = 0.0
    for i, (px, py) in enumerate(points):
        b = comb(m, i) * (t ** i) * ((1 - t) ** (m - i))
        x += b * px
        y += b * py
    return x * factor, y * factor


@lru_cache(maxsize=1)
def unit_corner() -> tuple[tuple[float, float], ...]:
    return tuple(bezier(i / SAMPLES) for i in range(SAMPLES + 1))


def button_radius(width: float, height: float) -> float:
    return min(13.0, 0.42 * width, 0.42 * height)


def control_radius(width: float, height: float) -> float:
    return min(10.0, 0.42 * width, 0.42 * height)


@lru_cache(maxsize=1024)
def _path_points(width: float, height: float, scale: float) -> tuple[tuple[float, float], ...]:
    e = min(scale, width / 2.0, height / 2.0)
    corner = unit_corner()
    pts: list[tuple[float, float]] = []
    for cx, cy in corner:                                   # top-right
        pts.append((width - e + cx * e, cy * e))
    for cx, cy in corner:                                   # bottom-right
        pts.append((width - cy * e, height - e + cx * e))
    for cx, cy in corner:                                   # bottom-left
        pts.append((e - cx * e, height - cy * e))
    for cx, cy in corner:                                   # top-left
        pts.append((cy * e, e - cx * e))
    return tuple(pts)


@lru_cache(maxsize=2048)
def _origin_path(width: float, height: float, scale: float) -> QPainterPath:
    path = QPainterPath()
    pts = _path_points(width, height, scale)
    path.moveTo(QPointF(pts[0][0], pts[0][1]))
    for x, y in pts[1:]:
        path.lineTo(QPointF(x, y))
    path.closeSubpath()
    return path


def g3_path(rect: QRectF, scale: float) -> QPainterPath:
    """Rounded rectangle with G3 corners of the given corner scale (logical px).

    The outline of each size is built once and moved into place (v1.0.11: every frame, list and button
    asks for these; building ~100 points in Python each time cost ~0.2 ms per call)."""
    if rect.width() <= 0 or rect.height() <= 0:
        return QPainterPath()
    if scale <= 0.25:
        path = QPainterPath()
        path.addRect(rect)
        return path
    return _origin_path(round(rect.width(), 2), round(rect.height(), 2), round(scale, 2)).translated(rect.x(), rect.y())
