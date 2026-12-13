"""1.0.36：條件觸發設定視窗（「執行」分頁的「設定…」、量測監控的「條件…」）。

    edit_triggers(parent, config, channels) → 新的設定 dict；取消 → None
    LATEST：量測監控每收到一筆就更新（{"shot": {...}, "xmap": {...}}），設定視窗用它即時試算。
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal

from ...core.errors import ConfigError
from ...measure.conditions import (ACTIONS, OPS, QUANTITIES, SOUNDS, WHERES, Condition, ConditionGroup,
                                   GroupResult, TriggerSpec, format_result)
from . import theme

#: 量測監控最新一筆（設定視窗試算用）
LATEST: Dict[str, Any] = {"shot": None, "xmap": {}}

EXAMPLE = [{"channel": "S21", "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"}]


def _eng(v: Optional[float], unit: str = "") -> str:
    if v is None or not np.isfinite(v):
        return "—"
    a = abs(v)
    if unit in ("", "lin") and a and a < 1e-3:
        for k, p, lo in ((1e-6, "µ", 1e-8), (1e-9, "n", 1e-9), (1e-12, "p", 0)):
            if a >= lo:
                return f"{v / k:.3g} {p}"
        return f"{v / 1e-12:.3g} p"
    return f"{v:.4g}{(' ' + unit) if unit else ''}"


# ==========================================================================================
class ConditionTable(QtWidgets.QWidget):
    """一列一個條件：通道 / 量 / 看哪裡 / 比較 / 數值 / Polar 中心 / 頻率或範圍 / 最新一筆 / 狀態 / 刪除。"""

    changed = pyqtSignal()
    COLS = ["通道", "量", "看哪裡", "比較", "數值", "Polar 中心", "頻率 / 範圍", "最新一筆", "", ""]

    def __init__(self, channels: List[str], parent=None) -> None:
        super().__init__(parent)
        self.channels = channels or ["S21"]
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, len(self.COLS))
        self.table.setObjectName("triggerConditions")
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        h = self.table.horizontalHeader()
        for c, wd in enumerate((76, 150, 140, 92, 96, 88, 150, 170, 26, 36)):
            h.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(c, wd)
        h.setSectionResizeMode(7, QtWidgets.QHeaderView.ResizeMode.Stretch)
        h.setMinimumSectionSize(24)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setHorizontalHeaderItem(4, QtWidgets.QTableWidgetItem("數值"))
        self.table.horizontalHeaderItem(4).setToolTip("例如 -20 dB、1 µ、45°；範圍內 / 範圍外寫「下, 上」；≈ 寫「目標 ± 容許差」")
        self.table.setMinimumHeight(150)              # 至少看得到三列
        self.table.verticalHeader().setDefaultSectionSize(34)
        v.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        self.b_add = QtWidgets.QPushButton("＋ 新增條件")
        self.b_add.clicked.connect(lambda: (self.add_row(), self.changed.emit()))
        row.addWidget(self.b_add)
        row.addStretch()
        v.addLayout(row)

    # ---- 列 ---------------------------------------------------------------------------
    def _combo(self, items: Dict[str, str], cur: str) -> QtWidgets.QComboBox:
        c = QtWidgets.QComboBox()
        for k, t in items.items():
            c.addItem(t, k)
        c.setCurrentIndex(max(0, c.findData(cur)))
        c.currentIndexChanged.connect(lambda _i: (self._refresh_row_hints(), self.changed.emit()))
        return c

    def add_row(self, d: Optional[Dict[str, Any]] = None) -> None:
        d = dict(d or {"channel": self.channels[0], "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"})
        r = self.table.rowCount()
        self.table.insertRow(r)
        ch = QtWidgets.QComboBox()
        ch.setEditable(True)
        ch.addItems(self.channels)
        ch.setCurrentText(str(d.get("channel", self.channels[0])))
        ch.currentTextChanged.connect(lambda _t: self.changed.emit())
        q = self._combo({k: f"{n}{f' ({u})' if u else ''}" for k, (n, u) in QUANTITIES.items()}, d.get("quantity", "db"))
        w = self._combo({k: ("整條曲線" + t if k in ("any", "all") else t) for k, t in WHERES.items()}, d.get("where", "any"))
        op = self._combo(OPS, d.get("op", ">"))
        val = QtWidgets.QLineEdit(self._value_text(d))
        cen = QtWidgets.QLineEdit(", ".join(f"{float(x):g}" for x in (d.get("center") or [0, 0])))
        cen.setPlaceholderText("Re, Im")
        fr = QtWidgets.QLineEdit(self._freq_text(d))
        for e in (val, cen, fr):
            e.setMinimumWidth(40)
            e.textChanged.connect(lambda _t: self.changed.emit())
        now = QtWidgets.QLabel("—")
        ok = QtWidgets.QLabel("")
        ok.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rm = QtWidgets.QToolButton()
        rm.setText("🗑")
        rm.setToolTip("刪除這個條件")
        rm.clicked.connect(lambda _c=False, ww=rm: self._remove(ww))
        for c, wd in enumerate((ch, q, w, op, val, cen, fr, now, ok, rm)):
            self.table.setCellWidget(r, c, wd)
        self._refresh_row_hints()

    @staticmethod
    def _value_text(d: Dict[str, Any]) -> str:
        v = d.get("value", "")
        if d.get("op") in ("between", "outside") and isinstance(v, (list, tuple)):
            return ", ".join(str(x) for x in v)
        if d.get("op") == "near":
            return f"{v} ± {d.get('tol', 0)}"
        return str(v)

    @staticmethod
    def _freq_text(d: Dict[str, Any]) -> str:
        if d.get("where") == "at":
            return str(d.get("at", ""))
        if d.get("where") == "range":
            r = d.get("range") or ""
            return ", ".join(str(x) for x in r) if isinstance(r, (list, tuple)) else str(r)
        return ""

    def _remove(self, btn) -> None:
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 9) is btn:
                self.table.removeRow(r)
                self.changed.emit()
                return

    def _refresh_row_hints(self) -> None:
        for r in range(self.table.rowCount()):
            q = self.table.cellWidget(r, 1).currentData()
            w = self.table.cellWidget(r, 2).currentData()
            op = self.table.cellWidget(r, 3).currentData()
            cen, fr, val = self.table.cellWidget(r, 5), self.table.cellWidget(r, 6), self.table.cellWidget(r, 4)
            cen.setEnabled(q == "polar")
            fr.setEnabled(w in ("at", "range"))
            fr.setPlaceholderText({"at": "例如 5.12 GHz", "range": "起, 訖（例如 5.0 GHz, 5.1 GHz）"}.get(w, "—"))
            val.setPlaceholderText({"between": "下, 上", "outside": "下, 上", "near": "目標 ± 容許差"}.get(op, "例如 -20 dB / 1 µ"))

    # ---- 讀寫 ---------------------------------------------------------------------------
    def set_conditions(self, items: List[Dict[str, Any]]) -> None:
        self.table.setRowCount(0)
        for d in items:
            self.add_row(d)

    def conditions(self) -> List[Dict[str, Any]]:
        out = []
        for r in range(self.table.rowCount()):
            cw = self.table.cellWidget
            d: Dict[str, Any] = {"channel": cw(r, 0).currentText().strip(), "quantity": cw(r, 1).currentData(),
                                 "where": cw(r, 2).currentData(), "op": cw(r, 3).currentData()}
            text = cw(r, 4).text().strip()
            if d["op"] in ("between", "outside"):
                d["value"] = [s.strip() for s in re.split(r"[,;~]", text) if s.strip()]
            elif d["op"] == "near":
                parts = re.split(r"\s*(?:±|\+/-|\+-)\s*", text, maxsplit=1)
                d["value"] = parts[0].strip()
                d["tol"] = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "0"
            else:
                d["value"] = text
            if d["quantity"] == "polar":
                d["center"] = cw(r, 5).text().strip() or "0, 0"
            if d["where"] == "at":
                d["at"] = cw(r, 6).text().strip() or None
            elif d["where"] == "range":
                d["range"] = cw(r, 6).text().strip()
            out.append(d)
        return out

    def show_results(self, res: Optional[GroupResult]) -> None:
        parts = list(res.parts) if res is not None else []
        n = self.table.rowCount()
        ok_c, bad_c = theme.c("ok"), theme.c("err")
        for r in range(n):
            now, ok = self.table.cellWidget(r, 7), self.table.cellWidget(r, 8)
            p = parts[r] if r < len(parts) else None
            if p is None:
                now.setText("—")
                ok.setText("")
                continue
            unit = QUANTITIES[p.cond.quantity][1]
            at = f" @{p.x / 1e9:.6g} GHz" if p.x is not None and abs(p.x) >= 1e6 else ""
            now.setText(f"{_eng(p.value, unit)}{at}")
            ok.setText(f"<b style='color:{ok_c if p.ok else bad_c}'>{'✓' if p.ok else '✗'}</b>")

    def show_error_row(self, row: int, msg: str) -> None:
        if 0 <= row < self.table.rowCount():
            self.table.cellWidget(row, 7).setText(f"⚠ {msg}")
            self.table.cellWidget(row, 8).setText("")


# ==========================================================================================
class GroupEditor(QtWidgets.QWidget):
    """條件表 + 組合（全部 / 任一、同一頻率點）。"""

    changed = pyqtSignal()

    def __init__(self, channels: List[str], parent=None, confirm: bool = True) -> None:
        super().__init__(parent)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.table = ConditionTable(channels)
        v.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("<b>組合：</b>"))
        self.all = QtWidgets.QRadioButton("全部成立")
        self.any = QtWidgets.QRadioButton("任一成立")
        self.all.setChecked(True)
        self.same = QtWidgets.QCheckBox("必須在同一個頻率點成立")
        self.same.setToolTip("勾：每個條件要在同一個頻率點都成立（例如同一點 dB 夠大、又靠近原點）；"
                             "不勾：每個條件各自在曲線上任一點成立就好")
        for w in (self.all, self.any):
            row.addWidget(w)
        row.addSpacing(16)
        row.addWidget(self.same)
        self.confirm = QtWidgets.QSpinBox()
        self.confirm.setRange(1, 100)
        if confirm:
            row.addSpacing(16)
            row.addWidget(QtWidgets.QLabel("連續"))
            row.addWidget(self.confirm)
            row.addWidget(QtWidgets.QLabel("筆成立才觸發"))
            self.confirm.setToolTip("> 1：第一筆成立後在同一點再量，連續都成立才觸發（避免雜訊誤觸發；量的那幾筆都保留）")
        row.addStretch()
        v.addLayout(row)
        self.table.changed.connect(self.changed)
        for w in (self.all, self.any, self.same):
            w.toggled.connect(lambda _v: self.changed.emit())
        self.confirm.valueChanged.connect(lambda _v: self.changed.emit())

    def set_config(self, d: Dict[str, Any]) -> None:
        self.table.set_conditions(list(d.get("conditions") or []))
        (self.any if d.get("combine") == "any" else self.all).setChecked(True)
        self.same.setChecked(bool(d.get("same_point", False)))
        self.confirm.setValue(int(d.get("confirm", 1) or 1))

    def config(self) -> Dict[str, Any]:
        return {"combine": "any" if self.any.isChecked() else "all", "same_point": self.same.isChecked(),
                "conditions": self.table.conditions()}


class LeaveDialog(QtWidgets.QDialog):
    """自動結束的「離開條件」。"""

    def __init__(self, cfg: Optional[Dict[str, Any]], channels: List[str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("離開條件")
        self.resize(900, 300)
        v = QtWidgets.QVBoxLayout(self)
        tip = QtWidgets.QLabel("手動步進「自動結束」時，這些條件連續成立指定筆數就結束這一點。全部刪掉 = 用「觸發條件不再成立」。")
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.editor = GroupEditor(channels, confirm=False)
        self.editor.set_config(cfg or {"conditions": [{"channel": channels[0] if channels else "S21",
                                                       "quantity": "polar", "where": "any", "op": ">",
                                                       "value": "5 µ", "center": [0, 0]}]})
        v.addWidget(self.editor, 1)
        self.err = QtWidgets.QLabel()
        self.err.setStyleSheet(f"color:{theme.c('err')}")
        v.addWidget(self.err)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                        QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("確定")
        bb.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("取消")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self) -> None:
        try:
            ConditionGroup.from_config(self.editor.config())
        except ConfigError as e:
            self.err.setText(f"⚠ {e}")
            return
        self.accept()

    def config(self) -> Optional[Dict[str, Any]]:
        c = self.editor.config()
        return c if c["conditions"] else None


# ==========================================================================================
class TriggerDialog(QtWidgets.QDialog):
    def __init__(self, config: Optional[Dict[str, Any]], channels: List[str], parent=None,
                 running: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("triggerDialog")
        self.setWindowTitle("🎯 條件觸發設定")
        self.resize(1520, 720)
        self.channels = list(dict.fromkeys(channels)) or ["S21"]
        cfg = dict(config or {})
        if not cfg.get("conditions"):
            cfg.setdefault("conditions", [dict(EXAMPLE[0], channel=self.channels[0])])
        end = dict(cfg.get("auto_end") or {}) if isinstance(cfg.get("auto_end"), dict) else {}
        self.leave_cfg: Optional[Dict[str, Any]] = end.get("leave")

        root = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        self.enabled = QtWidgets.QCheckBox("啟用條件觸發")
        self.enabled.setStyleSheet("font-weight:600")
        top.addWidget(self.enabled)
        hint = QtWidgets.QLabel("自動掃描中，每一點量完第一筆就檢查；條件成立 → 執行「觸發後」的動作")
        hint.setStyleSheet("color:palette(placeholder-text)")
        top.addWidget(hint)
        top.addStretch()
        root.addLayout(top)

        cols = QtWidgets.QHBoxLayout()
        left = QtWidgets.QVBoxLayout()
        g1 = QtWidgets.QGroupBox("觸發條件")
        l1 = QtWidgets.QVBoxLayout(g1)
        self.group = GroupEditor(self.channels)
        l1.addWidget(self.group)
        left.addWidget(g1, 1)

        g2 = QtWidgets.QGroupBox("觸發後")
        l2 = QtWidgets.QVBoxLayout(g2)
        ar = QtWidgets.QHBoxLayout()
        self.act: Dict[str, QtWidgets.QRadioButton] = {}
        for k, t in ACTIONS.items():
            b = QtWidgets.QRadioButton(t)
            self.act[k] = b
            ar.addWidget(b)
        ar.addSpacing(24)
        self.sound = QtWidgets.QCheckBox("🔔 提示音")
        self.sound_style = QtWidgets.QComboBox()
        self.sound_style.setObjectName("triggerSoundStyle")
        self._fill_sounds()
        self.sound_style.currentIndexChanged.connect(lambda _i: self._sync_sound_buttons())
        self.sound_repeat = QtWidgets.QSpinBox()
        self.sound_repeat.setRange(1, 20)
        self.sound_repeat.setSuffix(" 次")
        self.b_try = QtWidgets.QPushButton("▶ 試聽")
        self.b_try.clicked.connect(self._try_sound)
        # 1.0.41：匯入自己的音檔（WAV，複製到 LAB/sounds/）；匯入的可以在這裡刪
        self.b_import = QtWidgets.QPushButton("📂 匯入…")
        self.b_import.setObjectName("triggerSoundImport")
        self.b_import.setToolTip("匯入自己的 WAV 音檔當提示音（複製到 LAB/sounds/；改名、刪除也可以在「設定 ▾ → 🔔 提示音…」）")
        self.b_import.clicked.connect(self._import_sound)
        self.b_del_sound = QtWidgets.QPushButton("🗑")
        self.b_del_sound.setObjectName("triggerSoundDelete")
        self.b_del_sound.setToolTip("刪掉這個匯入的音檔（內建的不能刪）")
        self.b_del_sound.clicked.connect(self._delete_sound)
        for w in (self.sound, self.sound_style, self.sound_repeat, self.b_try, self.b_import, self.b_del_sound):
            ar.addWidget(w)
        ar.addStretch()
        l2.addLayout(ar)

        self.manual_box = QtWidgets.QFrame()
        self.manual_box.setObjectName("triggerManualBox")
        self.manual_box.setStyleSheet(f"#triggerManualBox{{border-left:3px solid {theme.c('border')};}}")
        mb = QtWidgets.QVBoxLayout(self.manual_box)
        mb.setContentsMargins(14, 2, 2, 2)
        self.retain = QtWidgets.QCheckBox("保留此點所有暫存")
        r1 = QtWidgets.QHBoxLayout()
        r1.addWidget(self.retain)
        r1.addWidget(self._muted("（觸發時幫你勾上；量測監控裡還是可以取消）"))
        r1.addStretch()
        mb.addLayout(r1)
        self.auto_end = QtWidgets.QCheckBox("自動結束")
        r2 = QtWidgets.QHBoxLayout()
        r2.addWidget(self.auto_end)
        r2.addWidget(self._muted("（不勾 = 跟平常一樣，等你按「✅ 記錄並下一點」）"))
        r2.addStretch()
        mb.addLayout(r2)
        self.end_box = QtWidgets.QWidget()
        eb = QtWidgets.QGridLayout(self.end_box)
        eb.setContentsMargins(24, 0, 0, 0)
        self.until_count = QtWidgets.QRadioButton("量滿")
        self.end_count = QtWidgets.QSpinBox()
        self.end_count.setRange(1, 100000)
        self.until_leave = QtWidgets.QRadioButton("離開目標連續")
        self.leave_confirm = QtWidgets.QSpinBox()
        self.leave_confirm.setRange(1, 1000)
        self.b_leave = QtWidgets.QPushButton("設定離開條件…")
        self.b_leave.clicked.connect(self._edit_leave)
        self.leave_lbl = self._muted("")
        self.then_auto = QtWidgets.QRadioButton("回到自動掃描")
        self.then_manual = QtWidgets.QRadioButton("保持手動")
        self.max_shots = QtWidgets.QSpinBox()
        self.max_shots.setRange(1, 100000)
        self.max_seconds = QtWidgets.QDoubleSpinBox()
        self.max_seconds.setRange(0, 1e7)
        self.max_seconds.setDecimals(0)
        self.max_seconds.setSuffix(" s")
        self.max_seconds.setSpecialValueText("不限")
        eb.addWidget(self.until_count, 0, 0)
        eb.addLayout(_hrow(self.end_count, QtWidgets.QLabel("筆")), 0, 1)
        eb.addWidget(self.until_leave, 1, 0)
        eb.addLayout(_hrow(self.leave_confirm, QtWidgets.QLabel("筆"), self.b_leave, self.leave_lbl), 1, 1)
        then = QtWidgets.QButtonGroup(self)
        then.addButton(self.then_auto)
        then.addButton(self.then_manual)
        until = QtWidgets.QButtonGroup(self)
        until.addButton(self.until_count)
        until.addButton(self.until_leave)
        eb.addWidget(QtWidgets.QLabel("結束後："), 2, 0)
        eb.addLayout(_hrow(self.then_auto, self.then_manual,
                           self._muted("（保持手動 = 下一點起要自己取消勾「手動步進」）")), 2, 1)
        eb.addWidget(QtWidgets.QLabel("上限保護："), 3, 0)
        eb.addLayout(_hrow(QtWidgets.QLabel("最多"), self.max_shots, QtWidgets.QLabel("筆 或"), self.max_seconds,
                           self._muted("　按「✅ 記錄並下一點」可以提早結束")), 3, 1)
        mb.addWidget(self.end_box)
        # 1.0.38 觸發冷卻：a b c d 連續成立，在 b 切回自動掃描後，c 不會馬上又停
        self.cooldown = QtWidgets.QCheckBox("切回自動掃描後先不觸發")
        self.cooldown.setObjectName("triggerCooldown")
        r3 = QtWidgets.QHBoxLayout()
        r3.addWidget(self.cooldown)
        r3.addWidget(self._muted("（你按回自動，或自動結束後回到自動掃描時）"))
        r3.addStretch()
        mb.addLayout(r3)
        self.cool_box = QtWidgets.QWidget()
        cb = QtWidgets.QHBoxLayout(self.cool_box)
        cb.setContentsMargins(24, 0, 0, 0)
        self.cool_count = QtWidgets.QRadioButton("接下來")
        self.cool_points = QtWidgets.QSpinBox()
        self.cool_points.setRange(1, 100000)
        self.cool_leave = QtWidgets.QRadioButton("直到遇到條件不成立的點")
        cool = QtWidgets.QButtonGroup(self)
        cool.addButton(self.cool_count)
        cool.addButton(self.cool_leave)
        for w in (self.cool_count, self.cool_points, QtWidgets.QLabel("點不觸發"), QtWidgets.QLabel("　或　"),
                  self.cool_leave):
            cb.addWidget(w)
        cb.addWidget(self._muted("　之後自動恢復"))
        cb.addStretch()
        mb.addWidget(self.cool_box)
        l2.addWidget(self.manual_box)
        left.addWidget(g2)
        cols.addLayout(left, 1)

        g3 = QtWidgets.QGroupBox("用最新一筆試算")
        g3.setFixedWidth(340)
        l3 = QtWidgets.QVBoxLayout(g3)
        self.plot = pg.PlotWidget()
        self.plot.setObjectName("triggerPreviewPlot")
        self.plot.setMinimumHeight(260)
        theme.follow_plots(self.plot)                     # 1.0.41：底色、座標軸、標題都跟著背景
        theme.on_change(self, lambda d: d._recompute() if hasattr(d, "b_ok") else None, call_now=False)  # 曲線、門檻線重畫
        l3.addWidget(self.plot, 1)
        self.verdict = QtWidgets.QLabel()
        self.verdict.setWordWrap(True)
        self.verdict.setObjectName("triggerVerdict")
        l3.addWidget(self.verdict)
        cap = self._muted("改任何欄位都會立刻重算；量測沒在跑時用最後一次量到的數據")
        cap.setWordWrap(True)
        l3.addWidget(cap)
        cols.addWidget(g3)
        root.addLayout(cols, 1)

        self.err = QtWidgets.QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet(f"color:{theme.c('err')}")
        root.addWidget(self.err)
        br = QtWidgets.QHBoxLayout()
        self.b_save_def = QtWidgets.QPushButton("存成預設（settings.yaml）")
        self.b_save_def.clicked.connect(self._save_default)
        self.b_load_def = QtWidgets.QPushButton("載入預設")
        self.b_load_def.clicked.connect(self._load_default)
        br.addWidget(self.b_save_def)
        br.addWidget(self.b_load_def)
        br.addStretch()
        self.b_cancel = QtWidgets.QPushButton("取消")
        self.b_ok = QtWidgets.QPushButton("套用")
        self.b_ok.setDefault(True)
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok.clicked.connect(self._ok)
        br.addWidget(self.b_cancel)
        br.addWidget(self.b_ok)
        if running:
            br.addWidget(self._muted("量測中按「套用」立刻生效"))
        root.addLayout(br)

        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._recompute)
        self.set_config(cfg)
        self.group.changed.connect(self._timer.start)
        for w in (self.enabled, self.retain, self.auto_end, self.until_count, self.until_leave, self.then_auto,
                  self.sound, self.cooldown, self.cool_count, *self.act.values()):
            w.toggled.connect(lambda _v: (self._sync_enabled(), self._timer.start()))
        self._sync_enabled()
        self._recompute()

    @staticmethod
    def _muted(text: str) -> QtWidgets.QLabel:
        lb = QtWidgets.QLabel(text)
        lb.setStyleSheet("color:palette(placeholder-text)")
        return lb

    # ---- 設定 ↔ 畫面 -----------------------------------------------------------------------
    def set_config(self, d: Dict[str, Any]) -> None:
        self.enabled.setChecked(bool(d.get("enabled", True)))
        self.group.set_config(d)
        self.act.get(str(d.get("action", "manual")), self.act["manual"]).setChecked(True)
        self.sound.setChecked(bool(d.get("sound", True)))
        self._select_sound(str(d.get("sound_style", "chime") or "chime"))
        self.sound_repeat.setValue(int(d.get("sound_repeat", 3) or 3))
        self.retain.setChecked(bool(d.get("retain", True)))
        end = d.get("auto_end")
        e = dict(end) if isinstance(end, dict) else {}
        self.auto_end.setChecked(bool(end) and e.get("enabled", True) is not False)
        (self.until_leave if e.get("until") == "leave" else self.until_count).setChecked(True)
        self.end_count.setValue(int(e.get("count", 20) or 20))
        self.leave_confirm.setValue(int(e.get("leave_confirm", 3) or 3))
        (self.then_manual if e.get("then") == "manual" else self.then_auto).setChecked(True)
        self.max_shots.setValue(int(e.get("max_shots", 400) or 400))
        try:
            from ...core.units import parse_quantity

            self.max_seconds.setValue(parse_quantity(e.get("max_seconds", 600), "s"))
        except ConfigError:
            self.max_seconds.setValue(600)
        self.leave_cfg = e.get("leave")
        self._leave_text()
        cool = d.get("cooldown")
        c = dict(cool) if isinstance(cool, dict) else {}
        self.cooldown.setChecked(bool(cool) and c.get("enabled", True) is not False)
        (self.cool_leave if c.get("until") == "leave" else self.cool_count).setChecked(True)
        self.cool_points.setValue(int(c.get("points", 5) or 5))

    def config(self) -> Dict[str, Any]:
        d = {"enabled": self.enabled.isChecked(), **self.group.config(), "confirm": self.group.confirm.value(),
             "action": next(k for k, b in self.act.items() if b.isChecked()),
             "sound": self.sound.isChecked(), "sound_style": self.sound_style.currentData(),
             "sound_repeat": self.sound_repeat.value(), "retain": self.retain.isChecked()}
        end: Dict[str, Any] = {"enabled": self.auto_end.isChecked(),
                               "until": "leave" if self.until_leave.isChecked() else "count",
                               "count": self.end_count.value(), "leave_confirm": self.leave_confirm.value(),
                               "then": "manual" if self.then_manual.isChecked() else "auto",
                               "max_shots": self.max_shots.value(), "max_seconds": f"{self.max_seconds.value():g} s"}
        if self.leave_cfg:
            end["leave"] = self.leave_cfg
        d["auto_end"] = end
        d["cooldown"] = {"enabled": self.cooldown.isChecked(),
                         "until": "leave" if self.cool_leave.isChecked() else "count",
                         "points": self.cool_points.value()}
        return d

    def _sync_enabled(self) -> None:
        manual = self.act["manual"].isChecked()
        self.manual_box.setEnabled(manual)
        self.end_box.setEnabled(manual and self.auto_end.isChecked())
        self.cool_box.setEnabled(manual and self.cooldown.isChecked())
        self.cool_points.setEnabled(manual and self.cooldown.isChecked() and self.cool_count.isChecked())
        for w in (self.sound_style, self.sound_repeat, self.b_try, self.b_import):
            w.setEnabled(self.sound.isChecked())
        self._sync_sound_buttons()

    def _leave_text(self) -> None:
        if self.leave_cfg and self.leave_cfg.get("conditions"):
            try:
                self.leave_lbl.setText(ConditionGroup.from_config(self.leave_cfg).describe())
                return
            except ConfigError:
                pass
        self.leave_lbl.setText("（沒設 = 觸發條件不再成立）")

    def _edit_leave(self) -> None:
        dlg = LeaveDialog(self.leave_cfg, self.channels, self)
        if dlg.exec():
            self.leave_cfg = dlg.config()
            self._leave_text()

    # ---- 提示音（1.0.41：匯入的音檔） -----------------------------------------------------
    def _fill_sounds(self, select: Optional[str] = None) -> None:
        from .sound import all_sounds

        cur = select if select is not None else self.sound_style.currentData()
        self.sound_style.blockSignals(True)
        self.sound_style.clear()
        for k, t in all_sounds():
            self.sound_style.addItem(t, k)
        self.sound_style.blockSignals(False)
        if cur:
            self._select_sound(cur)

    def _select_sound(self, style: str) -> None:
        from .sound import user_label

        i = self.sound_style.findData(style)
        if i < 0 and style.startswith("user:"):           # 匯入的音檔被刪掉 / 改名：保留設定，播放時改用系統提示音
            self.sound_style.addItem(f"⚠ 找不到：{user_label(style)}（會改用系統提示音）", style)
            i = self.sound_style.count() - 1
        self.sound_style.setCurrentIndex(max(0, i))
        self._sync_sound_buttons()

    def _sync_sound_buttons(self) -> None:
        from .sound import sound_file

        if not hasattr(self, "b_del_sound"):
            return
        st = str(self.sound_style.currentData() or "")
        self.b_del_sound.setEnabled(self.sound.isChecked() and st.startswith("user:") and sound_file(st) is not None)

    def _import_sound(self) -> None:
        from .sound import SoundImportError, import_sound

        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "匯入提示音（WAV）", "", "WAV 音檔 (*.wav *.WAV)")
        if not path:
            return
        try:
            style = import_sound(path)
        except (SoundImportError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "匯入提示音", str(e))
            return
        self._fill_sounds(select=style)

    def _delete_sound(self) -> None:
        from .sound import SoundImportError, delete_sound, user_label

        st = str(self.sound_style.currentData() or "")
        if not st.startswith("user:"):
            return
        if QtWidgets.QMessageBox.question(
                self, "刪除提示音", f"刪掉匯入的音檔「{user_label(st)}」？\n（從 LAB/sounds/ 刪除，刪了就沒了；"
                "用到它的條件會改用系統提示音）") != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            delete_sound(st)
        except (SoundImportError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "刪除提示音", str(e))
            return
        self._fill_sounds(select="chime")

    def _try_sound(self) -> None:
        from .sound import play

        play(self.sound_style.currentData(), self.sound_repeat.value())

    # ---- 試算 ----------------------------------------------------------------------------
    def spec(self) -> TriggerSpec:
        s = TriggerSpec.from_config(self.config())
        assert s is not None
        return s

    def _recompute(self) -> None:
        self.err.setText("")
        self.b_ok.setEnabled(True)
        try:
            spec = self.spec()
        except ConfigError as e:
            self.err.setText(f"⚠ {e}")
            self.b_ok.setEnabled(False)
            self.group.table.show_results(None)
            self._verdict(None, "設定有誤，先改好才能套用")
            return
        shot, xmap = LATEST.get("shot"), LATEST.get("xmap") or {}
        if not shot:
            self.group.table.show_results(None)
            self._verdict(None, "還沒有量測數據（開始量測後這裡會用最新一筆試算）")
            self._draw(spec, None, {})
            return
        res = spec.group.evaluate(shot, xmap)
        self.group.table.show_results(res)
        if res.missing:
            self._verdict(False, f"最新一筆沒有這些通道：{', '.join(res.missing)}")
        elif res.ok:
            self._verdict(True, "這一筆<b>會觸發</b>" + ("：條件都成立" if spec.group.combine == "all" else ""))
        else:
            self._verdict(False, "這一筆<b>不會觸發</b>")
        self._draw(spec, shot, xmap)

    def _verdict(self, ok: Optional[bool], html: str) -> None:
        style = theme.tint("ok") if ok else theme.tint("warn") if ok is False else theme.tint("info")
        mark = "✓ " if ok else "✗ " if ok is False else ""
        self.verdict.setText(mark + html)
        self.verdict.setStyleSheet(style)

    def _draw(self, spec: TriggerSpec, shot: Optional[Dict[str, Any]], xmap: Dict[str, Any]) -> None:
        self.plot.clear()
        conds = spec.group.conditions
        if not conds:
            return
        c = next((c for c in conds if c.quantity == "polar"), conds[0])
        pi = self.plot.getPlotItem()
        fg = theme.c("plot_fg")
        if c.quantity == "polar":
            pi.setTitle(f"{c.channel} Polar（放大到中心附近）", color=fg, size="9pt")
            r = c._lim[0]
            cx, cy = c._center.real, c._center.imag
            th = np.linspace(0, 2 * np.pi, 181)
            if r > 0:
                self.plot.plot(cx + r * np.cos(th), cy + r * np.sin(th),
                               pen=pg.mkPen(theme.c("warn"), width=1.5, style=Qt.PenStyle.DashLine))
            if shot is not None and c.channel in shot:
                z = np.atleast_1d(np.asarray(shot[c.channel])).astype(complex)
                self.plot.plot(z.real, z.imag, pen=pg.mkPen(theme.c("curve"), width=1.5))
                k = int(np.argmin(np.abs(z - c._center)))
                self.plot.plot([z[k].real], [z[k].imag], pen=None, symbol="o", symbolSize=7,
                               symbolBrush=theme.c("err"), symbolPen=None)
            span = max(r * 2.2, 1e-12)
            pi.setAspectLocked(True)
            self.plot.setXRange(cx - span, cx + span, padding=0)
            self.plot.setYRange(cy - span, cy + span, padding=0)
            pi.setLabel("bottom", "Re")
            pi.setLabel("left", "Im")
            return
        pi.setAspectLocked(False)
        name, unit = QUANTITIES[c.quantity]
        pi.setTitle(f"{c.channel} {name}", color=fg, size="9pt")
        pi.setLabel("bottom", "頻率", units="Hz")
        pi.setLabel("left", name, units=unit if unit not in ("°",) else None)
        if shot is not None and c.channel in shot:
            xs, ys = c.values(xmap.get(c.channel), shot[c.channel])
            self.plot.plot(xs, ys, pen=pg.mkPen(theme.c("curve"), width=1.5))
        if c.op in ("between", "outside"):
            lines = list(c._lim)
        else:
            lines = [c._lim[0]]
        for y in lines:
            self.plot.addItem(pg.InfiniteLine(pos=y, angle=0, pen=pg.mkPen(theme.c("warn"), width=1.4,
                                                                             style=Qt.PenStyle.DashLine)))
        self.plot.enableAutoRange()

    # ---- 按鈕 -------------------------------------------------------------------------------
    def _ok(self) -> None:
        try:
            self.spec()
        except ConfigError as e:
            self.err.setText(f"⚠ {e}")
            return
        self.accept()

    def _save_default(self) -> None:
        try:
            self.spec()
        except ConfigError as e:
            self.err.setText(f"⚠ {e}")
            return
        try:
            from ...core import labfile
            from ...settings import settings

            s = settings()
            s.set("run_defaults.triggers", self.config())
            if s.path is not None:
                labfile.set_value(s.path, "run_defaults.triggers", self.config())
            self.err.setStyleSheet(f"color:{theme.c('ok')}")
            self.err.setText("已存成預設（新的量測方案會用這組條件）")
        except Exception as e:  # noqa: BLE001
            self.err.setStyleSheet(f"color:{theme.c('err')}")
            self.err.setText(f"⚠ 存檔失敗：{e}")

    def _load_default(self) -> None:
        from ...settings import setting

        d = setting("run_defaults.triggers", None)
        if not d or not (d.get("conditions") if isinstance(d, dict) else None):
            self.err.setStyleSheet(f"color:{theme.c('warn')}")
            self.err.setText("settings.yaml 還沒有存過條件")
            return
        self.set_config(dict(d))
        self._recompute()


def _hrow(*widgets) -> QtWidgets.QHBoxLayout:
    h = QtWidgets.QHBoxLayout()
    h.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        h.addWidget(w)
    h.addStretch()
    return h


def edit_triggers(parent, config: Optional[Dict[str, Any]], channels: List[str],
                  running: bool = False) -> Optional[Dict[str, Any]]:
    dlg = TriggerDialog(config, channels, parent, running=running)
    return dlg.config() if dlg.exec() else None


def summary(config: Optional[Dict[str, Any]]) -> str:
    """「執行」分頁 / 監控用的一段文字。"""
    if not config or not isinstance(config, dict) or not config.get("conditions"):
        return "還沒有設定條件"
    try:
        spec = TriggerSpec.from_config(config)
    except ConfigError as e:
        return f"⚠ 設定有誤：{e}"
    if spec is None:
        return "還沒有設定條件"
    return spec.describe() + ("　🔔" if spec.sound else "")
