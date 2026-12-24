"""VNA 即時圖的 EP 工具（計算在 analysis/leak.py、zeros.py、four_s.py）。

* 漏訊校正：樣品那一端換接 50 Ω、短路、開路各量一條，之後圖上、零點擬合、EP n 擬合都用扣掉漏訊的資料。
* 零點擬合：每讀一條就找兩個零點，顯示相距多少、離實頻率軸多遠；調電流或 YIG 高度時看它有沒有往 EP 靠近。
* 四個 S 參數：兩個 port 同時輸入最多吸收多少、要用什麼輸入，反射與透射的零點各在哪裡。

都只影響畫面，存進量測檔的仍是原始的 S 參數；量完再用「整批分析」套同一份校正。
"""
from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt

from ....analysis import four_s, zeros
from ....analysis.leak import KINDS, LOAD, LeakCal, LeakError
from ....core.errors import LabControlError
from ....core.sparams import ports_of
from ....core.units import parse_quantity
from ....paths import lab_path
from .. import theme
from ..worker import run_bg
from .traces import TracePlots, is_polar, key_src, x_kind
from .wave_tools import _Reader

MAX_HISTORY = 5000
#: 標準件怎麼接（按「量」之前要做的事）
HOW = {"load": "循環器接樣品的那個 port 改接 50 Ω。一定要量", "short": "改接短路", "open": "改接開路",
       "bare": "接回樣品，磁場移開（或拿掉 YIG）：扣掉鏡子與線路自己的反射"}


