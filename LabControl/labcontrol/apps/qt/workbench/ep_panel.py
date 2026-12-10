"""EP n 次方擬合視窗（1.0.37 精簡版）。

流程（量測本身照平常的流程圖做）：
  1. 電流降到 0，量一條大範圍、點數多的背景（存成 .nc）
  2. 電流升上來量 EP
  3. 這個視窗：選已量的背景 → 每條 trace 先去背（S / BG；頻率對不齊就在背景頻帶內插值）
     → 擬合谷底附近 |S|² = A·|f − f0|ⁿ + C，顯示 n

同時顯示：去背後的 dB、phase、IQ 平面、I/Q、n 次方擬合（log-log）、n 對 node 電流。
資料來源：量測監控每一點（point.shot）、即時數據的 VNA（視窗開著時）。只讀，不送儀器指令、不動電流。
"""
from __future__ import annotations

import csv
import datetime as _dt
import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....analysis.ep import MeasurementFrame
from ....analysis.ep.background import Background, _same_grid, interpolate
from ....analysis.ep.power import deembed, describe, fit_power

_WINDOW: Optional["EPWindow"] = None
MAX_FRAMES = 5000


def ep_window(parent: Optional[QtWidgets.QWidget] = None, bus=None) -> "EPWindow":
    """全程式一個視窗；量測監控與即時數據都送資料給它。"""
    global _WINDOW
    from PyQt6 import sip

    if _WINDOW is None or sip.isdeleted(_WINDOW):
        _WINDOW = EPWindow(bus=bus)
    elif bus is not None:
        _WINDOW.attach_bus(bus)
    return _WINDOW


def feed_live_vna(name: str, x: Any, data: Dict[str, Any], unit: str = "Hz") -> None:
    from PyQt6 import sip

    w = _WINDOW
    if w is not None and not sip.isdeleted(w) and w.isVisible() and w.src_live.isChecked():
        w.feed_live(name, x, data, unit)


def average_background(frames: List[MeasurementFrame], average: bool = True) -> Background:
    """背景檔可能有好幾條 trace（同一組頻點）：平均（複數平均）或只用第一條。"""
    good = [fr for fr in frames if np.iscomplexobj(fr.S_raw) and np.all(np.isfinite(fr.S_raw))]
    if not good:
        raise ValueError("背景檔裡沒有完整的複數 trace")
    f0 = good[0].frequency_Hz
    same = [fr for fr in good if fr.frequency_Hz.shape == f0.shape and np.allclose(fr.frequency_Hz, f0)]
    use = same if average else same[:1]
    S = np.mean(np.stack([fr.S_raw for fr in use]), axis=0)
    return Background(f0, S, note=f"{len(use)} 條平均" if len(use) > 1 else "1 條")


def analyze(fr: MeasurementFrame, bg: Optional[Background], pre: bool, prm: Dict[str, Any]) -> Dict[str, Any]:
    """一條 trace：去背（必要）→ n 次方擬合。"""
    r: Dict[str, Any] = {"frame_id": fr.frame_id, "I_A": fr.I_node_A, "acquired_at": fr.acquired_at,
                         "input_hash": fr.input_hash(), "params": dict(prm), "fit": None}
    f, S = np.asarray(fr.frequency_Hz), np.asarray(fr.S_raw)
    if not np.iscomplexobj(S):
        r["error"] = "沒有複數 I/Q"
        return r
    r["f"], r["S_raw"] = f, S
    if bg is None and not pre:
        r["error"] = "還沒選背景：先選已量的背景（擬合前要去背）"
        return r
    ff, Sn, info = deembed(f, S, bg, prm["method"])
    r["bg_info"] = {k: v for k, v in info.items() if k != "flags"}
    r["bg_flags"] = info.get("flags", [])
    if Sn is None:
        rng = info.get("bg_range_Hz")
        r["error"] = (f"背景頻帶（{rng[0] / 1e9:.6f}–{rng[1] / 1e9:.6f} GHz）沒有涵蓋這條 trace（不外推）"
                      if rng else "背景無法使用")
        return r
    r["f"], r["Sn"] = ff, Sn
    order = np.argsort(f, kind="stable")
    r["S_raw"] = S[order]
    if bg is not None:
        r["bg_on_f"] = np.array(bg.S_bg) if _same_grid(ff, bg.frequency_Hz) else interpolate(bg, ff, prm["method"])
    r["fit"] = fit_power(ff, Sn, prm["r_max_Hz"], prm["r_min_Hz"], prm["f0_Hz"])
    return r


