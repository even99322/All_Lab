"""Editable 2D model space backed by the original DXF document."""

from __future__ import annotations

import io
import math
import os
import tempfile
from pathlib import Path

import ezdxf
from ezdxf.math import Matrix44, Vec2, bulge_to_arc
from ezdxf.path import make_path
from ezdxf.units import conversion_factor
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

from .dxf_import import LayerMapping, read_layer_mapping, write_layer_mapping

EDITABLE = {"LINE", "LWPOLYLINE", "ARC", "CIRCLE"}
VISIBLE_PATHS = EDITABLE | {"POLYLINE", "ELLIPSE", "SPLINE"}


def xy(value):
    return Vec2(value[0], value[1])


def corner_points(vertex, previous, following, first, second, *, radius=False):
    """Tangent points and DXF bulge for a straight-line corner."""
    a, b = previous - vertex, following - vertex
    if a.magnitude < 1e-10 or b.magnitude < 1e-10:
        raise ValueError("The corner contains a zero-length segment.")
    u, v = a.normalize(), b.normalize()
    angle = math.acos(max(-1.0, min(1.0, u.dot(v))))
    if not 1e-8 < angle < math.pi - 1e-8:
        raise ValueError("Choose two non-parallel lines.")
    if radius:
        if first <= 0:
            raise ValueError("The radius must be positive.")
        first = second = first / math.tan(angle / 2)
    if min(first, second) < 0 or first + second <= 0:
        raise ValueError("Enter positive corner distances.")
    if first >= a.magnitude - 1e-10 or second >= b.magnitude - 1e-10:
        raise ValueError("The corner is too large for the selected segments.")
    bend = math.copysign(math.pi - angle, (-u).det(v))
    return vertex + u * first, vertex + v * second, math.tan(bend / 4) if radius else 0.0


