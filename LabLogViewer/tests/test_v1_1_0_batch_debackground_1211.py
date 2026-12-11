"""1.1.0 (2026-12-11): Batch De-background and the automatic Background.

- Batch: several Data selected -> one window, each Target with its own Background; a row that
  does not match is marked ✕ with the reason, unticked and skipped, the others are generated;
  the summary lists what was skipped and why; another Background checks the row again.
- Automatic Background: clicking a Data finds the BG of the same folder (names and times,
  no file opened on the click); De-background opens with it pre-selected ("Auto-selected")
  without waiting.

Synthetic files in tmp_path only (no lab data, no network)."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app.core import background_match as bm
from app.core.database_scanner import LogEntry
from tests.test_v015b_debackground import _build_labber_file

F5 = 5.0e9 + 1.0e6 * np.arange(5)
F4 = 5.0e9 + 1.0e6 * np.arange(4)


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _entry(relative: str, *, created: float = 0.0, tags=None, status: str = "ok") -> LogEntry:
    name = relative.rsplit("/", 1)[-1]
    return LogEntry(f"/db/{relative}", relative, name, name.rsplit(".", 1)[0], status, None, 1, created,
                    creation_time=created or None, file_tags=tags)


# -- core: names, ranking, confirmation ----------------------------------------------------------------
def test_names_tags_and_frequency_ranges():
    assert bm.is_background(_entry("A/0828 5.0197~5.0297GHz BG.hdf5"))
    assert bm.is_background(_entry("A/line_bg.hdf5"))
    assert bm.is_background(_entry("A/plain.hdf5", tags=["BG"]))
    assert not bm.is_background(_entry("A/BGA chip.hdf5"))                 # a word, not part of one
    assert not bm.is_background(_entry("A/x BG_debg.hdf5"))                 # an output is never a Background
    assert bm.is_debackground_output(_entry("A/0828 RSMEP_1_debg.hdf5"))
    assert bm.frequency_range("0828 5.0197~5.0297GHz BG") == pytest.approx((5.0197e9, 5.0297e9))
    assert bm.frequency_range("scan 4900-5100 MHz") == pytest.approx((4.9e9, 5.1e9))
    assert bm.frequency_range("no range here") is None


def test_candidates_stay_in_the_folder_and_rank_by_range_then_time():
    target = _entry("A/0828 5.0197~5.0297GHz RSMEP_1.hdf5", created=1000)
    entries = [
        target,
        _entry("A/0828 4.9~5.1GHz BG.hdf5", created=1000),                  # other range: last
        _entry("A/0828 BG early.hdf5", created=100),
        _entry("A/0828 BG late.hdf5", created=990),
        _entry("A/0828 5.0197~5.0297GHz BG.hdf5", created=10),              # same range: first
        _entry("B/0828 5.0197~5.0297GHz BG.hdf5", created=1000),            # another folder: never
        _entry("A/0828 RSMEP_1_debg.hdf5", created=1001),
        _entry("A/broken BG.hdf5", created=1000, status="error"),
    ]
    names = [entry.file_name for entry in bm.candidates(target, entries)]
    assert names == ["0828 5.0197~5.0297GHz BG.hdf5", "0828 BG late.hdf5", "0828 BG early.hdf5",
                     "0828 4.9~5.1GHz BG.hdf5"]
    assert bm.likely_needs_debackground(target, entries)
    assert not bm.likely_needs_debackground(entries[4], entries)            # a Background itself
    assert not bm.likely_needs_debackground(entries[6], entries)            # an output
    assert not bm.likely_needs_debackground(_entry("C/alone.hdf5"), entries)


def test_ranking_opens_no_file_and_is_fast(monkeypatch):
    from app.core import hdf5_reader

    monkeypatch.setattr(hdf5_reader.HDF5Reader, "__init__", lambda *a, **k: pytest.fail("a file was opened"))
    entries = [_entry(f"F{n % 200}/m{n}.hdf5", created=n) for n in range(20000)]
    entries += [_entry(f"F{n}/x BG.hdf5", created=n) for n in range(200)]
    target = entries[4321]
    start = time.perf_counter()
    for _ in range(10):
        suggestion = bm.suggest(target, entries)
    elapsed = (time.perf_counter() - start) / 10
    assert suggestion is not None and suggestion.verified is None
    assert suggestion.background_path.endswith(f"F{4321 % 200}/x BG.hdf5")
    assert elapsed < 0.1, elapsed                                           # 20 000 Data, per click


def test_confirmation_prefers_a_background_that_really_matches(tmp_path):
    folder = tmp_path / "A"
    folder.mkdir()
    target = _build_labber_file(folder / "sample.hdf5", {"VNA - S21": np.full((5, 3), 0.5 + 0.5j)}, F5,
                                step_values=np.arange(3))
    wrong = _build_labber_file(folder / "a BG.hdf5", {"VNA - S21": np.full((4, 1), 0.5 + 0j)}, F4)
    right = _build_labber_file(folder / "b BG.hdf5", {"VNA - S21": np.full((5, 1), 0.5 + 0j)}, F5)
    found = bm.verify_candidates(str(target), [str(wrong), str(right)])
    assert found.verified is True and Path(found.background_path) == right and found.channel == "VNA - S21"
    found = bm.verify_candidates(str(target), [str(wrong)])
    assert found.verified is False and Path(found.background_path) == wrong


# -- Browser and windows -------------------------------------------------------------------------------
def _database(root: Path) -> Path:
    folder = root / "Data_1211"
    folder.mkdir(parents=True)
    for name in ("t1", "t2"):
        _build_labber_file(folder / f"{name}.hdf5", {"VNA - S21": np.full((5, 3), 0.25 + 0.5j)}, F5,
                           step_values=np.arange(3))
    _build_labber_file(folder / "t3 short.hdf5", {"VNA - S21": np.full((4, 3), 0.25 + 0.5j)}, F4,
                       step_values=np.arange(3))
    _build_labber_file(folder / "line BG.hdf5", {"VNA - S21": np.full((5, 1), 0.5 + 0.25j)}, F5)
    other = root / "Elsewhere"
    other.mkdir()
    _build_labber_file(other / "short BG.hdf5", {"VNA - S21": np.full((4, 1), 0.5 + 0.25j)}, F4)
    return root


def _pump(qapp, seconds: float, until=None) -> None:
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        if until is not None and until():
            return
        time.sleep(0.01)


def _browser(qapp, root: Path):
    from app.gui.browser_window import BrowserWindow

    browser = BrowserWindow()
    browser.auto_refresher.timer.stop()
    browser.show()
    browser.open_database(str(root))
    _pump(qapp, 60, until=lambda: browser.scan_result is not None and not browser._scan_worker.isRunning()
          and (browser._enrichment_worker is None or not browser._enrichment_worker.isRunning()))
    _pump(qapp, 0.3)
    browser.folder_tree.setCurrentItem(browser._folder_items[("Data_1211",)])
    _pump(qapp, 0.3)
    return browser


def _select(browser, *names: str) -> None:
    browser.data_list.clearSelection()
    first = None
    for name in names:
        item = browser._find_row(f"Data_1211/{name}")
        assert item is not None, name
        if first is None:
            browser.data_list.setCurrentItem(item)
            first = item
        item.setSelected(True)


def _batch(qapp, browser, *names):
    from app.gui.debackground_batch_dialog import BatchDeBackgroundDialog

    _select(browser, *names)
    browser._open_debackground()
    dialog = browser._debackground_dialog
    assert isinstance(dialog, BatchDeBackgroundDialog)
    _pump(qapp, 20, until=lambda: all(row.state not in ("checking", "pending") for row in dialog.rows))
    return dialog


def _row(dialog, name):
    return next(row for row in dialog.rows if Path(row.target).name == name)


def test_clicking_a_data_preselects_the_background_and_opens_at_once(qapp, tmp_path, monkeypatch):
    from app.gui import debackground_dialog as dd

    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        _select(browser, "t1.hdf5")
        _pump(qapp, 10, until=lambda: "Background ready" in (browser.debackground_button.property(
            "_lv_source_tooltip") or browser.debackground_button.toolTip()))
        # opening never waits for a check: make the check slow and time the opening
        real = dd.DeBackgroundInspectionWorker.run
        monkeypatch.setattr(dd.DeBackgroundInspectionWorker, "run", lambda self: (time.sleep(1.0), real(self)))
        start = time.perf_counter()
        browser._open_debackground()
        opened = time.perf_counter() - start
        dialog = browser._debackground_dialog
        assert opened < 0.5, opened
        assert Path(dialog.background_path).name == "line BG.hdf5"
        assert dialog.background_auto and dialog.background_auto_label.isVisibleTo(dialog)
        _pump(qapp, 10, until=dialog.generate_button.isEnabled)
        assert dialog.generate_button.isEnabled()
        # choosing by hand drops the "Auto-selected" mark; a late automatic answer never replaces it
        manual = str((tmp_path / "db" / "Elsewhere" / "short BG.hdf5").resolve())
        dialog._set_source("background", manual)
        assert not dialog.background_auto and not dialog.background_auto_label.isVisibleTo(dialog)
        dialog.apply_suggestion(browser.background_matcher.suggestion_for(browser._selected_data()[1]))
        assert dialog.background_path == manual
        dialog.close()
    finally:
        browser.close()


def test_matcher_waits_for_the_pause_and_opens_nothing_on_a_network_drive(qapp, tmp_path, monkeypatch):
    from app.core import net_cache

    browser = _browser(qapp, _database(tmp_path / "db"))
    calls = []
    monkeypatch.setattr(bm, "verify_candidates", lambda *a, **k: calls.append(a) or None)
    try:
        monkeypatch.setattr(net_cache, "is_network_path", lambda _path: True)
        for name in ("t1.hdf5", "t2.hdf5", "t1.hdf5"):                    # quick clicking
            _select(browser, name)
            qapp.processEvents()
        assert not calls and browser.background_matcher.timer.isActive()
        _pump(qapp, 1.0)
        assert not calls                                                  # network drive: nothing opened
        suggestion = browser.background_matcher.suggestion_for(browser._selected_data()[1])
        assert suggestion is not None and Path(suggestion.background_path).name == "line BG.hdf5"
    finally:
        browser.close()


def test_batch_marks_the_mismatch_skips_it_and_generates_the_rest(qapp, tmp_path):
    root = _database(tmp_path / "db")
    browser = _browser(qapp, root)
    try:
        dialog = _batch(qapp, browser, "t1.hdf5", "t2.hdf5", "t3 short.hdf5")
        assert {Path(row.target).name: row.state for row in dialog.rows} == {
            "t1.hdf5": "ok", "t2.hdf5": "ok", "t3 short.hdf5": "mismatch"}
        bad = _row(dialog, "t3 short.hdf5")
        item = bad.item
        assert item.text(3).startswith("✕") and "Frequency points" in item.text(3)
        assert item.checkState(0) == Qt.CheckState.Unchecked
        assert not item.flags() & Qt.ItemFlag.ItemIsUserCheckable              # cannot be ticked back
        assert "(Auto-selected)" in item.text(1)
        assert dialog.generate_button.text() == "Generate (2)"
        dialog._generate()
        _pump(qapp, 30, until=lambda: not dialog.is_processing and dialog.cancel_button.text() == "Done")
        folder = root / "Data_1211"
        assert (folder / "t1_debg.hdf5").exists() and (folder / "t2_debg.hdf5").exists()
        assert not (folder / "t3 short_debg.hdf5").exists()
        summary = dialog.status_label.property("_lv_source_text") or dialog.status_label.text()
        assert "2 completed, 1 skipped." in summary
        assert "t3 short.hdf5" in summary and "Frequency points" in summary
        # another Background for the skipped row: checked again, and now it matches
        dialog.set_background([bad], str(root / "Elsewhere" / "short BG.hdf5"))
        assert bad.state == "checking" and "(Auto-selected)" not in bad.item.text(1)
        _pump(qapp, 10, until=lambda: bad.state != "checking")
        assert bad.state == "ok" and bad.item.checkState(0) == Qt.CheckState.Checked
        dialog.close()
    finally:
        browser.close()


def test_existing_outputs_are_asked_about_once(qapp, tmp_path, monkeypatch):
    root = _database(tmp_path / "db")
    (root / "Data_1211" / "t1_debg.hdf5").write_bytes(b"older")
    browser = _browser(qapp, root)
    asked = []

    def exec_(box):
        asked.append(box.text())
        box._clicked = next(button for button in box.buttons() if button.text() == "Skip Existing")
        return 0

    monkeypatch.setattr(QMessageBox, "exec", exec_)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: box._clicked)
    try:
        dialog = _batch(qapp, browser, "t1.hdf5", "t2.hdf5")
        dialog._generate()
        _pump(qapp, 30, until=lambda: not dialog.is_processing and dialog.cancel_button.text() == "Done")
        assert asked == ["1 of the outputs already exist."]
        assert (root / "Data_1211" / "t1_debg.hdf5").read_bytes() == b"older"     # skipped, kept
        assert (root / "Data_1211" / "t2_debg.hdf5").exists()
        summary = dialog.status_label.property("_lv_source_text") or dialog.status_label.text()
        assert "1 completed, 1 skipped." in summary and "Output already exists." in summary
        dialog.close()
    finally:
        browser.close()


def test_one_selected_data_still_opens_the_single_window(qapp, tmp_path):
    from app.gui.debackground_dialog import DeBackgroundDialog

    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        _select(browser, "t1.hdf5")
        browser._open_debackground()
        assert isinstance(browser._debackground_dialog, DeBackgroundDialog)
        browser._debackground_dialog.close()
    finally:
        browser.close()


def test_batch_window_speaks_chinese(qapp, tmp_path):
    import re

    from PySide6.QtWidgets import QAbstractButton, QLabel

    from app.localization import manager as localization

    active = localization._ACTIVE or localization.get_localization_manager()
    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        active.set_language("zh_TW")
        dialog = _batch(qapp, browser, "t1.hdf5", "t3 short.hdf5")
        active.retranslate_tree(dialog)
        allowed = re.compile(r"\.hdf5|S21|VNA|BG|S Parameter|Hz|t\d|short|line|\(\d+\)")
        texts = [dialog.windowTitle()]
        texts += [w.text() for w in dialog.findChildren(QLabel) + dialog.findChildren(QAbstractButton) if w.isVisible()]
        header = dialog.table.headerItem()
        texts += [header.text(c) for c in range(dialog.table.columnCount())]
        for row in dialog.rows:
            texts += [row.item.text(c) for c in range(4)]
        leftovers = [text for text in texts if re.search(r"[A-Za-z]{3,}", allowed.sub("", text))]
        assert not leftovers, leftovers
        dialog.close()
    finally:
        active.set_language("en")
        browser.close()
