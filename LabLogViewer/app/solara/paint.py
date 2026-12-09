"""Wells, raised surfaces and paper under the shared light (spec v0.6 sections 3 and 5).

* Well (L-1): recess colour; about seven rounded inner-shadow layers offset along
  the shadow direction, thinner and fainter each, lying on the wall nearest the
  light; a soft band of light on the opposite wall.
* Raised: a tight contact shadow, then 8-28 outward, ever fainter layers shifted
  along the shadow (more layers for long shadows). Surface gradient: 10 % white
  toward the light (5 % under the moon), 2 % black away from it. A 1 px edge:
  light colour on the lit side, shadow colour on the far side.
* Paper (L3): about 14 soft layers outside the page only.

Shadow opacity = base x power x depth x STRENGTH x fade; raised surfaces x RAISE.

v1.1.0 (SHADOW_MODEL = "layered"): a raised surface casts three stacked, truly blurred layers --
contact (tight, fades as the surface lifts), key (along the light; longer, softer and lighter the
higher it is) and ambient (all round; wider with height). Blur and opacity follow the height, and
the colour is the background darkened in its own hue (env_shadow_rgb), never pure black or a strong
tint. "classic" keeps the v1.0 rings.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from app.solara.geometry import g3_path
from app.solara.light import DENSITIES, L1, L2, L3, L_1, RAISE, STRENGTH, LightState

stats = {"raised": 0, "well": 0, "paper": 0, "hits": 0, "misses": 0}

from collections import OrderedDict  # noqa: E402

from PySide6.QtGui import QPixmap  # noqa: E402

_CACHE: OrderedDict = OrderedDict()
_CACHE_LIMIT = 900


def _q(value: float, step: float) -> float:
    return round(value / step) * step


def _light_key(state: LightState, density: str) -> tuple:
    """What a cached surface depends on, quantised so a still light always hits the cache."""
    return (_q(state.azimuth, 1.0), _q(state.elevation, 0.5), _q(state.power, 0.01), _q(state.fade, 0.01),
            _q(state.rim, 0.01), tuple(round(c) for c in state.light), tuple(round(c) for c in state.shadow),
            state.moon, density, SHADOW_MODEL, state.palette.bg)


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
    _SHADOWS.clear()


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


# -- shadow colour (v1.1.0) -------------------------------------------------------------------
SHADOW_MODEL = "layered"            # "classic": v1.0 rings in the fixed shadow colour
SHADOW_LIGHT_LEFT = 0.16            # share of light still reaching the shadowed background (linear)


def _to_linear(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c: float) -> float:
    c = min(max(c, 0.0), 1.0)
    return 255.0 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)


def env_shadow_rgb(state: LightState) -> tuple:
    """The colour a shadow takes on this background: the background with most of the light taken away
    (linear light, so the hue stays and nothing turns pure black or a strong tint)."""
    if SHADOW_MODEL == "classic":
        return state.shadow
    bg = _hex_rgb(state.palette.bg)
    return tuple(round(_to_srgb(_to_linear(c) * SHADOW_LIGHT_LEFT)) for c in bg)


def _luma(rgb) -> float:
    return (0.2126 * _to_linear(rgb[0]) + 0.7152 * _to_linear(rgb[1]) + 0.0722 * _to_linear(rgb[2]))


# -- raised ---------------------------------------------------------------------------------
def shadow_layers(state: LightState, height: float, density: str = "natural",
                  base_alpha: float = 0.30) -> list[tuple[float, float, float, float, float]]:
    """(dx, dy, blur sigma, spread, opacity) of the contact, key and ambient layers. Every blur and opacity
    is a function of the height: the higher the surface, the softer, wider and lighter its key shadow and
    the fainter its contact shadow, while the ambient shadow widens."""
    h = abs(height)
    if h <= 0 or state.fade <= 0.001:
        return []
    dx, dy = state.direction()
    length = state.shadow_length(h, density)
    soft = DENSITIES[density][0]
    strength = (base_alpha / 0.30) * state.power * DENSITIES[density][1] * STRENGTH * RAISE
    dark = 1.0 + 0.9 * (1.0 - _luma(_hex_rgb(state.palette.bg)))   # dark rooms need more to read
    direct = strength * state.fade * dark                            # needs the sun or moon above the horizon
    ambient = strength * (0.35 + 0.65 * state.fade) * dark           # sky light: never quite gone
    near = min(0.2 * length, 0.6)
    return [
        (dx * near, dy * near + 0.3, 0.35 + 0.10 * h, 0.0, direct * 0.48 * math.exp(-h / 5.0)),
        (dx * length, dy * length, (0.30 + 0.42 * h) * soft + 0.22 * length, -0.10 * h,
         direct * 0.30 / (1.0 + 0.12 * h)),
        (0.0, 0.20 * h, (0.55 + 0.70 * h) * soft, 0.0, ambient * 0.11 * (1.0 - math.exp(-h / 1.5))),
    ]


def _room(painter: QPainter, rect: QRectF) -> tuple[float, float, float, float] | None:
    """Free space (left, top, right, bottom) between ``rect`` and the edge the painting is cut at: the
    widget or image, or the painter's clip. None when that cannot be told."""
    device = painter.device()
    if device is None:
        return None
    dpr = device.devicePixelRatioF() or 1.0
    width, height = device.width(), device.height()
    if isinstance(device, (QImage, QPixmap)):
        width, height = width / dpr, height / dpr
    inverse, ok = painter.transform().inverted()
    if not ok:
        return None
    bounds = inverse.mapRect(QRectF(0, 0, width, height))
    if painter.hasClipping():
        bounds = bounds.intersected(painter.clipBoundingRect())
    return (rect.left() - bounds.left(), rect.top() - bounds.top(), bounds.right() - rect.right(),
            bounds.bottom() - rect.bottom())


