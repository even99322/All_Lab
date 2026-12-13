"""EP analysis export: figures, CSV tables, Markdown, run information and the combined PDF.

Figure builders return ``matplotlib.figure.Figure`` objects (no pyplot), so the
same code feeds both the GUI canvases and the PNG/PDF export.  Figure text is
English to avoid missing CJK glyphs; the report itself is Chinese.
"""

from __future__ import annotations

import csv
import json
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from ..core.ep_scaling_plot import report_figures
from ..core.ep_scaling_report import format_report as format_scaling_report, write_csv as write_scaling_csv
from .fit_quartic import PARAMS, Check, _ci_text
from .fit_map import MODEL_NAMES, model_map
from .pipeline import Bundle, TraceRun
from ..report_lang import T, language
from ..report_lang import tr
from contextlib import contextmanager

PDF_NAME = "EP_擬合總報告.pdf"            # Chinese report (the names follow the report language)
IMAGE_DIR = "圖檔"
PDF_NAMES = {"zh": PDF_NAME, "en": "EP_fit_report.pdf"}
IMAGE_DIRS = {"zh": IMAGE_DIR, "en": "images"}


def pdf_name() -> str:
    return PDF_NAMES[language()]


def image_dir_name() -> str:
    return IMAGE_DIRS[language()]
PDF_DIR = "pdf"
CSV_DIR = "csv"
COLORS = {"data": "#3b6fb6", "n2": "#d98a1c", "n4": "#c8414b", "free": "#2f9a62", "grey": "#8a8f98"}
VERDICT_COLORS = {"PASS": "#2f9a62", "WARN": "#d98a1c", "FAIL": "#c8414b", "INCONCLUSIVE": "#7b6fd0"}


# --------------------------------------------------------------------------
# §4.7 figures
# --------------------------------------------------------------------------
def fig_quartic_fit(q) -> Figure:
    fig = Figure(figsize=(9, 4.2), layout="constrained")
    ax_db, ax_lin = fig.subplots(1, 2)
    w = q.reference
    f0 = w.fits["n4"].values["f0"]
    f, r = q.f_mhz, q.r
    lim = 4 * w.half_width
    show = np.abs(f - f0) <= lim
    grid = np.linspace(f[show].min(), f[show].max(), 1200)
    for ax, db in ((ax_db, True), (ax_lin, False)):
        y = 10 * np.log10(np.clip(r[show], 1e-12, None)) if db else r[show]
        ax.plot(f[show] - f0, y, ".", ms=3, color=COLORS["data"], label="data")
        for name in ("n2", "n4", "free"):
            fit = w.fits[name]
            m = fit.predict(grid)
            label = {"n2": "n = 2", "n4": "n = 4", "free": f"n free = {fit.values['n']:.2f}"}[name]
            ax.plot(grid - f0, 10 * np.log10(np.clip(m, 1e-12, None)) if db else m,
                    color=COLORS[name], lw=1.4, ls="--" if name != "free" else "-", label=label)
        ax.axvspan(-w.half_width, w.half_width, color=COLORS["grey"], alpha=0.12, lw=0,
                   label=f"window k = {w.k:g}")
        ax.set_xlabel("δ = f − f0 (MHz)")
        ax.set_ylabel("|S|² (dB)" if db else "|S|² (linear)")
        ax.grid(alpha=0.3)
    ax_db.legend(fontsize=8)
    fig.suptitle(f"Quartic test · overall: {q.overall}", fontsize=11)
    return fig


def fig_loglog_slope(q) -> Figure:
    fig = Figure(figsize=(5.5, 4.4), layout="constrained")
    ax = fig.add_subplot()
    w = q.reference
    fit = w.fits["free"]
    f0, F = fit.values["f0"], fit.values["F"]
    f, r = q.f_mhz[w.mask], q.r[w.mask]
    d, y = np.abs(f - f0), r - F
    ok = (d > 0) & (y > 0)
    left = (f - f0) < 0
    ax.loglog(d[ok & left], y[ok & left], ".", ms=4, color=COLORS["data"], label="δ < 0")
    ax.loglog(d[ok & ~left], y[ok & ~left], ".", ms=4, color="#7b6fd0", label="δ > 0")
    if ok.any():
        xs = np.geomspace(d[ok].min(), d[ok].max(), 50)
        anchor_x = np.median(d[ok])
        anchor_y = np.exp(np.median(np.log(y[ok])))
        for slope, key in ((4, "n4"), (2, "n2")):
            ax.loglog(xs, anchor_y * (xs / anchor_x) ** slope, "--", color=COLORS[key], label=f"slope {slope}")
    noise = q.sigma[w.mask].min()
    ax.axhline(noise, color=COLORS["grey"], ls=":", label="σ_R (min)")
    ax.set_xlabel("|δ| (MHz)")
    ax.set_ylabel("R − F")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    ax.set_title(f"window k = {w.k:g}, F = {F:.2e}", fontsize=10)
    return fig


