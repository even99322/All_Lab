"""量測結束通知：比較 Hub /api/m 前後兩次的摘要，找出「進行中 → 結束」的量測電腦。不用 Qt。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

ACTIVE = {"running", "paused", "preparing", "starting", "approaching"}
ENDED = {"finished", "aborted", "stopped", "failed"}
TITLE = {"finished": "✅ 量測完成", "failed": "❌ 量測失敗", "aborted": "⏹ 量測已停止", "stopped": "⏹ 量測已停止"}


def fmt_dur(s: Any) -> str:
    try:
        s = float(s)
    except (TypeError, ValueError):
        return ""
    if s <= 0:
        return ""
    h, rem = divmod(int(round(s)), 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h} 小時 {m} 分"
    if m:
        return f"{m} 分 {sec} 秒"
    return f"{sec} 秒"


class MeasureWatcher:
    def __init__(self) -> None:
        self.prev: Optional[Dict[str, Tuple[str, str]]] = None      # 量測電腦 → (量測名稱, 狀態)

    def feed(self, summary: Dict[str, Any]) -> List[Dict[str, Any]]:
        """回傳這次新結束的量測：[{station, name, state, title, body}]。第一次只記下狀態，不通知。"""
        cur: Dict[str, Tuple[str, str]] = {}
        runs: Dict[str, Dict[str, Any]] = {}
        for st in (summary or {}).get("stations") or []:
            run = st.get("run") or {}
            cur[str(st.get("name"))] = (str(run.get("name") or ""), str(run.get("state") or ""))
            runs[str(st.get("name"))] = run
        events = []
        if self.prev is not None:
            for station, (name, state) in cur.items():
                old = self.prev.get(station)
                if state in ENDED and old is not None and old[1] in ACTIVE:
                    run = runs[station]
                    parts = [p for p in (name, fmt_dur(run.get("elapsed"))) if p]
                    events.append({"station": station, "name": name, "state": state,
                                   "title": TITLE.get(state, "量測結束"),
                                   "body": f"{station}：" + "，".join(parts) if parts else station})
        self.prev = cur
        return events
