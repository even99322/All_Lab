"""量測監控（對應 Labber 的 Measurement 視窗；0.0.25 起是開始量測後彈出的獨立視窗）。

  * 控制：開始、暫停 / 繼續、退回上一點、停止；手動步進模式（單次 / 循環 / 記錄並下一點）。
  * 左側通道表：掃描通道的目前值與進度、量測通道的最新結果；點量測通道切換圖上顯示的通道。
  * 右側：最新曲線與 2D 影像（最內圈 × 頻率；外圈每換一個值重畫）。1.0.10：曲線跟即時數據一樣是 VNA 式的
    trace / diagram——每條 trace = 通道 ＋ 格式（dB Mag、Phase、Smith、Polar、Delay…），拖 trace 名稱疊圖或放旁邊；
    影像畫「目前的 trace」（點 trace 名稱或左邊的通道換）。
  * 量測在背景執行緒；畫面只透過 EventBus 事件更新。
  * 1.0.36：條件觸發——控制列「🎯 條件觸發」開關與「條件…」；觸發狀態列；曲線上的門檻線 / 觸發頻率、Polar 圖上的圓；提示音。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....core.capabilities import POWER_UNIT
from ....core.errors import ConfigError
from ....core.station import Station
from ....measure.experiment import Experiment, OutputPlan
from ....measure.runner import Runner
from ....settings import setting
from .. import theme
from ..bridge import QtEventBridge
from ..live.traces import (FORMATS, TIME_FORMATS, FormatBar, TracePlots, is_polar, key_fmt, key_src, normalize_groups, tkey,
                           view_data, x_kind)
from ....measure.conditions import TriggerSpec
from ..worker import start_thread
from .dialogs import read_number
from .heat_cuts import HeatView

STATE_TEXT = {"idle": ("待機", "#868e96"), "preparing": ("準備中", "#1971c2"), "running": ("量測中", "#2b8a3e"),
              "paused": ("已暫停", "#f08c00"), "finished": ("完成", "#2b8a3e"), "aborted": ("已中斷", "#e8590c"),
              "failed": ("失敗", "#e03131")}
DISPLAY = {"db": ("|S| (dB)", lambda z: 20 * np.log10(np.abs(z) + 1e-30)),
           "phase": ("相位 (rad)", lambda z: np.unwrap(np.angle(z))),
           "real": ("實部", np.real), "imag": ("虛部", np.imag)}

#: 時域的格式 → 條件觸發裡同一個量的名稱（門檻線畫在哪些圖上）
TRIGGER_AS = {"amp": "lin", "pow": "db", "i": "re", "q": "im"}


class MonitorPanel(QtWidgets.QWidget):
    start_requested = pyqtSignal()
    finished = pyqtSignal(str)
    #: 1.0.1：匯出執行緒存好檔 → 回到主執行緒才叫讀檔程式（本機連線要在 Qt 的主執行緒）
    open_reader = pyqtSignal(object, bool, object)     # paths, split, 寵物經驗值資訊
    #: 1.0.36：在監控視窗改了條件觸發（開關 / 條件…）→ 主視窗寫回方案
    triggers_edited = pyqtSignal(object)
    #: 畫了新的一條曲線：(這一筆的數據, 通道)。主視窗的即時圖跟著更新（量測中它自己不能讀儀器）
    drawn = pyqtSignal(object, object)
    #: 全部存好了（主數據、背景、去背）：路徑清單；沒存成功是空的。匯出執行緒發出 → 回到主執行緒
    exported = pyqtSignal(object)
    #: 量完那一列的按鈕：("view" / "batch" / "folder", 主數據的檔案)
    result_action = pyqtSignal(str, str)

    def __init__(self, station: Station, parent=None, bus=None) -> None:
        super().__init__(parent)
        self.station = station
        self.open_reader.connect(lambda paths, split, info: open_in_lablogviewer(self.station, paths, split, info))
        self.runner: Optional[Runner] = None
        self.exp: Optional[Experiment] = None
        self.output: Optional[OutputPlan] = None
        self.heat: Optional[np.ndarray] = None
        self.x: Optional[np.ndarray] = None
        self.vec_names: List[str] = []
        self.show_ch: Optional[str] = None
        self.last_shot: Dict[str, Any] = {}
        self.outer_key = None

        self._own_run_id: Optional[str] = None
        self._post = False                             # 主數據量完，還要量背景 / 去背
        self._ending = False                           # 後面還有背景的量測：從開始到這裡收到「結束」為止都算忙
        self._saving: Any = None                       # 正在寫檔的執行緒
        self._closing = False
        self._main = (None, None)                      # 主量測的 (runner, dataset)
        #: run.started 時找出對應的 runner（本機：Runner 清單；遠端：RemoteRunnerProxy）
        self.runner_resolver = _local_runner
        # 1.0.41 Windows：量測結果（point.shot）先收著，最多每 ~0.1 秒重畫一次（只畫最新一筆，熱圖每一欄照樣填）。
        # 以前每一筆都整張重畫：模擬的手動循環量測每秒約 30 筆，重畫跟不上，事件越積越多 → 視窗沒有回應。
        self._shot_queue: List[Dict[str, Any]] = []
        self._shot_wait = 100
        self._shot_timer = QtCore.QTimer(self)
        self._shot_timer.setSingleShot(True)
        self._shot_timer.timeout.connect(self._flush_shots)
        self._read_timer = QtCore.QTimer(self)
        self._read_timer.setInterval(300)
        self._read_timer.timeout.connect(self._show_reading)
        self.bridge = QtEventBridge(bus or station.bus, parent=self)
        self.bridge.on("log", lambda p: self._log(p["message"]))
        self.bridge.on("run.state", self._on_state)
        self.bridge.on("run.progress", self._on_progress)
        self.bridge.on("run.started", self._on_started)
        self.bridge.on("point.shot", self._on_shot)
        self.bridge.on("point.committed", self._on_committed)
        self.bridge.on("point.rollback", self._on_rollback)
        self.bridge.on("manual.shots", lambda p: self.lbl_shots.setText(f"暫存 {p['count']} 筆"))
        self.bridge.on("manual.waiting", lambda p: self._show_loop(bool(p.get("loop"))))      # 1.0.10：預設循環
        self.bridge.on("manual.loop", lambda p: self._show_loop(bool(p.get("loop"))))
        self.bridge.on("run.finished", self._on_finished)
        self.bridge.on("run.ramp", self._on_ramp)
        # 1.0.36：條件觸發
        self.trigger_cfg: Optional[Dict[str, Any]] = None
        self.trigger_channels: List[str] = []
        self._trig_spec: Optional[TriggerSpec] = None
        self._trig_x: Optional[float] = None
        self._trig_index: Optional[int] = None
        self._auto_end = False
        self._manual_by_trigger = False
        self._ovl: List[Any] = []
        self.bridge.on("run.trigger", self._on_trigger)
        self.bridge.on("trigger.eval", self._on_trigger_eval)
        self.bridge.on("trigger.end", self._on_trigger_end)
        self.bridge.on("trigger.cooldown", self._on_trigger_cooldown)
        self.bridge.on("trigger.config", self._on_trigger_config)
        self.bridge.on("run.manual", self._on_run_manual)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # ---- 控制列 ----
        row = QtWidgets.QHBoxLayout()
        self.b_start = QtWidgets.QPushButton("▶ 開始量測")
        theme.on_change(self.b_start, lambda b: b.setStyleSheet(
            "QPushButton{background:#2b8a3e;color:white;font-weight:600;padding:4px 12px;border-radius:4px;}"
            f"QPushButton:disabled{{background:{theme.c('disabled')};color:{theme.c('window')};}}"))
        self.b_pause = QtWidgets.QPushButton("⏸ 暫停")
        self.b_back = QtWidgets.QPushButton("⏪ 退回")
        # 1.0.36：結束量測放在最右邊、紅色，跟常用按鈕分開（手動步進時原本緊鄰「退回」、正下方是「停止循環」，容易按錯）
        self.b_stop = QtWidgets.QPushButton("⏹ 結束量測")
        self.b_stop.setObjectName("monitorStop")
        self.b_stop.setToolTip("結束整個量測（已量到的點照常存檔）")
        theme.on_change(self.b_stop, lambda b: b.setStyleSheet(
            "QPushButton{background:#c92a2a;color:white;font-weight:600;padding:4px 14px;border-radius:4px;}"
            f"QPushButton:disabled{{background:{theme.c('disabled')};color:{theme.c('window')};}}"))
        self.chk_manual = QtWidgets.QCheckBox("手動步進")
        for w in (self.b_start, self.b_pause, self.b_back, self.chk_manual):
            row.addWidget(w)
        row.addStretch()
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        sep.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        row.addWidget(sep)
        row.addWidget(self.b_stop)
        row.addSpacing(12)
        self.state = QtWidgets.QLabel()
        row.addWidget(self.state)
        lay.addLayout(row)
        self.b_start.clicked.connect(self.start_requested.emit)
        self.b_pause.clicked.connect(self._pause_clicked)
        self.b_back.clicked.connect(lambda: self.runner and self.runner.rollback())
        self.b_stop.clicked.connect(self._stop)
        self.chk_manual.toggled.connect(self._on_manual)

        # 1.0.45：人工步驟——量到這裡停下來等人調好（YIG 高度…），填實際調到的值再繼續
        self.step_bar = QtWidgets.QFrame()
        self.step_bar.setObjectName("monitorStep")
        theme.on_change(self.step_bar, lambda w: w.setStyleSheet(
            f"#monitorStep{{{theme.tint('warn', padding='6px 8px')}}} #monitorStep QLabel{{background:transparent;}}"))
        sb = QtWidgets.QHBoxLayout(self.step_bar)
        sb.setContentsMargins(0, 0, 0, 0)
        self.step_text = QtWidgets.QLabel()
        self.step_text.setWordWrap(True)
        self.step_text.setTextFormat(Qt.TextFormat.RichText)
        self.step_value = QtWidgets.QLineEdit()
        self.step_value.setObjectName("monitorStepValue")
        self.step_value.setMaximumWidth(110)
        self.step_value.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.step_value.setPlaceholderText("實際值")
        self.step_value.setToolTip("實際調到多少，跟數據一起存（Enter = 調好了，繼續）")
        self.step_unit = QtWidgets.QLabel()
        self.b_step = QtWidgets.QPushButton("✅ 調好了，繼續")
        self.b_step.setObjectName("monitorStepDone")
        sb.addWidget(self.step_text, 1)
        for w in (self.step_value, self.step_unit, self.b_step):
            sb.addWidget(w)
        self.b_step.clicked.connect(self._step_done)
        self.step_value.returnPressed.connect(self._step_done)
        self.step_bar.setVisible(False)
        self._step: Optional[Dict[str, Any]] = None
        self.bridge.on("manual.step", self._on_step)
        lay.addWidget(self.step_bar)

        # 量完存好檔：檔名與接下來最常做的事
        self.done_bar = QtWidgets.QFrame()
        self.done_bar.setObjectName("monitorDone")
        theme.on_change(self.done_bar, lambda w: w.setStyleSheet(
            f"#monitorDone{{{theme.tint('ok', padding='4px 8px')}}} #monitorDone QLabel{{background:transparent;}}"))
        db = QtWidgets.QHBoxLayout(self.done_bar)
        db.setContentsMargins(0, 0, 0, 0)
        self.done_text = QtWidgets.QLabel()
        self.done_text.setWordWrap(True)
        self.done_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        db.addWidget(self.done_text, 1)
        for what, text, tip in (("view", "用讀檔程式開啟", "用 LabLogViewer 打開這次的數據"),
                                ("batch", "整批分析…", "每一點各擬合一次：零點、τ、分裂隨掃描軸怎麼變"),
                                ("folder", "打開資料夾", "在檔案總管打開存檔的資料夾")):
            b = QtWidgets.QPushButton(text)
            b.setObjectName(f"monitorDone_{what}")
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, what=what: self.saved and self.result_action.emit(what, str(self.saved[0])))
            db.addWidget(b)
        self.done_bar.setVisible(False)
        self.saved: List[Any] = []                     # 這次存的檔，主數據在第一個
        self._t_start = 0.0
        self.exported.connect(self._on_exported)
        lay.addWidget(self.done_bar)

        self.manual_row = QtWidgets.QWidget()
        mr = QtWidgets.QHBoxLayout(self.manual_row)
        mr.setContentsMargins(0, 0, 0, 0)
        self.b_once = QtWidgets.QPushButton("單次量測")
        self.b_loop = QtWidgets.QPushButton("🔁 循環量測")
        self.b_loop.setCheckable(True)
        self.b_loop.setToolTip("手動步進時每一點預設一直重複量測（settings.yaml run_defaults.manual_loop）；按這裡停止 / 再開始")
        self.chk_retain = QtWidgets.QCheckBox("保留此點所有暫存")
        self.b_accept = QtWidgets.QPushButton("✅ 記錄並下一點")
        self.lbl_shots = QtWidgets.QLabel("暫存 0 筆")
        self.b_review = QtWidgets.QPushButton("👀 檢視 / 挑選保留數據")
        self.b_review.setToolTip("量測中提前看保留點的每一筆 trace、打星號、選要用哪一筆（量完還會再確認一次）")
        self.b_review.clicked.connect(self.open_review)
        for w in (self.b_once, self.b_loop, self.chk_retain, self.b_accept, self.lbl_shots):
            mr.addWidget(w)
        mr.addStretch()
        row.insertWidget(4, self.b_review)           # 控制列（手動步進或「每點重複量測」都用得到）
        self.b_trig = QtWidgets.QPushButton("🎯 條件觸發：關")
        self.b_trig.setObjectName("monitorTriggerToggle")
        self.b_trig.setCheckable(True)
        self.b_trig.setToolTip("自動掃描中符合條件 → 進入手動步進（可自動結束）/ 暫停 / 停止；量測中切換立刻生效")
        self.b_trig_edit = QtWidgets.QPushButton("條件…")
        self.b_trig_edit.setObjectName("monitorTriggerEdit")
        row.insertWidget(5, self.b_trig)
        row.insertWidget(6, self.b_trig_edit)
        self.b_trig.toggled.connect(self._trig_toggled)
        self.b_trig_edit.clicked.connect(self._trig_edit)
        self.trig_bar = QtWidgets.QLabel()
        self.trig_bar.setObjectName("monitorTriggerBar")
        self.trig_bar.setWordWrap(True)
        self.trig_bar.setTextFormat(Qt.TextFormat.RichText)
        self.trig_bar.setVisible(False)
        lay.addWidget(self.trig_bar)
        self.b_once.clicked.connect(lambda: self.runner and self.runner.measure_once())
        self.b_loop.toggled.connect(lambda on: self.runner and (self.runner.loop_start() if on else self.runner.loop_stop()))
        self.b_accept.clicked.connect(self._accept)
        self.manual_row.setVisible(False)
        lay.addWidget(self.manual_row)

        prow = QtWidgets.QHBoxLayout()
        self.progress = QtWidgets.QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFormat("%v / %m 點")
        self.progress.setMaximumHeight(16)
        self.eta = QtWidgets.QLabel("")
        self.eta.setMinimumWidth(150)
        prow.addWidget(self.progress, 1)
        prow.addWidget(self.eta)
        lay.addLayout(prow)
        self.reading = QtWidgets.QLabel("")            # SHFQC：這一點的掃頻量到哪裡、時域還要多久（量超過 1 秒才顯示）
        self.reading.setObjectName("monitorReading")
        self.reading.setProperty("role", "muted")
        self.reading.hide()
        lay.addWidget(self.reading)

        # ---- 通道表 + 圖 ----
        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        self.table = QtWidgets.QTreeWidget()
        self.table.setHeaderLabels(["通道", "目前值"])
        self.table.setRootIsDecorated(False)
        self.table.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemClicked.connect(self._on_table_click)
        split.addWidget(self.table)

        plots = QtWidgets.QWidget()
        pv = QtWidgets.QVBoxLayout(plots)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(2)
        tb = QtWidgets.QHBoxLayout()
        self.b_line = QtWidgets.QToolButton()
        self.b_line.setText("曲線")
        self.b_img = QtWidgets.QToolButton()
        self.b_img.setText("影像")
        for b in (self.b_line, self.b_img):
            b.setCheckable(True)
            b.setChecked(True)
            tb.addWidget(b)
        self.b_cut = QtWidgets.QToolButton()            # 1.0.11：影像的 X / Y 截面
        self.b_cut.setText("截面")
        self.b_cut.setObjectName("monitorCutsButton")
        self.b_cut.setCheckable(True)
        self.b_cut.setToolTip("影像上方顯示 X 截面（藍色橫線那一點的曲線）、左邊顯示 Y 截面（紅色直線那個頻率在各掃描點的值）；"
                              "拖十字線換位置，橫線預設跟著最新量到的那一點")
        tb.addWidget(self.b_cut)
        # 1.0.10：跟即時數據一樣的 trace / diagram
        self.traces = TracePlots()
        fmt0 = {"real": "re", "imag": "im"}.get(str(setting("monitor.trace_display", "db")), "db")
        self.traces.set_groups([[fmt0 if fmt0 in FORMATS else "db"]])
        self.fmtbar = FormatBar(self.traces, lambda: self.show_ch or "")
        self.fmtbar.setToolTip("點圖上的 trace 名稱選一條，這排按鈕改它的格式；＋ Trace 加一條（可以拖到別張圖）")
        self.disp = self.fmtbar                       # 相容
        tb.addWidget(self.fmtbar)
        tb.addStretch()
        self.b_log = QtWidgets.QToolButton()
        self.b_log.setText("訊息")
        self.b_log.setCheckable(True)
        self.b_log.setChecked(True)
        tb.addWidget(self.b_log)
        pv.addLayout(tb)
        pg.setConfigOptions(antialias=True)
        self.traces.active_changed.connect(self._active_trace)
        self.traces.groups_changed.connect(self._save_traces)
        self.traces.groups_changed.connect(lambda _g: self._draw_overlays())   # 1.0.36：圖重建後補畫門檻線
        self.traces.message.connect(self._log)
        # 1.0.11：影像 + X / Y 截面（heat_cuts.HeatView；heat_plot 保留原本的 setTitle / setLabel 介面）
        self.heat_plot = HeatView()
        self.img = self.heat_plot.img
        try:
            self.img.setColorMap(pg.colormap.get(setting("monitor.colormap", "viridis")))
        except Exception:  # noqa: BLE001
            self.img.setColorMap(pg.colormap.get("viridis"))
        self.heat_plot.set_cuts(bool(setting("monitor.cuts", True)))
        self.b_cut.setChecked(self.heat_plot.cuts_on)
        self.b_cut.toggled.connect(self.heat_plot.set_cuts)
        vs = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        vs.addWidget(self.traces)
        vs.addWidget(self.heat_plot)
        pv.addWidget(vs, 1)
        split.addWidget(plots)
        split.setStretchFactor(1, 1)
        split.setSizes([220, 520])
        lay.addWidget(split, 1)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(78)
        self.log.setStyleSheet("font-size:11px;")
        lay.addWidget(self.log)
        self.b_line.toggled.connect(self.traces.setVisible)
        self.b_img.toggled.connect(self.heat_plot.setVisible)
        self.b_img.toggled.connect(self.b_cut.setEnabled)
        self.b_img.toggled.connect(lambda on: on and self.refill_heat())   # 1.0.2：再打開時補回已量的內容
        self.b_log.toggled.connect(self.log.setVisible)
        self._set_state("idle")

    # ---- 預覽（尚未開始）--------------------------------------------------------
    def set_preview(self, result) -> None:
        if self.runner is not None and self.runner.is_active:
            return
        self.table.clear()
        for lp in result.loops:
            it = QtWidgets.QTreeWidgetItem([f"⟲ {lp.axis_name}", f"{lp.n} 點"])
            it.setForeground(0, QtGui.QBrush(theme.qc("curve")))
            self.table.addTopLevelItem(it)
        for m in result.measures:
            for tr in m.traces:
                it = QtWidgets.QTreeWidgetItem([f"● {m.instrument} - {tr}", "—"])
                self.table.addTopLevelItem(it)
        self.progress.setMaximum(max(1, result.total_points))
        self.progress.setValue(0)

    # ---- 執行 ------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return (self.runner is not None and self.runner.is_active) or self._post or self._ending

    def run(self, exp: Experiment, output: OutputPlan) -> None:
        if self.busy:
            return
        self.exp, self.output = exp, output
        self.log.clear()
        self.done_bar.setVisible(False)
        self.saved, self._t_start = [], time.monotonic()
        self.runner = exp.create_runner(output, manual=self.chk_manual.isChecked())
        self._own_run_id = self.runner.run_id
        self._ending = bool(exp.config.get("post"))
        self.runner.start()

    def _pause_clicked(self) -> None:
        if self._step is not None:             # 停在人工步驟：「繼續」就是調好了
            self._step_done()
        elif self.runner is not None:
            self.runner.toggle_pause()

    # ---- 1.0.45 人工步驟 ----------------------------------------------------------------------
    def _on_step(self, p: Dict[str, Any]) -> None:
        if not p.get("active"):
            self._hide_step()
            return
        self._step = p
        name, unit, v = str(p.get("name") or ""), str(p.get("unit") or ""), p.get("value")
        self.step_text.setText(f"✋ <b>第 {int(p.get('index', 0)) + 1} 點，{_esc(str(p.get('text') or '等你處理'))}</b>")
        self.step_value.setText("" if v is None else f"{float(v):.9g}")
        self.step_value.setVisible(bool(name))
        self.step_unit.setText(unit)
        self.step_unit.setVisible(bool(name and unit))
        self.b_step.setEnabled(True)
        self.step_bar.setVisible(True)
        if name:
            self.step_value.setFocus()
            self.step_value.selectAll()
        from ..sound import play

        play("chime", 2)
        QtWidgets.QApplication.alert(self.window())

    def _step_done(self) -> None:
        if self._step is None or self.runner is None or not self.b_step.isEnabled():
            return
        text, value = self.step_value.text().strip(), None
        if self._step.get("name") and text:
            value = read_number(text)
            if value is None:
                self._log(f"⚠️ {self._step['name']}要填數字（現在是「{text}」）")
                self.step_value.setFocus()
                self.step_value.selectAll()
                return
        self.b_step.setEnabled(False)          # 等量測端回應；同一個步驟不會送兩次
        self.runner.step_done(value, str(self._step.get("id") or ""))

    def _hide_step(self) -> None:
        self._step = None
        self.step_bar.setVisible(False)

    def _stop(self) -> None:
        if self.runner is not None and self.runner.is_active:
            self.runner.stop()

    # ---- 1.0.36 條件觸發 ----------------------------------------------------------------------
    def set_trigger_config(self, cfg: Optional[Dict[str, Any]], channels: Optional[List[str]] = None) -> None:
        """主視窗：開始量測 / 方案改了 → 監控的開關、狀態列跟著方案。"""
        self.trigger_cfg = dict(cfg) if isinstance(cfg, dict) else None
        if channels is not None:
            self.trigger_channels = list(channels)
        try:
            spec = TriggerSpec.from_config(self.trigger_cfg) if self.trigger_cfg else None
        except Exception:  # noqa: BLE001
            spec = None
        self._trig_spec = spec if spec is not None and spec.active else None
        on = self._trig_spec is not None
        self.b_trig.blockSignals(True)
        self.b_trig.setChecked(on)
        self.b_trig.blockSignals(False)
        self.b_trig.setText(f"🎯 條件觸發：{'開' if on else '關'}")
        if not on:
            self.trig_bar.setVisible(False)
        elif not self.trig_bar.isVisible() or not self.busy:
            from ..trigger_dialog import summary

            self._bar(f"🎯 等待條件：{_esc(summary(self.trigger_cfg))}", "info", faint=True)
        self._draw_overlays()

    def _send_triggers(self, cfg: Optional[Dict[str, Any]]) -> None:
        self.set_trigger_config(cfg)
        self.triggers_edited.emit(cfg)
        if self.runner is not None and self.runner.is_active and hasattr(self.runner, "set_triggers"):
            try:
                self.runner.set_triggers(cfg)
            except Exception as e:  # noqa: BLE001
                self._log(f"⚠️ 條件觸發更新失敗：{e}")

    def _trig_toggled(self, on: bool) -> None:
        cfg = dict(self.trigger_cfg or {})
        if on and not cfg.get("conditions"):
            self.b_trig.blockSignals(True)
            self.b_trig.setChecked(False)
            self.b_trig.blockSignals(False)
            self._trig_edit(enable=True)
            return
        cfg["enabled"] = bool(on)
        self._send_triggers(cfg)

    def _trig_edit(self, _checked: bool = False, enable: bool = False) -> None:
        from ..trigger_dialog import edit_triggers

        cfg = dict(self.trigger_cfg or {})
        if enable:
            cfg["enabled"] = True
        chans = self.trigger_channels or list(self.vec_names) or ["S21"]
        new = edit_triggers(self, cfg, chans, running=self.busy)
        if new is not None:
            self._send_triggers(new)

    def _bar(self, html: str, kind: str = "warn", faint: bool = False) -> None:
        self.trig_bar.setText(html)
        self.trig_bar.setStyleSheet(theme.tint(kind, padding="5px 8px")
                                    + ("color:palette(placeholder-text);" if faint else ""))
        self.trig_bar.setVisible(True)

    def _fmt_setpoints(self, sp: Dict[str, Any]) -> str:
        parts = []
        for a in getattr(self, "axes", []):
            if a.name in sp:
                try:
                    parts.append(f"{a.name} = {float(sp[a.name]) * a.display_scale:.6g} {a.display_unit}")
                except (TypeError, ValueError):
                    pass
        return "，".join(parts)

    def _on_trigger(self, p: Dict[str, Any]) -> None:
        from ....measure.conditions import ACTIONS

        idx = int(p.get("index", 0))
        self._trig_index = idx
        res = p.get("result")
        self._trig_x = None
        if isinstance(res, dict):
            # 觸發頻率：同一頻率點 → 那一點；否則優先用 Polar 條件（零點位置），再來是第一個有頻率的條件
            parts = [q for q in res.get("parts", []) if isinstance(q, dict) and q.get("x") is not None]
            parts.sort(key=lambda q: q.get("quantity") != "polar")
            self._trig_x = res.get("x") if res.get("x") is not None else (parts[0]["x"] if parts else None)
        act = ACTIONS.get(p.get("action"), p.get("action"))
        auto_end = bool(p.get("auto_end"))
        extra = "（自動結束）" if auto_end else ""
        sp = self._fmt_setpoints(p.get("setpoints") or {})
        self._bar(f"🎯 <b>第 {idx + 1} 點</b>{f'（{_esc(sp)}）' if sp else ''}條件成立 → <b>{_esc(act)}</b>{extra}"
                  f"{'　🔔' if p.get('sound') else ''}<br>{_esc(p.get('text', ''))}", "warn")
        if p.get("action") == "manual":
            self._manual_by_trigger = True
            if p.get("retain"):
                self.chk_retain.setChecked(True)
            self._show_manual(True)
            self._auto_end = auto_end
            self.b_once.setEnabled(not auto_end)
            self.b_loop.setEnabled(not auto_end)
        if p.get("sound"):
            from ..sound import play

            play(str(p.get("sound_style") or "chime"), int(p.get("sound_repeat") or 3))
        self._draw_overlays()

    def _on_trigger_eval(self, p: Dict[str, Any]) -> None:
        self._last_eval = p
        if self._trig_spec is None or self._trig_index is not None:
            return                                  # 觸發後的狀態列留著，直到這一點存好
        self._render_wait_bar()

    def _render_wait_bar(self) -> None:
        p = getattr(self, "_last_eval", None) or {}
        cool = getattr(self, "_cool", None)
        if cool:                                    # 1.0.38 觸發冷卻中：照樣算條件，不觸發
            left = (f"剩 <b>{cool.get('left')}</b> 點" if cool.get("until") == "count"
                    else "直到遇到條件不成立的點")
            self._bar(f"🎯 冷卻中，暫不觸發（{left}）　第 {int(p.get('index', 0)) + 1} 點：{_esc(p.get('text', ''))}",
                      "info", faint=True)
            return
        if p:
            self._bar(f"🎯 等待條件（第 {int(p.get('index', 0)) + 1} 點）：{_esc(p.get('text', ''))}", "info", faint=True)

    def _on_trigger_cooldown(self, p: Dict[str, Any]) -> None:
        self._cool = p if p.get("active") else None
        if self._trig_spec is not None and self._trig_index is None:
            self._render_wait_bar()

    def _on_trigger_end(self, p: Dict[str, Any]) -> None:
        n = p.get("count", 0)
        if p.get("done"):
            self._auto_end = False
            self.b_once.setEnabled(True)
            self.b_loop.setEnabled(True)
            then = p.get("then", "auto")
            self._bar(f"🔂 第 {int(p.get('index', 0)) + 1} 點自動結束：{_esc(p.get('end', ''))}，共 {n} 筆"
                      f"　→ {'回到自動掃描' if then == 'auto' else '保持手動'}", "ok")
            if then == "auto":
                self._show_manual(False)
                self.chk_retain.setChecked(False)
            return
        if p.get("until") == "leave":
            goal = f"離開目標 <b>{p.get('run', 0)} / {p.get('target', '?')}</b> 筆"
        else:
            goal = f"目標 <b>{p.get('target', '?')}</b> 筆"
        tail = f"<br>離開條件：{_esc(p.get('text', ''))}" if p.get("text") else ""
        self._bar(f"🔂 <b>第 {int(p.get('index', 0)) + 1} 點手動步進・自動結束</b>　{goal}　已量 <b>{n}</b> 筆"
                  f"　<span style='color:palette(placeholder-text)'>按「✅ 記錄並下一點」可以提早結束</span>{tail}", "warn")

    def _on_trigger_config(self, p: Dict[str, Any]) -> None:
        cfg = p.get("config")
        if isinstance(cfg, dict) and not any(isinstance(v, str) and v.startswith("[") for v in cfg.values()):
            self.set_trigger_config(cfg)
        elif not p.get("active"):
            self.set_trigger_config({**(self.trigger_cfg or {}), "enabled": False})

    def _on_run_manual(self, p: Dict[str, Any]) -> None:
        self._show_manual(bool(p.get("enabled")))

    def _show_manual(self, on: bool) -> None:
        self.chk_manual.blockSignals(True)
        self.chk_manual.setChecked(on)
        self.chk_manual.blockSignals(False)
        self.manual_row.setVisible(on)

    def _draw_overlays(self) -> None:
        """門檻線（橘色虛線）、觸發頻率（紅色虛線）、Polar / Smith 上的圓。"""
        for vb, it in self._ovl:
            try:
                vb.removeItem(it)
            except Exception:  # noqa: BLE001
                pass
        self._ovl = []
        spec = self._trig_spec
        if spec is None:
            return
        warn = pg.mkPen(theme.c("warn"), width=1.4, style=Qt.PenStyle.DashLine)
        red = pg.mkPen(theme.c("err"), width=1.2, style=Qt.PenStyle.DashLine)
        for k in self.traces.views:
            cell = self.traces.cell_for(k)
            if cell is None:
                continue
            cv = cell.canvas
            try:
                vb = cv.series_vb(k)
            except Exception:  # noqa: BLE001
                vb = cv.vb
            src, fmt = key_src(k) or (self.show_ch or ""), key_fmt(k)
            polar = is_polar(k)
            for c in spec.group.conditions:
                if c.channel != src:
                    continue
                if polar and c.quantity == "polar":
                    r = c._lim[0] if c.op not in ("between", "outside") else max(c._lim)
                    th = np.linspace(0, 2 * np.pi, 181)
                    it = pg.PlotDataItem(c._center.real + r * np.cos(th), c._center.imag + r * np.sin(th), pen=warn)
                    vb.addItem(it, ignoreBounds=True)
                    self._ovl.append((vb, it))
                elif not polar and c.quantity == TRIGGER_AS.get(fmt, fmt):
                    for y in (c._lim if c.op in ("between", "outside") else (c._lim[0],)):
                        it = pg.InfiniteLine(pos=float(y), angle=0, pen=warn)
                        vb.addItem(it, ignoreBounds=True)
                        self._ovl.append((vb, it))
            if not polar and not x_kind(k) and self._trig_x is not None:
                it = pg.InfiniteLine(pos=float(self._trig_x), angle=90, pen=red)
                vb.addItem(it, ignoreBounds=True)
                self._ovl.append((vb, it))

    def _on_committed(self, p: Dict[str, Any]) -> None:
        self.lbl_shots.setText("暫存 0 筆")
        idx = p.get("index", getattr(p.get("record"), "index", None))   # 本機：record；遠端：index
        if self._trig_index is not None and idx == self._trig_index:
            self._trig_index = None          # 觸發的那一點存好了：狀態列回到「等待條件」
            self._trig_x = None
            self._draw_overlays()

    def _on_manual(self, on: bool) -> None:
        self._manual_by_trigger = False        # 使用者自己動了勾選：照使用者的
        self.manual_row.setVisible(on)
        if self.runner is not None:
            self.runner.set_manual(on)

    def _show_loop(self, on: bool) -> None:
        """按鈕跟著量測端的循環狀態（每一點一進來預設就在循環）。"""
        if not self.manual_row.isVisible() and self.runner is not None and getattr(self.runner, "manual", False):
            self.chk_manual.blockSignals(True)
            self.chk_manual.setChecked(True)
            self.chk_manual.blockSignals(False)
            self.manual_row.setVisible(True)
        self.b_loop.blockSignals(True)
        self.b_loop.setChecked(on)
        self.b_loop.setText("⏸ 暫停循環" if on else "🔁 循環量測")   # 1.0.36：不用「停止」兩字，避免跟「結束量測」混淆
        self.b_loop.blockSignals(False)

    def _accept(self) -> None:
        if self.runner:
            self.runner.accept(self.chk_retain.isChecked())
            self.chk_retain.setChecked(False)

    def _log(self, msg: str) -> None:
        self.log.appendPlainText(msg)

    def _set_state(self, st: str) -> None:
        running = st in ("preparing", "running", "paused")
        text, color = STATE_TEXT.get(st, (st, "#868e96"))
        if self._post:
            text, color = (f"背景 · {text}", color) if running else ("存檔、準備量背景", STATE_TEXT["preparing"][1])
        self.state.setText(f"<span style='background:{color};color:white;border-radius:4px;padding:2px 8px;"
                           f"font-weight:600'>{text}</span>")
        self.b_start.setEnabled(not running and not self._post)
        for b in (self.b_pause, self.b_back, self.b_stop):
            b.setEnabled(running)
        self.b_pause.setText("▶ 繼續" if st == "paused" else "⏸ 暫停")

    # ---- 事件 ------------------------------------------------------------
    def _on_state(self, p: Dict[str, Any]) -> None:
        if self.runner is not None and hasattr(self.runner, "state_value"):
            self.runner.state_value = p["state"]
        if p["state"] != "paused":
            self._hide_step()
        self._set_state(p["state"])

    def _show_reading(self) -> None:
        """每 0.3 秒：正在量的這一條量到哪裡（只看 driver 記著的進度，不碰儀器）。"""
        lines = [f"{n}　{p.text()}" for n, i in self.station.instruments.items()
                 for p in [getattr(i, "read_progress", None)] if p is not None and p.active and p.visible]
        if lines:
            self.reading.show()                        # 出現過就留著位置，兩點之間不會跳動
        self.reading.setText("　".join(lines))

    def _on_started(self, p: Dict[str, Any]) -> None:
        self._read_timer.start()
        self._shot_timer.stop()
        self._shot_queue = []                  # 上一次量測還沒畫的不帶過來
        self._shot_wait = 100
        ds = p["dataset"]
        r = self.runner_resolver(p.get("run_id")) if self.runner_resolver else None
        if r is not None:
            self.runner = r          # 別人（遠端 / 節點）啟動的量測也能在這裡控制
        self.table.clear()
        self.axis_rows = {}
        for a in ds.axes:
            it = QtWidgets.QTreeWidgetItem([f"⟲ {a.name}", "—"])
            it.setForeground(0, QtGui.QBrush(theme.qc("curve")))
            self.table.addTopLevelItem(it)
            self.axis_rows[a.name] = it
        self.ch_rows = {}
        self.vec_names = [c.name for c in ds.channels if c.vector]
        for c in ds.channels:
            it = QtWidgets.QTreeWidgetItem([f"● {c.name}", "—"])
            it.setData(0, Qt.ItemDataRole.UserRole, c.name)
            self.table.addTopLevelItem(it)
            self.ch_rows[c.name] = it
        self.axes = ds.axes
        self.inner = ds.axes[-1]
        self.inner_vals = self.inner.values * self.inner.display_scale
        self.outer_axes = ds.axes[:-1]
        self.outer_key = None
        self.last_shot = {}
        self.progress.setMaximum(max(1, len(self.runner.plan) if self.runner else 1))
        self.progress.setValue(0)
        vec = next((c for c in ds.channels if c.vector), None)
        self.show_ch = vec.name if vec else None
        self._restore_traces(ds)
        self._setup_axes(ds)
        self._trig_index = None
        self._cool = None                    # 1.0.38 觸發冷卻（新的量測重新開始）
        self._last_eval = None
        self._trig_x = None
        self._auto_end = False
        if self._trig_spec is not None:
            self.set_trigger_config(self.trigger_cfg)
        self._draw_overlays()

    def _setup_axes(self, ds) -> None:
        vec = next((c for c in ds.channels if c.name == self.show_ch), None)
        if vec is None or vec.x_values is None:
            self.x = None
            self.heat = None
            return
        self.x = np.asarray(vec.x_values)
        self.heat = np.full((len(self.x), len(self.inner_vals)), np.nan)
        self.heat_plot.reset(self.x, self.inner_vals, self.heat.shape)
        self.heat_plot.set_value_label(self._heat_label())
        self.x_unit = vec.x_unit or "Hz"
        self.heat_plot.setTitle(self.show_ch)
        self.heat_plot.setLabel("bottom", vec.x_name, vec.x_unit)
        self.heat_plot.setLabel("left", self.inner.name, self.inner.display_unit)
        self.for_ds = ds

    def _on_progress(self, p: Dict[str, Any]) -> None:
        self.progress.setMaximum(max(1, p["total"]))
        self.progress.setValue(p["index"])
        eta = p["eta"]
        self.eta.setText("剩餘 計算中" if eta is None else
                         f"剩餘 {int(eta // 3600):d}:{int(eta % 3600 // 60):02d}:{int(eta % 60):02d}" +
                         (time.strftime("（%H:%M 量完）", time.localtime(time.time() + eta)) if eta >= 60 else ""))
        disp = p.get("display", {})
        mi = self.runner.plan.multi_index(min(p["index"], p["total"] - 1)) if self.runner else ()
        for k, (name, it) in enumerate(getattr(self, "axis_rows", {}).items()):
            n = len(self.axes[k].values) if k < len(self.axes) else 0
            idx = f"  [{mi[k] + 1}/{n}]" if k < len(mi) else ""
            it.setText(1, f"{disp.get(name, '—')}{idx}")

    def _on_ramp(self, p: Dict[str, Any]) -> None:
        try:
            unit = self.station.parameter(p["target"]).unit or ""
        except Exception:  # noqa: BLE001
            unit = ""
        v = float(p["value"])
        to, rate = p.get("to"), p.get("rate")
        left = ""
        try:
            if to is not None and rate:
                sec = abs(float(to) - v) / float(rate)
                left = f"，剩約 {int(sec // 60)}:{int(sec % 60):02d}" if sec >= 1 else ""
        except (TypeError, ValueError):
            pass
        scale, du = (1e3, "m" + unit) if unit in ("A", "V") and abs(v) < 1 else (1.0, unit)
        dest = f" → {float(to) * scale:.4f}" if to is not None else ""
        self.eta.setText(f"斜坡移動 {p['target']}：{v * scale:.4f}{dest} {du}{left}")

    def _on_shot(self, p: Dict[str, Any]) -> None:
        """收下一筆；畫面由計時器合併更新（量得比畫得快時不會越積越多）。"""
        self._shot_queue.append(p)
        if not self._shot_timer.isActive():
            self._shot_timer.start(self._shot_wait)

    def _flush_shots(self) -> None:
        queue, self._shot_queue = self._shot_queue, []
        if not queue:
            return
        t0 = time.perf_counter()
        for p in [q for q in queue[:-1] if not q.get("preview")]:     # 沒畫到的幾筆：熱圖那一欄照樣填，不重畫
            try:
                self._draw(p["shot"], p["index"], p.get("setpoints", {}), render=False)
            except Exception:  # noqa: BLE001
                pass
        self._show_shot(queue[-1])
        cost = time.perf_counter() - t0
        self._shot_wait = int(min(1000, max(100, 2000 * cost)))   # 重畫越慢，間隔越長（至少一半時間留給操作）

    def _show_shot(self, p: Dict[str, Any]) -> None:
        shot = p["shot"]
        self.last_shot = shot
        from ..trigger_dialog import LATEST

        LATEST["shot"] = shot                # 條件觸發設定視窗用最新一筆試算
        LATEST["xmap"] = {c.name: c.x_values for c in getattr(getattr(self, "for_ds", None), "channels", [])
                          if getattr(c, "x_values", None) is not None}
        self.last_index = p["index"]
        for name, it in getattr(self, "ch_rows", {}).items():
            v = shot.get(name)
            if v is None:
                continue
            arr = np.asarray(v)
            if arr.ndim and arr.size > 1:
                db = 20 * np.log10(np.abs(arr) + 1e-30)
                k = int(np.argmin(db))
                scale, unit = (1e6, "µs") if getattr(self, "x_unit", "Hz") == "s" else (1e-9, "GHz")
                xs = f" @ {self.x[k] * scale:.6f} {unit}" if self.x is not None and name == self.show_ch and \
                    len(self.x) == len(db) else ""
                it.setText(1, f"最低 {db[k]:.2f} dB{xs}")
            else:
                it.setText(1, f"{complex(arr).real:.6g}" if np.iscomplexobj(arr) else f"{float(arr):.6g}")
        self._draw(shot, p["index"], p.get("setpoints", {}), heat=not p.get("preview"))
        self.drawn.emit(shot, getattr(getattr(self, "for_ds", None), "channels", []))

    def _draw(self, shot: Dict[str, Any], index: int, setpoints: Dict[str, float], render: bool = True,
              heat: bool = True) -> None:
        """heat=False：等人調的時候邊等邊量的曲線（不是數據），不填進影像。"""
        if self.show_ch is None or self.show_ch not in shot or self.x is None:
            return
        ds = getattr(self, "for_ds", None)
        vec = next((c for c in getattr(ds, "channels", []) if c.name == self.show_ch), None)
        if vec is not None and vec.x_values is not None and len(vec.x_values) != len(self.x):
            self._setup_axes(ds)            # 1.0.38：開始時讀到的頻率軸重新讀過（點數不同）→ 跟著換
        if np.size(shot[self.show_ch]) != len(self.x):
            return                          # 點數跟頻率軸不同的一筆（不會被收進數據）：不畫，免得整排圖停住
        if render:
            data = {n: np.asarray(shot[n]) for n in self.vec_names if n in shot}
            title = "　".join(f"{k} = {v * a.display_scale:.6g} {a.display_unit}"
                             for a in getattr(self, "axes", []) for k, v in setpoints.items() if k == a.name)
            axes = {c.name: (c.x_values, c.x_unit or "Hz") for c in getattr(ds, "channels", [])
                    if c.vector and c.x_values is not None}          # 同時量 S21 與時域波形：橫軸不一樣
            if len({u for _x, u in axes.values()}) < 2:
                axes = None
            self.traces.update_data(title, self.x, data, getattr(self, "x_unit", "Hz"), axes)
            if self._trig_spec is not None and not self._ovl:
                self._draw_overlays()
        if self.heat is None or self.runner is None or not heat:
            return
        y = self._heat_fn()(np.asarray(shot[self.show_ch]))
        mi = self.runner.plan.multi_index(index)
        j, outer = mi[-1], tuple(mi[:-1])
        if outer != self.outer_key:
            self.outer_key = outer
            self.heat[:] = np.nan
            title = ", ".join(f"{a.name} = {setpoints.get(a.name, 0) * a.display_scale:.6g} {a.display_unit}"
                              for a in self.outer_axes)
            self.heat_plot.setTitle(title)
        if j < self.heat.shape[1] and len(y) == self.heat.shape[0]:
            self.heat[:, j] = y
            if render:
                self.heat_plot.show_heat(self.heat, latest=j)

    def _redraw_last(self) -> None:
        if self.last_shot and self.heat is not None and self.show_ch in self.last_shot:
            self.heat[:] = np.nan
            self.outer_key = None
            self._draw(self.last_shot, getattr(self, "last_index", 0), {})
            self.refill_heat()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.refill_heat()

    def refill_heat(self) -> None:
        """1.0.2：熱圖從量測數據重畫（目前這一段外圈的所有點）——關掉 / 隱藏後再打開、換顯示方式時不會只剩最新幾條。"""
        runner, heat = self.runner, self.heat
        ds = getattr(runner, "dataset", None) if runner is not None else None
        if ds is None or heat is None or self.x is None or not len(ds) or self.show_ch is None:
            return
        try:
            plan = runner.plan
            fn = self._heat_fn()
            cur = self.outer_key
            if cur is None:
                cur = tuple(plan.multi_index(ds.records[-1].index)[:-1])
            heat[:] = np.nan
            for r in list(ds.records):
                mi = plan.multi_index(r.index)
                if tuple(mi[:-1]) != cur or self.show_ch not in r.data:
                    continue
                y = fn(np.asarray(r.data[self.show_ch]))
                if mi[-1] < heat.shape[1] and len(y) == heat.shape[0]:
                    heat[:, mi[-1]] = y
            self.outer_key = cur
            if np.isfinite(heat).any():
                self.heat_plot.show_heat(heat, auto_range=True)
        except Exception:  # noqa: BLE001 — 只是畫面
            pass

    # ---- 1.0.10：trace（跟即時數據一樣）-------------------------------------------------
    @property
    def plot(self):
        """相容：第一張圖的 PlotWidget。"""
        cells = self.traces.canvases()
        return cells[0].pw if cells else None

    def _heat_fmt(self) -> str:
        """影像畫目前的 trace 的格式；Polar / Smith / FFT（橫軸不一樣）沒辦法畫成影像 → dB，時域 → 振幅。"""
        k = self.traces.active
        fmt = key_fmt(k) if k else "db"
        return fmt if k and not is_polar(k) and not x_kind(k) else "amp" if fmt in TIME_FORMATS else "db"

    def _heat_fn(self):
        fmt = self._heat_fmt()
        x = self.x

        def fn(z):
            return view_data(fmt, x if x is not None and len(x) == np.size(z) else np.arange(np.size(z)), z)[1]
        return fn

    def _heat_label(self) -> str:
        """截面的數值軸：目前 trace 的格式（影像畫的那個）。"""
        fmt = self._heat_fmt()
        info = FORMATS.get(fmt)
        name = info[1] if isinstance(info, (tuple, list)) and len(info) > 1 else fmt
        return f"{self.show_ch or ''} {name}".strip()

    def _ui(self):
        from ..live.vna_panel import _UIState

        return _UIState()

    def _restore_traces(self, ds=None) -> None:
        """量測開始：trace 的來源是這次的量測通道；上次的排法（同名通道）照用。"""
        names = list(self.vec_names)
        chans = {c.name: c for c in getattr(ds, "channels", [])}
        self.traces.set_sources(names, [n for n in names if n in chans and chans[n].x_unit == "s"],
                                [n for n in names if n in chans and chans[n].unit == POWER_UNIT])
        saved = self._ui().load().get("monitor_tgroups") or []
        groups = [[k for k in g if isinstance(k, str) and key_src(k) in names] for g in saved if isinstance(g, list)]
        groups = normalize_groups([g for g in groups if g])
        if not groups and self.show_ch:
            cur = self.traces.views
            fmts = ["amp"] if self.traces.kind_of(self.show_ch) == "time" else [key_fmt(k) for k in cur] or ["db"]
            groups = [[tkey(self.show_ch, fmts[0])]] + [[tkey(self.show_ch, f)] for f in fmts[1:]]
        if groups:
            self.traces.set_groups(groups)
            src = key_src(self.traces.active)
            if src in names:
                self.show_ch = src

    def _save_traces(self, groups) -> None:
        if all(key_src(k) for g in groups for k in g):
            self._ui().save(monitor_tgroups=[list(g) for g in groups])

    def _active_trace(self, k: str) -> None:
        """換了目前的 trace：影像跟著畫它的通道與格式。"""
        src = key_src(k) if k else ""
        if src and src in self.vec_names and src != self.show_ch and hasattr(self, "for_ds"):
            self.show_ch = src
            self._setup_axes(self.for_ds)
        if self.heat is not None:
            self.heat_plot.set_value_label(self._heat_label())
            self._redraw_last()

    def _on_table_click(self, it: QtWidgets.QTreeWidgetItem, _col: int) -> None:
        """點左邊的量測通道 = 目前的 trace 改畫這個通道（像 VNA 的 Meas 鍵）。"""
        name = it.data(0, Qt.ItemDataRole.UserRole)
        if not name or name not in self.vec_names or not hasattr(self, "for_ds"):
            return
        k = self.traces.active
        if k and key_src(k) != name:
            self.traces.retype(k, src=name)
        elif name != self.show_ch:
            self.show_ch = name
            self._setup_axes(self.for_ds)
            self._redraw_last()

    def _on_rollback(self, p: Dict[str, Any]) -> None:
        self._shot_timer.stop()
        self._flush_shots()                    # 退回之前量到的先畫進去，再清掉退回的那幾欄
        if self.heat is not None and self.runner is not None:
            mi = self.runner.plan.multi_index(p["index"])
            if tuple(mi[:-1]) == self.outer_key:
                self.heat[:, mi[-1]:] = np.nan
                self.heat_plot.show_heat(self.heat)

    def _on_finished(self, p: Dict[str, Any]) -> None:
        self._read_timer.stop()
        self.reading.hide()
        self._shot_timer.stop()
        self._flush_shots()                    # 最後幾筆照樣畫出來
        if self._manual_by_trigger:            # 1.0.36：條件觸發幫忙勾的「手動步進」不帶到下一次量測
            self._manual_by_trigger = False
            self._show_manual(False)
            self.chk_retain.setChecked(False)
        self._auto_end = False
        if p.get("run_id") == self._own_run_id:
            self._ending = False
        self.b_once.setEnabled(True)
        self.b_loop.setEnabled(True)
        ds = p.get("dataset")
        self._log(f"結束：{STATE_TEXT.get(p['status'], (p['status'],))[0]}  {ds.summary() if ds else ''}")
        self.finished.emit(p["status"])
        if ds is None or not len(ds) or self.output is None or self.exp is None:
            return
        if p.get("run_id") != self._own_run_id:
            return                   # 不是這個畫面啟動的量測（例如遠端要求的）：由啟動者負責匯出
        exp, out = self.exp, self.output
        self._main = (self.runner, ds)
        if not self._closing and Experiment.needs_review(ds) and any(len(r.shots) > 1 for r in ds.retained):
            self._log(f"有 {len(ds.retained)} 個保留點：在 QC 視窗挑好每一點要用的數據後存檔")
            self._final_review(ds, lambda d: self._start_export(exp, d, out))
            return
        self._start_export(exp, ds, out)

    def _start_export(self, exp: Experiment, ds, out) -> None:
        self._post = bool(exp.config.get("post")) and len(ds) >= ds.planned_points     # 還要量背景：這段時間不能開始下一次
        if self._post:
            self._set_state("finished")
        self._saving = start_thread(lambda: self._export(exp, ds, out), name="export")

    def _on_exported(self, paths: List[Any]) -> None:
        """全部存好了（含背景與去背）：畫面回到主量測的結果，列出檔名與接下來要做的。"""
        post, self._post = self._post, False
        runner, ds = self._main
        if post and not self.busy:
            self._set_state("finished")
            if ds is not None and self.runner is not runner:
                self._show_result(runner, ds)
        self.saved = list(paths or [])
        if not self.saved:
            return
        sec = max(0.0, time.monotonic() - self._t_start)
        names = [Path(str(p)).name for p in self.saved]
        extra = f"　另外還有 {len(names) - 1} 個檔（{'、'.join(names[1:3])}{'…' if len(names) > 3 else ''}）" if len(names) > 1 else ""
        self.done_text.setText(f"✅ 已存 {names[0]}{extra}　用了 {int(sec // 60)} 分 {int(sec % 60):02d} 秒")
        self.done_text.setToolTip("\n".join(str(p) for p in self.saved))
        self.done_bar.setVisible(True)

    def _show_result(self, runner, ds) -> None:
        """把畫面換回這份量完的數據（背景量測結束後，不要停在背景那一條）。"""
        self._on_started({"dataset": ds, "run_id": runner.run_id})
        self.runner = runner
        self.progress.setMaximum(max(1, len(runner.plan)))
        self.progress.setValue(len(ds))
        if len(ds):
            r = ds.records[-1]
            self._show_shot({"shot": r.data, "index": r.index, "setpoints": r.setpoints})
            for a in self.axes:
                if a.name in r.setpoints:
                    self.axis_rows[a.name].setText(1, f"{r.setpoints[a.name] * a.display_scale:.6g} {a.display_unit}")
        self.refill_heat()

    # ---- QC 挑選（1.0.7）------------------------------------------------------------
    def open_review(self) -> None:
        """量測中提前挑（不存檔；量完會再開一次最後確認）。"""
        ds = getattr(self.runner, "dataset", None) if self.runner is not None else None
        if ds is None or not any(r.retained and len(r.shots) > 1 for r in ds.records):
            self._log("ℹ 目前沒有保留多筆數據的點（手動步進勾「保留此點所有暫存」，或「執行」分頁設「每點重複量測」）")
            return
        from .qc_window import QCWindow

        self._qc = QCWindow(ds, final=False, parent=self.window(), **self._qc_context(ds))
        self._qc.show()

    def _qc_context(self, ds) -> Dict[str, Any]:
        """QC 視窗的多組合檔名預覽：用這次量測的輸出設定排檔名（不寫檔）。"""
        exp, out = self.exp, self.output
        if exp is None or out is None:
            return {}
        return {"name_planner": lambda plan: exp.plan_combination_names(ds, out, plan),
                "split": bool(out.split_by)}

    def _final_review(self, ds, then) -> None:
        from .qc_window import QCWindow

        w = QCWindow(ds, final=True, parent=self.window(), **self._qc_context(ds))
        w.done.connect(then)
        self._qc = w
        w.show()
        w.raise_()

    def _export(self, exp: Experiment, ds, output) -> None:
        plan = getattr(ds, "qc_combinations", None)          # QC 進階：多組合（沒有就是一般匯出）
        try:
            if plan is not None and plan.active():
                try:
                    paths = exp.export_combinations(ds, output, plan)
                except ConfigError as e:                       # 檔名有問題：數據照一般方式存，不會遺失
                    self.station.bus.log(f"⚠ 多組合匯出取消（{e}）；改用目前的選擇存一個檔", "warning")
                    paths = exp.export(ds, output)
            else:
                paths = exp.export(ds, output)
        except Exception as e:  # noqa: BLE001
            self.station.bus.log(f"❌ 匯出失敗：{e}", "error")
            self._tell_exported([])
            return
        self._tell_exported(paths)
        try:
            from ....integrations.lablogviewer import measurement_info

            info = measurement_info(ds, paths=list(paths or []))           # 本機量測：100%
            self.open_reader.emit(list(paths or []), bool(output.split_by), info)
        except RuntimeError:                       # 視窗已經關了
            pass

    def stop_all(self, timeout: float) -> None:
        """關閉程式：停掉現在的量測（後面的背景量測也不做），已量到的點存好檔才回來。"""
        exp, self._closing = self.exp, True
        if exp is not None:
            exp.skip_post = True
        for r in (self.runner, getattr(exp, "post_runner", None)):
            if r is not None and r.is_active:
                r.stop()
                r.wait(timeout)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.MetaCall.value)     # 收到「結束」→ 開始存檔
        self.wait_saved(timeout)
        self._closing = False

    def wait_saved(self, timeout: float) -> None:
        """檔案還在寫就等它寫完（程式結束時背景執行緒會被切斷，檔案會壞掉）。"""
        if self._saving is not None:
            self._saving.join(timeout)

    def _tell_exported(self, paths) -> None:
        try:
            self.exported.emit(list(paths or []))
        except RuntimeError:                       # 視窗已經關了
            pass

    def close_bridge(self) -> None:
        self.bridge.close()


def open_in_lablogviewer(station, paths, split: bool, info=None) -> None:
    """0.0.31：量完存好檔 → 用讀檔程式開啟（雙層分檔不開；settings lablogviewer.open_after_measure）。
    info：寵物經驗值（integrations.lablogviewer.measurement_info）；不開檔時也會只送經驗值。"""
    from ....integrations import lablogviewer

    try:
        r = lablogviewer.after_measure(list(paths or []), split, info)
    except Exception as e:  # noqa: BLE001
        station.bus.log(f"⚠ 無法用讀檔程式開啟：{e}", "warning")
        return
    if r == "missing":
        station.bus.log("ℹ 找不到讀檔程式（LabLogViewer）：從平台下載頁安裝後，量完會自動開啟數據", "info")
    elif r:
        station.bus.log("📖 已用讀檔程式開啟這次的數據")


def _local_runner(run_id: Optional[str]):
    for r in list(Runner._instances):
        if r.run_id == run_id:
            return r
    return None


def _esc(t: Any) -> str:
    import html

    return html.escape(str(t))
