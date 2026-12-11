"""Natural order for names (1.1.1): "scan 2" before "scan 11", as people count.

``natural_key`` splits a name into text and numbers; numbers compare by value, text without
regard to case. Equal values with different zero padding ("01" / "1") stay in a fixed order.
"""

from __future__ import annotations

import re

_PARTS = re.compile(r"(\d+)")


def natural_key(text: str | None) -> tuple:
    parts = []
    for index, piece in enumerate(_PARTS.split(str(text or ""))):
        if index % 2:                                    # a run of digits
            parts.append((0, int(piece), len(piece), ""))
        elif piece:
            parts.append((1, 0, 0, piece.casefold()))
    return tuple(parts)
