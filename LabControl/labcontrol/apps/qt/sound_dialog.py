"""1.0.41：🔔 提示音管理（設定 ▾ → 🔔 提示音…）：匯入自己的 WAV、試聽、改名、刪除。

匯入的音檔複製到 LAB/sounds/；條件觸發的提示音選單會一起列出（🎵 開頭）。內建的只能試聽。
"""
from __future__ import annotations

from typing import Optional

from PyQt6 import QtCore, QtWidgets

from . import sound


class SoundManager(QtWidgets.QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("soundManager")
        self.setWindowTitle("🔔 提示音")
        lay = QtWidgets.QVBoxLayout(self)
        hint = QtWidgets.QLabel(
            "條件觸發用的提示音。可以匯入自己的 <b>WAV</b> 音檔（會複製到 LAB/sounds/，原檔刪掉也還在）；"
            "匯入的音檔可以改名、刪除，內建的只能試聽。")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("soundList")
        self.list.currentItemChanged.connect(lambda *_: self._sync())
        self.list.itemDoubleClicked.connect(lambda *_: self._try())
        lay.addWidget(self.list, 1)
        row = QtWidgets.QHBoxLayout()
        self.repeat = QtWidgets.QSpinBox()
        self.repeat.setRange(1, 20)
        self.repeat.setValue(1)
        self.repeat.setSuffix(" 次")
        self.b_try = QtWidgets.QPushButton("▶ 試聽")
        self.b_import = QtWidgets.QPushButton("📂 匯入…")
        self.b_rename = QtWidgets.QPushButton("✏️ 改名…")
        self.b_delete = QtWidgets.QPushButton("🗑 刪除")
        self.b_folder = QtWidgets.QPushButton("📁 打開資料夾")
        for b, name, fn in ((self.b_try, "soundTry", self._try), (self.b_import, "soundImport", self._import),
                            (self.b_rename, "soundRename", self._rename), (self.b_delete, "soundDelete", self._delete),
                            (self.b_folder, "soundFolder", self._folder)):
            b.setObjectName(name)
            b.clicked.connect(fn)
        for w in (self.repeat, self.b_try, self.b_import, self.b_rename, self.b_delete, self.b_folder):
            row.addWidget(w)
        row.addStretch()
        close = QtWidgets.QPushButton("關閉")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.resize(620, 460)
        self.refresh()

    # ---- 清單 ----------------------------------------------------------------------------
    def refresh(self, select: Optional[str] = None) -> None:
        cur = select or self.current()
        self.list.clear()
        for k, t in sound.all_sounds():
            it = QtWidgets.QListWidgetItem(t if sound.is_user(k) else f"{t}　（內建）")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, k)
            self.list.addItem(it)
            if k == cur:
                self.list.setCurrentItem(it)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self._sync()

    def current(self) -> str:
        it = self.list.currentItem()
        return str(it.data(QtCore.Qt.ItemDataRole.UserRole)) if it is not None else ""

    def _sync(self) -> None:
        user = sound.is_user(self.current())
        self.b_rename.setEnabled(user)
        self.b_delete.setEnabled(user)
        self.b_try.setEnabled(bool(self.current()))

    # ---- 動作 ----------------------------------------------------------------------------
    def _try(self) -> None:
        if self.current():
            sound.play(self.current(), self.repeat.value())

    def _import(self) -> None:
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "匯入提示音（WAV）", "", "WAV 音檔 (*.wav *.WAV)")
        last, errors = None, []
        for p in paths:
            try:
                last = sound.import_sound(p)
            except (sound.SoundImportError, OSError) as e:
                errors.append(f"{p}：{e}")
        if errors:
            QtWidgets.QMessageBox.warning(self, "匯入提示音", "\n".join(errors))
        if last:
            self.refresh(select=last)

    def _rename(self) -> None:
        st = self.current()
        if not sound.is_user(st):
            return
        name, ok = QtWidgets.QInputDialog.getText(self, "改名", "新的名稱：", text=sound.user_label(st))
        if not ok or not name.strip():
            return
        try:
            new = sound.rename_sound(st, name.strip())
        except (sound.SoundImportError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "改名", str(e))
            return
        if new != st:
            QtWidgets.QMessageBox.information(
                self, "改名", "已改名。已經存好的條件如果用到舊名稱，要在「條件…」重新選一次（不然會改用系統提示音）。")
        self.refresh(select=new)

    def _delete(self) -> None:
        st = self.current()
        if not sound.is_user(st):
            return
        if QtWidgets.QMessageBox.question(
                self, "刪除提示音", f"刪掉匯入的音檔「{sound.user_label(st)}」？\n（從 LAB/sounds/ 刪除，刪了就沒了；"
                "用到它的條件會改用系統提示音）") != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            sound.delete_sound(st)
        except (sound.SoundImportError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "刪除提示音", str(e))
            return
        self.refresh()

    def _folder(self) -> None:
        from ...paths import open_folder

        d = sound.user_dir()
        d.mkdir(parents=True, exist_ok=True)
        open_folder(d)
