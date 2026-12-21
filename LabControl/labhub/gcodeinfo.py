"""1.0.80：讀 G-code 算出「第幾層、還要多久」。

P200 的狀態（M4000）只有 已印位元組 / 總位元組、已印時間、Z 高度，沒有層數也沒有剩餘時間。
經平台送的檔，Hub 手上有 G-code：先記下每一層從第幾個位元組開始、切片軟體在每個位置估計已經印了多久，
列印時拿印表機回報的位元組位置對回去：

* 層數：Cura 的 ``;LAYER:``、PrusaSlicer / OrcaSlicer / Bambu 的 ``;LAYER_CHANGE``、Simplify3D 的 ``; layer N``。
* 時間：Cura 的 ``;TIME:`` 與每層的 ``;TIME_ELAPSED:``、PrusaSlicer / Orca 的 ``M73 … R<剩餘分鐘>``、
  註解裡的 ``estimated printing time``；再用實際已印時間校正（印表機比切片估得快或慢）。

不是經平台送的檔（例如用 PingWifi 送的）：用位元組進度推算剩餘時間，或用檔名裡標的時間（例如 ``_1H_20g``、``_27m41s``）。
"""
from __future__ import annotations

import re
from bisect import bisect_right
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_LAYER = (
    ("cura", re.compile(rb"^;LAYER:-?\d+")),
    ("change", re.compile(rb"^;\s*LAYER_CHANGE\b")),
    ("s3d", re.compile(rb"^;\s*layer\s+\d+\s*,", re.I)),
)
_TIME_TOTAL = re.compile(rb"^;\s*TIME:\s*(\d+)")
_TIME_ELAPSED = re.compile(rb"^;\s*TIME_ELAPSED:\s*([\d.]+)")
_M73_R = re.compile(rb"^M73\b[^;\n]*\bR(\d+)")
_EST = re.compile(rb"estimated printing time[^=:]*[=:]\s*(.+)$", re.I)
MAX_PTS = 4000


def _dur(text: str) -> Optional[int]:
    """「1d 2h 3m 4s」「1h13m」「27m41s」「1H」→ 秒。"""
    t = text.strip().lower()
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", t)
    if not parts:
        return None
    mul = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return int(sum(float(n) * mul[u] for n, u in parts))


def time_from_name(name: str) -> Optional[int]:
    """檔名裡切片軟體標的時間：…_1h13m.gcode、…_27m41s.gcode、…_2H_18g.gcode。"""
    base = re.sub(r"\.(gcode|gco|gc|g)$", "", name, flags=re.I)
    for m in re.finditer(r"(?:^|[_\s(-])(\d+[dhms](?:\d+[dhms]){0,3})(?=$|[_\s)-])", base, re.I):
        v = _dur(m.group(1))
        if v:
            return v
    return None


def _thin(pts: List[Tuple[int, float]]) -> List[List[float]]:
    if len(pts) <= MAX_PTS:
        return [[a, b] for a, b in pts]
    step = len(pts) / MAX_PTS
    out = [pts[int(i * step)] for i in range(MAX_PTS)]
    out.append(pts[-1])
    return [[a, b] for a, b in out]


