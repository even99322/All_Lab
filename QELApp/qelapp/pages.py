"""左側選單：分組，跟 Hub 網頁的導覽列同一批頁面（Hub 頁面本身的導覽列在程式裡隱藏）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

PAPERLIB = "@paperlib"           # 不是 Hub 的路徑：開論文庫


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    path: str
    need: str = ""               # "" = 每個人；"owner" = 只有站長


GROUPS: List[tuple] = [
    ("量測", [Section("live", "量測查看", "/live"),
              Section("magnet", "電磁鐵", "/magnet"),
              Section("setup", "量測設置", "/setup")]),
    ("數據與論文", [Section("data", "數據查看", "/data"),
                   Section("notebook", "實驗記錄", "/notebook"),
                   Section("papers", "論文庫", PAPERLIB),
                   Section("gptexport", "論文匯出", "/gptexport")]),
    ("網路與授權", [Section("network", "網路用量", "/network"),
                   Section("licenses", "HFSS 授權", "/licenses"),
                   Section("printer", "3D 列印", "/printer")]),          # 0.3.8：328 的 P200
    ("平台", [Section("notify", "通知", "/notify"),          # 0.3.1：量測 / 模擬結束通知（桌面版用系統通知顯示）
              Section("website", "網站", "/website"),        # 0.3.9：實驗室網站的狀態、訪問量、到期日、流量
              Section("home", "模塊下載", "/portal#/"),
              Section("versions", "版本紀錄", "/versions"),
              Section("publish", "發佈程式", "/publish"),
              Section("console", "控制台", "/portal#/console", "owner"),
              Section("admin", "帳號與權限", "/portal#/admin", "owner")]),
]


def visible(user: Dict[str, Any]) -> List[tuple]:
    owner = bool((user or {}).get("owner"))
    out = []
    for g, items in GROUPS:
        keep = [s for s in items if s.need != "owner" or owner]
        if keep:
            out.append((g, keep))
    return out


def by_key(key: str) -> Section:
    for _, items in GROUPS:
        for s in items:
            if s.key == key:
                return s
    raise KeyError(key)


def section_for_path(path: str, fragment: str = "") -> str:
    """Hub 的網址 → 選單項目（頁面裡點連結換頁時，左邊跟著選）。"""
    p = (path or "/").rstrip("/") or "/"
    if p in ("/", "/portal"):
        f = fragment or ""
        if f.startswith("/console"):
            return "console"
        if f.startswith("/admin"):
            return "admin"
        return "home"
    if p in ("/m", "/live"):
        return "live"
    if p.startswith("/m/data") or p == "/data":
        return "data"
    for _, items in GROUPS:
        for s in items:
            if s.path != PAPERLIB and s.path.split("#")[0].rstrip("/") == p:
                return s.key
    return ""
