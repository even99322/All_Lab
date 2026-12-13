"""X / Y 公式輸入（與讀檔程式 LabLogViewer 的 FORMULA 區塊相同的寫法與行為）。

* 寫法：LaTeX（\\frac{x}{10^9}、\\sqrt{y}、\\log_{10}|y|）、讀檔程式寫法（x^2、|y|、20log10(y)）、
  Python（x**2、np.log10(y)）都可以；解析與白名單檢查用 labcontrol.analysis.formula（從讀檔程式複製）。
* 兩條公式都用「套公式之前」的 x、y；空白 = 那一軸不變。
* 一行放得下（FormulaBar）；預覽浮在輸入框下方，不佔版面：有 matplotlib → 排版成數學式；沒有 → 用一般文字（√、log₁₀、上標）。
"""
from __future__ import annotations

import io
from typing import Optional, Tuple

from PyQt6 import QtCore, QtGui, QtWidgets

from . import theme

from ...analysis.formula import FormulaError, formula_to_display, formula_to_latex, parse_formula


def _render_latex(latex: str, color: str) -> Optional[QtGui.QPixmap]:
    """matplotlib mathtext → QPixmap；沒有 matplotlib 或排版失敗 → None。"""
    try:
        from matplotlib.mathtext import math_to_image
    except Exception:  # noqa: BLE001
        return None
    buf = io.BytesIO()
    try:
        math_to_image(f"${latex}$", buf, dpi=110, format="png", color=color)
    except Exception:  # noqa: BLE001
        return None
    pm = QtGui.QPixmap()
    return pm if pm.loadFromData(buf.getvalue(), "PNG") else None


class FormulaPopup(QtWidgets.QLabel):
    """輸入公式時浮在輸入框下方的預覽（不佔版面；離開輸入框就消失）。"""

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent, QtCore.Qt.WindowType.ToolTip)
        self.setObjectName("formulaPopup")
        self.setMargin(6)
        self.setStyleSheet("QLabel#formulaPopup{border:1px solid palette(mid); background:palette(base);}")

    def show_for(self, edit: QtWidgets.QLineEdit, axis: str) -> Optional[str]:
        """依輸入框內容更新並顯示在它下方；公式有錯 → 回傳錯誤訊息（紅字顯示）。"""
        text = edit.text()
        try:
            tree = parse_formula(text)
        except FormulaError as e:
            self.setPixmap(QtGui.QPixmap())
            self.setText(f"<span style='color:{theme.ink('#e03131')}'>⚠ {e}</span>")
            self._place(edit)
            return str(e)
        if not text.strip():
            self.hide()
            return None
        color = self.palette().color(QtGui.QPalette.ColorRole.WindowText).name()
        pm = _render_latex(f"{axis}' = {formula_to_latex(tree)}", color)
        if pm is not None:
            self.setText("")
            self.setPixmap(pm)
        else:
            self.setPixmap(QtGui.QPixmap())
            self.setText(f"{axis}′ = {formula_to_display(tree)}")
        self._place(edit)
        return None

    def _place(self, edit: QtWidgets.QLineEdit) -> None:
        self.adjustSize()
        self.move(edit.mapToGlobal(QtCore.QPoint(0, edit.height() + 2)))
        if edit.hasFocus():
            self.show()


class FormulaBar(QtWidgets.QWidget):
    """一行：公式 x = [____]　y = [____]　[啟用公式] ✔。預覽浮在輸入框下方，不佔版面。
    changed 在啟用狀態或已啟用的公式改變時送出。"""

    changed = QtCore.pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.x_edit = QtWidgets.QLineEdit()
        self.x_edit.setObjectName("xFormulaInput")
        self.x_edit.setPlaceholderText("x（空白 = 不變）")
        self.y_edit = QtWidgets.QLineEdit()
        self.y_edit.setObjectName("yFormulaInput")
        self.y_edit.setPlaceholderText("y　例：20log10(y)、y^2")
        tip = ("與讀檔程式相同的寫法：LaTeX（\\frac{x}{10^9}、\\sqrt{y}）、x^2、|y|、20log10(y)、"
               "Python（x**2、np.log10(y)）。\n兩條公式都用套公式之前的 x、y；先 Transform、y²，最後套公式。")
        for e in (self.x_edit, self.y_edit):
            e.setToolTip(tip)
            e.setMinimumWidth(60)
            e.installEventFilter(self)
        self.enable = QtWidgets.QPushButton("啟用")
        self.enable.setObjectName("formulaEnable")
        self.enable.setCheckable(True)
        self.enable.setToolTip("啟用公式：只改顯示，不改存檔的數據")
        self.state_icon = QtWidgets.QLabel("")
        self.state_icon.setMinimumWidth(18)
        lay.addWidget(QtWidgets.QLabel("ƒ x="))
        lay.addWidget(self.x_edit, 1)
        lay.addWidget(QtWidgets.QLabel("y="))
        lay.addWidget(self.y_edit, 1)
        lay.addWidget(self.enable)
        lay.addWidget(self.state_icon)
        self.popup = FormulaPopup(self)
        self.errors: dict = {}
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._refresh)
        for e in (self.x_edit, self.y_edit):
            e.textChanged.connect(lambda _t: self._timer.start())
        self.enable.toggled.connect(lambda _on: (self._refresh(), self.changed.emit()))

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        if obj in (self.x_edit, self.y_edit):
            if ev.type() == QtCore.QEvent.Type.FocusIn:
                self.popup.show_for(obj, "x" if obj is self.x_edit else "y")
            elif ev.type() == QtCore.QEvent.Type.FocusOut:
                self.popup.hide()
        return False

    def _check(self) -> None:
        self.errors = {}
        for axis, e in (("x", self.x_edit), ("y", self.y_edit)):
            try:
                parse_formula(e.text())
                e.setStyleSheet("")
            except FormulaError as err:
                self.errors[axis] = str(err)
                e.setStyleSheet("QLineEdit{border:2px solid #e03131;}")

    def _refresh(self) -> None:
        self._check()
        for axis, e in (("x", self.x_edit), ("y", self.y_edit)):
            if e.hasFocus():
                self.popup.show_for(e, axis)
        if self.errors:
            self.state_icon.setText("⚠")
            self.state_icon.setToolTip("公式有錯，暫時不套用：" + "；".join(self.errors.values()))
        else:
            self.state_icon.setText("✔" if self.enable.isChecked() and (self.x_edit.text() or self.y_edit.text()) else "")
            self.state_icon.setToolTip("公式已套用" if self.enable.isChecked() else "")
        if self.enable.isChecked():
            self.changed.emit()

    def formulas(self) -> Tuple[str, str]:
        """啟用且沒有錯時的 (x 公式, y 公式)；否則 ("", "")。"""
        if not self.enable.isChecked():
            return "", ""
        try:
            parse_formula(self.x_edit.text())
            parse_formula(self.y_edit.text())
        except FormulaError:
            return "", ""
        return self.x_edit.text(), self.y_edit.text()

    def state(self) -> dict:
        return {"x": self.x_edit.text(), "y": self.y_edit.text(), "on": self.enable.isChecked()}

    def restore(self, d: Optional[dict]) -> None:
        d = d or {}
        self.x_edit.setText(str(d.get("x") or ""))
        self.y_edit.setText(str(d.get("y") or ""))
        self.enable.setChecked(bool(d.get("on")))
        self._refresh()
