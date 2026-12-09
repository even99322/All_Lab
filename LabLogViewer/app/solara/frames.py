"""G3 corners on every surface that is not a data plot (v1.0.11), in Solara and in liquid glass.

The stylesheet keeps every box metric (border widths, padding, margins) but makes these surfaces
transparent; ``G3Frames`` paints them underneath, just before the widget paints itself:

* containers   lists, trees, tables, text boxes, framed scroll areas, group boxes, tab panes, the
               formula preview: fill + 1 px border on a G3 outline (corner scale min(10, 0.42 w, 0.42 h)).
               The children of a list / text box (viewport, header, corner) are masked just inside
               the outline, so rows and headers never poke out of the rounded corners.
* popups       menus, tooltips and drop-down lists are translucent windows with a G3 panel; the
               highlighted menu item is a G3 capsule.
* glass        with Solara off, push / tool buttons, fields, drop-downs, spin boxes and tabs are drawn
               here with the liquid-glass colours on G3 outlines (Solara draws its own in style.py).

Selected rows in item views are drawn by SolaraStyle (one G3 capsule per row) in both modes.
Data plots (pyqtgraph, matplotlib, 3D / OpenGL views) are never touched.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QRegion
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractScrollArea, QAbstractSpinBox, QComboBox, QFrame, QGraphicsView, QGroupBox, QLabel,
    QLineEdit, QMenu, QPushButton, QScrollArea, QStackedWidget, QStyle, QStyleOptionGroupBox, QTabBar, QTabWidget,
    QListWidget, QPlainTextEdit, QTableWidget, QTextEdit, QToolBar, QToolButton, QTreeWidget, QWidget,
)

from app.solara.geometry import button_radius, control_radius, g3_path

KIND = "g3Kind"
_PLOT_HINTS = ("Plot", "Canvas", "GraphicsLayout", "ImageView", "OpenGL", "GLView", "Quick", "Surface3D",
               "Q3D", "VolumeView")
_ROUND_BUTTONS = ("appearanceToggle", "annotationToggleLarge")
_CAPSULE_HOSTS = ("browserGlassToolbar", "viewerApplicationToolbar", "threeDToolbar")
_SHEET_VIEWS = (QTreeWidget, QTableWidget, QListWidget, QPlainTextEdit, QTextEdit)   # bordered by the stylesheet
_SPLITTER_EVENTS = (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave, QEvent.Type.Enter, QEvent.Type.Leave,
                    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.Move,
                    QEvent.Type.Resize, QEvent.Type.Hide)
_GLASS_CONTROLS = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QTabBar)


def is_plot(widget: QWidget) -> bool:
    if isinstance(widget, QGraphicsView):
        return True
    return any(hint in cls.__name__ for cls in type(widget).__mro__ for hint in _PLOT_HINTS)


def _own_look(widget: QWidget) -> bool:
    """A widget with its own background / border rules keeps them."""
    sheet = widget.styleSheet()
    return "border" in sheet or "background" in sheet


def frame_kind(widget: QWidget) -> str:
    """Which G3 surface this widget gets ('' for none)."""
    if widget.inherits("QSplitterHandle"):
        return "splitter"
    if widget.inherits("QTipLabel") or widget.objectName() == "formulaPreviewPopup":
        return "tip"
    if isinstance(widget, QMenu):
        return "menu"
    if widget.inherits("QComboBoxPrivateContainer"):
        return "popup"
    if _own_look(widget):
        return ""
    if isinstance(widget, QGroupBox):
        return "group"
    if isinstance(widget, QTabWidget):
        return "tabs"
    if isinstance(widget, QLabel) and widget.objectName() == "formulaPreview":
        return "label"
    if isinstance(widget, QAbstractScrollArea) and not is_plot(widget):
        parent = widget.parentWidget()
        if parent is not None and parent.inherits("QComboBoxPrivateContainer"):
            return ""
        if not isinstance(widget, _SHEET_VIEWS) and widget.frameShape() == QFrame.Shape.NoFrame:
            return ""
        return "area" if isinstance(widget, QScrollArea) else "view"
    return ""


def _colors():
    from app.theme import current_theme_colors

    return current_theme_colors()


def _solara_on() -> bool:
    from app.solara.engine import engine

    return engine().active


def _q(value, alpha: float | None = None) -> QColor:
    if isinstance(value, tuple):
        value, alpha = value
    color = QColor(value)
    if alpha is not None:
        color.setAlphaF(float(alpha))
    return color


def _fill_and_stroke(painter: QPainter, rect: QRectF, scale: float, fill, border, width: float = 1.0) -> None:
    path = g3_path(rect.adjusted(width / 2, width / 2, -width / 2, -width / 2), max(scale - width / 2, 0.0))
    if fill is not None:
        painter.fillPath(path, fill)
    if border is not None:
        painter.strokePath(path, QPen(border, width))


def container_scale(rect: QRectF | QRect) -> float:
    return control_radius(rect.width(), rect.height())


def inner_region(rect: QRect, inset: float = 1.5) -> QRegion:
    """The area inside a container's G3 outline (what its children may cover)."""
    area = QRectF(rect).adjusted(inset, inset, -inset, -inset)
    path = g3_path(area, max(container_scale(rect) - inset, 0.0))
    return QRegion(path.toFillPolygon().toPolygon(), Qt.FillRule.WindingFill)


