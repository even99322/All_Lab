"""「📱 手機控制」（1.0.36）：這台電腦開網頁面板，顯示內網網址的 QR code，手機掃了直接連。

  * 只列這台電腦儀器伺服器裡已連線的電源（不掃描 USB）。
  * 操作都經過 LabControl（同一份儀器連線）：量測中被用到的電源，手機只能看、不能改。
  * 網址帶隨機碼（每次打開開關都換一組）；沒有碼 → 403。關掉開關 = 停止網頁。
  * 只給內網網址（外網 / VPN 不做 QR code）。
  * 手機上不能開 / 關輸出（使用者 2026-12-07：容易按錯、危險）——網頁只顯示 ON / OFF 與上次關閉前的值。
"""
from __future__ import annotations

from typing import List, Optional

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from ....settings import setting

_SERVER = None          # 全程式一個（即時數據換視窗、重建面板都共用）


def server():
    return _SERVER


def start(station):
    """開網頁；埠被佔用 → OSError（訊息說明）。"""
    global _SERVER
    from ...web.server import PanelServer

    if _SERVER is not None and _SERVER.running:
        return _SERVER
    port = int(setting("web.port", 5000))
    try:
        _SERVER = PanelServer(station, host=str(setting("web.host", "0.0.0.0")), port=port).start()
    except OSError as e:
        _SERVER = None
        raise OSError(f"埠 {port} 已被其他程式使用（例如舊的 web_yoko.py 還開著）：{e}") from e
    station.bus.log(f"📱 手機控制：網頁已開啟（埠 {_SERVER.port}）")
    return _SERVER


def stop(station=None) -> None:
    global _SERVER
    if _SERVER is not None:
        _SERVER.stop()
        _SERVER = None
        if station is not None:
            station.bus.log("📱 手機控制：網頁已關閉")


def qr_pixmap(text: str, px: int = 240) -> QtGui.QPixmap:
    from ....core.qr import encode

    m = encode(text)
    n = len(m)
    border = 4
    cell = max(1, px // (n + 2 * border))
    size = cell * (n + 2 * border)
    img = QtGui.QImage(size, size, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor("black"))
    for y in range(n):
        for x in range(n):
            if m[y][x]:
                p.drawRect((x + border) * cell, (y + border) * cell, cell, cell)
    p.end()
    return QtGui.QPixmap.fromImage(img)


class PhoneDialog(QtWidgets.QDialog):
    """QR code ＋ 網址；每個內網 IP 一組。"""

    def __init__(self, srv, ips: List[str], devices: List[str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("phoneDialog")
        self.setWindowTitle("📱 手機控制")
        v = QtWidgets.QVBoxLayout(self)
        v.setSpacing(10)
        head = QtWidgets.QLabel("用手機掃 QR code（手機要連實驗室的網路）")
        head.setProperty("role", "h2")
        v.addWidget(head)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(18)
        self.urls = []
        for ip in ips or ["127.0.0.1"]:
            url = srv.url(ip)
            self.urls.append(url)
            col = QtWidgets.QVBoxLayout()
            pic = QtWidgets.QLabel()
            pic.setObjectName("qrImage")
            pic.setPixmap(qr_pixmap(url))
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(pic)
            t = QtWidgets.QLabel(url)
            t.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setStyleSheet("font-family: Menlo, Consolas, monospace;")
            col.addWidget(t)
            b = QtWidgets.QPushButton("複製網址")
            b.clicked.connect(lambda _c=False, u=url: QtWidgets.QApplication.clipboard().setText(u))
            col.addWidget(b, 0, Qt.AlignmentFlag.AlignCenter)
            row.addLayout(col)
        v.addLayout(row)
        if not ips:
            warn = QtWidgets.QLabel("⚠️ 找不到這台電腦的內網 IP（沒有接實驗室網路？），上面是本機網址。")
            warn.setWordWrap(True)
            v.addWidget(warn)
        info = QtWidgets.QLabel(
            "手機上可以控制：" + ("、".join(devices) if devices else "（目前沒有已連線的電源）") + "<br>"
            "• 只列這台電腦儀器伺服器裡已連線的電源；量測中被用到的只能看、不能改<br>"
            "• 手機上不能開 / 關輸出（避免誤觸）；開關請在電腦上的 ⏻ 按鈕<br>"
            "• 網址裡有一組隨機碼，沒有這組碼不能控制；每次打開開關都換一組<br>"
            "• 關掉「📱 手機控制」開關就停止網頁")
        info.setProperty("role", "muted")
        info.setWordWrap(True)
        v.addWidget(info)
        bb = QtWidgets.QDialogButtonBox()
        bb.addButton("關閉視窗（網頁繼續開著）", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        bb.accepted.connect(self.accept)
        v.addWidget(bb)


def device_names(station) -> List[str]:
    from ....core.capabilities import Source

    out = []
    for n, inst in station.instruments.items():
        if not inst.connected or inst.options.get("sources"):
            continue
        if isinstance(inst, Source) or any(isinstance(c, Source) for c in getattr(inst, "channels", {}).values()):
            out.append(n)
    return out


def show(station, parent=None) -> Optional[PhoneDialog]:
    from ...web.server import lan_ips

    srv = server()
    if srv is None:
        return None
    d = PhoneDialog(srv, lan_ips(), device_names(station), parent)
    d.show()
    return d
