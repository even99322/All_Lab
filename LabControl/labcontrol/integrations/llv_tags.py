"""讀檔程式（LabLogViewer）的標籤清單——只讀，不改讀檔程式的任何檔案。

讀這台電腦上讀檔程式資料夾裡的 ``state/tags.json``（``available_tags`` + ``tag_categories``）。
資料夾位置照讀檔程式的規則找（不呼叫讀檔程式本身：它第一次找資料夾時會建立 / 搬移資料夾）：

1. 指標檔 ``data_location.json`` 的 ``path``
   （Windows：%APPDATA%\\LabLogViewer；macOS：~/Library/Application Support/LabLogViewer；其他：~/.config/LabLogViewer）
2. 預設位置 ``~/LabLogViewerData``、``~/Documents/LabLogViewerData``
3. 舊版位置 ``~/.lablogviewer/tags.json``
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

#: 讀檔程式的分類（順序 = 顯示順序）；Project、Level 一筆數據只能選一個
CATEGORIES = ("Project", "Level", "Board Design", "Data Analysis", "Other")
SINGLE = frozenset({"Project", "Level"})
_DEFAULT = {
    "Project": ("LRCPAEP", "BIC", "CM", "RSMEP"),
    "Level": ("LA", "LR"),
    "Board Design": ("Mirror",),
    "Data Analysis": ("Flux", "BG", "De-background"),
    "Other": ("Good Data", "Best Data", "Debug", "singleYIG", "doubleYIG"),
}
DATA_FOLDER = "LabLogViewerData"


@dataclass
class ViewerTags:
    path: Optional[Path] = None
    by_category: Dict[str, List[str]] = field(default_factory=dict)
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.path is not None and not self.error

    def all(self) -> List[str]:
        return [t for c in CATEGORIES for t in self.by_category.get(c, [])]

    def category_of(self, tag: str) -> Optional[str]:
        return next((c for c in CATEGORIES if tag in self.by_category.get(c, [])), None)


def _pointer() -> Path:
    home = Path.home()
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    return base / "LabLogViewer" / "data_location.json"


def candidates() -> List[Path]:
    """可能的 tags.json 位置（依序）。"""
    out: List[Path] = []
    try:
        p = json.loads(_pointer().read_text(encoding="utf-8-sig"))
        if isinstance(p, dict) and p.get("path"):
            out.append(Path(p["path"]) / "state" / "tags.json")
    except (OSError, ValueError):
        pass
    home = Path.home()
    out += [home / DATA_FOLDER / "state" / "tags.json", home / "Documents" / DATA_FOLDER / "state" / "tags.json",
            home / ".lablogviewer" / "tags.json"]
    return list(dict.fromkeys(out))


def find_tags_file() -> Optional[Path]:
    env = os.environ.get("LABCONTROL_LLV_TAGS")            # 測試 / 特殊安裝用
    if env:
        return Path(env) if Path(env).is_file() else None
    return next((p for p in candidates() if p.is_file()), None)


def load(path: Optional[Path] = None) -> ViewerTags:
    """讀標籤清單；找不到或讀不出來 → ok = False，error 說明原因（不丟例外）。"""
    path = path or find_tags_file()
    if path is None:
        return ViewerTags(error="這台電腦找不到讀檔程式的標籤清單")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("格式不對")
    except (OSError, ValueError) as e:
        return ViewerTags(path=Path(path), error=f"讀不出讀檔程式的標籤清單（{e}）")
    schema = raw.get("schema_version", 1)
    names = [str(x).strip() for x in raw.get("available_tags") or [] if str(x).strip()]
    if not isinstance(schema, int) or schema < 2:            # 很舊的版本：預設標籤也算
        names = [t for c in CATEGORIES for t in _DEFAULT[c]] + names
    cats = raw.get("tag_categories") if isinstance(raw.get("tag_categories"), dict) else {}
    out: Dict[str, List[str]] = {c: [] for c in CATEGORIES}
    for n in dict.fromkeys(names):
        c = cats.get(n)
        if c not in CATEGORIES:
            c = next((k for k, v in _DEFAULT.items() if n in v), "Other")
        out[c].append(n)
    return ViewerTags(path=Path(path), by_category=out)
