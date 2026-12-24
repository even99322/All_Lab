"""左上：量測方案流程圖（節點圖編輯器）。

操作：
  * 拖動節點：自由擺放。
  * 從節點的輸出點（下方「完成後」/ 右側「每一點 ⟲」）拖到另一個節點 → 連線；拖到空白處 → 選單新增節點並連上。
  * 從「🎛 儀器參數」視窗拖進來：放在連線上 = 插入；放在節點上 = 接在它後面；放在空白處 = 未連接的節點。
  * 雙擊節點：Labber 式設定視窗。右鍵：編輯、切換掃描 / 固定、刪除…
  * Delete：刪除選取的節點或連線。Ctrl + 滾輪：縮放；中鍵拖曳：平移。
  * 掃描節點的迴圈範圍會自動畫框（框越外面 = 迴圈越外層）。
  * ▶ 預覽執行：光點沿連線走、輪到的節點發光、迴圈旁顯示第幾圈，看出整體跑完的節奏
    （只是動畫，不碰任何儀器、不改方案；點數多的迴圈播前 3 圈與最後 1 圈，中間快轉）。
"""
from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import QPointF, QRectF, Qt

from ....scheme import Block
from ....scheme.catalog import MANUAL, REPEAT
from ....scheme.compile import format_duration, loop_name, repeat_count, step_name
from ....scheme.graph import BODY, NEXT, START, GraphError
from ....settings import setting
from .. import theme
from .doc import WorkbenchDoc

MIME = "application/x-labcontrol-node"
W, H = 232.0, 68.0
PORT_R = 7.0
LEVEL_COLORS = ["#1c6dd0", "#7b2cbf", "#c2255c", "#0c8a7d", "#e8590c"]


def kind_color(key: str) -> QtGui.QColor:
    cols = setting("editor.colors", {}) or {}
    c = cols.get(key) or (cols.get("measure") if key not in ("dc", "param", "save", "wait", "start") else None)
    if c:
        return QtGui.QColor(c)
    return theme.qc("title" if key == "start" else "text2")


def _fmt(v) -> str:
    if v is None:
        return "?"
    return f"{v:.6g}" if isinstance(v, float) else str(v)


# ---------------------------------------------------------------------------
class PortItem(QtWidgets.QGraphicsEllipseItem):
    def __init__(self, node: "NodeItem", port: str, pos: QPointF, color: QtGui.QColor, label: str = "") -> None:
        super().__init__(-PORT_R, -PORT_R, 2 * PORT_R, 2 * PORT_R, node)
        self.node, self.port = node, port
        self.setPos(pos)
        self.setBrush(QtGui.QBrush(color))
        self.setPen(QtGui.QPen(theme.qc("node"), 2))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setZValue(3)
        self.setAcceptHoverEvents(True)
        self.setToolTip({NEXT: "完成後 →（拖到下一個節點）", BODY: "每一點 ⟲（迴圈內容：拖到要在每一點執行的節點）",
                         "in": "輸入"}.get(port, port))
        if label:
            t = QtWidgets.QGraphicsSimpleTextItem(label, node)
            t.setBrush(QtGui.QBrush(theme.readable(color)))
            f = t.font()
            f.setPointSizeF(8)
            t.setFont(f)
            br = t.boundingRect()
            if port == BODY:
                t.setPos(pos.x() + 10, pos.y() - br.height() - 2)
            else:
                t.setPos(pos.x() + 10, pos.y() - 2)

    def hoverEnterEvent(self, e) -> None:
        self.setScale(1.35)

    def hoverLeaveEvent(self, e) -> None:
        self.setScale(1.0)

    def scene_center(self) -> QPointF:
        return self.mapToScene(QPointF(0, 0))


