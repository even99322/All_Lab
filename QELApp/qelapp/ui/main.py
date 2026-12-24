"""主視窗：左側選單＋內嵌的 Hub / 論文庫網頁＋狀態列（通道、使用者、更新）＋系統匣（量測結束通知）。"""
from __future__ import annotations

import os
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QActionGroup, QColor, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                             QMessageBox, QProgressBar, QPushButton, QSizePolicy, QStackedWidget, QSystemTrayIcon,
                             QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from .. import update as upd
from ..channels import Change, ChannelManager
from ..config import Settings
from ..hub import HubClient, HubError
from ..pages import PAPERLIB, Section, by_key, section_for_path, visible
from ..secret import LoginStore
from ..watch import MeasureWatcher
from . import icons, theme
from .bg import run_bg
from .login import LoginDialog
from .web import HUB_COOKIE, PL_COOKIE, View, hook_downloads, host_matcher, make_profile, set_cookie

ASSETS = Path(__file__).resolve().parent.parent / "assets"
CHECK_MS = 10_000          # 通道檢查
MEASURE_MS = 8_000         # 量測摘要
UPDATE_MS = 60 * 60_000    # 更新檢查


def app_icon() -> QIcon:
    ic = QIcon(str(ASSETS / "icon.png"))
    ic.addFile(str(ASSETS / "icon-32.png"), QSize(32, 32))
    return ic


class SettingsDialog(QDialog):
    def __init__(self, s: Settings, parent: QWidget = None, monitor_text: str = "") -> None:
        super().__init__(parent)
        self.s = s
        self.setWindowTitle("設定")
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.urls: List[QLineEdit] = []
        for c in s["channels"]:
            e = QLineEdit(c["url"])
            e.setPlaceholderText("http://主機:8765")
            self.urls.append(e)
            f.addRow(f"{c['name']} 位址", e)
        self.prefer = QComboBox()
        self.prefer.addItem("自動（實驗室內網優先，連不到走 VPN）", "auto")
        for c in s["channels"]:
            self.prefer.addItem(f"只用 {c['name']}", c["key"])
        self.prefer.setCurrentIndex(max(0, self.prefer.findData(s["prefer"])))
        f.addRow("通道", self.prefer)
        v.addLayout(f)
        self.notify = QCheckBox("跳通知（量測結束、模擬結束…；要收哪些在左側「通知」頁選）")
        self.notify.setChecked(bool(s["notify_measure"]))
        self.tray = QCheckBox("關閉視窗時縮到系統匣（繼續收通知）")
        self.tray.setChecked(bool(s["close_to_tray"]))
        self.soft = QCheckBox("網頁不用顯示卡加速（舊電腦網頁黑畫面時勾；重開程式後生效）")
        self.soft.setChecked(bool(s["software_render"]))
        for w in (self.notify, self.tray, self.soft):
            v.addWidget(w)
        if monitor_text:                                  # 0.3.0：背景監控（網路、HFSS）的狀態
            mon = QLabel(monitor_text)
            mon.setWordWrap(True)
            mon.setObjectName("monitorStatus")
            mon.setStyleSheet("padding:8px;border-radius:6px;background:rgba(127,127,127,0.12)")
            v.addWidget(mon)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def apply(self) -> None:
        chs = []
        for c, e in zip(self.s["channels"], self.urls):
            url = e.text().strip().rstrip("/") or c["url"]
            if "://" not in url:
                url = "http://" + url
            chs.append(dict(c, url=url))
        self.s["channels"] = chs
        self.s["prefer"] = self.prefer.currentData()
        self.s["notify_measure"] = self.notify.isChecked()
        self.s["close_to_tray"] = self.tray.isChecked()
        self.s["software_render"] = self.soft.isChecked()
        self.s.save()


