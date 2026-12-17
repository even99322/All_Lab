"""從 Hub 更新（照 Hub「程式公開更新規範」：/get/watch?app=qelapp&version=…&wait=0）。

Windows：下載安裝檔 → 比對 sha256 → 結束自己 → 安裝檔 /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RELAUNCH=1
（裝完自己重開，見 packaging/installer.iss）。macOS：打開 Hub 下載頁（.dmg 拖到「應用程式」）。
"""
from __future__ import annotations

import hashlib
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from . import APP_ID, __version__
from .hub import HubClient, HubError


def vkey(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "0"))[:4]) or (0,)


def newer(a: str, b: str) -> bool:
    """a 比 b 新？"""
    return vkey(a) > vkey(b)


def platform_key() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def pick_download(app: Dict[str, Any], plat: str, arch: str = "") -> Optional[Dict[str, Any]]:
    """從 /get 的 app 資料裡挑這台電腦用的安裝檔。"""
    arch = arch or platform.machine().lower()
    arch = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(arch, arch)
    best = None
    for d in app.get("downloads") or []:
        if d.get("platform") != plat:
            continue
        a = (d.get("arch") or "").lower()
        if plat == "macos" and a not in ("", arch, "universal"):
            continue
        if plat == "windows" and not str(d.get("name", "")).lower().endswith(".exe"):
            continue
        if best is None or vkey(d.get("version", "")) > vkey(best.get("version", "")) or \
                (plat == "macos" and a == arch):
            best = d
    return best


def check(client: HubClient, version: str = __version__, plat: str = "") -> Optional[Dict[str, Any]]:
    """有比 version 新、而且有這個平台安裝檔的版本 → {version, notes, file}；沒有 → None。"""
    return check_detail(client, version, plat)[0]


PLAT_TEXT = {"windows": "Windows", "macos": "macOS"}


def check_detail(client: HubClient, version: str = __version__,
                 plat: str = "") -> Tuple[Optional[Dict[str, Any]], str]:
    """0.3.7：手動「檢查更新」——(新版資訊, "") 或 (None, 為什麼沒有新版)。"""
    try:
        r = client.app_info(APP_ID, version)
    except HubError as e:
        return None, f"連不到 Hub：{e}"
    app = (r or {}).get("app") or {}
    v = str(app.get("installer_version") or app.get("version") or "")
    if not v:
        return None, "Hub 上還沒有桌面版的安裝檔（站長要先在「發佈程式」放上去，或從 GitHub 取得新版）"
    if not newer(v, version):
        return None, f"已經是最新版（這台 {version}，Hub 上是 {v}）"
    plat = plat or platform_key()
    f = pick_download(app, plat)
    if not f:
        return None, f"Hub 上有新版 {v}，但還沒有 {PLAT_TEXT.get(plat, plat or '這個系統')} 的安裝檔，晚一點再試"
    return {"version": v, "notes": str(app.get("notes") or ""), "file": f}, ""


def download(base: str, f: Dict[str, Any], dest: Optional[Path] = None,
             progress: Callable[[int, int], None] = None) -> Path:
    """下載安裝檔到暫存資料夾、比對 sha256；不符就刪掉丟 HubError。"""
    import urllib.request

    from .hub import _OPENER, UA

    dest = Path(dest or tempfile.mkdtemp(prefix="qelapp-update-"))
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / os.path.basename(str(f["name"]))
    req = urllib.request.Request(base.rstrip("/") + str(f["url"]), headers={"User-Agent": UA})
    h = hashlib.sha256()
    total = int(f.get("size") or 0)
    got = 0
    try:
        with _OPENER.open(req, timeout=30) as r, open(out, "wb") as w:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                w.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
    except OSError as e:
        raise HubError(0, f"下載失敗：{e}") from None
    if f.get("sha256") and h.hexdigest() != str(f["sha256"]).lower():
        out.unlink(missing_ok=True)
        raise HubError(0, "下載的檔案不完整（sha256 不符），請再試一次")
    return out


def run_installer(path: Path) -> None:
    """Windows：開始安裝（呼叫端接著結束自己）。
    0.2.2：/SILENT（看得到安裝進度，不會以為沒反應又去點程式）；安裝程式會等這個程式真的結束才換檔案（見 installer.iss）。"""
    flags = 0x00000008 | 0x00000200 if sys.platform.startswith("win") else 0     # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/SP-",
                      "/RELAUNCH=1"], close_fds=True, creationflags=flags)