class LeakTool(QtCore.QObject):
    """「漏訊校正」：按鈕、目前的校正、套用到讀到的曲線。

    measure(次數, ok, fail)：暫停循環，用現在的設定量幾次取平均。sparam()：現在看的 S 參數。"""

    changed = QtCore.pyqtSignal()

    def __init__(self, measure: Callable[[str, int, Callable, Callable], None], sparam: Callable[[], str],
                 message: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.measure, self.sparam, self.message = measure, sparam, message
        self.cal: Optional[LeakCal] = None
        self.path: Optional[Path] = None
        self.on = False
        self.trouble = ""                       # 有校正、勾了套用，但現在用不上的原因
        self.instrument = ""
        self._others: Dict[str, Tuple[Optional[LeakCal], Optional[Path], bool]] = {}       # 其他台的校正
        self.dialog: Optional[LeakDialog] = None
        self.button = QtWidgets.QPushButton("漏訊校正")
        self.button.setObjectName("leakButton")
        self.button.setToolTip("循環器會把一部分訊號直接從 port 1 漏到 port 2，疊在樣品的反射上：曲線看起來正常，零點卻跑掉了\n"
                               "（−20 dB 的漏訊可以把重合的兩個零點拉開約 1 MHz）。樣品那一端接 50 Ω 量一條就能扣掉")
        self.button.clicked.connect(self.open)

    # ---- 套用 --------------------------------------------------------------------------------
    def select(self, instrument: str) -> None:
        """換了一台儀器：每一台各用自己的校正。"""
        if instrument == self.instrument:
            return
        self._others[self.instrument] = (self.cal, self.path, self.on)
        self.instrument = instrument
        self.cal, self.path, self.on = self._others.get(instrument, (None, None, False))
        self.trouble = ""
        self._label()

    def forget(self) -> None:
        """換了一台電腦的儀器：全部不算數。"""
        self._others.clear()
        self.cal, self.path, self.on, self.trouble, self.instrument = None, None, False, "", ""
        self._label()

    @property
    def active(self) -> Optional[LeakCal]:
        """現在套用中的校正。"""
        return self.cal if self.on and self.cal is not None and self.cal.ready else None

    def apply(self, x: Any, data: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
        """讀到的曲線 → 扣掉漏訊的（只有校正的那個 S 參數）；用不上就原樣。"""
        self.trouble = ""
        cal = self.active
        if cal is None or cal.parameter not in data:
            self._label()
            return data
        try:
            out = {**data, cal.parameter: cal.apply(x, data[cal.parameter])}
        except LeakError as e:
            self.trouble, out = str(e), data
        self._label()
        return out

    def covers(self, name: str) -> bool:
        """這個 S 參數現在畫的是不是扣過漏訊的。"""
        return self.active is not None and not self.trouble and self.active.parameter == name

    def _label(self) -> None:
        bad = bool(self.trouble)
        self.button.setText("漏訊校正：" + ("超出範圍" if bad else "開") if self.active is not None else "漏訊校正")
        self.button.setStyleSheet(f"color:{theme.c('warn' if bad else 'accent')};" if self.active is not None else "")
        if self.dialog is not None:
            self.dialog.sync()

    def set_on(self, on: bool) -> None:
        self.on = bool(on)
        self._label()
        self.changed.emit()

    # ---- 量標準件、存讀 -------------------------------------------------------------------------
    def record(self, kind: str, averages: int, done: Callable[[str], None]) -> None:
        """量一條標準件。done(錯誤訊息；成功 → 空字串)。"""
        name = self.cal.parameter if self.cal is not None and self.cal.standards else self.sparam()

        def ok(res: Tuple[Any, Any, Any]) -> None:
            f, s, _set = res
            new = LeakCal(name)                                    # 換一份新的：背景在算的擬合還拿著舊的
            new.standards = dict(self.cal.standards) if self.cal is not None else {}
            try:
                new.add(kind, f, s, averages=averages, instrument=self.instrument)
                lo, hi = new.range()
                if lo >= hi:
                    raise LeakError("跟先前量的那幾條沒有重疊的頻率：把範圍改回去，或按「重新開始」")
                if new.ready:
                    new.terms(np.linspace(lo, hi, 201))
            except LeakError as e:
                done(str(e))
                return
            self.cal, self.on = new, new.ready
            self._save()
            done("")
            self.changed.emit()
        self.measure(name, averages, ok, done)

    def _save(self) -> None:
        """每量一條就存，當掉或關掉程式也不用重量。"""
        if self.path is None:
            self.path = lab_path("ep", "leak") / f"leak_{self.cal.parameter}_{time.strftime('%Y%m%d-%H%M%S')}.npz"
        try:
            self.path = self.cal.save(self.path)
        except OSError as e:
            self.message(f"⚠ 漏訊校正沒存成檔：{e}")

    def load(self, path: str | Path) -> None:
        self.cal, self.path = LeakCal.load(path), Path(path)
        self.set_on(self.cal.ready)

    def restart(self) -> None:
        self.cal, self.path = None, None
        self.set_on(False)

    def open(self) -> None:
        if self.dialog is None:
            self.dialog = LeakDialog(self, self.button.window())
            self.dialog.destroyed.connect(self._gone)
        self.dialog.show()
        self.dialog.raise_()

    def _gone(self, *_a: Any) -> None:
        self.dialog = None


class LeakDialog(QtWidgets.QDialog):
    """一列一種標準件：說明、量過沒、「量」。"""

    def __init__(self, tool: LeakTool, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("漏訊校正")
        self.setObjectName("leakDialog")
        self.resize(620, 340)
        self.tool, self.measuring, self.error = tool, "", ""
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QLabel("先把 VNA 調到要量的頻率範圍、點數與功率，再把樣品那一端依序換接下面的東西，各按一次「量」。\n"
                               "換線、換循環器、頻率範圍超出去時要重量。只改磁場或 YIG 高度不用。")
        top.setWordWrap(True)
        v.addWidget(top)
        grid = QtWidgets.QGridLayout()
        grid.setColumnStretch(1, 1)
        self.state: Dict[str, QtWidgets.QLabel] = {}
        self.b_measure: Dict[str, QtWidgets.QPushButton] = {}
        for r, (k, name) in enumerate(KINDS.items()):
            lab = QtWidgets.QLabel(name)
            lab.setToolTip(HOW[k])
            how = QtWidgets.QLabel(HOW[k])
            how.setWordWrap(True)
            how.setProperty("role", "muted")
            self.state[k] = QtWidgets.QLabel()
            b = QtWidgets.QPushButton("量")
            b.setObjectName(f"leak_{k}")
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c, k=k: self.measure(k))
            self.b_measure[k] = b
            for c, w in enumerate((lab, how, self.state[k], b)):
                grid.addWidget(w, r, c)
        v.addLayout(grid)
        row = QtWidgets.QHBoxLayout()
        self.averages = QtWidgets.QSpinBox()
        self.averages.setRange(1, 500)
        self.averages.setValue(10)
        self.averages.setSuffix(" 次")
        self.averages.setToolTip("每一種量幾次取平均。校正的雜訊會留在之後每一條曲線裡，寧可多量幾次")
        row.addWidget(QtWidgets.QLabel("每種平均"))
        row.addWidget(self.averages)
        self.apply = QtWidgets.QCheckBox("套用到即時圖、零點擬合與 EP n 擬合")
        self.apply.setObjectName("leakApply")
        self.apply.clicked.connect(tool.set_on)
        row.addWidget(self.apply, 1)
        for text, fn in (("載入…", self.load), ("重新開始", self.restart)):
            b = QtWidgets.QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        self.text = QtWidgets.QLabel()
        self.text.setObjectName("leakSummary")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.text)
        v.addStretch(1)
        self.sync()

    def sync(self) -> None:
        t = self.tool
        have = t.cal.standards if t.cal is not None else {}
        for k, lab in self.state.items():
            info = have[k].info if k in have else {}
            lab.setText(f"✓ {str(info.get('time', ''))[5:16]}，{info.get('averages', 1)} 次" if k in have else "還沒量")
            lab.setStyleSheet(f"color:{theme.c('ok')};" if k in have else "")
            self.b_measure[k].setText("量測中…" if self.measuring == k else "重量" if k in have else "量")
            self.b_measure[k].setEnabled(not self.measuring)
        self.apply.setEnabled(bool(t.cal is not None and t.cal.ready))
        self.apply.setChecked(t.on)
        bad = self.error or t.trouble
        lines = [f"⚠ {bad}"] if bad else []
        lines.append(t.cal.summary() if t.cal is not None else f"還沒有校正：從 50 Ω 開始（會校正現在看的 {t.sparam()}）")
        if t.path is not None:
            lines.append(f"存在 {t.path}")
        self.text.setText("\n".join(lines))
        self.text.setStyleSheet(f"color:{theme.c('warn')};" if bad else "")

    def measure(self, kind: str) -> None:
        self.measuring, self.error = kind, ""
        self.sync()

        def done(error: str) -> None:
            self.measuring, self.error = "", error
            self.sync()
        self.tool.record(kind, self.averages.value(), done)

    def load(self, path: str = "") -> None:
        if not path:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "載入漏訊校正", str(lab_path("ep", "leak")), "漏訊校正 (*.npz)")
        if not path:
            return
        self.error = ""
        try:
            self.tool.load(path)
        except LeakError as e:
            self.error = str(e)
        self.sync()

    def restart(self) -> None:
        self.error = ""
        self.tool.restart()


