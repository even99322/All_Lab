"""指標（報告第 08 節）：不要只追求最低 dB。

    u = a1/a2, v = a0/a2;  zc_x = −u/2;  Dz_x = u² − 4v
    Δz = s·|√Dz_x|;  zc = f_ref + s·zc_x;  Dz(Hz²) = s²·Dz_x

誤差：快速擬合只有 optimizer 的條件式誤差（UNCERTAINTY_OPTIMIZER_ONLY）；Δz 的上界由複數判別式的允許區域
推出（不是看非負 Δz 的對稱標準差有沒有碰到零）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .fit import ModelFit, unpack


def _num_ratio(mf: ModelFit, p: np.ndarray) -> Tuple[complex, complex]:
    _, num, _ = unpack(mf.model, p)
    if num.size == 3 and num[0] != 0:
        return complex(num[1] / num[0]), complex(num[2] / num[0])
    return complex("nan"), complex("nan")


def zero_quantities(mf: ModelFit, p: Optional[np.ndarray] = None) -> Dict[str, complex]:
    u, v = _num_ratio(mf, mf.params if p is None else p)
    return {"zc_x": -u / 2, "Dz_x": u * u - 4 * v}


def _grad(fn, p: np.ndarray, h: float = 1e-7) -> np.ndarray:
    g = np.zeros((len(np.atleast_1d(fn(p))), p.size))
    for k in range(p.size):
        dp = np.zeros_like(p)
        dp[k] = h * max(1.0, abs(p[k]))
        g[:, k] = (np.atleast_1d(fn(p + dp)) - np.atleast_1d(fn(p - dp))) / (2 * dp[k])
    return g


def model_metrics(mf: ModelFit, f_ref: float, s: float) -> Dict[str, Any]:
    """零點、poles、判別式、近抵消…（Hz、Hz²）。"""
    z = mf.zeros_x
    p = mf.poles_x
    zH = f_ref + s * z
    pH = f_ref + s * p
    out: Dict[str, Any] = {"zeros_Hz": zH.tolist(), "poles_Hz": pH.tolist()}
    q = zero_quantities(mf)
    if np.isfinite(q["zc_x"]):
        zc = f_ref + s * q["zc_x"]
        Dz = s * s * q["Dz_x"]
        out.update(zero_centroid_Hz=complex(zc), zero_discriminant_Hz2=complex(Dz),
                   zero_gap_Hz=float(s * abs(np.sqrt(q["Dz_x"]))), centroid_imag_Hz=float(np.imag(zc)))
    if p.size == 2:
        dp = (p[0] - p[1]) ** 2 * s * s
        out.update(pole_gap_Hz=float(abs(pH[0] - pH[1])), pole_discriminant_Hz2=complex(dp),
                   pole_centroid_Hz=complex(np.mean(pH)))
    # 近抵消：每個零點離最近 pole 的距離，相對那個 pole 的線寬 |Im p|
    zp = []
    for zi in zH:
        if pH.size:
            j = int(np.argmin(np.abs(zi - pH)))
            d = float(abs(zi - pH[j]))
            lw = float(abs(np.imag(pH[j])))
            zp.append({"zero_Hz": complex(zi), "pole_Hz": complex(pH[j]), "distance_Hz": d,
                       "ratio_to_linewidth": d / lw if lw > 0 else float("inf")})
    out["zero_pole"] = zp
    out["zero_pole_distance_Hz"] = min((e["distance_Hz"] for e in zp), default=None)
    # 條件式誤差（optimizer only）：Δz 上界由判別式允許區域推出
    if mf.cov is not None and np.isfinite(q["Dz_x"]):
        P = mf.params

        def fn(pp):
            qq = zero_quantities(mf, pp)
            return np.array([qq["Dz_x"].real, qq["Dz_x"].imag, qq["zc_x"].real, qq["zc_x"].imag])

        try:
            G = _grad(fn, P)
            C = G @ mf.cov @ G.T
            sd = np.sqrt(np.clip(np.diag(C), 0, None))
            d_abs = abs(q["Dz_x"])
            d_up = d_abs + 2 * float(np.hypot(sd[0], sd[1]))
            d_lo = max(0.0, d_abs - 2 * float(np.hypot(sd[0], sd[1])))
            out["uncertainty"] = {
                "kind": "optimizer_only",
                "zero_gap_upper_Hz": float(s * np.sqrt(d_up)),
                "zero_gap_lower_Hz": float(s * np.sqrt(d_lo)),
                "centroid_real_sd_Hz": float(s * sd[2]),
                "centroid_imag_sd_Hz": float(s * sd[3]),
                "discriminant_sd_Hz2": float(s * s * np.hypot(sd[0], sd[1])),
            }
        except Exception:  # noqa: BLE001
            pass
    return out


def local_slope(f: np.ndarray, S: np.ndarray, fc: float, windows_Hz: Sequence[float]) -> List[Dict[str, Any]]:
    """候選頻率 fc 附近，用複數二次式 S ≈ c0 + c1·d + c2·d² 估一階項（多個窗口）。

    simple_fraction = |c1|w / (|c1|w + |c2|w²)：接近 1 = 簡單零點成分為主，接近 0 = 二次（近二重零點）為主。
    """
    out = []
    for w in windows_Hz:
        m = np.abs(f - fc) <= w
        if np.sum(m) < 7:
            out.append({"half_width_Hz": float(w), "n": int(np.sum(m)), "valid": False})
            continue
        d = (f[m] - fc) / w
        A = np.stack([np.ones_like(d), d, d * d], axis=1).astype(complex)
        c, *_ = np.linalg.lstsq(A, S[m], rcond=None)
        c1, c2 = abs(c[1]), abs(c[2])
        out.append({"half_width_Hz": float(w), "n": int(np.sum(m)), "valid": True,
                    "c0_abs": float(abs(c[0])), "slope_per_Hz": float(c1 / w),
                    "simple_fraction": float(c1 / (c1 + c2)) if (c1 + c2) > 0 else None})
    return out


def power_exponent(f: np.ndarray, S: np.ndarray, fc: float, bands_Hz: Sequence[Tuple[float, float]]) -> List[Dict[str, Any]]:
    """log|S|² 對 log|f − fc| 的斜率，兩側、多個頻帶。2 ≈ 簡單零點；近 4 支持近二重零點（非充分條件）。"""
    out = []
    p2 = np.abs(S) ** 2
    for side, sgn in (("left", -1), ("right", 1)):
        for lo, hi in bands_Hz:
            d = (f - fc) * sgn
            m = (d >= lo) & (d <= hi) & (p2 > 0)
            if np.sum(m) < 5:
                out.append({"side": side, "band_Hz": [lo, hi], "n": int(np.sum(m)), "exponent": None})
                continue
            k = np.polyfit(np.log10(d[m]), np.log10(p2[m]), 1)[0]
            out.append({"side": side, "band_Hz": [lo, hi], "n": int(np.sum(m)), "exponent": float(k)})
    return out


def residual_structure(r: np.ndarray) -> Dict[str, float]:
    """殘差結構：lag-1 自相關（白雜訊 ≈ 0；相鄰頻點受 IF 濾波相關時也會偏高，只作診斷）。"""
    rr = np.concatenate([r.real, r.imag])
    rr = rr - rr.mean()
    den = float(np.sum(rr * rr))
    if den == 0:
        return {"lag1_autocorr": 0.0}
    re = r.real - r.real.mean()
    im = r.imag - r.imag.mean()
    num = float(np.sum(re[1:] * re[:-1]) + np.sum(im[1:] * im[:-1]))
    return {"lag1_autocorr": num / den}