def floating_panel_flags(parent_flags=None) -> Qt.WindowType:
    """Window flags for a tooltip-like panel (v1.1.0). On macOS a Qt.ToolTip window keeps square,
    opaque dark corners even when translucent, so there it is a frameless tool window that takes no
    focus; macOS then shapes its shadow to the round G3 panel. Elsewhere it stays a plain tooltip."""
    if sys.platform != "darwin":
        return Qt.WindowType.ToolTip
    return (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus)


def make_floating_panel(widget: QWidget) -> None:
    """Turn a not-yet-shown tooltip window into the floating panel above (no-op off macOS)."""
    if sys.platform != "darwin" or widget.windowType() != Qt.WindowType.ToolTip \
            or widget.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    widget.setWindowFlags(floating_panel_flags())


class G3Frames(QObject):
    """Paints the G3 surfaces (see the module docstring); installed by SolaraStyle.polish."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mask_keys: dict[int, tuple] = {}
        self._pending: set = set()
        self._shadows: dict[int, QWidget] = {}

    # -- setup -----------------------------------------------------------------------------------
    def polish(self, widget: QWidget) -> None:
        kind = frame_kind(widget)
        if kind:
            if kind in ("tip", "menu", "popup"):
                widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            if kind == "tip":
                make_floating_panel(widget)             # round corners on macOS too (v1.1.0)
            if kind == "splitter":
                widget.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            if widget.property(KIND) != kind:
                widget.setProperty(KIND, kind)
            widget.installEventFilter(self)
            if kind in ("view", "popup"):
                for child in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
                    child.installEventFilter(self)
        elif isinstance(widget, _GLASS_CONTROLS):
            widget.installEventFilter(self)          # liquid glass (Solara paints these in style.py)

    def unpolish(self, widget: QWidget) -> None:
        widget.removeEventFilter(self)

    # -- events ----------------------------------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        kind_of_event = event.type()
        if kind_of_event == QEvent.Type.Paint:
            kind = obj.property(KIND) if isinstance(obj, QWidget) else None
            if kind:
                self._paint_surface(obj, kind)
            elif isinstance(obj, _GLASS_CONTROLS) and not _solara_on():
                painter = QPainter(obj)
                try:
                    paint_glass_control(obj, painter)
                finally:
                    painter.end()
            return False
        if kind_of_event in _SPLITTER_EVENTS and isinstance(obj, QWidget) and obj.property(KIND) == "splitter":
            if kind_of_event == QEvent.Type.MouseButtonPress:
                obj.setProperty("g3Dragging", True)
            elif kind_of_event == QEvent.Type.MouseButtonRelease:
                obj.setProperty("g3Dragging", False)
            obj.update()
            self.sync_splitter_shadow(obj)
            return False
        if kind_of_event in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show, QEvent.Type.ChildAdded):
            host = obj if isinstance(obj, QWidget) and obj.property(KIND) in ("view", "popup") else None
            if host is None and isinstance(obj, QWidget):
                parent = obj.parentWidget()
                if parent is not None and parent.property(KIND) in ("view", "popup"):
                    host = parent
            if host is not None:
                if kind_of_event == QEvent.Type.ChildAdded and host is obj:
                    child = event.child()
                    if isinstance(child, QWidget):
                        child.installEventFilter(self)
                self._schedule_masks(host)
        return False

    def sync_splitter_shadow(self, handle: QWidget) -> None:
        shadow = self._shadows.get(id(handle))
        if shadow is None:
            from app.solara.engine import engine

            found = _splitter_bar(handle)
            if not engine().active or handle.window() is handle or found is None or not found[2]:
                return                              # only made once a handle is hovered or dragged
            shadow = self._shadows[id(handle)] = SplitterShadow(handle)
            handle.destroyed.connect(lambda *_a, key=id(handle): self._shadows.pop(key, None))
        try:
            shadow.sync()
        except RuntimeError:
            self._shadows.pop(id(handle), None)

    def _schedule_masks(self, host: QWidget) -> None:
        key = id(host)
        if key in self._pending:
            return
        self._pending.add(key)

        def run():
            self._pending.discard(key)
            try:
                self.update_masks(host)
            except RuntimeError:
                pass
        QTimer.singleShot(0, run)

    def update_masks(self, host: QWidget) -> None:
        children = [c for c in host.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                    if not c.isWindow()]
        key = (host.size().toTuple(), tuple(c.geometry().getRect() for c in children))
        if self._mask_keys.get(id(host)) == key:
            return
        self._mask_keys[id(host)] = key
        region = inner_region(host.rect())
        for child in children:
            whole = QRegion(child.rect())
            local = region.translated(-child.x(), -child.y()).intersected(whole)
            if local == whole:
                if not child.mask().isEmpty():
                    child.clearMask()
            elif child.mask() != local:
                child.setMask(local)

    # -- painting --------------------------------------------------------------------------------
    def _paint_surface(self, widget: QWidget, kind: str) -> None:
        colors = _colors()
        painter = QPainter(widget)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            rect = QRectF(widget.rect())
            border = QColor(colors.border)
            if kind == "splitter":
                paint_splitter_handle(widget, painter, colors)
            elif kind == "view":
                if not isinstance(widget, _SHEET_VIEWS) and widget.frameShape() == QFrame.Shape.NoFrame:
                    return
                _fill_and_stroke(painter, rect, container_scale(rect), QColor(colors.input), border)
                self._schedule_masks(widget)
            elif kind == "area":
                _fill_and_stroke(painter, rect, container_scale(rect), None, border)
            elif kind == "label":
                _fill_and_stroke(painter, rect, container_scale(rect), QColor(colors.alternate), border)
            elif kind == "tabs":
                stack = widget.findChild(QStackedWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                if stack is not None:
                    pane = QRectF(stack.geometry()).adjusted(-1, -1, 1, 1)
                    _fill_and_stroke(painter, pane, container_scale(pane), QColor(colors.panel), border)
            elif kind == "group":
                self._paint_group(widget, painter, colors)
            elif kind in ("tip", "popup"):
                fill = QColor(colors.panel if kind == "tip" else colors.input)
                _fill_and_stroke(painter, rect, container_scale(rect), fill, border)
                if kind == "popup":
                    self._schedule_masks(widget)
            elif kind == "menu":
                _fill_and_stroke(painter, rect, container_scale(rect), QColor(colors.panel), border)
                action = widget.activeAction()
                if action is not None and action.isEnabled() and not action.isSeparator():
                    item = QRectF(widget.actionGeometry(action)).adjusted(0, 0.5, 0, -0.5)
                    painter.fillPath(g3_path(item, control_radius(item.width(), item.height())),
                                     QColor(colors.selected))
        finally:
            painter.end()

    def _paint_group(self, box: QGroupBox, painter: QPainter, colors) -> None:
        option = QStyleOptionGroupBox()
        try:
            box.initStyleOption(option)
        except (AttributeError, TypeError):
            option.initFrom(box)
            option.text = box.title()
            option.subControls = QStyle.SubControl.SC_GroupBoxFrame | QStyle.SubControl.SC_GroupBoxLabel
        style = box.style()
        frame = QRectF(style.subControlRect(QStyle.ComplexControl.CC_GroupBox, option,
                                            QStyle.SubControl.SC_GroupBoxFrame, box))
        if frame.isEmpty():
            frame = QRectF(box.rect())
        scale = container_scale(frame)
        _fill_and_stroke(painter, frame, scale, QColor(colors.panel), None)
        gap = QRectF()
        for control in (QStyle.SubControl.SC_GroupBoxLabel, QStyle.SubControl.SC_GroupBoxCheckBox):
            if control == QStyle.SubControl.SC_GroupBoxCheckBox and not box.isCheckable():
                continue
            if control == QStyle.SubControl.SC_GroupBoxLabel and not box.title():
                continue
            part = QRectF(style.subControlRect(QStyle.ComplexControl.CC_GroupBox, option, control, box))
            gap = part if gap.isEmpty() else gap.united(part)
        painter.save()
        if not gap.isEmpty():
            clip = QPainterPath()
            clip.addRect(QRectF(box.rect()).adjusted(-2, -2, 2, 2))
            hole = QPainterPath()
            hole.addRect(gap.adjusted(-2, -1, 2, 1))
            painter.setClipPath(clip.subtracted(hole))
        _fill_and_stroke(painter, frame, scale, None, QColor(colors.border))
        painter.restore()


def _splitter_bar(handle: QWidget):
    """(bar in handle coordinates, thickness, hovered or dragged, dragged) or None when too small."""
    rect = QRectF(handle.rect())
    vertical_bar = handle.orientation() == Qt.Orientation.Horizontal     # panes side by side
    across = rect.width() if vertical_bar else rect.height()
    along = rect.height() if vertical_bar else rect.width()
    if across < 1 or along < 6:
        return None
    dragged = handle.isEnabled() and bool(handle.property("g3Dragging"))
    active = dragged or (handle.isEnabled() and handle.underMouse())
    thickness = across if active else across * 0.8
    inset = 2.0
    if vertical_bar:
        bar = QRectF(rect.center().x() - thickness / 2, rect.top() + inset, thickness, along - 2 * inset)
    else:
        bar = QRectF(rect.left() + inset, rect.center().y() - thickness / 2, along - 2 * inset, thickness)
    return bar, thickness, active, dragged


def _splitter_height(active: bool, dragged: bool) -> float:
    from app.solara.light import L1, L3

    return L3 if dragged else (L1 if active else 0.0)          # lifted like a held object / just risen


def paint_splitter_handle(handle: QWidget, painter: QPainter, colors) -> None:
    """A splitter handle at rest is a faint bar, 20 % thinner than the handle, with G3 ends that stop short
    of the edges; under the mouse or while dragged it takes the full width and the border colour back.
    Solara: a faint groove at rest, slightly raised under the mouse, raised like a held object while dragged;
    the raised bar's shadow falls on the neighbouring panes (SplitterShadow)."""
    found = _splitter_bar(handle)
    if found is None:
        return
    bar, thickness, active, dragged = found
    from app.solara.engine import engine

    light = engine()
    if light.active:                       # Solara: lit by the same sun / moon as everything else
        from app.solara.paint import paint_raised, paint_well

        state, palette, density = light.state, light.palette, light.density
        if active:
            paint_raised(painter, bar, thickness / 2, _splitter_height(active, dragged), state, palette,
                         density=density, hover=not dragged)
        else:                                                      # at rest: a faint groove
            painter.save()
            painter.setOpacity(0.5)
            paint_well(painter, bar, thickness / 2, state, palette, density=density)
            painter.restore()
        return
    color = QColor(colors.border)
    if not active:
        color.setAlphaF(0.4)
    painter.fillPath(g3_path(bar, thickness / 2), color)


