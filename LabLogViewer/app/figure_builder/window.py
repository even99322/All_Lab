"""Scientific Figure Builder window (runs in its own process; see process.py)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSlider, QSpinBox, QSplitter, QStackedWidget,
    QTableWidget, QTableWidgetItem, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from app.figure_builder import render
from app.figure_builder.scene import (
    ENVELOPE_PRESETS, WAVE_SHAPES, WAVE_SWINGS, Coil, Projection, Scene, Wave, Yig, check_equation, set_wave_peak,
    set_wave_preset, sine_equation, wave_base_point,
    wave_peak_amplitudes, wave_peak_positions, wave_point_3d, wave_up,
)

HANDLE = 7
PEAK_HANDLE = 5
MIN_SCALE = 0.05
SELECT_PAD = 3
UNDO_LIMIT = 60
PORTRAIT_PLOT_ASPECT = 1.25      # v1.0.11 portrait screens: the figure on top, at most width : height = 1.25
PORTRAIT_FIELD_WIDTH = 360       # settings fields stop growing on a wide portrait panel


def _text(localizer, key: str) -> str:
    return localizer.text(key) if localizer is not None else key


def _segment_distance(a: QPointF, b: QPointF, p: QPointF) -> float:
    ax, ay, bx, by, px, py = a.x(), a.y(), b.x(), b.y(), p.x(), p.y()
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class ColorButton(QPushButton):
    colorChosen = Signal(str)

    def __init__(self, color: str = "#000000", parent=None):
        super().__init__(parent)
        self.setFixedWidth(64)
        self.clicked.connect(self._choose)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        self._color = QColor(color).name().upper()
        self.setText(self._color)
        text = "#000000" if QColor(self._color).lightness() > 140 else "#FFFFFF"
        edge = "rgba(0,0,0,0.28)" if QColor(self._color).lightness() > 140 else "rgba(255,255,255,0.30)"
        self.setStyleSheet(f"background:{self._color}; color:{text}; border:1px solid {edge}; "
                           "border-radius:4px; padding:2px;")

    def color(self) -> str:
        return self._color

    def _choose(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._color), self)
        if chosen.isValid():
            self.set_color(chosen.name())
            self.colorChosen.emit(self._color)


class EquationField(QWidget):
    """A wave equation f(t): the text, a hint, and the reason when it cannot be used (v1.0.11)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.line = QLineEdit()
        self.line.setObjectName("waveEquation")
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: rgba(128, 128, 128, 0.95); font-size: 11px;")
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color:#C62828; font-size: 11px;")
        self.error.hide()
        layout.addWidget(self.line)
        layout.addWidget(self.hint)
        layout.addWidget(self.error)

    def setValue(self, text: str) -> None:  # noqa: N802 - same name as the spin boxes beside it
        with QSignalBlocker(self.line):
            self.line.setText(text)
        self.set_error(None)

    def set_error(self, reason: str | None) -> None:
        self.error.setText(reason or "")
        self.error.setVisible(bool(reason))
        self.line.setStyleSheet("border: 1px solid #C62828; border-radius: 4px;" if reason else "")


