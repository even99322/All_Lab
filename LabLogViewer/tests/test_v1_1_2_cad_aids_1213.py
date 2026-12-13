"""1.1.2 (user, 2026-12-13): AutoCAD-style aids and edits in the DXF editor.

Object snaps, ortho, polar tracking, grid, typed input, command line, window / crossing / Shift selection,
move / copy / rotate / mirror / scale / stretch / polar array, distance and area. Synthetic drawings only."""

from __future__ import annotations

import math

import ezdxf
import pytest
from ezdxf.math import Vec2

from app.figure_builder import cad_aids as A


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _drawing(path):
    doc = ezdxf.new("R2013", units=ezdxf.units.MM)
    m = doc.modelspace()
    m.add_line((0, 0), (10, 0))
    m.add_line((5, -5), (5, 5))
    m.add_circle((20, 0), 3)
    m.add_lwpolyline([(30, 0), (34, 0), (34, 3), (30, 3)], close=True)
    doc.saveas(path)
    return path


def _editor(qapp, tmp_path):
    from app.figure_builder.cad_editor import CadEditor

    editor = CadEditor()
    editor.resize(1200, 760)
    editor.show()
    assert editor.load(str(_drawing(tmp_path / "aids.dxf")))
    qapp.processEvents()
    return editor


def _tool(editor, name):
    editor.tool.setCurrentIndex(editor.tool.findData(name))
    editor.cancel_tool()


def _handles(editor, kind):
    return [e.dxf.handle for e in editor.cad.model if e.dxftype() == kind]


# -- pure geometry ---------------------------------------------------------------------------------------------
def test_object_snaps_find_each_kind():
    doc = ezdxf.new()
    m = doc.modelspace()
    pieces = [A.segments(e) for e in (m.add_line((0, 0), (10, 0)), m.add_line((5, -5), (5, 5)),
                                       m.add_circle((20, 0), 3), m.add_arc((0, 10), 2, 0, 180))]
    pick = lambda cursor, kinds, base=None: A.best_snap(A.snap_candidates(pieces, Vec2(cursor), kinds, base, 0.6),
                                                        Vec2(cursor))
    assert pick((5.1, 0.1), A.OSNAP_KINDS) == (Vec2(5, 0), "intersection")
    assert pick((9.8, 0.2), A.OSNAP_KINDS)[1] == "endpoint"
    assert pick((2.4, 0.1), ["midpoint"]) is None and pick((5.2, 0.1), ["midpoint"])[1] == "midpoint"
    assert pick((20.1, 0.2), ["center"]) == (Vec2(20, 0), "center")
    assert pick((20.1, 3.1), ["quadrant"]) == (Vec2(20, 3), "quadrant")
    assert pick((2.4, 0.1), ["perpendicular"], base=Vec2(2.5, 4)) == (Vec2(2.5, 0), "perpendicular")
    tangent = pick((19.1, 2.9), ["tangent"], base=Vec2(10, 0))
    assert tangent is not None and abs((tangent[0] - Vec2(20, 0)).dot(tangent[0] - Vec2(10, 0))) < 1e-9
    assert pick((7.3, 0.2), ["nearest"]) == (Vec2(7.3, 0), "nearest")


def test_ortho_polar_grid_and_typed_points():
    assert A.ortho(Vec2(0, 0), Vec2(5, 1)) == Vec2(5, 0)
    assert A.ortho(Vec2(0, 0), Vec2(1, 5)) == Vec2(0, 5)
    point, angle = A.polar(Vec2(0, 0), Vec2(5, 5.3), 45)
    assert angle == 45 and abs(point.x - point.y) < 1e-12
    assert A.polar(Vec2(0, 0), Vec2(5, 2), 45) is None
    assert A.grid(Vec2(1.26, 2.74), 0.5) == Vec2(1.5, 2.5)
    assert A.parse_point("10,2", None) == Vec2(10, 2)
    assert A.parse_point("@3,4", Vec2(1, 1)) == Vec2(4, 5)
    assert A.parse_point("@2<90", Vec2(1, 1)).isclose(Vec2(1, 3))
    assert A.parse_point("5", Vec2(0, 0), Vec2(0, 7)).isclose(Vec2(0, 5))
    with pytest.raises(ValueError):
        A.parse_point("@3,4", None)