class NodeItem(QtWidgets.QGraphicsObject):
    def __init__(self, view: "FlowView", nid: str) -> None:
        super().__init__()
        self.view, self.nid = view, nid
        self.setFlags(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setZValue(2)
        self.ports: Dict[str, PortItem] = {}
        self.title, self.sub, self.badge, self.color_key = "", "", "", "wait"
        self.h = H
        self.level = "ok"
        self._drop_hl = False
        self.refresh()

    # ---- 內容 ------------------------------------------------------------
    @property
    def doc(self) -> WorkbenchDoc:
        return self.view.doc

    def block(self) -> Optional[Block]:
        return self.doc.node(self.nid)

    def refresh(self) -> None:
        for p in self.ports.values():
            p.setParentItem(None)
            if p.scene():
                p.scene().removeItem(p)
        for c in list(self.childItems()):
            if isinstance(c, QtWidgets.QGraphicsSimpleTextItem):
                c.setParentItem(None)
                if c.scene():
                    c.scene().removeItem(c)
        self.ports = {}
        b = self.block()
        self.title, self.sub, self.badge, self.color_key = describe(self.doc, self.nid, b)
        self.prepareGeometryChange()
        self.h = H + max(0, min(4, len(self.sub.split("\n"))) - 2) * 16      # 量測方塊：多兩行設定
        col = kind_color(self.color_key)
        if self.nid != START:
            self.ports["in"] = PortItem(self, "in", QPointF(W / 2, 0), theme.qc("port"))
        self.ports[NEXT] = PortItem(self, NEXT, QPointF(W / 2, self.h), theme.qc("text2"),
                                    "完成後" if b is not None and b.is_loop else "")
        if b is not None and b.is_loop:
            self.ports[BODY] = PortItem(self, BODY, QPointF(W, self.h / 2), col, "每一點 ⟲")
        iss = self.doc.result.issues_for(self.nid) if self.nid != START else []
        self.level = "error" if any(i.level == "error" for i in iss) else \
            "warning" if any(i.level == "warning" for i in iss) else "ok"
        self.setToolTip("\n".join(f"{'✖' if i.level == 'error' else '⚠' if i.level == 'warning' else 'ℹ'} "
                                  f"{i.message}" for i in iss) or self.sub)
        self.update()

    # ---- 繪圖 ------------------------------------------------------------
    def boundingRect(self) -> QRectF:
        return QRectF(-4, -4, W + 8, self.h + 8)

    def paint(self, p: QtGui.QPainter, opt, widget=None) -> None:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        col = kind_color(self.color_key)
        r = QRectF(0, 0, W, self.h)
        sel = self.isSelected() or self.doc.selected == self.nid
        border = theme.qc("err") if self.level == "error" else theme.qc("orange") if self.level == "warning" else \
            theme.qc("accent") if sel else theme.qc("node_border")
        if self._drop_hl:
            border = theme.qc("hl")
        p.setPen(QtGui.QPen(border, 2.6 if (sel or self.level != "ok" or self._drop_hl) else 1.2))
        p.setBrush(theme.qc("node") if self.nid != START else theme.qc("node_start"))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(0, 0, 7, self.h), 4, 4)
        f = p.font()
        f.setPointSizeF(10.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(theme.readable(col))
        p.drawText(QRectF(16, 6, W - 90, 22), Qt.AlignmentFlag.AlignVCenter, self.title)
        f.setBold(False)
        f.setPointSizeF(8.8)
        p.setFont(f)
        p.setPen(theme.qc("node_text"))
        fm = QtGui.QFontMetrics(f)
        lines = self.sub.split("\n")[:4]
        for i, line in enumerate(lines):
            warn = line.startswith("⚠")
            if warn:
                p.setPen(theme.qc("orange"))
            p.drawText(QRectF(16, 29 + i * 16, W - 22, 16), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(line, Qt.TextElideMode.ElideRight, int(W - 24)))
            if warn:
                p.setPen(theme.qc("node_text"))
        if self.badge:
            f.setPointSizeF(8)
            f.setBold(True)
            p.setFont(f)
            bw = QtGui.QFontMetrics(f).horizontalAdvance(self.badge) + 14
            br = QRectF(W - bw - 8, 8, bw, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(br, 9, 9)
            p.setPen(QtGui.QColor("white"))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, self.badge)

    # ---- 互動 ------------------------------------------------------------
    def itemChange(self, change, value):
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.view.node_moved(self)
        return super().itemChange(change, value)

    def mousePressEvent(self, e) -> None:
        self.view.doc.select(self.nid)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        super().mouseReleaseEvent(e)
        self.view.commit_moves()

    def mouseDoubleClickEvent(self, e) -> None:
        self.view.edit_node(self.nid)

    def contextMenuEvent(self, e) -> None:
        self.view.node_menu(self.nid, e.screenPos())


class BackgroundItem(QtWidgets.QGraphicsObject):
    """1.0.6：「背景＋去背」開關打開時，流程最下面的一個精簡方塊（點它 → 「檔案設置」的「Data 方塊」分頁設定）。"""
    BW, BH = 232.0, 50.0

    def __init__(self, view: "FlowView") -> None:
        super().__init__()
        self.view = view
        self.setZValue(2)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.level = "ok"
        self.sub = ""
        self.refresh()

    def refresh(self) -> None:
        from ....scheme import background as bgmod

        doc = self.view.doc
        c = bgmod.config(doc.scheme)
        self.sub = f"{bgmod.summary(doc.scheme, doc.catalog)} → {c['suffix'] or '_debg'}"
        iss = doc.result.issues_for(bgmod.BG_ID)
        self.level = "error" if any(i.level == "error" for i in iss) else \
            "warning" if any(i.level == "warning" for i in iss) else "ok"
        self.setToolTip("\n".join(f"{'✖' if i.level == 'error' else '⚠'} {i.message}" for i in iss
                                  if i.level != "info")
                        or "主量測完成後：勾選的電源設到背景電流 → 用相同的 VNA 設定量一條背景 → 存背景檔 → 去背\n"
                           "點一下在「檔案設置 → Data 方塊」設定")
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(-4, -4, self.BW + 8, self.BH + 8)

    def paint(self, p: QtGui.QPainter, opt, widget=None) -> None:
        from ....scheme import background as bgmod

        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        col = kind_color("save")
        sel = self.view.doc.selected == bgmod.BG_ID
        border = theme.qc("err") if self.level == "error" else theme.qc("orange") if self.level == "warning" else \
            theme.qc("accent") if sel else theme.qc("node_border")
        r = QRectF(0, 0, self.BW, self.BH)
        p.setPen(QtGui.QPen(border, 2.6 if (sel or self.level != "ok") else 1.2, Qt.PenStyle.DashLine))
        p.setBrush(theme.qc("node"))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(0, 0, 7, self.BH), 4, 4)
        f = p.font()
        f.setPointSizeF(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(theme.readable(col))
        p.drawText(QRectF(16, 4, self.BW - 24, 20), Qt.AlignmentFlag.AlignVCenter, "背景＋去背")
        f.setBold(False)
        f.setPointSizeF(8.6)
        p.setFont(f)
        p.setPen(theme.qc("node_text"))
        fm = QtGui.QFontMetrics(f)
        p.drawText(QRectF(16, 25, self.BW - 22, 18), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.sub, Qt.TextElideMode.ElideRight, int(self.BW - 24)))

    def mousePressEvent(self, e) -> None:
        from ....scheme import background as bgmod

        self.view._scene.clearSelection()
        self.view.doc.select(bgmod.BG_ID)
        self.view.viewport().update()
        e.accept()

    def contextMenuEvent(self, e) -> None:
        m = QtWidgets.QMenu()
        m.addAction("關閉背景＋去背", lambda: self.view.set_background(False))
        m.exec(e.screenPos())


class EdgeItem(QtWidgets.QGraphicsPathItem):
    def __init__(self, view: "FlowView", src: str, port: str, dst: str, color: QtGui.QColor) -> None:
        super().__init__()
        self.view, self.src, self.port, self.dst = view, src, port, dst
        self.color = color
        self.setZValue(1)
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setAcceptHoverEvents(True)
        self._hl = False
        self.setToolTip("每一點 ⟲（迴圈內容）" if port == BODY else "完成後 →")
        self.update_path()

    def update_path(self) -> None:
        a = self.view.items_by_id.get(self.src)
        b = self.view.items_by_id.get(self.dst)
        if a is None or b is None or self.port not in a.ports:
            return
        p1 = a.ports[self.port].scene_center()
        p2 = b.ports["in"].scene_center()
        path = QtGui.QPainterPath(p1)
        dy = max(40.0, abs(p2.y() - p1.y()) * 0.5)
        left_in = b.mapToScene(QPointF(0, b.h / 2))
        if self.port == BODY and left_in.x() > p1.x() + 20 and abs(left_in.y() - p1.y()) < b.h * 1.5:
            # 迴圈內容在右邊同一列：水平接到節點左側，看起來像手繪的「往右展開」
            dx = max(30.0, (left_in.x() - p1.x()) * 0.5)
            path.cubicTo(p1 + QPointF(dx, 0), left_in - QPointF(dx, 0), left_in)
        elif self.port == BODY:
            dx = max(50.0, abs(p2.x() - p1.x()) * 0.5)
            path.cubicTo(p1 + QPointF(dx, 0), p2 - QPointF(0, dy), p2)
        else:
            path.cubicTo(p1 + QPointF(0, dy), p2 - QPointF(0, dy), p2)
        self.setPath(path)
        self._apply_pen()

    def _apply_pen(self) -> None:
        w = 3.2 if (self.isSelected() or self._hl) else 2.0
        c = theme.qc("hl") if self._hl else (theme.qc("accent") if self.isSelected() else theme.readable(self.color))
        pen = QtGui.QPen(c, w)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)

    def set_highlight(self, on: bool) -> None:
        if on != self._hl:
            self._hl = on
            self._apply_pen()

    def shape(self) -> QtGui.QPainterPath:
        s = QtGui.QPainterPathStroker()
        s.setWidth(14)
        return s.createStroke(self.path())

    def paint(self, p: QtGui.QPainter, opt, widget=None) -> None:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(self.pen())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(self.path())
        # 箭頭
        path = self.path()
        end = path.pointAtPercent(1.0)
        before = path.pointAtPercent(0.97)
        ang = math.atan2(end.y() - before.y(), end.x() - before.x())
        sz = 9.0
        pts = [end, end - QPointF(math.cos(ang - 0.45) * sz, math.sin(ang - 0.45) * sz),
               end - QPointF(math.cos(ang + 0.45) * sz, math.sin(ang + 0.45) * sz)]
        p.setBrush(self.pen().color())
        p.drawPolygon(QtGui.QPolygonF(pts))

    def itemChange(self, change, value):
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self._apply_pen()
        return super().itemChange(change, value)


