"""Local scattering-zero diagnostics for a single VNA frequency trace.

v1.1.0 (2026-12-08): the models are the CPA-EP line family of §4 (cpaep.models.power_family), written
with the small-detuning coefficient A so that A|δ|ⁿ is still the local law:

    P = P₀ + (1 + b₁δ) · [A·uⁿᐟ² + A₂·u],   u = δ² · |p(0)| / |p(δ)|,   p(δ) = (δ + iΓ)² − s²,
    s = s_r + i·q·Γ,  δ = f − f₀ (MHz)

u → δ² for |δ| ≪ Γ (the bare law) and saturates towards the poles; b₁ tilts the line (real dips are
not symmetric: a symmetric model pulls f₀ to one side and the two sides then read different n); s splits
the pole pair. The bare law (u = δ²) is fitted too and kept unless the pole family is better by AICc.
A bare law over a finite window always reads n low (n = 4 data: 3.4 over ±0.5Γ). P₀ of linear power ≥ 0.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.core.formula import apply_formulas
from app.core.transform_store import TransformSpec


MODELS = {
    "quadratic": "Quadratic", "quartic": "Quartic",
    "free": "Free Exponent", "mixed": "Quadratic + Quartic",
}
FREQUENCY_UNITS = {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
EXPONENT_LIMITS = (0.25, 10.0)
MIN_WINDOW_POINTS = 9
POLE_Q_MAX = 0.8             # |q| limit of the pole pair, as in the CPA-EP §4 fit (no pole–zero cancellation)
POLE_AICC_MARGIN = 2.0       # the pole family must beat the bare law by this much AICc to be used
LOG_FLOOR_SIGMAS = 3.0       # Log–Log slopes use P − P₀ above this many noise σ
# The Log–Log axes divide out the line's own tilt and poles: y = (P − P₀)/(1 + b₁δ), x = δ_eff = √u, so
# y = A·|δ_eff|ⁿ is one straight line of slope n over the whole dip (with no pole term δ_eff = |δ|).


@dataclass(frozen=True)
class Trace:
    frequency: np.ndarray
    x: np.ndarray
    x_unit: str
    values: np.ndarray
    amplitude: np.ndarray | None
    transform: str
    y_label: str
    linear_power: bool


def pole_u(d, gamma, sr=0.0, q=0.0):
    """u(δ) = δ²·|p(0)|/|p(δ)|, p = (δ + iΓ)² − (s_r + iqΓ)²; δ² itself when Γ = ∞ (no pole term)."""
    d = np.asarray(d, dtype=float)
    if not np.isfinite(gamma):
        return d * d
    s = sr + 1j * q * gamma
    return d * d * abs(-(gamma ** 2) - s * s) / np.abs((d + 1j * gamma) ** 2 - s * s)


@dataclass(frozen=True)
class Fit:
    model: str
    center: float
    offset: float
    amplitude: float
    exponent: float
    quadratic: float
    stderr: dict[str, float]
    n_points: int
    dof: int
    r2: float
    rmse: float
    aicc: float
    bic: float
    issue: str = ""
    gamma: float = float("inf")      # pole half-width Γ (MHz); ∞ = bare power law
    notes: tuple[str, ...] = ()
    sr: float = 0.0                  # pole-pair splitting s = s_r + i·q·Γ (MHz, –)
    q: float = 0.0
    tilt: float = 0.0                # b₁ (1/MHz): the line's linear tilt

    def shape(self, frequency):
        """(δ, u, 1 + b₁δ) at these frequencies."""
        d = (np.asarray(frequency, dtype=float) - self.center) / 1e6
        return d, pole_u(d, self.gamma, self.sr, self.q), 1.0 + self.tilt * d

    def predict(self, frequency):
        _, u, tilt = self.shape(frequency)
        return self.offset + tilt * (self.amplitude * u ** (self.exponent / 2) + self.quadratic * u)

    def interval(self, name: str) -> tuple[float, float]:
        from scipy.stats import t

        value = getattr(self, name)
        error = self.stderr.get(name, float("nan"))
        margin = float(t.ppf(0.975, self.dof)) * error
        return value - margin, value + margin


@dataclass(frozen=True)
class LogSide:
    count: int
    slope: float
    intercept: float


@dataclass(frozen=True)
class LogDiagnostic:
    x: np.ndarray
    y: np.ndarray
    low: np.ndarray
    sides: dict[str, LogSide]
    excluded: dict[str, int]
    band: np.ndarray | None = None          # points the side slopes use (above the noise)
    floor: float = float("nan")             # log₁₀ of the noise level the band starts above
    fit: Fit | None = None                  # the model drawn through the points
    corrected: bool = False                 # x is log₁₀|δ_eff| (pole-corrected) instead of log₁₀|δ|


@dataclass(frozen=True)
class WindowPoint:
    half_width: float
    count: int
    exponent: float = float("nan")
    low: float = float("nan")
    high: float = float("nan")
    issue: str = ""


@dataclass(frozen=True)
class Taylor:
    coefficients: np.ndarray
    stderr: np.ndarray
    covariance: np.ndarray
    dof: int

    def phase_aligned(self):
        phase = np.angle(self.coefficients[2])
        rotation = np.array([[np.cos(phase), np.sin(phase)], [-np.sin(phase), np.cos(phase)]])
        covariance = rotation @ self.covariance @ rotation.T
        return Taylor(self.coefficients * np.exp(-1j * phase),
                      np.sqrt(np.maximum(np.diagonal(covariance, axis1=-2, axis2=-1), 0.0)),
                      covariance, self.dof)


@dataclass(frozen=True)
class Settings:
    bounds: tuple[float, float]
    center: float | None = None
    fix_center: bool = False
    zero_offset: bool = False
    noise: float | None = None
    exclude_noise: bool = False
    primary: str = "free"
    complex_taylor: bool = False


@dataclass(frozen=True)
class Analysis:
    settings: Settings
    used: np.ndarray
    excluded: dict[str, int]
    fits: dict[str, Fit]
    failures: dict[str, str]
    log: LogDiagnostic | None
    windows: list[WindowPoint]
    taylor: Taylor | None
    taylor_issue: str
    linear_power: bool

    def assessment(self) -> str:
        if not self.linear_power:
            return "Numerical fit of the displayed Y values. Use linear power to assess EP power scaling."
        free = self.fits.get("free")
        valid = [fit for fit in self.fits.values() if not fit.issue]
        if free is None or free.issue or not valid:
            return "Inconclusive — could not identify a reliable free exponent."
        if self.settings.noise is not None and self.excluded["within range below noise floor"]:
            return "Inconclusive — the selected frequency range reaches the specified noise floor."
        aicc = min(valid, key=lambda fit: fit.aicc)
        bic = min(valid, key=lambda fit: fit.bic)
        low, high = free.interval("exponent")
        if aicc.model == bic.model == "quadratic" and low <= 2 <= high and high < 4:
            return "Quadratic scaling is favored by both information criteria. Review the residuals."
        stable = 0
        plateau = False
        for point in self.windows:
            if not point.issue and abs(point.exponent - 4) <= 0.5 and point.low <= 4 <= point.high and point.high - point.low <= 1.5:
                stable += 1
                plateau |= stable >= 3
            else:
                stable = 0
        if (plateau and abs(free.exponent - 4) <= 0.5 and low <= 4 <= high and high - low <= 1.5
                and aicc.model in ("quartic", "free") and bic.model in ("quartic", "free")):
            return "Consistent with quartic scaling over adjacent windows. Verify residuals and independent evidence."
        return "Inconclusive — check the exponent interval, window dependence, residuals and model rankings."


def prepare_trace(frequency, values, *, transform: TransformSpec | str | None = None,
                  frequency_unit="Hz", value_unit="", x_formula="", y_formula="", x_unit=None,
                  y_is_power=False) -> Trace:
    """Apply the selected Viewer transform, then evaluate formulas on both axes."""
    frequency = np.asarray(frequency).reshape(-1)
    values = np.asarray(values).reshape(-1)
    amplitude = values if np.iscomplexobj(values) else None
    label = f"Original Y ({value_unit})" if value_unit else "Original Y"
    unit = (value_unit or "").strip().casefold()
    linear_power = amplitude is None and unit in ("power", "linear power", "w", "mw", "uw", "μw", "nw", "pw")
    transform_label = "Raw / Original"
    if amplitude is not None and isinstance(transform, TransformSpec):
        values = transform.apply(amplitude)
        label = transform_label = transform.name
        if transform.db and transform.base == "magnitude":
            label = transform_label = "Magnitude (dB)"
        elif transform.base in ("phase_deg", "phase_rad"):
            phase_unit = "deg" if transform.base == "phase_deg" else "rad"
            label = transform_label = f"{transform.name} ({phase_unit}{', unwrapped' if transform.unwrap else ''})"
    elif amplitude is not None and transform == "power":
        with np.errstate(over="ignore", invalid="ignore"):
            values = np.abs(amplitude) ** 2
        linear_power = True
        label = transform_label = "Linear power (|S|²)"

    x, y = apply_formulas(frequency, values, x_formula, y_formula)
    if np.iscomplexobj(x):
        raise ValueError("The X formula must produce real frequency values.")
    if y_formula.strip():
        label = "Formula Y"
        linear_power = False
    if y_is_power and not np.iscomplexobj(y):
        label = "Linear power"
    linear_power = not np.iscomplexobj(y) and (y_is_power or linear_power)
    display_unit = (x_unit or frequency_unit) if x_formula.strip() else frequency_unit
    return Trace(np.asarray(x, dtype=np.float64) * FREQUENCY_UNITS[display_unit], x, display_unit,
                 y, amplitude, transform_label, label, linear_power)


def select_points(trace: Trace, start: float, stop: float, noise: float | None = None):
    if not np.isfinite([start, stop]).all() or start >= stop:
        raise ValueError("Set two distinct frequency bounds with Start < Stop.")
    finite = np.isfinite(trace.frequency) & np.isfinite(trace.values)
    inside = finite & (trace.frequency >= start) & (trace.frequency <= stop)
    under = inside & (trace.values < noise) if noise is not None else np.zeros_like(inside)
    return inside & ~under, {"non-finite": int((~finite).sum()),
                             "outside fit range": int((finite & ~inside).sum()),
                             "below noise floor": int(under.sum())}


def _half_depth_width(d, y) -> float:
    """|δ| where the dip first climbs half-way from its bottom to its shoulder (nan if it never does)."""
    order = np.argsort(abs(d))
    ad, yy = abs(d[order]), y[order]
    if len(yy) < 7:
        return float("nan")
    bottom = float(np.median(yy[:max(3, len(yy) // 40)]))
    top = float(np.quantile(yy, 0.9))
    if top - bottom <= 0:
        return float("nan")
    level = bottom + 0.5 * (top - bottom)
    widths = []
    for side in (d < 0, d > 0):
        a, v = abs(d[side]), y[side]
        idx = np.argsort(a)
        a, v = a[idx], v[idx]
        k = max(1, len(v) // 50)
        smooth = np.convolve(v, np.ones(k) / k, mode="same") if len(v) > k else v
        above = np.nonzero(smooth >= level)[0]
        if len(above):
            widths.append(float(a[above[0]]))
    if not widths or ad[-1] <= 0:
        return float("nan")
    return float(np.mean(widths))


def fit_power(frequency, power, model, center, *, fix_center=False, zero_offset=False,
              nonnegative_offset=False, pole=True, shape=None) -> Fit:
    """Fit the supplied real-valued samples on a centered MHz axis.

    ``pole``: also fit the pole family and keep it when AICc prefers it; ``shape``: hold Γ, s_r, q and b₁
    at these values (dict, MHz units; a narrow window cannot pin them); ``nonnegative_offset``: P₀ ≥ 0."""
    f, p = np.asarray(frequency, dtype=float), np.asarray(power, dtype=float)
    if f.ndim != 1 or p.shape != f.shape or not np.isfinite(f).all() or not np.isfinite(p).all():
        raise ValueError("Fit samples must be finite, equally sized 1D arrays.")
    if not np.isfinite(center) or not f.min() <= center <= f.max():
        raise ValueError("The center must be inside the fitted data range.")
    if shape is not None:
        return _fit_family(f, p, model, center, fix_center, zero_offset, nonnegative_offset, "held", shape)
    bare = _fit_family(f, p, model, center, fix_center, zero_offset, nonnegative_offset, "bare", None)
    if not pole:
        return bare
    order = np.argsort(f)
    sigma = noise_sigma(p[order])
    if not bare.issue and np.isfinite(sigma) and bare.rmse <= 1.2 * sigma:
        # the bare law already leaves only noise: the pole family cannot win by AICc, so skip its slow fit
        return Fit(**{**bare.__dict__, "notes": bare.notes + ("no pole term (the bare law fits to the noise)",)})
    try:
        poled = _fit_family(f, p, model, center, fix_center, zero_offset, nonnegative_offset, "pole", None)
    except (ValueError, RuntimeError, np.linalg.LinAlgError):
        return bare
    if poled.issue and not bare.issue:
        return bare
    if poled.aicc < bare.aicc - POLE_AICC_MARGIN or (bare.issue and not poled.issue):
        return poled
    return Fit(**{**bare.__dict__, "notes": bare.notes + ("no pole term (the bare law fits as well)",)})


def _fit_family(f, p, model, center, fix_center, zero_offset, nonnegative_offset, kind, held):
    from scipy.optimize import least_squares

    f_mhz = (f - center) / 1e6
    width = float(np.max(abs(f_mhz)))
    scale = float(np.max(abs(p)))
    if not width or not scale or np.ptp(p / scale) <= 10 * np.finfo(float).eps:
        raise ValueError("The trace has no measurable Y variation.")
    x, y = f_mhz / width, p / scale
    names = ["amplitude"]
    if model == "free":
        names.append("exponent")
    elif model == "mixed":
        names.append("quadratic")
    if kind == "pole":
        names += ["gamma", "sr", "q"]
    if kind != "held":
        names.append("tilt")
    if not fix_center:
        names.append("center")
    if not zero_offset:
        names.append("offset")
    n, k = len(y), len(names)
    if n <= k + 1 or len(np.unique(x)) <= k:
        raise ValueError(f"Need at least {k + 2} samples and {k + 1} distinct frequencies.")
    half = _half_depth_width(x, y)
    g0 = half / 1.55 if np.isfinite(half) and half > 0 else 1.0
    lower = dict(amplitude=-np.inf if model == "mixed" else 0.0, exponent=EXPONENT_LIMITS[0], quadratic=-np.inf,
                 center=x.min(), offset=0.0 if nonnegative_offset else -np.inf,
                 gamma=1e-3, sr=0.0, q=-POLE_Q_MAX, tilt=-0.9)
    upper = dict(amplitude=np.inf, exponent=EXPONENT_LIMITS[1], quadratic=np.inf, center=x.max(), offset=np.inf,
                 gamma=100.0, sr=50.0, q=POLE_Q_MAX, tilt=0.9)
    lo, hi = np.array([lower[key] for key in names]), np.array([upper[key] for key in names])
    fixed_exponent = 2.0 if model == "quadratic" else 4.0
    held_shape = {"gamma": np.inf, "sr": 0.0, "q": 0.0, "tilt": 0.0}
    if held is not None:
        held_shape = {"gamma": held.get("gamma", np.inf) / width, "sr": held.get("sr", 0.0) / width,
                      "q": held.get("q", 0.0), "tilt": held.get("tilt", 0.0) * width}

    def unpack(values):
        return {"center": 0.0, "offset": 0.0, "exponent": fixed_exponent, "quadratic": 0.0, **held_shape,
                **dict(zip(names, values))}

    def parts(v, xs):
        d = xs - v["center"]
        return pole_u(d, v["gamma"], v["sr"], v["q"]), 1.0 + v["tilt"] * d

    def residual(values):
        v = unpack(values)
        u, tilt = parts(v, x)
        return v["offset"] + tilt * (v["amplitude"] * u ** (v["exponent"] / 2) + v["quadratic"] * u) - y

    def starting_values(n0, g, sr):
        v = {**held_shape, "exponent": n0, "center": 0.0}
        if kind == "pole":
            v.update(gamma=g, sr=sr, q=0.0)
        u, _ = parts(v, x)
        basis = {"amplitude": u ** (n0 / 2), "quadratic": u, "offset": np.ones(n)}
        linear = [key for key in names if key in basis]
        initial = dict(zip(linear, np.linalg.lstsq(np.column_stack([basis[key] for key in linear]), y,
                                                   rcond=None)[0]))
        initial = {**v, "tilt": 0.0, **initial}
        if model != "mixed":
            initial["amplitude"] = max(initial["amplitude"], 1e-8)
        if nonnegative_offset and "offset" in initial:
            initial["offset"] = max(initial["offset"], 0.0)
        values = np.array([initial[key] for key in names], dtype=float)
        return np.clip(values, lo + 1e-9 * np.minimum(hi - lo, 1), hi - 1e-9 * np.minimum(hi - lo, 1))

    exponents = (1.0, 2.0, 4.0, 6.0) if model == "free" else (fixed_exponent,)
    if kind == "held" and model == "free" and np.isfinite(held.get("exponent", np.nan)):
        exponents = (float(np.clip(held["exponent"], *EXPONENT_LIMITS)),)   # warm start from the full fit
    if kind == "pole":
        exponents = (2.0, 4.0) if model == "free" else exponents
        shapes = [(g0 * 0.7, 0.0), (g0 * 1.4, 0.0), (g0, 0.6 * g0)]
    else:
        shapes = [(1.0, 0.0)]
    candidates = []
    quick = len(exponents) * len(shapes) > 1        # several starts: a short scout each, then polish the best
    for n0 in exponents:
        for g, sr in shapes:
            try:
                candidates.append(least_squares(residual, starting_values(n0, g, sr), bounds=(lo, hi),
                                                x_scale="jac", ftol=1e-12, xtol=1e-12, gtol=1e-13,
                                                max_nfev=60 if quick else 600))
            except (ValueError, np.linalg.LinAlgError):
                continue
    if not candidates:
        raise RuntimeError("Every starting point failed to fit.")
    best = min(candidates, key=lambda fit: fit.cost)
    if quick:
        best = least_squares(residual, np.clip(best.x, lo, hi), bounds=(lo, hi), x_scale="jac",
                             ftol=1e-12, xtol=1e-12, gtol=1e-13, max_nfev=800)
    v = unpack(best.x)
    dof = n - k
    rss = float(np.dot(best.fun, best.fun))
    _, singular, vh = np.linalg.svd(best.jac, full_matrices=False)
    issue = ""
    notes = []
    core = [i for i, key in enumerate(names) if key in ("amplitude", "exponent", "center")]
    stderr = dict.fromkeys(names, float("nan"))
    factors = {"center": width * 1e6, "offset": scale, "exponent": 1.0,
               "amplitude": scale / width ** v["exponent"], "quadratic": scale / width ** 2,
               "gamma": width, "sr": width, "q": 1.0, "tilt": 1.0 / width}
    if singular[-1] > singular[0] * 1e-14:
        covar = (vh.T / singular ** 2) @ vh * (rss / max(dof, 1))
        transform = np.diag([factors[key] for key in names])
        if model == "free":
            transform[names.index("amplitude"), names.index("exponent")] = (
                -v["amplitude"] * factors["amplitude"] * np.log(width))
        stderr = dict(zip(names, np.sqrt(np.maximum(np.diag(transform @ covar @ transform.T), 0.0))))
    if not best.success:
        issue = "optimizer did not converge"
    elif any(best.active_mask[i] for i in core) and not (model == "mixed"):
        issue = "a parameter reached its fit bound"
    elif model == "free" and not np.isfinite(stderr.get("exponent", np.nan)):
        issue = "parameters are not identifiable"
    if "offset" in names and nonnegative_offset and best.active_mask[names.index("offset")]:
        notes.append("P₀ held at 0 (a free P₀ would be negative)")
        v["offset"] = 0.0
    if kind == "held":
        notes.append("Γ, s and b₁ held at the full-range fit")
    precision_mse = (8 * np.finfo(float).eps) ** 2
    n_log_mse = n * (np.log(max(rss / n, precision_mse)) + 2 * np.log(scale))
    parameters = k + 1
    aicc = n_log_mse + 2 * parameters
    aicc += 2 * parameters * (parameters + 1) / (n - parameters - 1) if n > parameters + 1 else np.inf
    gamma = float(v["gamma"] * width) if np.isfinite(v["gamma"]) else float("inf")
    return Fit(model, float(center + v["center"] * width * 1e6), float(v["offset"] * scale),
               float(v["amplitude"] * scale / width ** v["exponent"]), float(v["exponent"]),
               float(v["quadratic"] * scale / width ** 2), stderr, n, dof,
               float(1 - rss / np.sum((y - y.mean()) ** 2)), float(np.sqrt(rss / n) * scale),
               float(aicc), float(n_log_mse + parameters * np.log(n)), issue, gamma, tuple(notes),
               float(v["sr"] * width), float(v["q"]), float(v["tilt"] / width))


def suggest_bounds(frequency, values) -> tuple[float, float, float] | None:
    """(start, stop, center) in Hz around the dip: ±1.5 half-depth widths, so the fit sees the bottom, the
    rise and the shoulder that pins Γ (v1.1.0; was a fixed share of the samples). None if there is no dip."""
    f, y = np.asarray(frequency, dtype=float), np.asarray(values, dtype=float)
    keep = np.isfinite(f) & np.isfinite(y)
    f, y = f[keep], y[keep]
    if len(f) < 2 * MIN_WINDOW_POINTS:
        return None
    order = np.argsort(f)
    f, y = f[order], y[order]
    k = max(1, len(y) // 100)
    smooth = np.convolve(y, np.ones(k) / k, mode="same") if len(y) > k else y
    center = float(f[int(np.argmin(smooth))])
    half = _half_depth_width((f - center) / 1e6, y)
    if not np.isfinite(half) or half <= 0:
        return None
    span = 1.5 * half * 1e6
    start, stop = max(f[0], center - span), min(f[-1], center + span)
    if np.count_nonzero((f >= start) & (f <= stop)) < 2 * MIN_WINDOW_POINTS:
        return None
    return float(start), float(stop), center


def noise_sigma(values) -> float:
    """Noise σ of the samples themselves, not of a fit: 1.4826·MAD of the second differences / √6, so a
    model that misses the line shape cannot inflate it (the old residual-based σ could)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 5:
        return float("nan")
    second = np.diff(v, 2)
    return float(1.4826 * np.median(abs(second - np.median(second))) / np.sqrt(6.0))


def log_diagnostic(frequency, power, fit: Fit, noise=None, *, linear_power=True, sigma=None) -> LogDiagnostic:
    """log₁₀[(P − P₀)/(1 + b₁δ)] against log₁₀ δ_eff (δ_eff = √u; |δ| without a pole term): the local law is
    then one straight line of slope n. The side slopes use only points above LOG_FLOOR_SIGMAS·σ (v1.1.0)."""
    d, u, tilt = fit.shape(frequency)
    corrected = (power - fit.offset) / np.where(tilt > 0, tilt, np.nan)
    if fit.quadratic:
        corrected = corrected - fit.quadratic * u            # Mixed: the A₂ part is not the |δ|ⁿ law
    zero = d == 0
    nonpositive = ~zero & ~(corrected > 0)
    under = (~zero & ~nonpositive & (power < noise)) if noise is not None else np.zeros_like(zero)
    keep = ~(zero | nonpositive | under)
    x, y, low = 0.5 * np.log10(u[keep]), np.log10(corrected[keep]), d[keep] < 0
    floor = (np.log10(LOG_FLOOR_SIGMAS * sigma) if sigma is not None and np.isfinite(sigma) and sigma > 0
             else -np.inf)
    band = y > floor
    sides = {}
    for name, mask in (("Low frequency", low), ("High frequency", ~low), ("Combined", np.ones_like(low))):
        mask = mask & band
        n = int(mask.sum())
        slope, intercept = (np.polyfit(x[mask], y[mask], 1) if n >= 3 and np.ptp(x[mask]) > 0
                            else (np.nan, np.nan))
        sides[name] = LogSide(n, float(slope), float(intercept))
    corrected_axes = np.isfinite(fit.gamma) or bool(fit.tilt)
    return LogDiagnostic(x, y, low, sides, {"zero detuning": int(zero.sum()),
                                            ("nonpositive P − P₀" if linear_power else "nonpositive Y − Y₀"): int(nonpositive.sum()),
                                            "below noise floor": int(under.sum()),
                                            f"within {LOG_FLOOR_SIGMAS:g}σ of P₀ (not in slopes)": int((~band).sum())},
                         band, float(floor), fit, corrected_axes)


