"""儀器伺服器（= Labber Instrument Server）。

  * 以「群組」顯示：每台量測節點（電腦）下轄的儀器 ＋「未歸屬」（共用但還沒歸屬、或只被偵測到的儀器）。
  * 拖曳儀器到別的群組 = 移動（共用網路儀器）：那台沒有設定會自動複製過去，其他電腦上連著的自動中斷。
  * 每個群組都有「全部連線 / 全部斷線」；別台節點的儀器也能直接連線、中斷、開控制視窗（經 Hub）。
  * 新增（掃描 VISA、*IDN? 辨識）、移除、啟用 / 停用 → 寫回這台的 instruments.yaml（保留註解、先備份）。
  * 與主視窗共用同一個 Station：同一台儀器只開一次 VISA，量測中的儀器自動變唯讀。
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from .... import APP_NAME, __version__
from ....core import labfile
from ....core.nodes import foreign_map
from ....core.station import Station
from ....paths import lab_path, open_folder
from ....remote.groups import UNASSIGNED, all_names, build_groups, filter_hidden, move_instrument
from ....remote.hub import hostname
from ....settings import setting
from .. import theme
from ..bridge import QtEventBridge
from ..worker import run_bg
from .config_window import InstrumentConfigWindow, status_of

ROLE = Qt.ItemDataRole.UserRole          # 本機儀器名稱（遠端 / 未歸屬為 None）
ITEM = Qt.ItemDataRole.UserRole + 1      # 儀器 dict
GROUP = Qt.ItemDataRole.UserRole + 2     # 群組 dict（群組列）
COLS = ["名稱", "狀態", "驅動", "位址", "說明", "*IDN? / 訊息"]


class _HubShim:
    """讓 labmonitor 的遠端儀器視窗用 Lab Control 的 Hub 連線。"""

    def __init__(self, hub) -> None:
        self.hub = hub

    def command(self, node: str, cmd: str, args: Optional[Dict[str, Any]] = None, wait: float = 30.0) -> Any:
        from ....remote.hub import HubError

        r = self.hub.call(node, cmd, args or {}, wait)
        if not r.get("ok"):
            raise HubError(r.get("error") or f"{cmd} 失敗")
        return r.get("result")


class GroupTree(QtWidgets.QTreeWidget):
    """群組樹：儀器可以拖到別的群組（放開時發出 moved，不直接搬動項目）。"""

    moved = pyqtSignal(object, object)       # 儀器 dict、目標群組 dict

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setHeaderLabels(COLS)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(False)
        self.setIndentation(16)

    @staticmethod
    def group_of(it: Optional[QtWidgets.QTreeWidgetItem]) -> Optional[QtWidgets.QTreeWidgetItem]:
        while it is not None and it.data(0, GROUP) is None:
            it = it.parent()
        return it

    def _target(self, ev) -> Optional[QtWidgets.QTreeWidgetItem]:
        src = self.currentItem()
        if src is None or src.data(0, ITEM) is None:
            return None
        g = self.group_of(self.itemAt(ev.position().toPoint()))
        if g is None or g is self.group_of(src):
            return None
        return g

    def dragMoveEvent(self, ev) -> None:
        if self._target(ev) is not None:
            ev.setDropAction(Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dropEvent(self, ev) -> None:
        g = self._target(ev)
        src = self.currentItem()
        ev.setDropAction(Qt.DropAction.IgnoreAction)
        ev.ignore()                                # 不讓 Qt 自己搬項目：由 moved 處理後重新整理
        if g is not None and src is not None:
            self.moved.emit(src.data(0, ITEM), g.data(0, GROUP))


class InstrumentServerWindow(QtWidgets.QMainWindow):
    def __init__(self, station: Station, parent=None) -> None:
        super().__init__(parent)
        self.station = station
        self.remote = None                        # 主視窗設定（RemoteManager）；沒有 Hub 時只顯示這台
        self.registry: List[Dict[str, Any]] = []
        self._fetching = False
        self.cfg_windows: Dict[str, InstrumentConfigWindow] = {}
        self.remote_windows: Dict[str, QtWidgets.QWidget] = {}
        self.errors: Dict[str, str] = {}
        self._collapsed: set = set()
        self._open_magnets: set = set()           # 展開中的電磁鐵組 (host, name)；預設收起來
        self.setWindowTitle(f"儀器伺服器 — {APP_NAME} {__version__}")
        self.resize(1180, 680)

        tb = self.addToolBar("server")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        tb.addAction("＋ 新增儀器…", self.add_instrument)
        a_mag = tb.addAction("＋ 電磁鐵組…", self.add_magnet)
        tb.addAction("🔁 量測電腦對應…", self.edit_node_map)
        a_mag.setToolTip("把兩台電源（或 GS820 的兩個通道）配成一組電磁鐵：\n"
                         "配對的電源收在電磁鐵組底下（展開可單獨連線 / 控制），平時只看到電磁鐵組")
        self.a_remove = tb.addAction("移除", self.remove_instrument)
        self.a_enable = tb.addAction("啟用 / 停用", self.toggle_enabled)
        self.a_rename = tb.addAction("改名…", self.rename_selected)
        self.a_rename.setToolTip("改儀器或電磁鐵組的名稱（設定檔、電磁鐵組的電源、量測電腦對應一起改；兩台量測電腦同步）")
        self.a_label = tb.addAction("說明…", self.label_selected)
        self.a_label.setToolTip("改說明：量測流程圖的方塊、選單顯示的名稱（括號前那段）；名稱不變，方案不用改")
        self.a_hide = tb.addAction("隱藏", self.toggle_hidden)
        self.a_hide.setToolTip("暫時不用的儀器收起來（設定保留、照常載入；兩台量測電腦同步）")
        self.show_hidden = QtWidgets.QCheckBox("顯示隱藏的儀器")
        self.show_hidden.toggled.connect(lambda _on: self.refresh())
        tb.addWidget(self.show_hidden)
        tb.addSeparator()
        self.a_cfg = tb.addAction("控制視窗", self.open_config)
        self.a_conn = tb.addAction("▶ 連線", self.connect_selected)
        self.a_disc = tb.addAction("■ 中斷", self.disconnect_selected)
        self.a_move = tb.addAction("移到群組…", self.move_selected)
        self.a_move.setToolTip("共用的網路儀器：移到某台量測節點的群組（Hub 記錄歸屬）；\n"
                               "USB / GPIB：拖到它實際接著的那台 → 寫入 instruments.yaml 的 node:（也可以直接拖曳）")
        tb.addSeparator()
        self.a_test = tb.addAction("驅動測試…", self.test_selected)
        tb.addAction("全部測試…", self.test_all)
        tb.addSeparator()
        tb.addAction("掃描 VISA…", self.scan)
        tb.addAction("↻ 重新整理", self.reload)
        spacer = QtWidgets.QWidget()
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)
        mode = QtWidgets.QLabel("  模擬模式  " if station.simulate else "  實機  ")
        mode.setStyleSheet("background:%s; color:white; border-radius:4px; padding:2px 6px; font-weight:600;"
                           % ("#f59e0b" if station.simulate else "#22c55e"))
        tb.addWidget(mode)
        tb.addAction("開啟 instruments.yaml", lambda: open_folder(self.config_path))
        self.act_theme = theme.make_toggle_action(self)
        tb.addAction(self.act_theme)

        body = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(body)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(8)
        head = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("儀器伺服器")
        title.setProperty("role", "h1")
        head.addWidget(title)
        self.sub = QtWidgets.QLabel("")
        self.sub.setProperty("role", "muted")
        head.addWidget(self.sub, 1)
        lay.addLayout(head)

        split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        self.tree = GroupTree()
        for i, w in enumerate((300, 110, 150, 280, 150)):
            self.tree.setColumnWidth(i, w)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.currentItemChanged.connect(lambda *_: self._update_actions())
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.moved.connect(self.move_to)
        self.tree.itemCollapsed.connect(self._on_collapsed)
        self.tree.itemExpanded.connect(self._on_expanded)
        split.addWidget(self.tree)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        split.addWidget(self.log)
        split.setSizes([500, 150])
        lay.addWidget(split, 1)
        self.setCentralWidget(body)
        hint = QtWidgets.QLabel("雙擊儀器開啟控制視窗。拖曳儀器到別的群組 = 移動（共用網路儀器）。"
                                "連線只讀取狀態，不會改變輸出；量測中的儀器只能讀取。")
        self.statusBar().addWidget(hint)

        self.bridge = QtEventBridge(station.bus, parent=self)
        self.bridge.on("instrument.connected", lambda p: self._event(p["name"], f"已連線：{p.get('idn', '')}"))
        self.bridge.on("instrument.closed", lambda p: self._event(p["name"], "已中斷連線"))
        self.bridge.on("instrument.error", lambda p: self._event(p["name"], f"錯誤：{p.get('error')}", error=True))
        self.bridge.on("station.lease", lambda p: self.refresh())
        self.bridge.on("station.changed", lambda p: self.refresh())
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.fetch_registry)
        self.timer.start(int(float(setting("remote.heartbeat_s", 2)) * 1500))
        self.refresh()
        theme.on_change(self, lambda w: w.refresh(), call_now=False)

    # ---- 資料 ------------------------------------------------------------
    @property
    def config_path(self) -> Path:
        return self.station.config_path or lab_path(setting("app.instruments_file", "instruments.yaml"))

    @property
    def hub(self):
        return getattr(self.remote, "hub", None) if self.remote is not None else None

    def entries(self) -> List[Dict]:
        """instruments.yaml 的全部儀器（含停用）＋ 只存在於 Station 的儀器。"""
        out = []
        seen = set()
        try:
            conf = labfile.configured(self.config_path)
        except Exception as e:  # noqa: BLE001
            conf = []
            self._log(f"❌ 讀取 {self.config_path} 失敗：{e}")
        foreign = foreign_map(dict(conf), None, self.station.config.get("_node_strict"))
        for name, opts in conf:
            out.append({"name": name, "opts": opts, "in_file": True, "foreign": foreign.get(name)})
            seen.add(name)
        for name, inst in self.station.instruments.items():
            if name not in seen:
                out.append({"name": name, "opts": {"driver": getattr(inst, "config_driver", inst.driver_name),
                                                   **inst.options}, "in_file": False})
        for e in out:
            inst = self.station.instruments.get(e["name"])
            e["connected"] = bool(inst is not None and inst.connected)
            e["lease"] = self.station.lease_holder(e["name"]) if inst is not None else None
            e["idn"] = getattr(inst, "_idn", "") if inst is not None else ""
        return out

    def groups(self) -> List[Dict[str, Any]]:
        rm = self.remote
        nodes = list(getattr(rm, "nodes", []) or []) if rm is not None else []
        owners = dict(getattr(rm, "owners", {}) or {}) if rm is not None else {}
        shared = set(getattr(rm, "shared", set()) or ()) if rm is not None else set()
        return build_groups(self.entries(), self.registry if self.hub is not None else [], nodes, hostname(),
                            owners, shared)

    def reload(self) -> None:
        self.fetch_registry(force=True)
        self.refresh()

    def fetch_registry(self, force: bool = False) -> None:
        hub = self.hub
        if hub is None or self._fetching or (not force and not self.isVisible()):
            return
        self._fetching = True

        def ok(reg):
            self._fetching = False
            if reg != self.registry:
                self.registry = reg
                self.refresh()

        def fail(m):
            self._fetching = False
        run_bg(hub.instruments_registry, ok, fail)

    def _on_collapsed(self, it) -> None:
        d = it.data(0, ITEM)
        if d is not None:
            self._open_magnets.discard((d.get("host"), d.get("name")))
        else:
            self._collapsed.add(self._gid(it))

    def _on_expanded(self, it) -> None:
        d = it.data(0, ITEM)
        if d is not None:
            self._open_magnets.add((d.get("host"), d.get("name")))
        else:
            self._collapsed.discard(self._gid(it))

    @staticmethod
    def _gid(it) -> str:
        g = it.data(0, GROUP) if it is not None else None
        return g["id"] if g else ""

    def refresh(self) -> None:
        cur = self.tree.currentItem()
        cur_key = None
        if cur is not None and cur.data(0, ITEM):
            d = cur.data(0, ITEM)
            cur_key = (d.get("host"), d.get("name"))
        self.tree.clear()
        groups = self.groups()
        remote_on = self.hub is not None
        n_items = 0
        n_hidden = 0
        show_hidden = self.show_hidden.isChecked()
        for g in groups:
            if not show_hidden:
                kept, nh = filter_hidden(g["items"])
                g = {**g, "items": kept, "n_hidden": nh}
                n_hidden += nh
            if g["id"] == UNASSIGNED and not g["items"] and not remote_on:
                continue
            gi = QtWidgets.QTreeWidgetItem([g["title"], "", "", "", "", ""])
            gi.setData(0, GROUP, g)
            gi.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled)
            f = gi.font(0)
            f.setBold(True)
            f.setPointSizeF(f.pointSizeF() + 1)
            gi.setFont(0, f)
            n_conn = sum(1 for i in g["items"] if i.get("connected"))
            gi.setText(1, (f"{n_conn}/{len(g['items'])} 已連線" if g["id"] != UNASSIGNED else f"{len(g['items'])} 台")
                       + (f"（隱藏 {g['n_hidden']} 台）" if g.get("n_hidden") else ""))
            gi.setForeground(1, QtGui.QBrush(theme.qc("muted")))
            if g["id"] == UNASSIGNED:
                gi.setForeground(0, QtGui.QBrush(QtGui.QColor(theme.c("warn"))))
                gi.setToolTip(0, "共用網路儀器（多台電腦都看得到）還沒歸屬、或只被掃描偵測到的儀器。\n"
                                 "拖到某台量測節點的群組後才能連線。")
            elif not g["local"] and not g["online"]:
                gi.setForeground(0, QtGui.QBrush(theme.qc("disabled")))
                gi.setText(1, gi.text(1) + "（離線）")
            self.tree.addTopLevelItem(gi)
            if g["id"] != UNASSIGNED and (g["local"] or g["node"]):
                self.tree.setItemWidget(gi, 2, self._group_buttons(g))
            pending = []
            for d in g["items"]:
                it = self._item(d)
                gi.addChild(it)
                n_items += 1
                if cur_key and (d.get("host"), d.get("name")) == cur_key:
                    pending.append(it)
                members = d.get("members") or []
                if members:                                   # 電磁鐵組：配對的 DC 收在底下，可以單獨操作
                    k = sum(1 for m in members if m.get("connected"))
                    it.setText(5, f"成員 {k}/{len(members)} 已連線" + (f"　{it.text(5)}" if it.text(5) else ""))
                    it.setToolTip(0, it.toolTip(0) + "\n展開可以單獨連線 / 控制配對的電源")
                    for m in members:
                        ch = self._item(m)
                        it.addChild(ch)
                        n_items += 1
                        if cur_key and (m.get("host"), m.get("name")) == cur_key:
                            pending.append(ch)
                    it.setExpanded((d.get("host"), d.get("name")) in self._open_magnets)
            gi.setExpanded(g["id"] not in self._collapsed)
            for it in pending:
                if it.parent() is not None and it.parent().data(0, GROUP) is None:
                    it.parent().setExpanded(True)
                self.tree.setCurrentItem(it)
        me = hostname()
        self.sub.setText(f"{me}  ·  {n_items} 台儀器" + (f"（另有 {n_hidden} 台隱藏）" if n_hidden else "")
                         + ("  ·  Hub 已連線" if remote_on else "  ·  只顯示這台（未連上 Hub）"))
        self._update_actions()

    def _group_buttons(self, g: Dict[str, Any]) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 1, 0, 1)
        h.setSpacing(4)
        b1 = QtWidgets.QPushButton("全部連線")
        b1.setProperty("primary", True)
        b2 = QtWidgets.QPushButton("全部斷線")
        for b in (b1, b2):
            b.setStyleSheet("padding:1px 8px;")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            h.addWidget(b)
        b1.setEnabled(bool(g["local"] or g["online"]))
        b2.setEnabled(bool(g["local"] or g["online"]))
        b1.clicked.connect(lambda: self.connect_group(g))
        b2.clicked.connect(lambda: self.disconnect_group(g))
        h.addStretch(1)
        return w

    def _item(self, d: Dict[str, Any]) -> QtWidgets.QTreeWidgetItem:
        name = d["name"]
        if d.get("local"):
            text, color = status_of(self.station, name)
            if name in self.errors and text == "未連線":
                text, color = "錯誤", theme.c("err")
            if not d.get("enabled", True):
                text, color = "停用", theme.c("disabled")
            msg = d.get("idn") if d.get("connected") else self.errors.get(name, "")
            if not d.get("in_file", True):
                msg = (msg + "　" if msg else "") + "（未寫入 instruments.yaml）"
        else:
            if d.get("lease"):
                text, color = "量測使用中", theme.c("accent")
            elif d.get("connected"):
                text, color = "已連線", theme.c("ok")
            elif d.get("detected_only"):
                text, color = "只偵測到", theme.c("warn")
            elif not d.get("configured"):
                text, color = "尚無設定", theme.c("warn")
            elif not d.get("online"):
                text, color = "離線", theme.c("disabled")
            else:
                text, color = "未連線", theme.c("muted")
            msg = d.get("idn") or ""
            if d.get("connected_on") and not d.get("connected"):
                msg = f"連線中：{', '.join(d['connected_on'])}　" + msg
        extra = []
        if d.get("shared"):
            extra.append("共用" + ("，已歸屬" if d.get("owned") else "，未歸屬"))
        if d.get("hosts") and (d.get("shared") or d.get("detected_only") or not d.get("configured")):
            extra.append("看得到：" + "、".join(d["hosts"]))
        if d.get("hidden"):
            extra.append("隱藏")
        if d.get("synced_from"):
            extra.append(f"同步自 {d['synced_from']}")
        label = d.get("label") or ""
        if extra:
            label = (label + "　" if label else "") + "（" + "；".join(extra) + "）"
        it = QtWidgets.QTreeWidgetItem([name, f"● {text}", str(d.get("driver") or ""), str(d.get("address") or "—"),
                                        label, msg or ""])
        it.setForeground(1, QtGui.QBrush(QtGui.QColor(color)))
        f = it.font(0)
        f.setBold(True)
        it.setFont(0, f)
        if text in ("停用", "未載入", "離線") or d.get("hidden"):
            if text == "未載入":
                it.setText(5, msg or "不在目前的 Station（重新開啟 Lab Control 後載入，或按「啟用 / 停用」）")
            for c in range(len(COLS)):
                it.setForeground(c, QtGui.QBrush(theme.qc("disabled")))
        it.setData(0, ROLE, name if d.get("local") else None)
        it.setData(0, ITEM, d)
        it.setToolTip(5, it.text(5))
        it.setToolTip(0, (d.get("key") or "虛擬儀器") + (f"\n位於 {d.get('host')}" if d.get("host") else ""))
        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
        return it

    def selected(self) -> Optional[str]:
        """選取的「本機」儀器名稱（本機才能新增 / 移除 / 測試）。"""
        it = self.tree.currentItem()
        return it.data(0, ROLE) if it else None

    def selected_item(self) -> Optional[Dict[str, Any]]:
        it = self.tree.currentItem()
        return it.data(0, ITEM) if it else None

    def selected_group(self) -> Optional[Dict[str, Any]]:
        g = GroupTree.group_of(self.tree.currentItem())
        return g.data(0, GROUP) if g is not None else None

    def _update_actions(self) -> None:
        n = self.selected()
        d = self.selected_item()
        g = self.selected_group()
        inst = self.station.instruments.get(n) if n else None
        leased = bool(n and self.station.lease_holder(n))
        remote_ok = bool(d and not d.get("local") and g and g.get("node") and g.get("online") and d.get("configured"))
        self.a_cfg.setEnabled(inst is not None or remote_ok)
        self.a_conn.setEnabled((inst is not None and not inst.connected) or (remote_ok and not d.get("connected")))
        self.a_disc.setEnabled((inst is not None and inst.connected and not leased)
                               or (remote_ok and d.get("connected") and not d.get("lease")))
        self.a_move.setEnabled(bool(d and d.get("network") and self.hub is not None))
        self.a_test.setEnabled(inst is not None and not leased)
        self.a_remove.setEnabled(bool(n) and not leased)
        self.a_enable.setEnabled(bool(n) and not leased)
        can_edit = bool(d and (d.get("local") or d.get("pinned") or d.get("configured")))
        self.a_rename.setEnabled(can_edit and not leased and not (d or {}).get("lease"))
        self.a_label.setEnabled(can_edit)
        self.a_hide.setEnabled(can_edit)
        self.a_hide.setText("取消隱藏" if d and d.get("hidden") else "隱藏")

    def _log(self, msg: str) -> None:
        self.log.appendPlainText(f"{_dt.datetime.now():%H:%M:%S}  {msg}")

    def _event(self, name: str, msg: str, error: bool = False) -> None:
        if error:
            self.errors[name] = msg
        else:
            self.errors.pop(name, None)
        self._log(f"[{name}] {msg}")
        self.refresh()

    # ---- 動作 ------------------------------------------------------------
    def _menu(self, pos) -> None:
        it = self.tree.itemAt(pos)
        if it is None:
            return
        m = QtWidgets.QMenu(self)
        g = it.data(0, GROUP)
        if g is not None:
            if g["id"] != UNASSIGNED and (g["local"] or g["online"]):
                m.addAction("全部連線", lambda: self.connect_group(g))
                m.addAction("全部斷線", lambda: self.disconnect_group(g))
            else:
                return
        else:
            self.tree.setCurrentItem(it)                  # 1.0.42：右鍵選單以前用到沒定義的 d（按右鍵就出錯）
            d = self.selected_item()
            if d and d.get("local") and d["name"] in self.station.instruments and \
                    self.station.instruments[d["name"]].options.get("group") == "magnet":
                m.addAction("磁場校正（YIG 共振）…", lambda n=d["name"]: self.field_calibration(n))
                m.addSeparator()
            for a in (self.a_cfg, self.a_conn, self.a_disc, None, self.a_test, None, self.a_rename, self.a_label, self.a_hide,
                      self.a_enable, self.a_remove):
                if a is None:
                    m.addSeparator()
                elif a.isEnabled():
                    m.addAction(a)
            d = it.data(0, ITEM)
            if d and self._is_vna(d) and d.get("connected"):
                m.addSeparator()
                m.addAction("S 參數顯示…", lambda d=d, it=it: self.port_visibility(d, it))
            if d and d.get("network") and self.hub is not None:
                sub = m.addMenu("移到群組")
                cur = GroupTree.group_of(it).data(0, GROUP)
                for tg in self.groups():
                    if tg["id"] == cur["id"]:
                        continue
                    a = sub.addAction(tg["title"], lambda tg=tg, d=d: self.move_to(d, tg))
                    a.setEnabled(tg["id"] == UNASSIGNED or tg["local"] or bool(tg["node"] and tg["online"]))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _is_vna(self, d: Dict[str, Any]) -> bool:
        inst = self.station.instruments.get(d.get("name") or "") if d.get("local") else None
        if inst is not None:
            return getattr(inst, "MEASURE_KIND", "") == "vna" and hasattr(inst, "detect_ports")
        drv = str(d.get("driver") or "").lower()
        return any(x in drv for x in ("zna", "znb", "vna"))

    def port_visibility(self, d: Dict[str, Any], it=None) -> QtWidgets.QDialog:
        """1.0.10：即時數據要顯示這台 VNA 的哪些 S 參數（連線時自動掃描，只顯示有接線的）。"""
        from ....remote.backend import LocalBackend
        from .ports_dialog import PortVisibilityDialog

        if d.get("local"):
            be = LocalBackend(self.station)
        else:
            g = GroupTree.group_of(it).data(0, GROUP) if it is not None else None
            if not g or not g.get("node"):
                self._log("這台 VNA 不在本機也不在量測電腦上")
                return None
            be = self._node_backend(g["node"])
        dlg = PortVisibilityDialog(be, d["name"], self)
        dlg.setModal(False)
        dlg.show()
        return dlg

    def _double(self, it, _col) -> None:
        if it.data(0, ITEM) is not None:
            self.open_config()

    def _node_backend(self, node: str):
        from ....remote.backend import RemoteBackend
        from ....remote.client import RemoteNode

        return RemoteBackend(RemoteNode(self.hub, node))

    def open_config(self, name: Optional[str] = None) -> Optional[QtWidgets.QWidget]:
        name = name or self.selected()
        if not name:
            d, g = self.selected_item(), self.selected_group()
            if d and not d.get("local") and g and g.get("node") and self.hub is not None:
                return self.open_remote(g["node"], d["name"])
            return None
        if name not in self.station.instruments:
            return None
        w = self.cfg_windows.get(name)
        if w is None or not w.isVisible():
            w = InstrumentConfigWindow(self.station, name)
            self.cfg_windows[name] = w
        w.show()
        w.raise_()
        w.activateWindow()
        return w

    def open_remote(self, node: str, name: str) -> QtWidgets.QWidget:
        from labmonitor.instrument_dialog import RemoteInstrumentDialog

        k = f"{node}/{name}"
        w = self.remote_windows.get(k)
        if w is None or not w.isVisible():
            w = RemoteInstrumentDialog(_HubShim(self.hub), node, name, self)
            w.setModal(False)
            self.remote_windows[k] = w
        w.show()
        w.raise_()
        return w

    def connect_selected(self) -> None:
        n = self.selected()
        if n:
            self._connect([n])
            return
        d, g = self.selected_item(), self.selected_group()
        if d and g and g.get("node"):
            self._remote(g, "connect", [d["name"]])

    def disconnect_selected(self) -> None:
        n = self.selected()
        if n:
            run_bg(lambda: self.station.disconnect(n), lambda _r: self.refresh(), lambda m: self._log(f"❌ {m}"))
            return
        d, g = self.selected_item(), self.selected_group()
        if d and g and g.get("node"):
            self._remote(g, "disconnect", [d["name"]])

    def connect_all(self) -> None:
        self._connect(list(self.station.instruments))

    def connect_group(self, g: Dict[str, Any]) -> None:
        items = filter_hidden(g["items"])[0]               # 隱藏的儀器不參加「全部連線」
        names = [i["name"] for i in items if i.get("configured", True) and i.get("enabled", True)]
        names += [m["name"] for i in items for m in i.get("members") or []
                  if m.get("configured", True) and m.get("enabled", True) and m["name"] not in names]
        if g["local"]:
            self._connect([n for n in names if n in self.station.instruments])
        elif g.get("node"):
            self._remote(g, "connect", names)

    def disconnect_group(self, g: Dict[str, Any]) -> None:
        names = all_names(g["items"])
        if g["local"]:
            self._log(f"{g['title']}：全部中斷連線…")
            run_bg(lambda: self.station.disconnect_all([n for n in names if n in self.station.instruments]),
                   self._disc_done, lambda m: self._log(f"❌ {m}"))
        elif g.get("node"):
            self._remote(g, "disconnect", names)

    def _remote(self, g: Dict[str, Any], op: str, names: List[str]) -> None:
        if not names:
            return
        be = self._node_backend(g["node"])
        verb = "連線" if op == "connect" else "中斷"
        self._log(f"🛰 {g['title']}：{verb} {', '.join(names)}…")

        def done(res):
            bad = {k: v for k, v in (res or {}).items() if v}
            for k, v in bad.items():
                self._log(f"⚠ [{g['node']}/{k}] {v}")
            self._log(f"🛰 {g['title']}：{verb}完成 {len(names) - len(bad)}/{len(names)}")
            self.fetch_registry(force=True)
        run_bg(lambda: getattr(be, op)(names), done, lambda m: self._log(f"❌ {m}"))

    def _connect(self, names: List[str]) -> None:
        self._log(f"連線 {', '.join(names)}（唯讀）…")

        def fn():
            return {k: v for k, v in self.station.connect_all(names).items() if v}

        def done(bad):
            for n, e in bad.items():
                self.errors[n] = e
                self._log(f"❌ [{n}] {e}")
            ok = len(names) - len(bad)
            self._log(f"▶ 連線完成：{ok} 台成功" + (f"，{len(bad)} 台失敗" if bad else ""))
            self.refresh()
        run_bg(fn, done, lambda m: self._log(f"❌ {m}"))

    def _disc_done(self, res) -> None:
        bad = {k: v for k, v in res.items() if v}
        for k, v in bad.items():
            self._log(f"⚠ [{k}] {v}")
        self._log(f"■ 已中斷 {len(res) - len(bad)} 台" + (f"，{len(bad)} 台未中斷（量測使用中）" if bad else ""))
        self.refresh()

    def disconnect_all(self) -> None:
        self._log("全部中斷連線…")
        run_bg(self.station.disconnect_all, self._disc_done, lambda m: self._log(f"❌ {m}"))

    # ---- 移動（共用儀器歸屬）------------------------------------------------------------
    def move_selected(self) -> None:
        d = self.selected_item()
        if not d:
            return
        cur = self.selected_group()
        choices = [g for g in self.groups() if g["id"] != (cur or {}).get("id")
                   and (g["id"] == UNASSIGNED or g["local"] or g["node"])]
        if not choices:
            QtWidgets.QMessageBox.information(self, "移到群組", "沒有其他可用的群組（別台量測節點不在線）。")
            return
        title, ok = QtWidgets.QInputDialog.getItem(self, "移到群組", f"把 {d['name']} 移到：",
                                                   [g["title"] for g in choices], 0, False)
        if ok:
            self.move_to(d, next(g for g in choices if g["title"] == title))

    def pin_local(self, name: str, node: str) -> None:
        """改這台 instruments.yaml 裡 name 的 node:，並立刻套用到 Station（別台的 → 中斷、移出；這台的 → 載入）。"""
        conf = dict(labfile.configured(self.config_path))
        if name not in conf:
            raise RuntimeError(f"{name} 不在這台的 instruments.yaml 裡")
        if node:
            from ....core.nodes import my_names

            mine = node.strip().lower() in my_names()
            # 標成接在這台 → 變成這台自己的（不再是從別台同步來的）
            labfile.update_instrument(self.config_path, name, {"node": node}, remove=("synced_from",) if mine else ())
        else:
            labfile.update_instrument(self.config_path, name, {}, remove=("node", "synced_from"))
        conf = dict(labfile.configured(self.config_path))
        st = self.station
        if node:
            st.config["_node_strict"] = True       # 把儀器指定給別台 = 這台是量測電腦
        st.apply_ownership(conf)
        node_svc = getattr(self.remote, "node", None) if self.remote is not None else None
        for target in (node_svc, self.remote):
            if target is not None and hasattr(target, "write_instruments"):
                try:
                    target.write_instruments()       # 控制端的鏡像跟著更新
                except Exception:  # noqa: BLE001
                    pass
                break

    def move_to(self, d: Dict[str, Any], target: Dict[str, Any]) -> None:
        hub = self.hub
        if hub is None and (d.get("network") or not (d.get("local") or d.get("pinned"))):
            QtWidgets.QMessageBox.information(self, "移動", "需要連上 Hub 才能移動網路儀器（歸屬記錄在 Hub）。")
            return
        me = hostname()
        tgt_host = str(target.get("host") or "").lower()
        reg = {r["key"]: r for r in self.registry}
        local_keys = {i["key"] for g in self.groups() if g["local"]
                      for i in g["items"] + [m for x in g["items"] for m in x.get("members") or []] if i.get("key")}
        local_keys |= {i["key"] for g in self.groups() if g["id"] == UNASSIGNED for i in g["items"]
                       if i.get("local") and i.get("key")}

        def target_has(key: str) -> bool:
            if tgt_host == me.lower():
                return key in local_keys
            return any(e.get("configured") and str(e.get("host", "")).lower() == tgt_host
                       for e in (reg.get(key) or {}).get("entries") or [])

        def add_local(name: str, opts: Dict[str, Any]) -> None:
            o = dict(opts)
            driver = o.pop("driver")
            if name not in self.station.instruments:
                self.station.add(name, driver, **dict(o))
                getattr(self.station, "foreign", {}).pop(name, None)
                if any(n == name for n, _o in labfile.configured(self.config_path)):
                    from ....remote.hub import default_node_name

                    labfile.update_instrument(self.config_path, name, {"node": o.get("node") or default_node_name()},
                                              remove=("synced_from",))
                else:
                    labfile.add_instrument(self.config_path, name, {"driver": driver, **o})

        def add_remote(node: str, name: str, opts: Dict[str, Any]) -> None:
            from ....remote.client import RemoteNode

            RemoteNode(hub, node).call("add_instrument", name=name, options=opts, timeout=60)

        def work():
            from ....remote.hub import default_node_name

            return move_instrument(d, target, me=me, claim=lambda k, h: hub.claim_instrument(k, h),
                                   release=lambda k: hub.release_instrument(k), add_local=add_local,
                                   add_remote=add_remote, target_has=target_has, pin=self.pin_local,
                                   me_node=default_node_name())

        def ok(msg):
            self._log(f"⇄ {msg}")
            if self.remote is not None and hasattr(self.remote, "refresh"):
                self.remote.refresh()
            self.fetch_registry(force=True)
            self.refresh()

        def fail(m):
            self._log(f"❌ 移動失敗：{m}")
            QtWidgets.QMessageBox.warning(self, "移動失敗", m)
        self._log(f"⇄ 移動 {d['name']} → {target['title']}…")
        run_bg(work, ok, fail)

    def claim_selected(self) -> None:
        """（相容 0.0.8）把選取的共用儀器拉到這台 = 移到這台的群組。"""
        d = self.selected_item()
        if d:
            mine = next(g for g in self.groups() if g["local"])
            self.move_to(d, mine)

    def add_instrument(self, preset: Optional[dict] = None) -> None:
        from .add_dialog import AddInstrumentDialog

        dlg = AddInstrumentDialog(self.station, self, preset=preset)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        name, opts = dlg.result_name, dict(dlg.result_options)
        try:
            o = dict(opts)
            driver = o.pop("driver")
            self.station.add(name, driver, **o)
            if dlg.save.isChecked():
                labfile.add_instrument(self.config_path, name, opts)
                self._log(f"＋ 已新增 {name}（{driver}），寫入 {self.config_path}")
            else:
                self._log(f"＋ 已新增 {name}（{driver}），只在這次執行有效")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "新增失敗", str(e))
        self._publish()
        self.refresh()

    def edit_node_map(self) -> None:
        """0.0.32：量測電腦對應（每台的電磁鐵組 / VNA 順序、儀器接在哪台）。"""
        from ..node_map_dialog import edit_node_map

        res = edit_node_map(self, self.config_path)
        if res is None:
            return
        self._log("🔁 量測電腦對應已儲存" + (f"；instruments.yaml node: 改了 {'、'.join(res['changed'])}"
                                            "（重新開啟 Lab Control 後這台載入的儀器才會改變）" if res.get("changed") else ""))
        self.refresh()

    def add_magnet(self, preset: Optional[List[str]] = None) -> None:
        """「＋ 電磁鐵組…」：選兩個電源輸出 → instruments.yaml 新增 virtual.interleaved_pair（group: magnet）。"""
        from .magnet_dialog import MagnetDialog

        dlg = MagnetDialog(self.station, self.config_path, self, preset=preset)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        name, opts = dlg.result_name, dict(dlg.result_options)
        try:
            o = dict(opts)
            self.station.add(name, o.pop("driver"), **o)
            labfile.add_instrument(self.config_path, name, opts)
            self._open_magnets.discard((hostname(), name))
            self._log(f"＋ 電磁鐵組 {name}：{' + '.join(opts['sources'])}（寫入 {self.config_path}）")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "新增電磁鐵組失敗", str(e))
        self._publish()
        self.refresh()

    def remove_instrument(self) -> None:
        n = self.selected()
        if not n:
            return
        in_file = any(name == n for name, _ in labfile.configured(self.config_path))
        inst = self.station.instruments.get(n)
        srcs = list((inst.options.get("sources") if inst is not None else None) or [])
        title, text = (("拆開電磁鐵組", f"拆開電磁鐵組 {n}？\n{'、'.join(srcs)} 會保留，回到一般電源。")
                       if srcs else ("移除儀器", f"移除 {n}？"))
        q = QtWidgets.QMessageBox.question(self, title, text + ("\n會從 instruments.yaml 刪除（原檔先備份）。"
                                                                if in_file else ""))
        if q != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            if n in self.station.instruments:
                self.station.remove(n)
            if in_file:
                labfile.remove_instrument(self.config_path, n)
            self._log(f"－ 已移除 {n}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "移除失敗", str(e))
        self._publish()
        self.refresh()

    def toggle_enabled(self) -> None:
        n = self.selected()
        if not n:
            return
        conf = dict(labfile.configured(self.config_path))
        if n not in conf:
            QtWidgets.QMessageBox.information(self, "啟用 / 停用", f"{n} 不在 instruments.yaml 裡。")
            return
        enabled = conf[n].get("enabled", True) is not False
        try:
            if enabled:
                if n in self.station.instruments:
                    self.station.remove(n)
                labfile.update_instrument(self.config_path, n, {"enabled": False})
                self._log(f"已停用 {n}（儀器清單保留，下次開啟不載入）")
            else:
                opts = dict(conf[n])
                opts.pop("enabled", None)
                driver = opts.pop("driver")
                self.station.add(n, driver, **opts)
                labfile.update_instrument(self.config_path, n, {}, remove=("enabled",))
                self._log(f"已啟用 {n}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "啟用 / 停用失敗", str(e))
        self._publish()
        self.refresh()

    # ---- 1.0.27：改名、隱藏 ------------------------------------------------------
    def _publish(self) -> None:
        """這台的儀器清單有變：馬上放到 Hub，另一台量測電腦下一次同步就看得到。"""
        node_svc = getattr(self.remote, "node", None) if self.remote is not None else None
        sync = getattr(node_svc, "sync", None)
        if sync is not None:
            run_bg(sync.publish_if_changed, lambda _r: None, lambda m: self._log(f"⚠ 發佈儀器清單失敗：{m}"))

    def _node_online(self, node: Optional[str]) -> bool:
        if not node or self.hub is None or self.remote is None:
            return False
        return any(str(n.get("name", "")).lower() == str(node).lower() and n.get("online")
                   for n in getattr(self.remote, "nodes", []) or [])

    def _owner_of(self, d: Dict[str, Any], g: Optional[Dict[str, Any]]):
        """("local", None)：這台自己的；("node", 節點名稱)：在別台（改名 / 隱藏要送到那台）。"""
        if d.get("local") and not d.get("synced_from"):
            return "local", None
        return "node", d.get("synced_from") or d.get("pinned") or (g or {}).get("node")

    def _local_entry(self, d: Dict[str, Any]) -> Optional[str]:
        """這台 instruments.yaml 裡對應的名稱（同步來的 / 指定給別台的也算）。"""
        name = d.get("local_name") or (d.get("name") if d.get("local") else None)
        if not name:
            return None
        try:
            conf = dict(labfile.configured(self.config_path))
        except Exception:  # noqa: BLE001
            return None
        return name if name in conf else None

    def _call_node(self, node: str, cmd: str, **args):
        from ....remote.client import RemoteNode

        return RemoteNode(self.hub, node).call(cmd, timeout=60, **args)

    def rename_selected(self) -> None:
        from ....core import instedit

        d, g = self.selected_item(), self.selected_group()
        if not d:
            return
        kind, node = self._owner_of(d, g)
        old = d["name"] if kind == "node" else (d.get("local_name") or d["name"])
        what = "電磁鐵組" if (d.get("options") or {}).get("sources") or d.get("virtual") else "儀器"
        new, ok = QtWidgets.QInputDialog.getText(
            self, f"{what}改名", f"{old} 的新名稱：\n（量測方案、範本、專案範本、電源群組與記憶裡的 {old} 會一起改）",
            QtWidgets.QLineEdit.EchoMode.Normal, old)
        new = (new or "").strip()
        if not ok or not new or new == old:
            return
        local_name = self._local_entry(d)
        if kind == "local":
            try:
                conf = dict(labfile.configured(self.config_path))
            except Exception:  # noqa: BLE001
                conf = {}
            affected = [n for n in [*instedit._users(conf, old), old] if n in self.station.instruments]
            on = [n for n in affected if self.station.instruments[n].connected]
            if on:
                q = QtWidgets.QMessageBox.question(self, "改名", f"{'、'.join(on)} 已連線，改名前要先中斷連線（不改變輸出）。"
                                                             "要中斷並改名嗎？")
                if q != QtWidgets.QMessageBox.StandardButton.Yes:
                    return

            def work():
                for n in on:
                    self.station.disconnect(n)
                return instedit.rename_instrument(self.station, self.config_path, old, new)
        else:
            online = self._node_online(node)
            if not online and not (local_name and not d.get("synced_from")):
                QtWidgets.QMessageBox.information(self, "改名", f"{old} 接在 {node or '別台電腦'}，那台目前不在線。\n"
                                                              "名稱以接著儀器的那台為準，請等那台開啟 Lab Control 後再改。")
                return

            def work():
                res = {}
                if online:
                    res = self._call_node(node, "rename_instrument", old=old, new=new) or {}
                if not local_name:                    # 1.0.33：這台的方案 / 範本也要改（儀器不在這台的設定檔）
                    try:
                        from ....core.rename_refs import propagate

                        res = {**res, "updated": [*(res.get("updated") or []), *propagate(old, new)]}
                        self.station.bus.publish("station.changed", action="rename", name=new, old=old)
                    except Exception:  # noqa: BLE001
                        pass
                if local_name:
                    try:
                        instedit.rename_instrument(self.station, self.config_path, local_name, new)
                    except Exception as e:  # noqa: BLE001
                        if not online:
                            raise
                        log_msg = f"（這台的同步副本稍後自動更新：{e}）"
                        return {**res, "note": log_msg}
                return res

        def ok_(res):
            res = res or {}
            for s_ in (self._open_magnets,):
                for h, n in list(s_):
                    if n == old:
                        s_.discard((h, n))
                        s_.add((h, new))
            if old in self.errors:
                self.errors[new] = self.errors.pop(old)
            w = self.cfg_windows.pop(old, None)
            if w is not None:
                w.close()
            extra = f"；一起改了 {'、'.join(res['touched'])} 的電源" if res.get("touched") else ""
            if res.get("updated"):
                extra += f"；更新 {len(res['updated'])} 個檔（{'、'.join(Path(x).name for x in res['updated'][:6])}" \
                         + ("…" if len(res["updated"]) > 6 else "") + "）"
            self._log(f"✎ {old} → {new}{extra}" + (f"（{node}）" if kind == "node" and node else "") + res.get("note", ""))
            self._publish()
            self.fetch_registry(force=True)
            self.refresh()

        def fail(m):
            self._log(f"❌ 改名失敗：{m}")
            QtWidgets.QMessageBox.warning(self, "改名失敗", m)
        run_bg(work, ok_, fail)

    def label_selected(self) -> None:
        """1.0.42：改說明（instruments.yaml 的 label）；在別台的送到那台改。"""
        from ....core import instedit

        d, g = self.selected_item(), self.selected_group()
        if not d:
            return
        kind, node = self._owner_of(d, g)
        name = d["name"] if kind == "node" else (d.get("local_name") or d["name"])
        old = str(d.get("label") or (d.get("options") or {}).get("label") or "")
        label, ok = QtWidgets.QInputDialog.getText(
            self, "說明", f"{name} 的說明：\n（量測流程圖的方塊顯示括號前那段，例如「VNA 1 (192.168.1.11)」顯示 VNA 1；"
                         "空白 = 用名稱）", QtWidgets.QLineEdit.EchoMode.Normal, old)
        if not ok:
            return
        label = " ".join(label.split())
        if label == old:
            return
        local_name = self._local_entry(d)
        online = kind == "node" and self._node_online(node)
        if kind == "node" and not online and not local_name:
            QtWidgets.QMessageBox.information(self, "說明", f"{name} 接在 {node or '別台電腦'}，那台目前不在線。")
            return

        def work():
            if kind == "local":
                instedit.set_label(self.station, self.config_path, local_name or name, label)
                return ""
            if online:
                self._call_node(node, "set_label", name=name, label=label)
            if local_name:
                instedit.set_label(self.station, self.config_path, local_name, label)
            return "" if online else f"（{node} 不在線：先只改這台）"

        def ok_(note):
            self._log(f"✎ {name} 的說明：{label or '（清除）'}{note or ''}")
            self._publish()
            self.fetch_registry(force=True)
            self.refresh()
        run_bg(work, ok_, lambda m: (self._log(f"❌ {m}"), QtWidgets.QMessageBox.warning(self, "改說明失敗", m)))

    def toggle_hidden(self) -> None:
        from ....core import instedit

        d, g = self.selected_item(), self.selected_group()
        if not d:
            return
        hidden = not d.get("hidden")
        kind, node = self._owner_of(d, g)
        local_name = self._local_entry(d)
        online = kind == "node" and self._node_online(node)
        if kind == "node" and not online and not local_name:
            QtWidgets.QMessageBox.information(self, "隱藏", f"{d['name']} 在 {node or '別台電腦'}，那台目前不在線。")
            return
        name = d["name"]

        def work():
            if kind == "local":
                instedit.set_hidden(self.station, self.config_path, local_name or name, hidden)
                return ""
            if online:
                self._call_node(node, "set_hidden", name=name, hidden=hidden)
            if local_name:
                instedit.set_hidden(self.station, self.config_path, local_name, hidden)
            return "" if online else f"（{node} 不在線：先只改這台，那台上線後以它的設定為準）"

        def ok_(note):
            self._log(("🙈 已隱藏 " if hidden else "👁 取消隱藏 ") + name + (note or "")
                      + ("（勾「顯示隱藏的儀器」可以再看到）" if hidden else ""))
            self._publish()
            self.fetch_registry(force=True)
            self.refresh()
        run_bg(work, ok_, lambda m: (self._log(f"❌ {m}"), QtWidgets.QMessageBox.warning(self, "隱藏失敗", m)))

    def field_calibration(self, name: str) -> None:
        from ..fieldcal_dialog import FieldCalDialog

        FieldCalDialog(self.station, self, magnet=name, config_path=self.config_path).exec()
        self.refresh()

    def test_selected(self) -> None:
        n = self.selected()
        if n and n in self.station.instruments:
            from .test_dialog import DriverTestDialog

            DriverTestDialog(self.station, [n], self).show()

    def test_all(self) -> None:
        from .test_dialog import DriverTestDialog

        names = [n for n in self.station.instruments if not self.station.lease_holder(n)]
        DriverTestDialog(self.station, names, self).show()

    def scan(self) -> None:
        from .scan_dialog import ScanDialog

        dlg = ScanDialog(self.station, self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted and dlg.chosen:
            self.add_instrument(dlg.chosen)

    def closeEvent(self, ev) -> None:
        for w in list(self.cfg_windows.values()):
            w.close()
        self.bridge.close()
        super().closeEvent(ev)
