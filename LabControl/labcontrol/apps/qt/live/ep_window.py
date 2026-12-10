"""即時數據 → EP n 次方擬合（1.0.39）。

從即時數據的 VNA 打開（「⟡ EP n 擬合」）：

  1. 背景：在這裡設定背景的參數（起訖頻率、點數、IF、功率、平均次數），按「📏 量背景」——
     暫停循環 → 把這組參數寫進 VNA → 量（可平均幾次）→ 改回原本的設定 → 恢復循環。
     背景自動存一份到 LAB/ep/backgrounds/（.npz），之後也能從「背景…」選回來（或選 .nc / Labber 檔）。
     量背景前請先把電流降到 0（會列出目前電源群組的值提醒；這個視窗不會動電流）。
  2. 循環量測時「量一筆擬合一筆」：每讀完一條 trace 先擬合完，才量下一條（不會跳過）。
  3. 擬合：每條先除以背景（頻點對不齊就在背景頻帶內插值，不外推），再擬合谷底附近
     |S|² = A·|f − f0|ⁿ + C（log 域，C = 底噪），兩側另做 log-log 直線。

畫面同時顯示：去背後的 dB、phase、IQ 平面、I / Q、n 次方擬合（log-log）、n 對電流（或對量測次序）。
"""
from __future__ import annotations

import csv
import datetime as _dt
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....analysis.ep import MeasurementFrame
from ....analysis.ep.background import Background, _same_grid, interpolate
from ....analysis.ep.power import deembed, describe, fit_power
from ....paths import lab_path

MAX_FRAMES = 5000
PREFS = "ep_live.json"
#: 背景參數欄位：(key, 標題, 顯示單位, 換成 SI 的倍數)
BG_FIELDS = [("start_freq", "起點", "GHz", 1e9), ("stop_freq", "終點", "GHz", 1e9), ("points", "點數", "", 1.0),
             ("if_bw", "IF", "Hz", 1.0), ("power", "功率", "dBm", 1.0)]

_WINDOW: Optional["EPWindow"] = None


def ep_window(vna_panel=None) -> "EPWindow":
    global _WINDOW
    from PyQt6 import sip

    if _WINDOW is None or sip.isdeleted(_WINDOW):
        _WINDOW = EPWindow(vna_panel)
    elif vna_panel is not None:
        _WINDOW.vna = vna_panel
    return _WINDOW


def active_window() -> Optional["EPWindow"]:
    """VNA 讀完一條時問：有沒有開著、要收資料的 EP 視窗。"""
    from PyQt6 import sip

    w = _WINDOW
    if w is None or sip.isdeleted(w) or not w.isVisible() or w.paused.isChecked():
        return None
    return w


def average_background(frames: List[MeasurementFrame], average: bool = True) -> Background:
    good = [fr for fr in frames if np.iscomplexobj(fr.S_raw) and np.all(np.isfinite(fr.S_raw))]
    if not good:
        raise ValueError("背景檔裡沒有完整的複數 trace")
    f0 = good[0].frequency_Hz
    same = [fr for fr in good if fr.frequency_Hz.shape == f0.shape and np.allclose(fr.frequency_Hz, f0)]
    use = same if average else same[:1]
    S = np.mean(np.stack([fr.S_raw for fr in use]), axis=0)
    return Background(f0, S, note=f"{len(use)} 條平均" if len(use) > 1 else "1 條")


def load_background_file(path: Path, channel: str = "S21", average: bool = True) -> Tuple[Background, Dict[str, Any]]:
    """背景檔：這裡存的 .npz、Lab Control .nc、Labber .hdf5（多條可以平均）。"""
    if path.suffix.lower() == ".npz":
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"])) if "meta" in z else {}
            bg = Background(z["frequency_Hz"], z["S_bg"], source=path.name, note=meta.get("note", ""))
        return bg, meta
    from ....analysis.ep.io import read_any

    frames, info = read_any(path, channel if path.suffix.lower() == ".nc" else None)
    bg = average_background(frames, average)
    return Background(bg.frequency_Hz, bg.S_bg, source=f"{path.name} sha256={info.get('sha256', '')[:12]}",
                      note=bg.note), {"file": path.name, "traces": len(frames)}


def analyze(fr: MeasurementFrame, bg: Optional[Background], pre: bool, prm: Dict[str, Any]) -> Dict[str, Any]:
    r: Dict[str, Any] = {"frame_id": fr.frame_id, "I_A": fr.I_node_A, "acquired_at": fr.acquired_at,
                         "input_hash": fr.input_hash(), "params": dict(prm), "fit": None}
    f, S = np.asarray(fr.frequency_Hz), np.asarray(fr.S_raw)
    if not np.iscomplexobj(S):
        r["error"] = "沒有複數 I/Q"
        return r
    r["f"], r["S_raw"] = f, S
    if bg is None and not pre:
        r["error"] = "還沒有背景：先「📏 量背景」或從「背景…」選一個（擬合前要去背）"
        return r
    ff, Sn, info = deembed(f, S, bg, prm["method"])
    r["bg_info"] = {k: v for k, v in info.items() if k != "flags"}
    if Sn is None:
        rng = info.get("bg_range_Hz")
        r["error"] = (f"背景頻帶（{rng[0] / 1e9:.6f}–{rng[1] / 1e9:.6f} GHz）沒有涵蓋這條 trace（不外推）：背景要量大一點的範圍"
                      if rng else "背景無法使用")
        return r
    order = np.argsort(f, kind="stable")
    r["f"], r["Sn"], r["S_raw"] = ff, Sn, S[order]
    if bg is not None:
        r["bg_on_f"] = np.array(bg.S_bg) if _same_grid(ff, bg.frequency_Hz) else interpolate(bg, ff, prm["method"])
    r["fit"] = fit_power(ff, Sn, prm["r_max_Hz"], prm["r_min_Hz"], prm["f0_Hz"])
    return r