# ---------------------------------------------------------------------------
def _q(v: Any) -> str:
    """量測方塊設定值的顯示：「5.024800000 GHz」→「5.0248 GHz」。"""
    text = str(v).strip()
    parts = text.split()
    try:
        num = float(parts[0])
    except (ValueError, IndexError):
        return text
    return f"{num:.10g}" + (" " + " ".join(parts[1:]) if len(parts) > 1 else "")


def _pulse_text(st: Dict[str, Any], length: str) -> str:
    """單純的方波寫「脈衝 2 µs」；自己編的波形寫各段。"""
    from ....core import waveform
    from ....core.units import parse_quantity

    try:
        if st.get("waveform") and not waveform.is_plain_square(waveform.parse(st["waveform"])):
            return "脈衝 " + waveform.describe(st["waveform"], parse_quantity(st.get("pulse_length", "2 us"), "s"), 2)
    except Exception:  # noqa: BLE001 — 寫錯的波形由「檢查與估時」說明
        return "脈衝波形有誤"
    return f"脈衝 {length}"


def wave_details(st: Dict[str, Any]) -> List[str]:
    """量時域波形的方塊：載波頻率、脈衝與記錄長度、解析度、平均、功率。"""
    def q(key: str) -> str:
        return _q(st[key]).replace(" us", " µs") if key in st else "儀器目前值"
    return [f"載波 {q('center_freq')} · {q('power')}", f"{_pulse_text(st, q('pulse_length'))} · 記錄 {q('record_length')}",
            f"每點 {q('time_step')} · 平均 {q('shots')} 次"]


def spec_details(st: Dict[str, Any]) -> List[str]:
    """量頻譜的方塊：中心、範圍、解析度、平均。"""
    def q(key: str) -> str:
        return _q(st[key]) if key in st else "儀器目前值"
    return [f"頻譜 {q('center_freq')} · 寬 {q('spec_span')}", f"RBW {q('rbw')} · 平均 {q('spec_averages')} 次"]


def measure_details(st: Dict[str, Any], kind: str, traces: Any = (), time_traces: Any = (), power_traces: Any = ()) -> List[str]:
    """流程圖上量測方塊的設定（0.0.28）：頻率、點數、IF 頻寬、平均、功率。
    沒有在方塊裡設定的項目 = 量測時用儀器當時的值 → 用「⚠ … 用儀器目前值」提醒，免得忘了改。"""
    if traces and set(traces) <= set(time_traces):
        return wave_details(st)
    if traces and set(traces) <= set(power_traces):
        return spec_details(st)
    if not any(k in st for k in ("start_freq", "stop_freq", "center_freq", "span", "points", "if_bw")) \
            and kind not in ("vna", ""):
        return []
    lines = []
    if "start_freq" in st or "stop_freq" in st:
        lines.append(f"{_q(st.get('start_freq', '?'))} → {_q(st.get('stop_freq', '?'))}")
    elif "center_freq" in st or "span" in st:
        lines.append(f"中心 {_q(st.get('center_freq', '?'))} · 寬 {_q(st.get('span', '?'))}")
    else:
        lines.append("⚠ 頻率：用儀器目前值")
    parts, parts2 = [], []
    if "points" in st:
        parts.append(f"{_q(st['points'])} 點")
    if "if_bw" in st:
        parts.append(f"IF {_q(st['if_bw'])}")
    if "averages" in st:
        try:
            parts2.append("平均 關" if int(float(str(st["averages"]).split()[0])) <= 0 else f"平均 {_q(st['averages'])}")
        except (ValueError, IndexError):
            parts2.append(f"平均 {_q(st['averages'])}")
    if "power" in st:
        parts2.append(f"功率 {_q(st['power'])}")
    missing = [label for key, label in (("points", "點數"), ("if_bw", "IF"), ("averages", "平均"))
               if key not in st]
    if parts:
        lines.append(" · ".join(parts))
    if parts2:
        lines.append(" · ".join(parts2))
    if missing:
        lines.append(f"⚠ {'、'.join(missing)}：用儀器目前值")
    return lines[:3]


def t_is_repeat(b: Block) -> bool:
    return b.target == REPEAT


def _describe_manual(b: Block) -> Tuple[str, str, str, str]:
    name = step_name(b)
    if b.is_loop:
        n = b.sweep_values_count()
        sub = f"{name}\n{_fmt(b.start)} → {_fmt(b.stop)} {b.unit} · {n} 個值，每個停下來等人調"
        return "手動掃描", sub + (f"\n{b.prompt}" if b.prompt else ""), "✋ 迴圈 ⟲", "param"
    goal = f"{name}{f' = {_fmt(b.value)} {b.unit}' if b.value is not None else '：調好後填值'}" if name else ""
    return "人工步驟", "\n".join(x for x in (goal, b.prompt) if x) or "停下來等人，按「繼續」再量", "✋ 停一下", "param"


def describe(doc: WorkbenchDoc, nid: str, b: Optional[Block]) -> Tuple[str, str, str, str]:
    """(標題, 說明, 標籤, 顏色 key)"""
    cat = doc.catalog
    if nid == START:
        return "開始", "量測從這裡開始", "", "start"
    if b is None:
        return "?", "", "", "wait"
    if b.kind == "set" and t_is_repeat(b):
        sub = f"{repeat_count(b)} 次" + (f" · 每次之間等 {_fmt(b.settle)} s" if b.settle else "")
        return "重複", sub + "\n括號裡的方塊再做 N 次", "迴圈 ⟲", "param"
    if b.kind == "set" and b.target == MANUAL:
        return _describe_manual(b)
    if b.kind == "set":
        t = cat.target(b.target)
        name = t.short if t else (b.target or "（未選目標）")
        key = "param" if (t is None or t.group == "param") else "dc"
        title = (t.kind_label if t and t.group != "param" else "參數") if t else "設定"
        if b.is_loop:
            n = b.sweep_values_count()
            step = f"{b.points} 點" if b.points else f"步進 {_fmt(b.step)}"
            extra = []
            if b.interp == "log":
                extra.append("對數")
            if b.alternate:
                extra.append("來回")
            sub = f"{name}\n{_fmt(b.start)} → {_fmt(b.stop)} {b.unit} · {step}" + \
                  (f"（{n} 點）" if n and not b.points else "") + (f" · {'、'.join(extra)}" if extra else "")
            return title, sub, "掃描 ⟲", key
        return title, f"{name}\n= {_fmt(b.value)} {b.unit}", "固定", key
    if b.kind == "measure":
        m = cat.measurer(b.instrument)
        sub = f"{m.short if m else b.instrument} · {'/'.join(b.traces) or '—'}"
        detail = measure_details(b.settings or {}, (m.kind if m else "") or "", b.traces, m.time_traces if m else (),
                                 m.power_traces if m else ())
        return (m.head if m else "量測"), "\n".join([sub, *detail]), "量測", ((m.kind or "measure") if m else "measure")
    if b.kind == "debg":
        return "去背", f"主數據 ÷ 背景 → *{b.suffix or '_debg'}\n" + (f"存到 {b.dest}" if b.dest else "存在數據旁邊"), \
            "處理", "save"
    if b.kind == "save":
        r = doc.result
        if any(b.id in ids for ids in getattr(r, "post_blocks", []) or []):
            name = b.file_name or "（主檔名_bg.nc）"
            return "Data（背景）", f"主量測完成後量一次背景\n{name}", "存檔", "save"
        extra = next((e for e in getattr(r, "extras", []) or [] if e["block"] == b.id), None)
        if extra is not None:
            names = "、".join(loop_name(lp) for lp in r.loops[:extra["depth"]])
            fmts = "+".join(extra["formats"]) or "未選格式"
            sub = (f"每個{names}值存一個檔" if extra["depth"] else "整個量測一個檔") + f"\n{extra['file_name']}（{fmts}）"
            return "Data（額外）", sub, "存檔", "save"
        if r.save is not None and r.save.id == b.id and r.split_depth:
            names = "、".join(loop_name(lp) for lp in r.loops[:r.split_depth])
            sub = f"每次{names}走一步存一個檔\n共 {getattr(r, 'n_files_main', 0) or r.n_files} 個檔（點一下設定命名）"
        else:
            sub = "整個量測存成一個檔\n檔名與格式見下面「檔案設置」"
        return "Data", sub, "存檔", "save"
    if b.kind == "wait":
        return "等待", f"{_fmt(b.seconds)} s", "", "wait"
    return b.kind, "", "", "wait"


