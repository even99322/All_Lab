"""S-parameter channels of any port pair (ports 1–4 or more): labels, kind and the matching partner channels.

Sij = b_i / a_j: the wave out of port i for a wave into port j. For a two-port measured between input port j and
output port i the usual two-port names map as

    S11 (input reflection)  → S_jj        S21 (forward transmission) → S_ij
    S12 (reverse)           → S_ji        S22 (output reflection)    → S_ii
"""

from __future__ import annotations

import re

from app.core.plot_config import sparam_ports

_PAIR = re.compile(r"(?<![A-Za-z0-9])S([1-9])([1-9])(?![0-9])")


def s_label(channel: str | None) -> str:
    pair = sparam_ports(channel)
    return f"S{pair[0]}{pair[1]}" if pair else (str(channel) if channel else "S")


def describe(channel: str | None) -> str:
    """"透射 S43：埠 3 → 4" / "反射 S22：埠 2" / "" (not an S-parameter name)."""
    pair = sparam_ports(channel)
    if pair is None:
        return ""
    i, j = pair
    return f"反射 S{i}{j}：埠 {i}" if i == j else f"透射 S{i}{j}：埠 {j} → {i}"


def is_reflection(channel: str | None) -> bool:
    pair = sparam_ports(channel)
    return pair is not None and pair[0] == pair[1]


def is_transmission(channel: str | None) -> bool:
    pair = sparam_ports(channel)
    return pair is not None and pair[0] != pair[1]


def find(channels, i: int, j: int, like: str | None = None) -> str | None:
    """The channel measuring S_ij; with ``like`` the one from the same instrument / naming is preferred."""
    names = list(channels)
    if like and sparam_ports(like) is not None:
        last = list(_PAIR.finditer(like))[-1]
        same = like[:last.start()] + f"S{i}{j}" + like[last.end():]
        if same in names:
            return same
    return next((n for n in names if sparam_ports(n) == (i, j)), None)


def partners(channels, channel: str | None) -> dict:
    """For a transmission channel S_ij: the two-port set {s11, s21, s12, s22} as channel names (None if absent).
    For a reflection channel S_ii: only {s11}."""
    pair = sparam_ports(channel)
    if pair is None:
        return {}
    i, j = pair
    if i == j:
        return dict(s11=channel, s21=None, s12=None, s22=None)
    return dict(s11=find(channels, j, j, channel), s21=channel, s12=find(channels, j, i, channel),
                s22=find(channels, i, i, channel))