class MainWindow(QMainWindow):
    progressed = pyqtSignal(int)

    def __init__(self, settings: Settings, store: Optional[LoginStore] = None,
                 cm: Optional[ChannelManager] = None, profile_dir: Optional[str] = None) -> None:
        super().__init__()
        self.s = settings
        self.store = store or LoginStore()
        self.cm = cm or ChannelManager(settings["channels"], settings["prefer"], settings["last_channel"])
        self.client = HubClient()
        self.login: Dict[str, Any] = {}           # token、user、modules、paperlib_url、paperlib
        self.paperlib_url = ""
        self.watcher = MeasureWatcher()
        self.update_info: Optional[Dict[str, Any]] = None
        self.views: Dict[str, View] = {}
        self.current_key = ""
        self._quitting = False
        self._tray_told = False
        self._checking = False
        # 0.3.0：背景監控（取代單獨的流量監看）；QELAPP_NO_MONITOR=1 不開（測試用）
        self.netmon = self.hfssmon = self.lmlog = self.printer = self.enroll = None
        if not os.environ.get("QELAPP_NO_MONITOR"):
            from ..monitor import DeviceEnroll, HfssMonitor, LmLogWatcher, NetMonitor
            from ..printer import PrinterBridge

            self.netmon = NetMonitor(self._monitor_hubs)
            self.hfssmon = HfssMonitor(self._monitor_hubs)
            self.enroll = DeviceEnroll(lambda: (self._monitor_hubs(), self.client.token or ""))    # 0.3.12：回報憑證
            self.lmlog = LmLogWatcher(self._monitor_hubs)          # 0.3.5：這台是授權伺服器才會做事
            # 0.3.8：這台是 Hub 設定的 3D 列印機代連電腦才會做事（用登入的帳號）
            self.printer = PrinterBridge(lambda: (self._monitor_hubs(), self.client.token or ""))

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1320, 860)
        import socket

        self.device_name = f"{socket.gethostname()} 桌面版"
        self.profile = make_profile(self, profile_dir, settings["device_id"], self.device_name)
        self.desk_sub: Optional[str] = None       # 0.3.1：Hub 上這台的通知訂閱（Hub 1.0.60 起；舊 Hub → None，改用自己比對量測）
        self.feed_after = -1
        hook_downloads(self.profile, self)
        self.is_ours = host_matcher(self._hosts)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # ---- 左側：品牌、上一頁 / 下一頁、選單、底下的連線 / 使用者 ----
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(220)
        self.side = side
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 14, 0, 8)
        sv.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(16, 0, 12, 0)
        head.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(QSize(30, 30)))
        head.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        b1 = QLabel(APP_NAME)
        b1.setObjectName("brand")
        self.brand_sub = QLabel("桌面版 " + __version__)
        self.brand_sub.setObjectName("brandsub")
        names.addWidget(b1)
        names.addWidget(self.brand_sub)
        head.addLayout(names, 1)
        sv.addLayout(head)
        tool = QWidget()
        tool.setObjectName("tool")
        th = QHBoxLayout(tool)
        th.setContentsMargins(12, 10, 12, 6)
        th.setSpacing(2)
        self.b_back, self.b_fwd, self.b_reload, self.b_ext = (QToolButton(), QToolButton(), QToolButton(), QToolButton())
        for b, tip in ((self.b_back, "上一頁（Alt＋←）"), (self.b_fwd, "下一頁（Alt＋→）"),
                       (self.b_reload, "重新整理（F5）"), (self.b_ext, "用瀏覽器開這一頁")):
            b.setToolTip(tip)
            b.setIconSize(QSize(17, 17))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            th.addWidget(b)
            if b is self.b_reload:
                th.addStretch(1)
        self.b_back.clicked.connect(self.go_back)
        self.b_fwd.clicked.connect(self.go_forward)
        self.b_reload.clicked.connect(self.reload)
        self.b_ext.clicked.connect(lambda: self._view() and QDesktopServices.openUrl(self._view().url()))
        for keys, fn in ((QKeySequence("Alt+Left"), self.go_back), (QKeySequence("Alt+Right"), self.go_forward),
                         (QKeySequence(Qt.Key.Key_F5), self.reload), (QKeySequence("Ctrl+R"), self.reload)):
            QShortcut(keys, self, activated=fn)
        sv.addWidget(tool)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav.itemClicked.connect(self._nav_clicked)
        sv.addWidget(self.nav, 1)
        foot = QFrame()
        foot.setObjectName("foot")
        fv = QVBoxLayout(foot)
        fv.setContentsMargins(10, 8, 10, 0)
        fv.setSpacing(2)
        self.b_update = QPushButton()
        self.b_update.setObjectName("update")
        self.b_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_update.hide()
        self.b_update.clicked.connect(self._update_dialog)
        fv.addWidget(self.b_update)
        self.progress = QProgressBar()
        self.progress.setObjectName("prog")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        self.progressed.connect(self.progress.setValue)
        fv.addWidget(self.progress)
        self.b_chan = QToolButton()
        self.b_chan.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_chan.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_chan.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.b_chan.setIconSize(QSize(10, 10))
        self.chan_menu = QMenu(self)
        self.b_chan.setMenu(self.chan_menu)
        fv.addWidget(self.b_chan)
        self.b_user = QToolButton()
        self.b_user.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_user.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.b_user.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.b_user.setIconSize(QSize(26, 26))
        self.user_menu = QMenu(self)
        self.b_user.setMenu(self.user_menu)
        fv.addWidget(self.b_user)
        self.lbl_hub = QLabel()
        self.lbl_hub.setObjectName("hubver")
        fv.addWidget(self.lbl_hub)
        sv.addWidget(foot)
        lay.addWidget(side)

        # ---- 右側：橫幅（離線、可以換回內網、訊息）＋網頁 ----
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        self.offline, self.offline_text, _ = self._banner("error")
        rv.addWidget(self.offline)
        self.better_bar, self.better_text, self.b_better = self._banner("info", "切換")
        self.b_better.clicked.connect(self._switch_better)
        rv.addWidget(self.better_bar)
        self.toast_bar, self.toast_text, _ = self._banner("info")
        rv.addWidget(self.toast_bar)
        self.t_toast = QTimer(self)
        self.t_toast.setSingleShot(True)
        self.t_toast.timeout.connect(self.toast_bar.hide)
        self.loading = QProgressBar()                           # 0.2.1：頁面載入中的細條（不再是一片空白不知道在幹嘛）
        self.loading.setObjectName("loading")
        self.loading.setTextVisible(False)
        self.loading.setFixedHeight(3)
        self.loading.setRange(0, 100)
        self.loading.hide()
        rv.addWidget(self.loading)
        self.stack = QStackedWidget()
        rv.addWidget(self.stack, 1)
        lay.addWidget(right, 1)
        self.setCentralWidget(central)
        self.theme: Dict[str, str] = {}
        self._apply_theme()
        try:
            QApplication.styleHints().colorSchemeChanged.connect(lambda *_: self._apply_theme())
        except AttributeError:
            pass

        self.tray: Optional[QSystemTrayIcon] = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.tray.setToolTip(APP_NAME)
            tm = QMenu(self)
            tm.addAction("開啟", self.show_front)
            self.a_notify = tm.addAction("通知（量測 / 模擬結束）")
            self.a_notify.setCheckable(True)
            self.a_notify.setChecked(bool(self.s["notify_measure"]))
            self.a_notify.toggled.connect(self._toggle_notify)
            tm.addSeparator()
            tm.addAction("檢查更新…", self.check_update_now)
            tm.addAction("結束", self.ask_quit)
            self.tray.setContextMenu(tm)
            self.tray.activated.connect(lambda r: self.show_front()
                                        if r != QSystemTrayIcon.ActivationReason.Context else None)
            self.tray.messageClicked.connect(self._message_clicked)
            self.tray.show()
        self._last_event: Optional[Dict[str, Any]] = None

        self.t_check = QTimer(self)
        self.t_check.timeout.connect(self._check_channels)
        self.t_measure = QTimer(self)
        self.t_measure.timeout.connect(self._poll_measure)
        self.t_update = QTimer(self)
        self.t_update.timeout.connect(self.check_update)
        self._render_status()

    # ---- 啟動 / 登入 ----------------------------------------------------------------------
    def start(self) -> None:
        """偵測通道 → 有記住的登入就確認還有效 → 不然跳登入。"""
        self._render_status("偵測連線中…")
        for m in (self.netmon, self.hfssmon, self.lmlog, self.printer, self.enroll):
            if m is not None:
                m.start()

        def done(ch: Change, e) -> None:
            self._render_status()
            self.t_check.start(CHECK_MS)
            saved = self.store.load() if self.s["remember"] else {}
            if saved.get("token") and self.cm.current:
                self.client.base, self.client.token = self.cm.base, saved["token"]

                def ok(me, err) -> None:
                    if err is not None:
                        if isinstance(err, HubError) and err.code in (401, 403):
                            self.store.clear()
                            self.ask_login("登入已過期，請重新登入")
                        else:
                            self.apply_login(dict(saved, modules=[], paperlib_url=""), fetch_me=True)
                        return
                    self.apply_login(dict(saved, user=me.get("user") or saved.get("user"), modules=me.get("modules") or [],
                                          paperlib_url=me.get("paperlib_url") or "", hub=me.get("hub", "")))
                self._bg(self.client.me, ok)
            else:
                self.ask_login()
        self._bg(self.cm.start, done)

    def ask_login(self, message: str = "", username: Optional[str] = None) -> bool:
        self.show_front()
        dlg = LoginDialog(self.cm, self.s["username"] if username is None else username, bool(self.s["remember"]), self, message)
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.result_data:
            if not self.login:
                self._render_status()
                self._show_offline("沒有登入。按右下角「登入」。")
            return False
        r = dlg.result_data
        if self.login:                                   # 0.3.5：新增 / 換帳號 → 先清掉上一個帳號的網頁與 cookie
            self._reset_session()
        self.s["username"] = dlg.user.text().strip()
        self.s["remember"] = dlg.remember.isChecked()
        self.s.save()
        if self.s["remember"]:
            self.store.save(r["user"], r["token"], r.get("paperlib") or {})
        else:
            self.store.clear()
        self.apply_login(r)
        if r.get("paperlib_error"):
            self.toast(f"論文庫沒有自動登入（{r['paperlib_error']}）：在論文庫分頁再登入一次", 10000)
        return True

    def apply_login(self, r: Dict[str, Any], fetch_me: bool = False) -> None:
        self.login = dict(r)
        self.client.token = r["token"]
        self.client.base = self.cm.base
        self.paperlib_url = r.get("paperlib_url") or ""
        self._set_cookies()
        self._build_nav()
        last = self.s["last_section"] or "home"
        self.open_section(last if self._section_visible(last) else "home")
        self._render_status()
        self._setup_notify()
        self.t_measure.start(MEASURE_MS)
        QTimer.singleShot(3000, self.check_update)
        self.t_update.start(UPDATE_MS)
        if fetch_me:
            self._refresh_me()

    def _refresh_me(self) -> None:
        def ok(me, err) -> None:
            if err is None and isinstance(me, dict):
                self.login.update(user=me.get("user") or self.login.get("user"), modules=me.get("modules") or [])
                pl = me.get("paperlib_url") or ""
                if pl and pl != self.paperlib_url:
                    self.paperlib_url = pl
                    self._set_cookies()
                    v = self.views.get("papers")
                    if v is not None:
                        v.setUrl(QUrl(pl + "/"))
                self._build_nav()
                self._render_status()
        if self.client.base:
            self._bg(self.client.me, ok)

    def _set_cookies(self) -> None:
        tok = self.login.get("token") or ""
        for c in self.cm.channels:
            set_cookie(self.profile, c.url, HUB_COOKIE, tok)
        sess = next(iter((self.login.get("paperlib") or {}).values()), "")
        if sess:
            for u in set(list((self.login.get("paperlib") or {}).keys()) + ([self.paperlib_url] if self.paperlib_url else [])):
                set_cookie(self.profile, u, PL_COOKIE, sess, 7)

    def _reset_session(self) -> None:
        """換帳號 / 登出：清掉網頁、cookie、通知訂閱，回到沒登入的狀態。"""
        self.profile.cookieStore().deleteAllCookies()
        for v in self.views.values():
            self.stack.removeWidget(v)
            v.deleteLater()
        self.views.clear()
        self.login = {}
        self.client.token = ""
        self.t_measure.stop()
        self.desk_sub = None
        self.feed_after = -1
        self.watcher = MeasureWatcher()
        self.nav.clear()

    def logout(self) -> None:
        name = (self.login.get("user") or {}).get("username") or ""
        if QMessageBox.question(self, "登出", f"登出 {name}？（這台電腦不再記住這個帳號）") != QMessageBox.StandardButton.Yes:
            return
        cl = HubClient(self.client.base, self.client.token)
        self._bg(cl.logout, lambda *_: None)
        self.store.clear()
        self._reset_session()
        self._render_status()
        self.ask_login()

    def switch_account(self, username: str) -> None:
        """0.3.5：切換到記住的另一個帳號（不用再輸入密碼）。"""
        saved = self.store.switch(username)
        if not saved:
            self.ask_login("這個帳號沒有記住的登入，請重新登入", username)
            return
        self._reset_session()
        self._render_status("切換帳號中…")
        cl = HubClient(self.cm.base, saved["token"])

        def ok(me, err) -> None:
            if err is not None:
                if isinstance(err, HubError) and err.code in (401, 403):
                    self.store.remove(username)
                    self._render_status()
                    self.ask_login(f"{username} 的登入已過期，請重新登入", username)
                else:
                    self.apply_login(dict(saved, modules=[], paperlib_url=""), fetch_me=True)
                return
            self.s["username"] = username
            self.s.save()
            self.apply_login(dict(saved, user=me.get("user") or saved.get("user"), modules=me.get("modules") or [],
                                  paperlib_url=me.get("paperlib_url") or "", hub=me.get("hub", "")))
            self.toast(f"已切換到 {(me.get('user') or {}).get('display_name') or username}", 3000)
        self._bg(cl.me, ok)

    def add_account(self) -> None:
        self.ask_login("登入另一個帳號（目前的帳號會記住，之後可以直接切回來）", "")

    # ---- 選單與頁面 ----------------------------------------------------------------------
    def _section_visible(self, key: str) -> bool:
        return any(s.key == key for _, items in visible(self.login.get("user") or {}) for s in items)

    def _build_nav(self) -> None:
        t = self.theme
        self.nav.clear()
        for gi, (group, items) in enumerate(visible(self.login.get("user") or {})):
            h = QListWidgetItem(group)
            h.setFlags(Qt.ItemFlag.NoItemFlags)
            hf = QFont()
            hf.setPointSizeF(max(7.5, hf.pointSizeF() * 0.82))
            hf.setBold(True)
            h.setFont(hf)
            h.setForeground(QColor(t["muted"]))
            h.setSizeHint(QSize(0, 24 if gi == 0 else 34))
            h.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
            self.nav.addItem(h)
            for s in items:
                it = QListWidgetItem(icons.icon(s.key, t["muted"], t["accent"]), "  " + s.title)
                it.setData(Qt.ItemDataRole.UserRole, s.key)
                it.setSizeHint(QSize(0, 34))
                self.nav.addItem(it)
        self._select_nav(self.current_key)

    # ---- 外觀 ------------------------------------------------------------------------------
    def _banner(self, kind: str, button: str = ""):
        bar = QFrame()
        bar.setObjectName("banner")
        bar.setProperty("kind", kind)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 8, 10, 8)
        h.setSpacing(10)
        text = QLabel()
        text.setWordWrap(True)
        h.addWidget(text, 1)
        btn = None
        if button:
            btn = QPushButton(button)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            h.addWidget(btn)
        close = QToolButton()
        close.setText("✕")
        close.setToolTip("關閉")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(bar.hide)
        h.addWidget(close)
        bar.hide()
        return bar, text, btn

    def _apply_theme(self) -> None:
        t = theme.current()
        if t == self.theme:
            return
        self.theme = t
        self.side.setStyleSheet(theme.sidebar_css(t))
        for bar in (self.offline, self.better_bar, self.toast_bar):
            bar.setStyleSheet(theme.banner_css(t, bar.property("kind")))
        for m in (self.chan_menu, self.user_menu):
            m.setStyleSheet(theme.menu_css(t))
        for b, n in ((self.b_back, "back"), (self.b_fwd, "forward"), (self.b_reload, "reload"), (self.b_ext, "external")):
            b.setIcon(icons.icon(n, t["text"]))
        self.stack.setStyleSheet(f"background:{t['page']}")
        self.loading.setStyleSheet(theme.loading_css(t))
        for v in self.views.values():
            v.page().setBackgroundColor(QColor(t["page"]))
        if self.login:
            self._build_nav()
        self._render_status()

    def go_back(self) -> None:
        v = self._view()
        if v is not None:
            v.back()

    def go_forward(self) -> None:
        v = self._view()
        if v is not None:
            v.forward()

    def reload(self) -> None:
        v = self._view()
        if v is not None:
            v.reload()

    def toast(self, text: str, ms: int = 6000) -> None:
        """畫面上方的訊息（以前在狀態列），幾秒後自己收起來。"""
        self.toast_text.setText(text)
        self.toast_bar.show()
        self.t_toast.start(ms)

    def _select_nav(self, key: str) -> None:
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == key:
                self.nav.setCurrentItem(it)
                return

    def _nav_clicked(self, it: QListWidgetItem) -> None:
        key = it.data(Qt.ItemDataRole.UserRole)
        if key:
            self.open_section(key)

    def _url_for(self, s: Section) -> Optional[QUrl]:
        if s.path == PAPERLIB:
            return QUrl(self.paperlib_url + "/") if self.paperlib_url else None
        if not self.cm.base:
            return None
        return QUrl(self.cm.base + s.path)

    def _view(self) -> Optional[View]:
        return self.views.get(self.current_key)

    def open_section(self, key: str, url: Optional[QUrl] = None) -> None:
        s = by_key(key)
        v = self.views.get(key)
        if v is None:
            v = View(self.profile, self.is_ours, self)
            v.page().open_internal.connect(self.open_url)
            v.page().section_of = self._section_of_url
            v.titleChanged.connect(lambda t, k=key: self._title_changed(k))
            v.urlChanged.connect(lambda u, k=key: self._url_changed(k, u))
            v.loadFinished.connect(lambda ok, k=key: self._load_finished(k, ok))
            v.loadStarted.connect(lambda k=key: self._load_progress(k, 5))
            v.loadProgress.connect(lambda n, k=key: self._load_progress(k, n))
            v.page().renderProcessTerminated.connect(lambda st, code, k=key: self._render_died(k, st, code))
            self.views[key] = v
            if self.theme:
                v.page().setBackgroundColor(QColor(self.theme["page"]))
            self.stack.addWidget(v)
            target = url or self._url_for(s)
            if target is not None:
                v.setUrl(target)
            else:
                v.setHtml("<p style='font:14px sans-serif;color:#868e96;padding:24px'>Hub 沒有提供論文庫的網址。</p>")
        elif url is not None:
            v.setUrl(url)
        self.stack.setCurrentWidget(v)
        self.current_key = key
        self._load_progress(key, 100 if v.property("qel_loaded") else 5)
        QTimer.singleShot(0, lambda v=v: self._repaint(v))
        self._select_nav(key)
        self._title_changed(key)
        if self.s["last_section"] != key:
            self.s["last_section"] = key
            self.s.save()

    def _section_of_url(self, url: QUrl) -> str:
        if self.paperlib_url and url.host() == urllib.parse.urlsplit(self.paperlib_url).hostname and \
                url.port() == (urllib.parse.urlsplit(self.paperlib_url).port or -1):
            return "papers"
        return section_for_path(url.path(), url.fragment())

    def open_url(self, url: QUrl) -> None:
        """頁面裡開的 Hub / 論文庫網址：換到對應的選單項目。"""
        key = self._section_of_url(url) or self.current_key or "home"
        if not self._section_visible(key):
            key = self.current_key or "home"
        self.open_section(key, url)

    def _title_changed(self, key: str) -> None:
        if key != self.current_key:
            return
        self.setWindowTitle(f"{by_key(key).title} – {APP_NAME}")
        v = self.views.get(key)
        h = v.history() if v is not None else None
        self.b_back.setEnabled(bool(h and h.canGoBack()))
        self.b_fwd.setEnabled(bool(h and h.canGoForward()))
        # 0.3.12：Hub 的頁面在電腦瀏覽器只留給站長（Hub 1.0.82 起）；論文庫照舊
        self.b_ext.setVisible(key == "papers" or bool((self.login.get("user") or {}).get("owner")))

    def _url_changed(self, key: str, url: QUrl) -> None:
        self._title_changed(key)
        if url.path() == "/login" and self.is_ours(url) and self.login:
            # Hub 的登入頁跑出來 = token 失效
            QTimer.singleShot(0, lambda: self._quitting or self.ask_login("登入已過期，請重新登入"))

    def _load_progress(self, key: str, n: int) -> None:
        if key != self.current_key:
            return
        if n >= 100:
            self.loading.hide()
        else:
            self.loading.setValue(max(5, n))
            self.loading.show()

    def _repaint(self, v: View) -> None:
        """0.2.1：Windows 上 QtWebEngine 從 QStackedWidget 的隱藏頁換回來，有時只畫出一片空白，要尺寸變一下才會重畫。
        換頁後讓網頁的高度先少 1 像素再還原，逼它重新合成一張畫面（看不出來）。"""
        if self._quitting or v is not self.stack.currentWidget():
            return
        sz = self.stack.size()
        v.resize(sz.width(), max(1, sz.height() - 1))
        QTimer.singleShot(30, lambda: not self._quitting and v is self.stack.currentWidget() and v.resize(self.stack.size()))

    def _render_died(self, key: str, status, code: int) -> None:
        """網頁的處理程序當掉（記憶體不夠、顯示卡驅動）：不要留一片空白，自動重新載入。"""
        v = self.views.get(key)
        if v is None or self._quitting:
            return
        self.toast(f"「{by_key(key).title}」的網頁停止回應（代碼 {code}），已重新載入。常常這樣：左下角帳號 →「設定…」"
                   "勾「網頁不用顯示卡加速」。", 12000)
        QTimer.singleShot(500, v.reload)

    def _load_finished(self, key: str, ok: bool) -> None:
        v = self.views.get(key)
        if v is not None:
            v.setProperty("qel_loaded", True)
        self._load_progress(key, 100)
        if not ok and self.login and not self._checking:
            self._check_channels()                            # 載入失敗：馬上檢查通道

    def _hosts(self) -> List[str]:
        out = self.cm.hosts()
        for u in [self.paperlib_url] + list((self.login.get("paperlib") or {}).keys()):
            if u:
                out.append(urllib.parse.urlsplit(u).hostname or "")
        return out

    # ---- 通道 ------------------------------------------------------------------------------
    def _bg(self, fn, cb) -> None:
        """背景執行 fn，完成後在畫面執行緒呼叫 cb；程式已經在結束就丟掉結果（畫面刪掉了，碰到 PyQt 會中止程式）。"""
        run_bg(fn, lambda r, e: None if self._quitting else cb(r, e))

    def _check_channels(self) -> None:
        if self._checking:
            return
        self._checking = True

        def done(ch: Optional[Change], e) -> None:
            self._checking = False
            if ch is not None and ch.new != ch.old:
                self._channel_changed(ch)
            self._render_status()
        self._bg(self.cm.check, done)

    def _channel_changed(self, ch: Change) -> None:
        self.s["last_channel"] = ch.new or self.s["last_channel"]
        self.s.save()
        if not ch.new:
            self._show_offline("連不到平台：實驗室內網與 VPN 都連不上。在實驗室外請開 Tailscale；恢復後會自動接上。")
            return
        self.offline.hide()
        old = self.cm.channel(ch.old)
        old_host = urllib.parse.urlsplit(old.url).hostname if old else None
        self.client.base = self.cm.base
        if ch.old and self.login:
            self.toast(f"已切換到 {self.cm.name()}", 6000)
        if not self.login:
            return
        new = QUrl(self.cm.base)
        for key, v in self.views.items():
            u = v.url()
            if key == "papers":
                continue
            if not u.host() or u.host() == old_host or self.is_ours(u):
                nu = QUrl(u)
                nu.setScheme(new.scheme())
                nu.setHost(new.host())
                nu.setPort(new.port())
                v.setUrl(nu if u.host() else self._url_for(by_key(key)))
        self._refresh_me()                                   # 論文庫網址跟著通道換

    def _switch_better(self) -> None:
        key = self.cm.better
        if not key:
            return
        try:
            ch = self.cm.switch(key)
        except HubError as e:
            self.toast(str(e), 8000)
            return
        self._channel_changed(ch)
        self._render_status()

    def _choose_channel(self, prefer: str) -> None:
        self.cm.set_prefer(prefer)
        self.s["prefer"] = self.cm.prefer
        self.s.save()
        if prefer != "auto" and prefer != self.cm.current:
            try:
                ch = self.cm.switch(prefer)
                self._channel_changed(ch)
            except HubError as e:
                QMessageBox.warning(self, "切換通道", str(e))
        self._render_status()

    def _show_offline(self, text: str) -> None:
        self.offline_text.setText(text)
        self.offline.show()

    def _render_status(self, text: str = "") -> None:
        t = self.theme or theme.current()
        cur = self.cm.current
        color = {"vpn": t["vpn"]}.get(cur or "", t["ok"]) if cur else t["bad"]
        st = self.cm.status.get(cur) if cur else None
        ms = f"　{st.ms:.0f} ms" if st and st.ms is not None else ""
        self.b_chan.setIcon(icons.dot(color))
        self.b_chan.setText(" " + (text or (f"{self.cm.name()}{ms}" if cur else "離線")))
        self.b_chan.setToolTip(self.cm.describe() + "\n按一下可以選通道")
        m = self.chan_menu
        m.clear()
        grp = QActionGroup(m)
        a = m.addAction("自動（實驗室內網優先，連不到走 VPN）")
        a.setCheckable(True)
        a.setChecked(self.cm.prefer == "auto")
        a.triggered.connect(lambda: self._choose_channel("auto"))
        grp.addAction(a)
        for c in self.cm.channels:
            stc = self.cm.status[c.key]
            mark = f"{stc.ms:.0f} ms" if stc.ok and stc.ms is not None else ("連不上" if stc.checked else "未偵測")
            a = m.addAction(f"只用 {c.name}　{mark}")
            a.setToolTip(c.url)
            a.setCheckable(True)
            a.setChecked(self.cm.prefer == c.key)
            a.triggered.connect(lambda _=False, k=c.key: self._choose_channel(k))
            grp.addAction(a)
        m.addSeparator()
        m.addAction("重新偵測", self._check_channels)
        m.addAction("設定位址…", self._settings)
        hub = (st.hub if st else "") or self.login.get("hub", "")
        self.lbl_hub.setText(f"Hub {hub}　·　桌面版 {__version__}" if hub else f"桌面版 {__version__}")
        if self.cm.better and self.login:
            self.better_text.setText(f"{self.cm.name(self.cm.better)}連得到了：切換過去比較快（目前走 {self.cm.name()}；"
                                     "切換會重新載入網頁，正在填的表單先存好）。")
            self.b_better.setText(f"切換到{self.cm.name(self.cm.better)}")
            self.b_better.show()
            self.better_bar.show()
        else:
            self.b_better.hide()
            self.better_bar.hide()
        u = self.login.get("user") or {}
        name = u.get("display_name") or u.get("username")
        self.b_user.setIcon(icons.avatar(name or "?", t["avatar"] if name else t["muted"]))
        self.b_user.setText(f" {name}{'　站長' if u.get('owner') else ''}" if name else " 未登入")
        self.b_user.setToolTip("帳號、設定、結束程式")
        um = self.user_menu
        um.clear()
        cur = (self.login.get("user") or {}).get("username") or ""
        accs = self.store.accounts() if self.s["remember"] else []
        if accs:                                          # 0.3.5：記住的帳號，點一下就切換
            um.addSection("帳號")
            for a in accs:
                label = (a.get("display_name") or a["username"]) + (f"（{a['username']}）" if a.get("display_name") and a.get("display_name") != a["username"] else "") \
                    + ("　站長" if a.get("owner") else "")
                act = um.addAction(icons.avatar(a.get("display_name") or a["username"], t["avatar"]), label)
                act.setCheckable(True)
                act.setChecked(a["username"] == cur)
                if a["username"] != cur:
                    act.triggered.connect(lambda _=False, u=a["username"]: self.switch_account(u))
                else:
                    act.triggered.connect(lambda _=False, a_=act: a_.setChecked(True))
            um.addAction("＋ 新增帳號…", self.add_account)
            if len(accs) > 1:
                rm = um.addMenu("移除記住的帳號")
                for a in accs:
                    if a["username"] != cur:
                        rm.addAction(a.get("display_name") or a["username"],
                                     lambda u=a["username"]: (self.store.remove(u), self._render_status()))
            um.addSeparator()
        if name:
            um.addAction("登出" + (f"（{cur}）" if cur else ""), self.logout)
        else:
            um.addAction("登入…", lambda: self.ask_login())
        um.addAction("設定…", self._settings)
        um.addAction("檢查更新…", self.check_update_now)
        um.addAction(f"關於（{APP_NAME} {__version__}）", self._about)
        um.addSeparator()
        um.addAction("結束程式", self.ask_quit)
        if cur and self.login:
            self.offline.hide()

    # ---- 量測結束通知 ----------------------------------------------------------------------
    def _toggle_notify(self, on: bool) -> None:
        if bool(self.s["notify_measure"]) != on:
            self.s["notify_measure"] = on
            self.s.save()
        if self.desk_sub and self.client.base:
            cl, sid = HubClient(self.client.base, self.client.token), self.desk_sub
            self._bg(lambda: cl.notify_set(sid, enabled=on), lambda r, e: None)

    def _setup_notify(self) -> None:
        """0.3.1：Hub 的「通知」也給桌面版：沒有這台的訂閱就建一個（照設定開 / 關）；舊的 Hub 沒有 → 自己比對量測。"""
        if not self.client.base:
            return
        cl = HubClient(self.client.base, self.client.token)
        dev, name, want = self.s["device_id"], self.device_name, bool(self.s["notify_measure"])

        def work():
            sub = cl.notify_desktop(dev, name, create=False)
            return sub or cl.notify_desktop(dev, name, create=True, enabled=want)

        def done(sub, e) -> None:
            if e is not None or not isinstance(sub, dict):
                self.desk_sub = None                        # Hub 1.0.59 以前（404）或連不到：沿用舊的量測比對
                return
            if sub.get("id") != self.desk_sub:
                self.feed_after = -1
            self.desk_sub = sub["id"]
            self._sync_notify(bool(sub.get("enabled")))
        self._bg(work, done)

    def _sync_notify(self, on: bool) -> None:
        """Hub「通知」頁開關了這台 → 系統匣的勾跟著變。"""
        if bool(self.s["notify_measure"]) != on:
            self.s["notify_measure"] = on
            self.s.save()
        if self.tray is not None and self.a_notify.isChecked() != on:
            self.a_notify.blockSignals(True)
            self.a_notify.setChecked(on)
            self.a_notify.blockSignals(False)

    def _poll_measure(self) -> None:
        if not self.login or not self.client.base:
            return
        cl = HubClient(self.client.base, self.client.token)
        if self.desk_sub:
            sid, after = self.desk_sub, self.feed_after

            def got(r, e) -> None:
                if e is not None:
                    if isinstance(e, HubError) and e.code in (403, 404):
                        self.desk_sub = None                # 訂閱被刪了（「通知」頁按移除）→ 下次登入再建
                    return
                seq = int(r.get("seq") or 0)
                if after >= 0:
                    for ev in r.get("events") or []:
                        self.notify(dict(ev, feed=True))
                self.feed_after = max(seq, after) if after >= 0 and seq >= after else seq
                self._sync_notify(bool(r.get("enabled")))
            self._bg(lambda: cl.notify_feed(sid, after), got)
            return

        def done(r, e) -> None:
            if e is not None:
                if isinstance(e, HubError) and e.code == 403:
                    self.t_measure.stop()                   # 沒有量測權限：不再問
                return
            for ev in self.watcher.feed(r):
                self.notify(ev)
        self._bg(cl.measurements, done)

    def notify(self, ev: Dict[str, Any]) -> None:
        if not ev.get("feed") and not self.s["notify_measure"]:   # Hub 的 feed 已經照「通知」頁的設定篩過
            return
        self._last_event = ev
        if self.tray is not None:
            icon = QSystemTrayIcon.MessageIcon.Critical if ev.get("state") == "failed" or \
                str(ev.get("title", "")).startswith("❌") else QSystemTrayIcon.MessageIcon.Information
            self.tray.showMessage(ev["title"], ev["body"], icon, 10000)
        else:
            self.toast(f"{ev['title']}　{ev['body']}", 15000)

    def _message_clicked(self) -> None:
        self.show_front()
        ev = self._last_event
        if ev and ev.get("url") and self.cm.base:                # Hub 的通知帶著要開的頁面
            self.open_url(QUrl(self.cm.base + str(ev["url"])))
        elif ev and ev.get("station") and self.cm.base:
            self.open_section("live", QUrl(f"{self.cm.base}/live#{urllib.parse.quote(ev['station'])}"))

    # ---- 更新 ------------------------------------------------------------------------------
    def check_update(self) -> None:
        if not self.client.base:
            return
        cl = HubClient(self.client.base, self.client.token)

        def done(res, e) -> None:
            info, why = res if e is None and res else (None, "連不到 Hub")
            if info is None and why.startswith("連不到"):     # 0.3.7：剛開機、VPN 還沒連上 → 5 分鐘後再查（以前要等 1 小時）
                QTimer.singleShot(5 * 60_000, self.check_update)
                return
            self.update_info = info
            if info:
                self.b_update.setText(f"更新到 {info['version']}")
                self.b_update.setIcon(icons.icon("update", "#ffffff"))
                self.b_update.show()
                if self.tray is not None:
                    self.tray.showMessage(f"{APP_NAME} 有新版 {info['version']}", "按視窗左下角「更新」",
                                          QSystemTrayIcon.MessageIcon.Information, 8000)
            else:
                self.b_update.hide()
        self._bg(lambda: upd.check_detail(cl), done)

    def check_update_now(self) -> None:
        """0.3.7：手動檢查更新（帳號選單、系統匣）——有新版開更新視窗，沒有就說為什麼。"""
        if not self.client.base:
            QMessageBox.information(self, "檢查更新", "還沒連上 Hub：先確認實驗室內網或 VPN 連得上。")
            return
        cl = HubClient(self.client.base, self.client.token)

        def done(res, e) -> None:
            info, why = res if e is None and res else (None, f"檢查失敗：{e}")
            self.update_info = info
            if info:
                self.b_update.setText(f"更新到 {info['version']}")
                self.b_update.setIcon(icons.icon("update", "#ffffff"))
                self.b_update.show()
                self._update_dialog()
            else:
                self.b_update.hide()
                QMessageBox.information(self, "檢查更新", why)
        self._bg(lambda: upd.check_detail(cl), done)

    def _update_dialog(self) -> None:
        info = self.update_info
        if not info:
            return
        notes = info.get("notes") or "（沒有更新說明）"
        box = QMessageBox(self)
        box.setWindowTitle("更新")
        box.setText(f"<b>{APP_NAME} {info['version']}</b>（目前 {__version__}）")
        box.setInformativeText(notes[:1500])
        now = box.addButton("立即更新", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("稍後", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not now:
            return
        if upd.platform_key() != "windows":
            QDesktopServices.openUrl(QUrl(self.client.base + "/get"))
            return
        self.progress.setValue(0)
        self.progress.show()
        base, f = self.client.base, info["file"]
        sig = self.progressed

        def work():
            return upd.download(base, f, progress=lambda got, total: sig.emit(int(got * 100 / total)) if total else None)

        def done(path, e) -> None:
            self.progress.hide()
            if e is not None:
                QMessageBox.warning(self, "更新", str(e))
                return
            upd.run_installer(path)
            self.quit()
        self._bg(work, done)

    # ---- 其他 ------------------------------------------------------------------------------
    def _monitor_hubs(self) -> List[str]:
        """背景監控回報到哪：目前連得到的通道優先，其他通道照順序。（背景執行緒呼叫：只讀）"""
        cur = self.cm.base if self.cm.current else ""
        return ([cur] if cur else []) + [c["url"] for c in self.s["channels"] if c["url"] != cur]

    def monitor_text(self) -> str:
        if self.netmon is None:
            return ""
        return (f"背景監控（開著桌面版就會在背景回報，實驗室網路要求）\n"
                f"網路：{self.netmon.describe()}\nHFSS：{self.hfssmon.describe()}"
                + (f"\n{self.lmlog.describe()}" if self.lmlog is not None and self.lmlog.describe() else "")
                + (f"\n{self.printer.describe()}" if self.printer is not None and self.printer.describe() else ""))

    def _settings(self) -> None:
        dlg = SettingsDialog(self.s, self, self.monitor_text())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        old = [c.url for c in self.cm.channels]
        was = bool(self.s["notify_measure"])
        dlg.apply()
        if bool(self.s["notify_measure"]) != was and self.tray is None:
            self._toggle_notify(bool(self.s["notify_measure"]))
        if [c["url"] for c in self.s["channels"]] != old:
            cur = self.cm.current
            self.cm = ChannelManager(self.s["channels"], self.s["prefer"], cur or "")
            self._check_channels()
        else:
            self.cm.set_prefer(self.s["prefer"])
        if self.netmon is not None:
            self.netmon.set_hubs()
        if self.tray is not None:
            self.a_notify.setChecked(bool(self.s["notify_measure"]))
        self._render_status()

    def _about(self) -> None:
        QMessageBox.about(self, "關於", f"<b>{APP_NAME}</b> {__version__}<br>Hub、論文庫的桌面版。<br>"
                                        f"目前連線：{self.cm.name()}（{self.cm.base or '—'}）<br>{self.cm.describe()}")

    def show_front(self) -> None:
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def shutdown(self) -> None:
        """結束前：停計時器、先刪網頁再刪 profile（反過來 QtWebEngine 會警告、有時當掉）。"""
        self._quitting = True
        for t in (self.t_check, self.t_measure, self.t_update):
            t.stop()
        for m in (self.enroll, self.hfssmon, self.netmon, self.lmlog, self.printer):
            if m is not None:
                m.stop()
        if self.tray is not None:
            self.tray.hide()
        for v in self.views.values():
            p = v.page()
            v.setParent(None)
            if p is not None:
                p.deleteLater()
            v.deleteLater()
        self.views.clear()
        self.close()

    def quit(self) -> None:
        self.shutdown()
        QApplication.quit()

    def ask_quit(self) -> None:
        """使用者按「結束」：背景監控也會停，先說清楚（實驗室網路開了強制監控時會被停網）。"""
        if self.netmon is not None:
            r = QMessageBox.question(self, "結束量子工程平台",
                                     "結束後背景監控（網路、HFSS）也會停止。\n實驗室網路開了「強制監控」時，"
                                     "這台電腦約 15 分鐘後會被停網，重新開啟桌面版就會恢復。\n\n"
                                     "只是不想看到視窗的話，按右上角 ✕ 縮到系統匣就好。確定要結束？")
            if r != QMessageBox.StandardButton.Yes:
                return
        self.quit()

    def closeEvent(self, ev) -> None:  # noqa: N802
        if not self._quitting and self.s["close_to_tray"] and self.tray is not None:
            ev.ignore()
            self.hide()
            if not self._tray_told:
                self._tray_told = True
                self.tray.showMessage(APP_NAME, "程式還在系統匣，量測結束會通知你。右鍵圖示可以結束。",
                                      QSystemTrayIcon.MessageIcon.Information, 5000)
            return
        ev.accept()
