"""Round-trip DXF editing and 3D role assignment with local drawings."""

import ezdxf
import pytest
from ezdxf.math import Vec2
from shapely.geometry import Polygon

from app.figure_builder.cad_document import CadDocument
from app.figure_builder.dxf_import import LayerMapping, import_dxf, read_layer_mapping, write_layer_mapping


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _custom_drawing(path, *, unit=ezdxf.units.MM):
    doc = ezdxf.new("R2013", units=unit)
    for name in ("Board outline", "Upper copper", "Signal trace", "Mounting", "Via grid", "Notes"):
        doc.layers.new(name)
    model = doc.modelspace()
    model.add_lwpolyline([(0, 0), (20, 0), (20, 10), (0, 10)], close=True,
                        dxfattribs={"layer": "Board outline"})
    model.add_lwpolyline([(0, 1), (20, 1), (20, 3), (0, 3)], close=True,
                        dxfattribs={"layer": "Upper copper"})
    model.add_lwpolyline([(1, 4), (19, 4), (19, 6), (1, 6)], close=True,
                        dxfattribs={"layer": "Signal trace"})
    model.add_circle((3, 2), 0.5, dxfattribs={"layer": "Mounting"})
    model.add_circle((12, 2), 0.2, dxfattribs={"layer": "Via grid"})
    model.add_text("original note", dxfattribs={"layer": "Notes"})
    doc.saveas(path)
    return path


