"""Display and CSV output for the EP scaling diagnostics."""

import csv
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .ep_scaling import MODELS, Analysis, Trace


@dataclass(frozen=True)
class ScalingReport:
    trace: Trace
    result: Analysis
    source: str
    input_source: str
    formulas: tuple[str, str]
    phase_aligned: bool


def format_report(trace, result, source, formulas=("", ""), phase_aligned=False):
    values = trace.frequency[result.used]
    quantity = "power" if trace.linear_power else "Y"
    offset = "P₀" if trace.linear_power else "Y₀"
    msg = [source, f"Transform: {trace.transform} · Fit input: {trace.y_label}",
           f"Requested range: {result.settings.bounds[0]/1e9:.9f}–{result.settings.bounds[1]/1e9:.9f} GHz",
           f"Used range: {values.min()/1e9:.9f}–{values.max()/1e9:.9f} GHz ({len(values)} points)",
           "Fit exclusions: " + ", ".join(f"{name} {value}" for name, value in result.excluded.items()
                                          if name != "within range below noise floor"),
           f"Offset: {'fixed at 0' if result.settings.zero_offset else 'free'} · "
           f"Center: {'fixed' if result.settings.fix_center else 'free'}"]
    if any(formula.strip() for formula in formulas):
        msg += [f"Applied formulas: X = {formulas[0] or 'x'}; Y = {formulas[1] or 'y'}",
                "Interpret scaling only if these formulas preserve the physical frequency and linear power."]
    msg += ["", result.assessment(),
            "A quadratic or quartic law alone does not establish an exceptional point.", ""]
    valid = [fit for fit in result.fits.values() if not fit.issue]
    if valid:
        best_aicc = min(valid, key=lambda fit: fit.aicc)
        best_bic = min(valid, key=lambda fit: fit.bic)
        msg += [f"Lowest AICc: {MODELS[best_aicc.model]} · Lowest BIC: {MODELS[best_bic.model]}",
                "Compare the signed residuals before interpreting this ranking.", ""]
    for name, fit in result.fits.items():
        msg += [f"{MODELS[name]}{' — ' + fit.issue if fit.issue else ''}",
                f"  f₀ = {fit.center/1e9:.9f} GHz · {offset} = {fit.offset:.7g}",
                f"  {'A₄' if name == 'mixed' else 'A'} = {fit.amplitude:.7g} [{quantity}/MHz^{fit.exponent:.5g}]",
                f"  Γ = {_gamma(fit)} · s_r = {fit.sr:.4g} MHz · q = {fit.q:.3g} · b₁ = {fit.tilt:.4g} /MHz"
                + (" · " + "; ".join(fit.notes) if fit.notes else ""),
                f"  R² = {fit.r2:.6g} · RMSE = {fit.rmse:.6g} · AICc = {fit.aicc:.6g} · BIC = {fit.bic:.6g}"]
        if name == "free":
            low, high = fit.interval("exponent")
            msg.append(f"  n = {fit.exponent:.6g} · SE = {fit.stderr.get('exponent', np.nan):.5g} · 95% CI [{low:.5g}, {high:.5g}]")
        elif name == "mixed":
            low, high = fit.interval("quadratic")
            check = ("excludes zero" if low * high > 0 else "includes zero") if np.isfinite([low, high]).all() else "unavailable"
            msg.append(f"  A₂ = {fit.quadratic:.7g} [{quantity}/MHz²] · 95% CI [{low:.5g}, {high:.5g}] ({check})")
        msg.append("")
    for name, error in result.failures.items():
        msg.append(f"{MODELS[name]} unavailable — {error}")
    if result.log:
        msg += ["Log–Log diagnostic (not used by the primary fit; tilt and poles divided out: x = δ_eff, "
                "y = (P − P₀)/(1 + b₁δ))"
                if result.log.corrected else "Log–Log diagnostic (not used by the primary fit)"]
        msg.extend(f"  {label}: n = {side.slope:.5g} ({side.count} points)" for label, side in result.log.sides.items())
        msg.append("  Exclusions: " + ", ".join(f"{name} {value}" for name, value in result.log.excluded.items()))
    invalid = sum(bool(item.issue) for item in result.windows)
    if result.windows:
        msg += ["", f"Window sensitivity: {len(result.windows) - invalid} valid, {invalid} invalid."]
        msg.extend(f"  {reason} ({count})" for reason, count in Counter(w.issue for w in result.windows if w.issue).items())
    if result.taylor:
        from scipy.stats import t

        fit = result.taylor.phase_aligned() if phase_aligned else result.taylor
        radius = t.ppf(.975, fit.dof) * np.linalg.norm(fit.stderr, axis=1)
        alignment = " (phase-aligned)" if phase_aligned else ""
        msg += ["", f"Complex Taylor expansion about the selected fit center{alignment}",
                "Uncertainties are conditional on that center. Zero checks use approximate 95% bounds."]
        for i, (value, (re_err, im_err)) in enumerate(zip(fit.coefficients, fit.stderr)):
            unit = f"amplitude/MHz^{i}" if i else "amplitude"
            note = ("consistent with zero" if abs(value) <= radius[i] else "distinguishable from zero") if i < 3 else ""
            msg.append(f"  C{i} = {value.real:.6g} {value.imag:+.6g}i [{unit}] · SE(Re, Im) = ({re_err:.3g}, {im_err:.3g}) {note}")
    elif result.taylor_issue:
        msg += ["", f"Complex Taylor unavailable — {result.taylor_issue}"]
    return "\n".join(msg)


