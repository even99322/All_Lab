# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/cpaep/fit_quartic.py 複製，請勿直接修改。
"""Spec §4: |S|² vs δ quartic-law analysis on one trace.

Pipeline (fixed order, every window reported):
  1. initial guesses from the smoothed trace;
  2. preliminary n = 4 fit → Γ̂, f̂0;  noise re-estimated from |δ| > 5Γ̂;
  3. for each k in config.window_k: n = 2, n = 4 and free-n fits
     (≥ 20 random starts each) plus a χ²(n) profile;
  4. residual bootstrap on the reference window;
  5. optional complex m = 1 / m = 2 fit;
  6. §4.6 verdict table.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import norm

from .config import CPAEPConfig
from .models import complex_family, half_power_detuning, power_family
from .preprocess import Noise, estimate_noise, smooth
from .progress import as_progress, checkpoint
from .report_lang import BiDict, T

PARAMS = ("f0", "Gamma", "sr", "q", "n", "B0", "b1", "F")
MODEL_LABEL = BiDict({"n2": ("n = 2（普通 CPA）", "n = 2 (ordinary CPA)"), "n4": ("n = 4（CPAEP）", "n = 4 (CPAEP)"),
                      "free": ("n 自由", "n free")})
PASS, WARN, FAIL, INCONCLUSIVE = "PASS", "WARN", "FAIL", "INCONCLUSIVE"
_RANK = {PASS: 0, WARN: 1, INCONCLUSIVE: 2, FAIL: 3}


# --------------------------------------------------------------------------
# Result containers
# --------------------------------------------------------------------------
@dataclass
class PowerFit:
    model: str                       # "n2" | "n4" | "free"
    values: dict[str, float]
    errors: dict[str, float]
    chi2: float
    n_points: int
    n_params: int
    success: bool
    starts_total: int = 0
    starts_agree: int = 0
    unique: bool = True
    residual: np.ndarray | None = None   # whitened residuals on the fit window

    @property
    def dof(self) -> int:
        return max(self.n_points - self.n_params, 1)

    @property
    def chi2_red(self) -> float:
        return self.chi2 / self.dof

    @property
    def aic(self) -> float:
        return self.chi2 + 2 * self.n_params

    @property
    def bic(self) -> float:
        return self.chi2 + self.n_params * np.log(self.n_points)

    def predict(self, f):
        v = self.values
        return power_family(f, v["f0"], v["Gamma"], v["n"], v["B0"], v["b1"], v["F"], v["sr"], v["q"])


@dataclass
class Profile:
    n: np.ndarray
    chi2: np.ndarray
    threshold: float
    ci: tuple[float, float]
    open_low: bool
    open_high: bool
    best_n: float


@dataclass
class WindowResult:
    k: float
    half_width: float                # MHz
    mask: np.ndarray                 # on the full trace
    fits: dict[str, PowerFit]
    profile: Profile | None
    issue: str = ""


@dataclass
class ComplexFit:
    m: int
    values: dict[str, float]
    chi2: float
    n_points: int
    n_params: int = 7
    errors: dict[str, float] = field(default_factory=dict)

    @property
    def z2(self) -> complex:
        return complex(self.values.get("z2r", 0.0), self.values.get("z2i", 0.0))

    @property
    def aic(self) -> float:
        return self.chi2 + 2 * self.n_params


@dataclass
class Check:
    item: str
    value: str
    rule: str
    verdict: str
    note: str = ""


@dataclass
class QuarticResult:
    f_mhz: np.ndarray
    r: np.ndarray
    s: np.ndarray | None
    sigma: np.ndarray
    noise: Noise
    prelim: PowerFit
    windows: list[WindowResult]
    reference: WindowResult
    bootstrap_n: np.ndarray
    bootstrap_ci: tuple[float, float]
    complex_fits: dict[int, ComplexFit]
    checks: list[Check]
    overall: str
    conclusion: str
    dynamic_range_db: float
    floor_ratio: float
    warnings: list[str] = field(default_factory=list)
    trace_label: str = ""
    selection_reason: str = ""


# --------------------------------------------------------------------------
# Fitting primitives
# --------------------------------------------------------------------------
def _pack(values: dict, free: list[str]):
    return np.array([values[name] for name in free], float)


def _fit_once(f, r, sigma, start: dict, free: list[str], fixed: dict, bounds: dict):
    lo = np.array([bounds[name][0] for name in free])
    hi = np.array([bounds[name][1] for name in free])
    x0 = np.clip(_pack(start, free), lo + 1e-12 * (hi - lo), hi - 1e-12 * (hi - lo))

    def residual(x):
        checkpoint()
        v = {**fixed, **dict(zip(free, x))}
        return (r - power_family(f, v["f0"], v["Gamma"], v["n"], v["B0"], v["b1"], v["F"], v["sr"], v["q"])) / sigma

    sol = least_squares(residual, x0, bounds=(lo, hi), x_scale="jac", method="trf",
                        ftol=1e-10, xtol=1e-10, gtol=1e-10, max_nfev=2000)
    return sol


def _errors(sol, free, chi2_red):
    try:
        _, s, vt = np.linalg.svd(sol.jac, full_matrices=False)
        if s[-1] <= s[0] * 1e-12:
            raise np.linalg.LinAlgError
        cov = (vt.T / s ** 2) @ vt * max(1.0, chi2_red)
        return dict(zip(free, np.sqrt(np.maximum(np.diag(cov), 0.0))))
    except np.linalg.LinAlgError:
        return dict.fromkeys(free, float("nan"))


def _bounds(f, guess, cfg):
    span = float(np.ptp(f)) or 1.0
    g = guess["Gamma"]
    return {
        "f0": (float(f.min()), float(f.max())),
        "Gamma": (max(g * 1e-3, 1e-9), g * 100 + span),
        "n": cfg.n_free_bounds,
        "B0": (1e-12, max(10 * guess["B0"], 1e-6)),
        "b1": (-10.0 / span, 10.0 / span),
        "F": (0.0, max(float(np.max(np.abs(guess["B0"]))), 1e-12)),
        "sr": (0.0, 20 * g + span),
        # |q| ≤ q_max keeps both poles ≥ (1 − q_max)Γ below the real axis, so a pole
        # cannot sit on the zero and cancel it (δ⁴/δ² would mimic δ²).
        "q": (-cfg.pole_q_max, cfg.pole_q_max),
    }


def fit_power(f, r, sigma, model: str, guess: dict, cfg: CPAEPConfig, rng: np.random.Generator,
              starts: int | None = None, fixed_n: float | None = None, warm: dict | None = None) -> PowerFit:
    """Multi-start fit of the §4.2 family.  ``model`` n2/n4/free, or ``fixed_n``."""
    n_fixed = {"n2": 2.0, "n4": 4.0}.get(model, fixed_n)
    fixed = {"n": n_fixed} if n_fixed is not None else {}
    if cfg.pole_model == "double":       # spec closed form: one double pole −iΓ
        fixed.update(sr=0.0, q=0.0)
    free = [p for p in PARAMS if p not in fixed]
    bounds = _bounds(f, guess, cfg)
    starts = cfg.multistart if starts is None else starts
    candidates = []
    seeds = [warm] if warm else []
    seeds.append(dict(guess, n=n_fixed or 4.0))
    for _ in range(max(starts - len(seeds), 0)):
        seeds.append({
            "f0": guess["f0"] + rng.normal(0, 0.15) * guess["Gamma"],
            "Gamma": guess["Gamma"] * np.exp(rng.normal(0, 0.5)),
            "n": n_fixed if n_fixed is not None else rng.uniform(1.5, 6.0),
            "B0": guess["B0"] * np.exp(rng.normal(0, 0.1)),
            "b1": rng.normal(0, 0.1) / max(np.ptp(f), 1e-9),
            "F": guess["F"] * rng.uniform(0, 2),
            "sr": abs(rng.normal(0, 0.7)) * guess["Gamma"],
            "q": rng.uniform(-0.6, 0.6) * cfg.pole_q_max,
        })
    for start in seeds:
        start = {**start, **fixed}
        try:
            sol = _fit_once(f, r, sigma, start, free, fixed, bounds)
        except (ValueError, np.linalg.LinAlgError):
            continue
        candidates.append(sol)
    if not candidates:
        raise RuntimeError(T("所有起點都擬合失敗。", "Every starting point failed to fit."))
    costs = np.array([2 * c.cost for c in candidates])
    best = candidates[int(np.argmin(costs))]
    chi2 = float(2 * best.cost)
    near = [c for c, chi in zip(candidates, costs) if chi - chi2 < 1.0]
    unique = True
    if n_fixed is None:
        n_index = free.index("n")
        unique = all(abs(c.x[n_index] - best.x[n_index]) <= cfg.multistart_agree for c in near)
    values = {**fixed, **dict(zip(free, best.x))}
    k = len(free)
    errs = _errors(best, free, chi2 / max(len(r) - k, 1))
    for name in fixed:
        errs[name] = 0.0
    return PowerFit(model, {p: float(values[p]) for p in PARAMS}, {p: float(errs.get(p, np.nan)) for p in PARAMS},
                    chi2, len(r), k, bool(best.success), len(candidates), len(near), unique, best.fun.copy())


def profile_n(f, r, sigma, guess, cfg, rng, free_fit: PowerFit, progress=None) -> Profile:
    lo, hi, step = cfg.profile_n_grid
    grid = np.round(np.arange(lo, hi + step / 2, step), 6)
    chi = np.full(grid.size, np.inf)
    # March outwards from the free-fit optimum so every point has a warm start.
    order = np.argsort(np.abs(grid - free_fit.values["n"]))
    done: dict[float, dict] = {}
    tick = as_progress(progress)
    for count, i in enumerate(order):
        if count % 5 == 0:
            tick(None, count / grid.size)
        n = grid[i]
        neighbours = [v for m, v in done.items() if abs(m - n) <= step * 1.5]
        warm = neighbours[0] if neighbours else free_fit.values
        fit = fit_power(f, r, sigma, "fixed", guess, cfg, rng, starts=3, fixed_n=float(n), warm=dict(warm))
        chi[i] = fit.chi2
        done[n] = fit.values
    red = free_fit.chi2_red
    threshold = cfg.profile_delta_chi2 * (max(1.0, red) if cfg.scale_profile_by_reduced_chi2 else 1.0)
    # Refine around the minimum when the interval is narrower than the grid step.
    for _ in range(2):
        best = min(float(np.min(chi)), free_fit.chi2)
        if int(np.sum(chi - best < threshold)) >= 5:
            break
        j = int(np.argmin(chi))
        lo_n, hi_n = grid[max(j - 1, 0)], grid[min(j + 1, grid.size - 1)]
        fine = np.setdiff1d(np.round(np.linspace(lo_n, hi_n, 41), 9), grid)
        add = np.empty(fine.size)
        warm = done.get(grid[j], free_fit.values)
        for i, n in enumerate(fine):
            fit = fit_power(f, r, sigma, "fixed", guess, cfg, rng, starts=2, fixed_n=float(n), warm=dict(warm))
            add[i] = fit.chi2
            warm = fit.values
        order = np.argsort(np.concatenate([grid, fine]))
        grid, chi = np.concatenate([grid, fine])[order], np.concatenate([chi, add])[order]
    best = min(float(np.min(chi)), free_fit.chi2)
    delta = chi - best
    inside = delta < threshold
    if not inside.any():
        j = int(np.argmin(delta))
        return Profile(grid, chi, threshold, (grid[j], grid[j]), False, False, float(grid[j]))
    idx = np.flatnonzero(inside)
    a, b = idx.min(), idx.max()

    def edge(i_in, i_out):
        x0, x1, y0, y1 = grid[i_in], grid[i_out], delta[i_in], delta[i_out]
        return float(x0 + (threshold - y0) * (x1 - x0) / (y1 - y0)) if y1 != y0 else float(x0)

    low = edge(a, a - 1) if a > 0 else float(grid[0])
    high = edge(b, b + 1) if b < grid.size - 1 else float(grid[-1])
    return Profile(grid, chi, threshold, (low, high), a == 0, b == grid.size - 1, float(grid[int(np.argmin(chi))]))


def fit_complex(f, s, sigma_c, m, guess, cfg, rng, warm: "ComplexFit | None" = None) -> ComplexFit:
    """S = C e^{iφ} e^{−i2π(f−f0)τ} · N_m(δ) / ((δ + iΓ)² − s²).

    m = 2: N = δ² (double zero).  m = 1: N = δ(δ − z2) with z2 free, so m = 2
    is m = 1 with z2 = 0 and the test asks whether the second zero sits on
    the first.  τ absorbs any residual line delay.
    """
    far = np.argsort(np.abs(f - guess["f0"]))[-10:]
    phi0 = float(np.angle(np.mean(s[far])))
    c0 = float(np.sqrt(guess["B0"]))
    names = ["f0", "Gamma", "sr", "q", "C", "phi", "tau"] + (["z2r", "z2i"] if m == 1 else [])
    G = guess["Gamma"]
    lo = [f.min(), 1e-9, 0.0, -cfg.pole_q_max, 0.0, -10, -1] + ([-50 * G, -50 * G] if m == 1 else [])
    hi = [f.max(), np.inf, 20 * G + np.ptp(f), cfg.pole_q_max, np.inf, 10, 1] + ([50 * G, 50 * G] if m == 1 else [])

    def residual(x):
        checkpoint()
        v = dict(zip(names, x))
        model = complex_family(f, v["f0"], v["Gamma"], m, v["C"], v["phi"], v["sr"], v["q"],
                               v.get("z2r", 0.0) + 1j * v.get("z2i", 0.0))
        model = model * np.exp(-2j * np.pi * (f - v["f0"]) * v["tau"])
        d = (s - model) / sigma_c
        return np.concatenate([d.real, d.imag])

    starts = []
    if warm is not None:
        starts.append([warm.values.get(n, 0.0) for n in names])
    for i in range(max(cfg.multistart // 2, 6)):
        starts.append([guess["f0"] + (rng.normal(0, 0.1) * G if i else 0.0),
                       G * (np.exp(rng.normal(0, 0.4)) if i else 1.0),
                       guess.get("sr", 0.0) if i == 0 else abs(rng.normal(0, 0.7)) * G,
                       guess.get("q", 0.0) if i == 0 else rng.uniform(-0.6, 0.6) * cfg.pole_q_max, c0,
                       phi0 + (rng.uniform(-np.pi, np.pi) if i > 2 else 0.0), 0.0]
                      + ([rng.normal(0, 0.5) * G, rng.normal(0, 0.5) * G] if m == 1 else []))
    best = None
    for x0 in starts:
        x0 = np.clip(x0, np.array(lo) + 1e-9, np.array(hi) - 1e-9)
        sol = least_squares(residual, x0, bounds=(lo, hi), x_scale="jac", max_nfev=3000)
        if best is None or sol.cost < best.cost:
            best = sol
    values = dict(zip(names, map(float, best.x)))
    errors = dict.fromkeys(names, float("nan"))
    try:
        _, sv, vt = np.linalg.svd(best.jac, full_matrices=False)
        if sv[-1] > sv[0] * 1e-12:
            chi2 = 2 * best.cost
            cov = (vt.T / sv ** 2) @ vt * max(1.0, chi2 / max(2 * len(f) - len(names), 1))
            errors = dict(zip(names, np.sqrt(np.maximum(np.diag(cov), 0.0))))
            if m == 1:
                i, j = names.index("z2r"), names.index("z2i")
                zr, zi = values["z2r"], values["z2i"]
                mag = np.hypot(zr, zi) or 1e-300
                grad = np.zeros(len(names))
                grad[i], grad[j] = zr / mag, zi / mag
                errors["|z2|"] = float(np.sqrt(max(grad @ cov @ grad, 0.0)))
    except np.linalg.LinAlgError:
        pass
    return ComplexFit(m, values, float(2 * best.cost), 2 * len(f), len(names), errors)


# --------------------------------------------------------------------------
# Diagnostics
# --------------------------------------------------------------------------
def runs_test(residual: np.ndarray) -> float:
    s = np.sign(residual[residual != 0])
    n1, n2 = int((s > 0).sum()), int((s < 0).sum())
    if n1 == 0 or n2 == 0:
        return 0.0
    runs = 1 + int(np.sum(s[1:] != s[:-1]))
    mu = 2 * n1 * n2 / (n1 + n2) + 1
    var = 2 * n1 * n2 * (2 * n1 * n2 - n1 - n2) / ((n1 + n2) ** 2 * (n1 + n2 - 1))
    if var <= 0:
        return 1.0
    return float(2 * norm.sf(abs((runs - mu) / np.sqrt(var))))


def lag1(residual: np.ndarray) -> float:
    r = residual - residual.mean()
    den = float(np.dot(r, r))
    return float(np.dot(r[1:], r[:-1]) / den) if den > 0 else 0.0


def initial_guess(f, r, cfg) -> dict:
    rs = smooth(r, cfg.smooth_points)
    i0 = int(np.argmin(rs))
    f0 = float(f[i0])
    edge = max(5, int(0.1 * f.size))
    B0 = float(np.median(np.concatenate([rs[:edge], rs[-edge:]])))
    B0 = max(B0, float(np.max(rs)) * 0.5, 1e-12)
    half = rs < 0.5 * B0
    # Half-power half-width on each side of the minimum.
    left = np.flatnonzero(~half[:i0])
    right = np.flatnonzero(~half[i0:])
    widths = []
    if left.size:
        widths.append(f0 - f[left.max()])
    if right.size:
        widths.append(f[i0 + right.min()] - f0)
    hw = float(np.mean(widths)) if widths else float(np.ptp(f)) / 10
    gamma = max(hw / half_power_detuning(4.0), 2 * float(np.median(np.diff(f))))
    return {"f0": f0, "Gamma": gamma, "n": 4.0, "B0": B0, "b1": 0.0, "F": max(float(rs[i0]) * 0.5, 0.0),
            "sr": 0.0, "q": 0.0}


def _sigma(noise: Noise, r_smooth):
    sig = noise.sigma_r(r_smooth)
    floor = np.nanmax(sig) * 1e-6 if np.isfinite(np.nanmax(sig)) else 1e-12
    sig = np.where(np.isfinite(sig) & (sig > 0), sig, floor)
    return np.maximum(sig, floor)


def _ci_text(ci, open_low=False, open_high=False):
    lo = f"≤{ci[0]:.3g}" if open_low else f"{ci[0]:.3g}"
    hi = f"≥{ci[1]:.3g}" if open_high else f"{ci[1]:.3g}"
    return f"[{lo}, {hi}]"


def _n_verdict(ci, tol=0.0) -> str:
    has4 = ci[0] - tol <= 4 <= ci[1] + tol
    has2 = ci[0] <= 2 <= ci[1]
    if not has4:
        return FAIL
    return INCONCLUSIVE if has2 else PASS


def _tol_note(ci, tol) -> str:
    if ci[0] <= 4 <= ci[1] or tol <= 0:
        return ""
    gap = ci[0] - 4 if ci[0] > 4 else 4 - ci[1]
    if gap <= tol:
        return T(f"統計區間不含 4，但偏離 {gap:.3g} 在系統誤差容許 {tol:g} 內",
                 f"the interval misses 4, but by {gap:.3g}, within the systematic tolerance {tol:g}")
    return T(f"偏離 4 達 {gap:.3g}（> 容許 {tol:g}）", f"{gap:.3g} away from 4 (> tolerance {tol:g})")


# --------------------------------------------------------------------------
# Main entry
# --------------------------------------------------------------------------
def analyse_trace(f_mhz, r, cfg: CPAEPConfig, s=None, noise: Noise | None = None,
                  progress=None, trace_label="", selection_reason="") -> QuarticResult:
    """Run spec §4 on one normalised trace (f in MHz, r = |S_norm|²)."""
    f = np.asarray(f_mhz, float)
    r = np.asarray(r, float)
    ok = np.isfinite(f) & np.isfinite(r)
    if s is not None:
        s = np.asarray(s, complex)
        ok &= np.isfinite(s)
        s = s[ok]
    f, r = f[ok], r[ok]
    if f.size < 30:
        raise ValueError(T("擬合至少需要 30 個有效頻率點。", "The fit needs at least 30 valid frequency points."))
    rng = np.random.default_rng(cfg.seed)
    say = as_progress(progress)
    warnings: list[str] = []

    guess = initial_guess(f, r, cfg)
    r_smooth = np.clip(smooth(r, cfg.smooth_points), 0, None)
    if noise is None:
        far = np.abs(f - guess["f0"]) > cfg.far_detuning_gamma * guess["Gamma"]
        noise = estimate_noise(f, s if s is not None else r, far, s is not None)
    sigma = _sigma(noise, r_smooth)

    say("初步 n = 4 擬合，取得 Γ̂ …", 0.01)
    prelim_mask = np.abs(f - guess["f0"]) <= max(6 * guess["Gamma"], 0)
    if prelim_mask.sum() < 20:
        prelim_mask = np.ones_like(f, bool)
    prelim = fit_power(f[prelim_mask], r[prelim_mask], sigma[prelim_mask], "n4", guess, cfg, rng)
    gamma_hat, f0_hat = prelim.values["Gamma"], prelim.values["f0"]
    guess = {**guess, **{k: prelim.values[k] for k in ("f0", "Gamma", "B0", "b1", "F", "sr", "q")}}

    far = np.abs(f - f0_hat) > cfg.far_detuning_gamma * gamma_hat
    if far.sum() >= 16:
        noise = estimate_noise(f, s if s is not None else r, far, s is not None)
    else:
        warnings.append(T(f"|δ| > {cfg.far_detuning_gamma:g}Γ̂ 的點不足（{far.sum()} 點）：噪聲改用兩側翼估計，"
                          "掃描頻寬可能不夠寬。",
                          f"Too few points with |δ| > {cfg.far_detuning_gamma:g}Γ̂ ({far.sum()}): the noise is estimated "
                          "from both wings instead; the frequency span may be too narrow."))

    # Weights from a preliminary free-n model (not from the noisy data, which
    # would correlate σ with the noise, and not from n = 4, which would assume
    # the answer).  The same σ is used for every model so AIC stays comparable.
    wide = np.abs(f - f0_hat) <= max(cfg.window_k) * gamma_hat
    if wide.sum() < 20:
        wide = prelim_mask
    level = fit_power(f[wide], r[wide], sigma[wide], "free", guess, cfg, rng)
    sigma = _sigma(noise, np.where(wide, level.predict(f), r_smooth))

    windows: list[WindowResult] = []
    n_win = len(cfg.window_k)
    boot_share = 0.3 if cfg.bootstrap > 0 else 0.0
    win_lo, win_hi = 0.06, 0.92 - boot_share
    for iw, k in enumerate(cfg.window_k):
        hw = k * gamma_hat
        mask = np.abs(f - f0_hat) <= hw
        part = say.sub(win_lo + (win_hi - win_lo) * iw / n_win, win_lo + (win_hi - win_lo) * (iw + 1) / n_win)
        part(f"窗口 {iw + 1}/{n_win}：k = {k:g}（±{hw:.3g} MHz，{mask.sum()} 點），三種擬合 + profile …", 0.0)
        if mask.sum() < 12 or not (np.any(f[mask] < f0_hat) and np.any(f[mask] > f0_hat)):
            windows.append(WindowResult(k, hw, mask, {}, None, T(f"點數不足（{mask.sum()} 點）或缺一側",
                                                                f"too few points ({mask.sum()}) or one side missing")))
            continue
        fw, rw, sw = f[mask], r[mask], sigma[mask]
        fits = {}
        for im, m in enumerate(("n2", "n4", "free")):
            fits[m] = fit_power(fw, rw, sw, m, guess, cfg, rng)
            part(None, 0.1 * (im + 1))
        if not fits["free"].unique:
            warnings.append(T(f"k = {k:g}：多個起點收斂到不同的 n（Δχ² < 1 內），n 的最佳值不唯一。",
                              f"k = {k:g}: several starts converged to different n (within Δχ² < 1); the best n is not unique."))
        prof = profile_n(fw, rw, sw, guess, cfg, rng, fits["free"], progress=part.sub(0.3, 1.0))
        windows.append(WindowResult(k, hw, mask, fits, prof))

    valid = [w for w in windows if w.fits]
    if not valid:
        raise ValueError(T("所有窗口的點數都不足，無法擬合；請確認頻率解析度或 Γ̂。",
                           "Every window has too few points to fit; check the frequency resolution or Γ̂."))
    reference = min(valid, key=lambda w: abs(w.k - cfg.reference_k))

    say(f"bootstrap（B = {cfg.bootstrap}）…", win_hi)
    boot = _bootstrap(f[reference.mask], r[reference.mask], sigma[reference.mask], reference.fits["free"],
                      guess, cfg, np.random.default_rng(cfg.seed + 1), progress=say.sub(win_hi, 0.92))
    boot_ci = (tuple(np.percentile(boot, [2.5, 97.5])) if boot.size >= 20 else (np.nan, np.nan))

    complex_fits = {}
    if s is not None and cfg.complex_check and np.isfinite(noise.sigma_c) and noise.sigma_c > 0:
        say("複數 m = 1 / m = 2 擬合 …", 0.93)
        fm, sm = f[reference.mask], s[reference.mask]
        complex_fits[2] = fit_complex(fm, sm, noise.sigma_c, 2, guess, cfg, rng)
        complex_fits[1] = fit_complex(fm, sm, noise.sigma_c, 1, guess, cfg, rng, warm=complex_fits[2])

    say(None, 0.99)
    checks, overall, conclusion, dr, floor_ratio = _judge(f, r, sigma, windows, reference, boot_ci,
                                                          complex_fits, cfg, warnings)
    return QuarticResult(f, r, s, sigma, noise, prelim, windows, reference, boot, boot_ci, complex_fits,
                         checks, overall, conclusion, dr, floor_ratio, warnings, trace_label, selection_reason)


def _bootstrap(f, r, sigma, fit: PowerFit, guess, cfg, rng, progress=None) -> np.ndarray:
    if cfg.bootstrap <= 0:
        return np.array([])
    model = fit.predict(f)
    whitened = (r - model) / sigma
    out = []
    tick = as_progress(progress)
    every = max(1, cfg.bootstrap // 100)
    for b in range(cfg.bootstrap):
        if b % every == 0:
            tick(f"bootstrap {b}/{cfg.bootstrap} …" if b % (every * 10) == 0 else None, b / cfg.bootstrap)
        sample = model + sigma * rng.choice(whitened, whitened.size, replace=True)
        try:
            refit = fit_power(f, sample, sigma, "free", guess, cfg, rng, starts=1, warm=fit.values)
        except RuntimeError:
            continue
        out.append(refit.values["n"])
    return np.asarray(out)


def _judge(f, r, sigma, windows, reference, boot_ci, complex_fits, cfg, warnings):
    checks: list[Check] = []
    ref = reference.fits
    prof = reference.profile
    ci = prof.ci
    tol = cfg.n_tolerance
    n_v = _n_verdict(ci, tol)
    rule = T("含 4 且不含 2 → PASS；含 4 也含 2 → INCONCLUSIVE；不含 4 → FAIL",
             "contains 4 and not 2 → PASS; contains both → INCONCLUSIVE; misses 4 → FAIL") + (
        T(f"（「含 4」容許系統誤差 ±{tol:g}）", f" (\"contains 4\" allows a systematic ±{tol:g})") if tol > 0 else "")
    note = T("；", "; ").join(x for x in (T("Δχ² 門檻", "Δχ² threshold") + f" = {prof.threshold:.3g}" + (
        T("（已依 χ²_red 放寬）", " (widened by χ²_red)") if prof.threshold > cfg.profile_delta_chi2 + 1e-9 else ""),
        _tol_note(ci, tol)) if x)
    checks.append(Check(T(f"n 的 95% 信賴區間（profile，k = {reference.k:g}）", f"95% interval of n (profile, k = {reference.k:g})"),
                        f"n̂ = {ref['free'].values['n']:.3f}{T('，', ', ')}{_ci_text(ci, prof.open_low, prof.open_high)}",
                        rule, n_v, note))
    if np.all(np.isfinite(boot_ci)):
        b_v = _n_verdict(boot_ci, tol)
        checks.append(Check(T("n 的 95% 區間（bootstrap 交叉檢查）", "95% interval of n (bootstrap cross-check)"),
                            _ci_text(boot_ci), T("同上", "as above"), b_v,
                            T("；", "; ").join(x for x in (T("與 profile 不一致時以較保守者為準",
                                                            "if it disagrees with the profile, the more cautious one counts")
                                                          if b_v != n_v else "",
                                                  _tol_note(boot_ci, tol)) if x)))
        if _RANK[b_v] > _RANK[n_v]:
            n_v = b_v

    d_aic = ref["n2"].aic - ref["n4"].aic
    grade = (T("強支持 n = 4", "strongly favours n = 4") if d_aic >= cfg.aic_strong
             else T("中等支持 n = 4", "moderately favours n = 4") if d_aic >= cfg.aic_moderate
             else T("不足以區分", "cannot tell apart") if d_aic > -cfg.aic_moderate else T("支持 n = 2", "favours n = 2"))
    aic_v = PASS if d_aic >= cfg.aic_moderate else (FAIL if d_aic <= -cfg.aic_moderate else INCONCLUSIVE)
    checks.append(Check("ΔAIC = AIC(n=2) − AIC(n=4)", T(f"{d_aic:.2f}（{grade}）", f"{d_aic:.2f} ({grade})"),
                        T(f"≥ {cfg.aic_strong:g} 強；{cfg.aic_moderate:g}–{cfg.aic_strong:g} 中等；< {cfg.aic_moderate:g} 不足",
                          f"≥ {cfg.aic_strong:g} strong; {cfg.aic_moderate:g}–{cfg.aic_strong:g} moderate; "
                          f"< {cfg.aic_moderate:g} too weak"), aic_v))

    red = ref["n4"].chi2_red
    lo, hi = cfg.chi2_red_range
    checks.append(Check(T("約化 χ²（n = 4 固定）", "Reduced χ² (n = 4 fixed)"), f"{red:.3g}", f"{lo:g}–{hi:g}",
                        PASS if lo <= red <= hi else WARN,
                        "" if lo <= red <= hi else T("σ 估計偏差或模型不足", "σ estimate off or the model falls short")))

    res = ref["n4"].residual
    p_runs, rho = runs_test(res), lag1(res)
    ok = p_runs > cfg.runs_p_min and abs(rho) < cfg.lag1_max
    checks.append(Check(T("殘差結構（n = 4 固定）", "Residual structure (n = 4 fixed)"),
                        f"runs p = {p_runs:.3g}{T('，', ', ')}lag-1 r = {rho:.3g}",
                        T(f"p > {cfg.runs_p_min:g} 且 |r| < {cfg.lag1_max:g}", f"p > {cfg.runs_p_min:g} and |r| < {cfg.lag1_max:g}"),
                        PASS if ok else WARN, "" if ok else T("有系統性殘差", "systematic residuals")))

    complete = [w for w in windows if w.profile is not None]
    all4 = all(w.profile.ci[0] - tol <= 4 <= w.profile.ci[1] + tol for w in complete) and len(complete) == len(windows)
    text = T("；", "; ").join(f"k={w.k:g}: " + (_ci_text(w.profile.ci, w.profile.open_low, w.profile.open_high)
                                       if w.profile else w.issue) for w in windows)
    checks.append(Check(T("窗口穩健性", "Window robustness"), text,
                        T("四個 k 的區間都含 4（因而彼此重疊）", "every k's interval contains 4 (so they overlap)")
                        + (T(f"，容許 ±{tol:g}", f", tolerance ±{tol:g}") if tol > 0 else ""),
                        PASS if all4 else WARN))

    # Use the free-n fit: B0 and F must not depend on assuming the answer (n = 4).
    B0, F = ref["free"].values["B0"], ref["free"].values["F"]
    r_min = float(np.min(np.clip(smooth(r, cfg.smooth_points), 0, None)))
    floor = max(r_min, F, 1e-300)
    dr = float(10 * np.log10(B0 / floor))
    w = reference.mask
    excess = r[w] - F
    good = excess > cfg.window_snr_min * sigma[w]
    decades = float(np.log10(excess[good].max() / excess[good].min())) if good.sum() >= 3 else 0.0
    dr_ok = dr >= cfg.dynamic_range_db and decades >= cfg.window_decades_min
    checks.append(Check(T("動態範圍", "Dynamic range"),
                        T(f"D = {dr:.1f} dB；窗口內 R − F（SNR > {cfg.window_snr_min:g}）跨 {decades:.2f} 個數量級",
                          f"D = {dr:.1f} dB; R − F in the window (SNR > {cfg.window_snr_min:g}) spans {decades:.2f} decades"),
                        T(f"D ≥ {cfg.dynamic_range_db:g} dB 且跨度 ≥ {cfg.window_decades_min:g} 個數量級",
                          f"D ≥ {cfg.dynamic_range_db:g} dB and a span ≥ {cfg.window_decades_min:g} decades"),
                        PASS if dr_ok else INCONCLUSIVE,
                        "" if dr_ok else T("動態範圍不足，無法在 δ⁴ 區域取得斜率",
                                           "not enough dynamic range to get the slope in the δ⁴ region")))
    floor_ratio = F / B0 if B0 > 0 else np.inf
    checks.append(Check(T("底噪佔比 F/B0", "Floor share F/B0"), f"{floor_ratio:.3g}", f"< {cfg.floor_ratio_max:g}",
                        PASS if floor_ratio < cfg.floor_ratio_max else WARN))

    if complex_fits:
        c1, c2 = complex_fits[1], complex_fits[2]
        gamma = c2.values["Gamma"]
        z2 = abs(c1.z2)
        err = c1.errors.get("|z2|", float("nan"))
        limit = cfg.zero_merge_ratio * gamma
        if np.isfinite(err) and z2 + 1.96 * err < limit:
            verdict = PASS
        elif np.isfinite(err) and z2 - 1.96 * err > limit:
            verdict = FAIL
        else:
            verdict = INCONCLUSIVE
        checks.append(Check(T("複數檢定：第二個零點 z2 是否與 f0 重合", "Complex test: does the second zero z2 sit on f0"),
                            T(f"|z2| = {z2:.3g} ± {1.96 * err:.2g} MHz（Γ = {gamma:.3g}）；ΔAIC(m=1 − m=2) = {c1.aic - c2.aic:.1f}",
                              f"|z2| = {z2:.3g} ± {1.96 * err:.2g} MHz (Γ = {gamma:.3g}); ΔAIC(m=1 − m=2) = {c1.aic - c2.aic:.1f}"),
                            T(f"|z2| 的 95% 上界 < {cfg.zero_merge_ratio:g}Γ → 二重零點（PASS）；下界 > {cfg.zero_merge_ratio:g}Γ → 兩個分開的零點（FAIL）",
                              f"95% upper bound of |z2| < {cfg.zero_merge_ratio:g}Γ → double zero (PASS); "
                              f"lower bound > {cfg.zero_merge_ratio:g}Γ → two separate zeros (FAIL)"),
                            verdict, T("含相位資訊，比只看功率強；m=2 是 m=1 在 z2 = 0 的特例",
                                       "uses the phase, stronger than power alone; m=2 is m=1 with z2 = 0")))

    # Overall: dynamic range gates everything; then the n interval and ΔAIC.
    if not dr_ok:
        overall = INCONCLUSIVE
    else:
        overall = max((n_v, aic_v if aic_v != FAIL else FAIL), key=lambda v: _RANK[v])
    reasons = []
    if not dr_ok:
        reasons.append(T("動態範圍不足", "not enough dynamic range"))
    if n_v == INCONCLUSIVE:
        reasons.append(T("n 的區間同時包含 2 與 4", "the n interval contains both 2 and 4"))
    if aic_v == INCONCLUSIVE:
        reasons.append(T("ΔAIC 不足以區分", "ΔAIC cannot tell them apart"))
    if floor_ratio >= cfg.floor_ratio_max:
        reasons.append(T("底噪 F 佔比偏高", "the floor F is a large share"))
    if not all4:
        reasons.append(T("結果依賴窗口選擇", "the result depends on the window"))
    nf = ref["free"].values["n"]
    if overall == PASS:
        inside = ci[0] <= 4 <= ci[1]
        conclusion = T(f"資料支持四次方行為：n̂ = {nf:.2f}，95% 區間 {_ci_text(ci)} "
                       + ("包含 4" if inside else f"與 4 的差距在系統誤差容許 ±{cfg.n_tolerance:g} 內")
                       + f"且不含 2，ΔAIC = {d_aic:.1f}。",
                       f"The data support quartic behaviour: n̂ = {nf:.2f}, 95% interval {_ci_text(ci)} "
                       + ("contains 4" if inside else f"is within the systematic tolerance ±{cfg.n_tolerance:g} of 4")
                       + f" and excludes 2, ΔAIC = {d_aic:.1f}.")
    elif overall == FAIL:
        conclusion = T(f"資料不支持四次方行為：n̂ = {nf:.2f}，95% 區間 {_ci_text(ci)}"
                       + ("不包含 4。" if n_v == FAIL else f"，且 ΔAIC = {d_aic:.1f} 偏向 n = 2。"),
                       f"The data do not support quartic behaviour: n̂ = {nf:.2f}, 95% interval {_ci_text(ci)}"
                       + (" excludes 4." if n_v == FAIL else f", and ΔAIC = {d_aic:.1f} favours n = 2."))
    else:
        conclusion = T(f"資料不足以區分 n = 2 與 n = 4（n̂ = {nf:.2f}，95% 區間 {_ci_text(ci)}）。原因："
                       + ("、".join(reasons) or "見判斷表") + "。",
                       f"The data cannot tell n = 2 from n = 4 (n̂ = {nf:.2f}, 95% interval {_ci_text(ci)}). Why: "
                       + (", ".join(reasons) or "see the checks") + ".")
        if not dr_ok and n_v == FAIL:
            conclusion += T(" 注意：n 的區間其實不含 4，但在動態範圍不足時不據此下結論。",
                            " Note: the n interval actually excludes 4, but no conclusion is drawn without enough dynamic range.")
    warns = [c.item for c in checks if c.verdict == WARN]
    if warns:
        conclusion += T(" 另有警告：" + "、".join(warns) + "。", " Warnings: " + ", ".join(warns) + ".")
    return checks, overall, conclusion, dr, floor_ratio


# --------------------------------------------------------------------------
# §4.1 automatic trace selection
# --------------------------------------------------------------------------
def select_trace(f_mhz, r_map, cfg: CPAEPConfig, sweep=None) -> tuple[int, str]:
    """Deepest minimum; among traces within 3 dB of it, the flattest bottom."""
    rs = np.clip(smooth(r_map, cfg.smooth_points), 1e-15, None)
    mins = rs.min(axis=0)
    depth_db = 10 * np.log10(mins / np.median(rs, axis=0))
    deepest = float(depth_db.min())
    candidates = np.flatnonzero(depth_db <= deepest + cfg.select_window_db)
    flatness = []
    for j in candidates:
        checkpoint()
        col = rs[:, j]
        base = np.median(col)
        fw = np.ptp(f_mhz[col <= 0.5 * base]) if np.any(col <= 0.5 * base) else np.nan
        bw = np.ptp(f_mhz[col <= 10 * col.min()]) if np.any(col <= 10 * col.min()) else 0.0
        flatness.append(bw / fw if fw and np.isfinite(fw) and fw > 0 else 0.0)
    best = int(candidates[int(np.nanargmax(flatness))])
    label = T(f"第 {best + 1} 條", f"trace {best + 1}") + (T(f"（掃描值 {sweep[best]:.6g}）", f" (sweep value {sweep[best]:.6g})")
                                                             if sweep is not None else "")
    reason = T(f"自動選擇{label}：最深凹陷 {deepest:.1f} dB；在差距 {cfg.select_window_db:g} dB 內的 {len(candidates)} 條候選中，"
               f"底部最平（底部 10 dB 寬度 / 半高寬 = {max(flatness):.3f}）。",
               f"Chose {label} automatically: deepest dip {deepest:.1f} dB; of the {len(candidates)} candidates within "
               f"{cfg.select_window_db:g} dB of it, the flattest bottom (10 dB bottom width / FWHM = {max(flatness):.3f}).")
    return best, reason