def test_mapping_survives_dxf_round_trip_and_preserves_3d_objects(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from app.figure_builder.cad_editor import LayerMappingDialog
    from app.figure_builder.window import FigureBuilderWindow

    source = _custom_drawing(tmp_path / "custom.dxf", unit=13)  # $INSUNITS 13 is µm
    original = source.read_bytes()
    window = FigureBuilderWindow()
    roles = {"db": "Board outline", "ub": "Upper copper", "g": "Signal trace", "h": "Mounting", "v": "Via grid"}
    try:
        with monkeypatch.context() as picker:
            picker.setattr("app.figure_builder.cad_editor.QFileDialog.getOpenFileName",
                           lambda *_: (str(source), "DXF"))
            window.edit_dxf()
        editor = window.cad_editor
        assert editor.cad is not None

        def choose_mapping(dialog):
            dialog.mode.setCurrentIndex(dialog.mode.findData("CPW"))
            for role, name in roles.items():
                dialog.roles[role].setCurrentText(name)
            dialog.preview_button.click()
            assert "Contours ready" in dialog.message.text()
            assert not dialog.message.text().count("\n")
            dialog.roles["v"].setCurrentText("Mounting")
            dialog._accept()
            assert dialog.result() != QDialog.DialogCode.Accepted
            dialog.roles["v"].setCurrentText("Via grid")
            dialog._accept()
            return dialog.result()

        monkeypatch.setattr(LayerMappingDialog, "exec", choose_mapping)
        editor.mapping_button.click()
        assert read_layer_mapping(editor.cad.doc) == LayerMapping("CPW", roles)
        editor.undo()
        assert read_layer_mapping(editor.cad.doc) is None
        editor.redo()
        assert read_layer_mapping(editor.cad.doc) == LayerMapping("CPW", roles)
        editor.apply_button.click()
        assert window.scene.mode == "CPW"
        assert window.scene.board_outline().bounds == pytest.approx((0, 0, .020, .010))
        yig = window.scene.add_yig(.013, .005)
        wave = window.scene.add_wave3d((.002, .005, .8), (.018, .005, .8))
        yig.support_layer = "guide"
        position = (yig.x, yig.y, tuple(wave.p0), tuple(wave.p1))
        window.scene.camera.azimuth = 21
        guide = next(layer for layer in window.scene.layers if layer.key == "guide")
        guide.thickness = .05

        editor.change(lambda: editor.cad.rename_layer("Signal trace", "訊號走線"))
        assert read_layer_mapping(editor.cad.doc).sources["g"] == "訊號走線"
        editor.apply_button.click()
        assert window.scene.camera.azimuth == 21
        assert window.scene.yigs == [yig] and window.scene.waves == [wave]
        assert (yig.x, yig.y, tuple(wave.p0), tuple(wave.p1)) == position
        assert yig.support_layer == "guide"
        assert guide.thickness == .05
        assert guide.name.endswith("(訊號走線)")
        assert guide.geometry.bounds == pytest.approx((.001, .004, .019, .006))
        saved = editor.cad.save_copy(tmp_path / "edited.dxf")
        reopened = import_dxf(saved)
        assert reopened.mode == "CPW" and not reopened.warnings
        assert reopened.layers["g"].equals(guide.geometry)
        copy = ezdxf.readfile(saved)
        assert copy.modelspace().query("TEXT").first.dxf.text == "original note"
        assert not copy.audit().errors
        assert source.read_bytes() == original
    finally:
        if window.cad_editor is not None:
            window.cad_editor.saved_revision = window.cad_editor.revision
        window.close()


def test_offsets_and_array_keep_the_exact_supported_geometry(tmp_path):
    cad = CadDocument(_custom_drawing(tmp_path / "source.dxf"))
    line = cad.model.add_line((1, 2), (4, 6), dxfattribs={"layer": "Notes", "color": 2})
    shifted, = cad.parallel_copies(line, 1)
    assert tuple(shifted.dxf.start) == pytest.approx((.2, 2.6, 0))
    assert tuple(shifted.dxf.end) == pytest.approx((3.2, 6.6, 0))
    assert shifted.dxf.layer == "Notes" and shifted.dxf.color == 2
    points = [(0, 0), (8, 0), (8, 8), (0, 8)]
    for winding, bounds in ((points, (1, 1, 7, 7)), (points[::-1], (-1, -1, 9, 9))):
        polyline = cad.model.add_lwpolyline(winding, close=True)
        offset, = cad.parallel_copies(polyline, 1)
        shape = Polygon(offset.get_points("xy"))
        assert offset.closed
        assert shape.bounds == pytest.approx(bounds)
        assert shape.exterior.is_ccw == Polygon(winding).exterior.is_ccw
    open_path = cad.model.add_lwpolyline([(0, 0), (10, 0), (10, 10)])
    open_path.dxf.const_width = .2
    offset, = cad.parallel_copies(open_path, 1)
    assert not offset.closed and offset.dxf.const_width == .2
    assert offset.get_points("xy") == pytest.approx([(0, 1), (9, 1), (9, 10)])
    arc = cad.model.add_arc((2, 3), 4, 35, 125)
    offset, = cad.parallel_copies(arc, -1.5)
    assert offset.dxf.radius == 2.5 and offset.dxf.start_angle == 35 and offset.dxf.end_angle == 125
    circle = cad.model.add_circle((2, 3), 4)
    offset, = cad.parallel_copies(circle, 1)
    assert offset.dxftype() == "CIRCLE" and offset.dxf.radius == 5 and offset.dxf.center == circle.dxf.center
    with pytest.raises(ValueError, match="radius"):
        cad.parallel_copies(arc, -4)
    duplicates = cad.rectangular_array(line, columns=3, rows=2, dx=2, dy=-3)
    assert [tuple(item.dxf.start) for item in duplicates] == [(3, 2, 0), (5, 2, 0), (1, -1, 0), (3, -1, 0), (5, -1, 0)]
    assert tuple(line.dxf.start) == (1, 2, 0)
    before = len(cad.model)
    with pytest.raises(ValueError, match="nonzero spacing"):
        cad.rectangular_array(line, columns=2, rows=2, dx=0, dy=1)
    assert len(cad.model) == before


def test_dimension_offset_and_array_through_editor_with_undo(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QFileDialog, QInputDialog, QMessageBox, QSpinBox

    from app.figure_builder.cad_editor import CadEditor

    source = _custom_drawing(tmp_path / "layout.dxf")
    editor = CadEditor()
    try:
        assert editor.load(source)
        editor.layer.setCurrentText("Notes")
        editor.tool.setCurrentIndex(editor.tool.findData("dimension"))
        for text in ("1,2", "@3,4", "1,5"):
            editor.point_input.setText(text)
            editor.enter_point()
        dim, = editor.cad.model.query("DIMENSION")
        handle = dim.dxf.handle
        assert dim.get_measurement() == pytest.approx(5)
        assert editor.canvas.annotations[handle][0][1] == "5"
        assert len(editor.canvas.paths[handle]) >= 4
        editor.undo()
        assert not editor.cad.model.query("DIMENSION")
        editor.redo()
        assert editor.cad.model.query("DIMENSION").first.dxf.handle == handle

        source_handle = editor.cad.model.query("CIRCLE").first.dxf.handle
        editor.select(source_handle)
        monkeypatch.setattr(QInputDialog, "getDouble", lambda *_: (.3, True))

        def accept_preview(*_):
            assert editor.preview and len(editor.preview[0]) > 4
            return QMessageBox.StandardButton.Yes

        monkeypatch.setattr(QMessageBox, "question", accept_preview)
        editor.offset_contour()
        assert editor.entity.dxf.radius == pytest.approx(.8)
        editor.select(source_handle)

        def choose_array(dialog):
            columns, rows = dialog.findChildren(QSpinBox)
            dx, dy = dialog.findChildren(QDoubleSpinBox)
            columns.setValue(2)
            rows.setValue(3)
            dx.setValue(6)
            dy.setValue(-3)
            return QDialog.DialogCode.Accepted

        with monkeypatch.context() as array:
            array.setattr(QDialog, "exec", choose_array)
            editor.array_selected()
        assert len(editor.cad.model.query("CIRCLE")) == 8
        editor.undo()
        assert len(editor.cad.model.query("CIRCLE")) == 3
        editor.redo()
        assert len(editor.cad.model.query("CIRCLE")) == 8
        target = tmp_path / "saved.dxf"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), "DXF"))
        editor.save()
        assert not ezdxf.readfile(target).audit().errors
        assert editor.load(target)
        assert editor.canvas.annotations[handle][0][1] == "5"
        editor.select(handle)
        editor.delete()
        assert not editor.cad.model.query("DIMENSION")
    finally:
        editor.close()


def test_ms_mapping_overrides_standard_layers_and_reports_open_outlines(tmp_path):
    cad = CadDocument(_custom_drawing(tmp_path / "source.dxf"))
    cad.doc.layers.new("g")
    cad.doc.layers.new("Open path")
    cad.model.add_circle((25, 1), 1, dxfattribs={"layer": "g"})
    cad.model.add_line((0, 0), (5, 0), dxfattribs={"layer": "Open path"})
    write_layer_mapping(cad.doc, LayerMapping("MS", {"b": "Board outline", "g": "Open path"}))
    result = import_dxf(cad.save_copy(tmp_path / "mapped.dxf"))
    assert result.mode == "MS" and result.layers["b"].area == 200
    assert result.layers["g"].is_empty and "g" in result.ignored_layers
    assert any("Open path" in warning and "closed outline" in warning for warning in result.warnings)
