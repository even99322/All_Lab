"""流程圖左邊的「存檔的儀器設定」：這次量測會寫進資料檔的儀器設定值（以前是「常改的數值」）。

依方案用到的儀器分組：

* 方案裡設定的值（量測方塊的頻率、點數、功率…；掃描 / 固定值方塊的範圍）可以直接改，跟雙擊節點改是同一個值。
* 手動參數（YIG 高度、相位、哪顆樣品…；1.0.45）：儀器讀不到的，自己填，跟著每個檔存。
* 其他會一起存的設定（輸出開關、量程、掃描時間、同一台沒有在方案裡設定的參數…）只顯示儀器目前的值，
  清單和量測時寫進檔案的 snapshot 相同（Station.snapshot）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt

from ....core.units import parse_quantity, split_unit
from ....scheme.catalog import MANUAL, REPEAT
from ....scheme.compile import follow_power, step_name
from .. import theme
from ..worker import run_bg
from .dialogs import MANUAL_NAMES, MANUAL_UNITS, decimals, dspin, ispin
from .doc import WorkbenchDoc

FIELD_LABEL = {"value": "值", "start": "起點", "stop": "終點", "step": "步進", "points": "點數", "settle": "等待"}
#: 沒有 ParamSpec 的參數（電源輸出）顯示的名稱
PARAM_LABEL = {"level": "輸出值", "output": "輸出"}


@dataclass
class Row:
    """一個會存的設定。key 有值 = 方案裡的欄位（可以改）；ref 有值 = 儀器目前的值（只顯示）。"""
    label: str
    unit: str = ""
    key: str = ""                      # 「方塊id.欄位」或「方塊id.settings.鍵」
    kind: str = "float"
    choices: Optional[List[str]] = None
    ref: str = ""
    now: str = ""                      # 這一格可以填儀器目前的值（掃描的起點、終點、固定值）：參數的 ref
    param: Any = None                  # 本機 / 鏡像 Station 的 Parameter（ref 的那個）


@dataclass
class Group:
    name: str                          # 儀器名稱
    title: str
    rows: List[Row] = field(default_factory=list)        # 可以改的
    extra: List[Row] = field(default_factory=list)       # 只顯示的


class RecordPanel(QtWidgets.QFrame):
    message = QtCore.pyqtSignal(str)

    def __init__(self, doc: WorkbenchDoc, parent=None) -> None:
        super().__init__(parent)
        self.doc = doc
        self.station = None
        self.backend = None
        self.setObjectName("recordPanel")
        self.setMinimumWidth(200)
        self.setMaximumWidth(380)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(6, 4, 2, 4)
        v.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        head = QtWidgets.QLabel("存檔的儀器設定")
        head.setStyleSheet("font-weight:600;")
        head.setToolTip("這次量測會寫進資料檔的儀器設定值。\n有輸入框的是方案裡的設定，可以直接改（滾輪 / ↑↓ 調游標那一位）；\n"
                        "灰色的是儀器目前的值，量測開始時一起存。")
        top.addWidget(head, 1)
        self.b_refresh = QtWidgets.QToolButton()
        self.b_refresh.setText("⟳")
        self.b_refresh.setToolTip("重新讀取儀器目前的值")
        self.b_refresh.clicked.connect(self.refresh)
        top.addWidget(self.b_refresh)
        v.addLayout(top)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.addWidget(self.scroll, 1)
        #: 可以改的欄位 [(key, 輸入元件)]
        self.rows: List[Tuple[str, QtWidgets.QWidget]] = []
        #: 手動參數的每一列（名稱、值、單位的輸入欄）
        self.manual: List[Tuple[QtWidgets.QLineEdit, QtWidgets.QLineEdit, QtWidgets.QLineEdit]] = []
        #: 只顯示的值 {ref: 標籤}
        self.values: Dict[str, QtWidgets.QLabel] = {}
        self._extra: Dict[str, Row] = {}
        self._open: Dict[str, bool] = {}               # 儀器 → 「其他會存的設定」有沒有展開
        self._shape: Any = None
        self._gen = 0
        self._read: Dict[str, Any] = {}                # 遠端節點讀回來的值
        doc.changed.connect(self._changed)
        self.timer = QtCore.QTimer(self)               # 本機：別的面板讀到新的值（快取）就跟著更新，不另外問儀器
        self.timer.timeout.connect(self._show_cached)
        self.timer.start(2000)
        self._soon = QtCore.QTimer(self)               # 一次連線好幾台儀器：等最後一台連上再讀一次
        self._soon.setSingleShot(True)
        self._soon.timeout.connect(self.refresh)
        self.rebuild()

    # ---- 來源 ----------------------------------------------------------------------------
    def set_source(self, backend, station) -> None:
        """本機：Station；遠端節點：那台的鏡像（參數表）＋ backend（讀目前的值）。"""
        self.backend, self.station = backend, station
        self._gen += 1
        self._read.clear()
        self.rebuild()
        self.refresh()

    # ---- 會存哪些 --------------------------------------------------------------------------
    def groups(self) -> List[Group]:
        out: Dict[str, Group] = {}
        cat = self.doc.catalog

        def group(name: str, title: str) -> Group:
            return out.setdefault(name, Group(name, title))

        covered: set = set()                           # 方案已經設定的 ref：不再列一次目前值
        for b in self.doc.scheme.flat():
            if b.kind == "measure" and b.instrument:
                m = cat.measurer(b.instrument)
                g = group(b.instrument, m.label if m else b.instrument)
                for k, val in self._ordered(b.settings or {}, m):
                    if val is None or f"{b.instrument}.{k}" in covered or (m and not m.uses(k, b.traces)):
                        continue
                    f = m.field(k) if m else None
                    g.rows.append(Row(m.field_label(k) if m else k, f.unit if f else "", f"{b.id}.settings.{k}",
                                      f.kind if f else "str", f.choices if f else None))
                    covered.add(f"{b.instrument}.{k}")
            elif b.kind == "set" and b.target == MANUAL:
                if not b.is_loop and (b.value is None or not b.axis_name):
                    continue                           # 只停下來等人，或停下來才填：沒有可以先改的值
                g = group(MANUAL, "人工步驟")
                name = step_name(b)
                for f in (("start", "stop", "points" if b.points else "step") if b.is_loop else ("value",)):
                    g.rows.append(Row(f"{name} {FIELD_LABEL[f]}" if b.is_loop else name, "" if f == "points" else b.unit,
                                      f"{b.id}.{f}", "int" if f == "points" else "float"))
            elif b.kind == "set" and b.target and b.target != REPEAT:
                t = cat.target(b.target)
                name = t.instrument if t else b.target.split(".")[0]
                inst = self._instrument(name)
                title = t.short if t and t.group in ("magnet", "source") else \
                    str(inst.options.get("label", name)) if inst is not None else name
                g = group(name, title)
                what = t.param_label if t and t.group == "param" else ""
                fields = (("start", "stop", "points" if b.points else "step") if b.is_loop else ("value",)) + ("settle",)
                for f in fields:
                    unit = "s" if f == "settle" else "" if f == "points" else b.unit
                    label = FIELD_LABEL[f] if not what else f"{what} {FIELD_LABEL[f]}" if b.is_loop or f == "settle" \
                        else what
                    g.rows.append(Row(label, unit, f"{b.id}.{f}", "int" if f == "points" else "float",
                                      now=b.target if f in ("start", "stop", "value") else ""))
                covered.add(b.target)
        for name in self._recorded(list(out)):
            inst = self._instrument(name)
            if inst is None:
                continue
            g = group(name, str(inst.options.get("label", name)))
            nodes = [("", inst)] + list(inst.channels.items())
            for ck, node in nodes:
                for k, p in node.parameters.items():
                    ref = f"{name}.{ck}.{k}" if ck else f"{name}.{k}"
                    if not (p.in_snapshot and p.gettable) or ref in covered:
                        continue
                    sp = p.spec
                    label = (sp.label if sp is not None and sp.label else PARAM_LABEL.get(k, k))
                    if ck and len(inst.channels) > 1:
                        label = f"{ck} {label}"
                    unit = sp.shown_unit if sp is not None else ("mA" if p.unit == "A" else p.unit)
                    g.extra.append(Row(label, unit or "", ref=ref, param=p,
                                       kind=sp.kind if sp is not None else "float"))
        return list(out.values())

    @staticmethod
    def _ordered(settings: Dict[str, Any], m) -> List[Tuple[str, Any]]:
        order = {f.key: i for i, f in enumerate(m.fields)} if m else {}
        return sorted(settings.items(), key=lambda kv: order.get(kv[0], 999))

    def _instrument(self, name: str):
        return self.station.instruments.get(name) if self.station is not None else None

    def _recorded(self, names: List[str]) -> List[str]:
        """方案用到的儀器＋它們依賴的（電磁鐵組的兩台電源）；和量測時 snapshot 的範圍相同。"""
        if self.station is None:
            return []
        have = [n for n in names if n in self.station.instruments]
        try:
            full = self.station.expand(have)
        except Exception:  # noqa: BLE001 — 依賴的儀器不在這台：只列找得到的
            full = set(have)
        return have + sorted(full - set(have))

    # ---- 畫面 ----------------------------------------------------------------------------
    def _changed(self, origin: object) -> None:
        if origin is self:
            return
        if self._signature(self.groups()) != self._shape or len(self.doc.scheme.manual) != len(self.manual):
            self.rebuild()
            self.refresh()
        else:
            self._load_values()

    @staticmethod
    def _signature(groups: List[Group]) -> Any:
        return [(g.name, g.title, [(r.key, r.label, r.unit, r.kind) for r in g.rows], [(r.ref, r.label) for r in g.extra])
                for g in groups]

    def rebuild(self) -> None:
        groups = self.groups()
        self._shape = self._signature(groups)
        self.rows, self.values, self._extra = [], {}, {}
        body = QtWidgets.QWidget()
        body.setObjectName("recordBody")
        lay = QtWidgets.QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(3)
        self._add_manual(lay)
        for g in groups:
            self._add_group(lay, g)
        if not groups:
            lab = QtWidgets.QLabel("流程圖加入掃描或量測方塊後，這裡列出會存進檔案的儀器設定")
            lab.setWordWrap(True)
            lab.setStyleSheet("color:palette(placeholder-text); font-size:11px;")
            lay.addWidget(lab)
        lay.addStretch(1)
        self._scroll_pos = self.scroll.verticalScrollBar().value()
        self.scroll.setWidget(body)                    # 舊的內容由 QScrollArea 刪除
        QtCore.QTimer.singleShot(0, self._keep_scroll)
        self._load_values()
        self._show_cached()

    def _keep_scroll(self) -> None:
        self.scroll.verticalScrollBar().setValue(self._scroll_pos)

    # ---- 手動參數（1.0.45）--------------------------------------------------------------------
    def _add_manual(self, lay: QtWidgets.QVBoxLayout) -> None:
        self.manual = []
        items = self.doc.scheme.manual
        top = QtWidgets.QHBoxLayout()
        head = QtWidgets.QLabel("手動參數")
        head.setToolTip("儀器讀不到的：YIG 高度、相移器相位、哪一顆樣品…\n自己填，跟著每個檔存（.nc 的 manual 屬性）。\n"
                        "要一邊量一邊換高度，用流程圖的「✋ 手動掃描」")
        theme.on_change(head, lambda w: w.setStyleSheet(
            f"font-weight:600; color:{theme.c('title')}; padding-top:3px;"))
        add = QtWidgets.QToolButton()
        add.setObjectName("manualAdd")
        add.setAutoRaise(True)
        add.setText("＋ 新增")
        add.setToolTip("加一個跟著檔案存的參數（YIG 高度、相位、樣品…）")
        add.clicked.connect(self.add_manual)
        top.addWidget(head, 1)
        top.addWidget(add)
        lay.addLayout(top)
        if not items:
            return
        grid = QtWidgets.QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(3)
        for i, m in enumerate(items):
            cells = []
            for col, (key, hint) in enumerate((("name", "名稱"), ("value", "值"), ("unit", "單位"))):
                w = QtWidgets.QLineEdit(str(m.get(key) or ""))
                w.setObjectName(f"manual:{i}.{key}")
                w.setPlaceholderText(hint)
                w.setMinimumWidth(48)
                if key != "value":
                    comp = QtWidgets.QCompleter([*MANUAL_NAMES, "樣品"] if key == "name" else [u for u in MANUAL_UNITS if u], w)
                    comp.setCompletionMode(QtWidgets.QCompleter.CompletionMode.UnfilteredPopupCompletion)
                    w.setCompleter(comp)
                w.editingFinished.connect(lambda i=i, key=key, w=w: self._set_manual(i, key, w.text().strip()))
                grid.addWidget(w, i, col)
                cells.append(w)
            rm = QtWidgets.QToolButton()
            rm.setObjectName(f"manualRemove:{i}")
            rm.setAutoRaise(True)
            rm.setText("✕")
            rm.setToolTip("拿掉這個參數")
            rm.clicked.connect(lambda _c=False, i=i: self.remove_manual(i))
            grid.addWidget(rm, i, 3)
            self.manual.append(tuple(cells))
        for col, k in enumerate((5, 4, 3)):
            grid.setColumnStretch(col, k)
        lay.addLayout(grid)

    def commit_edits(self) -> None:
        """開始量測前：打完沒按 Enter 的也算數。"""
        for i, cells in enumerate(self.manual):
            for key, w in zip(("name", "value", "unit"), cells):
                self._set_manual(i, key, w.text().strip())

    def add_manual(self) -> None:
        used = {m.get("name") for m in self.doc.scheme.manual}
        name = next((n for n in (*MANUAL_NAMES[:2], "樣品") if n not in used), "")
        unit = {"YIG 高度": "mm", "相位": "deg"}.get(name, "")
        self.doc.mutate(lambda s: s.manual.append({"name": name, "value": "", "unit": unit}), origin=self)
        self.rebuild()
        self.manual[-1][1 if name else 0].setFocus()

    def remove_manual(self, i: int) -> None:
        self.doc.mutate(lambda s: s.manual.pop(i), origin=self)
        QtCore.QTimer.singleShot(0, self.rebuild)      # 按鈕自己也會被換掉：等這次點擊處理完

    def _set_manual(self, i: int, key: str, text: str) -> None:
        items = self.doc.scheme.manual
        if i < len(items) and str(items[i].get(key) or "") != text:
            self.doc.mutate(lambda s: s.manual[i].update({key: text}), origin=self)

    def _add_group(self, lay: QtWidgets.QVBoxLayout, g: Group) -> None:
        head = QtWidgets.QLabel(g.title)
        head.setToolTip(g.name)
        theme.on_change(head, lambda w: w.setStyleSheet(
            f"font-weight:600; color:{theme.c('title')}; padding-top:3px;"))
        lay.addWidget(head)
        if g.rows:
            lay.addLayout(self._form([(r, self._editor(r)) for r in g.rows]))
        if not g.extra:
            return
        box = QtWidgets.QWidget()
        items = []
        for r in g.extra:
            val = QtWidgets.QLabel("—")
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
            val.setStyleSheet("color:palette(placeholder-text); font-size:11px;")
            self.values[r.ref] = val
            self._extra[r.ref] = r
            items.append((r, val))
        form = self._form(items, small=True)
        form.setContentsMargins(8, 0, 0, 0)
        box.setLayout(form)
        more = QtWidgets.QToolButton()
        more.setObjectName(f"recordMore:{g.name}")
        more.setCheckable(True)
        more.setAutoRaise(True)
        more.setToolTip("量測開始時一起存進檔案的其他設定（儀器目前的值）")

        def show(on: bool, box=box, more=more, n=len(g.extra), name=g.name) -> None:
            self._open[name] = on
            box.setVisible(on)
            more.setText(f"{'▾' if on else '▸'} 另外 {n} 項（儀器目前值）")
        more.setChecked(self._open.get(g.name, bool(g.rows) and "settings" in g.rows[0].key))   # 量測儀器先展開
        more.toggled.connect(show)
        show(more.isChecked())
        lay.addWidget(more)
        lay.addWidget(box)

    def _form(self, items: List[Tuple[Row, QtWidgets.QWidget]], small: bool = False) -> QtWidgets.QGridLayout:
        form = QtWidgets.QGridLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(6)
        form.setVerticalSpacing(1 if small else 3)
        for i, (r, w) in enumerate(items):
            lab = QtWidgets.QLabel(r.label)
            lab.setToolTip(r.ref or r.label)
            if small:
                lab.setStyleSheet("color:palette(placeholder-text); font-size:11px;")
            form.addWidget(lab, i, 0)
            form.addWidget(w, i, 1)
            if r.now:
                form.addWidget(self._now_button(r), i, 2)
        form.setColumnStretch(1, 1)
        return form

    def _now_button(self, r: Row) -> QtWidgets.QToolButton:
        b = QtWidgets.QToolButton()
        b.setObjectName(f"recordNow:{r.key}")
        b.setText("⤓")
        b.setAutoRaise(True)
        b.setFixedWidth(24)
        b.setToolTip(f"{r.label}填目前的值（先在右邊調到想要的位置，再按這裡）")
        b.clicked.connect(lambda: self.fill_now(r))
        return b

    def fill_now(self, r: Row) -> None:
        """讀一次儀器目前的值，填進這一格。"""
        be = self.backend
        if be is None:
            return

        def ok(vals) -> None:
            v, err = vals.get(r.now, (None, "讀不到"))
            if err or v is None:
                self.message.emit(f"⚠ 讀不到目前的值：{err or '儀器還沒連線'}")
                return
            v = float(v) / (split_unit(r.unit)[1] or 1.0 if r.unit else 1.0)
            v = round(v, decimals(r.unit) if r.unit else 9)
            self._set(r.key, v)
            self._load_values()
            self.message.emit(f"✔ {r.label}改成目前的值 {v:g} {r.unit}".rstrip())
        run_bg(lambda: be.get([r.now]) if be.connected(r.now.split(".")[0]) else {r.now: (None, "儀器還沒連線")}, ok,
               lambda m: self.message.emit(f"⚠ 讀不到目前的值：{m}"))

    # ---- 方案裡的值（可以改）-----------------------------------------------------------------
    def _resolve(self, key: str) -> Optional[Tuple[Any, str, Optional[str]]]:
        """→ (方塊, 欄位, settings 的鍵或 None)"""
        bid, f, *rest = key.split(".", 2)
        b = self.doc.node(bid)
        return (b, f, rest[0] if rest else None) if b is not None else None

    def _editor(self, r: Row) -> QtWidgets.QWidget:
        key = r.key
        if r.kind == "bool":
            w: QtWidgets.QWidget = QtWidgets.QCheckBox()
            w.toggled.connect(lambda v: self._set(key, bool(v)))
        elif r.kind == "enum" and r.choices:
            w = QtWidgets.QComboBox()
            w.addItems([str(c) for c in r.choices])
            w.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.currentTextChanged.connect(lambda v: self._set(key, v))
        elif r.kind == "int":
            w = ispin(-10_000_000, 10_000_000)
            w.valueChanged.connect(lambda v: self._set(key, int(v)))
        elif r.kind == "float":
            w = dspin(-1e12, 1e12, decimals(r.unit) if r.unit else 6, r.unit)
            w.valueChanged.connect(lambda v: self._set(key, float(v), r.unit))
        else:
            if key.endswith(".settings.waveform"):
                from ..live.wave_editor import WaveEdit, seconds

                w = WaveEdit(length=lambda: seconds((self._resolve(key)[0].settings or {}).get("pulse_length", "2 us")))
            else:
                w = QtWidgets.QLineEdit()
            w.editingFinished.connect(lambda: self._set(key, w.text().strip()))
        w.setObjectName(f"record:{key}")
        w.setMinimumWidth(80)
        self.rows.append((key, w))
        return w

    def _load_values(self) -> None:
        for m, cells in zip(self.doc.scheme.manual, self.manual):
            for key, w in zip(("name", "value", "unit"), cells):
                if not w.hasFocus() and w.text() != str(m.get(key) or ""):
                    w.setText(str(m.get(key) or ""))
        for key, w in self.rows:
            r = self._resolve(key)
            if r is None:
                continue
            b, f, sk = r
            raw = (b.settings or {}).get(sk) if sk else getattr(b, f, None)
            w.blockSignals(True)
            try:
                if isinstance(w, QtWidgets.QCheckBox):
                    w.setChecked(bool(raw))
                elif isinstance(w, QtWidgets.QComboBox):
                    w.setCurrentText(str(raw))
                elif isinstance(w, QtWidgets.QLineEdit):
                    w.setText(str(raw))
                elif isinstance(w, QtWidgets.QSpinBox):
                    w.setValue(int(float(str(raw).split()[0])) if raw not in (None, "") else 0)
                elif sk and isinstance(raw, str):
                    unit = w.suffix().strip()
                    w.setValue(parse_quantity(raw, unit) / (split_unit(unit)[1] or 1.0))
                else:
                    w.setValue(float(raw) if raw is not None else 0.0)
            except Exception:  # noqa: BLE001 — 解析不了的文字：欄位維持原樣，錯誤由「檢查與估時」顯示
                pass
            finally:
                w.blockSignals(False)

    def _set(self, key: str, value: Any, unit: str = "") -> None:
        r = self._resolve(key)
        if r is None:
            return
        b0, f, sk = r

        def fn(s) -> None:
            b = s.graph.nodes.get(b0.id)
            if b is None:
                return
            if sk:
                b.settings = dict(b.settings or {})
                old = b.settings.get(sk)
                b.settings[sk] = f"{value:.9g} {unit}".strip() if isinstance(value, float) and unit else value
                if sk == "power":
                    follow_power(b, old)
            else:
                setattr(b, f, value)
        self.doc.mutate(fn, origin=self)
        if sk == "power":
            self._load_values()                        # SHFQC：輸入範圍可能跟著改了

    # ---- 儀器目前的值（只顯示）-----------------------------------------------------------------
    def refresh_soon(self) -> None:
        self._soon.start(800)

    def refresh(self) -> None:
        """在背景讀一次目前的值（只讀已連線的儀器）。"""
        be, gen, refs = self.backend, self._gen, list(self.values)
        if be is None or not refs:
            return

        def work():
            conn = {n: be.connected(n) for n in {r.split(".")[0] for r in refs}}
            return be.get([r for r in refs if conn[r.split(".")[0]]])

        def ok(vals) -> None:
            if gen != self._gen:
                return
            self._read.update({r: v for r, (v, err) in vals.items() if not err})
            self._show_cached()
        run_bg(work, ok, lambda _m: None)

    def _show_cached(self) -> None:
        if not self.isVisible():
            return
        remote = getattr(self.backend, "remote", False)
        for ref, lab in self.values.items():
            r = self._extra[ref]
            v = r.param.cache if not remote and r.param is not None and r.param.cache is not None else self._read.get(ref)
            text = self._format(v, r)
            if text != lab.text():
                lab.setText(text)
                lab.setToolTip(text if len(text) > 12 else "")

    @staticmethod
    def _format(v: Any, r: Row) -> str:
        if v is None:
            return "—"
        if isinstance(v, bool) or r.kind == "bool":
            return "開" if v else "關"
        if isinstance(v, str):
            return v or "—"
        try:
            return f"{float(v) / (split_unit(r.unit)[1] or 1.0 if r.unit else 1.0):.7g} {r.unit}".strip()
        except (TypeError, ValueError):
            return str(v)

    def showEvent(self, ev) -> None:  # noqa: N802
        super().showEvent(ev)
        self._show_cached()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        return QtCore.QSize(250, 200)
