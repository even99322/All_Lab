"""n 次方擬合（1.0.37 精簡版）：反射谷附近 |S|² 對頻率偏移的冪次。

    去背：S_norm = S / BG（BG 是已量的背景；頻率對不齊時在背景頻帶內插值，不外推）
    模型：|S_norm(f)|² = A · |f − f0|ⁿ + C          （C = 底噪 / 谷底剩餘，避免谷底把 n 拉低）
    在 log 域擬合（每個頻點權重相同）：參數 f0、log A、n、log C

另外兩側各自在環狀區間 r_min ≤ |f − f0| ≤ r_max 做 log-log 直線（n_left、n_right），檢查兩側是否一致。

判讀：n ≈ 2 → 簡單零點；n 接近 4 → 支持近二重零點（EP 附近），但不是充分條件；有限區間的斜率不能單獨證明 EP。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .background import Background, apply as _apply_bg


def deembed(f: np.ndarray, S: np.ndarray, bg: Optional[Background], method: str = "cartesian",
            bg_min_rel: float = 1e-3):
    """回傳 (S_norm 或 None, 資訊)。bg = None 時代表資料已經去背（原樣回傳）。"""
    order = np.argsort(f, kind="stable")
    f = np.asarray(f, float)[order]
    S = np.asarray(S, complex)[order]
    if bg is None:
        return f, S, {"background": "pre", "interpolated": False}
    Sn, ok, flags, info = _apply_bg(f, S, bg, bg_min_rel, method)
    info = dict(info, flags=flags, interpolated="BG_INTERPOLATED" in flags,
                bg_range_Hz=[float(bg.frequency_Hz[0]), float(bg.frequency_Hz[-1])],
                bg_points=int(bg.frequency_Hz.size))
    if Sn is None:
        return f, None, info
    if info["interpolated"]:
        # 1.0.39：背景頻帶比數據大、頻點不同（例如背景 4.9–5.1 GHz、數據 4.95–4.99 GHz）→ 插值。
        # 用兩種插值（實虛部 / 振幅相位）的差估計插值誤差：背景點太疏、相位轉太快時會變大
        from .background import interpolate

        Bc, Bp = interpolate(bg, f, "cartesian"), interpolate(bg, f, "polar")
        with np.errstate(all="ignore"):
            err = np.abs(Bc - Bp) / np.abs(Bp)
        info["interp_err"] = float(np.nanmax(err)) if np.any(np.isfinite(err)) else None
        info["bg_step_Hz"] = float(np.median(np.diff(bg.frequency_Hz)))
        info["data_step_Hz"] = float(np.median(np.diff(f))) if f.size > 1 else None
    return f, Sn, info


def _line(x: np.ndarray, y: np.ndarray):
    if x.size < 4:
        return None, None
    A = np.stack([x, np.ones_like(x)], 1)
    c, res, *_ = np.linalg.lstsq(A, y, rcond=None)
    if x.size > 2:
        s2 = float(np.sum((A @ c - y) ** 2) / (x.size - 2))
        cov = s2 * np.linalg.inv(A.T @ A)
        return float(c[0]), float(np.sqrt(max(cov[0, 0], 0)))
    return float(c[0]), None


def fit_power(f: np.ndarray, Sn: np.ndarray, r_max_Hz: float = 400e3, r_min_Hz: Optional[float] = None,
              f0_Hz: Optional[float] = None, search_Hz: Optional[float] = None) -> Dict[str, Any]:
    """在谷底附近擬合 |S|² = A|f−f0|ⁿ + C。f0_Hz 給了就從那裡找谷底（±search_Hz），否則找整條最低點。"""
    from scipy.optimize import least_squares

    f = np.asarray(f, float)
    P = np.abs(np.asarray(Sn, complex)) ** 2
    ok = np.isfinite(P) & (P > 0)
    out: Dict[str, Any] = {"ok": False, "r_max_Hz": float(r_max_Hz)}
    if np.sum(ok) < 10:
        out["reason"] = "可用的頻點不夠"
        return out
    df = float(np.median(np.diff(f)))
    r_min = float(r_min_Hz) if r_min_Hz else 2 * df
    out["r_min_Hz"] = r_min
    # 谷底初值：3 點中位數平滑後的最低點（只當初值，不當結果）
    # 1.0.38：不能用的頻點（背景近零 → NaN）不參與平滑；以前 NaN 會擴散到鄰點，argmin 挑到 NaN → 谷底找錯位置
    Ps = np.where(ok, P, np.nan)
    if P.size >= 3:
        with np.errstate(all="ignore"):
            import warnings

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                Ps[1:-1] = np.nanmedian(np.stack([Ps[:-2], Ps[1:-1], Ps[2:]]), axis=0)
    Ps = np.where(np.isfinite(Ps), Ps, np.inf)
    cand = ok.copy()
    if f0_Hz is not None:
        cand &= np.abs(f - f0_Hz) <= (search_Hz or r_max_Hz)
    if not np.any(cand):
        out["reason"] = "指定的中心附近沒有資料"
        return out
    k = int(np.flatnonzero(cand)[np.argmin(Ps[cand])])
    f0 = float(f[k])
    if f0 - f[0] < r_max_Hz / 2 or f[-1] - f0 < r_max_Hz / 2:
        out["warning"] = "谷底太靠近資料邊緣：擬合範圍一側不完整"
    sel = ok & (np.abs(f - f0) <= r_max_Hz)
    if np.sum(sel) < 8:
        out["reason"] = f"擬合範圍（±{r_max_Hz / 1e3:g} kHz）內只有 {int(np.sum(sel))} 點"
        return out
    x = (f[sel] - f0) / 1e3                      # kHz
    y = np.log10(P[sel])
    # 初值
    C0 = max(float(np.min(P[sel])), 1e-30)
    edge = float(np.median(P[sel][np.abs(x) > 0.7 * np.max(np.abs(x))])) if np.any(np.abs(x) > 0.7 * np.max(np.abs(x))) else float(np.max(P[sel]))
    rmax_k = r_max_Hz / 1e3
    best = None
    for n0 in (2.0, 4.0, 3.0):
        A0 = max(edge - C0, 1e-30) / rmax_k ** n0
        p0 = np.array([0.0, np.log10(A0), n0, np.log10(C0)])
        # f0 只能在最低點附近微調（不然兩個分開的谷時會跑到兩谷中間的凸起）
        w0 = max(3 * df, 0.05 * r_max_Hz) / 1e3
        lo = np.array([-w0, -60, 0.2, np.log10(C0) - 6])
        hi = np.array([w0, 60, 12, np.log10(max(edge, C0)) + 1])
        p0 = np.clip(p0, lo + 1e-9, hi - 1e-9)

        def res(p):
            d = np.abs(x - p[0])
            return np.log10(10 ** p[1] * d ** p[2] + 10 ** p[3]) - y

        try:
            r = least_squares(res, p0, bounds=(lo, hi), method="trf", x_scale="jac", max_nfev=3000)
        except Exception:  # noqa: BLE001
            continue
        if best is None or r.cost < best.cost:
            best = r
    if best is None:
        out["reason"] = "擬合失敗"
        return out
    p = best.x
    m = sel.sum()
    sigma = None
    try:
        J = best.jac
        s2 = 2 * best.cost / max(1, m - 4)
        cov = np.linalg.pinv(J.T @ J) * s2
        sigma = float(np.sqrt(max(cov[2, 2], 0)))
    except Exception:  # noqa: BLE001
        pass
    f0_fit = f0 + p[0] * 1e3
    rms = float(np.sqrt(2 * best.cost / m))
    # 兩側的 log-log 直線（環狀區間，不含谷底）
    d = f - f0_fit
    side = {}
    for name, sgn in (("left", -1), ("right", 1)):
        mm = ok & (sgn * d >= r_min) & (sgn * d <= r_max_Hz) & (P > 10 ** p[3] * 3)   # 高過底噪 3 倍
        n_s, sd_s = _line(np.log10(np.abs(d[mm]) / 1e3), np.log10(P[mm]))
        side[name] = {"n": n_s, "sigma": sd_s, "points": int(np.sum(mm))}
    xx = np.linspace(-rmax_k, rmax_k, 801)
    curve_f = f0_fit + xx * 1e3
    curve_P = 10 ** p[1] * np.abs(xx - 0) ** p[2] + 10 ** p[3]
    out.update(ok=True, n=float(p[2]), n_sigma=sigma, f0_Hz=float(f0_fit), A_per_kHz_n=float(10 ** p[1]),
               C=float(10 ** p[3]), floor_dB=float(10 * p[3]), rms_log10=rms, points=int(m),
               n_left=side["left"]["n"], n_left_sigma=side["left"]["sigma"], n_left_points=side["left"]["points"],
               n_right=side["right"]["n"], n_right_sigma=side["right"]["sigma"], n_right_points=side["right"]["points"],
               min_dB=float(10 * np.log10(np.min(P[sel]))), grid_Hz=df,
               _curve_f=curve_f, _curve_P=curve_P)
    warn = []
    if rms > 0.3:
        warn.append("模型跟數據不太合（範圍內可能有兩個谷、或背景沒除乾淨）：n 不可靠，試著縮小擬合範圍")
    nl, nr = side["left"]["n"], side["right"]["n"]
    if nl is not None and nr is not None and abs(nl - nr) > 0.8:
        warn.append(f"兩側的 n 差很多（左 {nl:.2f}、右 {nr:.2f}）")
    if warn:
        out["warning"] = "；".join([out["warning"]] + warn if out.get("warning") else warn)
    if not best.success:
        out["warning"] = (out.get("warning", "") + "；最佳化沒有完全收斂").strip("；")
    if abs(p[2] - lo[2]) < 1e-3 or abs(p[2] - hi[2]) < 1e-3:     # 1.0.38：以前用 == 比，永遠不會成立
        out["warning"] = (out.get("warning", "") + "；n 碰到邊界").strip("；")
    return out


def describe(n: Optional[float]) -> str:
    if n is None or not np.isfinite(n):
        return "—"
    if n < 2.5:
        return "接近 2：簡單零點"
    if n < 3.5:
        return "介於 2 與 4：兩個零點正在靠近"
    return "接近 4 或以上：支持近二重零點（EP 附近；不是充分條件）"