@dataclass
class ZeroPoint:
    """零點擬合的一筆紀錄。"""

    n: int
    time: str
    currents: Dict[str, float]            # 電源群組 → A
    leak: bool                            # 有沒有扣漏訊
    fit: zeros.ZeroFit                    # 不留曲線（只留數字）


class ZeroRead(_Reader):
    """「零點擬合」：每讀一條在背景擬合一次，只算最新的一條。

    source()：(S 參數名稱, 頻率, 複數資料, 有沒有扣漏訊)，沒有 → None。currents()：[(電源群組, A)…]。"""

    def __init__(self, plots: TracePlots, source: Callable[[], Optional[Tuple[str, np.ndarray, np.ndarray, bool]]],
                 currents: Callable[[], List[Tuple[str, Optional[float]]]], parent=None) -> None:
        super().__init__("零點擬合", "zeroRead",
                         "每讀一條就找兩個零點：相距多少、離實頻率軸多遠\n"
                         "・調電流或 YIG 高度時，相距變小、離實軸變近 = 往 EP 靠近；兩個都是 0 就是 CPAEP／RSMEP\n"
                         "・圖上的虛線是擬合曲線，直線是零點的頻率\n"
                         "・有循環器時先做「漏訊校正」，不然零點的位置不可信", parent)
        self.plots, self.source, self.currents = plots, source, currents
        self.half = QtWidgets.QLineEdit()
        self.half.setObjectName("zeroHalf")
        self.half.setPlaceholderText("整條")
        self.half.setFixedWidth(70)
        self.half.setToolTip("只用谷底左右各這麼寬的範圍擬合（MHz），跟著谷底移動；空白 = 整條。\n範圍裡有別的模態或背景不平時用")
        self.half.editingFinished.connect(self.refresh)
        self.b_plot = QtWidgets.QPushButton("零點圖…")
        self.b_plot.setToolTip("另開視窗：零點與極點在複數頻率平面的位置與移動的軌跡，相距與離實軸隨電流怎麼變")
        self.b_plot.clicked.connect(self.open_plot)
        for w in (QtWidgets.QLabel("谷底 ±"), self.half, QtWidgets.QLabel("MHz"), self.b_plot):
            self.lay.addWidget(w)
        self.history: List[ZeroPoint] = []
        self.count = 0
        self.window: Optional[ZeroWindow] = None
        self._busy = self._again = False
        self._items: List[Tuple[Any, Any]] = []
        self._curves: Dict[str, Any] = {}
        self._where: Any = None

    # ---- 擬合 --------------------------------------------------------------------------------
    def refresh(self) -> None:
        if not self.on:
            return
        if self._busy:                                         # 還在算上一條：算完接著算最新的
            self._again = True
            return
        got = self.source()
        if got is None:
            return
        name, f, s, leak = got
        try:
            half = parse_quantity(self.half.text(), "MHz") if self.half.text().strip() else None
        except (LabControlError, ValueError):
            self.show_text(("⚠ 谷底範圍要是數字（MHz）",), True)
            return
        amps = {n: float(v) for n, v in self.currents() if v is not None}
        self._busy = True

        def work() -> zeros.ZeroFit:
            order = np.argsort(f, kind="stable")
            ff, ss = np.asarray(f, float)[order], np.asarray(s, complex)[order]
            on = zeros.window(ff, ss, half)
            return zeros.fit_zeros(ff[on], ss[on])

        def end() -> None:
            self._busy = False
            if self._again:
                self._again = False
                QtCore.QTimer.singleShot(0, self.refresh)

        def ok(r: zeros.ZeroFit) -> None:
            if self.on:
                self._show(name, r, amps, leak)
            end()

        def fail(m: str) -> None:
            if self.on:
                self.result = None
                self._draw(name, None)
                self.show_text((f"⚠ {m.split(': ', 1)[-1]}",), True)
            end()
        run_bg(work, ok, fail)

    def _show(self, name: str, r: zeros.ZeroFit, amps: Dict[str, float], leak: bool) -> None:
        self.result = r
        poor = r.residual > zeros.MAX_RESIDUAL
        self._draw(name, r)
        ports = ports_of(name)
        tail = "〔沒有扣循環器漏訊〕" if not leak and ports and ports[0] != ports[1] else ""
        self.show_text(zeros.summary(r) + ((tail,) if tail else ()), poor)
        if not poor:
            self.count += 1
            small = zeros.ZeroFit(r.f[[0, -1]], r.s[:0], r.fit[:0], r.zeros, r.poles, r.zero_err, r.center, r.center_err,
                                  r.gap, r.gap_err, r.gap_max, r.residual)
            self.history.append(ZeroPoint(self.count, time.strftime("%H:%M:%S"), amps, leak, small))
            del self.history[:-MAX_HISTORY]
        if self.window is not None:
            self.window.update_plots()

    # ---- 圖上的虛線與零點 -----------------------------------------------------------------------
    def clear(self) -> None:
        super().clear()
        for vb, it in self._items:
            try:
                vb.removeItem(it)
            except (RuntimeError, AttributeError):             # 圖已經重建
                pass
        self._items, self._curves, self._where = [], {}, None

    def _draw(self, name: str, r: Optional[zeros.ZeroFit]) -> None:
        cells = [self.plots.cell_for(g[0]) for g in self.plots.groups if not is_polar(g[0]) and not x_kind(g[0])]
        where = [name] + [(id(c), tuple(c.keys)) for c in cells]
        if where != self._where:
            keep = self.result
            self.clear()
            self.result, self._where = keep, where
            for c in cells:
                for k in c.keys:
                    if key_src(k) == name:
                        vb = c.canvas.series_vb(k)
                        it = pg.PlotDataItem([], [], pen=pg.mkPen(theme.c("orange"), width=1.8, style=Qt.PenStyle.DashLine))
                        it.setZValue(5)
                        vb.addItem(it, ignoreBounds=True)
                        self._items.append((vb, it))
                        self._curves[k] = it
        for vb, it in [p for p in self._items if isinstance(p[1], pg.InfiniteLine)]:
            vb.removeItem(it)
            self._items.remove((vb, it))
        for k, it in self._curves.items():
            it.setData(*(self.plots.view(k, r.f, {name: r.fit}) if r is not None else ([], [])))
        if r is None or r.residual > zeros.MAX_RESIDUAL or self.plots.math.fx is not None:
            return
        for c in {id(c): c for c in cells if any(key_src(k) == name for k in c.keys)}.values():
            for i, z in enumerate(r.inside, 1):
                line = pg.InfiniteLine(z.real, pen=pg.mkPen(theme.c("muted"), width=1.2, style=Qt.PenStyle.DotLine))
                line.setToolTip(f"零點 {i}：{z.real / 1e9:.6f} GHz，虛部 {zeros.mhz(z.imag)} MHz")
                c.canvas.vb.addItem(line, ignoreBounds=True)
                self._items.append((c.canvas.vb, line))

    # ---- 視窗與紀錄 ---------------------------------------------------------------------------
    def open_plot(self) -> None:
        if self.window is None:
            self.window = ZeroWindow(self, self.button.window())
            self.window.destroyed.connect(self._gone)
        self.window.show()
        self.window.raise_()
        self.window.update_plots()

    def _gone(self, *_a: Any) -> None:
        self.window = None

    def clear_history(self) -> None:
        self.history.clear()
        self.count = 0
        if self.window is not None:
            self.window.update_plots()

    def write_csv(self, path: str | Path) -> None:
        names = list(dict.fromkeys(n for p in self.history for n in p.currents))
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["第幾筆", "時間", *[f"{n} (mA)" for n in names], "相距 (MHz)", "相距誤差 (MHz)", "相距上限 (MHz)",
                        "中心 (GHz)", "中心虛部 (MHz)", "中心虛部誤差 (MHz)",
                        *[f"{what} {i} {part}" for what in ("零點", "極點") for i in (1, 2) for part in ("(GHz)", "虛部 (MHz)")],
                        "殘差 (%)", "扣漏訊"])
            for p in self.history:
                r = p.fit
                row: List[Any] = [p.n, p.time, *[p.currents.get(n, float("nan")) * 1e3 for n in names], r.gap / 1e6, r.gap_err / 1e6,
                                  r.gap_max / 1e6, r.center.real / 1e9, r.center.imag / 1e6, r.center_err[1] / 1e6]
                for zs in (r.zeros, r.poles):
                    for i in range(2):
                        row += [zs[i].real / 1e9, zs[i].imag / 1e6] if i < len(zs) else ["", ""]
                w.writerow([("" if isinstance(v, float) and v != v else v) for v in row + [100 * r.residual, "是" if p.leak else "否"]])


