"""1.1.0 (2026-12-11): typing a Comment never jumps while auto refresh runs.

Saving the Comment rewrites the measurement file; auto refresh took that for a changed
measurement and reloaded the Comment, which put the cursor back at the start (and, on a
network drive, emptied and disabled the editor while reading). Now:

A. our own save is recorded on the listed entry, so auto refresh sees no change;
B. a real change of the selected file refreshes the preview and updates the Comment in place,
   never while typing, keeping the cursor, the selection, the scroll position and the focus;
C. on a network drive, reading the same file again keeps the editor as it is.

Synthetic files in tmp_path only (no lab data, no network)."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def net(tmp_path, monkeypatch):
    """Treat every folder as a network drive (as test_v102_vpn_speed does)."""
    from app.core import data_identity

    monkeypatch.setenv("LABLOGVIEWER_NET_CACHE", "force")
    monkeypatch.setenv("LABLOGVIEWER_NET_CACHE_DIR", str(tmp_path / "cache"))
    data_identity._NETWORK_IDENTITIES.clear()
    data_identity._NETWORK_FOLDERS.clear()
    yield
    data_identity._NETWORK_IDENTITIES.clear()
    data_identity._NETWORK_FOLDERS.clear()


def _database(root: Path) -> Path:
    from app.core.labber_convert import Chan, Sweep, write_labber_builtin

    folder = root / "Data_1211"
    folder.mkdir(parents=True)
    f = np.linspace(4.9e9, 5.1e9, 101)
    s21 = 1 - 0.8 / (1 + 2j * (f - 5.0e9) / 6e6)
    for index, name in enumerate(("a", "b")):
        write_labber_builtin(Sweep(f"synthetic {name}", [], [Chan("VNA - S21", "", s21, "VNA", "Frequency", "Hz", f)],
                                   created=time.time() - 60 * (index + 1), comment=f"Synthetic {name}."),
                             folder / f"{name}.hdf5")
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
    browser.auto_refresher.timer.stop()                  # the test ticks by hand
    browser.show()
    browser.open_database(str(root))
    _pump(qapp, 60, until=lambda: browser.scan_result is not None and not browser._scan_worker.isRunning()
          and (browser._enrichment_worker is None or not browser._enrichment_worker.isRunning()))
    _pump(qapp, 0.3)
    browser.folder_tree.setCurrentItem(browser._folder_items[("Data_1211",)])
    _pump(qapp, 0.3)
    item = browser._find_row("Data_1211/a.hdf5")
    browser.data_list.setCurrentItem(item)
    _pump(qapp, 5, until=browser.comment_editor.isEnabled)
    assert browser.comment_editor.isEnabled()
    editor = browser.comment_editor
    browser.activateWindow()
    editor.setFocus()
    _pump(qapp, 0.2, until=editor.hasFocus)
    return browser


def _state(editor):
    cursor = editor.textCursor()
    return (cursor.anchor(), cursor.position(), editor.verticalScrollBar().value(),
            editor.horizontalScrollBar().value(), editor.hasFocus(), editor.isEnabled())


def _type(qapp, editor, text: str) -> None:
    from PySide6.QtTest import QTest

    QTest.keyClicks(editor, text)
    qapp.processEvents()


def _refresh(qapp, browser) -> None:
    assert browser.auto_refresher.tick(wait=True)
    _pump(qapp, 0.2)


def _count_calls(monkeypatch, browser, name: str) -> list:
    calls = []
    real = getattr(browser, name)
    monkeypatch.setattr(browser, name, lambda *a, **k: calls.append(a) or real(*a, **k))
    return calls


def _typing_across_refreshes(qapp, browser, monkeypatch) -> None:
    from app.core.labber_comment import read_native_comment

    editor = browser.comment_editor
    previews = _count_calls(monkeypatch, browser, "_start_preview")
    loads = _count_calls(monkeypatch, browser, "_load_browser_comment")
    path = browser._comment_source
    typed = editor.toPlainText()
    from PySide6.QtGui import QTextCursor

    editor.moveCursor(QTextCursor.MoveOperation.End)
    for round_ in range(6):
        chunk = f" word{round_}"
        _type(qapp, editor, chunk)
        typed += chunk
        if round_ % 2:                                   # paused long enough: saved into the file
            _pump(qapp, 2, until=lambda: not browser._comment_timer.isActive())
            assert not browser._comment_dirty
        before = _state(editor)
        _refresh(qapp, browser)                          # an auto refresh between two keystrokes
        assert _state(editor) == before, f"round {round_}"
        assert editor.toPlainText() == typed
    _pump(qapp, 2, until=lambda: not browser._comment_timer.isActive())
    assert read_native_comment(path).text == typed
    _refresh(qapp, browser)
    assert editor.toPlainText() == typed and editor.hasFocus()
    assert not loads                                     # the Comment was never loaded again
    assert not previews                                  # our own saves are not "changed measurements"


def test_typing_across_auto_refreshes_never_jumps(qapp, tmp_path, monkeypatch):
    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        _typing_across_refreshes(qapp, browser, monkeypatch)
    finally:
        browser.close()


def test_typing_across_auto_refreshes_on_a_network_drive(qapp, tmp_path, monkeypatch, net):
    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        _typing_across_refreshes(qapp, browser, monkeypatch)
    finally:
        browser.close()


def test_cursor_in_the_middle_with_selection_and_scroll_stays(qapp, tmp_path):
    from PySide6.QtGui import QTextCursor

    browser = _browser(qapp, _database(tmp_path / "db"))
    editor = browser.comment_editor
    try:
        editor.resize(240, 60)
        editor.setPlainText("\n".join(f"line {n} of a long Comment" for n in range(60)))
        _pump(qapp, 2, until=lambda: not browser._comment_timer.isActive())
        cursor = editor.textCursor()
        cursor.setPosition(400)
        cursor.setPosition(430, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        editor.verticalScrollBar().setValue(editor.verticalScrollBar().maximum() // 2)
        editor.setFocus()
        qapp.processEvents()
        before = _state(editor)
        assert before[2] > 0
        for _ in range(4):
            _refresh(qapp, browser)
            assert _state(editor) == before
    finally:
        browser.close()


def test_a_real_change_updates_in_place_only_when_not_typing(qapp, tmp_path):
    """Another computer rewrites the Comment: kept out while the editor is in use, brought in later
    without moving the cursor or the scroll position."""
    from app.core.labber_comment import write_native_comment

    browser = _browser(qapp, _database(tmp_path / "db"))
    editor = browser.comment_editor
    path = browser._comment_source
    previews = []
    real = browser._start_preview
    browser._start_preview = lambda *a, **k: previews.append(a) or real(*a, **k)
    try:
        _type(qapp, editor, " mine")
        mine = editor.toPlainText()
        before = _state(editor)
        write_native_comment(path, "Written elsewhere.")   # a real change of the file
        _refresh(qapp, browser)
        assert editor.toPlainText() == mine and _state(editor) == before
        assert previews                                  # the preview follows the file
        # nobody is typing (focus elsewhere, nothing pending): the new Comment comes in place
        _pump(qapp, 2, until=lambda: not browser._comment_timer.isActive())
        browser.data_list.setFocus()
        _pump(qapp, 0.2)
        cursor = editor.textCursor()
        cursor.setPosition(3)
        editor.setTextCursor(cursor)
        write_native_comment(path, "Written elsewhere, again.")
        _refresh(qapp, browser)
        assert editor.toPlainText() == "Written elsewhere, again."
        assert editor.textCursor().position() == 3 and editor.isEnabled()
        assert not browser._comment_dirty                # bringing it in is not an edit to save
    finally:
        browser.close()


def test_choosing_another_data_still_loads_its_comment(qapp, tmp_path):
    browser = _browser(qapp, _database(tmp_path / "db"))
    try:
        browser.data_list.setCurrentItem(browser._find_row("Data_1211/b.hdf5"))
        _pump(qapp, 5, until=lambda: browser.comment_editor.toPlainText() == "Synthetic b.")
        assert browser.comment_editor.toPlainText() == "Synthetic b."
    finally:
        browser.close()
