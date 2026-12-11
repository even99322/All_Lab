"""Find the Background a Target probably goes with (1.1.0, 2026-12-11).

Clicking a measurement in the Browser asks this module whether it probably needs
De-background and, if so, which Background in the *same folder* matches. It must cost
nothing noticeable, so the first answer uses only what the listing already knows
(names, Tags, times; no file is opened). A confirmation that reads the Frequency axes
of a few candidates (``verify``) runs in a background thread and only on local drives.

A Background is a measurement named or tagged BG; De-background outputs (``_debg``)
are never Targets or Backgrounds. Candidates are ranked by:

1. the Frequency range written in the names ("5.0197~5.0297GHz"): same range first,
   a different range last;
2. the measurement time closest to the Target's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from app.core.database_scanner import LogEntry

# The same words as the built-in automatic Tags "BG" and "De-background" (auto_tag_rules)
_BG_RE = re.compile(r"(?:^|[\s_.-])BG(?:$|[\s_.-])", re.IGNORECASE)
_DEBG_RE = re.compile(r"(?:_debg|(?:^|[\s_.-])(?:debg|de[-_ ]?background)(?:$|[\s_.-]))", re.IGNORECASE)
_RANGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:~|～|–|—|-|to)\s*(\d+(?:\.\d+)?)\s*(GHz|MHz|kHz|Hz)", re.IGNORECASE)
_UNIT = {"ghz": 1e9, "mhz": 1e6, "khz": 1e3, "hz": 1.0}
VERIFY_LIMIT = 3                        # at most this many candidates are opened to confirm


TagsOf = Callable[[LogEntry], Iterable[str]]


@dataclass(frozen=True)
class BackgroundSuggestion:
    target_path: str
    background_path: str
    verified: bool | None = None        # None: by name and time only; True: Frequency axes checked
    channel: str | None = None


def _stem(entry: LogEntry) -> str:
    name = entry.file_name.rsplit(".", 1)[0] if "." in entry.file_name else entry.file_name
    return name


def _names(entry: LogEntry) -> tuple[str, ...]:
    return (_stem(entry), entry.log_name or "")


def _tags(entry: LogEntry, tags_of: TagsOf | None) -> set[str]:
    tags = {str(tag).casefold() for tag in (entry.file_tags or ())}
    if tags_of is not None:
        try:
            tags.update(str(tag).casefold() for tag in tags_of(entry))
        except Exception:                               # a Tag lookup never blocks the match
            pass
    return tags


def is_debackground_output(entry: LogEntry, tags_of: TagsOf | None = None) -> bool:
    return any(_DEBG_RE.search(name) for name in _names(entry)) or "de-background" in _tags(entry, tags_of)


def is_background(entry: LogEntry, tags_of: TagsOf | None = None) -> bool:
    if is_debackground_output(entry, tags_of):
        return False
    return any(_BG_RE.search(name) for name in _names(entry)) or "bg" in _tags(entry, tags_of)


def frequency_range(text: str) -> tuple[float, float] | None:
    """The Frequency range written in a name, in Hz ("5.0197~5.0297GHz" -> (5.0197e9, 5.0297e9))."""
    match = _RANGE_RE.search(text or "")
    if match is None:
        return None
    scale = _UNIT[match.group(3).casefold()]
    low, high = float(match.group(1)) * scale, float(match.group(2)) * scale
    return (min(low, high), max(low, high))


def _range_of(entry: LogEntry) -> tuple[float, float] | None:
    for name in _names(entry):
        found = frequency_range(name)
        if found is not None:
            return found
    return None


def _time_of(entry: LogEntry) -> float:
    if entry.creation_time:
        return float(entry.creation_time)
    return float(entry.mtime) if entry.mtime and entry.mtime > 0 else 0.0


def _range_rank(target: tuple[float, float] | None, background: tuple[float, float] | None) -> int:
    if target is None or background is None:
        return 1
    span = max(target[1] - target[0], background[1] - background[0], 1.0)
    same = abs(target[0] - background[0]) <= 1e-6 * span and abs(target[1] - background[1]) <= 1e-6 * span
    return 0 if same else 2


def is_target_candidate(entry: LogEntry, tags_of: TagsOf | None = None) -> bool:
    return entry.status == "ok" and not is_background(entry, tags_of) and not is_debackground_output(entry, tags_of)


def candidates(target: LogEntry, entries: Iterable[LogEntry], tags_of: TagsOf | None = None) -> list[LogEntry]:
    """Backgrounds in the Target's folder, best first (names and times only; nothing is opened)."""
    folder = target.folder_parts
    found = [entry for entry in entries
             if entry.status == "ok" and entry.absolute_path != target.absolute_path
             and entry.folder_parts == folder and is_background(entry, tags_of)]
    target_range, target_time = _range_of(target), _time_of(target)
    found.sort(key=lambda entry: (_range_rank(target_range, _range_of(entry)),
                                  abs(_time_of(entry) - target_time), entry.file_name.casefold()))
    return found


def likely_needs_debackground(target: LogEntry, entries: Iterable[LogEntry],
                              tags_of: TagsOf | None = None) -> bool:
    return is_target_candidate(target, tags_of) and bool(candidates(target, entries, tags_of))


def suggest(target: LogEntry, entries: Iterable[LogEntry], tags_of: TagsOf | None = None,
            *, verify: bool = False, inspect=None, cancelled: Callable[[], bool] | None = None
            ) -> BackgroundSuggestion | None:
    """The Background to pre-select for ``target``, or None.

    ``verify`` opens up to VERIFY_LIMIT candidates (Frequency axes and the small Background
    trace only, never the Target's data) and prefers the first that passes every
    compatibility check; call it from a worker thread."""
    if not is_target_candidate(target, tags_of):
        return None
    ranked = candidates(target, entries, tags_of)
    if not ranked:
        return None
    first = BackgroundSuggestion(target.absolute_path, ranked[0].absolute_path, None)
    if not verify:
        return first
    return verify_candidates(target.absolute_path, [entry.absolute_path for entry in ranked],
                             inspect=inspect, cancelled=cancelled)


def verify_candidates(target_path: str, ranked_paths: list[str], *, inspect=None,
                      cancelled: Callable[[], bool] | None = None) -> BackgroundSuggestion | None:
    """Open up to VERIFY_LIMIT ranked Backgrounds and keep the first that passes every check
    (worker thread). Falls back to the best-ranked one, marked ``verified=False``."""
    if not ranked_paths:
        return None
    if inspect is None:
        from app.core.debackground import inspect_debackground as inspect
    for path in ranked_paths[:VERIFY_LIMIT]:
        if cancelled is not None and cancelled():
            return BackgroundSuggestion(target_path, ranked_paths[0], None)
        try:
            result = inspect(target_path, path, None)
        except Exception:
            continue
        if result.can_generate:
            return BackgroundSuggestion(target_path, path, True, result.selected_channel)
    return BackgroundSuggestion(target_path, ranked_paths[0], False)