class _Emitter(QtCore.QObject):
    result = pyqtSignal(object, int, object, float)        # 結果、generation、then、擬合秒數
    failed = pyqtSignal(str, object)


def _f(v: Optional[float], fmt: str = "{:.3g}") -> str:
    return "—" if v is None or not np.isfinite(v) else fmt.format(v)


class EPWindow(QtWidgets.QMainWindow):
    def __init__(self, vna_panel=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("EP n 次方擬合（即時數據）")
        self.resize(1300, 900)
        self.vna = vna_panel
        self.emitter = _Emitter()
        self.emitter.result.connect(self._on_result)
        self.emitter.failed.connect(self._on_failed)
        self.frames: List[MeasurementFrame] = []
        self.history: List[Dict[str, Any]] = []
        self.current: Optional[Dict[str, Any]] = None
        self.bg: Optional[Background] = None
        self.bg_name = ""
        self.bg_meta: Dict[str, Any] = {}
        self.pre_debg = False
        self.gen = 0
        self.skipped = 0
        self.count = 0
        self._busy_fit = False
        self._lock = threading.Lock()
        self._prefs_path = lab_path(PREFS)
        self._build()
        self._load_prefs()
        self._prm = self._params()

    # ---- 介面 -------------------------------------------------------------------------------------
    def _build(self) -> None:
        cw = QtWidgets.QWidget()
        self.setCentralWidget(cw)
        lay = QtWidgets.QVBoxLayout(cw)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        self.nlabel = QtWidgets.QLabel()
        self.nlabel.setObjectName("epN")
        self.nlabel.setTextFormat(Qt.TextFormat.RichText)
        self.nlabel.setWordWrap(True)
        self.nlabel.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.nlabel.setStyleSheet("QLabel#epN{padding:6px 10px;border-radius:6px;background:palette(alternate-base);}")
        lay.addWidget(self.nlabel)

        # 背景
        gb = QtWidgets.QGroupBox("背景（電流先降到 0、大範圍、點數多）")
        r1 = QtWidgets.QHBoxLayout(gb)
        r1.setSpacing(6)
        self.bg_edit: Dict[str, QtWidgets.QLineEdit] = {}
        for key, label, unit, _sc in BG_FIELDS:
            e = QtWidgets.QLineEdit()
            e.setMaximumWidth(100 if key in ("start_freq", "stop_freq") else 80)
            e.setPlaceholderText("不改" if key in ("if_bw", "power") else "")
            e.setToolTip({"if_bw": "空白 = 用 VNA 目前的 IF 頻寬", "power": "空白 = 用 VNA 目前的功率"}.get(key, ""))
            self.bg_edit[key] = e
            r1.addWidget(QtWidgets.QLabel(label))
            r1.addWidget(e)
            if unit:
                r1.addWidget(QtWidgets.QLabel(unit))
        self.bg_avg = QtWidgets.QSpinBox()
        self.bg_avg.setRange(1, 200)
        self.bg_avg.setValue(4)
        self.bg_avg.setToolTip("量幾次取複數平均（降低背景的雜訊）")
        r1.addWidget(QtWidgets.QLabel("平均"))
        r1.addWidget(self.bg_avg)
        r1.addWidget(QtWidgets.QLabel("次"))
        self.b_fill = QtWidgets.QPushButton("用目前 VNA 範圍")
        self.b_fill.setToolTip("起訖頻率填 VNA 目前的範圍，兩邊各往外加寬一倍；點數填 20001")
        self.b_measure_bg = QtWidgets.QPushButton("📏 量背景")
        self.b_measure_bg.setProperty("primary", True)
        self.b_measure_bg.setToolTip("暫停循環 → 這組參數寫進 VNA → 量（平均）→ 改回原本設定 → 恢復循環；背景存到 LAB/ep/backgrounds/")
        self.b_bg = QtWidgets.QPushButton("背景…")
        self.b_bg.setToolTip("從檔案選背景（這裡存的 .npz、.nc、Labber .hdf5）、標示已去背、或清除")
        self.interp = QtWidgets.QComboBox()
        self.interp.addItems(["插值：實部 / 虛部", "插值：振幅 / 相位"])
        self.interp.setToolTip("背景與數據的頻點對不齊時，在背景頻帶內插值的方式（不外推）")
        for w in (self.b_fill, self.b_measure_bg, self.b_bg, self.interp):
            r1.addWidget(w)
        r1.addStretch()
        lay.addWidget(gb)
        self.bg_label = QtWidgets.QLabel()
        self.bg_label.setWordWrap(True)
        lay.addWidget(self.bg_label)

        # 擬合
        r2 = QtWidgets.QHBoxLayout()
        self.channel = QtWidgets.QComboBox()
        self.channel.setEditable(True)
        self.channel.addItems(["S21", "S11", "S12", "S22"])
        self.channel.setToolTip("要擬合哪一個 S 參數（即時數據要有量這個參數）")
        self.cur = QtWidgets.QComboBox()
        self.cur.setToolTip("每一筆記下哪一個電源群組的目前值（n 對電流的圖用它）")
        self.b_cur = QtWidgets.QToolButton()
        self.b_cur.setText("↻")
        self.b_cur.setToolTip("重新讀電源群組清單")
        self.sync = QtWidgets.QCheckBox("循環時量一筆擬合一筆")
        self.sync.setChecked(True)
        self.sync.setToolTip("勾選：每讀完一條，先擬合完才量下一條（每一條都有 n）；不勾：量測不等擬合，來不及的跳過")
        self.paused = QtWidgets.QCheckBox("暫停擬合")
        self.r_max = QtWidgets.QDoubleSpinBox()
        self.r_max.setRange(1, 100000)
        self.r_max.setDecimals(1)
        self.r_max.setValue(400)
        self.r_max.setSuffix(" kHz")
        self.r_max.setToolTip("擬合範圍：谷底 ± 這麼寬")
        self.r_min = QtWidgets.QDoubleSpinBox()
        self.r_min.setRange(0, 100000)
        self.r_min.setDecimals(1)
        self.r_min.setSpecialValueText("自動")
        self.r_min.setSuffix(" kHz")
        self.r_min.setToolTip("兩側直線不用 |f − f0| 小於這個值的點（自動 = 2 個頻點間隔）")
        self.center = QtWidgets.QLineEdit()
        self.center.setPlaceholderText("自動（最低點）")
        self.center.setMaximumWidth(130)
        self.center.setToolTip("谷底中心（GHz）：空白 = 自動找最低點；好幾個谷時填大約的位置")
        self.chk_raw = QtWidgets.QCheckBox("dB 疊原始與背景")
        self.b_refit = QtWidgets.QPushButton("重新擬合")
        self.b_clear = QtWidgets.QPushButton("清除 n 紀錄")
        self.b_export = QtWidgets.QPushButton("匯出…")
        for w in (QtWidgets.QLabel("通道"), self.channel, QtWidgets.QLabel("電流"), self.cur, self.b_cur, self.sync,
                  self.paused, QtWidgets.QLabel("範圍 ±"), self.r_max, QtWidgets.QLabel("兩側不含 <"), self.r_min,
                  QtWidgets.QLabel("中心"), self.center, self.chk_raw, self.b_refit):
            r2.addWidget(w)
        r2.addStretch()
        r2.addWidget(self.b_clear)
        r2.addWidget(self.b_export)
        lay.addLayout(r2)

        pg.setConfigOptions(antialias=True)
        grid = QtWidgets.QWidget()
        gl = QtWidgets.QGridLayout(grid)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(4)
        self.p_db = pg.PlotWidget(title="去背後 |S| (dB)＋擬合")
        self.p_ph = pg.PlotWidget(title="去背後 phase (rad)")
        self.p_iq = pg.PlotWidget(title="去背後 IQ 平面")
        self.p_iq.setAspectLocked(True)
        self.p_reim = pg.PlotWidget(title="去背後 I（藍）/ Q（綠）")
        self.p_n = pg.PlotWidget(title="n 次方擬合：|S|² 對 |f − f0|")
        self.p_hist = pg.PlotWidget(title="n 紀錄")
        for p in (self.p_db, self.p_ph, self.p_reim):
            p.setLabel("bottom", "頻率", "Hz")
        self.p_iq.setLabel("bottom", "I")
        self.p_iq.setLabel("left", "Q")
        self.p_n.setLogMode(x=True, y=True)
        self.p_n.setLabel("bottom", "|f − f0| (kHz)")
        self.p_n.setLabel("left", "|S|²")
        self.p_hist.setLabel("left", "n")
        for p in (self.p_db, self.p_ph, self.p_iq, self.p_reim, self.p_n, self.p_hist):
            p.showGrid(x=True, y=True, alpha=0.25)
        for p in (self.p_n, self.p_hist):
            for ax in ("bottom", "left"):
                p.getAxis(ax).enableAutoSIPrefix(False)
        self.p_n.addLegend(offset=(10, 10))
        gl.addWidget(self.p_db, 0, 0)
        gl.addWidget(self.p_ph, 0, 1)
        gl.addWidget(self.p_iq, 0, 2)
        gl.addWidget(self.p_reim, 1, 0)
        gl.addWidget(self.p_n, 1, 1)
        gl.addWidget(self.p_hist, 1, 2)
        lay.addWidget(grid, 1)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(64)
        self.log.setStyleSheet("font-size:11px;")
        lay.addWidget(self.log)

        self.b_fill.clicked.connect(self.fill_from_vna)
        self.b_measure_bg.clicked.connect(lambda: self.measure_background())
        self.b_bg.clicked.connect(self._bg_menu)
        self.b_cur.clicked.connect(self.refresh_currents)
        self.interp.currentIndexChanged.connect(lambda _i: self._changed())
        self.b_refit.clicked.connect(lambda: self._changed())
        for w in (self.r_max, self.r_min):
            w.editingFinished.connect(self._changed)
        self.center.editingFinished.connect(self._changed)
        self.chk_raw.toggled.connect(lambda _on: self._render())
        self.b_clear.clicked.connect(self._clear_history)
        self.b_export.clicked.connect(lambda: self.export())
        self._render_bg_label()
        self._render_n()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.refresh_currents()
        if not self.bg_edit["start_freq"].text().strip():
            self.fill_from_vna()

    # ---- 設定記憶 -----------------------------------------------------------------------------------
    def _load_prefs(self) -> None:
        try:
            d = json.loads(self._prefs_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for k, e in self.bg_edit.items():
            if d.get("bg", {}).get(k) is not None:
                e.setText(str(d["bg"][k]))
        self.bg_avg.setValue(int(d.get("bg_avg", self.bg_avg.value())))
        self.r_max.setValue(float(d.get("r_max_kHz", self.r_max.value())))
        self.channel.setCurrentText(str(d.get("channel", "S21")))

    def _save_prefs(self) -> None:
        d = {"bg": {k: e.text().strip() for k, e in self.bg_edit.items()}, "bg_avg": self.bg_avg.value(),
             "r_max_kHz": self.r_max.value(), "channel": self.channel.currentText()}
        try:
            self._prefs_path.parent.mkdir(parents=True, exist_ok=True)
            self._prefs_path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    # ---- 電流（電源群組的目前值）------------------------------------------------------------------
    def _currents(self) -> List[Tuple[str, Optional[float]]]:
        fn = getattr(self.vna, "current_provider", None)
        try:
            return list(fn()) if fn else []
        except Exception:  # noqa: BLE001
            return []

    def refresh_currents(self) -> None:
        cur = self.cur.currentText()
        names = [n for n, _v in self._currents()]
        self.cur.blockSignals(True)
        self.cur.clear()
        self.cur.addItems(names + ["（不記）"])
        if cur in names:
            self.cur.setCurrentText(cur)
        self.cur.blockSignals(False)

    def _current_now(self) -> Optional[float]:
        name = self.cur.currentText()
        for n, v in self._currents():
            if n == name and v is not None:
                return float(v)
        return None

    # ---- 背景 -------------------------------------------------------------------------------------
    def fill_from_vna(self) -> None:
        vp = self.vna
        if vp is None or not getattr(vp, "edits", None):
            return
        from ....core.units import parse_quantity

        def val(k):
            e, p = vp.edits.get(k), vp.params.get(k) or {}
            if e is None or not hasattr(e, "text") or not e.text().strip():
                return None
            try:
                return parse_quantity(e.text().strip(), p.get("display_unit") or p.get("unit") or "")
            except Exception:  # noqa: BLE001
                return None
        a, b = val("start_freq"), val("stop_freq")
        if a and b and b > a:
            w = b - a
            self.bg_edit["start_freq"].setText(f"{(a - w) / 1e9:.6f}")
            self.bg_edit["stop_freq"].setText(f"{(b + w) / 1e9:.6f}")
        if not self.bg_edit["points"].text().strip():
            self.bg_edit["points"].setText("20001")

    def bg_settings(self) -> List[Tuple[str, float]]:
        """表單 → [(VNA 參數 key, SI 值)]；空白的不改。"""
        out = []
        for key, label, _unit, sc in BG_FIELDS:
            t = self.bg_edit[key].text().strip()
            if not t:
                if key in ("start_freq", "stop_freq", "points"):
                    raise ValueError(f"背景的{label}要填")
                continue
            try:
                v = float(t) * sc
            except ValueError:
                raise ValueError(f"背景的{label}「{t}」不是數字") from None
            out.append((key, int(round(v)) if key == "points" else v))
        d = dict(out)
        if d["stop_freq"] <= d["start_freq"]:
            raise ValueError("背景的終點要大於起點")
        if d["points"] < 11:
            raise ValueError("背景點數太少")
        return out

    def measure_background(self, confirm: bool = True) -> None:
        vp = self.vna
        if vp is None or getattr(vp, "backend", None) is None or not getattr(vp, "name", None):
            self._log("❌ 即時數據還沒有連上 VNA")
            return
        try:
            todo = self.bg_settings()
        except ValueError as e:
            self._log(f"❌ {e}")
            return
        if confirm:
            cur = [(n, v) for n, v in self._currents()]
            hot = [f"{n} = {v * 1e3:+.4f} mA" for n, v in cur if v is not None and abs(v) > 1e-5]
            msg = "量背景前，電流要先降到 0（這個視窗不會動電流）。\n\n"
            msg += ("⚠ 目前還有電流：\n  " + "\n  ".join(hot) + "\n\n") if hot else \
                ("電源群組目前都是 0。\n\n" if cur else "")
            d = dict(todo)
            msg += (f"背景：{d['start_freq'] / 1e9:.6f}–{d['stop_freq'] / 1e9:.6f} GHz、{d['points']} 點、"
                    f"平均 {self.bg_avg.value()} 次。量完會改回 VNA 原本的設定。\n\n要開始量嗎？")
            b = QtWidgets.QMessageBox.question(self, "量背景", msg)
            if b != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self._save_prefs()
        sp = self.channel.currentText()
        n_avg = self.bg_avg.value()
        self.b_measure_bg.setEnabled(False)
        self._log(f"量背景中（{sp}，平均 {n_avg} 次）…")
        currents = {n: v for n, v in self._currents()}

        def ok(res):
            self.b_measure_bg.setEnabled(True)
            x, S, applied = res
            meta = {"time": _dt.datetime.now().astimezone().isoformat(), "vna": vp.name, "sparam": sp,
                    "settings": applied, "averages": n_avg, "currents_A": currents,
                    "note": f"{n_avg} 次平均" if n_avg > 1 else "1 次"}
            bg = Background(x, S, source="量背景", note=meta["note"])
            path = self._save_bg(bg, meta)
            self.set_background(bg, f"{path.name if path else '剛量的背景'}（{meta['note']}）", meta=meta)

        def fail(m):
            self.b_measure_bg.setEnabled(True)
            self._log(f"❌ 量背景失敗：{m}")

        vp.measure_background(todo, sp, n_avg, ok, fail)

    def _save_bg(self, bg: Background, meta: Dict[str, Any]) -> Optional[Path]:
        f = bg.frequency_Hz
        name = f"BG_{time.strftime('%Y%m%d_%H%M%S')}_{f[0] / 1e9:.4f}-{f[-1] / 1e9:.4f}GHz_{f.size}pts.npz"
        try:
            d = lab_path("ep", "backgrounds")
            d.mkdir(parents=True, exist_ok=True)
            p = d / name
            np.savez_compressed(p, frequency_Hz=f, S_bg=bg.S_bg,
                                meta=np.array(json.dumps(meta, ensure_ascii=False, default=str)))
            self._log(f"✔ 背景已存：{p}")
            return p
        except OSError as e:
            self._log(f"⚠ 背景沒存成檔：{e}")
            return None

    def _bg_menu(self) -> None:
        m = QtWidgets.QMenu(self)
        a_file = m.addAction("從檔案選背景（.npz / .nc / Labber .hdf5）…")
        a_pre = m.addAction("數據已經去背（不再除）")
        a_none = m.addAction("清除背景")
        act = m.exec(QtGui.QCursor.pos())
        if act is a_file:
            start = str(lab_path("ep", "backgrounds"))
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "背景檔", start, "背景 / 量測檔 (*.npz *.nc *.hdf5 *.h5)")
            if path:
                self.load_background(Path(path))
        elif act is a_pre:
            self.set_background(None, "", pre=True)
        elif act is a_none:
            self.set_background(None, "")

    def load_background(self, path: Path, average: bool = True) -> None:
        try:
            bg, meta = load_background_file(path, self.channel.currentText(), average)
        except Exception as e:  # noqa: BLE001
            self._log(f"❌ 讀背景失敗：{e}")
            return
        self.set_background(bg, f"{path.name}（{bg.note or '1 條'}）", meta=meta)

    def set_background(self, bg: Optional[Background], name: str, pre: bool = False,
                       meta: Optional[Dict[str, Any]] = None) -> None:
        with self._lock:
            self.bg, self.bg_name, self.pre_debg, self.bg_meta = bg, name, pre, dict(meta or {})
        if bg is not None:
            self._log(f"背景：{name}，{bg.frequency_Hz.size} 點，{bg.frequency_Hz[0] / 1e9:.6f}–"
                      f"{bg.frequency_Hz[-1] / 1e9:.6f} GHz（{bg.background_id}）")
        elif pre:
            self._log("數據已經去背：不再除背景")
        self._render_bg_label()
        self._changed()

    def _render_bg_label(self) -> None:
        if self.bg is not None:
            f = self.bg.frequency_Hz
            cur = self.bg_meta.get("currents_A") or {}
            hot = [n for n, v in cur.items() if v is not None and abs(v) > 1e-5]
            warn = f"　<span style='color:#e8590c'>⚠ 量背景時 {'、'.join(hot)} 不是 0</span>" if hot else ""
            self.bg_label.setText(f"背景：<b>{self.bg_name}</b>　{f.size} 點　{f[0] / 1e9:.6f}–{f[-1] / 1e9:.6f} GHz"
                                  f"　{self.bg.background_id}{warn}")
        elif self.pre_debg:
            self.bg_label.setText("背景：數據已去背（不再除）")
        else:
            self.bg_label.setText("<span style='color:#e8590c;font-weight:600'>背景：還沒有（擬合前要去背）</span>"
                                  "　先把電流降到 0，按「📏 量背景」，或從「背景…」選一個")

    # ---- 收資料與擬合 -------------------------------------------------------------------------------
    def _params(self) -> Dict[str, Any]:
        c = self.center.text().strip()
        try:
            f0 = float(c) * 1e9 if c else None
        except ValueError:
            f0 = None
        return {"r_max_Hz": self.r_max.value() * 1e3, "r_min_Hz": self.r_min.value() * 1e3 or None, "f0_Hz": f0,
                "method": "polar" if self.interp.currentIndex() == 1 else "cartesian"}

    def take_trace(self, name: str, x: Any, data: Dict[str, Any], unit: str = "Hz",
                   then: Optional[Callable[[str], None]] = None) -> bool:
        """VNA 讀完一條（GUI 執行緒）。同步模式：擬合完才呼叫 then（VNA 才量下一條）；回傳 True = 會呼叫 then。"""
        ch = self.channel.currentText()
        if unit not in ("Hz", "") or ch not in data:
            return False
        fr = MeasurementFrame(frequency_Hz=np.asarray(x, float), S_raw=np.asarray(data[ch]), channel_name=ch,
                              I_node_A=self._current_now(), source={"kind": "live_vna", "vna": name})
        with self._lock:
            self.frames.append(fr)
            if len(self.frames) > MAX_FRAMES:
                self.frames.pop(0)
            gen = self.gen
            busy = self._busy_fit
            if not busy:
                self._busy_fit = True
            bg, pre, prm = self.bg, self.pre_debg, dict(self._prm)
        if busy:                               # 還在擬合上一條（不同步模式才會發生）：這條跳過擬合
            self.skipped += 1
            return False
        wait = self.sync.isChecked() and then is not None
        self._start_fit(fr, bg, pre, prm, gen, then if wait else None)
        return wait

    def _start_fit(self, fr, bg, pre, prm, gen, then) -> None:
        def run():
            t0 = time.perf_counter()
            try:
                r = analyze(fr, bg, pre, prm)
                self.emitter.result.emit(r, gen, then, time.perf_counter() - t0)
            except Exception as e:  # noqa: BLE001
                try:
                    self.emitter.failed.emit(f"擬合失敗：{e!r}", then)
                except RuntimeError:
                    pass
        threading.Thread(target=run, name="ep-fit", daemon=True).start()

    def _on_failed(self, m: str, then) -> None:
        with self._lock:
            self._busy_fit = False
        self._log(f"❌ {m}")
        if then is not None:
            then("　擬合失敗")

    def _on_result(self, r: Dict[str, Any], gen: int, then, dt: float) -> None:
        with self._lock:
            self._busy_fit = False
        try:
            if gen == self.gen:                   # 背景 / 設定換了：舊結果不用（下一條會用新設定）
                self.current = r
                self.count += 1
                fit = r.get("fit") or {}
                if fit.get("ok"):
                    self.history.append({
                        "time": time.strftime("%H:%M:%S"), "index": self.count, "frame_id": r["frame_id"],
                        "I_A": r.get("I_A"), "current_name": self.cur.currentText(), "n": fit["n"],
                        "n_sigma": fit.get("n_sigma"), "n_left": fit.get("n_left"), "n_right": fit.get("n_right"),
                        "f0_Hz": fit["f0_Hz"], "floor_dB": fit["floor_dB"], "min_dB": fit["min_dB"],
                        "r_min_Hz": fit["r_min_Hz"], "r_max_Hz": fit["r_max_Hz"], "background": self.bg_name,
                        "interp": r["params"]["method"], "warning": fit.get("warning", ""),
                        "input_hash": r["input_hash"]})
                self._render()
        finally:
            if then is not None:
                then(f"　擬合 {dt:.2f} s")

    def _changed(self) -> None:
        with self._lock:
            self._prm = self._params()
            self.gen += 1
            last = self.frames[-1] if self.frames else None
            bg, pre, prm, gen = self.bg, self.pre_debg, dict(self._prm), self.gen
            if last is not None and not self._busy_fit:
                self._busy_fit = True
            else:
                last = None
        if last is not None:                     # 用最新一條重算
            self._start_fit(last, bg, pre, prm, gen, None)

    # ---- 畫面 -------------------------------------------------------------------------------------
    def _log(self, m: str) -> None:
        self.log.appendPlainText(time.strftime("%H:%M:%S ") + m)

    def _clear_history(self) -> None:
        self.history.clear()
        self.count = 0
        self._render()

    def _render_n(self) -> None:
        r = self.current
        if r is None:
            self.nlabel.setText("<span style='font-size:15px;color:#868e96'>等待資料…</span>　"
                                "先量背景，再在即時數據按「▶ 量測」或勾「循環」")
            return
        if r.get("error"):
            self.nlabel.setText(f"<span style='font-size:15px;color:#e8590c;font-weight:700'>⚠ {r['error']}</span>")
            return
        fit = r.get("fit") or {}
        if not fit.get("ok"):
            self.nlabel.setText(f"<span style='font-size:15px;color:#e8590c;font-weight:700'>擬合不成：{fit.get('reason', '')}</span>")
            return
        sd = f" ± {fit['n_sigma']:.2g}" if fit.get("n_sigma") else ""
        cur = f"　{self.cur.currentText()} {r['I_A'] * 1e3:.4f} mA" if r.get("I_A") is not None else ""
        bi = r.get("bg_info") or {}
        interp = ""
        warns = [fit["warning"]] if fit.get("warning") else []
        if bi.get("interpolated"):
            ie = bi.get("interp_err")
            interp = (f"（插值：背景間隔 {bi.get('bg_step_Hz', 0) / 1e3:.3g} kHz → 數據 {(bi.get('data_step_Hz') or 0) / 1e3:.3g} kHz"
                      + (f"，誤差約 {ie:.1e}" if ie is not None else "") + "）")
            if ie is not None and ie > 1e-2:
                warns.append(f"背景插值誤差約 {ie:.0%}：背景點太疏（相位轉太快），背景點數加多或縮小背景範圍")
        warn = "".join(f"<br><span style='color:#e8590c'>⚠ {x}</span>" for x in warns)
        col = "#2b8a3e" if fit["n"] >= 3.5 else ("#f08c00" if fit["n"] >= 2.5 else "#1971c2")
        self.nlabel.setText(
            f"<span style='font-size:22px;font-weight:700;color:{col}'>n = {fit['n']:.3f}{sd}</span>"
            f"　兩側直線：左 {_f(fit.get('n_left'), '{:.2f}')}　右 {_f(fit.get('n_right'), '{:.2f}')}"
            f"　<b>{describe(fit['n'])}</b>　第 {self.count} 筆{cur}<br>"
            f"f0 = {fit['f0_Hz'] / 1e9:.6f} GHz　谷底 {fit['min_dB']:.1f} dB　底噪 C {fit['floor_dB']:.1f} dB"
            f"　範圍 ±{fit['r_max_Hz'] / 1e3:g} kHz（{fit['points']} 點，間隔 {fit['grid_Hz'] / 1e3:.3g} kHz）"
            f"　去背{interp}　<span style='color:#868e96'>跳過 {self.skipped}</span>{warn}")

    def _render(self) -> None:
        self._render_n()
        r = self.current
        for p in (self.p_db, self.p_ph, self.p_iq, self.p_reim, self.p_n):
            p.clear()
        self._render_hist()
        if r is None or "f" not in r:
            return
        f = r["f"]
        Sn = r.get("Sn")
        if Sn is None:
            self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(r["S_raw"]), 1e-15)), pen=pg.mkPen("#868e96"))
            self.p_db.setTitle("原始 |S| (dB)（還沒去背）")
            return
        self.p_db.setTitle("去背後 |S| (dB)＋擬合")
        if self.chk_raw.isChecked():
            self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(r["S_raw"]), 1e-15)), pen=pg.mkPen("#adb5bd", width=1))
            if r.get("bg_on_f") is not None:
                self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(r["bg_on_f"]), 1e-15)),
                               pen=pg.mkPen("#868e96", width=1, style=Qt.PenStyle.DashLine))
        self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(Sn), 1e-15)), pen=pg.mkPen("#1971c2", width=1))
        amp = np.abs(Sn)
        ph = np.full(f.shape, np.nan)
        m = np.isfinite(amp) & (amp > np.nanmedian(amp) * 1e-3)
        if np.any(m):
            idx = np.where(m)[0]
            for seg in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                ph[seg] = np.unwrap(np.angle(Sn[seg]))
        self.p_ph.plot(f, ph, pen=pg.mkPen("#1971c2", width=1), connect="finite")
        self.p_iq.plot(Sn.real, Sn.imag, pen=pg.mkPen("#1971c2", width=1), connect="finite")
        self.p_iq.plot([0], [0], pen=None, symbol="+", symbolSize=12, symbolPen="#868e96")
        self.p_reim.plot(f, Sn.real, pen=pg.mkPen("#1971c2", width=1), connect="finite")
        self.p_reim.plot(f, Sn.imag, pen=pg.mkPen("#2b8a3e", width=1), connect="finite")
        fit = r.get("fit") or {}
        if not fit.get("ok"):
            return
        f0, rmax = fit["f0_Hz"], fit["r_max_Hz"]
        self.p_db.plot(fit["_curve_f"], 10 * np.log10(fit["_curve_P"]),
                       pen=pg.mkPen("#e8590c", width=2, style=Qt.PenStyle.DashLine))
        for p in (self.p_db, self.p_ph, self.p_reim):
            p.addItem(pg.InfiniteLine(f0, angle=90, pen=pg.mkPen("#e8590c", width=1, style=Qt.PenStyle.DotLine)))
            p.addItem(pg.LinearRegionItem((f0 - rmax, f0 + rmax), movable=False,
                                          brush=pg.mkBrush(232, 89, 12, 20), pen=pg.mkPen(None)))
        k = int(np.nanargmin(np.abs(f - f0)))
        self.p_iq.plot([Sn.real[k]], [Sn.imag[k]], pen=None, symbol="o", symbolSize=8, symbolBrush="#e8590c")
        P = np.abs(Sn) ** 2
        d = (f - f0) / 1e3
        sel = np.isfinite(P) & (P > 0) & (np.abs(d) > 0) & (np.abs(d) <= rmax / 1e3)
        L, R = sel & (d < 0), sel & (d > 0)
        self.p_n.plot(np.abs(d[L]), P[L], pen=None, symbol="o", symbolSize=4, symbolPen=None,
                      symbolBrush="#1971c2", name=f"左 n={_f(fit.get('n_left'), '{:.2f}')}")
        self.p_n.plot(d[R], P[R], pen=None, symbol="t", symbolSize=5, symbolPen=None,
                      symbolBrush="#2b8a3e", name=f"右 n={_f(fit.get('n_right'), '{:.2f}')}")
        xs = np.logspace(np.log10(max(fit["grid_Hz"] / 2e3, 1e-3)), np.log10(rmax / 1e3), 200)
        A, n, C = fit["A_per_kHz_n"], fit["n"], fit["C"]
        self.p_n.plot(xs, A * xs ** n + C, pen=pg.mkPen("#e8590c", width=2), name=f"擬合 n={n:.3f}")
        xr = rmax / 1e3
        for nn, col in ((2, "#adb5bd"), (4, "#868e96")):
            self.p_n.plot(xs, A * xr ** n * (xs / xr) ** nn, pen=pg.mkPen(col, width=1, style=Qt.PenStyle.DotLine),
                          name=f"斜率 {nn}")
        if fit.get("r_min_Hz"):
            self.p_n.addItem(pg.InfiniteLine(np.log10(fit["r_min_Hz"] / 1e3), angle=90,
                                             pen=pg.mkPen("#adb5bd", style=Qt.PenStyle.DashLine)))

    def _render_hist(self) -> None:
        self.p_hist.clear()
        h = self.history
        if not h:
            self.p_hist.setTitle("n 紀錄")
            return
        with_I = [e for e in h if e.get("I_A") is not None]
        use_I = len(with_I) >= max(2, len(h) // 2)
        rows = with_I if use_I else h
        x = np.array([e["I_A"] * 1e3 for e in rows]) if use_I else np.array([e["index"] for e in rows], float)
        o = np.argsort(x, kind="stable")
        n = np.array([e["n"] for e in rows])
        nl = np.array([np.nan if e["n_left"] is None else e["n_left"] for e in rows])
        nr = np.array([np.nan if e["n_right"] is None else e["n_right"] for e in rows])
        self.p_hist.setTitle(f"n 對 {self.cur.currentText()} 電流" if use_I else "n 對量測次序")
        self.p_hist.setLabel("bottom", "電流 (mA)" if use_I else "第幾筆")
        self.p_hist.plot(x[o], n[o], pen=pg.mkPen("#e8590c", width=1.5), symbol="o", symbolSize=5,
                         symbolBrush="#e8590c", symbolPen=None)
        self.p_hist.plot(x[o], nl[o], pen=None, symbol="o", symbolSize=3, symbolBrush="#1971c2", symbolPen=None)
        self.p_hist.plot(x[o], nr[o], pen=None, symbol="t", symbolSize=4, symbolBrush="#2b8a3e", symbolPen=None)
        for y in (2, 4):
            self.p_hist.addItem(pg.InfiniteLine(y, angle=0, pen=pg.mkPen("#adb5bd", style=Qt.PenStyle.DotLine)))

    # ---- 匯出 -------------------------------------------------------------------------------------
    def export(self, folder: Optional[Path] = None) -> Optional[Path]:
        if folder is None:
            d = QtWidgets.QFileDialog.getExistingDirectory(self, "匯出 n 擬合結果到…", str(lab_path("ep")))
            if not d:
                return None
            folder = Path(d)
        out = folder / f"EP_n_{time.strftime('%Y%m%d_%H%M%S')}"
        out.mkdir(parents=True, exist_ok=True)
        cols = ["time", "index", "current_name", "I_A", "n", "n_sigma", "n_left", "n_right", "f0_Hz", "min_dB",
                "floor_dB", "r_min_Hz", "r_max_Hz", "background", "interp", "warning", "frame_id", "input_hash"]
        with open(out / "n_results.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for e in self.history:
                w.writerow({k: ("" if e.get(k) is None else e.get(k)) for k in cols})
        arrays, meta = {}, []
        for k, fr in enumerate(self.frames):
            arrays[f"f{k}_frequency_Hz"] = fr.frequency_Hz
            arrays[f"f{k}_S_raw"] = fr.S_raw
            meta.append({"frame_id": fr.frame_id, "I_A": fr.I_node_A, "acquired_at": fr.acquired_at,
                         "input_hash": fr.input_hash(), "source": fr.source})
        np.savez_compressed(out / "frames_raw.npz", **arrays)
        if self.bg is not None:
            np.savez_compressed(out / "background.npz", frequency_Hz=self.bg.frequency_Hz, S_bg=self.bg.S_bg,
                                meta=np.array(json.dumps(self.bg_meta, ensure_ascii=False, default=str)))
        info = {"exported_at": _dt.datetime.now().astimezone().isoformat(), "background": self.bg_name,
                "background_id": self.bg.background_id if self.bg is not None else ("pre" if self.pre_debg else None),
                "background_meta": self.bg_meta, "params": self._params(), "frames": meta, "skipped_fits": self.skipped,
                "model": "|S|^2 = A*|f-f0|^n + C（log 域擬合）；兩側另做 log-log 直線",
                "log": self.log.toPlainText().splitlines()}
        (out / "session.json").write_text(json.dumps(info, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        self._log(f"✔ 已匯出 {len(self.history)} 個 n、{len(self.frames)} 條原始 trace → {out}")
        return out

    def closeEvent(self, e) -> None:  # noqa: N802
        self._save_prefs()
        self.hide()                       # 關掉只隱藏：紀錄留著，再開還在；隱藏時不收資料
        e.ignore()
