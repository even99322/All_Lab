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

import base64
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
_ZCOMMENT = re.compile(rb"^;\s*Z:\s*([\d.]+)")
_MOVE = re.compile(rb"^G[01]\b")
_ZWORD = re.compile(rb"\bZ(-?[\d.]+)")
_EWORD = re.compile(rb"\bE(-?[\d.]+)")
MAX_PTS = 4000
_THUMB = re.compile(rb"^;\s*thumbnail(?:_JPG)?\s+(begin|end)\b")          # 1.0.83：切片軟體放的預覽圖
_FIL_G = re.compile(rb"^;\s*(?:total )?filament used \[g\]\s*[=:]\s*([\d.]+)", re.I)
_FIL_MM = re.compile(rb"^;\s*(?:total )?filament used \[mm\]\s*[=:]\s*([\d.]+)", re.I)
_FIL_M = re.compile(rb"^;\s*Filament used:\s*([\d.]+)\s*m\b", re.I)        # Cura
THUMB_MAX = 120_000                                                      # base64 長度


def _thumb_ok(b64: str) -> bool:
    try:
        raw = base64.b64decode(b64, validate=True)
    except ValueError:
        return False
    return raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))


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


def _float(b: bytes) -> Optional[float]:
    try:
        return float(b)
    except ValueError:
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
    lz: Dict[str, List[Optional[float]]] = {k: [] for k, _ in _LAYER}
    zl: List[Tuple[int, int, float]] = []     # 沒有層註解時：Z 往上、而且有出料的位置當成新的一層
    elapsed: List[Tuple[int, int, float]] = []
    remain: List[Tuple[int, int, float]] = []
    total_time: Optional[float] = None
    est: Optional[int] = None
    off = n = 0
    z = 0.0
    last_kind = ""
    thumb = ""
    cur_thumb: Optional[List[str]] = None
    fil_g = fil_m = None
    with open(path, "rb") as f:
        for line in f:
            c0 = line[:1]
            if c0 in (b";", b"M"):
                s = line.strip()
                if c0 == b";":
                    t = _THUMB.match(s)
                    if t:
                        if t.group(1) == b"begin":
                            cur_thumb = []
                        elif cur_thumb is not None:
                            b64 = "".join(cur_thumb)
                            if len(thumb) < len(b64) <= THUMB_MAX and _thumb_ok(b64):
                                thumb = b64            # 留放得下的最大張
                            cur_thumb = None
                    elif cur_thumb is not None:
                        if len(cur_thumb) < 4000:
                            cur_thumb.append(s[1:].strip().decode("ascii", "ignore"))
                    elif b"ilament" in s:
                        if (m := _FIL_G.match(s)):
                            fil_g = _float(m.group(1))
                        elif (m := _FIL_MM.match(s)):
                            v = _float(m.group(1))
                            fil_m = round(v / 1000, 2) if v is not None else None
                        elif (m := _FIL_M.match(s)):
                            fil_m = _float(m.group(1))
                for k, rx in _LAYER:
                    if rx.match(s):
                        layers[k].append((off, n))
                        lz[k].append(None)
                        last_kind = k
                        break
                else:
                    m = _TIME_ELAPSED.match(s)
                    if m:
                        elapsed.append((off, n, float(m.group(1))))
                    elif (m := _M73_R.match(s)):
                        remain.append((off, n, float(m.group(1)) * 60))
                    elif (m := _ZCOMMENT.match(s)):
                        if last_kind and lz[last_kind] and lz[last_kind][-1] is None:
                            lz[last_kind][-1] = float(m.group(1))
                    elif total_time is None and (m := _TIME_TOTAL.match(s)):
                        total_time = float(m.group(1))
                    elif est is None and (m := _EST.search(s)):
                        est = _dur(m.group(1).decode("ascii", "ignore"))
            elif c0 == b"G" and _MOVE.match(line):
                code = line.split(b";", 1)[0]
                m = _ZWORD.search(code)
                if m:
                    try:
                        z = float(m.group(1))
                    except ValueError:
                        pass
                    if last_kind and lz[last_kind] and lz[last_kind][-1] is None:
                        lz[last_kind][-1] = z
                e = _EWORD.search(code)
                if e and (not zl or z > zl[-1][2] + 0.005):
                    try:
                        if float(e.group(1)) > 0:
                            zl.append((off, n, z))
                    except ValueError:
                        pass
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
    zs: List[float] = []
    prev = 0.0
    for v in lz[kind]:
        prev = v if v is not None else prev
        zs.append(round(prev, 3))
    if not lay and zl:                         # 沒有層註解：用 Z 往上的位置
        kind = "z"
        lay = [(a, b) for a, b, _ in zl]
        zs = [round(c, 3) for _, _, c in zl]
    more = {k: v for k, v in (("thumb", thumb), ("filament_g", fil_g), ("filament_m", fil_m)) if v}
    return {**more, "size": off, "lines": n, "slicer": kind if lay else "",
            "layers": [a for a, _ in lay], "layers_l": [b for _, b in lay],
            "layer_z": zs, "height": max(zs) if zs else None,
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
    """印表機狀態（done / total、elapsed_min、z）＋ 檔案分析 → 第幾層、總高度、剩多久。

    meta 是用檔名找到的分析。進度數字跟檔案大小（或行數）對得上 → 用進度對回位置；
    對不上（例如印表機回報的單位不一樣）→ 用目前 Z 高度對回第幾層。"""
    done, total = int(state.get("done") or 0), int(state.get("total") or 0)
    elapsed = float(state.get("elapsed_min") or 0) * 60
    z = state.get("z")
    out: Dict[str, Any] = {}
    if not (done and total):
        return out
    p = min(1.0, done / total)
    if z is not None:
        out["z"] = z
    unit: Optional[str] = None
    if meta:
        if abs(int(meta.get("size") or 0) - total) <= max(64, total // 100):
            unit = ""                                    # 位元組
        elif meta.get("lines") and abs(int(meta["lines"]) - total) <= max(5, total // 100):
            unit = "_l"                                  # 行號
        if meta.get("height"):
            out["height"] = meta["height"]
    lay = (meta or {}).get("layers") or []
    pos: Optional[float] = None                          # 目前在檔案的哪個位元組
    if unit is not None and meta.get("layers" + unit):
        li = bisect_right(meta["layers" + unit], done)
        out["layer"], out["layers"] = max(1, li), len(lay)
        if unit == "":
            pos = done
        elif li >= 1:
            pos = lay[li - 1]
    elif meta and lay and z is not None and meta.get("layer_z"):
        li = bisect_right(meta["layer_z"], float(z) + 0.005)
        out["layer"], out["layers"] = max(1, min(li, len(lay))), len(lay)
        out["by_z"] = True
        pos = lay[max(0, min(li, len(lay)) - 1)]
    rem: Optional[float] = None
    if meta and meta.get("time_total") and pos is not None:
        T = float(meta["time_total"])
        pts = meta.get("time_pts") or []
        e_done = _interp(pts, pos) if len(pts) >= 2 else T * pos / max(1, int(meta.get("size") or 1))
        rem = max(0.0, T - e_done)
        basis = "切片軟體估計"
        if e_done > 300 and elapsed > 300:        # 依實際速度校正（印表機比估計快或慢）
            rem *= min(2.0, max(0.5, elapsed / e_done))
            basis = "切片軟體估計（依實際速度校正）"
        out["basis"] = basis
    else:
        named = (time_from_name(name) if name else None) or (meta or {}).get("time_total")
        if named and (p < 0.1 or elapsed < 600):
            rem = max(0.0, named - elapsed)
            out["basis"] = "檔名標示的時間" if time_from_name(name or "") else "切片軟體估計"
        elif p >= 0.02 and elapsed >= 120:
            rem = elapsed * (1 - p) / p
            out["basis"] = "依進度推算（粗估）"
    if rem is not None:
        out["remaining_s"] = int(rem)
    return out


def heat_eta(samples: List[Tuple[float, float]], target: Optional[float]) -> Optional[int]:
    """加熱還要多久：最近一分鐘的溫度（時間, 溫度）取斜率，(目標 - 現在) / 斜率。"""
    if not target or target <= 0 or len(samples) < 3:
        return None
    t1 = samples[-1][0]
    pts = [(t, v) for t, v in samples if t1 - t <= 60]
    if len(pts) < 3 or pts[-1][0] - pts[0][0] < 6:
        return None
    cur = pts[-1][1]
    if target - cur <= 1:
        return 0
    mt = sum(t for t, _ in pts) / len(pts)
    mv = sum(v for _, v in pts) / len(pts)
    den = sum((t - mt) ** 2 for t, _ in pts)
    slope = sum((t - mt) * (v - mv) for t, v in pts) / den if den else 0
    if slope < 0.02:
        return None
    return int((target - cur) / slope)
