"""單一 frame 的分析流程：閘門 → 背景 → 快速擬合 → 指標 → 受限模型比較 → 狀態（報告第 06–10、18 節）。

analyze_frame() 回傳 FitResult（dict，鍵名照報告第 18 節）；畫圖用的陣列放在 "_plot"（不寫進 JSON）。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from . import background as bgmod
from . import gates
from .background import Background
from .config import EPConfig
from .fit import fit_free, fit_one_one, fit_restricted
from .frame import MeasurementFrame, now_iso
from .metrics import local_slope, model_metrics, power_exponent, residual_structure
from .states import FLAGS, State

UNRELIABLE = ("NOT_CONVERGED", "ORDER_REDUCED", "NEAR_CANCELLATION", "START_SENSITIVE", "MODEL_MISMATCH",
              "ROOT_OUTSIDE_WINDOW", "WINDOW_SENSITIVE", "BG_MODEL_SENSITIVE")


def _version() -> str:
    try:
        from ... import __version__

        return f"labcontrol {__version__}"
    except Exception:  # noqa: BLE001
        return "labcontrol"


def _base(frame: MeasurementFrame, cfg: EPConfig, bg: Optional[Background]) -> Dict[str, Any]:
    if bg is not None:
        bg_id = bg.background_id
    else:
        bg_id = frame.background_id or "none"
    return {
        "frame_id": frame.frame_id, "run_id": frame.run_id, "height_id": frame.height_id,
        "input_hash": frame.input_hash(), "background_id": bg_id, "calibration_id": frame.calibration_id,
        "leakage_id": frame.leakage_id, "fit_model": "free_2_2", "fit_config_hash": cfg.hash(),
        "time_convention": frame.time_convention, "channel_name": frame.channel_name,
        "I_node_A": frame.I_node_A, "I_anti_A": frame.I_anti_A, "motion_state": frame.motion_state,
        "acquired_at": frame.acquired_at, "analyzed_at": None, "software_version": _version(),
        "validity_flags": [], "state": None, "state_reasons": [], "solver_diagnostics": {},
        "model_comparisons": {}, "uncertainty_sources": [],
    }


def _invalid(res: Dict[str, Any], flags: List[str], reason: str) -> Dict[str, Any]:
    res["validity_flags"] = sorted(set(flags))
    res["state"] = State.INVALID.value
    res["state_reasons"] = [reason] + [FLAGS[f] for f in flags if f in FLAGS and FLAGS[f] != reason]
    res["analyzed_at"] = now_iso()
    return res


def analyze_frame(frame: MeasurementFrame, bg: Optional[Background] = None, cfg: Optional[EPConfig] = None,
                  audit: Optional[Dict[str, Any]] = None, calibration_valid: bool = False,
                  physics_checked: bool = False, restricted: bool = True,
                  bg_method: str = "cartesian") -> Dict[str, Any]:
    cfg = cfg or EPConfig()
    t0 = time.perf_counter()
    res = _base(frame, cfg, bg)
    flags, info, f, S = gates.check(frame, cfg)
    res["solver_diagnostics"]["gates"] = info
    if gates.FATAL & set(flags) or "INCOMPLETE" in flags:
        return _invalid(res, flags, info.get("reason") or "資料閘門未通過")
    # 背景（BG-01..03）
    if bg is None and frame.background_id.startswith("pre"):
        flags.append("BG_PREAPPLIED")
    Sn, ok, bflags, binfo = bgmod.apply(f, S, bg, cfg.bg_min_rel, bg_method)
    flags += bflags
    res["solver_diagnostics"]["background"] = binfo
    if Sn is None:
        return _invalid(res, flags, FLAGS["BG_OOB"])
    # 擬合頻帶
    m = ok.copy()
    if cfg.window_Hz is not None:
        m &= (f >= cfg.window_Hz[0]) & (f <= cfg.window_Hz[1])
    if np.sum(m) < cfg.min_points:
        return _invalid(res, flags + ["INVALID_INPUT"], f"擬合頻帶內只有 {int(np.sum(m))} 個可用頻點")
    fw, yw = f[m], Sn[m]
    f_ref = 0.5 * (fw[0] + fw[-1])
    s = 0.5 * (fw[-1] - fw[0])
    x = (fw - f_ref) / s
    res.update(f_ref_Hz=float(f_ref), s_Hz=float(s), fit_band_Hz=[float(fw[0]), float(fw[-1])],
               n_fit_points=int(fw.size))
    free = fit_free(x, yw, cfg.n_starts, cfg.max_nfev)
    if free is None:
        flags.append("NOT_CONVERGED")
        res["validity_flags"] = sorted(set(flags))
        res["state"] = State.FIT_UNRELIABLE.value
        res["state_reasons"] = [FLAGS["NOT_CONVERGED"]]
        res["analyzed_at"] = now_iso()
        return res
    t, num, den = free.coeffs()
    res["coefficients"] = {"t": t, "a2": complex(num[0]), "a1": complex(num[1]), "a0": complex(num[2]),
                           "b1": complex(den[1]), "b0": complex(den[2]), "x_definition": "x=(f_Hz-f_ref_Hz)/s_Hz"}
    mm = model_metrics(free, f_ref, s)
    res.update({k: mm.get(k) for k in ("zeros_Hz", "poles_Hz", "zero_centroid_Hz", "zero_discriminant_Hz2",
                                       "zero_gap_Hz", "centroid_imag_Hz", "pole_gap_Hz", "pole_discriminant_Hz2",
                                       "pole_centroid_Hz", "zero_pole", "zero_pole_distance_Hz")})
    rms = free.rms
    scale = float(np.median(np.abs(yw))) or 1.0
    res["complex_rms"] = rms
    res["relative_rms"] = rms / scale
    res["residual_structure"] = residual_structure(free.residual)
    res["solver_diagnostics"].update(
        free={"converged": free.converged, "nfev": free.nfev, "message": free.message, "cost": free.cost,
              "starts": free.starts, "weighting": "unweighted（沒有 I/Q covariance）"})
    if not free.converged:
        flags.append("NOT_CONVERGED")
    # 起點敏感度
    gap0 = res.get("zero_gap_Hz") or 0.0
    near = [st for st in free.starts if st["cost"] <= free.cost * (1 + cfg.start_tol_cost)]
    for st in near:
        zx = np.asarray(st["zeros_x"], complex)
        if zx.size == 2:
            g = float(abs(zx[0] - zx[1]) * s)
            if abs(g - gap0) > cfg.start_tol_gap_frac * max(gap0, cfg.eps_gap_Hz):
                flags.append("START_SENSITIVE")
                break
    if res["relative_rms"] > cfg.max_rel_rms:
        flags.append("MODEL_MISMATCH")
    for e in mm.get("zero_pole", []):
        if e["ratio_to_linewidth"] < cfg.cancel_frac:
            flags.append("NEAR_CANCELLATION")
    zx = free.zeros_x
    if zx.size and np.any(np.abs(zx.real) > cfg.outside_frac):
        flags.append("ROOT_OUTSIDE_WINDOW")
    if res.get("pole_gap_Hz") is not None and res["pole_gap_Hz"] < cfg.eps_gap_Hz and gap0 > cfg.eps_gap_Hz:
        flags.append("POLE_EP_CANDIDATE")
    # 受限模型（FIT-02 / FIT-03：同頻點、同權重、同背景族；殘差比只是診斷，不是 p 值）
    comps: Dict[str, Any] = {"free_2_2": {"n_params": 11, "complex_rms": rms}}
    if restricted:
        for name, n in (("double_complex_zero", 9), ("double_real_zero", 8)):
            r = fit_restricted(name, free, cfg.max_nfev)
            if r is not None:
                comps[name] = {"n_params": n, "complex_rms": r.rms, "rms_ratio_to_free": r.rms / rms if rms > 0 else None,
                               "converged": r.converged, "zero_Hz": complex(f_ref + s * r.zeros_x[0]) if r.zeros_x.size else None}
        o = fit_one_one(x, yw, cfg.max_nfev)
        if o is not None:
            comps["free_1_1"] = {"n_params": 7, "complex_rms": o.rms, "rms_ratio_to_free": o.rms / rms if rms > 0 else None}
            # 1/1 跟 2/2 一樣好 → 有效階數降低（暗態 / 非缺陷退化 / zero-pole 抵消）：第二模態不可辨識（F-05、F-07）
            if rms > 0 and o.rms / rms < cfg.order_reduced_ratio:
                flags.append("ORDER_REDUCED")
    res["model_comparisons"] = comps
    # 資料端局部指標（在模型零點中心）
    fc = float(np.real(res["zero_centroid_Hz"])) if res.get("zero_centroid_Hz") is not None else float(fw[np.argmin(np.abs(yw))])
    res["local_slope"] = local_slope(fw, yw, fc, cfg.slope_windows_Hz)
    valid_sl = [e["slope_per_Hz"] for e in res["local_slope"] if e.get("valid")]
    res["local_slope_per_Hz"] = valid_sl[0] if valid_sl else None
    res["power_exponent"] = power_exponent(fw, yw, fc, cfg.power_bands_Hz)
    # 誤差來源
    res["uncertainty"] = mm.get("uncertainty")
    res["uncertainty_sources"] = ["optimizer（條件式，相鄰頻點相關未計）"]
    flags.append("UNCERTAINTY_OPTIMIZER_ONLY")
    if audit:
        res["audit"] = {k: v for k, v in audit.items() if k != "_plot"}
        flags += audit.get("flags", [])
        res["uncertainty_sources"] += audit.get("sources", [])
        flags = [x for x in flags if x != "UNCERTAINTY_OPTIMIZER_ONLY"] if audit.get("windows") else flags
    if not calibration_valid or frame.calibration_id == "unknown" or frame.leakage_id == "unknown":
        flags.append("CALIBRATION_UNKNOWN")
    if not physics_checked:
        flags.append("PHYSICS_UNVERIFIED")
    flags = sorted(set(flags))
    res["validity_flags"] = flags
    st, reasons = evaluate_state(res, flags, cfg, audit, calibration_valid, physics_checked)
    res["state"] = st.value
    res["state_reasons"] = reasons
    res["distance_to_ep"] = distance(res, cfg, st)
    res["analyzed_at"] = now_iso()
    res["solver_diagnostics"]["elapsed_s"] = time.perf_counter() - t0
    res["_plot"] = {"f_Hz": fw, "S": yw, "fit": free.predict(), "f_all_Hz": f, "S_raw": S, "S_norm": Sn}
    return res


def evaluate_state(res: Dict[str, Any], flags: List[str], cfg: EPConfig, audit: Optional[Dict[str, Any]],
                   calibration_valid: bool, physics_checked: bool):
    bad = [f for f in UNRELIABLE if f in flags]
    if bad:
        return State.FIT_UNRELIABLE, [FLAGS[f] for f in bad]
    gap = res.get("zero_gap_Hz")
    zc = res.get("zero_centroid_Hz")
    if gap is None or zc is None:
        return State.FIT_UNRELIABLE, ["沒有兩個零點"]
    unc = res.get("uncertainty") or {}
    gap_up = max(gap, unc.get("zero_gap_upper_Hz") or gap)
    if audit and audit.get("zero_gap_upper_Hz") is not None:
        gap_up = max(gap_up, audit["zero_gap_upper_Hz"])
    imag = abs(np.imag(zc))
    imag_up = imag + 2 * (unc.get("centroid_imag_sd_Hz") or 0.0)
    if audit and audit.get("centroid_imag_abs_max_Hz") is not None:
        imag_up = max(imag_up, audit["centroid_imag_abs_max_Hz"])
    drz = (res.get("model_comparisons") or {}).get("double_real_zero") or {}
    ratio = drz.get("rms_ratio_to_free")
    reasons = [f"Δz ≈ {gap / 1e3:.3g} kHz（上界 {gap_up / 1e3:.3g}，容差 {cfg.eps_gap_Hz / 1e3:g}）",
               f"|Im zc| ≈ {imag / 1e3:.3g} kHz（上界 {imag_up / 1e3:.3g}，容差 {cfg.eps_imag_Hz / 1e3:g}）"]
    if ratio is not None:
        reasons.append(f"二重實零點 / 自由模型 殘差比 {ratio:.3g}（相容門檻 {cfg.restricted_ok_ratio:g}，僅診斷）")
    double = gap_up < cfg.eps_gap_Hz and imag_up < cfg.eps_imag_Hz and ratio is not None and \
        ratio < cfg.restricted_ok_ratio
    if double:
        missing = []
        if not audit or not audit.get("windows"):
            missing.append("尚未做固定點完整校驗（窗口 / 背景 / 重複量測）")
        elif (audit.get("repeats") or {}).get("n", 0) < 2:
            missing.append("重複量測不足")
        if not calibration_valid:
            missing.append("校準 / 洩漏未知（CAL-05、CAL-06）")
        if not physics_checked:
            missing.append("物理缺陷檢查（rank / 最小實現）未完成")
        if missing:
            return State.DOUBLE_ZERO_CANDIDATE, reasons + missing
        return State.CPAEP_COMPATIBLE, reasons + ["所有必要條件都在宣告容差內（相容，不是證明精確 EP）"]
    if gap_up < cfg.eps_gap_Hz and imag_up >= cfg.eps_imag_Hz:
        flags.append("COMPLEX_DOUBLE_ZERO")
        reasons.append(FLAGS["COMPLEX_DOUBLE_ZERO"])
    zs = [complex(z) for z in res.get("zeros_Hz") or []]
    lo, hi = res.get("fit_band_Hz", [-np.inf, np.inf])
    if any(abs(z.imag) < cfg.eps_imag_Hz and lo <= z.real <= hi for z in zs):
        return State.REAL_ZERO_CANDIDATE, reasons + ["有一個零點接近實軸：單零點，不是 EP"]
    return State.TRACKING, reasons


def distance(res: Dict[str, Any], cfg: EPConfig, st: State) -> Dict[str, Any]:
    """「離 EP 多遠」：逐項列出（不讓一個綜合分數掩蓋某項未通過）；只有品質閘門內才給排序分數。"""
    gap = res.get("zero_gap_Hz")
    zc = res.get("zero_centroid_Hz")
    if gap is None or zc is None:
        return {"valid": False}
    unc = res.get("uncertainty") or {}
    gr = gap / cfg.eps_gap_Hz
    ir = abs(np.imag(zc)) / cfg.eps_imag_Hz
    ok = st not in (State.INVALID, State.STALE, State.FIT_UNRELIABLE)
    return {"valid": ok, "gap_Hz": gap, "gap_upper_Hz": unc.get("zero_gap_upper_Hz"),
            "gap_ratio": gr, "centroid_imag_Hz": float(np.imag(zc)), "imag_ratio": ir,
            "discriminant_abs_Hz2": abs(complex(res.get("zero_discriminant_Hz2") or 0)),
            "score": max(gr, ir) if ok else None}