# ---------------------------------------------------------------------------
class FlowScene(QtWidgets.QGraphicsScene):
    def __init__(self, view: "FlowView") -> None:
        super().__init__()
        self.view = view

    def drawBackground(self, p: QtGui.QPainter, rect: QRectF) -> None:
        p.fillRect(rect, theme.qc("canvas"))
        step = 24
        p.setPen(QtGui.QPen(theme.qc("grid"), 1.4))
        x0 = int(math.floor(rect.left() / step) * step)
        y0 = int(math.floor(rect.top() / step) * step)
        pts = [QPointF(x, y) for x in range(x0, int(rect.right()) + step, step)
               for y in range(y0, int(rect.bottom()) + step, step)]
        if len(pts) < 20000:
            p.drawPoints(QtGui.QPolygonF(pts))
        self.view.draw_loop_frames(p)


class FlowView(QtWidgets.QGraphicsView):
    rename_group = QtCore.pyqtSignal(str)          # 0.0.31：改電磁鐵組名稱（視窗處理）

    def __init__(self, doc: WorkbenchDoc, parent: Optional[QtWidgets.QWidget] = None) -> None:
        self._scene = None
        super().__init__(parent)
        self.doc = doc
        self._scene = FlowScene(self)
        self.setScene(self._scene)
        self.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag)
        self.setViewportUpdateMode(QtWidgets.QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setAcceptDrops(True)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.items_by_id: Dict[str, NodeItem] = {}
        self.edges: List[EdgeItem] = []
        self._moved: Dict[str, Tuple[float, float]] = {}
        self._link_drag: Optional[Tuple[PortItem, QtWidgets.QGraphicsPathItem]] = None
        self._pan: Optional[QPointF] = None
        self._drop_edge: Optional[EdgeItem] = None
        self._drop_node: Optional[NodeItem] = None
        self._rebuilding = False
        self._first = True
        self.bg_item: Optional[BackgroundItem] = None
        self.bg_link = None
        doc.changed.connect(self._on_changed)
        doc.selection_changed.connect(self._on_selection)
        self._scene.selectionChanged.connect(self._scene_selection)
        self.rebuild()
        theme.on_change(self, FlowView._theme_changed, call_now=False)

    # ---- 重建 ------------------------------------------------------------
    def _on_changed(self, origin: object) -> None:
        if origin is self:
            for it in self.items_by_id.values():
                it.refresh()
            if self.bg_item is not None:
                self.bg_item.refresh()
            self.viewport().update()
            return
        self.rebuild()

    def rebuild(self) -> None:
        self._rebuilding = True
        self._scene.clear()
        self.items_by_id.clear()
        self.edges.clear()
        g = self.doc.graph
        for nid in [START, *g.nodes]:
            it = NodeItem(self, nid)
            x, y = g.pos.get(nid, (0.0, 0.0))
            it.setPos(x, y)
            self._scene.addItem(it)
            self.items_by_id[nid] = it
            if nid == self.doc.selected:
                it.setSelected(True)
        depth = {}
        for (src, port), dst in g.links.items():
            if port == BODY:
                depth[src] = len(g.loop_parents(src))
        for (src, port), dst in g.links.items():
            col = QtGui.QColor(LEVEL_COLORS[depth.get(src, 0) % len(LEVEL_COLORS)]) if port == BODY \
                else theme.qc("edge")
            e = EdgeItem(self, src, port, dst, col)
            self._scene.addItem(e)
            self.edges.append(e)
        self.bg_item = None
        self.bg_link = None
        from ....scheme import background as bgmod

        if bgmod.enabled(self.doc.scheme):
            self._add_background_item()
        self._update_scene_rect()
        self._rebuilding = False
        if self._first:
            self._first = False
            QtCore.QTimer.singleShot(0, self.fit_all)

    def _add_background_item(self) -> None:
        """放在主流程最後一個節點下方，用虛線接上（只是顯示；執行順序固定在主量測之後）。"""
        g = self.doc.graph
        tail = g.chain_tail(START)
        tail_item = self.items_by_id.get(tail)
        nodes = [it for nid, it in self.items_by_id.items() if nid != START]
        bottom = max((it.sceneBoundingRect().bottom() for it in nodes), default=0.0)
        x = tail_item.pos().x() if tail_item is not None else 0.0
        self.bg_item = BackgroundItem(self)
        self.bg_item.setPos(x, bottom + 44)
        self._scene.addItem(self.bg_item)
        if tail_item is not None:
            a = tail_item.mapToScene(QPointF(W / 2, tail_item.h))
            b = self.bg_item.mapToScene(QPointF(BackgroundItem.BW / 2, 0))
            path = QtGui.QPainterPath(a)
            path.lineTo(b)
            self.bg_link = self._scene.addPath(path, QtGui.QPen(theme.qc("edge"), 1.4, Qt.PenStyle.DashLine))
            self.bg_link.setZValue(1)

    def set_background(self, on: bool) -> None:
        from ....scheme import background as bgmod

        def fn(s):
            if on and not bgmod.enabled(s) and bgmod.adopt_explicit(s):
                return                                         # 原本的四個節點收成一個
            bgmod.set_enabled(s, on, self.doc.catalog)
        self.doc.mutate(fn, select=bgmod.BG_ID if on else None)

    def _theme_changed(self) -> None:
        self.rebuild()
        self.resetCachedContent()
        self.viewport().update()

    def _update_scene_rect(self) -> None:
        r = self._scene.itemsBoundingRect().adjusted(-400, -300, 600, 500)
        self._scene.setSceneRect(r)

    def fit_all(self) -> None:
        r = self._scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
        if r.isValid():
            self.fitInView(r, Qt.AspectRatioMode.KeepAspectRatio)
            if self.transform().m11() > 1.0:
                self.resetTransform()
                self.centerOn(r.center())

    # ---- 迴圈框 -------------------------------------------------------------
    def draw_loop_frames(self, p: QtGui.QPainter) -> None:
        g = self.doc.graph
        loops = [n for n, b in g.nodes.items() if b.is_loop and (n, BODY) in g.links]
        if not loops:
            return
        info = {lp.block.id: lp for lp in self.doc.result.loops}
        # 由外到內畫（外層框較大）
        for nid in sorted(loops, key=lambda n: len(g.loop_parents(n))):
            members = [nid, *g.body_nodes(nid)]
            rects = [self.items_by_id[m].sceneBoundingRect() for m in members if m in self.items_by_id]
            if not rects:
                continue
            r = rects[0]
            for rr in rects[1:]:
                r = r.united(rr)
            inner_depth = self._max_inner_depth(nid)
            pad = 14 + 12 * inner_depth
            r = r.adjusted(-pad, -pad - 18, pad, pad)
            lvl = len(g.loop_parents(nid))
            col = theme.readable(LEVEL_COLORS[lvl % len(LEVEL_COLORS)])
            fill = QtGui.QColor(col)
            fill.setAlpha(22 if theme.is_dark() else 14)
            pen = QtGui.QPen(col, 1.6, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawRoundedRect(r, 14, 14)
            b = g.nodes[nid]
            t = self.doc.catalog.target(b.target)
            lp = info.get(nid)
            name = lp.axis_name if lp else (t.short if t else b.target)
            n = lp.n if lp else b.sweep_values_count()
            label = f"⟲ 迴圈 {lvl + 1}：{name}（{n} 點）"
            f = p.font()
            f.setPointSizeF(9)
            f.setBold(True)
            p.setFont(f)
            p.setPen(col)
            p.drawText(QRectF(r.left() + 12, r.top() + 2, r.width() - 24, 18),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

    def _max_inner_depth(self, nid: str) -> int:
        g = self.doc.graph
        best = 0
        for m in g.body_nodes(nid):
            b = g.nodes.get(m)
            if b is not None and b.is_loop and (m, BODY) in g.links:
                best = max(best, 1 + self._max_inner_depth(m))
        return best

    # ---- 移動 ------------------------------------------------------------
    def node_moved(self, it: NodeItem) -> None:
        if self._rebuilding:
            return
        self._moved[it.nid] = (it.pos().x(), it.pos().y())
        for e in self.edges:
            if e.src == it.nid or e.dst == it.nid:
                e.update_path()
        self.viewport().update()

    def commit_moves(self) -> None:
        if self._moved:
            moved, self._moved = self._moved, {}
            self.doc.move_nodes(moved, origin=self)
            self._update_scene_rect()

    # ---- 選取 ------------------------------------------------------------
    def _scene_selection(self) -> None:
        if self._rebuilding:
            return
        sel = [i for i in self._scene.selectedItems() if isinstance(i, NodeItem)]
        if len(sel) == 1:
            self.doc.select(sel[0].nid)
        elif not sel:
            self.doc.select(None)
        self.viewport().update()

    def _on_selection(self, nid) -> None:
        it = self.items_by_id.get(nid) if nid else None
        if it is not None and not it.isSelected():
            self._rebuilding = True
            self._scene.clearSelection()
            it.setSelected(True)
            self._rebuilding = False
            self.ensureVisible(it, 40, 40)
        self.viewport().update()

    # ---- 滑鼠：連線、平移 -------------------------------------------------------
    def mousePressEvent(self, e: QtGui.QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.MiddleButton:
            self._pan = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        item = self.itemAt(e.position().toPoint())
        if isinstance(item, PortItem) and item.port in (NEXT, BODY) and e.button() == Qt.MouseButton.LeftButton:
            line = QtWidgets.QGraphicsPathItem()
            line.setPen(QtGui.QPen(theme.qc("accent"), 2, Qt.PenStyle.DashLine))
            line.setZValue(10)
            self._scene.addItem(line)
            self._link_drag = (item, line)
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e: QtGui.QMouseEvent) -> None:
        if self._pan is not None:
            d = e.position() - self._pan
            self._pan = e.position()
            self.horizontalScrollBar().setValue(int(self.horizontalScrollBar().value() - d.x()))
            self.verticalScrollBar().setValue(int(self.verticalScrollBar().value() - d.y()))
            return
        if self._link_drag is not None:
            port, line = self._link_drag
            p1 = port.scene_center()
            p2 = self.mapToScene(e.position().toPoint())
            path = QtGui.QPainterPath(p1)
            path.cubicTo(p1 + QPointF(40 if port.port == BODY else 0, 0 if port.port == BODY else 40),
                         p2 - QPointF(0, 40), p2)
            line.setPath(path)
            self._hover_target(self._node_at(e.position().toPoint()))
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e: QtGui.QMouseEvent) -> None:
        if self._pan is not None and e.button() == Qt.MouseButton.MiddleButton:
            self._pan = None
            self.unsetCursor()
            return
        if self._link_drag is not None:
            port, line = self._link_drag
            self._link_drag = None
            self._scene.removeItem(line)
            self._hover_target(None)
            target = self._node_at(e.position().toPoint())
            src = port.node.nid
            if target is not None and target.nid not in (src, START):
                try:
                    def fn(s):
                        s.graph.connect(src, port.port, target.nid)
                    self.doc.mutate(fn)
                except GraphError as err:
                    QtWidgets.QToolTip.showText(e.globalPosition().toPoint(), str(err), self)
            elif target is None:
                self._create_menu(self.mapToScene(e.position().toPoint()), e.globalPosition().toPoint(),
                                  link=(src, port.port))
            return
        super().mouseReleaseEvent(e)

    def _node_at(self, pt: QtCore.QPoint) -> Optional[NodeItem]:
        for it in self.items(pt):
            if isinstance(it, NodeItem):
                return it
            if isinstance(it, PortItem):
                return it.node
        return None

    def _hover_target(self, node: Optional[NodeItem]) -> None:
        for it in self.items_by_id.values():
            hl = it is node
            if it._drop_hl != hl:
                it._drop_hl = hl
                it.update()

    def wheelEvent(self, e: QtGui.QWheelEvent) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            s = self.transform().m11() * f
            if 0.25 <= s <= 2.5:
                self.scale(f, f)
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e: QtGui.QKeyEvent) -> None:
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
            return
        super().keyPressEvent(e)

    def delete_selected(self) -> None:
        nodes = [i.nid for i in self._scene.selectedItems() if isinstance(i, NodeItem) and i.nid != START]
        edges = [(i.src, i.port) for i in self._scene.selectedItems() if isinstance(i, EdgeItem)]
        if not nodes and not edges:
            return

        def fn(s):
            for src, port in edges:
                s.graph.disconnect(src, port)
            for n in nodes:
                s.graph.remove(n)
        self.doc.mutate(fn, select=None)

    # ---- 拖放（來自儀器參數列表） -----------------------------------------------
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent) -> None:
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e: QtGui.QDragMoveEvent) -> None:
        if not e.mimeData().hasFormat(MIME):
            return super().dragMoveEvent(e)
        e.acceptProposedAction()
        pt = e.position().toPoint()
        node = self._node_at(pt)
        edge = None if node else self._edge_at(pt)
        self._hover_target(node)
        if edge is not self._drop_edge:
            if self._drop_edge is not None:
                self._drop_edge.set_highlight(False)
            self._drop_edge = edge
            if edge is not None:
                edge.set_highlight(True)

    def dragLeaveEvent(self, e) -> None:
        self._clear_drop()

    def _clear_drop(self) -> None:
        self._hover_target(None)
        if self._drop_edge is not None:
            self._drop_edge.set_highlight(False)
            self._drop_edge = None

    def _edge_at(self, pt: QtCore.QPoint) -> Optional[EdgeItem]:
        for it in self.items(QtCore.QRect(pt.x() - 6, pt.y() - 6, 12, 12)):
            if isinstance(it, EdgeItem):
                return it
        return None

    def dropEvent(self, e: QtGui.QDropEvent) -> None:
        if not e.mimeData().hasFormat(MIME):
            return super().dropEvent(e)
        spec = json.loads(bytes(e.mimeData().data(MIME)).decode("utf-8"))
        pt = e.position().toPoint()
        node = self._node_at(pt)
        edge = self._drop_edge
        self._clear_drop()
        e.acceptProposedAction()
        sp = self.mapToScene(pt)
        pos = (sp.x() - W / 2, sp.y() - H / 2)
        if node is not None:
            blk = self.doc.add_node(spec, after=node.nid)
        elif edge is not None:
            blk = self.doc.add_node(spec, pos=pos, on_link=(edge.src, edge.port))
        else:
            blk = self.doc.add_node(spec, pos=pos)
        if spec.get("kind") == "set":
            QtCore.QTimer.singleShot(0, lambda: self.edit_node(blk.id))   # Labber：拖進來就開 step 設定

    # ---- 選單與對話框 -----------------------------------------------------------
    def contextMenuEvent(self, e: QtGui.QContextMenuEvent) -> None:
        item = self.itemAt(e.pos())
        if isinstance(item, (NodeItem, PortItem)) or (item is not None and isinstance(item.parentItem(), NodeItem)):
            return super().contextMenuEvent(e)
        if isinstance(item, EdgeItem):
            m = QtWidgets.QMenu(self)
            m.addAction("刪除這條連線", lambda: self.doc.mutate(lambda s: s.graph.disconnect(item.src, item.port)))
            self._add_submenus(m, self.mapToScene(e.pos()), link=(item.src, item.port), title_prefix="在這裡插入")
            m.exec(e.globalPos())
            return
        self._create_menu(self.mapToScene(e.pos()), e.globalPos())

    def _add_submenus(self, m: QtWidgets.QMenu, scene_pt: QPointF, link=None, title_prefix: str = "新增") -> None:
        cat = self.doc.catalog
        pos = (scene_pt.x() - W / 2, scene_pt.y() - 10)

        def add(spec):
            if link is not None:
                blk = self.doc.add_node(spec, pos=pos, on_link=link)
            else:
                blk = self.doc.add_node(spec, pos=pos)
            if spec.get("kind") == "set":
                QtCore.QTimer.singleShot(0, lambda: self.edit_node(blk.id))

        groups = [("電磁鐵組", [t for t in cat.targets if t.group == "magnet"]),
                  ("電源", [t for t in cat.targets if t.group == "source"]),
                  ("儀器參數", [t for t in cat.targets if t.group == "param" and t.common])]
        for title, items in groups:
            if not items:
                continue
            sub = m.addMenu(f"{title_prefix}：{title}")
            for t in items:
                sub.addAction(t.label, lambda t=t: add({"kind": "set", "target": t.ref}))
        have = self.doc.measurers()                    # 頻域只列 VNA、時域只列 SHFQC+
        if have:
            sub = m.addMenu(f"{title_prefix}：量測")
            for mm in have:
                sub.addAction(f"{mm.head} · {mm.label}", lambda mm=mm: add({"kind": "measure", "instrument": mm.ref}))
        m.addAction(f"{title_prefix}：🔁 重複 N 次", lambda: add({"kind": "set", "target": REPEAT, "mode": "sweep"}))
        m.addAction(f"{title_prefix}：✋ 人工步驟（停下來等人調）",
                    lambda: add({"kind": "set", "target": MANUAL, "mode": "fixed"}))
        m.addAction(f"{title_prefix}：✋ 手動掃描（YIG 高度…）",
                    lambda: add({"kind": "set", "target": MANUAL, "mode": "sweep"}))
        m.addAction(f"{title_prefix}：Data（分檔點）", lambda: add({"kind": "save"}))
        m.addAction(f"{title_prefix}：等待", lambda: add({"kind": "wait"}))
        m.addAction(f"{title_prefix}：去背（主數據 ÷ 背景 → _debg）", lambda: add({"kind": "debg"}))

    def _create_menu(self, scene_pt: QPointF, global_pt: QtCore.QPoint, link=None) -> None:
        m = QtWidgets.QMenu(self)
        self._add_submenus(m, scene_pt, link=link, title_prefix="接上" if link else "新增")
        if link is None:
            m.addSeparator()
            m.addAction("自動排列", self.doc.auto_layout)
            m.addAction("全部顯示", self.fit_all)
        m.exec(global_pt)

    def node_menu(self, nid: str, global_pt: QtCore.QPoint) -> None:
        m = QtWidgets.QMenu(self)
        b = self.doc.node(nid)
        if nid == START:
            m.addAction("自動排列", self.doc.auto_layout)
            m.exec(global_pt)
            return
        m.addAction("編輯…", lambda: self.edit_node(nid))
        if b is not None and b.kind == "set":
            if b.is_loop:
                m.addAction("改成固定值", lambda: self.doc.mutate(lambda s: s.graph.set_mode(nid, "fixed")))
            else:
                m.addAction("改成掃描（迴圈）", lambda: self.doc.mutate(lambda s: s.graph.set_mode(nid, "sweep")))
            t = self.doc.catalog.target(b.target)
            if t is not None and t.group == "magnet":
                m.addAction(f"改電磁鐵組名稱（{t.short}）…", lambda ref=t.ref: self.rename_group.emit(ref))
        m.addAction("複製", lambda: self._duplicate(nid))
        if self.doc.graph.incoming(nid) is not None:
            m.addAction("中斷輸入連線", lambda: self.doc.mutate(
                lambda s: s.graph.disconnect(*s.graph.incoming(nid))))
        m.addSeparator()
        m.addAction("刪除", lambda: self.doc.mutate(lambda s: s.graph.remove(nid), select=None))
        m.exec(global_pt)

    def _duplicate(self, nid: str) -> None:
        import copy

        from ....scheme.model import new_id

        b = copy.deepcopy(self.doc.node(nid))
        b.id = new_id()
        x, y = self.doc.graph.pos.get(nid, (0, 0))
        self.doc.mutate(lambda s: s.graph.add(b, (x + 40, y + 40)), select=b.id)

    def edit_node(self, nid: str) -> None:
        from .dialogs import edit_block

        if nid == START:
            return
        b = self.doc.node(nid)
        if b is None:
            return
        new = edit_block(self, self.doc, b)
        if new is None:
            return

        def fn(s):
            g = s.graph
            old = g.nodes[nid]
            if old.kind == "set" and old.mode != new.mode:
                g.set_mode(nid, new.mode)
            new.id = nid
            g.nodes[nid] = new
        self.doc.mutate(fn)