def window_sensitivity(frequency, power, center, bounds, *, fix_center=False, zero_offset=False,
                       nonnegative_offset=False, shape=None):
    """Refit n within each nested window of the same trace (Γ, s and b₁ held at the full-range fit: a
    narrow window cannot pin them, and the bare law there would read n low)."""
    half_span = min(center - bounds[0], bounds[1] - center)
    if half_span <= 0:
        return []
    width_samples = np.linspace(half_span / 15, half_span, 15)
    results = []
    for width in width_samples:
        use = np.abs(frequency - center) <= width
        count = int(use.sum())
        try:
            if count < MIN_WINDOW_POINTS or not (np.any(frequency[use] < center) and np.any(frequency[use] > center)):
                raise ValueError("too few points or missing one side")
            fit = fit_power(frequency[use], power[use], "free", center, fix_center=fix_center, zero_offset=zero_offset,
                            nonnegative_offset=nonnegative_offset, shape=shape)
            low, high = fit.interval("exponent")
            if fit.issue or not np.isfinite([low, high]).all() or high - low > 4:
                raise ValueError(fit.issue or "exponent is poorly constrained")
            results.append(WindowPoint(float(width / 1e6), count, fit.exponent, low, high))
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as error:
            results.append(WindowPoint(float(width / 1e6), count, issue=str(error)))
    return results


