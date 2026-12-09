"""v1.0.11 surface overlays: contour lines, X / Y cut lines and the traced dip / peak.

Everything is drawn into the surface texture (and the bottom-projection texture), which spans the
whole surface, so the marks sit exactly on the data whatever the mesh resolution. The texture is
upsampled first so lines stay thin and smooth. Positions are in data units and mapped by value,
so uneven or descending axes are handled.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

TEXTURE_TARGET = 1024          # the shorter texture side is upsampled to about this many pixels
TEXTURE_LIMIT = 2048           # ... and no side exceeds this
CONTOUR_MAX = 50
CUT_RGB = (255, 196, 0)        # amber: readable on blue, white and red
RIDGE_RGB = (20, 220, 120)     # green


def upsample(values: np.ndarray) -> np.ndarray:
    """Bilinear upsampling of a (rows, columns) grid; NaN stays NaN where any neighbour is NaN."""
    values = np.asarray(values, dtype=np.float64)
    rows, columns = values.shape
    if rows < 2 or columns < 2:
        return values
    factor = max(1.0, TEXTURE_TARGET / min(rows, columns))
    out_rows = int(min(TEXTURE_LIMIT, max(rows, round(rows * factor))))
    out_columns = int(min(TEXTURE_LIMIT, max(columns, round(columns * factor))))
    r = np.linspace(0, rows - 1, out_rows)
    c = np.linspace(0, columns - 1, out_columns)
    r0 = np.clip(np.floor(r).astype(int), 0, rows - 2)
    c0 = np.clip(np.floor(c).astype(int), 0, columns - 2)
    fr = (r - r0)[:, None]
    fc = (c - c0)[None, :]
    a = values[r0][:, c0]
    b = values[r0][:, c0 + 1]
    d = values[r0 + 1][:, c0]
    e = values[r0 + 1][:, c0 + 1]
    return (a * (1 - fr) * (1 - fc) + b * (1 - fr) * fc + d * fr * (1 - fc) + e * fr * fc)


def contour_levels(limits: tuple[float, float], count: int) -> np.ndarray:
    low, high = (float(value) for value in limits)
    count = max(0, min(int(count), CONTOUR_MAX))
    if count == 0 or not high > low:
        return np.zeros(0)
    return np.linspace(low, high, count + 2)[1:-1]


def contour_mask(values: np.ndarray, levels: np.ndarray) -> np.ndarray:
    """Pixels where the value crosses a level between neighbours (one pixel wide)."""
    if levels.size == 0:
        return np.zeros(values.shape, bool)
    finite = np.isfinite(values)
    band = np.digitize(np.where(finite, values, -np.inf), levels)
    mask = np.zeros(values.shape, bool)
    mask[:, 1:] |= (band[:, 1:] != band[:, :-1]) & finite[:, 1:] & finite[:, :-1]
    mask[1:, :] |= (band[1:, :] != band[:-1, :]) & finite[1:, :] & finite[:-1, :]
    return mask


def apply_contours(rgba: np.ndarray, values: np.ndarray, levels: np.ndarray, dark: bool) -> np.ndarray:
    mask = contour_mask(values, levels)
    if not mask.any():
        return rgba
    out = rgba.copy()
    line = np.array((235, 235, 235) if dark else (25, 25, 25), dtype=np.float64)
    blend = 0.75
    out[mask, :3] = np.round(out[mask, :3] * (1 - blend) + line * blend).astype(np.uint8)
    return out


def ridge_points(z: np.ndarray, x_values, y_values, mode: str) -> list[tuple[float, float]]:
    """(x, y) of each trace's minimum ("min") or maximum ("max") along X; traces with no data are skipped."""
    if mode not in ("min", "max"):
        return []
    z = np.asarray(z, dtype=np.float64)
    x_values = np.asarray(x_values, dtype=np.float64)
    y_values = np.asarray(y_values, dtype=np.float64)
    points = []
    for row in range(z.shape[0]):
        trace = z[row]
        finite = np.isfinite(trace)
        if not finite.any():
            continue
        filled = np.where(finite, trace, np.inf if mode == "min" else -np.inf)
        column = int(np.argmin(filled) if mode == "min" else np.argmax(filled))
        points.append((float(x_values[column]), float(y_values[row])))
    return points


def _fraction(value: float, axis) -> float:
    axis = np.asarray(axis, dtype=np.float64)
    first, last = float(axis[0]), float(axis[-1])
    if last == first:
        return 0.0
    return min(1.0, max(0.0, (float(value) - first) / (last - first)))


def draw_marks(image: QImage, x_axis, y_axis, *, cut_x=None, cut_y=None, ridge=()) -> QImage:
    """Cut lines (amber) and the traced dip / peak (green) drawn onto the texture; returns a copy."""
    if cut_x is None and cut_y is None and not ridge:
        return image
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = image.width(), image.height()
    thickness = max(2.0, min(width, height) / 220.0)

    def point(x, y):
        return QPointF(_fraction(x, x_axis) * (width - 1), _fraction(y, y_axis) * (height - 1))

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(*CUT_RGB), thickness)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    if cut_x is not None:
        x = _fraction(cut_x, x_axis) * (width - 1)
        painter.drawLine(QPointF(x, 0), QPointF(x, height - 1))
    if cut_y is not None:
        y = _fraction(cut_y, y_axis) * (height - 1)
        painter.drawLine(QPointF(0, y), QPointF(width - 1, y))
    if ridge:
        pen = QPen(QColor(*RIDGE_RGB), thickness * 1.2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        points = [point(x, y) for x, y in ridge]
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)
        painter.setBrush(QColor(*RIDGE_RGB))
        for p in points if len(points) < 200 else ():
            painter.drawEllipse(p, thickness, thickness)
    painter.end()
    return image


def curtain(values: np.ndarray, floor: float) -> np.ndarray:
    """A 2-column strip from the floor up to a cut curve: a vertical wall under the curve."""
    values = np.asarray(values, dtype=np.float32)
    return np.column_stack([np.full(values.shape, np.float32(floor)), values])