class ZeroWindow(QtWidgets.QDialog):
    """左：複數頻率平面（零點 ○、極點 ×、走過的軌跡）；右：相距、離實軸，對次數或電流。"""

    def __init__(self, reader: ZeroRead, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("零點與極點")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1000, 560)
        self.reader = reader
        v = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("右邊的橫軸"))
        self.axis = QtWidgets.QComboBox()
        self.axis.setObjectName("zeroAxis")
        self.axis.addItem("第幾筆", "")
        self.axis.currentIndexChanged.connect(lambda _i: self.update_plots())
        row.addWidget(self.axis)
        row.addStretch(1)
        for text, fn in (("清除紀錄", reader.clear_history), ("存 CSV…", self.save)):
            b = QtWidgets.QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        body = QtWidgets.QHBoxLayout()
        v.addLayout(body, 1)
        self.plane, self.p_gap, self.p_im = pg.PlotWidget(), pg.PlotWidget(), pg.PlotWidget()
        right = QtWidgets.QVBoxLayout()
        body.addWidget(self.plane, 1)
        body.addLayout(right, 1)
        right.addWidget(self.p_gap)
        right.addWidget(self.p_im)
        for p, label in ((self.plane, "虛部 (MHz)"), (self.p_gap, "兩個零點相距 (MHz)"), (self.p_im, "零點中心離實軸 (MHz)")):
            theme.style_plot(p)
            p.showGrid(x=True, y=True, alpha=0.2)
            p.setLabel("left", label)
            for side in ("left", "bottom"):
                p.getAxis(side).enableAutoSIPrefix(False)
        self.p_im.setXLink(self.p_gap)
        axis = pg.mkPen(theme.c("text"), width=1.4)
        self.plane.addItem(pg.InfiniteLine(0, angle=0, pen=axis, label="實頻率軸（完全吸收）",
                                           labelOpts={"position": 0.2, "color": theme.c("text"), "anchors": [(0.5, 1), (0.5, 1)]}))
        self.p_im.addItem(pg.InfiniteLine(0, angle=0, pen=axis))
        self.plane.setTitle("○ 零點　× 極點　小點 = 零點走過的位置", size="10pt")

        def dots(p: Any, symbol: str, size: int, color: str, filled: bool = True) -> Any:
            return p.plot([], [], pen=None, symbol=symbol, symbolSize=size,
                          symbolPen=None if filled else pg.mkPen(theme.c(color), width=2),
                          symbolBrush=pg.mkBrush(theme.c(color)) if filled else None)
        self.trail = dots(self.plane, "o", 4, "muted")
        self.now_z = dots(self.plane, "o", 13, "curve", False)
        self.now_p = dots(self.plane, "x", 12, "orange", False)
        self.gap = dots(self.p_gap, "o", 6, "curve")
        self.gap_top = dots(self.p_gap, "t", 7, "muted", False)
        self.im = dots(self.p_im, "o", 6, "curve")
        self.gap_top.setToolTip("分不開：只知道相距小於這裡")
        self.text = QtWidgets.QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.text)

    def update_plots(self) -> None:
        h = self.reader.history
        names = list(dict.fromkeys(n for p in h for n in p.currents))
        for n in names:
            if self.axis.findData(n) < 0:
                self.axis.blockSignals(True)
                self.axis.addItem(f"{n} 的電流", n)
                self.axis.blockSignals(False)
        if not h:
            for it in (self.trail, self.now_z, self.now_p, self.gap, self.gap_top, self.im):
                it.setData([], [])
            self.text.setText("還沒有紀錄：打開「零點擬合」，讀一條就多一筆")
            return
        last = h[-1].fit
        f0 = round((last.f[0] + last.f[-1]) / 2e6) * 1e6
        self.plane.setLabel("bottom", f"頻率 − {f0 / 1e9:.6g} GHz (MHz)")

        def put(it: Any, zs: List[complex]) -> None:
            it.setData([(z.real - f0) / 1e6 for z in zs], [z.imag / 1e6 for z in zs])
        put(self.trail, [z for p in h[:-1] for z in p.fit.inside])
        put(self.now_z, last.inside)
        put(self.now_p, last.poles)
        key = self.axis.currentData()
        x = np.array([p.currents.get(key, np.nan) * 1e3 if key else float(p.n) for p in h])
        self.p_im.setLabel("bottom", f"{key} (mA)" if key else "第幾筆")
        gap, top = (np.array([getattr(p.fit, k) for p in h]) / 1e6 for k in ("gap", "gap_max"))
        im = np.array([p.fit.center.imag for p in h]) / 1e6
        far = ~np.isfinite(gap) & np.isfinite(top)
        for it, y, ok in ((self.gap, gap, np.isfinite(gap)), (self.gap_top, top, far), (self.im, im, np.isfinite(im))):
            ok = ok & np.isfinite(x)
            it.setData(x[ok], y[ok])
        self.text.setText("　".join(zeros.summary(last)) + ("" if h[-1].leak else "　〔沒有扣循環器漏訊〕")
                          + "\n三角形：兩個零點分不開，只知道相距小於那裡")

    def save(self, path: str = "") -> None:
        if not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "存 CSV", f"zeros_{time.strftime('%Y%m%d-%H%M%S')}.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.reader.write_csv(path)
        except OSError as e:
            self.text.setText(f"⚠ 存不了：{e}")
            return
        self.text.setText(f"已存 {path}")


