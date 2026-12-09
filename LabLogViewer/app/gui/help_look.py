"""The look of the Help window (v1.1.0, 2026-12-06).

With Solara on, Help takes the colours of the light (background, surfaces, ink, seams, accent) and its cards,
search field, tab bar and rail buttons stand on the page with the shared light's shadow, like every other
Solara window. With Solara off (liquid glass) nothing changes: the released light / dark colours.
Pictures in the guides are documents and keep their own colours.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

GLASS = {
    False: {"page": "#F2F2F7", "card": "#FFFFFF", "text": "#1C1C1E", "secondary": "#6C6C70", "line": "#D8D8DC",
            "accent": "#0A84FF", "field": "#FFFFFF", "raised": "#FFFFFF"},
    True: {"page": "#000000", "card": "#1C1C1E", "text": "#FFFFFF", "secondary": "#98989F", "line": "#38383A",
           "accent": "#0A84FF", "field": "#1C1C1E", "raised": "#2C2C2E"},
}


def solara():
    """(light state, palette) while Solara is on, else None."""
    try:
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        if manager is None or not getattr(manager, "solara_on", False):
            return None
        from app.solara.engine import engine

        light = engine()
        if not light.active:
            return None
        return light.state, light.palette
    except Exception:  # noqa: BLE001 - no theme yet (tests, early start)
        return None


def colors(dark: bool) -> dict[str, QColor]:
    on = solara()
    if on is None:
        return {key: QColor(value) for key, value in GLASS[bool(dark)].items()}
    _state, p = on
    return {"page": QColor(p.bg), "card": QColor(p.surface), "text": QColor(p.ink), "secondary": QColor(p.sub),
            "line": QColor(p.seam), "accent": QColor(p.accent), "field": QColor(p.field),
            "raised": QColor(p.raised)}


def on_accent() -> QColor:
    """Text on the accent (the chosen tab): white, or the page colour when the accent is light (moonlight)."""
    on = solara()
    if on is None:
        return QColor("#FFFFFF")
    from app.solara.light import contrast

    _state, p = on
    return QColor("#FFFFFF") if contrast(p.accent, "#FFFFFF") >= 3.0 else QColor(p.bg)


def card_shadow(painter: QPainter, rect: QRectF, radius: float, dark: bool) -> None:
    """The shadow under a card: soft and downward (glass), or cast away from the shared light (Solara)."""
    on = solara()
    if on is None:
        for spread, alpha in ((12, 7), (5, 11)):
            shadow = QPainterPath()
            shadow.addRoundedRect(rect.adjusted(-spread / 3, spread / 3, spread / 3, spread), radius + 4, radius + 4)
            painter.fillPath(shadow, QColor(0, 0, 0, alpha + (30 if dark else 0)))
        return
    state, _p = on
    from app.solara.light import L1, RAISE

    dx, dy = state.direction()
    length = max(3.0, state.shadow_length(L1))
    alpha = max(state.shadow_alpha(0.30) * RAISE, 0.05)
    for i in range(1, 7):                                    # a few cheap layers (cards move every frame)
        k = i / 6.0
        spread = k * (2.0 + 0.4 * length)
        shadow = QPainterPath()
        shadow.addRoundedRect(rect.adjusted(-spread, -spread, spread, spread).translated(dx * length * k, dy * length * k),
                              radius + spread, radius + spread)
        r, g, b = (int(c) for c in state.shadow)
        painter.fillPath(shadow, QColor(r, g, b, int(255 * alpha * (1.0 - k) ** 1.5 * 0.9)))


def card_edge(painter: QPainter, path: QPainterPath, rect: QRectF) -> None:
    """Solara: a thin lit edge on the side toward the light (the seam elsewhere is drawn by the caller)."""
    on = solara()
    if on is None:
        return
    state, _p = on
    from PySide6.QtGui import QLinearGradient

    dx, dy = state.direction()                               # shadow direction: the light is the other way
    c = rect.center()
    reach = max(rect.width(), rect.height()) / 2
    edge = QLinearGradient(c.x() - dx * reach, c.y() - dy * reach, c.x() + dx * reach, c.y() + dy * reach)
    r, g, b = (int(v) for v in state.light)
    edge.setColorAt(0.0, QColor(r, g, b, 120 if not state.moon else 60))
    edge.setColorAt(0.5, QColor(r, g, b, 0))
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(edge, 1.2))
    painter.drawPath(path)
    painter.restore()


def raised(painter: QPainter, rect: QRectF, radius: float, *, hover: bool = False, accent: bool = False) -> bool:
    """A Solara raised control (rail button, tab bar). False when Solara is off: draw the glass look."""
    on = solara()
    if on is None:
        return False
    state, p = on
    from app.solara.light import L1
    from app.solara.paint import paint_raised

    paint_raised(painter, rect, radius, L1, state, p, hover=hover, accent=accent)
    return True


def well(painter: QPainter, rect: QRectF, radius: float) -> bool:
    """A Solara recess (the search field). False when Solara is off."""
    on = solara()
    if on is None:
        return False
    state, p = on
    from app.solara.paint import paint_well

    paint_well(painter, rect, radius, state, p, p.field)
    return True


__all__ = ["solara", "colors", "on_accent", "card_shadow", "card_edge", "raised", "well"]