def fig_profile_n(q) -> Figure:
    fig = Figure(figsize=(5.5, 4.2), layout="constrained")
    ax = fig.add_subplot()
    for w in q.windows:
        if w.profile is None:
            continue
        p = w.profile
        base = np.min(p.chi2)
        lw = 2.0 if w is q.reference else 1.0
        ax.plot(p.n, p.chi2 - base, lw=lw, label=f"k = {w.k:g}  {_ci_text(p.ci, p.open_low, p.open_high)}")
    p = q.reference.profile
    ax.axhline(p.threshold, color=COLORS["grey"], ls=":", label=f"Δχ² = {p.threshold:.3g}")
    ax.axvspan(*p.ci, color=COLORS["free"], alpha=0.12, lw=0)
    ax.axvline(2, color=COLORS["n2"], ls="--", lw=1)
    ax.axvline(4, color=COLORS["n4"], ls="--", lw=1)
    top = max(4 * p.threshold, 10)
    ax.set_ylim(0, top)
    ax.set_xlabel("n (fixed)")
    ax.set_ylabel("χ²(n) − χ²min")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return fig


def fig_residuals(q) -> Figure:
    fig = Figure(figsize=(8, 4.2), layout="constrained")
    axes = fig.subplots(2, 1, sharex=True, sharey=True)
    w = q.reference
    f = q.f_mhz[w.mask] - w.fits["n4"].values["f0"]
    for ax, name in zip(axes, ("n2", "n4")):
        res = w.fits[name].residual
        ax.plot(f, res, ".", ms=3, color=COLORS[name])
        ax.axhline(0, color=COLORS["grey"], lw=0.8)
        ax.set_ylabel(f"{'n = 2' if name == 'n2' else 'n = 4'}\n(R−model)/σ")
        ax.grid(alpha=0.3)
        ax.set_title(f"χ²_red = {w.fits[name].chi2_red:.3g}", fontsize=9, loc="right")
    axes[-1].set_xlabel("δ (MHz)")
    return fig


# --------------------------------------------------------------------------
# §5.5 figures
# --------------------------------------------------------------------------
def fig_map_fit(m, sweep_label="sweep") -> Figure:
    fig = Figure(figsize=(12, 4), layout="constrained")
    axes = fig.subplots(1, 3, sharey=True)
    d = m.data
    model = model_map(m.full.values, d.f, d.current, m.geometry, d.f_ref)
    data_db = 20 * np.log10(np.clip(np.abs(d.s), 1e-6, None))
    model_db = 20 * np.log10(np.clip(np.abs(model), 1e-6, None))
    res = np.abs(d.s - model) / d.sigma
    extent = [d.current.min(), d.current.max(), d.f.min(), d.f.max()]
    vmin = float(np.percentile(data_db, 1))
    for ax, img, title, kw in ((axes[0], data_db, "data |S| (dB)", dict(vmin=vmin, vmax=0)),
                               (axes[1], model_db, f"{m.geometry} fit |S| (dB)", dict(vmin=vmin, vmax=0)),
                               (axes[2], res, "|residual| / σ", dict(cmap="magma"))):
        im = ax.imshow(img, origin="lower", aspect="auto", extent=extent, **kw)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel(sweep_label)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4))
        fig.colorbar(im, ax=ax, shrink=0.85)
    axes[0].set_ylabel("f (MHz)")
    return fig


def fig_complex_plane(m) -> Figure:
    fig = Figure(figsize=(6, 4.8), layout="constrained")
    ax = fig.add_subplot()
    t = m.track
    sc = None
    for i in range(2):
        sc = ax.scatter(t.zeros[i].real, t.zeros[i].imag, c=t.delta, cmap="coolwarm", s=8, marker="o")
        ax.scatter(t.poles[i].real, t.poles[i].imag, c=t.delta, cmap="coolwarm", s=10, marker="x")
    ax.axhline(0, color=COLORS["grey"], lw=0.8)
    ax.set_xlabel("Re f (MHz)")
    ax.set_ylabel("Im f (MHz)")
    ax.set_title(f"{m.geometry}: zeros (o) and poles (x) vs Δ21, EP at Δ* = {m.delta_ep:.3g} MHz", fontsize=10)
    if sc is not None:
        fig.colorbar(sc, ax=ax, label="Δ21 (MHz)")
    ax.grid(alpha=0.3)
    return fig