class FourTool(QtCore.QObject):
    """「四個 S 參數」：視窗開著時，即時圖每次多讀那四個。names()：這台 VNA 有哪些 S 參數。"""

    def __init__(self, names: Callable[[], List[str]], opened: Callable[[], None], parent=None) -> None:
        super().__init__(parent)
        self.names, self.opened = names, opened
        self.window: Optional[FourWindow] = None
        self.button = QtWidgets.QPushButton("四個 S 參數")
        self.button.setObjectName("fourSButton")
        self.button.setToolTip("兩個 port 都接到樣品時用（雙通道 CPAEP）：一起讀四個 S 參數，算出兩邊同時輸入最多吸收多少、\n"
                               "兩邊的功率比與相位差要多少，以及反射、透射、整體各自的零點。VNA 要做過雙埠校正")
        self.button.clicked.connect(self.open)

    @property
    def extra(self) -> List[str]:
        """這次要多讀的 S 參數。"""
        return self.window.wanted() if self.window is not None and self.window.isVisible() else []

    def open(self) -> None:
        if self.window is None:
            self.window = FourWindow(four_s.pairs(self.names()), self.button.window())
            self.window.destroyed.connect(self._gone)
            self.window.pair.currentIndexChanged.connect(lambda _i: self.opened())
        self.window.show()
        self.window.raise_()
        self.opened()

    def _gone(self, *_a: Any) -> None:
        self.window = None

    def take(self, x: Any, data: Dict[str, np.ndarray]) -> None:
        if self.window is not None and self.window.isVisible():
            self.window.take(x, data)