class FlowPreview(QtCore.QObject):
    """▶ 預覽執行：依 scheme.preview.preview_steps 的順序播動畫。只畫額外的圖形，不改節點、不改方案。"""

    status = QtCore.pyqtSignal(str)
    running_changed = QtCore.pyqtSignal(bool)
    SPEEDS = {"慢": 1100, "中": 550, "快": 220}           # 每一步的毫秒數
    TICK_MS = 30

    def __init__(self, view: "FlowView") -> None:
        super().__init__(view)
        self.view = view
        self.steps: List[Any] = []
        self.index = -1
        self.elapsed = 0
        self.step_ms = self.SPEEDS["中"]
        self.paused = False
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(self.TICK_MS)
        self.timer.timeout.connect(self._tick)
        # 播完後停留一下再清掉；要能取消（以前用 singleShot：1.5 秒內再按 ▶，新的預覽會被它停掉）
        self.end_timer = QtCore.QTimer(self)
        self.end_timer.setSingleShot(True)
        self.end_timer.setInterval(1500)
        self.end_timer.timeout.connect(self.stop)
        self.glows: Dict[str, QtWidgets.QGraphicsPathItem] = {}
        self.badges: Dict[str, QtWidgets.QGraphicsSimpleTextItem] = {}
        self.dot: Optional[QtWidgets.QGraphicsEllipseItem] = None
        self.path: Optional[QtGui.QPainterPath] = None
        self.lit_edge = None

    @property
    def running(self) -> bool:
        return self.timer.isActive() or self.paused or self.end_timer.isActive()

    def set_speed(self, name: str) -> None:
        self.step_ms = self.SPEEDS.get(name, self.SPEEDS["中"])

    # ---- 開始 / 暫停 / 停止 -----------------------------------------------------
    def start(self) -> None:
        from ....scheme.preview import preview_steps

        self.stop()
        self.steps = preview_steps(self.view.doc.graph)
        if len(self.steps) <= 2:
            self.status.emit("流程圖沒有接到「開始」的節點，沒有可以預覽的步驟")
            return
        self.index, self.elapsed, self.paused = -1, 0, False
        self._next()
        self.timer.start()
        self.running_changed.emit(True)

    def toggle_pause(self) -> None:
        if not self.steps or self.end_timer.isActive():      # 已經播完、等著清掉：沒有可暫停的
            return
        self.paused = not self.paused
        (self.timer.stop if self.paused else self.timer.start)()
        self.status.emit("⏸ 已暫停" if self.paused else self.steps[self.index].text)

    def stop(self) -> None:
        """停止並清掉預覽的圖形。一定要把狀態重設完：流程圖重建（scene.clear）後光暈 / 光點 / 圈數
        已經被 Qt 刪掉，碰到會 RuntimeError；以前在這裡中斷 → 狀態沒重設，之後每次 ▶ 都卡在這裡、無法重新開始。"""
        was = self.running
        self.timer.stop()
        self.end_timer.stop()
        self.paused = False
        try:
            scene = self.view.scene()
            for it in [*self.glows.values(), *self.badges.values(), *([self.dot] if self.dot else [])]:
                try:
                    if it.scene() is not None:
                        scene.removeItem(it)
                except RuntimeError:            # 場景重建後物件已刪除
                    pass
        finally:
            self.glows.clear()
            self.badges.clear()
            self.dot, self.path = None, None
            try:
                self._light_edge(None)
            finally:
                self.lit_edge = None
                self.steps, self.index = [], -1
                if was:
                    self.running_changed.emit(False)

    # ---- 動畫 -------------------------------------------------------------------
    def _edge_item(self, src: str, port: str, dst: str):
        return next((e for e in self.view.edges if e.src == src and e.port == port and e.dst == dst), None)

    def _light_edge(self, edge) -> None:
        if self.lit_edge is not None and self.lit_edge is not edge:
            try:
                self.lit_edge.set_highlight(False)
            except RuntimeError:            # 場景重建後物件已刪除
                pass
        self.lit_edge = edge
        if edge is not None:
            edge.set_highlight(True)

    def _return_path(self, src: str, dst: str) -> Optional[QtGui.QPainterPath]:
        """迴圈內容走完 → 回到掃描節點（沒有真的連線，畫一條暫時的弧線）。"""
        a, b = self.view.items_by_id.get(src), self.view.items_by_id.get(dst)
        if a is None or b is None or NEXT not in a.ports or BODY not in b.ports:
            return None
        p1 = a.ports[NEXT].scene_center()
        p2 = b.ports[BODY].scene_center()
        path = QtGui.QPainterPath(p1)
        dy = max(60.0, abs(p2.y() - p1.y()) * 0.6)
        path.cubicTo(p1 + QPointF(0, dy), p2 + QPointF(dy, 0), p2)
        return path

    def _next(self) -> None:
        self.index += 1
        if self.index >= len(self.steps):
            self.timer.stop()
            self.status.emit("✔ 預覽完成（按 ▶ 再播一次）")
            self.end_timer.start()                      # 1.5 秒後清掉；再按 ▶ / ⏹ 會先取消它
            return
        st = self.steps[self.index]
        self.elapsed = 0
        self.path = None
        edge = None
        if st.edge is not None and st.edge[2] != "end":
            src, port, dst = st.edge
            if port == "return":
                self.path = self._return_path(src, dst)
            else:
                edge = self._edge_item(src, port, dst)
                self.path = edge.path() if edge is not None else None
        self._light_edge(edge)
        self._update_badges(st)
        self.status.emit(st.text)
        if self.path is None:
            self._arrive(st)

    def _arrive(self, st) -> None:
        if self.dot is not None:
            self.dot.setVisible(False)
        if st.node in self.view.items_by_id:
            self._glow(st.node).setOpacity(1.0)

    def _glow(self, nid: str) -> QtWidgets.QGraphicsPathItem:
        g = self.glows.get(nid)
        if g is None:
            node = self.view.items_by_id[nid]
            path = QtGui.QPainterPath()
            path.addRoundedRect(QRectF(-5, -5, W + 10, node.h + 10), 12, 12)
            g = QtWidgets.QGraphicsPathItem(path, node)
            col = theme.qc("hl")
            pen = QtGui.QPen(col, 3.5)
            g.setPen(pen)
            fill = QtGui.QColor(col)
            fill.setAlpha(45)
            g.setBrush(fill)
            fx = QtWidgets.QGraphicsDropShadowEffect()
            fx.setColor(col)
            fx.setBlurRadius(28)
            fx.setOffset(0, 0)
            g.setGraphicsEffect(fx)
            g.setZValue(-1)
            g.setOpacity(0.0)
            self.glows[nid] = g
        return g

    def _update_badges(self, st) -> None:
        for nid, it in list(self.badges.items()):
            if nid not in st.counters:
                it.setVisible(False)
        for nid, (i, n) in st.counters.items():
            node = self.view.items_by_id.get(nid)
            if node is None:
                continue
            it = self.badges.get(nid)
            if it is None:
                it = QtWidgets.QGraphicsSimpleTextItem(node)
                f = it.font()
                f.setBold(True)
                f.setPointSizeF(11)
                it.setFont(f)
                it.setBrush(theme.qc("hl"))
                it.setZValue(5)
                self.badges[nid] = it
            it.setText(f"⟲ {i} / {n}")
            it.setPos(W - it.boundingRect().width(), -24)
            it.setVisible(True)

    def _tick(self) -> None:
        self.elapsed += self.TICK_MS
        travel = 0.55 * self.step_ms
        for nid, g in self.glows.items():              # 剛走過的節點慢慢暗下來，看得出軌跡
            cur = self.steps[self.index].node if 0 <= self.index < len(self.steps) else None
            if nid != cur and g.opacity() > 0:
                g.setOpacity(max(0.0, g.opacity() - 0.045))
        if self.path is not None and self.elapsed <= travel:
            if self.dot is None:
                self.dot = QtWidgets.QGraphicsEllipseItem(-7, -7, 14, 14)
                self.dot.setBrush(theme.qc("hl"))
                self.dot.setPen(QtGui.QPen(QtGui.QColor("white"), 2))
                fx = QtWidgets.QGraphicsDropShadowEffect()
                fx.setColor(theme.qc("hl"))
                fx.setBlurRadius(22)
                fx.setOffset(0, 0)
                self.dot.setGraphicsEffect(fx)
                self.dot.setZValue(10)
                self.view.scene().addItem(self.dot)
            self.dot.setVisible(True)
            self.dot.setPos(self.path.pointAtPercent(min(1.0, self.elapsed / travel)))
            if self.elapsed + self.TICK_MS > travel:
                self._arrive(self.steps[self.index])
        if self.elapsed >= self.step_ms:
            self._next()


