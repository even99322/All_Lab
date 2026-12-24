"""SHFQC+ 即時圖的工具：參考波形相減、脈衝判讀、找梳齒（計算在 core/pulse_response.py、core/spectrum.py）。

參考有兩種，用途不同：

* 「沒有 YIG」：磁場移開、其他都不動時的波形 = 漏訊 ＋ 鏡子反射。圖上減掉它 → 只剩 YIG 自己輻射出來的部分。
* 「只有漏訊」：循環器接樣品的那個 port 改接 50 Ω 時的波形。減掉它 → 樣品真正的反射。

脈衝判讀：(收到 − 漏訊) ÷ (沒有 YIG − 漏訊) = YIG 的 S(f)；少了哪一條就用哪一條能做到的（見 core/pulse_response.py）。
只影響畫面；存檔要用流程圖的「背景＋去背」。
"""
from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from ....core import pulse_response, spectrum
from ....core.errors import LabControlError
from .. import theme
from .traces import TracePlots
from .wave_editor import envelope

#: 送出的波形不同就不能互減的設定（功率不算：數值已經除以送出的振幅）
SIG_KEYS = ("center_freq", "waveform", "pulse_length", "record_length", "record_start", "time_step")
NO_YIG, LEAK = "bare", "leak"
REF_NAMES = {NO_YIG: "沒有 YIG（磁場移開）", LEAK: "只有漏訊（樣品 port 接 50 Ω）"}


class WaveReference(QtCore.QObject):
    """「參考 ▾」：記住現在的波形當參考，圖上減掉它。redraw：重畫目前的波形。"""

    def __init__(self, redraw: Callable[[], None], message: Callable[[str], None], parent=None) -> None:
        super().__init__(parent)
        self.redraw, self.message = redraw, message
        self.refs: Dict[str, Tuple[Tuple, np.ndarray, np.ndarray]] = {}        # 種類 → (設定, t, z)
        self.subtract = ""                                                     # 圖上減哪一種（"" = 不減）
        self.now: Optional[Tuple[Tuple, np.ndarray, np.ndarray]] = None         # 最近讀到的（還沒減的）
        self.button = QtWidgets.QPushButton()
        self.button.setObjectName("waveReference")
        self.button.setToolTip("把現在的波形記成參考，圖上減掉它（只影響畫面，不改存檔）：\n"
                               "・沒有 YIG：磁場移開時的波形。減掉 → 只剩 YIG 輻射出來的部分，衰減擬合也用減完的\n"
                               "・只有漏訊：循環器接樣品的 port 改接 50 Ω。減掉 → 樣品真正的反射\n"
                               "「脈衝判讀」會自己用這兩條參考。改過頻率、波形或時間設定之後要重新記")
        self.menu = QtWidgets.QMenu(self.button)
        self.menu.aboutToShow.connect(self._fill)
        self.button.setMenu(self.menu)
        self._label()

    def _fill(self) -> None:
        self.menu.clear()
        for k, name in REF_NAMES.items():
            a = self.menu.addAction(f"把現在的波形記成：{name}", lambda k=k: self.store(k))
            a.setEnabled(self.now is not None)
        self.menu.addSeparator()
        group = QtGui.QActionGroup(self.menu)
        for k, text in (("", "圖上不減"), *((k, f"圖上減掉：{n}") for k, n in REF_NAMES.items())):
            a = self.menu.addAction(text, lambda k=k: self.set_subtract(k))
            a.setCheckable(True)
            a.setChecked(k == self.subtract)
            a.setEnabled(not k or k in self.refs)
            group.addAction(a)
        self.menu.addSeparator()
        a = self.menu.addAction("清除參考", self.clear)
        a.setEnabled(bool(self.refs))

    def _label(self) -> None:
        short = {"": "", NO_YIG: "：減沒有 YIG", LEAK: "：減漏訊"}[self.subtract]
        self.button.setText(f"參考{short}")
        self.button.setStyleSheet(f"color:{theme.c('accent')};" if self.subtract else "")

    def store(self, kind: str) -> None:
        if self.now is None:
            return
        self.refs[kind] = self.now
        self.message(f"已記下參考：{REF_NAMES[kind]}（波形平均越多，參考的雜訊越小）")
        self.set_subtract(kind)

    def set_subtract(self, kind: str) -> None:
        self.subtract = kind if kind in self.refs else ""
        self._label()
        self.redraw()

    def clear(self) -> None:
        self.refs.clear()
        self.set_subtract("")

    def get(self, kind: str) -> Optional[np.ndarray]:
        """跟現在的設定相同才給。"""
        ref = self.refs.get(kind)
        if ref is None or self.now is None or ref[0] != self.now[0] or ref[1].shape != self.now[1].shape \
                or not np.allclose(ref[1], self.now[1], rtol=0, atol=1e-10):
            return None
        return ref[2]

    def apply(self, sig: Tuple, t: np.ndarray, z: np.ndarray) -> np.ndarray:
        """讀到新的一條 → 圖上要畫的。"""
        self.now = (sig, np.asarray(t, float), np.asarray(z))
        if not self.subtract:
            return z
        ref = self.get(self.subtract)
        if ref is None:
            self.message("頻率、波形或時間設定改過了，參考不能用：先不減，請重新記一次參考")
            self.set_quiet("")
            return z
        return self.now[2] - ref

    def set_quiet(self, kind: str) -> None:
        self.subtract = kind
        self._label()