class FourWindow(QtWidgets.QDialog):
    def __init__(self, pairs: List[Tuple[int, int]], parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("四個 S 參數：最多能吸收多少、要用什麼輸入")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(900, 720)
        v = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        self.pair = QtWidgets.QComboBox()
        self.pair.setObjectName("fourPair")
        for a, b in pairs or [(1, 2)]:
            self.pair.addItem(f"port {a} 與 port {b}", (a, b))
        self.half = QtWidgets.QLineEdit()
        self.half.setPlaceholderText("整條")
        self.half.setFixedWidth(80)
        self.half.setToolTip("只用吸收最多那一點左右各這麼寬的範圍找零點（MHz）；空白 = 整條")
        self.half.editingFinished.connect(self._again)
        for w in (QtWidgets.QLabel("用"), self.pair, QtWidgets.QLabel("　找零點的範圍 ±"), self.half, QtWidgets.QLabel("MHz")):
            row.addWidget(w)
        row.addStretch(1)
        v.addLayout(row)
        self.p_s, self.p_abs = pg.PlotWidget(), pg.PlotWidget()
        for p, label in ((self.p_s, "|S| (dB)"), (self.p_abs, "吸收 (%)")):
            theme.style_plot(p)
            p.addLegend(offset=(-10, 10))
            p.showGrid(x=True, y=True, alpha=0.2)
            p.setLabel("left", label)
            p.setLabel("bottom", "頻率 (GHz)")
            for side in ("left", "bottom"):
                p.getAxis(side).enableAutoSIPrefix(False)
            v.addWidget(p, 1)
        self.p_abs.setXLink(self.p_s)
        self.text = QtWidgets.QLabel("等下一條：每次一起讀四個 S 參數")
        self.text.setObjectName("fourText")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.text)
        self.result: Optional[four_s.FourS] = None
        self._last: Optional[Tuple[np.ndarray, Dict[str, np.ndarray]]] = None
        self._busy = self._more = False

    def wanted(self) -> List[str]:
        return four_s.names_of(self.pair.currentData())

    def take(self, x: Any, data: Dict[str, np.ndarray]) -> None:
        if all(n in data for n in self.wanted()):
            self._last = (np.asarray(x, float), {n: np.asarray(data[n]) for n in self.wanted()})
            self._again()

    def _again(self) -> None:
        if self._last is None:
            return
        if self._busy:
            self._more = True
            return
        try:
            half = parse_quantity(self.half.text(), "MHz") if self.half.text().strip() else None
        except (LabControlError, ValueError):
            self.text.setText("⚠ 範圍要是數字（MHz）")
            return
        f, data = self._last
        pair = self.pair.currentData()
        self._busy = True

        def end() -> None:
            self._busy = False
            if self._more:
                self._more = False
                self._again()

        def ok(r: four_s.FourS) -> None:
            self.show_result(r)
            end()

        def fail(m: str) -> None:
            self.text.setText(f"⚠ {m.split(': ', 1)[-1]}")
            end()
        run_bg(lambda: four_s.analyze(f, data, pair, half), ok, fail)

    def show_result(self, r: four_s.FourS) -> None:
        self.result = r
        a, b = r.pair
        g = r.f / 1e9
        for p in (self.p_s, self.p_abs):
            p.clear()
        dash = Qt.PenStyle.DashLine                             # 互易的樣品 Sab = Sba 會疊在一起：一條實線、一條虛線
        for (name, z), (color, style) in zip(r.s.items(), (("curve", None), ("text", None), ("muted", dash), ("orange", None))):
            pen = pg.mkPen(theme.c(color), width=1.8, **({"style": style} if style else {}))
            self.p_s.plot(g, 20 * np.log10(np.maximum(np.abs(z), 1e-12)), name=name, pen=pen)
        for y, name, color, width in ((1 - r.out_min, "兩邊一起輸入（最多）", "curve", 2.4), (r.single[0], f"只從 port {a}", "orange", 1.6),
                                      (r.single[1], f"只從 port {b}", "muted", 1.6)):
            self.p_abs.plot(g, 100 * y, name=name, pen=pg.mkPen(theme.c(color), width=width))
        self.p_abs.addItem(pg.InfiniteLine(g[r.best], pen=pg.mkPen(theme.c("muted"), width=1.2, style=Qt.PenStyle.DashLine)))
        rows = [f"{n} 的零點：{t}" for n, t in four_s.zero_rows(r)]
        self.text.setText("\n".join(four_s.summary(r)) + "\n\n" + "\n".join(rows)
                          + "\n雙通道的 CPAEP 看 det S：兩個零點重合、而且在實軸上")
