"""1.0.36：「標籤與論文」視窗可以挑讀檔程式（LabLogViewer）的標籤——只讀它的 state/tags.json。"""
import json
import os

import pytest

from labcontrol.integrations import llv_tags

needs_qt = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")

TAGS = {"schema_version": 4,
        "available_tags": ["LRCPAEP", "BIC", "LA", "LR", "Mirror", "Flux", "Good Data", "sampleX"],
        "tag_categories": {"LRCPAEP": "Project", "BIC": "Project", "LA": "Level", "LR": "Level",
                           "Mirror": "Board Design", "Flux": "Data Analysis", "Good Data": "Other",
                           "sampleX": "Other"},
        "assignments": {}, "entry_states": {}}


def write(path, data=TAGS):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_load_by_category(tmp_path):
    v = llv_tags.load(write(tmp_path / "tags.json"))
    assert v.ok
    assert v.by_category["Project"] == ["LRCPAEP", "BIC"] and v.by_category["Level"] == ["LA", "LR"]
    assert v.by_category["Other"] == ["Good Data", "sampleX"]
    assert v.category_of("LR") == "Level" and v.category_of("nope") is None
    assert v.all()[:2] == ["LRCPAEP", "BIC"]


def test_old_schema_and_bad_files(tmp_path):
    v = llv_tags.load(write(tmp_path / "old.json", {"available_tags": ["mine"]}))
    assert "LRCPAEP" in v.by_category["Project"] and "mine" in v.by_category["Other"]
    bad = tmp_path / "bad.json"
    bad.write_text("{broken", encoding="utf-8")
    assert not llv_tags.load(bad).ok and "讀不出" in llv_tags.load(bad).error


def test_finds_the_viewer_data_folder_without_touching_it(tmp_path, monkeypatch):
    monkeypatch.delenv("LABCONTROL_LLV_TAGS", raising=False)
    monkeypatch.setattr(llv_tags.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    assert llv_tags.find_tags_file() is None and "找不到" in llv_tags.load().error
    default = write(tmp_path / "LabLogViewerData" / "state" / "tags.json")
    assert llv_tags.find_tags_file() == default
    moved = write(tmp_path / "Elsewhere" / "state" / "tags.json")     # 使用者把資料夾搬到別處：看指標檔
    llv_tags._pointer().parent.mkdir(parents=True, exist_ok=True)
    llv_tags._pointer().write_text(json.dumps({"path": str(tmp_path / "Elsewhere")}), encoding="utf-8")
    assert llv_tags.find_tags_file() == moved
    before = {p: p.read_bytes() for p in (default, moved)}
    llv_tags.load()
    assert all(p.read_bytes() == b for p, b in before.items())            # 只讀


@pytest.fixture
def dlg_factory(tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    made = []

    def make(selected, tags_file=None):
        from labcontrol.apps.qt.platform_ui import TagPickerDialog

        if tags_file is None:
            monkeypatch.setenv("LABCONTROL_LLV_TAGS", str(tmp_path / "none.json"))
        else:
            monkeypatch.setenv("LABCONTROL_LLV_TAGS", str(tags_file))
        d = TagPickerDialog(selected)
        made.append(d)
        return d

    yield make
    for d in made:
        d.deleteLater()


def _items(d, name):
    from PyQt6.QtCore import Qt

    return [it for it in d.tree.findItems(name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive, 0)
            if it.data(0, Qt.ItemDataRole.UserRole)]


@needs_qt
def test_dialog_viewer_section_and_single_select(dlg_factory, tmp_path):
    from PyQt6 import QtWidgets
    from PyQt6.QtCore import Qt

    d = dlg_factory(["LRCPAEP", "LR", "sample-A"], write(tmp_path / "t.json"))
    top = d.tree.topLevelItem(0)
    assert top.text(0) == "📘 讀檔程式的標籤（這台電腦）"
    assert [top.child(i).text(0) for i in range(top.childCount())] == \
        ["Project（單選）", "Level（單選）", "Board Design", "Data Analysis", "Other"]
    assert _items(d, "LRCPAEP")[0].checkState(0) == Qt.CheckState.Checked
    assert _items(d, "sample-A")                                          # 手打的照樣保留在「這次方案」
    assert not any(d.tree.topLevelItem(i).text(0) == "（這次方案）" and
                   any(d.tree.topLevelItem(i).child(j).text(0) == "LR" for j in range(d.tree.topLevelItem(i).childCount()))
                   for i in range(d.tree.topLevelItemCount()))             # 清單裡有的不重複列在「這次方案」
    _items(d, "BIC")[0].setCheckState(0, Qt.CheckState.Checked)           # Project 單選：換成 BIC
    assert "BIC" in d.selected and "LRCPAEP" not in d.selected
    assert _items(d, "LRCPAEP")[0].checkState(0) == Qt.CheckState.Unchecked
    _items(d, "Flux")[0].setCheckState(0, Qt.CheckState.Checked)          # 其他分類多選
    _items(d, "Mirror")[0].setCheckState(0, Qt.CheckState.Checked)
    assert {"Flux", "Mirror", "BIC", "LR", "sample-A"} <= set(d.selected)
    bb = d.findChild(QtWidgets.QDialogButtonBox)
    assert {b.text() for b in bb.buttons()} == {"確定", "取消"}
    assert "只讀" in d.viewer_src.text()
    d.filter.setText("mirr")
    assert not _items(d, "Mirror")[0].isHidden() and _items(d, "Flux")[0].isHidden()


@needs_qt
def test_dialog_without_viewer(dlg_factory):
    d = dlg_factory(["LRCPAEP"])
    top = d.tree.topLevelItem(0)
    assert top.text(0) == "📘 讀檔程式的標籤" and "找不到" in top.child(0).text(0)
    assert _items(d, "LRCPAEP")                                           # 標籤照樣在「這次方案」可以勾
    assert "找不到" in d.viewer_src.text()
