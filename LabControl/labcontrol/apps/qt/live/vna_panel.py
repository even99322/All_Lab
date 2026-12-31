"""即時監控：VNA。

上半部（可以拉小 / 收起）：選 VNA、RF、S 參數、參數（含掃描時間）。
S 參數按鈕依 VNA 的 port 數自動產生（4 port → S11…S44 的 4×4 矩陣，例如 S31、S43）：選 VNA 時自動偵測，
「偵測 port」按鈕重新偵測；ZNA 上已經有 trace 的參數用粗體標示，沒有的量測時自動建立。
下半部：曲線，可以複選 dB / Linear / Real / Imag / Phase / Unwrap phase / IQ（最多 5 種）。
1.0.6 像 VNA 儀器的 diagram：每張圖可以疊幾種曲線（左右兩軸），疊圖與並排同時存在——拖曳圖的 ⠿ 或曲線名稱，
放到另一張圖中間 = 疊上去、放到邊緣 = 放在旁邊；版面：自動（2 張上下、3 張上左右＋下、4 張四方格…）、上下、左右。
可以疊加數據點；「⧉ 曲線視窗」把圖拿出來單獨一個視窗。

刷新：「連續」＋ 間隔（秒）。間隔 = 最短（預設）→ 上一次讀完立刻讀下一次，刷新間隔就是實際量測時間。
VNA 掃描速度用「掃描時間」「自動掃描時間」、點數、IF 頻寬控制。
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

import numpy as np
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....core import qa_range
from ....core.progress import SHOW_S, ReadProgress
from ....core.units import parse_quantity, split_unit
from ....core.waveform import FS
from ....paths import lab_path
from ....settings import setting
from .. import input_range, theme
from ..segmented import Segmented
from ..worker import run_bg
from .wave_editor import WaveField, seconds
from .wave_tools import SIG_KEYS, CombRead, PulseRead, WaveReference
from .traces import (DROP_AFTER, DROP_BEFORE, DROP_CENTER, FORMATS, MAX_TRACES, PLOT_MIME, FormatBar,  # noqa: F401
                     PlotCell, TracePlots, can_overlay, cell_id, grid_positions, key_fmt, key_src, layout_positions,
                     migrate, normalize_groups, overlay_sides, tkey, trace_label, valid_key, view_data)

SPARAMS = ["S11", "S12", "S21", "S22"]
#: 即時監控顯示的 VNA / SHFQC 參數（依序；驅動沒有的略過）
PREFERRED = ["start_freq", "stop_freq", "center_freq", "span", "points", "power", "if_bw", "input_range",
             "integration_time", "averages", "average_mode", "waveform", "pulse_length", "record_length", "record_start",
             "time_step", "shots", "period", "trigger", "trigger_level", "spec_span", "rbw", "spec_averages", "sweep_time",
             "sweep_time_auto"]
#: 頻域介面看 VNA、時域介面看 SHFQC+：種類 → (名稱, 輸出開關的名稱)
KINDS = {"vna": ("VNA", "RF"), "shfqc": ("SHFQC+", "QA 輸出")}
#: SHFQC+ 的即時圖右上角「S21 | 時域 | 頻譜」：掃頻 / 脈衝之後的時域波形 / 只收不送的功率頻譜
S21, WAVE, SPEC = "s21", "time", "spec"
_MODE_TIP = "\n只換這裡看的；量測要存哪一種，在流程圖量測方塊的「量測通道」勾選"
MODES = ((S21, "S21", "掃頻量 S21（跟 VNA 一樣），橫軸是頻率" + _MODE_TIP),
         (WAVE, "時域", "在中心頻率送一個脈衝，記錄收到的波形，橫軸是時間：\n看得到上升、穩態與脈衝結束後的衰減" + _MODE_TIP),
         (SPEC, "頻譜", "QA 不送訊號，只看收到的功率在每個頻率有多少（像頻譜分析儀）：\n"
                      "看泵浦時長出來的頻率梳。泵浦用 SG 通道或外部訊號源" + _MODE_TIP))
#: 模式 → 這個模式的設定檔名稱後面加的字、預設的通道
_MODE_KEY = {S21: "", WAVE: ".time", SPEC: ".spec"}
_MODE_TRACE = {S21: "S21", WAVE: "WAVE", SPEC: "SPEC"}
#: 時域第一次打開時畫的：振幅、I、Q 疊在一張
WAVE_GROUPS = [["WAVE:amp", "WAVE:i", "WAVE:q"]]
#: 主視窗的即時圖讀失敗後多久再試（毫秒）、多久確認一次 RF 開關（秒）
AUTO_RETRY_MS = 5000
#: 主視窗的即時圖間隔選「最短」時，兩次讀取至少隔這麼久（秒）：掃得很快時不必一直重畫，留時間給其他操作
AUTO_MIN_S = 0.1
RF_CHECK_S = 3.0
#: 相容：格式 key → (按鈕文字, y 軸標題)
VIEWS = {k: (v[0], v[1]) for k, v in FORMATS.items()}


def _fmt(v: Any, p: Dict[str, Any]) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ON" if v else "OFF"
    du = p.get("display_unit") or p.get("unit") or ""
    sc = split_unit(du)[1] if du else 1.0
    try:
        return f"{float(v) / (sc or 1.0):.9g}"
    except (TypeError, ValueError):
        return str(v)


class _UIState:
    """LAB/live_ui.json：記住曲線種類、S 參數、刷新間隔（每台電腦自己的偏好）。"""

    def __init__(self) -> None:
        self.path = lab_path("live_ui.json")

    def load(self) -> Dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            return {}

    def save(self, **kw: Any) -> None:
        d = self.load()
        d.update(kw)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


MAX_VIEWS = MAX_TRACES
SOURCE_TIP = "目前的 trace 量哪個 S 參數（點圖上的 trace 名稱換一條）；粗體 = ZNA 上已經有這條 trace"


class PlotWindow(QtWidgets.QMainWindow):
    closed = pyqtSignal()

    def __init__(self, w: QtWidgets.QWidget, title: str, parent: Optional[QtWidgets.QWidget] = None) -> None:
        # 有 parent（Qt 擁有，關閉時由 Qt 刪除）：避免在 closeEvent 裡被 Python 回收而當機
        super().__init__(parent, Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.resize(900, 700)
        self.setCentralWidget(w)
        w.show()

    def closeEvent(self, ev) -> None:
        w = self.takeCentralWidget()
        if w is not None:
            w.setParent(None)
        self.closed.emit()
        super().closeEvent(ev)


#: 1.0.12：常用設定（快速切換）存的參數——起訖頻率（不存中心 / 頻寬，免得互相蓋掉）、點數、功率、IF、平均、掃描時間
PRESET_KEYS = ["start_freq", "stop_freq", "points", "power", "if_bw", "averages", "sweep_time_auto", "sweep_time"]
#: SHFQC 沒有起訖頻率：存中心與頻寬
PRESET_KEYS_SHFQC = ["center_freq", "span", "points", "power", "input_range", "integration_time", "averages",
                     "average_mode"]
PRESET_KEYS_WAVE = ["center_freq", "power", "input_range", "waveform", "pulse_length", "record_length", "record_start",
                    "time_step", "shots", "period", "trigger", "trigger_level"]
PRESET_KEYS_SPEC = ["center_freq", "input_range", "spec_span", "rbw", "spec_averages"]
MAX_PRESETS = 12
DEFAULT_AVG = 10


class AvgEdit(QtWidgets.QWidget):
    """1.0.12：VNA 平均 = 勾選開關 ＋ 次數。關掉時次數保留（不再用 0 表示關閉）；寫入 VNA 時關閉 = 0。"""

    changed = pyqtSignal()
    stepped = pyqtSignal()

    def __init__(self, count: int = DEFAULT_AVG, parent=None) -> None:
        super().__init__(parent)
        from ..digit_edit import WheelLineEdit

        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.check = QtWidgets.QCheckBox("開")
        self.check.setObjectName("vnaAvgOn")
        self.count = WheelLineEdit(str(max(1, int(count))))
        self.count.setObjectName("vnaAvgCount")
        self.count.setMinimumWidth(50)
        self.count.setEnabled(False)
        self.count.setToolTip("平均次數（關掉時保留，下次打開沿用）")
        h.addWidget(self.check)
        h.addWidget(self.count, 1)
        self.check.clicked.connect(lambda on: (self.count.setEnabled(on), self.changed.emit()))
        self.count.textEdited.connect(lambda _t: self.changed.emit())
        self.count.stepped.connect(self.stepped.emit)

    def remembered(self) -> int:
        try:
            return max(1, int(round(float(self.count.text()))))
        except ValueError:
            return DEFAULT_AVG

    def value(self) -> int:
        """寫進 VNA 的值：關閉 = 0，開啟 = 次數（≥ 1）。"""
        return self.remembered() if self.check.isChecked() else 0

    def set_value(self, n: Any, remembered: Optional[int] = None) -> None:
        try:
            n = int(round(float(n or 0)))
        except (TypeError, ValueError):
            n = 0
        self.check.setChecked(n >= 1)
        self.count.setText(str(n if n >= 1 else max(1, int(remembered or self.remembered()))))
        self.count.setEnabled(n >= 1)


def is_shfqc(info: Dict[str, Any]) -> bool:
    """vnas() 的一筆是不是 SHFQC（舊版節點沒有 kind：看名稱）。"""
    kind = str(info.get("kind") or "").lower()
    return kind == "shfqc" if kind else "shfqc" in str(info.get("name") or "").lower()


class VNAPanel(QtWidgets.QWidget):
    message = pyqtSignal(str)
    settings_read = pyqtSignal()             # 剛讀回儀器的設定（self.now）
    connect_requested = pyqtSignal()         # 按了「連線全部儀器」（還沒連線時的畫面）
    mode_changed = pyqtSignal()              # 換了儀器種類或「S21 | 時域 | 頻譜」（標題旁的說明跟著換）
    shown: Optional[Dict[str, Any]] = None   # 圖上畫的（VNA：扣掉漏訊的）；last 是儀器讀到的

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.backend = None
        self.params: Dict[str, Dict[str, Any]] = {}      # name → describe 的參數
        self.rf_param: Optional[Dict[str, Any]] = None
        self.edits: Dict[str, QtWidgets.QWidget] = {}
        self.labels: Dict[str, QtWidgets.QLabel] = {}
        self.dirty: set = set()
        self.busy = False
        self._reading = False
        self._read_since = 0.0                           # 這一次讀取什麼時候開始
        self._same_range = False                         # SHFQC：輸入範圍跟輸出功率一樣 → 改功率時跟著改
        self._gen = 0
        self._cont_gen = 0
        self._cols = 0
        self.last: Optional[tuple] = None
        self.plot_window: Optional[PlotWindow] = None
        self.kind = "vna"                                # 看哪一種儀器（頻域介面 VNA、時域介面 SHFQC）
        self._traces: Dict[str, List[str]] = {}          # 每台可以量的通道（SHFQC：S21、WAVE）
        self._time_traces: Dict[str, List[str]] = {}     # 其中橫軸是時間的（WAVE）；舊版節點沒有 → 空的
        self._power_traces: Dict[str, List[str]] = {}    # 其中量功率的（SPEC）
        self.detached = False                            # 參數放在別的地方（主視窗右下角）
        self._auto = False                               # 主視窗的即時圖：連上就一直讀
        self._user_off = False                           # 使用者自己取消「循環」→ 不再自動打開
        self.now: Dict[str, Any] = {}                    # 剛從儀器讀回來的設定（SI）
        self._auto_error = ""
        self._rf_time = 0.0
        self._retry = QtCore.QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._auto_start)
        self.ui = _UIState()
        saved = self.ui.load()
        self.mode = saved.get("shfqc_mode") if saved.get("shfqc_mode") in _MODE_KEY else S21     # SHFQC 看哪一種（VNA 用不到）

        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(True)
        v.addWidget(self.split, 1)

        # ---- 上半部：參數 ----
        top = QtWidgets.QWidget()
        tl = QtWidgets.QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 4)
        tl.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.vna = QtWidgets.QComboBox()
        self.vna.setMinimumWidth(110)
        self.vna.currentIndexChanged.connect(lambda _i: self.load_params())
        row.addWidget(self.vna)
        self.rf = QtWidgets.QCheckBox("RF 輸出")
        self.rf.clicked.connect(self.set_rf)
        self.rf.toggled.connect(lambda _on: self._show_rf())
        row.addWidget(self.rf)
        row.addSpacing(6)
        self.b_ports = QtWidgets.QPushButton("掃描 port")
        self.b_ports.setToolTip("問 VNA 有幾個 port，並用目前的設定把全部 S 參數（4 port = 16 個）掃一次：\n"
                                "只顯示有接線的 port 組合（穿透高於門檻的 Sij 與那些 port 的 Sii）；\n"
                                "其他的可以在「儀器伺服器 → 右鍵 VNA → S 參數顯示…」打開")
        self.b_ports.clicked.connect(lambda: self.detect_ports())
        row.addWidget(self.b_ports)
        self.ports_label = QtWidgets.QLabel("")
        self.ports_label.setProperty("role", "muted")
        self.ports_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.ports_label, 1)
        tl.addLayout(row)
        self.sgroup = QtWidgets.QButtonGroup(self)
        self.sgroup.setExclusive(True)
        self.sgroup.buttonToggled.connect(lambda b, on: on and not self._quiet_sbtn and self._sparam_changed())
        self._quiet_sbtn = False
        self.sbtn: Dict[str, QtWidgets.QPushButton] = {}
        self.sbox = QtWidgets.QWidget()
        self.sgrid = QtWidgets.QGridLayout(self.sbox)
        self.sgrid.setContentsMargins(0, 0, 0, 0)
        self.sgrid.setHorizontalSpacing(4)
        self.sgrid.setVerticalSpacing(4)
        srow = QtWidgets.QHBoxLayout()
        srow.addWidget(self.sbox)
        srow.addStretch(1)
        tl.addLayout(srow)
        #: 每台 VNA 偵測到的 port 資訊 {名稱: {ports, sparams, traces, source}}
        self.port_info: Dict[str, Dict[str, Any]] = {}
        self._detecting: set = set()
        self._want_sparam = saved.get("sparam") or "S21"
        self._build_sbuttons(SPARAMS, {})
        # 1.0.12：常用設定（快速切換）——點一下套用；右鍵 重新命名 / 用目前設定覆蓋 / 刪除
        prow = QtWidgets.QHBoxLayout()
        prow.setSpacing(4)
        plab = QtWidgets.QLabel("常用")
        plab.setProperty("role", "muted")
        prow.addWidget(plab)
        from ..flow_layout import FlowLayout

        self.preset_box = QtWidgets.QWidget()
        self.preset_flow = FlowLayout(self.preset_box, spacing=4)
        prow.addWidget(self.preset_box, 1)
        self.b_save_preset = QtWidgets.QPushButton("＋ 存成常用")
        self.b_save_preset.setObjectName("vnaSavePreset")
        self.b_save_preset.setToolTip("把目前的設定（起訖頻率、點數、功率、IF、平均、掃描時間、S 參數）存成一個常用設定，"
                                      "之後點一下就切換過去")
        self.b_save_preset.clicked.connect(lambda: self.save_preset())
        prow.addWidget(self.b_save_preset, 0, Qt.AlignmentFlag.AlignTop)
        tl.addLayout(prow)
        self.preset_buttons: List[QtWidgets.QPushButton] = []
        self._avg_memory: Dict[str, int] = dict(saved.get("avg_count") or {})
        self._rebuild_presets()
        self.form_box = QtWidgets.QWidget()
        self.form = QtWidgets.QGridLayout(self.form_box)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setHorizontalSpacing(8)
        self.form.setVerticalSpacing(4)
        tl.addWidget(self.form_box)
        row = QtWidgets.QHBoxLayout()
        self.b_apply = QtWidgets.QPushButton("套用設定")
        self.b_apply.setProperty("primary", True)
        self.b_apply.clicked.connect(self.apply)
        self.b_readp = QtWidgets.QPushButton("讀取設定")
        self.b_readp.clicked.connect(self.read_params)
        self.speed_hint = hint = QtWidgets.QLabel("掃描速度：掃描時間 / 自動、點數、IF 頻寬")
        hint.setProperty("role", "muted")
        hint.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.b_center = QtWidgets.QPushButton("⌖ 最低點置中")
        self.b_center.setObjectName("vnaCenterOnMin")
        self.b_center.setToolTip("把目前曲線的最低點（|S| 最小）的頻率設成中心頻率，頻寬不變（1.0.2）")
        self.b_center.clicked.connect(self.center_on_minimum)
        row.addWidget(self.b_apply)
        row.addWidget(self.b_readp)
        row.addWidget(self.b_center)
        row.addWidget(hint, 1)
        tl.addLayout(row)
        tl.addStretch(1)
        self.top_scroll = QtWidgets.QScrollArea()
        self.top_scroll.setWidgetResizable(True)
        self.top_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.top_scroll.setWidget(top)
        self.top_scroll.installEventFilter(self)         # 參數單獨放時，欄數跟著它的寬度
        self.params_box = QtWidgets.QWidget()
        pl = QtWidgets.QVBoxLayout(self.params_box)
        pl.setContentsMargins(0, 0, 0, 0)
        self.params_empty = QtWidgets.QLabel()
        self.params_empty.setProperty("role", "muted")
        self.params_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.params_empty.setWordWrap(True)
        pl.addWidget(self.params_empty)
        pl.addWidget(self.top_scroll)
        self.split.addWidget(self.params_box)

        # ---- 下半部：曲線 ----
        bot = QtWidgets.QWidget()
        bl = QtWidgets.QVBoxLayout(bot)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.b_read = QtWidgets.QPushButton("▶ 量測")
        self.b_read.setToolTip("量一次曲線")
        self.b_read.clicked.connect(self.read_trace)
        self.cont = QtWidgets.QCheckBox("循環")
        self.cont.setToolTip("一直重複量測（間隔見右邊）")
        self.cont.toggled.connect(self._cont_toggled)
        self.cont.clicked.connect(self._cont_clicked)
        self.interval = QtWidgets.QDoubleSpinBox()
        self.interval.setRange(0.0, 600.0)
        self.interval.setDecimals(1)
        self.interval.setSingleStep(0.5)
        self.interval.setSuffix(" s")
        self.interval.setSpecialValueText("最短")
        self.interval.setToolTip("刷新間隔。「最短」= 讀完一次立刻讀下一次（刷新間隔 = 實際量測時間）")
        self.interval.setValue(float(saved.get("interval", setting("live.vna_interval_s", 0.0)) or 0.0))
        self.interval.valueChanged.connect(lambda val: self.ui.save(interval=val))
        self.interval.setFixedWidth(88)
        self.rate = QtWidgets.QLabel("")
        self.rate.setProperty("role", "muted")
        self.rate.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.b_read)
        row.addWidget(self.cont)
        self.interval_label = QtWidgets.QLabel("間隔")
        self.interval_label.setProperty("role", "muted")
        row.addWidget(self.interval_label)
        row.addWidget(self.interval)
        self.rf_state = QtWidgets.QLabel("")             # 參數不在旁邊時，這裡看得到 RF 開或關
        self.rf_state.setObjectName("vnaRfState")
        row.addWidget(self.rf_state)
        self.over_param: Optional[Dict[str, Any]] = None        # SHFQC：輸入 / 輸出過載（每讀一次看一次）
        self.over_label = QtWidgets.QLabel("")
        self.over_label.setObjectName("overloadWarning")
        self.over_label.hide()
        row.addWidget(self.over_label)
        row.addWidget(self.rate, 100)
        row.addStretch(1)                                # SHFQC：讀取時間換到下面的進度條，這裡只剩空白
        self.b_tools = QtWidgets.QPushButton("圖表工具")
        self.b_tools.setObjectName("vnaPlotTools")
        self.b_tools.setCheckable(True)
        self.b_tools.setToolTip("顯示 / 收起：疊圖、排列、自動範圍、Marker、軸運算")
        self.b_tools.setChecked(bool(saved.get("plot_tools", False)))
        self.b_tools.toggled.connect(self._tools_toggled)
        self.b_tools.hide()
        row.addWidget(self.b_tools)
        self.b_plotwin = QtWidgets.QPushButton("⧉ 曲線視窗")
        self.b_plotwin.setToolTip("把曲線拿出來單獨一個視窗")
        self.b_plotwin.clicked.connect(self.popout_plots)
        row.addWidget(self.b_plotwin)
        # 1.0.39：EP n 次方擬合（量背景、循環時量一筆擬合一筆）
        self.b_ep = QtWidgets.QPushButton("⟡ EP n 擬合")
        self.b_ep.setObjectName("vnaEPButton")
        self.b_ep.setToolTip("開 EP n 次方擬合：在那裡量背景（電流先降到 0）；之後每量一條就去背、擬合 |S|² ∝ |f − f0|ⁿ，"
                             "循環時量一筆擬合一筆")
        self.b_ep.clicked.connect(self.open_ep)
        row.addWidget(self.b_ep)
        self.read_bar = QtWidgets.QProgressBar()         # SHFQC：這一條量到哪裡、花了多久
        self.read_bar.setObjectName("readProgress")
        self.read_bar.setRange(0, 1000)
        self.read_bar.setValue(0)
        self.read_bar.setFormat("")
        self.read_bar.setMaximumHeight(18)
        self.read_bar.setToolTip("掃頻、頻譜：儀器回報量完幾點。時域：儀器平均完要多久（重複週期 × 波形平均）\n"
                                 "「讀取」是從開始到畫出來的時間，「儀器量」是其中真正在量的時間")
        self.read_bar.hide()
        self._read_timer = QtCore.QTimer(self)
        self._read_timer.setInterval(200)
        self._read_timer.timeout.connect(self._show_reading)
        self.b_fit_slot = row.count()                    # SHFQC：這裡放「參考」「脈衝判讀」「τ 衰減擬合」「找梳齒」（下面建圖之後才有）
        fit_row = row
        self.mode_switch = Segmented(MODES, self.mode, "liveModeSwitch")     # SHFQC：S21 | 時域 | 頻譜
        self.mode_switch.chosen.connect(self.set_mode)
        self.mode_switch.hide()
        row.addWidget(self.mode_switch)
        #: LivePanel 設定：回傳 [(電源群組名稱, 目前值 A)]，EP 視窗記錄每一筆的電流
        self.current_provider = None
        bl.addLayout(row)
        bl.addWidget(self.read_bar)
        # 1.0.10：trace 像 VNA 面板——每條 trace = S 參數 ＋ 格式，好幾條可以疊在同一張圖或分開
        sp0 = saved.get("sparam") or "S21"
        tg = saved.get("tgroups")
        if isinstance(tg, list) and tg:
            groups = normalize_groups([g for g in tg if isinstance(g, list)])
        else:                                        # 舊設定：只有格式（views / groups / mode）→ 加上 S 參數
            old = saved.get("groups")
            views = [k for k in (saved.get("views") or ["db"]) if k in FORMATS] or ["db"]
            if isinstance(old, list) and old:
                groups = normalize_groups(migrate(old, sp0))
            else:
                groups = [[tkey(sp0, k) for k in views]] if saved.get("mode") == "overlay" else \
                    [[tkey(sp0, k)] for k in views]
                groups = normalize_groups(groups)
        self.groups: List[List[str]] = groups or [[tkey(sp0, "db")]]
        self.order: List[str] = [k for g in self.groups for k in g]
        self.plots = TracePlots()
        self.view_bar = FormatBar(self.plots, lambda: self.trace())
        self.vbtn = self.view_bar.buttons
        row = self.view_bar.layout()
        row.addSpacing(8)
        from .decay_fit import DecayFit

        self.decay = DecayFit(self.plots, self._pulse_end, self._carrier, self)
        self.refs = WaveReference(self._redraw, self.message.emit, self)
        self.pulse_read = PulseRead(self.refs, self)
        self.comb = CombRead(self.plots, self._setting, self)
        from .ep_tools import FourTool, LeakTool, ZeroRead

        self.leak = LeakTool(lambda sp, n, ok, fail: self.measure_background([], sp, n, ok, fail), self.trace, self.message.emit, self)
        self.leak.changed.connect(self._leak_changed)
        self.zero = ZeroRead(self.plots, self._zero_source, lambda: self.current_provider() if self.current_provider else [], self)
        self.four = FourTool(lambda: list((self.port_info.get(self.name or "") or {}).get("sparams") or SPARAMS),
                             lambda: self.read_trace() if not self.cont.isChecked() else None, self)
        self._sig_keys: List[str] = []                   # 每讀一條時域波形一起讀的設定（參考、脈衝判讀要用）
        self._now: Dict[str, Any] = {}                   # 最近一條量的時候的設定（SI）
        self.refs.button.hide()
        for tool in (self.decay, self.pulse_read, self.comb):
            tool.set_available(False)
        for b in (self.four.button, self.leak.button, self.zero.button,
                  self.comb.button, self.decay.button, self.pulse_read.button, self.refs.button):
            fit_row.insertWidget(self.b_fit_slot, b)
        self.points = QtWidgets.QCheckBox("數據點")
        self.points.setToolTip("在曲線上加畫每個量測點")
        self.points.setChecked(bool(saved.get("points", False)))
        self.points.toggled.connect(self._points_changed)
        row.addWidget(self.points)
        row.addStretch(1)
        bl.addWidget(self.view_bar)
        bl.addWidget(self.zero.row)
        bl.addWidget(self.pulse_read.row)
        bl.addWidget(self.decay.row)
        bl.addWidget(self.comb.row)
        self.tool_bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.tool_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.overlay = QtWidgets.QCheckBox("全部疊圖")
        self.overlay.setToolTip("全部的 trace 畫在同一張圖：第一種單位用左軸，另一種單位用右軸（例如 dB 左、Phase 右）；\n"
                                "疊不下的（第三種單位、Polar / Smith）另開一張。\n"
                                "只想疊其中幾條：拖 trace 名稱到另一張圖的中間；拖到邊緣 = 自己一張放旁邊")
        self.overlay.setChecked(len(self.groups) == 1 and len(self.order) > 1)
        self.overlay.toggled.connect(self._mode_changed)
        row.addWidget(self.overlay)
        self.layout_box = QtWidgets.QComboBox()
        self.layout_box.setObjectName("plotLayout")
        for key, text in (("auto", "自動排列"), ("rows", "上下排列"), ("cols", "左右並排")):
            self.layout_box.addItem(text, key)
        self.layout_box.setToolTip("圖的排法：自動（2 張上下、3 張上左右＋下、4 張四方格…）、全部上下、全部左右")
        self.layout_box.setCurrentIndex(max(0, self.layout_box.findData(saved.get("layout") or "auto")))
        self.layout_box.currentIndexChanged.connect(self._layout_changed)
        row.addWidget(self.layout_box)
        sep = QtWidgets.QFrame()                     # 1.0.36：排列 | 座標軸與 marker 分兩組
        sep.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        sep.setStyleSheet(f"color:{theme.c('border')};")
        row.addSpacing(6)
        row.addWidget(sep)
        row.addSpacing(6)
        for text, tip, fn in (("自動範圍", "所有軸回到自動範圍", lambda: self.plots.auto_range()),
                              ("重設偏移", "拖曳曲線造成的上下偏移歸零", lambda: self.plots.reset_offsets()),
                              ("清除 Marker", "刪除所有 marker（單一 marker：在 marker 上按右鍵）",
                               lambda: self.plots.clear_markers())):
            b = QtWidgets.QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        # 1.0.36：操作說明收進「？ 操作說明」（以前一長串文字撐寬整個 VNA 區，左邊電源欄被擠到很窄）
        row.addStretch(1)
        hint = QtWidgets.QLabel("？ 操作說明")
        hint.setObjectName("plotHelp")
        hint.setProperty("role", "muted")
        hint.setToolTip("點 trace 名稱 = 選它\n拖 trace 名稱或 ⠿：放中間 = 疊圖、放邊緣 = 新的圖\n"
                        "右鍵 = 換 S 參數 / 格式\n雙擊 = marker\n拖曲線 = 上下移動")
        row.addWidget(hint)
        bl.addWidget(self.tool_bar)
        # 0.0.30：x / y 軸各自運算
        self.math_bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.math_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        from ....core.axis_math import FUNCS

        tip = ("對曲線的軸做運算（只影響畫面，不改數據）：例如 y = y**2、y = y - mean(y)、x = log(x)、x = x/1e9。\n"
               "可以用 x、y、數字、+ - * / ** 與函式：" + ", ".join(sorted(FUNCS)) + "\n按 Enter 套用；清空 = 不運算")
        lab = QtWidgets.QLabel("軸運算")
        lab.setToolTip(tip)
        row.addWidget(lab)
        self.x_expr = QtWidgets.QLineEdit(str(saved.get("x_expr") or ""))
        self.y_expr = QtWidgets.QLineEdit(str(saved.get("y_expr") or ""))
        for var, e in (("x", self.x_expr), ("y", self.y_expr)):
            e.setObjectName(f"{var}Expr")
            e.setPlaceholderText(f"{var} = {var}")
            e.setToolTip(tip)
            e.setClearButtonEnabled(True)
            e.setMinimumWidth(110)
            e.editingFinished.connect(self._math_changed)
            row.addWidget(QtWidgets.QLabel(f"{var} ="))
            row.addWidget(e, 1)
        self.math_err = QtWidgets.QLabel("")
        self.math_err.setStyleSheet(f"color:{theme.c('err')};")
        self.math_err.setWordWrap(True)
        row.addWidget(self.math_err, 1)
        bl.addWidget(self.math_bar)
        self.plots.set_points(self.points.isChecked())
        self.plots.set_layout_mode(self.layout_box.currentData())
        self.plots.set_sources(SPARAMS)
        self.plots.set_groups(self.groups)
        self.compact = False
        self.plots.order_changed.connect(self._order_changed)
        self.plots.groups_changed.connect(self._groups_changed)
        self.plots.active_changed.connect(self._active_changed)
        self.plots.message.connect(self.message.emit)
        try:
            self.plots.set_math(self.x_expr.text(), self.y_expr.text())
        except Exception as e:  # noqa: BLE001
            self.math_err.setText(f"⚠ {e}")
        self.plot_holder = QtWidgets.QStackedWidget()
        self.plot_holder.addWidget(self.plots)
        away = QtWidgets.QWidget()
        al = QtWidgets.QVBoxLayout(away)
        lab = QtWidgets.QLabel("曲線在獨立視窗中")
        lab.setProperty("role", "muted")
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        back = QtWidgets.QPushButton("放回這裡")
        back.clicked.connect(lambda: self.plot_window.close() if self.plot_window else None)
        al.addStretch(1)
        al.addWidget(lab)
        al.addWidget(back, 0, Qt.AlignmentFlag.AlignCenter)
        al.addStretch(1)
        self.plot_holder.addWidget(away)
        bl.addWidget(self.plot_holder, 1)
        self.split.addWidget(bot)
        self.split.setCollapsible(1, False)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([200, 500])

        self.empty = QtWidgets.QWidget()                 # 還沒連線：說明＋按鈕，不用去別的地方找
        el = QtWidgets.QVBoxLayout(self.empty)
        self.empty_text = QtWidgets.QLabel()
        self.empty_text.setProperty("role", "muted")
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.b_connect = QtWidgets.QPushButton("連線全部儀器")
        self.b_connect.setObjectName("plotConnectAll")
        self.b_connect.setProperty("primary", True)
        self.b_connect.setToolTip("連線只讀狀態，不會開輸出")
        self.b_connect.clicked.connect(self.connect_requested.emit)
        el.addStretch(1)
        el.addWidget(self.empty_text)
        el.addWidget(self.b_connect, 0, Qt.AlignmentFlag.AlignCenter)
        el.addStretch(1)
        v.addWidget(self.empty)
        self._show(False)

    def _show(self, has: bool) -> None:
        what = KINDS.get(self.kind, KINDS["vna"])[0]
        self.empty_text.setText(f"沒有已連線的 {what}\n連線後會自動開始讀取" if self._auto else f"沒有已連線的 {what}")
        self.params_empty.setText(f"沒有已連線的 {what}")
        self.split.setVisible(has)
        self.empty.setVisible(not has)
        self.top_scroll.setVisible(has and not self.compact)
        self.params_empty.setVisible(not has)

    # ---- 主視窗：曲線在右上、參數在右下 ----------------------------------------------------------
    def set_detached(self, on: bool) -> None:
        """參數（params_box）拿到別的地方放：這裡只剩曲線，圖表工具收成一個按鈕、顯示 RF 狀態。
        on=False：把參數收回曲線上面。"""
        self.detached = bool(on)
        if not on and self.split.indexOf(self.params_box) < 0:
            self.split.insertWidget(0, self.params_box)
            self.split.setCollapsible(1, False)
            self.split.setStretchFactor(0, 0)
            self.split.setStretchFactor(1, 1)
            self.split.setSizes([200, 500])
            self.params_box.show()
        self.b_tools.setVisible(on)
        self.rf_state.setVisible(on)
        self.interval_label.setVisible(not on)           # 這一排按鈕多，省一點寬度
        self.b_plotwin.setText("⧉" if on else "⧉ 曲線視窗")
        self.speed_hint.setVisible(not on)
        self._tools_visible()
        self._cols = 0
        self._layout_form()

    def _tools_toggled(self, on: bool) -> None:
        self.ui.save(plot_tools=bool(on))
        self._tools_visible()

    def _tools_visible(self) -> None:
        show = not self.compact and (not self.detached or self.b_tools.isChecked())
        self.tool_bar.setVisible(show)
        self.math_bar.setVisible(show)

    def _show_rf(self) -> None:
        what = KINDS.get(self.kind, KINDS["vna"])[1]
        on = self.rf.isChecked()
        self.rf_state.setText(f"{what} 開" if on else f"{what} 關（照樣讀取）")
        self.rf_state.setStyleSheet(f"color:{theme.c('ok' if on else 'muted')};")

    def _show_overload(self, what: str) -> None:
        self.over_label.setText(f"⚠ {what}過載" if what else "")
        self.over_label.setStyleSheet(f"color:{theme.c('err')}; font-weight:700;")
        self.over_label.setToolTip("訊號超過「輸入範圍」：波形會失真，也可能損壞儀器。\n把功率調低，或把輸入範圍調高"
                                   if "輸入" in what else
                                   "輸出超過範圍，送出的波形會失真：把功率調低，或用平頂高斯代替方波（方波會過衝）")
        self.over_label.setVisible(bool(what))

    # ---- 頻域（VNA）/ 時域（SHFQC+）-------------------------------------------------------------
    def _k(self, key: str) -> str:
        """每種儀器（SHFQC 的 S21、時域）各記各的畫面設定（VNA 用原本的名稱）。"""
        return key if self.kind == "vna" else f"{key}@{self.kind}{_MODE_KEY[self.mode]}"

    @property
    def is_wave(self) -> bool:
        """正在看 SHFQC 的時域波形（橫軸是時間）。"""
        return self.kind == "shfqc" and self.mode == WAVE

    @property
    def is_spec(self) -> bool:
        """正在看 SHFQC 的頻譜（只收不送）。"""
        return self.kind == "shfqc" and self.mode == SPEC

    def note(self) -> str:
        """標題旁的說明。"""
        if self.kind == "vna":
            return "連上就一直讀，RF 開或關都讀"
        return {WAVE: "送一個脈衝，記錄收到的波形", SPEC: "只收不送，看每個頻率收到多少功率"}.get(
            self.mode, "掃頻量 S21，輸出開或關都讀")

    def set_kind(self, kind: str) -> None:
        """換成看 VNA 或 SHFQC+：儀器清單只列那一種，trace、常用設定各記各的。"""
        if kind != self.kind:
            self._switch(kind, self.mode)

    def set_mode(self, mode: str) -> None:
        """SHFQC 的即時圖：S21 掃頻 / 時域波形 / 頻譜。只換這裡看的，不改量測方案。"""
        self.mode_switch.set_current(mode)
        if mode != self.mode:
            self._switch(self.kind, mode)
            self.ui.save(shfqc_mode=mode)

    def _switch(self, kind: str, mode: str) -> None:
        self._save_groups()
        same = kind == self.kind
        self.kind, self.mode = kind, mode
        self._gen += 1
        self.cont.setChecked(False)
        self._user_off = False
        self._auto_error = ""
        self.params, self.rf_param, self.over_param, self.last, self.shown = {}, None, None, None, None
        self.now = {}
        self._show_overload("")
        self._build_form()
        saved = self.ui.load()
        own = "S21" if kind == "vna" else _MODE_TRACE[mode]
        self._want_sparam = saved.get(self._k("sparam")) or own
        tg = saved.get(self._k("tgroups"))
        groups = normalize_groups([g for g in tg if isinstance(g, list)]) if isinstance(tg, list) else []
        self.groups = groups or ([list(g) for g in WAVE_GROUPS] if self.is_wave else [[tkey(self._want_sparam, "dbm" if self.is_spec else "db")]])
        self.order = [k for g in self.groups for k in g]
        self.plots.clear()
        if not self.compact:
            self.plots.set_groups(self.groups)
            self.groups = [list(g) for g in self.plots.groups]       # 格式不合這個領域的已經換掉
            self.order = [k for g in self.groups for k in g]
        self.refs.button.setVisible(self.is_wave)
        self.pulse_read.set_available(self.is_wave)
        self.decay.set_available(self.is_wave)
        self.comb.set_available(self.is_spec)
        self.zero.set_available(kind == "vna" or mode == S21)
        self.leak.button.setVisible(kind == "vna" or mode == S21)
        self.four.button.setVisible(kind == "vna")
        self._now = {}
        for name, e in (("x_expr", self.x_expr), ("y_expr", self.y_expr)):    # 軸運算：頻率用的算式不能套到時間
            e.setText(str(saved.get(self._k(name)) or ""))
        self._math_changed()
        self._build_sbuttons(self._default_sparams(None), {})
        vna = kind == "vna"
        for w in (self.b_ports, self.ports_label, self.b_ep, self.sbox):      # port、EP 擬合只有 VNA 有
            w.setVisible(vna)
        self.mode_switch.setVisible(not vna)
        self.rate.setVisible(vna)
        self.read_bar.setVisible(not vna)
        self._say("")
        self.mode_switch.set_current(self.mode)
        self.b_center.setVisible(vna or self.mode == S21)
        self.rf.setText("RF 輸出" if vna else KINDS[kind][1])
        self._show_rf()
        self._rebuild_presets()
        if not same:                                   # 只換 S21 / 時域：同一台儀器，清單不變
            self.vna.blockSignals(True)
            self.vna.clear()
            self.vna.blockSignals(False)
            self._show(False)
        self.mode_changed.emit()
        self.reload()

    def _default_sparams(self, name: Optional[str]) -> List[str]:
        """這個畫面可以選的通道：SHFQC 依「S21 | 時域 | 頻譜」分開。"""
        if self.kind == "vna":
            return SPARAMS
        time_ones, power_ones = (d.get(name or "") or [t] for d, t in ((self._time_traces, "WAVE"), (self._power_traces, "SPEC")))
        if self.mode != S21:
            return time_ones if self.is_wave else power_ones
        return [t for t in self._traces.get(name or "", []) if t not in time_ones + power_ones] or ["S21"]

    # ---- 一直讀（主視窗的即時圖）-----------------------------------------------------------------
    def set_auto(self, on: bool) -> None:
        """連上儀器就自動循環讀取，量測結束後自動恢復（RF 開或關都讀，不改輸出）。

        使用者自己取消「循環」後不再自動打開；遠端節點不自動讀（每一條都要經過 Hub，一直讀很吃流量），要看自己勾「循環」。"""
        self._auto = bool(on)
        self._show(self.vna.count() > 0)
        self._auto_start()

    def _auto_start(self) -> None:
        if (self._auto and not self._user_off and not self.busy and self.name and self.params
                and not getattr(self.backend, "remote", False) and not self.cont.isChecked()):
            self.cont.setChecked(True)

    def _cont_clicked(self, on: bool) -> None:
        self._user_off = not on

    def _on_screen(self) -> bool:
        return any(w.isVisible() and not w.window().isMinimized() for w in (self, self.plots))

    # ---- 曲線種類 / 視窗 -------------------------------------------------------------
    def selected_views(self) -> List[str]:
        """目前的 trace（依排列順序）。"""
        return list(self.order)

    def set_views(self, views: List[str]) -> None:
        """指定 trace（"S21:db"；只寫格式 = 目前的 S 參數）：每條一張（「全部疊圖」勾著 → 一張）。"""
        sp = self.trace()
        views = [k if ":" in k else tkey(sp, k) for k in dict.fromkeys(views)]
        views = [self.plots.fit_domain(k) for k in views if valid_key(k)][:MAX_TRACES] or \
            [self.plots.fit_domain(tkey(sp, "db"))]
        self.groups = normalize_groups([views] if self.overlay.isChecked() else [[k] for k in views])
        self.order = [k for g in self.groups for k in g]
        if not getattr(self, "compact", False):
            self.plots.set_groups(self.groups, emit=True)
        self._save_groups()

    def _save_groups(self) -> None:
        self.ui.save(**{self._k("tgroups"): self.groups, self._k("sparam"): self.trace()})

    def _mode_changed(self, on: bool) -> None:
        self.groups = normalize_groups([list(self.order)] if on else [[k] for k in self.order])
        self.order = [k for g in self.groups for k in g]
        if not getattr(self, "compact", False):
            self.plots.set_groups(self.groups)
        self._save_groups()
        if on and len(self.groups) > 1:
            self.message.emit("全部疊圖只畫兩種單位（左右兩軸），其他的另開一張；Polar / Smith 只跟 Polar / Smith 疊")

    def _layout_changed(self, _i: int) -> None:
        mode = self.layout_box.currentData()
        self.plots.set_layout_mode(mode)
        self.ui.save(layout=mode)

    def _groups_changed(self, groups: List[List[str]]) -> None:
        """拖曳 / 新增 / 刪除 / 改 trace 之後：記住分組，「全部疊圖」跟著目前狀態；新的 S 參數 → 重新讀一次。"""
        if getattr(self, "compact", False):
            return
        need = set(self.plots.sources_used()) - set(self._have_sources())
        self.groups = [list(g) for g in groups]
        self.order = [k for g in self.groups for k in g]
        self.overlay.blockSignals(True)
        self.overlay.setChecked(len(self.groups) == 1 and len(self.order) > 1)
        self.overlay.blockSignals(False)
        self._save_groups()
        if need and not self.cont.isChecked():
            self.read_trace()

    def _have_sources(self) -> List[str]:
        data = self.last[2] if self.last else None
        return list(data) if isinstance(data, dict) else []

    def _active_changed(self, k: str) -> None:
        """目前的 trace 換了：S 參數按鈕跟著它。"""
        sp = key_src(k) if k else ""
        b = self.sbtn.get(sp)
        if b is not None and not b.isChecked():
            self._quiet_sbtn = True
            b.setChecked(True)
            self._quiet_sbtn = False
        if sp:
            self._want_sparam = sp

    def set_compact(self, on: bool) -> None:
        """嵌在主視窗時只顯示目前 S 參數的 dB 曲線與「量測 / 循環」；其餘在獨立視窗。"""
        self.compact = bool(on)
        self.top_scroll.setVisible(not on)
        for w in (self.view_bar, self.b_plotwin, self.interval, self.interval_label):
            w.setVisible(not on)
        self._tools_visible()
        if on:
            if self.plot_window is not None:
                self.plot_window.close()
            self.plots.set_groups([[tkey(self.trace(), "db")]])
        else:
            self.plots.set_groups(self.groups)

    def _math_changed(self) -> None:
        x, y = self.x_expr.text().strip(), self.y_expr.text().strip()
        if (x, y) == getattr(self, "_math_last", None):
            return
        try:
            self.plots.set_math(x, y)
        except Exception as e:  # noqa: BLE001
            self.math_err.setText(f"⚠ {e}")
            return
        self._math_last = (x, y)
        err = getattr(self.plots.math, "error", "")
        self.math_err.setText(f"⚠ {err}" if err else "")
        self.ui.save(**{self._k("x_expr"): x, self._k("y_expr"): y})
        if self.plots.math.active:
            self.message.emit(f"軸運算：{self.plots.math_text()}")

    def _order_changed(self, order: List[str]) -> None:
        self.order = list(order)

    def _points_changed(self, on: bool) -> None:
        self.plots.set_points(on)
        self.ui.save(points=bool(on))

    def _sparam_changed(self, *_a) -> None:
        """S 參數按鈕：改目前的 trace 量的 S 參數（像 VNA 的 Meas 鍵）。"""
        sp = self.trace()
        self._want_sparam = sp
        k = self.plots.active
        if getattr(self, "compact", False):
            self.plots.set_groups([[tkey(sp, "db")]])
        elif k and key_src(k) != sp:
            self.plots.retype(k, src=sp)
        self.ui.save(**{self._k("sparam"): sp})
        if not self.cont.isChecked():
            self.read_trace()

    # ---- S 參數按鈕（依 port 數）-------------------------------------------------------
    def _build_sbuttons(self, params: List[str], traces: Dict[str, List[str]], visible: Optional[List[str]] = None,
                        levels: Optional[Dict[str, float]] = None) -> None:
        """重建 S 參數按鈕：n port → n×n 矩陣（第 i 列 = Si1…Sin）；ZNA 上已有 trace 的用粗體。"""
        from ....core.sparams import ports_of

        for b in list(self.sbtn.values()):
            self.sgroup.removeButton(b)
            b.setParent(None)
            b.deleteLater()
        self.sbtn.clear()
        have = {k.upper(): v for k, v in (traces or {}).items()}
        levels = dict(levels or {})
        show = set(visible) if visible else set(params)
        for k, sp in enumerate(params):
            if sp not in show:                       # 1.0.10：沒接線的 port 組合不顯示（儀器伺服器可以打開）
                continue
            b = QtWidgets.QPushButton(sp)
            b.setCheckable(True)
            b.setMinimumWidth(62)                    # 1.0.36：50 太窄，S21 只看得到 S2
            lv = f"，掃描時 {levels[sp]:.1f} dB" if sp in levels else ""
            if sp.upper() in have:
                f = b.font()
                f.setBold(True)
                b.setFont(f)
                b.setToolTip(f"目前的 trace 量 {sp}（ZNA 上已有：{', '.join(have[sp.upper()])}{lv}）")
            else:
                b.setToolTip(f"目前的 trace 量 {sp}（ZNA 上沒有這條 trace，量測時自動建立 LC_{sp}{lv}）")
            pp = ports_of(sp)
            r, c = (pp[0] - 1, pp[1] - 1) if pp else (0, k)
            self.sgroup.addButton(b)
            self.sbtn[sp] = b
            self.sgrid.addWidget(b, r, c)
            b.setEnabled(not self.busy)
        k = self.plots.active if hasattr(self, "plots") else ""
        cur = key_src(k) if k else self._want_sparam
        want = cur if cur in self.sbtn else (self._want_sparam if self._want_sparam in self.sbtn else
                                             ("S21" if "S21" in self.sbtn else next(iter(self.sbtn), None)))
        if want:
            self._quiet_sbtn = True
            self.sbtn[want].setChecked(True)
            self._quiet_sbtn = False
            if hasattr(self, "plots") and not getattr(self, "compact", False) and self.port_info.get(self.name or ""):
                for k in list(self.plots.views):                 # 原本的 S 參數不見了（port 變少 / 沒接線）
                    if key_src(k) not in self.sbtn:
                        self.plots.retype(k, src=want)
        if hasattr(self, "plots"):
            self.plots.set_sources([p for p in params if p in self.sbtn])

    def _apply_ports(self, name: Optional[str]) -> None:
        info = self.port_info.get(name or "")
        if info:
            params = list(info.get("sparams") or SPARAMS)
            vis = [s for s in (info.get("visible") or params) if s in params] or params
            self._build_sbuttons(params, info.get("traces") or {}, vis, info.get("levels") or {})
            hidden = len(params) - len(vis)
            txt = f"{info.get('ports')} port"
            if hidden:
                txt += f" · 顯示有接線的 {len(vis)} 個" + ("（伺服器手動選的）" if info.get("manual") else "")
            self.ports_label.setText(txt)
            lv = info.get("levels") or {}
            self.ports_label.setToolTip(f"來源：{info.get('source', '')}"
                                        + ("\n掃描（|S| 中位數）：" + "　".join(f"{k} {v:.1f} dB" for k, v in lv.items())
                                           if lv else "")
                                        + ("\n其他的在「儀器伺服器 → 右鍵 VNA → S 參數顯示…」打開" if hidden else ""))
        else:
            self._build_sbuttons(self._default_sparams(name), {})
            self.ports_label.setText("")

    def detect_ports(self, quiet: bool = False) -> None:
        """「偵測 port」：問 VNA 的 port 數與現有 trace，重建 S 參數按鈕。"""
        be, name, gen = self.backend, self.name, self._gen
        if be is None or not name or name in self._detecting:
            return
        if not hasattr(be, "vna_ports"):
            return
        self._detecting.add(name)
        self.b_ports.setEnabled(False)
        self.ports_label.setText("偵測中…")

        def done():
            self._detecting.discard(name)
            self.b_ports.setEnabled(not self.busy)

        def ok(info):
            done()
            if gen != self._gen:
                return
            self.port_info[name] = dict(info or {})
            if name == self.name:
                self._apply_ports(name)
            if not quiet:
                vis = (info or {}).get("visible") or []
                self.message.emit(f"{name}：{info.get('ports')} port（{info.get('source', '')}），"
                                  f"有接線 / 顯示 {len(vis) or len(info.get('sparams') or [])} 個 S 參數："
                                  + ", ".join(vis))

        def fail(m):
            done()
            if name == self.name:
                self._apply_ports(name)
            self.message.emit(f"❌ 偵測 {name} 的 port 失敗：{m}")
        scan = (not quiet) and hasattr(be, "vna_scan")          # 按鈕：用目前設定重新掃描哪些 port 有接線
        run_bg(lambda: be.vna_scan(name) if scan else be.vna_ports(name), ok, fail)

    def _on_ports(self, p: Dict[str, Any]) -> None:
        name, info = p.get("name"), p.get("info")
        if not name or not isinstance(info, dict):
            return
        self.port_info[name] = dict(info)
        if name == self.name:
            self._apply_ports(name)

    def popout_plots(self) -> None:
        if self.plot_window is not None:
            self.plot_window.raise_()
            return
        self.plot_holder.removeWidget(self.plots)
        self.plot_holder.setCurrentIndex(0)
        w = PlotWindow(self.plots, f"VNA 曲線 — {self.vna.currentText() or 'VNA'}", self)
        w.closed.connect(self._plots_back)
        self.plot_window = w
        self.b_plotwin.setEnabled(False)
        w.show()

    def _plots_back(self) -> None:
        self.plot_window = None
        self.plot_holder.insertWidget(0, self.plots)
        self.plot_holder.setCurrentWidget(self.plots)
        self.plots.show()
        self.b_plotwin.setEnabled(True)

    # ---- 資料 ---------------------------------------------------------------------
    def set_backend(self, backend) -> None:
        self.backend = backend
        self._gen += 1
        st = getattr(backend, "station", None)
        if st is not None and getattr(self, "_ports_bus", None) is not st.bus:
            from ..bridge import QtEventBridge

            self._ports_bus = st.bus                  # 1.0.10：連線時的掃描 / 伺服器改顯示 → 按鈕跟著變
            self._ports_bridge = QtEventBridge(st.bus, "vna.ports", parent=self)
            self._ports_bridge.on("vna.ports", self._on_ports)
        self.params, self.last, self.shown = {}, None, None
        self.now = {}
        self.leak.forget()
        self.port_info.clear()
        self._detecting.clear()
        self.cont.setChecked(False)
        self.plots.clear()
        self.reload()

    def reload(self) -> None:
        be, gen = self.backend, self._gen
        if be is None:
            return

        def ok(vnas):
            if gen != self._gen:
                return
            vnas = [x for x in vnas or [] if is_shfqc(x) == (self.kind == "shfqc")]
            self._traces = {x["name"]: list(x.get("traces") or []) for x in vnas}
            self._time_traces = {x["name"]: list(x.get("time_traces") or []) for x in vnas}
            self._power_traces = {x["name"]: list(x.get("power_traces") or []) for x in vnas}
            cur = self.vna.currentData()
            self.vna.blockSignals(True)
            self.vna.clear()
            for x in vnas:
                self.vna.addItem(x.get("label") or x["name"], x["name"])
                if x.get("ports"):
                    self.port_info[x["name"]] = dict(x["ports"])
            i = self.vna.findData(cur)
            self.vna.setCurrentIndex(max(i, 0))
            self.vna.blockSignals(False)
            self._show(bool(vnas))
            if not vnas:
                self.cont.setChecked(False)
            if vnas and (cur != self.vna.currentData() or not self.params):
                self.load_params()
        run_bg(be.vnas, ok, lambda m: self.message.emit(f"讀取 VNA 失敗：{m}"))

    @property
    def name(self) -> Optional[str]:
        return self.vna.currentData()

    def load_params(self) -> None:
        be, name, gen = self.backend, self.name, self._gen
        if be is None or not name:
            return
        if self.kind == "shfqc":                       # 節點的 Lab Control 太舊：沒有時域波形、頻譜可以讀
            has = {WAVE: bool(self._time_traces.get(name)), SPEC: bool(self._power_traces.get(name))}
            for mode, ok_ in has.items():
                self.mode_switch.buttons[mode].setEnabled(ok_)
            if not has.get(self.mode, True):
                what = "時域波形" if self.is_wave else "頻譜"
                self.message.emit(f"{name} 那台電腦的 Lab Control 還沒有{what}，先更新那台；改看 S21")
                self._switch(self.kind, S21)
                return
        self._apply_ports(name)
        self.leak.select(name)
        if self.kind == "vna" and name not in self.port_info:   # 自動偵測（每台 VNA 一次；之後按「偵測 port」重新偵測）
            self.detect_ports(quiet=True)

        def ok(d):
            if gen != self._gen:
                return
            allp: Dict[str, Dict[str, Any]] = {}
            for g in sorted(d.get("groups") or [], key=lambda g: bool(g.get("channel"))):
                for p in g["params"]:                 # 儀器本身的優先：SHFQC 的 SG 通道也有同名的 output、power
                    allp.setdefault(p["name"], p)
            shown = set(self._default_sparams(name))       # 只列這個畫面用得到的（S21：span、點數…；時域：脈衝長度…）
            self.params = {k: allp[k] for k in PREFERRED
                           if k in allp and (not allp[k].get("traces") or shown & set(allp[k]["traces"]))}
            self.rf_param = allp.get("output")
            self.over_param = allp.get("overload") if self.kind == "shfqc" else None
            self._sig_keys = [k for k in SIG_KEYS if k in self.params] if self.is_wave else []
            self._build_form()
            self.read_params()
            self._auto_start()
        run_bg(lambda: be.describe(name), ok, lambda m: self.message.emit(f"讀取 {name} 參數失敗：{m}"))

    def _build_form(self) -> None:
        if not hasattr(self, "_wheel_apply"):
            self._wheel_apply = QtCore.QTimer(self)
            self._wheel_apply.setSingleShot(True)
            self._wheel_apply.timeout.connect(lambda: self.dirty and not self.busy and self.apply())
        for w in list(self.edits.values()) + list(self.labels.values()):
            w.setParent(None)
            w.deleteLater()
        self.edits.clear()
        self.labels.clear()
        self.dirty.clear()
        for k, p in self.params.items():
            du = p.get("display_unit") or p.get("unit") or ""
            lab = QtWidgets.QLabel(f"{p.get('label') or k}" + (f"（{du}）" if du and p.get("kind") != "bool" else ""))
            lab.setProperty("role", "muted")
            lab.setToolTip(p["ref"] + (f"\n{p['doc']}" if p.get("doc") else ""))
            if k == "averages" and p.get("settable"):
                e = AvgEdit(self._avg_memory.get(self.name or "", DEFAULT_AVG))
                e.changed.connect(lambda k=k: self._mark(k))
                e.stepped.connect(lambda k=k: (self._mark(k), self._wheel_apply.start(700)))
                e.count.returnPressed.connect(self.apply)
                lab.setText("平均")
                lab.setToolTip(lab.toolTip() + "\n勾選 = 開啟平均並用右邊的次數；不勾 = 關閉（次數保留）")
            elif k == "waveform" and p.get("settable"):          # 脈衝波形：縮圖＋編輯視窗，自己一整列
                e = WaveField("", self._pulse_seconds)
                e.edited.connect(lambda k=k: self._mark(k))
                e.edit.returnPressed.connect(self.apply)
                e.chosen.connect(self.apply)                     # 編輯視窗按「套用」= 直接寫進儀器
            elif k == "trigger" and p.get("settable") and p.get("choices"):
                e = QtWidgets.QComboBox()
                e.addItems([str(c) for c in p["choices"]])
                e.activated.connect(lambda _i, k=k: self._mark(k))
            elif p.get("kind") == "bool" and p.get("settable"):
                e: QtWidgets.QWidget = QtWidgets.QCheckBox()
                e.clicked.connect(lambda _c, k=k: self._mark(k))
            elif p.get("settable"):
                from ..digit_edit import WheelLineEdit

                e = WheelLineEdit()                  # 0.0.28：滾輪 / ↑↓ 調整游標那一位，停手 0.7 秒後寫入 VNA
                e.textEdited.connect(lambda _t, k=k: self._mark(k))
                e.stepped.connect(lambda k=k: (self._mark(k), self._wheel_apply.start(700)))
                e.returnPressed.connect(self.apply)
                e.setMinimumWidth(70)
            else:
                e = QtWidgets.QLabel("—")
            e.setToolTip(lab.toolTip())
            e.setEnabled(not self.busy or isinstance(e, QtWidgets.QLabel))
            self.edits[k], self.labels[k] = e, lab
        wave, length = self.edits.get("waveform"), self.edits.get("pulse_length")
        if isinstance(wave, WaveField) and isinstance(length, QtWidgets.QLineEdit):
            length.textChanged.connect(lambda _t: wave.refresh())      # 縮圖跟著脈衝長度
        self._cols = 0
        self._layout_form()

    def _layout_form(self) -> None:
        w = self.top_scroll.viewport().width() if self.detached else self.width()
        cols = 3 if w >= 760 else (2 if w >= 400 else 1)
        if cols == self._cols or not self.edits:
            return
        self._cols = cols
        while self.form.count():
            self.form.takeAt(0)
        cell = 0
        for k, e in self.edits.items():
            if isinstance(e, WaveField):                 # 自己一整列
                r = -(-cell // cols)
                self.form.addWidget(self.labels[k], r, 0, Qt.AlignmentFlag.AlignTop)
                self.form.addWidget(e, r, 1, 1, cols * 2 - 1)
                cell = (r + 1) * cols
                continue
            r, c = divmod(cell, cols)
            self.form.addWidget(self.labels[k], r, c * 2)
            self.form.addWidget(e, r, c * 2 + 1)
            cell += 1
        for c in range(6):
            self.form.setColumnStretch(c, 1 if c % 2 and c < cols * 2 else 0)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._layout_form()

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if obj is self.top_scroll and ev.type() == QtCore.QEvent.Type.Resize and self.detached:
            QtCore.QTimer.singleShot(0, self._layout_form)
        return super().eventFilter(obj, ev)

    def _pulse_seconds(self) -> float:
        e = self.edits.get("pulse_length")
        du = self.params.get("pulse_length", {}).get("display_unit") or "s"
        return seconds(f"{e.text()} {du}") if isinstance(e, QtWidgets.QLineEdit) else 2e-6

    def _pulse_end(self) -> Optional[float]:
        """送出的波形有多長（秒）。"""
        e = self.edits.get("waveform")
        wave = e.preview.wave if isinstance(e, WaveField) else None
        return wave.size / FS if wave is not None else self._pulse_seconds() if "pulse_length" in self.edits else None

    def _carrier(self) -> float:
        e = self.edits.get("center_freq")
        try:
            return parse_quantity(e.text(), self.params["center_freq"].get("display_unit") or "Hz")
        except Exception:  # noqa: BLE001 — 還沒讀到設定
            return 0.0

    def _mark(self, k: str) -> None:
        self.dirty.add(k)
        self.edits[k].setStyleSheet(f"border:1px solid {theme.c('warn')}; border-radius:6px;")
        if k == "input_range":
            self._same_range = False                     # 自己設的：之後改功率不動它（套用後再看是不是一樣）
        elif k == "power" and self._same_range and self._setting("power") is not None:
            self._set_input_range(qa_range.match(self._setting("power")))

    def _set_input_range(self, dbm: float) -> None:
        e = self.edits.get("input_range")
        if isinstance(e, QtWidgets.QLineEdit) and self._setting("input_range") != dbm:
            same = self._same_range
            e.setText(_fmt(dbm, self.params["input_range"]))
            self._mark("input_range")
            self._same_range = same

    def _input_range_ok(self) -> bool:
        """要套用的輸入範圍比輸出功率低 → 先問；取消 → False（表單留著，沒有寫進儀器）。"""
        if self.kind != "shfqc" or not self.dirty & {"power", "input_range"}:
            return True
        power, rng = self._setting("power"), self._setting("input_range")      # 頻譜沒有功率：不用問
        if power is None or rng is None:
            return True
        self._wheel_apply.stop()                         # 問的時候不要又自動套用一次
        use = input_range.check(self, self.name or "", power, rng)
        if use is None:
            self.message.emit("沒有套用：輸入範圍比輸出功率低")
            return False
        self._set_input_range(use)
        return True

    def read_params(self) -> None:
        be, gen = self.backend, self._gen
        refs = [p["ref"] for p in self.params.values()]
        rf = self.rf_param
        if rf:
            refs.append(rf["ref"])
        if be is None or not refs:
            return

        def ok(vals):
            if gen != self._gen:
                return
            self.now = {k: vals[p["ref"]][0] for k, p in self.params.items() if p["ref"] in vals and not vals[p["ref"]][1]}
            if None not in (self.now.get("power"), self.now.get("input_range")) and not self.dirty & {"power", "input_range"}:
                self._same_range = qa_range.paired(self.now["power"], self.now["input_range"])
            for k, p in self.params.items():
                v, err = vals.get(p["ref"], (None, ""))
                e = self.edits.get(k)
                if e is None or k in self.dirty:
                    continue
                if isinstance(e, AvgEdit):
                    if not err:
                        e.set_value(v, self._avg_memory.get(self.name or ""))
                        self._remember_avg(e)
                elif isinstance(e, QtWidgets.QCheckBox):
                    e.setChecked(bool(v))
                elif isinstance(e, QtWidgets.QComboBox):
                    e.setCurrentText(str(v or ""))
                else:
                    e.setText("錯誤" if err else _fmt(v, p))
                if err:
                    e.setToolTip(err)
            if rf:
                v, err = vals.get(rf["ref"], (None, ""))
                self.rf.setChecked(bool(v))
            self.settings_read.emit()
        run_bg(lambda: be.get(refs), ok, lambda m: self.message.emit(f"讀取設定失敗：{m}"))

    def pending(self) -> List[tuple]:
        """要寫入的 (ref, 值)。改了掃描時間 → 同時關掉自動掃描時間。"""
        todo = []
        for k in self.params:
            if k not in self.dirty:
                continue
            p, e = self.params[k], self.edits[k]
            if isinstance(e, AvgEdit):
                lim = p.get("limits") or []             # SHFQC 的平均最少 1 次（沒有「關閉 = 0」）
                least = int(lim[0]) if lim and lim[0] is not None else 0
                todo.append((p["ref"], max(e.value(), least)))
                self._remember_avg(e)
                continue
            if isinstance(e, QtWidgets.QCheckBox):
                todo.append((p["ref"], bool(e.isChecked())))
                continue
            text = e.currentText() if isinstance(e, QtWidgets.QComboBox) else e.text().strip()
            du = p.get("display_unit") or p.get("unit") or ""
            val = parse_quantity(text, du) if p.get("kind") in ("float", "int") else text
            if p.get("kind") == "int":
                val = int(round(val))
            todo.append((p["ref"], val))
        if "sweep_time" in self.dirty and "sweep_time_auto" in self.params and "sweep_time_auto" not in self.dirty:
            todo.append((self.params["sweep_time_auto"]["ref"], False))
        return todo

    def apply(self) -> None:
        be = self.backend
        if be is None or not self.dirty or self.busy or not self._input_range_ok():
            return
        try:
            todo = self.pending()
        except Exception as e:  # noqa: BLE001
            self.message.emit(f"無法解析：{e}")
            return

        def work():
            return [(r, be.set(r, v)) for r, v in todo]

        def ok(_res):
            for k in list(self.dirty):
                self.edits[k].setStyleSheet("")
            self.dirty.clear()
            self.message.emit(f"✔ 已套用 {len(todo)} 項 {KINDS[self.kind][0]} 設定")
            self.read_params()
            if not self.cont.isChecked():
                self.read_trace()
        run_bg(work, ok, lambda m: self.message.emit(f"❌ 套用失敗：{m}"))

    # ---- 1.0.12：平均次數記憶、常用設定 -----------------------------------------------------
    def _remember_avg(self, e: "AvgEdit") -> None:
        name = self.name or ""
        n = e.remembered()
        if self._avg_memory.get(name) != n:
            self._avg_memory[name] = n
            self.ui.save(avg_count=dict(self._avg_memory))

    def presets(self) -> List[Dict[str, Any]]:
        return [p for p in (self.ui.load().get(self._k("vna_presets")) or []) if isinstance(p, dict) and p.get("name")]

    def _save_presets(self, presets: List[Dict[str, Any]]) -> None:
        self.ui.save(**{self._k("vna_presets"): presets[:MAX_PRESETS]})
        self._rebuild_presets()

    def current_settings(self) -> Dict[str, Any]:
        """表單上目前的值（含還沒套用的修改）：{key: 文字 / bool / [平均開, 次數]}，加上 S 參數。"""
        values: Dict[str, Any] = {}
        for k in PRESET_KEYS if self.kind == "vna" else {WAVE: PRESET_KEYS_WAVE, SPEC: PRESET_KEYS_SPEC}.get(
                self.mode, PRESET_KEYS_SHFQC):
            e = self.edits.get(k)
            if e is None or not self.params.get(k, {}).get("settable"):
                continue
            if isinstance(e, AvgEdit):
                values[k] = [e.check.isChecked(), e.remembered()]
            elif isinstance(e, QtWidgets.QCheckBox):
                values[k] = bool(e.isChecked())
            elif isinstance(e, QtWidgets.QComboBox):
                values[k] = e.currentText()
            elif isinstance(e, (QtWidgets.QLineEdit, WaveField)) and e.text().strip() and e.text() != "錯誤":
                values[k] = e.text().strip()
        if values.get("sweep_time_auto") is True:
            values.pop("sweep_time", None)
        return {"values": values, "sparam": self._want_sparam}

    def save_preset(self, name: Optional[str] = None, index: Optional[int] = None) -> Optional[Dict[str, Any]]:
        cur = self.current_settings()
        if not cur["values"]:
            self.message.emit(f"還沒有讀到設定：先連線 {KINDS[self.kind][0]}")
            return None
        presets = self.presets()
        if index is None and len(presets) >= MAX_PRESETS:
            self.message.emit(f"常用設定最多 {MAX_PRESETS} 個：先刪掉一個（右鍵）")
            return None
        if name is None and index is None:
            v = cur["values"]
            guess = "—".join(x for x in (v.get("start_freq"), v.get("stop_freq")) if x) or f"設定 {len(presets) + 1}"
            name, ok = QtWidgets.QInputDialog.getText(self, "存成常用設定", "名稱：", text=guess)
            if not ok or not str(name).strip():
                return None
        item = {"name": str(name if name is not None else presets[index]["name"]).strip(), **cur}
        if index is None:
            presets.append(item)
        else:
            presets[index] = item
        self._save_presets(presets)
        self.message.emit(f"✔ 已存常用設定「{item['name']}」")
        return item

    def load_preset(self, index: int, apply: bool = True) -> bool:
        """把常用設定填進表單（標成待寫入）並套用到 VNA。"""
        presets = self.presets()
        if not 0 <= index < len(presets) or self.busy:
            return False
        pr = presets[index]
        self._fill(pr.get("values") or {})
        sp = pr.get("sparam")
        if sp and sp in self.sbtn and not self.sbtn[sp].isChecked():
            self.sbtn[sp].setChecked(True)
        for i, b in enumerate(self.preset_buttons):
            b.setChecked(i == index)
        self.message.emit(f"切換到常用設定「{pr['name']}」")
        if apply:
            self.apply()
        return True

    def send(self, values: Dict[str, Any]) -> None:
        """{key: SI 值} 填進表單並寫進儀器（把方案的設定套到儀器）。"""
        if self.busy:
            return
        form: Dict[str, Any] = {}
        for k, v in values.items():
            p = self.params.get(k)
            if p is not None and p.get("settable"):
                form[k] = [v > 1, int(v)] if k == "averages" else v if isinstance(v, (bool, str)) else _fmt(v, p)
        self._fill(form)
        self.apply()

    def _fill(self, values: Dict[str, Any]) -> None:
        """表單填上這些值（標成待寫入）；格式跟 current_settings() 一樣。"""
        for k, v in values.items():
            e = self.edits.get(k)
            if e is None:
                continue
            if isinstance(e, AvgEdit):
                on, n = (v if isinstance(v, (list, tuple)) and len(v) == 2 else (bool(v), v))
                e.set_value(int(n) if on else 0, int(n) if n else None)
            elif isinstance(e, QtWidgets.QCheckBox):
                e.setChecked(bool(v))
            elif isinstance(e, QtWidgets.QComboBox):
                e.setCurrentText(str(v))
            elif isinstance(e, (QtWidgets.QLineEdit, WaveField)):
                e.setText(str(v))
            else:
                continue
            self._mark(k)

    def _rebuild_presets(self) -> None:
        for b in self.preset_buttons:
            self.preset_flow.removeWidget(b)
            b.setParent(None)
            b.deleteLater()
        self.preset_buttons = []
        for i, pr in enumerate(self.presets()):
            b = QtWidgets.QPushButton(pr["name"])
            b.setCheckable(True)
            b.setObjectName("vnaPreset")
            v = pr.get("values") or {}
            b.setToolTip("點一下套用：" + "、".join(f"{self.params.get(k, {}).get('label') or k} {x if not isinstance(x, list) else ('開 ' + str(x[1]) if x[0] else '關')}"
                                                  for k, x in v.items()) + (f"、{pr['sparam']}" if pr.get("sparam") else "")
                         + "\n右鍵：重新命名 / 用目前設定覆蓋 / 刪除")
            b.clicked.connect(lambda _c, i=i: self.load_preset(i))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, i=i, b=b: self._preset_menu(i, b.mapToGlobal(pos)))
            b.setEnabled(not self.busy)
            self.preset_flow.addWidget(b)
            self.preset_buttons.append(b)
        self.preset_box.updateGeometry()

    def _preset_menu(self, index: int, where) -> None:
        presets = self.presets()
        if not 0 <= index < len(presets):
            return
        m = QtWidgets.QMenu(self)
        a_ren = m.addAction("重新命名…")
        a_over = m.addAction("用目前的設定覆蓋")
        m.addSeparator()
        a_del = m.addAction("刪除")
        a_left = m.addAction("往前移") if index > 0 else None
        act = m.exec(where)
        if act is a_ren:
            name, ok = QtWidgets.QInputDialog.getText(self, "重新命名", "名稱：", text=presets[index]["name"])
            if ok and str(name).strip():
                presets[index]["name"] = str(name).strip()
                self._save_presets(presets)
        elif act is a_over:
            self.save_preset(index=index)
        elif act is a_del:
            self.delete_preset(index)
        elif a_left is not None and act is a_left:
            presets.insert(index - 1, presets.pop(index))
            self._save_presets(presets)

    def delete_preset(self, index: int) -> None:
        presets = self.presets()
        if 0 <= index < len(presets):
            gone = presets.pop(index)
            self._save_presets(presets)
            self.message.emit(f"已刪除常用設定「{gone['name']}」")

    def minimum_frequency(self) -> Optional[float]:
        """目前曲線 |S| 最小處的頻率（Hz）；沒有曲線 → None。"""
        if not self.last:
            return None
        x, data = np.asarray(self.last[1], dtype=float), self.last[2] if self.shown is None else self.shown
        if isinstance(data, dict):
            k = getattr(getattr(self, "plots", None), "active", "") or ""
            z = data.get(key_src(k)) if k else None
            z = np.asarray(z if z is not None else next(iter(data.values()), []))
        else:
            z = np.asarray(data)
        mag = np.abs(z).astype(float)
        ok = np.isfinite(mag) & np.isfinite(x)
        if x.size != mag.size or not ok.any():
            return None
        k = int(np.argmin(np.where(ok, mag, np.inf)))
        return float(x[k])

    def center_on_minimum(self) -> None:
        """1.0.2：最低點的頻率 → 中心頻率（頻寬不變），寫入 VNA 後重新量一次。"""
        be = self.backend
        f0 = self.minimum_frequency()
        if be is None or f0 is None or self.busy:
            self.message.emit("先量一條曲線，才能把最低點置中")
            return
        x = np.asarray(self.last[1], dtype=float)
        span = float(abs(x[-1] - x[0])) if x.size > 1 else 0.0
        refs = {k: p["ref"] for k, p in self.params.items()}
        if "center_freq" in refs:
            todo = [(refs["center_freq"], f0)] + ([(refs["span"], span)] if "span" in refs and span else [])
        elif "start_freq" in refs and "stop_freq" in refs and span:
            lo, hi = f0 - span / 2, f0 + span / 2
            up = lo > float(x[0])
            todo = [(refs["stop_freq"], hi), (refs["start_freq"], lo)] if up else \
                [(refs["start_freq"], lo), (refs["stop_freq"], hi)]
        else:
            self.message.emit("這台 VNA 沒有可以設定的中心頻率 / 起訖頻率")
            return

        def ok(_res):
            self.message.emit(f"✔ 中心頻率 → {f0 / 1e9:.6f} GHz（最低點）")
            self.read_params()
            if not self.cont.isChecked():
                self.read_trace()
        run_bg(lambda: [be.set(r, v) for r, v in todo], ok, lambda m: self.message.emit(f"❌ 置中失敗：{m}"))

    def set_rf(self, on: bool) -> None:
        rf = self.rf_param
        if self.backend is None or rf is None:
            return
        be = self.backend
        run_bg(lambda: be.set(rf["ref"], bool(on)), lambda _r: self.message.emit(f"RF 輸出 {'ON' if on else 'OFF'}"),
               lambda m: (self.message.emit(f"❌ RF 切換失敗：{m}"), self.rf.setChecked(not on)))

    def trace(self) -> str:
        b = self.sgroup.checkedButton()
        return b.text() if b else self._want_sparam

    # ---- 讀曲線 / 連續 -----------------------------------------------------------------
    def _cont_toggled(self, on: bool) -> None:
        self._cont_gen += 1
        if on:
            self.read_trace(cont=self._cont_gen)
        else:
            self._say(self.rate.text().split("　")[0])

    def read_trace(self, cont: Optional[int] = None) -> None:
        be, name, gen = self.backend, self.name, self._gen
        if self._reading and cont is not None:
            QtCore.QTimer.singleShot(50, lambda c=cont: self._next(c))     # 上一次還在讀：等它讀完再接著連續
            return
        if self._reading and cont is None:
            self._pending_read = True                 # 正在讀：讀完再讀一次（例如剛加了另一個 S 參數的 trace）
            return
        if be is None or not name or self._reading or self.busy:
            return
        srcs = self.plots.sources_used() or [self.trace()]
        tr = ", ".join(srcs)
        srcs = srcs + [n for n in self.four.extra if n not in srcs]
        self._reading = True
        self.b_read.setEnabled(False)
        t0 = self._read_since = time.monotonic()
        if self.kind == "shfqc":
            self._read_timer.start()

        def done():
            self._reading = False
            self._read_timer.stop()
            self.b_read.setEnabled(not self.busy)
            if getattr(self, "_pending_read", False):
                self._pending_read = False
                if not self.cont.isChecked():
                    QtCore.QTimer.singleShot(0, self.read_trace)

        def ok(res):
            done()
            if gen != self._gen or self.busy:            # 讀到一半開始量測：之後畫的是量測讀到的曲線
                return
            dt = time.monotonic() - t0
            prog = self._progress()
            took = f"（儀器量 {prog.elapsed:.2f} s）" if prog is not None and len(srcs) == 1 else ""
            (x, data, unit), rf_on, over, now = res
            self._now = now
            self._show_overload(over)
            self._auto_error = ""
            if rf_on is not None and self.rf.isChecked() != rf_on:       # 前面板或別的視窗切了 RF
                self.rf.setChecked(rf_on)
            self.last = (tr, x, data, unit)
            self._redraw()

            def schedule(extra: str = "") -> None:
                total = time.monotonic() - t0
                txt = f"讀取 {dt:.2f} s{took}{extra}"
                if cont is not None and cont == self._cont_gen and self.cont.isChecked():
                    every = float(self.interval.value()) or (AUTO_MIN_S if self._auto else 0.0)
                    wait = max(0.0, every - total)
                    period = total + wait
                    txt += f"　每 {period:.2f} s（{1 / period if period > 0 else 0:.1f} 次/s）"
                    QtCore.QTimer.singleShot(int(wait * 1000), lambda c=cont: self._next(c))
                self._say(txt)

            # 1.0.39：EP n 擬合視窗開著 → 送過去；「量一筆擬合一筆」時擬合完才排下一次量測
            ep = None
            try:
                from .ep_window import active_window

                ep = active_window()
            except Exception:  # noqa: BLE001
                ep = None
            if ep is not None:
                try:
                    if ep.take_trace(name, x, data, unit, then=schedule):
                        return
                except Exception as e:  # noqa: BLE001
                    self.message.emit(f"EP 擬合：{e}")
            schedule()

        def fail(m):
            done()
            if gen != self._gen:
                return
            self.cont.setChecked(False)
            yielded = "正在量測中使用" in m or "讓出儀器" in m
            if self._auto and cont is not None:         # 主視窗的即時圖：等一下再試，同一個錯誤只說一次
                self._retry.start(AUTO_RETRY_MS)
                self._say("量測中，暫停讀取" if yielded else f"讀取失敗，{AUTO_RETRY_MS // 1000} 秒後再試")
                if yielded or m == self._auto_error:
                    return
                self._auto_error = m
            self.message.emit(f"❌ 讀取 {name} {tr} 失敗：{m}")

        rf, over = self.rf_param, self.over_param
        check_rf = rf is not None and cont is not None and time.monotonic() - self._rf_time > RF_CHECK_S
        if check_rf:
            self._rf_time = time.monotonic()

        sig = {k: self.params[k]["ref"] for k in self._sig_keys if k in self.params}

        def work():
            if hasattr(be, "vna_traces"):
                res = be.vna_traces(name, srcs, True)
            else:
                data, x, unit = {}, None, "Hz"
                for s in srcs:
                    x, data[s], unit = be.vna_trace(name, s, True)
                res = (x, data, unit)
            refs = ([rf["ref"]] if check_rf else []) + ([over["ref"]] if over else []) + list(sig.values())
            vals = {r: v for r, (v, err) in be.get(refs).items() if not err} if refs else {}
            on = vals.get(rf["ref"]) if check_rf else None
            return (res, (None if on is None else bool(on)), str(vals.get(over["ref"]) or "") if over else "",
                    {k: vals.get(r) for k, r in sig.items()})
        run_bg(work, ok, fail)

    def _progress(self) -> Optional[ReadProgress]:
        """儀器回報的這一條（或剛讀完那一條）的進度；VNA、別台電腦的儀器沒有 → None。"""
        get = getattr(self.backend, "reading", None)
        return get(self.name) if get is not None and self.kind == "shfqc" else None

    def _say(self, text: str, fraction: float = 0.0) -> None:
        """讀取時間（VNA：圖上面那一列；SHFQC：進度條上）。"""
        self.rate.setText(text)
        self.read_bar.setFormat(text)
        self.read_bar.setValue(int(fraction * 1000))

    def _show_reading(self) -> None:
        """讀的時候每 0.2 秒：量到第幾點、過了多久、還要多久。"""
        if not self._reading:
            return
        prog, t = self._progress(), time.monotonic() - self._read_since
        if prog is not None and prog.active:
            if prog.visible:
                self._say(prog.text(), prog.fraction)
        elif t >= SHOW_S:                                # 還在等穩定、或儀器在別台電腦：只知道過了多久
            self._say(f"讀取中 {t:.1f} s")

    def _redraw(self) -> None:
        """畫目前的資料：S 參數先扣漏訊、時域波形先減參考，再更新零點擬合、衰減擬合、脈衝判讀、找梳齒。"""
        if self.last is None:
            return
        tr, x, data, unit = self.last
        src = next((s for s in self._time_traces.get(self.name or "", ()) if isinstance(data, dict) and s in data), None)
        if self.is_wave and unit == "s" and src and self._now:
            sig = tuple(self._now.get(k) for k in SIG_KEYS)
            data = {**data, src: self.refs.apply(sig, x, data[src])}
        if unit == "Hz" and not self.is_spec and isinstance(data, dict):
            self.four.take(x, data)
            data = self.leak.apply(x, data)
        self.shown = data
        self.plots.update_data(tr, x, data, unit)
        self.zero.refresh()
        self.decay.refresh()
        self.pulse_read.refresh()
        self.comb.refresh()

    def _leak_changed(self) -> None:
        self._redraw()
        from .ep_window import active_window

        ep = active_window()
        if ep is not None:
            ep._changed()

    def _zero_source(self) -> Optional[tuple]:
        """零點擬合用哪一條：目前的 trace 的 S 參數。"""
        if self.last is None or self.last[3] != "Hz" or self.is_spec or not isinstance(self.shown, dict):
            return None
        k = self.plots.active
        name = key_src(k) if k and key_src(k) in self.shown else next(iter(self.shown), "")
        x, z = np.asarray(self.last[1], float), np.asarray(self.shown.get(name))
        return (name, x, z, self.leak.covers(name)) if np.iscomplexobj(z) and z.shape == x.shape else None

    def show_shot(self, x: Any, data: Dict[str, Any], unit: str) -> None:
        """量測中（這裡暫停讀取）：畫量測剛讀到的這一條，零點擬合、四個 S 參數照樣更新。"""
        need = self.plots.sources_used()
        if not self.busy or self.is_wave or self.is_spec or unit != "Hz" or not need \
                or not all(np.shape(data.get(n)) == np.shape(x) for n in need):
            return
        self.last = (", ".join(need), x, data, unit)
        self._say("量測中的曲線")
        self._redraw()

    def _setting(self, k: str) -> Optional[float]:
        """表單上這個設定的值（SI）；看不懂 → None。"""
        e, p = self.edits.get(k), self.params.get(k, {})
        try:
            return parse_quantity(e.text(), p.get("display_unit") or p.get("unit") or "")
        except Exception:  # noqa: BLE001 — 還沒讀到設定
            return None

    # ---- 1.0.39：EP 視窗 --------------------------------------------------------------------
    def open_ep(self) -> None:
        from .ep_window import ep_window

        w = ep_window(self)
        w.show()
        w.raise_()
        w.activateWindow()

    def measure_background(self, todo: List[tuple], sparam: str, n_avg: int, ok, fail) -> None:
        """EP 背景：暫停循環 → 寫入 todo（[(參數 key, SI 值)]）→ 量 n_avg 次取複數平均 → 改回原本設定 → 恢復循環。

        ok((頻率 Hz, 複數平均, 實際寫入的設定))；任何一步失敗都會試著改回原本設定再 fail(訊息)。
        """
        be, name = self.backend, self.name
        if be is None or not name:
            fail("還沒有連上 VNA")
            return
        if self.busy:
            fail("正在量測，等量完再量")
            return
        missing = [k for k, _v in todo if k not in self.params or not self.params[k].get("settable")]
        if missing:
            fail(f"這台 VNA 不能設定：{', '.join(missing)}")
            return
        was_cont = self.cont.isChecked()
        self.cont.setChecked(False)
        self._cont_gen += 1
        refs = {k: self.params[k]["ref"] for k, _v in todo}
        waited = [0]

        def start() -> None:
            if self._reading:                         # 等目前這一條讀完
                waited[0] += 1
                if waited[0] > 600:
                    fail("VNA 一直在讀，沒辦法開始量背景")
                    return
                QtCore.QTimer.singleShot(100, start)
                return
            self.set_busy(True)

            def write(pairs, cur):
                d = dict(pairs)
                order = list(d)
                if "start_freq" in d and "stop_freq" in d and cur.get("stop_freq") is not None \
                        and d["start_freq"] >= cur["stop_freq"]:
                    order.remove("stop_freq")
                    order.insert(0, "stop_freq")          # 往高頻移：先設終點，免得起點 > 終點
                for k in order:
                    be.set(refs[k], d[k])

            def work():
                got = be.get(list(refs.values()))
                orig = {k: got.get(r, (None, "x"))[0] for k, r in refs.items() if not got.get(r, (None, "x"))[1]}
                try:
                    write(todo, orig)
                    xs, acc = None, []
                    for _ in range(max(1, int(n_avg))):
                        if hasattr(be, "vna_traces"):
                            x, data, _unit = be.vna_traces(name, [sparam], True)
                        else:
                            x, d1, _unit = be.vna_trace(name, sparam, True)
                            data = {sparam: d1}
                        xs = np.asarray(x, float)
                        acc.append(np.asarray(data[sparam], complex))
                    S = np.mean(np.stack(acc), axis=0)
                finally:
                    now = dict(todo)
                    write([(k, v) for k, v in orig.items() if v is not None], now)
                return xs, S, {k: v for k, v in todo}

            def done_ok(res):
                self.set_busy(False)
                self.read_params()
                try:
                    ok(res)
                finally:
                    if was_cont:
                        self.cont.setChecked(True)

            def done_fail(m):
                self.set_busy(False)
                self.read_params()
                try:
                    fail(m)
                finally:
                    if was_cont:
                        self.cont.setChecked(True)
            run_bg(work, done_ok, done_fail)
        start()

    def _next(self, cont: int) -> None:
        if cont != self._cont_gen or not self.cont.isChecked() or self.busy:
            return
        if self._auto and not self._on_screen() and not self._ep_open():   # 視窗縮到最小：不必一直掃，打開再繼續
            QtCore.QTimer.singleShot(1000, lambda c=cont: self._next(c))
            return
        self.read_trace(cont=cont)

    @staticmethod
    def _ep_open() -> bool:
        from .ep_window import active_window

        return active_window() is not None

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        for w in (self.b_apply, self.b_read, self.rf, self.cont, self.b_ports, *self.sbtn.values(),
                  self.mode_switch, *self.edits.values(), *getattr(self, "preset_buttons", []), self.b_save_preset):
            w.setEnabled(not busy)
        if busy:
            self.cont.setChecked(False)
        else:
            self.read_params()                           # 量測把方案的設定寫進儀器了：表單跟著更新
            self._auto_start()
        self.settings_read.emit()

    def close_windows(self) -> None:
        if self.plot_window is not None:
            self.plot_window.close()
