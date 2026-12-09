"""v1.0.11: G3 corners on every surface except data plots, in Solara and in liquid glass."""

from __future__ import annotations

import time

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    import os
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _pump(app, seconds=0.2):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test_surfaces_are_classified_and_plots_left_alone(qapp):
    from PySide6.QtWidgets import (QFrame, QGraphicsView, QGroupBox, QListWidget, QMenu, QScrollArea, QTabWidget,
                                   QTreeView, QTreeWidget)

    from app.solara.frames import frame_kind

    assert frame_kind(QTreeWidget()) == "view"
    framed = QTreeView()
    assert frame_kind(framed) == "view"
    framed.setFrameShape(QFrame.Shape.NoFrame)
    assert frame_kind(framed) == ""                      # no frame, nothing to round
    assert frame_kind(QScrollArea()) == "area"
    assert frame_kind(QGroupBox("g")) == "group"
    assert frame_kind(QTabWidget()) == "tabs"
    assert frame_kind(QMenu()) == "menu"
    assert frame_kind(QGraphicsView()) == ""             # data plots (pyqtgraph is a QGraphicsView)
    own = QListWidget()
    own.setStyleSheet("QListWidget { border: none; }")
    assert frame_kind(own) == ""                         # a widget with its own look keeps it


def test_list_children_stay_inside_the_rounded_outline(qapp):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication, QTreeWidget, QTreeWidgetItem

    from app.solara.style import install_solara_style

    if not hasattr(QApplication.style(), "frames"):
        install_solara_style(qapp)
    tree = QTreeWidget()
    tree.setHeaderLabels(["A", "B"])
    tree.addTopLevelItem(QTreeWidgetItem(["x", "y"]))
    tree.resize(240, 160)
    tree.show()
    _pump(qapp, 0.3)
    style = QApplication.style()
    style.frames.update_masks(tree)
    header = tree.header()
    mask = header.mask()
    assert not mask.isEmpty()
    corner = header.mapFrom(tree, QPoint(2, 2))
    assert not mask.contains(corner)                     # the header's square corner is cut off
    assert mask.contains(QPoint(header.width() // 2, header.height() // 2))
    tree.close()


def test_selected_row_is_a_capsule(qapp):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage, QPainter, QPalette
    from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem

    from app.solara.style import install_solara_style

    style = QApplication.style() if hasattr(QApplication.style(), "frames") else install_solara_style(qapp)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 200, 22)
    option.state = QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Active
    option.palette.setColor(QPalette.ColorRole.Highlight, QColor("#3366CC"))
    option.viewItemPosition = QStyleOptionViewItem.ViewItemPosition.OnlyOne
    image = QImage(200, 22, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, option, painter, None)
    painter.end()
    assert image.pixelColor(2, 1).alpha() == 0          # rounded end
    assert image.pixelColor(100, 11).alpha() == 255


def test_glass_capsules_use_the_carrier_rule():
    from app.gui.glass import capsule_scale

    assert capsule_scale(8) == 4                          # thin scroll handles stay full capsules
    assert capsule_scale(34) == 13                        # toolbar capsules: G3 scale 13, like Solara carriers


def test_splitter_handle_is_faint_and_thin_until_hovered(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QSplitter, QWidget

    from app.solara.frames import frame_kind, paint_splitter_handle
    from app.theme import LIGHT

    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.addWidget(QWidget())
    splitter.addWidget(QWidget())
    splitter.setHandleWidth(5)
    handle = splitter.handle(1)
    handle.resize(5, 100)
    assert frame_kind(handle) == "splitter"

    def render():
        image = QImage(5, 100, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(0, 0, 0, 0))
        painter = QPainter(image)
        paint_splitter_handle(handle, painter, LIGHT)
        painter.end()
        return image

    rest = render()
    assert rest.pixelColor(2, 50).alpha() < 140             # faint
    assert rest.pixelColor(0, 50).alpha() == 0              # 20 % thinner
    assert rest.pixelColor(2, 0).alpha() == 0               # stops short of the ends
    handle.setProperty("g3Dragging", True)
    active = render()
    assert active.pixelColor(2, 50).alpha() == 255          # full colour
    assert active.pixelColor(0, 50).alpha() > 0             # full width
