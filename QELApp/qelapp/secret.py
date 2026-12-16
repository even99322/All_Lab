"""登入 token 存在這台電腦：Windows 用 DPAPI 加密（只有同一個 Windows 使用者解得開）；
其他系統存在只有自己讀得到的檔（權限 600）。檔案：<home>/login.json。"""
from __future__ import annotations

import base64
import time
import ctypes
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import home, read_json, write_json

_WIN = sys.platform.startswith("win")


if _WIN:  # pragma: no cover - 只在 Windows 執行
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _blob(data: bytes) -> "_Blob":
        buf = ctypes.create_string_buffer(data, len(data))
        return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    def _protect(data: bytes) -> bytes:
        out = _Blob()
        if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(_blob(data)), "QELApp", None, None, None, 0,
                                                       ctypes.byref(out)):
            raise OSError("CryptProtectData 失敗")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def _unprotect(data: bytes) -> bytes:
        out = _Blob()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(_blob(data)), None, None, None, None, 0,
                                                         ctypes.byref(out)):
            raise OSError("CryptUnprotectData 失敗")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
else:
    def _protect(data: bytes) -> bytes:
        return data

    def _unprotect(data: bytes) -> bytes:
        return data


def seal(text: str) -> str:
    return ("dpapi:" if _WIN else "plain:") + base64.b64encode(_protect(text.encode("utf-8"))).decode("ascii")


def unseal(value: str) -> Optional[str]:
    try:
        kind, b64 = value.split(":", 1)
        raw = base64.b64decode(b64)
        if kind == "dpapi":
            if not _WIN:
                return None
            raw = _unprotect(raw)
        return raw.decode("utf-8")
    except (ValueError, OSError, UnicodeDecodeError):
        return None


class LoginStore:
    """0.3.5：記住多個帳號（像 Google 帳號一樣快速切換）。

    login.json = {current: <帳號>, accounts: {<帳號>: {user: {...}, token: <sealed>, paperlib: {<網址>: <sealed>}, last}}}
    （0.3.4 以前只有一個帳號：{user, token, paperlib} → 讀的時候自動搬進 accounts。）token 一樣加密存在這台電腦。
    """

    MAX = 10

    def __init__(self, path: Path = None) -> None:
        self.path = path or home() / "login.json"

    def _read(self) -> Dict[str, Any]:
        d = read_json(self.path)
        if not isinstance(d, dict):
            return {"current": "", "accounts": {}}
        if "accounts" not in d and d.get("token"):                     # 舊格式
            u = (d.get("user") or {}).get("username") or "?"
            d = {"current": u, "accounts": {u: {"user": d.get("user") or {}, "token": d["token"],
                                                 "paperlib": d.get("paperlib") or {}, "last": 0}}}
        d.setdefault("accounts", {})
        d.setdefault("current", "")
        return d

    def _write(self, d: Dict[str, Any]) -> None:
        if not d["accounts"]:
            self.clear_all()
            return
        write_json(self.path, d, private=True)

    @staticmethod
    def _open(a: Dict[str, Any]) -> Dict[str, Any]:
        tok = unseal(str(a.get("token") or ""))
        if not tok:
            return {}
        pl = {}
        for k, v in (a.get("paperlib") or {}).items():
            s = unseal(str(v))
            if s:
                pl[k] = s
        return {"user": a.get("user") or {}, "token": tok, "paperlib": pl}

    def load(self, username: str = "") -> Dict[str, Any]:
        """目前（或指定）帳號：{user, token, paperlib}；沒有 → {}。"""
        d = self._read()
        a = d["accounts"].get(username or d["current"])
        return self._open(a) if isinstance(a, dict) else {}

    def save(self, user: Dict[str, Any], token: str, paperlib: Dict[str, str]) -> None:
        """登入成功：加進（或更新）帳號清單、變成目前的帳號。"""
        d = self._read()
        name = str(user.get("username") or "?")
        d["accounts"][name] = {"user": {k: user.get(k) for k in ("username", "display_name", "owner")},
                               "token": seal(token), "paperlib": {k: seal(v) for k, v in paperlib.items()},
                               "last": time.time()}
        d["current"] = name
        if len(d["accounts"]) > self.MAX:                                  # 最久沒用的拿掉
            for k in sorted(d["accounts"], key=lambda k: d["accounts"][k].get("last") or 0)[:-self.MAX]:
                d["accounts"].pop(k, None)
        self._write(d)

    def accounts(self) -> List[Dict[str, Any]]:
        """記住的帳號（最近用的在前）：[{username, display_name, owner, current}]。"""
        d = self._read()
        out = [dict((a.get("user") or {}), username=k, current=(k == d["current"]), last=a.get("last") or 0)
               for k, a in d["accounts"].items() if isinstance(a, dict)]
        out.sort(key=lambda x: (not x["current"], -float(x["last"])))
        return out

    def current(self) -> str:
        return str(self._read()["current"] or "")

    def switch(self, username: str) -> Dict[str, Any]:
        d = self._read()
        if username not in d["accounts"]:
            return {}
        d["current"] = username
        d["accounts"][username]["last"] = time.time()
        self._write(d)
        return self.load(username)

    def remove(self, username: str) -> None:
        d = self._read()
        d["accounts"].pop(username, None)
        if d["current"] == username:
            rest = sorted(d["accounts"], key=lambda k: -(d["accounts"][k].get("last") or 0))
            d["current"] = rest[0] if rest else ""
        self._write(d)

    def clear(self) -> None:
        """登出目前的帳號（其他記住的帳號留著）。"""
        cur = self.current()
        if cur:
            self.remove(cur)
        else:
            self.clear_all()

    def clear_all(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass
