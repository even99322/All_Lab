"""Test isolation: every test gets its own empty user home / data folder.

Viewer records (marks, display states, sessions, stars ...) are saved in the
user's data folder and restored the next time a file opens. Without a fresh
folder per test, records written by one test leaked into the next (the long
standing "14 Mark failures": counts of 2, 3, 4 ... marks instead of 1).
"""

from __future__ import annotations

import os

import pytest

# Tests written before v1.01 expect a newly opened file in 1D; the first-open-in-2D
# behaviour is tested on its own (test_v019f_opening_view turns it back on). Set in the
# environment so that the Host / Client processes of the network tests inherit it.
os.environ.setdefault("LABLOGVIEWER_FIRST_OPEN_2D", "0")
# Tests never reach the GitHub update feed on their own (those that test it patch the download).
os.environ.setdefault("LABLOGVIEWER_NO_UPDATE_CHECK", "1")
# ... nor the lab platform hub (v2.1.2; test_v212_hub_update.py uses its own local hub).
os.environ.setdefault("LABLOGVIEWER_NO_HUB", "1")
os.environ.setdefault("LABLOGVIEWER_NO_UPDATE_TOAST", "1")      # v1.0.9: no bottom-right popups in tests
# v2.1.5: never ask to download pet pictures during a test.
os.environ.setdefault("LLV_NO_PET_OFFER", "1")


def _non_blocking_message_boxes() -> None:
    """Offscreen nobody can click a message box: one left by a window of an earlier test (e.g. a background
    Tag write finishing later) blocked the whole run. The static boxes return at once with their default
    button (else No / Cancel / OK) and are logged. Tests that check a box patch it themselves as before."""
    import logging

    from PySide6.QtWidgets import QMessageBox

    log = logging.getLogger("tests.message_box")
    B = QMessageBox.StandardButton

    for name in ("information", "warning", "critical", "question"):
        def box(*args, _name=name, **kwargs):
            title = args[1] if len(args) > 1 else kwargs.get("title", "")
            text = args[2] if len(args) > 2 else kwargs.get("text", "")
            buttons = args[3] if len(args) > 3 else kwargs.get("buttons", B.Ok)
            default = args[4] if len(args) > 4 else kwargs.get("defaultButton", B.NoButton)
            log.warning("QMessageBox.%s not shown in tests: %s / %s", _name, title, text)
            if default not in (None, B.NoButton):
                return default
            for choice in (B.No, B.Cancel, B.Ok):
                if buttons & choice:
                    return choice
            return B.Ok
        setattr(QMessageBox, name, staticmethod(box))


_non_blocking_message_boxes()


@pytest.fixture(scope="session", autouse=True)
def gui_thread_garbage_collection():
    """Like the program (app.core.gui_gc): cycles are collected on the GUI thread only, so a worker thread
    never destroys Qt objects of the GUI thread (that crashed the test run, as it can crash the program)."""
    from PySide6.QtWidgets import QApplication

    from app.core import gui_gc

    app = QApplication.instance() or QApplication([])
    gui_gc.install(app)
    yield


@pytest.fixture(scope="module", autouse=True)
def close_windows_left_by_the_module():
    """Windows a test module leaves open (and their background threads / timers) used to pile up over the
    whole run until a much later test crashed in unrelated code. When a module ends, its top-level windows
    are closed and background work is waited for."""
    from PySide6.QtCore import QThread, QThreadPool
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    before = set(app.topLevelWidgets()) if app is not None else set()
    yield
    app = QApplication.instance()
    if app is None:
        return
    left = [w for w in app.topLevelWidgets() if w not in before]
    for widget in left:
        try:
            for thread in widget.findChildren(QThread):
                thread.wait(10000)
            if widget.isVisible():
                widget.close()
        except Exception:                                         # noqa: BLE001 - deleted or half torn down
            pass
    QThreadPool.globalInstance().waitForDone(10000)
    app.processEvents()
    # not deleted: the program and the localizer may still hold them (deleting crashed the run)


@pytest.fixture(autouse=True)
def no_native_tag_writes(request, monkeypatch):
    """Tests use made-up files; writing Tags into them would pop up warnings in later tests.
    test_v020_native_tags.py turns the real writing back on."""
    if request.module.__name__.endswith("test_v020_native_tags"):
        return
    from app.gui.browser_window import BrowserWindow

    monkeypatch.setattr(BrowserWindow, "_write_native_tags", lambda self, database_id, quiet=False: None)


@pytest.fixture(autouse=True)
def isolated_user_data(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    (home / "Documents").mkdir()
    monkeypatch.setenv("HOME", str(home))
    # v1.0.11: QSettings ignores HOME on macOS, so tests wrote pytest folders into the real user's
    # preferences (seen in Convert / Import into Labber Database); app.core.prefs uses this file instead.
    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(home / "prefs.ini"))
    monkeypatch.setenv("USERPROFILE", str(home))      # Windows: Path.home() reads USERPROFILE, not HOME
    from app.core import data_location

    data_location._reset_for_tests()
    from app.settings import store as settings_store

    # v1.0.11: new installs start in Solara and old users are moved once; tests keep the glass look they
    # were written for (test_v1_0_11_solara_default.py turns both back on)
    monkeypatch.setattr(settings_store, "NEW_INSTALL_APPEARANCE", "system")
    monkeypatch.setattr(settings_store, "SWITCH_OLD_USERS_TO_SOLARA", False)
    try:
        from app.analysis.yig_fitting.core import paths

        monkeypatch.setattr(paths, "_CONFIG", None)
    except Exception:
        pass
    try:
        from app.gui import help_bookmarks

        help_bookmarks.reset_cache()                  # v1.0.11: help bookmarks live in the data folder
    except Exception:
        pass
    try:
        from app.core import personal

        personal.reset_cache()
    except Exception:
        pass
    try:
        from app.localization import manager as localization

        # each test starts with its own (English) settings; no language left over from another test
        monkeypatch.setattr(localization, "_DEFAULT_MANAGER", None)
        monkeypatch.setattr(localization, "_DEFAULT_STORE", None)
        monkeypatch.setattr(localization, "_ACTIVE", None)
    except Exception:
        pass
    try:
        from app._guard import experience, gate

        experience.reset_cache()
        gate.invalidate()
    except Exception:
        pass
    yield home
    data_location._reset_for_tests()
