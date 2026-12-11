"""1.1.1 (2026-12-11): Log names sort as people count: 1, 2, 3 … 11, 12 (not 1, 11, 2)."""

from __future__ import annotations

from app.core.database_scanner import LogEntry
from app.core.natural_sort import natural_key


def _entry(log_name: str, folder: str = "A", created: float = 0.0) -> LogEntry:
    return LogEntry(f"/db/{folder}/{log_name}.hdf5", f"{folder}/{log_name}.hdf5", f"{log_name}.hdf5", log_name,
                    "ok", None, 1, created, creation_time=created or None)


NAMES = ["scan 11", "scan 2", "scan 1", "Scan 3", "scan 12", "scan 10", "BG", "scan 2 BG", "0828 RSMEP_10",
         "0828 RSMEP_9", "5.0197~5.0297GHz", "4.9~5.1GHz"]
ORDERED = ["4.9~5.1GHz", "5.0197~5.0297GHz", "0828 RSMEP_9", "0828 RSMEP_10", "BG", "scan 1", "scan 2",
           "scan 2 BG", "Scan 3", "scan 10", "scan 11", "scan 12"]


def test_natural_key_counts_numbers_by_value():
    assert sorted(NAMES, key=natural_key) == ORDERED
    assert sorted(["1", "11", "2", "3", "4"], key=natural_key) == ["1", "2", "3", "4", "11"]
    assert sorted(["a01", "a1", "a001"], key=natural_key) == ["a1", "a01", "a001"]   # padding: a fixed order
    assert natural_key(None) == natural_key("")


def test_browser_folder_list_sorts_names_naturally():
    from app.gui.browser_window import BrowserWindow

    entries = [_entry(name) for name in NAMES]
    fake = type("B", (), {"_list_sort": ("name", False), "_entry_time": staticmethod(BrowserWindow._entry_time)})()
    ascending = BrowserWindow._sorted_folder_entries(fake, entries)
    assert [entry.log_name for entry in ascending] == ORDERED
    fake._list_sort = ("name", True)
    assert [entry.log_name for entry in BrowserWindow._sorted_folder_entries(fake, entries)] == ORDERED[::-1]
    fake._list_sort = ("time", True)                       # equal times keep the natural name order
    assert [entry.log_name for entry in BrowserWindow._sorted_folder_entries(fake, entries)] == ORDERED


def test_picker_and_master_search_use_the_same_order(qapp=None):
    import inspect

    from app.core import master_search
    from app.gui import data_picker_dialog

    assert "natural_key(value.log_name)" in inspect.getsource(data_picker_dialog.DataPickerDialog._populate_files)
    assert "natural_key(e.log_name)" in inspect.getsource(master_search)
