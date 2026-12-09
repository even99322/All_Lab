"""Help bookmarks (v1.0.11): mark important cards and read them together.

Every card of the help can be bookmarked: a guide's cover card (the whole guide), one step or one
section. A bookmark is stored on this computer only (``<data folder>/state/help_bookmarks.json``), never in
the help files. It is keyed by guide, card kind and the step / section title, so it survives a help update
as long as the title stays; a bookmark whose card is gone is listed as "updated or removed".
"""

from __future__ import annotations

import json
import time

from PySide6.QtCore import QObject, Signal

FILE = "help_bookmarks.json"


class _Hub(QObject):
    changed = Signal()


_hub: _Hub | None = None
_cache: list[dict] | None = None


def hub() -> _Hub:
    global _hub
    if _hub is None:
        _hub = _Hub()
    return _hub


def _path():
    from app.core.data_location import state_path

    return state_path(FILE)


def load() -> list[dict]:
    """All bookmarks, oldest first: {"key", "group", "article", "kind", "ref", "title", "added"}."""
    global _cache
    if _cache is None:
        try:
            data = json.loads(_path().read_text(encoding="utf-8"))
            _cache = [item for item in data if isinstance(item, dict) and isinstance(item.get("key"), str)] \
                if isinstance(data, list) else []
        except (OSError, ValueError):
            _cache = []
    return list(_cache)


def _save(items: list[dict]) -> None:
    global _cache
    _cache = list(items)
    try:
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    hub().changed.emit()


def reset_cache() -> None:
    global _cache
    _cache = None


def card_key(spec) -> str:
    """Guide | kind | step or section title (a stand-in card keeps the key it was found under)."""
    if spec.data.get("bookmark_key"):
        return spec.data["bookmark_key"]
    if spec.kind == "step":
        ref = spec.data["step"].title or str(spec.data.get("number", ""))
    elif spec.kind == "section":
        ref = spec.data["section"].title
    else:
        ref = ""
    return f"{spec.article_id}|{spec.kind}|{ref}"


def card_title(spec) -> str:
    if spec.kind == "step":
        return spec.data["step"].title
    if spec.kind == "section":
        return spec.data["section"].title
    article = spec.data.get("article")
    return article.title if article is not None else spec.article_id


def marked_keys() -> set[str]:
    return {item["key"] for item in load()}


def is_marked(spec) -> bool:
    return card_key(spec) in marked_keys()


def toggle(spec, group_id: str) -> bool:
    """Bookmark or un-bookmark a card; returns True when it is bookmarked now."""
    key = card_key(spec)
    items = load()
    if any(item["key"] == key for item in items):
        _save([item for item in items if item["key"] != key])
        return False
    article, kind, ref = key.split("|", 2)
    items.append({"key": key, "group": group_id, "article": article, "kind": kind, "ref": ref,
                  "title": card_title(spec), "added": time.time()})
    _save(items)
    return True


def remove(key: str) -> None:
    _save([item for item in load() if item["key"] != key])


def in_group(group_id: str) -> list[dict]:
    return [item for item in load() if item.get("group") == group_id]


def article_marked(article_id: str) -> bool:
    return any(item.get("article") == article_id for item in load())
