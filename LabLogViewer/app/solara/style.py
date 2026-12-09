"""SolaraStyle: the Solara look on the program's own controls, without moving anything.

Layout is untouched: every size, margin, padding and the floating scroll bars
come from the program's original style (GlassScrollStyle over the platform
style) and from a stylesheet with the original box metrics. Only the drawing
changes:

* Controls the stylesheet sizes (push / tool buttons, text fields, combo and
  spin boxes, tabs) get transparent stylesheet colours, and their Solara surface
  is painted underneath in their paint event (``SolaraUnderlay``): raised
  buttons, wells for fields, the selected tab raised, hover / pressed / checked /
  focus / disabled states, primary buttons on the accent.
* Controls the stylesheet leaves alone (check boxes, radio buttons, sliders,
  progress bars, scroll bars) are drawn here, inside the original geometry.

Mode ``off`` draws exactly like the original program.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QLineEdit, QProxyStyle, QPushButton,
    QStyle, QStyleOptionSlider, QStyleOptionViewItem, QTabBar, QToolBar, QToolButton, QWidget,
)

from app.solara.engine import engine
from app.solara.frames import G3Frames, is_plot
from app.solara.geometry import button_radius, control_radius, g3_path
from app.solara.light import L1, L2
from app.solara.paint import paint_raised, paint_well

State = QStyle.StateFlag
PE, CE, CC, SC = QStyle.PrimitiveElement, QStyle.ControlElement, QStyle.ComplexControl, QStyle.SubControl
_UNDERLAID = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QTabBar)


def _flat_tool(widget) -> bool:
    if not isinstance(widget, QToolButton):
        return False
    if widget.autoRaise() or widget.property("lvFlat"):
        return True
    parent = widget.parentWidget()
    while parent is not None and not parent.isWindow():
        if isinstance(parent, QToolBar) or parent.objectName() == "browserGlassToolbar":
            return True
        parent = parent.parentWidget()
    return False


def _focus_ring(painter, rect: QRectF, scale: float, palette) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ring = QColor(palette.accent)
    ring.setAlphaF(0.85)
    painter.setPen(QPen(ring, 1.6))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(g3_path(rect.adjusted(0.8, 0.8, -0.8, -0.8), max(scale - 0.8, 0)))
    painter.restore()


DISABLED_OPACITY = 0.45     # v1.0.11: wells of disabled fields / drop-downs are faded

class SolaraUnderlay(QObject):
    """Paints the Solara surface of a control just before the control paints itself."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.seconds = 0.0
        self.calls = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.Paint or not engine().active or not isinstance(obj, QWidget):
            return False
        started = time.perf_counter()
        painter = QPainter(obj)
        try:
            self._paint(obj, painter)
        finally:
            painter.end()
        self.seconds += time.perf_counter() - started
        self.calls += 1
        return False                                        # the control then paints its text / icon

    def _paint(self, widget: QWidget, painter: QPainter) -> None:
        light = engine()
        state, palette, density = light.state, light.palette, light.density
        rect = QRectF(widget.rect())
        enabled = widget.isEnabled()
        if isinstance(widget, QTabBar):
            cursor = widget.mapFromGlobal(QCursor.pos())
            hover = widget.tabAt(cursor) if widget.underMouse() else -1
            for index in range(widget.count()):
                tab = QRectF(widget.tabRect(index)).adjusted(2, 2, -2, -2)
                scale = button_radius(tab.width(), tab.height())
                if index == widget.currentIndex():
                    paint_raised(painter, tab, scale, L2, state, palette, density=density)
                elif index == hover:
                    paint_raised(painter, tab, scale, 0.0, state, palette, density=density, hover=True, shadow=False)
            return
        if isinstance(widget, QLineEdit):
            if isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox)):
                return                                       # the box around it paints the well
            if not widget.hasFrame():
                return
            body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            scale = control_radius(body.width(), body.height())
            if not enabled:
                painter.setOpacity(DISABLED_OPACITY)         # v1.0.11: a disabled field looks off
            paint_well(painter, body, scale, state, palette, palette.field, density=density)
            if widget.hasFocus():
                _focus_ring(painter, body, scale, palette)
            return
        if isinstance(widget, (QComboBox, QAbstractSpinBox)):
            body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            scale = control_radius(body.width(), body.height())
            if not enabled:
                painter.setOpacity(DISABLED_OPACITY)
            paint_well(painter, body, scale, state, palette, palette.field, density=density)
            if widget.hasFocus() or (widget.focusProxy() is not None and widget.focusProxy().hasFocus()):
                _focus_ring(painter, body, scale, palette)
            return
        if isinstance(widget, (QPushButton, QToolButton)):
            if widget.objectName() == "appearanceToggle":
                return
            flat = _flat_tool(widget)
            body = rect.adjusted(1.0, 1.0, -1.0, -2.0) if not flat else rect.adjusted(1.0, 1.0, -1.0, -1.0)
            scale = button_radius(body.width(), body.height())
            if widget.width() <= widget.height() + 8 and flat:
                scale = min(body.width(), body.height()) / 2
            down = widget.isDown()
            checked = widget.isCheckable() and widget.isChecked()
            hover = widget.underMouse() and enabled
            primary = isinstance(widget, QPushButton) and (widget.isDefault() or bool(widget.property("primary")))
            if down and enabled:
                paint_well(painter, body, scale, state, palette, density=density)
            elif flat:
                if checked:
                    paint_raised(painter, body, scale, L2, state, palette, density=density)
                elif hover:
                    paint_raised(painter, body, scale, 0.0, state, palette, density=density, hover=True, shadow=False)
            else:
                paint_raised(painter, body, scale, (L2 if checked else 1.0) if enabled else 0.0, state, palette,
                             density=density, hover=hover, accent=primary and enabled, disabled=not enabled)
            if widget.hasFocus() and widget.focusPolicy() & Qt.FocusPolicy.TabFocus and not flat:
                _focus_ring(painter, body, scale, palette)


