"""v1.0.11: round 3D axis ticks and the view cube."""

from __future__ import annotations

import math
import os

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_ticks_are_multiples_of_5_and_10_first():
    from app.visualization3d.nice_ticks import axis_ticks, nice_ticks

    assert nice_ticks(-64.608, -49.9903) == ([-60.0, -55.0, -50.0], 0)
    assert nice_ticks(-3.14159, 3.14159)[0] == [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0]
    assert nice_ticks(0.0, 250.0)[0] == [0.0, 50.0, 100.0, 150.0, 200.0, 250.0]
    values, decimals = nice_ticks(5.0198, 5.0298)                 # 1 / 5 give 10 / 2 ticks: 2 x 10^n
    assert values == [5.02, 5.022, 5.024, 5.026, 5.028] and decimals == 3
    positions, texts = axis_ticks(lambda v: 5.0198 + v * 0.01, 0.0, 1.0)
    assert texts == ["5.020", "5.022", "5.024", "5.026", "5.028"]
    assert positions[0] == pytest.approx(0.02) and positions[-1] == pytest.approx(0.82)
    log_positions, log_texts = axis_ticks(lambda v: 10 ** v, 0.0, 2.0)   # a log axis: round labels, true places
    assert "60" in log_texts and log_positions[log_texts.index("60")] == pytest.approx(math.log10(60) / 2, abs=0.01)


def test_view_cube_angles():
    from app.visualization3d.view_cube import angles_for, view_direction

    assert angles_for((0, 0, 1)) == (0.0, 0.0)                      # front
    assert angles_for((-1, 0, 0)) == (90.0, 0.0)                    # left
    assert angles_for((1, 0, 0)) == (-90.0, 0.0)                    # right
    assert angles_for((0, 1, 0))[1] == 90.0                         # straight down
    azimuth, elevation = angles_for((1, 1, 1))                      # a corner: the isometric view
    assert azimuth == pytest.approx(-45.0) and elevation == pytest.approx(35.264, abs=1e-3)
    assert angles_for((0, -1, 1))[1] == 0.0                         # from below: clamped to level
    assert view_direction(0, 0) == pytest.approx([0, 0, 1])


def test_view_cube_click_and_drag(qapp):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent

    from app.visualization3d.view_cube import ViewCube

    cube = ViewCube()
    cube.set_angles(0.0, 30.0)
    cube.show()
    requested, orbits = [], []
    cube.view_requested.connect(lambda a, e: requested.append((a, e)))
    cube.orbit.connect(lambda da, de: orbits.append((da, de)))
    centre = cube._project(cube._face_point("front", 0.5, 0.5), __import__(
        "app.visualization3d.view_cube", fromlist=["x"])._basis(0.0, 30.0))
    assert cube._region_at(centre)[0] == "face"

    def send(kind, pos, buttons):
        event = QMouseEvent(kind, pos, pos, Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier)
        {QEvent.Type.MouseButtonPress: cube.mousePressEvent, QEvent.Type.MouseMove: cube.mouseMoveEvent,
         QEvent.Type.MouseButtonRelease: cube.mouseReleaseEvent}[kind](event)

    send(QEvent.Type.MouseButtonPress, centre, Qt.MouseButton.LeftButton)
    send(QEvent.Type.MouseButtonRelease, centre, Qt.MouseButton.NoButton)
    assert requested == [(0.0, 0.0)]                                # the front face: look straight at it
    send(QEvent.Type.MouseButtonPress, centre, Qt.MouseButton.LeftButton)
    send(QEvent.Type.MouseMove, centre + QPointF(20, 0), Qt.MouseButton.LeftButton)
    send(QEvent.Type.MouseButtonRelease, centre + QPointF(20, 0), Qt.MouseButton.NoButton)
    assert orbits and orbits[-1][0] > 0 and len(requested) == 1    # a drag orbits, it does not jump
    cube.close()
