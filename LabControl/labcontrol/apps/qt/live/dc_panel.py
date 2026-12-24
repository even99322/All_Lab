"""即時監控：電源群組卡片（與實驗室 Yokogawa 網頁面板相同的操作方式）。

  * 拖曳成員到別的群組卡片 = 合併（跟隨第一台 master）；拖到兩張卡片之間的空隙 = 拆出來自己一組。
  * 合併時目前值不同 → 詢問「覆寫（以 master 值）」或「平均」，然後整組斜坡過去。
  * 左側 M1 / M2 / M3 記憶：點一下 = 以 0.05 mA/s 斜坡到記憶值（沒存過則記住目前值）；右鍵 = 記住 / 清除。
  * 右側 ＋ / −（一台或兩台時）：兩台時一次只動一台（+ 動較低的、− 動較高的）；下面選一步多大（0.0.28，像網頁版
    選位數：最小步進、×10、×100…，每組記在這台電腦 LAB/live_steps.json）。
  * 跟隨者的數值一直顯示。群組存在 LAB/live_groups.json（每台電腦 / 節點分開）。
  * 0.0.30：電流的目標值改成位數旋鈕（digit_dial.DigitDial，跟網頁面板一樣每位 ▲▼、滾輪動那一位，範圍 ±200 mA），
    停手 0.7 秒後以斜坡移過去；旁邊顯示目前值。所有斜坡的速率不超過「全域最大調整速率」（預設 10 mA/s，
    面板最上面可以改，記在這台電腦 LAB/live_prefs.json）。
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Dict, List, Optional

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ....core import live_groups as lg
from ....paths import lab_path
from ....settings import setting
from .. import theme
from ..digit_edit import WheelLineEdit
from ..worker import run_bg
from .digit_dial import DigitDial

MIME = "application/x-labcontrol-source"
#: 看遠端節點的電源時，每幾次計時才讀一次（電源面板現在一直在主視窗上，避免一直佔用 Hub 流量）
REMOTE_POLL_EVERY = 3


def fmt_level(v: Any, unit: str) -> str:
    if v is None:
        return "—"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    if unit == "A":
        return f"{v * 1e3:.4f} mA"
    return f"{v:.5g} {unit}"


def disp_scale(unit: str) -> float:
    """顯示單位換算（電流用 mA）。"""
    return 1e-3 if unit == "A" else 1.0


def disp_unit(unit: str) -> str:
    return "mA" if unit == "A" else unit


class MemberChip(QtWidgets.QFrame):
    """群組裡的一台電源：可拖曳。"""

    def __init__(self, ref: str, info: Dict[str, Any], master: bool, parent=None) -> None:
        super().__init__(parent)
        self.ref = ref
        self.setObjectName("chip")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(8, 3, 8, 3)
        h.setSpacing(8)
        grip = QtWidgets.QLabel("⠿")
        grip.setProperty("role", "muted")
        h.addWidget(grip)
        self.name = QtWidgets.QLabel(f"<b>{info.get('label') or ref.split('.')[0]}</b>")
        self.name.setToolTip(ref + ("\n master：群組跟隨這台" if master else "\n 跟隨 master"))
        h.addWidget(self.name)
        tag = QtWidgets.QLabel("master" if master else "跟隨")
        tag.setStyleSheet(f"color:{theme.c('accent' if master else 'muted')}; font-size:11px;")
        h.addWidget(tag)
        h.addStretch(1)
        self.value = QtWidgets.QLabel("—")
        f = self.value.font()
        f.setFamily("Consolas")
        f.setPointSizeF(f.pointSizeF() + 1.5)
        f.setBold(master)
        self.value.setFont(f)
        h.addWidget(self.value)
        self.dot = QtWidgets.QLabel("●")
        self.dot.setToolTip("輸出")
        h.addWidget(self.dot)
        self.setStyleSheet(f"#chip {{ background:transparent; border:1px solid {theme.c('border')}; border-radius:6px; }}")
        self._press: Optional[QtCore.QPoint] = None

    def show_value(self, v: Any, unit: str, output: Any, err: str = "") -> None:
        self.value.setText("錯誤" if err else fmt_level(v, unit))
        self.value.setToolTip(err)
        self.dot.setStyleSheet(f"color:{theme.c('ok') if output else theme.c('disabled')};")
        self.dot.setToolTip("輸出 ON" if output else ("輸出 OFF" if output is not None else "輸出狀態未知"))

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        if self._press is None or (ev.position().toPoint() - self._press).manhattanLength() < 8:
            return
        self._press = None
        md = QtCore.QMimeData()
        md.setData(MIME, self.ref.encode("utf-8"))
        drag = QtGui.QDrag(self)
        drag.setMimeData(md)
        drag.setPixmap(self.grab())
        drag.exec(Qt.DropAction.MoveAction)


class DropGap(QtWidgets.QFrame):
    """卡片之間的空隙：拖成員放在這裡 = 拆出來自己一組。"""

    dropped = pyqtSignal(str, int)

    def __init__(self, index: int, parent=None) -> None:
        super().__init__(parent)
        self.index = index
        self.setAcceptDrops(True)
        self.setFixedHeight(10)
        self._hl(False)

    def _hl(self, on: bool) -> None:
        self.setFixedHeight(28 if on else 10)
        self.setStyleSheet(f"border:1px dashed {theme.c('accent')}; border-radius:6px;" if on else "border:none;")
        self.setToolTip("放開：拆成新群組")

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME):
            self._hl(True)
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev) -> None:
        self._hl(False)

    def dropEvent(self, ev) -> None:
        self._hl(False)
        self.dropped.emit(bytes(ev.mimeData().data(MIME)).decode("utf-8"), self.index)
        ev.acceptProposedAction()


class GroupCard(QtWidgets.QFrame):
    """一個群組：記憶（左）、成員與控制（中）、微調（右，兩台時）。"""

    dropped = pyqtSignal(str, int)              # ref, 群組 index（合併）

    def __init__(self, panel: "DCGroupsPanel", g: Dict[str, Any]) -> None:
        super().__init__()
        self.panel, self.g = panel, g
        self.index = g["index"]
        self.members: List[str] = list(g["members"])
        self.unit = panel.sources.get(self.members[0], {}).get("unit", "A")
        self.job: Optional[str] = None
        self.setProperty("role", "card")
        self.setAcceptDrops(True)
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(10)

        # 1.0.36：M1–M3 改成「目前值」下面一列橫排（以前自己佔左邊一整欄）
        mem = QtWidgets.QHBoxLayout()
        mem.setSpacing(4)
        self.mem_btns: List[QtWidgets.QPushButton] = []
        for i in range(lg.N_MEMORY):
            b = QtWidgets.QPushButton(f"M{i + 1}")
            b.setObjectName("memButton")
            b.setMinimumWidth(74)
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.clicked.connect(lambda _c=False, i=i: self.recall(i))
            b.customContextMenuRequested.connect(lambda _p, i=i, b=b: self._mem_menu(i, b))
            mem.addWidget(b)
            self.mem_btns.append(b)
        mem.addStretch(1)

        mid = QtWidgets.QVBoxLayout()
        mid.setSpacing(5)
        head = QtWidgets.QHBoxLayout()
        self.title = QtWidgets.QLabel(g["name"] or "群組")
        self.title.setProperty("role", "h2")
        self.title.setToolTip("雙擊改名")
        self.title.mouseDoubleClickEvent = lambda _e: self.rename()
        head.addWidget(self.title)
        n = QtWidgets.QLabel(f"{len(self.members)} 台")      # 1.0.36：拖曳說明只在最下面提示一次
        n.setProperty("role", "muted")
        head.addWidget(n)
        head.addStretch(1)
        self.state = QtWidgets.QLabel("")              # 1.0.36：放到 ⏻ 那一列（窄的時候標題列會被切掉）
        self.state.setProperty("role", "muted")
        # 1.0.36：源功能（電流 / 電壓）——只在輸出關閉時能換
        self.mode: Optional[QtWidgets.QComboBox] = None
        funcs = {panel.sources.get(m, {}).get("func") for m in self.members}
        if funcs and None not in funcs:
            self.mode = QtWidgets.QComboBox()
            self.mode.setObjectName("sourceMode")
            for text, val in (("電流", "CURR"), ("電壓", "VOLT")):
                self.mode.addItem(text, val)
            self.mode.setCurrentIndex(0 if funcs == {"CURR"} else 1)
            self.mode.setToolTip("源功能：電流 / 電壓（只在輸出關閉時能換；開啟時依目標值自動選量程）")
            self.mode.currentIndexChanged.connect(lambda _i: self.panel.set_function(self, self.mode.currentData()))
        mid.addLayout(head)
        prow = QtWidgets.QHBoxLayout()                  # 1.0.36：⏻ 開關、源功能、上次關閉前的值（自己一列，窄的時候也看得到）
        prow.setSpacing(8)
        self.b_out = QtWidgets.QPushButton("⏻ 輸出 OFF")
        self.b_out.setObjectName("powerButton")
        self.b_out.setCheckable(True)
        self.b_out.setMinimumWidth(112)
        self.b_out.clicked.connect(self.toggle_output)
        prow.addWidget(self.b_out)
        if self.mode is not None:
            prow.addWidget(self.mode)
        self.resume_note = QtWidgets.QLabel("")          # 1.0.36：上次關閉前的值
        self.resume_note.setObjectName("resumeNote")
        self.resume_note.setProperty("role", "muted")
        self.resume_note.hide()
        prow.addWidget(self.state)
        prow.addStretch(1)
        mid.addLayout(prow)
        mid.addWidget(self.resume_note)
        self.chips: Dict[str, MemberChip] = {}
        for i, ref in enumerate(self.members):
            c = MemberChip(ref, panel.sources.get(ref, {}), i == 0)
            self.chips[ref] = c
            mid.addWidget(c)
        ctl = QtWidgets.QHBoxLayout()
        ctl.setSpacing(6)
        du = disp_unit(self.unit)
        self.target = QtWidgets.QLineEdit()
        self.target.setPlaceholderText(f"目標（{du}）")
        self.target.setMaximumWidth(130)
        self.target.returnPressed.connect(self.go)
        # 0.0.30：電流 → 位數旋鈕（目標）＋目前值
        self.dial: Optional[DigitDial] = None
        self._touched = 0.0
        self._dial_timer = QtCore.QTimer(self)
        self._dial_timer.setSingleShot(True)
        self._dial_timer.setInterval(int(float(setting("live.dial_apply_ms", 700))))
        self._dial_timer.timeout.connect(self._dial_apply)
        if self.unit == "A":
            lim = panel.dial_limit(self.members)
            self.dial = DigitDial("A", lim)
            self.dial.edited.connect(self._dial_edited)
            self.target.hide()
            dial_row = QtWidgets.QHBoxLayout()
            dial_row.setSpacing(8)
            tl = QtWidgets.QLabel("目標")
            tl.setProperty("role", "muted")
            dial_row.addWidget(tl)
            dial_row.addWidget(self.dial)
            dial_row.addStretch(1)
            mid.addLayout(dial_row)
            now = QtWidgets.QHBoxLayout()           # 目標旋鈕下面：目前值、範圍
            now.setSpacing(8)
            nl = QtWidgets.QLabel("目前值")
            nl.setProperty("role", "muted")
            self.now_value = QtWidgets.QLabel("—")
            self.now_value.setObjectName("nowValue")
            f = QtGui.QFont()
            f.setFamilies(["Consolas", "Menlo", "DejaVu Sans Mono", "monospace"])
            f.setPointSizeF(15)
            f.setBold(True)
            self.now_value.setFont(f)
            self.now_value.setStyleSheet(f"color:{theme.c('ok')};")
            self.now_value.setToolTip("master 目前的輸出值（每秒更新）")
            self.range_badge = QtWidgets.QLabel(f"Range: {lim:g} A")
            self.range_badge.setStyleSheet(f"border:1px solid {theme.c('border')}; border-radius:9px; padding:1px 8px;")
            self.range_badge.setToolTip("目標值的範圍：±%g mA（settings.yaml live.dial_range_mA 與儀器上下限取小的）"
                                        % (lim * 1e3))
            now.addWidget(nl)
            now.addWidget(self.now_value)
            now.addWidget(self.range_badge, 0, Qt.AlignmentFlag.AlignVCenter)
            now.addStretch(1)
            mid.addLayout(now)
        self.rate = QtWidgets.QLineEdit()
        self.rate.setPlaceholderText(f"速率 {du}/s")
        self.rate.setToolTip("斜坡速率；空白：前往 = instruments.yaml 的 ramp_rate，"
                             "開啟 / 關閉 = %g mA/s（都不超過全域最大調整速率）"
                             % float(setting("live.power_rate_mA_s", 10.0)))
        self.rate.setMaximumWidth(110)
        self.b_go = QtWidgets.QPushButton("▶ 前往")
        self.b_go.setToolTip("以斜坡移到目標值（速率不超過全域最大調整速率）")
        self.b_go.setProperty("primary", True)
        self.b_go.clicked.connect(self.go)
        self.b_stop = QtWidgets.QPushButton("■ 停止")
        self.b_stop.setProperty("danger", True)
        self.b_stop.clicked.connect(self.stop)
        for w in (self.target, self.rate, self.b_go, self.b_stop):
            ctl.addWidget(w)
        ctl.addStretch(1)
        mid.addLayout(mem)
        mid.addLayout(ctl)
        root.addLayout(mid, 1)

        self.fine: List[QtWidgets.QWidget] = []
        if len(self.members) in (1, 2):
            fine = QtWidgets.QVBoxLayout()
            fine.setSpacing(4)
            two = len(self.members) == 2
            for sign, text in ((+1, "＋"), (-1, "－")):
                b = QtWidgets.QPushButton(text)
                b.setFixedSize(80, 32)
                b.setToolTip(("微調：一次只動一台一步（" + ("較低的那台升一步" if sign > 0 else "較高的那台降一步") + "）")
                             if two else ("微調：升一步" if sign > 0 else "微調：降一步"))
                b.setAutoRepeat(True)
                b.setAutoRepeatDelay(500)
                b.setAutoRepeatInterval(250)
                b.clicked.connect(lambda _c=False, s=sign: self.panel.fine_step(self, s))
                fine.addWidget(b)
                self.fine.append(b)
            # 0.0.28：一步多大（像網頁版選位數）：最小步進、×10、×100…，記在這台電腦
            self.step_box = QtWidgets.QComboBox()
            self.step_box.setFixedWidth(80)
            self.step_box.setToolTip("＋ / － 一次動多少（最小步進 = 儀器的解析度）")
            res = float(panel.sources.get(self.members[0], {}).get("resolution") or 1e-6)
            sc = disp_scale(self.unit)
            for k in range(5):
                v = res * 10 ** k
                if self.unit == "A" and v < 1e-3 - 1e-15:      # 1.0.36：小於 1 mA 用 µA（0.001 mA → 1 µA，窄欄看得完整）
                    self.step_box.addItem(f"{v * 1e6:.6g} µA", v)
                else:
                    self.step_box.addItem(f"{v / sc:.6g} {du}", v)
            saved = panel.step_for(self.members)
            if saved:
                i = min(range(self.step_box.count()), key=lambda j: abs(self.step_box.itemData(j) - saved))
                self.step_box.setCurrentIndex(i)
            self.step_box.currentIndexChanged.connect(
                lambda _i: panel.remember_step(self.members, self.step_box.currentData()))
            fine.addWidget(self.step_box)
            self.fine.append(self.step_box)
            fine.addStretch(1)
            root.addLayout(fine)
        self._update_memory()

    def fine_size(self) -> Optional[float]:
        box = getattr(self, "step_box", None)
        return float(box.currentData()) if box is not None and box.currentIndex() > 0 else None

    # ---- 顯示 ---------------------------------------------------------------------
    def _update_memory(self) -> None:
        for i, b in enumerate(self.mem_btns):
            v = self.g["memory"][i]
            b.setText(f"M{i + 1}" if v is None else f"M{i + 1}  {float(v) / disp_scale(self.unit):.4f}")
            b.setToolTip("點一下：斜坡到記憶值（0.05 mA/s）；右鍵：記住目前值 / 清除" if v is not None else
                         "點一下：記住 master 目前值；右鍵：記住 / 清除")
            b.setMinimumHeight(28)

    def update_values(self, levels: Dict[str, Any], outputs: Dict[str, Any], errors: Dict[str, str]) -> None:
        for ref, c in self.chips.items():
            c.show_value(levels.get(ref), self.unit, outputs.get(ref), errors.get(ref, ""))
        if self.dial is not None:
            master = levels.get(self.members[0])
            self.now_value.setText("—" if master is None else f"{float(master) * 1e3:+.3f} mA")
            if master is not None and self.dial_idle():          # 沒在調、沒在斜坡：目標跟著目前值
                self.dial.set_value(float(master))
        outs = [outputs.get(r) for r in self.members]
        on = bool(outs) and all(bool(o) for o in outs)
        self.b_out.blockSignals(True)
        self.b_out.setChecked(on)
        self.b_out.setText("⏻ 輸出 ON" if on else ("⏻ 輸出 部分" if any(outs) else "⏻ 輸出 OFF"))
        self.b_out.setToolTip("按下：記住目前的值 → 斜坡降到 0 → 關閉輸出" if any(outs) else
                              "按下：開啟輸出 → 斜坡升回上次關閉前的值（會先問）")
        self.b_out.blockSignals(False)
        if self.mode is not None:
            self.mode.setEnabled(not any(outs) and not self.panel.busy)
            self.mode.setToolTip("源功能：電流 / 電壓" + ("（輸出開著，不能換）" if any(outs) else
                                                       "（開啟時依目標值自動選量程）"))
        self.show_resume(self.panel.resume.get(self.members[0]))

    def show_resume(self, mem: Optional[Dict[str, Any]]) -> None:
        """「上次關閉：+104.009 mA（電流 · 200 mA 量程 · 12-07 14:20）」。"""
        if not mem or mem.get("level") is None:
            self.resume_note.hide()
            return
        func = mem.get("func") or ""
        unit = mem.get("unit") or ("V" if func == "VOLT" else "A")
        parts = [{"CURR": "電流", "VOLT": "電壓"}.get(func, "")]
        rng = mem.get("range")
        if rng:
            parts.append(f"{fmt_level(rng, unit).lstrip('+')} 量程")
        when = str(mem.get("t") or "")[5:16]
        self.resume_note.setText(f"上次關閉：{fmt_level(mem['level'], unit)}" + (f"（{when}）" if when else ""))
        self.resume_note.setToolTip("關閉前記住的值：" + " · ".join(x for x in parts if x) +
                                    "\n按「⏻ 輸出 OFF」開啟時會問要不要升回這個值")
        self.resume_note.show()

    def set_job(self, job: Optional[Dict[str, Any]]) -> None:
        if job is None or job.get("done"):
            if self.job and job is not None and job.get("error"):
                self.panel.message.emit(f"❌ {self.g['name']} 斜坡失敗：{job['error']}")
            self.job = None
            self.state.setText("")
        else:
            act = job.get("actual_rate")
            extra = ""
            if act and self.unit == "A":
                extra = f"　實際 {float(act) * 1e3:.2f} mA/s"
                want = job.get("rate")
                if want and float(act) < 0.8 * float(want):
                    extra += "（受 max_jump / 儀器寫入速度限制）"
            what = {"off": "降到 0 後關閉輸出", "on": "開啟並升回"}.get(job.get("then") or "", "斜坡中 →")
            tgt = "" if job.get("then") == "off" else f" {fmt_level(job.get('target'), self.unit)}"
            self.state.setText(f"{what}{tgt}{extra}".replace("→ ", "→"))

    def dial_idle(self) -> bool:
        return (not self._dial_timer.isActive() and self.index not in self.panel.jobs and self.job is None
                and time.monotonic() - self._touched > 2.0)

    def _dial_edited(self, _value: float) -> None:
        self._touched = time.monotonic()
        self._dial_timer.start()

    def _dial_apply(self) -> None:
        self._touched = time.monotonic()
        self.go()

    def set_enabled(self, on: bool) -> None:
        for w in [*self.mem_btns, self.b_out, self.target, self.rate, self.b_go, *self.fine,
                  *([self.dial] if self.dial is not None else []), *([self.mode] if self.mode is not None else [])]:
            w.setEnabled(on)
        self.b_stop.setEnabled(True)
        self.setAcceptDrops(on)

    # ---- 動作 ---------------------------------------------------------------------
    def master_level(self) -> Optional[float]:
        v = self.panel.levels.get(self.members[0])
        return None if v is None else float(v)

    def _mem_menu(self, i: int, b: QtWidgets.QPushButton) -> None:
        m = QtWidgets.QMenu(self)
        m.addAction(f"記住目前值到 M{i + 1}", lambda: self.store(i))
        a = m.addAction(f"清除 M{i + 1}", lambda: self.panel.set_memory(self.index, i, None))
        a.setEnabled(self.g["memory"][i] is not None)
        m.exec(QtGui.QCursor.pos())

    def store(self, i: int) -> None:
        v = self.master_level()
        if v is None:
            self.panel.message.emit("讀不到目前值，稍後再試")
            return
        self.panel.set_memory(self.index, i, v)

    def recall(self, i: int) -> None:
        v = self.g["memory"][i]
        if v is None:
            self.store(i)
            return
        rate = float(setting("live.memory_ramp_mA_s", 0.05)) * 1e-3 if self.unit == "A" else None
        self.panel.ramp(self, float(v), rate)

    def go(self) -> None:
        from ....core.units import parse_quantity

        du = disp_unit(self.unit)
        try:
            if self.dial is not None:
                t = self.dial.value()
            else:
                t = parse_quantity(self.target.text(), du) if self.target.text().strip() else None
            if t is None:
                return
            r = parse_quantity(self.rate.text(), f"{du}/s") if self.rate.text().strip() else None
        except Exception as e:  # noqa: BLE001
            self.panel.message.emit(f"無法解析：{e}")
            return
        self.panel.ramp(self, t, r)

    def stop(self) -> None:
        self.panel.stop(self)

    def toggle_output(self, _checked: bool = False) -> None:
        """1.0.36：開著（含部分）→ 記住、降到 0、關；關著 → 開啟並升回（先問）。"""
        outs = [self.panel.outputs.get(r) for r in self.members]
        if any(bool(o) for o in outs):
            self.panel.power_off(self)
        else:
            self.panel.power_on(self)

    def rate_value(self) -> Optional[float]:
        from ....core.units import parse_quantity

        du = disp_unit(self.unit)
        return parse_quantity(self.rate.text(), f"{du}/s") if self.rate.text().strip() else None

    def rename(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "群組名稱", "名稱：", text=self.g["name"])
        if ok and name.strip():
            self.panel.rename(self.index, name.strip())

    # ---- 拖放（合併）------------------------------------------------------------------
    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME) and bytes(ev.mimeData().data(MIME)).decode() not in self.members:
            self.setStyleSheet(f"QFrame[role=\"card\"] {{ border:1px solid {theme.c('accent')}; }}")
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev) -> None:
        self.setStyleSheet("")

    def dropEvent(self, ev) -> None:
        self.setStyleSheet("")
        self.dropped.emit(bytes(ev.mimeData().data(MIME)).decode("utf-8"), self.index)
        ev.acceptProposedAction()


class DCGroupsPanel(QtWidgets.QWidget):
    """所有電源群組。backend：LocalBackend / RemoteBackend（本機或量測節點）。"""

    message = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.backend = None
        self.key = ""
        self.store = lg.GroupStore(lab_path("live_groups.json"))
        self.sources: Dict[str, Dict[str, Any]] = {}
        self.groups: List[Dict[str, Any]] = []
        self.levels: Dict[str, Any] = {}
        self.outputs: Dict[str, Any] = {}
        self.errors: Dict[str, str] = {}
        self.jobs: Dict[int, str] = {}          # 群組 index → 斜坡工作 id
        self.resume: Dict[str, Dict[str, Any]] = {}   # 1.0.36：ref → 上次關閉前的值
        self.cards: List[GroupCard] = []
        self.busy = False
        self._polling = False
        self._skip = -1                         # 遠端節點：每 REMOTE_POLL_EVERY 次才真的讀一次（第一次就讀）
        self._gen = 0
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(4, 2, 6, 2)
        lab = QtWidgets.QLabel("最大速率")
        lab.setToolTip("全域最大調整速率：即時數據裡所有電流斜坡（目標、記憶、合併、開啟 / 關閉）的速率上限；"
                       "比儀器的 ramp_rate 快時用儀器的")
        self.max_rate = WheelLineEdit(f"{self.max_rate_mA_s():g}")
        self.max_rate.setObjectName("maxRate")
        self.max_rate.setMaximumWidth(80)
        self.max_rate.setToolTip("mA/s；滾輪或 ↑↓ 調整游標那一位（記在這台電腦）")
        self.max_rate.editingFinished.connect(self._max_rate_edited)
        self._rate_timer = QtCore.QTimer(self)
        self._rate_timer.setSingleShot(True)
        self._rate_timer.timeout.connect(self._max_rate_edited)
        self.max_rate.stepped.connect(lambda: self._rate_timer.start(700))
        top.addWidget(lab)
        top.addWidget(self.max_rate)
        top.addWidget(QtWidgets.QLabel("mA/s"))
        top.addStretch(1)
        # 1.0.36：📱 手機控制——這台電腦開網頁面板、顯示內網 QR code
        self.b_phone = QtWidgets.QPushButton("📱 手機控制")
        self.b_phone.setObjectName("phoneToggle")
        self.b_phone.setCheckable(True)
        self.b_phone.setToolTip("打開：這台電腦開網頁面板，顯示 QR code，手機掃了直接控制這台的電源；關掉 = 停止網頁")
        self.b_phone.clicked.connect(self.toggle_phone)
        self.b_qr = QtWidgets.QPushButton("QR code")
        self.b_qr.setToolTip("再看一次 QR code")
        self.b_qr.clicked.connect(self.show_qr)
        self.b_qr.hide()
        top.addWidget(self.b_qr)
        top.addWidget(self.b_phone)
        v.addLayout(top)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        v.addWidget(self.scroll, 1)
        self.body = QtWidgets.QWidget()
        self.lay = QtWidgets.QVBoxLayout(self.body)
        self.lay.setContentsMargins(2, 2, 6, 2)
        self.lay.setSpacing(0)
        self.scroll.setWidget(self.body)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(int(float(setting("live.poll_s", 1.0)) * 1000))

    def _max_rate_edited(self) -> None:
        self._rate_timer.stop()
        try:
            v = float(self.max_rate.text().strip())
        except ValueError:
            v = 0.0
        if v <= 0:
            self.max_rate.setText(f"{self.max_rate_mA_s():g}")
            return
        if abs(v - self.max_rate_mA_s()) > 1e-12:
            self.set_max_rate_mA_s(v)
            self.message.emit(f"全域最大調整速率：{v:g} mA/s")

    # ---- 資料 ---------------------------------------------------------------------
    # ---- 1.0.36：📱 手機控制 ------------------------------------------------------------------
    def _station(self):
        return getattr(self.backend, "station", None) if not getattr(self.backend, "remote", False) else None

    def sync_phone(self) -> None:
        from . import phone_dialog

        on = phone_dialog.server() is not None
        self.b_phone.blockSignals(True)
        self.b_phone.setChecked(on)
        self.b_phone.setText("📱 手機控制：開" if on else "📱 手機控制")
        self.b_phone.blockSignals(False)
        self.b_qr.setVisible(on)
        local = self._station() is not None
        self.b_phone.setEnabled(local or on)
        if not local:
            self.b_phone.setToolTip("手機控制只能開在接著電源的那台電腦（現在看的是遠端節點）")

    def toggle_phone(self, on: bool) -> None:
        from . import phone_dialog

        st = self._station()
        if on:
            if st is None:
                self.message.emit("手機控制只能開在接著電源的那台電腦")
                self.sync_phone()
                return
            try:
                phone_dialog.start(st)
            except OSError as e:
                self.message.emit(f"❌ 手機控制：{e}")
                self.sync_phone()
                return
            self.sync_phone()
            self.show_qr()
        else:
            phone_dialog.stop(st)
            self.sync_phone()
            self.message.emit("📱 手機控制已關閉")

    def show_qr(self) -> None:
        from . import phone_dialog

        st = self._station()
        if st is not None:
            self._phone_dialog = phone_dialog.show(st, self)

    def set_backend(self, backend, key: str) -> None:
        self.backend, self.key = backend, key
        self.sources, self.levels, self.outputs, self.jobs = {}, {}, {}, {}
        self.groups = []
        self._gen += 1
        self.render()
        self.reload()
        self.sync_phone()

    def reload(self) -> None:
        be, gen = self.backend, self._gen
        if be is None:
            return

        def ok(info):
            if gen != self._gen:
                return
            src = info.get("sources") or []
            self.sources = {s["ref"]: s for s in src}
            for s in src:
                self.levels.setdefault(s["ref"], s.get("level"))
                self.outputs.setdefault(s["ref"], s.get("output"))
            self.groups = lg.reconcile(self.store.load(self.key), src, info.get("groups") or [])
            for j in info.get("ramps") or []:
                i = self._group_of(j["refs"][0]) if j.get("refs") else None
                if i is not None:
                    self.jobs[i] = j["id"]
            self.render()
            self.poll()
            self.refresh_resume()

        run_bg(be.sources, ok, lambda m: self.message.emit(f"讀取電源失敗：{m}"))

    def refresh_resume(self) -> None:
        """1.0.36：讀「上次關閉前的值」（舊版節點沒有這個指令 → 不顯示）。"""
        be, gen, refs = self.backend, self._gen, list(self.sources)
        if be is None or not refs or not hasattr(be, "remembered"):
            return

        def ok(mem):
            if gen != self._gen:
                return
            self.resume = dict(mem or {})
            for c in self.cards:
                c.show_resume(self.resume.get(c.members[0]))
        run_bg(lambda: be.remembered(refs), ok, lambda _m: None)

    def _group_of(self, ref: str) -> Optional[int]:
        return lg.find(self.groups, ref)

    def save(self) -> None:
        if self.key and self.groups:
            try:
                self.store.save(self.key, self.groups)
                self._store_mtime = self.store.path.stat().st_mtime
            except OSError as e:
                self.message.emit(f"無法儲存群組：{e}")

    def sync_store_memory(self) -> bool:
        """1.0.12：手機 / 網頁（Hub 的「電磁鐵」頁）改了 M1–M3 → 這裡的記憶跟著更新（不覆蓋回去）。"""
        try:
            mtime = self.store.path.stat().st_mtime
        except OSError:
            return False
        if mtime == getattr(self, "_store_mtime", None) or not self.key:
            return False
        self._store_mtime = mtime
        saved = self.store.load(self.key) or []
        changed = False
        for i, g in enumerate(self.groups):
            for sg in saved:
                if sg["members"] == g["members"] and sg["memory"] != g["memory"]:
                    g["memory"] = list(sg["memory"])
                    changed = True
                    for c in self.cards:
                        if c.index == i:
                            c.g["memory"] = list(g["memory"])
                            c._update_memory()
        return changed

    # ---- 畫面 ---------------------------------------------------------------------
    def render(self) -> None:
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.cards = []
        vis = lg.visible(self.groups, list(self.sources))
        if not vis:
            lab = QtWidgets.QLabel("沒有已連線的電源。\n按上方「全部連線」，或到儀器伺服器連線。"
                                   if self.backend is not None else "")
            lab.setProperty("role", "muted")
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setMinimumHeight(120)
            self.lay.addWidget(lab)
            self.lay.addStretch(1)
            return
        for k, g in enumerate(vis):
            gap = DropGap(g["index"])
            gap.dropped.connect(self.on_split)
            self.lay.addWidget(gap)
            card = GroupCard(self, g)
            card.dropped.connect(self.on_merge)
            card.set_enabled(not self.busy)
            card.update_values(self.levels, self.outputs, self.errors)
            self.lay.addWidget(card)
            self.cards.append(card)
        gap = DropGap(len(self.groups))
        gap.dropped.connect(self.on_split)
        self.lay.addWidget(gap)
        hint = QtWidgets.QLabel("拖曳成員（⠿）到別張卡片 = 合併；拖到卡片之間的空隙 = 拆開")
        hint.setProperty("role", "muted")
        hint.setStyleSheet("font-size:11px;")
        self.lay.addWidget(hint)
        self.lay.addStretch(1)

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        for c in self.cards:
            c.set_enabled(not busy)

    # ---- 輪詢 ---------------------------------------------------------------------
    def _tick(self) -> None:
        if getattr(self.backend, "remote", False) and not self.jobs:     # 遠端每讀一次都經過 Hub：沒有斜坡在跑時放慢
            self._skip = (self._skip + 1) % REMOTE_POLL_EVERY
            if self._skip:
                return
        self.poll()

    def poll(self) -> None:
        be, gen = self.backend, self._gen
        if be is None or self._polling or not self.sources or not self.isVisible() or self.window().isMinimized():
            return
        refs = list(self.sources)
        # 1.0.36：連線時輸出快取還沒讀過（None）也要讀——以前這種情況按鈕一直顯示 OFF
        outs = [r[: -len(".level")] + ".output" for r in refs if r.endswith(".level")
                and (self.sources[r].get("has_output") or self.sources[r].get("output") is not None)]
        jobs = dict(self.jobs)
        self._polling = True

        def work():
            vals = be.levels(refs + outs)
            st = {i: be.ramp_status(j) for i, j in jobs.items()}
            return vals, st

        def ok(res):
            self._polling = False
            if gen != self._gen:
                return
            vals, st = res
            for r in refs:
                v, e = vals.get(r, (None, ""))
                self.errors[r] = e or ""
                if not e:
                    self.levels[r] = v
                o = r[: -len(".level")] + ".output"
                if o in vals and not vals[o][1]:
                    self.outputs[r] = vals[o][0]
            for i, s in st.items():
                if s.get("done"):
                    self.jobs.pop(i, None)
                    if s.get("error"):
                        self.message.emit(f"❌ 斜坡失敗：{s['error']}")
                    elif s.get("then") == "off" and not s.get("stopped"):
                        self.message.emit("⏻ 已降到 0 並關閉輸出（數值已記住，下次開啟會問要不要升回去）")
                    elif s.get("then") == "on" and not s.get("stopped"):
                        self.message.emit("⏻ 已開啟並升回")
                    if s.get("then"):
                        self.refresh_resume()
            for c in self.cards:
                c.update_values(self.levels, self.outputs, self.errors)
                c.set_job(st.get(c.index) if c.index in self.jobs else None)
            self.sync_store_memory()

        def fail(m):
            self._polling = False
        run_bg(work, ok, fail)

    # ---- 操作 ---------------------------------------------------------------------
    def _run(self, fn: Callable[[], Any], ok: Optional[Callable[[Any], None]] = None, what: str = "") -> None:
        def done(r):
            if ok:
                ok(r)
            self.poll()
        run_bg(fn, done, lambda m: self.message.emit(f"❌ {what}失敗：{m}"))

    def ramp(self, card: GroupCard, target: float, rate: Optional[float]) -> None:
        if self.busy:
            return
        be, refs, idx = self.backend, list(card.members), card.index
        rate = self.capped_rate(card.members, rate)
        old = self.jobs.get(idx)

        def work():
            if old:                                  # 新的目標：先停掉這組還在跑的斜坡
                be.group_stop(old)
                t0 = time.monotonic()
                while time.monotonic() - t0 < 2.0 and not be.ramp_status(old).get("done"):
                    time.sleep(0.02)
            self._prepare_range(be, refs, target)
            return be.group_ramp(refs, target, rate)

        def ok(jid):
            self.jobs[idx] = jid
            card.job = jid
            card.set_job({"target": target, "done": False})
            r = f"，{rate * 1e3:g} mA/s" if rate and card.unit == "A" else ""
            self.message.emit(f"{card.g['name']} → {fmt_level(target, card.unit)}{r}")
        self._run(work, ok, "斜坡")

    # ---- 全域最大調整速率、目標範圍（0.0.30）-------------------------------------------------
    def _prefs_file(self):
        return lab_path("live_prefs.json")

    def _prefs(self) -> Dict[str, Any]:
        try:
            d = json.loads(self._prefs_file().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def max_rate_mA_s(self) -> float:
        """全域最大調整速率（mA/s）：這台電腦改過的值，否則 settings.yaml live.max_ramp_mA_s（預設 10）。"""
        try:
            v = float(self._prefs().get("max_rate_mA_s") or setting("live.max_ramp_mA_s", 10.0))
        except (TypeError, ValueError):
            v = 10.0
        return v if v > 0 else 10.0

    def set_max_rate_mA_s(self, v: float) -> None:
        d = self._prefs()
        d["max_rate_mA_s"] = float(v)
        try:
            self._prefs_file().write_text(json.dumps(d), encoding="utf-8")
        except OSError as e:
            self.message.emit(f"無法儲存最大速率：{e}")

    def capped_rate(self, members: List[str], rate: Optional[float]) -> Optional[float]:
        """實際用的速率：指定的（沒有 → 儀器 ramp_rate 最慢的）和全域最大調整速率取小的（只限電流）。"""
        units = {self.sources.get(m, {}).get("unit", "A") for m in members}
        if units != {"A"}:
            return rate
        cands = [rate] if rate else [self.sources.get(m, {}).get("rate") for m in members]
        cands = [float(c) for c in cands if c]
        cap = self.max_rate_mA_s() * 1e-3
        return min(cands + [cap])

    def dial_limit(self, members: List[str]) -> float:
        """目標旋鈕的範圍（A）：settings.yaml live.dial_range_mA（預設 200 mA）與儀器上下限取小的。"""
        lim = float(setting("live.dial_range_mA", 200.0)) * 1e-3
        for m in members:
            for x in self.sources.get(m, {}).get("limits") or []:
                if x is not None and abs(float(x)) > 0:
                    lim = min(lim, abs(float(x)))
        return lim

    def stop(self, card: GroupCard) -> None:
        jid = self.jobs.get(card.index)
        be, refs = self.backend, set(card.members)

        def work():
            if jid:
                be.group_stop(jid)
                return
            for j in be.sources().get("ramps") or []:        # 別台電腦開始的斜坡也停得掉
                if refs & set(j.get("refs") or []):
                    be.group_stop(j["id"])
        self._run(work, lambda _r: self.message.emit(f"■ {card.g['name']} 已停止"), "停止")

    def fine_step(self, card: GroupCard, direction: int) -> None:
        if self.busy or card.index in self.jobs:
            return
        be, refs = self.backend, list(card.members)

        def ok(lv):
            for r, v in (lv or {}).items():
                self.levels[r] = v
            card.update_values(self.levels, self.outputs, self.errors)
        size = card.fine_size()
        self._run(lambda: be.fine_step(refs, direction, size), ok, "微調")

    # ---- ＋ / － 的步進（每組記在這台電腦：LAB/live_groups 旁的設定）---------------------------------
    def _steps_file(self):
        return lab_path("live_steps.json")

    def step_for(self, members: List[str]) -> Optional[float]:
        import json

        try:
            return float(json.loads(self._steps_file().read_text(encoding="utf-8")).get("|".join(members)))
        except (OSError, ValueError, TypeError):
            return None

    def remember_step(self, members: List[str], value: Any) -> None:
        import json

        try:
            data = json.loads(self._steps_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data["|".join(members)] = float(value)
        try:
            self._steps_file().write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    # ---- 1.0.36：關閉時記住、開啟時升回去、源功能、自動量程 ------------------------------------------
    def _prepare_range(self, be, refs: List[str], target: float) -> None:
        """前往之前：輸出關著且目標超過量程 → 換量程；開著又超過 → 擋下來。舊版節點沒有這個指令 → 略過。"""
        if not hasattr(be, "prepare_range"):
            return
        try:
            notes = be.prepare_range(refs, target)
        except Exception as e:  # noqa: BLE001
            if "不認得的指令" in str(e):
                return
            raise
        if notes:
            self.message.emit("量程：" + "、".join(notes))

    def power_rate(self, card: GroupCard) -> Optional[float]:
        from ....core.source_resume import default_rate

        try:
            r = card.rate_value()
        except Exception as e:  # noqa: BLE001
            self.message.emit(f"無法解析速率：{e}")
            return None
        return self.capped_rate(card.members, r or default_rate())

    def power_off(self, card: GroupCard) -> None:
        if self.busy:
            return
        be, refs, idx = self.backend, list(card.members), card.index
        rate = self.power_rate(card)
        if rate is None:
            return
        old = self.jobs.get(idx)

        def work():
            if old:
                be.group_stop(old)
            return be.power_off(refs, rate)

        def ok(jid):
            self.jobs[idx] = jid
            card.job = jid
            card.set_job({"target": 0.0, "done": False, "then": "off"})
            self.message.emit(f"⏻ {card.g['name']}：記住目前值，以 {rate * 1e3:g} mA/s 降到 0 後關閉輸出"
                              if card.unit == "A" else f"⏻ {card.g['name']}：記住目前值，降到 0 後關閉輸出")
        self._run(work, ok, "關閉")

    def power_on(self, card: GroupCard) -> None:
        if self.busy:
            return
        be, refs = self.backend, list(card.members)

        def ok(mem):
            self.resume.update(mem or {})
            card.show_resume(self.resume.get(refs[0]))
            target = self.ask_resume(card, (mem or {}).get(refs[0]))
            if target is None:
                card.update_values(self.levels, self.outputs, self.errors)     # 取消：按鈕回到原狀
                return
            self._power_on(card, target)
        run_bg(lambda: be.remembered(refs) if hasattr(be, "remembered") else {}, ok,
               lambda m: self.message.emit(f"❌ 讀取記憶失敗：{m}"))

    def ask_resume(self, card: GroupCard, mem: Optional[Dict[str, Any]]) -> Optional[float]:
        """開啟前問：升回上次的值 / 從 0 開始 / 取消。回傳目標值（None = 取消）。"""
        unit = card.unit
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("開啟輸出")
        b_back = None
        if mem and mem.get("level") is not None and abs(float(mem["level"])) > 0:
            lv = fmt_level(mem["level"], mem.get("unit") or unit)
            box.setText(f"{card.g['name']} 上次關閉前是 {lv}。\n\n要開啟輸出並以斜坡升回去嗎？")
            b_back = box.addButton(f"開啟並升回 {lv}", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        else:
            box.setText(f"{card.g['name']} 沒有記住的值。\n\n開啟輸出（從 0 開始）？")
        b_zero = box.addButton("開啟（維持 0）", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(b_back or b_zero)
        box.exec()
        if b_back is not None and box.clickedButton() is b_back:
            return float(mem["level"])
        if box.clickedButton() is b_zero:
            return 0.0
        return None

    def _power_on(self, card: GroupCard, target: float) -> None:
        be, refs, idx = self.backend, list(card.members), card.index
        rate = self.power_rate(card)
        if rate is None:
            return
        func = card.mode.currentData() if card.mode is not None else None

        def ok(jid):
            self.jobs[idx] = jid
            card.job = jid
            card.set_job({"target": target, "done": False, "then": "on"})
            self.message.emit(f"⏻ {card.g['name']}：開啟輸出，升到 {fmt_level(target, card.unit)}")
        self._run(lambda: be.power_on(refs, target, rate, func), ok, "開啟")

    def set_function(self, card: GroupCard, func: str) -> None:
        """換源功能（電流 / 電壓）：只在輸出關閉時；換完重新讀電源（單位、量程跟著變）。"""
        if any(bool(self.outputs.get(r)) for r in card.members):
            self.message.emit("輸出開著，不能換源功能（先關閉輸出）")
            card.update_values(self.levels, self.outputs, self.errors)
            return
        be, refs = self.backend, list(card.members)

        def work():
            for r in refs:
                be.set(r[: -len(".level")] + ".function", func)

        def ok(_r):
            self.message.emit(f"{card.g['name']}：源功能 → {'電流' if func == 'CURR' else '電壓'}")
            self.reload()
        self._run(work, ok, "切換源功能")

    def output(self, card: GroupCard, on: bool) -> None:
        be, refs = self.backend, list(card.members)

        def ok(res):
            for r, v in (res or {}).items():
                self.outputs[r] = v
            card.update_values(self.levels, self.outputs, self.errors)
        self._run(lambda: be.output(refs, on), ok, "輸出切換")

    def set_memory(self, index: int, slot: int, value: Optional[float]) -> None:
        self.groups[index]["memory"][slot] = value
        self.save()
        for c in self.cards:
            if c.index == index:
                c.g["memory"] = list(self.groups[index]["memory"])
                c._update_memory()

    def rename(self, index: int, name: str) -> None:
        self.groups[index]["name"] = name
        self.save()
        self.render()

    def ask_merge(self, names: List[str], vals: List[str]) -> Optional[str]:
        """成員目前值不同：回傳 'override' / 'average' / None（取消）。"""
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("合併群組")
        box.setText("成員目前的值不同：\n" + "\n".join(f"  {n}：{v}" for n, v in zip(names, vals)) +
                    "\n\n要怎麼同步？（會以斜坡慢慢移動）")
        b1 = box.addButton("覆寫（以 master 值）", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        b2 = box.addButton("平均", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return {b1: "override", b2: "average"}.get(box.clickedButton())

    def on_merge(self, ref: str, index: int) -> None:
        if self.busy or index >= len(self.groups):
            return
        new = lg.merge(self.groups, ref, index)
        tgt = next(g for g in new if ref in g["members"])
        members = [m for m in tgt["members"] if m in self.sources]
        res = [float(self.sources[m].get("resolution") or 1e-6) for m in members]
        target = None
        if lg.differs(self.levels, members, max(res) / 2):
            unit = self.sources[members[0]].get("unit", "A")
            mode = self.ask_merge([self.sources[m].get("label") or m for m in members],
                                  [fmt_level(self.levels.get(m), unit) for m in members])
            if mode is None:
                return
            target = lg.merge_target(self.levels, members, mode)
        self.groups = new
        self.jobs = {}
        self.save()
        self.render()
        if target is not None:
            card = next(c for c in self.cards if ref in c.members)
            self.ramp(card, target, None)

    def on_split(self, ref: str, at: int) -> None:
        if self.busy:
            return
        label = self.sources.get(ref, {}).get("label") or ref.split(".")[0]
        src = lg.find(self.groups, ref)
        if src is not None and len(self.groups[src]["members"]) == 1:
            # 只有自己：換位置
            g = self.groups.pop(src)
            self.groups.insert(at - (1 if at > src else 0), g)
        else:
            self.groups = lg.split(self.groups, ref, label, at)
        self.jobs = {}
        self.save()
        self.render()