# -- canvas ---------------------------------------------------------------------------------------
class FigureCanvas(QWidget):
    """Draws the scene; drag YIG / coils on the board, move and freely resize sine waves,
    drag empty space to turn the view."""

    changed = Signal()              # scene edited (commit point for undo)
    selection_changed = Signal(object)
    camera_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("figureCanvas")
        self.setMouseTracking(True)
        self.setMinimumSize(420, 320)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.scene: Scene | None = None
        self.selected = None
        self.background = QColor("#FFFFFF")
        self._frame = None
        self._drag = None

    def set_scene(self, scene: Scene | None) -> None:
        self.scene = scene
        self._frame = None
        self._drag = None
        self.select(None)
        self.update()

    def fit_view(self) -> None:
        self._frame = None
        self.update()

    def fit_if_outside(self) -> None:
        """Zoom out to the whole figure when part of it is outside the view (e.g. a coil just added);
        otherwise keep the view as it is."""
        frame = self._frame
        if self.scene is None or frame is None:
            self.fit_view()
            return
        self.scene.update_levels()
        minx, miny, maxx, maxy = render.scene_bounds(self.scene, Projection(self.scene.camera))
        left, top = frame.figure(frame.rect.left(), frame.rect.top())
        right, bottom = frame.figure(frame.rect.right(), frame.rect.bottom())
        slack = 1e-6 * max(right - left, top - bottom, 1e-9)
        if minx < left - slack or maxx > right + slack or miny < bottom - slack or maxy > top + slack:
            self.fit_view()

    def select(self, item) -> None:
        self.selected = item
        self.selection_changed.emit(item)
        self.update()

    # -- painting ---------------------------------------------------------------------------
    def paintEvent(self, _event):  # noqa: N802 - Qt API spelling
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.background)
        if self.scene is None:
            painter.setPen(self.palette().color(self.palette().ColorRole.PlaceholderText))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.property("emptyText") or "")
            return
        rect = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        # Keep the same view when editing objects or adding a tall wave.
        hold = self._frame if self._frame is not None and self._frame.rect == rect else None
        frame = render.draw_scene(painter, self.scene, rect, None, frame=hold)
        self._frame = frame
        self._draw_selection(painter, frame)

    def _draw_selection(self, painter: QPainter, frame) -> None:
        if self.selected is None or self.scene is None:
            return
        pen = QPen(self.palette().color(self.palette().ColorRole.Highlight), 1.4, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        rect = self.item_rect(self.selected, frame)
        if rect is None:
            return
        painter.drawRect(rect)
        painter.setPen(QPen(self.palette().color(self.palette().ColorRole.Highlight), 1))
        painter.setBrush(self.palette().color(self.palette().ColorRole.Base))
        for point in self._selection_handles(self.selected, rect, frame).values():
            painter.drawRect(QRectF(point.x() - HANDLE / 2, point.y() - HANDLE / 2, HANDLE, HANDLE))
        if isinstance(self.selected, Wave):
            painter.setBrush(self.palette().color(self.palette().ColorRole.Highlight))
            for point in self._peak_handles(self.selected, frame, Projection(self.scene.camera)):
                painter.drawEllipse(point, PEAK_HANDLE, PEAK_HANDLE)

    def item_rect(self, item, frame) -> QRectF | None:
        proj = Projection(self.scene.camera)
        if isinstance(item, Yig):
            center, radius, _ground = render.yig_screen(self.scene, item, proj, frame)
            return QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius).adjusted(-SELECT_PAD, -SELECT_PAD, SELECT_PAD, SELECT_PAD)
        if isinstance(item, Coil):
            heights = render.coil_turn_heights(self.scene, item)
            top = frame.point(*proj.project(item.x, item.y, heights[0]))
            bottom = frame.point(*proj.project(item.x, item.y, heights[-1]))
            rx = item.radius * frame.scale
            ry = rx * proj.sp + item.wire * frame.scale
            return QRectF(top.x() - rx, top.y() - ry, 2 * rx, bottom.y() - top.y() + 2 * ry).adjusted(-SELECT_PAD, -SELECT_PAD, SELECT_PAD, SELECT_PAD)
        if isinstance(item, Wave) and item.mode == "3d":
            points = render.wave_points(item, frame, 80, Projection(self.scene.camera))
            xs, ys = [p.x() for p in points], [p.y() for p in points]
            return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-SELECT_PAD, -SELECT_PAD, SELECT_PAD, SELECT_PAD)
        if isinstance(item, Wave):
            a = frame.box_point(item.x, item.y)
            b = frame.box_point(item.x + item.w, item.y + item.h)
            return QRectF(a, b).normalized()
        return None

    @staticmethod
    def _handles(rect: QRectF) -> dict[str, QPointF]:
        cx, cy = rect.center().x(), rect.center().y()
        return {"nw": rect.topLeft(), "n": QPointF(cx, rect.top()), "ne": rect.topRight(),
                "e": QPointF(rect.right(), cy), "se": rect.bottomRight(), "s": QPointF(cx, rect.bottom()),
                "sw": rect.bottomLeft(), "w": QPointF(rect.left(), cy)}

    # -- hit testing ------------------------------------------------------------------------
    def item_at(self, point: QPointF):
        if self.scene is None or self._frame is None:
            return None
        frame = self._frame
        for wave in reversed(self.scene.waves):
            # a wave is picked on its line (anywhere in its box only when nothing else is there),
            # so it never hides the YIG or coils under its box
            line = render.wave_points(wave, frame, 120, Projection(self.scene.camera))
            if any(math.dist((p.x(), p.y()), (point.x(), point.y())) <= 6 for p in line) or \
                    any(_segment_distance(a, b, point) <= 6 for a, b in zip(line, line[1:])):
                return wave
        proj = Projection(self.scene.camera)
        for yig in sorted(self.scene.yigs, key=lambda y: -proj.depth(y.x, y.y, 0)):
            center, radius, _ = render.yig_screen(self.scene, yig, proj, frame)
            if math.dist((center.x(), center.y()), (point.x(), point.y())) <= radius + 3:
                return yig
        for coil in self.scene.coils:
            if self.item_rect(coil, frame).contains(point):
                return coil
        if isinstance(self.selected, Wave) and self.item_rect(self.selected, frame).contains(point):
            return self.selected
        return None

    def _selection_handles(self, item, rect: QRectF, frame) -> dict[str, QPointF]:
        if getattr(item, "locked", False):
            return {}
        if isinstance(item, Wave) and item.mode == "3d":
            proj = Projection(self.scene.camera)
            return {"p0": frame.point(*proj.project(*item.p0)), "p1": frame.point(*proj.project(*item.p1))}
        return self._handles(rect)

    @staticmethod
    def _peak_handles(wave: Wave, frame, proj: Projection) -> list[QPointF]:
        if wave.mode == "3d":
            return [frame.point(*proj.project(*wave_point_3d(wave, t))) for t in wave_peak_positions(wave)]
        centre = wave.y + wave.h / 2
        return [frame.box_point(wave.x + wave.w * t, centre - wave.h / 2 * a)
                for t, a in zip(wave_peak_positions(wave), wave_peak_amplitudes(wave))]

    def _peak_at(self, point: QPointF) -> int | None:
        if not isinstance(self.selected, Wave) or self._frame is None:
            return None
        for index, handle in enumerate(self._peak_handles(self.selected, self._frame,
                                                       Projection(self.scene.camera))):
            if math.dist((handle.x(), handle.y()), (point.x(), point.y())) <= PEAK_HANDLE + 3:
                return index
        return None

    def _handle_at(self, point: QPointF) -> str | None:
        if self.selected is None or self._frame is None:
            return None
        if self.item_rect(self.selected, self._frame) is None:
            return None
        rect = self.item_rect(self.selected, self._frame)
        for name, handle in self._selection_handles(self.selected, rect, self._frame).items():
            if abs(handle.x() - point.x()) <= HANDLE and abs(handle.y() - point.y()) <= HANDLE:
                return name
        return None

    # -- mouse ------------------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802 - Qt API spelling
        if self.scene is None or event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position()
        peak = self._peak_at(point)
        if peak is not None:
            self._drag = ("peak", self.selected, peak, point, None)
            return
        handle = self._handle_at(point)
        if handle is not None:
            if isinstance(self.selected, Wave) and self.selected.mode == "3d":
                self._drag = ("end", self.selected, handle, point, list(getattr(self.selected, handle)))
            elif isinstance(self.selected, Wave):
                self._drag = ("resize", self.selected, handle, point, (self.selected.x, self.selected.y,
                                                                      self.selected.w, self.selected.h))
            else:
                self._drag = ("scale", self.selected, handle, point, self._scale_origin(self.selected, handle))
            return
        item = self.item_at(point)
        self.select(item)
        if item is None:
            camera = self.scene.camera
            self._drag = ("orbit", None, None, point, (camera.elevation, camera.azimuth))
        elif getattr(item, "locked", False):
            return
        elif isinstance(item, Wave) and item.mode == "3d":
            self._drag = ("move_wave3d", item, None, point, (list(item.p0), list(item.p1)))
        elif isinstance(item, Wave):
            self._drag = ("move_wave", item, None, point, (item.x, item.y))
        else:
            self._drag = ("move", item, None, point, (item.x, item.y))

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt API spelling
        point = event.position()
        if self._drag is None:
            handle = self._handle_at(point)
            if self._peak_at(point) is not None:
                self.setCursor(Qt.CursorShape.SizeVerCursor)
                return
            cursors = {"n": Qt.CursorShape.SizeVerCursor, "s": Qt.CursorShape.SizeVerCursor,
                       "e": Qt.CursorShape.SizeHorCursor, "w": Qt.CursorShape.SizeHorCursor,
                       "nw": Qt.CursorShape.SizeFDiagCursor, "se": Qt.CursorShape.SizeFDiagCursor,
                       "ne": Qt.CursorShape.SizeBDiagCursor, "sw": Qt.CursorShape.SizeBDiagCursor,
                       "p0": Qt.CursorShape.SizeAllCursor, "p1": Qt.CursorShape.SizeAllCursor}
            if handle:
                self.setCursor(cursors[handle])
            elif self.item_at(point) is not None:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        kind, item, handle, start, original = self._drag
        frame = self._frame
        if kind == "orbit":
            camera = self.scene.camera
            camera.azimuth = (original[1] + (point.x() - start.x()) * 0.4) % 360
            camera.elevation = max(5.0, min(90.0, original[0] + (point.y() - start.y()) * 0.3))
            self._frame = None
            self.camera_changed.emit()
        elif kind == "move":
            proj = Projection(self.scene.camera)
            x, y = proj.unproject(*frame.figure(point.x(), point.y()), 0)
            sx, sy = proj.unproject(*frame.figure(start.x(), start.y()), 0)
            item.x, item.y = original[0] + (x-sx), original[1] + (y-sy)
        elif kind == "move_wave":
            du, dv = frame.box_uv(point.x(), point.y())
            su, sv = frame.box_uv(start.x(), start.y())
            item.x, item.y = original[0] + du - su, original[1] + dv - sv
        elif kind == "resize":
            self.resize_wave(item, handle, point, original)
        elif kind == "peak" and item.mode == "3d":
            proj = Projection(self.scene.camera)
            t = wave_peak_positions(item)[handle]
            base = frame.point(*proj.project(*wave_base_point(item, t)))
            tip = frame.point(*proj.project(*(b + u * item.amplitude for b, u in
                                              zip(wave_base_point(item, t), wave_up(item)))))
            ux, uy = tip.x() - base.x(), tip.y() - base.y()
            norm = ux * ux + uy * uy
            set_wave_peak(item, handle, ((point.x() - base.x()) * ux + (point.y() - base.y()) * uy) / norm
                          if norm > 1e-9 else 1.0)
        elif kind == "peak":
            centre = item.y + item.h / 2
            _u, v = frame.box_uv(point.x(), point.y())
            set_wave_peak(item, handle, (centre - v) / (item.h / 2) if item.h else 1.0)
        elif kind == "end":
            proj = Projection(self.scene.camera)
            X, Y = frame.figure(point.x(), point.y())
            SX, SY = frame.figure(start.x(), start.y())
            end = item.p0 if handle == "p0" else item.p1
            x, y = proj.project(*original)
            new_xy = proj.unproject(x+X-SX, y+Y-SY, end[2])
            other = item.p1 if handle == "p0" else item.p0
            if math.dist((*new_xy, end[2]), other) > 1e-8:
                end[0], end[1] = new_xy
        elif kind == "move_wave3d":
            proj = Projection(self.scene.camera)
            X, Y = frame.figure(point.x(), point.y())
            SX, SY = frame.figure(start.x(), start.y())
            z = original[0][2]
            x1, y1 = proj.unproject(X, Y, z)
            x0, y0 = proj.unproject(SX, SY, z)
            for target, orig in ((item.p0, original[0]), (item.p1, original[1])):
                target[0], target[1] = orig[0] + x1 - x0, orig[1] + y1 - y0
        elif kind == "scale":
            self.scale_item(item, handle, point, original)
        self.update()

    _OPPOSITE = {"n": "s", "s": "n", "e": "w", "w": "e", "nw": "se", "se": "nw", "ne": "sw", "sw": "ne"}

    def move_item_to(self, item, point: QPointF) -> None:
        """Place a model object at an absolute point in the current view."""
        if self._frame is None or getattr(item, "locked", False):
            return
        projection = Projection(self.scene.camera)
        x, y = self._frame.figure(point.x(), point.y())
        z = (self.scene.yig_center_z(item) if isinstance(item, Yig)
             else render.coil_turn_heights(self.scene, item)[0])
        item.x, item.y = projection.unproject(x, y, z)

    def _scale_origin(self, item, handle: str) -> dict:
        """Everything needed to scale a YIG or coil uniformly about the handle opposite the grabbed one."""
        frame = self._frame
        rect = self.item_rect(item, frame)
        proj = Projection(self.scene.camera)
        inner = rect.adjusted(SELECT_PAD, SELECT_PAD, -SELECT_PAD, -SELECT_PAD)    # the item itself
        origin = {"rect": inner, "anchor": self._handles(inner)[self._OPPOSITE[handle]]}
        if isinstance(item, Yig):
            origin["values"] = (item.radius,)
            origin["centre"] = render.yig_screen(self.scene, item, proj, frame)[0]
        else:
            origin["values"] = (item.radius, item.wire, item.pitch, item.gap)
            origin["centre"] = frame.point(*proj.project(item.x, item.y, render.coil_turn_heights(self.scene, item)[0]))
        return origin

    def scale_item(self, item, handle: str, point: QPointF, origin: dict) -> None:
        """Uniform scale (a sphere stays a sphere, a coil keeps its shape) with the opposite side fixed."""
        frame = self._frame
        proj = Projection(self.scene.camera)
        rect, anchor, centre = origin["rect"], origin["anchor"], origin["centre"]
        point = QPointF(point.x() - SELECT_PAD * (("e" in handle) - ("w" in handle)),
                        point.y() - SELECT_PAD * (("s" in handle) - ("n" in handle)))
        sx = abs(point.x() - anchor.x()) / max(rect.width(), 1e-9)
        sy = abs(point.y() - anchor.y()) / max(rect.height(), 1e-9)
        factor = max(sx, sy) if len(handle) == 2 else (sy if handle in ("n", "s") else sx)
        factor = max(MIN_SCALE, factor)
        new_centre = QPointF(anchor.x() + (centre.x() - anchor.x()) * factor,
                             anchor.y() + (centre.y() - anchor.y()) * factor)
        X, Y = frame.figure(new_centre.x(), new_centre.y())
        if isinstance(item, Yig):
            item.radius = origin["values"][0] * factor
            z = self.scene.yig_center_z(item)
            item.x, item.y = proj.unproject(X, Y, z)
            z2 = self.scene.yig_center_z(item)
            if abs(z2 - z) > 1e-9:
                item.x, item.y = proj.unproject(X, Y, z2)
        else:
            item.radius, item.wire, item.pitch, item.gap = (v * factor for v in origin["values"])
            z = render.coil_turn_heights(self.scene, item)[0]
            item.x, item.y = proj.unproject(X, Y, z)

    def resize_wave(self, wave: Wave, handle: str, point: QPointF, original) -> None:
        """Free resize: width and height change independently (no locked aspect ratio)."""
        x, y, w, h = original
        u, v = self._frame.box_uv(point.x(), point.y())
        left, top, right, bottom = x, y, x + w, y + h
        if "w" in handle:
            left = min(u, right - 0.01)
        if "e" in handle:
            right = max(u, left + 0.01)
        if "n" in handle:
            top = min(v, bottom - 0.01)
        if "s" in handle:
            bottom = max(v, top + 0.01)
        wave.x, wave.y, wave.w, wave.h = left, top, right - left, bottom - top

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt API spelling
        if self._drag is not None:
            kind = self._drag[0]
            moved = self._drag[3] != event.position()
            self._drag = None
            self.update()
            if moved or kind == "orbit":
                self.changed.emit()
                self.selection_changed.emit(self.selected)

    def keyPressEvent(self, event):  # noqa: N802 - Qt API spelling
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selected is not None:
            self.scene.remove(self.selected)
            self.select(None)
            self.changed.emit()
            return
        super().keyPressEvent(event)


