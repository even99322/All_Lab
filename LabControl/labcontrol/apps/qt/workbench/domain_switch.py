"""工具列的「頻域 | 時域」開關（明暗切換的右邊）。"""
from __future__ import annotations

from ....scheme.domain import DOMAINS
from ..segmented import Segmented


class DomainSwitch(Segmented):
    def __init__(self, current: str, parent=None) -> None:
        super().__init__([(k, d.label, d.tip) for k, d in DOMAINS.items()], current, "domainSwitch", parent)
