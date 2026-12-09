"""Dragging a Data row to Lab Control: the row pressed, the file, the shown tags; a missing file is reported."""

from __future__ import annotations

import json
from types import SimpleNamespace

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeWidgetItem

from app.gui.measurement_transfer_ui import MIME_TYPE, QEL_MIME, MeasurementList, build_drag_mime


def _entry(path):
    return SimpleNamespace(absolute_path=str(path), relative_path=path.name)


def test_existing_file_carries_file_and_tags(tmp_path):
    data = tmp_path / "0908 X2 Flux-dep.hdf5"
    data.write_bytes(b"x")
    mime = build_drag_mime(_entry(data), "tok", lambda entry: ["LRCPAEP", "Good Data"])
    assert bytes(mime.data(MIME_TYPE)) == b"tok"                     # still works inside LabLogViewer
    assert [u.toLocalFile() for u in mime.urls()] == [str(data)]
    assert mime.text() == str(data)
    item = json.loads(bytes(mime.data(QEL_MIME)).decode("utf-8"))["items"][0]
    assert item == {"path": str(data), "name": data.name, "tags": ["LRCPAEP", "Good Data"], "source": "lablogviewer"}


def test_missing_file_only_internal_token(tmp_path):
    mime = build_drag_mime(_entry(tmp_path / "gone.hdf5"), "tok", lambda entry: ["A"])
    assert bytes(mime.data(MIME_TYPE)) == b"tok"
    assert not mime.hasUrls() and not mime.hasFormat(QEL_MIME) and not mime.hasText()


def test_tag_errors_do_not_stop_the_file(tmp_path):
    data = tmp_path / "a.nc"
    data.write_bytes(b"x")

    def broken(entry):
        raise RuntimeError("tag store busy")

    mime = build_drag_mime(_entry(data), "tok", broken)
    assert mime.hasUrls()
    assert json.loads(bytes(mime.data(QEL_MIME)).decode("utf-8"))["items"][0]["tags"] == []


def test_drag_uses_the_pressed_row_and_reports_missing(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    here = tmp_path / "here.hdf5"
    here.write_bytes(b"x")
    view = MeasurementList()
    view.setColumnCount(1)
    rows = []
    for name in ("here.hdf5", "missing.hdf5"):
        item = QTreeWidgetItem([name])
        item.setData(0, Qt.UserRole, _entry(tmp_path / name))
        view.addTopLevelItem(item)
        rows.append(item)
    view.resize(300, 200)
    view.show()
    QApplication.processEvents()
    started = []
    monkeypatch.setattr("app.gui.measurement_transfer_ui.QDrag.exec",
                        lambda self, *a: started.append(self.mimeData()) or Qt.CopyAction)
    view.setCurrentItem(rows[0])                                   # current row is "here" …
    second = view.visualItemRect(rows[1]).center()
    QTest.mousePress(view.viewport(), Qt.LeftButton, Qt.NoModifier, second)   # … but the mouse is on row 2
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, Qt.NoModifier, second)
    missing = []
    view.drag_file_missing.connect(missing.append)
    view._pressed_item = rows[1]
    view.startDrag(Qt.CopyAction)
    assert missing == [str(tmp_path / "missing.hdf5")] and not started[-1].hasUrls()
    view._pressed_item = rows[0]
    view.startDrag(Qt.CopyAction)
    assert started[-1].urls()[0].toLocalFile() == str(here)
    first = view.visualItemRect(rows[0]).center()
    QTest.mousePress(view.viewport(), Qt.LeftButton, Qt.NoModifier, first + QPoint(0, 0))
    assert view._pressed_item is rows[0]
    view.close()


def test_status_message_both_languages():
    from app.localization.manager import translate_text

    en = "File not found, cannot drag it to Lab Control: Z:/a.hdf5"
    assert translate_text(en, "en") == en
    assert translate_text(en, "zh_TW") == "找不到檔案，不能拖到量測程式：Z:/a.hdf5"
