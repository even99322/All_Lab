"""SolaraStyle：量測程式的控制項在 Solara 光源下的樣子（只在 Solara 風格啟用；經典照原本的 Fusion）。

1.0.36：從讀檔程式（LabLogViewer/main/app/solara/style.py）移植，改成 PyQt6；底層是 Fusion
（讀檔程式的玻璃捲軸、G3 外框模組沒有搬，容器的圓角由 stylesheet 給）。

* stylesheet（labmonitor.style.qss(..., solara=True)）保留原本的大小、邊距，但把按鈕、輸入框、下拉選單、
  數字框、分頁的底色變透明；``SolaraUnderlay`` 在它們自己畫之前先畫 Solara 的表面：
  凸起的按鈕（G3 連續圓角、跟著光源方向的影子）、凹下去的輸入框、選中的分頁凸起、
  hover / 按下 / 勾選 / 焦點 / 停用 / 主要按鈕（強調色）。
* stylesheet 不管的控制項在這裡畫：勾選框、圓形選項、進度條、滑桿、清單選中列（G3 膠囊）。
  捲軸照原本細的樣子（stylesheet，顏色跟著 Solara）；``_scroll`` 留著給沒有 stylesheet 的情況。
* 數據圖（pyqtgraph）不畫。
"""
from __future__ import annotations

import time

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPalette, QPen
from PyQt6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QLineEdit, QProxyStyle,
    QPushButton, QStyle, QStyleFactory, QStyleOptionSlider, QStyleOptionViewItem, QTabBar, QToolBar, QToolButton,
    QWidget,
)

from .engine import engine
from .geometry import button_radius, control_radius, g3_path
from .light import L1, L2
from .paint import paint_raised, paint_well

State = QStyle.StateFlag
PE, CE, CC, SC = QStyle.PrimitiveElement, QStyle.ControlElement, QStyle.ComplexControl, QStyle.SubControl
_UNDERLAID = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QTabBar)
DISABLED_OPACITY = 0.45


def is_plot(widget) -> bool:
    for klass in type(widget).__mro__:
        if klass.__module__.startswith("pyqtgraph"):
            return True
    return False


def _flat_tool(widget) -> bool:
    """工具列上的按鈕：平常是平的，hover 才浮起來。"""
    if not isinstance(widget, QToolButton):
        return False
    if widget.autoRaise() or widget.property("lvFlat"):
        return True
    parent = widget.parentWidget()
    while parent is not None and not parent.isWindow():
        if isinstance(parent, QToolBar):
            return True
        parent = parent.parentWidget()
    return False


def _segmented(widget) -> bool:
    """按鈕在「分段」容器裡（例如圖表格式 dB Mag / Phase / …）：容器畫凹槽，按鈕只有選中時凸起。"""
    parent = widget.parentWidget()
    return parent is not None and bool(parent.property("solaraSegmented"))


class SegmentGroove(QObject):
    """分段容器：在按鈕下面畫一條凹槽（跟分頁列一樣的挖孔）。"""

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.Paint or not engine().active or not isinstance(obj, QWidget):
            return False
        kids = [w for w in obj.findChildren(QAbstractButton) if w.parentWidget() is obj and w.isVisible()]
        if not kids:
            return False
        track = QRectF(kids[0].geometry())
        for w in kids[1:]:
            track = track.united(QRectF(w.geometry()))
        track = track.adjusted(-1.0, 0.5, 1.0, -0.5)
        light = engine()
        painter = QPainter(obj)
        try:
            scale = button_radius(track.width(), track.height())
            paint_well(painter, track, scale, light.state, light.palette, light.palette.recess, density=light.density)
            _outline(painter, track, scale, light.palette)
        finally:
            painter.end()
        return False


def _own_background(widget) -> bool:
    """自己設了底色的按鈕（例如綠色的「▶ 開始量測」、模擬模式標籤）：保留原本的顏色，不畫 Solara 表面。"""
    sheet = widget.styleSheet() or ""
    return "background" in sheet and "transparent" not in sheet


#: 量測程式加的：凹槽 / 凸起按鈕外圍一圈很淡的 G3 細邊（分隔線色），月光下也看得出哪裡能輸入、能按
OUTLINE_ALPHA = 0.75


