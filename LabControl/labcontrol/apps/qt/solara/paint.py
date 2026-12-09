"""Wells, raised surfaces and paper under the shared light (spec v0.6 sections 3 and 5).

1.0.36：從讀檔程式（LabLogViewer/main/app/solara/paint.py）複製，改成 PyQt6。

* Well (L-1): recess colour; about seven rounded inner-shadow layers offset along
  the shadow direction, thinner and fainter each, lying on the wall nearest the
  light; a soft band of light on the opposite wall.
* Raised: a tight contact shadow, then 8-28 outward, ever fainter layers shifted
  along the shadow (more layers for long shadows). Surface gradient: 10 % white
  toward the light (5 % under the moon), 2 % black away from it. A 1 px edge:
  light colour on the lit side, shadow colour on the far side.
* Paper (L3): about 14 soft layers outside the page only.

Shadow opacity = base x power x depth x STRENGTH x fade; raised surfaces x RAISE.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen

from .geometry import g3_path
from .light import L1, L2, L3, L_1, RAISE, LightState

stats = {"raised": 0, "well": 0, "paper": 0, "hits": 0, "misses": 0}

from collections import OrderedDict  # noqa: E402

from PyQt6.QtGui import QPixmap  # noqa: E402

_CACHE: OrderedDict = OrderedDict()
_CACHE_LIMIT = 900


def _q(value: float, step: float) -> float:
    return round(value / step) * step


def _light_key(state: LightState, density: str) -> tuple:
    """What a cached surface depends on, quantised so a still light always hits the cache."""
    return (_q(state.azimuth, 1.0), _q(state.elevation, 0.5), _q(state.power, 0.01), _q(state.fade, 0.01),
            _q(state.rim, 0.01), tuple(round(c) for c in state.light), tuple(round(c) for c in state.shadow),
            state.moon, density)


def _cached(painter: QPainter, rect: QRectF, margin: int, key: tuple, draw) -> None:
    """Draw ``draw(painter, local_rect)`` once into a pixmap per key; blit it afterwards."""
    device = painter.device()
    dpr = device.devicePixelRatioF() if device is not None else 1.0
    w, h = rect.width(), rect.height()
    fx, fy = rect.x() - int(rect.x()), rect.y() - int(rect.y())
    full = (round(w, 2), round(h, 2), round(fx, 2), round(fy, 2), margin, round(dpr, 2)) + key
    pixmap = _CACHE.get(full)
    if pixmap is None:
        stats["misses"] += 1
        pw, ph = int(w + fx + 2 * margin + 2), int(h + fy + 2 * margin + 2)
        pixmap = QPixmap(max(int(pw * dpr), 1), max(int(ph * dpr), 1))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw(p, QRectF(margin + fx, margin + fy, w, h))
        p.end()
        _CACHE[full] = pixmap
        if len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)
    else:
        stats["hits"] += 1
        _CACHE.move_to_end(full)
    painter.drawPixmap(QPointF(int(rect.x()) - margin, int(rect.y()) - margin), pixmap)


def clear_cache() -> None:
    _CACHE.clear()


def _qc(rgb, alpha: float = 1.0) -> QColor:
    return QColor.fromRgbF(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, max(0.0, min(alpha, 1.0)))


def _hex_rgb(color: str):
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _mixc(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _toward_light(state: LightState) -> tuple[float, float]:
    dx, dy = state.direction()
    return -dx, -dy


def _gradient_line(rect: QRectF, state: LightState) -> tuple[QPointF, QPointF]:
    lx, ly = _toward_light(state)
    c = rect.center()
    half = 0.5 * math.hypot(rect.width() * lx, rect.height() * ly) + 0.5
    return QPointF(c.x() + lx * half, c.y() + ly * half), QPointF(c.x() - lx * half, c.y() - ly * half)


# -- raised ---------------------------------------------------------------------------------
def raised_shadow(painter: QPainter, rect: QRectF, scale: float, height: float, state: LightState,
                  density: str = "natural", base_alpha: float = 0.30) -> None:
    if height <= 0 or state.fade <= 0.001:
        return
    dx, dy = state.direction()
    length = state.shadow_length(height, density)
    alpha = state.shadow_alpha(base_alpha, density) * RAISE
    if alpha <= 0.002:
        return
    shadow = state.shadow
    painter.setPen(Qt.PenStyle.NoPen)
    # contact shadow: tight under the base
    painter.setBrush(_qc(shadow, alpha * 0.9))
    painter.drawPath(g3_path(rect.translated(dx * 0.6, dy * 0.6 + 0.3), scale))
    layers = int(min(28, max(8, 8 + length * 1.6)))
    for i in range(1, layers + 1):
        k = i / layers
        spread = 0.6 + k * (1.2 + 0.35 * length)
        a = alpha * (1.0 - k) ** 2 * 2.2 / layers
        if a <= 0.001:
            continue
        painter.setBrush(_qc(shadow, a))
        grown = rect.adjusted(-spread, -spread, spread, spread).translated(dx * length * k, dy * length * k)
        painter.drawPath(g3_path(grown, scale + spread))


def _paint_raised(painter: QPainter, rect: QRectF, scale: float, height: float, state: LightState, palette,
                  base: str | None = None, *, density: str = "natural", shadow: bool = True, hover: bool = False,
                  accent: bool = False, disabled: bool = False) -> QPainterPath:
    """A surface ``height`` units above its base; returns its outline."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if shadow:
        raised_shadow(painter, rect, scale, height, state, density)
    path = g3_path(rect, scale)
    fill = _hex_rgb(base or (palette.accent if accent else palette.raised))
    if disabled:
        fill = _mixc(fill, _hex_rgb(palette.bg), 0.45)
    painter.fillPath(path, _qc(fill))
    lit, far = _gradient_line(rect, state)
    white = 0.05 if state.moon else 0.10
    gradient = QLinearGradient(lit, far)
    gradient.setColorAt(0.0, QColor.fromRgbF(1, 1, 1, white))
    gradient.setColorAt(0.55, QColor.fromRgbF(1, 1, 1, 0.0))
    gradient.setColorAt(1.0, QColor.fromRgbF(0, 0, 0, 0.02))
    painter.fillPath(path, QBrush(gradient))
    rim = QLinearGradient(lit, far)
    edge = state.rim * (1.25 if hover else 1.0)
    rim.setColorAt(0.0, _qc(state.light, 0.85 * edge))
    rim.setColorAt(0.5, _qc(state.light, 0.10 * edge))
    rim.setColorAt(1.0, _qc(state.shadow, 0.35 * edge + 0.05))
    painter.setPen(QPen(QBrush(rim), 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(g3_path(rect.adjusted(0.5, 0.5, -0.5, -0.5), max(scale - 0.5, 0)))
    painter.restore()
    return path


# -- well -------------------------------------------------------------------------------------
def _paint_well(painter: QPainter, rect: QRectF, scale: float, state: LightState, palette,
                base: str | None = None, *, depth: float = L_1, density: str = "natural",
                glass: bool = False) -> QPainterPath:
    """A recess (inputs, toolbar carriers, segment trays, scroll rails)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = g3_path(rect, scale)
    painter.fillPath(path, _qc(_hex_rgb(base or palette.recess), 0.86 if glass else 1.0))
    painter.setClipPath(path)
    dx, dy = state.direction()
    length = max(state.shadow_length(depth, density), 1.2)
    alpha = max(state.shadow_alpha(0.55, density), 0.10 * state.rim)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(7):                                       # seven layers, thinner and fainter
        k = i / 7.0
        width = (2.6 - 2.0 * k) * (1.0 + 0.25 * length)
        offset = length * (1.0 - k) * 0.9
        painter.setPen(QPen(_qc(state.shadow, alpha * (1.0 - k) * 0.42), width))
        painter.drawPath(g3_path(rect.translated(dx * offset, dy * offset), scale))
    # the opposite wall catches the light
    lit, far = _gradient_line(rect, state)
    band = QLinearGradient(lit, far)
    band.setColorAt(0.0, _qc(state.light, 0.0))
    band.setColorAt(0.78, _qc(state.light, 0.0))
    band.setColorAt(1.0, _qc(state.light, (0.20 if state.moon else 0.38) * state.rim))
    painter.fillPath(path, QBrush(band))
    painter.setClipping(False)
    edge = QLinearGradient(lit, far)
    edge.setColorAt(0.0, _qc(state.shadow, 0.30 * state.rim + 0.05))
    edge.setColorAt(0.5, _qc(state.shadow, 0.0))
    edge.setColorAt(1.0, _qc(state.light, 0.55 * state.rim))
    painter.setPen(QPen(QBrush(edge), 1.0))
    painter.drawPath(g3_path(rect.adjusted(0.5, 0.5, -0.5, -0.5), max(scale - 0.5, 0)))
    painter.restore()
    return path


# -- paper ------------------------------------------------------------------------------------
def paint_paper_shadow(painter: QPainter, rect: QRectF, state: LightState, density: str = "natural",
                       scale: float = 2.0) -> None:
    """Soft shadow outside a document page (L3); the page itself keeps its own colours."""
    stats["paper"] += 1
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    dx, dy = state.direction()
    length = state.shadow_length(L3, density)
    alpha = max(state.shadow_alpha(0.32, density) * RAISE, 0.04)
    outside = QPainterPath()
    outside.addRect(rect.adjusted(-40, -40, 40, 40))
    outside = outside.subtracted(g3_path(rect, scale))
    painter.setClipPath(outside)
    for i in range(1, 15):                                   # about 14 soft layers
        k = i / 14.0
        spread = k * (3.0 + 0.5 * length)
        painter.setBrush(_qc(state.shadow, alpha * (1.0 - k) ** 2 * 2.0 / 14))
        grown = rect.adjusted(-spread, -spread, spread, spread).translated(dx * length * k, dy * length * k)
        painter.drawPath(g3_path(grown, scale + spread))
    painter.restore()


def paint_raised(painter: QPainter, rect: QRectF, scale: float, height: float, state: LightState, palette,
                 base: str | None = None, *, density: str = "natural", shadow: bool = True, hover: bool = False,
                 accent: bool = False, disabled: bool = False) -> QPainterPath:
    """A surface ``height`` units above its base (cached per size and light); returns its outline."""
    stats["raised"] += 1
    fill = base or (palette.accent if accent else palette.raised)
    margin = int(state.shadow_length(height, density) + 6 + 0.35 * state.shadow_length(height, density)) if shadow else 2
    key = ("raised", round(scale, 2), height, fill, palette.bg, shadow, hover, accent, disabled) + _light_key(state, density)
    _cached(painter, rect, margin, key, lambda p, r: _paint_raised(
        p, r, scale, height, state, palette, base, density=density, shadow=shadow, hover=hover, accent=accent,
        disabled=disabled))
    return g3_path(rect, scale)


def paint_well(painter: QPainter, rect: QRectF, scale: float, state: LightState, palette,
               base: str | None = None, *, depth: float = L_1, density: str = "natural",
               glass: bool = False) -> QPainterPath:
    """A recess (cached per size and light); returns its outline."""
    stats["well"] += 1
    key = ("well", round(scale, 2), depth, base or palette.recess, glass) + _light_key(state, density)
    _cached(painter, rect, 2, key, lambda p, r: _paint_well(p, r, scale, state, palette, base, depth=depth,
                                                            density=density, glass=glass))
    return g3_path(rect, scale)


def paint_panel(painter: QPainter, rect: QRectF, state: LightState, palette, density: str = "natural") -> None:
    """Card / panel: surface colour raised to L1, short shadow, thin lit edge (corner <= 16)."""
    scale = min(16.0, 0.42 * rect.width(), 0.42 * rect.height())
    paint_raised(painter, rect, scale, L1, state, palette, palette.surface, density=density)


__all__ = ["paint_raised", "paint_well", "paint_paper_shadow", "paint_panel", "raised_shadow", "L1", "L2", "L3"]
