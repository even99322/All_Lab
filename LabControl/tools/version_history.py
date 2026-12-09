"""1.0.39：把 repo 裡各程式的修改紀錄整理成一個 JSON（Hub「版本紀錄」頁用；打包 Hub 時放進 labhub/version_history.json）。

來源：
    labcontrol    LabControl/CHANGELOG.md（## 版本 — 日期）＋ docs/releases/v<版本>.md（詳細）
    hub           LabControl/HUB_CHANGELOG.md ＋ docs/releases/hub/v<版本>.md（1.0.35 以前跟 Lab Control 一起發佈）
    netmeter      NetMeter/README.md（### v版本）
    hfss          HFSSTool/README.md（### v版本）
    lablogviewer  LabLogViewer/README.md（## v版本）
只用標準函式庫；``python tools/version_history.py [輸出.json]``。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parents[1]          # 這份 LabControl（tools/ 的上一層）


def _find_repo() -> Path:
    """repo 根目錄：往上找有 LabLogViewer 資料夾的那一層。
    GitHub 上是 <repo>/LabControl/tools；實驗室電腦上多一層版本資料夾（<根>/LabControl/v1.0.35-main/tools）。"""
    for p in HERE.parents:
        if (p / "LabLogViewer").is_dir():
            return p
    return HERE.parent


REPO = _find_repo()
APPS = {
    "labcontrol": "Lab Control（量測）",
    "hub": "Hub（NAS 平台）",
    "netmeter": "QEL 流量監看",
    "hfss": "HFSS 自動化工具（模擬）",
    "lablogviewer": "LabLogViewer（讀檔）",
}
_VER = r"v?(\d+(?:\.\d+){1,3}[A-Za-z]?)"


def _sections(text: str, level: str) -> List[Dict[str, Any]]:
    """依「## 版本 — 日期」或「### v版本」切段；回傳 [{version, date, text}]（照檔案順序）。"""
    out: List[Dict[str, Any]] = []
    head = re.compile(rf"^{level}\s+{_VER}(?:\s*[—–-]+\s*(\d{{4}}-\d{{2}}-\d{{2}}))?[^\n]*$", re.M)
    ms = list(head.finditer(text))
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        body = text[m.end():end]
        body = re.split(r"^#{1,%d}\s" % len(level), body, maxsplit=1, flags=re.M)[0]   # 下一個同級或更高的標題
        body = re.sub(r"\n-{3,}\s*$", "", body.strip()).strip()
        out.append({"version": m.group(1), "date": m.group(2) or "", "text": body})
    return out


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def _detail(p: Path) -> str:
    t = _read(p)
    return re.sub(r"\A#[^\n]*\n+", "", t).strip()          # 拿掉第一行標題（頁面上已經有版本號）


def _strip_links(t: str) -> str:
    """CHANGELOG 的「詳見 [docs/…](docs/…)」在 Hub 上點不到 → 拿掉。"""
    return re.sub(r"\s*詳見\s*\[[^\]]*\]\([^)]*\)。?", "", t).strip()


def _vkey(name: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", name))


def _app_file(r: Path, app: str, name: str, level: str) -> Path:
    """<repo>/<app>/<name>；裡面沒有版本段落時（實驗室電腦上那份只是總說明），改找下一層的版本資料夾：
    main 優先，其次版本號最新的（例如 NetMeter/v1.0.12/README.md）。"""
    flat = r / app / name
    if _sections(_read(flat), level):
        return flat
    subs = sorted((d for d in (r / app).glob("*") if d.is_dir() and (d / name).is_file()),
                  key=lambda d: (d.name == "main", _vkey(d.name)), reverse=True)
    for d in subs:
        if _sections(_read(d / name), level):
            return d / name
    return flat


def build(repo: Optional[Path] = None) -> Dict[str, Any]:
    r = Path(repo or REPO)
    lc = r / "LabControl"
    if repo is None and not (lc / "CHANGELOG.md").is_file() and (HERE / "CHANGELOG.md").is_file():
        lc = HERE                                    # 實驗室電腦的資料夾結構：用這份 LabControl 自己的紀錄
    apps: Dict[str, Dict[str, Any]] = {k: {"name": v, "entries": []} for k, v in APPS.items()}
    for e in _sections(_read(lc / "CHANGELOG.md"), "##"):
        e["text"] = _strip_links(e["text"])
        e["detail"] = _detail(lc / "docs" / "releases" / f"v{e['version']}.md")
        apps["labcontrol"]["entries"].append(e)
    for e in _sections(_read(lc / "HUB_CHANGELOG.md"), "##"):
        e["text"] = _strip_links(e["text"])
        e["detail"] = _detail(lc / "docs" / "releases" / "hub" / f"v{e['version']}.md")
        apps["hub"]["entries"].append(e)
    apps["hub"]["note"] = "1.0.35 以前 Hub 跟 Lab Control 同一個版本號一起發佈，內容見 Lab Control 的紀錄。"
    for key, app, level in (("netmeter", "NetMeter", "###"),
                            ("hfss", "HFSSTool", "###"),
                            ("lablogviewer", "LabLogViewer", "##")):
        apps[key]["entries"] = _sections(_read(_app_file(r, app, "README.md", level)), level)
    for a in apps.values():                                      # 同一版只留第一段
        seen = set()
        a["entries"] = [e for e in a["entries"] if not (e["version"] in seen or seen.add(e["version"]))]
    return {"apps": apps}


def main(argv: List[str]) -> int:
    data = build()
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(argv) > 1:
        Path(argv[1]).write_text(text, encoding="utf-8")
        n = {k: len(v["entries"]) for k, v in data["apps"].items()}
        print(f"{argv[1]}：{n}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
