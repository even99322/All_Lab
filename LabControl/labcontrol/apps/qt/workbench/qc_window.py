"""QC 挑選視窗（1.0.7，移植自「電磁鐵異步量測工具 v3」的 ReviewSelectionWindow）。

每個保留點（手動步進時勾「保留此點所有暫存」，或「執行」分頁「每點重複量測」> 1）有多筆 trace，在這裡挑要用哪一筆：

    左：保留的點（設定值、已選第幾筆）      中：這一點的每一筆 trace（Mag / Jump / Slope 是否達標、⭐）
    右：上方 Magnitude（同一行可換 Transform：dB / Linear Magnitude、y²、X/Y 公式）、Unwrapped Phase（從 0 起）、
        IQ 平面（半徑內依象限上色）

判定條件（labcontrol/analysis/qc.py）：Mag 深於、Phase 突變 Jump、變化率 Slope；可以把⭐與全達標的置頂。
判定一律用原始數據；Transform、y²、公式只改上方那張圖的顯示，不改存檔的數據。
量測中按「檢視 / 挑選保留數據」= 提前挑（之後還能改）；量完自動打開 = 最後確認，按「完成 QC」或關閉視窗後才存檔。
挑選結果寫回 PointRecord.selected；⭐ 記在 PointRecord.notes["qc_star"]。

進階：多組合匯出（勾「進階：多組合匯出」才出現；一般用法完全不變）
    組合清單在自己的視窗（「組合清單…」），QC 視窗的版面與圖的大小跟原本一樣。
    同一個點可以勾好幾筆 →「依勾選產生組合」；1.0.41：或打 ⭐ →「依星號產生組合」（只看目前這個點）；
    或在組合清單手動「＋ 新增組合」（複製上一列，改不一樣的格子）。
    每一列 = 一個檔，只有保留多筆的點用的筆不同。命名五種（measure/combinations.py）；分檔時依分檔規則接續。
    組合寫到 dataset.qc_combinations（CombinationPlan），由量測監控匯出時使用。
"""
from __future__ import annotations

import copy
import json
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....analysis.formula import FormulaError, apply_formulas
from ....analysis.qc import evaluate_trace, iq_quadrant_classes
from ....measure.combinations import (NAMING_MODES, TEMPLATE_FIELDS, CombinationPlan, duplicate_rows, multi_records,
                                      point_numbers)
from .. import theme
from ..formula_widgets import FormulaBar

IQ_BRUSH = {"major": (0, 150, 255, 255), "deep_lone": (255, 0, 0, 255), "deep_group": (255, 200, 0, 255),
            "other": (150, 150, 150, 200), "out": (100, 100, 100, 50)}
TRANSFORMS = {"db": "Mag (dB)", "linear": "Linear Mag"}
DUP_STYLE = "QComboBox{border:2px solid #e03131;}"     # 跟前面重複的組合：紅框（淺色、深色主題都看得清楚）
_SETTINGS = ("QEL", "LabControl-QC")


def qc_channels(ds) -> List[Any]:
    """可以挑的通道：複數向量（VNA trace）優先，其次任何向量通道。"""
    vec = [c for c in ds.channels if c.vector]
    return [c for c in vec if c.complex] + [c for c in vec if not c.complex]


def point_label(ds, rec) -> str:
    parts = []
    for a in ds.axes:
        v = rec.setpoints.get(a.name)
        if v is None:
            continue
        unit = a.display_unit or a.unit
        parts.append(f"{a.name} {float(a.to_display(v)):.6g} {unit}".strip())
    return f"#{rec.index + 1}  " + ("  ".join(parts) if parts else "")


def display_values(x: np.ndarray, z: np.ndarray, transform: str, square: bool,
                   formulas: Tuple[str, str] = ("", "")) -> Tuple[np.ndarray, np.ndarray, str]:
    """上方那張圖要畫的 (x, y, 標題)：Transform → y² → 公式（與讀檔程式相同的順序）。公式有錯 → FormulaError。"""
    mag = np.abs(z)
    if transform == "linear":
        y, label = mag, "Linear Magnitude"
    else:
        y, label = 20 * np.log10(np.maximum(mag, 1e-15)), "Magnitude (dB)"
    if square:
        y = y ** 2
        label = f"({label})²"
    fx, fy = formulas
    if fx or fy:
        x, y = apply_formulas(x, y, fx, fy)
        label += " → 公式"
    return np.asarray(x, dtype=float), np.asarray(y, dtype=float), label


def _settings() -> QtCore.QSettings:
    return QtCore.QSettings(*_SETTINGS)


