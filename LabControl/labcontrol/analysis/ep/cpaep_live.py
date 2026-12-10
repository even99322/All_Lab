"""即時數據的 EP n 擬合：用讀檔程式（LabLogViewer）CPA-EP §4 的同一份程式與參數（1.0.40）。

程式在 ``cpaep/``（從讀檔程式原檔複製，見 LabControl/tools/sync_cpaep.py），參數是 ``CPAEPConfig``
（預設值與讀檔程式相同；這台電腦改過的值記在 LAB/ep_live.json）。

模型（讀檔程式 §4.2）：
    R = |S_norm|² = B0 (1 + b1 δ) · (δ² / |(δ + iΓ)² − s²|)^{n/2} + F,   δ = f − f0（MHz），s = sr + i·q·Γ

兩種用法：

* ``fit_n``（即時，循環時量一筆擬合一筆）：照 §4 ``analyse_trace`` 的步驟——初始猜值 → 遠離共振區的噪聲 →
  初步 n = 4 擬合取 Γ̂、f̂0 → 噪聲重估 → 用 n 自由的初步模型算權重 → 主要窗口（|δ| ≤ reference_k·Γ̂）
  的 n = 2、n = 4、n 自由三種擬合（每種 multistart 個起點）。n 的區間用共變異數（±1.96σ）。
  略過的只有其他窗口、χ² profile 與 bootstrap（那些要 20 秒左右）。
* ``full_analysis``：讀檔程式 §4 的完整分析（``analyse_trace``，四個窗口、profile 區間、bootstrap、
  複數檢定與 PASS / WARN / FAIL 判定），結果與讀檔程式相同。
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np

from .cpaep import fit_quartic as fq
from .cpaep.config import DEFAULT, LABELS, VERSION, CPAEPConfig, config_fields
from .cpaep.models import pole_product

__all__ = ["CPAEPConfig", "DEFAULT", "VERSION", "config_from", "config_overrides", "fit_n", "full_analysis",
           "describe_n", "field_text", "parse_field", "FIELD_LABELS"]

#: 參數對話框的標題（讀檔程式的 LABELS，中文）
FIELD_LABELS: Dict[str, str] = {}
for _k in list(dict.keys(LABELS)):
    _v = dict.get(LABELS, _k)
    FIELD_LABELS[_k] = _v[0] if isinstance(_v, tuple) else str(_v)


# ---- 參數 ------------------------------------------------------------------------------------------
def config_from(overrides: Optional[Dict[str, Any]] = None) -> CPAEPConfig:
    """讀檔程式的預設 CPAEPConfig，套用這台電腦改過的欄位（不認得或型別不對的略過）。"""
    if not overrides:
        return DEFAULT
    names = {f.name: f for f in config_fields()}
    changes = {}
    for k, v in overrides.items():
        if k not in names:
            continue
        try:
            changes[k] = parse_field(k, v if isinstance(v, str) else field_text(v))
        except ValueError:
            continue
    return DEFAULT.with_changes(**changes) if changes else DEFAULT


def config_overrides(cfg: CPAEPConfig) -> Dict[str, Any]:
    """跟讀檔程式預設不同的欄位（存檔用；JSON 可寫的型別）。"""
    out = {}
    for f in config_fields():
        v, d = getattr(cfg, f.name), getattr(DEFAULT, f.name)
        if v != d:
            out[f.name] = list(v) if isinstance(v, tuple) else v
    return out


def field_text(v: Any) -> str:
    if isinstance(v, (tuple, list)):
        return ", ".join(f"{x:g}" if isinstance(x, float) else str(x) for x in v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def parse_field(name: str, text: str) -> Any:
    """參數對話框的文字 → 欄位的型別（跟預設值同型別）。"""
    d = getattr(DEFAULT, name)
    t = str(text).strip()
    if isinstance(d, bool):
        if t.lower() in ("1", "true", "yes", "on", "是"):
            return True
        if t.lower() in ("0", "false", "no", "off", "否"):
            return False
        raise ValueError(f"{name}：要填 true / false")
    if isinstance(d, tuple):
        parts = [p for p in t.replace("，", ",").replace("(", "").replace(")", "").split(",") if p.strip()]
        try:
            vals = tuple(float(p) for p in parts)
        except ValueError:
            raise ValueError(f"{name}：要填以逗號分開的數字") from None
        if not vals:
            raise ValueError(f"{name}：不能空白")
        if len(d) in (2, 3) and name != "window_k" and len(vals) != len(d):
            raise ValueError(f"{name}：要填 {len(d)} 個數字")
        return vals
    if isinstance(d, int):
        try:
            return int(float(t))
        except ValueError:
            raise ValueError(f"{name}：要填整數") from None
    if isinstance(d, float):
        try:
            return float(t)
        except ValueError:
            raise ValueError(f"{name}：要填數字") from None
    if not t:
        raise ValueError(f"{name}：不能空白")
    return t


# ---- 共用 ------------------------------------------------------------------------------------------
def describe_n(n: float) -> str:
    if not np.isfinite(n):
        return ""
    if n >= 3.5:
        return "接近 n = 4（EP 雙重零點）"
    if n >= 2.5:
        return "介於 2 與 4（零點分開一點，或還沒到 EP）"
    return "接近 n = 2（一般 CPA 單一零點）"


def _prepare(f_Hz, Sn, band_Hz: Optional[Tuple[Optional[float], Optional[float]]]):
    f = np.asarray(f_Hz, float)
    S = np.asarray(Sn)
    order = np.argsort(f, kind="stable")
    f, S = f[order], S[order]
    keep = np.isfinite(f) & np.isfinite(S)
    if band_Hz is not None:
        lo, hi = band_Hz
        if lo is not None:
            keep &= f >= lo
        if hi is not None:
            keep &= f <= hi
    return f[keep] / 1e6, S[keep]


def _pack(fit: "fq.PowerFit") -> Dict[str, float]:
    v = fit.values
    return {"n": v["n"], "f0_MHz": v["f0"], "Gamma_MHz": v["Gamma"], "sr_MHz": v["sr"], "q": v["q"],
            "B0": v["B0"], "b1_per_MHz": v["b1"], "F": v["F"]}


def _curves(f_mhz, r, fit: "fq.PowerFit", mask, sigma) -> Dict[str, Any]:
    """畫圖用：擬合曲線（整條頻率）、極點修正後的 log-log 點（y = (R − F)/(B0(1 + b1δ))，x = δ_eff = √(δ²/|p(δ)|)，
    模型在這組座標是斜率 n、過 (1, 1) 的直線）。"""
    v = fit.values
    fd = np.linspace(f_mhz.min(), f_mhz.max(), max(400, min(4000, f_mhz.size * 2)))
    d = f_mhz - v["f0"]
    x = np.sqrt(d * d / np.abs(pole_product(d, v["Gamma"], v["sr"], v["q"])))
    tilt = v["B0"] * (1.0 + v["b1"] * d)
    with np.errstate(divide="ignore", invalid="ignore"):
        y = (r - v["F"]) / tilt
        above = (r - v["F"]) > 3 * sigma
    good = np.isfinite(x) & np.isfinite(y) & (x > 0) & (y > 0)
    return {"_curve_f": fd * 1e6, "_curve_P": fit.predict(fd), "_ll_x": x[good], "_ll_y": y[good],
            "_ll_in": (mask & above)[good], "_ll_low": (d < 0)[good]}


# ---- 即時：§4 主要窗口 -------------------------------------------------------------------------------
def fit_n(f_Hz, Sn, cfg: CPAEPConfig = DEFAULT,
          band_Hz: Optional[Tuple[Optional[float], Optional[float]]] = None) -> Dict[str, Any]:
    """去背後的複數 trace → §4 主要窗口的 n 自由擬合（步驟與 analyse_trace 相同，見模組說明）。
    band_Hz：只用這段頻率（例如有好幾個谷時），None = 整條。"""
    f, S = _prepare(f_Hz, Sn, band_Hz)
    out: Dict[str, Any] = {"ok": False, "mode": "quick", "config_version": VERSION}
    if f.size < 30:
        out["reason"] = f"有效頻點只有 {f.size} 個（至少 30）"
        return out
    r = np.abs(S) ** 2
    rng = np.random.default_rng(cfg.seed)
    warnings = []
    guess = fq.initial_guess(f, r, cfg)
    r_smooth = np.clip(fq.smooth(r, cfg.smooth_points), 0, None)
    far = np.abs(f - guess["f0"]) > cfg.far_detuning_gamma * guess["Gamma"]
    noise = fq.estimate_noise(f, S, far, True)
    sigma = fq._sigma(noise, r_smooth)
    prelim_mask = np.abs(f - guess["f0"]) <= max(6 * guess["Gamma"], 0)
    if prelim_mask.sum() < 20:
        prelim_mask = np.ones_like(f, bool)
    prelim = fq.fit_power(f[prelim_mask], r[prelim_mask], sigma[prelim_mask], "n4", guess, cfg, rng)
    gamma_hat, f0_hat = prelim.values["Gamma"], prelim.values["f0"]
    guess = {**guess, **{k: prelim.values[k] for k in ("f0", "Gamma", "B0", "b1", "F", "sr", "q")}}
    far = np.abs(f - f0_hat) > cfg.far_detuning_gamma * gamma_hat
    if far.sum() >= 16:
        noise = fq.estimate_noise(f, S, far, True)
    else:
        warnings.append(f"|δ| > {cfg.far_detuning_gamma:g}Γ̂ 的點不足（{int(far.sum())} 點）：噪聲用兩側估計，"
                        "量測頻寬可能不夠寬")
    wide = np.abs(f - f0_hat) <= max(cfg.window_k) * gamma_hat
    if wide.sum() < 20:
        wide = prelim_mask
    level = fq.fit_power(f[wide], r[wide], sigma[wide], "free", guess, cfg, rng)
    sigma = fq._sigma(noise, np.where(wide, level.predict(f), r_smooth))
    k = cfg.reference_k
    hw = k * gamma_hat
    mask = np.abs(f - f0_hat) <= hw
    if mask.sum() < 12 or not (np.any(f[mask] < f0_hat) and np.any(f[mask] > f0_hat)):
        out["reason"] = (f"主要窗口 ±{hw * 1e3:.3g} kHz（k = {k:g}，Γ̂ = {gamma_hat * 1e3:.3g} kHz）只有 "
                         f"{int(mask.sum())} 點或缺一側：頻點太疏，或谷不在畫面中間")
        return out
    fw, rw, sw = f[mask], r[mask], sigma[mask]
    fits = {m: fq.fit_power(fw, rw, sw, m, guess, cfg, rng) for m in ("n2", "n4", "free")}
    free = fits["free"]
    if not free.unique:
        warnings.append("多個起點收斂到不同的 n（Δχ² < 1 內），n 的最佳值不唯一")
    lo_b, hi_b = cfg.n_free_bounds
    n, en = free.values["n"], free.errors["n"]
    if min(abs(n - lo_b), abs(n - hi_b)) < 1e-3:
        warnings.append(f"n 碰到擬合邊界 {lo_b:g}–{hi_b:g}")
    if not free.success:
        warnings.append("最佳化沒有收斂")
    vals = _pack(free)
    out.update(vals)
    out.update({
        "ok": True, "n_sigma": en if np.isfinite(en) else None,
        "n_ci": (n - 1.96 * en, n + 1.96 * en) if np.isfinite(en) else None, "ci_kind": "共變異數 ±1.96σ",
        "f0_Hz": vals["f0_MHz"] * 1e6, "Gamma_Hz": vals["Gamma_MHz"] * 1e6, "sr_Hz": vals["sr_MHz"] * 1e6,
        "gamma_hat_Hz": gamma_hat * 1e6, "k": k, "window_Hz": hw * 1e6, "points": int(mask.sum()),
        "grid_Hz": float(np.median(np.diff(f))) * 1e6 if f.size > 1 else float("nan"),
        "chi2_red": free.chi2_red, "unique": bool(free.unique),
        "starts": f"{free.starts_agree}/{free.starts_total}",
        "aic": {m: fits[m].aic for m in fits}, "chi2_red_all": {m: fits[m].chi2_red for m in fits},
        "dAIC_n2_n4": fits["n2"].aic - fits["n4"].aic,
        "min_dB": float(10 * np.log10(max(float(np.min(rw)), 1e-30))),
        "floor_dB": float(10 * np.log10(max(vals["F"], 1e-30))) if vals["F"] > 0 else float("-inf"),
        "sigma_c": float(noise.sigma_c), "warning": "；".join(warnings),
        "describe": describe_n(n),
    })
    out.update(_curves(f, r, free, mask, sigma))
    return out


def aic_text(d: float, cfg: CPAEPConfig = DEFAULT) -> str:
    """ΔAIC = AIC(n=2) − AIC(n=4)：讀檔程式 §4.6 的門檻（aic_strong / aic_moderate）。"""
    if not np.isfinite(d):
        return "—"
    if d >= cfg.aic_strong:
        return f"n = 4 強支持（ΔAIC {d:.1f}）"
    if d >= cfg.aic_moderate:
        return f"n = 4 中等支持（ΔAIC {d:.1f}）"
    if d <= -cfg.aic_strong:
        return f"n = 2 強支持（ΔAIC {d:.1f}）"
    if d <= -cfg.aic_moderate:
        return f"n = 2 中等支持（ΔAIC {d:.1f}）"
    return f"n = 2 / 4 分不出來（ΔAIC {d:.1f}）"


# ---- 完整 §4（讀檔程式的 analyse_trace）---------------------------------------------------------------
def full_analysis(f_Hz, Sn, cfg: CPAEPConfig = DEFAULT,
                  band_Hz: Optional[Tuple[Optional[float], Optional[float]]] = None,
                  progress: Optional[Callable[[Optional[str], float], None]] = None) -> Dict[str, Any]:
    """讀檔程式 §4 的完整分析（同一個函式、同一組參數）。回傳 fit_n 同樣的欄位，另加 profile 區間、
    bootstrap 區間、檢查表、PASS / WARN / FAIL。"""
    f, S = _prepare(f_Hz, Sn, band_Hz)
    res = fq.analyse_trace(f, np.abs(S) ** 2, cfg, s=S, progress=progress)
    ref = res.reference
    free = ref.fits["free"]
    vals = _pack(free)
    n = vals["n"]
    prof = ref.profile
    out: Dict[str, Any] = {"ok": True, "mode": "full", "config_version": VERSION, **vals,
                           "n_sigma": free.errors["n"] if np.isfinite(free.errors["n"]) else None,
                           "n_ci": tuple(prof.ci) if prof is not None else None, "ci_kind": "χ² profile",
                           "n_ci_open": (prof.open_low, prof.open_high) if prof is not None else (False, False),
                           "bootstrap_ci": tuple(res.bootstrap_ci),
                           "f0_Hz": vals["f0_MHz"] * 1e6, "Gamma_Hz": vals["Gamma_MHz"] * 1e6,
                           "sr_Hz": vals["sr_MHz"] * 1e6, "gamma_hat_Hz": res.prelim.values["Gamma"] * 1e6,
                           "k": ref.k, "window_Hz": ref.half_width * 1e6, "points": int(ref.mask.sum()),
                           "grid_Hz": float(np.median(np.diff(f))) * 1e6 if f.size > 1 else float("nan"),
                           "chi2_red": free.chi2_red, "unique": bool(free.unique),
                           "starts": f"{free.starts_agree}/{free.starts_total}",
                           "aic": {m: ref.fits[m].aic for m in ref.fits},
                           "chi2_red_all": {m: ref.fits[m].chi2_red for m in ref.fits},
                           "dAIC_n2_n4": ref.fits["n2"].aic - ref.fits["n4"].aic,
                           "min_dB": float(10 * np.log10(max(float(np.min(res.r[ref.mask])), 1e-30))),
                           "floor_dB": float(10 * np.log10(max(vals["F"], 1e-30))) if vals["F"] > 0 else float("-inf"),
                           "sigma_c": float(res.noise.sigma_c), "warning": "；".join(res.warnings),
                           "describe": describe_n(n), "overall": res.overall, "conclusion": res.conclusion,
                           "checks": [dataclasses.asdict(c) for c in res.checks],
                           "windows": [{"k": w.k, "half_width_Hz": w.half_width * 1e6, "points": int(w.mask.sum()),
                                        "n": w.fits["free"].values["n"] if w.fits else None,
                                        "ci": tuple(w.profile.ci) if w.profile is not None else None,
                                        "issue": w.issue} for w in res.windows],
                           "dynamic_range_db": res.dynamic_range_db}
    out.update(_curves(res.f_mhz, res.r, free, ref.mask, res.sigma))
    return out
