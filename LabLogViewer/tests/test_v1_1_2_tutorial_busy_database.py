"""1.1.2 Windows: the tutorial started while the open database was still being read (a large database) stayed on
its first page: that reading was never stopped and the teaching folder was not read until it ended."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QThread

from tests.test_v1_1_0_tutorial import _browser, _pump, _wait, qapp  # noqa: F401

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="needs offscreen Qt")


class SlowReading(QThread):
    """Stands in for the metadata reading of a large database: it goes on until it is asked to stop."""

    def __init__(self, root_path: str, parent=None):
        super().__init__(parent)
        self.root_path = root_path
        self.stopped_after = None

    def cancel(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        start = time.monotonic()
        while not self.isInterruptionRequested() and time.monotonic() - start < 60:
            time.sleep(0.01)
        self.stopped_after = time.monotonic() - start


def test_tutorial_stops_reading_the_open_database(qapp, tmp_path):  # noqa: F811
    from app.tutorial import tour

    window = _browser(qapp, tmp_path)
    busy = SlowReading(str(tmp_path / "big database"), parent=window)
    window._enrichment_worker = busy
    busy.start()
    run = None
    try:
        run = tour.start_home(window)
        assert _wait(qapp, lambda: busy.isFinished(), 5)          # the old reading lets go (it read for 60 s before)
        assert busy.stopped_after < 5
        root = str(Path(window.scanner_root))
        assert _wait(qapp, lambda: window._enrichment_worker is not busy
                     and str(window._enrichment_worker.root_path) == root, 10)   # the teaching folder is read
        run.go()
        folder = tour.data.folder_name(tour.language())
        assert _wait(qapp, lambda: tour._find(window.folder_tree.topLevelItem(0), folder) is not None)
        assert run.step.key == "folder"
    finally:
        if run is not None:
            run.end(False)
        busy.cancel()
        busy.wait(2000)
        window.close()
        _pump(qapp, 200)


def test_another_folder_replaces_a_reading_still_going(qapp, tmp_path):  # noqa: F811
    window = _browser(qapp, tmp_path)
    busy = SlowReading(str(tmp_path / "first"), parent=window)
    window._enrichment_worker = busy
    busy.start()
    try:
        second = tmp_path / "second"
        second.mkdir()
        window.scanner_root = str(second)
        window._start_metadata_enrichment(str(second))
        assert _wait(qapp, lambda: busy.isFinished(), 5)
        assert _wait(qapp, lambda: window._enrichment_worker is not busy
                     and str(window._enrichment_worker.root_path) == str(second), 5)
    finally:
        busy.cancel()
        busy.wait(2000)
        window.close()
        _pump(qapp, 200)