def analyze(path: Path) -> Dict[str, Any]:
    """一次讀過檔案：每一層開始的位置、切片估計的時間點（位置同時記位元組與行號，
    因為不確定印表機回報的「已印 / 總共」是哪一種）。"""
    layers: Dict[str, List[Tuple[int, int]]] = {k: [] for k, _ in _LAYER}
    elapsed: List[Tuple[int, int, float]] = []
    remain: List[Tuple[int, int, float]] = []
    total_time: Optional[float] = None
    est: Optional[int] = None
    off = n = 0
    with open(path, "rb") as f:
        for line in f:
            if line[:1] in (b";", b"M"):
                s = line.strip()
                for k, rx in _LAYER:
                    if rx.match(s):
                        layers[k].append((off, n))
                        break
                else:
                    m = _TIME_ELAPSED.match(s)
                    if m:
                        elapsed.append((off, n, float(m.group(1))))
                    elif (m := _M73_R.match(s)):
                        remain.append((off, n, float(m.group(1)) * 60))
                    elif total_time is None and (m := _TIME_TOTAL.match(s)):
                        total_time = float(m.group(1))
                    elif est is None and (m := _EST.search(s)):
                        est = _dur(m.group(1).decode("ascii", "ignore"))
            off += len(line)
            n += 1
    kind = max(layers, key=lambda k: len(layers[k]))
    pts: List[Tuple[int, int, float]] = []
    if elapsed:
        pts = [(0, 0, 0.0)] + elapsed
        total_time = total_time or elapsed[-1][2]
    elif remain:
        t0 = max(remain[0][2], float(est or 0))
        pts = [(0, 0, 0.0)] + [(o, ln, t0 - r) for o, ln, r in remain]
        total_time = t0
    elif total_time or est:
        total_time = float(total_time or est or 0)
    lay = layers[kind]
    return {"size": off, "lines": n, "slicer": kind if lay else "",
            "layers": [a for a, _ in lay], "layers_l": [b for _, b in lay],
            "time_total": int(total_time) if total_time else None,
            "time_pts": _thin([(a, c) for a, _, c in pts]), "time_pts_l": _thin([(b, c) for _, b, c in pts])}


def _interp(pts: List[List[float]], x: float) -> float:
    xs = [p[0] for p in pts]
    i = bisect_right(xs, x)
    if i <= 0:
        return pts[0][1]
    if i >= len(pts):
        return pts[-1][1]
    (x0, y0), (x1, y1) = pts[i - 1], pts[i]
    return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def estimate(meta: Optional[Dict[str, Any]], state: Dict[str, Any], name: str = "") -> Dict[str, Any]:
    """印表機狀態（done / total 位元組、elapsed_min、z）＋ 檔案分析 → 第幾層、剩多久。"""
    done, total = int(state.get("done") or 0), int(state.get("total") or 0)
    elapsed = float(state.get("elapsed_min") or 0) * 60
    out: Dict[str, Any] = {}
    if not (done and total):
        return out
    p = min(1.0, done / total)
    if state.get("z") is not None:
        out["z"] = state["z"]
    unit = ""
    if meta:
        tol = max(64, total // 100)
        if abs(int(meta.get("size") or 0) - total) <= tol:
            unit = ""                                    # 位元組
        elif meta.get("lines") and abs(int(meta["lines"]) - total) <= max(5, total // 100):
            unit = "_l"                                  # 行號
        else:
            meta = None
    same = bool(meta)
    if same and meta.get("layers" + unit):
        lay = meta["layers" + unit]
        out["layer"] = max(1, bisect_right(lay, done))
        out["layers"] = len(lay)
    rem: Optional[float] = None
    if same and meta.get("time_total"):
        T = float(meta["time_total"])
        pts = meta.get("time_pts" + unit) or []
        e_done = _interp(pts, done) if len(pts) >= 2 else T * p
        rem = max(0.0, T - e_done)
        basis = "切片軟體估計"
        if e_done > 300 and elapsed > 300:        # 依實際速度校正（印表機比估計快或慢）
            rem *= min(2.0, max(0.5, elapsed / e_done))
            basis = "切片軟體估計（依實際速度校正）"
        out["basis"] = basis
    else:
        named = time_from_name(name) if name else None
        if named and (p < 0.1 or elapsed < 600):
            rem = max(0.0, named - elapsed)
            out["basis"] = "檔名標示的時間"
        elif p >= 0.02 and elapsed >= 120:
            rem = elapsed * (1 - p) / p
            out["basis"] = "依進度推算（粗估）"
    if rem is not None:
        out["remaining_s"] = int(rem)
    return out
