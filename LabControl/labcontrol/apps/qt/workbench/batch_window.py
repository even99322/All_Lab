"""整批分析視窗：選一個量測檔，每一點各擬合一次，畫出結果隨掃描軸的變化（計算在 analysis/batch.py）。

左邊選檔案、通道、方法與範圍 → 「開始分析」。右上是結果（點一下某一點），右下是那一點量到的與擬合的曲線。
「P^n 擬合」「功率造成的變化」「跟另一個檔比」用目前選的橫軸與條件。只讀檔案，不改檔案、不碰儀器。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt

from ....analysis import batch
from ....analysis.leak import LeakCal
from ....core.errors import LabControlError
from ....core.units import parse_quantity
from ....data.dataset import Dataset
from ....data.readers.readers import open_dataset
from ....paths import lab_path
from .. import theme
from ..worker import run_bg

#: 方法 → 可以看的圖：(名稱, 欄位)。兩個欄位畫在同一張（同單位）
VIEWS: Dict[str, Tuple[Tuple[str, Tuple[str, ...]], ...]] = {
    "decay": (("分裂", ("split",)), ("τ（振幅）", ("tau", "tau2")), ("κ/2π", ("kappa",)), ("共振 − 載波", ("delta", "delta2"))),
    "pulse": (("零點相距", ("gap",)), ("零點位置（相對載波）", ("z1_re", "z2_re")), ("零點虛部", ("z1_im", "z2_im")), ("載波上的 |S|", ("s0",))),
    "zeros": (("零點相距", ("gap",)), ("零點位置", ("z1_re", "z2_re")), ("零點虛部", ("z1_im", "z2_im")), ("極點相距", ("pole_gap",)),
              ("極點位置", ("p1_re", "p2_re")), ("極點虛部", ("p1_im", "p2_im")), ("谷底頻率", ("dip_f",)), ("谷底 |S21|", ("dip_db",))),
    "four": (("同調輸入最多吸收", ("absorb",)), ("吸收最多的頻率", ("best_f",)), ("只從一邊輸入的吸收", ("one_a", "one_b")),
             ("輸入功率比", ("ratio",)), ("輸入相位差", ("phase",)), ("det S 零點相距", ("gap",)), ("det S 零點中心虛部", ("center_im",))),
    "comb": (("梳齒間隔", ("spacing",)), ("梳齒根數", ("teeth",)), ("最強譜線功率", ("top_dbm",)), ("總功率", ("total_dbm",))),
}
_FILES = "Lab Control 量測檔 (*.nc *.h5 *.hdf5);;所有檔案 (*)"
_MODEL = {"auto": "自動", "one": "一個模態", "two": "兩個模態"}


class BatchWindow(QtWidgets.QDialog):
    def __init__(self, parent=None, path: Optional[str] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("整批分析")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1180, 760)
        self.ds: Optional[Dataset] = None
        self.ref: Optional[Dataset] = None
        self.leak: Optional[LeakCal] = None
        self.table: Optional[batch.Table] = None
        self.law: Optional[batch.PowerLaw] = None
        self._row: Optional[int] = None
        self._stop = False
        self._done = (0, 0)
        self._gen = 0
        self._path = ""
        self._rows: Dict[Any, QtWidgets.QLayout] = {}                # 選檔的輸入框 → 它那一列
        self.busy = False
        lay = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QWidget()
        left.setMaximumWidth(380)
        form = QtWidgets.QFormLayout(left)
        lay.addWidget(left)

        self.file = self._file_row(form, "量測檔", self.load, "選檔…")
        self.info = QtWidgets.QLabel("選一個有掃描電流、功率…的量測檔")
        self.info.setWordWrap(True)
        self.info.setProperty("role", "muted")
        form.addRow(self.info)

        def combo(name: str, label: str, fn, tip: str = "") -> QtWidgets.QComboBox:
            w = QtWidgets.QComboBox()
            w.setObjectName(name)
            w.setToolTip(tip)
            w.currentIndexChanged.connect(lambda _i: fn())
            form.addRow(label, w)
            return w
        self.channel = combo("batchChannel", "通道", self._channel_changed)
        self.method = combo("batchMethod", "方法", self._method_changed)
        self.model = combo("batchModel", "模態數", lambda: None, "自動：資料明顯支持兩個模態才用兩個")
        for k, text in _MODEL.items():
            self.model.addItem(text, k)
        self.band = QtWidgets.QLineEdit()
        self.band.setPlaceholderText("全部；例：5.018 5.024 GHz")
        self.band.setToolTip("只用這段頻率擬合：起點 終點 單位。範圍裡最好只有要看的那兩個模態")
        form.addRow("頻率範圍", self.band)
        self.follow = QtWidgets.QLineEdit()
        self.follow.setPlaceholderText("不跟；例：3 MHz")
        self.follow.setToolTip("每一點先找谷底，只用谷底左右各這麼寬的範圍（共振隨磁場移動時用）")
        form.addRow("跟著谷底 ±", self.follow)
        self.ref_file = self._file_row(form, "沒有 YIG 的檔", self.load_ref, "選檔…")
        self.ref_file.setPlaceholderText("可不填；磁場移開、其他設定相同量的")
        self.leak_file = self._file_row(form, "漏訊校正", self.load_leak, "選檔…", "漏訊校正 (*.npz)", lab_path("ep", "leak"))
        self.leak_file.setPlaceholderText("可不填；即時圖「漏訊校正」存的檔")
        self.leak_file.setToolTip("擬合前先扣掉循環器漏訊；沒扣時零點的位置不可信")
        self.form = form

        row = QtWidgets.QHBoxLayout()
        self.b_run = QtWidgets.QPushButton("開始分析")
        self.b_run.setDefault(True)
        self.b_run.clicked.connect(self.run)
        self.b_csv = QtWidgets.QPushButton("匯出 CSV…")
        self.b_csv.clicked.connect(lambda: self.export())
        for b in (self.b_run, self.b_csv):
            row.addWidget(b)
        form.addRow(row)
        self.bar = QtWidgets.QProgressBar()
        self.bar.hide()
        form.addRow(self.bar)
        self.b_law = QtWidgets.QPushButton("P^n 擬合")
        self.b_law.setToolTip("目前畫的量對功率擬合 A·P^n，跟 1/4 比（泵浦誘發模態的分裂 ∝ P^(1/4)）。橫軸要是功率")
        self.b_law.clicked.connect(self.fit_law)
        self.b_change = QtWidgets.QPushButton("這個軸造成的變化")
        self.b_change.setToolTip("每一點跟橫軸最小的那一點比，差多少個雜訊：檢查功率會不會改變線形")
        self.b_change.clicked.connect(self.check_changes)
        self.b_other = QtWidgets.QPushButton("跟另一個檔比…")
        self.b_other.setToolTip("設定相同的兩點互相比：電流往上掃與往下掃結果一不一樣")
        self.b_other.clicked.connect(lambda: self.compare())
        for b in (self.b_law, self.b_change, self.b_other):
            form.addRow(b)
        self.text = QtWidgets.QLabel()
        self.text.setObjectName("batchText")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(self.text)

        right = QtWidgets.QVBoxLayout()
        lay.addLayout(right, 1)
        top = QtWidgets.QHBoxLayout()
        self.view, self.axis, self.group = (QtWidgets.QComboBox() for _ in range(3))
        for label, w, name in (("畫", self.view, "batchView"), ("橫軸", self.axis, "batchAxis"), ("條件", self.group, "batchGroup")):
            w.setObjectName(name)
            top.addWidget(QtWidgets.QLabel(label))
            top.addWidget(w, 1)
        self.view.currentIndexChanged.connect(lambda _i: self._clear_law())
        self.axis.currentIndexChanged.connect(lambda _i: self._axis_changed())
        self.group.currentIndexChanged.connect(lambda _i: self._clear_law())
        right.addLayout(top)
        self.plot, self.row_plot = pg.PlotWidget(), pg.PlotWidget()
        for p, h in ((self.plot, 3), (self.row_plot, 2)):
            theme.style_plot(p)
            p.showGrid(x=True, y=True, alpha=0.2)
            p.addLegend(offset=(-10, 10))
            for side in ("left", "bottom"):
                p.getAxis(side).enableAutoSIPrefix(False)
            right.addWidget(p, h)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        right.addWidget(self.note)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._tick)
        self._enable()
        if path:
            self.load(path)

    def _file_row(self, form: QtWidgets.QFormLayout, label: str, fn, button: str, kinds: str = _FILES,
                  folder: Optional[Path] = None) -> QtWidgets.QLineEdit:
        row = QtWidgets.QHBoxLayout()
        e = QtWidgets.QLineEdit()
        e.editingFinished.connect(lambda: fn(e.text()))
        b = QtWidgets.QPushButton(button)
        b.setAutoDefault(False)

        def pick() -> None:
            start = str(folder if folder is not None and not e.text() else Path(e.text() or self.file.text() or ".").parent)
            p, _ = QtWidgets.QFileDialog.getOpenFileName(self, f"選{label}", start, kinds)
            if p:
                fn(p)
        b.clicked.connect(pick)
        row.addWidget(e, 1)
        row.addWidget(b)
        form.addRow(label, row)
        self._rows[e] = row
        return e

    # ---- 檔案與選項 ------------------------------------------------------------------------------
    def load(self, path: str) -> None:
        path = str(path).strip()
        if not path or (self.ds is not None and path == self._path):
            return
        try:
            ds = open_dataset(path)
        except Exception as e:  # noqa: BLE001 — 任何讀不懂的檔都只是說明原因
            self._say(f"⚠ 讀不了這個檔：{e}", True)
            return
        names = [c.name for c in ds.channels]
        use = [c for c in ds.channels if batch.methods_for(c, names)]
        if not use or not ds.axes or not ds.records:
            self._say("⚠ 這個檔沒有掃描的 S21、時域波形或頻譜，不能整批分析", True)
            return
        self.ds, self._path, self.table = ds, path, None
        self.file.setText(path)
        self.info.setText("、".join(f"{a.name} {len(a.values)} 點" for a in ds.axes) + f"，量到 {len(ds)} 點")
        self._say("")
        self._fill(self.channel, [(c.name, c.name) for c in use])
        self._fill(self.axis, [(a.name, a.name) for a in ds.axes], max(range(len(ds.axes)), key=lambda i: len(ds.axes[i].values)))
        self._channel_changed()

    @staticmethod
    def _fill(box: QtWidgets.QComboBox, items: List[Tuple[str, Any]], index: int = 0) -> None:
        box.blockSignals(True)
        box.clear()
        for text, data in items:
            box.addItem(text, data)
        box.setCurrentIndex(index)
        box.blockSignals(False)

    def load_ref(self, path: str) -> None:
        path = str(path).strip()
        self.ref = None
        if path:
            try:
                self.ref = open_dataset(path)
            except Exception as e:  # noqa: BLE001
                self._say(f"⚠ 讀不了參考檔：{e}", True)
                return
        self.ref_file.setText(path)

    def load_leak(self, path: str) -> None:
        path = str(path).strip()
        self.leak = None
        if path:
            try:
                self.leak = LeakCal.load(path)
            except LabControlError as e:
                self._say(f"⚠ {e}", True)
                return
            self._say(f"漏訊校正：{self.leak.summary()}")
        self.leak_file.setText(path)

    def _channel_changed(self) -> None:
        if self.ds is None or not self.channel.currentData():
            return
        self._fill(self.method, [(batch.METHODS[m], m) for m in batch.methods_for(self.ds.channel(self.channel.currentData()),
                                                                                      [c.name for c in self.ds.channels])])
        self._method_changed()

    def _method_changed(self) -> None:
        m = self.method.currentData()
        for w, on in ((self.model, m == "decay"), (self.band, m == "zeros"), (self.follow, m in ("zeros", "four"))):
            self.form.setRowVisible(w, on)
        self.form.setRowVisible(self._rows[self.ref_file], m in ("decay", "pulse"))
        self.form.setRowVisible(self._rows[self.leak_file], m == "zeros")
        self._fill(self.view, [(n, keys) for n, keys in VIEWS.get(m, ())])
        self.table = None
        self._axis_changed()

    def _axis_changed(self) -> None:
        if self.table is not None:
            self._fill(self.group, [(g or "全部", rows) for g, rows in self.table.groups(self.axis.currentData())])
        else:
            self.group.clear()
        self._clear_law()

    def _clear_law(self) -> None:
        self.law = None
        self._row = None
        self.draw()

    def _enable(self) -> None:
        self.b_run.setEnabled(self.ds is not None)
        self.b_run.setText("停止" if self.busy else "開始分析")
        for b in (self.b_csv, self.b_law):
            b.setEnabled(self.table is not None and not self.busy)
        for b in (self.b_change, self.b_other):
            b.setEnabled(self.ds is not None and not self.busy)

    def _say(self, text: str, bad: bool = False) -> None:
        self.text.setText(text)
        self.text.setStyleSheet(f"color:{theme.c('warn')};" if bad else "")

    # ---- 分析 ------------------------------------------------------------------------------------
    def options(self) -> Dict[str, Any]:
        m = self.method.currentData()
        out: Dict[str, Any] = {"model": self.model.currentData() or "auto"}
        if m == "zeros":
            words = self.band.text().replace("～", " ").replace("~", " ").replace(",", " ").split()
            if words:
                unit = words.pop() if not words[-1][-1].isdigit() else "GHz"
                if len(words) != 2:
                    raise batch.BatchFailed("頻率範圍要寫成「起點 終點 單位」，例如 5.018 5.024 GHz")
                lo, hi = sorted(parse_quantity(f"{w} {unit}", "Hz") for w in words)
                out["band"] = (lo, hi)
            out["leak"] = self.leak
        if m in ("zeros", "four"):
            if self.follow.text().strip():
                out["follow"] = parse_quantity(self.follow.text(), "MHz")
        elif m in ("decay", "pulse"):
            out["ref"] = self.ref
        return out

    def run(self) -> None:
        if self.busy:
            self._stop = True
            return
        if self.ds is None:
            return
        try:
            opts = self.options()
        except (LabControlError, ValueError) as e:
            self._say(f"⚠ {e}", True)
            return
        self._gen += 1
        gen, ds, channel, method = self._gen, self.ds, self.channel.currentData(), self.method.currentData()
        self.busy, self._stop, self._done = True, False, (0, len(ds))

        def progress(i: int, n: int) -> bool:
            self._done = (i, n)
            return not self._stop

        def ok(t: batch.Table) -> None:
            self._finish()
            if gen != self._gen or ds is not self.ds:
                return
            self.table = t
            bad = sum(n.startswith("⚠") for n in t.notes)
            why = next((n for n in t.notes if n.startswith("⚠")), "")
            self._say(f"算了 {len(t.notes)} / {len(ds)} 點" + (f"，{bad} 點算不出來（例如：{why[2:]}）" if bad else ""), bool(bad))
            self._axis_changed()
            self._enable()

        def fail(msg: str) -> None:
            self._finish()
            self._say(f"⚠ {msg}", True)
        self.bar.show()
        self._timer.start()
        self._enable()
        run_bg(lambda: batch.analyze(ds, channel, method, progress=progress, **opts), ok, fail)

    def _tick(self) -> None:
        self.bar.setMaximum(max(self._done[1], 1))
        self.bar.setValue(self._done[0])

    def _finish(self) -> None:
        self.busy = False
        self._timer.stop()
        self.bar.hide()
        self._enable()

    def closeEvent(self, ev) -> None:  # noqa: N802
        self._stop = True
        super().closeEvent(ev)

    # ---- 圖 --------------------------------------------------------------------------------------
    def rows(self) -> List[int]:
        return list(self.group.currentData() or [])

    def draw(self) -> None:
        self.plot.clear()
        self._enable()
        t, keys = self.table, self.view.currentData()
        if t is None or not keys or not self.rows():
            self.draw_row(None)
            return
        name, rows = self.axis.currentData(), self.rows()
        a, x = t.axis(name), t.x(name)[rows]
        for key, color in zip(keys, ("curve", "orange")):
            c = t.col(key)
            y, e = (v[rows] for v in c.shown())
            ok = np.isfinite(y)
            if not ok.any() and key != "gap":
                continue
            if np.isfinite(e[ok]).any():
                self.plot.addItem(pg.ErrorBarItem(x=x[ok], y=y[ok], height=2 * np.nan_to_num(e[ok]), pen=pg.mkPen(theme.c(color))))
            self.plot.plot(x, y, pen=pg.mkPen(theme.c(color), width=1.5), connect="finite")      # 算不出來的點：線斷開，不連過去
            it = self.plot.plot(x[ok], y[ok], name=c.label, pen=None, symbol="o", symbolSize=8,
                                symbolPen=None, symbolBrush=pg.mkBrush(theme.c(color)))
            it.scatter.setData(x[ok], y[ok], data=[rows[i] for i in np.nonzero(ok)[0]])
            it.sigPointsClicked.connect(self._clicked)
            if key == "gap":                                       # 分不開的點：畫上限（朝下的三角形）
                top = t.col("gap_max").shown()[0][rows]
                up = ~ok & np.isfinite(top)
                if up.any():
                    lim = self.plot.plot(x[up], top[up], name="分不開（上限）", pen=None, symbol="t", symbolSize=10,
                                         symbolPen=pg.mkPen(theme.c("muted")), symbolBrush=None)
                    lim.scatter.setData(x[up], top[up], data=[rows[i] for i in np.nonzero(up)[0]])
                    lim.sigPointsClicked.connect(self._clicked)
        if self.law is not None:
            p = np.linspace(x.min(), x.max(), 200)
            self.plot.plot(p, self.law.curve(batch.to_mw(p, a.display_unit or a.unit)), name=f"P^{self.law.n:.3f}",
                           pen=pg.mkPen(theme.c("muted"), width=2, style=Qt.PenStyle.DashLine))
        first = t.col(keys[0])
        self.plot.setLabel("bottom", f"{a.name} ({a.display_unit or a.unit})" if a.display_unit or a.unit else a.name)
        self.plot.setLabel("left", f"{self.view.currentText()} ({first.unit})" if first.unit else self.view.currentText())
        self.draw_row(self._row if self._row in rows else rows[0])

    def _clicked(self, _item: Any, points: Any, _ev: Any = None) -> None:
        if len(points):
            self.draw_row(int(points[0].data()))

    def draw_row(self, i: Optional[int]) -> None:
        """第 i 列量到的與擬合的。"""
        self.row_plot.clear()
        self._row = i
        t = self.table
        if t is None or i is None:
            self.note.setText("")
            return
        where = "、".join(f"{a.name} = {t.setpoints[i][a.name] * a.display_scale:.6g} {a.display_unit or a.unit}".rstrip() for a in t.axes)
        self.note.setText(f"{where}：{t.notes[i]}")
        if t.fits[i] is None:
            return
        x, y, fit = t.fits[i]
        time_like = t.method == "decay"
        k, label = (1e6, "時間 (µs)") if time_like else (1e-6, "相對載波頻率 (MHz)") if t.method == "pulse" else (1e-9, "頻率 (GHz)")

        def shown(v: np.ndarray) -> np.ndarray:
            return np.abs(v) if time_like else 20 * np.log10(np.maximum(np.abs(v), 1e-15))
        self.row_plot.plot(x * k, shown(y), name="量到的", pen=None, symbol="o", symbolSize=3, symbolPen=None,
                           symbolBrush=pg.mkBrush(theme.c("curve")))
        ok = np.isfinite(fit)
        if ok.any():
            self.row_plot.plot(x[ok] * k, shown(fit[ok]), name="擬合", pen=pg.mkPen(theme.c("orange"), width=2))
        self.row_plot.setLabel("bottom", label)
        self.row_plot.setLabel("left", "振幅" if time_like else "功率 (dBm)" if t.method == "comb" else "|det S| (dB)" if t.method == "four" else "|S| (dB)")

    # ---- 其他檢查、匯出 ----------------------------------------------------------------------------
    def fit_law(self) -> None:
        t, rows = self.table, self.rows()
        if t is None or not rows:
            return
        a = t.axis(self.axis.currentData())
        y, e = t.col(self.view.currentData()[0]).shown()
        try:
            self.law = batch.power_law(batch.to_mw(t.x(a.name)[rows], a.display_unit or a.unit), y[rows], e[rows])
        except LabControlError as err:
            self.law = None
            self._say(f"⚠ {err}", True)
            return
        self._say(f"{self.view.currentText()} {batch.power_text(self.law)}")
        self.draw()

    def check_changes(self) -> None:
        if self.ds is None:
            return
        name = self.axis.currentData()
        try:
            got = batch.changes(self.ds, self.channel.currentData(), name)
        except LabControlError as e:
            self._say(f"⚠ {e}", True)
            return
        self._say(batch.change_text(got, f"跟{name}最小的那一點比"), any(c.changed for c in got))

    def compare(self, path: str = "") -> None:
        if self.ds is None:
            return
        if not path:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "選另一個檔", str(Path(self._path).parent), _FILES)
            if not path:
                return
        try:
            got = batch.compare(self.ds, open_dataset(path), self.channel.currentData())
        except Exception as e:  # noqa: BLE001
            self._say(f"⚠ {e}", True)
            return
        self._say(batch.change_text(got, f"跟 {Path(path).name} 比"), any(c.changed for c in got))

    def export(self, path: str = "") -> None:
        if self.table is None:
            return
        if not path:
            start = str(Path(self._path).with_name(Path(self._path).stem + f"_{self.table.method}.csv"))
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "匯出 CSV", start, "CSV (*.csv)")
            if not path:
                return
        try:
            batch.write_csv(path, self.table)
        except OSError as e:
            self._say(f"⚠ 存不了：{e}", True)
            return
        self._say(f"已匯出 {path}")