class CadDocument:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.doc = ezdxf.readfile(self.path)
        self.saved_copy = None

    @property
    def model(self):
        return self.doc.modelspace()

    @property
    def units(self):
        return int(self.doc.units)

    @property
    def mm_per_unit(self):
        if not self.units:
            raise ValueError("Choose the drawing units before using the 3D view.")
        return conversion_factor(self.units, ezdxf.units.MM)

    def state(self):
        stream = io.StringIO()
        self.doc.write(stream)
        return stream.getvalue()

    def restore(self, state):
        self.doc = ezdxf.read(io.StringIO(state))

    def save_copy(self, path):
        path = Path(path).with_suffix(".dxf").resolve()
        if path == self.path or (path.exists() and self.path.exists() and os.path.samefile(path, self.path)):
            raise ValueError("Choose a different name for the DXF copy.")
        with tempfile.NamedTemporaryFile(suffix=".dxf", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
        try:
            self.doc.saveas(temporary)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return path

    def visible(self, entity):
        layer = self.doc.layers.get(entity.dxf.layer) if entity.dxf.layer in self.doc.layers else None
        return not bool(entity.dxf.get("invisible", 0)) and (
            layer is None or (layer.is_on() and not layer.is_frozen())
        )

    def unlocked(self, entity):
        return entity is not None and self.visible(entity) and (
            entity.dxf.layer not in self.doc.layers or not self.doc.layers.get(entity.dxf.layer).is_locked()
        )

    def editable(self, entity):
        if not self.unlocked(entity) or entity.dxftype() not in EDITABLE:
            return False
        kind = entity.dxftype()
        if kind == "LINE":
            return abs(entity.dxf.start.z) < 1e-9 and abs(entity.dxf.end.z) < 1e-9
        if tuple(entity.dxf.extrusion) != (0.0, 0.0, 1.0):
            return False
        return abs(entity.dxf.elevation if kind == "LWPOLYLINE" else entity.dxf.center.z) < 1e-9

    @staticmethod
    def outline(entity, tolerance):
        if entity.dxftype() not in VISIBLE_PATHS:
            return ()
        try:
            return tuple(xy(p) for p in make_path(entity).flattening(tolerance, segments=8))
        except (ValueError, TypeError, NotImplementedError):
            return ()

    @staticmethod
    def nodes(entity):
        kind = entity.dxftype()
        if kind == "LINE":
            return [xy(entity.dxf.start), xy(entity.dxf.end)]
        if kind == "LWPOLYLINE":
            return [xy(p) for p in entity.get_points("xy")]
        center = xy(entity.dxf.center)
        radius = entity.dxf.radius
        angles = (0,) if kind == "CIRCLE" else (entity.dxf.start_angle, entity.dxf.end_angle)
        return [center, *(center + Vec2.from_deg_angle(a, radius) for a in angles)]

    def set_node(self, entity, index, point):
        self.require_editable(entity)
        point = xy(point)
        kind = entity.dxftype()
        if kind == "LINE":
            other = self.nodes(entity)[1-index]
            if other.distance(point) < 1e-10:
                raise ValueError("A line needs distinct endpoints.")
            setattr(entity.dxf, ("start", "end")[index], (point.x, point.y, 0))
        elif kind == "LWPOLYLINE":
            rows = list(entity.get_points("xyseb"))
            old = rows[index]
            rows[index] = (point.x, point.y, *old[2:])
            self.set_polyline(entity, rows)
        elif index == 0:
            entity.dxf.center = (point.x, point.y, 0)
        else:
            center = xy(entity.dxf.center)
            vector = point - center
            if vector.magnitude < 1e-10:
                raise ValueError("Keep the control point away from the centre.")
            if kind == "CIRCLE":
                entity.dxf.radius = vector.magnitude
            else:
                setattr(entity.dxf, ("start_angle", "end_angle")[index-1], vector.angle_deg % 360.0)

    def require_editable(self, *entities):
        if any(not self.editable(entity) for entity in entities):
            raise ValueError("Select an editable entity on a visible, unlocked layer.")

    def require_layer(self, name):
        layer = self.doc.layers.get(name)
        if layer.is_locked() or layer.is_frozen() or layer.is_off():
            raise ValueError("Choose a visible, unlocked layer.")

    def remove_layer(self, name):
        if name.casefold() in {"0", "defpoints"}:
            raise ValueError("This DXF layer is reserved.")
        if self.doc.layers.get(name).is_locked():
            raise ValueError("Unlock the layer before removing it.")
        for layout in self.doc.blocks:
            if any(e.dxf.get("layer", "0").casefold() == name.casefold()
                   for e in layout if e.dxf.is_supported("layer")):
                raise ValueError("Move the entities on this layer before removing it.")
        self.doc.layers.remove(name)
        self._replace_mapping_layer(name, None)

    def rename_layer(self, name, new_name):
        self.doc.layers.get(name).rename(new_name)
        self._replace_mapping_layer(name, new_name)

    def _replace_mapping_layer(self, name, new_name):
        mapping = read_layer_mapping(self.doc)
        if not mapping or name.casefold() not in {item.casefold() for item in mapping.sources.values()}:
            return
        sources = {role: new_name if old.casefold() == name.casefold() else old
                   for role, old in mapping.sources.items()}
        write_layer_mapping(self.doc, LayerMapping(mapping.mode, {role: name for role, name in sources.items() if name}))

    @staticmethod
    def set_polyline(entity, rows):
        points = [xy(p) for p in rows]
        pairs = zip(points, points[1:] + (points[:1] if entity.closed else []))
        if any(a.distance(b) < 1e-10 for a, b in pairs):
            raise ValueError("Adjacent nodes must be distinct.")
        entity.set_points(rows, format="xyseb")

    def insert_node(self, entity, index):
        self.require_editable(entity)
        if entity.dxftype() != "LWPOLYLINE":
            raise ValueError("Select a polyline node with a following segment.")
        rows = list(entity.get_points("xyseb"))
        if index == len(rows)-1 and not entity.closed:
            raise ValueError("Select a node with a following segment.")
        row, end = rows[index], rows[(index + 1) % len(rows)]
        a, b = xy(row), xy(end)
        bulge = float(row[4])
        normal = (b-a).orthogonal(ccw=False)
        middle = (a+b)*0.5 + normal*(bulge*0.5)
        half = math.tan(math.atan(bulge)*0.5)
        width = (row[2]+row[3])*0.5
        rows[index] = (*a, row[2], width, half)
        rows.insert(index+1, (*middle, width, row[3], half))
        self.set_polyline(entity, rows)

    def remove_node(self, entity, index):
        self.require_editable(entity)
        if entity.dxftype() != "LWPOLYLINE":
            raise ValueError("Only polyline nodes can be removed.")
        rows = list(entity.get_points("xyseb"))
        if len(rows) <= (3 if entity.closed else 2):
            raise ValueError("The polyline needs its remaining nodes.")
        if (index > 0 or entity.closed) and (index < len(rows)-1 or entity.closed):
            prev = (index - 1) % len(rows)
            if abs(rows[prev][4]) > 1e-12 or abs(rows[index][4]) > 1e-12:
                raise ValueError("This node joins a curved segment. Edit the arc or split the polyline first.")
        del rows[index]
        self.set_polyline(entity, rows)

    def offset_entity(self, entity, delta, *, duplicate=False):
        self.require_editable(entity)
        target = entity.copy() if duplicate else entity
        if duplicate:
            self.model.add_entity(target)
        target.translate(delta.x, delta.y, 0)
        return target

    def parallel_copies(self, entity, distance):
        """Build unbound copies for preview. Positive is left of a path or outward for a circle."""
        self.require_editable(entity)
        if not math.isfinite(distance) or distance == 0:
            raise ValueError("Enter a finite, nonzero offset distance.")
        kind = entity.dxftype()
        if kind == "LINE":
            a, b = self.nodes(entity)
            if (b-a).magnitude <= 1e-12:
                raise ValueError("A zero-length line has no offset direction.")
            dx, dy = (b-a).orthogonal().normalize(distance)
            return [entity.copy().translate(dx, dy, 0)]
        if kind in ("ARC", "CIRCLE"):
            radius = entity.dxf.radius + distance
            if radius <= 0:
                raise ValueError("The offset would reduce the radius to zero or below.")
            target = entity.copy()
            target.dxf.radius = radius
            return [target]

        rows = list(entity.get_points("xyseb"))
        segments = rows if entity.closed else rows[:-1]
        widths = {width for segment in segments for width in segment[2:4]}
        if any(abs(segment[4]) > 1e-12 for segment in segments) or len(widths) > 1:
            raise ValueError("Offset a straight polyline with constant width, or select a separate arc.")
        width = entity.dxf.const_width or next(iter(widths), 0)
        points = [tuple(row[:2]) for row in rows]
        if len(set(points)) < (3 if entity.closed else 2):
            raise ValueError("The polyline needs distinct points.")
        if entity.closed:
            shape = Polygon(points)
            if not shape.is_valid:
                raise ValueError("Close a simple contour before offsetting it.")
            winding = 1 if shape.exterior.is_ccw else -1
            offset = shape.buffer(-distance*winding, join_style="mitre")
            parts = offset.geoms if offset.geom_type == "MultiPolygon" else [offset]
            oriented = [orient(part, sign=winding) for part in parts if not part.is_empty]
            paths = [ring.coords[:-1] for part in oriented for ring in (part.exterior, *part.interiors)]
        else:
            shape = LineString(points)
            if not shape.is_simple:
                raise ValueError("Offset a polyline without crossings.")
            offset = shape.offset_curve(distance, join_style="mitre")
            parts = offset.geoms if offset.geom_type == "MultiLineString" else [offset]
            paths = [part.coords for part in parts if not part.is_empty]
        if not paths:
            raise ValueError("The selected distance leaves no offset contour.")
        copies = []
        for path in paths:
            target = entity.copy()
            target.set_points(path, format="xy")
            target.dxf.const_width = width
            copies.append(target)
        return copies

    def rectangular_array(self, entity, columns, rows, dx, dy):
        self.require_editable(entity)
        if not (1 <= columns and 1 <= rows and 2 <= columns*rows <= 1000):
            raise ValueError("Use between 2 and 1000 total entities, including the original.")
        if not math.isfinite(dx) or not math.isfinite(dy) or (columns > 1 and dx == 0) or (rows > 1 and dy == 0):
            raise ValueError("Use a finite, nonzero spacing for every repeated axis.")
        return [
            self.offset_entity(entity, Vec2(column*dx, row*dy), duplicate=True)
            for row in range(rows) for column in range(columns) if column or row
        ]

    def add_dimension(self, first, second, position, layer):
        self.require_layer(layer)
        direction = second-first
        length = direction.magnitude
        if length <= 1e-10:
            raise ValueError("A dimension needs two distinct measurement points.")
        distance = direction.normalize().det(position-first)
        if abs(distance) <= 1e-10:
            raise ValueError("Place the dimension line away from the measured segment.")
        height = min(length/9, max(abs(distance)/4, length/40))
        dimension = self.model.add_aligned_dim(
            first, second, distance, dimstyle="Standard", dxfattribs={"layer": layer},
            override={"dimtxt": height, "dimasz": height, "dimexo": height/4, "dimexe": height/3,
                      "dimgap": height/2, "dimdec": 6, "dimzin": 8},
        )
        dimension.render()
        return dimension.dimension

    def delete_entity(self, entity):
        if not self.editable(entity) and not (self.unlocked(entity) and entity.dxftype() == "DIMENSION"):
            raise ValueError("Select an editable entity on a visible, unlocked layer.")
        self.model.delete_entity(entity)

    def rotate_entity(self, entity, degrees):
        self.require_editable(entity)
        x, y = self.nodes(entity)[0]
        entity.transform(Matrix44.chain(Matrix44.translate(-x, -y, 0),
                         Matrix44.z_rotate(math.radians(degrees)), Matrix44.translate(x, y, 0)))

    def mirror_entity(self, entity):
        self.require_editable(entity)
        x, _ = self.nodes(entity)[0]
        kind = entity.dxftype()
        if kind == "LINE":
            for field in ("start", "end"):
                point = getattr(entity.dxf, field)
                setattr(entity.dxf, field, (2*x-point.x, point.y, 0))
        elif kind == "LWPOLYLINE":
            self.set_polyline(entity, [(2*x-px, y, start, end, -bulge)
                                       for px, y, start, end, bulge in entity.get_points("xyseb")])
        elif kind == "ARC":
            start, end = entity.dxf.start_angle, entity.dxf.end_angle
            entity.dxf.start_angle, entity.dxf.end_angle = (180-end) % 360, (180-start) % 360

    def break_line(self, entity, point):
        self.require_editable(entity)
        if entity.dxftype() != "LINE":
            raise ValueError("Choose a straight line.")
        a, b = self.nodes(entity)
        edge = b-a
        squared = edge.dot(edge)
        fraction = (xy(point)-a).dot(edge)/squared if squared else 0.0
        if not 1e-8 < fraction < 1-1e-8:
            raise ValueError("Pick an interior point of the line.")
        midpoint = a+edge*fraction
        self.set_node(entity, 1, midpoint)
        self.model.add_line(midpoint, b, dxfattribs=self._attributes(entity))

    def join_lines(self, first, second, tolerance):
        self.require_editable(first, second)
        if first is second or any(e.dxftype() != "LINE" for e in (first, second)):
            raise ValueError("Choose two different lines.")
        if self._attributes(first) != self._attributes(second):
            raise ValueError("Join lines with the same layer and display properties.")
        a, b = self.nodes(first), self.nodes(second)
        i, j = min(((i,j) for i in range(2) for j in range(2)), key=lambda pair: a[pair[0]].distance(b[pair[1]]))
        if a[i].distance(b[j]) > tolerance:
            raise ValueError("The endpoints are farther apart than the join tolerance.")
        joint = (a[i]+b[j])*0.5
        self.model.add_lwpolyline((a[1-i], joint, b[1-j]), dxfattribs=self._attributes(first))
        self.model.delete_entity(first)
        self.model.delete_entity(second)

    @staticmethod
    def _attributes(entity):
        return {key: entity.dxf.get(key) for key in ("layer", "color", "true_color", "linetype", "lineweight")
                if entity.dxf.hasattr(key)}

    def _add_corner(self, a, b, bulge, entity):
        attrs = self._attributes(entity)
        if bulge == 0:
            return self.model.add_line(a, b, dxfattribs=attrs)
        center, start, end, radius = bulge_to_arc(a, b, bulge)
        return self.model.add_arc(center, radius, math.degrees(start), math.degrees(end), dxfattribs=attrs)

    def polyline_corner(self, entity, index, d1, d2, *, radius=False, trim=True, preview=False):
        self.require_editable(entity)
        if entity.dxftype() != "LWPOLYLINE":
            raise ValueError("Select a polyline node.")
        rows = list(entity.get_points("xyseb"))
        if not entity.closed and index in (0, len(rows)-1):
            raise ValueError("Choose a node between two segments.")
        prev, nxt = (index-1) % len(rows), (index+1) % len(rows)
        if abs(rows[prev][4]) > 1e-12 or abs(rows[index][4]) > 1e-12:
            raise ValueError("Choose two straight segments.")
        a, b, bulge = corner_points(xy(rows[index]), xy(rows[prev]), xy(rows[nxt]), d1, d2, radius=radius)
        if trim and any(abs(w) > 1e-12 for i in (prev, index) for w in rows[i][2:4]):
            raise ValueError("Trimmed corners currently require constant-width segments.")
        if preview:
            return a, b, bulge
        if not trim:
            self._add_corner(a, b, bulge, entity)
            return
        rows[index:index+1] = [(*a, 0, 0, bulge), (*b, 0, 0, 0)]
        self.set_polyline(entity, rows)

    def line_corner(self, first, pick1, second, pick2, d1, d2, *,
                    radius=False, trim=True, sharp=False, preview=False):
        self.require_editable(first, second)
        if first is second or any(e.dxftype() != "LINE" for e in (first, second)):
            raise ValueError("Choose two different lines.")
        a, b = self.nodes(first)
        c, d = self.nodes(second)
        edge1, edge2 = b-a, d-c
        determinant = edge1.det(edge2)
        if abs(determinant) <= 1e-10 * edge1.magnitude * edge2.magnitude:
            raise ValueError("Choose two non-parallel lines.")
        vertex = a + edge1 * ((c-a).det(edge2) / determinant)
        def retained(endpoints, pick):
            direction = xy(pick) - vertex
            projections = [(point-vertex).dot(direction) for point in endpoints]
            keep = int(projections[1] > projections[0])
            if projections[keep] <= 1e-14:
                raise ValueError("Pick the side of each line to keep.")
            return keep, endpoints[keep]
        k1, keep1 = retained((a,b), pick1)
        k2, keep2 = retained((c,d), pick2)
        p, q, bulge = (vertex, vertex, 0.0) if sharp else corner_points(
            vertex, keep1, keep2, d1, d2, radius=radius
        )
        if preview:
            return p, q, bulge
        if trim or sharp:
            self.set_node(first, 1-k1, p)
            self.set_node(second, 1-k2, q)
        if not sharp:
            self._add_corner(p, q, bulge, first)

    # -- 1.1.2: AutoCAD-style edits on one or more entities ---------------------------------------------------
    def _editable_all(self, entities):
        entities = [e for e in entities if e is not None]
        if not entities:
            raise ValueError("Select at least one editable entity.")
        self.require_editable(*entities)
        return entities

    def move_entities(self, entities, delta, *, copies=0):
        """Move (copies = 0) or copy ``copies`` times by multiples of ``delta``; returns the new entities."""
        entities = self._editable_all(entities)
        delta = xy(delta)
        if copies <= 0:
            for entity in entities:
                entity.translate(delta.x, delta.y, 0)
            return entities
        made = []
        for k in range(1, copies + 1):
            for entity in entities:
                target = entity.copy()
                self.model.add_entity(target)
                target.translate(delta.x * k, delta.y * k, 0)
                made.append(target)
        return made

    def rotate_entities(self, entities, base, degrees, *, copy=False):
        entities = self._editable_all(entities)
        base = xy(base)
        matrix = Matrix44.chain(Matrix44.translate(-base.x, -base.y, 0), Matrix44.z_rotate(math.radians(degrees)),
                                Matrix44.translate(base.x, base.y, 0))
        targets = []
        for entity in entities:
            target = entity.copy() if copy else entity
            if copy:
                self.model.add_entity(target)
            target.transform(matrix)
            targets.append(target)
        return targets

    def scale_entities(self, entities, base, factor):
        if not math.isfinite(factor) or factor <= 0:
            raise ValueError("The scale factor must be a positive number.")
        entities = self._editable_all(entities)
        base = xy(base)
        matrix = Matrix44.chain(Matrix44.translate(-base.x, -base.y, 0), Matrix44.scale(factor, factor, 1),
                                Matrix44.translate(base.x, base.y, 0))
        for entity in entities:
            entity.transform(matrix)
            if entity.dxftype() == "LWPOLYLINE" and entity.dxf.hasattr("const_width"):
                entity.dxf.const_width = entity.dxf.const_width * factor
        return entities

    @staticmethod
    def _reflect(point, a, b):
        d = (b - a).normalize()
        v = point - a
        return a + d * (2 * v.dot(d)) - v

    def mirror_entities(self, entities, a, b, *, keep_source=True):
        """Mirror about the line a–b (kept flat in the drawing plane: arcs and bulges change direction)."""
        a, b = xy(a), xy(b)
        if a.distance(b) < 1e-12:
            raise ValueError("Pick two different points for the mirror line.")
        entities = self._editable_all(entities)
        axis = math.degrees((b - a).angle)
        made = []
        for entity in entities:
            target = entity.copy() if keep_source else entity
            if keep_source:
                self.model.add_entity(target)
            kind = target.dxftype()
            if kind == "LINE":
                target.dxf.start = (*self._reflect(xy(target.dxf.start), a, b), 0)
                target.dxf.end = (*self._reflect(xy(target.dxf.end), a, b), 0)
            elif kind == "LWPOLYLINE":
                rows = [(*self._reflect(Vec2(x, y), a, b), s, e, -bulge)
                        for x, y, s, e, bulge in target.get_points("xyseb")]
                self.set_polyline(target, rows)
            else:
                target.dxf.center = (*self._reflect(xy(target.dxf.center), a, b), 0)
                if kind == "ARC":
                    start, end = target.dxf.start_angle, target.dxf.end_angle
                    target.dxf.start_angle, target.dxf.end_angle = (2 * axis - end) % 360, (2 * axis - start) % 360
            made.append(target)
        return made

    def stretch_entities(self, entities, rect, delta):
        """AutoCAD STRETCH: nodes inside the crossing window ``rect`` move by ``delta``; an arc or circle moves
        only when it lies entirely inside. Returns how many entities changed."""
        from .cad_aids import inside

        delta = xy(delta)
        changed = 0
        for entity in self._editable_all(entities):
            kind = entity.dxftype()
            if kind == "LINE":
                ends = [xy(entity.dxf.start), xy(entity.dxf.end)]
                moved = [p + delta if inside(rect, p) else p for p in ends]
                if moved != ends:
                    if moved[0].distance(moved[1]) < 1e-10:
                        raise ValueError("The stretch would collapse a line.")
                    entity.dxf.start, entity.dxf.end = (*moved[0], 0), (*moved[1], 0)
                    changed += 1
            elif kind == "LWPOLYLINE":
                rows = list(entity.get_points("xyseb"))
                new = [((x + delta.x, y + delta.y) if inside(rect, Vec2(x, y)) else (x, y)) + tuple(rest)
                       for x, y, *rest in rows]
                if new != rows:
                    self.set_polyline(entity, new)
                    changed += 1
            else:
                from .cad_aids import segments

                points = [s.center + Vec2.from_angle(a, s.radius) for s in segments(entity)
                          for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2)]
                if all(inside(rect, p) for p in points + [xy(entity.dxf.center)]):
                    entity.translate(delta.x, delta.y, 0)
                    changed += 1
        if not changed:
            raise ValueError("No node lies inside the stretch window.")
        return changed

    def polar_array(self, entities, center, count, angle=360.0, *, rotate_items=True):
        """AutoCAD ARRAYPOLAR: ``count`` items (source included) over ``angle`` degrees around ``center``."""
        if not 2 <= count <= 1000:
            raise ValueError("Use between 2 and 1000 items, including the source.")
        if not math.isfinite(angle) or angle == 0:
            raise ValueError("The fill angle must be a nonzero number.")
        entities = self._editable_all(entities)
        center = xy(center)
        step = angle / count if abs(abs(angle) - 360.0) < 1e-9 else angle / (count - 1)
        made = []
        for k in range(1, count):
            if rotate_items:
                made += self.rotate_entities(entities, center, step * k, copy=True)
            else:
                for entity in entities:
                    reference = self.nodes(entity)[0]
                    target = self._polar_position(reference, center, step * k)
                    copy = entity.copy()
                    self.model.add_entity(copy)
                    copy.translate(target.x - reference.x, target.y - reference.y, 0)
                    made.append(copy)
        return made

    @staticmethod
    def _polar_position(point, center, degrees):
        v = point - center
        return center + Vec2.from_deg_angle(v.angle_deg + degrees, v.magnitude)

    def delete_entities(self, entities):
        for entity in [e for e in entities if e is not None]:
            self.delete_entity(entity)