def test_command_aliases_and_area():
    assert A.command("tr") == "trim" and A.command("MI") == "mirror" and A.command("xyz") is None
    assert A.polygon_area([Vec2(0, 0), Vec2(4, 0), Vec2(4, 3), Vec2(0, 3)]) == (12.0, 14.0)


# -- the editor --------------------------------------------------------------------------------------------------
def test_canvas_snap_pipeline_follows_the_toggles(qapp, tmp_path):
    editor = _editor(qapp, tmp_path)
    canvas = editor.canvas
    canvas.scale = 20.0                                   # 9 px snap radius = 0.45 drawing units
    canvas.refresh()
    assert canvas.snap(Vec2(5.1, 0.1)) == Vec2(5, 0) and canvas.marker[1] == "intersection"
    editor.snap_enabled.setChecked(False)
    editor.tool.setCurrentIndex(editor.tool.findData("line"))       # (changing the tool clears the points)
    editor.points = [Vec2(0, 0)]
    editor.ortho.setChecked(True)
    assert canvas.snap(Vec2(5, 1.2)) == Vec2(5, 0)
    editor.polar_on.setChecked(True)                      # turning polar on turns ortho off, as in AutoCAD
    assert not editor.ortho.isChecked()
    editor.polar_increment.setCurrentIndex(editor.polar_increment.findData(45.0))
    tracked = canvas.snap(Vec2(5, 5.2))
    assert abs(tracked.x - tracked.y) < 1e-9 and canvas.tracking[2] == 45
    editor.polar_on.setChecked(False)
    editor.grid_snap.setChecked(True)
    editor.grid_spacing.setValue(0.5)
    assert canvas.snap(Vec2(1.26, 2.74)) == Vec2(1.5, 2.5)
    editor.close()


def test_command_line_switches_tools_and_repeats(qapp, tmp_path):
    editor = _editor(qapp, tmp_path)
    editor.command_line.setText("REC")
    editor.run_command()
    assert editor.tool.currentData() == "rectangle"
    editor.command_line.setText("l")
    editor.run_command()
    assert editor.tool.currentData() == "line"
    editor.tool.setCurrentIndex(editor.tool.findData("select"))
    editor.run_command()                                  # empty: repeat the last command
    assert editor.tool.currentData() == "line"
    editor.command_line.setText("NOPE")
    editor.run_command()
    assert "NOPE" in editor.status.text()
    editor.close()


def test_window_crossing_and_shift_selection(qapp, tmp_path):
    editor = _editor(qapp, tmp_path)
    _tool(editor, "select")
    editor.box_selected(Vec2(-1, -1), Vec2(11, 1))        # window: only the horizontal line is inside
    assert len(editor.selection) == 1
    editor.box_selected(Vec2(11, 1), Vec2(-1, -1))        # crossing: the vertical line crosses it too
    assert len(editor.selection) == 2
    circle = _handles(editor, "CIRCLE")[0]
    editor.toggle_selection(circle)
    assert circle in editor.selection and len(editor.selection) == 3
    editor.toggle_selection(circle)
    assert circle not in editor.selection
    editor.close()