NARROW = 700                   # 流程圖這一格比這個窄：工具列右邊放不下整句摘要


class FlowPanel(QtWidgets.QWidget):
    """流程圖 + 小工具列（新增節點、自動排列、全部顯示、縮放）。"""

    issues_requested = QtCore.pyqtSignal()              # 點了「✖ N 個錯誤」

    def __init__(self, doc: WorkbenchDoc, parent=None) -> None:
        super().__init__(parent)
        self.doc = doc
        self.view = FlowView(doc)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(6, 3, 6, 3)
        add = QtWidgets.QToolButton()
        add.setText("＋ 新增節點")
        add.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(add)
        menu.aboutToShow.connect(lambda: self._fill_add(menu))
        add.setMenu(menu)
        bar.addWidget(add)
        for text, fn in (("自動排列", doc.auto_layout), ("全部顯示", self.view.fit_all),
                         ("刪除", self.view.delete_selected)):
            b = QtWidgets.QToolButton()
            b.setText(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.bg_toggle = QtWidgets.QToolButton()
        self.bg_toggle.setObjectName("backgroundToggle")
        self.bg_toggle.setText("背景＋去背")
        self.bg_toggle.setCheckable(True)
        self.bg_toggle.setToolTip("打開：主量測完成後自動量背景（勾選的電源設到背景電流，VNA 設定與主量測相同）並去背，"
                                  "\n流程圖最下面只多一個精簡方塊；點它在下面「檔案設置」設定")
        self.bg_toggle.toggled.connect(self._toggle_background)
        bar.addWidget(self.bg_toggle)
        # 預覽執行（動畫，不碰儀器）
        self.preview = FlowPreview(self.view)
        self.b_preview = QtWidgets.QToolButton()
        self.b_preview.setObjectName("flowPreview")
        self.b_preview.setText("▶ 預覽執行")
        self.b_preview.setToolTip("播放流程圖的執行順序：光點沿連線走、輪到的節點發光、迴圈旁顯示第幾圈。\n"
                                  "只是動畫，不會連接或控制任何儀器，也不會改方案。\n"
                                  "點數多的迴圈播前 3 圈和最後 1 圈，中間快轉。")
        self.b_preview.clicked.connect(self._preview_clicked)
        self.b_pause = QtWidgets.QToolButton()
        self.b_pause.setText("⏸")
        self.b_pause.setToolTip("暫停 / 繼續預覽")
        self.b_pause.clicked.connect(self.preview.toggle_pause)
        self.b_pause.setEnabled(False)
        self.speed = QtWidgets.QComboBox()
        self.speed.addItems(list(FlowPreview.SPEEDS))
        self.speed.setCurrentText("中")
        self.speed.setToolTip("預覽速度")
        self.speed.currentTextChanged.connect(self.preview.set_speed)
        for w in (self.b_preview, self.b_pause, self.speed):
            bar.addWidget(w)
        self.preview_status = QtWidgets.QLabel("")
        self.preview_status.setObjectName("flowPreviewStatus")
        self.preview_status.setStyleSheet("color:palette(link); font-weight:600; padding-left:6px;")
        bar.addWidget(self.preview_status)
        self.preview.status.connect(self.preview_status.setText)
        self.preview.running_changed.connect(self._preview_running)
        self.summary = QtWidgets.QLabel()
        self.summary.linkActivated.connect(lambda _u: self.issues_requested.emit())
        self.summary.setStyleSheet("color:palette(text);")
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        bar.addWidget(self.summary, 1)
        lay.addLayout(bar)
        from .record_panel import RecordPanel

        self.record = RecordPanel(doc)                 # 左邊「存檔的儀器設定」（以前是「常改的數值」）
        self.split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(self.record)
        self.split.addWidget(self.view)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([260, 700])
        self.split.setCollapsible(1, False)
        lay.addWidget(self.split, 1)
        hint = QtWidgets.QLabel("拖動節點自由擺放 · 從節點的圓點拉線連接 · 從「🎛 儀器參數」拖入參數 / 量測 · 雙擊編輯 · 右鍵更多")
        hint.setStyleSheet("color:palette(placeholder-text); padding:2px 8px; font-size:11px;")
        lay.addWidget(hint)
        doc.changed.connect(lambda _o: self._summary())
        doc.changed.connect(lambda _o: self._sync_bg_toggle())
        doc.changed.connect(lambda _o: self.preview.stop())          # 方案一改，預覽停止（圖形會重建）
        theme.on_change(self, lambda w: w._summary())
        self._sync_bg_toggle()

    def _preview_clicked(self) -> None:
        if self.preview.running:
            self.preview.stop()
            self.preview_status.setText("")
        else:
            self.preview.start()

    def _preview_running(self, on: bool) -> None:
        self.b_preview.setText("⏹ 停止預覽" if on else "▶ 預覽執行")
        self.b_pause.setEnabled(on)
        if on:
            r = self.doc.result                     # 與工具列右邊的「預估」同一個計算
            tip = (f"整個方案：{r.total_points:,} 點，預估 {format_duration(r.est_seconds)}\n"
                   "預覽只播順序，不照真實時間；點數多的迴圈播前 3 圈和最後 1 圈，中間快轉")
            self.b_preview.setToolTip(tip)
            self.preview_status.setToolTip(tip)

    def _sync_bg_toggle(self) -> None:
        from ....scheme import background as bgmod

        on = bgmod.enabled(self.doc.scheme)
        if self.bg_toggle.isChecked() != on:
            self.bg_toggle.blockSignals(True)
            self.bg_toggle.setChecked(on)
            self.bg_toggle.blockSignals(False)

    def _toggle_background(self, on: bool) -> None:
        self.view.set_background(on)
        self._sync_bg_toggle()

    def _fill_add(self, menu: QtWidgets.QMenu) -> None:
        menu.clear()
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self.view._add_submenus(menu, center, title_prefix="新增")

    def _summary(self) -> None:
        r = self.doc.result
        err = sum(1 for i in r.issues if i.level == "error")
        state = f"<a href='issues' style='color:{theme.c('err')}'>✖ {err} 個錯誤</a>" if err else theme.span("✔ 可以執行", "ok")
        self.summary.setToolTip("點一下看是哪裡、怎麼改" if err else "")
        text = f"{state} · {r.total_points:,} 點 · 預估 {format_duration(r.est_seconds)}"
        if self.width() < NARROW and not err:             # 筆電：放不下整句，只留勾；點數與時間在最下面的狀態列
            text = theme.span("✔", "ok")
        self.summary.setText(text)

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        if (ev.size().width() < NARROW) != (ev.oldSize().width() < NARROW):
            self._summary()
