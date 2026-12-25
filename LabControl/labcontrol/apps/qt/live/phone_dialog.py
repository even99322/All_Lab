"""「📱 手機控制」（1.0.36）：這台電腦開網頁面板，顯示內網網址的 QR code，手機掃了直接連。

  * 只列這台電腦儀器伺服器裡已連線的電源（不掃描 USB）。
  * 操作都經過 LabControl（同一份儀器連線）：量測中被用到的電源，手機只能看、不能改。
  * 網址帶隨機碼（每次打開開關都換一組）；沒有碼 → 403。關掉開關 = 停止網頁。
  * 只給內網網址（外網 / VPN 不做 QR code）。
  * 1.0.41：手機上可以 ON / OFF（使用者 2026-12-13），每次都先跳確認（避免誤觸）；跟電腦上的 ⏻ 同一套、同一份記憶。
  * 1.0.41：標題寫這台是哪台量測電腦；每個 QR code 標網路（Wi-Fi / 有線），建議的排第一個。
"""
from __future__ import annotations

from typing import Any, List, Optional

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


def _iface_label(name: str) -> str:
    """網路介面名稱 → 給人看的名稱（Wi-Fi / 有線網路；看不出來就照原名）。"""
    low = (name or "").lower()
    if not low:
        return ""
    if "wi-fi" in low or "wifi" in low or "wlan" in low or "無線" in name or "airport" in low:
        return f"Wi-Fi（{name}）" if name.lower() not in ("wi-fi", "wifi") else "Wi-Fi"
    if "ethernet" in low or "乙太" in name or "以太" in name or low.startswith(("eth", "enp", "eno")) \
            or "lan" in low or "thunderbolt" in low or "usb" in low:
        return f"有線網路（{name}）"
    return name


class PhoneDialog(QtWidgets.QDialog):
    """QR code ＋ 網址；每個內網 IP 一組。

    1.0.41：標題寫這台是哪一台量測電腦（LAB-1 / LAB-2…）；每個 QR code 上面寫它是哪個網路（Wi-Fi / 有線…），
    系統對外連線用的那個標「建議掃這個」並排第一個。（同一台電腦有兩個 QR code = 兩個網路介面，不是兩台電腦。）"""

    def __init__(self, srv, ips: List[Any], devices: List[str], parent=None, node: str = "") -> None:
        super().__init__(parent)
        self.setObjectName("phoneDialog")
        node = node or ""
        self.setWindowTitle("📱 手機控制" + (f" — {node}" if node else ""))
        v = QtWidgets.QVBoxLayout(self)
        v.setSpacing(10)
        who = QtWidgets.QLabel(f"這台電腦：{node}" if node else
                               "這台電腦：（還沒設定量測電腦名稱）")
        who.setObjectName("phoneNode")
        who.setProperty("role", "h1")
        v.addWidget(who)
        if not node:
            hint = QtWidgets.QLabel("可以在「設定 ▾ → 🔁 量測電腦對應…」選「這台電腦是：」，這裡就會顯示 LAB-1 / LAB-2。")
            hint.setProperty("role", "muted")
            hint.setWordWrap(True)
            v.addWidget(hint)
        items = [d if isinstance(d, dict) else {"ip": str(d), "name": "", "recommended": False} for d in (ips or [])]
        head = QtWidgets.QLabel(
            f"用手機掃 QR code，控制的是 {node or '這台電腦'} 的電源（手機要連實驗室的網路）"
            + ("<br>下面每個 QR code 是這台電腦的一個網路，掃「建議」那個；連不上再掃另一個。" if len(items) > 1 else ""))
        head.setProperty("role", "h2")
        head.setWordWrap(True)
        v.addWidget(head)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(18)
        self.urls = []
        self.labels = []
        for d in items or [{"ip": "127.0.0.1", "name": "", "recommended": False}]:
            url = srv.url(d["ip"])
            self.urls.append(url)
            col = QtWidgets.QVBoxLayout()
            net = _iface_label(d.get("name", "")) or "網路"
            title = (f"⭐ 建議掃這個：{net}" if d.get("recommended") else net) + f"\n{node + ' · ' if node else ''}{d['ip']}"
            self.labels.append(title)
            lab = QtWidgets.QLabel(title)
            lab.setObjectName("qrTitle")
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            f = lab.font()
            f.setBold(True)
            f.setPointSizeF(f.pointSizeF() * 1.15)
            lab.setFont(f)
            col.addWidget(lab)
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
        if not items:
            warn = QtWidgets.QLabel("⚠️ 找不到這台電腦的內網 IP（沒有接實驗室網路？），上面是本機網址。")
            warn.setWordWrap(True)
            v.addWidget(warn)
        info = QtWidgets.QLabel(
            "手機上可以控制：" + ("、".join(devices) if devices else "（目前沒有已連線的電源）") + "<br>"
            "• 只列打開這個開關時，這台電腦儀器伺服器裡已連線的電源；之後才連線的，關掉開關再打開才會出現<br>"
            "• 量測中被用到的電源只能看、不能改<br>"
            "• 手機上的 ON / OFF 會先跳確認：OFF = 記住目前值、斜坡降到 0 再關輸出；ON = 開輸出、升回上次的值<br>"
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
    from ....core.nodes import display_name
    from ...web.server import lan_interfaces

    srv = server()
    if srv is None:
        return None
    d = PhoneDialog(srv, lan_interfaces(), device_names(station), parent, node=display_name())
    d.show()
    return d