def fig_sqrt_scaling(m) -> Figure:
    fig = Figure(figsize=(5.5, 4.4), layout="constrained")
    ax = fig.add_subplot()
    sq = m.sqrt_fit
    ax.loglog(sq["delta"], sq["split"], "o", ms=3, color=COLORS["data"], label=f"zeros, α = {sq['zeros']['alpha']:.3f}")
    ax.loglog(sq["delta"], sq["pole_split"], "x", ms=3, color="#7b6fd0", label=f"poles, α = {sq['poles']['alpha']:.3f}")
    x = sq["delta"]
    y0 = sq["split"][len(x) // 2]
    for slope, key in ((0.5, "free"), (1.0, "n2")):
        ax.loglog(x, y0 * (x / x[len(x) // 2]) ** slope, "--", color=COLORS[key], label=f"slope {slope:g}")
    ax.set_xlabel("|Δ21 − Δ*| (MHz)")
    ax.set_ylabel("eigenvalue splitting (MHz)")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    return fig


def fig_w_merging(mg, f_mhz=None, r_map=None, sweep_label="sweep", sweep_unit="") -> Figure:
    fig = Figure(figsize=(10, 4.2), layout="constrained")
    ax_img, ax_fit = fig.subplots(1, 2)
    if f_mhz is not None and r_map is not None:
        extent = [mg.current.min(), mg.current.max(), f_mhz.min(), f_mhz.max()]
        db = 10 * np.log10(np.clip(r_map, 1e-8, None))
        ax_img.imshow(db, origin="lower", aspect="auto", extent=extent, vmin=np.percentile(db, 1), vmax=0)
    for i, dips in zip(mg.current, mg.dips):
        ax_img.plot(np.full(dips.size, i), dips, "w.", ms=2)
    ax_img.set_xlabel(sweep_label)
    ax_img.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax_img.set_ylabel("f (MHz)")
    ax_img.set_title("dips per trace", fontsize=10)
    ok = np.isfinite(mg.spacing) & (mg.spacing > 0)
    x = np.abs(mg.delta[ok])
    ax_fit.loglog(x, mg.spacing[ok], "o", ms=3, color=COLORS["data"], label="dip spacing")
    if np.isfinite(mg.fit.get("alpha", np.nan)) and x.size:
        xs = np.geomspace(x[x > 0].min(), x.max(), 50)
        ax_fit.loglog(xs, np.exp(mg.fit["intercept"]) * xs ** mg.fit["alpha"], "-", color=COLORS["free"],
                      label=f"α = {mg.fit['alpha']:.3f}")
    sweep_delta = "|sweep − reference|" + (f" ({sweep_unit})" if sweep_unit else "")
    ax_fit.set_xlabel("|Δ21| (MHz)" if mg.delta_is_frequency else sweep_delta)
    ax_fit.set_ylabel("spacing (MHz)")
    ax_fit.grid(alpha=0.3, which="both")
    ax_fit.legend(fontsize=8)
    return fig


def figures(bundle: Bundle) -> dict[str, Figure]:
    out = {}
    q = bundle.quartic
    ds = bundle.dataset
    sweep_label = f"Sweep ({ds.sweep_unit})" if ds.sweep_unit else "Sweep"
    if q is not None:
        out.update(fig_quartic_fit=fig_quartic_fit(q), fig_loglog_slope=fig_loglog_slope(q),
                   fig_profile_n=fig_profile_n(q), fig_residuals=fig_residuals(q))
    if bundle.map is not None:
        out.update(fig_map_fit=fig_map_fit(bundle.map, sweep_label), fig_complex_plane=fig_complex_plane(bundle.map),
                   fig_sqrt_scaling=fig_sqrt_scaling(bundle.map))
    if bundle.merging is not None:
        out["fig_W_merging"] = fig_w_merging(bundle.merging, ds.f_mhz, ds.power(), sweep_label, ds.sweep_unit)
    return out


# --------------------------------------------------------------------------
# Tables and report
# --------------------------------------------------------------------------
def all_checks(bundle: Bundle) -> list[tuple[str, Check]]:
    rows = []
    if bundle.quartic:
        rows += [(T("§4 四次方", "§4 quartic"), c) for c in bundle.quartic.checks]
    if bundle.map:
        rows += [(T("§5 二維圖", "§5 2D map"), c) for c in bundle.map.checks]
    if bundle.merging and bundle.merging.check:
        rows.append((T("§6 W 形合併", "§6 W-shape merging"), bundle.merging.check))
    return rows


def write_quartic_table(q, path: Path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["k", "half_width_MHz", "points", "model", *[x for p in PARAMS for x in (p, p + "_err")],
                    "chi2", "chi2_red", "AIC", "BIC", "n_CI_low", "n_CI_high", "starts_agree", "issue"])
        for win in q.windows:
            if not win.fits:
                w.writerow([win.k, win.half_width, int(win.mask.sum()), "", *[""] * (2 * len(PARAMS)),
                            "", "", "", "", "", "", "", tr(win.issue)])
                continue
            for name, fit in win.fits.items():
                ci = win.profile.ci if name == "free" and win.profile else ("", "")
                w.writerow([win.k, win.half_width, fit.n_points, name,
                            *[x for p in PARAMS for x in (fit.values[p], fit.errors[p])],
                            fit.chi2, fit.chi2_red, fit.aic, fit.bic, *ci,
                            f"{fit.starts_agree}/{fit.starts_total}", "" if fit.unique else T("n 不唯一", "n not unique")])


def write_checks_table(bundle, path: Path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["section", "item", "value", "rule", "verdict", "note"])
        for section, c in all_checks(bundle):
            w.writerow([tr(x) for x in (section, c.item, c.value, c.rule, c.verdict, c.note)])


def write_conditions_table(m, path: Path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        keys = list(m.conditions[0]) if m.conditions else []
        w.writerow(condition_headers() if len(keys) == len(condition_headers()) else keys)
        for row in m.conditions:
            w.writerow([tr(row[k]) for k in keys])


def write_models_table(m, path: Path):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        names = sorted({n for fit in [m.constrained, m.full, *m.comparison.values()] for n in fit.names})
        w.writerow(["model", "stage", "k", "chi2", "chi2_red", "AIC", "dAIC_vs_selected", "abs_Sigma12", *names,
                    *[n + "_err" for n in names]])
        ref = m.full.aic
        for fit in [m.constrained, *m.comparison.values()]:
            w.writerow([fit.model, tr(fit.stage), fit.k, fit.chi2, fit.chi2_red, fit.aic, fit.aic - ref, fit.g,
                        *[fit.values.get(n, "") for n in names], *[fit.error(n) if n in fit.names else "" for n in names]])


def _table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows]
    return "\n".join(out)


def report_markdown(bundle: Bundle) -> str:
    ds, q, m, mg = bundle.dataset, bundle.quartic, bundle.map, bundle.merging
    head = (T("項目", "Item"), T("結果", "Result"), T("通過條件", "Rule"), T("判斷", "Verdict"), T("備註", "Note"))
    not_run = T("未執行。", "Not run.")
    info = bundle.run_info
    lines = [T("# EP 擬合報告", "# EP fit report"), "",
             T(f"- 產生時間：{info.get('time', '')}　版本 {info.get('version', '')}　seed {info.get('seed', '')}",
               f"- Created: {info.get('time', '')}  version {info.get('version', '')}  seed {info.get('seed', '')}"),
             T(f"- 資料：{ds.source} · 通道 {ds.channel} · {ds.frequency_hz.size} 個頻率點 × {ds.n_entries} 條掃描",
               f"- Data: {ds.source} · channel {ds.channel} · {ds.frequency_hz.size} frequency points × {ds.n_entries} sweeps"),
             "", T("## 1. 資料與前處理", "## 1. Data and preprocessing"), ""]
    lines += [f"- {n}" for n in bundle.notes]
    if q:
        if np.isfinite(q.noise.sigma_c):
            noise = T(f"- 噪聲：{q.noise.source}；σ_S = {q.noise.sigma_c:.3g}，遠端 σ_R = {q.noise.sigma_r_far:.3g}。"
                      "權重採 σ_R² = 4σ_S²R + 4σ_S⁴（複數高斯噪聲）。",
                      f"- Noise: {q.noise.source}; σ_S = {q.noise.sigma_c:.3g}, far σ_R = {q.noise.sigma_r_far:.3g}. "
                      "Weights use σ_R² = 4σ_S²R + 4σ_S⁴ (complex Gaussian noise).")
        else:
            noise = T(f"- 噪聲：{q.noise.source}；σ_R = {q.noise.sigma_r_far:.3g}（常數權重）。",
                      f"- Noise: {q.noise.source}; σ_R = {q.noise.sigma_r_far:.3g} (constant weights).")
        lines += [T(f"- 分析的掃描：{q.trace_label}", f"- Sweep analysed: {q.trace_label}"),
                  T(f"- 選擇理由：{q.selection_reason}", f"- Why this sweep: {q.selection_reason}"), noise,
                  T(f"- 動態範圍 D = {q.dynamic_range_db:.1f} dB；底噪佔比 F/B0 = {q.floor_ratio:.3g}",
                    f"- Dynamic range D = {q.dynamic_range_db:.1f} dB; floor share F/B0 = {q.floor_ratio:.3g}"),
                  T(f"- 初步 n = 4 擬合：Γ̂ = {q.prelim.values['Gamma']:.4g} MHz，f̂0 = {q.prelim.values['f0']:.6f} MHz",
                    f"- Preliminary n = 4 fit: Γ̂ = {q.prelim.values['Gamma']:.4g} MHz, f̂0 = {q.prelim.values['f0']:.6f} MHz")]
        lines += [T(f"- 注意：{w}", f"- Note: {w}") for w in q.warnings]
        lines += ["", T("## 2. 分析一：|S|² 四次方擬合（§4）", "## 2. Analysis one: quartic fit of |S|² (§4)"), "",
                  T(f"**總判斷：{q.overall}**", f"**Overall: {q.overall}**"), "",
                  _table([(c.item, c.value, c.rule, c.verdict, c.note) for c in q.checks], head), "",
                  T("各窗口（全部列出，不挑選）：", "Every window (all listed, none picked):"), ""]
        rows = []
        for w in q.windows:
            if not w.fits:
                rows.append((f"{w.k:g}", f"{w.half_width:.3g}", int(w.mask.sum()), "—", "—", "—", w.issue))
                continue
            fr = w.fits["free"]
            rows.append((f"{w.k:g}", f"{w.half_width:.3g}", fr.n_points, f"{fr.values['n']:.3f}",
                         _ci_text(w.profile.ci, w.profile.open_low, w.profile.open_high),
                         f"{w.fits['n2'].aic - w.fits['n4'].aic:.1f}", f"{w.fits['n4'].chi2_red:.3g}"))
        lines += [_table(rows, ["k", T("±窗口 (MHz)", "±window (MHz)"), T("點數", "Points"), "n̂",
                                T("n 95%（profile）", "n 95% (profile)"), "ΔAIC(2−4)", "χ²_red(n=4)"]), ""]
        if q.complex_fits:
            lines += [T(f"複數檢定：AIC(m=1) = {q.complex_fits[1].aic:.1f}，AIC(m=2) = {q.complex_fits[2].aic:.1f}。",
                        f"Complex test: AIC(m=1) = {q.complex_fits[1].aic:.1f}, AIC(m=2) = {q.complex_fits[2].aic:.1f}."), ""]
    else:
        lines += ["", T("## 2. 分析一（§4）", "## 2. Analysis one (§4)"), "", not_run, ""]
    lines += [T("## 3. 分析二：整張二維圖擬合（§5）", "## 3. Analysis two: fit of the whole 2D map (§5)"), ""]
    if m:
        from .fit_map import geometry_reading

        kind = geometry_reading(m)                     # 2026-12-13: says "not decided" when it is not
        params = T("，", ", ").join(f"{k} = {m.full.values[k]:.4g} ± {m.full.error(k):.2g}" for k in ("f1", "g1", "g2", "k1", "k2"))
        lines += [T(f"**總判斷：{m.overall}**（選定配置：{kind}）", f"**Overall: {m.overall}** (geometry chosen: {kind})"), "",
                  T(f"- 換算：{m.calibration.source}，c = {m.calibration.c:.5g}，f_off = {m.calibration.f_off:.6g}",
                    f"- Conversion: {m.calibration.source}, c = {m.calibration.c:.5g}, f_off = {m.calibration.f_off:.6g}"),
                  T(f"- 第一階段（{m.constrained.stage}）：χ²_red = {m.constrained.chi2_red:.3g}，|Σ12| = {m.constrained.g:.4g} MHz",
                    f"- Stage one ({m.constrained.stage}): χ²_red = {m.constrained.chi2_red:.3g}, |Σ12| = {m.constrained.g:.4g} MHz"),
                  T(f"- 第二階段（全部放開）：χ²_red = {m.full.chi2_red:.3g}，|Σ12| = {m.full.g:.4g} MHz",
                    f"- Stage two (all free): χ²_red = {m.full.chi2_red:.3g}, |Σ12| = {m.full.g:.4g} MHz"),
                  T("- 參數（MHz）：", "- Parameters (MHz): ") + params,
                  T(f"- EP 位置：Δ* = {m.delta_ep:.4g} MHz（對應電流 {m.current_ep:.6g}）；最接近的量測掃描是第 {m.ep_entry + 1} 條，"
                    f"Δ21 = {m.delta_trace:.4g} MHz",
                    f"- EP position: Δ* = {m.delta_ep:.4g} MHz (current {m.current_ep:.6g}); the closest measured sweep is "
                    f"trace {m.ep_entry + 1}, Δ21 = {m.delta_trace:.4g} MHz")]
        if m.single is not None:
            lines.append(T(f"- 單顆 YIG 1（第 {m.single.entry + 1} 條）：f1 = {m.single.f1:.6f}，γ1 = {m.single.g1:.4g}，κ1 = {m.single.k1:.4g} MHz",
                           f"- YIG 1 alone (trace {m.single.entry + 1}): f1 = {m.single.f1:.6f}, γ1 = {m.single.g1:.4g}, "
                           f"κ1 = {m.single.k1:.4g} MHz"))
        lines += [T(f"- 注意：{w}", f"- Note: {w}") for w in m.warnings]
        lines += ["", _table([(MODEL_NAMES[k], f.k, f"{f.chi2_red:.4g}", f"{f.aic - m.full.aic:.1f}")
                              for k, f in m.comparison.items()],
                             [T("模型", "Model"), T("參數數", "Parameters"), "χ²_red",
                              T(f"ΔAIC（相對 {m.geometry}）", f"ΔAIC (vs {m.geometry})")]), "",
                  _table([(c.item, c.value, c.rule, c.verdict, c.note) for c in m.checks], head), "",
                  T("EP 條件（依論文）：", "EP conditions (as in the papers):"), "",
                  _table([(c["條件"], f"{c['值 (MHz)']:.4g}", f"{c['σ Jacobian']:.3g}", f"{c['σ bootstrap']:.3g}",
                           f"{c['|值|/σ']:.3g}", f"{c['相對偏差（/κ）']:.3g}", c["判斷"]) for c in m.conditions],
                         condition_headers()), ""]
    else:
        lines += [bundle.errors.get("map", not_run), ""]
    lines += [T("## 4. 分析三：W 形合併（§6）", "## 4. Analysis three: W-shape merging (§6)"), ""]
    if mg:
        lines += [f"- {mg.check.item}{T('：', ': ')}{mg.check.value} → **{mg.check.verdict}**" if mg.check
                  else T("- 間距擬合未進行。", "- The spacing fit did not run.")]
        lines += [T(f"- 注意：{w}", f"- Note: {w}") for w in mg.warnings]
    else:
        lines += [bundle.errors.get("merging", not_run)]
    lines += ["", T("## 5. 白話結論", "## 5. Plain-language conclusion"), ""]
    if q:
        lines.append(q.conclusion)
    if m:
        lines += ["", m.conclusion]
    lines += ["", T("## 6. 限制與下一步", "## 6. Limitations and next steps"), ""]
    lines += _next_steps(bundle)
    from ..faq import ep_faq
    from .pdf_report import config_of

    lines += ["", T("## 7. 常見問題", "## 7. Frequently asked questions"), ""]
    from ..faq import scaling_faq

    questions = ep_faq(config_of(bundle)) + (scaling_faq() if bundle.scaling_report is not None else [])
    for question, answer in questions:
        lines += [f"**{question}**", "", answer, ""]
    scaling = bundle.scaling_report
    if scaling is not None:
        details = format_scaling_report(scaling.trace, scaling.result, f"{scaling.source} · {scaling.input_source}",
                                        scaling.formulas, scaling.phase_aligned)
        lines += ["", T("## 單條精調（EP Scaling）", "## Single-trace refinement (EP Scaling)"), "", "```text", details, "```"]
    return tr("\n".join(lines) + "\n")


def condition_headers() -> list[str]:
    """Column names of the EP condition table (the rows keep their Chinese keys inside the program)."""
    return [T("條件", "Condition"), T("值 (MHz)", "Value (MHz)"), "σ Jacobian", "σ bootstrap", T("|值|/σ", "|value|/σ"),
            T("相對偏差 /κ", "Relative deviation /κ"), T("判斷", "Verdict")]


def _next_steps(bundle) -> list[str]:
    tips = []
    q = bundle.quartic
    cfg = bundle.run_info.get("config", {})
    if q is not None:
        if q.dynamic_range_db < cfg.get("dynamic_range_db", 35):
            tips.append(T("- 動態範圍不足：降低 IF bandwidth、增加平均次數、降低探測功率以避免非線性，並確認參考線歸一化正確。",
                          "- Not enough dynamic range: lower the IF bandwidth, average more, lower the probe power to "
                          "avoid nonlinearity, and check the reference normalisation."))
        if q.floor_ratio >= cfg.get("floor_ratio_max", 1e-3):
            tips.append(T("- 底噪 F 偏高：檢查殘餘反射、環行器隔離度與參考線；F 會壓平 δ⁴ 區域。",
                          "- High floor F: check residual reflections, circulator isolation and the reference; F flattens "
                          "the δ⁴ region."))
        residual_items = (T("殘差結構（n = 4 固定）", "Residual structure (n = 4 fixed)"),)
        window_items = (T("窗口穩健性", "Window robustness"),)
        if any(c.verdict == "WARN" and c.item in residual_items for c in q.checks):
            tips.append(T("- 殘差有結構：基線（b1）或參考線歸一化可能不足，或線型偏離理想 EP。",
                          "- Structured residuals: the baseline (b1) or the reference normalisation may fall short, or "
                          "the line shape departs from the ideal EP."))
        if any(c.verdict == "WARN" and c.item in window_items for c in q.checks):
            tips.append(T("- 窗口依賴：結論隨擬合範圍改變，請以最保守的窗口為準。",
                          "- Window dependence: the conclusion changes with the fit range; go by the most cautious window."))
    if bundle.normalisation == "wings":
        tips.append(T("- 本次沒有參考線：建議量一條兩顆 YIG 都失諧的參考掃描。",
                      "- No reference this time: measure a reference sweep with both YIGs detuned."))
    tips.append(T("- 擬合模型假設單埠反射、線性響應與固定掃描方向；遲滯或溫漂會讓 Δ21 換算偏移。",
                  "- The model assumes one-port reflection, linear response and one sweep direction; hysteresis or "
                  "thermal drift shift the Δ21 conversion."))
    return tips


def export(bundle: Bundle, out_dir, figs: dict[str, Figure] | None = None, prefix: str = "") -> Path:
    """Write the report folder; with ``prefix`` every file name starts with it (v1.1.0)."""
    from .pdf_report import write_pdf

    out = Path(out_dir)
    figs = figs if figs is not None else figures(bundle)
    scaling = bundle.scaling_report
    if scaling is not None:
        figs = {**figs, **report_figures(scaling)}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".ep-export-", dir=out.parent) as directory:
        staging = Path(directory)
        payload = staging / "results"
        image_dir, pdf_dir, csv_dir = (payload / name for name in (image_dir_name(), PDF_DIR, CSV_DIR))
        for folder in (image_dir, pdf_dir, csv_dir):
            folder.mkdir(parents=True)
        with white_figures(figs.values()):            # v1.1.0: reports are on white, whatever the screen theme
            for name, fig in figs.items():
                fig.savefig(image_dir / f"{name}.png", dpi=160, facecolor="white")
                fig.savefig(pdf_dir / f"{name}.pdf", dpi=160, facecolor="white")
        tables = _write_tables(bundle, csv_dir)
        if bundle.map is not None:                    # v1.1.0: Animation Demo › C can load this
            try:
                from app.animation.ep import model_from_bundle

                (csv_dir / "animation_ep_model.json").write_text(
                    json.dumps(model_from_bundle(bundle).to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            except (ValueError, KeyError, AttributeError):
                pass
        report = staging / "report.md"
        report.write_text(report_markdown(bundle), encoding="utf-8")
        run_info = staging / "run_info.json"
        info = dict(bundle.run_info, errors=bundle.errors,
                    overall={"quartic": bundle.quartic.overall if bundle.quartic else None,
                             "map": bundle.map.overall if bundle.map else None})
        run_info.write_text(json.dumps(info, ensure_ascii=False, indent=2, default=_json), encoding="utf-8")
        metadata_files = [report, run_info]
        if scaling is not None:
            table = csv_dir / "table_ep_scaling.csv"
            write_scaling_csv(table, scaling.trace, scaling.result, f"{scaling.source} · {scaling.input_source}",
                              scaling.formulas, scaling.phase_aligned)
            metadata_files.append(table)
        write_pdf(bundle, payload / pdf_name(), figs, tables, _next_steps(bundle),
                  image_dir=image_dir, metadata_files=metadata_files)
        report_file = add_prefix(payload, prefix)
        return _publish_export(payload, out, report_file)


@contextmanager
def white_figures(figures):
    """Draw the figures on plain white while a report is written, then give them their screen colours back.

    Figures shown in the fitting window follow Settings › Scientific plot appearance (they can be dark); a report
    is always white (user rule, 2026-12-04).
    """
    figures = [figure for figure in figures if figure is not None]
    try:
        from types import SimpleNamespace

        import app.theme as theme
    except Exception:  # noqa: BLE001 - no Qt theme (command line): figures are white already
        yield
        return
    for figure in figures:
        theme._theme_matplotlib_figure(SimpleNamespace(figure=figure), theme.WHITE_PLOT)
    try:
        yield
    finally:
        manager = getattr(theme, "_DEFAULT_MANAGER", None)
        if manager is not None:
            for figure in figures:
                theme._theme_matplotlib_figure(SimpleNamespace(figure=figure), manager.plot_colors)
                canvas = getattr(figure, "canvas", None)
                if canvas is not None and hasattr(canvas, "draw_idle"):
                    canvas.draw_idle()


def prefixed(name: str, prefix: str) -> str:
    prefix = clean_prefix(prefix)
    return f"{prefix}_{name}" if prefix else name


def clean_prefix(prefix) -> str:
    """A name usable at the start of file names (characters a file system refuses become _)."""
    text = str(prefix or "").strip()
    for char in '<>:"/\\|?*':
        text = text.replace(char, "_")
    return text.strip(" .")


def add_prefix(payload: Path, prefix: str) -> str:
    """Rename every file of the export to start with the common name; returns the report's name."""
    report = pdf_name()
    if not clean_prefix(prefix):
        return report
    for path in sorted(payload.rglob("*"), reverse=True):
        if path.is_file():
            path.rename(path.with_name(prefixed(path.name, prefix)))
    return prefixed(report, prefix)


def _write_tables(bundle: Bundle, csv_dir: Path) -> list[Path]:
    checks = csv_dir / "table_checks.csv"
    write_checks_table(bundle, checks)
    tables = [checks]
    if bundle.quartic:
        quartic = csv_dir / "table_quartic.csv"
        write_quartic_table(bundle.quartic, quartic)
        tables.append(quartic)
    if bundle.map:
        conditions = csv_dir / "table_conditions.csv"
        models = csv_dir / "table_models.csv"
        write_conditions_table(bundle.map, conditions)
        write_models_table(bundle.map, models)
        tables.extend((conditions, models))
    return tables


def _publish_export(payload: Path, out: Path, report: str | None = None) -> Path:
    """Publish prepared files without replacing a previous export or its attachments."""
    names = (image_dir_name(), PDF_DIR, CSV_DIR, report or pdf_name())
    reserved = (*names, *PDF_NAMES.values(), *IMAGE_DIRS.values(), "table_quartic.csv", "table_checks.csv",
                "report.md", "run_info.json")
    if any((out / name).exists() or (out / name).is_symlink() for name in reserved):
        base = out.absolute()
        for index in count(2):
            out = base.with_name(f"{base.name}_{index}")
            try:
                out.mkdir(exist_ok=False)
            except FileExistsError:
                continue
            else:
                break
    else:
        out.mkdir(exist_ok=True)
    published = []
    try:
        for name in names:
            destination = out / name
            if destination.exists() or destination.is_symlink():
                raise FileExistsError(T(f"匯出路徑已存在：{destination}", f"The export path already exists: {destination}"))
            (payload / name).rename(destination)
            published.append(name)
    except OSError:
        for name in reversed(published):
            (out / name).rename(payload / name)
        raise
    return out


def export_trace_run(run: TraceRun, target: Path, prefix: str = "") -> Path:
    """Write one complete report per successful trace and an index for the batch."""
    with TemporaryDirectory(prefix=".ep-traces-", dir=target.parent) as directory:
        payload = Path(directory) / "results"
        payload.mkdir()
        index_dir = payload / CSV_DIR
        index_dir.mkdir()
        rows = [(entry + 1, "", T("未完成", "not finished"), "", error) for entry, error in run.failures.items()]
        for bundle in run.results:
            folder = f"Trace_{bundle.entry + 1:04d}"
            export(bundle, payload / folder, prefix=prefix)
            rows.append((bundle.entry + 1, bundle.quartic.trace_label, bundle.quartic.overall,
                         f"../{folder}/{prefixed(pdf_name(), prefix)}", ""))
        with (index_dir / prefixed("table_traces.csv", prefix)).open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(("trace_1based", "trace", "quartic_verdict", "report_pdf", "error"))
            writer.writerows(sorted(rows))
        payload.rename(target)
    return target


def _json(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)
