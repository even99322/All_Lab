"""Recently opened parent folders (databases) of the Browser (v1.1.0, 2026-12-05).

The point is switching quickly between the parent folders that are opened as databases: every database opened is
remembered (its root folder and when). The Browser lists at most 5, newest first, never the one on screen, and a
folder not opened for 2 months drops out. Stored in the preferences as JSON: root, time.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

KEY = "browser/recent_folders"
LIMIT = 5                 # shown
STORE = 20                # kept
MAX_AGE_DAYS = 60


def _prefs():
    from app.core.prefs import prefs

    return prefs()


def _same_place(path: str) -> str:
    try:
        return str(Path(path).expanduser().resolve())
    except OSError:
        return str(Path(path).expanduser())


def _load() -> list[dict]:
    try:
        data = json.loads(str(_prefs().value(KEY, "[]") or "[]"))
    except (ValueError, TypeError):
        return []
    out = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and isinstance(item.get("root"), str) and item["root"]:
            out.append({"root": item["root"], "time": float(item.get("time", 0.0))})
    return out


def entries(now: float | None = None, *, outside: str | None = None, limit: int | None = LIMIT) -> list[dict]:
    """Recent parent folders, newest first, none older than MAX_AGE_DAYS; never ``outside`` (the one open)."""
    now = time.time() if now is None else now
    fresh = [e for e in _load() if now - e["time"] <= MAX_AGE_DAYS * 86400]
    if outside:
        here = _same_place(outside)
        fresh = [e for e in fresh if _same_place(e["root"]) != here]
    fresh.sort(key=lambda e: e["time"], reverse=True)
    return fresh if limit is None else fresh[:limit]


def record(root: str, now: float | None = None) -> list[dict]:
    """Remember that the parent folder ``root`` was opened now; returns everything kept."""
    if not root:
        return entries(now, limit=None)
    now = time.time() if now is None else now
    here = _same_place(root)
    kept = [e for e in _load() if _same_place(e["root"]) != here]
    kept.insert(0, {"root": str(Path(root)), "time": now})
    fresh = [e for e in kept if now - e["time"] <= MAX_AGE_DAYS * 86400][:STORE]
    _prefs().setValue(KEY, json.dumps(fresh, ensure_ascii=False))
    return fresh


def label(entry: dict) -> str:
    """The folder's name, with its parent's to tell apart folders of the same name: "mirror · 數據集散地"."""
    path = Path(entry["root"])
    return f"{path.name} · {path.parent.name}" if path.parent.name else (path.name or str(path))


def where(entry: dict) -> str:
    return entry["root"]
