"""1.0.36：📖 說明視窗（設定 ▾ → 📖 說明… / F1），每章可以一鍵複製成 Markdown。全部離線。"""
from __future__ import annotations

import re

import pytest

from tests.test_workbench import win  # noqa: F401  （主視窗 fixture）


def test_help_files_are_complete():
    from labcontrol.apps.qt.help_dialog import HELP_DIR, chapters

    items = chapters()
    assert len(items) == 16
    names = [n for n, _, _ in items]
    assert names == sorted(names) and all(re.match(r"\d\d_", n) for n in names)
    for name, title, text in items:
        assert text.startswith("# ") and title, name
        assert len(text) > 800, f"{name} 太短"
        assert "TODO" not in text and "待補" not in text, name
    # 會打包：pyproject 的 package-data 與 PyInstaller 的 add-data 都有 help/
    root = HELP_DIR.parents[1]
    assert '"help/*.md"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert '"labcontrol" / "help"' in (root / "packaging" / "build_app.py").read_text(encoding="utf-8")


def test_help_names_buttons_that_exist():
    """說明裡寫的幾個關鍵按鈕名稱跟程式一致（改按鈕名稱時提醒改說明）。"""
    from pathlib import Path

    from labcontrol.apps.qt.help_dialog import chapters

    allmd = "\n".join(t for _, _, t in chapters())
    src = "\n".join(p.read_text(encoding="utf-8") for p in Path("labcontrol/apps/qt").rglob("*.py"))
    for label in ("⏹ 結束量測", "⏸ 暫停循環", "🔁 循環量測", "✅ 記錄並下一點", "保留此點所有暫存",
                  "👀 檢視 / 挑選保留數據", "進階：多組合匯出", "依勾選產生組合", "每點選最佳（⭐ > 全達標 > 最深）",
                  "📡 即時數據", "🖧 儀器伺服器", "🔁 量測電腦對應", "🏷 標籤與論文", "📱 手機控制",
                  "🎓 新手教學", "τ 衰減擬合", "編輯波形…", "⌖ 最低點置中", "範圍改回自動", "累積積分"):
        assert label in allmd, f"說明沒寫到 {label}"
        assert label in src, f"程式裡已經沒有 {label}"


def test_help_window_and_copy(win):  # noqa: F811
    from PyQt6 import QtWidgets

    from labcontrol import __version__

    app = QtWidgets.QApplication.instance()
    win.open_help()
    app.processEvents()
    h = win._help
    assert h.isVisible() and h.toc.count() == 16
    assert "快速開始" in h.view.toPlainText()
    # 表格有框線
    from PyQt6 import QtGui
    tables = [f for f in h.view.document().rootFrame().childFrames() if isinstance(f, QtGui.QTextTable)]
    assert tables and all(t.format().border() == 1 for t in tables)

    # 複製這一章：開頭有給 AI 的說明＋版本，內文是 Markdown 原文
    h.toc.setCurrentRow(5)
    h.b_copy.click()
    clip = app.clipboard().text()
    assert clip.startswith("> 以下是 Lab Control " + __version__)
    assert "# 量測監控" in clip and "| 按鈕 | 作用 |" in clip and "# 快速開始" not in clip
    assert "已複製「量測監控」" in h.status.text()

    # 複製全部：16 章都在、用 --- 分開
    h.b_all.click()
    clip = app.clipboard().text()
    assert clip.count("\n---\n") >= 15 and "# 快速開始" in clip and "新功能" in clip

    # 搜尋：只留下有這個字的章節
    h.search.setText("Polar 距離")
    app.processEvents()
    visible = [h.toc.item(i).text() for i in range(h.toc.count()) if not h.toc.item(i).isHidden()]
    assert visible and all(("條件" in v) or ("新功能" in v) or ("疑難" in v) for v in visible), visible
    assert "符合" in h.hits.text()
    h.search.clear()
    app.processEvents()
    assert all(not h.toc.item(i).isHidden() for i in range(h.toc.count()))

    # 再開一次：同一個視窗
    win.open_help()
    assert win._help is h
    h.close()


def test_help_in_settings_menu(win):  # noqa: F811
    from PyQt6 import QtWidgets

    btn = next(b for b in win.findChildren(QtWidgets.QToolButton) if b.text() == "設定 ▾")
    texts = [a.text() for a in btn.menu().actions()]
    assert texts[0].startswith("📖 說明…") and "F1" in texts[0]