# -- window ---------------------------------------------------------------------------------------
class FigureBuilderWindow(QMainWindow):
    def __init__(self, localizer=None, parent=None):
        super().__init__(parent)
        self.localizer = localizer
        self.setObjectName("figureBuilderWindow")
        self.resize(1320, 820)
        self.scene: Scene | None = None
        self.project_path: Path | None = None
        self.cad_editor = None
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self._syncing = False
        self._coalesce_key = None
        self._coalesce_timer = QTimer(self)
        self._coalesce_timer.setSingleShot(True)
        self._coalesce_timer.setInterval(900)
        self._coalesce_timer.timeout.connect(lambda: setattr(self, "_coalesce_key", None))
        self.canvas = FigureCanvas()
        self.canvas.changed.connect(self._commit)
        self.canvas.selection_changed.connect(self._show_selection)
        self.canvas.camera_changed.connect(self._sync_camera_controls)
        splitter = QSplitter()
        splitter.addWidget(self.canvas)
        self.side = QTabWidget()
        self.side.setMinimumWidth(360)
        self.side.addTab(self._layers_tab(), "")
        self.side.addTab(self._selection_tab(), "")
        self.side.addTab(self._view_tab(), "")
        splitter.addWidget(self.side)
        splitter.setStretchFactor(0, 1)
        splitter.setSizes([900, 420])
        self.main_splitter = splitter
        splitter.splitterMoved.connect(self._on_splitter_moved)
        self._portrait = False
        self._portrait_override: bool | None = None
        self._portrait_user_sized = False
        self._landscape_sizes: list[int] = []
        self.workspaces = QStackedWidget()
        self.workspaces.addWidget(splitter)
        self.setCentralWidget(self.workspaces)
        self._build_toolbar()
        self.retranslate()
        if localizer is not None and hasattr(localizer, "language_changed"):
            localizer.language_changed.connect(self.retranslate)
        self._update_actions()

    def t(self, key: str) -> str:
        return _text(self.localizer, key)

    # -- portrait screens (v1.0.11): the figure on top, the settings below ------------------------
    def _screen_is_portrait(self) -> bool:
        if self._portrait_override is not None:
            return self._portrait_override
        screen = self.screen()
        if screen is None:
            return False
        geometry = screen.geometry()
        return geometry.height() > geometry.width()

    def _update_orientation(self) -> None:
        portrait = self._screen_is_portrait()
        if portrait == self._portrait:
            return
        self._portrait = portrait
        from app.gui.portrait import apply_portrait_margin

        apply_portrait_margin(self, portrait)       # the bottom of a portrait monitor is hard to see
        splitter = self.main_splitter
        if portrait:
            self._landscape_sizes = splitter.sizes()
        splitter.setOrientation(Qt.Orientation.Vertical if portrait else Qt.Orientation.Horizontal)
        self.side.setMinimumWidth(0 if portrait else 360)
        self.side.setMinimumHeight(240 if portrait else 0)
        # the view tab: cube beside its settings on a wide panel, above them in a narrow one
        self.view_layout.setDirection(QBoxLayout.Direction.LeftToRight if portrait
                                      else QBoxLayout.Direction.TopToBottom)
        for _page, widgets in self.editors.values():
            for _label, widget in widgets.values():
                if not isinstance(widget, (QCheckBox, ColorButton)):
                    widget.setMaximumWidth(PORTRAIT_FIELD_WIDTH if portrait else 16777215)
        if portrait:
            self._portrait_user_sized = False
            self._fit_portrait_sizes()
            QTimer.singleShot(0, self._fit_portrait_sizes)
        elif self._landscape_sizes and sum(self._landscape_sizes) > 0:
            splitter.setSizes(self._landscape_sizes)

    def _fit_portrait_sizes(self) -> None:
        if not self._portrait or self._portrait_user_sized:
            return
        splitter = self.main_splitter
        total = sum(splitter.sizes()) or splitter.height()
        if total < 400:
            return
        plot = int(max(300, splitter.width()) / PORTRAIT_PLOT_ASPECT)
        plot = min(plot, total - 240)
        splitter.setSizes([plot, total - plot])

    def _on_splitter_moved(self, *_args) -> None:
        if self._portrait:
            self._portrait_user_sized = True

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().showEvent(event)
        self._update_orientation()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().moveEvent(event)
        self._update_orientation()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().resizeEvent(event)
        if self._portrait and not self._portrait_user_sized:
            QTimer.singleShot(0, self._fit_portrait_sizes)

    # -- toolbar ----------------------------------------------------------------------------
    def _build_toolbar(self) -> None:
        bar = QToolBar()
        bar.setObjectName("figureToolbar")
        bar.setMovable(False)
        self.addToolBar(bar)
        self.figure_toolbar = bar
        self.tool_actions = {}
        for key, slot, shortcut in (
            ("open_dxf", self.choose_dxf, QKeySequence.StandardKey.Open),
            ("edit_dxf", self.edit_dxf, None),
            ("open_project", self.choose_project, None),
            ("save_project", self.save_project, QKeySequence.StandardKey.Save),
            (None, None, None),
            ("add_yig", self.add_yig, None), ("add_coil", self.add_coil, None), ("add_wave", self.add_wave, None),
            ("delete", self.delete_selected, None),
            ("fit_view", self.canvas.fit_view, None),
            (None, None, None),
            ("undo", self.undo, QKeySequence.StandardKey.Undo), ("redo", self.redo, QKeySequence.StandardKey.Redo),
            (None, None, None),
            ("export_pptx", self.choose_export_pptx, None), ("export_image", self.choose_export_image, None),
        ):
            if key is None:
                bar.addSeparator()
                continue
            action = QAction(self)
            action.triggered.connect(slot)
            if shortcut is not None:
                action.setShortcut(shortcut)
            bar.addAction(action)
            self.tool_actions[key] = action

    def retranslate(self) -> None:
        self.setWindowTitle(self.t("fig.title"))
        for key, action in self.tool_actions.items():
            action.setText(self.t(f"fig.{key}"))
        self.side.setTabText(0, self.t("fig.layers"))
        self.side.setTabText(1, self.t("fig.selection"))
        self.side.setTabText(2, self.t("fig.view"))
        if self.scene is not None:
            self._fill_layers()
        self.canvas.setProperty("emptyText", self.t("fig.empty"))
        self.layer_table.setHorizontalHeaderLabels([self.t("fig.col_show"), self.t("fig.col_layer"),
                                                    self.t("fig.col_color"), self.t("fig.col_thickness"),
                                                    self.t("fig.col_place")])
        self.move_up.setText(self.t("fig.layer_up"))
        self.move_down.setText(self.t("fig.layer_down"))
        self.elevation_label.setText(self.t("fig.elevation"))
        self.azimuth_label.setText(self.t("fig.azimuth"))
        self.background_label.setText(self.t("fig.background"))
        self.reset_view_button.setText(self.t("fig.reset_view"))
        self.fit_view_button.setText(self.t("fig.fit_view"))
        self.view_cube.setToolTip(self.t("fig.view_cube_tip"))
        self.no_selection.setText(self.t("fig.no_selection"))
        self.canvas.update()

    def _update_actions(self) -> None:
        loaded = self.scene is not None
        for key in ("save_project", "add_yig", "add_coil", "add_wave", "export_pptx", "export_image"):
            self.tool_actions[key].setEnabled(loaded)
        self.tool_actions["delete"].setEnabled(self.canvas.selected is not None)
        self.tool_actions["undo"].setEnabled(len(self._undo) > 1)
        self.tool_actions["redo"].setEnabled(bool(self._redo))

    # -- layers tab -------------------------------------------------------------------------
    def _layers_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.mode_label = QLabel()
        layout.addWidget(self.mode_label)
        self.layer_table = QTableWidget(0, 5)
        self.layer_table.setObjectName("figureLayers")
        self.layer_table.verticalHeader().hide()
        self.layer_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.layer_table.horizontalHeader().setStretchLastSection(True)
        self.layer_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.layer_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout.addWidget(self.layer_table, 1)
        row = QHBoxLayout()
        self.move_up = QPushButton()
        self.move_down = QPushButton()
        self.move_up.clicked.connect(lambda: self._move_layer(1))
        self.move_down.clicked.connect(lambda: self._move_layer(-1))
        row.addWidget(self.move_up)
        row.addWidget(self.move_down)
        row.addStretch(1)
        layout.addLayout(row)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setStyleSheet("color:#C62828;")
        layout.addWidget(self.warnings)
        return page

    def _fill_layers(self) -> None:
        self._syncing = True
        table = self.layer_table
        table.setRowCount(0)
        if self.scene is None:
            self._syncing = False
            return
        self.mode_label.setText(self.t("fig.mode_" + self.scene.mode.lower()))
        # top of the stack first (as in drawing programs)
        for layer in reversed(self.scene.layers):
            row = table.rowCount()
            table.insertRow(row)
            show = QCheckBox()
            show.setChecked(layer.visible)
            show.toggled.connect(lambda on, l=layer: self._set_layer(l, "visible", on))
            table.setCellWidget(row, 0, show)
            item = QTableWidgetItem(self._layer_title(layer))
            item.setToolTip(layer.name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row, 1, item)
            color = ColorButton(layer.color)
            color.colorChosen.connect(lambda c, l=layer: self._set_layer(l, "color", c))
            table.setCellWidget(row, 2, color)
            thickness = QDoubleSpinBox()
            thickness.setDecimals(3)
            thickness.setRange(0.001, 50.0)
            thickness.setSingleStep(0.01)
            thickness.setSuffix(" mm")
            thickness.setValue(layer.thickness)
            thickness.setFixedWidth(104)
            thickness.setEnabled(layer.placement != "through")
            thickness.valueChanged.connect(lambda v, l=layer: self._set_layer(l, "thickness", v))
            table.setCellWidget(row, 3, thickness)
            place = QComboBox()
            for value in ("stack", "same", "through"):
                place.addItem(self.t(f"fig.place_{value}"), value)
            place.setCurrentIndex(("stack", "same", "through").index(layer.placement))
            place.currentIndexChanged.connect(lambda _i, l=layer, w=place: self._set_layer(l, "placement", w.currentData()))
            table.setCellWidget(row, 4, place)
        table.resizeColumnsToContents()
        if table.rowCount():
            field = table.cellWidget(0, 3)
            table.verticalHeader().setDefaultSectionSize(max(30, field.sizeHint().height() + 6))
        header = table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)   # the whole name, never "Guide…"
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._syncing = False

    def _layer_title(self, layer) -> str:
        """Layer name in the interface language, with the DXF layer it came from: 訊號線 (g)."""
        key = "bottom_ground" if layer.key == "ground" and self.scene is not None and self.scene.mode == "CPW" \
            else layer.key
        text = self.t(f"fig.layer_{key}")
        if text == f"fig.layer_{key}":
            return layer.name
        source = re.search(r"\(([^()]*)\)\s*$", layer.name)
        return f"{text} ({source.group(1)})" if source else text

    def _set_layer(self, layer, attribute: str, value) -> None:
        if self._syncing or getattr(layer, attribute) == value:
            return
        setattr(layer, attribute, value)
        self.scene.update_levels()
        if isinstance(self.canvas.selected, Yig):
            self._show_selection(self.canvas.selected)
        self.canvas.update()
        self._commit(("layer", layer.key, attribute) if attribute == "thickness" else None)
        if attribute == "placement":
            self._fill_layers()

    def _move_layer(self, direction: int) -> None:
        """Move the selected layer up (+1) or down (-1) in the stack."""
        if self.scene is None:
            return
        row = self.layer_table.currentRow()
        if row < 0:
            return
        index = len(self.scene.layers) - 1 - row
        target = index + direction
        if not 0 <= target < len(self.scene.layers):
            return
        layers = self.scene.layers
        layers[index], layers[target] = layers[target], layers[index]
        self.scene.update_levels()
        self._fill_layers()
        self.layer_table.selectRow(len(layers) - 1 - target)
        self.canvas.update()
        self._commit()

    # -- selection tab ----------------------------------------------------------------------
    def _selection_tab(self) -> QWidget:
        self.selection_stack = QStackedWidget()
        self.no_selection = QLabel()
        self.no_selection.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_selection.setWordWrap(True)
        self.selection_stack.addWidget(self.no_selection)
        self.editors = {}
        for kind, fields in (
            ("yig", [("x", "num"), ("y", "num"), ("support_layer", "anchor"), ("z", "num"),
                     ("lift", "num"), ("locked", "bool"), ("radius", "num"), ("color", "color"), ("show_spins", "bool"), ("spins", "int"),
                     ("spin_color", "color")]),
            ("coil", [("radius", "num"), ("wire", "num"), ("turns", "int"), ("pitch", "num"), ("gap", "num"),
                      ("color", "color"), ("arrow", "bool"), ("arrow_color", "color")]),
            ("wave", [("shape", "shape"), ("equation", "equation"), ("cycles", "num"), ("phase", "num"), ("envelope_preset", "preset"), ("amplitude", "num"),
                      ("swing", "swing"),
                      ("p0x", "num"), ("p0y", "num"), ("p0z", "num"), ("p1x", "num"), ("p1y", "num"),
                      ("p1z", "num"), ("locked", "bool"), ("width", "num"), ("dashed", "bool"), ("color", "color")]),
        ):
            page = QWidget()
            form = QFormLayout(page)
            widgets = {}
            for name, kind_of in fields:
                if kind_of == "num":
                    widget = QDoubleSpinBox()
                    coordinate = name in ("x", "y", "z") or name in self._WAVE_3D_ONLY[1:]
                    widget.setDecimals(6 if coordinate else 3)
                    widget.setKeyboardTracking(not coordinate)
                    if coordinate:
                        widget.setRange(-1e10, 1e10)
                    else:
                        widget.setRange(-360.0 if name == "phase" else 0.0, 360.0 if name == "phase" else 1000.0)
                    widget.setSingleStep(0.05 if name not in ("phase", "width", "cycles") else
                                         {"phase": 15.0, "width": 0.5, "cycles": 0.25}[name])
                    widget.valueChanged.connect(lambda v, n=name: self._set_item(n, v))
                elif kind_of == "int":
                    widget = QSpinBox()
                    widget.setRange(1, 61 if name == "spins" else 60)
                    widget.valueChanged.connect(lambda v, n=name: self._set_item(n, v))
                elif kind_of == "preset":
                    widget = QComboBox()
                    widget.activated.connect(lambda _i, n=name, w=widget: self._set_item(n, w.currentData()))
                elif kind_of == "shape":
                    widget = QComboBox()
                    widget.activated.connect(lambda _i, w=widget: self._set_wave_shape(w.currentData()))
                elif kind_of == "swing":
                    widget = QComboBox()
                    widget.activated.connect(lambda _i, w=widget: self._set_item("swing", w.currentData()))
                elif kind_of == "equation":
                    widget = EquationField()
                    widget.line.textEdited.connect(self._on_equation_edited)
                elif kind_of == "anchor":
                    widget = QComboBox()
                    widget.activated.connect(lambda _i, w=widget: self._set_yig_anchor(w.currentData()))
                elif kind_of == "bool":
                    widget = QCheckBox()
                    widget.toggled.connect(lambda on, n=name: self._set_item(n, on))
                else:
                    widget = ColorButton()
                    widget.colorChosen.connect(lambda c, n=name: self._set_item(n, c))
                label = QLabel()
                label.setObjectName(f"label_{kind}_{name}")
                form.addRow(label, widget)
                widgets[name] = (label, widget)
            self.editors[kind] = (page, widgets)
            self.selection_stack.addWidget(page)
        return self.selection_stack

    def _show_selection(self, item) -> None:
        self._update_actions()
        kind = {Yig: "yig", Coil: "coil", Wave: "wave"}.get(type(item))
        if kind is None:
            self.selection_stack.setCurrentIndex(0)
            return
        page, widgets = self.editors[kind]
        self._syncing = True
        for name, (label, widget) in widgets.items():
            label.setText(self.t(f"fig.{kind}_{name}"))
            value = self._item_value(item, name)
            if name == "support_layer":
                widget.clear()
                widget.addItem(self.t("fig.anchor_auto"), ("surface", None))
                for layer in self.scene.layers:
                    if not layer.geometry.is_empty:
                        widget.addItem(layer.name, ("surface", layer.key))
                widget.addItem(self.t("fig.anchor_fixed"), ("fixed", None))
                anchor = ("fixed", None) if item.z is not None else ("surface", item.support_layer)
                widget.setCurrentIndex(max(0, widget.findData(anchor)))
                widget.setEnabled(not item.locked)
            elif name == "shape":
                widget.clear()
                for key in WAVE_SHAPES:
                    widget.addItem(self.t(f"fig.shape_{key}"), key)
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif name == "swing":
                widget.clear()
                for key in WAVE_SWINGS:
                    widget.addItem(self.t(f"fig.swing_{key}"), key)
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif name == "equation":
                widget.setValue(value)
                widget.hint.setText(self.t("fig.equation_hint"))
            elif isinstance(widget, QComboBox):
                widget.clear()
                for key in (*ENVELOPE_PRESETS, "custom"):
                    widget.addItem(self.t(f"fig.envelope_{key}"), key)
                widget.setCurrentIndex(widget.findData(value))
            elif isinstance(widget, ColorButton):
                widget.set_color(value)
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            else:
                widget.setValue(value)
            if kind == "wave" and name in self._WAVE_3D_ONLY:
                is_3d = item.mode == "3d"
                label.setVisible(is_3d)
                widget.setVisible(is_3d)
            if kind == "yig" and name in ("x", "y", "z", "lift"):
                widget.setEnabled(not item.locked and
                                  (name != "z" or item.z is not None) and
                                  (name != "lift" or item.z is None))
            if kind == "wave" and name in self._WAVE_3D_ONLY[1:]:
                widget.setEnabled(not item.locked)
            if kind == "yig" and name in ("spins", "spin_color"):
                widget.setEnabled(bool(item.show_spins))          # 1.1.0: spin arrows are off by default
            if kind == "wave" and name == "swing":
                label.setVisible(item.mode == "3d")
                widget.setVisible(item.mode == "3d")
            if kind == "wave" and name == "equation":
                label.setVisible(item.shape == "equation")
                widget.setVisible(item.shape == "equation")
            if kind == "wave" and name in ("cycles", "phase", "envelope_preset"):
                widget.setEnabled(item.shape != "equation")       # the equation decides the curve
        self._syncing = False
        self.selection_stack.setCurrentWidget(page)
        self.side.setCurrentIndex(1)

    _WAVE_3D_ONLY = ("amplitude", "p0x", "p0y", "p0z", "p1x", "p1y", "p1z")

    def _item_value(self, item, name: str):
        if isinstance(item, Yig) and name == "z":
            return self.scene.yig_center_z(item)
        if len(name) == 3 and name[0] == "p" and name[1] in "01":
            return getattr(item, name[:2])["xyz".index(name[2])]
        return getattr(item, name)

    def _set_item(self, name: str, value) -> None:
        item = self.canvas.selected
        if self._syncing or item is None or self._item_value(item, name) == value:
            return
        if name == "envelope_preset":
            if value == "custom":
                return
            set_wave_preset(item, value)
        elif len(name) == 3 and name[0] == "p" and name[1] in "01":
            end = getattr(item, name[:2])
            candidate = list(end)
            candidate["xyz".index(name[2])] = value
            other = item.p1 if name[:2] == "p0" else item.p0
            if math.dist(candidate, other) <= 1e-8:
                self.statusBar().showMessage(self.t("fig.wave_distinct"))
                self._show_selection(item)
                return
            end[:] = candidate
        else:
            setattr(item, name, value)
        if name in ("locked", "show_spins"):
            self._show_selection(item)
        if isinstance(item, Yig) and name in ("x", "y", "lift", "radius") and item.z is None:
            field = self.editors["yig"][1]["z"][1]
            with QSignalBlocker(field):
                field.setValue(self.scene.yig_center_z(item))
        self.canvas.update()
        if name == "swing":
            self.canvas.fit_if_outside()
        self._commit(("item", getattr(item, "id", 0), name))

    def _set_wave_shape(self, shape) -> None:
        item = self.canvas.selected
        if self._syncing or not isinstance(item, Wave) or shape not in WAVE_SHAPES or shape == item.shape:
            return
        if shape == "equation" and not item.equation.strip():
            item.equation = sine_equation(item)               # start from the curve already drawn
        item.shape = shape
        self._show_selection(item)
        self.canvas.update()
        self._commit()

    def _on_equation_edited(self, text: str) -> None:
        """Draw each usable equation at once; an unusable one keeps the last good curve and says why."""
        item = self.canvas.selected
        if self._syncing or not isinstance(item, Wave):
            return
        field = self.editors["wave"][1]["equation"][1]
        text = text.strip()
        reason = check_equation(text) if text else self.t("fig.equation_empty")
        if reason is not None:
            field.set_error(f"{self.t('fig.equation_error')}{self._explain(reason)}")
            return
        field.set_error(None)
        if text != item.equation:
            item.equation = text
            self.canvas.update()
            self._commit(("item", item.id, "equation"))

    def _explain(self, reason: str) -> str:
        """A formula error in the interface language (v1.0.11), with a hint that only t is a variable."""
        from app.localization.manager import translate_text

        language = getattr(self.localizer, "language", "en") if self.localizer is not None else "en"
        text = translate_text(reason, language)
        if reason.startswith("Unsupported name:"):
            text += self.t("fig.equation_only_t")
        return text

    def _set_yig_anchor(self, anchor) -> None:
        item = self.canvas.selected
        if not isinstance(item, Yig) or item.locked or anchor is None or self._syncing:
            return
        mode, layer = anchor
        item.z = self.scene.yig_center_z(item) if mode == "fixed" else None
        item.support_layer = layer
        self._show_selection(item)
        self.canvas.update()
        self._commit()

    # -- view tab ---------------------------------------------------------------------------
    def _view_tab(self) -> QWidget:
        """v1.0.11: the same view cube as the 3D window, Reset View / Fit View, and the angles as numbers."""
        from app.visualization3d.view_cube import ViewCube

        page = QWidget()
        self.view_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, page)
        cube_panel = QWidget()
        cube_column = QVBoxLayout(cube_panel)
        cube_column.setContentsMargins(0, 0, 0, 0)
        self.view_cube = ViewCube()
        self.view_cube.apply_angles = self._apply_cube_angles
        self.view_cube.view_requested.connect(self._cube_view_requested)
        self.view_cube.orbit.connect(self._orbit_from_cube)
        # 2026-12-06: the cube floats in the top-right corner of the drawing (not in the side panel), so it is
        # next to what it turns and always at hand
        self.view_cube.setParent(self.canvas)
        self.view_cube.setFixedSize(132, 132)
        self.view_cube.show()
        self.canvas.installEventFilter(self)
        QTimer.singleShot(0, self._place_view_cube)
        buttons = QHBoxLayout()
        self.reset_view_button = QPushButton()
        self.reset_view_button.clicked.connect(self.reset_view)
        self.fit_view_button = QPushButton()
        self.fit_view_button.clicked.connect(self.canvas.fit_view)
        buttons.addStretch(1)
        buttons.addWidget(self.reset_view_button)
        buttons.addWidget(self.fit_view_button)
        buttons.addStretch(1)
        cube_column.addLayout(buttons)
        self.view_layout.addWidget(cube_panel, 0, Qt.AlignmentFlag.AlignTop)
        form_panel = QWidget()
        form = QFormLayout(form_panel)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.elevation = QSlider(Qt.Orientation.Horizontal)
        self.elevation.setRange(5, 90)
        self.azimuth = QSlider(Qt.Orientation.Horizontal)
        self.azimuth.setRange(0, 359)
        self.elevation_spin = QSpinBox()
        self.elevation_spin.setRange(5, 90)
        self.azimuth_spin = QSpinBox()
        self.azimuth_spin.setRange(0, 359)
        self.azimuth_spin.setWrapping(True)
        for spin in (self.elevation_spin, self.azimuth_spin):
            spin.setSuffix("°")
            spin.setFixedWidth(76)
        self.elevation.valueChanged.connect(lambda v: self._set_camera("elevation", v))
        self.azimuth.valueChanged.connect(lambda v: self._set_camera("azimuth", v))
        self.elevation_spin.valueChanged.connect(lambda v: self._set_camera("elevation", v, commit=True))
        self.azimuth_spin.valueChanged.connect(lambda v: self._set_camera("azimuth", v, commit=True))
        self.elevation.sliderReleased.connect(self._commit)
        self.azimuth.sliderReleased.connect(self._commit)
        self.elevation_label = QLabel()
        self.azimuth_label = QLabel()
        for label, slider, spin in ((self.elevation_label, self.elevation, self.elevation_spin),
                                    (self.azimuth_label, self.azimuth, self.azimuth_spin)):
            row = QHBoxLayout()
            row.addWidget(slider, 1)
            row.addWidget(spin)
            form.addRow(label, row)
        self.background_label = QLabel()
        self.background_button = ColorButton("#FFFFFF")
        self.background_button.colorChosen.connect(self._set_background)
        form.addRow(self.background_label, self.background_button)
        form_panel.setMaximumWidth(PORTRAIT_FIELD_WIDTH * 2)
        self.view_layout.addWidget(form_panel, 1, Qt.AlignmentFlag.AlignTop)
        self.view_layout.addStretch(1)
        return page

    @staticmethod
    def _cube_azimuth(azimuth: float) -> float:
        return ((float(azimuth) + 180.0) % 360.0) - 180.0

    def _set_camera(self, name: str, value: float, commit: bool = False) -> None:
        if self._syncing or self.scene is None:
            return
        setattr(self.scene.camera, name, float(value))
        self._sync_camera_controls()
        self.canvas.fit_view()
        if commit:
            self._commit(("camera",))

    def _sync_camera_controls(self) -> None:
        if self.scene is None:
            return
        camera = self.scene.camera
        self._syncing = True
        for widget, value in ((self.elevation, camera.elevation), (self.elevation_spin, camera.elevation),
                              (self.azimuth, camera.azimuth % 360), (self.azimuth_spin, camera.azimuth % 360)):
            with QSignalBlocker(widget):
                widget.setValue(int(round(value)) % (360 if widget in (self.azimuth, self.azimuth_spin) else 1000))
        self.view_cube.set_angles(self._cube_azimuth(camera.azimuth), camera.elevation)
        self._syncing = False

    CUBE_MARGIN = 10

    def _place_view_cube(self) -> None:
        cube = getattr(self, "view_cube", None)
        if cube is None or cube.parent() is not self.canvas:
            return
        cube.move(self.canvas.width() - cube.width() - self.CUBE_MARGIN, self.CUBE_MARGIN)
        cube.raise_()

    def eventFilter(self, watched, event):  # noqa: N802 - Qt API
        from PySide6.QtCore import QEvent

        if watched is getattr(self, "canvas", None) and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._place_view_cube()
        return super().eventFilter(watched, event)

    def _cube_view_requested(self, azimuth: float, elevation: float) -> None:
        if self.scene is not None:
            self.view_cube.animate_to(azimuth, max(5.0, min(90.0, elevation)))

    def _apply_cube_angles(self, azimuth: float, elevation: float) -> None:
        """The cube's animation moves the figure's camera (its angles match: 0 = front, +90 = from the left)."""
        if self.scene is None:
            return
        camera = self.scene.camera
        camera.azimuth = float(azimuth) % 360.0
        camera.elevation = max(5.0, min(90.0, float(elevation)))
        self._syncing = True
        for widget, value in ((self.elevation, camera.elevation), (self.elevation_spin, camera.elevation),
                              (self.azimuth, camera.azimuth), (self.azimuth_spin, camera.azimuth)):
            with QSignalBlocker(widget):
                widget.setValue(int(round(value)) % 360)
        self._syncing = False
        self.canvas.fit_view()
        self._commit(("camera",))

    def _orbit_from_cube(self, d_azimuth: float, d_elevation: float) -> None:
        if self.scene is None:
            return
        camera = self.scene.camera
        self._apply_cube_angles(camera.azimuth + d_azimuth * 0.5, camera.elevation + d_elevation * 0.5)
        cube = self.view_cube                      # set directly: set_angles ignores the camera while dragging
        cube.azimuth, cube.elevation = self._cube_azimuth(camera.azimuth), camera.elevation
        cube.update()

    def reset_view(self) -> None:
        if self.scene is None:
            return
        from app.figure_builder.scene import Camera

        default = Camera()
        self.view_cube.animate_to(self._cube_azimuth(default.azimuth), default.elevation)

    def _set_background(self, color: str) -> None:
        self.canvas.background = QColor(color)
        self.canvas.update()

    # -- loading ----------------------------------------------------------------------------
    def choose_dxf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("fig.open_dxf"), "", "AutoCAD DXF (*.dxf)")
        if path:
            self.load_dxf(path)

    def load_dxf(self, path: str) -> bool:
        from app.figure_builder.dxf_import import DxfImportError, import_dxf

        try:
            drawing = import_dxf(path)
        except DxfImportError as error:
            QMessageBox.warning(self, self.t("fig.title"), str(error))
            return False
        self.set_scene(Scene.from_drawing(drawing, source=str(path)))
        self.warnings.setText("\n".join(drawing.warnings))
        self.project_path = None
        return True

    def edit_dxf(self) -> None:
        if self.cad_editor is None:
            from app.figure_builder.cad_editor import CadEditor

            chinese = self.localizer is not None and self.localizer.language.startswith("zh")
            editor = CadEditor(self, chinese=chinese)
            self.cad_editor = editor
            self.workspaces.addWidget(editor)
            editor.applies.connect(self.apply_cad_document)
            editor.return_to_figure.connect(self.show_figure)
            editor.place_yig.connect(self._place_cad_yig)
            editor.place_wave.connect(self._place_cad_wave)
        editor = self.cad_editor
        self.workspaces.setCurrentWidget(editor)
        self.figure_toolbar.hide()
        source = Path(self.scene.source).resolve() if self.scene and self.scene.source else None
        # A fresh edit opens the current figure's DXF. Keep a user's draft
        # available when they return to the editor from the 3D workspace.
        if (editor.cad is not None and source and source.is_file()
                and source not in (editor.cad.path, editor.cad.saved_copy)
                and not editor.has_unsaved_changes()):
            editor.load(source)
        if editor.cad is None:
            if source and source.is_file():
                editor.load(source)
            else:
                editor.choose_file()
        if editor.cad is None:
            self.show_figure()

    def show_figure(self) -> None:
        self.workspaces.setCurrentIndex(0)
        self.figure_toolbar.show()

    def apply_cad_document(self, cad, *, switch=True) -> bool:
        from app.figure_builder.dxf_import import DxfImportError, drawing_from_document

        try:
            drawing = drawing_from_document(cad.doc, scale=cad.mm_per_unit)
            if not any(not geometry.is_empty for geometry in drawing.layers.values()):
                raise DxfImportError("\n".join(drawing.warnings))
        except (DxfImportError, ValueError, TypeError) as error:
            if self.cad_editor is not None:
                self.cad_editor.error(error)
            return False
        source = cad.path
        if (self.cad_editor is not None and self.cad_editor.cad is cad and cad.saved_copy
                and not self.cad_editor.has_unsaved_changes()):
            source = cad.saved_copy
        incoming = Scene.from_drawing(drawing, source=str(source))
        if self.scene is None:
            self.set_scene(incoming)
        else:
            scene = self.scene
            updates = {layer.key: layer for layer in incoming.layers}
            for yig in scene.yigs:
                if yig.support_layer and (yig.support_layer not in updates or
                                          updates[yig.support_layer].geometry.is_empty):
                    yig.z = scene.yig_center_z(yig)
                    yig.support_layer = None
            layers = []
            for layer in scene.layers:
                replacement = updates.pop(layer.key, None)
                if replacement is None:
                    continue
                layer.geometry, layer.name = replacement.geometry, replacement.name
                layers.append(layer)
            layers.extend(updates.values())
            scene.layers = layers
            scene.mode, scene.holes, scene.source = incoming.mode, incoming.holes, incoming.source
            scene.update_levels()
            self._fill_layers()
            self._show_selection(self.canvas.selected)
            self.canvas.update()
            self._commit()
        self.warnings.setText("\n".join(drawing.warnings))
        if switch:
            self.show_figure()
        return True

    def _place_cad_yig(self, point) -> None:
        if self.apply_cad_document(self.cad_editor.cad, switch=False):
            item = self.scene.add_yig(*point)
            self.canvas.select(item)
            self._commit()
            self.show_figure()
            self.canvas.fit_if_outside()

    def _place_cad_wave(self, first, second) -> None:
        if self.apply_cad_document(self.cad_editor.cad, switch=False):
            item = self.scene.add_wave3d(first, second)
            self.canvas.select(item)
            self._commit()
            self.show_figure()
            self.canvas.fit_if_outside()

    def closeEvent(self, event) -> None:
        if self.cad_editor is not None and not self.cad_editor.allow_discard():
            event.ignore()
            return
        super().closeEvent(event)

    def set_scene(self, scene: Scene) -> None:
        self.scene = scene
        self.canvas.set_scene(scene)
        self._undo = [scene.to_dict()]
        self._redo = []
        self._fill_layers()
        self._sync_camera_controls()
        self.warnings.clear()
        self._update_actions()

    def choose_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("fig.open_project"), "", "Figure (*.llvfig)")
        if path:
            self.open_project(path)

    def open_project(self, path: str) -> bool:
        try:
            scene = Scene.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as error:
            QMessageBox.warning(self, self.t("fig.title"), str(error))
            return False
        self.set_scene(scene)
        self.project_path = Path(path)
        return True

    def save_project(self, path: str | None = None) -> Path | None:
        if self.scene is None:
            return None
        if not path:
            suggestion = str(self.project_path or Path(self.scene.source or "figure").with_suffix(".llvfig"))
            path, _ = QFileDialog.getSaveFileName(self, self.t("fig.save_project"), suggestion, "Figure (*.llvfig)")
            if not path:
                return None
        self.project_path = Path(path)
        self.project_path.write_text(json.dumps(self.scene.to_dict(), ensure_ascii=False), encoding="utf-8")
        return self.project_path

    # -- editing ----------------------------------------------------------------------------
    def add_yig(self) -> Yig | None:
        if self.scene is None:
            return None
        item = self.scene.add_yig()
        self.canvas.select(item)
        self._commit()
        self.canvas.fit_if_outside()
        return item

    def add_coil(self) -> Coil | None:
        if self.scene is None:
            return None
        item = self.scene.add_coil()
        self.canvas.select(item)
        self._commit()
        self.canvas.fit_if_outside()
        return item

    def add_wave(self) -> Wave | None:
        if self.scene is None:
            return None
        item = self.scene.add_wave3d()
        self.canvas.select(item)
        self._commit()
        self.canvas.fit_if_outside()
        return item

    def delete_selected(self) -> None:
        if self.scene is not None and self.canvas.selected is not None:
            self.scene.remove(self.canvas.selected)
            self.canvas.select(None)
            self._commit()

    def _commit(self, key=None) -> None:
        """Record an undo step. Repeated commits with the same key (a spin box being scrolled or a
        value being typed) replace the step instead of adding one per change."""
        if self.scene is None:
            return
        state = self.scene.to_dict()
        if self._undo and self._undo[-1] == state:
            self._update_actions()
            return
        merge = key is not None and key == self._coalesce_key and len(self._undo) > 1
        self._coalesce_key = key
        self._coalesce_timer.start()
        if merge:
            self._undo[-1] = state
            self._redo.clear()
            self._update_actions()
            return
        self._undo.append(state)
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self._update_actions()

    def _restore(self, state: dict) -> None:
        selected = self.canvas.selected
        selected_id = getattr(selected, "id", None)
        self.scene = Scene.from_dict(state)
        self.canvas.scene = self.scene
        match = next((i for i in self.scene.yigs + self.scene.coils + self.scene.waves if i.id == selected_id), None)
        self.canvas.select(match)
        self._fill_layers()
        self._sync_camera_controls()
        self._update_actions()

    def undo(self) -> None:
        if len(self._undo) > 1:
            self._redo.append(self._undo.pop())
            self._restore(self._undo[-1])

    def redo(self) -> None:
        if self._redo:
            state = self._redo.pop()
            self._undo.append(state)
            self._restore(state)

    # -- export -----------------------------------------------------------------------------
    def choose_export_pptx(self) -> None:
        if self.scene is None:
            return
        suggestion = str(Path(self.scene.source or "figure").with_suffix(".pptx"))
        path, _ = QFileDialog.getSaveFileName(self, self.t("fig.export_pptx"), suggestion, "PowerPoint (*.pptx)")
        if path:
            self.export_pptx(path)

    def export_pptx(self, path: str) -> Path:
        from app.figure_builder.pptx_export import export_pptx

        return export_pptx(self.scene, path)

    def choose_export_image(self) -> None:
        if self.scene is None:
            return
        suggestion = str(Path(self.scene.source or "figure").with_suffix(".png"))
        path, chosen = QFileDialog.getSaveFileName(self, self.t("fig.export_image"), suggestion,
                                                   "PNG (*.png);;SVG (*.svg);;PDF (*.pdf)")
        if path:
            self.export_image(path)

    def export_image(self, path: str, width: int = 3000) -> Path:
        """PNG (width px, transparent where the background is not painted), SVG or PDF (vector)."""
        path = Path(path)
        suffix = path.suffix.lower()
        bounds = QRectF(0, 0, width, width * 0.62)
        background = self.canvas.background
        if suffix == ".svg":
            from PySide6.QtSvg import QSvgGenerator
            from PySide6.QtCore import QSize

            generator = QSvgGenerator()
            generator.setFileName(str(path))
            generator.setSize(QSize(int(bounds.width()), int(bounds.height())))
            generator.setViewBox(bounds)
            generator.setTitle("LabLogViewer figure")
            painter = QPainter(generator)
            render.draw_scene(painter, self.scene, bounds, background, scale_px_per_pt=width / 1000)
            painter.end()
        elif suffix == ".pdf":
            from PySide6.QtCore import QMarginsF, QSizeF
            from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter

            writer = QPdfWriter(str(path))
            writer.setPageLayout(QPageLayout(QPageSize(QSizeF(254, 157.5), QPageSize.Unit.Millimeter),
                                             QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
            writer.setResolution(300)
            painter = QPainter(writer)
            page = QRectF(painter.viewport())
            render.draw_scene(painter, self.scene, page, background, scale_px_per_pt=page.width() / 1000)
            painter.end()
        else:
            from PySide6.QtGui import QImage

            image = QImage(int(bounds.width()), int(bounds.height()), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(background)
            painter = QPainter(image)
            render.draw_scene(painter, self.scene, bounds, None, scale_px_per_pt=width / 1000)
            painter.end()
            image.save(str(path))
        return path
