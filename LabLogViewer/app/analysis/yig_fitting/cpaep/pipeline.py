"""One call that runs §2 → §4 → §6 → §5 and gathers everything the report needs."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from .config import VERSION, CPAEPConfig
from .fit_map import MapResult, analyse_map
from .fit_quartic import QuarticResult, analyse_trace, select_trace
from .merging import MergingResult, analyse_merging
from .preprocess import Calibration, Dataset, estimate_noise, normalise, sweep_segments
from .progress import AnalysisCancelled, as_progress
from ..report_lang import T

if TYPE_CHECKING:
    from ..core.ep_scaling_report import ScalingReport

SECTIONS = ("quartic", "merging", "map")



def _trace_label(ds, entry, offset) -> str:
    sweep = ("" if ds.sweep is None else
             T(f"（{ds.sweep_name} = {ds.sweep[entry]:.6g} {ds.sweep_unit}）", f" ({ds.sweep_name} = {ds.sweep[entry]:.6g} {ds.sweep_unit})"))
    return f"{ds.source} · {ds.channel} · " + T(f"第 {entry + offset + 1} 條", f"trace {entry + offset + 1}") + sweep

def apply_phase_convention(ds: Dataset, entry: int, cfg: CPAEPConfig):
    """The model uses e^{−iωt} (poles in the lower half plane).  Many VNAs report the
    complex conjugate.  |S| is unaffected, but every complex fit fails on the wrong one.
    "auto" fits the analysed trace with the §4 complex model (two zeros, two poles) as S and as conj(S)
    and keeps whichever fits better."""
    from dataclasses import replace

    from .fit_quartic import fit_complex, initial_guess
    from .preprocess import estimate_noise

    if cfg.phase_convention == "conjugate":
        return replace(ds, values=np.conj(ds.values)), T("相位慣例：依設定使用 conj(S)。", "Phase convention: conj(S), as set.")
    if cfg.phase_convention == "model":
        return ds, T("相位慣例：依設定使用 S（e^{−iωt}）。", "Phase convention: S (e^{−iωt}), as set.")
    f = ds.f_mhz
    s = ds.values[:, entry]
    r = np.abs(s) ** 2
    guess = initial_guess(f, r, cfg)
    window = np.abs(f - guess["f0"]) <= 3 * guess["Gamma"]
    if window.sum() < 12:
        window = np.ones_like(f, bool)
    far = np.abs(f - guess["f0"]) > cfg.far_detuning_gamma * guess["Gamma"]
    sigma = estimate_noise(f, s, far, True).sigma_c
    if not (np.isfinite(sigma) and sigma > 0):
        return ds, T("相位慣例：無法估計噪聲，沿用 S。", "Phase convention: the noise cannot be estimated; S is kept.")
    probe = cfg.with_changes(multistart=6)
    rng = np.random.default_rng(cfg.seed + 3)
    chi = {}
    for name, values in (("S", s), ("conj", np.conj(s))):
        # m = 1 (a zero at f0 plus a free second zero) also covers traces away from the EP.
        chi[name] = fit_complex(f[window], values[window], sigma, 1, guess, probe, rng).chi2
    if chi["conj"] < 0.5 * chi["S"]:
        return (replace(ds, values=np.conj(ds.values)),
                T(f"相位慣例：資料是 e^{{+iωt}}（共軛）慣例，已改用 conj(S)。複數擬合 χ²：S = {chi['S']:.3g}，conj(S) = {chi['conj']:.3g}。",
                  f"Phase convention: the data use e^{{+iωt}} (conjugate), so conj(S) is used. Complex fit χ²: "
                  f"S = {chi['S']:.3g}, conj(S) = {chi['conj']:.3g}."))
    return ds, T(f"相位慣例：沿用 S（e^{{−iωt}}）。複數擬合 χ²：S = {chi['S']:.3g}，conj(S) = {chi['conj']:.3g}。",
                 f"Phase convention: S (e^{{−iωt}}) is kept. Complex fit χ²: S = {chi['S']:.3g}, conj(S) = {chi['conj']:.3g}.")


@dataclass
class Bundle:
    dataset: Dataset
    normalisation: str
    entry: int
    quartic: QuarticResult | None = None
    merging: MergingResult | None = None
    map: MapResult | None = None
    notes: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    run_info: dict = field(default_factory=dict)
    scaling_report: ScalingReport | None = None


@dataclass
class TraceRun:
    results: tuple[Bundle, ...]
    failures: dict[int, str]
    elapsed_s: float

    @property
    def is_batch(self):
        return len(self.results) + len(self.failures) > 1


def run_trace_selection(dataset: Dataset, cfg: CPAEPConfig, *, normalisation, reference=None,
                        entries=None, sections=("quartic",), calibration=None, progress=None) -> TraceRun:
    """Fit the selected traces independently, with at most one scan-wide analysis."""
    started = time.time()
    selected = tuple(dict.fromkeys(entries)) if entries is not None else None
    if selected is not None and (not selected or any(not 0 <= entry < dataset.n_entries for entry in selected)):
        raise ValueError(T("選取的 Trace 超出這個通道已量測的範圍。", "The chosen trace is beyond what this channel has measured."))
    if selected is None or len(selected) == 1:
        result = run_analysis(dataset, cfg, normalisation=normalisation, reference=reference,
                              entry=None if selected is None else selected[0], sections=sections,
                              calibration=calibration, progress=progress)
        return TraceRun((result,), {}, result.run_info["elapsed_s"])

    say = as_progress(progress)
    say("§2 前處理：歸一化 …", 0)
    scan_wide = "map" in sections or "merging" in sections
    norm = normalise(dataset if scan_wide else dataset.subset(selected), normalisation, reference, cfg)
    fit_progress = say.sub(0.01, 1.0)
    results = []
    failures = {}
    for index, entry in enumerate(selected):
        part = fit_progress.sub(index / len(selected), (index + 1) / len(selected))
        title = f"Trace {entry + 1}（{index + 1}/{len(selected)}）"
        part(title, 0)

        def step(message, fraction):
            part(f"{title} · {message}" if message else None, fraction)

        first_wide = scan_wide and not results
        prepared = norm.dataset if first_wide else norm.dataset.subset([entry if scan_wide else index])
        try:
            result = _run_prepared(
                prepared, norm.notes, cfg, normalisation, reference, entry if first_wide else 0,
                sections if first_wide else ("quartic",), calibration if first_wide else None,
                as_progress(step), time.time(), entry_offset=0 if first_wide else entry,
            )
        except AnalysisCancelled:
            raise
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError) as error:
            failures[entry] = str(error)
        else:
            results.append(result)
        part(None, 1.0)
    return TraceRun(tuple(results), failures, round(time.time() - started, 2))


def run_analysis(dataset: Dataset, cfg: CPAEPConfig | None = None, *, normalisation="reference",
                 reference: Dataset | None = None, entry: int | None = None,
                 sections=("quartic",), calibration: Calibration | None = None, progress=None) -> Bundle:
    cfg = cfg or CPAEPConfig()
    say = as_progress(progress)
    started = time.time()
    say("§2 前處理：歸一化、延遲、噪聲 …", 0.0)
    norm = normalise(dataset, normalisation, reference, cfg)
    return _run_prepared(norm.dataset, norm.notes, cfg, normalisation, reference, entry, sections,
                         calibration, say, started)


def _run_prepared(ds, preparation_notes, cfg, normalisation, reference, entry, sections,
                  calibration, say, started, *, entry_offset=0):
    q_part = say.sub(0.01, 0.3 if "map" in sections else 0.95)
    notes = list(preparation_notes)
    offset = entry_offset
    segments, warn = sweep_segments(ds.sweep)
    if warn:
        notes.append(warn)
        keep = segments[0]
        if entry is not None and entry not in keep:
            keep = next((s for s in segments if entry in s), np.asarray([entry]))
        segment_start = int(keep[0])
        offset += segment_start
        ds = ds.subset(keep)
        entry = None if entry is None else entry - segment_start
    f = ds.f_mhz
    r_map = ds.power()
    user_entry = entry
    if entry is None:
        if ds.n_entries == 1:
            entry, reason = 0, T("資料只有一條掃描。", "The data have one sweep only.")
        else:
            entry, reason = select_trace(f, r_map, cfg, ds.sweep)
    else:
        reason = T(f"使用者指定第 {entry + offset + 1} 條。", f"Trace {entry + offset + 1}, chosen by the user.")
    label = _trace_label(ds, entry, offset)
    bundle = Bundle(ds, normalisation, entry + offset, notes=notes)

    if ds.is_complex:
        ds, convention_note = apply_phase_convention(ds, entry, cfg)
        notes.append(convention_note)
        bundle.dataset = ds
    s = ds.values[:, entry] if ds.is_complex else None
    if "quartic" in sections or "map" in sections or "merging" in sections:
        bundle.quartic = analyse_trace(f, r_map[:, entry], cfg, s=s, progress=q_part, trace_label=label,
                                       selection_reason=reason)
    q = bundle.quartic
    # Double-zero position and pole scale of the EP trace (free-n fit, reference window).
    gamma = q.reference.fits["free"].values["Gamma"]
    f1 = q.reference.fits["free"].values["f0"]
    if "map" in sections:
        if not ds.is_complex:
            bundle.errors["map"] = T("資料不是複數（只有幅度）：§5 無法進行。", "The data are not complex (magnitude only): §5 cannot run.")
        elif ds.sweep is None or ds.n_entries < 5:
            bundle.errors["map"] = T("需要二維掃描（至少 5 條）。", "Needs a 2D sweep (at least 5 traces).")
        else:
            cal = calibration
            far = np.abs(f - f1) > cfg.far_detuning_gamma * gamma
            noise = estimate_noise(f, ds.values[:, entry], far, True)
            try:
                bundle.map = analyse_map(f, ds.sweep, ds.values, noise, cfg, cal, entry, f1, gamma,
                                         progress=say.sub(0.3, 0.75))
            except AnalysisCancelled:
                raise
            except Exception as error:
                bundle.errors["map"] = str(error)
            m = bundle.map
            if m is not None and user_entry is None and m.ep_entry >= 0 and m.ep_entry != entry \
                    and m.overall != "PASS":
                notes.append(T(f"§5 擬合預測最接近 EP 的是第 {m.ep_entry + offset + 1} 條，但 §5 未通過（{m.overall}），"
                               f"其 EP 位置不夠可靠，§4 仍使用自動挑選的第 {entry + offset + 1} 條。",
                               f"§5 predicts trace {m.ep_entry + offset + 1} as closest to the EP, but §5 did not pass "
                               f"({m.overall}), so that EP position is not reliable; §4 keeps the automatically chosen "
                               f"trace {entry + offset + 1}."))
            if m is not None and user_entry is None and m.ep_entry >= 0 and m.ep_entry != entry \
                    and m.overall == "PASS":
                old = entry
                entry = m.ep_entry
                reason = T(f"由 §5 整體擬合選擇：第 {entry + offset + 1} 條是零點分裂最小、最接近 EP 的量測掃描"
                           f"（Δ21 = {m.delta_trace:.4g} MHz）。自動挑選原本選第 {old + offset + 1} 條。",
                           f"Chosen by the §5 global fit: trace {entry + offset + 1} has the smallest zero splitting, "
                           f"the measured sweep closest to the EP (Δ21 = {m.delta_trace:.4g} MHz). The automatic choice "
                           f"was trace {old + offset + 1}.")
                say("§4 改用最接近 EP 的掃描重做 …", 0.75)
                label = _trace_label(ds, entry, offset)
                s = ds.values[:, entry]
                bundle.quartic = analyse_trace(f, r_map[:, entry], cfg, s=s, progress=say.sub(0.75, 0.96),
                                               trace_label=label, selection_reason=reason)
                bundle.entry = entry + offset
                q = bundle.quartic
    if ("merging" in sections or "map" in sections) and ds.n_entries >= 5 and ds.sweep is not None:
        say("§6 W 形合併與凹陷追蹤 …", 0.97)
        try:
            bundle.merging = analyse_merging(f, ds.sweep, r_map, cfg, f1, gamma,
                                                 calibration or (bundle.map.calibration if bundle.map else None),
                                                 bundle.map.full.values["k1"] if bundle.map else None)
        except AnalysisCancelled:
            raise
        except Exception as error:          # keep the other sections
            bundle.errors["merging"] = str(error)
    elif "merging" in sections or "map" in sections:
        bundle.errors["merging"] = T("需要至少 5 條掃描與掃描軸數值。", "Needs at least 5 sweeps and sweep-axis values.")
    bundle.run_info = {
        "version": VERSION, "seed": cfg.seed, "config": cfg.to_dict(), "source": ds.source,
        "channel": ds.channel, "normalisation": normalisation,
        "reference": None if reference is None else reference.source,
        "entry_1based": bundle.entry + 1, "selection_reason": reason, "sections": list(sections),
        "windows_mhz": {str(w.k): w.half_width for w in q.windows} if q else {},
        "calibration_user": None if calibration is None else vars(calibration),
        "geometry": None if bundle.map is None else bundle.map.geometry,
        "elapsed_s": round(time.time() - started, 2),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    say("完成。", 1.0)
    return bundle
