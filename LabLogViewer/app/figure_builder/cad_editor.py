"""2D DXF editing inside the Figure Builder process."""

from __future__ import annotations

import math

import ezdxf
from ezdxf import colors
from ezdxf.math import ConstructionArc, Vec2, bulge_to_arc
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSpinBox,
    QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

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
        self.setMinimumSize(420, 270)
        self.scale = 1.0
        self.center = Vec2(0, 0)
        self.paths = {}
        self.annotations = {}
        self._press = None
        self._point = None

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
        for entity in cad.model:
            if not cad.visible(entity):
                continue
            handle = entity.dxf.handle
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
            selected = handle == self.editor.handle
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
        if not self.editor.snap_enabled.isChecked():
            return point
        candidates = []
        for entity in self.editor.cad.model:
            if not self.editor.cad.editable(entity):
                continue
            nodes = self.editor.cad.nodes(entity)
            candidates.extend(p for i, p in enumerate(nodes) if (entity.dxf.handle, i) != omit)
            if entity.dxftype() == "LINE":
                candidates.append((nodes[0]+nodes[1])*0.5)
        nearest = min(candidates, key=point.distance, default=point)
        return nearest if nearest.distance(point) <= 9/self.scale else point

    def mousePressEvent(self, event):
        if self.editor.cad is None:
            return
        self._press = (event.button(), event.position(), self.center)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self._press and self._press[0] == Qt.MouseButton.MiddleButton:
            delta = point-self._press[1]
            self.center = self._press[2] - Vec2(delta.x()/self.scale, -delta.y()/self.scale)
        if self.editor.cad is not None:
            self._point = self.snap(self.world(point))
            self.cursor_position.emit(self._point)
        self.update()

    def mouseReleaseEvent(self, event):
        start = self._press
        self._press = None
        if not start or event.button() != Qt.MouseButton.LeftButton:
            return
        before, after = self.world(start[1]), self.world(event.position())
        node = self._node_at(before) if self.editor.tool.currentData() == "select" else -1
        if node >= 0 and (start[1]-event.position()).manhattanLength() >= 3:
            self.moved.emit(self.editor.handle, node, self.snap(after, (self.editor.handle, node)))
        else:
            self.picked.emit(self._nearest(after), after, node)
        self.update()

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
            ("yig","Place YIG","放置 YIG"), ("wave","Place wave: two points","放置波形：選兩點"),
        ):
            self.tool.addItem(self.label(en, zh), value)
        mode_row.addWidget(self.tool)
        self.snap_enabled = QCheckBox(self.label("Snap", "吸附"))
        self.snap_enabled.setChecked(True)
        mode_row.addWidget(self.snap_enabled)
        self.trim = QCheckBox(self.label("Trim source lines", "修剪原線"))
        self.trim.setChecked(True)
        mode_row.addWidget(self.trim)
        self.finish = self._button(mode_row, "Finish polyline", "完成多段線", self.finish_polyline)
        self._button(mode_row, "Cancel tool", "取消操作", self.cancel_tool)
        mode_row.addStretch()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.point_input = QLineEdit()
        self.point_input.setPlaceholderText("X,Y  /  @ΔX,ΔY")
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
        self.refresh()

    def label(self, en, zh):
        return zh if self.chinese else en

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
        self.selection = QLabel()
        form.addRow(self.selection)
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
        for widget in (self.tool, self.side, self.point_input, self.save_button, self.apply_button, self.mapping_button):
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

    def select(self, handle, node=0):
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
        self.selection.setText(label)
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
        def move():
            target = self.cad.offset_entity(self.entity, Vec2(*offsets), duplicate=duplicate)
            self.handle = target.dxf.handle
        self.change(move)

    def rotate(self):
        degrees, ok = QInputDialog.getDouble(self, "DXF", self.label("Angle (°)", "角度（°）"),
                                              90, -360, 360, 4)
        if ok:
            self.change(lambda: self.cad.rotate_entity(self.entity, degrees))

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
        def remove():
            self.cad.delete_entity(self.entity)
            self.handle = None
        self.change(remove)

    def show_coordinates(self, point):
        units = self.units.currentText()
        self.coordinates.setText(f"X {point.x:.6g}   Y {point.y:.6g}   {units}")

    def enter_point(self):
        mode = self.tool.currentData()
        if mode not in ("line", "rectangle", "polyline", "circle", "arc", "dimension", "yig", "wave"):
            self.error(self.label("Choose a drawing or placement tool first.", "先選擇畫圖或放置工具。"))
            return
        text = self.point_input.text().strip()
        try:
            x, y = map(float, text.lstrip("@").split(","))
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError
        except ValueError:
            self.error(self.label("Enter two numbers, for example 12.5,3.", "請輸入兩個數字，例如 12.5,3。"))
            return
        point = Vec2(x, y)
        if text.startswith("@"):
            if not self.points:
                self.error(self.label("Place the first point before entering a relative offset.", "先放第一點，再輸入相對位移。"))
                return
            point += self.points[-1]
        self.point_input.clear()
        self.pick(None, point, -1, snap=False)

    def cancel_tool(self, *_):
        self.points.clear()
        self.first_line = None
        mode = self.tool.currentData()
        self.finish.setVisible(mode == "polyline")
        self.trim.setVisible(mode in ("fillet", "chamfer"))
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
