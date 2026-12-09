"""Browser: a folder's Data list is sorted by time, newest first (creation time, else the file time);
clicking Log name / Date created switches or reverses the order, and the choice is remembered (v1.0.11)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def _result(tmp_path):
    from app.core.database_scanner import DatabaseScanResult, LogEntry

    rows = [("b_old", 100.0, None), ("a_new", 50.0, 900.0), ("c_mid", 500.0, None), ("d_mid", 500.0, None)]
    entries = [LogEntry(absolute_path=str(tmp_path / f"{name}.hdf5"), relative_path=f"{name}.hdf5",
                        file_name=f"{name}.hdf5", log_name=name, status="ok", error_message=None,
                        size_bytes=1, mtime=mtime, creation_time=created)
               for name, mtime, created in rows]
    return DatabaseScanResult(root_path=str(tmp_path), database_id=str(tmp_path), entries=entries)


def _names(browser):
    return [browser.data_list.topLevelItem(i).text(1) for i in range(browser.data_list.topLevelItemCount())]


def _browser(tmp_path):
    from app.core.star_store import StarStore
    from app.gui.browser_window import BrowserWindow

    browser = BrowserWindow(star_store=StarStore(tmp_path / "stars.json"))
    result = _result(tmp_path)
    browser.scan_result = result
    browser._populate_folder_tree(result)
    return browser


def test_newest_first_then_header_clicks_switch_and_are_remembered(qapp, tmp_path):
    from PySide6.QtCore import Qt

    browser = _browser(tmp_path)
    try:
        # creation time wins over the file time; equal times keep the name order
        assert _names(browser) == ["a_new", "c_mid", "d_mid", "b_old"]
        header = browser.data_list.header()
        assert header.isSortIndicatorShown() and header.sortIndicatorSection() == 2
        assert header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
        browser.data_list.setCurrentItem(browser.data_list.topLevelItem(3))       # b_old
        header.sectionClicked.emit(2)                                             # oldest first
        assert _names(browser) == ["b_old", "c_mid", "d_mid", "a_new"]
        assert browser._selected_data()[1].log_name == "b_old"                    # selection kept
        header.sectionClicked.emit(1)                                             # by name, A→Z
        assert _names(browser) == ["a_new", "b_old", "c_mid", "d_mid"]
        header.sectionClicked.emit(1)
        assert _names(browser) == ["d_mid", "c_mid", "b_old", "a_new"]
        header.sectionClicked.emit(3)                                             # not a sort column
        assert _names(browser) == ["d_mid", "c_mid", "b_old", "a_new"] and header.sortIndicatorSection() == 1
    finally:
        browser.close()
    again = _browser(tmp_path)                                                    # remembered
    try:
        assert _names(again) == ["d_mid", "c_mid", "b_old", "a_new"]
    finally:
        again.close()


def test_late_creation_times_resort_the_shown_folder(qapp, tmp_path):
    browser = _browser(tmp_path)
    try:
        assert _names(browser)[0] == "a_new"
        browser.scan_result.entries[1].creation_time = 1.0                          # a_new really is old
        browser._resort_if_needed()
        assert _names(browser) == ["c_mid", "d_mid", "b_old", "a_new"]
    finally:
        browser.close()
