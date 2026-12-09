"""校驗矩陣與需求追蹤（報告第 14–18 節）。

    python -m labcontrol.analysis.ep.acceptance [--data-1209 檔.nc] [--data-0831 資料夾] [--out 資料夾]

每一項輸出：測試 ID、需求 ID、輸入雜湊、預期、實際、容差、PASS / FAIL / NOT_RUN（缺資料或需要現場）。
測試失敗不是刪除測試資料的理由：原始輸入與異常結果都留在輸出裡。
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from . import background as bgmod
from . import synth
from .background import Background
from .config import EPConfig
from .frame import MeasurementFrame
from .live import LiveSession
from .pipeline import analyze_frame
from .result import dumps

PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT_RUN"
CHECKS: List[Callable[[Dict[str, Any]], List[Dict[str, Any]]]] = []


def check(fn):
    CHECKS.append(fn)
    return fn


def _h(*arrays: Any) -> str:
    h = hashlib.sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(np.asarray(a)).tobytes() if not isinstance(a, (str, bytes)) else
                 (a.encode() if isinstance(a, str) else a))
    return h.hexdigest()[:16]


def entry(test_id: str, reqs: str, ok: Optional[bool], expected: str, actual: Any, tol: str = "",
          input_hash: str = "", note: str = "") -> Dict[str, Any]:
    return {"test_id": test_id, "requirements": reqs, "input_hash": input_hash, "expected": expected,
            "actual": actual, "tolerance": tol, "result": NOT_RUN if ok is None else (PASS if ok else FAIL),
            "note": note}


def _frame(f, S, **kw) -> MeasurementFrame:
    return synth.make_frame(np.asarray(f), np.asarray(S), **kw)


# ---- D：資料 ------------------------------------------------------------------------------------
@check
def d01(_ctx):
    c = synth.case("F-04")
    f, S = c["f"], c["S"].copy()
    out = []
    S1 = S.copy(); S1[10] = np.nan
    S2 = S.copy(); S2[20] = np.inf
    for tag, fr in (("NaN", _frame(f, S1)), ("Inf", _frame(f, S2)), ("長度錯", _frame(f[:-1], S)),
                    ("只有 dB", _frame(f, 20 * np.log10(np.abs(S))))):
        try:
            r = analyze_frame(fr)
            st, fl = r["state"], r["validity_flags"]
        except ValueError as e:
            st, fl = "INVALID", [f"建立 frame 時拒絕：{e}"]
        ok = st == "INVALID" and "zeros_Hz" not in (r if st != "INVALID" else {})
        out.append(entry("D-01", "DATA-01", ok, "INVALID，不建立複數根", {"case": tag, "state": st, "flags": fl},
                         input_hash=_h(f, S, tag)))
    return out


@check
def d02(_ctx):
    c = synth.case("F-02")
    f, S = c["f"], c["S"]
    a = analyze_frame(_frame(f, S), restricted=False)
    b = analyze_frame(_frame(f[::-1], S[::-1]), restricted=False)
    ok1 = "FREQ_SORTED" in b["validity_flags"] and abs(a["zero_gap_Hz"] - b["zero_gap_Hz"]) < 1e-3 * a["zero_gap_Hz"]
    out = [entry("D-02", "DATA-02", ok1, "降序頻率：同步排序（FREQ_SORTED），結果與遞增相同",
                 {"gap_asc": a["zero_gap_Hz"], "gap_desc": b["zero_gap_Hz"], "flags": b["validity_flags"]},
                 "相對 1e-3", _h(f, S))]
    f2 = f.copy(); f2[5] = f2[4]
    r = analyze_frame(_frame(f2, S))
    out.append(entry("D-02", "DATA-02", r["state"] == "INVALID" and "FREQ_DUPLICATE" in r["validity_flags"],
                     "重複頻點 → INVALID", r["validity_flags"], input_hash=_h(f2, S)))
    r = analyze_frame(_frame(f / 1e9, S))
    out.append(entry("D-02", "DATA-02", "FREQ_UNIT_SUSPECT" in r["validity_flags"], "GHz 數值當 Hz → 單位可疑，拒絕",
                     r["validity_flags"], input_hash=_h(f / 1e9, S)))
    out += _current_units(_ctx)
    return out


def _current_units(_ctx) -> List[Dict[str, Any]]:
    """A / mA：labcontrol-nc 用 si_scale 換回 A；Labber 單位找不到時不換算。"""
    from .io import read_labber, read_labcontrol_nc
    out = []
    try:
        import h5py
        import xarray as xr
    except ImportError as e:
        return [entry("D-02", "DATA-02", None, "電流單位", str(e), note="缺套件")]
    c = synth.case("F-04")
    f, S = c["f"], c["S"]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.nc"
        cur = np.array([162.6155, 162.7820])
        ds = xr.Dataset({"S21": (("magnet_A", "frequency"), np.stack([S, S])),
                         "timestamp": (("magnet_A",), np.array([1.7e9, 1.7e9 + 1]))},
                        coords={"magnet_A": ("magnet_A", cur, {"units": "mA", "si_units": "A", "si_scale": 1000.0}),
                                "frequency": ("frequency", f, {"units": "Hz"})},
                        attrs={"schema": "labcontrol-nc/1", "labcontrol": "{}"})
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ds.to_netcdf(p, engine="h5netcdf", invalid_netcdf=True)
        frames, info = read_labcontrol_nc(p)
        got = [fr.I_node_A for fr in frames]
        out.append(entry("D-02", "DATA-02,05", np.allclose(got, cur / 1000), "labcontrol-nc：mA 座標 → A",
                         {"I_node_A": got, "source_dtype": info["source_dtype"]}, "1e-12", info["sha256"][:16]))
        q = Path(d) / "l.hdf5"
        with h5py.File(q, "w") as h:
            tr = h.create_group("Traces")
            raw = np.stack([np.stack([S.real, S.imag], 1)] * 2, axis=2)
            tr["VNA - S21"] = raw
            tr["VNA - S21_t0dt"] = np.array([[f[0], f[1] - f[0]]] * 2)
            g = h.create_group("Data")
            g["Channel names"] = np.array([b"Yoko - Current"])
            g["Data"] = cur.reshape(2, 1, 1) / 1000
        frames, info = read_labber(q)
        out.append(entry("D-02", "DATA-02", "CURRENT_UNIT_UNVERIFIED" in info["flags"] and frames[0].I_node_A is None,
                         "Labber 找不到電流單位 → 不換算、旗標 CURRENT_UNIT_UNVERIFIED",
                         {"flags": info["flags"], "I_node_A": frames[0].I_node_A,
                          "current_raw": frames[0].source.get("current_raw")}, input_hash=info["sha256"][:16]))
    return out


@check
def d03(_ctx):
    """舊 frame 延遲回傳、新 height_id、新 BG：舊結果不覆蓋新狀態，並留稽核紀錄。"""
    c = synth.case("F-04")
    ls = LiveSession()
    ls.set_height("H1")
    fr = ls.submit(_frame(c["f"], c["S"]))
    fr, bg, cfg, gen = ls.take()
    r = analyze_frame(fr, bg, cfg)
    ls.set_height("H2")                         # 分析期間換了高度
    a1 = ls.accept(r, gen)
    ls.set_background(Background(c["f"], np.ones_like(c["S"])))
    fr2 = ls.submit(_frame(c["f"], c["S"]))
    fr2, bg2, cfg2, gen2 = ls.take()
    r2 = analyze_frame(fr2, bg2, cfg2)
    ls.set_background(None)                     # 又換背景
    a2 = ls.accept(r2, gen2)
    ok = (not a1) and (not a2) and len(ls.rejected) == 2 and len(ls.frames) == 2 and not ls.results
    return [entry("D-03", "DATA-03,RT-02,RT-04", ok, "舊結果不採用；frames 全部保留；rejected 有紀錄",
                  {"accepted": [a1, a2], "rejected": len(ls.rejected), "frames": len(ls.frames)}, input_hash=_h(c["f"], c["S"]))]


@check
def d04(_ctx):
    c = synth.case("F-04")
    f, S = c["f"], c["S"]
    out = []
    S32 = S.astype(np.complex64)
    S16 = S.real.astype(np.float16).astype(float) + 1j * S.imag.astype(np.float16).astype(float)
    for tag, arr, want in (("complex128", S, None), ("float32", S32, "PRECISION_FLOAT32"),
                           ("float16 捨入副本", S16, "PRECISION_FLOAT16")):
        fr = _frame(f, arr)
        r = analyze_frame(fr, restricted=False)
        fl = r["validity_flags"]
        ok = (want is None and not any(x.startswith("PRECISION") for x in fl)) or (want in fl)
        ok = ok and fr.S_raw.dtype == np.complex128
        out.append(entry("D-04", "DATA-04", ok, f"{tag}：{want or '無精度警示'}；計算用 complex128",
                         {"flags": [x for x in fl if x.startswith("PRECISION")], "analysis_dtype": str(fr.S_raw.dtype),
                          "source_dtype": fr.source_dtype}, input_hash=_h(f, arr)))
    return out


# ---- B：背景 ------------------------------------------------------------------------------------
@check
def b01(_ctx):
    c = synth.case("F-04")
    f, S = c["f"], c["S"]
    B = 0.5 * np.exp(1j * (f - f[0]) / 3e6)
    Sn, ok, fl, _ = bgmod.apply(f, S * B, Background(f, B))
    out = [entry("B-01", "BG-01", bool(np.allclose(Sn, S, rtol=1e-12, atol=0)), "同格點：逐點相除重建原值",
                 {"max_abs_err": float(np.max(np.abs(Sn - S)))}, "rtol 1e-12", _h(f, S, B))]
    fb = f[: len(f) // 2]
    Sn2, ok2, fl2, _ = bgmod.apply(f, S, Background(fb, B[: len(fb)]))
    out.append(entry("B-01", "BG-01", Sn2 is None and "BG_OOB" in fl2, "背景只涵蓋一半頻帶 → BG_OOB（不外推）", fl2,
                     input_hash=_h(f, fb)))
    return out


@check
def b02(_ctx):
    c = synth.case("F-02")
    f, S = c["f"], c["S"]
    B = np.ones_like(S)
    B[100:110] = 0
    B[200:205] = 1e-9
    r = analyze_frame(_frame(f, S), Background(f, B))
    Sn, ok, fl, info = bgmod.apply(f, S, Background(f, B))
    finite_min = float(np.nanmin(np.abs(Sn)))
    ok_ = "BG_NEAR_ZERO" in fl and info.get("bg_unusable_points") == 15 and finite_min > 1e-6
    return [entry("B-02", "BG-02", ok_, "背景零值 / 極小值的頻點排除（不補 epsilon），不產生假深零點",
                  {"flags": fl, "unusable": info.get("bg_unusable_points"), "min_abs_Snorm": finite_min,
                   "state": r["state"]}, input_hash=_h(f, S, B))]


@check
def b03(_ctx):
    c = synth.case("F-04")
    f, S = c["f"], c["S"]
    G = 0.3 * np.exp(1j * 1.1) * np.exp(-2j * np.pi * (f - f[0]) * 80e-9)
    raw = analyze_frame(_frame(f, S * G))
    cor = analyze_frame(_frame(f, S * G), Background(f, G))
    ok = raw["state"] == cor["state"] and abs(raw["zero_gap_Hz"] - cor["zero_gap_Hz"]) < 5e3
    return [entry("B-03", "BG-03", ok, "已知乘法增益 / 延遲：校正前後根的階數與狀態一致（不同參考面分開報告）",
                  {"raw": {"state": raw["state"], "gap_Hz": raw["zero_gap_Hz"]},
                   "corrected": {"state": cor["state"], "gap_Hz": cor["zero_gap_Hz"]}}, "5 kHz", _h(f, S, G))]


@check
def b04(_ctx):
    """加性洩漏 L：S_meas = G·r + L，BG = G·r_bg + L；單純相除的偏差被顯示，CPA 判定受限。"""
    c = synth.case("F-04")
    f, r_dev = c["f"], c["S_clean"]
    G = 0.4 * np.exp(0.3j)
    L = 0.02 * np.exp(1.2j)
    Smeas = G * r_dev + L
    BG = G * 1.0 + L
    r = analyze_frame(_frame(f, Smeas), Background(f, np.full_like(f, BG, dtype=complex)))
    true = analyze_frame(_frame(f, r_dev))
    bias = abs(r["zero_gap_Hz"] - true["zero_gap_Hz"])
    ok = "CALIBRATION_UNKNOWN" in r["validity_flags"] and r["state"] != "CPAEP_COMPATIBLE" and bias > 1e3
    return [entry("B-04", "CAL-06", ok, "零點偏移被顯示；校準未知 → 不宣告 CPA",
                  {"gap_with_leak_Hz": r["zero_gap_Hz"], "gap_true_Hz": true["zero_gap_Hz"], "bias_Hz": bias,
                   "state": r["state"]}, input_hash=_h(f, Smeas))]


@check
def b05(ctx):
    d = ctx.get("data_0831")
    if not d:
        return [entry("B-05", "BG-03,DATA-04", None, "08/31 三組 debg 逐點等於 raw/BG 後 float16 捨入（100%）",
                      None, note="需要 08/31 原始檔（--data-0831）")]
    return _b05_real(Path(d))


def _b05_real(d: Path) -> List[Dict[str, Any]]:
    from .io import read_any
    out = []
    pairs = [("0831 RSMEP_29.hdf5", "0831 RSMEP_29_debg.hdf5"), ("0831 X1 Flux-dep.hdf5", "0831 X1 Flux-dep_debg.hdf5"),
             ("0831 X2 Flux-dep.hdf5", "0831 X2 Flux-dep_debg.hdf5")]
    bgs = [d / "0831 4~6GHz BG.hdf5", d / "0831 5.0196~5.0296GHz BG.hdf5"]
    for raw_n, deb_n in pairs:
        if not (d / raw_n).exists() or not (d / deb_n).exists():
            out.append(entry("B-05", "BG-03", None, "raw/BG/debg 配對", None, note=f"缺 {raw_n} 或 {deb_n}"))
            continue
        raw, ri = read_any(d / raw_n)
        deb, di = read_any(d / deb_n)
        best = None
        for bp in bgs:
            if not bp.exists():
                continue
            bf, _ = read_any(bp)
            B = Background(bf[0].frequency_Hz, bf[0].S_raw)
            tot = hit = 0
            for a, b in zip(raw, deb):
                Sn, ok, fl, _ = bgmod.apply(a.frequency_Hz, a.S_raw, B)
                if Sn is None:
                    break
                q = Sn.real.astype(np.float16).astype(float) + 1j * Sn.imag.astype(np.float16).astype(float)
                tot += q.size
                hit += int(np.sum(q == b.S_raw))
            if tot and (best is None or hit / tot > best[0]):
                best = (hit / tot, bp.name)
        ok = best is not None and best[0] == 1.0
        out.append(entry("B-05", "BG-03,DATA-04", ok if best else None, "逐點等於 float16(raw/BG)，匹配率 100%",
                         {"match_rate": best[0] if best else None, "bg": best[1] if best else None},
                         input_hash=ri["sha256"][:16]))
    return out


# ---- F：擬合 ------------------------------------------------------------------------------------
F_EXPECT = {
    "F-01": (lambda r: r["state"] == "REAL_ZERO_CANDIDATE", "REAL_ZERO_CANDIDATE；不可判成 EP"),
    "F-02": (lambda r: r["state"] in ("REAL_ZERO_CANDIDATE", "TRACKING") and r["zero_gap_Hz"] > 50e3,
             "Δz 非零（> εΔ），不因深谷升級"),
    "F-03": (lambda r: r["state"] not in ("DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE") and "COMPLEX_DOUBLE_ZERO" in r["validity_flags"],
             "二重複零點（不在實軸）；不能稱實頻 CPAEP"),
    "F-04": (lambda r: r["state"] == "DOUBLE_ZERO_CANDIDATE" and r["model_comparisons"]["double_real_zero"]["rms_ratio_to_free"] < 1.2,
             "DOUBLE_ZERO_CANDIDATE（受限模型相容；校準 / 物理未驗證 → 不升 CPAEP）"),
    "F-05": (lambda r: r["state"] == "FIT_UNRELIABLE" and "ORDER_REDUCED" in r["validity_flags"],
             "非缺陷退化：有效階數降低，不可當缺陷 EP"),
    "F-06": (lambda r: "POLE_EP_CANDIDATE" in r["validity_flags"] and r["state"] not in ("DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE"),
             "pole EP 候選；不能誤報 CPAEP"),
    "F-07": (lambda r: r["state"] == "FIT_UNRELIABLE" and ("NEAR_CANCELLATION" in r["validity_flags"] or "ORDER_REDUCED" in r["validity_flags"]),
             "近抵消：第二模態參數不可靠"),
    "F-08": (lambda r: "PRECISION_FLOAT16" in r["validity_flags"] and r.get("uncertainty") is not None,
             "雜訊 / IF 相關 / 量化 / 有限頻帶：報告精度與誤差"),
}


@check
def fcases(_ctx):
    out = []
    for name, (fn, exp) in F_EXPECT.items():
        c = synth.case(name)
        r = analyze_frame(_frame(c["f"], c["S"]))
        try:
            ok = bool(fn(r))
        except Exception as e:  # noqa: BLE001
            ok = False
            r["_err"] = repr(e)
        out.append(entry(name, "FIT-01,FIT-02,FIT-03", ok, exp,
                         {"state": r["state"], "gap_Hz": r.get("zero_gap_Hz"), "centroid_imag_Hz": r.get("centroid_imag_Hz"),
                          "flags": r["validity_flags"]},
                         input_hash=_h(c["f"], c["S"]), note=f"seed={c['seed']} σ={c['sigma']}；{c['generator']}"))
    # F-08 噪聲回復：多個 seed 的判別式應在雜訊尺度內接近 0（比較判別式，不要求根標籤一樣）
    ds, hs = [], []
    for seed in range(5):
        c = synth.case("F-04", seed=seed)
        r = analyze_frame(_frame(c["f"], c["S"]), restricted=False)
        ds.append(abs(complex(r["zero_discriminant_Hz2"])))
        hs.append(r["input_hash"])
    ok = max(np.sqrt(ds)) < 50e3
    out.append(entry("F-08", "FIT-01,VAL-01", ok, "5 個 seed：√|Dz| 都 < εΔ（比較判別式）",
                     {"sqrt_abs_Dz_Hz": [float(np.sqrt(x)) for x in ds]}, "50 kHz", _h("".join(hs))))
    # 參數數目 11 / 9 / 8
    c = synth.case("F-04")
    r = analyze_frame(_frame(c["f"], c["S"]))
    n = {k: v["n_params"] for k, v in r["model_comparisons"].items()}
    out.append(entry("FIT-02", "FIT-02", n.get("free_2_2") == 11 and n.get("double_complex_zero") == 9
                     and n.get("double_real_zero") == 8, "自由 11、二重複零點 9、二重實零點 8 個實參數", n))
    # 12/09 型的合成對照：-90 dB 單點不通關（不取代 R-03 實測）
    f = synth.GRID
    z1, z2 = synth.F0 - 63e3 + 0j, synth.F0 + 64e3 + 214e3j
    S = synth.add_noise(synth.response(f, (z1, z2), synth.POLES, 0.8), 1e-6, 7)
    r = analyze_frame(_frame(f, S))
    mindb = float(20 * np.log10(np.min(np.abs(S))))
    out.append(entry("R-03s", "R-03（合成對照）", r["state"] not in ("DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE")
                     and r["zero_gap_Hz"] > 200e3, "最深單點很深也不通關；Δz≈0.249 MHz、Im zc≈0.107 MHz",
                     {"min_dB": mindb, "state": r["state"], "gap_Hz": r["zero_gap_Hz"], "centroid_imag_Hz": r["centroid_imag_Hz"]},
                     input_hash=_h(f, S), note="合成資料，不取代 12/09 實測"))
    return out


# ---- P：物理 ------------------------------------------------------------------------------------
@check
def p01(_ctx):
    from .physics import S_det, S_network, defect_check, hamiltonians
    f = np.linspace(-6, 6, 801)
    gN, gA, RA, J = 0.4, 0.3, 0.7, 0.4                     # 理想 CPAEP：RA = gN + gA、|J| = gN
    Hp, Hz = hamiltonians(0.0, 0.0, gN, gA, RA, J)
    a, b = S_det(f, Hp, Hz), S_network(f, Hp, RA)
    out = [entry("P-01", "PHY-01", bool(np.allclose(a, b, atol=1e-12)) and float(np.max(np.abs(a))) <= 1 + 1e-12,
                 "r=1：行列式公式 = 獨立耦合模計算；被動 |S| ≤ 1",
                 {"max_diff": float(np.max(np.abs(a - b))), "max_abs_S": float(np.max(np.abs(a)))})]
    dc = defect_check(Hz, tol=1e-6)
    out.append(entry("P-01", "PHY-01", dc["kind"] == "EP" and abs(dc["lambda"].imag) < 1e-12,
                     "理想參數的 H_z：缺陷 EP、λ 在實軸", {k: dc[k] for k in ("kind", "rank_N", "lambda")}))
    dc2 = defect_check(np.eye(2) * (1 + 0j), tol=1e-6)
    out.append(entry("F-05", "PHY-01", dc2["kind"] == "non_defective_degeneracy", "H = λI：非缺陷退化，不是 EP", dc2["kind"],
                     input_hash=_h(np.eye(2))))
    out.append(entry("P-01", "PHY-01", None, "r<1 非理想反射端（Rao 補充 Part 11 的 1/r 項）", None,
                     note="未實作：需要補充材料的確切式子，不猜"))
    return out


@check
def p02(_ctx):
    """額外模態 / 頻率依賴相位：固定兩模模型失配 → 系統降級，而不是硬套。"""
    f = synth.GRID
    S = synth.response(f, (synth.F0 + 0j, synth.F0 + 0j), synth.POLES, 0.8)
    extra = synth.response(f, (synth.F0 + 1.1e6 + 5e3j,), (synth.F0 + 1.1e6 + 60e3j,), 1.0)
    S2 = synth.add_noise(S * extra * np.exp(1j * 2e-12 * (f - synth.F0) ** 2), 2e-4, 3)
    r = analyze_frame(_frame(f, S2))
    ok = r["state"] not in ("DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE") or "MODEL_MISMATCH" in r["validity_flags"]
    return [entry("P-02", "PHY-01,FIT-03", ok, "額外模態 + 二次相位：降級（MODEL_MISMATCH 或不給候選）",
                  {"state": r["state"], "relative_rms": r.get("relative_rms"), "flags": r["validity_flags"]},
                  input_hash=_h(f, S2))]


# ---- R：實測回歸（需要原始檔）-------------------------------------------------------------------
@check
def regress(ctx):
    out = []
    p1209 = ctx.get("data_1209")
    if not p1209:
        out.append(entry("R-03", "R-03", None, "12/09：不因 -90 dB 通關；Δz≈0.249 MHz、Im zc≈0.107 MHz", None,
                         note="需要 1209 X2 CPAEP_debg.nc（--data-1209；SHA-256 d4e0901f…）"))
    else:
        out += _r03(Path(p1209))
    d = ctx.get("data_0831")
    for tid, exp in (("R-01", "08/31 左右分支在約 162.6155、162.7820 mA 的合併區"),
                     ("R-02", "08/31 中央暗態：標記近抵消或不可辨識"),
                     ("R-04", "多窗口 / 背景族重擬合：輸出敏感度")):
        out.append(entry(tid, tid, None, exp, None,
                         note="需要 08/31 原始檔（--data-0831）" if not d else "實測回歸的比對容差需由保留檔案訂定：已輸出結果供審查"))
    return out


def _r03(p: Path) -> List[Dict[str, Any]]:
    from .io import read_any
    frames, info = read_any(p)
    want = 165.91e-3
    fr = min((x for x in frames if x.I_node_A is not None), key=lambda x: abs(x.I_node_A - want), default=None)
    if fr is None:
        return [entry("R-03", "R-03", None, "找代表電流 165.91 mA", None, note="檔內找不到電流座標")]
    r = analyze_frame(fr)
    ok = r["state"] not in ("DOUBLE_ZERO_CANDIDATE", "CPAEP_COMPATIBLE") and 200e3 < (r["zero_gap_Hz"] or 0) < 300e3
    return [entry("R-03", "R-03", ok, "不通關；Δz 約 0.249 MHz、Im zc 約 0.107 MHz",
                  {"I_mA": fr.I_node_A * 1e3, "state": r["state"], "gap_Hz": r["zero_gap_Hz"],
                   "centroid_imag_Hz": r["centroid_imag_Hz"], "min_dB": float(20 * np.log10(np.min(np.abs(fr.S_raw))))},
                  "Δz 200–300 kHz", info["sha256"][:16])]


# ---- E：現場 ------------------------------------------------------------------------------------
@check
def field(_ctx):
    items = [("E-01", "重複性：固定高度 / 電流 / 路徑多次完整 sweep"), ("E-02", "取樣精度：縮頻帶、改格距與 IF / 平均"),
             ("E-03", "模型相容：同條件比較三種模型"), ("E-04", "目標容差聯合審核"), ("E-05", "物理缺陷（已校準 H_z）"),
             ("E-06", "絕對反射（參考面、G、L）"), ("E-07", "高度可回復")]
    return [entry(t, t, None, d, None, note="現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具）")
            for t, d in items]


def run(ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ctx = ctx or {}
    rows: List[Dict[str, Any]] = []
    for fn in CHECKS:
        try:
            rows += fn(ctx)
        except Exception as e:  # noqa: BLE001 - 一項出錯不影響其他項
            rows.append(entry(fn.__name__, "?", False, "執行不出錯", repr(e)))
    try:
        import scipy
        sv = scipy.__version__
    except Exception:  # noqa: BLE001
        sv = "?"
    from .pipeline import _version
    env = {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": sv, "platform": platform.platform(),
           "software": _version(), "config_hash": EPConfig().hash()}
    summary = {s: sum(1 for r in rows if r["result"] == s) for s in (PASS, FAIL, NOT_RUN)}
    return {"environment": env, "summary": summary, "rows": rows,
            "incomplete": [r for r in rows if r["result"] == NOT_RUN]}


def markdown(rep: Dict[str, Any]) -> str:
    L = ["# EP 即時擬合 M1 驗收報告", "", f"環境：`{json.dumps(rep['environment'], ensure_ascii=False)}`", "",
         f"PASS {rep['summary'][PASS]} ／ FAIL {rep['summary'][FAIL]} ／ NOT_RUN {rep['summary'][NOT_RUN]}", "",
         "| 測試 | 需求 | 結果 | 預期 | 輸入雜湊 | 備註 |", "|---|---|---|---|---|---|"]
    for r in rep["rows"]:
        L.append(f"| {r['test_id']} | {r['requirements']} | {r['result']} | {r['expected']} | `{r['input_hash']}` | {r['note']} |")
    L += ["", "## 未完成項目", ""] + [f"- {r['test_id']}：{r['expected']}（{r['note']}）" for r in rep["incomplete"]]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="EP 即時擬合 M1 驗收（D / B / F / P / R / E）")
    ap.add_argument("--data-1209", default=os.environ.get("EP_DATA_1209"))
    ap.add_argument("--data-0831", default=os.environ.get("EP_DATA_0831"))
    ap.add_argument("--out", type=Path, default=Path("ep_acceptance"))
    a = ap.parse_args(argv)
    rep = run({"data_1209": a.data_1209, "data_0831": a.data_0831})
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "acceptance.json").write_text(dumps(rep), encoding="utf-8")
    (a.out / "acceptance.md").write_text(markdown(rep), encoding="utf-8")
    print(markdown(rep))
    return 1 if rep["summary"][FAIL] else 0


if __name__ == "__main__":
    raise SystemExit(main())
