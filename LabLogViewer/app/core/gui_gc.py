"""Python garbage collection only on the GUI thread (v1.0.11).

Python's cyclic garbage collector runs on whichever thread happens to allocate when a threshold is
reached. When that is a background thread (trace reads, 2D rebuilds, Compare, fitting helpers), it can
destroy Qt objects that belong to the GUI thread, such as a closed window and its timers. Qt cannot
unregister those timers from another thread, and the next timer tick calls freed memory: the whole
program disappears (reproduced in testing: QTimerInfoList::activateTimers -> invalid address while a
worker thread was reading HDF5).

``install`` turns automatic collection off and collects on a GUI-thread timer instead, the remedy
pyqtgraph documents for the same crash (pyqtgraph.util.garbage_collector). Reference counting still
frees almost everything immediately; only reference cycles wait for the timer.
"""

from __future__ import annotations

import gc

from PySide6.QtCore import QObject, QTimer

INTERVAL_MS = 1000
_installed: list = []


class GuiThreadCollector(QObject):
    def __init__(self, parent=None, interval_ms: int = INTERVAL_MS):
        super().__init__(parent)
        self.threshold = gc.get_threshold()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        gc.disable()
        self.timer.start(interval_ms)

    def check(self) -> None:
        """Same generations and thresholds as the automatic collector, but always on this thread."""
        g0, g1, g2 = gc.get_count()
        if g0 > self.threshold[0]:
            gc.collect(0)
            if g1 > self.threshold[1]:
                gc.collect(1)
                if g2 > self.threshold[2]:
                    gc.collect(2)


def install(app) -> GuiThreadCollector:
    """Call once, right after the QApplication exists, on the GUI thread."""
    if _installed:
        return _installed[0]
    collector = GuiThreadCollector(app)
    _installed.append(collector)
    return collector
