"""AutoCAD-style drafting aids for the DXF editor (1.1.2, user 2026-12-13).

Pure geometry, no Qt: object snaps (endpoint, midpoint, centre, quadrant, intersection, perpendicular,
tangent, nearest), orthogonal mode, polar tracking, grid snap, typed coordinates (x,y / @dx,dy / @L<A /
L<A / a bare distance along the cursor) and the command aliases of the command line.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ezdxf.math import Vec2, bulge_to_arc

OSNAP_KINDS = ("endpoint", "midpoint", "center", "quadrant", "intersection", "perpendicular", "tangent", "nearest")
OSNAP_DEFAULT = ("endpoint", "midpoint", "center", "intersection")
OSNAP_LABELS = {
    "endpoint": ("Endpoint", "端點"), "midpoint": ("Midpoint", "中點"), "center": ("Centre", "圓心"),
    "quadrant": ("Quadrant", "象限點"), "intersection": ("Intersection", "交點"),
    "perpendicular": ("Perpendicular", "垂足"), "tangent": ("Tangent", "切點"), "nearest": ("Nearest", "最近點"),
}
POLAR_INCREMENTS = (90.0, 45.0, 30.0, 15.0, 10.0, 5.0)

# AutoCAD aliases -> editor tool / command
ALIASES = {
    "L": "line", "LINE": "line", "PL": "polyline", "PLINE": "polyline", "REC": "rectangle", "RECTANG": "rectangle",
    "C": "circle", "CIRCLE": "circle", "A": "arc", "ARC": "arc", "DAL": "dimension", "DIM": "dimension",
    "TR": "trim", "TRIM": "trim", "EX": "trim", "EXTEND": "trim", "BR": "break", "BREAK": "break",
    "J": "join", "JOIN": "join", "F": "fillet", "FILLET": "fillet", "CHA": "chamfer", "CHAMFER": "chamfer",
    "M": "move", "MOVE": "move", "CO": "copy", "CP": "copy", "COPY": "copy", "RO": "rotate", "ROTATE": "rotate",
    "MI": "mirror", "MIRROR": "mirror", "SC": "scale", "SCALE": "scale", "S": "stretch", "STRETCH": "stretch",
    "O": "offset", "OFFSET": "offset", "AR": "array", "ARRAY": "array", "ARRAYRECT": "array",
    "ARRAYPOLAR": "polar_array", "PA": "polar_array", "DI": "dist", "DIST": "dist", "AA": "area", "AREA": "area",
    "E": "erase", "ERASE": "erase", "DEL": "erase", "U": "undo", "UNDO": "undo", "REDO": "redo",
    "Z": "zoom_all", "ZE": "zoom_all", "ZOOM": "zoom_all", "ZS": "zoom_selection", "SEL": "select", "SELECT": "select",
    "LA": "layers", "LAYER": "layers", "ORTHO": "ortho", "OS": "osnap", "OSNAP": "osnap", "GRID": "grid",
    "SNAP": "snap", "POLAR": "polar",
}


@dataclass(frozen=True)
class Segment:
    """A straight piece (bulge 0) or an arc of an entity, in drawing coordinates."""
    a: Vec2
    b: Vec2
    center: Vec2 | None = None
    radius: float = 0.0
    start: float = 0.0          # radians, counter-clockwise from start to end
    end: float = 0.0
    full: bool = False          # a whole circle

    @property
    def is_arc(self) -> bool:
        return self.center is not None


def _arc_from_bulge(a: Vec2, b: Vec2, bulge: float) -> Segment:
    center, start, end, radius = bulge_to_arc(a, b, bulge)
    return Segment(a, b, Vec2(center), float(radius), float(start), float(end))


def segments(entity) -> list[Segment]:
    """The straight and curved pieces of LINE / LWPOLYLINE / ARC / CIRCLE (others: none)."""
    kind = entity.dxftype()
    if kind == "LINE":
        return [Segment(Vec2(entity.dxf.start), Vec2(entity.dxf.end))]
    if kind == "LWPOLYLINE":
        rows = list(entity.get_points("xyb"))
        pairs = list(zip(rows, rows[1:] + (rows[:1] if entity.closed else [])))
        out = []
        for (x1, y1, bulge), (x2, y2, _b) in pairs:
            a, b = Vec2(x1, y1), Vec2(x2, y2)
            if a.distance(b) < 1e-12:
                continue
            out.append(_arc_from_bulge(a, b, bulge) if abs(bulge) > 1e-12 else Segment(a, b))
        return out
    if kind in ("ARC", "CIRCLE"):
        center, radius = Vec2(entity.dxf.center), float(entity.dxf.radius)
        if kind == "CIRCLE":
            p = center + Vec2(radius, 0)
            return [Segment(p, p, center, radius, 0.0, 2 * math.pi, True)]
        s, e = math.radians(entity.dxf.start_angle), math.radians(entity.dxf.end_angle)
        return [Segment(center + Vec2.from_angle(s, radius), center + Vec2.from_angle(e, radius), center, radius, s, e)]
    return []


def _on_arc(seg: Segment, angle: float) -> bool:
    if seg.full:
        return True
    sweep = (seg.end - seg.start) % (2 * math.pi) or 2 * math.pi
    return (angle - seg.start) % (2 * math.pi) <= sweep + 1e-9


def _intersections(s: Segment, t: Segment) -> list[Vec2]:
    if not s.is_arc and not t.is_arc:
        d1, d2 = s.b - s.a, t.b - t.a
        den = d1.det(d2)
        if abs(den) < 1e-15:
            return []
        u = (t.a - s.a).det(d2) / den
        v = (t.a - s.a).det(d1) / den
        if -1e-9 <= u <= 1 + 1e-9 and -1e-9 <= v <= 1 + 1e-9:
            return [s.a + d1 * u]
        return []
    if s.is_arc and not t.is_arc:
        s, t = t, s
    if not s.is_arc:                                   # line s with arc t
        d = s.b - s.a
        f = s.a - t.center
        a, b, c = d.dot(d), 2 * f.dot(d), f.dot(f) - t.radius ** 2
        disc = b * b - 4 * a * c
        if a < 1e-18 or disc < 0:
            return []
        out = []
        for u in {(-b - math.sqrt(disc)) / (2 * a), (-b + math.sqrt(disc)) / (2 * a)}:
            p = s.a + d * u
            if -1e-9 <= u <= 1 + 1e-9 and _on_arc(t, (p - t.center).angle):
                out.append(p)
        return out
    d = t.center - s.center                            # two arcs
    dist = d.magnitude
    if dist < 1e-12 or dist > s.radius + t.radius + 1e-12 or dist < abs(s.radius - t.radius) - 1e-12:
        return []
    a = (s.radius ** 2 - t.radius ** 2 + dist ** 2) / (2 * dist)
    h = math.sqrt(max(s.radius ** 2 - a * a, 0.0))
    mid = s.center + d * (a / dist)
    perp = Vec2(-d.y, d.x) / dist
    out = []
    for p in {(mid + perp * h).round(12), (mid - perp * h).round(12)}:
        p = Vec2(p)
        if _on_arc(s, (p - s.center).angle) and _on_arc(t, (p - t.center).angle):
            out.append(p)
    return out


def _closest_on(seg: Segment, point: Vec2) -> Vec2:
    if not seg.is_arc:
        edge = seg.b - seg.a
        sq = edge.dot(edge)
        u = min(1.0, max(0.0, (point - seg.a).dot(edge) / sq)) if sq else 0.0
        return seg.a + edge * u
    v = point - seg.center
    angle = v.angle if v.magnitude > 1e-12 else seg.start
    if not _on_arc(seg, angle):
        ends = (seg.a, seg.b)
        return min(ends, key=point.distance)
    return seg.center + Vec2.from_angle(angle, seg.radius)


def snap_candidates(entity_segments: list[list[Segment]], cursor: Vec2, kinds, base: Vec2 | None = None,
                    radius: float = 1.0) -> list[tuple[Vec2, str]]:
    """Object-snap points near ``cursor`` (within ``radius``): (point, kind). ``base`` is the previous point
    (for perpendicular and tangent)."""
    kinds = set(kinds)
    found: list[tuple[Vec2, str]] = []
    near = [seg for segs in entity_segments for seg in segs
            if _closest_on(seg, cursor).distance(cursor) <= radius * 3
            or (seg.is_arc and seg.center.distance(cursor) <= radius)]      # hovering a centre shows it too
    for seg in near:
        if "endpoint" in kinds and not seg.full:
            found += [(seg.a, "endpoint"), (seg.b, "endpoint")]
        if "midpoint" in kinds and not seg.full:
            if seg.is_arc:
                sweep = (seg.end - seg.start) % (2 * math.pi)
                found.append((seg.center + Vec2.from_angle(seg.start + sweep / 2, seg.radius), "midpoint"))
            else:
                found.append(((seg.a + seg.b) * 0.5, "midpoint"))
        if seg.is_arc:
            if "center" in kinds:
                found.append((seg.center, "center"))
            if "quadrant" in kinds:
                for q in range(4):
                    angle = q * math.pi / 2
                    if _on_arc(seg, angle):
                        found.append((seg.center + Vec2.from_angle(angle, seg.radius), "quadrant"))
        if base is not None and "perpendicular" in kinds:
            if seg.is_arc:
                v = base - seg.center
                if v.magnitude > 1e-12:
                    p = seg.center + v.normalize(seg.radius)
                    if _on_arc(seg, (p - seg.center).angle):
                        found.append((p, "perpendicular"))
            else:
                edge = seg.b - seg.a
                sq = edge.dot(edge)
                if sq:
                    u = (base - seg.a).dot(edge) / sq
                    if 0 <= u <= 1:
                        found.append((seg.a + edge * u, "perpendicular"))
        if base is not None and "tangent" in kinds and seg.is_arc:
            v = base - seg.center
            dist = v.magnitude
            if dist > seg.radius + 1e-12:
                alpha = math.acos(seg.radius / dist)
                for sign in (1, -1):
                    angle = v.angle + sign * alpha
                    if _on_arc(seg, angle):
                        found.append((seg.center + Vec2.from_angle(angle, seg.radius), "tangent"))
    if "intersection" in kinds:
        for i, s in enumerate(near):
            for t in near[i + 1:]:
                found += [(p, "intersection") for p in _intersections(s, t)]
    found = [(p, k) for p, k in found if p.distance(cursor) <= radius]
    if not found and "nearest" in kinds and near:
        p = min((_closest_on(seg, cursor) for seg in near), key=cursor.distance)
        if p.distance(cursor) <= radius:
            found.append((p, "nearest"))
    return found


PRIORITY = {k: i for i, k in enumerate(("endpoint", "intersection", "center", "midpoint", "quadrant",
                                        "perpendicular", "tangent", "nearest"))}


def best_snap(candidates: list[tuple[Vec2, str]], cursor: Vec2):
    """The closest candidate; on a tie the stronger kind (endpoint before nearest)."""
    if not candidates:
        return None
    return min(candidates, key=lambda c: (round(c[0].distance(cursor), 9), PRIORITY.get(c[1], 99)))


def ortho(base: Vec2, point: Vec2) -> Vec2:
    d = point - base
    return Vec2(point.x, base.y) if abs(d.x) >= abs(d.y) else Vec2(base.x, point.y)


def polar(base: Vec2, point: Vec2, increment: float, tolerance_deg: float = 4.0):
    """(tracked point, angle in degrees) when the direction is within ``tolerance_deg`` of a multiple of
    ``increment``, else None. The distance from ``base`` is kept."""
    d = point - base
    if d.magnitude < 1e-12 or increment <= 0:
        return None
    angle = math.degrees(math.atan2(d.y, d.x)) % 360.0
    nearest = round(angle / increment) * increment
    if abs((angle - nearest + 180) % 360 - 180) > tolerance_deg:
        return None
    return base + Vec2.from_deg_angle(nearest, d.magnitude), nearest % 360.0


def grid(point: Vec2, spacing: float) -> Vec2:
    if spacing <= 0:
        return point
    return Vec2(round(point.x / spacing) * spacing, round(point.y / spacing) * spacing)


def parse_point(text: str, last: Vec2 | None, cursor: Vec2 | None = None) -> Vec2:
    """Typed coordinates: ``x,y`` absolute; ``@dx,dy`` relative; ``@L<A`` and ``L<A`` polar from the last point
    (degrees, counter-clockwise from +X); a bare ``L`` is that distance along the cursor direction (direct
    distance entry). Raises ValueError."""
    text = text.strip().replace(" ", "")
    if not text:
        raise ValueError("empty")
    relative = text.startswith("@")
    body = text.lstrip("@")
    if "<" in body:
        length, angle = (float(v) for v in body.split("<", 1))
        if last is None:
            raise ValueError("Place the first point before a polar distance.")
        return last + Vec2.from_deg_angle(angle, length)
    if "," in body:
        x, y = (float(v) for v in body.split(",", 1))
        point = Vec2(x, y)
        if relative:
            if last is None:
                raise ValueError("Place the first point before a relative offset.")
            point = last + point
        return point
    distance = float(body)
    if last is None or cursor is None or (cursor - last).magnitude < 1e-12:
        raise ValueError("Move the cursor in the direction of the distance first.")
    return last + (cursor - last).normalize(distance)


def command(text: str) -> str | None:
    return ALIASES.get(text.strip().upper())


def polygon_area(points: list[Vec2]) -> tuple[float, float]:
    """(area, perimeter) of a closed polygon."""
    if len(points) < 3:
        return 0.0, 0.0
    area = 0.0
    perimeter = 0.0
    for a, b in zip(points, points[1:] + points[:1]):
        area += a.x * b.y - b.x * a.y
        perimeter += a.distance(b)
    return abs(area) / 2, perimeter


def entity_area(entity) -> tuple[float, float]:
    """(area, perimeter) of a CIRCLE or closed LWPOLYLINE (arcs included)."""
    kind = entity.dxftype()
    if kind == "CIRCLE":
        r = float(entity.dxf.radius)
        return math.pi * r * r, 2 * math.pi * r
    if kind == "LWPOLYLINE" and entity.closed:
        from ezdxf.path import make_path

        points = [Vec2(p) for p in make_path(entity).flattening(1e-6, segments=64)]
        if points and points[0].distance(points[-1]) < 1e-12:
            points = points[:-1]
        area, _ = polygon_area(points)
        perimeter = sum(seg.radius * ((seg.end - seg.start) % (2 * math.pi)) if seg.is_arc else seg.a.distance(seg.b)
                        for seg in segments(entity))
        return area, perimeter
    raise ValueError("Choose a circle or a closed polyline.")


def inside(rect: tuple[float, float, float, float], point: Vec2) -> bool:
    x0, y0, x1, y1 = rect
    return min(x0, x1) <= point.x <= max(x0, x1) and min(y0, y1) <= point.y <= max(y0, y1)


def window_select(paths: dict, rect, crossing: bool) -> list[str]:
    """Handles picked by a selection box: window = entirely inside; crossing = any part inside or crossing."""
    x0, y0, x1, y1 = rect
    lo, hi = Vec2(min(x0, x1), min(y0, y1)), Vec2(max(x0, x1), max(y0, y1))
    picked = []
    for handle, path_list in paths.items():
        points = [p for path in path_list for p in path]
        if not points:
            continue
        if crossing:
            hit = any(inside(rect, p) for p in points) or any(
                _segment_hits_box(a, b, lo, hi) for path in path_list for a, b in zip(path, path[1:]))
        else:
            hit = all(inside(rect, p) for p in points)
        if hit:
            picked.append(handle)
    return picked


def _segment_hits_box(a: Vec2, b: Vec2, lo: Vec2, hi: Vec2) -> bool:
    corners = [Vec2(lo.x, lo.y), Vec2(hi.x, lo.y), Vec2(hi.x, hi.y), Vec2(lo.x, hi.y)]
    edges = list(zip(corners, corners[1:] + corners[:1]))
    s = Segment(a, b)
    return any(_intersections(s, Segment(c, d)) for c, d in edges)
