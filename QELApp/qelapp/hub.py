"""連 Hub 與論文庫的 HTTP（只用標準函式庫）。

不經過系統的 Proxy：實驗室的 192.168.50.x 與 VPN 的 100.x 都要直連（Windows 的 Proxy 設定常會把它們送去外面）。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

from . import __version__

UA = f"QELApp/{__version__}"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class HubError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def request(base: str, method: str, path: str, body: Any = None, token: str = "", timeout: float = 10.0,
            headers: Optional[Dict[str, str]] = None, raw: bool = False) -> Tuple[int, Any, Dict[str, str]]:
    """回傳 (狀態碼, JSON 或 bytes, 標頭)；連不上 → HubError(0, …)。"""
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            content = r.read()
            hd = {k.lower(): v for k, v in r.headers.items()}
            hd["set-cookie"] = "\n".join(r.headers.get_all("Set-Cookie") or [])
            if raw:
                return r.status, content, hd
            return r.status, (json.loads(content.decode("utf-8")) if content else None), hd
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            obj = json.loads(content.decode("utf-8")) if content else None
        except ValueError:
            obj = {"error": content[:200].decode("utf-8", "replace")}
        return e.code, obj, {}
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise HubError(0, str(getattr(e, "reason", e))) from None


def _err(obj: Any, default: str) -> str:
    if isinstance(obj, dict):
        d = obj.get("error") or obj.get("detail")
        if isinstance(d, list):
            d = "; ".join(str(x.get("msg", x)) if isinstance(x, dict) else str(x) for x in d)
        if d:
            return str(d)
    return default


def ping(base: str, timeout: float = 2.0) -> Dict[str, Any]:
    """GET /api/ping → {server, version, …, ms}；不是 Hub 或連不上 → HubError。"""
    t0 = time.perf_counter()
    st, obj, _ = request(base, "GET", "/api/ping", timeout=timeout)
    if st != 200 or not isinstance(obj, dict) or obj.get("server") != "labhub":
        raise HubError(st, "不是 Hub")
    return dict(obj, ms=round((time.perf_counter() - t0) * 1000, 1))


class HubClient:
    """base 由呼叫端給（通道切換後換新的 base）。"""

    def __init__(self, base: str = "", token: str = "") -> None:
        self.base = base
        self.token = token

    def _call(self, method: str, path: str, body: Any = None, timeout: float = 10.0) -> Any:
        if not self.base:
            raise HubError(0, "還沒有連上 Hub")
        st, obj, _ = request(self.base, method, path, body, self.token, timeout)
        if st >= 400:
            raise HubError(st, _err(obj, f"Hub 回應 {st}"))
        return obj

    def login(self, username: str, password: str, code: str = "") -> Dict[str, Any]:
        """→ {token, user, modules, paperlib_url}；要兩步驟驗證碼 → HubError(401, "need_2fa")。"""
        body = {"username": username, "password": password, "client": UA}
        if code:
            body["code"] = code
        st, obj, _ = request(self.base, "POST", "/api/platform/login", body, timeout=20)
        if st >= 400 or not isinstance(obj, dict) or not obj.get("token"):
            raise HubError(st or 401, _err(obj, "登入失敗"))
        self.token = obj["token"]
        return obj

    def me(self) -> Dict[str, Any]:
        return self._call("GET", "/api/platform/me")

    def logout(self) -> None:
        try:
            self._call("POST", "/api/platform/logout", {}, timeout=5)
        except HubError:
            pass

    def measurements(self) -> Dict[str, Any]:
        """各量測電腦目前的量測（手機量測頁用的同一份摘要）。"""
        return self._call("GET", "/api/m", timeout=8)

    def notify_desktop(self, device: str, name: str, create: bool = True, **kw: Any) -> Optional[Dict[str, Any]]:
        """0.3.1：這台桌面版在 Hub 的通知訂閱（Hub 1.0.60 起）；create=False 且沒有 → None。"""
        r = self._call("POST", "/api/notify/desktop", dict(kw, device=device, name=name, create=create))
        return r.get("sub")

    def notify_feed(self, sub: str, after: int) -> Dict[str, Any]:
        q = urllib.parse.urlencode({"sub": sub, "after": after})
        return self._call("GET", f"/api/notify/feed?{q}", timeout=8)

    def notify_set(self, sub: str, **kw: Any) -> Dict[str, Any]:
        return self._call("PUT", f"/api/notify/sub/{sub}", kw).get("sub") or {}

    def app_info(self, app_id: str, version: str) -> Dict[str, Any]:
        q = urllib.parse.urlencode({"app": app_id, "version": version, "wait": 0})
        return self._call("GET", f"/get/watch?{q}", timeout=10)


# ---- 論文庫（直接登入，拿 plsession 放進內嵌網頁）------------------------------------------
PAPERLIB_COOKIE = "plsession"


def paperlib_login(url: str, username: str, password: str, code: str = "") -> str:
    """登入論文庫 → plsession；要兩步驟驗證 → HubError(401, "need_2fa")。"""
    body = {"username": username, "password": password}
    if code:
        body["code"] = code
    st, obj, hd = request(url, "POST", "/api/auth/login", body, timeout=15, headers={"X-PL": "1"})
    if st >= 400:
        raise HubError(st, _err(obj, "論文庫登入失敗"))
    if isinstance(obj, dict) and obj.get("need_2fa"):
        raise HubError(401, "need_2fa")
    m = re.search(rf"{PAPERLIB_COOKIE}=([^;\s]+)", hd.get("set-cookie", ""))
    if not m:
        raise HubError(502, "論文庫沒有回傳登入 session")
    return m.group(1)
