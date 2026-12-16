"""設定與資料夾。

設定檔 settings.json 放在：
  Windows  %APPDATA%\\QELApp
  macOS    ~/Library/Application Support/QELApp
  其他     ~/.config/qelapp
（環境變數 QELAPP_HOME 可以指定，測試用。）
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

#: 預設的兩條通道（順序 = 自動模式的優先順序：實驗室內網優先，連不到才走 VPN）。
#: 0.2.0：328 經校內路由也連得到 330 的 NAS，所以內網通道改名「實驗室內網」（舊設定的「330 內網」自動改名）。
DEFAULT_CHANNELS: List[Dict[str, str]] = [
    {"key": "lan", "name": "實驗室內網", "url": "http://192.168.50.2:8765"},
    {"key": "vpn", "name": "VPN", "url": "http://100.114.33.20:8765"},
]

OLD_NAMES = {"330 內網": "實驗室內網"}

DEFAULTS: Dict[str, Any] = {
    "channels": DEFAULT_CHANNELS,
    "prefer": "auto",             # auto = 自動選；或通道 key（固定只用那一條）
    "last_channel": "",
    "username": "",
    "remember": True,             # 記住登入（token 加密存在這台電腦）
    "notify_measure": True,       # 量測結束跳通知
    "close_to_tray": True,        # 關視窗 = 縮到系統匣
    "software_render": False,     # 舊電腦網頁黑畫面時打開（關掉 GPU 加速）
    "last_section": "home",
    "device_id": "",              # 0.3.1：這台桌面版的代號（Hub「通知」用；第一次啟動自動產生）
}


def home() -> Path:
    env = os.environ.get("QELAPP_HOME")
    if env:
        p = Path(env)
    elif sys.platform.startswith("win"):
        p = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "QELApp"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "QELApp"
    else:
        p = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "qelapp"
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_json(path: Path, data: Any, private: bool = False) -> None:
    """先寫暫存再換上（斷電不會留下半個檔）；private = 只有自己讀得到（非 Windows）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        if private and not sys.platform.startswith("win"):
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Settings:
    def __init__(self, path: Path = None) -> None:
        self.path = path or home() / "settings.json"
        d = read_json(self.path)
        self.data: Dict[str, Any] = dict(DEFAULTS)
        if isinstance(d, dict):
            self.data.update({k: v for k, v in d.items() if k in DEFAULTS})
        env = os.environ.get("QELAPP_HUBS")                  # 測試 / 臨時：逗號分開的 Hub 位址
        if env:
            urls = [u.strip().rstrip("/") for u in env.split(",") if u.strip()]
            self.data["channels"] = [{"key": f"c{i}", "name": n, "url": u}
                                     for i, (u, n) in enumerate(zip(urls, ["實驗室內網", "VPN", "通道 3", "通道 4"]))]
        self.data["channels"] = self._clean(self.data.get("channels"))
        if not str(self.data.get("device_id") or ""):
            import uuid

            self.data["device_id"] = "qa-" + uuid.uuid4().hex[:20]
            try:
                self.save()
            except OSError:
                pass

    @staticmethod
    def _clean(chs: Any) -> List[Dict[str, str]]:
        out = []
        for c in chs if isinstance(chs, list) else []:
            if isinstance(c, dict) and c.get("url") and c.get("key"):
                url = str(c["url"]).strip().rstrip("/")
                if "://" not in url:
                    url = "http://" + url
                name = str(c.get("name") or c["key"])
                if name in OLD_NAMES:
                    name = OLD_NAMES[name]
                out.append({"key": str(c["key"]), "name": name, "url": url})
        return out or [dict(c) for c in DEFAULT_CHANNELS]

    def __getitem__(self, k: str) -> Any:
        return self.data.get(k, DEFAULTS.get(k))

    def __setitem__(self, k: str, v: Any) -> None:
        self.data[k] = v

    def save(self) -> None:
        write_json(self.path, self.data)
