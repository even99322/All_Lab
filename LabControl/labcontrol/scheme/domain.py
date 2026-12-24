"""量測領域：頻域（VNA 主導）與時域（SHFQC+ 主導）。

主視窗的「頻域 | 時域」開關用這裡的規則：每個領域有自己的方案、量測方塊的儀器、即時圖與參數。
範本只有一份（LAB/templates，用 VNA 寫的）；在時域開範本時，把量測方塊換成 SHFQC+（掃描、背景、存檔照舊）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..core.errors import ConfigError
from ..core.units import parse_quantity
from .catalog import Catalog, Measurer
from .model import Block, Scheme

FREQ, TIME = "freq", "time"
SHFQC = "shfqc"
MAX_SPAN = 1e9               # SHFQC 一次最多掃 1 GHz
#: 時域版範本的名稱：專案範本分開存，不會蓋掉同一個專案的 VNA 版
TIME_SUFFIX = ".time"
#: 只有 SHFQC 才有的量測設定：方案的儀器不在這台的清單時，靠它判斷領域
_SHFQC_KEYS = {"integration_time", "input_range", "average_mode"}


@dataclass(frozen=True)
class Domain:
    key: str
    label: str
    kind: str                # 即時圖看哪一種儀器（MEASURE_KIND）
    device: str
    live_note: str           # 即時圖標題旁的說明
    tip: str


DOMAINS: Dict[str, Domain] = {
    FREQ: Domain(FREQ, "頻域", "vna", "VNA", "連上就一直讀，RF 開或關都讀", "頻域量測介面：VNA 主導"),
    TIME: Domain(TIME, "時域", SHFQC, "SHFQC+", "連上就一直讀，QA 輸出開或關都讀",
                 "時域量測介面：SHFQC+ 主導（即時圖右上角切換 S21 掃頻 / 時域波形）"),
}


def measurers(cat: Catalog, domain: str) -> List[Measurer]:
    """這個領域可以選的量測儀器：時域 = SHFQC，其他都算頻域。"""
    return [m for m in cat.measurers if (m.kind == SHFQC) == (domain == TIME)]


def _is_time(b: Block, cat: Catalog) -> bool:
    m = cat.measurer(b.instrument)
    return m.kind == SHFQC if m is not None else bool(_SHFQC_KEYS & set(b.settings or {}))


def _measures(scheme: Scheme) -> List[Block]:
    nodes = scheme.graph.nodes.values() if scheme.graph is not None else scheme.flat()
    return [b for b in nodes if b.kind == "measure"]


def domain_of(scheme: Scheme, cat: Catalog) -> Optional[str]:
    """方案屬於哪個領域：量測方塊全部是 SHFQC → 時域；有 VNA → 頻域；沒有量測方塊 → None。"""
    kinds = [_is_time(b, cat) for b in _measures(scheme)]
    return None if not kinds else TIME if all(kinds) else FREQ


def base_template(key: str) -> str:
    return key[:-len(TIME_SUFFIX)] if key.endswith(TIME_SUFFIX) else key


def adapt_template(scheme: Scheme, cat: Catalog, domain: str) -> Optional[Scheme]:
    """範本 → 這個領域的版本（直接改 scheme）。時域但儀器清單沒有 SHFQC → None。

    頻率範圍與點數沿用範本；功率、輸入範圍、積分時間用 SHFQC 的預設（VNA 的功率不一定適合 SHFQC）。"""
    if domain != TIME or domain_of(scheme, cat) == TIME:
        return scheme
    have = measurers(cat, TIME)
    if not have:
        return None
    m = have[0]
    for b in _measures(scheme):
        if _is_time(b, cat):
            continue
        old, new = dict(b.settings or {}), m.defaults_for(m.traces[:1])
        try:
            lo, hi = (parse_quantity(old[k], "Hz") for k in ("start_freq", "stop_freq"))
            new["center_freq"] = f"{(lo + hi) / 2 / 1e9:.9g} GHz"
            new["span"] = f"{min(abs(hi - lo), MAX_SPAN) / 1e6:.9g} MHz"
        except (KeyError, TypeError, ValueError, ConfigError):
            pass
        if old.get("points"):
            new["points"] = old["points"]
        b.instrument, b.settings, b.traces = m.ref, new, m.traces[:1]
    if scheme.template:
        scheme.template = base_template(scheme.template) + TIME_SUFFIX
    scheme.sync_from_graph()
    return scheme
