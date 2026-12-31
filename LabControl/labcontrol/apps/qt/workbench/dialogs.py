"""節點設定視窗（雙擊節點開啟），仿 Labber Measurement Editor 的 Step setup。

    edit_block(parent, doc, block) → 修改後的 Block 複本；取消回傳 None
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

import numpy as np
from PyQt6 import QtWidgets
from PyQt6.QtCore import Qt

from ....core import qa_range
from ....core.units import parse_quantity, split_unit
from ....scheme import Block
from ....scheme.catalog import MANUAL, REPEAT
from ....scheme.compile import default_axis_name, low_input
from ....settings import setting
from .. import input_range, theme
from .doc import WorkbenchDoc


def choose(parent: Optional[QtWidgets.QWidget], title: str, text: str, options: List[tuple]) -> str:
    """問一件事，按鈕直接寫會做什麼：options = [(key, 按鈕文字)]，另外一定有「取消」。→ key；取消是空字串。"""
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, title, text, parent=parent)
    buttons = {box.addButton(label, QtWidgets.QMessageBox.ButtonRole.AcceptRole): key for key, label in options}
    cancel = box.addButton("取消", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel if len(options) < 2 else next(iter(buttons)))
    box.setEscapeButton(cancel)
    box.exec()
    return buttons.get(box.clickedButton(), "")


def unit_choices(base: str, current: str) -> list:
    ch = list((setting("editor.units.choices", {}) or {}).get(base) or [])
    if current and current not in ch:
        ch.insert(0, current)
    return ch or [current or ""]


def decimals(unit: str) -> int:
    return int((setting("editor.units.decimals", {}) or {}).get(unit, 6))


def dspin(lo: float = -1e12, hi: float = 1e12, dec: int = 6, suffix: str = "") -> QtWidgets.QDoubleSpinBox:
    from ..digit_edit import DigitSpinBox

    w = DigitSpinBox()                       # 0.0.28：滾輪 / ↑↓ 動游標所在那一位（中心頻率等）
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setKeyboardTracking(False)
    if suffix:
        w.setSuffix(f" {suffix}")
    w.setMinimumWidth(130)
    return w


def ispin(lo: int = 0, hi: int = 10_000_000) -> QtWidgets.QSpinBox:
    w = QtWidgets.QSpinBox()
    w.setRange(lo, hi)
    w.setKeyboardTracking(False)
    w.setMinimumWidth(100)
    return w


def edit_block(parent: QtWidgets.QWidget, doc: WorkbenchDoc, b: Block) -> Optional[Block]:
    if b.kind == "set" and b.target == REPEAT:
        dlg: QtWidgets.QDialog = RepeatDialog(parent, b)
    elif b.kind == "set" and b.target == MANUAL:
        dlg = ManualDialog(parent, b)
    elif b.kind == "set":
        dlg = StepDialog(parent, doc, b)
    elif b.kind == "measure":
        dlg = MeasureDialog(parent, doc, b)
    elif b.kind == "wait":
        dlg = WaitDialog(parent, b)
    elif b.kind == "debg":
        doc.select(b.id)                     # 1.0.2：去背在「檔案設置」的「Data 方塊」分頁設定
        return None
    else:
        saves = getattr(doc.result, "saves", []) or []
        main = not saves or saves[0].id == b.id
        dlg = SaveDialog(parent, b, main)
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        return dlg.result_block()  # type: ignore[attr-defined]
    return None


# ---------------------------------------------------------------------------
class SaveDialog(QtWidgets.QDialog):
    """Data 節點：放的位置決定分檔；可以有多個 Data（各自的檔名 / 格式）。第一個 Data 的檔名在「檔案設置」。"""

    def __init__(self, parent, b: Block, main: bool) -> None:
        super().__init__(parent)
        from .files_panel import COLLISIONS

        self.b, self.main = copy.deepcopy(b), main
        self.setWindowTitle("Data 節點（主要）" if main else "Data 節點（額外輸出）")
        self.resize(520, 300)
        v = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel(
            "Data 節點決定「分檔」：接在某個迴圈的「每一點 ⟲」裡 → 那個迴圈每走一個值存一個檔；"
            "接在所有迴圈之後 → 整個量測一個檔。\n可以放多個 Data：例如外圈每個值一個檔，另外再存一個完整的檔。"
            + ("\n\n這是第一個（主要）Data：檔名、資料夾、格式、標籤在左下「檔案設置」。" if main else ""))
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        v.addWidget(note)
        form = QtWidgets.QFormLayout()
        self.file_name = QtWidgets.QLineEdit(b.file_name)
        self.file_name.setPlaceholderText("（方案名稱_2.nc）")
        from ....scheme.compile import norm_formats

        fmts = norm_formats(b.formats)
        self.f_nc = QtWidgets.QCheckBox("NetCDF（xarray .nc）")
        self.f_hdf5 = QtWidgets.QCheckBox("HDF5（原生）")
        self.f_nc.setChecked("netcdf" in fmts)
        self.f_hdf5.setChecked("hdf5" in fmts)
        fm = QtWidgets.QHBoxLayout()
        fm.addWidget(self.f_nc)
        fm.addWidget(self.f_hdf5)
        fm.addStretch(1)
        self.collision = QtWidgets.QComboBox()
        for k, label in COLLISIONS:
            self.collision.addItem(label, k)
        self.collision.setCurrentIndex(max(0, self.collision.findData(b.collision)))
        form.addRow("檔名", self.file_name)
        form.addRow("格式", fm)
        form.addRow("同名檔案", self.collision)
        box = QtWidgets.QWidget()
        box.setLayout(form)
        box.setEnabled(not main)
        v.addWidget(box)
        v.addStretch(1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def result_block(self) -> Block:
        b = self.b
        if not self.main:
            b.file_name = self.file_name.text().strip()
            b.formats = [k for k, cb in (("netcdf", self.f_nc), ("hdf5", self.f_hdf5)) if cb.isChecked()]
            b.collision = self.collision.currentData()
        return b


class StepDialog(QtWidgets.QDialog):
    """Labber 的 Step setup：單一值 / 範圍（起訖或中心寬度）、步進或點數、線性 / 對數、
    每步等待、來回掃、掃完後的動作，右側預覽所有 step 值。"""

    def __init__(self, parent, doc: WorkbenchDoc, b: Block) -> None:
        super().__init__(parent)
        self.doc, self.b = doc, copy.deepcopy(b)
        self.t = doc.catalog.target(b.target)
        self.setWindowTitle(f"Step 設定 — {self.t.label if self.t else b.target}")
        self.resize(820, 460)
        self._loading = True

        lay = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        lay.addLayout(left, 0)

        # 通道
        g0 = QtWidgets.QGroupBox("通道")
        f0 = QtWidgets.QFormLayout(g0)
        self.target = QtWidgets.QComboBox()
        for t in doc.catalog.targets:
            if t.ref not in (REPEAT, MANUAL):        # 這兩種有自己的設定視窗
                self.target.addItem(t.label, t.ref)
        self.target.setCurrentIndex(max(0, self.target.findData(b.target)))
        self.axis_name = QtWidgets.QLineEdit(b.axis_name)
        self.axis_name.setPlaceholderText(default_axis_name(self.t) if self.t else "")
        self.unit = QtWidgets.QComboBox()
        f0.addRow("參數", self.target)
        f0.addRow("資料軸名稱", self.axis_name)
        f0.addRow("單位", self.unit)
        left.addWidget(g0)

        # 值
        g1 = QtWidgets.QGroupBox("Step 值")
        v1 = QtWidgets.QVBoxLayout(g1)
        mode_row = QtWidgets.QHBoxLayout()
        self.r_single = QtWidgets.QRadioButton("單一值（固定，開始前設定一次）")
        self.r_range = QtWidgets.QRadioButton("範圍（掃描迴圈）")
        grp = QtWidgets.QButtonGroup(self)
        grp.addButton(self.r_single)
        grp.addButton(self.r_range)
        mode_row.addWidget(self.r_single)
        mode_row.addWidget(self.r_range)
        v1.addLayout(mode_row)
        self.single_box = QtWidgets.QWidget()
        fs = QtWidgets.QFormLayout(self.single_box)
        fs.setContentsMargins(0, 0, 0, 0)
        self.value = dspin()
        fs.addRow("值", self.value)
        v1.addWidget(self.single_box)

        self.range_box = QtWidgets.QWidget()
        fr = QtWidgets.QGridLayout(self.range_box)
        fr.setContentsMargins(0, 0, 0, 0)
        self.r_ss = QtWidgets.QRadioButton("起點 / 終點")
        self.r_cs = QtWidgets.QRadioButton("中心 / 寬度")
        g_rm = QtWidgets.QButtonGroup(self)
        g_rm.addButton(self.r_ss)
        g_rm.addButton(self.r_cs)
        self.lbl_a, self.lbl_b = QtWidgets.QLabel("起點"), QtWidgets.QLabel("終點")
        self.a, self.bb = dspin(), dspin()
        self.r_step = QtWidgets.QRadioButton("步進")
        self.r_pts = QtWidgets.QRadioButton("點數")
        g_sp = QtWidgets.QButtonGroup(self)
        g_sp.addButton(self.r_step)
        g_sp.addButton(self.r_pts)
        self.step = dspin(0, 1e12)
        self.points = ispin(1, 10_000_000)
        self.interp = QtWidgets.QComboBox()
        self.interp.addItem("線性", "linear")
        self.interp.addItem("對數", "log")
        fr.addWidget(self.r_ss, 0, 0)
        fr.addWidget(self.r_cs, 0, 1)
        fr.addWidget(self.lbl_a, 1, 0)
        fr.addWidget(self.a, 1, 1)
        fr.addWidget(self.lbl_b, 2, 0)
        fr.addWidget(self.bb, 2, 1)
        fr.addWidget(self.r_step, 3, 0)
        fr.addWidget(self.step, 3, 1)
        fr.addWidget(self.r_pts, 4, 0)
        fr.addWidget(self.points, 4, 1)
        fr.addWidget(QtWidgets.QLabel("間隔"), 5, 0)
        fr.addWidget(self.interp, 5, 1)
        v1.addWidget(self.range_box)
        left.addWidget(g1)

        # 進階
        g2 = QtWidgets.QGroupBox("進階（Labber Advanced）")
        f2 = QtWidgets.QFormLayout(g2)
        self.settle = dspin(0, 1e6, 3, "s")
        self.alternate = QtWidgets.QCheckBox("來回掃（外圈每走一步，這一軸反向；省去回起點的時間）")
        self.after = QtWidgets.QComboBox()
        self.after.addItem("回到第一點", "start")
        self.after.addItem("停在最後一點", "stay")
        self.after.addItem("到指定值", "value")
        self.after_value = dspin()
        after_row = QtWidgets.QHBoxLayout()
        after_row.addWidget(self.after)
        after_row.addWidget(self.after_value)
        self.interleave = QtWidgets.QCheckBox("電流異步（兩台交錯：每一點只有一台前進「步進」，平均走一半）")
        self.interleave.setToolTip("與舊 sweep_main 的 DC 異步量測相同：A 先 +步進 → 量測 → B +步進 → 量測 …\n"
                                   "只適用於兩台交錯的電磁鐵組；步進 = 每台每次前進的電流")
        f2.addRow("每一步後等待", self.settle)
        f2.addRow("", self.interleave)
        f2.addRow("", self.alternate)
        f2.addRow("掃完後", after_row)
        left.addWidget(g2)
        left.addStretch()

        # 預覽
        right = QtWidgets.QVBoxLayout()
        lay.addLayout(right, 1)
        import pyqtgraph as pg

        self.plot = pg.PlotWidget()
        self.plot.showGrid(True, True, 0.3)
        self.plot.setLabel("left", "Step #")
        self.curve = self.plot.plot(pen=None, symbol="o", symbolSize=5, symbolBrush=theme.c("curve"), symbolPen=None)
        theme.style_plot(self.plot, (self.curve, "curve"))
        right.addWidget(self.plot, 1)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        right.addWidget(self.info)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)

        self._load()
        for w in (self.r_single, self.r_range, self.r_ss, self.r_cs, self.r_step, self.r_pts, self.alternate,
                  self.interleave):
            w.toggled.connect(self._changed)
        for w in (self.value, self.a, self.bb, self.step, self.settle, self.after_value):
            w.valueChanged.connect(self._changed)
        self.points.valueChanged.connect(self._changed)
        self.interp.currentIndexChanged.connect(self._changed)
        self.after.currentIndexChanged.connect(self._changed)
        self.unit.currentTextChanged.connect(self._on_unit)
        self.target.currentIndexChanged.connect(self._on_target)
        self._loading = False
        self._changed()

    # ---- 載入 / 同步 --------------------------------------------------------
    def _set_unit_widgets(self) -> None:
        u = self.b.unit
        dec = decimals(u)
        for w in (self.value, self.a, self.bb, self.step, self.after_value):
            w.setDecimals(dec)
            w.setSuffix(f" {u}" if u else "")
        self.plot.setLabel("bottom", self.t.short if self.t else "", u)

    def _load(self) -> None:
        b, t = self.b, self.t
        base = split_unit(b.unit or (t.unit if t else ""))[0]
        self.unit.blockSignals(True)
        self.unit.clear()
        self.unit.addItems(unit_choices(base, b.unit or ""))
        self.unit.setCurrentText(b.unit)
        self.unit.blockSignals(False)
        self._set_unit_widgets()
        self.r_range.setChecked(b.is_loop)
        self.r_single.setChecked(not b.is_loop)
        self.value.setValue(b.value if b.value is not None else (b.start or 0.0))
        cs = b.range_mode == "centerspan"
        self.r_cs.setChecked(cs)
        self.r_ss.setChecked(not cs)
        start = b.start if b.start is not None else (b.value or 0.0)
        stop = b.stop if b.stop is not None else start
        if cs:
            self.a.setValue((start + stop) / 2)
            self.bb.setValue(abs(stop - start))
        else:
            self.a.setValue(start)
            self.bb.setValue(stop)
        self.r_pts.setChecked(bool(b.points))
        self.r_step.setChecked(not b.points)
        self.step.setValue(b.step or 1.0)
        self.points.setValue(b.points or b.sweep_values_count() or 11)
        self.interp.setCurrentIndex(1 if b.interp == "log" else 0)
        self.settle.setValue(b.settle or 0.0)
        self.alternate.setChecked(b.alternate)
        self.interleave.setChecked(bool(b.interleave))
        self.after.setCurrentIndex(max(0, self.after.findData(b.after)))
        self.after_value.setValue(b.after_value or 0.0)

    def _start_stop(self):
        if self.r_cs.isChecked():
            c, span = self.a.value(), self.bb.value()
            return c - span / 2, c + span / 2
        return self.a.value(), self.bb.value()

    def _on_unit(self, new: str) -> None:
        if self._loading or not new or new == self.b.unit:
            return
        bo, fo = split_unit(self.b.unit)
        bn, fn = split_unit(new)
        k = fo / fn if bo == bn and fn else 1.0
        self._loading = True
        for w in (self.value, self.a, self.bb, self.step, self.after_value):
            w.setValue(w.value() * k)
        self.b.unit = new
        self._set_unit_widgets()
        self._loading = False
        self._changed()

    def _on_target(self) -> None:
        ref = self.target.currentData()
        t = self.doc.catalog.target(ref)
        if t is None or ref == self.b.target:
            return
        self.b.target, self.t = ref, t
        if split_unit(self.b.unit)[0] != split_unit(t.unit)[0]:
            self.b.unit = t.unit
        self.axis_name.setPlaceholderText(default_axis_name(t))
        self._loading = True
        self._load()
        self._loading = False
        self._changed()

    def _values(self) -> Optional[np.ndarray]:
        from ....measure.sweep import Axis

        a, z = self._start_stop()
        d: Dict[str, Any] = {"target": "x", "unit": "", "start": a, "stop": z}
        if self.r_pts.isChecked():
            d["num"] = self.points.value()
            if self.interp.currentData() == "log":
                d["interp"] = "log"
        else:
            if self.step.value() == 0:
                return None
            d["step"] = self.step.value() / (2 if self._async() else 1)
        try:
            return Axis.from_config(d).values
        except Exception:  # noqa: BLE001
            return None

    def _async(self) -> bool:
        return bool(self.t and self.t.interleave and self.r_range.isChecked() and self.interleave.isChecked())

    def _changed(self) -> None:
        if self._loading:
            return
        rng = self.r_range.isChecked()
        can = bool(self.t and self.t.interleave)
        self.interleave.setVisible(can)
        self.interleave.setEnabled(rng)
        if self._async() and self.r_pts.isChecked():
            self.r_step.setChecked(True)          # 異步用步進（每台每次前進的電流）
        self.r_step.setText("每台步進" if self._async() else "步進")
        self.r_pts.setEnabled(not self._async())
        self.single_box.setVisible(not rng)
        self.range_box.setVisible(rng)
        cs = self.r_cs.isChecked()
        self.lbl_a.setText("中心" if cs else "起點")
        self.lbl_b.setText("寬度" if cs else "終點")
        self.step.setEnabled(self.r_step.isChecked())
        self.points.setEnabled(self.r_pts.isChecked())
        self.interp.setEnabled(self.r_pts.isChecked())
        self.after_value.setVisible(self.after.currentData() == "value")
        for w in (self.alternate, self.after, self.after_value):
            w.setEnabled(rng)
        vals = self._values() if rng else np.array([self.value.value()])
        msgs = []
        ok = True
        if vals is None or not len(vals):
            self.curve.setData([], [])
            msgs.append(theme.span("範圍無效（對數間隔需起訖同號且不為 0；步進不可為 0）", "err"))
            ok = False
        else:
            self.curve.setData(vals, np.arange(len(vals)))
            msgs.append(f"<b>{len(vals):,}</b> 點" + (f"：{vals[0]:.6g} → {vals[-1]:.6g} {self.b.unit}"
                                                      if len(vals) > 1 else ""))
            if self._async():
                msgs.append(f"電流異步：平均每點 {self.step.value() / 2:.6g} {self.b.unit}，"
                            f"兩台輪流各走 {self.step.value():.6g} {self.b.unit}")
            if self.t and self.t.limits:
                scale = split_unit(self.b.unit)[1] or 1.0
                lo, hi = self.t.limits[0] / scale, self.t.limits[1] / scale
                inside = vals.min() >= lo - 1e-12 and vals.max() <= hi + 1e-12
                msgs.append(("安全上下限" if inside else theme.span("超出安全上下限", "err"))
                            + f"：[{lo:.6g}, {hi:.6g}] {self.b.unit}")
            if self.t and self.t.ramp_rate and rng and len(vals) > 1:
                scale = split_unit(self.b.unit)[1] or 1.0
                msgs.append(f"斜坡速率 {self.t.ramp_rate / scale:.6g} {self.b.unit}/s"
                            + (f"，單次跳動上限 {self.t.max_jump / scale:.6g} {self.b.unit}" if self.t.max_jump else ""))
        self.info.setText("<br>".join(msgs))
        self._ok = ok

    def _accept(self) -> None:
        if self.r_range.isChecked() and not getattr(self, "_ok", True):
            return
        self.accept()

    def result_block(self) -> Block:
        b = self.b
        b.axis_name = self.axis_name.text().strip()
        b.settle = self.settle.value()
        if self.r_range.isChecked():
            b.mode = "sweep"
            b.start, b.stop = (round(v, 12) for v in self._start_stop())
            b.range_mode = "centerspan" if self.r_cs.isChecked() else "startstop"
            if self.r_pts.isChecked():
                b.points, b.step = self.points.value(), None
                b.interp = self.interp.currentData()
            else:
                b.points, b.step, b.interp = None, self.step.value(), "linear"
            b.alternate = self.alternate.isChecked()
            b.interleave = self._async()
            b.after = self.after.currentData()
            b.after_value = self.after_value.value() if b.after == "value" else None
        else:
            b.mode = "fixed"
            b.value = self.value.value()
            b.interleave = False
        return b


# ---------------------------------------------------------------------------
def _discard_layout_item(item) -> None:
    """表單列拿出來的元件 / 子版面：藏起來、稍後刪掉（不能立刻刪：可能正在發訊號）。"""
    if item is None:
        return
    w = item.widget()
    if w is not None:
        w.hide()
        w.deleteLater()
        return
    lay = item.layout()
    if lay is not None:
        while lay.count():
            _discard_layout_item(lay.takeAt(0))
        lay.deleteLater()


class MeasureDialog(QtWidgets.QDialog):
    """量測節點（Labber 的 Log channels + 儀器設定）。

    0.0.30：
      * VNA 的頻率可以用「起始 / 終止」或「中心 / 頻寬（span）」設定（切換時自動換算）；
      * 「⤓ 套用儀器目前值」：讀這台儀器現在的設定（例如在即時數據調好的頻率、功率）填進來。
    """

    FREQ_MODES = (("startstop", "起始 / 終止"), ("center", "中心 / 頻寬（span）"))
    CENTER_UNITS = (("center_freq", "中心頻率", "GHz"), ("span", "頻寬（span）", "MHz"))

    def __init__(self, parent, doc: WorkbenchDoc, b: Block) -> None:
        super().__init__(parent)
        self.doc, self.b = doc, copy.deepcopy(b)
        self.setWindowTitle("量測設定")
        self.resize(480, 560)
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.inst = QtWidgets.QComboBox()
        have = doc.measurers()                       # 頻域只列 VNA、時域只列 SHFQC+；方塊原本的儀器一定列出
        cur = doc.catalog.measurer(b.instrument)
        for m in have + ([cur] if cur is not None and cur not in have else []):
            self.inst.addItem(f"{m.head} · {m.label}", m.ref)
        self.inst.setCurrentIndex(max(0, self.inst.findData(b.instrument)))
        form.addRow("儀器", self.inst)
        self.traces = QtWidgets.QListWidget()
        self.traces.setObjectName("measureTraces")
        # 1.0.28：4 port VNA 有 16 個 S 參數 → 橫向排、自動換行，一眼看完
        self.traces.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.traces.setWrapping(True)
        self.traces.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.traces.setUniformItemSizes(True)
        self.traces.setSpacing(2)
        self.traces.setMaximumHeight(150)
        form.addRow("量測通道（Log channels）", self.traces)
        add_row = QtWidgets.QHBoxLayout()
        self.extra_trace = QtWidgets.QLineEdit()
        self.extra_trace.setObjectName("extraTrace")
        self.extra_trace.setPlaceholderText("清單沒有的 S 參數，例如 S34、S13")
        self.extra_trace.returnPressed.connect(self.add_extra_trace)
        self.b_extra = QtWidgets.QPushButton("＋ 加入")
        self.b_extra.clicked.connect(self.add_extra_trace)
        add_row.addWidget(self.extra_trace, 1)
        add_row.addWidget(self.b_extra)
        self.extra_row = QtWidgets.QWidget()
        self.extra_row.setLayout(add_row)
        add_row.setContentsMargins(0, 0, 0, 0)
        form.addRow("", self.extra_row)
        self.trace_note = QtWidgets.QLabel("")
        self.trace_note.setProperty("role", "muted")
        self.trace_note.setWordWrap(True)
        form.addRow("", self.trace_note)
        lay.addLayout(form)
        cur_row = QtWidgets.QHBoxLayout()
        self.b_current = QtWidgets.QPushButton("⤓ 套用儀器目前值")
        self.b_current.setObjectName("applyCurrent")
        self.b_current.setToolTip("讀取這台儀器現在的設定（頻率、點數、IF 頻寬、功率…，例如在即時數據調好的值）填進下面的欄位")
        self.b_current.clicked.connect(self.apply_current)
        self.cur_note = QtWidgets.QLabel("")
        self.cur_note.setProperty("role", "muted")
        self.cur_note.setWordWrap(True)
        cur_row.addWidget(self.b_current)
        cur_row.addWidget(self.cur_note, 1)
        lay.addLayout(cur_row)
        self.box = QtWidgets.QGroupBox("儀器設定（開始量測時寫入儀器；會存進資料檔）")
        self.sform = QtWidgets.QFormLayout(self.box)
        lay.addWidget(self.box, 1)
        self.est = QtWidgets.QLabel()
        self.est.setStyleSheet("color:palette(text)")
        lay.addWidget(self.est)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.inst.currentIndexChanged.connect(self._on_inst)
        self.traces.itemChanged.connect(lambda _it: self._traces_changed())
        self._fields: Dict[str, Any] = {}
        self._loading = False
        self.freq_mode: Optional[QtWidgets.QComboBox] = None
        st = self.b.settings or {}
        self._mode = "center" if (("center_freq" in st or "span" in st)
                                  and not ("start_freq" in st or "stop_freq" in st)) else "startstop"
        self._build()

    # ---- 欄位 -------------------------------------------------------------------------
    def _add_trace_item(self, tr: str, checked: bool) -> None:
        m = self.doc.catalog.measurer(self.b.instrument)
        note = m.trace_labels.get(tr) if m else ""           # SHFQC：S21（掃頻）、WAVE（時域波形）
        it = QtWidgets.QListWidgetItem(f"{tr}（{note}）" if note else tr)
        it.setData(Qt.ItemDataRole.UserRole, tr)
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.traces.addItem(it)

    def checked_traces(self) -> List[str]:
        """勾選的通道名稱。"""
        items = [self.traces.item(i) for i in range(self.traces.count())]
        return [it.data(Qt.ItemDataRole.UserRole) for it in items if it.checkState() == Qt.CheckState.Checked]

    def _traces_changed(self) -> None:
        """勾選變了：欄位換成這幾個通道用得到的（S21：span、點數…；時域波形：脈衝長度…），填過的值留著。"""
        m = self.doc.catalog.measurer(self.b.instrument)
        if self._loading or m is None or not any(f.traces for f in m.fields):
            return
        self.b.settings = self._collect()
        self.b.traces = self.checked_traces()
        self._build_fields()

    @staticmethod
    def _vna_ports(m) -> int:
        """量測清單是完整的 n×n S 參數（n ≥ 3）→ n；否則 0（不知道：只有預設的 S21/S11/S12/S22 時無法判斷）。"""
        from ....core import sparams as sp

        names = {x.upper() for x in (m.traces if m else [])}
        n = sp.ports_from_params(names)
        return n if n > 2 and set(sp.sparam_names(n)) <= names else 0

    def add_extra_trace(self) -> None:
        """1.0.28：輸入清單沒有的 S 參數（S34、S13…）加入並勾選。"""
        from ....core import sparams as sp

        txt = self.extra_trace.text().strip().upper()
        if not txt:
            return
        pp = sp.ports_of(txt)
        m = self.doc.catalog.measurer(self.b.instrument)
        n = self._vna_ports(m)
        if not pp or min(pp) < 1:
            self.trace_note.setText(f"「{txt}」不是 S 參數：請輸入像 S34、S13 這樣的名稱")
            return
        if n and max(pp) > n:
            self.trace_note.setText(f"{txt} 超出這台 VNA 的 {n} 個 port")
            return
        for i in range(self.traces.count()):
            it = self.traces.item(i)
            if it.data(Qt.ItemDataRole.UserRole).upper() == txt:
                it.setCheckState(Qt.CheckState.Checked)
                break
        else:
            self._add_trace_item(txt, True)
        self.extra_trace.clear()
        self.trace_note.setText(f"已加入 {txt}")

    def _has_freq(self) -> bool:
        m = self.doc.catalog.measurer(self.b.instrument)
        keys = {f.key for f in (m.fields if m else [])}
        return {"start_freq", "stop_freq"} <= keys

    def _on_inst(self) -> None:
        ref = self.inst.currentData()
        if ref != self.b.instrument:
            m = self.doc.catalog.measurer(ref)
            self.b.instrument = ref
            self.b.traces = [m.traces[0]] if m and m.traces else []
            self.b.settings = m.defaults_for(self.b.traces) if m else {}
            self._mode = "startstop"
            self._build()

    def _build(self) -> None:
        b = self.b
        m = self.doc.catalog.measurer(b.instrument)
        self._loading = True
        self.traces.clear()
        listed = list(m.traces if m else [])
        listed += [t for t in b.traces if t not in listed]     # 方案裡有、清單沒列的（例如 S34）也顯示
        for tr in listed:
            self._add_trace_item(tr, tr in b.traces)
        self._loading = False
        is_vna = bool(m and m.kind == "vna")
        self.extra_row.setVisible(is_vna)
        n = self._vna_ports(m)
        self.trace_note.setVisible(is_vna)
        self.trace_note.setText(f"{n} port VNA：可量 S11…S{n}{n}（Sij：i = 接收 port，j = 激發 port）" if n else
                                "還不知道 VNA 的 port 數（連線一次就會記住）；其他 S 參數可以在上面輸入加入")
        self._build_fields()

    def _build_fields(self) -> None:
        b = self.b
        m = self.doc.catalog.measurer(b.instrument)
        # 1.0.36：不用 removeRow（會立刻刪掉元件）。換「頻率設定」時這裡是在下拉選單自己的訊號裡執行，
        # 立刻刪掉正在發訊號的下拉選單 = 用到已釋放的記憶體 → 閃退。改成先拿出來、藏起來，等這個事件結束再刪。
        while self.sform.rowCount():
            row = self.sform.takeRow(0)
            for item in (row.labelItem, row.fieldItem):
                _discard_layout_item(item)
        self._fields = {}
        self.freq_mode = None
        fields = [f for f in (m.fields if m else []) if m.uses(f.key, b.traces)]
        if self._has_freq():
            self.freq_mode = QtWidgets.QComboBox()
            self.freq_mode.setObjectName("freqMode")
            for k, label in self.FREQ_MODES:
                self.freq_mode.addItem(label, k)
            self.freq_mode.setCurrentIndex(max(0, self.freq_mode.findData(self._mode)))
            self.freq_mode.currentIndexChanged.connect(self._mode_changed)
            self.sform.addRow("頻率設定", self.freq_mode)
            if self._mode == "center":
                for key, label, unit in self.CENTER_UNITS:
                    w = dspin(0, 1e12, decimals(unit), unit)
                    raw = (b.settings or {}).get(key)
                    try:
                        w.setValue(parse_quantity(raw, unit) / split_unit(unit)[1] if raw is not None else 0.0)
                    except Exception:  # noqa: BLE001
                        w.setValue(0.0)
                    self._fields[key] = (_Field(key, label, unit), w)
                    self.sform.addRow(label, w)
                fields = [f for f in fields if f.key not in ("start_freq", "stop_freq")]
        is_vna = self._has_freq()
        for f in fields:
            raw = (b.settings or {}).get(f.key)
            if raw is None and f.traces:                   # 剛勾選的通道：先填預設值
                raw = m.defaults.get(f.key)
            if f.key == "averages" and is_vna:             # 1.0.12：平均 = 勾選 ＋ 次數（關閉時次數保留）
                from ..live.vna_panel import DEFAULT_AVG, AvgEdit, _UIState

                mem = (_UIState().load().get("avg_count") or {}).get(b.instrument or "", DEFAULT_AVG)
                w = AvgEdit(mem)
                w.setObjectName("measureAvg")
                try:
                    w.set_value(int(float(str(raw).split()[0])) if raw is not None else 0, mem)
                except (TypeError, ValueError):
                    w.set_value(0, mem)
            elif f.kind == "bool":
                w = QtWidgets.QCheckBox()
                w.setChecked(str(raw).strip().upper() in ("1", "ON", "TRUE", "YES") if raw is not None else False)
            elif f.kind == "enum" and f.choices:
                w = QtWidgets.QComboBox()
                w.addItems([str(c) for c in f.choices])
                w.setCurrentText(str(raw) if raw is not None else "")
            elif f.key == "waveform":
                from ..live.wave_editor import WaveField

                w = WaveField(str(raw or ""), self._pulse_seconds)
                w.setObjectName("measureWaveform")
            elif f.kind == "str":
                w = QtWidgets.QLineEdit("" if raw is None else str(raw))
            elif f.kind == "int" or not f.unit:
                w = ispin(-10_000_000, 10_000_000)
                try:
                    w.setValue(int(float(raw)) if raw is not None else 0)
                except (TypeError, ValueError):
                    w.setValue(0)
            else:
                w = dspin(-1e12, 1e12, decimals(f.unit), f.unit)
                try:
                    w.setValue(parse_quantity(raw, f.unit) / split_unit(f.unit)[1] if raw is not None else 0.0)
                except Exception:  # noqa: BLE001
                    w.setValue(0.0)
            self._fields[f.key] = (f, w)
            self.sform.addRow(f.label, w)
        if "waveform" in self._fields and "pulse_length" in self._fields:
            wave = self._fields["waveform"][1]
            wave.refresh()
            self._fields["pulse_length"][1].valueChanged.connect(lambda _v: wave.refresh())
        if {"power", "input_range"} <= set(self._fields):
            self._link_input(self._fields["power"][1], self._fields["input_range"][1])

    def _link_input(self, power: QtWidgets.QDoubleSpinBox, rng: QtWidgets.QDoubleSpinBox) -> None:
        """SHFQC：輸入範圍跟輸出功率一樣時，改功率就跟著改；自己設成不一樣的就不動。"""
        same = [qa_range.paired(power.value(), rng.value())]

        def follow(v: float) -> None:
            if same[0]:
                rng.setValue(qa_range.match(v))

        def note(v: float) -> None:
            same[0] = qa_range.paired(power.value(), v)
        power.valueChanged.connect(follow)
        rng.valueChanged.connect(note)

    def accept(self) -> None:
        low = self._low_input()
        if low is not None:
            what = input_range.ask(self, [low])
            if not what:
                return
            if what == input_range.MATCH:
                self._fields["input_range"][1].setValue(qa_range.match(low.power))
        super().accept()

    def _low_input(self):
        """按確定時：輸入範圍比輸出功率低（功率有掃描就看最大值）。"""
        if "input_range" not in self._fields:
            return None
        b = copy.deepcopy(self.b)
        b.traces, b.settings = self.checked_traces(), self._collect()
        return low_input(self.doc.catalog.measurer(b.instrument), b, self.doc.result.loops)

    def _pulse_seconds(self) -> float:
        f, w = self._fields.get("pulse_length", (None, None))
        return max(w.value() * split_unit(f.unit)[1], 1e-9) if w is not None else 2e-6

    def _collect(self) -> Dict[str, Any]:
        s = dict(self.b.settings or {})
        from ..live.vna_panel import AvgEdit

        for key, (f, w) in self._fields.items():
            if isinstance(w, AvgEdit):
                s[key] = int(w.value())
                self._remember_avg(w)
            elif isinstance(w, QtWidgets.QCheckBox):
                s[key] = w.isChecked()
            elif isinstance(w, QtWidgets.QComboBox):
                s[key] = w.currentText()
            elif isinstance(w, QtWidgets.QLineEdit) or key == "waveform":
                s[key] = w.text()
            elif isinstance(w, QtWidgets.QSpinBox):
                s[key] = int(w.value())
            else:
                s[key] = f"{w.value():.9g} {f.unit}"
        if self.freq_mode is not None:                 # 只留一種頻率設定（儀器先設起訖再設中心，會互相蓋掉）
            drop = ("start_freq", "stop_freq") if self._mode == "center" else ("center_freq", "span")
            for k in drop:
                s.pop(k, None)
        return s

    def _mode_changed(self, _i: int) -> None:
        new = self.freq_mode.currentData()
        if new == self._mode:
            return
        s = self._collect()
        try:
            if new == "center":
                a, b = parse_quantity(s.get("start_freq"), "Hz"), parse_quantity(s.get("stop_freq"), "Hz")
                s["center_freq"] = f"{(a + b) / 2 / 1e9:.9g} GHz"
                s["span"] = f"{abs(b - a) / 1e6:.9g} MHz"
            else:
                c, w = parse_quantity(s.get("center_freq"), "Hz"), parse_quantity(s.get("span"), "Hz")
                s["start_freq"] = f"{(c - w / 2) / 1e9:.9g} GHz"
                s["stop_freq"] = f"{(c + w / 2) / 1e9:.9g} GHz"
        except Exception:  # noqa: BLE001
            pass
        self.b.settings = s
        self._mode = new
        self._build()

    def _remember_avg(self, w) -> None:
        """平均次數記在這台電腦（跟即時數據共用），關掉平均再打開時沿用。"""
        from ..live.vna_panel import _UIState

        ui = _UIState()
        mem = dict(ui.load().get("avg_count") or {})
        if mem.get(self.b.instrument or "") != w.remembered():
            mem[self.b.instrument or ""] = w.remembered()
            ui.save(avg_count=mem)

    # ---- 套用儀器目前值 ------------------------------------------------------------------
    def _backend(self):
        w = self.parent()
        win = w.window() if isinstance(w, QtWidgets.QWidget) else None
        live = getattr(win, "live", None)
        return getattr(live, "backend", None)

    def apply_current(self) -> None:
        be, inst = self._backend(), self.b.instrument
        if be is None or not inst:
            self.cur_note.setText("沒有可以讀取的儀器（先在即時數據連線）")
            return
        keys = list(self._fields)
        refs = [f"{inst}.{k}" for k in keys]
        self.b_current.setEnabled(False)
        self.cur_note.setText("讀取中…")

        def ok(vals):
            self.b_current.setEnabled(True)
            done, errs = self.fill_values({k: vals.get(f"{inst}.{k}", (None, "")) for k in keys})
            self.cur_note.setText(f"✔ 已填入 {done} 項目前值" + (f"；讀不到：{'、'.join(errs)}" if errs else ""))

        def fail(m):
            self.b_current.setEnabled(True)
            self.cur_note.setText(f"❌ 讀取失敗：{m}")
        from ..worker import run_bg

        run_bg(lambda: be.get(refs, connect=True), ok, fail)

    def fill_values(self, vals: Dict[str, Any]) -> tuple:
        """{key: (SI 值, 錯誤)} → 填進欄位；回傳 (填了幾項, 讀不到的欄位名稱)。"""
        done, errs = 0, []
        for key, (v, err) in vals.items():
            if key not in self._fields:
                continue
            f, w = self._fields[key]
            if err or v is None:
                errs.append(f.label)
                continue
            try:
                from ..live.vna_panel import AvgEdit

                if isinstance(w, AvgEdit):
                    w.set_value(int(round(float(v))))
                elif isinstance(w, QtWidgets.QCheckBox):
                    w.setChecked(bool(v) if not isinstance(v, str) else v.strip().upper() in ("1", "ON", "TRUE"))
                elif isinstance(w, QtWidgets.QComboBox):
                    w.setCurrentText(str(v))
                elif isinstance(w, QtWidgets.QLineEdit):
                    w.setText(str(v))
                elif isinstance(w, QtWidgets.QSpinBox):
                    w.setValue(int(round(float(v))))
                else:
                    w.setValue(float(v) / split_unit(f.unit)[1])
                done += 1
            except Exception:  # noqa: BLE001
                errs.append(f.label)
        return done, errs

    def result_block(self) -> Block:
        b = self.b
        b.traces = self.checked_traces()
        m = self.doc.catalog.measurer(b.instrument)
        b.settings = {k: v for k, v in self._collect().items() if m is None or m.uses(k, b.traces)}
        return b


class _Field:
    """中心頻率 / span 用的欄位描述（它們不是 measure_setting，型別比照 MeasureField）。"""

    def __init__(self, key: str, label: str, unit: str) -> None:
        self.key, self.label, self.unit, self.kind, self.choices = key, label, unit, "float", None


class RepeatDialog(QtWidgets.QDialog):
    """1.0.31：重複 N 次——括號裡的方塊照樣再做 N 次（不設定任何儀器）；資料多一個「重複」軸（第 1…N 次）。"""

    def __init__(self, parent, b: Block) -> None:
        super().__init__(parent)
        from ....scheme.compile import repeat_count

        self.b = copy.deepcopy(b)
        self.setWindowTitle("重複 N 次")
        lay = QtWidgets.QFormLayout(self)
        self.count = ispin(1, 1_000_000)
        self.count.setObjectName("repeatCount")
        self.count.setValue(max(1, repeat_count(b)))
        self.count.setSuffix(" 次")
        lay.addRow("重複次數", self.count)
        self.settle = dspin(0, 1e6, 3, "s")
        self.settle.setValue(float(b.settle or 0.0))
        lay.addRow("每次之間等待", self.settle)
        self.name = QtWidgets.QLineEdit(b.axis_name)
        self.name.setPlaceholderText("Repeat")
        lay.addRow("資料軸名稱", self.name)
        lay.addRow(QtWidgets.QLabel("括號包住的方塊（量測、內層迴圈…）會照樣再做 N 次，不設定任何儀器；\n"
                                    "存檔多一個「Repeat」軸（第 1…N 次），可以看重現性或做平均。"))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def result_block(self) -> Block:
        n = int(self.count.value())
        self.b.mode = "sweep"
        self.b.points, self.b.start, self.b.stop, self.b.step, self.b.unit = n, 1.0, float(n), None, ""
        self.b.settle = float(self.settle.value())
        self.b.axis_name = self.name.text().strip()
        return self.b


#: 手動參數常用的名稱（可以自己打）與單位
MANUAL_NAMES = ("YIG 高度", "相位", "角度", "間距", "位置")
MANUAL_UNITS = ("", "mm", "µm", "deg", "圈")


def number_text(v: Any) -> str:
    return "" if v is None else f"{float(v):.9g}"


def read_number(text: str) -> Optional[float]:
    try:
        v = float(text.strip())
    except ValueError:
        return None
    return v if np.isfinite(v) else None


class ManualDialog(QtWidgets.QDialog):
    """1.0.45：人工步驟——儀器調不到的東西（YIG 高度、相移器、換樣品），量到那裡停下來等人。

    停一次：迴圈每走到這裡停一次；手動掃描：自己是一個迴圈，每個值停下來等人調到那裡。
    停下來時量測監控會跳出提示，邊調邊看得到曲線；實際調到多少填進去，跟數據一起存。"""

    def __init__(self, parent, b: Block) -> None:
        super().__init__(parent)
        self.b = copy.deepcopy(b)
        self.setWindowTitle("人工步驟")
        self.setMinimumWidth(430)
        lay = QtWidgets.QVBoxLayout(self)
        self.r_once = QtWidgets.QRadioButton("停下來等人（每走到這裡停一次）")
        self.r_loop = QtWidgets.QRadioButton("手動掃描（一個一個值調，每個值停一次）")
        self.r_loop.setObjectName("manualLoop")
        for w in (self.r_once, self.r_loop):
            lay.addWidget(w)
        self.form = form = QtWidgets.QFormLayout()
        self.name = QtWidgets.QComboBox()
        self.name.setObjectName("manualName")
        self.name.setEditable(True)
        self.name.addItems(MANUAL_NAMES)
        self.name.setCurrentText(b.axis_name)
        self.unit = QtWidgets.QComboBox()
        self.unit.setEditable(True)
        self.unit.addItems(MANUAL_UNITS)
        self.unit.setCurrentText(b.unit)
        self.value = QtWidgets.QLineEdit(number_text(b.value))
        self.value.setPlaceholderText("可以空白，停下來再填")
        self.start = QtWidgets.QLineEdit(number_text(b.start))
        self.stop = QtWidgets.QLineEdit(number_text(b.stop))
        for w, key in ((self.value, "manualValue"), (self.start, "manualStart"), (self.stop, "manualStop")):
            w.setObjectName(key)
        self.points = ispin(1, 100_000)
        self.points.setValue(b.sweep_values_count() or 5)
        self.prompt = QtWidgets.QLineEdit(b.prompt)
        self.prompt.setObjectName("manualPrompt")
        self.prompt.setPlaceholderText("例如：轉千分尺，調好後手離開桌面")
        self.settle = dspin(0, 1e6, 3, "s")
        self.settle.setValue(float(b.settle or 0.0))
        form.addRow("調什麼", self.name)
        form.addRow("單位", self.unit)
        form.addRow("建議值", self.value)
        form.addRow("起點", self.start)
        form.addRow("終點", self.stop)
        form.addRow("幾個值", self.points)
        form.addRow("提示文字", self.prompt)
        form.addRow("調好後再等", self.settle)
        lay.addLayout(form)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        self.info.setProperty("role", "muted")
        lay.addWidget(self.info)
        self.bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        lay.addWidget(self.bb)
        (self.r_loop if b.is_loop else self.r_once).setChecked(True)
        self.r_loop.toggled.connect(self._changed)
        self.name.currentTextChanged.connect(self._changed)
        self.unit.currentTextChanged.connect(self._changed)
        for w in (self.value, self.start, self.stop):
            w.textChanged.connect(self._changed)
        self.points.valueChanged.connect(self._changed)
        self._changed()

    def _changed(self, *_a) -> None:
        loop = self.r_loop.isChecked()
        for w in (self.start, self.stop, self.points):
            self.form.setRowVisible(w, loop)
        self.form.setRowVisible(self.value, not loop)
        name, unit = self.name.currentText().strip(), self.unit.currentText().strip()
        bad = ""
        if loop:
            a, z, n = read_number(self.start.text()), read_number(self.stop.text()), self.points.value()
            if not name:
                bad = "請填要調什麼（資料軸的名稱）"
            elif a is None or z is None:
                bad = "起點和終點請填數字"
            else:
                vals = np.linspace(a, z, n)
                shown = "、".join(f"{v:.6g}" for v in (vals if n <= 6 else vals[:3])) + \
                    (f"…{vals[-1]:.6g}" if n > 6 else "")
                text = (f"{name}：{shown} {unit}，共停 {n} 次。停下來時可以改填實際調到的值，檔案裡的軸就是實際值。"
                        "放在最外圈最省事。")
        elif self.value.text().strip() and read_number(self.value.text()) is None:
            bad = "建議值請填數字，或留空白"
        elif name:
            text = f"停下來時填 {name} 實際調到多少，跟數據一起存。"
        else:
            text = "只停下來等人，不記錄數值。要記錄的話填「調什麼」。"
        self.info.setText(theme.span(bad, "err") if bad else text)
        self.bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(not bad)

    def result_block(self) -> Block:
        b = self.b
        b.axis_name, b.unit = self.name.currentText().strip(), self.unit.currentText().strip()
        b.prompt, b.settle = self.prompt.text().strip(), float(self.settle.value())
        if self.r_loop.isChecked():
            b.mode, b.value = "sweep", None
            b.start, b.stop = read_number(self.start.text()), read_number(self.stop.text())
            b.points, b.step, b.interp = self.points.value(), None, "linear"
        else:
            b.mode, b.value = "fixed", read_number(self.value.text())
        return b


class WaitDialog(QtWidgets.QDialog):
    def __init__(self, parent, b: Block) -> None:
        super().__init__(parent)
        self.b = copy.deepcopy(b)
        self.setWindowTitle("等待")
        lay = QtWidgets.QFormLayout(self)
        self.sec = dspin(0, 1e6, 3, "s")
        self.sec.setValue(b.seconds or 0.0)
        lay.addRow("等待時間", self.sec)
        lay.addRow(QtWidgets.QLabel("在迴圈內：每一點都等待；在最外層：開始量測前等待一次。"))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def result_block(self) -> Block:
        self.b.seconds = self.sec.value()
        return self.b
