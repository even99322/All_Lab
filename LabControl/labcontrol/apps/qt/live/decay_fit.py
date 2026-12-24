"""時域即時圖的「衰減擬合」：每讀一次就擬合脈衝結束後的衰減，顯示 τ、κ/2π、Q 與共振離載波多遠。

「自動」依資料選一個模態、兩個模態（兩顆 YIG 耦合、腔＋YIG）或兩個極點重合的形狀；兩個模態多顯示分裂與能量
來回一次的時間。擬合的範圍自動抓脈衝結束後那一段（畫成一塊淺色區域），也可以拖區域的邊自己選；擬合的曲線用虛線疊在
振幅、I、Q、功率的圖上。計算在 core/ringdown.py。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt

from ....core import ringdown
from .. import theme
from .traces import TracePlots, is_polar, key_fmt, key_src, view_data, x_kind

#: 擬合曲線疊在哪些格式上
DRAW_ON = ("amp", "i", "q", "pow")


class DecayFit(QtCore.QObject):
    """plots：即時圖；pulse：脈衝有多長（秒，不知道 → None）；carrier：載波頻率（Hz）。"""

    def __init__(self, plots: TracePlots, pulse: Callable[[], Optional[float]], carrier: Callable[[], float], parent=None) -> None:
        super().__init__(parent)
        self.plots, self.pulse, self.carrier = plots, pulse, carrier
        self.button = QtWidgets.QPushButton("τ 衰減擬合")
        self.button.setObjectName("decayFitButton")
        self.button.setCheckable(True)
        self.button.setToolTip("擬合脈衝結束後的指數衰減：τ、光子壽命 1/κ、κ/2π（= S21 的線寬）、Q、共振頻率離載波多遠\n"
                               "範圍自動抓；拖淺色區域的邊可以自己選，按「範圍改回自動」復原")
        self.button.toggled.connect(self._toggled)
        self.row = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(self.row)
        h.setContentsMargins(2, 0, 2, 0)
        self.label = QtWidgets.QLabel()
        self.label.setObjectName("decayFitResult")
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(self.label, 1)
        self.model = QtWidgets.QComboBox()
        self.model.setObjectName("decayFitModel")
        for k, name in ringdown.MODELS.items():
            self.model.addItem(name, k)
        self.model.setToolTip("自動：資料看得出兩個模態才用兩個模態\n一個模態：單一指數\n兩個模態：兩個頻率、兩個 τ，加上分裂")
        self.model.currentIndexChanged.connect(lambda _i: self.refresh())
        h.addWidget(self.model)
        self.b_auto = QtWidgets.QPushButton("範圍改回自動")
        self.b_auto.setToolTip("擬合範圍改回自動（脈衝結束後那一段）")
        self.b_auto.clicked.connect(self.set_auto)
        h.addWidget(self.b_auto)
        self.row.hide()
        self.range: Optional[Tuple[float, float]] = None      # 使用者拖過的範圍；None = 自動
        self.result: Optional[Union[ringdown.Ringdown, ringdown.TwoModes]] = None
        self._items: List[Tuple[Any, Any]] = []                # (ViewBox, 圖上的東西)
        self._regions: List[Any] = []
        self._where: Any = None                                # 畫在哪幾張圖上（分組改了就重畫）
        self._moving = False

    @property
    def on(self) -> bool:
        return self.button.isChecked()

    def set_available(self, on: bool) -> None:
        self.button.setVisible(on)
        if not on:
            self.button.setChecked(False)

    def _toggled(self, on: bool) -> None:
        self.row.setVisible(on)
        if on:
            self.refresh()
        else:
            self._clear()

    def set_auto(self) -> None:
        self.range = None
        self.refresh()

    # ---- 圖上的區域與擬合曲線 ------------------------------------------------------------------
    def _clear(self) -> None:
        for vb, it in self._items:
            try:
                vb.removeItem(it)
            except (RuntimeError, AttributeError):             # 圖已經重建
                pass
        self._items, self._regions, self._where = [], [], None

    def _cells(self) -> List[Any]:
        """橫軸是時間的圖。"""
        return [self.plots.cell_for(g[0]) for g in self.plots.groups if not is_polar(g[0]) and not x_kind(g[0])]

    def _build(self) -> Dict[str, Any]:
        cells = self._cells()
        where = [(id(c), tuple(c.keys)) for c in cells]
        if where != self._where:
            self._clear()
            self._where = where
            self._curves: Dict[str, Any] = {}
            for c in cells:
                col = theme.qc("ok")
                col.setAlpha(28)
                r = pg.LinearRegionItem(brush=pg.mkBrush(col), pen=pg.mkPen(theme.c("ok"), width=1.2))
                r.setZValue(-5)
                r.sigRegionChanged.connect(lambda r=r: self._dragged(r, False))
                r.sigRegionChangeFinished.connect(lambda r=r: self._dragged(r, True))
                c.canvas.vb.addItem(r, ignoreBounds=True)
                self._items.append((c.canvas.vb, r))
                self._regions.append(r)
                for k in c.keys:
                    if key_fmt(k) in DRAW_ON:
                        vb = c.canvas.series_vb(k)
                        it = pg.PlotDataItem([], [], pen=pg.mkPen(theme.c("text"), width=1.6, style=Qt.PenStyle.DashLine))
                        it.setZValue(5)
                        vb.addItem(it, ignoreBounds=True)
                        self._items.append((vb, it))
                        self._curves[k] = it
        return self._curves

    def _dragged(self, region: Any, done: bool) -> None:
        if self._moving:
            return
        self.range = tuple(float(v) for v in region.getRegion())
        self.refresh()

    # ---- 擬合 ----------------------------------------------------------------------------
    def refresh(self) -> None:
        """用圖上現在的資料再擬合一次（每讀到新的一條、拖了範圍時呼叫）。"""
        if not self.on or self.plots.last is None:
            return
        _tr, x, data, unit = self.plots.last[:4]
        src = next((key_src(k) for k in self.plots.views if key_src(k) in self.plots.time_sources), None)
        z = data.get(src) if isinstance(data, dict) else data
        if unit != "s" or z is None or np.size(z) != np.size(x) or np.size(z) < ringdown.MIN_POINTS:
            return
        x, z = np.asarray(x, float), np.asarray(z)
        t0, t1 = self.range or (ringdown.tail_start(x, z, self.pulse()), float(x[-1]))
        curves = self._build()
        self._moving = True
        for r in self._regions:
            r.setRegion((t0, t1))
        self._moving = False
        self.b_auto.setEnabled(self.range is not None)
        try:
            self.result = ringdown.best(x, z, t0, t1, self.model.currentData())
        except ringdown.FitFailed as e:
            self.result = None
            self.label.setText(f"⚠ {e}")
            self.label.setStyleSheet(f"color:{theme.c('warn')};")
            for it in curves.values():
                it.setData([], [])
            return
        tt = np.linspace(self.result.t0, self.result.t1, 300)
        fit = self.result.curve(tt)
        for k, it in curves.items():
            it.setData(*view_data(key_fmt(k), tt, fit))
        self.label.setText("　".join(ringdown.summary(self.result, self.carrier())))
        self.label.setToolTip(f"擬合範圍 {self.result.t0 * 1e6:.4g}–{self.result.t1 * 1e6:.4g} µs，R² = {self.result.r2:.4f}\n"
                              "± 是擬合的標準誤差；載波越接近共振、波形平均越多，結果越準")
        self.label.setStyleSheet("")