def _gamma(fit) -> str:
    if not np.isfinite(fit.gamma):
        return "∞ (no pole term)"
    error = fit.stderr.get("gamma", float("nan"))
    return f"{fit.gamma:.6g} MHz" + (f" ± {error:.3g}" if np.isfinite(error) else "")


def write_csv(path, trace, result, source, formulas=("", ""), phase_aligned=False, faq=False):
    """``faq``: end with the questions people ask (the stand-alone export; the EP report has them in its PDF)."""
    quantity = "power" if trace.linear_power else "Y"
    offset = "P0" if trace.linear_power else "Y0"
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file)
        out.writerow(["Trace", source])
        out.writerow(["Transform", trace.transform, "Fit input", trace.y_label,
                      "X formula", formulas[0], "Y formula", formulas[1]])
        out.writerow(["Requested Hz", *result.settings.bounds, "Noise floor", result.settings.noise,
                      "Exclude below floor", result.settings.exclude_noise, "Diagnostic model", result.settings.primary])
        out.writerow(["Initial center (Hz)", result.settings.center, "Fixed center", result.settings.fix_center,
                      "Fixed zero offset", result.settings.zero_offset, "Complex Taylor", result.settings.complex_taylor,
                      "Complex Taylor status", result.taylor_issue])
        values = trace.frequency[result.used]
        out.writerow(["Used Hz", values.min(), values.max(), "Points", len(values)])
        out.writerows(result.excluded.items())
        out.writerow(["Assessment", result.assessment()])
        out.writerow([])
        out.writerow(["Model", "Center (GHz)", offset, f"A ({quantity}/MHz^n)", f"A2 ({quantity}/MHz^2)", "n",
                      "n standard error", "n CI 95% low", "n CI 95% high", "R2", "RMSE", "AICc", "BIC", "Points", "Status",
                      "Gamma (MHz)", "Gamma standard error", "Pole splitting s_r (MHz)", "Pole q", "Tilt b1 (1/MHz)",
                      "Notes"])
        for name, fit in result.fits.items():
            ci = fit.interval("exponent") if name == "free" else ("", "")
            out.writerow([MODELS[name], fit.center / 1e9, fit.offset, fit.amplitude, fit.quadratic, fit.exponent,
                          fit.stderr.get("exponent", ""), *ci, fit.r2, fit.rmse, fit.aicc, fit.bic, fit.n_points, fit.issue,
                          fit.gamma, fit.stderr.get("gamma", ""), fit.sr, fit.q, fit.tilt, "; ".join(fit.notes)])
        for name, error in result.failures.items():
            out.writerow([MODELS[name], *([""] * 13), error])
        if result.log:
            out.writerow([])
            out.writerow(["Log side", "Points", "Slope", "Intercept"])
            out.writerows([name, side.count, side.slope, side.intercept] for name, side in result.log.sides.items())
            out.writerows(result.log.excluded.items())
        out.writerow([])
        out.writerow(["Half-width (MHz)", "Points", "n", "95% low", "95% high", "Invalid reason"])
        out.writerows([w.half_width, w.count, w.exponent if not w.issue else "", w.low if not w.issue else "",
                       w.high if not w.issue else "", w.issue] for w in result.windows)
        if result.taylor:
            fit = result.taylor.phase_aligned() if phase_aligned else result.taylor
            out.writerow([])
            out.writerow(["Taylor coefficient", "Real", "Imaginary", "SE Real", "SE Imaginary", "Phase aligned", phase_aligned])
            out.writerows([f"C{i}", value.real, value.imag, *fit.stderr[i]] for i, value in enumerate(fit.coefficients))
        out.writerow([])
        all_f = trace.frequency[result.used]
        models = list(result.fits)
        curves = [result.fits[name].predict(all_f) for name in models]
        out.writerow(["Frequency (Hz)", f"Experimental {quantity}", *[MODELS[name] for name in models]])
        out.writerows(zip(all_f, trace.values[result.used], *curves))
        if faq:
            from ..faq import scaling_faq
            from ..report_lang import T

            out.writerow([])
            out.writerow([T("常見問題", "Frequently asked questions")])
            out.writerow([T("問題", "Question"), T("回答", "Answer")])
            out.writerows(scaling_faq())
