"""Shared EP scaling plots for the Qt canvas and the report exporter."""

import numpy as np
from matplotlib.figure import Figure

from .ep_scaling import FREQUENCY_UNITS, MODELS


DATA_COLOR = "#3886df"
GUIDE_COLOR = "#606A73"          # neutral guides; the app theme recolours them by their gid
GUIDE = "lablog-secondary"      # = app.theme.SECONDARY_LINE_GID (kept literal: this module also runs headless)
MODEL_STYLES = {"quadratic": ("#df922d", "--"), "quartic": ("#df565d", "--"),
                "free": ("#38a36b", "-"), "mixed": ("#a072d7", "-")}


def draw_diagnostic(figure, trace, result, mode, show_all=True, show_residual=True, rotate=False):
    figure.clear()
    if mode == "linear" and trace is not None:
        _linear(figure, trace, result, show_all, show_residual)
    elif result and mode == "log" and result.log:
        _log(figure, result.log, trace.linear_power)
    elif result and mode == "windows" and result.windows:
        _windows(figure, result.windows)
    elif result and mode == "complex" and result.taylor:
        _complex(figure, trace, result, rotate)
    else:
        axis = figure.add_subplot()
        axis.set_axis_off()
        if result and mode == "complex":
            message = result.taylor_issue or "Enable Complex Taylor verification to show this plot."
        else:
            message = "Choose a trace and run EP Scaling Fitting."
        axis.set_title(message)


def report_figures(scaling):
    result = scaling.result
    modes = [("fit", "linear")]
    if result.log:
        modes.append(("loglog", "log"))
    if result.windows:
        modes.append(("windows", "windows"))
    if result.taylor:
        modes.append(("taylor", "complex"))
    figures = {}
    for name, mode in modes:
        figure = Figure(figsize=(8, 4.8), layout="constrained")
        draw_diagnostic(figure, scaling.trace, result, mode, rotate=scaling.phase_aligned)
        figures[f"fig_ep_scaling_{name}"] = figure
    return figures


def _linear(figure, trace, result, show_all, show_residual):
    factor = FREQUENCY_UNITS[trace.x_unit]
    frequency_label = f"Frequency ({trace.x_unit})"
    if result and result.fits and show_residual:
        axis, residual = figure.subplots(2, 1, sharex=True, height_ratios=(3, 1))
        residual.set(xlabel=frequency_label, ylabel="Data − fit")
        residual.axhline(0, color=GUIDE_COLOR, linewidth=0.8, gid=GUIDE)
        residual.grid(alpha=0.4)
    else:
        axis, residual = figure.add_subplot(), None
        axis.set_xlabel(frequency_label)
    mask = np.isfinite(trace.frequency) & np.isfinite(trace.values)
    f, x, y = trace.frequency[mask], trace.x[mask], trace.values[mask]
    if np.iscomplexobj(y):
        axis.plot(x, y.real, ".", color=DATA_COLOR, markersize=4, label="Real data")
        axis.plot(x, y.imag, ".", color="#a072d7", markersize=4, label="Imaginary data")
    else:
        axis.plot(x, y, ".", color=DATA_COLOR, markersize=4, label="Experimental data")
    axis.set_ylabel(trace.y_label)
    axis.grid(alpha=0.4)
    if result:
        start, stop = result.settings.bounds
        axis.axvspan(start / factor, stop / factor, color=DATA_COLOR, alpha=.13, label="Fit range")
        noise = result.settings.noise
        if noise is not None:
            axis.axhline(noise, color=GUIDE_COLOR, linestyle="--", label="Noise floor", gid=GUIDE)
        used_f, used_y = trace.frequency[result.used], trace.values[result.used]
        fit_grid = np.linspace(float(used_f.min()), float(used_f.max()), 500)
        primary = result.fits.get(result.settings.primary)
        if primary:
            axis.axvline(primary.center / factor, color=GUIDE_COLOR, linestyle="--", label="Fitted center", gid=GUIDE)
        if noise is not None and result.settings.exclude_noise:
            under = (f >= start) & (f <= stop) & (y < noise)
            if np.any(under):
                axis.plot(x[under], y[under], "x", color=GUIDE_COLOR, label="Excluded by floor", gid=GUIDE)
        for name, fit in result.fits.items():
            if show_all or name == result.settings.primary:
                color, style = MODEL_STYLES[name]
                label = MODELS[name] + (" (unreliable)" if fit.issue else "")
                axis.plot(fit_grid / factor, fit.predict(fit_grid), color=color, linestyle=style, label=label)
                if residual is not None:
                    residual.plot(trace.x[result.used], used_y - fit.predict(used_f), ".", color=color, markersize=3)
    axis.legend(fontsize=8, loc="best")

