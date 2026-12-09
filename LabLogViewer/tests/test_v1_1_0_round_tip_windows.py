"""v1.1.0: tooltips and the formula preview are round on macOS too.

A Qt.ToolTip window on macOS keeps square, opaque dark corners even when translucent, so there
these become frameless tool windows that take no focus (macOS then shapes the shadow to the panel).
"""

import sys

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QToolTip, QWidget

from app.solara.frames import floating_panel_flags, frame_kind, make_floating_panel


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_flags_per_platform(app):
    flags = floating_panel_flags()
    if sys.platform == "darwin":
        assert flags & Qt.WindowType.FramelessWindowHint
        assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
        assert (flags & Qt.WindowType.WindowType_Mask) == Qt.WindowType.Tool
    else:
        assert flags == Qt.WindowType.ToolTip


def test_formula_popup_is_a_round_tip(app):
    host = QWidget()
    popup = QFrame(host, floating_panel_flags())
    popup.setObjectName("formulaPreviewPopup")
    assert frame_kind(popup) == "tip"
    host.deleteLater()


def test_tooltip_window_becomes_floating_panel_before_creation(app):
    tip = QLabel("tip", None, Qt.WindowType.ToolTip)
    make_floating_panel(tip)
    if sys.platform == "darwin":
        assert tip.windowType() == Qt.WindowType.Tool
        assert tip.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    else:
        assert tip.windowType() == Qt.WindowType.ToolTip
    tip.deleteLater()


def test_shown_tooltip_is_left_alone(app):
    tip = QLabel("tip", None, Qt.WindowType.ToolTip)
    tip.show()
    make_floating_panel(tip)                     # already created: changing flags would hide it
    assert tip.windowType() == Qt.WindowType.ToolTip and tip.isVisible()
    tip.close()
    tip.deleteLater()
