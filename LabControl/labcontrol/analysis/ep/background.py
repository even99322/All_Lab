"""背景（報告第 04、06 節：BG-01..03、CAL-06）。

背景採複數相除：S_norm = S_raw / BG。注意：相除不能移除加性洩漏 L（S_meas = G·r + L），
所以 calibration / leakage 未知時，零點只能當「讀出零點」，不能宣告裝置絕對吸收（CALIBRATION_UNKNOWN）。
"""
from __future__ import annotations

import dataclasses
import hashlib
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclasses.dataclass(frozen=True)
class Background:
    frequency_Hz: np.ndarray
    S_bg: np.ndarray
    source: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        f = np.array(self.frequency_Hz, dtype=np.float64, copy=True)
        s = np.array(self.S_bg, copy=True)
        if not np.iscomplexobj(s):
            raise ValueError("背景要是複數（raw/BG 不可只留 dB）")
        s = s.astype(np.complex128)
        if f.shape != s.shape:
            raise ValueError("背景頻率與資料長度不同")
        order = np.argsort(f, kind="stable")
        f, s = f[order], s[order]
        f.setflags(write=False)
        s.setflags(write=False)
        object.__setattr__(self, "frequency_Hz", f)
        object.__setattr__(self, "S_bg", s)

    @property
    def background_id(self) -> str:
        h = hashlib.sha256()
        for a in (self.frequency_Hz, self.S_bg):
            h.update(np.ascontiguousarray(a).tobytes())
        return "bg-" + h.hexdigest()[:16]


def _same_grid(f: np.ndarray, g: np.ndarray) -> bool:
    return f.shape == g.shape and bool(np.allclose(f, g, rtol=0, atol=1e-9 * max(1.0, float(np.max(np.abs(f))))))


def interpolate(bg: Background, f: np.ndarray, method: str = "cartesian") -> np.ndarray:
    """重疊頻帶內插值（呼叫前已確認不外推）。method：cartesian（實虛部）或 polar（振幅＋連續相位）。"""
    fb, sb = bg.frequency_Hz, bg.S_bg
    if method == "cartesian":
        return np.interp(f, fb, sb.real) + 1j * np.interp(f, fb, sb.imag)
    if method == "polar":
        mag = np.interp(f, fb, np.abs(sb))
        ph = np.interp(f, fb, np.unwrap(np.angle(sb)))
        return mag * np.exp(1j * ph)
    raise ValueError(method)


def apply(f: np.ndarray, S: np.ndarray, bg: Optional[Background], bg_min_rel: float = 1e-3,
          method: str = "cartesian") -> Tuple[Optional[np.ndarray], np.ndarray, List[str], Dict[str, Any]]:
    """回傳 (S_norm 或 None, 可用頻點遮罩, 旗標, 資訊)。

    - 同格點：逐點相除（BG-01 優先）
    - 不同格點：只在背景頻帶內插值；資料超出背景頻帶 → BG_OOB（整個失敗，不外推）
    - 背景振幅 < 中位數 × bg_min_rel → 那些頻點不可校準（BG-02），不補 epsilon
    """
    flags: List[str] = []
    info: Dict[str, Any] = {"method": None}
    if bg is None:
        return np.array(S, dtype=np.complex128), np.ones(f.shape, bool), ["NO_BACKGROUND"], info
    if _same_grid(f, bg.frequency_Hz):
        B = np.array(bg.S_bg)
        info["method"] = "same_grid"
    else:
        lo, hi = float(bg.frequency_Hz[0]), float(bg.frequency_Hz[-1])
        # 1.0.38：端點容許背景頻點間隔的 1%（同一個範圍、點數不同時，端點常差 1e-6 Hz 等級的浮點誤差，
        # 以前整條就判 BG_OOB 擬合不了）；容許範圍內用端點值（np.interp 的行為），不算外推
        tol = 0.01 * float(np.median(np.diff(bg.frequency_Hz))) if bg.frequency_Hz.size > 1 else 0.0
        if float(np.min(f)) < lo - tol or float(np.max(f)) > hi + tol:
            info["bg_range_Hz"] = [lo, hi]
            return None, np.zeros(f.shape, bool), ["BG_OOB"], info
        B = interpolate(bg, f, method)
        flags.append("BG_INTERPOLATED")
        info["method"] = method
    if not np.all(np.isfinite(B)):
        return None, np.zeros(f.shape, bool), ["BG_OOB"], info
    amp = np.abs(B)
    floor = float(np.median(amp)) * bg_min_rel
    ok = amp > floor
    if not np.all(ok):
        flags.append("BG_NEAR_ZERO")
        info["bg_unusable_points"] = int(np.sum(~ok))
    out = np.full(S.shape, np.nan + 0j, dtype=np.complex128)
    out[ok] = np.asarray(S, dtype=np.complex128)[ok] / B[ok]
    info["usable_points"] = int(np.sum(ok))
    return out, ok, flags, info
