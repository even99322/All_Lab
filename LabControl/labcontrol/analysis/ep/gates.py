"""品質閘門（報告第 06 節：DATA-01..05）。失敗時保留原 frame 與原因，禁止綠燈。"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np

from .config import EPConfig
from .frame import MeasurementFrame

FATAL = {"INVALID_INPUT", "NO_IQ", "FREQ_UNIT_SUSPECT", "FREQ_DUPLICATE", "BG_OOB"}


def float16_exact(x: np.ndarray) -> bool:
    """實虛部是否全都是 float16 可表示值（= 已經被 float16 捨入過；DATA-04、B-05）。"""
    v = np.concatenate([np.real(x).ravel(), np.imag(x).ravel()])
    v = v[np.isfinite(v)]
    if v.size == 0:
        return False
    with np.errstate(over="ignore"):
        r = v.astype(np.float16).astype(np.float64)
    return bool(np.all(r == v))


def float32_exact(x: np.ndarray) -> bool:
    v = np.concatenate([np.real(x).ravel(), np.imag(x).ravel()])
    v = v[np.isfinite(v)]
    return bool(v.size and np.all(v.astype(np.float32).astype(np.float64) == v))


def check(frame: MeasurementFrame, cfg: EPConfig) -> Tuple[List[str], Dict[str, Any], np.ndarray, np.ndarray]:
    """回傳 (旗標, 資訊, 頻率複本, 資料複本)；有 FATAL 旗標時不要擬合。

    頻率不是遞增時：在複本上同步排序（記錄 permutation），原始 frame 不動（DATA-02）。
    """
    flags: List[str] = []
    info: Dict[str, Any] = {}
    f = np.array(frame.frequency_Hz, dtype=np.float64)
    S = np.array(frame.S_raw)
    # DATA-01
    if f.ndim != 1 or S.ndim != 1 or f.shape != S.shape:
        return ["INVALID_INPUT"], {"reason": f"長度不一致：frequency {f.shape}、S {S.shape}"}, f, S
    if not np.iscomplexobj(S):
        return ["NO_IQ"], {"reason": "沒有複數 I/Q：不從 dB 猜相位"}, f, S
    if f.size < cfg.min_points:
        return ["INVALID_INPUT"], {"reason": f"點數 {f.size} < {cfg.min_points}"}, f, S
    bad = ~(np.isfinite(f) & np.isfinite(S.real) & np.isfinite(S.imag))
    if np.any(bad):
        info["nonfinite_points"] = int(np.sum(bad))
        return ["INVALID_INPUT"], dict(info, reason=f"{int(np.sum(bad))} 個非有限值"), f, S
    # 單位（D-02）：VNA 頻率應是 Hz
    if float(np.max(np.abs(f))) < cfg.min_plausible_Hz:
        return ["FREQ_UNIT_SUSPECT"], {"reason": f"頻率最大 {np.max(f):g}，看起來不是 Hz"}, f, S
    # DATA-02
    d = np.diff(f)
    if np.any(d == 0):
        return ["FREQ_DUPLICATE"], {"reason": f"{int(np.sum(d == 0))} 個重複頻點"}, f, S
    if np.any(d < 0):
        perm = np.argsort(f, kind="stable")
        f, S = f[perm], S[perm]
        flags.append("FREQ_SORTED")
        info["permutation"] = "descending" if np.all(d < 0) else "argsort"
    # DATA-03 / DATA-05
    if not frame.complete:
        flags.append("INCOMPLETE")
    if frame.motion_state == "moving":
        flags.append("MOVING")
    # DATA-04 精度
    src = frame.source_dtype.lower()
    if "float16" in src or "complex32" in src or float16_exact(S):
        flags.append("PRECISION_FLOAT16")
    elif "float32" in src or "complex64" in src:
        flags.append("PRECISION_FLOAT32")
    a = np.abs(S)
    top = float(np.max(a))
    if top > 0 and int(np.sum(a >= top * (1 - 1e-12))) >= max(3, f.size // 50):
        flags.append("CLIPPED")
    info["n_points"] = int(f.size)
    info["span_Hz"] = [float(f[0]), float(f[-1])]
    return flags, info, f, S
