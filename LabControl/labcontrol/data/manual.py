"""手動參數（1.0.45）：儀器讀不到、由人填的值——YIG 高度、相移器的相位、哪一顆樣品…

來源有三個，讀檔時不必分：
    量測前在「存檔的儀器設定」填的            metadata["manual"]
    開始前的人工步驟（停下來調、填實際值）    也寫進 metadata["manual"]
    分檔時，這個檔是手動掃描軸的哪一格        metadata["segment"]
"""
from __future__ import annotations

from typing import Any, Dict, List


def manual_items(metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
    """這個檔的手動參數：[{name, value, unit}]（值是顯示單位的數字，或文字）。"""
    md = metadata or {}
    out = {str(m.get("name")): dict(m) for m in md.get("manual") or [] if m.get("name")}
    axes = {s.get("name") for s in (md.get("run_options") or {}).get("steps") or [] if s.get("axis") is not None}
    for name, seg in (md.get("segment") or {}).items():
        if name in axes:
            out[name] = {"name": name, "value": float(seg["value"]) * float(seg.get("display_scale") or 1.0),
                         "unit": seg.get("display_unit") or seg.get("unit") or ""}
    return list(out.values())


def manual_text(items: List[Dict[str, Any]]) -> str:
    """'YIG 高度 = 2.35 mm；樣品 = A1'"""
    def one(m: Dict[str, Any]) -> str:
        v = m.get("value")
        text = f"{m['name']} = {f'{v:.6g}' if isinstance(v, float) else v} {m.get('unit') or ''}".strip()
        return f"{text}（{m['note']}）" if m.get("note") else text
    return "；".join(one(m) for m in items)
