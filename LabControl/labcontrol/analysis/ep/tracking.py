"""跨電流追蹤與跨高度比較（報告第 11、12 節）。

每個 height_id：沿 node 電流的 Δz、Im zc 曲線，最佳電流 = 品質閘門內 max(Δz/εΔ, |Im zc|/εη) 最小的那一點
（不是最低 dB）。只統計 motion_state 不是 moving 的結果；高度方向建議只根據已量到的局部趨勢。
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Dict, List, Optional

import numpy as np

GOOD = ("TRACKING", "REAL_ZERO_CANDIDATE", "DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE")


class Tracker:
    def __init__(self) -> None:
        self.by_height: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()

    def add(self, r: Dict[str, Any]) -> None:
        self.by_height.setdefault(r.get("height_id") or "", []).append(r)

    def series(self, height_id: str) -> Dict[str, np.ndarray]:
        rows = [r for r in self.by_height.get(height_id, []) if r.get("I_node_A") is not None]
        rows.sort(key=lambda r: r["I_node_A"])
        def col(key, f=lambda v: v):
            return np.array([f(r[key]) if r.get(key) is not None else np.nan for r in rows], float)
        return {"I_A": col("I_node_A"), "gap_Hz": col("zero_gap_Hz"), "imag_Hz": col("centroid_imag_Hz"),
                "valid": np.array([r["state"] in GOOD and r.get("motion_state") != "moving" for r in rows], bool),
                "state": [r["state"] for r in rows]}

    def best(self, height_id: str) -> Optional[Dict[str, Any]]:
        rows = [r for r in self.by_height.get(height_id, [])
                if r.get("state") in GOOD and r.get("motion_state") != "moving"
                and (r.get("distance_to_ep") or {}).get("score") is not None]
        if not rows:
            return None
        return min(rows, key=lambda r: r["distance_to_ep"]["score"])

    def summary(self) -> List[Dict[str, Any]]:
        out = []
        for h, rows in self.by_height.items():
            b = self.best(h)
            out.append({"height_id": h, "n": len(rows),
                        "n_stable_valid": sum(1 for r in rows if r.get("state") in GOOD and r.get("motion_state") != "moving"),
                        "best_I_A": b.get("I_node_A") if b else None,
                        "best_gap_Hz": b.get("zero_gap_Hz") if b else None,
                        "best_imag_Hz": b.get("centroid_imag_Hz") if b else None,
                        "best_state": b.get("state") if b else None,
                        "best_frame_id": b.get("frame_id") if b else None,
                        "audited": bool(b and b.get("audit"))})
        return out

    def direction_hint(self) -> str:
        """高度方向建議：只有兩個以上有效高度才比較，而且只描述已量到的趨勢。"""
        s = [x for x in self.summary() if x["best_gap_Hz"] is not None]
        if len(s) < 2:
            return "需測鄰近高度（至少兩個有效高度才看得出趨勢）"
        a, b = s[-2], s[-1]
        def sc(x):
            return max(x["best_gap_Hz"], abs(x["best_imag_Hz"] or 0))
        if sc(b) < sc(a):
            return f"從 {a['height_id']} 到 {b['height_id']}：Δz / Im zc 變小（只是已量到的局部趨勢）"
        return f"從 {a['height_id']} 到 {b['height_id']}：沒有變好；可試反方向或回到相位 / 背景校準"
