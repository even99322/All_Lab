"""完整校驗（報告第 10、16、17 節：窗口 / 背景族 / 重複量測）。慢，所以在另一個 worker 跑。

結果綁定 frame_id、height_id、background_id；高度或背景換了，舊的 audit 不會被套到新結果（RT-04，由呼叫端比對）。
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .background import Background
from .config import EPConfig
from .frame import MeasurementFrame


def _window_cfgs(base: Dict[str, Any], cfg: EPConfig) -> List[Dict[str, Any]]:
    lo, hi = base["fit_band_Hz"]
    zc = base.get("zero_centroid_Hz")
    c = float(np.real(zc)) if zc is not None and lo <= np.real(zc) <= hi else 0.5 * (lo + hi)
    full = hi - lo
    out = []
    for frac in cfg.audit_window_fracs:
        w = full * frac
        for shift in ((0.0,) if frac >= 1.0 else (0.0, -cfg.audit_shift_frac, cfg.audit_shift_frac)):
            a = max(lo, c - w / 2 + shift * w)
            b = min(hi, a + w)
            a = max(lo, b - w)
            out.append({"frac": frac, "shift": shift, "band": (a, b)})
    return out


def run_audit(frame: MeasurementFrame, base: Dict[str, Any], bg: Optional[Background] = None,
              cfg: Optional[EPConfig] = None, repeats: Sequence[MeasurementFrame] = (),
              cancelled=lambda: False) -> Dict[str, Any]:
    """在 base（同一 frame 的快速擬合結果）的零點中心附近，用多個窗口、兩種背景插值、重複 frames 重擬合。"""
    from .pipeline import analyze_frame

    cfg = cfg or EPConfig()
    out: Dict[str, Any] = {"frame_id": frame.frame_id, "height_id": frame.height_id,
                           "background_id": base.get("background_id"), "fit_config_hash": base.get("fit_config_hash"),
                           "windows": [], "flags": [], "sources": []}
    if base.get("state") == "INVALID" or "fit_band_Hz" not in base:
        out["flags"].append("INVALID_INPUT")
        return out
    gaps, imags, uppers = [], [], []
    for wc in _window_cfgs(base, cfg):
        if cancelled():
            out["cancelled"] = True
            return out
        c2 = dataclasses.replace(cfg, window_Hz=wc["band"], n_starts=2)
        r = analyze_frame(frame, bg, c2, restricted=False)
        e = {"band_Hz": list(wc["band"]), "frac": wc["frac"], "shift": wc["shift"], "state": r["state"],
             "zero_gap_Hz": r.get("zero_gap_Hz"), "centroid_imag_Hz": r.get("centroid_imag_Hz"),
             "relative_rms": r.get("relative_rms"), "flags": r.get("validity_flags")}
        out["windows"].append(e)
        if r.get("zero_gap_Hz") is not None and r["state"] != "FIT_UNRELIABLE":
            gaps.append(r["zero_gap_Hz"])
            imags.append(abs(r["centroid_imag_Hz"]))
            uppers.append((r.get("uncertainty") or {}).get("zero_gap_upper_Hz") or r["zero_gap_Hz"])
    out["sources"].append(f"窗口敏感度（{len(out['windows'])} 個窗口）")
    if gaps:
        g = np.asarray(gaps)
        out["zero_gap_range_Hz"] = [float(g.min()), float(g.max())]
        out["zero_gap_upper_Hz"] = float(max(uppers))
        out["centroid_imag_abs_max_Hz"] = float(max(imags))
        spread = (g.max() - g.min()) / max(cfg.eps_gap_Hz, float(np.median(g)))
        out["zero_gap_rel_spread"] = float(spread)
        if spread > cfg.window_rel_spread or (g.min() < cfg.eps_gap_Hz <= g.max()):
            out["flags"].append("WINDOW_SENSITIVE")
    if len(gaps) < max(2, len(out["windows"]) // 2):
        out["flags"].append("WINDOW_SENSITIVE")
        out["note"] = "多數窗口無法可靠擬合"
    # 背景族：插值的背景比較直角與振幅相位兩種插值（BG_MODEL_SENSITIVE）
    if bg is not None and (base.get("solver_diagnostics", {}).get("background", {}).get("method") not in (None, "same_grid")):
        r2 = analyze_frame(frame, bg, cfg, restricted=False, bg_method="polar")
        out["bg_polar"] = {"state": r2["state"], "zero_gap_Hz": r2.get("zero_gap_Hz"),
                           "centroid_imag_Hz": r2.get("centroid_imag_Hz")}
        g1, g2 = base.get("zero_gap_Hz"), r2.get("zero_gap_Hz")
        if r2["state"] != base.get("state") or (g1 and g2 and abs(g1 - g2) > cfg.window_rel_spread * max(g1, cfg.eps_gap_Hz)):
            out["flags"].append("BG_MODEL_SENSITIVE")
        out["sources"].append("背景插值方式（直角 vs 振幅相位）")
    # 重複量測（同一高度、同一電流、穩定）
    reps = [fr for fr in repeats if fr.height_id == frame.height_id and fr.motion_state != "moving"]
    if reps:
        rg, ri = [], []
        for fr in reps:
            if cancelled():
                out["cancelled"] = True
                return out
            r = analyze_frame(fr, bg, cfg, restricted=False)
            if r.get("zero_gap_Hz") is not None and r["state"] != "FIT_UNRELIABLE":
                rg.append(r["zero_gap_Hz"])
                ri.append(r["centroid_imag_Hz"])
        out["repeats"] = {"n": len(rg), "zero_gap_Hz": rg, "centroid_imag_Hz": ri,
                          "note": "少量 / 相關的重複不宣稱完整統計信賴（E-01）"}
        if rg:
            out["zero_gap_upper_Hz"] = max(out.get("zero_gap_upper_Hz") or 0.0, float(max(rg)))
            out["centroid_imag_abs_max_Hz"] = max(out.get("centroid_imag_abs_max_Hz") or 0.0,
                                                 float(max(abs(v) for v in ri)))
        out["sources"].append(f"重複量測 {len(rg)} 次（重複性範圍）")
    else:
        out["repeats"] = {"n": 0}
    out["flags"] = sorted(set(out["flags"]))
    return out