def shadow_fit(painter: QPainter, rect: QRectF, state: LightState, height: float, density: str = "natural",
               base_alpha: float = 0.30) -> tuple[float, ...]:
    """Per layer, the scale (0..1) that keeps it inside the room it has, so a tight widget shows a smaller
    shadow instead of one cut off by a hard edge."""
    layers = shadow_layers(state, height, density, base_alpha)
    room = _room(painter, rect) if SHADOW_MODEL != "classic" else None
    if room is None:
        return tuple(1.0 for _ in layers)
    fits = []
    for dx, dy, sigma, spread, _a in layers:
        fit = 1.0
        needs = (-dx + 2.0 * sigma + spread, -dy + 2.0 * sigma + spread, dx + 2.0 * sigma + spread,
                 dy + 2.0 * sigma + spread)
        for need, free in zip(needs, room):
            if need > 0.05:
                fit = min(fit, max(free, 0.0) / need)
        fits.append(max(round(fit, 2), 0.0))
    return tuple(fits)


def shadow_extent(state: LightState, height: float, density: str = "natural") -> float:
    """How far the shadow of a surface reaches beyond it (px)."""
    if SHADOW_MODEL == "classic":
        length = state.shadow_length(height, density)
        return length + 6 + 0.35 * length
    reach = [math.hypot(dx, dy) + 2.5 * sigma + max(spread, 0.0)
             for dx, dy, sigma, spread, _a in shadow_layers(state, height, density)]
    return max(reach, default=0.0) + 1.0


def _box_blur(a: np.ndarray, radius: int, axis: int) -> np.ndarray:
    pad = [(0, 0), (0, 0)]
    pad[axis] = (radius + 1, radius)
    c = np.cumsum(np.pad(a, pad), axis=axis, dtype=np.float32)
    n = 2 * radius + 1
    if axis == 0:
        return (c[n:] - c[:-n]) / n
    return (c[:, n:] - c[:, :-n]) / n