class _Emitter(QtCore.QObject):
    result = pyqtSignal(object, int)
    failed = pyqtSignal(str)


def _f(v: Optional[float], fmt: str = "{:.3g}") -> str:
    return "—" if v is None or not np.isfinite(v) else fmt.format(v)


class EPWindow(QtWidgets.QMainWindow):
    def __init__(self, bus=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("EP n 次方擬合")
        self.resize(1280, 860)
        self.emitter = _Emitter()
        self.emitter.result.connect(self._on_result)
        self.emitter.failed.connect(lambda m: self._log(f"❌ {m}"))
        self.bridges: List[Any] = []
        self.ds_info: Dict[str, Any] = {}
        self.frames: List[MeasurementFrame] = []
        self.history: List[Dict[str, Any]] = []
        self.current: Optional[Dict[str, Any]] = None
        self.bg: Optional[Background] = None
        self.bg_name = ""
        self.pre_debg = False
        self.gen = 0
        self.skipped = 0
        self._pending: Optional[tuple] = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False
        self._build()
        self._prm = self._params()
        threading.Thread(target=self._work, name="ep-power", daemon=True).start()
        if bus is not None:
            self.attach_bus(bus)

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

        r1 = QtWidgets.QHBoxLayout()
        self.src_monitor = QtWidgets.QCheckBox("量測監控")
        self.src_monitor.setChecked(True)
        self.src_live = QtWidgets.QCheckBox("即時數據 VNA")
        self.src_live.setChecked(True)
        self.channel = QtWidgets.QComboBox()
        self.channel.setEditable(True)
        self.channel.addItem("S21")
        self.cur_axis = QtWidgets.QComboBox()
        self.cur_axis.setToolTip("哪一個掃描軸是 node 電流（n 對電流的圖用它）")
        self.paused = QtWidgets.QCheckBox("暫停")
        self.b_bg = QtWidgets.QPushButton("背景…")
        self.b_bg.setToolTip("選已量的背景（電流 0、大範圍、點數多）；擬合前每條 trace 都先除以背景")
        self.bg_label = QtWidgets.QLabel()
        self.interp = QtWidgets.QComboBox()
        self.interp.addItems(["插值：實部 / 虛部", "插值：振幅 / 相位"])
        self.interp.setToolTip("背景與數據的頻點對不齊時，在背景頻帶內插值的方式（不外推）")
        for w in (QtWidgets.QLabel("來源"), self.src_monitor, self.src_live, QtWidgets.QLabel("通道"), self.channel,
                  QtWidgets.QLabel("電流軸"), self.cur_axis, self.paused):
            r1.addWidget(w)
        r1.addSpacing(16)
        for w in (self.b_bg, self.bg_label, self.interp):
            r1.addWidget(w)
        r1.addStretch()
        lay.addLayout(r1)

        r2 = QtWidgets.QHBoxLayout()
        self.r_max = QtWidgets.QDoubleSpinBox()
        self.r_max.setRange(1, 100000)
        self.r_max.setDecimals(1)
        self.r_max.setValue(400)
        self.r_max.setSuffix(" kHz")
        self.r_max.setToolTip("擬合範圍：谷底 ± 這麼寬")
        self.r_min = QtWidgets.QDoubleSpinBox()
        self.r_min.setRange(0, 100000)
        self.r_min.setDecimals(1)
        self.r_min.setValue(0)
        self.r_min.setSpecialValueText("自動")
        self.r_min.setSuffix(" kHz")
        self.r_min.setToolTip("兩側直線擬合不用 |f − f0| 小於這個值的點（自動 = 2 個頻點間隔）；主擬合有底噪項 C，會用到範圍內全部的點")
        self.center = QtWidgets.QLineEdit()
        self.center.setPlaceholderText("自動（最低點）")
        self.center.setMaximumWidth(140)
        self.center.setToolTip("谷底中心（GHz）：空白 = 自動找最低點；有好幾個谷時填大約的位置")
        self.chk_raw = QtWidgets.QCheckBox("dB 圖顯示原始與背景")
        self.b_refit = QtWidgets.QPushButton("重新擬合")
        self.b_clear = QtWidgets.QPushButton("清除 n 紀錄")
        self.b_export = QtWidgets.QPushButton("匯出…")
        for w in (QtWidgets.QLabel("擬合範圍 ±"), self.r_max, QtWidgets.QLabel("兩側直線不含 <"), self.r_min,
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
        self.p_hist = pg.PlotWidget(title="n 對 node 電流")
        for p in (self.p_db, self.p_ph, self.p_reim):
            p.setLabel("bottom", "頻率", "Hz")
        self.p_iq.setLabel("bottom", "I")
        self.p_iq.setLabel("left", "Q")
        self.p_n.setLogMode(x=True, y=True)
        self.p_n.setLabel("bottom", "|f − f0| (kHz)")
        self.p_n.setLabel("left", "|S|²")
        self.p_hist.setLabel("bottom", "node 電流 (mA)")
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

        self.b_bg.clicked.connect(self._choose_bg)
        self.interp.currentIndexChanged.connect(lambda _i: self._changed())
        self.b_refit.clicked.connect(lambda: self._changed())
        self.r_max.editingFinished.connect(self._changed)
        self.r_min.editingFinished.connect(self._changed)
        self.center.editingFinished.connect(self._changed)
        self.chk_raw.toggled.connect(lambda _on: self._render())
        self.b_clear.clicked.connect(self._clear_history)
        self.b_export.clicked.connect(lambda: self.export())
        self._render_bg_label()
        self._render_n()

    # ---- 來源 -------------------------------------------------------------------------------------
    def attach_bus(self, bus) -> None:
        from ..bridge import QtEventBridge

        if any(b.bus is bus for b in self.bridges):
            return
        br = QtEventBridge(bus, parent=self)
        br.on("run.started", self._on_started)
        br.on("point.shot", self._on_shot)
        self.bridges.append(br)

    def _on_started(self, p: Dict[str, Any]) -> None:
        ds = p.get("dataset")
        if ds is None:
            return
        self.ds_info = {"run_id": p.get("run_id", ""), "ds": ds,
                        "x": {c.name: np.asarray(c.x_values, float) for c in ds.channels
                              if getattr(c, "vector", False) and c.x_values is not None},
                        "complex": [c.name for c in ds.channels if getattr(c, "vector", False) and getattr(c, "complex", True)],
                        "axes": [(a.name, getattr(a, "unit", "")) for a in ds.axes]}
        cur = self.channel.currentText()
        self.channel.blockSignals(True)
        self.channel.clear()
        self.channel.addItems(self.ds_info["complex"] or ["S21"])
        if cur in self.ds_info["complex"]:
            self.channel.setCurrentText(cur)
        self.channel.blockSignals(False)
        self.cur_axis.clear()
        amp = [n for n, u in self.ds_info["axes"] if u == "A"]
        self.cur_axis.addItems(amp + [n for n, u in self.ds_info["axes"] if u != "A"] + ["（沒有）"])
        if amp:
            self.cur_axis.setCurrentText(amp[-1])
        self._log(f"量測開始（{p.get('run_id', '')}）：電流軸 {self.cur_axis.currentText()}")

    def _on_shot(self, p: Dict[str, Any]) -> None:
        # 1.0.38：視窗關著（只是隱藏）就不收、不擬合（以前照樣每一筆都存原始 trace 並擬合，量測中白白吃 CPU 與記憶體）
        if not self.isVisible() or not self.src_monitor.isChecked() or self.paused.isChecked():
            return
        ch = self.channel.currentText()
        shot = p.get("shot") or {}
        ds = self.ds_info.get("ds")
        vec = next((c for c in getattr(ds, "channels", []) if c.name == ch), None)
        x = np.asarray(vec.x_values, float) if vec is not None and vec.x_values is not None else \
            (self.ds_info.get("x") or {}).get(ch)        # 從 dataset 讀：開始後頻率軸重新讀過也跟得上
        if ch not in shot or x is None:
            return
        if np.size(shot[ch]) != len(x):
            self.skipped += 1                             # 點數跟頻率軸不同的一筆（不會收進數據）：不擬合
            return
        sp = p.get("setpoints") or {}
        ax = self.cur_axis.currentText()
        I_A = float(sp[ax]) if ax in sp and dict(self.ds_info.get("axes", [])).get(ax) == "A" else None
        self.feed(x, np.asarray(shot[ch]), ch, I_A=I_A, run_id=self.ds_info.get("run_id", ""),
                  source={"kind": "monitor", "index": p.get("index")})

    def feed_live(self, name: str, x: Any, data: Dict[str, Any], unit: str = "Hz") -> None:
        if self.paused.isChecked() or unit not in ("Hz", ""):
            return
        ch = self.channel.currentText()
        key = ch if ch in data else next(iter(data), None)
        if key is None:
            return
        self.feed(np.asarray(x, float), np.asarray(data[key]), key, source={"kind": "live_vna", "vna": name})

    def feed(self, x: np.ndarray, S: np.ndarray, channel: str, I_A: Optional[float] = None, run_id: str = "",
             source: Optional[Dict[str, Any]] = None) -> MeasurementFrame:
        fr = MeasurementFrame(frequency_Hz=x, S_raw=S, channel_name=channel, I_node_A=I_A, run_id=run_id,
                              source=source or {})
        with self._lock:
            self.frames.append(fr)                 # 原始資料都留著（只是不一定每條都擬合）
            if len(self.frames) > MAX_FRAMES:
                self.frames.pop(0)
            if self._pending is not None:
                self.skipped += 1
            self._pending = (fr, self.gen)
        self._wake.set()
        return fr

    # ---- 擬合 worker（只擬合最新一條）--------------------------------------------------------------
    def _params(self) -> Dict[str, Any]:
        c = self.center.text().strip()
        try:
            f0 = float(c) * 1e9 if c else None
        except ValueError:
            f0 = None
        return {"r_max_Hz": self.r_max.value() * 1e3, "r_min_Hz": self.r_min.value() * 1e3 or None, "f0_Hz": f0,
                "method": "polar" if self.interp.currentIndex() == 1 else "cartesian"}

    def _work(self) -> None:
        while not self._stop:
            self._wake.wait(0.5)
            self._wake.clear()
            while not self._stop:
                with self._lock:
                    job, self._pending = self._pending, None
                    bg, pre, prm = self.bg, self.pre_debg, dict(self._prm)
                if job is None:
                    break
                fr, gen = job
                try:
                    r = analyze(fr, bg, pre, prm)
                except Exception as e:  # noqa: BLE001 - 一條失敗不影響後面的
                    try:
                        self.emitter.failed.emit(f"擬合失敗：{e!r}")
                    except RuntimeError:
                        return
                    continue
                try:
                    self.emitter.result.emit(r, gen)
                except RuntimeError:
                    return

    def _on_result(self, r: Dict[str, Any], gen: int) -> None:
        if gen != self.gen:
            return                                # 背景 / 設定已經換了：舊結果不用
        self.current = r
        fit = r.get("fit") or {}
        if fit.get("ok"):
            self.history.append({"time": time.strftime("%H:%M:%S"), "frame_id": r["frame_id"], "I_A": r.get("I_A"),
                                 "n": fit["n"], "n_sigma": fit.get("n_sigma"), "n_left": fit.get("n_left"),
                                 "n_right": fit.get("n_right"), "f0_Hz": fit["f0_Hz"], "floor_dB": fit["floor_dB"],
                                 "min_dB": fit["min_dB"], "r_min_Hz": fit["r_min_Hz"], "r_max_Hz": fit["r_max_Hz"],
                                 "background": self.bg_name, "interp": r["params"]["method"],
                                 "warning": fit.get("warning", ""), "input_hash": r["input_hash"]})
        self._render()

    def _changed(self) -> None:
        with self._lock:
            self._prm = self._params()
            self.gen += 1
            if self.frames:
                self._pending = (self.frames[-1], self.gen)   # 用最新一條重算
        self._wake.set()

    # ---- 背景 -------------------------------------------------------------------------------------
    def _choose_bg(self) -> None:
        m = QtWidgets.QMenu(self)
        a_file = m.addAction("選已量的背景檔（.nc / Labber .hdf5）…")
        a_last = m.addAction("用最新收到的一條當背景")
        a_pre = m.addAction("數據已經去背（不再除）")
        a_none = m.addAction("清除背景")
        act = m.exec(QtGui.QCursor.pos())
        if act is a_file:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "背景檔（電流 0、大範圍、點數多）", "",
                                                            "量測檔 (*.nc *.hdf5 *.h5)")
            if path:
                self.load_background(Path(path))
        elif act is a_last:
            if not self.frames:
                self._log("還沒有收到任何 trace")
                return
            fr = self.frames[-1]
            self.set_background(Background(fr.frequency_Hz, fr.S_raw, source="最新一條"), "最新收到的一條")
        elif act is a_pre:
            self.set_background(None, "", pre=True)
        elif act is a_none:
            self.set_background(None, "")

    def load_background(self, path: Path, average: Optional[bool] = None) -> None:
        from ....analysis.ep.io import read_any

        try:
            frames, info = read_any(path, self.channel.currentText() if path.suffix == ".nc" else None)
        except Exception as e:  # noqa: BLE001
            self._log(f"❌ 讀背景失敗：{e}")
            return
        if average is None:
            average = True
            if len(frames) > 1:
                b = QtWidgets.QMessageBox.question(
                    self, "背景", f"{path.name} 有 {len(frames)} 條 trace。要平均全部（複數平均）嗎？\n選「否」只用第一條。")
                average = b == QtWidgets.QMessageBox.StandardButton.Yes
        try:
            bg = average_background(frames, average)
        except ValueError as e:
            self._log(f"❌ {e}")
            return
        bg = Background(bg.frequency_Hz, bg.S_bg, source=f"{path.name} sha256={info.get('sha256', '')[:12]}", note=bg.note)
        self.set_background(bg, f"{path.name}（{bg.note}）")

    def set_background(self, bg: Optional[Background], name: str, pre: bool = False) -> None:
        with self._lock:
            self.bg, self.bg_name, self.pre_debg = bg, name, pre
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
            self.bg_label.setText(f"背景：{self.bg_name}　{f.size} 點　{f[0] / 1e9:.4f}–{f[-1] / 1e9:.4f} GHz")
            self.bg_label.setStyleSheet("")
        elif self.pre_debg:
            self.bg_label.setText("背景：數據已去背")
            self.bg_label.setStyleSheet("")
        else:
            self.bg_label.setText("背景：未選（擬合前要去背）")
            self.bg_label.setStyleSheet("color:#e8590c;font-weight:600;")

    # ---- 畫面 -------------------------------------------------------------------------------------
    def _log(self, m: str) -> None:
        self.log.appendPlainText(time.strftime("%H:%M:%S ") + m)

    def _clear_history(self) -> None:
        self.history.clear()
        self._render()

    def _render_n(self) -> None:
        r = self.current
        if r is None:
            self.nlabel.setText("<span style='font-size:15px;color:#868e96'>等待資料…</span>　先選背景，再開始量測或讀 VNA")
            return
        if r.get("error"):
            self.nlabel.setText(f"<span style='font-size:15px;color:#e8590c;font-weight:700'>⚠ {r['error']}</span>")
            return
        fit = r.get("fit") or {}
        if not fit.get("ok"):
            self.nlabel.setText(f"<span style='font-size:15px;color:#e8590c;font-weight:700'>擬合不成：{fit.get('reason', '')}</span>")
            return
        sd = f" ± {fit['n_sigma']:.2g}" if fit.get("n_sigma") else ""
        cur = f"　電流 {r['I_A'] * 1e3:.4f} mA" if r.get("I_A") is not None else ""
        interp = "（插值）" if (r.get("bg_info") or {}).get("interpolated") else ""
        warn = f"<br><span style='color:#e8590c'>⚠ {fit['warning']}</span>" if fit.get("warning") else ""
        col = "#2b8a3e" if fit["n"] >= 3.5 else ("#f08c00" if fit["n"] >= 2.5 else "#1971c2")
        self.nlabel.setText(
            f"<span style='font-size:22px;font-weight:700;color:{col}'>n = {fit['n']:.3f}{sd}</span>"
            f"　兩側直線：左 {_f(fit.get('n_left'), '{:.2f}')}　右 {_f(fit.get('n_right'), '{:.2f}')}"
            f"　<b>{describe(fit['n'])}</b><br>"
            f"f0 = {fit['f0_Hz'] / 1e9:.6f} GHz　谷底 {fit['min_dB']:.1f} dB　底噪 C {fit['floor_dB']:.1f} dB"
            f"　範圍 ±{fit['r_max_Hz'] / 1e3:g} kHz（{fit['points']} 點，頻點間隔 {fit['grid_Hz'] / 1e3:.3g} kHz）"
            f"　去背 {self.bg_name or '已去背'}{interp}{cur}"
            f"　<span style='color:#868e96'>收到 {len(self.frames)} 條、跳過 {self.skipped}</span>{warn}")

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
        if Sn is None:                              # 沒有背景：只畫原始的，提醒先去背
            S = r["S_raw"]
            self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(S), 1e-15)), pen=pg.mkPen("#868e96"))
            self.p_db.setTitle("原始 |S| (dB)（還沒去背）")
            return
        self.p_db.setTitle("去背後 |S| (dB)＋擬合")
        db = 20 * np.log10(np.maximum(np.abs(Sn), 1e-15))
        if self.chk_raw.isChecked():
            self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(r["S_raw"]), 1e-15)), pen=pg.mkPen("#adb5bd", width=1))
            if r.get("bg_on_f") is not None:
                self.p_db.plot(f, 20 * np.log10(np.maximum(np.abs(r["bg_on_f"]), 1e-15)),
                               pen=pg.mkPen("#868e96", width=1, style=Qt.PenStyle.DashLine))
        self.p_db.plot(f, db, pen=pg.mkPen("#1971c2", width=1))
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
        # log-log：兩側分開、擬合曲線、斜率 2 / 4 參考線
        P = np.abs(Sn) ** 2
        d = (f - f0) / 1e3
        sel = np.isfinite(P) & (P > 0) & (np.abs(d) > 0) & (np.abs(d) <= rmax / 1e3)
        L = sel & (d < 0)
        R = sel & (d > 0)
        self.p_n.plot(np.abs(d[L]), P[L], pen=None, symbol="o", symbolSize=4, symbolPen=None,
                      symbolBrush="#1971c2", name=f"左 n={_f(fit.get('n_left'), '{:.2f}')}")
        self.p_n.plot(d[R], P[R], pen=None, symbol="t", symbolSize=5, symbolPen=None,
                      symbolBrush="#2b8a3e", name=f"右 n={_f(fit.get('n_right'), '{:.2f}')}")
        xs = np.logspace(np.log10(max(fit["grid_Hz"] / 2e3, 1e-3)), np.log10(rmax / 1e3), 200)
        A, n, C = fit["A_per_kHz_n"], fit["n"], fit["C"]
        self.p_n.plot(xs, A * xs ** n + C, pen=pg.mkPen("#e8590c", width=2), name=f"擬合 n={n:.3f}")
        xr = rmax / 1e3
        Pr = A * xr ** n
        for nn, col in ((2, "#adb5bd"), (4, "#868e96")):
            self.p_n.plot(xs, Pr * (xs / xr) ** nn, pen=pg.mkPen(col, width=1, style=Qt.PenStyle.DotLine),
                          name=f"斜率 {nn}")
        if fit.get("r_min_Hz"):
            self.p_n.addItem(pg.InfiniteLine(np.log10(fit["r_min_Hz"] / 1e3), angle=90,
                                             pen=pg.mkPen("#adb5bd", style=Qt.PenStyle.DashLine)))

    def _render_hist(self) -> None:
        self.p_hist.clear()
        h = [e for e in self.history if e.get("I_A") is not None]
        if not h:
            self.p_hist.setTitle("n 對 node 電流（量測監控掃電流時才有）")
            return
        self.p_hist.setTitle("n 對 node 電流")
        I = np.array([e["I_A"] for e in h]) * 1e3
        o = np.argsort(I, kind="stable")
        n = np.array([e["n"] for e in h])
        self.p_hist.plot(I[o], n[o], pen=pg.mkPen("#e8590c", width=1.5), symbol="o", symbolSize=5,
                         symbolBrush="#e8590c", symbolPen=None)
        nl = np.array([np.nan if e["n_left"] is None else e["n_left"] for e in h])
        nr = np.array([np.nan if e["n_right"] is None else e["n_right"] for e in h])
        self.p_hist.plot(I[o], nl[o], pen=None, symbol="o", symbolSize=3, symbolBrush="#1971c2", symbolPen=None)
        self.p_hist.plot(I[o], nr[o], pen=None, symbol="t", symbolSize=4, symbolBrush="#2b8a3e", symbolPen=None)
        for y in (2, 4):
            self.p_hist.addItem(pg.InfiniteLine(y, angle=0, pen=pg.mkPen("#adb5bd", style=Qt.PenStyle.DotLine)))
        if self.current is not None and self.current.get("I_A") is not None:
            self.p_hist.addItem(pg.InfiniteLine(self.current["I_A"] * 1e3, angle=90,
                                                pen=pg.mkPen("#868e96", style=Qt.PenStyle.DashLine)))

    # ---- 匯出 -------------------------------------------------------------------------------------
    def export(self, folder: Optional[Path] = None) -> Optional[Path]:
        if folder is None:
            try:
                from ....paths import lab_path

                start = str(lab_path("ep"))
            except Exception:  # noqa: BLE001
                start = ""
            d = QtWidgets.QFileDialog.getExistingDirectory(self, "匯出 n 擬合結果到…", start)
            if not d:
                return None
            folder = Path(d)
        out = folder / f"EP_n_{time.strftime('%Y%m%d_%H%M%S')}"
        out.mkdir(parents=True, exist_ok=True)
        cols = ["time", "I_A", "n", "n_sigma", "n_left", "n_right", "f0_Hz", "min_dB", "floor_dB", "r_min_Hz",
                "r_max_Hz", "background", "interp", "warning", "frame_id", "input_hash"]
        with open(out / "n_results.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for e in self.history:
                w.writerow({k: ("" if e.get(k) is None else e.get(k)) for k in cols})
        arrays = {}
        meta = []
        for k, fr in enumerate(self.frames):
            arrays[f"f{k}_frequency_Hz"] = fr.frequency_Hz
            arrays[f"f{k}_S_raw"] = fr.S_raw
            meta.append({"frame_id": fr.frame_id, "I_A": fr.I_node_A, "acquired_at": fr.acquired_at,
                         "input_hash": fr.input_hash(), "source": fr.source})
        np.savez_compressed(out / "frames_raw.npz", **arrays)
        if self.bg is not None:
            np.savez_compressed(out / "background.npz", frequency_Hz=self.bg.frequency_Hz, S_bg=self.bg.S_bg)
        info = {"exported_at": _dt.datetime.now().astimezone().isoformat(), "background": self.bg_name,
                "background_id": self.bg.background_id if self.bg is not None else ("pre" if self.pre_debg else None),
                "background_source": self.bg.source if self.bg is not None else None,
                "params": self._params(), "frames": meta, "skipped_fits": self.skipped,
                "model": "|S|^2 = A*|f-f0|^n + C（log 域擬合）；兩側另做 log-log 直線",
                "log": self.log.toPlainText().splitlines()}
        (out / "session.json").write_text(json.dumps(info, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        self._log(f"✔ 已匯出 {len(self.history)} 個 n、{len(self.frames)} 條原始 trace → {out}")
        return out

    def closeEvent(self, e) -> None:  # noqa: N802
        self.hide()                       # 關掉只隱藏：紀錄留著，再開還在
        e.ignore()

    def shutdown(self) -> None:
        self._stop = True
        self._wake.set()
