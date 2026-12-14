"""登入 token 存在這台電腦：Windows 用 DPAPI 加密（只有同一個 Windows 使用者解得開）；
其他系統存在只有自己讀得到的檔（權限 600）。檔案：<home>/login.json。"""
from __future__ import annotations

import base64
import ctypes
import sys
from pathlib import Path
from typing import Any, Dict, Optional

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
    """{user: {...}, token: <sealed>, paperlib: {<網址>: <sealed plsession>}}"""

    def __init__(self, path: Path = None) -> None:
        self.path = path or home() / "login.json"

    def load(self) -> Dict[str, Any]:
        d = read_json(self.path)
        if not isinstance(d, dict) or not d.get("token"):
            return {}
        tok = unseal(str(d["token"]))
        if not tok:
            return {}
        pl = {}
        for k, v in (d.get("paperlib") or {}).items():
            s = unseal(str(v))
            if s:
                pl[k] = s
        return {"user": d.get("user") or {}, "token": tok, "paperlib": pl}

    def save(self, user: Dict[str, Any], token: str, paperlib: Dict[str, str]) -> None:
        write_json(self.path, {"user": {k: user.get(k) for k in ("username", "display_name", "owner")},
                               "token": seal(token), "paperlib": {k: seal(v) for k, v in paperlib.items()}},
                   private=True)

    def clear(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass
