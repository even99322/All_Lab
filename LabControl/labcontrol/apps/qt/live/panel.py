"""即時數據：電源群組、VNA 曲線、VNA 參數。本機或「執行於」的量測節點都用同一個畫面。

平常三塊各放在主視窗的一格（``set_slots`` ＋ ``set_docked(True)``）：右上曲線、右下電源群組與參數。
「📡 即時數據」把三塊一起拿到獨立視窗（左電源、右 VNA：上參數、下曲線）；關閉獨立視窗會放回主視窗。
"""
from __future__ import annotations

from typing import Optional

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ..worker import run_bg
from .dc_panel import DCGroupsPanel
from .vna_panel import KINDS, VNAPanel


class DockSlot(QtWidgets.QStackedWidget):
    """主視窗裡放即時數據其中一塊的位置；那一塊在獨立視窗時顯示「放回這裡」。"""

    back_requested = pyqtSignal()

    def __init__(self, what: str, parent=None) -> None:
        super().__init__(parent)
        self._home = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(self._home)
        lay.setContentsMargins(8, 6, 8, 6)
        self.addWidget(self._home)
        away = QtWidgets.QWidget()
        al = QtWidgets.QVBoxLayout(away)
        lab = QtWidgets.QLabel(f"{what}在「即時數據」獨立視窗中")
        lab.setProperty("role", "muted")
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lab.setWordWrap(True)
        self.b_back = QtWidgets.QPushButton("放回這裡")
        self.b_back.clicked.connect(self.back_requested.emit)
        al.addStretch(1)
        al.addWidget(lab)
        al.addWidget(self.b_back, 0, Qt.AlignmentFlag.AlignCenter)
        al.addStretch(1)
        self.addWidget(away)

    def put(self, w: QtWidgets.QWidget) -> None:
        self._home.layout().addWidget(w)
        w.show()
        self.setCurrentIndex(0)

    def show_away(self) -> None:
        self.setCurrentIndex(1)


class LivePanel(QtWidgets.QWidget):
    message = pyqtSignal(str)
    popout_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.backend = None
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        v.setSpacing(6)
        head = QtWidgets.QHBoxLayout()
        self.where = QtWidgets.QLabel("本機")
        self.where.setProperty("role", "h2")
        head.addWidget(self.where)
        self.banner = QtWidgets.QLabel("")
        self.banner.setProperty("role", "muted")
        head.addWidget(self.banner, 1)
        self.b_conn = QtWidgets.QPushButton("全部連線")
        self.b_conn.setToolTip("連線這台（或執行節點）群組內的所有儀器（唯讀，不改變輸出）")
        self.b_conn.clicked.connect(self.connect_all)
        self.b_reload = QtWidgets.QPushButton("重新讀取")
        self.b_reload.setToolTip("重新讀取電源與 VNA 清單")
        self.b_reload.clicked.connect(self.reload)
        self.b_pop = QtWidgets.QPushButton("⧉ 獨立視窗")
        self.b_pop.clicked.connect(self.popout_requested.emit)
        for b in (self.b_conn, self.b_reload, self.b_pop):
            head.addWidget(b)
        v.addLayout(head)
        self.split = split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        self.dc = DCGroupsPanel()
        self.vna = VNAPanel()
        dcw = QtWidgets.QWidget()
        dl = QtWidgets.QVBoxLayout(dcw)
        dl.setContentsMargins(0, 0, 4, 0)
        t = QtWidgets.QLabel("電源群組")
        t.setProperty("role", "muted")
        dl.addWidget(t)
        dl.addWidget(self.dc, 1)
        vw = QtWidgets.QWidget()
        vl = QtWidgets.QVBoxLayout(vw)
        vl.setContentsMargins(4, 0, 0, 0)
        t = QtWidgets.QLabel("VNA")                  # 時域介面改成 SHFQC+（set_kind）
        t.setProperty("role", "muted")
        self.vna_title = t
        vl.addWidget(t)
        vl.addWidget(self.vna, 1)
        self.dcw, self.vw = dcw, vw
        split.addWidget(dcw)
        split.addWidget(vw)
        split.setStretchFactor(0, 0)                 # 1.0.36：視窗變寬時多出來的給 VNA；電源欄維持記住的寬度
        split.setStretchFactor(1, 1)
        dcw.setMinimumWidth(460)
        split.setChildrenCollapsible(False)
        self._dc_width = self._saved_dc_width()
        split.splitterMoved.connect(lambda _pos, _i: self._save_dc_width())
        self._split_done = False
        v.addWidget(split, 1)
        self.msg = QtWidgets.QLabel("")
        self.msg.setProperty("role", "muted")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        for w in (self.dc, self.vna):
            w.message.connect(self._msg)
        self.vna.connect_requested.connect(self.connect_all)
        # 1.0.39：EP n 擬合記錄每一筆量測時各電源群組的目前值（master 那一台）
        self.vna.current_provider = lambda: [(g.get("name") or f"群組 {g.get('index', '')}",
                                              self.dc.levels.get(g["members"][0]) if g.get("members") else None)
                                             for g in self.dc.groups]
        self.refresh_timer = QtCore.QTimer(self)
        self.refresh_timer.timeout.connect(self._maybe_reload)
        self.refresh_timer.start(5000)
        self._last_conn: Optional[frozenset] = None
        self._bus = None
        self._soon = QtCore.QTimer(self)                     # 一次連好幾台：等最後一台再更新
        self._soon.setSingleShot(True)
        self._soon.timeout.connect(self._maybe_reload)
        self.docked = False
        self._slots: Optional[tuple] = None

    # ---- 放在主視窗 / 獨立視窗 ----------------------------------------------------------------
    def set_slots(self, plot: DockSlot, dc: DockSlot, params: DockSlot) -> None:
        """主視窗的三格：VNA 曲線、電源群組、VNA 參數。"""
        self._slots = (plot, dc, params)

    def set_docked(self, on: bool) -> None:
        """on：三塊放進主視窗的三格；off：放回這個面板（在獨立視窗裡看）。"""
        if self._slots is None or on == self.docked:
            return
        self.docked = bool(on)
        plot, dc, params = self._slots
        if on:
            dc.put(self.dc)
            plot.put(self.vna)
            params.put(self.vna.params_box)
            self.vna.set_detached(True)
        else:
            self.vna.set_detached(False)
            self.dcw.layout().addWidget(self.dc, 1)
            self.vw.layout().addWidget(self.vna, 1)
            self.dc.show()
            self.vna.show()
            for s in self._slots:
                s.show_away()

    def _on_screen(self) -> bool:
        return any(w.isVisible() and not w.window().isMinimized() for w in (self, self.dc, self.vna))

    # ---- 1.0.36：電源欄的寬度記在這台電腦（LAB/live_prefs.json dc_width，預設 500）-------------------------
    def _saved_dc_width(self) -> int:
        import json

        from ....paths import lab_path
        try:
            return int(json.loads(lab_path("live_prefs.json").read_text(encoding="utf-8")).get("dc_width") or 500)
        except (OSError, ValueError, TypeError):
            return 500

    def _save_dc_width(self) -> None:
        import json

        from ....paths import lab_path
        w = self.split.sizes()[0]
        if w <= 0:
            return
        self._dc_width = w
        f = lab_path("live_prefs.json")
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            d = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            d = {}
        d["dc_width"] = int(w)
        try:
            f.write_text(json.dumps(d), encoding="utf-8")
        except OSError:
            pass

    def resizeEvent(self, ev) -> None:
        """第一次大到放得下記住的寬度時套用一次（太早套用會被版面縮回去）。"""
        super().resizeEvent(ev)
        if not self._split_done and not self.dcw.isHidden() and self.split.width() >= self._dc_width + 300:
            self._split_done = True
            QtCore.QTimer.singleShot(0, self._apply_dc_width)

    def _apply_dc_width(self) -> None:
        total = sum(self.split.sizes()) or self.split.width()
        w = max(self.dcw.minimumWidth(), min(self._dc_width, total - 300))
        self.split.setSizes([w, max(300, total - w)])

    def set_compact(self, on: bool) -> None:
        """嵌在主視窗：只顯示 VNA 的 dB 曲線與「量測 / 循環」；電源群組、VNA 參數等在「⧉ 獨立視窗」。"""
        self.compact = bool(on)
        self.dcw.setVisible(not on)
        self.vna_title.setVisible(not on)
        self.vna.set_compact(on)
        self.b_conn.setVisible(not on)

    def set_kind(self, kind: str) -> None:
        """頻域介面看 VNA、時域介面看 SHFQC+。"""
        self.vna_title.setText(KINDS[kind][0])
        self.vna.set_kind(kind)

    def _msg(self, m: str) -> None:
        self.msg.setText(m)
        self.message.emit(m)

    def set_backend(self, backend, key: str, label: str) -> None:
        self.backend = backend
        self.where.setText(label)
        self._last_conn = None
        st = getattr(backend, "station", None)               # 本機：一連上（不管從哪裡連）就更新，不等下一次輪詢
        if st is not None and st.bus is not self._bus:
            from ..bridge import QtEventBridge

            self._bus = st.bus
            self._bridge = QtEventBridge(st.bus, "instrument.*", parent=self)
            for topic in ("instrument.connected", "instrument.closed"):
                self._bridge.on(topic, lambda _p: self._soon.start(400))
        self.dc.set_backend(backend, key)
        self.vna.set_backend(backend)

    def reload(self) -> None:
        self.dc.reload()
        self.vna.reload()

    def _maybe_reload(self) -> None:
        """儀器連線 / 斷線後自動更新清單（只顯示已連線的電源與 VNA）。"""
        be = self.backend
        if be is None or not self._on_screen():
            return

        def ok(names):
            names = frozenset(names)
            if names != (self._last_conn or frozenset()):     # 第一次就已經連著（從儀器伺服器、或開始量測時連的）也要列出來
                self.reload()
            self._last_conn = names
        run_bg(lambda: [i["name"] for i in be.instruments() if i.get("connected")], ok, lambda _m: None)

    def connect_all(self) -> None:
        be = self.backend
        if be is None:
            return
        self._msg("連線所有儀器（唯讀）…")

        def ok(res):
            bad = {k: v for k, v in (res or {}).items() if v}
            self._msg(f"✔ 連線完成 {len(res or {}) - len(bad)}/{len(res or {})}" +
                      ("　" + "；".join(f"{k}：{v}" for k, v in list(bad.items())[:3]) if bad else ""))
            self.reload()
        run_bg(be.connect_all, ok, lambda m: self._msg(f"❌ 連線失敗：{m}"))

    def set_busy(self, busy: bool) -> None:
        self.banner.setText("量測進行中：即時控制暫停（數值照常更新）" if busy else "")
        self.dc.set_busy(busy)
        self.vna.set_busy(busy)
        self.b_conn.setEnabled(not busy)


class LiveWindow(QtWidgets.QMainWindow):
    """獨立的即時監控視窗；關閉時把面板還回去。"""

    closed = pyqtSignal()

    def __init__(self, panel: LivePanel, title: str, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.resize(1200, 760)
        self.panel = panel
        self.setCentralWidget(panel)
        panel.b_pop.setVisible(False)
        panel.set_compact(False)
        panel.show()

    def closeEvent(self, ev) -> None:
        w = self.takeCentralWidget()
        if w is not None:
            w.setParent(None)
        self.panel.b_pop.setVisible(True)
        self.panel.set_compact(True)
        self.closed.emit()
        super().closeEvent(ev)
