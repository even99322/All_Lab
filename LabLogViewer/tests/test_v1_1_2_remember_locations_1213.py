"""1.1.2 (user, 2026-12-13): Convert / Import into Labber Database remember their places.

- choosing files to convert starts where files were last chosen (for a month), also from the Browser
  (whose current folder used to win every time);
- the Labber database folder and the Convert "Save to" folder are remembered as soon as they are chosen,
  not only after a conversion / import ran."""

from __future__ import annotations

import time

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_last_import_folder_wins_over_the_browser_folder_for_a_month(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from app.gui import convert_dialog as cd

    last, browser_folder = tmp_path / "labber exports", tmp_path / "browser"
    last.mkdir()
    browser_folder.mkdir()
    started = []

    def chooser(_parent, _title, start, _filter):
        started.append(start)
        return [str(last / "run.nc")], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(chooser))
    cd.pick_files(None, "hdf5", str(browser_folder))          # first time: nothing remembered yet
    assert started[-1] == str(browser_folder)
    cd.pick_files(None, "hdf5", str(browser_folder))          # remembered: the last import folder
    assert started[-1] == str(last)
    cd._settings().setValue(cd.PICK_TIME_KEY, time.time() - 40 * 86400)
    cd.pick_files(None, "hdf5", str(browser_folder))          # older than a month: the Browser's folder again
    assert started[-1] == str(browser_folder)


def test_labber_database_and_save_to_folders_are_remembered_when_chosen(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from app.gui import convert_dialog as cd
    from app.gui.labber_db_dialog import LabberDatabaseDialog, _settings

    database = tmp_path / "Labber Data"
    database.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(database)))
    dialog = LabberDatabaseDialog(None)
    dialog._browse_root()
    dialog.close()                                            # closed without importing
    assert _settings().value("labberdb/root") == str(database)
    again = LabberDatabaseDialog(None)
    assert again.root() == str(database)                      # the next time it is already filled in
    again.close()
    convert = cd.ConvertDialog(None, "hdf5", [])
    convert._browse_folder()
    convert.close()
    reopened = cd.ConvertDialog(None, "hdf5", [])
    assert reopened.other_folder.isChecked() and reopened.folder_edit.text() == str(database)
    reopened.close()
