"""Lab Control 主視窗（仿 Labber Measurement Editor 的操作邏輯）。

    ┌─────────────────────────────┬──────────────────────────────┐
    │ 量測方案                      │ VNA 即時量測                   │
    │  左：存檔的儀器設定；右：流程圖    │  連上就一直讀（RF 開或關都讀）      │
    ├─────────────────────────────┼───────────────┬──────────────┤
    │ 檔案設置                      │ 電磁鐵控制       │ VNA 參數設置   │
    │  檔名、資料夾、標籤、執行、檢查與估時 │  電源群組        │  RF、頻率、功率…│
    └─────────────────────────────┴───────────────┴──────────────┘

  * 工具列「頻域 | 時域」：頻域以 VNA 為主、時域以 SHFQC+ 為主；兩邊各有自己的方案、即時圖與參數（scheme/domain.py）。
  * 量測監控（進度、曲線、2D、暫停 / 停止）在按「▶ 開始量測」後以獨立視窗彈出；工具列「📈 量測監控」再開。
  * 「📡 即時數據」把右邊三格一起拿到獨立視窗（例如放第二個螢幕），關閉就放回來。
  * 「🎛 儀器參數」：全部儀器的參數列表（取值、設定值、拖到流程圖），獨立視窗。
  * 關閉這些視窗只是收起來，量測照常進行。
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from .... import APP_NAME, __version__
from ....core.station import Station
from ....paths import lab_home, lab_path, open_folder
from ....scheme import TEMPLATES, Scheme, build_catalog
from ....scheme import live as compare
from ....scheme.compile import format_duration, raise_input
from ....scheme.domain import DOMAINS, FREQ, adapt_template, base_template, domain_of
from ....scheme.templates import default_template, load_template
from .channels import ChannelPanel
from .doc import WorkbenchDoc
from .dialogs import choose
from .domain_switch import DomainSwitch
from .files_panel import FilePanel
from .. import input_range, theme
from .graph_view import FlowPanel
from .monitor_panel import MonitorPanel
from .remote_mixin import RemoteMixin

RUN_TEXT = "▶ 開始量測"
RECENT = 8                     # 「最近的方案」記幾個
LAYOUT = 1                     # 版面改到舊的分隔位置不適用時加一


def _panel(title: str, body: QtWidgets.QWidget, extra: Optional[QtWidgets.QWidget] = None,
           subtitle: str = "") -> QtWidgets.QWidget:
    """四格版面的一格：卡片（圓角、細框），標題 + 灰色副標題（與 Lab APP 相同風格）。"""
    w = QtWidgets.QFrame()
    w.setObjectName("panel")
    theme.on_change(w, lambda w: w.setStyleSheet(
        f"#panel {{ background:{theme.c('panel')}; border:1px solid {theme.c('border')}; border-radius:10px; }}"))
    v = QtWidgets.QVBoxLayout(w)
    v.setContentsMargins(1, 1, 1, 1)
    v.setSpacing(0)
    head = QtWidgets.QHBoxLayout()
    head.setContentsMargins(14, 9, 10, 7)
    head.setSpacing(8)
    lab = QtWidgets.QLabel(title)
    lab.setObjectName("paneltitle")
    theme.on_change(lab, lambda lab: lab.setStyleSheet(
        f"font-weight:600; font-size:15px; color:{theme.c('title')}; background:transparent;"))
    head.addWidget(lab)
    if subtitle:
        sub = QtWidgets.QLabel(subtitle)
        sub.setObjectName("panelsub")
        sub.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        theme.on_change(sub, lambda x: x.setStyleSheet(f"color:{theme.c('muted')}; font-size:12px; background:transparent;"))
        head.addWidget(sub, 1)
    else:
        head.addStretch()
    if extra is not None:
        head.addWidget(extra)
    hw = QtWidgets.QWidget()
    hw.setObjectName("panelhead")
    hw.setLayout(head)
    theme.on_change(hw, lambda hw: hw.setStyleSheet(
        f"#panelhead {{ background:transparent; border-bottom:1px solid {theme.c('border')}; }}"))
    v.addWidget(hw)
    v.addWidget(body, 1)
    return w


def _wrap_style(w: QtWidgets.QWidget) -> None:
    """主視窗 / 獨立視窗的外框底色。經典照原本（不加選擇器：子元件也是這個底色，面板裡是米色）；
    1.0.36 Solara 只設定這一層，否則會蓋掉 Solara 在輸入框、按鈕下面畫的凹槽與凸起。"""
    if theme.style() == "solara":
        w.setStyleSheet(f"#wrap {{ background:{theme.c('wrap')}; }}")
    else:
        w.setStyleSheet(f"background:{theme.c('wrap')};")


class ToolWindow(QtWidgets.QMainWindow):
    """主視窗的獨立視窗（即時數據、量測監控、儀器參數）：內容常駐，關閉只是收起來。"""

    closed = QtCore.pyqtSignal()

    def __init__(self, body: QtWidgets.QWidget, title: str, parent: QtWidgets.QWidget,
                 size: tuple = (1100, 760)) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.resize(*size)
        wrap = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(wrap)
        v.setContentsMargins(6, 4, 6, 4)
        v.addWidget(body)
        wrap.setObjectName("wrap")
        theme.on_change(wrap, _wrap_style)
        self.setCentralWidget(wrap)
        self.body = body

    def closeEvent(self, ev) -> None:  # noqa: N802
        super().closeEvent(ev)
        self.closed.emit()

    def open(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()


class _DataDropFilter(QtCore.QObject):
    """拖進來的數據檔（.nc / .hdf5 / .h5，或平台的數據）→ 套用設定；程式內部的拖曳（參數、節點）不攔。"""

    def __init__(self, win) -> None:
        super().__init__(win)
        self.w = win

    def _mine(self, obj) -> bool:
        if not isinstance(obj, QtWidgets.QWidget):
            return False
        top = obj.window()
        return top is self.w or top in (getattr(self.w, "live_window", None), getattr(self.w, "measure_window", None))

    def _name(self, obj) -> str:
        top = obj.window()
        if top is getattr(self.w, "live_window", None):
            return "即時數據"
        if top is getattr(self.w, "measure_window", None):
            return "量測監控"
        return "主視窗"

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        t = ev.type()
        if t not in (QtCore.QEvent.Type.DragEnter, QtCore.QEvent.Type.DragMove, QtCore.QEvent.Type.Drop):
            return False
        if ev.source() is not None or not self._mine(obj):
            return False
        from ..drop_log import write as drop_log

        md = ev.mimeData()
        reason = self.w.platform.reject_reason(md)
        if reason is not None:
            looks_like_data = md is not None and (md.hasUrls() or any(
                md.hasFormat(f) for f in ("application/x-qel-data", "application/x-qel-catalog",
                                          "application/x-lablogviewer-measurement-drag")))
            if t == QtCore.QEvent.Type.DragEnter and looks_like_data:   # 1.0.36：不能放的原因寫進 drop.log
                drop_log("enter", self._name(obj), f"拒絕：{reason}", md=md)
            return False
        ev.acceptProposedAction()
        if t == QtCore.QEvent.Type.DragEnter:
            drop_log("enter", self._name(obj), "可以放", md=md)
        if t == QtCore.QEvent.Type.Drop:
            self.w.raise_()
            self.w.activateWindow()
            if self.w.monitor.busy:
                drop_log("drop", self._name(obj), "不套用：量測進行中", md=md)
                QtWidgets.QMessageBox.information(self.w, "套用設定", "量測進行中：量完再套用設定。")
            else:
                self.w.platform.drop(md, self._name(obj))
        return True


class LabControlWindow(RemoteMixin, QtWidgets.QMainWindow):
    def __init__(self, station: Station, scheme: Optional[Scheme] = None, root: Optional[str] = None) -> None:
        super().__init__()
        self.station = station
        self.root = root
        self.doc = WorkbenchDoc(scheme or default_template() or Scheme("新量測方案"), build_catalog(station), self)
        self.domain = DOMAINS[FREQ]                     # 頻域（VNA）/ 時域（SHFQC+）
        self._domain_docs: dict = {}                    # 另一個領域收起來的方案（WorkbenchDoc.state()）
        self.resize(1680, 1000)

        self.flow = FlowPanel(self.doc)
        self.local_channels = self.channels = ChannelPanel(self.doc, station)
        self.local_monitor = self.monitor = MonitorPanel(station)
        from ....scheme.remap import role_lists
        from ....settings import setting

        self.doc.roles = role_lists(station.config.get("instruments") or {},   # 0.0.31：依量測電腦換儀器
                                    setting("lab_nodes", []))                # 0.0.32：量測電腦對應
        self.doc.run_node = self.local_lab_node()                                # 1.0.1：這台是哪台量測電腦
        self.doc.remapped.connect(self._remapped)
        self.doc.remap()
        self.files = FilePanel(self.doc)
        from .project_sync import ProjectTemplateSync

        self.project_sync = ProjectTemplateSync(self)        # 0.0.31：專案範本（Hub 共用、自動寫回）
        self.channels.edit_requested.connect(self.flow.view.edit_node)
        self.flow.view.rename_group.connect(self.rename_magnet_group)
        self.monitor.start_requested.connect(self.start_measurement)
        self.monitor.finished.connect(lambda _s: self._refresh(preview=False))   # 保留結果畫面
        self.monitor.triggers_edited.connect(self._triggers_edited)               # 1.0.36
        self.monitor.result_action.connect(self._result_action)                   # 量完那一列：讀檔、整批分析、資料夾
        self.flow.issues_requested.connect(self.show_issues)
        self.chan_stack = QtWidgets.QStackedWidget()      # 本機 / 遠端節點的儀器參數列表
        self.chan_stack.addWidget(self.local_channels)
        self.mon_stack = QtWidgets.QStackedWidget()       # 本機 / 遠端節點的即時監控
        self.mon_stack.addWidget(self.local_monitor)

        left = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        left.addWidget(_panel("量測方案", self.flow, subtitle="流程圖"))
        left.addWidget(_panel("檔案設置", self.files, subtitle="存檔 · 執行 · 檢查與估時"))
        left.setSizes([560, 380])
        # 即時數據（直接控制電源群組 / VNA）：平常在主視窗右邊三格，「📡 即時數據」拿到獨立視窗
        from ..live import DockSlot, LivePanel
        from ....remote.backend import LocalBackend
        from ....remote.hub import hostname

        self.live = LivePanel()
        self.live.set_backend(LocalBackend(station), f"local:{hostname()}", "本機")
        self.flow.record.set_source(self.live.backend, station)
        self.live.set_compact(False)
        self.live.b_pop.setVisible(False)
        self.live.message.connect(lambda m: self.statusBar().showMessage(m, 8000))
        from .live_sync import LiveSyncBar

        self.sync_bar = LiveSyncBar(self.doc, self.live.vna)          # 右邊調好的設定跟方案不同 → 提示、帶進方案
        self.flow.layout().insertWidget(1, self.sync_bar)
        for w in (self.sync_bar, self.flow.record):
            w.message.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.live_window = ToolWindow(self.live, f"即時數據（本機）— {APP_NAME}", self, (1200, 760))
        self.live_window.closed.connect(lambda: self.live.set_docked(True))
        self.measure_window = ToolWindow(self.mon_stack, f"量測監控 — {APP_NAME}", self, (1100, 800))
        self.channels_window = ToolWindow(self.chan_stack, f"儀器參數 — {APP_NAME}", self, (620, 760))
        slots = [DockSlot(what) for what in ("即時曲線", "電磁鐵控制", "參數設置")]
        for s in slots:
            s.back_requested.connect(self.live_window.close)
        plot_slot, dc_slot, param_slot = slots
        self.live.set_slots(plot_slot, dc_slot, param_slot)
        b_conn = QtWidgets.QPushButton("全部連線")
        b_conn.setObjectName("dockConnectAll")
        b_conn.setToolTip(self.live.b_conn.toolTip())
        b_conn.clicked.connect(self.live.connect_all)
        self.b_connect_all = b_conn
        self.plot_panel = _panel("", plot_slot, subtitle=self.domain.live_note)
        self.dc_panel = _panel("電磁鐵控制", dc_slot, extra=b_conn, subtitle="電源群組")
        self.param_panel = _panel("", param_slot)
        right_bottom = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        right_bottom.addWidget(self.dc_panel)
        right_bottom.addWidget(self.param_panel)
        right_bottom.setSizes([478, 436])
        right = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self.plot_panel)
        right.addWidget(right_bottom)
        right.setSizes([500, 440])
        for sp in (left, right, right_bottom):
            sp.setHandleWidth(6)
            sp.setChildrenCollapsible(False)
        self._was_busy = False
        self.busy_timer = QtCore.QTimer(self)
        self.busy_timer.timeout.connect(self._sync_busy)
        self.busy_timer.start(700)
        main = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(left)
        main.addWidget(right)
        main.setSizes([750, 920])
        main.setChildrenCollapsible(False)
        main.setHandleWidth(6)
        self._splitters = {"main": main, "left": left, "right": right, "right_bottom": right_bottom, "flow": self.flow.split}
        self._keep_layout = False                         # restore_layout() 之後才記（測試、自我檢查不記）
        wrap = QtWidgets.QWidget()
        wl = QtWidgets.QVBoxLayout(wrap)
        wl.setContentsMargins(6, 4, 6, 4)
        wl.addWidget(main)
        wrap.setObjectName("wrap")
        theme.on_change(wrap, _wrap_style)
        self.setCentralWidget(wrap)
        self._toolbar()
        self._show_domain()
        self.live.vna.mode_changed.connect(self._show_live_note)      # SHFQC+ 的「S21 | 時域 | 頻譜」
        self.monitor.drawn.connect(self._show_shot)                   # 量測中：右上即時圖畫量測讀到的曲線
        self.live.set_docked(True)
        self.live.vna.set_auto(bool(setting("live.auto_read", True)))
        self.status = QtWidgets.QLabel()
        self.status.linkActivated.connect(lambda _u: self.show_issues())
        self.statusBar().addPermanentWidget(self.status, 1)
        self.doc.changed.connect(lambda _o: self._refresh())
        self.server = None
        from ..bridge import QtEventBridge

        self.st_bridge = QtEventBridge(station.bus, "station.changed", parent=self)
        self.st_bridge.on("station.changed", self._station_changed)
        # 1.0.28：VNA 連線 / 偵測到 port 數 → 量測方塊的 S 參數清單跟著更新（4 port → S11…S44）
        self.vna_bridge = QtEventBridge(station.bus, "*", parent=self)
        self.vna_bridge.on("instrument.connected", lambda p: self._instrument_connected(p.get("name")))
        self.vna_bridge.on("vna.ports", lambda p: self._vna_traces_changed(p.get("name")))
        self.vna_bridge.on("data.exported", lambda p: str(p.get("path", "")).endswith(".nc") and
                           setattr(self, "_last_saved_nc", str(p.get("path"))))
        self._init_remote()
        from ..platform_ui import PlatformController

        self.platform = PlatformController(self)          # 量子工程平台：登入、標籤、上傳、拖放套用設定
        self.platform.message.connect(lambda m: self.statusBar().showMessage(m, 10000))
        self.statusBar().addPermanentWidget(self.platform.label)
        from ..updates import UpdateController, install_resize_hook

        self.updates = UpdateController(self)               # 版本檢查、更新推播、程式內更新
        self.statusBar().addPermanentWidget(self.updates.button)
        install_resize_hook(self, self.updates)
        self.files.addTab(self.platform.recent, "已存的數據")
        self.setAcceptDrops(True)
        # 0.0.31：從讀檔程式（或檔案總管）拖數據到 Lab Control 的任何視窗（主視窗、即時數據、量測監控、
        # 流程圖、欄位上）都套用它的量測設定
        from ....integrations.lablogviewer import use_gui_thread

        use_gui_thread()          # 1.0.36：量測節點在背景執行緒送寵物經驗值時，改由主執行緒送（避免閃退）
        self._drop_filter = _DataDropFilter(self)
        QtWidgets.QApplication.instance().installEventFilter(self._drop_filter)
        for w in (self.live_window, self.measure_window):
            w.setAcceptDrops(True)
        self._refresh()
        if scheme is None and self.live.vna.ui.load().get("domain") in DOMAINS:      # 上次用的介面
            self.set_domain(self.live.vna.ui.load()["domain"])

    # ---- 工具列 -------------------------------------------------------------
    def _new_toolbar(self, name: str) -> QtWidgets.QToolBar:
        tb = self.addToolBar(name)
        tb.setObjectName(f"toolbar_{name}")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._toolbars.append(tb)
        return tb

    def _reflow_toolbars(self) -> None:
        """1.0.6：工具列分成幾段；視窗不夠寬時把放不下的段落移到下一列，右邊的按鈕不會被藏起來。
        1.0.46：先把最左邊四個視窗按鈕收成「視窗 ▾」（筆電就能維持一列），還不夠才換列。"""
        bars = [tb for tb in getattr(self, "_toolbars", []) if not tb.isHidden()]
        if not bars:
            return
        avail = max(self.width() - 8, 200)
        folded = self._fold_act.isVisible()
        full = sum(tb.sizeHint().width() for tb in bars) + (self._fold_saves if folded else 0)
        if (full > avail) != folded:
            self._fold_windows(full > avail)
        used = 0
        changed = False
        for i, tb in enumerate(bars):
            need = tb.sizeHint().width()
            wrap = i > 0 and used + need > avail
            if wrap != self.toolBarBreak(tb):
                if wrap:
                    self.insertToolBarBreak(tb)
                else:
                    self.removeToolBarBreak(tb)
                changed = True
            used = need if wrap or i == 0 else used + need
        if changed:
            self.updateGeometry()

    def _fold_windows(self, on: bool) -> None:
        tb = self._toolbars[0]
        before = tb.sizeHint().width()
        for a in self._window_acts:
            a.setVisible(not on)
        self._fold_act.setVisible(on)
        tb.layout().invalidate()
        if on:
            self._fold_saves = before - tb.sizeHint().width()

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        self._reflow_toolbars()

    def showEvent(self, ev) -> None:  # noqa: N802
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self._reflow_toolbars)

    def _toolbar(self) -> None:
        self._toolbars: list = []
        tb = self._new_toolbar("windows")
        act = tb.addAction("🖧 儀器伺服器", self.open_server)
        act.setToolTip("連線 / 新增 / 直接控制儀器、驅動測試（Labber Instrument Server）")
        a = tb.addAction("📡 即時數據", self.popout_live)
        a.setToolTip("把右邊的即時圖、電磁鐵控制、參數設置一起拿到獨立視窗（例如放第二個螢幕）；關閉就放回主視窗")
        a = tb.addAction("🎛 儀器參數", self.show_channels)
        a.setToolTip("所有儀器的參數列表：取值、設定值、拖到流程圖建立節點")
        a = tb.addAction("📈 量測監控", self.show_measure_window)
        a.setToolTip("量測進度、曲線、2D 影像、暫停 / 停止（開始量測時會自動彈出）")
        self._window_acts = list(tb.actions())
        fold = self._menu_button(tb, "視窗 ▾", "儀器伺服器、即時數據、儀器參數、量測監控")       # 視窗不夠寬時代替上面四個
        for a in self._window_acts:                        # 同一個動作藏起來時選單裡也看不到：選單用自己的
            fold.addAction(a.text(), a.trigger).setToolTip(a.toolTip())
        self._fold_act = tb.actions()[-1]
        self._fold_act.setVisible(False)
        self._fold_saves = 0

        tb = self._new_toolbar("scheme")
        menu = self._menu_button(tb, "方案 ▾", "新方案、開啟、最近的方案、另存")
        self._shortcut(menu.addAction("新方案", self.new_scheme), "Ctrl+N")
        self._shortcut(menu.addAction("開啟…", self.open_scheme), "Ctrl+O")
        self.recent_menu = menu.addMenu("最近的方案")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        menu.addSeparator()
        menu.addAction("另存…", lambda: self.save_scheme(ask=True))
        menu.addAction("存成範本…", self.save_as_template)
        menu = self._menu_button(tb, "範本 ▾", "現成的量測流程：選一個就載入成目前的方案")
        menu.aboutToShow.connect(lambda menu=menu: self._fill_templates(menu))
        tb.addAction("儲存", self.save_scheme).setShortcut("Ctrl+S")
        tb.addAction("復原", self.doc.undo).setShortcut("Ctrl+Z")
        tb.addAction("重做", self.doc.redo).setShortcut("Ctrl+Y")

        tb = self._new_toolbar("run")
        tb.addWidget(QtWidgets.QLabel(" 方案名稱 "))
        self.name = QtWidgets.QLineEdit()
        self.name.setMinimumWidth(130)
        self.name.setMaximumWidth(360)
        self.name.editingFinished.connect(self._rename)
        tb.addWidget(self.name)
        self._remote_target_widget(tb)
        # 開始量測：自己建立按鈕（主要動作的藍色樣式），不從工具列取回 Qt 內部建立的按鈕
        self.act_run = QtGui.QAction(RUN_TEXT, self)
        self.act_run.setShortcut("F5")
        self.act_run.triggered.connect(self.start_measurement)
        self.run_btn = QtWidgets.QToolButton()
        self.run_btn.setDefaultAction(self.act_run)
        self.run_btn.setProperty("primary", True)
        tb.addWidget(self.run_btn)

        tb = self._new_toolbar("app")
        spacer = QtWidgets.QWidget()
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)
        mode = QtWidgets.QLabel("模擬模式" if self.station.simulate else "實機")
        mode.setStyleSheet("background:%s; color:white; border-radius:4px; padding:2px 8px; font-weight:600;"
                           % ("#f08c00" if self.station.simulate else "#2b8a3e"))
        tb.addWidget(mode)
        self.act_theme = theme.make_toggle_action(self)
        tb.addAction(self.act_theme)
        self.domain_switch = DomainSwitch(self.domain.key)
        self.domain_switch.chosen.connect(self.set_domain)
        tb.addWidget(self.domain_switch)
        self._tools_menu(self._menu_button(tb, "工具 ▾", "量完之後的分析、校正、歸檔，以及看其他電腦"))
        self._settings_menu(self._menu_button(tb, "設定 ▾", "說明與教學、模擬模式、自動連線、Hub、版本"))
        pl = QtWidgets.QToolButton()
        pl.setText("平台 ▾")
        pl.setToolTip("量子工程平台：登入、標籤與論文、數據目錄")
        pl.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        pl.setMenu(self._platform_menu())
        tb.addWidget(pl)

    def _menu_button(self, tb: QtWidgets.QToolBar, text: str, tip: str) -> QtWidgets.QMenu:
        b = QtWidgets.QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(b)
        menu.setToolTipsVisible(True)
        b.setMenu(menu)
        tb.addWidget(b)
        return menu

    def _shortcut(self, a: QtGui.QAction, keys: str) -> None:
        """選單沒打開時快捷鍵也要有用：動作同時掛在主視窗上。"""
        a.setShortcut(keys)
        self.addAction(a)

    def _tools_menu(self, m: QtWidgets.QMenu) -> None:
        a = m.addAction("📊 整批分析（τ、零點、分裂隨掃描軸）…", self.open_batch)
        a.setObjectName("actBatch")
        m.addAction("🧲 磁場校正（YIG 共振）…", self.open_field_calibration)
        a = m.addAction("📦 專題歸檔…", self.open_archive)
        a.setToolTip("選數據檔或整個資料夾，複製到 NAS 數據集散地／專案（保留日期資料夾）")
        m.addSeparator()
        m.addAction("Lab Control Monitor（所有節點與儀器）…", self._open_monitor)
        m.addAction("開啟 Hub 監控網頁", self._open_hub_web)

    def _settings_menu(self, m: QtWidgets.QMenu) -> None:
        from ....settings import setting
        from ..tour import TITLES

        m.addAction("📖 說明…\tF1", self.open_help)          # 1.0.36：說明（每章可以一鍵複製成 Markdown 問 AI）
        QtGui.QShortcut(QtGui.QKeySequence("F1"), self, self.open_help)
        sub = m.addMenu("🎓 新手教學")                         # 在畫面上一步一步標出來
        for key, title in TITLES.items():
            sub.addAction(title, lambda key=key: self.start_tour(key))
        m.addSeparator()
        m.addMenu(theme.make_menu(m))
        self.act_auto = self._check(m, "🔌 開啟時自動連線儀器", "actAutoConnect", bool(setting("server.auto_connect", [])),
                                    self._set_auto_connect, "下次打開 Lab Control 就自動連好（只讀狀態，不會開輸出）")
        # 1.0.41：模擬模式、排錯模式的開關放在設定裡（使用者 2026-12-13）；打勾 = 目前是模擬模式
        self.act_sim = self._check(m, "🧪 模擬模式（沒接儀器也能操作；重新開啟後生效）", "actSimulate",
                                   bool(self.station.simulate), self._set_simulate)
        self.act_ts = self._check(m, "🩺 排錯模式（量測異常偵測；平常不用開）", "actTroubleshoot",
                                  bool(setting("measure.troubleshoot", False)), self._set_troubleshoot,
                                  "打開後每次量測：記錄每點時間分解、檢查 VNA 多開的非量測 port、"
                                  "提示特別慢的點與數據異常（只寫訊息，不改儀器設定）")
        self.act_sounds = m.addAction("🔔 提示音…（匯入自己的音檔）", self.open_sounds)    # 1.0.41
        self.act_sounds.setObjectName("actSounds")
        m.addSeparator()
        self._node_action(m)
        from .... import autostart

        try:
            on = autostart.is_enabled()
        except Exception:  # noqa: BLE001
            on = None
        a = self._check(m, "量測電腦：開機自動開啟並上線", "actAutostart", bool(on), self._set_autostart,
                        "登入這台電腦時自動開啟 Lab Control（視窗縮小）並以量測節點上線")
        a.setEnabled(on is not None)
        a = m.addAction("🔁 量測電腦對應…", self.edit_node_map)
        a.setToolTip("設定每台量測電腦的電磁鐵組 / VNA（方案換到另一台執行時依序對應），以及儀器接在哪台（instruments.yaml node:）")
        m.addAction("Hub 連線設定…", self._open_hub_settings)
        m.addAction("重新連線 Hub", lambda: self.remote.find())
        m.addAction("請所有較舊的節點更新", lambda: self.remote.auto_update())
        m.addSeparator()
        sub = m.addMenu("設定檔")
        sub.addAction("開啟設定資料夾（LAB）", lambda: open_folder(lab_home()))
        sub.addAction("編輯 settings.yaml", lambda: open_folder(lab_path("settings.yaml")))
        sub.addAction("編輯 instruments.yaml", lambda: open_folder(lab_path("instruments.yaml")))
        sub.addAction("重新載入設定", self.reload_lab)
        m.addAction("版本檢查…", lambda: self.updates.show_dialog())
        m.addAction("下載頁（給新電腦裝量測 / 讀檔）", self._open_download_page)
        m.addAction(f"關於 {APP_NAME}", self.about)

    @staticmethod
    def _check(m: QtWidgets.QMenu, text: str, name: str, on: bool, fn, tip: str = "") -> QtGui.QAction:
        a = m.addAction(text)
        a.setObjectName(name)
        a.setCheckable(True)
        a.setChecked(on)
        if tip:
            a.setToolTip(tip)
        a.toggled.connect(fn)
        return a

    def _platform_menu(self) -> QtWidgets.QMenu:
        m = QtWidgets.QMenu(self)
        m.aboutToShow.connect(lambda: self.platform._fill_menu(m))
        return m

    # ---- 拖放數據檔 → 套用設定 ---------------------------------------------------
    def dragEnterEvent(self, ev: QtGui.QDragEnterEvent) -> None:  # noqa: N802
        if self.platform.accepts(ev.mimeData()):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev) -> None:  # noqa: N802
        if self.platform.accepts(ev.mimeData()):
            ev.acceptProposedAction()

    def dropEvent(self, ev: QtGui.QDropEvent) -> None:  # noqa: N802
        if self.platform.accepts(ev.mimeData()):
            ev.acceptProposedAction()
            self.platform.drop(ev.mimeData(), "主視窗")

    def _fill_templates(self, menu: QtWidgets.QMenu) -> None:
        menu.clear()
        items = list(TEMPLATES.items())
        p = self.project_sync.project()
        if p:
            menu.addSection(f"專案「{p.get('name') or p['id']}」的範本")
        for key, (label, fn) in items:
            a = menu.addAction(label, lambda k=key: self.project_sync.load_template(k))
            a.setCheckable(True)
            a.setChecked(key == base_template(self.doc.scheme.template))
        if not items:
            menu.addAction("（LAB/templates 沒有範本）").setEnabled(False)
        menu.addSeparator()
        menu.addAction("把目前方案存成範本…", self.save_as_template)
        menu.addAction("開啟範本資料夾", lambda: open_folder(lab_path("templates")))

    def _rename(self) -> None:
        name = self.name.text().strip()
        if name and name != self.doc.scheme.name:
            self.doc.mutate(lambda s: setattr(s, "name", name), origin=self)

    def _refresh(self, preview: bool = True) -> None:
        r = self.doc.result
        if not self.name.hasFocus():
            self.name.setText(self.doc.scheme.name)
        self.setWindowTitle(f"{APP_NAME} {__version__} — {self.doc.scheme.name}{' *' if self.doc.dirty else ''}")
        self._show_run_state()
        self.monitor.b_start.setEnabled(r.ok and not self.monitor.busy)
        if preview:
            self.monitor.set_preview(r)
        if not self.monitor.busy:                              # 1.0.36：監控的條件觸發開關跟著方案
            self.monitor.set_trigger_config(self.files._trig_config(), self.files.trigger_channels())
        err = sum(1 for i in r.issues if i.level == "error")
        self.status.setText((f"✖ {err} 個錯誤：<a href='issues' style='color:{theme.c('accent')}'>看是哪裡</a>" if err else
                             f"✔ 可以執行　·　{r.total_points:,} 點，約 {format_duration(r.est_seconds)}")
                            + (f"　·　{self.doc.path}" if self.doc.path else "　·　方案還沒存檔"))
        self.status.setToolTip(f"設定資料夾 {lab_home()}")

    def show_issues(self) -> None:
        """跳到「檢查與估時」；流程圖同時選到第一個有問題的方塊。"""
        bad = next((i.block_id for i in self.doc.result.issues if i.level == "error" and i.block_id), None)
        if bad:
            self.doc.select(bad)
        self.files.setCurrentIndex(2)

    def _show_run_state(self) -> None:
        """「▶ 開始量測」：量測中變成進度，按下去是打開量測監控。"""
        busy, p = self.monitor.busy, self.monitor.progress
        self.act_run.setText(f"📈 量測中 {100 * p.value() // max(1, p.maximum())}%" if busy else RUN_TEXT)
        self.act_run.setToolTip("打開量測監控（暫停、結束在那裡）" if busy else "開始量測（F5）")
        self.act_run.setEnabled(busy or self.doc.result.ok)

    # ---- 檔案 ---------------------------------------------------------------
    def _confirm_discard(self) -> bool:
        if not self.doc.dirty:
            return True
        r = self._ask_save(f"方案「{self.doc.scheme.name}」改過還沒儲存，要先存起來嗎？")
        if r == "save":
            self.save_scheme()
            return not self.doc.dirty                    # 選檔名時取消 = 不要繼續
        return r == "discard"

    def _ask_save(self, text: str) -> str:
        """→ "save" / "discard" / "cancel"。"""
        B = QtWidgets.QMessageBox.StandardButton
        r = QtWidgets.QMessageBox.question(self, "還沒儲存", text, B.Save | B.Discard | B.Cancel, B.Save)
        return "save" if r == B.Save else "discard" if r in (B.Discard, B.Yes) else "cancel"

    # ---- 最近的方案、視窗大小與分隔位置（LAB/live_ui.json，每台電腦自己的）--------------------------
    def _remember(self, path) -> None:
        ui = self.live.vna.ui
        path = str(Path(path).resolve())
        ui.save(recent_schemes=[path, *(p for p in ui.load().get("recent_schemes") or [] if p != path)][:RECENT])

    def _fill_recent(self) -> None:
        m = self.recent_menu
        m.clear()
        paths = [p for p in self.live.vna.ui.load().get("recent_schemes") or [] if Path(p).is_file()]
        for p in paths:
            a = m.addAction(Path(p).name.removesuffix(".scheme.yaml"), lambda p=p: self.open_scheme(p))
            a.setToolTip(p)
        if not paths:
            m.addAction("（還沒有開過或存過方案）").setEnabled(False)

    def restore_layout(self) -> None:
        """放回上次關閉時的視窗大小與分隔位置；之後關閉時會記下來。"""
        self._keep_layout = True
        d = self.live.vna.ui.load().get("window") or {}
        if d.get("layout") != LAYOUT:
            return

        def raw(key: str) -> QtCore.QByteArray:
            return QtCore.QByteArray.fromBase64(str(d.get(key, "")).encode())
        self.restoreGeometry(raw("geometry"))
        for key, sp in self._splitters.items():
            sp.restoreState(raw(key))

    def _save_layout(self) -> None:
        if self._keep_layout and not self.isMinimized():
            d = {k: bytes(sp.saveState().toBase64()).decode() for k, sp in self._splitters.items()}
            self.live.vna.ui.save(window={"layout": LAYOUT, "geometry": bytes(self.saveGeometry().toBase64()).decode(), **d})

    def open_archive(self, sources=None) -> None:
        from ..archive_dialog import ArchiveDialog

        ArchiveDialog(self, project=self.files.current_project() or None, sources=sources).exec()

    def local_lab_node(self):
        """這台電腦在「量測電腦對應」裡是哪一台（LAB-1 / LAB-2…）；不是 → None。"""
        from ....core.nodes import my_names
        from ....scheme.remap import current_node

        return current_node(self.doc.roles, my_names())

    def edit_node_map(self) -> None:
        """0.0.32：量測電腦對應（settings.yaml lab_nodes、instruments.yaml node:）。"""
        from ....scheme.remap import role_lists
        from ....settings import setting
        from ..node_map_dialog import edit_node_map

        path = self.station.config_path or lab_path(setting("app.instruments_file", "instruments.yaml"))
        res = edit_node_map(self, path)
        if res is None:
            return
        conf = dict(self.station.config.get("instruments") or {})
        try:
            import yaml

            conf = dict((yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("instruments") or conf)
        except Exception:  # noqa: BLE001
            pass
        self.doc.roles = role_lists(conf, res["lab_nodes"])
        if not getattr(self, "remote_target", None):
            self.doc.run_node = self.local_lab_node()
        self.doc.remap()
        msg = "✔ 量測電腦對應已儲存"
        if res.get("changed"):
            msg += f"；instruments.yaml 已更新（{'、'.join(res['changed'])}），重新開啟 Lab Control 後儀器清單生效"
        self.statusBar().showMessage(msg, 12000)

    def rename_magnet_group(self, ref: str) -> None:
        """0.0.31：改電磁鐵組的顯示名稱（instruments.yaml 的 label；流程圖、資料軸名稱都用它）。"""
        from ....core.config import set_instrument_label

        t = self.doc.catalog.target(ref)
        cur = t.label if t else ref
        name, ok = QtWidgets.QInputDialog.getText(self, "電磁鐵組名稱", f"{ref} 的名稱：", text=cur)
        name = (name or "").strip()
        if not ok or not name or name == cur:
            return
        if getattr(self, "remote_target", None):
            QtWidgets.QMessageBox.information(self, "電磁鐵組名稱", "請在那台量測電腦上改（它的 instruments.yaml）。")
            return
        from ....settings import setting

        path = lab_path(setting("app.instruments_file", "instruments.yaml"))
        try:
            path.write_text(set_instrument_label(path.read_text(encoding="utf-8"), ref, name), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "電磁鐵組名稱", f"無法修改 instruments.yaml：{e}")
            return
        inst = self.station.instruments.get(ref)
        if inst is not None:
            inst.options["label"] = name
        self.doc.set_catalog(build_catalog(self.station))
        self.statusBar().showMessage(f"✔ {ref} 改名為「{name}」（instruments.yaml）", 8000)

    def _remapped(self, m: dict) -> None:
        txt = "、".join(f"{a}→{b}" for a, b in m.items())
        if hasattr(self, "statusBar"):
            self.statusBar().showMessage(f"🔁 方案的儀器換成這台的：{txt}", 10000)

    def _load_scheme(self, scheme: Scheme, path: Optional[str]) -> None:
        want = domain_of(scheme, self.doc.catalog)          # SHFQC 的方案開在時域介面、VNA 的開在頻域介面
        if want is not None and want != self.domain.key and not self.set_domain(want):
            return
        if self._confirm_discard():
            self.doc.replace_scheme(scheme, path)
            self.flow.view.fit_all()

    # ---- 頻域 / 時域 --------------------------------------------------------------
    def set_domain(self, key: str) -> bool:
        """切換量測介面：各自的方案（含未儲存的修改與復原紀錄）收起來 / 放回，即時圖與參數換成那種儀器。"""
        if key == self.domain.key:
            return True
        if self.monitor.busy:
            self.domain_switch.set_current(self.domain.key)
            self.statusBar().showMessage("量測進行中，量完再切換頻域 / 時域", 8000)
            return False
        self.files.commit_edits()
        self.project_sync.settle()
        project = self.project_sync.project()
        self._domain_docs[self.domain.key] = self.doc.state()
        self.domain = DOMAINS[key]
        self.doc.domain = key
        saved = self._domain_docs.pop(key, None)
        first = None
        with self.project_sync.paused():
            if saved is not None:
                self.doc.restore(saved)
            else:                                            # 第一次切過來：同樣的預設範本，量測換成這個領域的儀器
                first = default_template()
                first = adapt_template(first, self.doc.catalog, key) if first is not None else None
                self.doc.replace_scheme(first or Scheme("新量測方案"))
        self.live.set_kind(self.domain.kind)
        self._show_domain()
        self.flow.view.fit_all()
        self.live.vna.ui.save(domain=key)
        if first is not None and project:                    # 有選專案：開那個專案自己的版本
            self.project_sync.load_template(base_template(first.template), project)
        if saved is None and first is None and not self.doc.measurers():
            self.statusBar().showMessage(f"這台的儀器清單沒有 {self.domain.device}：到「儀器伺服器」新增後就能用", 12000)
        return True

    def _show_domain(self) -> None:
        self.domain_switch.set_current(self.domain.key)
        dev = self.domain.device
        for panel, title in ((self.plot_panel, f"{dev} 即時量測"), (self.param_panel, f"{dev} 參數設置")):
            panel.findChild(QtWidgets.QLabel, "paneltitle").setText(title)
        self._show_live_note()

    def _show_live_note(self) -> None:
        self.plot_panel.findChild(QtWidgets.QLabel, "panelsub").setText(self.live.vna.note())

    def domain_template(self, key: str) -> Optional[Scheme]:
        """範本在目前領域的版本；時域但這台沒有 SHFQC+ → 提示並回傳 None。"""
        s = adapt_template(load_template(key), self.doc.catalog, self.domain.key)
        if s is None:
            QtWidgets.QMessageBox.information(self, "範本", f"這台的儀器清單沒有 {self.domain.device}：\n"
                                              "先到「🖧 儀器伺服器 → 新增儀器」加入，再開範本。")
        return s

    def _other_dirty(self) -> list:
        """另一個領域收起來、還沒存的方案。"""
        return [(DOMAINS[k], st) for k, st in self._domain_docs.items() if st["dirty"]]

    def new_scheme(self) -> None:
        self._load_scheme(Scheme("新量測方案"), None)

    def open_scheme(self, path: str = "") -> None:
        if not path:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "開啟方案", str(lab_path("schemes")),
                                                            "量測方案 (*.yaml *.yml)")
        if path:
            try:
                self._load_scheme(Scheme.load(path), path)
                self._remember(path)
            except Exception as e:  # noqa: BLE001
                QtWidgets.QMessageBox.critical(self, "開啟失敗", str(e))

    def save_scheme(self, ask: bool = False) -> None:
        self.files.commit_edits()
        path = self.doc.path
        if ask or not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "儲存方案", str(lab_path("schemes", f"{self.doc.scheme.name}.scheme.yaml")), "量測方案 (*.yaml)")
            if not path:
                return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.doc.scheme.save(path)
        self.doc.path = path
        self.doc.dirty = False
        self._remember(path)
        self._refresh()
        self.statusBar().showMessage(f"✔ 已儲存方案 {path}", 8000)

    def save_as_template(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "存成範本", "範本檔名（英數字）：", text="my_template")
        if ok and name.strip():
            path = lab_path("templates", f"{name.strip()}.scheme.yaml")
            path.parent.mkdir(parents=True, exist_ok=True)
            self.doc.scheme.save(path)

    def reload_lab(self) -> None:
        from ....settings import reload

        reload()
        theme.apply()                       # settings.yaml app.theme 可能改了
        self.doc.set_catalog(build_catalog(self.station))
        self.channels.rebuild()
        QtWidgets.QMessageBox.information(self, "已重新載入", "settings.yaml 已重新載入。\n"
                                          "instruments.yaml 的變更請重新開啟 Lab Control 生效。")

    def _save_setting(self, key: str, value) -> bool:
        from ....settings import settings

        st = settings()
        st.set(key, value)
        try:
            st.save()
            return True
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "設定", f"無法寫入 settings.yaml：{e}")
            return False

    def _set_simulate(self, on: bool) -> None:
        """1.0.41：模擬模式切換——存進 settings.yaml app.simulate，重新開啟 Lab Control 後生效。"""
        if self.monitor.busy:
            QtWidgets.QMessageBox.information(self, "模擬模式", "量測進行中，結束後再切換。")
            self.act_sim.blockSignals(True)
            self.act_sim.setChecked(not on)
            self.act_sim.blockSignals(False)
            return
        if not self._save_setting("app.simulate", bool(on)):
            return
        note = ""
        try:
            import yaml

            from ....settings import setting

            raw = yaml.safe_load(lab_path(setting("app.instruments_file", "instruments.yaml"))
                                 .read_text(encoding="utf-8")) or {}
            if "simulate" in raw:
                note = (f"\n\n⚠️ instruments.yaml 裡也寫了 simulate: {raw['simulate']}，它優先；"
                        "要用這裡的開關，請刪掉 instruments.yaml 的那一行。")
        except Exception:  # noqa: BLE001
            pass
        if bool(on) == bool(self.station.simulate) and not note:
            self.statusBar().showMessage("✔ 已存好；目前就是" + ("模擬模式" if on else "實機模式"), 8000)
            return
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("模擬模式")
        box.setText(("下次開啟 Lab Control 時使用模擬儀器（不連任何實機）。" if on else
                     "下次開啟 Lab Control 時連接實際儀器。") + "\n要現在重新開啟嗎？" + note)
        b_now = box.addButton("現在重新開啟", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("稍後", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is b_now:
            self.restart_app()

    def restart_app(self) -> None:
        """關閉（照常會問未存的方案 / 量測中）→ 關成功才再開一個 Lab Control。"""
        import sys

        self.close()
        if self.isVisible():                      # 使用者取消關閉
            return
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        QtCore.QProcess.startDetached(sys.executable, list(args))
        QtWidgets.QApplication.instance().quit()

    def open_sounds(self) -> None:
        from ..sound_dialog import SoundManager

        dlg = SoundManager(self)
        dlg.exec()

    def _set_troubleshoot(self, on: bool) -> None:
        """1.0.41：排錯模式——下一次開始量測起生效（量測中切換不影響這次）。"""
        self._save_setting("measure.troubleshoot", bool(on))
        self.statusBar().showMessage(
            "🩺 排錯模式已打開：下次開始量測起，訊息裡會有每點時間、多開的 port 與數據異常提示" if on
            else "排錯模式已關閉", 10000)

    def _set_autostart(self, on: bool) -> None:
        from .... import autostart

        try:
            autostart.set_enabled(on)
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "開機自動開啟", f"設定失敗：{e}")
            return
        if on and not self.act_node.isChecked():
            self.act_node.setChecked(True)              # 量測電腦：現在也上線
        self.statusBar().showMessage("✔ 登入電腦時會自動開啟 Lab Control 並以量測節點上線" if on else
                                     "已關閉開機自動開啟", 10000)

    def _open_download_page(self) -> None:
        from ....integrations.reader import download_page

        url = download_page()
        if url:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))

    def open_help(self) -> None:
        """1.0.36：📖 說明視窗（只開一個；再按一次拉到最前面）。"""
        from ..help_dialog import HelpWindow

        w = getattr(self, "_help", None)
        if w is None:
            w = self._help = HelpWindow(self, version=__version__)
        w.show()
        w.raise_()
        w.activateWindow()

    def start_tour(self, which: str = "main") -> None:
        """🎓 新手教學：畫面變暗、一步一步標出要看的地方。"""
        from ..tour import SEEN, Tour

        if self.monitor.busy:
            self.statusBar().showMessage("量測進行中，量完再看教學", 8000)
            return
        old = getattr(self, "_tour", None)
        if old is not None:
            old.stop()
        self.live.vna.ui.save(**{SEEN: True})
        self.raise_()
        self.activateWindow()
        self._tour = Tour(self, which)
        self._tour.finished.connect(lambda: setattr(self, "_tour", None))
        self._tour.start()

    def offer_tour(self) -> None:
        """這台電腦第一次開：右下角問要不要看教學（只問一次）。"""
        from ..tour import SEEN, Offer

        if not self.isVisible() or self.isMinimized() or self.live.vna.ui.load().get(SEEN):
            return
        self._offer = Offer(self, self.start_tour, lambda: self.live.vna.ui.save(**{SEEN: True}))

    def about(self) -> None:
        QtWidgets.QMessageBox.about(self, APP_NAME, f"<b>{APP_NAME}</b> {__version__}<br>"
                                    f"設定資料夾：{lab_home()}<br>"
                                    f"{'模擬模式' if self.station.simulate else '實機模式'}")

    # ---- 執行 ---------------------------------------------------------------
    def _triggers_edited(self, cfg) -> None:
        """1.0.36：在量測監控改了條件觸發 → 寫回方案（下次量測也用這組）。"""
        def fn(s):
            if cfg is None:
                s.run.pop("triggers", None)
            else:
                s.run["triggers"] = dict(cfg)
        self.doc.mutate(fn, origin=self)

    def start_measurement(self) -> None:
        if self.monitor.busy:                        # 量測中按「📈 量測中」（或 F5）：看進度
            self.show_measure_window()
            return
        self.files.commit_edits()                    # 檔名等欄位打完沒按 Enter 也算數
        self.flow.record.commit_edits()
        self.monitor.set_trigger_config(self.files._trig_config(), self.files.trigger_channels())
        r = self.doc.result
        if not r.ok:
            self.show_issues()
            QtWidgets.QMessageBox.warning(self, "無法開始", "方案有錯誤，請看左下「檢查與估時」。")
            return
        if not self._check_input_range():
            return
        if self.remote_target is not None:
            self._start_remote()
            return
        self._check_outputs(self._start_local)

    def _check_input_range(self) -> bool:
        """SHFQC：輸入範圍比輸出功率低就先問（主量測與背景都看）；取消 → False。"""
        r = self.doc.result
        low = [x for stage in [r, *r.post] for x in stage.low_inputs]
        what = input_range.ask(self, low)
        if what == input_range.MATCH:
            self.doc.mutate(lambda s: raise_input(s, low))
        return bool(what)

    def _check_outputs(self, start) -> None:
        """輸出關著就先問：不然整個晚上量到的都是雜訊，或電流根本沒有出來。"""
        off = compare.outputs_off(self.doc.scheme, self.station)
        if not off:
            start()
            return
        rf = [(n, label) for n, label, measure in off if measure]
        power = [label for _n, label, measure in off if not measure]
        text = []
        if rf:
            text.append(f"{'、'.join(label for _n, label in rf)} 的 RF 輸出是關的，量到的會是雜訊。")
        if power:
            text.append(f"{'、'.join(power)} 的輸出是關的，電流不會流過電磁鐵。要用的話先取消，"
                        "在右下「電磁鐵控制」按「⏻ 輸出」打開。")
        options = [("on", "打開 RF 再開始")] if rf and not power else []
        what = choose(self, "輸出沒有打開", "\n\n".join(text), [*options, ("go", "照樣開始")])
        if what == "go":
            start()
        elif what == "on":
            from ..worker import run_bg

            run_bg(lambda: [self.station.parameter(f"{n}.output").set(True) for n, _label in rf],
                   lambda _r: (self.live.vna.read_params(), start()),
                   lambda m: QtWidgets.QMessageBox.warning(self, "無法打開 RF", m))

    def _start_local(self) -> None:
        r = self.doc.result
        if self.monitor.busy or not r.ok:
            return
        try:
            exp = r.experiment(self.station)
            out = exp.plan_output(root=self.root)
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "無法開始", str(e))
            return
        target = out.folder / out.file_name
        if out.collision == "overwrite" and target.exists():
            q = QtWidgets.QMessageBox.question(self, "檔案已存在", f"{target}\n已存在，確定要覆寫？")
            if q != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self.monitor.run(exp, out)
        self.show_measure_tab()
        self._refresh(preview=False)

    def open_server(self):
        from ..server import InstrumentServerWindow

        if self.server is None:
            self.server = InstrumentServerWindow(self.station)
            self.server.remote = self.remote
            self.remote.registry_changed.connect(self.server.refresh)
        self.server.show()
        self.server.raise_()
        self.server.activateWindow()
        return self.server

    # ---- 即時數據 / 量測監控（獨立視窗）------------------------------------------------------
    def show_measure_window(self) -> None:
        self.measure_window.setWindowTitle(f"量測監控 — {self.doc.scheme.name} — {APP_NAME}")
        self.measure_window.open()

    show_measure_tab = show_measure_window          # 舊名稱（遠端量測開始時呼叫）

    def _sync_busy(self) -> None:
        busy = bool(self.monitor.busy)
        self._show_run_state()
        if busy != self._was_busy:
            self._was_busy = busy
            self.live.set_busy(busy)
            self.b_connect_all.setEnabled(not busy)
            self.domain_switch.setEnabled(not busy)
            if not busy:
                self.flow.record.refresh()              # 量測改過儀器設定：重新讀目前的值
            if busy:
                self.show_measure_window()

    def _result_action(self, what: str, path: str) -> None:
        if what == "folder":
            open_folder(Path(path).parent)
        elif what == "batch":
            self.open_batch(path)
        else:
            from ....integrations import lablogviewer

            try:
                if lablogviewer.open_file(Path(path)) == "missing":
                    raise FileNotFoundError("這台電腦還沒有裝讀檔程式（LabLogViewer）。\n"
                                            "可以從「設定 ▾ → 下載頁」安裝。")
            except Exception as e:  # noqa: BLE001
                QtWidgets.QMessageBox.information(self, "用讀檔程式開啟", str(e))

    def _set_auto_connect(self, on: bool) -> None:
        if self._save_setting("server.auto_connect", ["*"] if on else []):
            self.statusBar().showMessage("✔ 下次打開時會自動連線全部儀器" if on else "✔ 下次打開時不自動連線", 8000)

    def _show_shot(self, shot: dict, channels: list) -> None:
        vna = self.live.vna
        mine = [c for c in channels if c.vector and c.x_unit == "Hz" and str(c.source).split(".")[0] == vna.name and c.name in shot]
        if mine:
            vna.show_shot(mine[0].x_values, {c.name.split(" ")[-1]: shot[c.name] for c in mine}, "Hz")

    def popout_live(self) -> None:
        """「📡 即時數據」：右邊三格一起拿到獨立視窗（已經開著就叫到最前面）；關閉視窗會放回主視窗。"""
        self.live.set_docked(False)
        self.live_window.open()

    def show_channels(self) -> None:
        """「🎛 儀器參數」：全部儀器的參數列表。"""
        self.channels_window.open()

    def set_live_backend(self, backend, key: str, label: str) -> None:
        self.live.set_backend(backend, key, label)
        self.flow.record.set_source(backend, self.remote_mirror if getattr(backend, "remote", False) else self.station)
        self.live_window.setWindowTitle(f"即時數據（{label}）— {APP_NAME}")

    def open_field_calibration(self, magnet: str = "", path: str = "") -> None:
        """1.0.31：電磁鐵的磁場校正（YIG 共振反推）；預設帶最近一次的量測檔。"""
        from ..fieldcal_dialog import FieldCalDialog

        if not path:
            path = str(getattr(self, "_last_saved_nc", "") or "")
        dlg = FieldCalDialog(self.station, self, magnet=magnet, path=path or None)
        dlg.exec()

    def open_batch(self, path: str = "") -> None:
        """一個量測檔的每一點各擬合一次；預設帶最近一次的量測檔。不擋主視窗。"""
        from .batch_window import BatchWindow

        w = BatchWindow(self, path or str(getattr(self, "_last_saved_nc", "") or "") or None)
        w.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        w.show()

    def _instrument_connected(self, name) -> None:
        self._vna_traces_changed(name)
        self.flow.record.refresh_soon()

    def _vna_traces_changed(self, name) -> None:
        if getattr(self, "remote_target", None) is not None:
            return
        m = self.doc.catalog.measurer(name or "")
        inst = self.station.instruments.get(name or "")
        if m is None or inst is None or not hasattr(inst, "trace_list"):
            return
        try:
            now = list(inst.trace_list())
        except Exception:  # noqa: BLE001
            return
        if now != list(m.traces):
            self.doc.set_catalog(build_catalog(self.station))

    def _station_changed(self, p: dict) -> None:
        if (p or {}).get("action") == "rename" and p.get("old") and p.get("name"):
            self._rename_in_doc(str(p["old"]), str(p["name"]))
        self._instruments_changed()

    def _rename_in_doc(self, old: str, new: str) -> None:
        """1.0.33：儀器改名 → 目前開著的方案裡用到的地方也改（存檔的方案在 core/rename_refs.py 改）。"""
        from ....core.rename_refs import rename_scheme

        for st in self._domain_docs.values():
            rename_scheme(st["scheme"], old, new)
        try:
            if self.doc.mutate(lambda sch: rename_scheme(sch, old, new)):
                self.statusBar().showMessage(f"目前的方案：{old} 已改成 {new}", 8000)
        except Exception:  # noqa: BLE001
            pass

    def _instruments_changed(self) -> None:
        """儀器伺服器新增 / 移除儀器後：重建儀器參數列表與方案檢查。"""
        self.local_channels.rebuild()
        if self.remote_target is None:
            self.doc.set_catalog(build_catalog(self.station))

    def handle_local_message(self, m: dict) -> None:
        """同一台電腦的其他程式（LabLogViewer「介面 → 量測」、`LabControl --apply 檔案`）送來的指令。"""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        QtWidgets.QApplication.alert(self, 2000)
        if m.get("cmd") == "apply" and m.get("path"):
            p = Path(str(m["path"]))
            if not p.is_file():
                QtWidgets.QMessageBox.warning(self, "套用設定", f"找不到數據檔：{p}")
                return
            if self.monitor.busy:
                QtWidgets.QMessageBox.information(self, "套用設定", "量測進行中：量完再套用設定。")
                return
            self.platform.apply_file(p)

    def closeEvent(self, ev: QtGui.QCloseEvent) -> None:
        if self.monitor.busy:
            q = QtWidgets.QMessageBox.question(self, "量測中", "量測進行中，確定要中斷並關閉？"
                                               "\n已經量到的點會存檔，電流會依設定斜坡回到停靠位置。")
            if q != QtWidgets.QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
            self.monitor.stop_all(60)
        if not self._confirm_discard():
            ev.ignore()
            return
        for d, st in self._other_dirty():
            q = self._ask_save(f"{d.label}介面的方案「{st['scheme'].name}」改過還沒儲存，要先存起來嗎？")
            if q == "save" and self.set_domain(d.key):
                self.save_scheme()
            if q == "cancel" or (q == "save" and self.doc.dirty):
                ev.ignore()
                return
        self._save_layout()
        self.monitor.wait_saved(60)                      # 剛量完、檔案還在寫
        if getattr(self, "local_link", None) is not None:
            self.local_link.stop()
        if getattr(self, "_drop_filter", None) is not None:
            QtWidgets.QApplication.instance().removeEventFilter(self._drop_filter)
        self._shutdown_remote()
        self.updates.stop()
        self.platform.close()
        self.live_window.close()
        self.measure_window.close()
        self.channels_window.close()
        self.live.vna.close_windows()
        self.monitor.close_bridge()
        self.st_bridge.close()
        if self.server is not None:
            self.server.close()
        ev.accept()