def fit_taylor(frequency, amplitude, center) -> Taylor:
    """Joint Re/Im linear fit at the independently determined power-fit center."""
    delta = (frequency - center) / 1e6
    use = np.isfinite(delta) & np.isfinite(amplitude)
    d, signal = delta[use], amplitude[use]
    if len(d) < 5 or len(np.unique(d)) < 5:
        raise ValueError("Complex Taylor fitting requires at least five distinct frequencies.")
    width = float(np.max(abs(d)))
    design = np.polynomial.polynomial.polyvander(d / width, 3)
    y = np.column_stack((signal.real, signal.imag))
    coef, _, rank, singular = np.linalg.lstsq(design, y, rcond=None)
    if rank < 4 or singular[-1] <= singular[0] * 1e-9:
        raise ValueError("The complex Taylor coefficients are not identifiable in this window.")
    dof = len(d) - 4
    residual = y - design @ coef
    noise_covariance = residual.T @ residual / dof
    factors = width ** np.arange(4)
    weights = np.diag(np.linalg.pinv(design.T @ design)) / factors ** 2
    covariance = weights[:, None, None] * noise_covariance
    errors = np.sqrt(np.maximum(np.diagonal(covariance, axis1=-2, axis2=-1), 0.0))
    return Taylor((coef[:, 0] + 1j * coef[:, 1]) / factors, errors, covariance, dof)


