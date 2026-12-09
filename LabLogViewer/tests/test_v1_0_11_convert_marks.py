"""v1.0.11: .nc → HDF5 (Convert, Import into Labber Database) carries the star and the tags: the file's
own merged with the Browser's, including changes not yet written into the source. Synthetic files only."""

from __future__ import annotations

import os
from pathlib import Path

import h5py
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.labber_db.converter import merge_marks  # noqa: E402


def _names(values):
    return [v.decode() if isinstance(v, bytes) else str(v) for v in np.atleast_1d(values)]


def test_merge_rules():
    assert merge_marks(["a", "b"], False) == (["a", "b"], False)
    marks = {"tags": ["b", "c"], "removed": ["a"], "star": True, "star_pending": None}
    assert merge_marks(["a", "b"], False, marks) == (["b", "c"], True)          # a removed, c added
    assert merge_marks([], True, {"tags": [], "star": False}) == ([], True)     # the file's star stays
    assert merge_marks([], True, {"star": False, "star_pending": False}) == ([], False)   # waiting unstar wins


def test_convert_nc_to_labber_carries_star_and_tags(tmp_path):
    from app.core import labber_convert as lc
    from tests.test_v1_0_7_convert import _two_axis_nc

    src = _two_axis_nc(tmp_path / "two.nc")                     # file tags a, b; no star
    with h5py.File(src, "r") as f:
        assert "star" not in f.attrs
    marks = {str(Path(src).resolve()): {"tags": ["Flux"], "removed": ["b"], "star": True, "star_pending": None}}
    out = lc.convert_files([src], "hdf5", folder=tmp_path / "out", engine="builtin", marks=marks)[0]
    assert out.ok, out.error
    with h5py.File(out.output, "r") as f:
        assert bool(f.attrs["star"]) is True
        assert _names(f["Tags"].attrs["Tags"]) == ["a", "Flux"]
    plain = lc.convert_file(src, "hdf5", folder=tmp_path / "plain", engine="builtin")   # no Browser: the file's
    with h5py.File(plain.output, "r") as f:
        assert not bool(f.attrs["star"]) and _names(f["Tags"].attrs["Tags"]) == ["a", "b"]


def test_import_into_labber_database_carries_star_and_tags(tmp_path):
    from app.core.labber_db.converter import convert_batch
    from tests.test_v1010_labber_db_convert import nc_file

    source = tmp_path / "in" / "one.nc"
    source.parent.mkdir()
    nc_file(source)                                              # file tags "VNA Sweep, 電流"
    with h5py.File(source, "a") as f:
        f.attrs["star"] = 1
    report = convert_batch([source], tmp_path / "db")
    output = next(r["output"] for r in report["files"] if r.get("output"))
    with h5py.File(output, "r") as f:
        assert bool(f.attrs["star"]) is True                     # the star no longer gets lost
        assert _names(f["Tags"].attrs["Tags"]) == ["VNA Sweep", "電流"]
    marks = {str(source.resolve()): {"tags": ["CPAEP"], "removed": ["電流"], "star": False, "star_pending": False}}
    report = convert_batch([source], tmp_path / "db2", marks=marks)
    output = next(r["output"] for r in report["files"] if r.get("output"))
    with h5py.File(output, "r") as f:
        assert bool(f.attrs["star"]) is False
        assert _names(f["Tags"].attrs["Tags"]) == ["VNA Sweep", "CPAEP"]


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def test_browser_hands_its_marks_to_the_dialogs(qapp, tmp_path):
    from app.core.database_scanner import DatabaseScanResult, LogEntry
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow

    browser = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    try:
        paths = [tmp_path / "x.nc", tmp_path / "y.nc"]
        entries = [LogEntry(absolute_path=str(p), relative_path=p.name, file_name=p.name, log_name=p.stem,
                            status="ok", error_message=None, size_bytes=1, mtime=1.0) for p in paths]
        browser.scan_result = DatabaseScanResult(root_path=str(tmp_path), database_id=str(tmp_path), entries=entries)
        database = browser._entry_database(entries[0])
        browser.star_store.set_starred(database, "x.nc", True)
        marks = browser.conversion_marks()
        assert list(marks) == [str(paths[0].resolve())]
        assert marks[str(paths[0].resolve())]["star"] is True
    finally:
        browser.close()
