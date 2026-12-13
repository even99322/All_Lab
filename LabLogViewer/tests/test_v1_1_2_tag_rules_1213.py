"""1.1.2 (user, 2026-12-13): automatic Tag rules reach data that already exists.

Before: a rule added later never reached files whose Tags had been edited by hand (they were even suppressed),
files more than four folders deep, or a Tag that did not exist yet. Now opening a folder asks once whether to
apply the rules to the data already there; new files get the rules without asking; a changed rule set asks
again. Synthetic files only."""

from __future__ import annotations

import os
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.auto_tag_rules import AutoTagRule
from app.core.tag_store import TagStore


def _entry(path, comment=None):
    name = Path(path).name
    return SimpleNamespace(relative_path=path, log_name=name[:-5], file_name=name, comment=comment,
                           sweep_dimension="", metadata=None)


def test_rules_reach_old_hand_edited_deep_files_and_create_missing_tags(tmp_path):
    db = str(tmp_path / "db")
    store = TagStore(tmp_path / "tags.json")
    old = [_entry("2026/12/Data_1201/scan mirror 1.hdf5"), _entry("2026/12/Data_1201/scan 2.hdf5"),
           _entry("a/b/c/d/e/deep mirror.hdf5"), _entry("2026/12/Data_1202/mirror sample.hdf5"),
           _entry("2026/12/Data_1203/run.hdf5", comment="mirror alignment")]
    store.initialize_entries(db, old)
    store.set_tags(db, old[3].relative_path, set())                 # edited by hand before the rule existed
    store.set_auto_rules(store.auto_rules() + [AutoTagRule(keywords=["mirror"], tags=["MirrorCheck"],
                                                           fields=["file", "log", "comment"])])
    assert "MirrorCheck" in store.list_tags()                        # the rule's Tag is created
    store.initialize_entries(db, old)                                # the ordinary automatic pass
    assert "MirrorCheck" not in store.tags_for(db, old[2].relative_path)          # too deep for it
    assert "MirrorCheck" not in store.tags_for(db, old[3].relative_path)          # hand-edited: left alone
    pending = store.pending_rule_tags(db, old)
    assert set(pending) == {old[2].relative_path, old[3].relative_path}
    assert not store.rules_asked(db)
    assert store.apply_rules_to_all(db, old) == 2
    for entry in (old[0], old[2], old[3], old[4]):
        assert "MirrorCheck" in store.tags_for(db, entry.relative_path), entry.relative_path
    assert "MirrorCheck" not in store.tags_for(db, old[1].relative_path)
    assert store.pending_rule_tags(db, old) == {}
    store.mark_rules_asked(db)
    assert store.rules_asked(db)
    # a later hand edit is respected again
    store.set_tags(db, old[0].relative_path, set())
    store.initialize_entries(db, old)
    assert "MirrorCheck" not in store.tags_for(db, old[0].relative_path)
    # new files get the rule without asking; changing the rules asks again
    new = _entry("2026/12/Data_1204/mirror new.hdf5")
    store.initialize_entries(db, [new])
    assert "MirrorCheck" in store.tags_for(db, new.relative_path)
    store.set_auto_rules(store.auto_rules() + [AutoTagRule(keywords=["run"], tags=["Runs"])])
    assert not store.rules_asked(db)
    reloaded = TagStore(tmp_path / "tags.json")                      # remembered on disk
    assert "MirrorCheck" in reloaded.tags_for(db, old[3].relative_path)


def test_flux_bg_and_single_select_stay_consistent(tmp_path):
    db = str(tmp_path / "db")
    store = TagStore(tmp_path / "tags.json")
    entry = _entry("2026/12/Data_1201/line BG.hdf5")
    store.initialize_entries(db, [entry])
    store.set_tags(db, entry.relative_path, {"Flux"})
    assert store.apply_rules_to_all(db, [entry]) == 1                # the built-in BG rule
    tags = store.tags_for(db, entry.relative_path)
    assert "BG" in tags and "Flux" not in tags


# -- the Browser ---------------------------------------------------------------------------------------------
@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _write(path):
    from tests.test_v015b_debackground import _build_labber_file

    path.parent.mkdir(parents=True, exist_ok=True)
    _build_labber_file(path, {"VNA - S21": np.full((5, 1), 0.5 + 0.25j)}, 5e9 + 1e6 * np.arange(5))


def _pump(qapp, seconds, until=None):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        if until is not None and until():
            return
        time.sleep(0.01)


def _browser(qapp, root, store):
    from app.gui.browser_window import BrowserWindow

    browser = BrowserWindow(tag_store=store)
    browser.auto_refresher.timer.stop()
    browser.show()
    browser.open_database(str(root))
    _pump(qapp, 60, until=lambda: browser.scan_result is not None and not browser._scan_worker.isRunning()
          and (browser._enrichment_worker is None or not browser._enrichment_worker.isRunning()))
    _pump(qapp, 0.5)
    return browser


def test_opening_a_folder_asks_once_and_new_files_need_no_question(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    root = tmp_path / "db"
    for rel in ("2026/12/Data_1201/mirror a.hdf5", "2026/12/Data_1201/plain b.hdf5", "x/y/z/w/v/mirror deep.hdf5"):
        _write(root / rel)
    store = TagStore(tmp_path / "tags.json")
    store.initialize_entries(str(root.resolve()), [_entry("2026/12/Data_1201/mirror a.hdf5")])
    store.set_tags(str(root.resolve()), "2026/12/Data_1201/mirror a.hdf5", set())     # hand-edited earlier
    store.set_auto_rules(store.auto_rules() + [AutoTagRule(keywords=["mirror"], tags=["MirrorCheck"])])
    asked = []

    def answer(box):
        if box.objectName() == "tagRulesExistingBox":
            asked.append(box.text())
            box._picked = box.defaultButton()                       # "Apply to All"
        return 0

    monkeypatch.setenv("LABLOGVIEWER_RULES_PROMPT", "1")
    monkeypatch.setattr(QMessageBox, "exec", answer)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: getattr(box, "_picked", None))
    browser = _browser(qapp, root, store)
    db = browser.scan_result.database_id
    try:
        assert len(asked) == 1 and "2" in asked[0]
        for rel in ("2026/12/Data_1201/mirror a.hdf5", "x/y/z/w/v/mirror deep.hdf5"):
            assert "MirrorCheck" in store.tags_for(db, rel), rel
        assert "MirrorCheck" not in store.tags_for(db, "2026/12/Data_1201/plain b.hdf5")
        _write(root / "2026/12/Data_1201/mirror new.hdf5")                # a new measurement
        os.utime(root / "2026/12/Data_1201", None)
        assert browser.auto_refresher.tick(wait=True, force_full=True)
        _pump(qapp, 1.0)
        assert "MirrorCheck" in store.tags_for(db, "2026/12/Data_1201/mirror new.hdf5")
        assert len(asked) == 1                                            # no second question
    finally:
        browser.close()
    browser = _browser(qapp, root, store)                                 # opened again: not asked again
    try:
        assert len(asked) == 1
    finally:
        browser.close()
