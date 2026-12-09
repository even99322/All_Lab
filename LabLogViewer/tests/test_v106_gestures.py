import pyqtgraph as pg
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
from PySide6.QtWidgets import QApplication

from app.gui.plot_gestures import TrackpadGestures


def _gesture(kind, value, widget):
    p = QPointF(widget.width() / 2, widget.height() / 2)
    return QNativeGestureEvent(kind, QPointingDevice.primaryPointingDevice(), 2, p, p, widget.mapToGlobal(p), value, QPointF())


@pytest.mark.parametrize("viewer_plot", [False, True], ids=["standalone", "viewer"])
def test_pinch_zoom_and_smart_zoom(viewer_plot):
    app = QApplication.instance() or QApplication([])
    view = pg.GraphicsLayoutWidget()
    if viewer_plot:
        view.plot_interaction_controls = object()
    plot = view.addPlot()
    plot.plot([0, 1, 2], [0, 1, 4])
    view.resize(400, 300)
    view.show()
    box = plot.getViewBox()
    box.setRange(xRange=(0, 1), yRange=(0, 1), padding=0)
    filt = TrackpadGestures()
    viewport = view.viewport()
    before = box.viewRange()[0][1] - box.viewRange()[0][0]
    assert filt.eventFilter(viewport, _gesture(Qt.NativeGestureType.ZoomNativeGesture, 0.5, viewport))
    assert box.viewRange()[0][1] - box.viewRange()[0][0] < before
    assert filt.eventFilter(viewport, _gesture(Qt.NativeGestureType.SmartZoomNativeGesture, 0.0, viewport))
    assert bool(box.autoRangeEnabled()[0]) is not viewer_plot
    if viewer_plot:
        x_min, x_max = box.viewRange()[0]
        assert x_min <= 0 and x_max >= 2
    view.close()
