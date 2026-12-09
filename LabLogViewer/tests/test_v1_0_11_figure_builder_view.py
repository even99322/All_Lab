"""v1.0.11 Figure Builder: full layer names, zoom out for new items, view cube, portrait layout."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("ezdxf")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path):
    from tests.test_v019d_figure_builder import _cpw_dxf

    from app.figure_builder.window import FigureBuilderWindow

    win = FigureBuilderWindow()
    win.resize(1400, 900)
    win.show()
    qapp.processEvents()
    assert win.load_dxf(str(_cpw_dxf(tmp_path / "cpw.dxf")))
    win.canvas.repaint()
    qapp.processEvents()
    yield win
    win.close()


def test_layer_names_are_whole_and_keep_their_dxf_layer(window):
    table = window.layer_table
    names = [table.item(row, 1).text() for row in range(table.rowCount())]
    assert any(name.endswith("(g)") for name in names) and any(name.endswith("(db)") for name in names)
    for row in range(table.rowCount()):                         # the column fits its text: no "Guide…"
        text = table.item(row, 1).text()
        assert table.columnWidth(1) >= table.fontMetrics().horizontalAdvance(text)
    assert window._layer_title(window.scene.layers[0]) != "fig.layer_bottom_ground"


def test_new_coil_outside_the_view_zooms_out(window, qapp):
    canvas = window.canvas
    before = canvas._frame
    assert before is not None
    window.add_coil()                                           # hangs under the board: outside the view
    assert canvas._frame is None                                # refit on the next paint
    canvas.repaint()
    qapp.processEvents()
    held = canvas._frame
    window.add_yig()                                            # on the board: the view stays
    assert canvas._frame is held


def test_view_cube_moves_the_camera_and_reset(window, qapp):
    camera = window.scene.camera
    window._apply_cube_angles(-90.0, 0.0)                       # the cube's "right" view
    assert camera.azimuth == pytest.approx(270.0) and camera.elevation == pytest.approx(5.0)   # 5° is the lowest
    assert window.azimuth_spin.value() == 270 and window.elevation.value() == 5
    window.elevation_spin.setValue(60)
    assert camera.elevation == 60.0
    window._orbit_from_cube(20.0, 0.0)
    assert camera.azimuth == pytest.approx(280.0)
    window.view_cube._animation.setDuration(1)
    window.reset_view()
    import time

    end = time.time() + 1
    while window.view_cube._animation.state() != window.view_cube._animation.State.Stopped and time.time() < end:
        qapp.processEvents()
    assert camera.elevation == pytest.approx(28.0) and camera.azimuth % 360 == pytest.approx(0.0, abs=1e-6)


def test_portrait_puts_the_figure_on_top_and_back(window, qapp):
    from PySide6.QtCore import Qt

    splitter = window.main_splitter
    window._portrait_override = True
    window._update_orientation()
    qapp.processEvents()
    assert splitter.orientation() == Qt.Orientation.Vertical and splitter.widget(0) is window.canvas
    assert window.contentsMargins().bottom() > 0
    window._portrait_override = False
    window._update_orientation()
    assert splitter.orientation() == Qt.Orientation.Horizontal and window.contentsMargins().bottom() == 0


def test_wave_equation_is_safe_and_drawn(window, qapp):
    from app.figure_builder.scene import check_equation, wave_point_3d, wave_swing

    assert check_equation("sin(2*pi*3*t)*exp(-2*t)") is None
    assert check_equation(r"\sin(6\pi t)") is None                     # LaTeX spelling too
    assert check_equation("__import__('os')") and check_equation("x + 1")   # never runs code; only t
    wave = window.add_wave()
    sine = [wave_point_3d(wave, i / 10) for i in range(11)]
    editors = window.editors["wave"][1]
    shape = editors["shape"][1]
    shape.setCurrentIndex(shape.findData("equation"))
    shape.activated.emit(shape.currentIndex())
    assert wave.shape == "equation" and wave.equation.startswith("sin(2*pi*")
    assert [wave_point_3d(wave, i / 10) for i in range(11)] == pytest.approx(sine)   # same curve to start
    assert not editors["cycles"][1].isEnabled() and not editors["equation"][1].isHidden()
    field = editors["equation"][1]
    field.line.setText("t*(1-t)*4")
    field.line.textEdited.emit("t*(1-t)*4")
    assert wave.equation == "t*(1-t)*4" and wave_swing(wave, 0.5) == pytest.approx(1.0)
    field.line.textEdited.emit("sin(")                                  # a typo keeps the last good curve
    assert wave.equation == "t*(1-t)*4" and not field.error.isHidden()
    data = window.scene.to_dict()                                        # saved and loaded with the figure
    from app.figure_builder.scene import Scene

    assert Scene.from_dict(data).waves[-1].equation == "t*(1-t)*4"
    window.undo()
    assert window.scene.waves[-1].equation != "t*(1-t)*4"


def test_new_wave_swings_sideways_when_it_would_look_flat(window):
    from app.figure_builder.scene import Camera, looks_flat

    front = window.add_wave()                         # along the guide, seen from the front: would be a line
    assert front.swing == "plane" and not looks_flat(front, window.scene.camera)
    window.scene.camera = Camera(elevation=25.0, azimuth=70.0)
    side = window.add_wave()                          # seen from the side: the usual upward swing
    assert side.swing == "vertical"
    swing = window.editors["wave"][1]["swing"][1]
    swing.setCurrentIndex(swing.findData("plane"))
    swing.activated.emit(swing.currentIndex())
    assert side.swing == "plane"


def test_formula_errors_in_chinese():
    from app.figure_builder.scene import check_equation
    from app.localization.manager import translate_text

    assert translate_text(check_equation("sin(2*pi*t"), "zh_TW") == "語法錯誤：左括號「(」沒有關閉。"
    assert translate_text(check_equation("x + 1"), "zh_TW") == "不認識的名稱「x」。"
    assert translate_text("Syntax error: something new.", "zh_TW") == "語法錯誤：something new。"