class _Reader(QtCore.QObject):
    """按鈕 ＋ 一行結果（每讀一次重算）。"""

    def __init__(self, text: str, name: str, tip: str, parent=None) -> None:
        super().__init__(parent)
        self.button = QtWidgets.QPushButton(text)
        self.button.setObjectName(name + "Button")
        self.button.setCheckable(True)
        self.button.setToolTip(tip)
        self.button.toggled.connect(self._toggled)
        self.row = QtWidgets.QWidget()
        self.lay = QtWidgets.QHBoxLayout(self.row)
        self.lay.setContentsMargins(2, 0, 2, 0)
        self.label = QtWidgets.QLabel()
        self.label.setObjectName(name + "Result")
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lay.addWidget(self.label, 1)
        self.row.hide()
        self.result: Any = None

    @property
    def on(self) -> bool:
        return self.button.isChecked()

    def set_available(self, on: bool) -> None:
        self.button.setVisible(on)
        if not on:
            self.button.setChecked(False)

    def _toggled(self, on: bool) -> None:
        self.row.setVisible(on)
        self.refresh() if on else self.clear()

    def clear(self) -> None:
        self.result = None

    def refresh(self) -> None:
        raise NotImplementedError

    def show_text(self, lines: Tuple[str, ...], bad: bool = False) -> None:
        self.label.setText("　".join(lines))
        self.label.setStyleSheet(f"color:{theme.c('warn')};" if bad else "")


class PulseRead(_Reader):
    """「脈衝判讀」：從送出與收到的波形算出載波附近的 S(f) 與零點。"""

    def __init__(self, refs: WaveReference, parent=None) -> None:
        super().__init__("脈衝判讀", "pulseRead",
                         "從脈衝的形狀變化算出載波附近的 S(f)，找最近的兩個零點、相距多少\n"
                         "・送高斯、線性上升或掃頻脈衝（「編輯波形」→ 範本「EP 高斯」「EP 線性上升」「掃頻脈衝」）\n"
                         "・先用「參考」記下「沒有 YIG」的波形會準很多；有循環器漏訊再記一條「只有漏訊」", parent)
        self.refs = refs
        self.b_plot = QtWidgets.QPushButton("S(f) 圖…")
        self.b_plot.setToolTip("另開視窗畫 |S(f)|、擬合曲線與零點的位置")
        self.b_plot.clicked.connect(self.open_plot)
        self.lay.addWidget(self.b_plot)
        self.window: Optional[ResponseWindow] = None
        self._free_at = 0.0
        self._later = QtCore.QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self.refresh)

    def refresh(self) -> None:
        """即時圖更新得比計算快時略過幾條（一次約 0.05–0.1 秒），留時間給畫面；最後一條一定會算。"""
        if not self.on or self.refs.now is None:
            return
        wait = self._free_at - time.monotonic()
        if wait > 0:
            self._later.start(int(wait * 1000) + 1)
            return
        t0 = time.monotonic()
        self._compute()
        self._free_at = time.monotonic() + 3 * (time.monotonic() - t0)

    def _compute(self) -> None:
        sig, t, z = self.refs.now
        s = dict(zip(SIG_KEYS, sig))
        bare, leak = self.refs.get(NO_YIG), self.refs.get(LEAK)
        if leak is not None:
            z = z - leak
            bare = bare - leak if bare is not None else None
        try:
            env = envelope(str(s["waveform"]), float(s["pulse_length"]))
            start = float(s.get("record_start") or 0.0)
            if start > 0 and bare is None:
                raise pulse_response.ResponseFailed("記錄起點要是 0（要看得到整個脈衝）")
            self.result = pulse_response.analyze(t, z, env, bare)
        except (LabControlError, TypeError, ValueError) as e:
            self.result = None
            self.show_text((f"⚠ {e}",), True)
            return
        used = ["沒有 YIG 的參考" if bare is not None else "", "已扣漏訊" if leak is not None else ""]
        used = "、".join(u for u in used if u) or "沒有參考：用設定的脈衝形狀估，漏訊與線路沒有扣"
        self.show_text(pulse_response.summary(self.result) + (f"〔{used}〕",))
        if self.window is not None:
            self.window.show_response(self.result)

    def open_plot(self) -> None:
        if self.window is None:
            self.window = ResponseWindow(self.button.window())
            self.window.destroyed.connect(self._gone)
        self.window.show()
        self.window.raise_()
        if self.result is not None:
            self.window.show_response(self.result)

    def _gone(self, *_a: Any) -> None:
        self.window = None