def paint_underlay(widget: QWidget, painter: QPainter) -> None:
    """For code that paints a control itself and swallows its Paint event (e.g. the translated drop-down):
    draw the Solara well / surface first, as the underlay filter would have."""
    app = QApplication.instance()
    style = app.style() if app is not None else None
    underlay = getattr(style, "underlay", None)
    if isinstance(underlay, SolaraUnderlay) and engine().active:
        underlay._paint(widget, painter)
    elif isinstance(underlay, SolaraUnderlay):
        from app.solara.frames import paint_glass_control

        painter.save()
        paint_glass_control(widget, painter)
        painter.restore()


class SolaraStyle(QProxyStyle):
    def __init__(self):
        from PySide6.QtWidgets import QStyleFactory

        from app.gui.glass_scrollbars import GlassScrollStyle

        app = QApplication.instance()
        native = QStyleFactory.create(app.style().name()) if app is not None and app.style() is not None else None
        base = GlassScrollStyle(native)
        super().__init__(base)                           # exactly the program's own geometry and scroll bars
        self._base_refs = (native, base)                 # Python keeps them alive as long as this style
        self._light = engine()
        self.underlay = SolaraUnderlay(self)
        self.frames = G3Frames(self)                     # G3 containers / popups / glass controls, both modes
        self._pending = False
        self._light.frame.connect(self._on_light)
        self.paint_seconds = 0.0
        self.paint_calls = 0
        self.repaint_ms: list[float] = []

    @property
    def on(self) -> bool:
        return self._light.active

    def _on_light(self, _state) -> None:
        if self._pending or not self.on:
            return
        self._pending = True
        QTimer.singleShot(33, self._repaint_windows)

    def _repaint_windows(self) -> None:
        self._pending = False
        app = QApplication.instance()
        if app is None:
            return
        started = time.perf_counter()
        for window in app.topLevelWidgets():
            if window.isVisible():
                window.update()
        self.repaint_ms.append((time.perf_counter() - started) * 1000.0)
        if len(self.repaint_ms) > 400:
            del self.repaint_ms[:200]

    def _timed(self, function, *args):
        started = time.perf_counter()
        try:
            return function(*args)
        finally:
            self.paint_seconds += time.perf_counter() - started
            self.paint_calls += 1

    # -- setup: only adds the underlay, never changes size ---------------------------------------
    def polish(self, target):  # noqa: D401
        if isinstance(target, QWidget) and isinstance(target, _UNDERLAID):
            target.installEventFilter(self.underlay)
            target.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if isinstance(target, QWidget):
            self.frames.polish(target)
        return super().polish(target)

    def unpolish(self, target):  # noqa: D401
        if isinstance(target, QWidget) and isinstance(target, _UNDERLAID):
            target.removeEventFilter(self.underlay)
        if isinstance(target, QWidget):
            self.frames.unpolish(target)
        return super().unpolish(target)

    # -- drawing of the controls the stylesheet leaves alone ----------------------------------------
    def drawPrimitive(self, element, option, painter, widget=None):  # noqa: N802
        if element == PE.PE_FrameFocusRect and isinstance(widget, QAbstractItemView):
            return None                                  # a square dotted box around the current row: the capsule shows it
        if element in (PE.PE_PanelItemViewItem, PE.PE_PanelItemViewRow) and isinstance(option, QStyleOptionViewItem) \
                and option.state & State.State_Selected and not (widget is not None and is_plot(widget)):
            if element == PE.PE_PanelItemViewRow:          # the row behind the cells: no square band
                plain = QStyleOptionViewItem(option)
                plain.state &= ~State.State_Selected
                return super().drawPrimitive(element, plain, painter, widget)
            return self._selected_item(option, painter)
        if self.on and element == PE.PE_IndicatorCheckBox:
            return self._timed(self._check, option, painter)
        if self.on and element == PE.PE_IndicatorRadioButton:
            return self._timed(self._radio, option, painter)
        return super().drawPrimitive(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):  # noqa: N802
        if self.on and element == CE.CE_ProgressBarGroove:
            rect = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
            light = self._light
            return self._timed(paint_well, painter, rect, min(rect.height() / 2, 10.0), light.state, light.palette)
        if self.on and element == CE.CE_ProgressBarContents:
            return self._timed(self._progress, option, painter)
        return super().drawControl(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):  # noqa: N802
        if self.on and control == CC.CC_ScrollBar and isinstance(option, QStyleOptionSlider):
            return self._timed(self._scroll, option, painter, widget)
        if self.on and control == CC.CC_Slider and isinstance(option, QStyleOptionSlider):
            return self._timed(self._slider, option, painter, widget)
        return super().drawComplexControl(control, option, painter, widget)

    def _selected_item(self, option, painter) -> None:
        """A selected row is one G3 capsule: the first cell rounds its left end, the last its right."""
        if option.backgroundBrush.style() != Qt.BrushStyle.NoBrush:
            painter.fillRect(option.rect, option.backgroundBrush)
        group = QPalette.ColorGroup.Normal if option.state & State.State_Enabled else QPalette.ColorGroup.Disabled
        if group == QPalette.ColorGroup.Normal and not option.state & State.State_Active:
            group = QPalette.ColorGroup.Inactive
        cell = QRectF(option.rect)
        row = cell.adjusted(0, 1, 0, -1)
        reach = cell.width() + 40
        position = option.viewItemPosition
        Position = QStyleOptionViewItem.ViewItemPosition
        if position == Position.Beginning:
            shape = row.adjusted(2, 0, reach, 0)
        elif position == Position.End:
            shape = row.adjusted(-reach, 0, -2, 0)
        elif position == Position.Middle:
            shape = row.adjusted(-reach, 0, reach, 0)
        elif position == Position.OnlyOne:
            shape = row.adjusted(2, 0, -2, 0)
        else:                                           # table cells
            shape = row.adjusted(1, 0, -1, 0)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(cell)
        painter.fillPath(g3_path(shape, control_radius(shape.width(), shape.height())),
                         option.palette.brush(group, QPalette.ColorRole.Highlight))
        painter.restore()

    def _indicator(self, option, size=15) -> QRectF:
        size = min(option.rect.width(), option.rect.height(), size)
        return QRectF(option.rect.x() + (option.rect.width() - size) / 2,
                      option.rect.y() + (option.rect.height() - size) / 2, size, size)

    def _check(self, option, painter):
        light = self._light
        rect = self._indicator(option)
        on, partial = option.state & State.State_On, option.state & State.State_NoChange
        enabled = bool(option.state & State.State_Enabled)
        if on or partial:
            paint_raised(painter, rect, 4.0, L1, light.state, light.palette, density=light.density, accent=True,
                         disabled=not enabled)
        else:
            paint_well(painter, rect, 4.0, light.state, light.palette, light.palette.field, density=light.density)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        if on:
            path = QPainterPath(QPointF(rect.left() + rect.width() * 0.25, rect.top() + rect.height() * 0.53))
            path.lineTo(QPointF(rect.left() + rect.width() * 0.43, rect.top() + rect.height() * 0.71))
            path.lineTo(QPointF(rect.left() + rect.width() * 0.76, rect.top() + rect.height() * 0.30))
            painter.drawPath(path)
        elif partial:
            y = rect.center().y()
            painter.drawLine(QPointF(rect.left() + 4, y), QPointF(rect.right() - 4, y))
        painter.restore()
        if option.state & State.State_HasFocus:
            _focus_ring(painter, rect, 4.0, light.palette)

    def _radio(self, option, painter):
        light = self._light
        rect = self._indicator(option)
        paint_well(painter, rect, rect.width() / 2, light.state, light.palette, light.palette.field,
                   density=light.density)
        if option.state & State.State_On:
            dot = rect.adjusted(rect.width() * 0.25, rect.width() * 0.25, -rect.width() * 0.25, -rect.width() * 0.25)
            paint_raised(painter, dot, dot.width() / 2, L1, light.state, light.palette, density=light.density,
                         accent=True)

    def _progress(self, option, painter):
        light = self._light
        if option.maximum <= option.minimum:
            return
        fraction = (option.progress - option.minimum) / max(option.maximum - option.minimum, 1)
        rect = QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
        fill = QRectF(rect.x(), rect.y(), max(rect.width() * fraction, rect.height()), rect.height())
        paint_raised(painter, fill, min(fill.height() / 2, 10.0), 0.0, light.state, light.palette,
                     density=light.density, accent=True, shadow=False)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lead = QLinearGradient(QPointF(fill.right() - 14, 0), QPointF(fill.right(), 0))
        lead.setColorAt(0.0, QColor.fromRgbF(*light.state.light_f, 0.0))
        lead.setColorAt(1.0, QColor.fromRgbF(*light.state.light_f, 0.55 * light.state.rim))
        painter.setClipPath(g3_path(fill, min(fill.height() / 2, 10.0)))
        painter.fillRect(fill, lead)
        painter.restore()

    def _scroll(self, option, painter, widget):
        """Same floating bar as the original; drawn as a rail with a short raised thumb."""
        light = self._light
        if option.maximum <= option.minimum:
            return
        handle = QRectF(self.subControlRect(CC.CC_ScrollBar, option, SC.SC_ScrollBarSlider, widget))
        if handle.isEmpty():
            return
        hovering = bool(option.state & State.State_MouseOver)
        dragging = bool(option.state & State.State_Sunken) and bool(option.activeSubControls & SC.SC_ScrollBarSlider)
        if hovering or dragging:
            rail = QRectF(option.rect).adjusted(1.0, 1.0, -1.0, -1.0)
            paint_well(painter, rail, min(rail.width(), rail.height()) / 2, light.state, light.palette,
                       density=light.density)
        thumb = handle.adjusted(2.0, 2.0, -2.0, -2.0)
        paint_raised(painter, thumb, min(thumb.width(), thumb.height()) / 2, L2 if dragging else L1, light.state,
                     light.palette, density=light.density, hover=hovering)

    def _slider(self, option, painter, widget):
        light = self._light
        groove = QRectF(self.subControlRect(CC.CC_Slider, option, SC.SC_SliderGroove, widget))
        handle = QRectF(self.subControlRect(CC.CC_Slider, option, SC.SC_SliderHandle, widget))
        if option.orientation == Qt.Orientation.Horizontal:
            track = QRectF(groove.left(), groove.center().y() - 2.5, groove.width(), 5)
            fill = QRectF(track.left(), track.top(), max(handle.center().x() - track.left(), 0), 5)
        else:
            track = QRectF(groove.center().x() - 2.5, groove.top(), 5, groove.height())
            fill = QRectF(track.left(), handle.center().y(), 5, max(track.bottom() - handle.center().y(), 0))
        paint_well(painter, track, 2.5, light.state, light.palette, density=light.density)
        if fill.width() > 1 and fill.height() > 1:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            accent = QColor(light.palette.accent)
            accent.setAlphaF(0.85)
            painter.fillPath(g3_path(fill.adjusted(0.5, 0.5, -0.5, -0.5), 2.0), accent)
            painter.restore()
        size = min(handle.width(), handle.height(), 16)
        knob = QRectF(handle.center().x() - size / 2, handle.center().y() - size / 2, size, size)
        paint_raised(painter, knob, size / 2, L2 if option.state & State.State_Sunken else L1, light.state,
                     light.palette, density=light.density, hover=bool(option.state & State.State_MouseOver))


def install_solara_style(app: QApplication) -> SolaraStyle:
    style = SolaraStyle()
    app.setStyle(style)
    try:
        from app.gui.backdrop import install_plot_background

        install_plot_background()                 # v1.0.11: glass picture as the plots' bottom layer
    except Exception:
        pass
    return style


__all__ = ["SolaraStyle", "SolaraUnderlay", "install_solara_style"]
