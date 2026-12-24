"""1.0.36：📖 說明視窗（「設定 ▾ → 📖 說明…」或 F1）。

內容是 ``labcontrol/help/*.md``（一章一個 Markdown 檔，檔名排序 = 章節順序，第一行 ``# 標題`` = 章名）。
改說明只要改文字檔，不用改程式。

    左：搜尋框（搜全部章節的內文）＋章節清單      右：排版過的內容
    下：「📋 複製這一章（Markdown）」「📋 複製全部（Markdown）」→ 剪貼簿，開頭加一段說明，貼給自己的 AI 問問題。
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from PyQt6 import QtCore, QtGui, QtWidgets

from . import theme
from .tour import TITLES

HELP_DIR = Path(__file__).resolve().parents[2] / "help"


def chapters(folder: Path = HELP_DIR) -> List[Tuple[str, str, str]]:
    """[(檔名, 章名, Markdown 內文)]，照檔名排序。"""
    out = []
    for p in sorted(folder.glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), p.stem)
        out.append((p.name, title, text))
    return out


def ai_preface(version: str, scope: str) -> str:
    """複製到剪貼簿時加在最前面：讓 AI 知道這是什麼。"""
    return (f"> 以下是 Lab Control {version} 的使用說明（{scope}，Markdown 格式）。\n"
            "> Lab Control 是 CCU QEL 實驗室的量測程式：控制電磁鐵電流（Yokogawa 電源）與 VNA（R&S ZNA），"
            "用流程圖排量測，存成 xarray .nc 檔，搭配讀檔程式 LabLogViewer。介面是中文。\n"
            "> 請根據這份說明回答我接下來的問題；說明裡沒寫到的請直接說不確定，不要猜按鈕名稱。\n\n")


def copy_text(version: str, items: List[Tuple[str, str, str]], scope: str) -> str:
    body = "\n\n---\n\n".join(text.strip() for _, _, text in items)
    return ai_preface(version, scope) + body + "\n"


class HelpWindow(QtWidgets.QWidget):
    """說明視窗（不擋主視窗，可以邊看邊操作）。"""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None, version: str = "") -> None:
        super().__init__(parent, QtCore.Qt.WindowType.Window)
        self.setObjectName("helpWindow")
        self.setWindowTitle("Lab Control 說明")
        self.version = version
        self.items = chapters()

        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("helpSearch")
        self.search.setPlaceholderText("🔍 搜尋全部章節…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._find_next)
        self.toc = QtWidgets.QListWidget()
        self.toc.setObjectName("helpToc")
        for i, (_, title, _) in enumerate(self.items):
            it = QtWidgets.QListWidgetItem(f"{i + 1}. {title}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, i)
            self.toc.addItem(it)
        self.toc.currentItemChanged.connect(lambda cur, _prev: self._show(cur))
        self.hits = QtWidgets.QLabel("")
        self.hits.setObjectName("helpHits")
        self.b_tour = QtWidgets.QPushButton("🎓 在畫面上一步一步教")
        self.b_tour.setObjectName("helpTour")
        self.b_tour.setToolTip("新手教學：主視窗變暗，一次標出一個地方說明；不會改任何儀器設定")
        tours = QtWidgets.QMenu(self.b_tour)
        for key, title in TITLES.items():
            tours.addAction(title, lambda key=key: self._start_tour(key))
        self.b_tour.setMenu(tours)
        self.b_tour.setVisible(hasattr(parent, "start_tour"))
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.search)
        ll.addWidget(self.toc, 1)
        ll.addWidget(self.hits)
        ll.addWidget(self.b_tour)

        self.view = QtWidgets.QTextBrowser()
        self.view.setObjectName("helpView")
        self.view.setOpenExternalLinks(True)
        f = self.view.font()
        f.setPointSizeF(f.pointSizeF() * 1.08)
        self.view.setFont(f)

        split = QtWidgets.QSplitter()
        split.addWidget(left)
        split.addWidget(self.view)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        left.setMinimumWidth(180)
        split.setSizes([260, 900])

        self.b_copy = QtWidgets.QPushButton("📋 複製這一章（Markdown）")
        self.b_copy.setObjectName("helpCopyChapter")
        self.b_copy.setToolTip("把這一章的 Markdown 原文複製到剪貼簿（開頭加一段說明），貼給自己的 AI 詢問")
        self.b_copy.clicked.connect(self.copy_chapter)
        self.b_all = QtWidgets.QPushButton("📋 複製全部（Markdown）")
        self.b_all.setObjectName("helpCopyAll")
        self.b_all.setToolTip("全部章節的 Markdown 原文，一次複製；適合貼給 AI 當背景資料再問問題")
        self.b_all.clicked.connect(self.copy_all)
        self.status = QtWidgets.QLabel("複製後貼給你自己的 AI（ChatGPT、Claude…），再描述問題。")
        self.status.setObjectName("helpStatus")
        self.status.setWordWrap(True)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.b_copy)
        bottom.addWidget(self.b_all)

        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(split, 1)
        lay.addLayout(bottom)

        QtGui.QShortcut(QtGui.QKeySequence.StandardKey.Find, self, self.search.setFocus)
        QtGui.QShortcut(QtGui.QKeySequence("Esc"), self, self.close)
        theme.on_change(self, lambda w: w._restyle())
        self._fit_screen()
        if self.items:
            self.toc.setCurrentRow(0)
        else:
            self.view.setPlainText(f"找不到說明檔（{HELP_DIR}）。")
            self.b_copy.setEnabled(False)
            self.b_all.setEnabled(False)

    # ---- 版面 ---------------------------------------------------------------------
    def _fit_screen(self) -> None:
        """依螢幕大小開：約螢幕的 70% 寬、80% 高（直式螢幕也放得下）；不鎖大小，可以自己拉。"""
        scr = (self.parent().screen() if self.parent() is not None else None) or QtGui.QGuiApplication.primaryScreen()
        g = scr.availableGeometry() if scr is not None else QtCore.QRect(0, 0, 1400, 900)
        w = max(min(int(g.width() * 0.7), 1300), min(640, g.width()))
        h = max(min(int(g.height() * 0.8), 1000), min(480, g.height()))
        self.resize(w, h)
        self.move(g.x() + (g.width() - w) // 2, g.y() + (g.height() - h) // 2)

    def _restyle(self) -> None:
        self._show(self.toc.currentItem())

    def _start_tour(self, which: str) -> None:
        self.hide()
        self.parent().start_tour(which)

    # ---- 內容 ---------------------------------------------------------------------
    def current_index(self) -> int:
        it = self.toc.currentItem()
        return int(it.data(QtCore.Qt.ItemDataRole.UserRole)) if it is not None else 0

    def _show(self, it: Optional[QtWidgets.QListWidgetItem]) -> None:
        if it is None or not self.items:
            return
        _, _, text = self.items[int(it.data(QtCore.Qt.ItemDataRole.UserRole))]
        self.view.setMarkdown(text)
        self._style_tables()
        self.view.verticalScrollBar().setValue(0)
        q = self.search.text().strip()
        if q:
            self.view.find(q)

    def _style_tables(self) -> None:
        """Markdown 的表格預設沒有框線：加上細框線與內距，比較好讀。"""
        doc = self.view.document()
        border = QtGui.QBrush(theme.qc("border"))
        head_bg = theme.qc("wrap")
        for frame in doc.rootFrame().childFrames():
            if isinstance(frame, QtGui.QTextTable):
                fmt = frame.format()
                fmt.setBorder(1)
                fmt.setBorderBrush(border)
                fmt.setBorderStyle(QtGui.QTextFrameFormat.BorderStyle.BorderStyle_Solid)
                fmt.setBorderCollapse(True)
                fmt.setCellPadding(5)
                fmt.setCellSpacing(0)
                frame.setFormat(fmt)
                for row in range(frame.rows()):
                    for col in range(frame.columns()):
                        cell = frame.cellAt(row, col)
                        cf = cell.format()
                        cf.setVerticalAlignment(QtGui.QTextCharFormat.VerticalAlignment.AlignMiddle)
                        if row == 0:                      # 表頭底色
                            cf.setBackground(head_bg)
                        cell.setFormat(cf)
        # 程式碼區塊（```）：等寬字＋淡底色，跟內文分開
        mono = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        cur = QtGui.QTextCursor(doc)
        block = doc.begin()
        while block.isValid():
            if block.blockFormat().hasProperty(QtGui.QTextFormat.Property.BlockCodeFence):
                cur.setPosition(block.position())
                bf = block.blockFormat()
                bf.setBackground(head_bg)
                bf.setLeftMargin(8)
                cur.setBlockFormat(bf)
                cur.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock, QtGui.QTextCursor.MoveMode.KeepAnchor)
                chf = QtGui.QTextCharFormat()
                chf.setFont(mono)
                cur.mergeCharFormat(chf)
            block = block.next()

    # ---- 搜尋 ---------------------------------------------------------------------
    def _filter(self, q: str) -> None:
        q = q.strip().lower()
        shown = 0
        first = None
        for row in range(self.toc.count()):
            it = self.toc.item(row)
            _, title, text = self.items[int(it.data(QtCore.Qt.ItemDataRole.UserRole))]
            ok = not q or q in title.lower() or q in text.lower()
            it.setHidden(not ok)
            if ok:
                shown += 1
                first = first or it
        self.hits.setText(f"{shown} 章符合" if q else "")
        cur = self.toc.currentItem()
        if q and (cur is None or cur.isHidden()) and first is not None:
            self.toc.setCurrentItem(first)
        elif cur is not None:
            self._show(cur)

    def _find_next(self) -> None:
        q = self.search.text().strip()
        if q and not self.view.find(q):                 # 到底了：從頭再找
            self.view.moveCursor(QtGui.QTextCursor.MoveOperation.Start)
            self.view.find(q)

    # ---- 複製 ---------------------------------------------------------------------
    def chapter_markdown(self) -> str:
        i = self.current_index()
        return copy_text(self.version, [self.items[i]], f"其中一章：{self.items[i][1]}")

    def all_markdown(self) -> str:
        return copy_text(self.version, self.items, f"全部 {len(self.items)} 章")

    def copy_chapter(self) -> None:
        self._to_clipboard(self.chapter_markdown(), f"已複製「{self.items[self.current_index()][1]}」")

    def copy_all(self) -> None:
        self._to_clipboard(self.all_markdown(), f"已複製全部 {len(self.items)} 章")

    def _to_clipboard(self, text: str, what: str) -> None:
        QtWidgets.QApplication.clipboard().setText(text)
        self.status.setText(f"✅ {what}（{len(text):,} 字），貼到你的 AI 對話框，再寫下你的問題。")
