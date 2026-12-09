"""v1.0.11: user-defined automatic Tag rules (Manage Tags > Automatic Tag rules). Synthetic names only."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.auto_tag_rules import AutoTagRule, EntryText, RuleMatcher, builtin_rules, preview  # noqa: E402


class _Entry:
    def __init__(self, relative_path, log_name="", comment=None):
        self.relative_path = relative_path
        self.file_name = Path(relative_path).name
        self.log_name = log_name or Path(relative_path).stem
        self.comment = comment
        self.sweep_dimension = ""


def _store(tmp_path):
    from app.core.tag_store import TagStore

    return TagStore(tmp_path / "tags.json", legacy_paths=[])


def test_modes_fields_and_case():
    word = AutoTagRule(["CPAEP"], ["X"], ["file"], "word")
    assert preview(word, EntryText("a/0828_CPAEP_2.hdf5", file_name="0828_CPAEP_2.hdf5"))
    assert preview(word, EntryText("cpaep.hdf5", file_name="cpaep.hdf5"))               # case-insensitive
    assert not preview(word, EntryText("CPAEPX.hdf5", file_name="CPAEPX.hdf5"))          # not a whole word
    assert not preview(AutoTagRule(["CPAEP"], ["X"], ["file"], "word", case_sensitive=True),
                       EntryText("cpaep.hdf5", file_name="cpaep.hdf5"))
    assert preview(AutoTagRule(["PAE"], ["X"], ["file"], "contains"), EntryText("CPAEPX.hdf5", file_name="CPAEPX.hdf5"))
    assert preview(AutoTagRule([r"run\d+"], ["X"], ["log"], "regex"), EntryText("p.hdf5", log_name="Run12"))
    comment_only = AutoTagRule(["mirror"], ["X"], ["comment"], "word")
    assert not preview(comment_only, EntryText("mirror.hdf5", file_name="mirror.hdf5"))
    assert preview(comment_only, EntryText("a.hdf5", comment="new mirror board"))
    assert AutoTagRule(["("], ["X"], ["file"], "regex").problem()
    assert AutoTagRule(["a"], [], ["file"]).problem() and AutoTagRule([], ["X"]).problem()


def test_unedited_builtin_rules_match_exactly_like_before():
    from app.core.tag_store import _BG_RE, _DEBG_RE, is_flux_named

    matcher = RuleMatcher(builtin_rules())
    names = ["0828 5.01GHz BG.hdf5", "x_debg.hdf5", "Flux-dep 3.hdf5", "BGX.hdf5", "de-background run.hdf5",
             "plain.hdf5", "a_debg2.hdf5", "Data_0828/Flux-dep_1.hdf5"]
    for name in names:
        found = {tag for _rule, tags in matcher.tags_for(EntryText(name, file_name=Path(name).name,
                                                                    log_name=Path(name).stem)) for tag in tags}
        assert ("Flux" in found) == is_flux_named(name)
        assert ("BG" in found) == bool(_BG_RE.search(name) or _BG_RE.search(Path(name).stem))
        assert ("De-background" in found) == bool(_DEBG_RE.search(name))


def test_store_applies_user_rules_and_follows_tag_changes(tmp_path):
    store = _store(tmp_path)
    store.create_tag("CPAEP", "Board Design")
    store.create_tag("Pump", "Other")
    rules = store.auto_rules()
    assert [r.builtin for r in rules] == ["flux", "bg", "debg"]
    rules.append(AutoTagRule(["CPAEP"], ["CPAEP", "Pump"], ["file", "log"], "word"))
    store.set_auto_rules(rules)
    database = str(tmp_path / "db")
    entries = [_Entry("Data_0828/0828_CPAEP_1.hdf5"), _Entry("Data_0828/other.hdf5"),
               _Entry("Data_0828/note.hdf5", comment="CPAEP")]
    store.initialize_entries(database, entries)
    assert store.tags_for(database, entries[0].relative_path) == {"CPAEP", "Pump"}
    assert store.tags_for(database, entries[1].relative_path) == set()
    assert store.tags_for(database, entries[2].relative_path) == set()       # comment not chosen
    # rules survive a reload; renaming / deleting a Tag carries over into them
    again = _store(tmp_path)
    assert again.auto_rules()[-1].keywords == ["CPAEP"]
    again.rename_tag("Pump", "Pump line")
    again.delete_tag("CPAEP")
    assert again.auto_rules()[-1].tags == ["Pump line"]
    # a built-in rule switched off stops adding its Tag
    rules = again.auto_rules()
    rules[1].enabled = False                                                 # BG
    again.set_auto_rules(rules)
    again.initialize_entries(database, [_Entry("Data_0901/x BG.hdf5")])
    assert "BG" not in again.tags_for(database, "Data_0901/x BG.hdf5")


def test_a_rule_does_not_override_a_hand_set_file(tmp_path):
    store = _store(tmp_path)
    store.create_tag("Pump", "Other")
    database = str(tmp_path / "db")
    entry = _Entry("Data_0828/pump_1.hdf5")
    store.initialize_entries(database, [entry])
    store.set_tags(database, entry.relative_path, [])                       # the user decided: no Tags
    store.set_auto_rules([*store.auto_rules(), AutoTagRule(["pump"], ["Pump"], ["file"], "word")])
    store.initialize_entries(database, [entry])
    assert store.tags_for(database, entry.relative_path) == set()


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def test_manage_tags_rule_section(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    from app.gui import auto_tag_rule_dialog as ui
    from app.gui.tag_management_dialog import TagManagementDialog

    store = _store(tmp_path)
    store.create_tag("CPAEP", "Board Design")
    dialog = TagManagementDialog(store)
    panel = dialog.rules_panel
    assert panel.rule_list.count() == 3                                       # the built-in rules

    def fill(self):
        self.keywords_edit.setText("CPAEP")
        for item in (self.tag_list.item(i) for i in range(self.tag_list.count())):
            item.setCheckState(Qt.CheckState.Checked if item.text() == "CPAEP" else Qt.CheckState.Unchecked)
        self.test_edit.setText("0828_CPAEP_1")
        assert self.test_result.text() in ("Matches", "符合")
        self.accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ui.AutoTagRuleDialog, "exec", fill)
    panel.add_rule()
    assert dialog.rules_changed and store.auto_rules()[-1].tags == ["CPAEP"]
    panel.rule_list.setCurrentRow(3)
    assert panel.delete_button.isEnabled() and not panel.reset_button.isEnabled()
    panel.rule_list.setCurrentRow(1)                                         # BG: edit it, then reset it
    assert not panel.delete_button.isEnabled()
    panel.edit_selected()
    assert store.auto_rules()[1].edited and panel.reset_button.isEnabled()
    panel.reset_selected()
    assert not store.auto_rules()[1].edited and store.auto_rules()[1].keywords == ["BG"]
    panel.rule_list.item(0).setCheckState(Qt.CheckState.Unchecked)           # tick switches Flux off
    assert not store.auto_rules()[0].enabled
    dialog.close()