def test_move_copy_rotate_mirror_scale_with_points_and_undo(qapp, tmp_path):
    editor = _editor(qapp, tmp_path)
    circle = _handles(editor, "CIRCLE")[0]
    db = editor.cad.doc.entitydb
    editor.select(circle)
    _tool(editor, "move")
    editor.pick(None, Vec2(20, 0), -1, snap=False)
    editor.pick(None, Vec2(25, 5), -1, snap=False)
    assert Vec2(db.get(circle).dxf.center).isclose(Vec2(25, 5))
    _tool(editor, "copy")
    for target in ((25, 15), (25, 25)):                   # one base, two copies
        editor.pick(None, Vec2(25, 5), -1, snap=False) if not editor.points else None
        editor.pick(None, Vec2(*target), -1, snap=False)
    assert len(_handles(editor, "CIRCLE")) == 3
    editor.cancel_tool()
    line = next(h for h in _handles(editor, "LINE") if Vec2(db.get(h).dxf.start).isclose(Vec2(0, 0)))
    editor.select(line)
    _tool(editor, "rotate")
    editor.pick(None, Vec2(0, 0), -1, snap=False)
    editor.point_input.setText("90")                      # typed angle
    editor.enter_point()
    assert Vec2(db.get(line).dxf.end).isclose(Vec2(0, 10), abs_tol=1e-9)
    _tool(editor, "mirror")
    editor.pick(None, Vec2(1, 0), -1, snap=False)
    editor.pick(None, Vec2(1, 1), -1, snap=False)          # vertical axis x = 1, source kept
    mirrored = [h for h in _handles(editor, "LINE") if Vec2(db.get(h).dxf.start).isclose(Vec2(2, 0))]
    assert mirrored and Vec2(db.get(mirrored[0]).dxf.end).isclose(Vec2(2, 10), abs_tol=1e-9)
    editor.select(circle)
    _tool(editor, "scale")
    editor.pick(None, Vec2(25, 5), -1, snap=False)
    editor.point_input.setText("2")
    editor.enter_point()
    assert abs(db.get(circle).dxf.radius - 6) < 1e-9
    editor.undo()
    assert abs(editor.cad.doc.entitydb.get(circle).dxf.radius - 3) < 1e-9
    editor.close()


def test_stretch_polar_array_distance_and_area(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog

    editor = _editor(qapp, tmp_path)
    poly = _handles(editor, "LWPOLYLINE")[0]
    _tool(editor, "stretch")
    editor.box_selected(Vec2(35, 4), Vec2(33, -1))         # crossing over the right edge of the rectangle
    editor.pick(None, Vec2(34, 0), -1, snap=False)
    editor.pick(None, Vec2(36, 0), -1, snap=False)
    xs = sorted({round(p[0], 9) for p in editor.cad.doc.entitydb.get(poly).get_points("xy")})
    assert xs == [30.0, 36.0]
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    circle = _handles(editor, "CIRCLE")[0]
    editor.select(circle)
    _tool(editor, "polar_array")
    editor.pick(None, Vec2(0, 0), -1, snap=False)          # default 6 items over 360°
    assert len(_handles(editor, "CIRCLE")) == 6
    _tool(editor, "dist")
    editor.pick(None, Vec2(0, 0), -1, snap=False)
    editor.pick(None, Vec2(3, 4), -1, snap=False)
    assert " 5 " in editor.status.text()
    _tool(editor, "area")
    editor.pick(poly, Vec2(30, 0), -1, snap=False)
    assert " 18 " in editor.status.text()                 # 6 × 3 after the stretch
    editor.close()


def test_aid_labels_speak_chinese(qapp, tmp_path):
    from app.figure_builder.cad_editor import CadEditor

    editor = CadEditor(chinese=True)
    labels = [editor.snap_enabled.text(), editor.ortho.text(), editor.polar_on.text(), editor.grid_on.text(),
              editor.grid_snap.text(), editor.dynamic_on.text(), editor.keep_source.text()]
    assert all(any("一" <= ch <= "鿿" for ch in text) for text in labels)
    tools = [editor.tool.itemText(i) for i in range(editor.tool.count())]
    assert all(any("一" <= ch <= "鿿" for ch in text) for text in tools)
    editor.close()
