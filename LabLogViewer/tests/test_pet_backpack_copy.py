"""Pet backpack Copy / Copy all: files go on the clipboard as files (not as path text). Synthetic files only."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def _items(tmp_path, monkeypatch):
    from PySide6.QtGui import QColor, QImage

    from app.pet import backpack

    monkeypatch.setattr(backpack, "folder", lambda: tmp_path)
    for name, color in (("a.png", "red"), ("b.png", "blue")):
        img = QImage(8, 6, QImage.Format.Format_RGB32)
        img.fill(QColor(color))
        img.save(str(tmp_path / name))
    (tmp_path / "notes.pdf").write_bytes(b"%PDF-1.4")
    meas = tmp_path / "data.nc"
    meas.write_bytes(b"x")
    return [
        {"id": "1", "kind": "image", "title": "a", "payload": "a.png"},
        {"id": "2", "kind": "image", "title": "b", "payload": "b.png"},
        {"id": "3", "kind": "file", "title": "n", "payload": "notes.pdf"},
        {"id": "4", "kind": "measurement", "title": "m", "path": str(meas)},
        {"id": "5", "kind": "measurement", "title": "gone", "path": str(tmp_path / "missing.nc")},
        {"id": "6", "kind": "text", "title": "t", "text": "remember this"},
    ]


def test_copy_all_puts_files_not_paths(qapp, tmp_path, monkeypatch):
    from app.pet.panel import bag_mime_data

    items = _items(tmp_path, monkeypatch)
    mime = bag_mime_data(items[:5])
    names = sorted(os.path.basename(u.toLocalFile()) for u in mime.urls())
    assert names == ["a.png", "b.png", "data.nc", "notes.pdf"]           # the missing file is skipped
    assert "text/plain" not in mime.formats() and not mime.hasImage()   # no path text; several pictures → files


def test_single_picture_also_goes_as_image_and_text_stays_text(qapp, tmp_path, monkeypatch):
    from app.pet.panel import bag_mime_data

    items = _items(tmp_path, monkeypatch)
    one = bag_mime_data([items[0]])
    assert one.hasImage() and len(one.urls()) == 1 and "text/plain" not in one.formats()
    mixed = bag_mime_data([items[1], items[5]])
    assert mixed.text() == "remember this" and len(mixed.urls()) == 1
    assert bag_mime_data([items[4]]) is None                             # only a missing file: nothing to copy


def test_clipboard_round_trip(qapp, tmp_path, monkeypatch):
    from PySide6.QtGui import QGuiApplication

    from app.pet.panel import bag_mime_data

    items = _items(tmp_path, monkeypatch)
    QGuiApplication.clipboard().setMimeData(bag_mime_data(items[:2]))
    got = QGuiApplication.clipboard().mimeData()
    assert sorted(os.path.basename(u.toLocalFile()) for u in got.urls()) == ["a.png", "b.png"]
