"""登入：論文庫帳號（跟 Hub 網頁一樣）。登入 Hub 之後用同一組帳密登入論文庫，內嵌的論文庫就不用再登入。"""
from __future__ import annotations

from typing import Any, Dict, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout, QWidget)

from ..channels import ChannelManager
from ..hub import HubClient, HubError, paperlib_login
from .bg import run_bg


def do_login(base: str, username: str, password: str, code: str = "") -> Dict[str, Any]:
    """Hub 登入（必要），再試著登入論文庫（失敗不影響）。"""
    cl = HubClient(base)
    r = cl.login(username, password, code)
    me = cl.me()
    pl_url = str(me.get("paperlib_url") or r.get("paperlib_url") or "")
    sessions: Dict[str, str] = {}
    pl_error = ""
    if pl_url:
        try:
            sessions[pl_url] = paperlib_login(pl_url, username, password, code)
        except HubError as e:
            pl_error = str(e)
    return {"token": r["token"], "user": me.get("user") or r.get("user") or {}, "modules": me.get("modules") or [],
            "paperlib_url": pl_url, "paperlib": sessions, "paperlib_error": pl_error, "hub": me.get("hub", "")}


class LoginDialog(QDialog):
    def __init__(self, cm: ChannelManager, username: str = "", remember: bool = True, parent: QWidget = None,
                 message: str = "") -> None:
        super().__init__(parent)
        self.cm = cm
        self.result_data: Optional[Dict[str, Any]] = None
        self.setWindowTitle("登入量子工程平台")
        self.setMinimumWidth(380)
        v = QVBoxLayout(self)
        head = QLabel("<b style='font-size:15px'>量子工程平台</b><br>"
                      "<span style='color:#59636e'>用論文庫的帳號登入</span>")
        v.addWidget(head)
        if message:
            m = QLabel(message)
            m.setWordWrap(True)
            m.setStyleSheet("color:#c92a2a")
            v.addWidget(m)
        f = QFormLayout()
        self.user = QLineEdit(username)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.code = QLineEdit()
        self.code.setPlaceholderText("6 位數驗證碼")
        self.code_label = QLabel("驗證碼")
        f.addRow("帳號", self.user)
        f.addRow("密碼", self.pw)
        f.addRow(self.code_label, self.code)
        self.code.hide()
        self.code_label.hide()
        v.addLayout(f)
        self.remember = QCheckBox("記住登入（30 天內不用再登入）")
        self.remember.setChecked(remember)
        v.addWidget(self.remember)
        row = QHBoxLayout()
        self.net = QLabel("偵測連線中…")
        self.net.setWordWrap(True)
        self.net.setStyleSheet("color:#59636e")
        row.addWidget(self.net, 1)
        self.b_retry = QPushButton("重新偵測")
        self.b_retry.clicked.connect(self.detect)
        row.addWidget(self.b_retry)
        v.addLayout(row)
        self.err = QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet("color:#c92a2a")
        v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("登入")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        bb.accepted.connect(self.submit)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        (self.pw if username else self.user).setFocus()
        if cm.current:
            self._show_net()
        else:
            self.detect()

    def _show_net(self) -> None:
        if self.cm.current:
            self.net.setText(f"連線：{self.cm.name()}　<span style='color:#868e96'>{self.cm.describe()}</span>")
            self.net.setTextFormat(Qt.TextFormat.RichText)
        else:
            self.net.setTextFormat(Qt.TextFormat.PlainText)
            self.net.setText("連不到 Hub：\n" + self.cm.describe(detail=True) + "\n在實驗室外請先開 Tailscale VPN。")
            self.net.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def detect(self) -> None:
        self.net.setText("偵測連線中…")
        self.b_retry.setEnabled(False)

        def done(_r, _e) -> None:
            self.b_retry.setEnabled(True)
            self._show_net()
        run_bg(self.cm.start, done)

    def submit(self) -> None:
        if not self.cm.current:
            self.err.setText("還沒連上 Hub")
            return
        u, p, c = self.user.text().strip(), self.pw.text(), self.code.text().strip()
        if not u or not p:
            self.err.setText("請輸入帳號與密碼")
            return
        self.ok.setEnabled(False)
        self.err.setText("登入中…")
        base = self.cm.base

        def done(r, e) -> None:
            self.ok.setEnabled(True)
            if e is not None:
                if isinstance(e, HubError) and str(e) == "need_2fa":
                    self.code.show()
                    self.code_label.show()
                    self.code.setFocus()
                    self.err.setText("這個帳號有兩步驟驗證：請輸入驗證碼")
                else:
                    self.err.setText(str(e) if isinstance(e, HubError) else f"登入失敗：{e}")
                return
            self.result_data = r
            self.accept()
        run_bg(lambda: do_login(base, u, p, c), done)
