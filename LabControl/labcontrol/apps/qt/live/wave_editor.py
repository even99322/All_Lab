"""SHFQC+ 的「脈衝波形」：編輯視窗、輸入欄（尾端 ✎ 開編輯視窗）、縮圖。

波形是一行描述（core/waveform.py）。編輯視窗用表格一段一段編，右邊立刻畫出送出的 I / Q / 振幅與頻譜，
下面顯示用了幾點（最多 4096 點 = 2.048 µs）；公式與匯入 CSV（跟 LabOne 同格式）也可以。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....core import waveform as wf
from ....core.errors import ConfigError, LabControlError
from ....core.units import parse_quantity
from ....paths import lab_path
from .. import theme

#: 表格的欄
COLS = ("種類", "長度 (ns)", "振幅 (0–1)", "相位 (°)", "頻偏 (MHz)", "其他")
KIND, LEN, AMP, PHASE, FREQ, EXTRA = range(6)
CURVES = (("振幅", "muted"), ("I", "curve"), ("Q", "orange"))


def seconds(text: Any) -> float:
    """「脈衝長度」欄位的文字 → 秒；看不懂 → 2 µs（只用來預覽）。"""
    try:
        return max(parse_quantity(text, "us"), 1 / wf.FS)
    except (LabControlError, TypeError, ValueError):
        return 2e-6


def envelope(text: str, length_s: float) -> np.ndarray:
    """跟 driver 一樣的上限：沒編輯過的方波可以超過 4096 點。"""
    return wf.compile_waveform(text, length_s, 1 << 17 if wf.is_plain_square(wf.parse(text)) else wf.MAX_POINTS)


class MyWaveforms:
    """LAB/waveforms.json：自己存的波形 {名稱: 描述}。"""

    def __init__(self) -> None:
        self.path = lab_path("waveforms.json")

    def load(self) -> Dict[str, str]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(k): v for k, v in d.items() if isinstance(v, str)}
        except (OSError, ValueError, AttributeError):
            return {}

    def save(self, items: Dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


class WavePreview(QtWidgets.QWidget):
    """縮圖：振幅（填色）＋ I、Q；點一下開編輯視窗。"""

    clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.wave: Optional[np.ndarray] = None
        self.text = ""
        self.setMinimumSize(120, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)

    def show_wave(self, text: str, length_s: float) -> None:
        try:
            self.wave = envelope(text, length_s)
            self.text = f"{wf.describe(text, length_s)}　{self.wave.size} 點"
        except LabControlError as e:
            self.wave, self.text = None, str(e)
        self.setToolTip(self.text)
        self.update()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        return QtCore.QSize(220, 48)

    def mouseReleaseEvent(self, ev) -> None:  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QtGui.QPen(theme.qc("border")))
        p.setBrush(theme.qc("plot_bg"))
        p.drawRoundedRect(r, 6, 6)
        if self.wave is None:
            p.setPen(theme.qc("err"))
            p.drawText(r.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.text)
            return
        y = np.concatenate([[0], self.wave, [0]])
        y = y[np.linspace(0, y.size - 1, min(y.size, 600)).astype(int)]
        box = r.adjusted(8, 6, -8, -6)
        xs = np.linspace(box.left(), box.right(), y.size)
        low = 0.0 if min(y.real.min(), y.imag.min()) > -1e-3 else -1.0

        def line(v: np.ndarray) -> QtGui.QPainterPath:
            path = QtGui.QPainterPath()
            ys = box.bottom() - (v - low) / (1 - low) * box.height()
            path.moveTo(xs[0], ys[0])
            for a, b in zip(xs[1:], ys[1:]):
                path.lineTo(a, b)
            return path
        area = line(np.abs(y))
        base = box.bottom() - (0 - low) / (1 - low) * box.height()
        area.lineTo(xs[-1], base)
        area.lineTo(xs[0], base)
        fill = theme.qc("curve")
        fill.setAlpha(45)
        p.fillPath(area, fill)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if np.abs(y.imag).max() > 1e-9:
            p.setPen(QtGui.QPen(theme.qc("orange"), 1.2))
            p.drawPath(line(y.imag))
        p.setPen(QtGui.QPen(theme.qc("curve"), 1.4))
        p.drawPath(line(y.real))


class WaveEdit(QtWidgets.QLineEdit):
    """波形描述的輸入欄：可以直接打，尾端 ✎ 開編輯視窗。length：回傳「脈衝長度」（秒）的函式。"""

    chosen = pyqtSignal()                    # 在編輯視窗按了套用（textEdited / editingFinished 也會發）

    def __init__(self, text: str = "", length: Optional[Callable[[], float]] = None, parent=None) -> None:
        super().__init__(parent)
        self.setMaxLength(1 << 20)           # 匯入的取樣點也放在描述裡
        self.setText(text)
        self.length = length or (lambda: 2e-6)
        self.setPlaceholderText(wf.DEFAULT)
        icon = QtGui.QPixmap(32, 32)
        icon.fill(Qt.GlobalColor.transparent)
        p = QtGui.QPainter(icon)
        f = QtGui.QFont(self.font())
        f.setPixelSize(24)
        p.setFont(f)
        p.setPen(theme.qc("accent"))
        p.drawText(icon.rect(), Qt.AlignmentFlag.AlignCenter, "✎")
        p.end()
        act = self.addAction(QtGui.QIcon(icon), QtWidgets.QLineEdit.ActionPosition.TrailingPosition)
        act.setToolTip("編輯波形…")
        act.triggered.connect(self.open_editor)

    def setText(self, text: Optional[str]) -> None:  # noqa: N802
        super().setText(text or "")
        self.setCursorPosition(0)

    def choose(self, text: str) -> None:
        self.setText(text)
        self.textEdited.emit(text)
        self.editingFinished.emit()
        self.chosen.emit()

    def open_editor(self) -> None:
        d = WaveEditor(self.text(), self.length(), self.window())
        if d.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.choose(d.text())


class WaveField(QtWidgets.QWidget):
    """縮圖＋描述＋「編輯波形…」：即時面板與量測方塊的設定用。"""

    chosen = pyqtSignal()
    edited = pyqtSignal()

    def __init__(self, text: str = "", length: Optional[Callable[[], float]] = None, parent=None) -> None:
        super().__init__(parent)
        self.edit = WaveEdit(text, length)
        self.preview = WavePreview()
        self.button = QtWidgets.QPushButton("編輯波形…")
        self.button.setObjectName("editWaveform")
        self.button.setToolTip("用表格一段一段編（方波、高斯、公式、匯入 CSV…），最多 4096 點")
        g = QtWidgets.QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(4)
        g.addWidget(self.preview, 0, 0, 1, 2)
        g.addWidget(self.edit, 1, 0)
        g.addWidget(self.button, 1, 1)
        g.setColumnStretch(0, 1)
        self.button.clicked.connect(self.edit.open_editor)
        self.preview.clicked.connect(self.edit.open_editor)
        self.edit.textEdited.connect(lambda _t: (self.refresh(), self.edited.emit()))
        self.edit.chosen.connect(self.chosen.emit)
        self.refresh()

    def text(self) -> str:
        return self.edit.text()

    def setText(self, text: Optional[str]) -> None:  # noqa: N802 — 跟 QLineEdit 一樣用
        self.edit.setText(text)
        self.refresh()

    def setStyleSheet(self, css: str) -> None:  # noqa: N802 — 「還沒套用」的框只畫在輸入欄
        self.edit.setStyleSheet(css)

    def refresh(self) -> None:
        self.preview.show_wave(self.edit.text(), self.edit.length())


class _Spin(QtWidgets.QDoubleSpinBox):
    """不顯示多餘的 0（1、0.5、12.5），表格才看得清楚。"""

    def textFromValue(self, v: float) -> str:  # noqa: N802
        return f"{v:.{self.decimals()}f}".rstrip("0").rstrip(".") or "0"


class WaveEditor(QtWidgets.QDialog):
    """編輯視窗。text() = 編好的描述。"""

    def __init__(self, text: str, length_s: float, parent=None) -> None:
        super().__init__(parent)
        self.length_s = float(length_s)
        self.wave: Optional[np.ndarray] = None
        self._loading = False
        self._segs: List[wf.Segment] = []
        self.mine = MyWaveforms()
        self.setWindowTitle("編輯脈衝波形")
        self.resize(1040, 620)
        v = QtWidgets.QVBoxLayout(self)
        v.setSpacing(8)

        # ---- 範本 ----
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        lab = QtWidgets.QLabel("範本")
        lab.setProperty("role", "muted")
        row.addWidget(lab)
        self.preset_buttons: List[QtWidgets.QPushButton] = []
        for name, doc, t in wf.PRESETS:
            b = QtWidgets.QPushButton(name)
            b.setToolTip(f"{doc}\n{t}")
            b.clicked.connect(lambda _c, t=t: self.set_text(t))
            row.addWidget(b)
            self.preset_buttons.append(b)
        row.addStretch(1)
        self.b_mine = QtWidgets.QPushButton("我的波形 ▾")
        self.b_mine.setToolTip("自己存的波形（只存在這台電腦；方案與資料檔裡的波形不受影響）")
        self.b_mine.clicked.connect(self._mine_menu)
        self.b_file = QtWidgets.QPushButton("匯入 / 匯出 ▾")
        self.b_file.setToolTip("CSV：一行一點（0.5 ns），寫 0.5、0.5+0.5j，或 I, Q 兩欄；跟 LabOne 的 envelope 檔相同")
        self.b_file.clicked.connect(self._file_menu)
        row.addWidget(self.b_mine)
        row.addWidget(self.b_file)
        v.addLayout(row)

        # ---- 表格 | 圖 ----
        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        left = QtWidgets.QWidget()
        lv = QtWidgets.QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        for i, tip in enumerate(("這一段的形狀", "幾 ns（一點 0.5 ns）。寫 L = 用「脈衝長度」，也可以寫 L/2、0.5*L；\n用 L 的長度可以在流程圖裡掃描",
                                 "1 = 參數設置的功率；0.5 = 電壓一半（−6 dB）", "這一段的相位", "相對載波（中心頻率）偏多少 MHz",
                                 "每種形狀自己的設定：高斯的 σ、平頂高斯的上升時間、斜坡的結束振幅、公式")):
            self.table.horizontalHeaderItem(i).setToolTip(tip)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setDefaultSectionSize(34)
        hh = self.table.horizontalHeader()
        for i, w in enumerate((104, 74, 84, 66, 90)):
            self.table.setColumnWidth(i, w)
        hh.setStretchLastSection(True)
        lv.addWidget(self.table, 1)
        row = QtWidgets.QHBoxLayout()
        self.b_add = QtWidgets.QPushButton("＋ 加一段")
        menu = QtWidgets.QMenu(self.b_add)
        for k, (name, _own) in wf.KINDS.items():
            if k != "data":
                menu.addAction(name, lambda k=k: self.add_segment(k))
        self.b_add.setMenu(menu)
        row.addWidget(self.b_add)
        self.b_copy, self.b_up, self.b_down, self.b_del = (QtWidgets.QPushButton(t) for t in ("複製", "↑", "↓", "刪除"))
        for b, fn, tip in ((self.b_copy, self.copy_segment, "在下面加一段一樣的"), (self.b_up, lambda: self.move_segment(-1), "往前移"),
                           (self.b_down, lambda: self.move_segment(1), "往後移"), (self.b_del, self.delete_segment, "刪掉選的這一段")):
            b.clicked.connect(lambda _c, fn=fn: fn())
            b.setToolTip(tip)
            row.addWidget(b)
        row.addStretch(1)
        lv.addLayout(row)
        split.addWidget(left)
        right = QtWidgets.QWidget()
        rv = QtWidgets.QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        self.plot, self.curves = self._make_plot("送出的波形", "時間", "µs", "振幅", CURVES)
        self.fft_plot, (self.fft_curve,) = self._make_plot("頻譜（相對載波）", "頻偏", "MHz", "dB", (("頻譜", "curve"),))
        self.fft_plot.setYRange(-60, 3)
        rv.addWidget(self.plot, 3)
        rv.addWidget(self.fft_plot, 2)
        split.addWidget(right)
        split.setSizes([600, 420])
        v.addWidget(split, 1)

        # ---- 文字與狀態 ----
        row = QtWidgets.QHBoxLayout()
        lab = QtWidgets.QLabel("文字格式")
        lab.setProperty("role", "muted")
        lab.setToolTip("表格的內容寫成一行，存在方案與資料檔裡。可以直接改或貼上，例如\n"
                       "square(200); zero(100); gauss(200, amp=0.5, sigma=40)")
        row.addWidget(lab)
        self.line = QtWidgets.QLineEdit()
        self.line.setObjectName("waveText")
        self.line.setMaxLength(1 << 20)
        self.line.textEdited.connect(self._text_edited)
        row.addWidget(self.line, 1)
        v.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, wf.MAX_POINTS)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(120, 8)
        row.addWidget(self.bar)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName("waveStatus")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        bb = QtWidgets.QDialogButtonBox()
        self.b_ok = bb.addButton("套用", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.b_ok.setProperty("primary", True)
        bb.addButton("取消", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)

        self.table.itemSelectionChanged.connect(self._show_buttons)
        self.set_text(text or wf.DEFAULT)

    @staticmethod
    def _make_plot(title: str, x: str, unit: str, y: str, curves) -> tuple:
        pw = pg.PlotWidget()
        pw.setTitle(title, size="9pt")
        pw.setLabel("bottom", f"{x} ({unit})")
        pw.setLabel("left", y)
        pw.showGrid(x=True, y=True, alpha=0.25)
        pw.setMenuEnabled(False)
        if len(curves) > 1:
            pw.addLegend(offset=(-8, 2), colCount=len(curves))
        out = [pw.plot([], [], name=name, pen=pg.mkPen(theme.c(col), width=1.5)) for name, col in curves]
        theme.style_plot(pw, *zip(out, (col for _n, col in curves)))
        return pw, out

    # ---- 描述 ↔ 表格 ---------------------------------------------------------------------
    def text(self) -> str:
        return self.line.text().strip() or wf.DEFAULT

    def set_text(self, text: str) -> None:
        """範本 / 我的波形 / 打開時：表格跟著換。看不懂的描述留在文字欄，讓使用者改。"""
        self.line.setText(text)
        self.line.setCursorPosition(0)
        self._text_edited(text)

    def _text_edited(self, text: str) -> None:
        try:
            self._fill(wf.parse(text))
        except ConfigError as e:
            self._show_error(str(e))
            return
        self.refresh()

    def _fill(self, segs: List[wf.Segment], select: Optional[int] = None) -> None:
        self._segs = segs
        self._loading = True
        try:
            self.table.setRowCount(0)
            self.table.setRowCount(len(segs))
            for i, s in enumerate(segs):
                self._fill_row(i, s)
        finally:
            self._loading = False
        self.table.selectRow(min(select or 0, len(segs) - 1))
        self._show_buttons()

    def _fill_row(self, i: int, s: wf.Segment) -> None:
        kind = QtWidgets.QComboBox()
        for k, (name, _own) in wf.KINDS.items():
            if k != "data" or s.kind == "data":
                kind.addItem(name, k)
        kind.setCurrentIndex(kind.findData(s.kind))
        kind.currentIndexChanged.connect(lambda _i, s=s, w=kind: self._kind_changed(s, w.currentData()))
        self.table.setCellWidget(i, KIND, kind)
        length = QtWidgets.QLineEdit(wf.num_text(s.length) if s.kind != "data" else f"{float(s.length) / 2:g}")
        length.setEnabled(s.kind != "data")
        length.textEdited.connect(lambda t, s=s: self._change(s, "length", t))
        self.table.setCellWidget(i, LEN, length)
        for col, key, lo, hi, dec, step in ((AMP, "amp", 0, 1, 4, 0.05), (PHASE, "phase", -360, 360, 2, 15),
                                            (FREQ, "freq", -500, 500, 4, 1)):
            w = _Spin()
            w.setDecimals(dec)
            w.setRange(lo, hi)
            w.setSingleStep(step)
            w.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
            w.setValue(float(getattr(s, key)))
            w.setEnabled(s.kind != "zero")
            w.valueChanged.connect(lambda x, s=s, key=key: self._change(s, key, float(x)))
            self.table.setCellWidget(i, col, w)
        own = [(k, lab) for k, (lab, _d) in wf.KINDS[s.kind][1].items()]
        if own:
            box = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(box)
            h.setContentsMargins(4, 0, 0, 0)
            h.setSpacing(4)
            for k, name in own:
                h.addWidget(QtWidgets.QLabel(name.split("（")[0]))
                e = QtWidgets.QLineEdit(wf.num_text(s.extra.get(k)))
                e.setObjectName(f"extra:{k}")
                e.setToolTip(name)
                e.textEdited.connect(lambda t, s=s, k=k: self._change_extra(s, k, t))
                h.addWidget(e, 1)
            self.table.setCellWidget(i, EXTRA, box)

    @staticmethod
    def _number(text: str) -> Any:
        try:
            return float(text)
        except ValueError:
            return text.strip() or "0"

    def _change(self, s: wf.Segment, key: str, value: Any) -> None:
        if not self._loading:
            setattr(s, key, self._number(value) if isinstance(value, str) else value)
            self._from_table()

    def _change_extra(self, s: wf.Segment, key: str, text: str) -> None:
        if not self._loading:
            s.extra[key] = text if key == "f" else self._number(text)
            self._from_table()

    def _kind_changed(self, s: wf.Segment, kind: str) -> None:
        if self._loading or kind == s.kind:
            return
        if s.kind == "data":
            s.length = float(s.length) / 2                    # 點 → ns
        s.kind, s.extra = kind, {k: d for k, (_l, d) in wf.KINDS[kind][1].items()}
        i = next(i for i, x in enumerate(self._segs) if x is s)        # 內容一樣的兩段也要分得出來
        QtCore.QTimer.singleShot(0, lambda: self._refill(i))   # 等下拉選單自己的事件結束再換掉它
        self._from_table()

    def _refill(self, select: int) -> None:
        self._fill(self._segs, select)

    def _from_table(self) -> None:
        self.line.setText(wf.to_text(self._segs))
        self.line.setCursorPosition(0)
        self.refresh()

    # ---- 加 / 移 / 刪 ----------------------------------------------------------------------
    def _row(self) -> int:
        r = self.table.currentRow()
        return r if 0 <= r < len(self._segs) else len(self._segs) - 1

    def _insert(self, at: int, seg: wf.Segment) -> None:
        self._segs.insert(at, seg)
        self._fill(self._segs, at)
        self._from_table()

    def add_segment(self, kind: str) -> None:
        self._insert(self._row() + 1, wf.Segment(kind, 200.0, extra={k: d for k, (_l, d) in wf.KINDS[kind][1].items()}))

    def copy_segment(self) -> None:
        s = self._segs[self._row()]
        self._insert(self._row() + 1, wf.Segment(s.kind, s.length, s.amp, s.phase, s.freq, dict(s.extra)))

    def move_segment(self, d: int) -> None:
        i, j = self._row(), self._row() + d
        if 0 <= j < len(self._segs):
            self._segs[i], self._segs[j] = self._segs[j], self._segs[i]
            self._fill(self._segs, j)
            self._from_table()

    def delete_segment(self) -> None:
        if len(self._segs) > 1:
            i = self._row()
            del self._segs[i]
            self._fill(self._segs, max(0, i - 1))
            self._from_table()

    def _show_buttons(self) -> None:
        i, n = self._row(), len(self._segs)
        self.b_up.setEnabled(i > 0)
        self.b_down.setEnabled(i < n - 1)
        self.b_del.setEnabled(n > 1)

    # ---- 預覽 ----------------------------------------------------------------------------
    def refresh(self) -> None:
        text = self.text()
        try:
            y = envelope(text, self.length_s)
        except LabControlError as e:
            self._show_error(str(e))
            try:                                              # 太長也畫出來，看得到要縮哪一段
                y = wf.compile_waveform(text, self.length_s, 1 << 17)
            except LabControlError:
                y = np.zeros(0, complex)
            self._draw(y)
            self.bar.setValue(min(y.size, wf.MAX_POINTS))
            return
        self.wave = y
        self._draw(y)
        self.bar.setValue(min(y.size, wf.MAX_POINTS))
        long = y.size > wf.MAX_POINTS
        note = "（沒編輯過的方波可以超過 4096 點）" if long else f" / {wf.MAX_POINTS} 點"
        uses = "" if not wf.uses_length(wf.parse(text)) else f" · L = 脈衝長度 = {self.length_s * 1e6:.6g} µs"
        self.status.setText(f"{y.size}{' 點' if long else ''}{note} · {y.size / wf.FS * 1e6:.6g} µs · "
                            f"最大振幅 {np.abs(y).max():.3g}{uses}")
        self.status.setStyleSheet("")
        self.b_ok.setEnabled(True)

    def _draw(self, y: np.ndarray) -> None:
        if y.size == 0:
            for c in (*self.curves, self.fft_curve):
                c.setData([], [])
            return
        t = np.arange(y.size) / wf.FS * 1e6
        edge = lambda v: np.concatenate([[0], v, [0]])  # noqa: E731 — 前後回到 0，看得出開始與結束
        te = np.concatenate([[0], t, [t[-1]]])
        for c, v in zip(self.curves, (np.abs(y), y.real, y.imag)):
            c.setData(te, edge(v))
        self.curves[2].setVisible(bool(np.abs(y.imag).max() > 1e-9))
        low, high = min(0.0, y.real.min(), y.imag.min()), max(1.0, np.abs(y).max())
        self.plot.setYRange(1.08 * low - 0.03, high + 0.22 * (high - low), padding=0)       # 上面留給圖例
        n = max(1 << 15, 1 << int(np.ceil(np.log2(y.size * 4))))
        spec = np.abs(np.fft.fftshift(np.fft.fft(y, n)))
        db = 20 * np.log10(spec / spec.max() + 1e-9)
        f = np.fft.fftshift(np.fft.fftfreq(n, 1 / wf.FS)) / 1e6
        self.fft_curve.setData(f, db)
        self.fft_plot.setXRange(*(np.clip(np.abs(f[db > -20]).max() * 3, 3, 1000) * np.array([-1, 1])), padding=0)

    def _show_error(self, msg: str) -> None:
        self.wave = None
        self.status.setText(f"❌ {msg}")
        self.status.setStyleSheet(f"color:{theme.c('err')};")
        self.b_ok.setEnabled(False)

    # ---- 我的波形、匯入 / 匯出 ----------------------------------------------------------------
    def _mine_menu(self) -> None:
        m = QtWidgets.QMenu(self)
        items = self.mine.load()
        for name, text in items.items():
            m.addAction(name, lambda text=text: self.set_text(text))
        if items:
            m.addSeparator()
        m.addAction("把目前的波形存起來…", self.save_mine).setEnabled(self.wave is not None)
        if items:
            sub = m.addMenu("刪除")
            for name in items:
                sub.addAction(name, lambda name=name: self.delete_mine(name))
        m.exec(self.b_mine.mapToGlobal(self.b_mine.rect().bottomLeft()))

    def save_mine(self, name: Optional[str] = None) -> None:
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, "存成我的波形", "名稱：", text=wf.describe(self.text(), self.length_s))
            if not ok:
                return
        if name.strip():
            self._save_mine({**self.mine.load(), name.strip(): self.text()})

    def delete_mine(self, name: str) -> None:
        self._save_mine({k: v for k, v in self.mine.load().items() if k != name})

    def _save_mine(self, items: Dict[str, str]) -> None:
        try:
            self.mine.save(items)
        except OSError as e:
            self.status.setText(f"❌ 存不了：{e}")

    def _file_menu(self) -> None:
        m = QtWidgets.QMenu(self)
        m.addAction("從 CSV 匯入（換掉目前的波形）…", lambda: self._pick(False))
        m.addAction("從 CSV 匯入，接在後面…", lambda: self._pick(True))
        m.addAction("匯出成 CSV（LabOne 可以讀）…", self._export).setEnabled(self.wave is not None)
        m.exec(self.b_file.mapToGlobal(self.b_file.rect().bottomLeft()))

    def _pick(self, append: bool) -> None:
        path, _f = QtWidgets.QFileDialog.getOpenFileName(self, "匯入波形", "", "波形 (*.csv *.txt);;所有檔案 (*)")
        if path:
            self.import_csv(path, append)

    def import_csv(self, path: str, append: bool = False) -> bool:
        try:
            p = Path(path)
            if p.stat().st_size > 1 << 20:
                raise ConfigError("檔案太大，不像波形檔")
            seg = wf.data_segment(wf.read_csv(p.read_text(encoding="utf-8", errors="replace")))
        except (OSError, ConfigError) as e:
            QtWidgets.QMessageBox.warning(self, "匯入波形", str(e))
            return False
        segs = [*self._segs, seg] if append else [seg]
        self._fill(segs, len(segs) - 1)
        self._from_table()
        return True

    def _export(self) -> None:
        path, _f = QtWidgets.QFileDialog.getSaveFileName(self, "匯出波形", "waveform.csv", "CSV (*.csv)")
        if path:
            self.export_csv(path)

    def export_csv(self, path: str) -> None:
        try:
            Path(path).write_text(wf.write_csv(self.wave), encoding="utf-8")
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "匯出波形", str(e))