def _outline(painter, rect: QRectF, scale: float, palette, alpha: float = OUTLINE_ALPHA) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if palette.dark:                       # 夜晚的分隔線色比背景還暗：改用很淡的文字色
        edge = QColor(palette.ink)
        edge.setAlphaF(0.20 * alpha / OUTLINE_ALPHA)
    else:
        edge = QColor(palette.seam)
        edge.setAlphaF(alpha)
    painter.setPen(QPen(edge, 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(g3_path(rect.adjusted(0.5, 0.5, -0.5, -0.5), max(scale - 0.5, 0)))
    painter.restore()


def _focus_ring(painter, rect: QRectF, scale: float, palette) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ring = QColor(palette.accent)
    ring.setAlphaF(0.85)
    painter.setPen(QPen(ring, 1.6))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(g3_path(rect.adjusted(0.8, 0.8, -0.8, -0.8), max(scale - 0.8, 0)))
    painter.restore()


class SolaraUnderlay(QObject):
    """控制項自己畫之前，先畫它的 Solara 表面。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.seconds = 0.0
        self.calls = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.Paint or not engine().active or not isinstance(obj, QWidget):
            return False
        if _own_background(obj):
            return False
        started = time.perf_counter()
        painter = QPainter(obj)
        try:
            self._paint(obj, painter)
        finally:
            painter.end()
        self.seconds += time.perf_counter() - started
        self.calls += 1
        return False                                        # 接著控制項自己畫文字 / 圖示

    def _paint(self, widget: QWidget, painter: QPainter) -> None:
        light = engine()
        state, palette, density = light.state, light.palette, light.density
        rect = QRectF(widget.rect())
        enabled = widget.isEnabled()
        if isinstance(widget, QTabBar):
            # 1.0.36（使用者要求）：分頁列是一條凹下去的槽（挖孔），選中的分頁在槽裡凸起來——像分段按鈕
            if widget.count() == 0:
                return
            track = QRectF(widget.tabRect(0))
            for index in range(1, widget.count()):
                track = track.united(QRectF(widget.tabRect(index)))
            track = track.adjusted(0.5, 0.5, -0.5, -0.5)
            track_scale = button_radius(track.width(), track.height())
            paint_well(painter, track, track_scale, state, palette, palette.recess, density=density)
            _outline(painter, track, track_scale, palette)
            cursor = widget.mapFromGlobal(QCursor.pos())
            hover = widget.tabAt(cursor) if widget.underMouse() else -1
            for index in range(widget.count()):
                tab = QRectF(widget.tabRect(index)).adjusted(3, 3, -3, -3)
                scale = button_radius(tab.width(), tab.height())
                if index == widget.currentIndex():
                    paint_raised(painter, tab, scale, L2, state, palette, density=density)
                elif index == hover:
                    paint_raised(painter, tab, scale, 0.0, state, palette, density=density, hover=True, shadow=False)
            return
        if isinstance(widget, QLineEdit):
            if isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox)):
                return                                       # 外面的數字框 / 下拉選單畫凹槽
            if not widget.hasFrame():
                return
            body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            scale = control_radius(body.width(), body.height())
            if not enabled:
                painter.setOpacity(DISABLED_OPACITY)
            paint_well(painter, body, scale, state, palette, palette.field, density=density)
            _outline(painter, body, scale, palette)
            if widget.hasFocus():
                _focus_ring(painter, body, scale, palette)
            return
        if isinstance(widget, (QComboBox, QAbstractSpinBox)):
            body = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            scale = control_radius(body.width(), body.height())
            if not enabled:
                painter.setOpacity(DISABLED_OPACITY)
            paint_well(painter, body, scale, state, palette, palette.field, density=density)
            _outline(painter, body, scale, palette)
            if widget.hasFocus() or (widget.focusProxy() is not None and widget.focusProxy().hasFocus()):
                _focus_ring(painter, body, scale, palette)
            return
        if isinstance(widget, (QPushButton, QToolButton)) and _segmented(widget):
            body = rect.adjusted(2.0, 2.0, -2.0, -2.0)
            scale = button_radius(body.width(), body.height())
            if widget.isCheckable() and widget.isChecked():
                paint_raised(painter, body, scale, L2, state, palette, density=density, disabled=not enabled)
            elif widget.underMouse() and enabled:
                paint_raised(painter, body, scale, 0.0, state, palette, density=density, hover=True, shadow=False)
            return
        if isinstance(widget, (QPushButton, QToolButton)):
            flat = _flat_tool(widget)
            body = rect.adjusted(1.0, 1.0, -1.0, -2.0) if not flat else rect.adjusted(1.0, 1.0, -1.0, -1.0)
            scale = button_radius(body.width(), body.height())
            if widget.width() <= widget.height() + 8 and flat:
                scale = min(body.width(), body.height()) / 2
            down = widget.isDown()
            checked = widget.isCheckable() and widget.isChecked()
            hover = widget.underMouse() and enabled
            primary = bool(widget.property("primary")) or (isinstance(widget, QPushButton) and widget.isDefault())
            if down and enabled:
                paint_well(painter, body, scale, state, palette, density=density)
            elif flat:
                if checked or (primary and enabled):
                    paint_raised(painter, body, scale, L2, state, palette, density=density,
                                 accent=primary and enabled)
                elif hover:
                    paint_raised(painter, body, scale, 0.0, state, palette, density=density, hover=True, shadow=False)
            else:
                paint_raised(painter, body, scale, (L2 if checked else 1.0) if enabled else 0.0, state, palette,
                             density=density, hover=hover, accent=primary and enabled, disabled=not enabled)
                if not (primary and enabled):
                    _outline(painter, body, scale, palette, OUTLINE_ALPHA * (1.0 if enabled else 0.5))
            if widget.hasFocus() and widget.focusPolicy() & Qt.FocusPolicy.TabFocus and not flat:
                _focus_ring(painter, body, scale, palette)


class SolaraStyle(QProxyStyle):
    def __init__(self):
        super().__init__(QStyleFactory.create("Fusion"))   # 大小、間距跟原本的 Fusion 一樣
        self._light = engine()
        self.underlay = SolaraUnderlay(self)
        self.groove = SegmentGroove(self)
        self._pending = False
        self._light.frame.connect(self._on_light)
        self.paint_seconds = 0.0
        self.paint_calls = 0

    @property
    def on(self) -> bool:
        return self._light.active

    def _on_light(self, _state) -> None:
        """光源移動（切換模式時的滑行、每分鐘的新時刻）：影子跟著動，視窗重畫。"""
        if self._pending or not self.on:
            return
        self._pending = True
        QTimer.singleShot(33, self._repaint_windows)

    def _repaint_windows(self) -> None:
        self._pending = False
        app = QApplication.instance()
        if app is None:
            return
        for window in app.topLevelWidgets():
            if window.isVisible():
                window.update()

    def _timed(self, function, *args) -> None:
        """PyQt6 的 draw*() 只能回傳 None（PySide6 不檢查）：繪圖函式的回傳值不往外傳。"""
        started = time.perf_counter()
        try:
            function(*args)
        finally:
            self.paint_seconds += time.perf_counter() - started
            self.paint_calls += 1

    # -- 只加上底層表面，不改大小 --------------------------------------------------------------------
    def polish(self, target, *args):  # noqa: D401
        if isinstance(target, QWidget) and isinstance(target, _UNDERLAID):
            target.installEventFilter(self.underlay)
            target.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if isinstance(target, QWidget) and target.property("solaraSegmented"):
            target.installEventFilter(self.groove)
        return super().polish(target, *args) if args else super().polish(target)

    def unpolish(self, target):  # noqa: D401
        if isinstance(target, QWidget) and isinstance(target, _UNDERLAID):
            target.removeEventFilter(self.underlay)
        if isinstance(target, QWidget) and target.property("solaraSegmented"):
            target.removeEventFilter(self.groove)
        return super().unpolish(target)

    # -- stylesheet 不管的控制項 ---------------------------------------------------------------------
    def drawPrimitive(self, element, option, painter, widget=None):  # noqa: N802
        if element == PE.PE_FrameFocusRect and isinstance(widget, QAbstractItemView):
            return                                       # 目前列的虛線框：膠囊已經表示了
        if element in (PE.PE_PanelItemViewItem, PE.PE_PanelItemViewRow) and isinstance(option, QStyleOptionViewItem) \
                and option.state & State.State_Selected and not (widget is not None and is_plot(widget)):
            if element == PE.PE_PanelItemViewRow:
                plain = QStyleOptionViewItem(option)
                plain.state &= ~State.State_Selected
                super().drawPrimitive(element, plain, painter, widget)
                return
            self._selected_item(option, painter)
            return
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
        """選中的一列是一個 G3 膠囊：第一格圓左端、最後一格圓右端。"""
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
        else:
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
        if fraction <= 0:
            return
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
        """細長的軌道＋凸起的短拇指（hover / 拖曳時才看得到軌道）。"""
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


_STYLE: "SolaraStyle | None" = None


def current() -> "SolaraStyle | None":
    """目前裝著的 SolaraStyle（app.style() 在有 stylesheet 時會被 Qt 包一層，不能拿來判斷）。"""
    return _STYLE


def install(app: QApplication) -> SolaraStyle:
    """Solara：換成 SolaraStyle（已經裝了就不重裝——重裝會讓所有元件重新 polish，很慢）。"""
    global _STYLE
    if _STYLE is None:
        _STYLE = SolaraStyle()
        app.setStyle(_STYLE)
    return _STYLE


def uninstall(app: QApplication) -> None:
    """經典：換回原本的 Fusion。"""
    global _STYLE
    if _STYLE is not None:
        _STYLE = None
        app.setStyle("Fusion")
