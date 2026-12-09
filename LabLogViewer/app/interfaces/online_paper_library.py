"""External default-browser launcher; no embedded browser.

v1.1.0: the paper library has two addresses, one on the lab network (internal) and one reachable
over the VPN (external). Before opening, both are tried at the same time with a plain TCP connect
(no HTTP request, nothing sent); the internal one wins when both answer.
"""

from __future__ import annotations

import socket
import threading
import urllib.parse
from collections.abc import Callable

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


INTERNAL_URL = "http://192.168.50.2:8080/"     # lab network (內部網域)
EXTERNAL_URL = "http://100.114.33.20:8080/"    # VPN (外部網域)
CANDIDATES = (INTERNAL_URL, EXTERNAL_URL)       # preference order
PROBE_TIMEOUT = 1.5                             # seconds per address, both tried in parallel


def _tcp_probe(url: str, timeout: float) -> bool:
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def find_url(probe: Callable[[str, float], bool] | None = None,
             timeout: float = PROBE_TIMEOUT) -> str | None:
    """The address to open, or None when neither answers. Blocks at most about ``timeout`` seconds."""
    probe = _tcp_probe if probe is None else probe
    results: dict[str, bool] = {}

    def run(url: str) -> None:
        try:
            results[url] = bool(probe(url, timeout))
        except Exception:
            results[url] = False

    workers = [threading.Thread(target=run, args=(url,), daemon=True) for url in CANDIDATES]
    for worker in workers:
        worker.start()
    # Joined in preference order: as soon as the internal address answers it is used, without
    # waiting for the external probe; both run at once, so the total wait stays about ``timeout``.
    for url, worker in zip(CANDIDATES, workers):
        worker.join(timeout + 0.5)
        if results.get(url):
            return url
    return None


def open_url(url: str, url_opener: Callable[[QUrl], bool] | None = None) -> bool:
    """Ask the OS to open ``url`` in the default browser; opener injection supports safe tests."""
    opener = QDesktopServices.openUrl if url_opener is None else url_opener
    return bool(opener(QUrl(url)))
