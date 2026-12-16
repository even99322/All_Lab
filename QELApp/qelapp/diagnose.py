"""連線診斷（0.2.3）：QELApp.exe --diagnose [--out 檔]

一條一條試每個通道：TCP 連得上嗎、/api/ping 回什麼、系統的 Proxy 設定，寫成文字（給站長看哪裡卡住）。
"""
from __future__ import annotations

import os
import socket
import sys
import time
import urllib.parse
import urllib.request

from . import __version__


def report() -> str:
    from .config import Settings, home
    from .hub import ping

    s = Settings()
    lines = [f"QELApp {__version__} 連線診斷 {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Python {sys.version.split()[0]}　{sys.platform}　設定 {home()}",
             f"通道偏好：{s['prefer']}　上次：{s['last_channel'] or '—'}"]
    try:
        px = {k: v for k, v in urllib.request.getproxies().items() if k in ("http", "https", "no")}
    except Exception as e:  # noqa: BLE001
        px = {"error": str(e)}
    lines.append(f"系統 Proxy（QELApp 不使用）：{px or '沒有'}")
    for c in s["channels"]:
        u = urllib.parse.urlsplit(c["url"])
        host, port = u.hostname or "", u.port or 80
        lines.append(f"\n[{c['name']}] {c['url']}")
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=5) as so:
                lines.append(f"  TCP：連得上（{(time.perf_counter() - t0) * 1000:.0f} ms，本機 {so.getsockname()[0]}）")
        except OSError as e:
            lines.append(f"  TCP：連不上 {type(e).__name__}: {e}")
        try:
            r = ping(c["url"], timeout=5)
            lines.append(f"  /api/ping：✓ Hub {r.get('version')}（{r.get('ms')} ms）")
        except Exception as e:  # noqa: BLE001
            lines.append(f"  /api/ping：✗ {type(e).__name__}: {e}")
    return "\n".join(lines) + "\n"


def run(out: str = "") -> int:
    text = report()
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    try:
        sys.stdout.write(text)
    except (UnicodeEncodeError, AttributeError, OSError):
        pass
    return 0
