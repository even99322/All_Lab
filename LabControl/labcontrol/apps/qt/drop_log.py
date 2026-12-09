"""拖放記錄：從讀檔程式 / 檔案總管拖數據到 Lab Control，每次「拖進來」與「放下」各記一行到 LAB/logs/drop.log。

    2026-12-06 14:03:11 drop 主視窗 formats=[uri-list,x-qel-data,text] path=Z:\\…\\a.nc exists=yes ext=.nc → 開成方案「YIG」 tags=2
    2026-12-06 14:05:40 enter 主視窗 formats=[x-lablogviewer-measurement-drag] path=— → 拒絕：沒有檔案路徑（讀檔程式找不到檔案）

拖不過去時把這幾行給開發者，就看得出是哪一邊的問題。滑鼠移動不記；同一次拖曳的「拖進來」只記一次。
檔案超過 1 MB 改名成 drop.log.1（只留一個舊檔）。記錄失敗不影響拖放。
"""
from __future__ import annotations

import datetime as _dt
import logging
import time
from pathlib import Path
from typing import Any, Optional, Tuple

log = logging.getLogger(__name__)
MAX_BYTES = 1_000_000
_SHORT = {"text/uri-list": "uri-list", "text/plain": "text", "application/x-qel-data": "x-qel-data",
          "application/x-qel-catalog": "x-qel-catalog",
          "application/x-lablogviewer-measurement-drag": "x-lablogviewer-measurement-drag"}
_last_enter: Tuple[Any, float] = (None, 0.0)


def log_path() -> Path:
    from ...paths import lab_path

    return lab_path("logs", "drop.log")


def formats(md) -> str:
    out = []
    for f in md.formats() if md is not None else []:
        s = _SHORT.get(f, f)
        if s.startswith("application/x-qt") or s in out:          # Qt 內部格式、重複的不列
            continue
        out.append(s)
    return "[" + ",".join(out) + "]"


def first_path(md) -> Optional[str]:
    """拖進來的第一個本機檔案路徑（uri-list → x-qel-data → 純文字）。"""
    if md is None:
        return None
    if md.hasUrls():
        for u in md.urls():
            if u.isLocalFile():
                return u.toLocalFile()
            return u.toString()
    from qelcomm import dnd

    for f in (dnd.MIME,):
        if md.hasFormat(f):
            for it in dnd.parse_payload(bytes(md.data(f))):
                if it.get("path"):
                    return str(it["path"])
    if md.hasText():
        t = md.text().strip().splitlines()
        return t[0].strip() if t else None
    return None


def snapshot(md) -> Tuple[str, Optional[str]]:
    """(格式, 第一個路徑)：放下時先取出來（跨程式拖放的資料只在放下那一刻有效）。"""
    try:
        return formats(md), first_path(md)
    except Exception:  # noqa: BLE001
        return "[?]", None


def write(kind: str, window: str, result: str, md=None, snap: Optional[Tuple[str, Optional[str]]] = None,
          extra: str = "") -> None:
    """kind：enter | drop。result：結果或「拒絕：原因」。md 或 snap（snapshot() 的結果）給一個。"""
    global _last_enter
    try:
        key = snap if snap is not None else snapshot(md)
        now = time.monotonic()
        if kind == "enter":
            if _last_enter[0] == key and now - _last_enter[1] < 10:
                return                        # 同一次拖曳經過不同的元件：只記第一次
            _last_enter = (key, now)
        path = key[1]
        exists = "—"
        ext = "—"
        if path and "://" not in path:
            p = Path(path)
            exists = "yes" if p.is_file() else "no"
            name = p.name.lower()
            ext = ".lm.h5" if name.endswith(".lm.h5") else (p.suffix.lower() or "（無）")
        line = (f"{_dt.datetime.now():%Y-%m-%d %H:%M:%S} {kind} {window} formats={key[0]} "
                f"path={path or '—'} exists={exists} ext={ext} → {result}" + (f" {extra}" if extra else ""))
        target = log_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size > MAX_BYTES:
            old = target.with_name(target.name + ".1")
            if old.exists():
                old.unlink()
            target.rename(old)
        with open(target, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:  # noqa: BLE001 —— 記錄失敗不影響拖放
        log.debug("拖放記錄寫入失敗", exc_info=True)
