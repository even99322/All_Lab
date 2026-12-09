"""v1.0.11: Convert starts in the right folder and remembers it; Import can skip files skipped before;
De-background picks the background beside the target and shows the result in its folder."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_convert_picker_starts_in_given_or_remembered_folder(qapp, tmp_path, monkeypatch):
    from app.gui import convert_dialog

    seen = []

    def fake(parent, title, start, pattern):
        seen.append(start)
        return [str(tmp_path / "b" / "x.nc")], ""

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    monkeypatch.setattr(convert_dialog.QFileDialog, "getOpenFileNames", staticmethod(fake))
    convert_dialog._settings().setValue(convert_dialog.PICK_FOLDER_KEY, "")
    convert_dialog.pick_files(None, "hdf5", str(tmp_path / "a"))      # from the Browser: its folder
    assert seen[-1] == str(tmp_path / "a")
    convert_dialog.pick_files(None, "hdf5")                              # later: where files were chosen
    assert seen[-1] == str(tmp_path / "b")


def test_import_remembers_skipped_files(qapp, monkeypatch):
    from app.gui import labber_db_dialog as dbd

    dbd._save_skipped(set())
    dialog = dbd.LabberDatabaseDialog()
    assert dialog.auto_skip_check.text() and not dialog.clear_skipped_button.isEnabled()

    class Box:                                                           # the user clicks "Skip This File"
        Icon = dbd.QMessageBox.Icon
        ButtonRole = dbd.QMessageBox.ButtonRole

        def __init__(self, *_a):
            self.buttons = []

        def addButton(self, text, role):  # noqa: N802
            self.buttons.append(text)
            return text

        def __getattr__(self, _name):
            return lambda *a, **k: None

        def clickedButton(self):  # noqa: N802
            return self.buttons[1]

    monkeypatch.setattr(dbd, "QMessageBox", Box)
    from pathlib import Path

    request = dbd._Conflict(source="/data/run_1.nc", destination=Path("/db/run_1.hdf5"),
                            suggestion=Path("/db/run_1 (2).hdf5"))
    dialog._on_conflict(request)
    assert request.action == "skip" and dbd._source_key("/data/run_1.nc") in dbd.skipped_sources()
    assert dialog.clear_skipped_button.isEnabled()

    monkeypatch.setattr(dbd, "QMessageBox", None)                       # no question asked the second time
    again = dbd._Conflict(source="/data/run_1.nc", destination=Path("/db/run_1.hdf5"),
                          suggestion=Path("/db/run_1 (2).hdf5"))
    dialog._on_conflict(again)
    assert again.action == "skip" and again.ready.is_set()
    dialog._clear_skipped()
    assert dbd.skipped_sources() == set()
    dialog.close()


def test_debg_result_shown_in_its_folder_and_background_starts_beside_target(qapp, tmp_path):
    import shutil
    import time
    from pathlib import Path

    from PySide6.QtCore import Qt

    from app.gui.browser_window import BrowserWindow
    from app.gui.data_picker_dialog import DataPickerDialog

    source = Path(__file__).parent / "data" / "labcontrol_sim_sweep.nc"
    deep = tmp_path / "db" / "2026" / "run"
    deep.mkdir(parents=True)
    (tmp_path / "db" / "other").mkdir()
    shutil.copy(source, deep / "target.nc")
    shutil.copy(source, deep / "background.nc")
    shutil.copy(source, tmp_path / "db" / "other" / "x.nc")
    browser = BrowserWindow()
    browser.open_database(str(tmp_path / "db"))
    end = time.time() + 20
    while browser.scan_result is None and time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)
    assert browser.scan_result is not None
    browser._pending_reveal = str(deep / "target.nc")
    browser._reveal_pending(browser.scan_result)
    assert tuple(browser.folder_tree.currentItem().data(0, Qt.UserRole)) == ("2026", "run")
    assert browser.data_list.currentItem() is not None

    picker = DataPickerDialog(browser.scan_result, "Select Background Data", start_beside=str(deep / "target.nc"))
    folder = picker.folder_tree.currentItem()
    assert folder is not None and "run" in folder.text(0)
    picker.close()
    end = time.time() + 3                            # let the quick preview of the selected file finish
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)
    browser.close()
    qapp.processEvents()