def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur by three box passes."""
    if sigma < 0.4:
        return a
    radius = max(1, int(round((math.sqrt(4.0 * sigma * sigma + 1.0) - 1.0) / 2.0)))
    for _ in range(3):
        a = _box_blur(_box_blur(a, radius, 0), radius, 1)
    return a


_SHADOWS: OrderedDict = OrderedDict()


def _layered_shadow(painter: QPainter, rect: QRectF, scale: float, height: float, state: LightState,
                    density: str, base_alpha: float, fit: tuple | None = None) -> None:
    if fit is None:
        fit = shadow_fit(painter, rect, state, height, density, base_alpha)
    layers = [(dx * f, dy * f, sigma * f, spread * f, alpha)
              for (dx, dy, sigma, spread, alpha), f in zip(shadow_layers(state, height, density, base_alpha), fit)
              if alpha > 0.002 and f > 0.05]
    if not layers:
        return
    device = painter.device()
    dpr = device.devicePixelRatioF() if device is not None else 1.0
    ext = int(math.ceil(shadow_extent(state, height, density)))
    w, h = rect.width(), rect.height()
    fx, fy = rect.x() - math.floor(rect.x()), rect.y() - math.floor(rect.y())
    rgb = env_shadow_rgb(state)
    key = (round(w, 2), round(h, 2), round(fx, 2), round(fy, 2), round(scale, 2), round(dpr, 2), rgb,
           tuple(tuple(round(v, 3) for v in layer) for layer in layers))
    image = _SHADOWS.get(key)
    if image is None:
        pw, ph = int(math.ceil((w + fx + 2 * ext + 1) * dpr)), int(math.ceil((h + fy + 2 * ext + 1) * dpr))
        clear = np.ones((ph, pw), np.float32)            # share of light left after every layer
        for dx, dy, sigma, spread, alpha in layers:
            mask = QImage(pw, ph, QImage.Format.Format_Grayscale8)
            mask.fill(0)
            p = QPainter(mask)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(dpr, dpr)
            local = QRectF(ext + fx + dx, ext + fy + dy, w, h).adjusted(-spread, -spread, spread, spread)
            p.fillPath(g3_path(local, max(scale + spread, 0.0)), QColor(255, 255, 255))
            p.end()
            raw = np.frombuffer(mask.constBits(), np.uint8).reshape(ph, mask.bytesPerLine())[:, :pw]
            clear *= 1.0 - min(alpha, 1.0) * _blur(raw.astype(np.float32) / 255.0, sigma * dpr)
        cover = 1.0 - clear
        out = np.empty((ph, pw, 4), np.uint8)              # premultiplied BGRA
        out[..., 0] = np.clip(cover * rgb[2], 0, 255)
        out[..., 1] = np.clip(cover * rgb[1], 0, 255)
        out[..., 2] = np.clip(cover * rgb[0], 0, 255)
        out[..., 3] = np.clip(cover * 255.0, 0, 255)
        image = QImage(out.data, pw, ph, 4 * pw, QImage.Format.Format_ARGB32_Premultiplied).copy()
        image.setDevicePixelRatio(dpr)
        _SHADOWS[key] = image
        if len(_SHADOWS) > 400:
            _SHADOWS.popitem(last=False)
    else:
        _SHADOWS.move_to_end(key)
    painter.drawImage(QPointF(math.floor(rect.x()) - ext, math.floor(rect.y()) - ext), image)


def raised_shadow(painter: QPainter, rect: QRectF, scale: float, height: float, state: LightState,
                  density: str = "natural", base_alpha: float = 0.30, fit: tuple | None = None) -> None:
    if height <= 0 or state.fade <= 0.001:
        return
    if SHADOW_MODEL != "classic":
        _layered_shadow(painter, rect, scale, height, state, density, base_alpha, fit)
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
                  accent: bool = False, disabled: bool = False, fit: tuple | None = None) -> QPainterPath:
    """A surface ``height`` units above its base; returns its outline."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if shadow:
        raised_shadow(painter, rect, scale, height, state, density, fit=fit)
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
    rim.setColorAt(1.0, _qc(env_shadow_rgb(state), 0.35 * edge + 0.05))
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
    shade = env_shadow_rgb(state)
    for i in range(7):                                       # seven layers, thinner and fainter
        k = i / 7.0
        width = (2.6 - 2.0 * k) * (1.0 + 0.25 * length)
        offset = length * (1.0 - k) * 0.9
        painter.setPen(QPen(_qc(shade, alpha * (1.0 - k) * 0.42), width))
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
    edge.setColorAt(0.0, _qc(shade, 0.30 * state.rim + 0.05))
    edge.setColorAt(0.5, _qc(shade, 0.0))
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
    if SHADOW_MODEL != "classic":
        _layered_shadow(painter, rect, scale, L3, state, density, 0.32, (1.0, 1.0, 1.0))
        painter.restore()
        return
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
    fit = shadow_fit(painter, rect, state, height, density) if shadow and height > 0 else ()
    margin = int(math.ceil(shadow_extent(state, height, density))) + 2 if shadow else 2
    key = ("raised", round(scale, 2), height, fill, palette.bg, shadow, hover, accent, disabled, fit) + \
        _light_key(state, density)
    _cached(painter, rect, margin, key, lambda p, r: _paint_raised(
        p, r, scale, height, state, palette, base, density=density, shadow=shadow, hover=hover, accent=accent,
        disabled=disabled, fit=fit))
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


__all__ = ["paint_raised", "paint_well", "paint_paper_shadow", "paint_panel", "raised_shadow", "shadow_layers",
           "shadow_extent", "shadow_fit", "env_shadow_rgb", "L1", "L2", "L3"]