class QCWindow(QtWidgets.QWidget):
    """``final=True``：量完後的最後確認（done 送出後才存檔）；False：量測中提前挑。

    name_planner(plan) → (檔名主體清單, 問題清單)：多組合的檔名預覽（由量測監控提供；沒有就不預覽）。
    split：這次量測有分檔（多組合依分檔規則接續命名）。"""

    done = pyqtSignal(object)              # dataset

    def __init__(self, dataset, final: bool = True, parent: Optional[QtWidgets.QWidget] = None,
                 name_planner: Optional[Callable[[CombinationPlan], Tuple[List[str], List[str]]]] = None,
                 split: bool = False) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.ds = dataset
        self.final = final
        self.name_planner = name_planner
        self.split = split
        self._emitted = False
        self.setObjectName("qcWindow")
        self.setWindowTitle("QC 挑選：確認每個保留點要用的數據（完成後存檔）" if final
                            else "QC 挑選：提前檢視保留的數據")
        self.resize(1500, 940)
        self.records = multi_records(dataset)
        self.selection: Dict[int, int] = {id(r): r.selected % len(r.shots) for r in self.records}
        self.stars: Dict[int, set] = {id(r): set(r.notes.get("qc_star") or []) for r in self.records}
        self.checked: Dict[int, set] = {id(r): set() for r in self.records}       # 進階：勾選的筆
        self.mapping: List[int] = []
        self.numbers = point_numbers(dataset)
        prev = getattr(dataset, "qc_combinations", None)
        self.plan: CombinationPlan = copy.deepcopy(prev) if prev is not None else CombinationPlan()
        self._cur: Optional[Tuple[Any, int]] = None
        chans = qc_channels(dataset)
        self.channel = chans[0] if chans else None

        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("判定條件："))
        self.mag = self._spin(-200, 0, -70, "Mag 深於 ", " dB")
        self.jump = self._spin(0, 360, 50, "突變 Jump > ", "°")
        self.slope = self._spin(0, 360, 50, "變化率 Slope > ", "°")
        self.radius = self._spin(1e-6, 10, 1e-3, "IQ 半徑 ", "", decimals=6)
        for w in (self.mag, self.jump, self.slope, self.radius):
            top.addWidget(w)
        self.sort_top = QtWidgets.QCheckBox("⭐/置頂")
        self.sort_top.setToolTip("⭐ 與全達標的置頂")
        self.sort_top.setChecked(True)
        self.sort_top.toggled.connect(self.refresh_traces)
        top.addWidget(self.sort_top)
        self.chan_box = QtWidgets.QComboBox()
        for c in chans:
            self.chan_box.addItem(c.name, c.name)
        self.chan_box.setVisible(len(chans) > 1)
        self.chan_box.currentIndexChanged.connect(self._channel_changed)
        top.addWidget(self.chan_box)
        top.addStretch()
        v.addLayout(top)

        split_w = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        v.addWidget(split_w, 1)
        self.points = QtWidgets.QListWidget()
        self.points.setObjectName("qcPoints")
        self.points.currentRowChanged.connect(lambda _r: self.refresh_traces())
        self.traces = QtWidgets.QListWidget()
        self.traces.setObjectName("qcTraces")
        self.traces.currentRowChanged.connect(self._trace_changed)
        self.traces.itemDoubleClicked.connect(lambda _i: self.toggle_star())
        self.traces.itemChanged.connect(self._trace_checked)
        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)

        # 顯示：Transform、y²、公式（只改上方那張圖）
        drow = QtWidgets.QHBoxLayout()
        drow.addWidget(QtWidgets.QLabel("顯示"))
        self.transform = QtWidgets.QComboBox()
        self.transform.setObjectName("qcTransform")
        for k, t in TRANSFORMS.items():
            self.transform.addItem(t, k)
        self.square = QtWidgets.QCheckBox("y²")
        self.square.setObjectName("qcSquare")
        self.square.setToolTip("把目前 Transform 的結果平方（Linear Magnitude + y² = |S|²）")
        for w in (self.transform, self.square):
            w.setToolTip("只改上方這張圖的顯示；QC 判定與存檔都用原始數據")
            drow.addWidget(w)
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        drow.addWidget(sep)
        self.formula = FormulaBar()                    # 跟 Transform 同一行；預覽浮在輸入框下方，不佔圖的空間
        drow.addWidget(self.formula, 1)
        # 放進最上面「判定條件」那一行（原本右邊是空白）→ 不多佔任何高度，圖跟原本一樣大
        sep0 = QtWidgets.QFrame()
        sep0.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        top.insertWidget(top.count() - 1, sep0)
        top.insertLayout(top.count() - 1, drow, 1)
        h = self.mag.sizeHint().height()               # 跟原本那行的輸入框一樣高，這一行不會變高
        for w in (self.transform, self.formula.x_edit, self.formula.y_edit, self.formula.enable):
            w.setFixedHeight(h)
        self.transform.setMinimumContentsLength(8)
        self.transform.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.plot_mag = pg.PlotWidget(title="Magnitude (dB)")
        self.curve_mag = self.plot_mag.plot(pen=pg.mkPen("#f2b705", width=1.5), symbol="o", symbolSize=3)
        self.plot_phase = pg.PlotWidget(title="Unwrapped Phase（從 0 起, °）")
        self.curve_phase = self.plot_phase.plot(pen=pg.mkPen("#e03131", width=1.5), symbol="o", symbolSize=3)
        self.plot_iq = pg.PlotWidget(title="IQ 平面")
        self.plot_iq.setLabel("bottom", "I (Real)")
        self.plot_iq.setLabel("left", "Q (Imag)")
        self.plot_iq.showGrid(True, True)
        self.plot_iq.setAspectLocked(True)
        self.scatter = pg.ScatterPlotItem(size=6, pen=None)
        self.plot_iq.addItem(self.scatter)
        for p in (self.plot_mag, self.plot_phase):
            p.showGrid(True, True, 0.25)
        theme.follow_plots(self.plot_mag, ((self.curve_mag, "#f2b705"),))      # 1.0.41：跟著背景
        theme.follow_plots(self.plot_phase, ((self.curve_phase, "#e03131"),))
        theme.follow_plots(self.plot_iq)
        theme.on_change(self, lambda w: (w._paint_iq(), w.refresh_traces()), call_now=False)   # 清單文字顏色也重算
        rl.addWidget(self.plot_mag, 1)
        rl.addWidget(self.plot_phase, 1)
        rl.addWidget(self.plot_iq, 1)
        brow = QtWidgets.QHBoxLayout()
        self.b_star = QtWidgets.QPushButton("⭐ 打星號（或雙擊清單）")
        self.b_star.clicked.connect(self.toggle_star)
        brow.addWidget(self.b_star)
        self.b_last = QtWidgets.QPushButton("全部用最後一筆")
        self.b_last.clicked.connect(self.use_last_everywhere)
        brow.addWidget(self.b_last)
        self.b_best = QtWidgets.QPushButton("每點選最佳（⭐ > 全達標 > 最深）")
        self.b_best.clicked.connect(self.pick_best_everywhere)
        brow.addWidget(self.b_best)
        brow.addStretch()
        self.adv = QtWidgets.QCheckBox("進階：多組合匯出")
        self.adv.setObjectName("qcAdvanced")
        self.adv.setToolTip("同一個點想要好幾筆：勾選好幾筆或手動列出組合，每個組合存成一個檔（其他部分都一樣）")
        brow.addWidget(self.adv)
        self.b_combos = QtWidgets.QPushButton("組合清單…")
        self.b_combos.setObjectName("qcCombosButton")
        self.b_combos.setToolTip("打開組合清單視窗（可以拖到旁邊或第二個螢幕）")
        self.b_combos.setVisible(False)
        brow.addWidget(self.b_combos)
        rl.addLayout(brow)
        # 進階的組合清單放在自己的視窗：QC 視窗的版面與原本完全相同，圖不會被壓縮
        self.combo_box = self._build_combinations()
        self.combo_window = QtWidgets.QWidget(self, Qt.WindowType.Window)
        self.combo_window.setObjectName("qcComboWindow")
        self.combo_window.setWindowTitle("多組合匯出：組合清單")
        cw = QtWidgets.QVBoxLayout(self.combo_window)
        cw.addWidget(self.combo_box)
        self.combo_window.resize(860, 520)
        self.b_combos.clicked.connect(self.show_combinations)
        self.b_done = QtWidgets.QPushButton("💾 完成 QC：用目前的選擇存檔" if final else "💾 套用目前的選擇")
        self.b_done.setObjectName("qcDone")
        self.b_done.setStyleSheet("QPushButton{background:%s;color:white;font-weight:700;padding:10px;border-radius:6px;}"
                                  % ("#2b8a3e" if final else "#1971c2"))
        self.b_done.clicked.connect(self.finish)
        rl.addWidget(self.b_done)
        split_w.addWidget(self.points)
        split_w.addWidget(self.traces)
        split_w.addWidget(right)
        split_w.setSizes([260, 360, 880])
        self.empty = QtWidgets.QLabel("沒有保留的點（手動步進時勾「保留此點所有暫存」，或「執行」分頁設「每點重複量測」）")
        self.empty.setVisible(not self.records)
        v.addWidget(self.empty)

        self._restore_settings()
        self.transform.currentIndexChanged.connect(lambda _i: self._display_changed())
        self.square.toggled.connect(lambda _on: self._display_changed())
        self.formula.changed.connect(self._display_changed)
        self.adv.toggled.connect(self._advanced_toggled)
        self._fill_points()
        if self.records:
            self.points.setCurrentRow(0)
        self._connect_thresholds()
        if self.plan.rows:
            self.adv.setChecked(True)
        self._fill_combinations()

    @staticmethod
    def _spin(lo: float, hi: float, val: float, prefix: str, suffix: str, decimals: int = 1) -> QtWidgets.QDoubleSpinBox:
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(decimals)
        s.setValue(val)
        s.setPrefix(prefix)
        s.setSuffix(suffix)
        return s

    def _connect_thresholds(self) -> None:
        for w in (self.mag, self.jump, self.slope, self.radius):
            w.valueChanged.connect(self.refresh_traces)

    # ---- 顯示設定（下次打開沿用）---------------------------------------------------------
    def _restore_settings(self) -> None:
        s = _settings()
        i = self.transform.findData(s.value("transform", "db"))
        self.transform.setCurrentIndex(max(i, 0))
        self.square.setChecked(str(s.value("square", "false")).lower() == "true")
        try:
            self.formula.restore(json.loads(str(s.value("formula", "{}") or "{}")))
        except ValueError:
            pass
        if not self.plan.rows:
            self.plan.mode = str(s.value("naming_mode", "sequential") or "sequential")
            self.plan.template = str(s.value("naming_template", "{name}_{n}") or "{name}_{n}")
            try:
                self.plan.start = int(s.value("naming_start", 1) or 1)
            except (TypeError, ValueError):
                self.plan.start = 1

    def _save_settings(self) -> None:
        s = _settings()
        s.setValue("transform", self.transform.currentData())
        s.setValue("square", "true" if self.square.isChecked() else "false")
        s.setValue("formula", json.dumps(self.formula.state(), ensure_ascii=False))
        s.setValue("naming_mode", self.plan.mode)
        s.setValue("naming_template", self.plan.template)
        s.setValue("naming_start", self.plan.start)

    # ---- 資料 -------------------------------------------------------------------------
    def _trace(self, rec, i: int) -> Optional[np.ndarray]:
        if self.channel is None:
            return None
        v = rec.shots[i].get(self.channel.name)
        return None if v is None else np.asarray(v)

    def _x(self, n: int) -> np.ndarray:
        x = None if self.channel is None else self.channel.x_values
        if x is not None and len(x) == n:
            return np.asarray(x, dtype=float)
        return np.arange(n, dtype=float)

    def _score(self, rec, i: int):
        t = self._trace(rec, i)
        if t is None or t.size == 0:
            return None
        if not np.iscomplexobj(t):
            t = t.astype(complex)
        return evaluate_trace(t, self.mag.value(), self.jump.value(), self.slope.value())

    def _channel_changed(self, _i: int) -> None:
        name = self.chan_box.currentData()
        self.channel = next((c for c in self.ds.channels if c.name == name), self.channel)
        self.refresh_traces()

    # ---- 清單 -------------------------------------------------------------------------
    def _fill_points(self) -> None:
        row = self.points.currentRow()
        self.points.blockSignals(True)
        self.points.clear()
        for rec in self.records:
            self.points.addItem(self._point_text(rec))
        self.points.blockSignals(False)
        if 0 <= row < self.points.count():
            self.points.setCurrentRow(row)

    def _point_text(self, rec) -> str:
        sel = self.selection[id(rec)]
        star = " ⭐" if sel in self.stars[id(rec)] else ""
        text = f"點{self.numbers.get(rec.index, '?')}　{point_label(self.ds, rec)}\n    用第 {sel + 1} / {len(rec.shots)} 筆{star}"
        n_checked = len(self.checked[id(rec)])
        if self.adv.isChecked() and n_checked:
            text += f"　☑ 勾了 {n_checked} 筆"
        return text

    def current_record(self):
        row = self.points.currentRow()
        return self.records[row] if 0 <= row < len(self.records) else None

    def refresh_traces(self, *_a) -> None:
        rec = self.current_record()
        self.traces.blockSignals(True)
        self.traces.clear()
        self.mapping = []
        if rec is None:
            self.traces.blockSignals(False)
            return
        info: List[Tuple[int, Any, bool]] = []
        for i in range(len(rec.shots)):
            info.append((i, self._score(rec, i), i in self.stars[id(rec)]))
        if self.sort_top.isChecked():
            info.sort(key=lambda t: (t[2], bool(t[1] and t[1].all_pass), t[1].n_pass if t[1] else 0, -t[0]),
                      reverse=True)
        ok = theme.ink(theme.c("ok"))
        checkable = self.adv.isChecked()
        for i, sc, starred in info:
            self.mapping.append(i)
            mark = (lambda b: "✅" if b else "❌")
            text = f"{'⭐ ' if starred else ''}Tr {i + 1:03d}"
            if sc is not None:
                text += f" | Mag {mark(sc.mag_pass)} | Jump {mark(sc.prom_pass)} | Slope {mark(sc.slope_pass)}"
            item = QtWidgets.QListWidgetItem(text)
            if checkable:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if i in self.checked[id(rec)] else Qt.CheckState.Unchecked)
            if sc is not None and sc.all_pass:
                item.setForeground(QtGui.QColor(ok))
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            elif sc is not None and sc.n_pass:
                item.setForeground(QtGui.QColor(theme.ink("#1971c2")))
            elif sc is not None:
                item.setForeground(QtGui.QColor(theme.ink("#e03131")))
            self.traces.addItem(item)
        sel = self.selection[id(rec)]
        row = self.mapping.index(sel) if sel in self.mapping else 0
        self.traces.setCurrentRow(row)
        self.traces.blockSignals(False)
        self._trace_changed(row)

    def _trace_checked(self, item: QtWidgets.QListWidgetItem) -> None:
        rec = self.current_record()
        row = self.traces.row(item)
        if rec is None or not (0 <= row < len(self.mapping)) or not self.adv.isChecked():
            return
        i = self.mapping[row]
        s = self.checked[id(rec)]
        if item.checkState() == Qt.CheckState.Checked:
            s.add(i)
        else:
            s.discard(i)
        self._update_point_text(rec)
        self.b_from_checked.setText(f"依勾選產生組合（{len(s)} 筆）" if s else "依勾選產生組合")

    def _trace_changed(self, row: int) -> None:
        rec = self.current_record()
        if rec is None or not (0 <= row < len(self.mapping)):
            return
        i = self.mapping[row]
        self.selection[id(rec)] = i
        self._cur = (rec, i)
        t = self._trace(rec, i)
        if t is None:
            return
        z = t if np.iscomplexobj(t) else t.astype(complex)
        x = self._x(len(z))
        self._draw_display(rec, i, x, z)
        ph = np.degrees(np.unwrap(np.angle(z)))
        ph = ph - np.min(ph)
        self.curve_phase.setData(x, ph)
        sc = self._score(rec, i)
        if sc is not None:
            self.plot_phase.setTitle(f"Phase — Jump {sc.max_prominence:.1f}°，Slope {sc.max_slope:.1f}°")
        cls = iq_quadrant_classes(z, self.radius.value())["class"]
        self._iq = (z, cls)
        self._paint_iq()
        r = self.radius.value()
        if np.any(cls != "out"):
            self.plot_iq.setXRange(-r, r)
            self.plot_iq.setYRange(-r, r)
        else:                                  # 整條都在半徑外：看全部
            self.plot_iq.autoRange()
        self.b_star.setText("取消星號" if i in self.stars[id(rec)] else "⭐ 打星號（或雙擊清單）")
        self._update_star_button(rec)
        self._update_point_text(rec)

    def _paint_iq(self) -> None:
        """IQ 點的顏色：分類色相不變，在目前背景上太淡就調深 / 調亮（1.0.41：Solara 每個時段都看得清楚）。"""
        z, cls = getattr(self, "_iq", (None, None))
        if z is None:
            return
        from ..solara.colors import UI_MIN, readable

        bg = theme.c("plot_bg")
        brush = {}
        for k, (r, g, b, a) in IQ_BRUSH.items():
            col = QtGui.QColor(readable(f"#{r:02X}{g:02X}{b:02X}", [bg], UI_MIN if k != "out" else 1.5))
            col.setAlpha(a)
            brush[k] = pg.mkBrush(col)
        self.scatter.setData(x=z.real, y=z.imag, brush=[brush[c] for c in cls], pen=None)

    def _draw_display(self, rec, i: int, x: np.ndarray, z: np.ndarray) -> None:
        sc = self._score(rec, i)
        deep = f"，最深 {sc.min_mag:.2f} dB" if sc is not None else ""
        try:
            dx, dy, label = display_values(x, z, self.transform.currentData(), self.square.isChecked(),
                                           self.formula.formulas())
        except FormulaError as e:
            dx, dy, label = display_values(x, z, self.transform.currentData(), self.square.isChecked())
            label += f"（公式無法套用：{e}）"
        self.curve_mag.setData(dx, dy)
        self.plot_mag.setTitle(f"{label}{deep}")
        self.plot_phase.setXLink(self.plot_mag if not self.formula.formulas()[0] else None)

    def _display_changed(self) -> None:
        if self._cur is None:
            return
        rec, i = self._cur
        t = self._trace(rec, i)
        if t is None:
            return
        z = t if np.iscomplexobj(t) else t.astype(complex)
        self._draw_display(rec, i, self._x(len(z)), z)
        self.plot_mag.enableAutoRange()

    def _update_point_text(self, rec) -> None:
        row = self.records.index(rec)
        it = self.points.item(row)
        if it is not None:
            it.setText(self._point_text(rec))

    # ---- 動作 -------------------------------------------------------------------------
    def toggle_star(self) -> None:
        rec = self.current_record()
        row = self.traces.currentRow()
        if rec is None or not (0 <= row < len(self.mapping)):
            return
        i = self.mapping[row]
        s = self.stars[id(rec)]
        s.symmetric_difference_update({i})
        self.selection[id(rec)] = i
        self.refresh_traces()

    def use_last_everywhere(self) -> None:
        for rec in self.records:
            self.selection[id(rec)] = len(rec.shots) - 1
        self._fill_points()
        self.refresh_traces()

    def best_index(self, rec) -> int:
        stars = self.stars[id(rec)]
        scores = [(i, self._score(rec, i)) for i in range(len(rec.shots))]

        def key(t):
            i, sc = t
            return (i in stars, bool(sc and sc.all_pass), sc.n_pass if sc else 0, -(sc.min_mag if sc else 0.0), i)
        return max(scores, key=key)[0]

    def pick_best_everywhere(self) -> None:
        for rec in self.records:
            self.selection[id(rec)] = self.best_index(rec)
        self._fill_points()
        self.refresh_traces()

    # ---- 進階：多組合 -----------------------------------------------------------------
    def _build_combinations(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("多組合匯出：每一列 = 一個檔（只有保留多筆的點用的筆不同）")
        box.setObjectName("qcCombinations")
        lay = QtWidgets.QVBoxLayout(box)
        row = QtWidgets.QHBoxLayout()
        self.b_from_checked = QtWidgets.QPushButton("依勾選產生組合")
        self.b_from_checked.setToolTip("目前這個點勾了幾筆就新增幾個組合；其他點沿用最後一個組合（沒有就用目前的選擇）")
        self.b_from_checked.clicked.connect(self.add_from_checked)
        self.b_from_stars = QtWidgets.QPushButton("依星號產生組合")          # 1.0.41
        self.b_from_stars.setObjectName("qcFromStars")
        self.b_from_stars.setToolTip("目前這個點打了幾個 ⭐ 就新增幾個組合（每個組合用其中一筆）；"
                                     "其他點沿用最後一個組合（沒有就用目前的選擇）")
        self.b_from_stars.clicked.connect(self.add_from_stars)
        self.b_add = QtWidgets.QPushButton("＋ 新增組合（複製上一列）")
        self.b_add.clicked.connect(self.add_row)
        self.b_del = QtWidgets.QPushButton("刪除")
        self.b_del.clicked.connect(self.delete_row)
        self.b_up = QtWidgets.QPushButton("↑")
        self.b_up.clicked.connect(lambda: self.move_row(-1))
        self.b_down = QtWidgets.QPushButton("↓")
        self.b_down.clicked.connect(lambda: self.move_row(1))
        for w in (self.b_from_checked, self.b_from_stars, self.b_add, self.b_del, self.b_up, self.b_down):
            row.addWidget(w)
        row.addStretch()
        lay.addLayout(row)
        self.combo_table = QtWidgets.QTableWidget()
        self.combo_table.setObjectName("qcComboTable")
        self.combo_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.combo_table.setMinimumHeight(130)
        self.combo_table.itemChanged.connect(self._name_cell_changed)
        lay.addWidget(self.combo_table)
        nrow = QtWidgets.QHBoxLayout()
        nrow.addWidget(QtWidgets.QLabel("命名："))
        self.naming = QtWidgets.QComboBox()
        self.naming.setObjectName("qcNaming")
        for k, t in NAMING_MODES.items():
            self.naming.addItem(t, k)
        self.start = QtWidgets.QSpinBox()
        self.start.setRange(1, 99999)
        self.start.setPrefix("從 _")
        self.start.setSuffix(" 開始")
        self.template = QtWidgets.QLineEdit()
        self.template.setPlaceholderText("{name}_{n}")
        self.template.setToolTip("可用欄位：" + TEMPLATE_FIELDS)
        self.b_names = QtWidgets.QPushButton("預覽檔名")
        self.b_names.clicked.connect(self.preview_names)
        for w in (self.naming, self.start, self.template, self.b_names):
            nrow.addWidget(w)
        nrow.addStretch()
        lay.addLayout(nrow)
        self.names_label = QtWidgets.QLabel("")
        self.names_label.setObjectName("qcNames")
        self.names_label.setWordWrap(True)
        self.names_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.names_label)
        self.naming.currentIndexChanged.connect(self._naming_changed)
        self.start.valueChanged.connect(lambda v: setattr(self.plan, "start", int(v)))
        self.template.textChanged.connect(lambda t: setattr(self.plan, "template", t or "{name}_{n}"))
        return box

    def show_combinations(self) -> None:
        self.combo_window.show()
        self.combo_window.raise_()
        self.combo_window.activateWindow()

    def _advanced_toggled(self, on: bool) -> None:
        self.b_combos.setVisible(on)
        if on:
            self.show_combinations()
        else:
            self.combo_window.hide()
        self._fill_points()
        self.refresh_traces()
        self._fill_combinations()                     # 也會更新「完成 QC」按鈕上的組合數

    def _naming_changed(self, _i: int = 0) -> None:
        self.plan.mode = self.naming.currentData() or "sequential"
        self.start.setVisible(self.plan.mode == "start")
        self.template.setVisible(self.plan.mode == "template")
        self._fill_combinations()

    def _base_row(self) -> Dict[int, int]:
        if self.plan.rows:
            return dict(self.plan.rows[-1])
        return {rec.index: self.selection[id(rec)] for rec in self.records}

    def add_row(self) -> None:
        self.plan.rows.append(self._base_row())
        self.plan.names.append("")
        self._fill_combinations()

    def add_from_checked(self) -> None:
        rec = self.current_record()
        if rec is None:
            return
        picks = sorted(self.checked[id(rec)])
        if not picks:
            QtWidgets.QMessageBox.information(self, "多組合", "先在中間的清單勾選這個點要用的幾筆。")
            return
        self._add_picks(rec, picks)

    def add_from_stars(self) -> None:
        """1.0.41：跟「依勾選產生組合」一樣，只是用這個點打了 ⭐ 的那幾筆（使用者選 A：只看目前這個點）。"""
        rec = self.current_record()
        if rec is None:
            return
        picks = sorted(self.stars[id(rec)])
        if not picks:
            QtWidgets.QMessageBox.information(self, "多組合", "這個點還沒有打 ⭐ 的筆：先在中間的清單打星號（或雙擊）。")
            return
        self._add_picks(rec, picks)

    def _update_star_button(self, rec=None) -> None:
        if not hasattr(self, "b_from_stars"):
            return
        rec = rec if rec is not None else self.current_record()
        n = len(self.stars[id(rec)]) if rec is not None else 0
        self.b_from_stars.setText(f"依星號產生組合（{n} 筆）" if n else "依星號產生組合")

    def _add_picks(self, rec, picks) -> None:
        base = self._base_row()
        existing = {tuple(sorted(r.items())) for r in self.plan.rows}
        added = 0
        for i in picks:
            row = dict(base)
            row[rec.index] = i
            key = tuple(sorted(row.items()))
            if key in existing:
                continue
            existing.add(key)
            self.plan.rows.append(row)
            self.plan.names.append("")
            added += 1
        self._fill_combinations()
        self.names_label.setText(f"新增 {added} 個組合" + ("（其他已經在清單裡）" if added < len(picks) else ""))

    def delete_row(self) -> None:
        rows = sorted({i.row() for i in self.combo_table.selectedIndexes()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self.plan.rows):
                del self.plan.rows[r]
                if r < len(self.plan.names):
                    del self.plan.names[r]
        self._fill_combinations()

    def move_row(self, delta: int) -> None:
        r = self.combo_table.currentRow()
        t = r + delta
        if not (0 <= r < len(self.plan.rows) and 0 <= t < len(self.plan.rows)):
            return
        self.plan.rows[r], self.plan.rows[t] = self.plan.rows[t], self.plan.rows[r]
        while len(self.plan.names) < len(self.plan.rows):
            self.plan.names.append("")
        self.plan.names[r], self.plan.names[t] = self.plan.names[t], self.plan.names[r]
        self._fill_combinations()
        self.combo_table.selectRow(t)

    def _fill_combinations(self) -> None:
        t = self.combo_table
        t.blockSignals(True)
        custom = self.plan.mode == "custom"
        headers = [f"點{self.numbers[r.index]}" for r in self.records] + (["檔名"] if custom else [])
        t.clear()
        t.setColumnCount(len(headers))
        t.setHorizontalHeaderLabels(headers)
        for c, rec in enumerate(self.records):
            t.horizontalHeaderItem(c).setToolTip(point_label(self.ds, rec))
        t.setRowCount(len(self.plan.rows))
        dup = set(duplicate_rows(self.plan.rows))
        while len(self.plan.names) < len(self.plan.rows):
            self.plan.names.append("")
        for r, row in enumerate(self.plan.rows):
            t.setVerticalHeaderItem(r, QtWidgets.QTableWidgetItem(f"組合 {r + 1}"))
            for c, rec in enumerate(self.records):
                cb = QtWidgets.QComboBox()
                for i in range(len(rec.shots)):
                    cb.addItem(f"第 {i + 1} 筆" + (" ⭐" if i in self.stars[id(rec)] else ""), i)
                cb.setCurrentIndex(int(row.get(rec.index, self.selection[id(rec)])) % len(rec.shots))
                cb.currentIndexChanged.connect(lambda _k, rr=r, rc=rec, w=cb: self._cell_changed(rr, rc, w))
                if r in dup:
                    cb.setStyleSheet(DUP_STYLE)
                    cb.setToolTip("跟前面的組合完全一樣（不會重複匯出）")
                t.setCellWidget(r, c, cb)
            if custom:
                t.setItem(r, len(self.records), QtWidgets.QTableWidgetItem(self.plan.names[r]))
        t.resizeColumnsToContents()
        t.blockSignals(False)
        i = self.naming.findData(self.plan.mode)
        self.naming.blockSignals(True)
        self.naming.setCurrentIndex(max(i, 0))
        self.naming.blockSignals(False)
        self.start.blockSignals(True)
        self.start.setValue(int(self.plan.start or 1))
        self.start.blockSignals(False)
        self.template.blockSignals(True)
        self.template.setText(self.plan.template)
        self.template.blockSignals(False)
        self.start.setVisible(self.plan.mode == "start")
        self.template.setVisible(self.plan.mode == "template")
        for w in (self.naming, self.start, self.template):
            w.setEnabled(not self.split)
        if self.split:
            self.naming.setToolTip("這次量測有分檔：多出來的組合依分檔規則接續命名"
                                   "（p 編號接在最後一段後面；數值標籤加 _2、_3）")
        if dup:
            self.names_label.setText(f"⚠ 組合 {', '.join(str(d + 1) for d in sorted(dup))} 跟前面的組合重複，存檔時會略過")
        n_unique = len(self._unique_plan().rows)
        self.b_combos.setText(f"組合清單…（{n_unique}）" if n_unique else "組合清單…")
        self.b_done.setText(("💾 完成 QC：依組合存檔（%d 個）" % n_unique if n_unique
                             else "💾 完成 QC：用目前的選擇存檔") if self.final and self.adv.isChecked() else
                            ("💾 完成 QC：用目前的選擇存檔" if self.final else "💾 套用目前的選擇"))

    def _cell_changed(self, r: int, rec, w: QtWidgets.QComboBox) -> None:
        if 0 <= r < len(self.plan.rows):
            self.plan.rows[r][rec.index] = int(w.currentData())
            dup = set(duplicate_rows(self.plan.rows))
            if self.final:
                self.b_done.setText("💾 完成 QC：依組合存檔（%d 個）" % len(self._unique_plan().rows))
            for rr in range(self.combo_table.rowCount()):
                for c in range(len(self.records)):
                    cell = self.combo_table.cellWidget(rr, c)
                    if cell is not None:
                        cell.setStyleSheet(DUP_STYLE if rr in dup else "")

    def _name_cell_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self.plan.mode == "custom" and item.column() == len(self.records):
            while len(self.plan.names) <= item.row():
                self.plan.names.append("")
            self.plan.names[item.row()] = item.text()

    def _unique_plan(self) -> CombinationPlan:
        """去掉重複的列後要匯出的組合。"""
        plan = copy.deepcopy(self.plan)
        dup = set(duplicate_rows(plan.rows))
        plan.rows = [r for k, r in enumerate(plan.rows) if k not in dup]
        plan.names = [n for k, n in enumerate(plan.names) if k not in dup]
        return plan

    def preview_names(self) -> Optional[List[str]]:
        """排出每個組合的檔名；有問題 → 顯示並回傳 None。"""
        plan = self._unique_plan()
        if not plan.rows:
            self.names_label.setText("還沒有組合")
            return []
        if self.split:
            self.names_label.setText(f"{len(plan.rows)} 個組合；分檔：每一段只多存「跟第一個組合不同」的變化，"
                                     "命名接在分檔後面（p 編號接在最後；數值標籤加 _2、_3）")
            return []
        if self.name_planner is None:
            self.names_label.setText(f"{len(plan.rows)} 個組合（檔名在存檔時決定）")
            return []
        stems, problems = self.name_planner(plan)
        if problems:
            self.names_label.setText(f"<span style='color:{theme.ink('#e03131')}'>⚠ " + "<br>⚠ ".join(problems) + "</span>")
            return None
        self.names_label.setText("會存成：" + "、".join(stems))
        return stems

    # ---- 結束 -------------------------------------------------------------------------
    def apply(self) -> None:
        for rec in self.records:
            rec.select(self.selection[id(rec)])
            rec.notes["qc_star"] = sorted(self.stars[id(rec)])
        plan = self._unique_plan()
        self.ds.qc_combinations = plan if (self.adv.isChecked() and plan.rows) else None
        self._save_settings()

    def finish(self) -> None:
        if self.final and self.adv.isChecked() and self._unique_plan().rows:
            stems = self.preview_names()
            if stems is None:
                QtWidgets.QMessageBox.warning(self, "多組合匯出", "檔名有問題，請修改後再存檔（詳見組合清單下方）。")
                return
            n = len(self._unique_plan().rows)
            listing = "\n".join(f"・{s}" for s in stems) if stems else "（分檔：依分檔規則接續命名）"
            q = QtWidgets.QMessageBox.question(self, "多組合匯出", f"要存成 {n} 個組合：\n\n{listing}\n\n確定？")
            if q != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self.apply()
        self._emitted = True
        self.done.emit(self.ds)
        self.close()

    def closeEvent(self, ev) -> None:  # noqa: N802
        self.combo_window.close()
        self.formula.popup.hide()
        if not self._emitted:                # 直接關掉 = 用目前的選擇（與舊工具相同；量完的資料一定會存）
            self.apply()
            self._emitted = True
            self.done.emit(self.ds)
        super().closeEvent(ev)
