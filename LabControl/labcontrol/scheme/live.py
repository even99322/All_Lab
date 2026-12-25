"""即時面板讀到的儀器設定 ↔ 方案裡的設定（純邏輯，不碰儀器、不碰畫面）。

方案在「開始量測」時會把自己的設定寫進儀器：在即時圖旁邊把範圍調好就直接開始，量到的是方案裡舊的範圍。
這裡找出有哪些不同（``differences``）、把儀器現在的設定帶進方案（``take``）、或反過來列出方案的設定（``plan_values``）。

``now``：{設定的 key: SI 值（或文字、開關）}，是剛從儀器讀回來的。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Set

from ..core.units import parse_quantity, split_unit
from .catalog import Catalog, MeasureField, Measurer
from .model import Block, Scheme

_KIND = {"time": "時域波形", "spec": "頻譜", "s21": "掃頻"}


@dataclass
class Difference:
    key: str
    label: str
    now: str                    # 儀器現在的（顯示用）
    plan: str                   # 方案裡的

    def __str__(self) -> str:
        return f"{self.label} {self.now}（方案 {self.plan}）"


def _blocks(scheme: Scheme, instrument: str) -> List[Block]:
    nodes = scheme.graph.nodes.values() if scheme.graph is not None else scheme.flat()
    return [b for b in nodes if b.kind == "measure" and b.instrument == instrument]


def _swept(scheme: Scheme) -> Set[str]:
    """方案自己會設定或掃描的參數：以那個方塊為準，不拿來比。"""
    nodes = scheme.graph.nodes.values() if scheme.graph is not None else scheme.flat()
    return {b.target for b in nodes if b.kind == "set" and b.target}


def _trace_kind(m: Measurer, trace: str) -> str:
    return "time" if trace in m.time_traces else "spec" if trace in m.power_traces else "s21"


def _with_both_ranges(now: Dict[str, Any]) -> Dict[str, Any]:
    """起訖與中心／頻寬互換：儀器回報哪一種都能跟方案比。"""
    out = {k: v for k, v in now.items() if v is not None and v != ""}
    try:
        if "start_freq" in out and "stop_freq" in out:
            a, b = float(out["start_freq"]), float(out["stop_freq"])
            out.setdefault("center_freq", (a + b) / 2)
            out.setdefault("span", b - a)
        elif "center_freq" in out and "span" in out:
            c, s = float(out["center_freq"]), float(out["span"])
            out.setdefault("start_freq", c - s / 2)
            out.setdefault("stop_freq", c + s / 2)
    except (TypeError, ValueError):
        pass
    return out


def _plan_si(value: Any, f: MeasureField) -> Any:
    if f.kind in ("float", "int"):
        v = parse_quantity(value, f.unit) if isinstance(value, str) else float(value) * (split_unit(f.unit)[1] if f.unit else 1.0)
        return max(1.0, v) if f.key == "averages" else v          # 平均 0 = 關閉，跟 1 次一樣
    return bool(value) if f.kind == "bool" else str(value).strip()


def _now_value(value: Any, f: MeasureField) -> Any:
    if f.kind in ("float", "int"):
        return max(1.0, float(value)) if f.key == "averages" else float(value)
    return bool(value) if f.kind == "bool" else str(value).strip()


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15)
    return a == b


def _text(value: Any, f: MeasureField) -> str:
    if isinstance(value, bool):
        return "開" if value else "關"
    if isinstance(value, float):
        return f"{value / (split_unit(f.unit)[1] if f.unit else 1.0):.9g} {f.unit}".strip()
    return str(value)


def _pairs(scheme: Scheme, m: Measurer, b: Block, now: Dict[str, Any], trace: str) -> List[tuple]:
    """這個量測方塊裡，儀器現在有值、而且跟方案不同的 [(欄位, 現在, 方案)]。"""
    swept, out = _swept(scheme), []
    for f in m.fields:
        if f.key not in (b.settings or {}) or f.key not in now or f"{b.instrument}.{f.key}" in swept \
                or not f.used_by([trace]):
            continue
        try:
            here, plan = _now_value(now[f.key], f), _plan_si(b.settings[f.key], f)
        except Exception:  # noqa: BLE001 — 方案裡寫的看不懂：那是「檢查與估時」的事
            continue
        if not _same(here, plan):
            out.append((f, here, plan))
    return out


def _mine(m: Measurer, b: Block, trace: str) -> bool:
    kinds = {_trace_kind(m, t) for t in b.traces or m.traces[:1]}
    return _trace_kind(m, trace) in kinds


def differences(scheme: Scheme, cat: Catalog, instrument: str, now: Dict[str, Any], trace: str = "S21") -> List[Difference]:
    """儀器現在的設定跟方案裡不同的項目；方案沒有用到這台、或都一樣 → 空的。

    trace：即時圖正在看的通道。看的是時域波形、方案量的是 S21（或相反）→ 只回報這一項。"""
    m, blocks = cat.measurer(instrument), _blocks(scheme, instrument)
    if m is None or not blocks:
        return []
    mine = [b for b in blocks if _mine(m, b, trace)]
    if not mine:
        return [Difference("trace", "看的是", _KIND[_trace_kind(m, trace)],
                           "、".join(dict.fromkeys(t for b in blocks for t in b.traces or m.traces[:1])))]
    now = _with_both_ranges(now)
    out: Dict[str, Difference] = {}
    for b in mine:
        for f, here, plan in _pairs(scheme, m, b, now, trace):
            out.setdefault(f.key, Difference(f.key, f.label, _text(here, f), _text(plan, f)))
    return list(out.values())


def take(scheme: Scheme, cat: Catalog, instrument: str, now: Dict[str, Any], trace: str = "S21") -> int:
    """把儀器現在的設定寫進方案（直接改 scheme）；回傳改了幾項。只動方案裡原本就有寫的設定。"""
    m, blocks = cat.measurer(instrument), _blocks(scheme, instrument)
    if m is None or not blocks:
        return 0
    n, now = 0, _with_both_ranges(now)
    mine = [b for b in blocks if _mine(m, b, trace)]
    if not mine:                                       # 換成即時圖正在看的這一種
        b = blocks[0]
        b.traces, b.settings = [trace], m.defaults_for([trace])
        mine, n = [b], 1
    for b in mine:
        pairs = _pairs(scheme, m, b, now, trace)
        b.settings = {**(b.settings or {}), **{f.key: _stored(here, f) for f, here, _plan in pairs}}
        n += len(pairs)
    return n


def _stored(value: Any, f: MeasureField) -> Any:
    """方案裡的寫法：帶單位的文字、整數、開關。"""
    if isinstance(value, float):
        return int(round(value)) if f.kind == "int" else _text(value, f) if f.unit else value
    return value


def plan_values(scheme: Scheme, cat: Catalog, instrument: str, trace: str = "S21") -> Dict[str, Any]:
    """方案裡這台儀器的設定 {key: SI 值}（即時圖正在看的這一種通道用得到的）。"""
    m = cat.measurer(instrument)
    b = next((b for b in _blocks(scheme, instrument) if m is not None and _mine(m, b, trace)), None)
    out: Dict[str, Any] = {}
    for f in m.fields if b is not None else ():
        if f.key in (b.settings or {}) and f.used_by([trace]):
            try:
                out[f.key] = _plan_si(b.settings[f.key], f)
            except Exception:  # noqa: BLE001
                continue
    return out


def outputs_off(scheme: Scheme, station: Any) -> List[tuple]:
    """方案用到、已經連線、但輸出是關著的儀器 [(名稱, 顯示名稱, 是不是量測儀器)]。只看讀過的值，不問儀器。

    方案自己會設定輸出開關的不算；多個通道各有開關的（SG 通道）不看。"""
    nodes = scheme.graph.nodes.values() if scheme.graph is not None else scheme.flat()
    measure = {b.instrument for b in nodes if b.kind == "measure" and b.instrument}
    swept = _swept(scheme)
    names = [n for n in [*measure, *(t.split(".")[0] for t in swept)] if n in station.instruments]
    try:
        names = sorted(station.expand(list(dict.fromkeys(names))))
    except Exception:  # noqa: BLE001 — 依賴的儀器不在這台
        pass
    out = []
    for n in names:
        inst = station.instruments.get(n)
        p = inst.parameters.get("output") if inst is not None and inst.connected else None
        if p is None or p.cache is None or bool(p.cache) or f"{n}.output" in swept:
            continue
        if any("output" in (b.settings or {}) for b in _blocks(scheme, n)):
            continue
        out.append((n, str(inst.options.get("label", n)), n in measure))
    return out