class SplitterShadow(QWidget):
    """Solara: the shadow of a raised splitter handle, drawn over the panes beside it (the handle itself is
    only a few pixels wide). Mouse events pass through; shown only while the handle is hovered or dragged."""

    MARGIN = 16

    def __init__(self, handle: QWidget):
        super().__init__(handle.window())         # not the splitter: QSplitter makes every child a pane
        self.handle = handle
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setObjectName("g3SplitterShadow")
        self.hide()

    def sync(self) -> None:
        from app.solara.engine import engine

        found = _splitter_bar(self.handle) if self.handle.isVisible() else None
        if found is None or not found[2] or not engine().active:
            self.hide()
            return
        origin = self.handle.mapTo(self.parentWidget(), QPoint(0, 0))
        self.setGeometry(QRect(origin, self.handle.size()).adjusted(-self.MARGIN, -self.MARGIN,
                                                                     self.MARGIN, self.MARGIN))
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, _event):  # noqa: N802
        from app.solara.engine import engine
        from app.solara.paint import raised_shadow

        found = _splitter_bar(self.handle)
        light = engine()
        if found is None or not found[2] or not light.active:
            return
        bar, thickness, active, dragged = found
        bar = bar.translated(self.MARGIN, self.MARGIN)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        painter.setClipPath(outside.subtracted(g3_path(bar, thickness / 2)))   # the bar paints itself
        raised_shadow(painter, bar, thickness / 2, _splitter_height(active, dragged), light.state, light.density,
                      base_alpha=0.55 if dragged else 0.40)      # a thin bar needs a firmer shadow to read
        painter.end()


