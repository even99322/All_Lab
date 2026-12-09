"""流程圖「▶ 預覽執行」：由節點圖算出執行順序（只是動畫用，不碰任何儀器、不改方案）。

規則與 SchemeGraph.to_blocks() / 實際執行相同：
  開始 → next 鏈；掃描節點每一點走一次 body 鏈，走完回到掃描節點取下一個值，全部做完才走 next。

點數很多的迴圈不必每圈都播：每個迴圈播前 ``head`` 圈與最後 ``tail`` 圈，中間以一個「快轉」步驟帶過，
計數器仍顯示真實的第幾圈（例如 3 / 401 → … → 401 / 401）。

估計時間沿用 scheme.compile 的預估（與流程圖工具列右邊顯示的相同），這裡不另外算。

這個模組不 import Qt：UI 與測試共用。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .graph import BODY, NEXT, START, SchemeGraph
from .model import Block

@dataclass
class PreviewStep:
    node: str                                    # 節點 id（START = 開始，"end" = 結束）
    edge: Optional[Tuple[str, str, str]] = None  # 走過來的連線 (src, port, dst)；回到迴圈節點時是 (body 尾, "return", 迴圈)
    counters: Dict[str, Tuple[int, int]] = field(default_factory=dict)   # 迴圈節點 id → (第幾圈, 共幾圈)，1 起
    skipped: Optional[Tuple[str, int, int]] = None   # 快轉：(迴圈 id, 從第幾圈, 到第幾圈)
    text: str = ""                               # 給狀態列看的一句話


def _loop_count(b: Optional[Block]) -> int:
    return max(1, int(b.sweep_values_count() or 1)) if b is not None and b.is_loop else 1


def _label(b: Optional[Block], nid: str) -> str:
    if nid == START:
        return "開始"
    if b is None:
        return nid
    if b.title:
        return b.title
    if b.kind == "measure":
        return f"量測 {b.instrument}".strip()
    if b.kind == "set":
        return (b.axis_name or b.target or "設定").strip()
    return {"save": "存檔", "wait": "等待", "debg": "去背"}.get(b.kind, b.kind)


def iterations(n: int, head: int = 3, tail: int = 1) -> List[Optional[int]]:
    """要播放的圈（0 起）；None = 快轉。n ≤ head + tail 時全部播。"""
    if n <= head + tail:
        return list(range(n))
    return list(range(head)) + [None] + list(range(n - tail, n))


def preview_steps(graph: SchemeGraph, head: int = 3, tail: int = 1, max_steps: int = 5000) -> List[PreviewStep]:
    steps: List[PreviewStep] = [PreviewStep(START, text="開始")]
    counters: Dict[str, Tuple[int, int]] = {}

    def emit(**kw) -> bool:
        if len(steps) >= max_steps:
            return False
        steps.append(PreviewStep(counters=dict(counters), **kw))
        return True

    def chain(nid: Optional[str], prev: Tuple[str, str], seen: frozenset) -> Optional[str]:
        """走一條鏈；回傳最後一個節點（給「回到迴圈」的連線用）。"""
        last = prev[0]
        while nid is not None and nid in graph.nodes and nid not in seen:
            seen = seen | {nid}
            b = graph.nodes[nid]
            if not emit(node=nid, edge=(prev[0], prev[1], nid), text=_label(b, nid)):
                return None
            if b.is_loop:
                n = _loop_count(b)
                body = graph.links.get((nid, BODY))
                for i in iterations(n, head, tail):
                    if i is None:
                        lo, hi = head + 1, n - tail
                        counters[nid] = (hi, n)
                        if not emit(node=nid, skipped=(nid, lo, hi),
                                    text=f"{_label(b, nid)}：快轉第 {lo}～{hi} 圈（共 {n} 圈）"):
                            return None
                        continue
                    counters[nid] = (i + 1, n)
                    if i > 0 and not emit(node=nid, text=f"{_label(b, nid)} 第 {i + 1} / {n} 圈"):
                        return None
                    if i == 0:
                        steps[-1].counters = dict(counters)
                        steps[-1].text = f"{_label(b, nid)} 第 1 / {n} 圈"
                    if body is not None:
                        tail_node = chain(body, (nid, BODY), seen)
                        if tail_node is None and len(steps) >= max_steps:
                            return None
                        if tail_node is not None and not emit(node=nid, edge=(tail_node, "return", nid),
                                                              text=f"回到 {_label(b, nid)}"):
                            return None
                counters.pop(nid, None)
            last = nid
            prev = (nid, NEXT)
            nid = graph.links.get((nid, NEXT))
        return last

    end = chain(graph.links.get((START, NEXT)), (START, NEXT), frozenset())
    if len(steps) < max_steps:
        steps.append(PreviewStep("end", edge=(end, NEXT, "end") if end else None, text="結束"))
    return steps