def _log(figure, log, linear_power):
    """v1.1.0: the axes divide out the line's own tilt and poles (x = δ_eff, y = (P − P₀)/(1 + b₁δ)), so the
    zero's law is one straight line of slope n over the whole dip; points within 3σ are hollow, not fitted."""
    axis = figure.add_subplot()
    y_name = "P - P_0" if linear_power else "Y - Y_0"
    if log.corrected:
        axis.set(xlabel=r"$\log_{10}(\delta_\mathrm{eff}\,/\,\mathrm{MHz}),\quad "
                        r"\delta_\mathrm{eff} = |\delta|\,\sqrt{|p(0)|\,/\,|p(\delta)|}$",
                 ylabel=rf"$\log_{{10}}[({y_name})\,/\,(1 + b_1\delta)]$")
    else:
        axis.set(xlabel="log₁₀(|f − f₀| / MHz)", ylabel="log₁₀(P − P₀)" if linear_power else "log₁₀(Y − Y₀)")
    axis.grid(alpha=0.4)
    if not len(log.x):
        axis.set_title("No eligible samples after Log-Log exclusions")
        return
    band = log.band if log.band is not None else np.ones_like(log.low)
    for name, mask, color in (("Low frequency", log.low, DATA_COLOR), ("High frequency", ~log.low, "#b18be7"),
                              ("Combined", np.ones_like(log.low), "#38a36b")):
        if name != "Combined" and np.any(mask):
            axis.plot(log.x[mask & band], log.y[mask & band], ".", color=color, label=name)
            if np.any(mask & ~band):
                axis.plot(log.x[mask & ~band], log.y[mask & ~band], "o", markersize=3, markerfacecolor="none",
                          markeredgecolor=color, alpha=.6)
        side = log.sides[name]
        if np.isfinite(side.slope):
            xs = np.array([log.x[mask & band].min(), log.x[mask & band].max()])
            axis.plot(xs, side.intercept + side.slope * xs, color=color, label=f"{name} fit · n={side.slope:.3g}")
    if np.isfinite(log.floor):
        axis.axhline(log.floor, color=GUIDE_COLOR, linestyle=":", label="3σ noise (points below: hollow, not fitted)", gid=GUIDE)
    anchor = band if np.any(band) else np.ones_like(band)
    xs = np.array([log.x.min(), log.x.max()])
    x0, y0 = np.median(log.x[anchor]), np.median(log.y[anchor])
    for slope, color in ((2, MODEL_STYLES["quadratic"][0]), (4, MODEL_STYLES["quartic"][0])):
        axis.plot(xs, y0 + slope * (xs - x0), "--", color=color, label=f"Slope {slope} reference")
    low_y = np.nanmin(log.y[anchor]) - 1.0
    axis.set_ylim(bottom=max(axis.get_ylim()[0], low_y))
    if np.any(band):                                   # scattered noise points must not squash the fitted part
        span = np.ptp(log.x[band]) or 0.5
        axis.set_xlim(left=max(axis.get_xlim()[0], float(log.x[band].min()) - 0.6 * span))
    axis.legend(fontsize=8, loc="best")

def _windows(figure, windows):
    axis = figure.add_subplot()
    width = np.array([point.half_width for point in windows])
    n = np.array([point.exponent for point in windows])
    low = np.array([point.low for point in windows])
    high = np.array([point.high for point in windows])
    axis.plot(width, n, "o-", color=DATA_COLOR, markersize=4, label="Refitted n")
    axis.fill_between(width, low, high, color=DATA_COLOR, alpha=.22, label="95% confidence interval")
    invalid = ~np.isfinite(n)
    if np.any(invalid):
        axis.plot(width[invalid], np.full(invalid.sum(), .04), "x", color=GUIDE_COLOR, gid=GUIDE,
                  transform=axis.get_xaxis_transform(), label="Invalid window")
    for exponent, key in ((2, "quadratic"), (4, "quartic")):
        axis.axhline(exponent, linestyle="--", color=MODEL_STYLES[key][0], label=f"n = {exponent}")
    axis.set(xlabel="Fitting half-width (MHz)", ylabel="Fitted exponent n")
    axis.grid(alpha=0.4)
    axis.legend(fontsize=8, loc="best")

def _complex(figure, trace, result, rotate):
    fit = result.taylor
    center = result.fits[result.settings.primary].center
    detuning = (trace.frequency[result.used] - center) / 1e6
    samples = trace.amplitude[result.used]
    if rotate:
        samples = samples * np.exp(-1j * np.angle(fit.coefficients[2]))
        fit = fit.phase_aligned()
    d = np.linspace(detuning.min(), detuning.max(), 500)
    prediction = np.polynomial.polynomial.polyval(d, fit.coefficients)
    axis = figure.add_subplot()
    for attr, color in (("real", DATA_COLOR), ("imag", "#a072d7")):
        axis.plot(detuning, getattr(samples, attr), ".", color=color, label=f"{attr.title()} data")
        axis.plot(d, getattr(prediction, attr), "--", color=color, label=f"{attr.title()} Taylor")
    axis.axvline(0, color=GUIDE_COLOR, linestyle="--", gid=GUIDE)
    axis.set(xlabel="Detuning from f₀ (MHz)", ylabel="Complex amplitude component")
    axis.grid(alpha=0.4)
    axis.legend(fontsize=8, loc="best")