# -- liquid glass controls (Solara off) -------------------------------------------------------------
def _glass_values(colors) -> dict:
    from app.palette import button_glass_for

    return button_glass_for(colors)           # v1.1.0: follows the colour theme


def _flat_button(widget) -> bool:
    if not isinstance(widget, QToolButton):
        return False
    if widget.autoRaise() or widget.property("lvFlat"):
        return True
    parent = widget.parentWidget()
    while parent is not None and not parent.isWindow():
        if isinstance(parent, QToolBar) or parent.objectName() in _CAPSULE_HOSTS:
            return True
        parent = parent.parentWidget()
    return False


def _in_capsule(widget) -> bool:
    parent = widget.parentWidget()
    while parent is not None and not parent.isWindow():
        if parent.objectName() in _CAPSULE_HOSTS:
            return True
        parent = parent.parentWidget()
    return False


def _body_gradient(rect: QRectF, stops) -> QLinearGradient:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for position, color in zip((0.0, 0.48, 0.52, 1.0), stops):
        gradient.setColorAt(position, color)
    return gradient


def _rim_pen(rect: QRectF, top: QColor, middle: QColor, bottom: QColor) -> QPen:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    gradient.setColorAt(0.0, top)
    gradient.setColorAt(0.12, middle)
    gradient.setColorAt(0.88, middle)
    gradient.setColorAt(1.0, bottom)
    return QPen(QBrush(gradient), 1.0)