class ResponseWindow(QtWidgets.QDialog):
    """|S(f)|（dB）、擬合、零點。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("脈衝判讀：載波附近的 S(f)")
        self.resize(620, 420)
        v = QtWidgets.QVBoxLayout(self)
        self.pw = pg.PlotWidget()
        self.pw.setBackground(theme.c("panel"))
        self.pw.setLabel("bottom", "相對載波頻率 (MHz)")
        self.pw.setLabel("left", "|S| (dB)")
        self.pw.showGrid(x=True, y=True, alpha=0.2)
        self.pw.addLegend(offset=(-10, 10))
        self.data = self.pw.plot([], [], name="量到的", pen=None, symbol="o", symbolSize=5, symbolPen=None,
                                 symbolBrush=pg.mkBrush(theme.c("curve")))
        self.fit = self.pw.plot([], [], name="擬合", pen=pg.mkPen(theme.c("orange"), width=2))
        v.addWidget(self.pw, 1)
        self.text = QtWidgets.QLabel()
        self.text.setWordWrap(True)
        v.addWidget(self.text)
        self.marks: List[Any] = []

    def show_response(self, r: pulse_response.Response) -> None:
        def db(s: np.ndarray) -> np.ndarray:
            return 20 * np.log10(np.maximum(np.abs(s), 1e-12))
        self.data.setData(r.f / 1e6, db(r.s))
        self.fit.setData(*((r.f / 1e6, db(r.fit)) if r.fit is not None else ([], [])))
        for m in self.marks:
            self.pw.removeItem(m)
        half = float(np.abs(r.f).max())
        self.marks = []
        for k, z in enumerate(r.zeros):
            if abs(z.real) < half:
                line = pg.InfiniteLine(z.real / 1e6, pen=pg.mkPen(theme.c("muted"), width=1.2, style=Qt.PenStyle.DashLine),
                                       label=f"零點 {k + 1}", labelOpts={"position": 0.92 - 0.08 * k, "color": theme.c("muted")})
                self.pw.addItem(line)
                self.marks.append(line)
        self.text.setText("\n".join(pulse_response.summary(r)))


class CombRead(_Reader):
    """「找梳齒」：頻譜上高過雜訊底的線、是不是等間隔。plots：即時圖；setting(key)：目前的設定值（SI）。"""

    def __init__(self, plots: TracePlots, setting: Callable[[str], Optional[float]], parent=None) -> None:
        super().__init__("找梳齒", "combRead", "找出高過雜訊底的譜線，看是不是等間隔（頻率梳）：幾根、間隔多少、最強的在哪裡\n"
                                            "解析度 (RBW) 要比間隔小 5 倍以上，頻譜平均 10 次以上才準", parent)
        self.plots, self.setting = plots, setting
        self._marks: List[Tuple[Any, Any]] = []

    def clear(self) -> None:
        super().clear()
        for vb, it in self._marks:
            try:
                vb.removeItem(it)
            except (RuntimeError, AttributeError):             # 圖已經重建
                pass
        self._marks = []

    def refresh(self) -> None:
        if not self.on or self.plots.last is None:
            return
        _tr, x, data, _unit = self.plots.last[:4]
        src = next((s for s in self.plots.sources_used() if s in self.plots.power_sources), None)
        z = data.get(src) if isinstance(data, dict) else data
        rbw = self.setting("rbw")
        if src is None or z is None or np.size(z) != np.size(x) or not rbw:
            return
        r = spectrum.find_comb(np.asarray(x, float), np.abs(np.asarray(z)) ** 2, rbw, int(self.setting("spec_averages") or 1))
        self.clear()
        self.result = r
        for g in self.plots.groups:                            # 找到的線在圖上標一個小三角
            for k in g:
                if k == f"{src}:dbm" and r.lines:
                    c = self.plots.cell_for(k)
                    vb = c.canvas.series_vb(k)
                    pts = pg.ScatterPlotItem([f for f, _p in r.lines], [10 * np.log10(max(p, 1e-30)) + 2 for _f, p in r.lines],
                                             symbol="t", size=9, pen=None,
                                             brush=[pg.mkBrush(theme.c("ok" if i in r.teeth else "warn")) for i in range(len(r.lines))])
                    vb.addItem(pts, ignoreBounds=True)
                    self._marks.append((vb, pts))
        self.show_text(spectrum.summary(r))
