"""2D DXF editing inside the Figure Builder process."""

from __future__ import annotations

import math

import ezdxf
from ezdxf import colors
from ezdxf.math import ConstructionArc, Vec2, bulge_to_arc
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSpinBox,
    QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from app.figure_builder import cad_aids
from app.figure_builder.cad_document import CadDocument, xy
from app.figure_builder.dxf_import import (
    LAYERS_BY_MODE, LayerMapping, drawing_from_document, read_layer_mapping, write_layer_mapping,
)


class LayerMappingDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.cad = editor.cad
        self.setWindowTitle(editor.label("3D layer mapping", "3D 圖層對應"))
        self.setMinimumWidth(390)
        self.form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItem(editor.label("Automatic (standard layer names)", "自動（標準圖層名稱）"), None)
        self.mode.addItem("MS", "MS")
        self.mode.addItem("CPW", "CPW")
        self.form.addRow(editor.label("Layout type", "版圖類型"), self.mode)
        names = sorted((layer.dxf.name for layer in self.cad.doc.layers), key=str.casefold)
        canonical = {name.casefold(): name for name in names}
        saved = read_layer_mapping(self.cad.doc)
        self.roles = {}
        for role, en, zh in (
            ("b", "Board", "板材"), ("db", "Bottom board", "下層板材"), ("ub", "Top ground", "上層接地"),
            ("g", "Guide", "訊號線"), ("h", "Mounting holes", "固定孔"), ("v", "Vias", "過孔"),
        ):
            box = QComboBox()
            box.addItem(editor.label("Unassigned", "未指定"), None)
            box.addItems(names)
            preferred = (saved.sources.get(role) if saved and role in LAYERS_BY_MODE[saved.mode]
                         else canonical.get(role))
            if preferred is not None:
                box.setCurrentText(preferred)
            self.form.addRow(f"{editor.label(en, zh)} ({role})", box)
            box.currentIndexChanged.connect(self._clear_preview)
            self.roles[role] = box
        if saved:
            self.mode.setCurrentIndex(self.mode.findData(saved.mode))
        self.message = QLabel(wordWrap=True)
        self.form.addRow(self.message)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(editor.label("Save mapping", "儲存對應"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(editor.label("Cancel", "取消"))
        self.preview_button = self.buttons.addButton(
            editor.label("Check contours", "檢查輪廓"), QDialogButtonBox.ButtonRole.ActionRole)
        self.preview_button.clicked.connect(self._preview)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        self.form.addRow(self.buttons)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self._mode_changed()

    def _mode_changed(self):
        roles = LAYERS_BY_MODE.get(self.mode.currentData(), ())
        for role, box in self.roles.items():
            self.form.setRowVisible(box, role in roles)
        self.preview_button.setEnabled(bool(roles))
        self._clear_preview()

    def _clear_preview(self):
        self.message.clear()

    def mapping(self):
        mode = self.mode.currentData()
        if mode is None:
            return None
        sources = {role: self.roles[role].currentText() for role in LAYERS_BY_MODE[mode]
                   if self.roles[role].currentIndex() > 0}
        if len(sources) != len(set(sources.values())):
            raise ValueError(self.editor.label("Assign a different layer to each role.", "每個 3D 角色請選不同的圖層。"))
        if not sources:
            raise ValueError(self.editor.label("Assign at least one layer.", "請至少指定一個圖層。"))
        return LayerMapping(mode, sources)

    def _preview(self):
        try:
            drawing = drawing_from_document(self.cad.doc, scale=self.cad.mm_per_unit, mapping=self.mapping())
        except (ValueError, TypeError, ezdxf.DXFError) as error:
            self.message.setText(str(error))
            return
        usable = [role for role, shape in drawing.layers.items() if not shape.is_empty]
        summary = (self.editor.label("Contours ready", "輪廓就緒") + "  " + ", ".join(usable)
                   if usable else self.editor.label("No usable contours.", "沒有可套用的封閉輪廓。"))
        self.message.setText("\n".join((summary, *drawing.warnings)))

    def _accept(self):
        try:
            self.mapping()
        except ValueError as error:
            self.message.setText(str(error))
            return
        self.accept()


class CadCanvas(QWidget):
    picked = Signal(object, object, int)
    moved = Signal(str, int, object)
    cursor_position = Signal(object)

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(420, 270)
        self.scale = 1.0
        self.center = Vec2(0, 0)
        self.paths = {}
        self.annotations = {}
        self.segments = {}          # 1.1.2: handle -> straight / arc pieces for object snaps
        self._press = None
        self._point = None
        self.marker = None          # (point, kind) of the object snap under the cursor
        self.tracking = None        # (base, point, angle or None) of ortho / polar tracking
        self.box = None             # (start, end) of a selection box, in drawing units

    def screen(self, point):
        delta = (point-self.center)*self.scale
        return QPointF(self.width()/2+delta.x, self.height()/2-delta.y)

    def world(self, point):
        return self.center + Vec2((point.x()-self.width()/2)/self.scale,
                                  (self.height()/2-point.y())/self.scale)

    def reframe(self):
        if not self.paths:
            return
        points = [p for paths in self.paths.values() for path in paths for p in path]
        if not points:
            return
        minx, maxx = min(p.x for p in points), max(p.x for p in points)
        miny, maxy = min(p.y for p in points), max(p.y for p in points)
        self.center = Vec2((minx+maxx)*0.5, (miny+maxy)*0.5)
        self.scale = 0.85*min(self.width()/max(maxx-minx, 0.01), self.height()/max(maxy-miny, 0.01))
        self.update()

    def refresh(self):
        cad = self.editor.cad
        tolerance = max(1e-8, 0.35/self.scale)
        self.paths.clear()
        self.annotations.clear()
        self.segments.clear()
        for entity in cad.model:
            if not cad.visible(entity):
                continue
            handle = entity.dxf.handle
            if cad.editable(entity):
                self.segments[handle] = cad_aids.segments(entity)
            if entity.dxftype() == "DIMENSION":
                try:
                    paths, texts = self._dimension_graphics(entity, tolerance)
                except (ValueError, ezdxf.DXFError):
                    continue
                self.paths[handle], self.annotations[handle] = paths, texts
            else:
                path = cad.outline(entity, tolerance)
                if path:
                    self.paths[handle] = [path]
        self.update()

    def _dimension_graphics(self, entity, tolerance):
        paths, texts = [], []
        for part in entity.virtual_entities():
            kind = part.dxftype()
            if kind in ("TEXT", "MTEXT"):
                height = part.dxf.char_height if kind == "MTEXT" else part.dxf.height
                angle = part.get_rotation() if kind == "MTEXT" else part.dxf.rotation
                texts.append((xy(part.dxf.insert), part.plain_text(), height, angle))
            elif kind == "INSERT":
                for arrow in part.virtual_entities():
                    if arrow.dxftype() == "SOLID":
                        points = [xy(p) for p in arrow.wcs_vertices(close=True)]
                        paths.append(points)
                    else:
                        points = self.editor.cad.outline(arrow, tolerance)
                        if points:
                            paths.append(points)
            else:
                path = self.editor.cad.outline(part, tolerance)
                if path:
                    paths.append(path)
        return paths, texts

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#161c26"))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        origin = self.screen(Vec2(0, 0))
        painter.setPen(QPen(QColor("#354052"), 1))
        painter.drawLine(QPointF(0, origin.y()), QPointF(self.width(), origin.y()))
        painter.drawLine(QPointF(origin.x(), 0), QPointF(origin.x(), self.height()))
        cad = self.editor.cad
        if cad is None:
            return
        self._paint_grid(painter)
        for handle, paths in self.paths.items():
            texts = self.annotations.get(handle, ())
            if not paths and not texts:
                continue
            entity = cad.doc.entitydb[handle]
            layer = cad.doc.layers.get(entity.dxf.layer) if entity.dxf.layer in cad.doc.layers else None
            rgb = entity.rgb or (layer.rgb if layer else None)
            color = QColor(*rgb) if rgb else QColor("#d5deef")
            aci = entity.dxf.get("color", 256)
            index = abs(layer.dxf.color) if layer and aci in (0, 256) else aci
            if not rgb and 1 <= index <= 255 and index != 7:
                color = QColor(*colors.aci2rgb(index))
            selected = handle == self.editor.handle or handle in self.editor.selection
            line_type = entity.dxf.get("linetype", "BYLAYER")
            if line_type == "BYLAYER" and layer:
                line_type = layer.dxf.linetype
            continuous = line_type.upper() in {"CONTINUOUS", "BYLAYER", "BYBLOCK"}
            style = Qt.PenStyle.SolidLine if selected or continuous else Qt.PenStyle.DashLine
            painter.setPen(QPen(QColor("#58c5ff") if selected else color, 2 if selected else 1, style))
            for points in paths:
                self._stroke(painter, points)
            for position, text, height, rotation in texts:
                painter.save()
                painter.translate(self.screen(position))
                painter.rotate(-rotation)
                font = painter.font()
                font.setPixelSize(max(8, min(256, round(height*self.scale))))
                painter.setFont(font)
                metrics = painter.fontMetrics()
                painter.drawText(QPointF(-metrics.horizontalAdvance(text)/2, (metrics.ascent()-metrics.descent())/2), text)
                painter.restore()
        active = self.editor.entity
        if cad.editable(active):
            for index, node in enumerate(cad.nodes(active)):
                p = self.screen(node)
                painter.setPen(QPen(QColor("#90dbff"), 1))
                painter.setBrush(QColor("#fea44d") if index == self.editor.node else QColor("#1c3249"))
                painter.drawRect(round(p.x())-4, round(p.y())-4, 8, 8)
        if self.editor.points and self._point is not None:
            painter.setPen(QPen(QColor("#f0a862"), 1, Qt.PenStyle.DashLine))
            points = self.editor.points
            if self.editor.tool.currentData() == "dimension" and len(points) == 2:
                a, b = points
                normal = (b-a).orthogonal().normalize()
                delta = normal * normal.dot(self._point-a)
                self._stroke(painter, (a, a+delta, b+delta, b))
            else:
                self._stroke(painter, (*points, self._point))
        if self.editor.preview:
            painter.setPen(QPen(QColor("#fea44d"), 2, Qt.PenStyle.DashLine))
            for path in self.editor.preview:
                self._stroke(painter, path)
        self._paint_aids(painter)

    # -- 1.1.2 drafting aids -----------------------------------------------------------------------------------
    def _paint_grid(self, painter):
        if not self.editor.grid_on.isChecked():
            return
        spacing = self.editor.grid_spacing.value()
        if spacing <= 0 or spacing * self.scale < 8:
            return
        lo, hi = self.world(QPointF(0, self.height())), self.world(QPointF(self.width(), 0))
        painter.setPen(QPen(QColor("#2c384a"), 2))
        x = math.floor(lo.x / spacing) * spacing
        while x <= hi.x:
            y = math.floor(lo.y / spacing) * spacing
            while y <= hi.y:
                painter.drawPoint(self.screen(Vec2(x, y)))
                y += spacing
            x += spacing

    def _paint_aids(self, painter):
        if self.box is not None:
            start, end = self.box
            crossing = end.x < start.x
            painter.setPen(QPen(QColor("#6fdc8c" if crossing else "#58c5ff"), 1,
                                Qt.PenStyle.DashLine if crossing else Qt.PenStyle.SolidLine))
            painter.setBrush(QColor(111, 220, 140, 40) if crossing else QColor(88, 197, 255, 40))
            painter.drawRect(QRectF(self.screen(start), self.screen(end)).normalized())
            painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.editor.stretch_rect is not None:
            x0, y0, x1, y1 = self.editor.stretch_rect
            painter.setPen(QPen(QColor("#6fdc8c"), 1, Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(self.screen(Vec2(x0, y0)), self.screen(Vec2(x1, y1))).normalized())
        if self.tracking is not None:
            base, point, angle = self.tracking
            painter.setPen(QPen(QColor("#6fdc8c"), 1, Qt.PenStyle.DotLine))
            far = base + (point - base).normalize(1e4 / self.scale) if (point - base).magnitude > 1e-12 else point
            painter.drawLine(self.screen(base), self.screen(far))
        if self.marker is not None:
            self._paint_marker(painter, *self.marker)
        if self._point is not None and self.editor.dynamic_on.isChecked():
            base = self.editor.points[-1] if self.editor.points else None
            if base is not None and self._point.distance(base) > 1e-12:
                d = self._point - base
                text = f"{d.magnitude:.4g} < {math.degrees(math.atan2(d.y, d.x)) % 360:.1f}°"
            else:
                text = f"{self._point.x:.4g}, {self._point.y:.4g}"
            if self.marker is not None:
                text += f"   {self.editor.snap_label(self.marker[1])}"
            p = self.screen(self._point) + QPointF(14, 22)
            metrics = painter.fontMetrics()
            rect = QRectF(p.x(), p.y() - metrics.ascent(), metrics.horizontalAdvance(text) + 10, metrics.height() + 4)
            painter.setPen(QPen(QColor("#58c5ff"), 1))
            painter.setBrush(QColor(22, 28, 38, 220))
            painter.drawRect(rect)
            painter.setPen(QColor("#e6edf7"))
            painter.drawText(QPointF(rect.x() + 5, p.y() + 2), text)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_marker(self, painter, point, kind):
        c = self.screen(point)
        r = 6
        painter.setPen(QPen(QColor("#ffd24d"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "endpoint":
            painter.drawRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
        elif kind == "midpoint":
            path = QPainterPath(QPointF(c.x(), c.y() - r))
            path.lineTo(c.x() + r, c.y() + r)
            path.lineTo(c.x() - r, c.y() + r)
            path.closeSubpath()
            painter.drawPath(path)
        elif kind == "center":
            painter.drawEllipse(c, r, r)
        elif kind == "quadrant":
            path = QPainterPath(QPointF(c.x(), c.y() - r))
            for dx, dy in ((r, 0), (0, r), (-r, 0)):
                path.lineTo(c.x() + dx, c.y() + dy)
            path.closeSubpath()
            painter.drawPath(path)
        elif kind == "intersection":
            painter.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
            painter.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() - r))
        elif kind == "perpendicular":
            painter.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() + r))
            painter.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() - r, c.y() - r))
            painter.drawLine(QPointF(c.x() - r, c.y()), QPointF(c.x(), c.y()))
            painter.drawLine(QPointF(c.x(), c.y()), QPointF(c.x(), c.y() + r))
        elif kind == "tangent":
            painter.drawEllipse(c, r * 0.7, r * 0.7)
            painter.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() - r))
        else:                                               # nearest: an hourglass
            path = QPainterPath(QPointF(c.x() - r, c.y() - r))
            for dx, dy in ((r, -r), (-r, r), (r, r)):
                path.lineTo(c.x() + dx, c.y() + dy)
            path.closeSubpath()
            painter.drawPath(path)

    def _stroke(self, painter, points):
        path = QPainterPath(self.screen(points[0]))
        for point in points[1:]:
            path.lineTo(self.screen(point))
        painter.drawPath(path)

    def _nearest(self, point):
        best, distance = None, 8/self.scale
        for handle, paths in self.paths.items():
            for points in paths:
                for a, b in zip(points, points[1:]):
                    edge = b-a
                    sq = edge.dot(edge)
                    t = min(1.0, max(0.0, (point-a).dot(edge)/sq)) if sq else 0.0
                    gap = point.distance(a+edge*t)
                    if gap < distance:
                        best, distance = handle, gap
        return best

    def _node_at(self, point):
        entity = self.editor.entity
        if self.editor.cad.editable(entity):
            nodes = self.editor.cad.nodes(entity)
            index = min(range(len(nodes)), key=lambda i: nodes[i].distance(point))
            if nodes[index].distance(point) <= 8/self.scale:
                return index
        return -1

    def snap(self, point, omit=None):
        """1.1.2: object snap (F3) first; otherwise grid snap (F9), then ortho (F8) or polar tracking (F10) from the
        previous point — the same order as AutoCAD. ``omit`` = (handle, node) being dragged (its entity is left out)."""
        editor = self.editor
        self.marker = self.tracking = None
        base = editor.operation_base()
        if editor.snap_enabled.isChecked() and editor.cad is not None:
            skip = omit[0] if omit else None
            pieces = [segs for handle, segs in self.segments.items() if handle != skip]
            found = cad_aids.best_snap(cad_aids.snap_candidates(pieces, point, editor.osnap_kinds(), base,
                                                                9 / self.scale), point)
            if found is not None:
                self.marker = found
                return found[0]
        if editor.grid_snap.isChecked():
            point = cad_aids.grid(point, editor.grid_spacing.value())
        if base is not None and editor.ortho.isChecked():
            point = cad_aids.ortho(base, point)
            self.tracking = (base, point, None)
        elif base is not None and editor.polar_on.isChecked():
            hit = cad_aids.polar(base, point, editor.polar_increment.currentData())
            if hit is not None:
                point, angle = hit
                self.tracking = (base, point, angle)
        return point

    def mousePressEvent(self, event):
        if self.editor.cad is None:
            return
        self.setFocus()
        self._press = (event.button(), event.position(), self.center)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self._press and self._press[0] == Qt.MouseButton.MiddleButton:
            delta = point-self._press[1]
            self.center = self._press[2] - Vec2(delta.x()/self.scale, -delta.y()/self.scale)
        if self.editor.cad is not None:
            self._point = self.snap(self.world(point))
            self.cursor_position.emit(self._point)
            if self._press and self._press[0] == Qt.MouseButton.LeftButton and self._boxing(self._press[1], point):
                self.box = (self.world(self._press[1]), self.world(point))
        self.update()

    def _boxing(self, start, point):
        """A left drag that draws a selection / stretch window (not a node drag)."""
        mode = self.editor.tool.currentData()
        if (start - point).manhattanLength() < 4:
            return False
        if mode == "stretch" and not self.editor.points:
            return True
        return mode == "select" and self._node_at(self.world(start)) < 0

    def mouseReleaseEvent(self, event):
        start = self._press
        self._press = None
        if not start or event.button() != Qt.MouseButton.LeftButton:
            return
        before, after = self.world(start[1]), self.world(event.position())
        if self.box is not None:
            box, self.box = self.box, None
            self.editor.box_selected(box[0], box[1], event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.update()
            return
        if (self.editor.tool.currentData() == "select"
                and event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.editor.toggle_selection(self._nearest(after))
            self.update()
            return
        node = self._node_at(before) if self.editor.tool.currentData() == "select" else -1
        if node >= 0 and (start[1]-event.position()).manhattanLength() >= 3:
            self.moved.emit(self.editor.handle, node, self.snap(after, (self.editor.handle, node)))
        else:
            # 1.1.2: a drawing click uses the snapped / tracked point, as shown under the cursor
            self.picked.emit(self._nearest(after), after if self._point is None else self._point, node)
        self.update()

    def keyPressEvent(self, event):
        """Typing while drawing goes to the coordinate field (dynamic input); Esc cancels; Delete erases."""
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.editor.cancel_tool()
            self.editor.clear_selection()
            return
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and not self.editor.points:
            self.editor.erase()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.editor.enter_pressed()
            return
        text = event.text()
        if text and (text.isdigit() or text in "@-.<,") and self.editor.points:
            self.editor.point_input.setFocus()
            self.editor.point_input.insert(text)
            return
        if text and text.isalpha() and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                                                | Qt.KeyboardModifier.MetaModifier):
            self.editor.command_line.setFocus()
            self.editor.command_line.insert(text)
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        if self.editor.cad is None:
            return
        point = self.world(event.position())
        self.scale = max(1e-5, min(1e7, self.scale * 1.18**(event.angleDelta().y()/120)))
        self.center += point-self.world(event.position())
        self.update()
        event.accept()


class CadEditor(QWidget):
    applies = Signal(object)
    place_yig = Signal(object)
    place_wave = Signal(object, object)
    return_to_figure = Signal()

    def __init__(self, parent=None, *, chinese=False):
        super().__init__(parent)
        self.chinese = chinese
        self.cad = None
        self.handle = None
        self.node = 0
        self.points = []
        self.first_line = None
        self.preview = []
        self.selection = []          # 1.1.2: handles picked by window / crossing / Shift-click
        self.stretch_rect = None
        self.last_command = None
        self.undo_states = []
        self.redo_states = []
        self.revision = self.saved_revision = self.next_revision = 0
        self._syncing = False
        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        root.addLayout(bar)
        self._button(bar, "Open DXF", "開啟 DXF", self.choose_file)
        self.save_button = self._button(bar, "Save DXF copy", "另存 DXF", self.save)
        self.undo_button = self._button(bar, "Undo", "復原", self.undo)
        self.redo_button = self._button(bar, "Redo", "重做", self.redo)
        self._button(bar, "View all", "縮放至全圖", self.fit_view)
        bar.addStretch()
        self._button(bar, "3D view", "3D 示意", self.return_to_figure.emit)
        self.mapping_button = self._button(bar, "3D layer mapping…", "3D 圖層對應…", self.configure_layer_mapping)
        self.apply_button = self._button(bar, "Apply to 3D", "套用到 3D", self.apply_to_figure)
        mode_row = QHBoxLayout()
        root.addLayout(mode_row)
        self.tool = QComboBox()
        for value, en, zh in (
            ("select","Select / move node","選取／移動節點"), ("line","Line","直線"),
            ("polyline","Polyline","多段線"), ("rectangle","Rectangle","矩形"),
            ("circle","Circle: centre and radius","圓：圓心與半徑"),
            ("arc","Three-point arc","三點圓弧"), ("dimension","Aligned dimension","對齊尺寸標註"),
            ("trim","Trim / extend two lines","修剪／延伸兩線"),
            ("break","Break line","打斷直線"), ("join","Join two lines","接合兩線"),
            ("fillet","Fillet","圓角"), ("chamfer","Chamfer","倒角"),
            # 1.1.2: AutoCAD-style edits with base points
            ("move","Move: base point → target (M)","移動：基準點 → 目標（M）"),
            ("copy","Copy: base point → targets (CO)","複製：基準點 → 多個目標（CO）"),
            ("rotate","Rotate: base point → angle (RO)","旋轉：基準點 → 角度（RO）"),
            ("mirror","Mirror: two points of the axis (MI)","鏡射：選鏡射軸兩點（MI）"),
            ("scale","Scale: base point → factor (SC)","比例縮放：基準點 → 倍率（SC）"),
            ("stretch","Stretch: crossing window → base → target (S)","拉伸：交叉框選 → 基準點 → 目標（S）"),
            ("polar_array","Polar array: centre (ARRAYPOLAR)","環形陣列：選中心（ARRAYPOLAR）"),
            ("dist","Measure distance (DI)","量測距離（DI）"),
            ("area","Measure area: an entity, or points (AA)","量測面積：選圖元或連續點（AA）"),
            ("yig","Place YIG","放置 YIG"), ("wave","Place wave: two points","放置波形：選兩點"),
        ):
            self.tool.addItem(self.label(en, zh), value)
        mode_row.addWidget(self.tool)
        self.trim = QCheckBox(self.label("Trim source lines", "修剪原線"))
        self.trim.setChecked(True)
        mode_row.addWidget(self.trim)
        self.keep_source = QCheckBox(self.label("Keep source objects", "保留原物件"))
        self.keep_source.setChecked(True)
        mode_row.addWidget(self.keep_source)
        self.finish = self._button(mode_row, "Finish polyline", "完成多段線", self.finish_polyline)
        self._button(mode_row, "Cancel tool", "取消操作", self.cancel_tool)
        self._button(mode_row, "Zoom to selection", "縮放至選取", self.zoom_selection)
        mode_row.addStretch()
        mode_row.addWidget(QLabel(self.label("Command", "指令")))
        self.command_line = QLineEdit()
        self.command_line.setObjectName("cadCommandLine")
        self.command_line.setPlaceholderText("L PL REC C A TR F M CO RO MI SC S AR DI AA E…")
        self.command_line.setToolTip(self.label(
            "AutoCAD aliases: L line, PL polyline, REC rectangle, C circle, A arc, DAL dimension, TR trim, BR break, "
            "J join, F fillet, CHA chamfer, M move, CO copy, RO rotate, MI mirror, SC scale, S stretch, O offset, "
            "AR array, ARRAYPOLAR polar array, DI distance, AA area, E erase, U undo, Z zoom all, ZS zoom to "
            "selection. Enter or Space on an empty line repeats the last command; Esc cancels.",
            "AutoCAD 縮寫：L 直線、PL 多段線、REC 矩形、C 圓、A 圓弧、DAL 尺寸、TR 修剪、BR 打斷、J 接合、F 圓角、"
            "CHA 倒角、M 移動、CO 複製、RO 旋轉、MI 鏡射、SC 縮放、S 拉伸、O 偏移、AR 陣列、ARRAYPOLAR 環形陣列、"
            "DI 距離、AA 面積、E 刪除、U 復原、Z 全圖、ZS 縮放至選取。空白時按 Enter 或空白鍵重複上個指令，Esc 取消。"))
        self.command_line.setMaximumWidth(220)
        self.command_line.returnPressed.connect(self.run_command)
        mode_row.addWidget(self.command_line)
        # 1.1.2 drafting aids, like AutoCAD's status bar (same function keys)
        aid_row = QHBoxLayout()
        root.addLayout(aid_row)
        self.snap_enabled = QCheckBox(self.label("Object snap (F3)", "物件鎖點（F3）"))
        self.snap_enabled.setChecked(True)
        self.osnap_button = QToolButton()
        self.osnap_button.setText(self.label("Snap types", "鎖點類型"))
        self.osnap_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        osnap_menu = QMenu(self.osnap_button)
        self.osnap_actions = {}
        for kind in cad_aids.OSNAP_KINDS:
            action = osnap_menu.addAction(self.snap_label(kind))
            action.setCheckable(True)
            action.setChecked(kind in cad_aids.OSNAP_DEFAULT)
            self.osnap_actions[kind] = action
        self.osnap_button.setMenu(osnap_menu)
        self.ortho = QCheckBox(self.label("Ortho (F8)", "正交（F8）"))
        self.polar_on = QCheckBox(self.label("Polar (F10)", "極座標追蹤（F10）"))
        self.polar_increment = QComboBox()
        for step in cad_aids.POLAR_INCREMENTS:
            self.polar_increment.addItem(f"{step:g}°", step)
        self.polar_increment.setCurrentIndex(1)
        self.grid_on = QCheckBox(self.label("Grid (F7)", "格線（F7）"))
        self.grid_snap = QCheckBox(self.label("Snap to grid (F9)", "格點鎖點（F9）"))
        self.grid_spacing = QDoubleSpinBox()
        self.grid_spacing.setDecimals(6)
        self.grid_spacing.setRange(1e-6, 1e6)
        self.grid_spacing.setValue(1.0)
        self.grid_spacing.setToolTip(self.label("Grid spacing (drawing units)", "格線間距（圖面單位）"))
        self.dynamic_on = QCheckBox(self.label("Dynamic input (F12)", "動態輸入（F12）"))
        self.dynamic_on.setChecked(True)
        self.ortho.toggled.connect(lambda on: on and self.polar_on.setChecked(False))
        self.polar_on.toggled.connect(lambda on: on and self.ortho.setChecked(False))
        for widget in (self.snap_enabled, self.osnap_button, self.ortho, self.polar_on, self.polar_increment,
                       self.grid_on, self.grid_snap, self.grid_spacing, self.dynamic_on):
            aid_row.addWidget(widget)
            if isinstance(widget, QCheckBox):
                widget.toggled.connect(lambda _on: self.canvas.update())
        self.grid_spacing.valueChanged.connect(lambda _v: self.canvas.update())
        aid_row.addStretch()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.point_input = QLineEdit()
        self.point_input.setPlaceholderText("X,Y  /  @ΔX,ΔY  /  @L<A  /  L")
        self.point_input.setToolTip(self.label(
            "X,Y absolute · @ΔX,ΔY relative · @L<A or L<A length and angle from the last point · a single number = "
            "that distance in the cursor's direction (or the angle / factor for Rotate and Scale)",
            "X,Y 絕對座標 · @ΔX,ΔY 相對位移 · @L<A 或 L<A 從上一點的長度與角度 · 只輸入一個數字 = 沿游標方向的距離"
            "（旋轉、縮放時是角度或倍率）"))
        self.point_input.setAccessibleName(self.label("Point coordinates", "點座標"))
        self.point_input.returnPressed.connect(self.enter_point)
        self.point_input.setMaximumWidth(175)
        footer = QHBoxLayout()
        footer.addWidget(self.status, 1)
        footer.addWidget(self.point_input)
        self.coordinates = QLabel()
        footer.addWidget(self.coordinates)
        split = QSplitter()
        root.addWidget(split, 1)
        self.canvas = CadCanvas(self)
        split.addWidget(self.canvas)
        self.canvas.picked.connect(self.pick)
        self.canvas.moved.connect(self.move_node)
        self.canvas.cursor_position.connect(self.show_coordinates)
        self.tool.currentIndexChanged.connect(self.cancel_tool)
        self.side = QTabWidget()
        split.addWidget(self.side)
        split.setStretchFactor(0, 1)
        split.setSizes([790, 290])
        self._layers_panel()
        self._properties_panel()
        root.addLayout(footer)
        for key, widget in (("F3", self.snap_enabled), ("F7", self.grid_on), ("F8", self.ortho),
                            ("F9", self.grid_snap), ("F10", self.polar_on), ("F12", self.dynamic_on)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(widget.toggle)
        self.refresh()

    def label(self, en, zh):
        return zh if self.chinese else en

    # -- 1.1.2: drafting aids, selection, command line -----------------------------------------------------------
    def snap_label(self, kind):
        en, zh = cad_aids.OSNAP_LABELS.get(kind, (kind, kind))
        return self.label(en, zh)

    def osnap_kinds(self):
        return [kind for kind, action in self.osnap_actions.items() if action.isChecked()]

    BASE_TOOLS = ("move", "copy", "rotate", "scale", "stretch")

    def operation_base(self):
        """Where ortho / polar tracking and perpendicular / tangent snaps measure from: the base point of an
        edit (move, copy, rotate, scale, stretch), else the last point picked."""
        if not self.points:
            return None
        return self.points[0] if self.tool.currentData() in self.BASE_TOOLS else self.points[-1]

    EDIT_TOOLS = ("move", "copy", "rotate", "mirror", "scale", "stretch", "polar_array", "dist", "area")

    def edit_pick(self, mode, handle, point):
        """1.1.2: the point-driven edits and measurements."""
        if mode == "dist":
            self.points.append(point)
            if len(self.points) == 2:
                a, b = self.points
                d = b - a
                self.status.setText(self.label("Distance", "距離") + f" {d.magnitude:.9g}   ΔX {d.x:.9g}   ΔY {d.y:.9g}   "
                                    + self.label("angle", "角度") + f" {math.degrees(math.atan2(d.y, d.x)) % 360:.4f}°"
                                    + f"   {self.units.currentText()}")
                self.points.clear()
            self.canvas.update()
            return
        if mode == "area":
            entity = self.cad.doc.entitydb.get(handle) if handle and not self.points else None
            if entity is not None and entity.dxftype() in ("CIRCLE", "LWPOLYLINE"):
                try:
                    self._show_area(*cad_aids.entity_area(entity))
                    self.select(handle)
                    return
                except ValueError:
                    pass
            self.points.append(point)
            self.canvas.update()
            return
        if mode == "stretch":
            if self.stretch_rect is None:
                self.error(self.label("Drag a crossing window first.", "請先拖出交叉框。"))
                return
            self.points.append(point)
            if len(self.points) == 2:
                rect, delta = self.stretch_rect, self.points[1] - self.points[0]
                handles = cad_aids.window_select(self.canvas.paths, rect, True)
                entities = [self.cad.doc.entitydb.get(h) for h in handles]
                entities = [e for e in entities if self.cad.editable(e)]
                self.cancel_tool()
                self.change(lambda: self.cad.stretch_entities(entities, rect, delta))
            return
        entities = self.selected_entities()
        if not entities:
            self.error(self.label("Select objects first (click, Shift-click or drag a window).",
                                  "請先選取物件（點選、Shift 點選或拖框）。"))
            return
        if mode == "polar_array":
            self._polar_array_at(entities, point)
            return
        self.points.append(point)
        if mode == "copy" and len(self.points) >= 2:
            base, target = self.points[0], self.points[-1]
            def copy():
                self.cad.move_entities(entities, target - base, copies=1)
            self.change(copy)
            self.points = [base]                       # stay in Copy: next target
            self.canvas.update()
            return
        if len(self.points) < 2:
            self.canvas.update()
            return
        a, b = self.points[0], self.points[1]
        self.cancel_tool()
        if mode == "move":
            self.change(lambda: self.cad.move_entities(entities, b - a))
        elif mode == "rotate":
            degrees = math.degrees(math.atan2((b - a).y, (b - a).x))
            self._rotate(entities, a, degrees)
        elif mode == "mirror":
            def mirror():
                made = self.cad.mirror_entities(entities, a, b, keep_source=self.keep_source.isChecked())
                self.selection = [e.dxf.handle for e in made]
            self.change(mirror)
        elif mode == "scale":
            self._scale(entities, a, (b - a).magnitude)

    def _rotate(self, entities, base, degrees):
        copy = self.keep_source.isChecked()
        self.change(lambda: self.cad.rotate_entities(entities, base, degrees, copy=copy))

    def _scale(self, entities, base, factor):
        self.change(lambda: self.cad.scale_entities(entities, base, factor))

    def _polar_array_at(self, entities, center):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.label("Polar array", "環形陣列"))
        form = QFormLayout(dialog)
        count = QSpinBox(minimum=2, maximum=1000, value=6)
        angle = QDoubleSpinBox(minimum=-360, maximum=360, decimals=4, value=360)
        rotate = QCheckBox(self.label("Rotate items", "物件跟著旋轉"))
        rotate.setChecked(True)
        form.addRow(self.label("Items (including source)", "數量（含原物件）"), count)
        form.addRow(self.label("Fill angle (°)", "填滿角度（°）"), angle)
        form.addRow(rotate)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self.label("Create array", "建立陣列"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self.label("Cancel", "取消"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.change(lambda: self.cad.polar_array(entities, center, count.value(), angle.value(),
                                                     rotate_items=rotate.isChecked()))

    def _show_area(self, area, perimeter):
        units = self.units.currentText()
        self.status.setText(self.label("Area", "面積") + f" {area:.9g} {units}²   "
                            + self.label("perimeter", "周長") + f" {perimeter:.9g} {units}")

    def selected_entities(self):
        handles = list(self.selection) or ([self.handle] if self.handle else [])
        db = self.cad.doc.entitydb if self.cad is not None else {}
        return [db.get(h) for h in handles if db.get(h) is not None]

    def clear_selection(self):
        self.selection = []
        self.canvas.update()

    def toggle_selection(self, handle):
        if not handle:
            return
        if handle in self.selection:
            self.selection.remove(handle)
        else:
            self.selection.append(handle)
        if self.selection:
            self.select(self.selection[-1], keep=True)
        self._report_selection()

    def box_selected(self, start, end, add=False):
        """Left → right: window (entirely inside). Right → left: crossing (touching). Shift adds."""
        rect = (start.x, start.y, end.x, end.y)
        crossing = end.x < start.x
        if self.tool.currentData() == "stretch":
            self.stretch_rect = rect
            self.status.setText(self.label("Pick the base point.", "請選基準點。"))
            self.canvas.update()
            return
        picked = [h for h in cad_aids.window_select(self.canvas.paths, rect, crossing)
                  if self.cad.unlocked(self.cad.doc.entitydb.get(h))]
        self.selection = list(dict.fromkeys((self.selection if add else []) + picked))
        if self.selection:
            self.select(self.selection[-1], keep=True)
        else:
            self.select(None)
        self._report_selection()

    def _report_selection(self):
        n = len(self.selection)
        self.status.setText(self.label(f"{n} selected", f"已選取 {n} 個") if n else "")
        self.canvas.update()

    def zoom_selection(self):
        handles = self.selection or ([self.handle] if self.handle else [])
        points = [p for h in handles for path in self.canvas.paths.get(h, ()) for p in path]
        if not points:
            self.fit_view()
            return
        minx, maxx = min(p.x for p in points), max(p.x for p in points)
        miny, maxy = min(p.y for p in points), max(p.y for p in points)
        self.canvas.center = Vec2((minx + maxx) / 2, (miny + maxy) / 2)
        self.canvas.scale = 0.8 * min(self.canvas.width() / max(maxx - minx, 1e-6),
                                      self.canvas.height() / max(maxy - miny, 1e-6))
        self.canvas.refresh()

    def erase(self):
        entities = self.selected_entities()
        if not entities:
            return
        def remove():
            self.cad.delete_entities(entities)
            self.handle, self.selection = None, []
        self.change(remove)

    def run_command(self):
        text = self.command_line.text().strip()
        self.command_line.clear()
        if not text:
            text = self.last_command or ""
            if not text:
                return
        action = cad_aids.command(text)
        if action is None:
            self.error(self.label(f"Unknown command: {text}", f"不認得的指令：{text}"))
            return
        self.last_command = text
        simple = {"undo": self.undo, "redo": self.redo, "zoom_all": self.fit_view, "zoom_selection": self.zoom_selection,
                  "erase": self.erase, "offset": self.offset_contour, "array": self.array_selected,
                  "layers": lambda: self.side.setCurrentIndex(0), "ortho": self.ortho.toggle,
                  "osnap": self.snap_enabled.toggle, "grid": self.grid_on.toggle, "snap": self.grid_snap.toggle,
                  "polar": self.polar_on.toggle}
        if action in simple:
            simple[action]()
            self.canvas.setFocus()
            return
        index = self.tool.findData(action)
        if index >= 0:
            self.tool.setCurrentIndex(index)
            self.cancel_tool()
        self.canvas.setFocus()

    def enter_pressed(self):
        """Enter / Space: finish what is open (polyline, area, copies), else repeat the last command."""
        mode = self.tool.currentData()
        if mode == "polyline" and len(self.points) >= 2:
            self.finish_polyline()
        elif mode == "area" and len(self.points) >= 3:
            area, perimeter = cad_aids.polygon_area(self.points)
            self._show_area(area, perimeter)
            self.cancel_tool()
        elif self.points:
            self.cancel_tool()
        elif self.last_command:
            self.command_line.setText("")
            self.run_command()

    def _button(self, layout, en, zh, call):
        button = QPushButton(self.label(en, zh))
        button.clicked.connect(call)
        layout.addWidget(button)
        return button

    def _layers_panel(self):
        page = QWidget()
        form = QFormLayout(page)
        self.layer = QComboBox()
        form.addRow(self.label("Active layer", "目前圖層"), self.layer)
        self.layer.currentIndexChanged.connect(self.refresh_layer)
        self.units = QComboBox()
        for code, title in ((0,"—"), (4,"mm"), (13,"µm"), (5,"cm"), (6,"m"), (1,"in"), (2,"ft")):
            self.units.addItem(title, code)
        self.units.activated.connect(lambda i: self.change(lambda: setattr(self.cad.doc, "units", self.units.itemData(i))))
        form.addRow(self.label("Drawing units", "圖面單位"), self.units)
        self.visible = QCheckBox(self.label("Visible", "顯示"))
        self.locked = QCheckBox(self.label("Locked", "鎖定"))
        self.visible.toggled.connect(lambda visible: self.layer_change("on" if visible else "off"))
        self.locked.toggled.connect(lambda locked: self.layer_change("lock" if locked else "unlock"))
        form.addRow(self.visible, self.locked)
        self._button(form, "New layer", "新增圖層", self.new_layer)
        self._button(form, "Rename layer", "重新命名", self.rename_layer)
        self._button(form, "Remove empty layer", "刪除空圖層", lambda: self.change(
            lambda: self.cad.remove_layer(self.layer.currentText())))
        self._button(form, "Layer colour", "圖層顏色", self.layer_colour)
        self._button(form, "Layer line type", "圖層線型", self.layer_linetype)
        self.side.addTab(page, self.label("Layers", "圖層"))

    def _properties_panel(self):
        page = QWidget()
        form = QFormLayout(page)
        self.selection_label = QLabel()
        form.addRow(self.selection_label)
        self.node_index = QSpinBox()
        self.node_index.setMinimum(1)
        self.node_index.valueChanged.connect(self._select_node)
        form.addRow(self.label("Node", "節點"), self.node_index)
        self.x_value, self.y_value = QDoubleSpinBox(), QDoubleSpinBox()
        for title, field in (("X",self.x_value), ("Y",self.y_value)):
            field.setDecimals(8)
            field.setRange(-1e10, 1e10)
            field.setKeyboardTracking(False)
            form.addRow(title, field)
        self.apply_node = self._button(form, "Apply node coordinates", "更新節點座標", lambda: self.move_node(
            self.handle, self.node, Vec2(self.x_value.value(), self.y_value.value())))
        self.insert_node = self._button(form, "Insert node at midpoint", "在下一段中點加節點", lambda: self.change(
            lambda: self.cad.insert_node(self.entity, self.node)))
        self.remove_node = self._button(form, "Remove node", "刪除節點", lambda: self.change(
            lambda: self.cad.remove_node(self.entity, self.node)))
        self.close_polyline = self._button(form, "Open / close polyline", "切換開放／封閉", self.toggle_closed)
        move = self._button(form, "Move entity", "移動圖元", lambda: self.translate(False))
        copy = self._button(form, "Copy entity", "複製圖元", lambda: self.translate(True))
        rotate = self._button(form, "Rotate entity", "旋轉圖元", self.rotate)
        mirror = self._button(form, "Mirror horizontally", "左右鏡射", lambda: self.change(
            lambda: self.cad.mirror_entity(self.entity)))
        advanced = QPushButton(self.label("More editing tools", "進階修改"))
        menu = QMenu(advanced)
        menu.addAction(self.label("Offset contour…", "等距偏移…"), self.offset_contour)
        menu.addAction(self.label("Rectangular array…", "矩形陣列…"), self.array_selected)
        advanced.setMenu(menu)
        form.addWidget(advanced)
        self.transform_buttons = (move, copy, rotate, mirror, advanced)
        self.move_to_layer = self._button(form, "Move to active layer", "移至目前圖層", self.move_layer)
        self.delete_selection = self._button(form, "Delete entity", "刪除圖元", self.delete)
        self.side.addTab(page, self.label("Properties", "屬性"))

    @property
    def entity(self):
        return self.cad.doc.entitydb.get(self.handle) if self.cad is not None and self.handle else None

    def fit_view(self):
        self.canvas.reframe()
        if self.cad is not None:
            self.canvas.refresh()

    def has_unsaved_changes(self):
        return self.cad is not None and self.revision != self.saved_revision

    def allow_discard(self):
        return not self.has_unsaved_changes() or QMessageBox.question(
            self, "DXF", self.label("Discard unsaved DXF edits?", "放棄未儲存的 DXF 編輯？"),
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, self.label("Open DXF", "開啟 DXF"), "", "AutoCAD DXF (*.dxf)")
        if path and self.allow_discard():
            self.load(path)

    def load(self, path):
        try:
            cad = CadDocument(path)
        except (OSError, ValueError, ezdxf.DXFError) as error:
            self.error(error)
            return False
        self.cad = cad
        self.revision = self.saved_revision = self.next_revision = 0
        self.undo_states.clear()
        self.redo_states.clear()
        self.handle, self.node = None, 0
        self.cancel_tool()
        self.refresh()
        self.fit_view()
        self.status.setText(str(cad.path))
        return True

    def save(self):
        if self.cad is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, self.label("Save DXF copy", "另存 DXF"),
                                             str(self.cad.path.with_stem(self.cad.path.stem+"-edited")),
                                             "AutoCAD DXF (*.dxf)")
        if path:
            try:
                saved = self.cad.save_copy(path)
                self.saved_revision = self.revision
                self.cad.saved_copy = saved
                self.status.setText(str(saved))
            except (OSError, ValueError, ezdxf.DXFError) as error:
                self.error(error)

    def error(self, error):
        self.status.setText(str(error))

    def change(self, action):
        if self.cad is None or self._syncing:
            return
        before = self.cad.state()
        try:
            action()
        except (ValueError, TypeError, ezdxf.DXFError) as error:
            self.cad.restore(before)
            self.refresh()
            self.error(error)
            return
        self.undo_states.append((self.revision, before))
        self.next_revision += 1
        self.revision = self.next_revision
        del self.undo_states[:-24]
        self.redo_states.clear()
        self.refresh()

    def undo(self):
        if self.undo_states:
            self.redo_states.append((self.revision, self.cad.state()))
            self.revision, data = self.undo_states.pop()
            self.cad.restore(data)
            self.refresh()

    def redo(self):
        if self.redo_states:
            self.undo_states.append((self.revision, self.cad.state()))
            self.revision, data = self.redo_states.pop()
            self.cad.restore(data)
            self.refresh()

    def refresh(self):
        loaded = self.cad is not None
        for widget in (self.tool, self.side, self.point_input, self.save_button, self.apply_button, self.mapping_button,
                       self.command_line):
            widget.setEnabled(loaded)
        self.undo_button.setEnabled(bool(self.undo_states))
        self.redo_button.setEnabled(bool(self.redo_states))
        if not loaded:
            return
        active = self.layer.currentText()
        self._syncing = True
        self.layer.clear()
        self.layer.addItems(sorted((layer.dxf.name for layer in self.cad.doc.layers), key=str.casefold))
        self.layer.setCurrentText(active or "0")
        index = self.units.findData(self.cad.units)
        if index < 0:
            self.units.addItem(f"DXF {self.cad.units}", self.cad.units)
            index = self.units.count()-1
        self.units.setCurrentIndex(index)
        self._syncing = False
        self.refresh_layer()
        self.canvas.refresh()
        self.select(self.handle, self.node)

    def refresh_layer(self):
        if self.cad is None or self._syncing or not self.layer.currentText():
            return
        layer = self.cad.doc.layers.get(self.layer.currentText())
        self._syncing = True
        self.visible.setChecked(layer.is_on() and not layer.is_frozen())
        self.locked.setChecked(layer.is_locked())
        self._syncing = False

    def layer_change(self, operation):
        def change_layer():
            layer = self.cad.doc.layers.get(self.layer.currentText())
            getattr(layer, operation)()
            if operation == "on":
                layer.thaw()
        self.change(change_layer)

    def new_layer(self):
        name, ok = QInputDialog.getText(self, "DXF", self.label("Layer name", "圖層名稱"))
        if ok and name.strip():
            self.change(lambda: self.cad.doc.layers.new(name.strip()))
            self.layer.setCurrentText(name.strip())

    def rename_layer(self):
        old = self.layer.currentText()
        name, ok = QInputDialog.getText(self, "DXF", self.label("Layer name", "圖層名稱"), text=old)
        if ok and name.strip() and name.strip() != old:
            self.change(lambda: self.cad.rename_layer(old, name.strip()))
            self.layer.setCurrentText(name.strip())

    def layer_colour(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.change(lambda: setattr(self.cad.doc.layers.get(self.layer.currentText()),
                                        "rgb", (color.red(), color.green(), color.blue())))

    def layer_linetype(self):
        names = [entry.dxf.name for entry in self.cad.doc.linetypes]
        name, ok = QInputDialog.getItem(self, "DXF", self.label("Line type", "線型"), names, editable=False)
        if ok:
            self.change(lambda: setattr(self.cad.doc.layers.get(self.layer.currentText()).dxf, "linetype", name))

    def select(self, handle, node=0, keep=False):
        if not keep:
            self.selection = [handle] if handle else []
        self.handle = handle
        entity = self.entity
        self._syncing = True
        editable = self.cad.editable(entity)
        kind = entity.dxftype() if entity is not None else None
        dimension = kind == "DIMENSION" and self.cad.unlocked(entity)
        nodes = self.cad.nodes(entity) if editable else []
        self.node = min(max(node, 0), max(0, len(nodes)-1))
        self.node_index.setEnabled(bool(nodes))
        self.x_value.setEnabled(bool(nodes))
        self.y_value.setEnabled(bool(nodes))
        self.apply_node.setEnabled(bool(nodes))
        for button in (self.insert_node, self.remove_node, self.close_polyline):
            button.setEnabled(editable and kind == "LWPOLYLINE")
        for button in self.transform_buttons:
            button.setEnabled(editable)
        self.move_to_layer.setEnabled(editable or dimension)
        self.delete_selection.setEnabled(editable or dimension)
        self.node_index.setMaximum(max(1, len(nodes)))
        self.node_index.setValue(self.node+1)
        if nodes:
            p = nodes[self.node]
            self.x_value.setValue(p.x)
            self.y_value.setValue(p.y)
        label = f"{kind} · {entity.dxf.layer}" if entity is not None else self.label("No selection", "尚未選取")
        if kind == "DIMENSION" and (entity.dxf.dimtype & 15) in (0, 1):
            label = f"{self.label('Dimension', '尺寸')}  {entity.get_measurement():.9g} {self.units.currentText()} · {entity.dxf.layer}"
        self.selection_label.setText(label)
        self._syncing = False
        self.canvas.update()

    def _select_node(self, index):
        if not self._syncing:
            self.select(self.handle, index-1)

    def move_node(self, handle, index, point):
        if not self._syncing and handle:
            self.node = index
            self.change(lambda: self.cad.set_node(self.cad.doc.entitydb.get(handle), index, point))

    def toggle_closed(self):
        def toggle():
            entity = self.entity
            self.cad.require_editable(entity)
            if entity.dxftype() != "LWPOLYLINE":
                raise ValueError("Select a polyline.")
            if not entity.closed and len(entity) < 3:
                raise ValueError("A closed polyline needs at least three nodes.")
            entity.closed = not entity.closed
            self.cad.set_polyline(entity, list(entity.get_points("xyseb")))
        self.change(toggle)

    def translate(self, duplicate):
        offsets = []
        for name in ("ΔX", "ΔY"):
            value, ok = QInputDialog.getDouble(self, "DXF", f"{name} ({self.units.currentText()})",
                                                0, -1e9, 1e9, 6)
            if not ok:
                return
            offsets.append(value)
        entities = self.selected_entities()
        def move():
            made = self.cad.move_entities(entities, Vec2(*offsets), copies=1 if duplicate else 0)
            self.selection = [e.dxf.handle for e in made]
            self.handle = self.selection[-1] if self.selection else None
        self.change(move)

    def rotate(self):
        degrees, ok = QInputDialog.getDouble(self, "DXF", self.label("Angle (°)", "角度（°）"),
                                              90, -360, 360, 4)
        if ok:
            entities = self.selected_entities()
            base = self.cad.nodes(self.entity)[0] if self.cad.editable(self.entity) else Vec2(0, 0)
            self.change(lambda: self.cad.rotate_entities(entities, base, degrees))

    def offset_contour(self):
        entity = self.entity
        if not self.cad.editable(entity):
            self.error(self.label("Select an editable line, arc, circle or polyline first.", "請先選取可編輯的線、弧、圓或多段線。"))
            return
        circular = entity.dxftype() in ("CIRCLE", "ARC")
        hint = (self.label("Distance (+ outward, − inward)", "距離（正值向外，負值向內）")
                if circular else self.label("Distance (+ left, − right along the path)", "距離（沿線方向，正值向左，負值向右）"))
        distance, ok = QInputDialog.getDouble(self, "DXF", f"{hint} · {self.units.currentText()}",
                                              0.2, -1e9, 1e9, 8)
        if not ok:
            return
        try:
            copies = self.cad.parallel_copies(entity, distance)
        except (ValueError, ezdxf.DXFError) as error:
            self.error(error)
            return
        tolerance = max(1e-8, 0.35/self.canvas.scale)
        self.preview = [path for item in copies if (path := self.cad.outline(item, tolerance))]
        self.canvas.repaint()
        apply = QMessageBox.question(self, "DXF", self.label("Add the highlighted offset?", "加入畫面標示的偏移圖元？"),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        self.preview.clear()
        self.canvas.update()
        if apply == QMessageBox.StandardButton.Yes:
            def add():
                for target in copies:
                    self.cad.model.add_entity(target)
                self.handle, self.node = copies[0].dxf.handle, 0
            self.change(add)

    def array_selected(self):
        if not self.cad.editable(self.entity):
            self.error(self.label("Select an editable entity first.", "請先選取可編輯的圖元。"))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.label("Rectangular array", "矩形陣列"))
        form = QFormLayout(dialog)
        columns = QSpinBox(minimum=1, maximum=1000, value=2)
        rows = QSpinBox(minimum=1, maximum=1000, value=1)
        dx = QDoubleSpinBox(minimum=-1e9, maximum=1e9, decimals=8, value=1)
        dy = QDoubleSpinBox(minimum=-1e9, maximum=1e9, decimals=8, value=1)
        form.addRow(self.label("Columns (including source)", "欄數（含原圖元）"), columns)
        form.addRow(self.label("Rows (including source)", "列數（含原圖元）"), rows)
        form.addRow(f"ΔX · {self.units.currentText()}", dx)
        form.addRow(f"ΔY · {self.units.currentText()}", dy)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self.label("Create array", "建立陣列"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(self.label("Cancel", "取消"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.change(lambda: self.cad.rectangular_array(self.entity, columns.value(), rows.value(), dx.value(), dy.value()))

    def move_layer(self):
        def move():
            if self.entity is None or not (self.entity.dxftype() == "DIMENSION" and self.cad.unlocked(self.entity)):
                self.cad.require_editable(self.entity)
            self.cad.require_layer(self.layer.currentText())
            self.entity.dxf.layer = self.layer.currentText()
        self.change(move)

    def delete(self):
        self.erase()

    def show_coordinates(self, point):
        units = self.units.currentText()
        self.coordinates.setText(f"X {point.x:.6g}   Y {point.y:.6g}   {units}")

    def enter_point(self):
        mode = self.tool.currentData()
        if mode not in ("line", "rectangle", "polyline", "circle", "arc", "dimension", "yig", "wave", *self.EDIT_TOOLS):
            self.error(self.label("Choose a drawing or placement tool first.", "先選擇畫圖或放置工具。"))
            return
        text = self.point_input.text().strip()
        # Rotate / Scale after the base point: a single number is the angle / the factor (as in AutoCAD)
        if mode in ("rotate", "scale") and len(self.points) == 1 and "," not in text and "<" not in text:
            try:
                value = float(text)
            except ValueError:
                self.error(self.label("Enter a number.", "請輸入數字。"))
                return
            entities, base = self.selected_entities(), self.points[0]
            self.point_input.clear()
            self.cancel_tool()
            (self._rotate if mode == "rotate" else self._scale)(entities, base, value)
            self.canvas.setFocus()
            return
        base = self.operation_base()
        try:
            point = cad_aids.parse_point(text, base, self.canvas._point)
            if not (math.isfinite(point.x) and math.isfinite(point.y)):
                raise ValueError
        except (ValueError, ZeroDivisionError) as error:
            message = str(error)
            if "first point" in message or "relative offset" in message:
                self.error(self.label("Place the first point before entering a relative offset.", "先放第一點，再輸入相對位移。"))
            elif "cursor" in message:
                self.error(self.label("Move the cursor in the direction of the distance first.", "先把游標移到距離的方向。"))
            else:
                self.error(self.label("Enter two numbers, for example 12.5,3.", "請輸入兩個數字，例如 12.5,3。"))
            return
        self.point_input.clear()
        self.pick(None, point, -1, snap=False)
        self.canvas.setFocus()

    def cancel_tool(self, *_):
        self.points.clear()
        self.first_line = None
        self.stretch_rect = None
        mode = self.tool.currentData()
        self.finish.setVisible(mode == "polyline")
        self.trim.setVisible(mode in ("fillet", "chamfer"))
        self.keep_source.setVisible(mode in ("mirror", "rotate"))
        if mode == "rotate":
            self.keep_source.setChecked(False)
        elif mode == "mirror":
            self.keep_source.setChecked(True)
        prompts = {
            "move": ("Select objects, then pick the base point and the target.", "先選物件，再選基準點與目標點。"),
            "copy": ("Pick the base point, then one target per copy (Enter to stop).", "選基準點，再逐一選每份的目標點（Enter 結束）。"),
            "rotate": ("Pick the base point, then the angle (a point or a typed number).", "選基準點，再選角度（點一下或輸入數字）。"),
            "mirror": ("Pick two points of the mirror axis.", "選鏡射軸的兩點。"),
            "scale": ("Pick the base point, then type the factor (or a point at that distance).", "選基準點，再輸入倍率（或點在該距離）。"),
            "stretch": ("Drag a crossing window over the nodes to move, then base point and target.", "拖一個框住要移動節點的交叉框，再選基準點與目標點。"),
            "polar_array": ("Select objects, then pick the array centre.", "先選物件，再選陣列中心。"),
            "dist": ("Pick two points.", "選兩點。"),
            "area": ("Click a closed polyline or circle, or pick corners and press Enter.", "點封閉多段線或圓，或依序點角點後按 Enter。"),
        }
        if mode in prompts:
            self.status.setText(self.label(*prompts[mode]))
        hint = self.label("Pick two measurement points, then place the dimension line.", "選兩個量測點，再選尺寸線位置。")
        if mode == "dimension":
            self.status.setText(hint)
        elif self.status.text() == hint:
            self.status.clear()
        self.canvas.update()

    def pick(self, handle, point, node, *, snap=True):
        mode = self.tool.currentData()
        if mode == "select":
            self.select(self.handle if node >= 0 else handle, node)
            if self.entity is not None:
                self.side.setCurrentIndex(1)
            return
        if mode == "break":
            self.change(lambda: self.cad.break_line(self.cad.doc.entitydb.get(handle), point))
            return
        if mode in ("trim", "join", "fillet", "chamfer"):
            self.corner_pick(handle, point, mode)
            return
        if snap:
            point = self.canvas.snap(point)
        if mode in self.EDIT_TOOLS:
            self.edit_pick(mode, handle, point)
            return
        if mode in ("wave", "yig"):
            try:
                factor = self.cad.mm_per_unit
            except (ValueError, TypeError) as error:
                self.error(error)
                return
            if mode == "yig":
                self.place_yig.emit(point*factor)
                return
        if self.points and self.points[-1].distance(point) < 1e-10:
            return
        self.points.append(point)
        if mode in ("line", "rectangle", "circle", "arc", "dimension") and len(self.points) == (
                3 if mode in ("arc", "dimension") else 2):
            self.draw_points(mode)
        elif mode == "wave" and len(self.points) == 2:
            first, second = self.points
            self.cancel_tool()
            self.place_wave.emit(first*factor, second*factor)

    def finish_polyline(self):
        if len(self.points) >= 2:
            self.draw_points("polyline")

    def draw_points(self, mode):
        points = self.points.copy()
        def draw():
            layer = self.layer.currentText()
            self.cad.require_layer(layer)
            attrs = {"layer": layer}
            if mode == "polyline":
                entity = self.cad.model.add_lwpolyline(points, dxfattribs=attrs)
            elif mode == "rectangle":
                a, b = points
                if a.x == b.x or a.y == b.y:
                    raise ValueError("Pick opposite corners of a rectangle.")
                corners = [a, (b.x,a.y), b, (a.x,b.y)]
                entity = self.cad.model.add_lwpolyline(corners, close=True, dxfattribs=attrs)
            elif mode == "circle":
                entity = self.cad.model.add_circle(points[0], points[0].distance(points[1]), dxfattribs=attrs)
            elif mode == "arc":
                arc = ConstructionArc.from_3p(points[0], points[2], points[1])
                entity = arc.add_to_layout(self.cad.model, dxfattribs=attrs)
            elif mode == "dimension":
                entity = self.cad.add_dimension(*points, layer)
            else:
                entity = self.cad.model.add_line(*points, dxfattribs=attrs)
            self.handle, self.node = entity.dxf.handle, 0
        self.cancel_tool()
        self.change(draw)

    def corner_pick(self, handle, point, mode):
        entity = self.cad.doc.entitydb.get(handle) if handle else None
        if not self.cad.editable(entity):
            self.error(self.label("Choose a visible, unlocked line or polyline.", "請選取可見且未鎖定的線或多段線。"))
            return
        if entity.dxftype() == "LWPOLYLINE" and mode in ("fillet", "chamfer"):
            self.first_line = None
            nodes = self.cad.nodes(entity)
            index = min(range(len(nodes)), key=lambda i: nodes[i].distance(point))
            self.select(handle, index)
            values = self.corner_values(mode)
            if values is not None:
                self.confirm_corner(lambda preview: self.cad.polyline_corner(
                    entity, index, *values, radius=mode=="fillet", trim=self.trim.isChecked(), preview=preview
                ))
        elif entity.dxftype() == "LINE":
            if self.first_line is None:
                self.first_line = (handle, point)
                self.select(handle)
                self.status.setText(self.label("Choose the second line.", "請選第二條線。"))
                return
            first_handle, first_point = self.first_line
            self.first_line = None
            first = self.cad.doc.entitydb.get(first_handle)
            if mode == "join":
                default = 0.001/self.cad.mm_per_unit if self.cad.units else 0.001
                tolerance, ok = QInputDialog.getDouble(self, "DXF", self.label("Join tolerance", "接合容差"),
                                                        default, 0, 1e7, 8)
                if ok:
                    self.change(lambda: self.cad.join_lines(first, entity, tolerance))
                return
            values = self.corner_values(mode)
            if values is not None:
                self.confirm_corner(lambda preview: self.cad.line_corner(
                    first, first_point, entity, point, *values, radius=mode=="fillet",
                    trim=self.trim.isChecked(), sharp=mode=="trim", preview=preview
                ))

    def confirm_corner(self, action):
        try:
            first, second, bulge = action(True)
        except (ValueError, TypeError, ezdxf.DXFError) as error:
            self.error(error)
            return
        if first.distance(second) < 1e-10:
            self.change(lambda: action(False))
            return
        if bulge:
            center, start, end, radius = bulge_to_arc(first, second, bulge)
            sweep = (end-start) % (2*math.pi)
            self.preview = [[center + Vec2.from_angle(start+sweep*i/32, radius) for i in range(33)]]
        else:
            self.preview = [(first, second)]
        self.canvas.repaint()
        apply = QMessageBox.question(self, "DXF", self.label("Apply the highlighted corner?", "套用畫面標示的轉角？"),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        self.preview.clear()
        self.canvas.update()
        if apply == QMessageBox.StandardButton.Yes:
            self.change(lambda: action(False))

    def corner_values(self, mode):
        if mode == "trim":
            return 0.0, 0.0
        names = [self.label("Radius","半徑")] if mode == "fillet" else [
            self.label("First distance","第一側距離"), self.label("Second distance","第二側距離")
        ]
        values = []
        for name in names:
            value, ok = QInputDialog.getDouble(self, "DXF", f"{name} ({self.units.currentText()})",
                                                0.2, 0.000001, 1e9, 6)
            if not ok:
                return None
            values.append(value)
        return (values[0], values[-1])

    def apply_to_figure(self):
        if self.cad is not None:
            self.applies.emit(self.cad)

    def configure_layer_mapping(self):
        if self.cad is None:
            return
        dialog = LayerMappingDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            mapping = dialog.mapping()
            if mapping != read_layer_mapping(self.cad.doc):
                self.change(lambda: write_layer_mapping(self.cad.doc, mapping))
