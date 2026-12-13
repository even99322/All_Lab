"""Spec §5, rebuilt on the papers' mirror-waveguide model (see models.py).

The whole (frequency × current) map is fitted at once with complex residuals
(Re and Im of (S_data − S_model)/σ_S).  Models compared on the same data:

  LR       – CPAEP geometry (YIG 1 antinode, YIG 2 node): coherent g = 2√(κ1κ2)
  LA       – RSMEP geometry (both antinodes): dissipative coupling
  none     – YIG 2 absent (κ2 = 0): no current dependence at all
  general  – positions free: phases φ1, φ2 fitted ([B] Eq. 4)

The EP is located where the two zeros of H_RZ actually merge (Δ*), instead of
being assumed at Δ21 = 0: for LR it is at Δ21 = 0, for LA at |Δ21| = 4√(κ1κ2).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares, minimize_scalar

from .config import CPAEPConfig
from .fit_quartic import FAIL, INCONCLUSIVE, PASS, WARN, Check
from .models import (GEOMETRIES, GEOMETRY_LABEL, background, ep_conditions, pole_merge_condition, ratio,
                     zeros_poles)
from .preprocess import Calibration, Noise, smooth
from .progress import as_progress, checkpoint
from ..report_lang import T

MODEL_NAMES = GEOMETRY_LABEL
_RANK = {PASS: 0, WARN: 1, INCONCLUSIVE: 2, FAIL: 3}
_BASE = ("f1", "g1", "g2", "k1", "k2", "c", "f_off", "A", "phi", "tau")


def _names(model: str) -> list[str]:
    if model == "none":
        return ["f1", "g1", "k1", "A", "phi", "tau"]
    if model == "general":
        return [*_BASE, "ph1", "ph2"]
    return list(_BASE)


def phases(model: str, p: dict) -> tuple[float, float]:
    if model == "general":
        return p["ph1"], p["ph2"]
    return GEOMETRIES.get(model, GEOMETRIES["LR"])


@dataclass
class MapData:
    f: np.ndarray            # (Nf,) MHz
    current: np.ndarray      # (NI,)
    s: np.ndarray            # (Nf, NI) complex normalised
    sigma: float             # σ_S per component
    f_ref: float


def model_map(p: dict, f, current, model: str, f_ref: float):
    ff = np.asarray(f)[:, None]
    if model == "none":
        x = ff - p["f1"]
        r = (x + 1j * p["g1"] - 2j * p["k1"]) / (x + 1j * p["g1"] + 2j * p["k1"])
        r = np.broadcast_to(r, (ff.shape[0], np.asarray(current).size))
    else:
        f2 = p["c"] * np.asarray(current)[None, :] + p["f_off"]
        r = ratio(ff, p["f1"], f2, p["g1"], p["g2"], p["k1"], p["k2"], *phases(model, p))
    return background(ff, p["A"], p["phi"], p["tau"], f_ref) * r


@dataclass
class MapFit:
    model: str
    stage: str
    names: list[str]
    free: list[str]
    values: dict[str, float]
    cov: np.ndarray | None
    chi2: float
    n_res: int
    success: bool

    @property
    def k(self) -> int:
        return len(self.free)

    @property
    def aic(self) -> float:
        return self.chi2 + 2 * self.k

    @property
    def chi2_red(self) -> float:
        return self.chi2 / max(self.n_res - self.k, 1)

    @property
    def g(self) -> float:
        """|Σ12| = 2√(κ1κ2)|sin φ<| — the coupling magnitude."""
        if self.model == "none":
            return 0.0
        ph1, ph2 = phases(self.model, self.values)
        return float(2 * np.sqrt(self.values["k1"] * self.values["k2"]) * abs(np.sin(min(ph1, ph2))))

    def derived_sigma(self, fn) -> float:
        if self.cov is None:
            return float("nan")
        base = fn(self.values)
        grad = np.zeros(len(self.free))
        for i, name in enumerate(self.free):
            h = 1e-6 * max(abs(self.values[name]), 1e-6)
            v = dict(self.values)
            v[name] += h
            grad[i] = (fn(v) - base) / h
        return float(np.sqrt(max(grad @ self.cov @ grad, 0.0)))

    def error(self, name) -> float:
        if name not in self.free:
            return 0.0
        if self.cov is None:
            return float("nan")
        i = self.free.index(name)
        return float(np.sqrt(max(self.cov[i, i], 0.0)))


def _bounds(name, init, span_f, scale):
    if name == "f1":
        return init["f1"] - 10 * scale, init["f1"] + 10 * scale
    if name in ("g1", "g2", "k1", "k2"):
        return 1e-6, 50 * scale + span_f
    if name in ("ph1", "ph2"):
        return 0.0, 2 * np.pi
    if name == "c":
        c = init["c"]
        return (c * 0.5, c * 1.5) if c > 0 else (c * 1.5, c * 0.5)
    if name == "f_off":
        return init["f_off"] - 30 * scale, init["f_off"] + 30 * scale
    if name == "A":
        return 1e-6, 10 * max(init["A"], 1e-6)
    if name == "phi":
        return -4 * np.pi, 4 * np.pi
    if name == "tau":
        return -1.0, 1.0
    raise KeyError(name)


def fit_model(data: MapData, model: str, init: dict, fixed: tuple[str, ...] = (), stage=None,
              starts: list[dict] | None = None, max_nfev: int = 400) -> MapFit:
    names = _names(model)
    free = [n for n in names if n not in fixed]
    scale = max(init["g1"] + 2 * init["k1"], 1e-6)
    span = float(np.ptp(data.f))
    lo = np.array([_bounds(n, init, span, scale)[0] for n in free])
    hi = np.array([_bounds(n, init, span, scale)[1] for n in free])
    base = {n: init.get(n, 0.0) for n in names}

    def residual(x):
        checkpoint()
        p = {**base, **dict(zip(free, x))}
        d = (data.s - model_map(p, data.f, data.current, model, data.f_ref)) / data.sigma
        return np.concatenate([d.real.ravel(), d.imag.ravel()])

    best = None
    for start in (starts or [init]):
        x0 = np.clip([start.get(n, base[n]) for n in free], lo + 1e-9 * (hi - lo), hi - 1e-9 * (hi - lo))
        try:
            sol = least_squares(residual, x0, bounds=(lo, hi), x_scale="jac", method="trf",
                                ftol=1e-9, xtol=1e-9, max_nfev=max_nfev)
        except ValueError:
            continue
        if best is None or sol.cost < best.cost:
            best = sol
    if best is None:
        raise RuntimeError(T(f"{MODEL_NAMES.get(model, model)} 擬合失敗。", f"{MODEL_NAMES.get(model, model)}: the fit failed."))
    chi2, n_res = float(2 * best.cost), best.fun.size
    cov = None
    try:
        _, sv, vt = np.linalg.svd(best.jac, full_matrices=False)
        if sv[-1] > sv[0] * 1e-12:
            cov = (vt.T / sv ** 2) @ vt * max(1.0, chi2 / max(n_res - len(free), 1))
    except np.linalg.LinAlgError:
        pass
    values = {**base, **dict(zip(free, map(float, best.x)))}
    if stage is None:
        stage = T("全部放開", "all free")
    return MapFit(model, stage, names, free, values, cov, chi2, n_res, bool(best.success))


# --------------------------------------------------------------------------
# Single-YIG fit (LR only: YIG 2 at the node is invisible on its own)
# --------------------------------------------------------------------------
@dataclass
class SingleFit:
    f1: float
    g1: float
    k1: float
    A: float
    phi: float
    tau: float
    chi2_red: float
    entry: int
    f_ref: float = 0.0


def fit_single(f, s, sigma, entry, f_ref, f1_hint, gamma_hint) -> SingleFit:
    """S = A e^{iφ} e^{−i2π(f−f_ref)τ} (x + iγ1 − 2iκ1)/(x + iγ1 + 2iκ1), f1 within ±3Γ of the hint."""
    r = smooth(np.abs(s) ** 2, 7)
    wings = np.abs(f - f1_hint) > 5 * gamma_hint
    if wings.sum() < 10:
        wings = np.ones_like(f, bool)
    base = float(np.median(r[wings]))
    near = np.abs(f - f1_hint) <= 3 * gamma_hint
    i0 = int(np.flatnonzero(near)[np.argmin(r[near])]) if near.any() else int(np.argmin(r))
    depth = np.sqrt(max(r[i0], 0) / max(base, 1e-12))
    phi0 = float(np.angle(np.mean(s[wings])))

    def residual(x):
        checkpoint()
        f1, g1_, k1_, A, phi, tau = x
        xx = f - f1
        m = background(f, A, phi, tau, f_ref) * (xx + 1j * g1_ - 2j * k1_) / (xx + 1j * g1_ + 2j * k1_)
        d = (s - m) / sigma
        return np.concatenate([d.real, d.imag])

    best = None
    lo = [f1_hint - 3 * gamma_hint, 1e-6, 1e-6, 1e-6, -4 * np.pi, -1]
    hi = [f1_hint + 3 * gamma_hint, np.inf, np.inf, np.inf, 4 * np.pi, 1]
    for total in (gamma_hint, 1.5 * gamma_hint, 0.75 * gamma_hint):
        for sign in (+1, -1):
            diff = sign * depth * total
            g1, k1 = max((total + diff) / 2, 1e-4), max((total - diff) / 4, 1e-4)
            for f_start in {f1_hint, float(f[i0])}:
                x0 = np.clip([f_start, g1, k1, np.sqrt(base), phi0, 0.0], np.array(lo) + 1e-9, np.array(hi) - 1e-9)
                sol = least_squares(residual, x0, bounds=(lo, hi), x_scale="jac", max_nfev=1000)
                if best is None or sol.cost < best.cost:
                    best = sol
    return SingleFit(*map(float, best.x), float(2 * best.cost / max(2 * f.size - 6, 1)), entry, float(f_ref))


# --------------------------------------------------------------------------
# EP location and scaling
# --------------------------------------------------------------------------
def _zp(p, model, delta):
    delta = np.asarray(delta, float)
    return zeros_poles(p["f1"], p["f1"] + delta, p["g1"], p["g2"], p["k1"], p["k2"], *phases(model, p))


def locate_ep(p, model, lo, hi) -> float:
    """Δ21 where the two zeros come closest (the EP when they merge)."""
    grid = np.linspace(lo, hi, 801)
    z, _ = _zp(p, model, grid)
    i = int(np.argmin(np.abs(z[1] - z[0])))
    a, b = grid[max(i - 1, 0)], grid[min(i + 1, grid.size - 1)]
    if b <= a:
        return float(grid[i])

    def split(d):
        checkpoint()
        zz, _ = _zp(p, model, [d])
        return float(abs(zz[1, 0] - zz[0, 0]))

    return float(minimize_scalar(split, bounds=(a, b), method="bounded").x)


def sqrt_scaling(delta, split, cfg) -> dict:
    """Fit split ∝ |Δ|^α and compare with α = 1 (ΔAIC on log residuals)."""
    ok = (delta > 0) & (split > 0) & np.isfinite(split)
    x, y = np.log(delta[ok]), np.log(split[ok])
    if x.size < 4:
        return {"alpha": np.nan, "alpha_err": np.nan, "d_aic": np.nan, "n": int(x.size)}
    coef, cov = np.polyfit(x, y, 1, cov=True)
    rss_free = float(np.sum((np.polyval(coef, x) - y) ** 2))
    b1 = float(np.mean(y - x))
    rss_one = float(np.sum((x + b1 - y) ** 2))
    n = x.size
    aic_free = n * np.log(max(rss_free / n, 1e-300)) + 4
    aic_one = n * np.log(max(rss_one / n, 1e-300)) + 2
    return {"alpha": float(coef[0]), "alpha_err": float(np.sqrt(cov[0, 0])), "d_aic": float(aic_one - aic_free),
            "n": int(n), "intercept": float(coef[1])}


def kappa_scale(p, model) -> float:
    return float(p["k1"] if model == "LR" else np.sqrt(p["k1"] * p["k2"]))


# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------
@dataclass
class EigenTrack:
    delta: np.ndarray
    zeros: np.ndarray
    poles: np.ndarray


@dataclass
class MapResult:
    data: MapData
    geometry: str
    single: SingleFit | None
    calibration: Calibration
    constrained: MapFit | None
    full: MapFit
    comparison: dict[str, MapFit]
    general_phases: dict
    delta_ep: float
    delta_trace: float
    track: EigenTrack
    sqrt_fit: dict
    checks: list[Check]
    conditions: list[dict]
    overall: str
    conclusion: str
    current_ep: float
    bootstrap: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    ep_entry: int = -1          # measured trace nearest the fitted EP


# --------------------------------------------------------------------------
# Preparation, starting points and calibration
# --------------------------------------------------------------------------
def prepare_map(f_mhz, current, s, noise: Noise, cfg: CPAEPConfig, centre, half_width) -> MapData:
    keep_f = np.abs(f_mhz - centre) <= half_width
    if keep_f.sum() < 20:
        keep_f = np.ones_like(f_mhz, bool)
    f, sub = f_mhz[keep_f], s[keep_f]
    step_f = step_i = 1
    while (f.size // step_f) * (current.size // step_i) > cfg.map_max_points:
        if f.size // step_f >= current.size // step_i:
            step_f += 1
        else:
            step_i += 1
    return MapData(f[::step_f], current[::step_i], sub[::step_f, ::step_i], noise.sigma_c, float(np.mean(f)))


def ep_starts(geometry, f0, gamma, bg):
    """Starting points at the symmetric EP of each geometry, from the §4 zero f0 and pole scale Γ.

    LR: double zero at f1, double pole at f1 − 2iκ1 → κ1 = Γ/2, γ1 = γ2 = g = κ1 (κ2 = κ1/4).
    LA: γj = 2κj and κ1 = κ2 = Γ/4 put the zeros at (f1 + f2)/2 with a double pole −4iκ;
        |Δ21| = 4κ = Γ.  Both signs of Δ21 are tried.
    """
    if geometry == "LR":
        k = gamma / 2
        # 2026-12-13: as many starts as LA (2 × 3). The second is a general (asymmetric) CPA EP that still meets
        # 2κ1 = γ1 + γ2 and g = 2√(κ1κ2) = γ2: γ1 = 0.5κ1, γ2 = 1.5κ1, κ2 = 0.5625κ1.
        return [dict(bg, f1=f0, g1=k, g2=k, k1=k, k2=k / 4, delta=0.0),
                dict(bg, f1=f0, g1=0.5 * k, g2=1.5 * k, k1=k, k2=0.5625 * k, delta=0.0)]
    k = gamma / 4
    return [dict(bg, f1=f0 - sgn * 2 * k, g1=2 * k, g2=2 * k, k1=k, k2=k, delta=sgn * 4 * k) for sgn in (+1, -1)]


def grid_calibration(data: MapData, p0: dict, model: str, current_ep: float, delta_ep: float) -> Calibration:
    """c on a log grid (both signs) with f2(I_ep) = f1 + Δ*, minimising the |S| misfit."""
    scale = p0["g1"] + 2 * p0["k1"]
    span_i = float(np.ptp(data.current)) or 1.0
    mags = np.geomspace(0.5 * scale / span_i, 500 * scale / span_i, 120)
    best = (np.inf, mags[0])
    for c in np.concatenate([mags, -mags]):
        checkpoint()
        p = dict(p0, c=c, f_off=p0["f1"] + delta_ep - c * current_ep)
        m = model_map(p, data.f, data.current, model, data.f_ref)
        chi = float(np.sum((np.abs(data.s) - np.abs(m)) ** 2))
        if chi < best[0]:
            best = (chi, c)
    c = float(best[1])
    return Calibration(c, p0["f1"] + delta_ep - c * current_ep, source=T("二維圖 χ² 格點搜尋", "χ² grid search on the 2D map"))


def dip_calibration(f_mhz, current, s, cfg: CPAEPConfig, centre, half_width):
    """f2(I) from the measured dips: Re(z1 + z2) = Re tr H_RZ = f1 + f2 (the self-energy shifts
    vanish at node/antinode), so on traces with two dips  dip1 + dip2 = c·I + (f1 + f_off).

    Returns (c, intercept, R², number of traces) or None when the dips do not give a clean line.
    """
    from .merging import detect_dips

    r = np.abs(s) ** 2
    rows = []
    for j in range(current.size):
        d = detect_dips(f_mhz, r[:, j], cfg, centre, half_width)
        if d.size == 2:
            rows.append((current[j], d.sum()))
    if len(rows) < 5:
        return None
    x, y = np.array(rows).T
    if np.ptp(x) <= 0:
        return None
    coef = np.polyfit(x, y, 1)
    res = y - np.polyval(coef, x)
    r2 = 1 - res.var() / y.var() if y.var() > 0 else 0.0
    return float(coef[0]), float(coef[1]), float(r2), len(rows)


# --------------------------------------------------------------------------
# Main entry
# --------------------------------------------------------------------------
def analyse_map(f_mhz, current, s, noise: Noise, cfg: CPAEPConfig, calibration: Calibration | None,
                ep_entry: int, f0_hint: float, gamma_hint: float, progress=None) -> MapResult:
    """``f0_hint`` / ``gamma_hint``: the §4 double-zero position and pole scale of the EP trace."""
    say = as_progress(progress)
    warnings: list[str] = []
    if not (np.isfinite(noise.sigma_c) and noise.sigma_c > 0):
        raise ValueError(T("§5 需要複數資料與複數噪聲估計 σ_S。", "§5 needs complex data and a complex noise estimate σ_S."))
    f_mhz, current = np.asarray(f_mhz, float), np.asarray(current, float)
    i_ep = float(current[ep_entry])
    f_ref_all = float(np.mean(f_mhz))
    wings = np.abs(f_mhz - f0_hint) > cfg.far_detuning_gamma * gamma_hint
    if wings.sum() < 10:
        wings = np.ones_like(f_mhz, bool)
    bg = {"A": float(np.median(np.abs(s[wings, ep_entry]))), "phi": float(np.angle(np.mean(s[wings, ep_entry]))),
          "tau": 0.0}
    data = prepare_map(f_mhz, current, s, noise, cfg, f0_hint, (cfg.map_window_gamma + 1) * gamma_hint)

    dips = None
    if calibration is None:
        say("§5 由凹陷位置估計電流→頻率換算（凹陷1 + 凹陷2 = f1 + f2）…", 0.01)
        dips = dip_calibration(f_mhz, current, s, cfg, f0_hint, (cfg.map_window_gamma + 1) * gamma_hint)
        if dips is not None and dips[2] < 0.95:
            dips = None

    candidates = ["LR", "LA"] if cfg.expected_geometry == "auto" else [cfg.expected_geometry]
    fits: dict[str, MapFit] = {}
    cals: dict[str, Calibration] = {}
    for ig, geometry in enumerate(("LR", "LA")):
        say(f"§5 {MODEL_NAMES[geometry]}：EP 假設起點、換算格點搜尋、整體擬合 …", 0.02 + 0.28 * ig)
        best = None
        starts_g = ep_starts(geometry, f0_hint, gamma_hint, bg)
        for js, start in enumerate(starts_g):
            say(None, 0.02 + 0.28 * ig + 0.28 * js / len(starts_g))
            delta = start.pop("delta")
            if calibration is not None:
                cal = calibration
            elif dips is not None:
                c_d, b_d = dips[0], dips[1]
                cal = Calibration(c_d, b_d - start["f1"], source=T(f"凹陷位置追蹤（{dips[3]} 條雙凹陷掃描，R² = {dips[2]:.4f}）",
                                                            f"dip tracking ({dips[3]} two-dip sweeps, R² = {dips[2]:.4f})"))
            else:
                cal = grid_calibration(data, start, geometry, i_ep, delta)
            p0 = dict(start, c=cal.c, f_off=cal.f_off)
            trial = fit_model(data, geometry, p0,
                              starts=[p0, dict(p0, k2=p0["k2"] * 2), dict(p0, k2=p0["k2"] / 2)])
            if best is None or trial.chi2 < best[0].chi2:
                best = (trial, cal)
        fits[geometry], cals[geometry] = best
    if calibration is None and dips is None:
        warnings.append(T("凹陷位置追蹤不可靠（雙凹陷掃描太少或不成直線），換算係數改由二維圖格點搜尋估計，"
                          "並在擬合中於 ±50% 內微調；若有單顆 YIG 2 的 f–I 量測，請在介面輸入。",
                          "Dip tracking is unreliable (too few two-dip sweeps or not on a line); the conversion comes from a "
                          "grid search on the 2D map and is refined within ±50 % in the fit. If you have an f–I measurement "
                          "of YIG 2 alone, enter it in the panel."))
    elif calibration is None:
        warnings.append(T(f"換算係數由凹陷位置追蹤得到（c = {dips[0]:.5g} MHz/單位，{dips[3]} 條、R² = {dips[2]:.4f}），"
                          "並在擬合中於 ±50% 內微調。",
                          f"The conversion comes from dip tracking (c = {dips[0]:.5g} MHz/unit, {dips[3]} sweeps, "
                          f"R² = {dips[2]:.4f}) and is refined within ±50 % in the fit."))
    geometry = min(candidates, key=lambda g: fits[g].aic)
    full = fits[geometry]

    say("§5 無耦合模型與位置相位自由模型 …", 0.58)
    comparison = {"LR": fits["LR"], "LA": fits["LA"],
                  "none": fit_model(data, "none", dict(full.values), stage=T("無耦合", "no coupling"))}
    say(None, 0.63)
    gen_starts = []
    for g in (geometry, "LA" if geometry == "LR" else "LR"):
        ph1, ph2 = GEOMETRIES[g]
        gen_starts += [dict(fits[g].values, ph1=ph1, ph2=ph2),
                       dict(fits[g].values, ph1=ph1 + 0.15, ph2=ph2 - 0.15)]
    comparison["general"] = fit_model(data, "general", gen_starts[0], stage=T("φ1、φ2 自由", "φ1, φ2 free"), starts=gen_starts)

    # Stage A (spec §5.1): fix what independent information provides.
    single = None
    if geometry == "LR":
        far = max((0, current.size - 1), key=lambda j: abs(current[j] - i_ep))
        say(f"§5.1 單顆 YIG 1 擬合（第 {far + 1} 條）與第一階段（固定 γ1、κ1、c）…", 0.74)
        single = fit_single(f_mhz, s[:, far], noise.sigma_c, far, f_ref_all, f0_hint, gamma_hint)
        detuned = abs(cals[geometry](current[far]) - cals[geometry](i_ep))
        if detuned <= cfg.far_detuning_gamma * gamma_hint or abs(single.f1 - f0_hint) >= gamma_hint:
            warnings.append(T(f"單顆擬合的端點掃描只失諧 {detuned:.3g} MHz（需 > {cfg.far_detuning_gamma:g}Γ̂）或 f1 偏離 §4 的 f0："
                              "第一階段固定的 γ1、κ1 可能受 YIG 2 影響。",
                              f"The end sweep used for the single fit is only {detuned:.3g} MHz detuned (needs > "
                              f"{cfg.far_detuning_gamma:g}Γ̂) or f1 is off the §4 f0: γ1, κ1 fixed in stage one may be "
                              "affected by YIG 2."))
        init = dict(full.values, g1=single.g1, k1=single.k1)
        constrained = fit_model(data, "LR", init, fixed=("g1", "k1", "c"), stage=T("固定 γ1, κ1, c", "γ1, κ1, c fixed"),
                                starts=[init, dict(init, k2=init["k2"] * 2)])
    else:
        warnings.append(T("LA（RSMEP）中兩顆 YIG 都會輻射，端點掃描不是單顆 YIG，無法獨立取得 γ、κ；"
                          "第一階段只固定換算係數 c。",
                          "In LA (RSMEP) both YIGs radiate, so the end sweep is not a single YIG and γ, κ cannot be "
                          "obtained on their own; stage one fixes only the conversion c."))
        say("§5.1 第一階段（固定 c）…", 0.74)
        constrained = fit_model(data, "LA", full.values, fixed=("c",), stage=T("固定 c", "c fixed"), starts=[full.values])

    say("§5.3–5.4 零點、極點、EP 位置與條件 …", 0.8)
    p = full.values
    delta_data = p["c"] * current + p["f_off"] - p["f1"]
    lo, hi = float(delta_data.min()), float(delta_data.max())
    # The measured trace nearest an EP is the one whose fitted zeros are closest
    # together (RSMEP has EPs on both sides, ±4√(κ1κ2)).
    zd, _ = _zp(p, geometry, delta_data)
    ep_entry_fit = int(np.argmin(np.abs(zd[1] - zd[0])))
    step = float(np.median(np.abs(np.diff(np.sort(delta_data))))) if current.size > 1 else 1.0
    centre = float(delta_data[ep_entry_fit])
    delta_ep = locate_ep(p, geometry, max(lo, centre - 2 * step), min(hi, centre + 2 * step))
    i_ep = float(current[ep_entry_fit])
    delta_trace = float(p["c"] * i_ep + p["f_off"] - p["f1"])
    grid = np.linspace(lo, hi, 401)
    z, pol = _zp(p, geometry, grid)
    ks = kappa_scale(p, geometry)
    offsets = np.geomspace(1e-3 * ks, cfg.sqrt_range_kappa * ks, 60)
    splits, pole_splits = [], []
    for sign in (+1, -1):
        zz, pp = _zp(p, geometry, delta_ep + sign * offsets)
        splits.append(np.abs(zz[1] - zz[0]))
        pole_splits.append(np.abs(pp[1] - pp[0]))
    split, pole_split = np.mean(splits, axis=0), np.mean(pole_splits, axis=0)
    sq, sq_poles = sqrt_scaling(offsets, split, cfg), sqrt_scaling(offsets, pole_split, cfg)

    boot = {}
    if cfg.map_bootstrap > 0:
        say(f"二維 bootstrap（B = {cfg.map_bootstrap}）…", 0.83)
        boot = _bootstrap(data, full, cfg, progress=say.sub(0.83, 0.99))

    gen = comparison["general"]
    gen_ph = {"ph1": gen.values["ph1"] % np.pi, "ph2": gen.values["ph2"] % np.pi,
              "err1": gen.error("ph1"), "err2": gen.error("ph2"), "d_aic": full.aic - gen.aic}
    checks, conditions, overall, conclusion = _judge(geometry, full, comparison, gen_ph, delta_ep, i_ep,
                                                     sq, sq_poles, cfg, boot)
    return MapResult(data, geometry, single, cals[geometry], constrained, full, comparison, gen_ph,
                     delta_ep, delta_trace, EigenTrack(grid, z, pol),
                     {"zeros": sq, "poles": sq_poles, "delta": offsets, "split": split, "pole_split": pole_split},
                     checks, conditions, overall, conclusion,
                     float((p["f1"] + delta_ep - p["f_off"]) / p["c"]), boot, warnings, ep_entry_fit)


def geometry_reading(m: "MapResult") -> str:
    """What the report says about the geometry (2026-12-13): the plain name only when the comparison passed,
    otherwise "closest to …, not decided", or the off-node LR reading."""
    kind = T("LR（CPAEP）", "LR (CPAEP)") if m.geometry == "LR" else T("LA（RSMEP）", "LA (RSMEP)")
    row = next((c for c in m.checks if c.item.startswith(("配置判讀", "Geometry reading"))), None)
    if row is not None and row.verdict != PASS and row.note:
        return T("無法判定：", "not decided: ") + row.note
    if m.checks and m.checks[0].verdict != PASS:
        return T(f"最接近 {kind}，但 LR／LA 無法明確區分", f"closest to {kind}, but LR / LA not clearly told apart")
    return kind


def _bootstrap(data: MapData, fit: MapFit, cfg, progress=None) -> dict:
    rng = np.random.default_rng(cfg.seed + 7)
    model = model_map(fit.values, data.f, data.current, fit.model, data.f_ref)
    flat = ((data.s - model) / data.sigma).ravel()
    samples = []
    tick = as_progress(progress)
    for b in range(cfg.map_bootstrap):
        tick(f"二維 bootstrap {b + 1}/{cfg.map_bootstrap} …", b / cfg.map_bootstrap)
        pick = rng.integers(0, flat.size, flat.size)
        sim = MapData(data.f, data.current, model + data.sigma * flat[pick].reshape(model.shape), data.sigma, data.f_ref)
        try:
            samples.append(fit_model(sim, fit.model, fit.values, starts=[fit.values]).values)
        except RuntimeError:
            continue
    return {"_samples": samples}


def _wrap_pi(x):
    """Distance between two phases modulo π (positions repeat every half wavelength)."""
    return float(abs((x + np.pi / 2) % np.pi - np.pi / 2))


def _judge(geometry, full, comparison, gen_ph, delta_ep, i_ep, sq, sq_poles, cfg, boot):
    checks: list[Check] = []
    p = full.values
    other = "LA" if geometry == "LR" else "LR"
    raw_other = comparison[other].aic - full.aic
    raw_none = comparison["none"].aic - full.aic
    # 2026-12-13: with χ²_red ≫ 1 the raw ΔAIC is inflated by the systematic misfit; compare it after dividing
    # by χ²_red (a quasi-AIC), so a model that is only "less wrong" in one corner no longer passes.
    scale = max(1.0, float(full.chi2_red)) if getattr(cfg, "map_aic_scale_by_reduced_chi2", True) else 1.0
    d_other, d_none = raw_other / scale, raw_none / scale
    ok = d_other >= cfg.map_aic_pass and d_none >= cfg.map_aic_pass
    if cfg.expected_geometry != "auto" and d_other < -cfg.map_aic_pass:
        verdict = FAIL
    else:
        verdict = PASS if ok else INCONCLUSIVE
    scaled = (T(f"（原始 {raw_other:.1f}、{raw_none:.1f}，已 ÷ χ²_red = {scale:.3g}）",
                f" (raw {raw_other:.1f}, {raw_none:.1f}, divided by χ²_red = {scale:.3g})") if scale > 1 else "")
    checks.append(Check(T(f"模型比較（選定 {geometry}）", f"Model comparison ({geometry} chosen)"),
                        T(f"ΔAIC({other} − {geometry}) = {d_other:.1f}；ΔAIC(無耦合 − {geometry}) = {d_none:.1f}",
                          f"ΔAIC({other} − {geometry}) = {d_other:.1f}; ΔAIC(no coupling − {geometry}) = {d_none:.1f}")
                        + scaled,
                        T(f"兩者都 ≥ {cfg.map_aic_pass:g}", f"both ≥ {cfg.map_aic_pass:g}")
                        + ("" if cfg.expected_geometry == "auto"
                           else T(f"；預期配置 {cfg.expected_geometry}", f"; expected geometry {cfg.expected_geometry}")),
                        verdict, T("自動模式：LR、LA 取 AIC 較小者", "automatic: the lower AIC of LR and LA")
                        if cfg.expected_geometry == "auto" else ""))

    ref1, ref2 = (v % np.pi for v in GEOMETRIES[geometry])
    dev1, dev2 = _wrap_pi(gen_ph["ph1"] - ref1), _wrap_pi(gen_ph["ph2"] - ref2)
    tol = 0.1 * np.pi
    pos_ok = ((dev1 <= max(tol, 2 * gen_ph["err1"]) and dev2 <= max(tol, 2 * gen_ph["err2"]))
              or gen_ph["d_aic"] / scale < cfg.map_aic_pass)
    # 2026-12-13: which ideal geometry the data really follow.
    #  - the φ-free fit says where YIG 2 sits: nearer a node (φ2 ≡ 0 mod π) is the LR side, nearer an antinode
    #    (π/2) the LA side;
    #  - when that fit is clearly better than the chosen ideal geometry (ΔAIC ÷ its own χ²_red ≥ 10) and YIG 2 is
    #    more than 0.1π off the ideal place, neither ideal LR nor ideal LA describes the map;
    #  - LA chosen while YIG 2 sits on the LR side (narrow win, or ideal LA not adequate) → off-node LR.
    gen_fit = comparison.get("general")
    free_scale = max(1.0, float(gen_fit.chi2_red)) if gen_fit is not None else scale
    d_free = gen_ph["d_aic"] / free_scale
    node_dist, antinode_dist = _wrap_pi(gen_ph["ph2"]), _wrap_pi(gen_ph["ph2"] - np.pi / 2)
    lean = "LR" if node_dist < antinode_dist else "LA"
    off_ideal = d_free >= cfg.map_aic_pass and max(dev1, dev2) > tol
    reading_on = getattr(cfg, "map_offnode_reading", True)
    offnode_lr = reading_on and geometry == "LA" and lean == "LR" and (d_other < cfg.map_aic_pass or off_ideal)
    general_position = reading_on and off_ideal and not offnode_lr
    checks.append(Check(T("YIG 位置相位（φ 自由擬合）", "YIG position phases (φ free fit)"),
                        T(f"φ1 = {gen_ph['ph1'] / np.pi:.3f}π，φ2 = {gen_ph['ph2'] / np.pi:.3f}π（{geometry} 理想值 "
                          f"{ref1 / np.pi:.2f}π、{ref2 / np.pi:.2f}π，以 π 為週期）；ΔAIC({geometry} − 自由) = {gen_ph['d_aic']:.1f}",
                          f"φ1 = {gen_ph['ph1'] / np.pi:.3f}π, φ2 = {gen_ph['ph2'] / np.pi:.3f}π ({geometry} ideal "
                          f"{ref1 / np.pi:.2f}π, {ref2 / np.pi:.2f}π, period π); ΔAIC({geometry} − free) = {gen_ph['d_aic']:.1f}"),
                        T(f"偏離 ≤ 0.1π（或 2σ），或兩者 ΔAIC < {cfg.map_aic_pass:g}",
                          f"off by ≤ 0.1π (or 2σ), or ΔAIC between them < {cfg.map_aic_pass:g}"),
                        PASS if pos_ok else WARN, "" if pos_ok else T("位置偏離理想 node/antinode，理想模型只是近似",
                                                                      "positions are off the ideal node / antinode; the ideal model is an approximation")))
    lean_name = T("LR（CPAEP）", "LR (CPAEP)") if lean == "LR" else T("LA（RSMEP）", "LA (RSMEP)")
    if offnode_lr:
        reading_note = T("比較像 YIG 2 偏離 node 的 LR（CPAEP），不能判定為 RSMEP",
                         "looks like LR (CPAEP) with YIG 2 off its node, not RSMEP")
    elif general_position:
        reading_note = T(f"YIG 位置偏離理想 LR／LA 配置，比較接近 {lean_name}；不能判定為理想的 CPAEP 或 RSMEP",
                         f"the YIG positions are off the ideal LR / LA geometries, closer to {lean_name}; "
                         "neither ideal CPAEP nor ideal RSMEP can be claimed")
    else:
        reading_note = ""
    checks.append(Check(T("配置判讀：YIG 2 靠近 node 還是 antinode", "Geometry reading: YIG 2 nearer a node or an antinode"),
                        T(f"φ2 離 node {node_dist / np.pi:.3f}π、離 antinode {antinode_dist / np.pi:.3f}π；"
                          f"ΔAIC({other} − {geometry}) = {d_other:.1f}；ΔAIC({geometry} − φ自由) = {d_free:.1f}"
                          f"（÷ χ²_red = {free_scale:.3g}）",
                          f"φ2 is {node_dist / np.pi:.3f}π from a node, {antinode_dist / np.pi:.3f}π from an antinode; "
                          f"ΔAIC({other} − {geometry}) = {d_other:.1f}; ΔAIC({geometry} − φ free) = {d_free:.1f} "
                          f"(÷ χ²_red = {free_scale:.3g})"),
                        T(f"φ2 在選定配置那一側，且理想配置夠用（ΔAIC(理想 − φ自由) < {cfg.map_aic_pass:g} 或偏離 ≤ 0.1π）",
                          f"φ2 on the chosen geometry's side and the ideal geometry adequate (ΔAIC(ideal − φ free) "
                          f"< {cfg.map_aic_pass:g} or off by ≤ 0.1π)"),
                        WARN if (offnode_lr or general_position) else PASS, reading_note))

    z, pol = _zp(p, geometry, [delta_ep])
    z, pol = z[:, 0], pol[:, 0]
    gamma_p = float(-np.mean(pol.imag))
    zsplit = abs(z[1] - z[0])
    zero_ok = (gamma_p > 0 and zsplit < cfg.zero_im_ratio * gamma_p
               and np.all(np.abs(z.imag) < cfg.zero_im_ratio * gamma_p))
    checks.append(Check(T(f"零點在實軸合併（Δ* = {delta_ep:.3g} MHz）", f"Zeros merge on the real axis (Δ* = {delta_ep:.3g} MHz)"),
                        T(f"|z1 − z2| = {zsplit:.3g}，Im z = {z.imag[0]:.3g}、{z.imag[1]:.3g} MHz（Γp = {gamma_p:.3g}）",
                          f"|z1 − z2| = {zsplit:.3g}, Im z = {z.imag[0]:.3g}, {z.imag[1]:.3g} MHz (Γp = {gamma_p:.3g})"),
                        T(f"|z1 − z2| 與 |Im z| 都 < {cfg.zero_im_ratio:g}Γp", f"|z1 − z2| and |Im z| both < {cfg.zero_im_ratio:g}Γp"),
                        PASS if zero_ok else WARN,
                        T("Δ* 為兩零點最接近處；理論上 LR 在 0，LA 在 ±4√(κ1κ2)",
                          "Δ* is where the zeros come closest; in theory 0 for LR, ±4√(κ1κ2) for LA")))
    psplit = abs(pol[1] - pol[0])
    name, fn = pole_merge_condition(geometry)
    checks.append(Check(T("極點是否也合併（資訊，不影響判斷）", "Do the poles merge too (information only)"),
                        f"|p1 − p2| = {psplit:.3g} MHz{T('；', '; ')}{name} = {fn(p):.3g}",
                        T("合併 → 非一般（對稱）點；分開 → 一般 EP，兩者都算 EP",
                          "merged → non-generic (symmetric) point; apart → generic EP; both are EPs"), PASS,
                        T("非一般（極點也合併）", "non-generic (poles merge too)") if psplit < cfg.pole_merge_ratio * gamma_p
                        else T("一般（極點分開）", "generic (poles apart)")))
    sep = float(np.min(np.abs(z[:, None] - pol[None, :])))
    checks.append(Check(T("零點與極點分離", "Zeros apart from poles"),
                        T(f"最小距離 = {sep:.3g} MHz（Γp = {gamma_p:.3g}）", f"closest distance = {sep:.3g} MHz (Γp = {gamma_p:.3g})"),
                        T("> 0.5Γp（沒有 pole–zero 相消）", "> 0.5Γp (no pole–zero cancellation)"), PASS if sep > 0.5 * gamma_p else FAIL))
    a, tol_a = cfg.sqrt_alpha
    alpha = sq["alpha"]
    sqrt_ok = np.isfinite(alpha) and abs(alpha - a) <= tol_a and sq["d_aic"] >= cfg.sqrt_aic_min
    checks.append(Check(T("EP 根號行為（零點分裂 ∝ |Δ21 − Δ*|^α）", "EP square-root behaviour (zero splitting ∝ |Δ21 − Δ*|^α)"),
                        T(f"α = {alpha:.3f} ± {sq['alpha_err']:.2g}；ΔAIC(α=1 − 自由) = {sq['d_aic']:.1f}",
                          f"α = {alpha:.3f} ± {sq['alpha_err']:.2g}; ΔAIC(α=1 − free) = {sq['d_aic']:.1f}"),
                        T(f"α = {a:g} ± {tol_a:g} 且 ΔAIC ≥ {cfg.sqrt_aic_min:g}", f"α = {a:g} ± {tol_a:g} and ΔAIC ≥ {cfg.sqrt_aic_min:g}"),
                        PASS if sqrt_ok else WARN,
                        T(f"極點 α = {sq_poles['alpha']:.3f}；由擬合參數計算", f"poles α = {sq_poles['alpha']:.3f}; from the fitted parameters")))

    conditions, worst = [], PASS
    samples = boot.get("_samples", [])
    for cname, cfn in ep_conditions(geometry).items():
        def scalar(v, cfn=cfn):
            return float(cfn(v, v["c"] * i_ep + v["f_off"] - v["f1"]))

        value = scalar(p)
        s_jac = full.derived_sigma(scalar)
        s_boot = float(np.std([scalar({**p, **smp}) for smp in samples], ddof=1)) if len(samples) >= 5 else float("nan")
        sigma = np.nanmax([s_jac, s_boot]) if np.isfinite([s_jac, s_boot]).any() else np.nan
        good = bool(np.isfinite(sigma) and sigma > 0 and abs(value) / sigma < cfg.condition_sigma)
        conditions.append({"條件": cname, "值 (MHz)": value, "σ Jacobian": s_jac, "σ bootstrap": s_boot,
                           "|值|/σ": abs(value) / sigma if np.isfinite(sigma) and sigma > 0 else np.nan,
                           "相對偏差（/κ）": value / kappa_scale(p, geometry), "判斷": PASS if good else WARN})
        worst = worst if good else WARN
    label = (T("Δ21 = 0、2κ1 = γ1 + γ2、g = γ2（Wang SM Eq. S26）", "Δ21 = 0, 2κ1 = γ1 + γ2, g = γ2 (Wang SM Eq. S26)")
             if geometry == "LR"
             else T("γ1 = 2κ1、γ2 = 2κ2、|Δ21| = 4√(κ1κ2)（Braiding Eq. 6）", "γ1 = 2κ1, γ2 = 2κ2, |Δ21| = 4√(κ1κ2) (Braiding Eq. 6)"))
    checks.append(Check(T(f"EP 條件：{label}", f"EP conditions: {label}"),
                        T("；", "; ").join(f"{c['條件']}: {c['值 (MHz)']:.3g}" for c in conditions),
                        T(f"|差|/σ < {cfg.condition_sigma:g}（σ 取 Jacobian 與 bootstrap 較大者）",
                          f"|difference|/σ < {cfg.condition_sigma:g} (σ is the larger of Jacobian and bootstrap)"), worst,
                        T("Δ21 取最接近 EP 的那條量測掃描", "Δ21 from the measured sweep closest to the EP")))

    zero_check = next(c for c in checks if c.item.startswith(("零點在實軸合併", "Zeros merge on the real axis")))
    overall = max((checks[0].verdict, zero_check.verdict), key=lambda v: _RANK[v])
    if offnode_lr or general_position:
        overall = max((overall, INCONCLUSIVE), key=lambda v: _RANK[v])
    kind = T("LR（CPAEP）", "LR (CPAEP)") if geometry == "LR" else T("LA（RSMEP）", "LA (RSMEP)")
    if offnode_lr:
        conclusion = T(f"LA 只勉強勝出（ΔAIC(LR − LA) = {d_other:.1f} < {cfg.map_aic_pass:g}），而位置相位自由的擬合"
                       f"顯示 YIG 2 靠近 node（離 node {node_dist / np.pi:.2f}π）：比較像 YIG 2 稍微偏離 node 的 "
                       "LR（CPAEP），不能判定為 RSMEP。下方的零點、EP 條件仍以 LA 模型計算，只供參考。",
                       f"LA wins only narrowly (ΔAIC(LR − LA) = {d_other:.1f} < {cfg.map_aic_pass:g}) and the φ-free fit "
                       f"puts YIG 2 near a node ({node_dist / np.pi:.2f}π away): this looks like LR (CPAEP) with YIG 2 "
                       "slightly off its node, not RSMEP. The zeros and EP conditions below still use the LA model "
                       "and are for reference only.")
    elif general_position:
        conclusion = T(f"位置相位自由的擬合明顯比理想 {geometry} 好（ΔAIC = {d_free:.1f}，已 ÷ χ²_red），YIG 2 離 node "
                       f"{node_dist / np.pi:.2f}π、離 antinode {antinode_dist / np.pi:.2f}π：兩顆 YIG 不在理想的 node／antinode，"
                       f"比較接近 {lean_name}，但不能判定為理想的 CPAEP 或 RSMEP。下方的零點與 EP 條件以 {geometry} 計算，只供參考。",
                       f"The φ-free fit is clearly better than ideal {geometry} (ΔAIC = {d_free:.1f} after ÷ χ²_red); YIG 2 is "
                       f"{node_dist / np.pi:.2f}π from a node and {antinode_dist / np.pi:.2f}π from an antinode: the YIGs are "
                       f"not at an ideal node / antinode, closer to {lean_name}, but neither ideal CPAEP nor ideal RSMEP can "
                       f"be claimed. The zeros and EP conditions below use {geometry} and are for reference only.")
    elif overall == PASS:
        conclusion = T(f"整張圖最符合 {kind}：ΔAIC({other}) = {d_other:.1f}、ΔAIC(無耦合) = {d_none:.1f}；"
                       f"兩零點在 Δ21 = {delta_ep:.3g} MHz 於實軸合併（EP）。",
                       f"The whole map fits {kind} best: ΔAIC({other}) = {d_other:.1f}, ΔAIC(no coupling) = {d_none:.1f}; "
                       f"the two zeros merge on the real axis at Δ21 = {delta_ep:.3g} MHz (EP).")
    elif overall == FAIL:
        conclusion = T(f"整張圖不符合預期的 {cfg.expected_geometry}（{other} 明顯較佳）。",
                       f"The map does not fit the expected {cfg.expected_geometry} ({other} is clearly better).")
    else:
        conclusion = T(f"整張圖最接近 {kind}，但模型比較或零點合併的證據不足。",
                       f"The map is closest to {kind}, but the model comparison or the zero merging is not conclusive.")
    bad = [c.item for c in checks[1:] if c.verdict != PASS]
    if bad:
        conclusion += T(" 未通過：" + "、".join(bad) + "。", " Not passed: " + ", ".join(bad) + ".")
    if full.chi2_red > 100:
        conclusion += T(f" 注意：最佳模型的 χ²_red = {full.chi2_red:.3g}，與資料仍有系統偏差（噪聲 σ_S 很小時，"
                        "幾 % 的偏差就會如此），因此 §5 的 EP 位置與條件數值只能當近似；"
                        "§4 的掃描選擇不會被這個不可靠的 EP 位置改掉。",
                        f" Note: the best model has χ²_red = {full.chi2_red:.3g}, so it still deviates systematically "
                        "from the data (with a very small noise σ_S a few % is enough); the §5 EP position and condition "
                        "values are approximate, and this unreliable EP position does not change the §4 sweep choice.")
    return checks, conditions, overall, conclusion