def analyze(trace: Trace, settings: Settings) -> Analysis:
    if np.iscomplexobj(trace.values):
        raise ValueError("Choose a real-valued Transform or Y equation to fit complex data.")
    if settings.fix_center and settings.center is None:
        raise ValueError("Enter a manual center before fixing it.")
    inside, excluded = select_points(trace, *settings.bounds)
    used, exclusions = select_points(trace, *settings.bounds, settings.noise if settings.exclude_noise else None)
    excluded.update(exclusions)
    excluded["within range below noise floor"] = (
        int((inside & (trace.values < settings.noise)).sum()) if settings.noise is not None else 0)
    if not np.any(used):
        raise ValueError("The chosen range and threshold leave no finite samples to fit.")
    f, p = trace.frequency[used], trace.values[used]
    center = settings.center if settings.center is not None else float(f[np.argmin(p)])
    fits, failures = {}, {}
    for name in MODELS:
        try:
            fits[name] = fit_power(f, p, name, center, fix_center=settings.fix_center,
                                   zero_offset=settings.zero_offset, nonnegative_offset=trace.linear_power)
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as error:
            failures[name] = str(error)
    selected = fits.get(settings.primary)
    sigma = noise_sigma(p)
    log = (log_diagnostic(trace.frequency[inside], trace.values[inside], selected, settings.noise,
                          linear_power=trace.linear_power, sigma=sigma) if selected else None)
    free = fits.get("free")
    reliable = free is not None and not free.issue
    windows = window_sensitivity(f, p, free.center if reliable else center, settings.bounds,
                                 fix_center=settings.fix_center, zero_offset=settings.zero_offset,
                                 nonnegative_offset=trace.linear_power,
                                 shape=(dict(gamma=free.gamma, sr=free.sr, q=free.q, tilt=free.tilt,
                                             exponent=free.exponent)
                                        if reliable else None)) if fits else []
    taylor, taylor_issue = None, ""
    if settings.complex_taylor:
        if trace.amplitude is None:
            taylor_issue = "The source channel contains no complex Re/Im samples."
        elif selected is None or selected.issue:
            taylor_issue = "The selected model must have a reliable fitted center first."
        else:
            try:
                taylor = fit_taylor(f, trace.amplitude[used], selected.center)
            except (ValueError, np.linalg.LinAlgError) as error:
                taylor_issue = str(error)
    return Analysis(settings, used, excluded, fits, failures, log, windows, taylor, taylor_issue, trace.linear_power)
