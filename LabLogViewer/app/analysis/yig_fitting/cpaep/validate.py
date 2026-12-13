"""Spec §8 synthetic validation — run before trusting real-data results.

    python -m app.analysis.yig_fitting.cpaep.validate --runs 200 --out validation/

All data here is generated in memory; nothing is read from or sent anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from .config import CPAEPConfig
from .fit_map import MapData, fit_model
from .fit_quartic import analyse_trace
from .models import GEOMETRIES, closed_form_ep, lr_matrices, ratio

F_GRID = np.linspace(5010.0, 5030.0, 501)
F0, GAMMA = 5020.13, 1.0


TRACE_SHAPES = {
    "double": None,                                         # spec closed form (δ/(δ+iΓ))^m
    "cpa_general": (dict(g1=0.2, g2=0.8, k1=0.5, k2=0.32), "LR", 0.0),
    "rsmep": (dict(g1=0.8, g2=1.2, k1=0.4, k2=0.6), "LA", 4 * np.sqrt(0.24)),
}


def synthetic_trace(dr_db, m=2, seed=0, floor=0.0, slope=0.0, shape="double"):
    rng = np.random.default_rng(seed)
    if TRACE_SHAPES.get(shape) is None:
        s = ((F_GRID - F0) / (F_GRID - F0 + 1j * GAMMA)) ** m
    else:
        par, geometry, delta = TRACE_SHAPES[shape]
        d = F_GRID - F0
        s = ratio(d, -delta / 2, delta / 2, par["g1"], par["g2"], par["k1"], par["k2"], *GEOMETRIES[geometry])
    s = s * np.sqrt(1 + slope * (F_GRID - F0))
    sc = 10 ** (-dr_db / 20) / np.sqrt(2)
    s = s + sc * (rng.normal(size=s.size) + 1j * rng.normal(size=s.size))
    r = np.abs(s) ** 2 + floor
    return s, r


def light_config(**kw) -> CPAEPConfig:
    base = dict(bootstrap=0, multistart=6, window_k=(2.0,), reference_k=2.0, complex_check=False,
                profile_n_grid=(1.5, 6.0, 0.05))
    base.update(kw)
    return CPAEPConfig(**base)


def check_dynamic_range(runs, drs=(20, 30, 40, 50), progress=print, shape="double") -> list[dict]:
    """§8.1: unbiasedness, 95 % coverage, PASS at 50 dB, INCONCLUSIVE at 20 dB."""
    cfg = light_config()
    rows = []
    for dr in drs:
        n_hat, covered, verdicts = [], 0, []
        for i in range(runs):
            s, r = synthetic_trace(dr, 2, seed=1000 * dr + i, shape=shape)
            res = analyse_trace(F_GRID, r, cfg, s=s)
            w = res.reference
            n_hat.append(w.fits["free"].values["n"])
            covered += w.profile.ci[0] <= 4 <= w.profile.ci[1]
            verdicts.append(res.overall)
        n_hat = np.array(n_hat)
        row = {"shape": shape, "dynamic_range_db": dr, "runs": runs, "mean_n": float(n_hat.mean()), "bias": float(n_hat.mean() - 4),
               "sd_n": float(n_hat.std(ddof=1)) if runs > 1 else 0.0, "coverage_95": covered / runs,
               "verdicts": {v: verdicts.count(v) for v in sorted(set(verdicts))}}
        rows.append(row)
        progress(f"  [{shape}] DR {dr} dB: n̂ = {row['mean_n']:.3f} ± {row['sd_n']:.3f}, coverage {row['coverage_95']:.2f}, {row['verdicts']}")
    return rows


def check_quadratic(runs=5) -> dict:
    """§8.2: n = 2 data must give n ≈ 2, never PASS as quartic."""
    cfg = light_config()
    out = [analyse_trace(F_GRID, synthetic_trace(50, 1, seed=i)[1], cfg, s=synthetic_trace(50, 1, seed=i)[0])
           for i in range(runs)]
    n = np.array([o.reference.fits["free"].values["n"] for o in out])
    return {"mean_n": float(n.mean()), "verdicts": [o.overall for o in out]}


def check_floor_and_slope(runs=5) -> dict:
    """§8.3: F and b1 must not shift n."""
    cfg = light_config()
    n = []
    for i in range(runs):
        s, r = synthetic_trace(50, 2, seed=50 + i, floor=2e-5, slope=0.01)
        n.append(analyse_trace(F_GRID, r, cfg, s=None).reference.fits["free"].values["n"])
    return {"mean_n": float(np.mean(n)), "sd_n": float(np.std(n))}


MAP_CASES = {
    # name: (parameters, geometry, f_off) — f2 = 10·I + f_off, f1 = 5020 MHz, EP trace at I = 1.0
    "LR": (dict(g1=0.5, g2=0.5, k1=0.5, k2=0.125), "LR", 5010.0),
    "LR_general": (dict(g1=0.3, g2=0.7, k1=0.5, k2=0.245), "LR", 5010.0),
    "RSMEP": (dict(g1=0.8, g2=1.2, k1=0.4, k2=0.6), "LA", 5010.0 + 4 * np.sqrt(0.24)),
}


def synthetic_map(kind="LR", noise=1e-3, seed=3):
    par, geometry, f_off = MAP_CASES[kind]
    f = np.linspace(5010, 5030, 401)
    current = np.linspace(0.6, 1.4, 61)
    f2 = 10 * current + f_off
    s = ratio(f[:, None], 5020.0, f2[None, :], par["g1"], par["g2"], par["k1"], par["k2"], *GEOMETRIES[geometry])
    rng = np.random.default_rng(seed)
    s = s + noise * (rng.normal(size=s.shape) + 1j * rng.normal(size=s.shape))
    return f, current, s


def check_map(kind="LR") -> dict:
    """§8.4: parameter recovery, and the model comparison must pick the true geometry."""
    par, geometry, f_off = MAP_CASES[kind]
    f, current, s = synthetic_map(kind)
    data = MapData(f, current, s, 1e-3, float(f.mean()))
    init = dict(f1=5020.05, g1=par["g1"] * 1.2, g2=par["g2"] * 1.2, k1=par["k1"] * 1.2, k2=par["k2"] * 1.2,
                c=10.3, f_off=f_off - 0.3, A=1.0, phi=0.0, tau=0.0)
    fits = {g: fit_model(data, g, init, starts=[init, dict(init, k2=init["k2"] * 2)]) for g in ("LR", "LA")}
    best = fits[geometry]
    return {"kind": kind, "true": par, "fit": {k: best.values[k] for k in ("g1", "g2", "k1", "k2", "c")},
            "dAIC_other_minus_true": fits["LA" if geometry == "LR" else "LR"].aic - best.aic}


OFFNODE_CASES = {
    # name: (parameters, (φ1, φ2), f_off, expected reading). LR with YIG 2 slightly off its node
    # (φ2 = π + δφ): YIG 2 then radiates a little on its own, which an ideal LR cannot draw.
    "LR_offnode_0.06pi": (dict(g1=0.5, g2=0.5, k1=0.5, k2=0.125), (np.pi / 2, 1.06 * np.pi), 5010.0, "LR"),
    "LR_offnode_0.12pi": (dict(g1=0.5, g2=0.5, k1=0.5, k2=0.125), (np.pi / 2, 1.12 * np.pi), 5010.0, "LR"),
}


def check_map_judgement(kind: str, noise=1e-3, seed=5) -> dict:
    """2026-12-13: the whole §5 judgement on a synthetic map. An LR map (ideal or with YIG 2 slightly off its
    node) must never come out as a confident RSMEP; an RSMEP map must still pass as LA."""
    from .config import CPAEPConfig
    from .fit_map import analyse_map
    from .preprocess import Noise

    if kind in OFFNODE_CASES:
        par, (ph1, ph2), f_off, expected = OFFNODE_CASES[kind]
    else:
        par, geometry, f_off = MAP_CASES[kind]
        (ph1, ph2), expected = GEOMETRIES[geometry], geometry
    f = np.linspace(5010, 5030, 401)
    current = np.linspace(0.6, 1.4, 61)
    f2 = 10 * current + f_off
    s = ratio(f[:, None], 5020.0, f2[None, :], par["g1"], par["g2"], par["k1"], par["k2"], ph1, ph2)
    rng = np.random.default_rng(seed)
    s = s + noise * (rng.normal(size=s.shape) + 1j * rng.normal(size=s.shape))
    ep_entry = int(np.argmin(np.abs(f2 - 5020.0 - (4 * np.sqrt(par["k1"] * par["k2"]) if expected == "LA" else 0.0))))
    gamma = par["g1"] + 2 * par["k1"]
    result = analyse_map(f, current, s, Noise(noise, float("nan"), "synthetic"), CPAEPConfig(map_bootstrap=0),
                         None, ep_entry, 5020.0, gamma)
    confident_la = result.geometry == "LA" and result.overall == "PASS"
    ok = (not confident_la) if expected == "LR" else (result.geometry == "LA" and result.overall != "FAIL")
    return {"kind": kind, "expected": expected, "chosen": result.geometry, "overall": result.overall,
            "chi2_red": round(float(result.full.chi2_red), 3), "ok": bool(ok),
            "conclusion": result.conclusion[:160]}


def check_closed_form() -> float:
    """§8.5: closed form equals det(f − H_Z)/det(f − H_res) at γ1 = γ2 = κ1 = g."""
    k = 0.7
    f = np.linspace(-5, 5, 201) + 4800
    h_res, h_z = lr_matrices(4800.0, 4800.0, k, k, k, k)
    exact = np.array([np.linalg.det(x * np.eye(2) - h_z) / np.linalg.det(x * np.eye(2) - h_res) for x in f])
    return float(np.max(np.abs(exact - closed_form_ep(f - 4800, 2 * k))))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--out", default="cpaep_validation")
    args = ap.parse_args(argv)
    t = time.time()
    print("§8.5 closed form vs det ratio …")
    report = {"closed_form_max_error": check_closed_form()}
    print(f"  max |Δ| = {report['closed_form_max_error']:.2e}")
    print(f"§8.1 dynamic range sweep ({args.runs} runs each) …")
    report["dynamic_range"] = check_dynamic_range(args.runs)
    print("§8.1b general CPA EP and RSMEP line shapes at 50 dB …")
    report["shapes"] = [row for shape in ("cpa_general", "rsmep")
                        for row in check_dynamic_range(max(args.runs // 4, 10), drs=(50,), shape=shape)]
    print("§8.2 quadratic data …")
    report["quadratic"] = check_quadratic()
    print(f"  {report['quadratic']}")
    print("§8.3 floor + slope …")
    report["floor_slope"] = check_floor_and_slope()
    print(f"  {report['floor_slope']}")
    print("§8.4 map LR / general CPAEP / RSMEP …")
    for kind in MAP_CASES:
        report[f"map_{kind}"] = check_map(kind)
        print(f"  {report[f'map_{kind}']}")
    print("§8.4b whole §5 judgement: ideal LR, LR with YIG 2 off its node, RSMEP …")
    report["judgement"] = [check_map_judgement(kind) for kind in ("LR", *OFFNODE_CASES, "RSMEP")]
    for row in report["judgement"]:
        print(f"  {row}")
    dr = {row["dynamic_range_db"]: row for row in report["dynamic_range"]}
    passed = {
        "closed_form": report["closed_form_max_error"] < 1e-9,
        "unbiased_50dB": abs(dr[50]["bias"]) < 3 * dr[50]["sd_n"] / np.sqrt(dr[50]["runs"]) + 0.02,
        "coverage_50dB": 0.88 <= dr[50]["coverage_95"] <= 1.0,
        "pass_50dB": dr[50]["verdicts"].get("PASS", 0) >= 0.8 * dr[50]["runs"],
        "inconclusive_20dB": dr[20]["verdicts"].get("INCONCLUSIVE", 0) >= 0.8 * dr[20]["runs"],
        "quadratic_not_quartic": abs(report["quadratic"]["mean_n"] - 2) < 0.1 and "PASS" not in report["quadratic"]["verdicts"],
        "floor_slope_unbiased": abs(report["floor_slope"]["mean_n"] - 4) < 0.1,
        **{f"shape_{row['shape']}_pass_50dB": row["verdicts"].get("PASS", 0) >= 0.8 * row["runs"]
           for row in report["shapes"]},
        **{f"map_{k}_recovery": all(abs(report[f"map_{k}"]["fit"][n] - v) < 0.02 for n, v in MAP_CASES[k][0].items())
           for k in MAP_CASES},
        **{f"map_{k}_geometry": report[f"map_{k}"]["dAIC_other_minus_true"] > 10 for k in MAP_CASES},
        **{f"judgement_{row['kind']}": row["ok"] for row in report["judgement"]},
    }
    passed = {k: bool(v) for k, v in passed.items()}
    report["passed"] = passed
    report["elapsed_s"] = round(time.time() - t, 1)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(f"  {'✔' if ok else '✘'} {name}" for name, ok in passed.items()))
    return 0 if all(passed.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