def paint_glass_control(widget: QWidget, painter: QPainter) -> None:
    """The liquid-glass surface of a button / field / tab bar on a G3 outline."""
    if _own_look(widget):
        return
    colors = _colors()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(widget.rect())
    enabled = widget.isEnabled()
    if isinstance(widget, QTabBar):
        for index in range(widget.count()):
            tab = QRectF(widget.tabRect(index)).adjusted(1, 1, -1, -1)
            selected = index == widget.currentIndex()
            _fill_and_stroke(painter, tab, button_radius(tab.width(), tab.height()),
                             QColor(colors.selected if selected else colors.panel),
                             QColor(colors.accent if selected else colors.border))
        return
    if isinstance(widget, QLineEdit):
        if isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox)) or not widget.hasFrame():
            return
    if isinstance(widget, (QLineEdit, QComboBox, QAbstractSpinBox)):
        focus = widget.hasFocus() or (widget.focusProxy() is not None and widget.focusProxy().hasFocus())
        _fill_and_stroke(painter, rect, container_scale(rect), QColor(colors.input),
                         QColor(colors.accent if focus and enabled else colors.border))
        return
    if not isinstance(widget, (QPushButton, QToolButton)) or widget.objectName() in _ROUND_BUTTONS:
        return
    down = widget.isDown()
    checked = widget.isCheckable() and widget.isChecked()
    hover = widget.underMouse() and enabled
    if _flat_button(widget):
        body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        scale = min(body.width(), body.height()) / 2 if widget.width() <= widget.height() + 8 else \
            button_radius(body.width(), body.height())
        if _in_capsule(widget):
            from app.palette import CAPSULE_HOVER

            lens = CAPSULE_HOVER["dark" if QColor(colors.window).lightness() < 128 else "light"]
            if not enabled:
                return
            if down or checked:
                _fill_and_stroke(painter, body, scale, _q(colors.accent, 0.20), _q(colors.accent, 0.85))
            elif hover:
                _fill_and_stroke(painter, body, scale, _q(lens["fill"]), _q(lens["edge"]))
            return
        if not enabled:
            return
        if down or checked:
            _fill_and_stroke(painter, body, scale, QColor(colors.selected), QColor(colors.accent))
        elif hover:
            _fill_and_stroke(painter, body, scale, QColor(colors.alternate), QColor(colors.border))
        return
    glass = _glass_values(colors)
    body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    scale = button_radius(body.width(), body.height())
    path = g3_path(body, scale)
    rim, edge, low = _q(glass["rim"]), _q(glass["edge"]), _q(glass["low_edge"])
    if not enabled:
        stops = [_q(colors.control, a) for a in (0.55, 0.45, 0.40, 0.45)]
        painter.fillPath(path, _body_gradient(body, stops))
        painter.strokePath(path, QPen(_q(colors.border, 0.6), 1.0))
        return
    if down:
        top, bottom = (_q(colors.accent, a) for a in glass["pressed_accent_alpha"])
        stops, middle = [top, top, bottom, bottom], _q(colors.accent, 0.75)
        rim = middle
    elif checked:
        stops = [_q(colors.accent, a) for a in (0.30, 0.22, 0.16, 0.24)]
        middle = QColor(colors.accent)
        low = middle
    elif hover:
        top, bottom = (_q(stop) for stop in glass["hover"])
        stops, middle = [top, top, bottom, bottom], _q(colors.accent, 0.55)
        low = middle
    else:
        stops, middle = [_q(stop) for stop in glass["body"]], edge
    if isinstance(widget, QPushButton) and widget.isDefault() and not (down or checked or hover):
        middle = low = _q(colors.accent, 0.8)
    painter.fillPath(path, _body_gradient(body, stops))
    painter.strokePath(path, _rim_pen(body, rim, middle, low))


__all__ = ["G3Frames", "frame_kind", "inner_region", "is_plot", "paint_glass_control", "paint_splitter_handle", "SplitterShadow"]
