"""Physical models for the Topic Analyses: coupled giant spin ensembles (giant atoms) and Bloch dispersion.

Coupled giant spin ensembles (bosonic modes, Markov approximation, phases at the probe frequency)
-----------------------------------------------------------------------------------------------------
Mode j has coupling points n at delays τ_jn (ns, along the waveguide) with radiative rates γ_jn (MHz, full width).
All waveguide-mediated terms come from one complex matrix (φ = 2πf·|τ_jn − τ_km|)

    G_jk(f) = Σ_n Σ_m √(γ_jn γ_km) · e^{iφ}

which reproduces Kockum, Johansson & Nori, PRL 120, 140404 (2018), Eq. (2):

    Lamb shift  δ_j     = Σ_{n<m} √(γ_jn γ_jm) sin φ          individual width  Γ_j       = Σ_{n,m} √(γ_jn γ_jm) cos φ
    exchange    g_jk    = Σ_{n,m} (√(γ_jn γ_km)/2) sin φ      collective decay  Γ_coll,jk = Σ_{n,m} √(γ_jn γ_km) cos φ

and, for two nested ensembles with two points each, Wang et al., Nat. Commun. 13, 7580 (2022), Eqs. (6)–(7)
(J ∝ sin φ₁ + sin(φ₁ + φ₂), Γ ∝ cos φ₁ + cos(φ₁ + φ₂)). Transmission (input–output, symmetric bidirectional
waveguide, our notch convention):

    S21(f) = a·e^{−2πi(f − f_c)τ_bg} · [1 − Wᴸᵀ (i(f − F) + ½(G + diag κ_int))⁻¹ Wᴿ],
    Wᴿ_k = Σ_m √(γ_km/2) e^{−2πifτ_km},   Wᴸ_j = Σ_n √(γ_jn/2) e^{+2πifτ_jn}

For one mode this is exactly the notch model with κ_ext = Γ_j (cross-checked in the tests). Topology of two modes
(Kockum's definitions): *separate* — all points of one on one side; *nested* — all points of one between two
neighbouring points of the other; *braided* — otherwise. Only braided pairs can have g ≠ 0 while Γ_j = 0
(decoherence-free interaction).

Bloch dispersion (periodic two-port, Pozar ch. 8; e.g. arXiv:2107.09672)
-----------------------------------------------------------------------
Unit cell ABCD matrix M (reciprocal, det M = 1): cos(k·a) = (A + D)/2; |(A + D)/2| > 1 → stop band, attenuation per
cell = arccosh|(A + D)/2|. N cells: M^N, S21 = 2 / (A + B/Z₀ + C·Z₀ + D). From measured S11 and S21 of the whole
N-cell structure (symmetric if S22 is missing) the total ABCD gives cos(N·k·a) = (A + D)/2; the cell wavenumber is
picked on the branch closest to −arg(S21)/N (continuity in frequency).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event

import numpy as np

from .core import Cancelled, _check

Z0 = 50.0


# ---------------------------------------------------------------------------------------------------------------
# coupled giant spin ensembles
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class GiantMode:
    points_ns: list[float]           # coupling-point delays along the waveguide (ns)
    gammas_mhz: list[float]          # radiative rate of each point (MHz, full width)
    f0_hz: float                     # bare frequency at sweep value 0 (Hz)
    slope_hz: float                  # bare frequency change per sweep unit (Hz / unit)
    kint_mhz: float                  # intrinsic (non-radiative) full width


def _point_arrays(modes: list[GiantMode]):
    taus = [np.asarray(m.points_ns, float) for m in modes]
    amps = [np.sqrt(np.clip(np.asarray(m.gammas_mhz, float), 0, None)) for m in modes]
    return taus, amps


def coupling_matrix(f_hz, modes: list[GiantMode]) -> np.ndarray:
    """G_jk(f) = Σ_n Σ_m √(γ_jn γ_km) e^{iφ}, φ = 2πf|τ_jn − τ_km| (MHz). Scalar f → (k, k); array f → (F, k, k)."""
    x = np.atleast_1d(np.asarray(f_hz, float)) / 1e9
    taus, amps = _point_arrays(modes)
    k = len(modes)
    G = np.zeros((x.size, k, k), dtype=complex)
    for j in range(k):
        for l in range(j, k):
            d = np.abs(taus[j][:, None] - taus[l][None, :])                 # (n, m)
            w = amps[j][:, None] * amps[l][None, :]
            G[:, j, l] = np.einsum("nm,fnm->f", w, np.exp(2j * np.pi * x[:, None, None] * d[None]))
            G[:, l, j] = G[:, j, l]
    return G[0] if np.ndim(f_hz) == 0 else G


def rates(f_hz: float, modes: list[GiantMode]) -> dict:
    """Kockum's coefficients at frequency f: Lamb shifts, widths, exchange g and collective decay (MHz)."""
    G = coupling_matrix(float(f_hz), modes)
    k = len(modes)
    lamb = [float(np.imag(G[j, j]) / 2) for j in range(k)]    # Σ_{n<m} √γγ sin φ (pairs counted twice in G)
    gamma = [float(np.real(G[j, j])) for j in range(k)]
    g = {(j, l): float(np.imag(G[j, l]) / 2) for j in range(k) for l in range(j + 1, k)}
    coll = {(j, l): float(np.real(G[j, l])) for j in range(k) for l in range(j + 1, k)}
    return dict(lamb=lamb, gamma=gamma, g=g, coll=coll)


def coupled_s21(f_hz: np.ndarray, sweep, modes: list[GiantMode], a: complex = 1.0, tau_bg_ns: float = 0.0,
                fc_hz: float = 0.0, conj: bool = False) -> np.ndarray:
    """Transmission of coupled giant modes. ``sweep`` is a scalar or an array the same length as ``f_hz``."""
    f_hz = np.asarray(f_hz, float)
    k = len(modes)
    if k == 0:
        out = np.ones(f_hz.size, dtype=complex)
    else:
        sw = np.broadcast_to(np.asarray(sweep, float), f_hz.shape)
        x = f_hz / 1e9
        taus, amps = _point_arrays(modes)
        G = coupling_matrix(f_hz, modes)                                     # (F, k, k)
        bare = np.stack([m.f0_hz + m.slope_hz * sw for m in modes], axis=1)  # (F, k)
        A = 0.5 * G
        idx = np.arange(k)
        A[:, idx, idx] += 1j * (f_hz[:, None] - bare) / 1e6 + 0.5 * np.array([m.kint_mhz for m in modes])[None, :]
        wr = np.stack([(amps[j][None, :] / np.sqrt(2) * np.exp(-2j * np.pi * x[:, None] * taus[j][None, :])).sum(1)
                       for j in range(k)], axis=1)                           # (F, k)
        wl = np.stack([(amps[j][None, :] / np.sqrt(2) * np.exp(2j * np.pi * x[:, None] * taus[j][None, :])).sum(1)
                       for j in range(k)], axis=1)
        if k == 1:
            x_sol = wr / A[:, :, 0]
        elif k == 2:                                    # closed form: much faster than a batched solve
            a11, a12, a21, a22 = A[:, 0, 0], A[:, 0, 1], A[:, 1, 0], A[:, 1, 1]
            det = a11 * a22 - a12 * a21
            x_sol = np.stack([(a22 * wr[:, 0] - a12 * wr[:, 1]) / det, (a11 * wr[:, 1] - a21 * wr[:, 0]) / det], axis=1)
        else:
            x_sol = np.linalg.solve(A, wr[..., None])[..., 0]
        out = 1.0 - np.sum(wl * x_sol, axis=1)
    out = a * out * np.exp(-2j * np.pi * (f_hz - fc_hz) * tau_bg_ns * 1e-9)
    return np.conj(out) if conj else out


def topology(points_a: list[float], points_b: list[float]) -> str:
    """Kockum's classification of two giant atoms by their coupling points."""
    a, b = sorted(points_a), sorted(points_b)
    if max(a) < min(b) or max(b) < min(a):
        return "separate"
    for inner, outer in ((a, b), (b, a)):
        for lo, hi in zip(outer[:-1], outer[1:]):
            if all(lo < p < hi for p in inner):
                return "nested"
    return "braided"


TOPOLOGY_ZH = {"separate": "分開", "nested": "巢狀", "braided": "交織"}


@dataclass
class CoupledResult:
    modes: list[GiantMode]
    a: complex
    tau_bg_ns: float
    conj: bool
    r2: float
    rms: float
    topologies: dict                 # (j, l) → "separate" | "nested" | "braided"
    at_crossing: dict                # rates at the crossing frequency
    crossing: dict                   # index, sweep, f_hz
    curves: dict                     # f grid and rates vs frequency for plotting
    verdict: str
    notes: list[str]
    starts: int = 0
    se: dict = field(default_factory=dict)
    alternatives: list = field(default_factory=list)   # other solutions as good as the best (within noise)
    ambiguous: bool = False


def _pack(modes, a, tau_bg):
    p = [a.real, a.imag, tau_bg]
    for m in modes:
        p += [m.f0_hz / 1e9, m.slope_hz / 1e6, m.kint_mhz]
        p += [np.sqrt(max(g, 1e-12)) for g in m.gammas_mhz]
        p += list(m.points_ns)
    return np.asarray(p, float)


def _unpack(p, shape):
    a = complex(p[0], p[1])
    tau_bg = p[2]
    i = 3
    modes = []
    for n in shape:
        f0, slope, kint = p[i] * 1e9, p[i + 1] * 1e6, p[i + 2]
        i += 3
        amps = list(p[i:i + n])
        i += n
        pts = list(p[i:i + n])
        i += n
        modes.append(GiantMode(pts, [float(x * x) for x in amps], float(f0), float(slope), float(kint)))
    return modes, a, float(tau_bg)


def _shifted(base: list[GiantMode], offsets, mirrors) -> list[GiantMode]:
    out = [GiantMode(list(base[0].points_ns), list(base[0].gammas_mhz), base[0].f0_hz, base[0].slope_hz, base[0].kint_mhz)]
    for m, off, mir in zip(base[1:], offsets, mirrors):
        pts = np.asarray(m.points_ns, float) - min(m.points_ns)
        gam = list(m.gammas_mhz)
        if mir:
            pts = pts.max() - pts
        out.append(GiantMode(list(pts + off), gam, m.f0_hz, m.slope_hz, m.kint_mhz))
    return out


def fit_coupled(cal, initial: list[GiantMode], entries: list[int] | None = None, window_hz: float = 30e6,
                max_freq_points: int = 120, scan_freq_points: int = 40, offset_range_ns: tuple[float, float] | None = None,
                offset_step_ns: float | None = None, try_mirror: bool = True, conj: bool | None = None,
                refine_best: int = 4, progress=None, cancel: Event | None = None) -> CoupledResult:
    """Global fit of the coupled model to the complex map (entries × frequencies near the resonances).

    ``initial``: one GiantMode per GSE (e.g. from the single-GSE fits). Where GSE 2, 3, … sit relative to GSE 1 is
    not known from single fits, and the interference depends on it through 2πf·Δτ (one period = 1/f ≈ 0.2 ns at
    5 GHz), so the offsets are scanned on a fine grid (and mirrored) with the complex scale solved linearly; the
    ``refine_best`` best starts are then refined with all parameters free."""
    from scipy.optimize import least_squares

    if not cal.is_complex:
        raise ValueError("耦合模型需要複數資料。")
    sweep, _label = cal.x_axis()
    use = [j for j in (entries if entries is not None else range(cal.n_entries)) if cal.mask[j]]
    if len(use) > 40:
        use = list(np.array(use)[np.linspace(0, len(use) - 1, 40).astype(int)])
    f_list, s_list, z_list = [], [], []
    for j in use:
        bare = [m.f0_hz + m.slope_hz * sweep[j] for m in initial]
        sel = np.zeros(cal.f_hz.size, bool)
        for fb in bare:
            sel |= np.abs(cal.f_hz - fb) <= window_hz
        idx = np.flatnonzero(sel & np.isfinite(cal.values[:, j]))
        if idx.size < 8:
            continue
        if idx.size > max_freq_points:
            idx = idx[np.linspace(0, idx.size - 1, max_freq_points).astype(int)]
        f_list.append(cal.f_hz[idx])
        s_list.append(np.full(idx.size, sweep[j], float))
        z_list.append(cal.values[idx, j])
    if len(f_list) < 3:
        raise ValueError("耦合模型可用的 trace 太少（需要至少 3 條有共振的 trace）。")
    F, SW, Z = np.concatenate(f_list), np.concatenate(s_list), np.concatenate(z_list)
    pick = [np.linspace(0, x.size - 1, min(x.size, scan_freq_points)).astype(int) for x in f_list]
    Fs = np.concatenate([x[i] for x, i in zip(f_list, pick)])
    SWs = np.concatenate([x[i] for x, i in zip(s_list, pick)])
    Zs = np.concatenate([x[i] for x, i in zip(z_list, pick)])
    fc = float(np.mean(cal.f_hz))
    shape = [len(m.points_ns) for m in initial]
    k = len(initial)

    def residual(p, conj_flag, data=None):
        ff, ss, zz = data if data is not None else (F, SW, Z)
        modes, a, tb = _unpack(p, shape)
        d = coupled_s21(ff, ss, modes, a, tb, fc, conj_flag) - zz
        return np.r_[d.real, d.imag]

    def scan_cost(modes, conj_flag):
        m = coupled_s21(Fs, SWs, modes, 1.0, 0.0, fc, conj_flag)
        a = np.vdot(m, Zs) / max(np.vdot(m, m).real, 1e-30)
        r = Zs - a * m
        return float(np.vdot(r, r).real), complex(a)

    convs = [conj] if conj is not None else [False, True]
    base = [GiantMode(list(m.points_ns), list(m.gammas_mhz), m.f0_hz, m.slope_hz, m.kint_mhz) for m in initial]
    candidates = []                                     # (cost, modes, a, conj)
    if k == 1:
        for c in convs:
            cost, a = scan_cost(base, c)
            candidates.append((cost, base, a, c))
    else:
        spans = [max(m.points_ns) - min(m.points_ns) for m in base]
        if offset_range_ns is None:
            reach = 2 * sum(spans) + 1.0
            offset_range_ns = (-reach, reach)
        if offset_step_ns is None:
            offset_step_ns = 1 / (cal.f_hz.max() / 1e9) / 6     # 1/6 of a period at the highest frequency
        grid = np.arange(offset_range_ns[0], offset_range_ns[1] + offset_step_ns / 2, offset_step_ns)
        # several GSEs: scan each further GSE in turn against the ones already placed (coordinate scan)
        placed = [0.0] * (k - 1)
        mirrors = [False] * (k - 1)
        total = len(convs) * (k - 1) * grid.size * (2 if try_mirror else 1)
        count = 0
        per_conv = {}
        for c in convs:
            pl, mi = list(placed), list(mirrors)
            scores = []
            for g in range(k - 1):
                scores = []
                for mir in ((False, True) if try_mirror else (False,)):
                    for off in grid:
                        _check(cancel)
                        count += 1
                        if progress and count % 50 == 0:
                            progress(count, total)
                        trial_off, trial_mir = list(pl), list(mi)
                        trial_off[g], trial_mir[g] = float(off), mir
                        sub = _shifted(base, trial_off[:g + 1], trial_mir[:g + 1])
                        cost, a = scan_cost(sub, c)
                        scores.append((cost, float(off), mir, a))
                scores.sort(key=lambda s: s[0])
                pl[g], mi[g] = scores[0][1], scores[0][2]
            # keep distinct local minima of the last scanned GSE, plus the best start of every topology class,
            # so that each arrangement (separate / nested / braided) gets its own refined fit
            chosen, by_class = [], {}
            for cost, off, mir, a in scores:
                offs, mirs = list(pl), list(mi)
                offs[-1], mirs[-1] = off, mir
                sub = _shifted(base, offs, mirs)
                key = tuple(topology(sub[x].points_ns, sub[y].points_ns) for x in range(k) for y in range(x + 1, k))
                if key not in by_class:
                    by_class[key] = (cost, sub, a, c)
                if len(chosen) < refine_best and all(abs(off - o) > offset_step_ns * 1.5 or mir != mm
                                                     for _c, o, mm, _s in chosen):
                    chosen.append((cost, off, mir, sub))
            for cost, _off, _mir, sub in chosen:
                candidates.append((cost, sub, scores[0][3], c))
            for item in by_class.values():
                if not any(item[1] is cnd[1] for cnd in candidates):
                    candidates.append(item + ("class",))
    class_starts = [cnd[:4] for cnd in candidates if len(cnd) > 4]
    candidates = sorted([cnd[:4] for cnd in candidates if len(cnd) == 4], key=lambda c: c[0])
    candidates = candidates[:max(refine_best, 1) * len(convs)] + class_starts
    # stage 1: refine every start on the reduced data; stage 2: the ones within the noise on all data
    stage1 = []
    total = len(candidates)
    for idx_c, (cost, modes, a, c) in enumerate(candidates):
        _check(cancel)
        if progress:
            progress(idx_c, total + 3)
        try:
            r1 = least_squares(residual, _pack(modes, a, 0.0), args=(c, (Fs, SWs, Zs)), max_nfev=60, x_scale="jac")
        except Exception:                               # noqa: BLE001 - one start failing is fine
            continue
        stage1.append((r1, c))
    if not stage1:
        raise ValueError("耦合模型擬合失敗。")
    stage1.sort(key=lambda rc: rc[0].cost)
    s2_1 = 2 * stage1[0][0].cost / max(1, stage1[0][0].fun.size - stage1[0][0].x.size)
    keep = [rc for rc in stage1 if (rc[0].cost - stage1[0][0].cost) * 2 / max(s2_1, 1e-30) < 25][:3]
    refined = []
    for i2, (r1, c) in enumerate(keep):
        _check(cancel)
        if progress:
            progress(total + i2, total + 3)
        try:
            refined.append((least_squares(residual, r1.x, args=(c,), max_nfev=150, x_scale="jac"), c))
        except Exception:                               # noqa: BLE001
            continue
    if not refined:
        raise ValueError("耦合模型擬合失敗。")
    refined.sort(key=lambda rc: rc[0].cost)
    res, conj_used = refined[0]
    # other solutions that fit as well within the noise: Δχ² < 9 with σ² estimated from the best fit
    sigma2 = 2 * res.cost / max(1, res.fun.size - res.x.size)
    alternatives = []
    for r_alt, c_alt in refined:
        if (r_alt.cost - res.cost) * 2 / max(sigma2, 1e-30) < 9:
            m_alt, _a, _t = _unpack(r_alt.x, shape)
            fx_alt = m_alt[0].f0_hz
            if k >= 2 and abs(m_alt[0].slope_hz - m_alt[1].slope_hz) > 0:
                xs_alt = (m_alt[1].f0_hz - m_alt[0].f0_hz) / (m_alt[0].slope_hz - m_alt[1].slope_hz)
                fx_alt = m_alt[0].f0_hz + m_alt[0].slope_hz * xs_alt
            ra = rates(fx_alt, m_alt)
            alternatives.append(dict(topology={(j, l): topology(m_alt[j].points_ns, m_alt[l].points_ns)
                                               for j in range(k) for l in range(j + 1, k)},
                                     g=ra["g"], coll=ra["coll"], gamma=ra["gamma"], cost=float(r_alt.cost),
                                     points=[list(m.points_ns) for m in m_alt]))
    modes, a, tau_bg = _unpack(res.x, shape)
    t0 = min(min(m.points_ns) for m in modes)           # report delays from the earliest point of all modes
    for m in modes:
        m.points_ns = [float(t - t0) for t in m.points_ns]
    resid = res.fun
    ss_tot = float(np.sum(np.abs(Z - Z.mean()) ** 2))
    r2 = 1 - float(resid @ resid) / ss_tot if ss_tot > 0 else float("nan")
    rms = float(np.sqrt(np.mean(resid ** 2)))
    try:
        dof = max(1, resid.size - res.x.size)
        se_all = np.sqrt(np.clip(np.diag(np.linalg.pinv(res.jac.T @ res.jac) * float(resid @ resid) / dof), 0, None))
    except Exception:                                   # noqa: BLE001
        se_all = np.full(res.x.size, np.nan)
    se_modes, _a, _t = _unpack(np.abs(se_all), shape)
    se = {f"GSE {i + 1}": dict(points_ns=list(s.points_ns), f0_hz=s.f0_hz, slope_hz=s.slope_hz, kint_mhz=s.kint_mhz)
          for i, s in enumerate(se_modes)}
    topo = {(j, l): topology(modes[j].points_ns, modes[l].points_ns) for j in range(k) for l in range(j + 1, k)}
    crossing, at_cross = {}, {}
    if k >= 2 and abs(modes[0].slope_hz - modes[1].slope_hz) > 0:
        xs = (modes[1].f0_hz - modes[0].f0_hz) / (modes[0].slope_hz - modes[1].slope_hz)
        fx = modes[0].f0_hz + modes[0].slope_hz * xs
        crossing = dict(sweep=float(xs), f_hz=float(fx))
        at_cross = rates(fx, modes)
    fgrid = np.linspace(cal.f_hz.min(), cal.f_hz.max(), 400)
    curves = dict(f_hz=fgrid, rates=[rates(f, modes) for f in fgrid])
    notes = ["模型：Kockum 等 PRL 120, 140404 (2018) 的巨原子耦合係數；兩點巢狀情形與 Wang 等 Nat. Commun. 13, 7580 (2022) 一致。",
             "延遲從最早的耦合點起算；整體鏡像（左右對調）與差一個 1/f 週期的位置給出幾乎相同的 S21，不能單靠窄頻資料區分。",
             f"擬合 {len(f_list)} 條 trace、{Z.size} 個頻點；R² = {r2:.4f}；精修 {len(refined)} 個起點，"
             f"其中 {len(alternatives)} 個在雜訊內同樣吻合。",
             "S21 不變於把某一個 GSE 的振幅整體反號：g 與 Γ_coll 的共同正負號無法由資料決定，兩者的相對正負號可以。",
             "可觀測量是交叉處的 g、Γ_coll、各自 Γ_j（及其隨頻率的變化）；拓撲由耦合點位置推得，"
             "當不同排列給出相同的這些量時，拓撲無法單靠資料決定（需要幾何或更寬頻的資料）。"]
    verdict_parts = []
    ambiguous = False
    for (j, l), t in topo.items():
        seen = sorted({alt["topology"][(j, l)] for alt in alternatives} | {t})
        if len(seen) > 1:
            ambiguous = True
            verdict_parts.append(f"GSE {j + 1}–{l + 1}：拓撲無法區分（{'／'.join(TOPOLOGY_ZH[x] for x in seen)} 都同樣吻合）")
        else:
            verdict_parts.append(f"GSE {j + 1}–{l + 1}：{TOPOLOGY_ZH[t]}")
        if at_cross and (j, l) == (0, 1):
            g = at_cross["g"][(j, l)]
            gc = at_cross["coll"][(j, l)]
            notes.append(f"交叉頻率 {crossing['f_hz'] / 1e9:.6g} GHz：相干耦合 g = {g:.4g} MHz、集體耗散 Γ_coll = {gc:.4g} MHz；"
                         + "、".join(f"Γ_{i + 1} = {v:.4g} MHz" for i, v in enumerate(at_cross["gamma"])))
            small = all(abs(v) < 0.1 * max(abs(g), 1e-12) for v in at_cross["gamma"][:2])
            if small and abs(g) > 0:
                notes.append("交叉處各自的輻射寬度幾乎為零、相干耦合仍在：無退相干交互作用（只有交織拓撲可能）。")
    verdict = "；".join(verdict_parts) if verdict_parts else "單一 GSE（沒有 GSE 之間的耦合）"
    if not r2 >= 0.9:
        verdict = "耦合模型擬合不佳：" + verdict
    return CoupledResult(modes, a, tau_bg, conj_used, r2, rms, topo, at_cross, crossing, curves, verdict, notes,
                         len(candidates), se, alternatives, ambiguous)


def modes_from_gse(gse_result, cal) -> list[GiantMode]:
    """Initial GiantModes from the single-GSE fits and the tracked branches.

    The single fits use κ_rad = |Σ a_k e^{i(2πfτ_k + φ_k)}|²; a giant atom has φ_k = 0, so each delay is moved by the
    nearest amount that absorbs φ_k at the centre frequency (same interference there). γ_k = a_k²."""
    sweep, _ = cal.x_axis()
    out = []
    for br in gse_result.branches:
        fit = br["fit"]
        f, kap, kext = br["f_hz"], br["kappa"], br["kext"]
        ok = np.isfinite(f)
        if ok.sum() >= 2:
            slope, f0 = np.polyfit(sweep[ok], f[ok], 1)
        else:
            slope, f0 = 0.0, float(np.nanmean(f)) if ok.any() else float(np.mean(cal.f_hz))
        fcen = float(np.nanmedian(f[ok])) / 1e9 if ok.any() else float(np.mean(cal.f_hz)) / 1e9
        kint = float(np.nanmedian(kap[ok] - kext[ok])) if ok.any() else 0.3
        if fit.points:
            pts = [pt.tau_ns + (pt.phase / (2 * np.pi * fcen) if fcen > 0 else 0.0) for pt in fit.points]
            gam = [pt.amplitude ** 2 for pt in fit.points]
        else:
            pts, gam = [0.0], [float(np.nanmedian(kext[ok])) if ok.any() else 0.5]
        out.append(GiantMode(pts, gam, float(f0), float(slope), max(kint, 1e-3)))
    return out


# ---------------------------------------------------------------------------------------------------------------
# Bloch dispersion
# ---------------------------------------------------------------------------------------------------------------
def tl_abcd(theta: np.ndarray, z: float) -> np.ndarray:
    """Transmission-line section of electrical length θ (rad, may be complex for loss) and impedance z: (F, 2, 2)."""
    c, s = np.cos(theta), np.sin(theta)
    m = np.empty(np.shape(theta) + (2, 2), dtype=complex)
    m[..., 0, 0], m[..., 0, 1], m[..., 1, 0], m[..., 1, 1] = c, 1j * z * s, 1j * s / z, c
    return m


def shunt_abcd(y: np.ndarray) -> np.ndarray:
    m = np.zeros(np.shape(y) + (2, 2), dtype=complex)
    m[..., 0, 0] = m[..., 1, 1] = 1
    m[..., 1, 0] = y
    return m


CELL_MODELS = {
    "step": "阻抗交替（Bragg）：Z₁ 段 + Z₂ 段",
    "loaded": "週期負載：傳輸線 + 並聯電容",
    "resonator": "週期負載：傳輸線 + 並聯諧振器",
}
CELL_PARAMS = {
    "step": [("z_ratio", "Z₂/Z₁", 2.0), ("tau1_ns", "τ₁ (ns)", 0.25), ("tau2_ns", "τ₂ (ns)", 0.25), ("loss", "損耗 (Np/rad)", 0.002)],
    "loaded": [("tau_ns", "τ (ns)", 0.5), ("c_pf", "C (pF)", 0.5), ("loss", "損耗 (Np/rad)", 0.002)],
    "resonator": [("tau_ns", "τ (ns)", 0.5), ("f_res_ghz", "f_r (GHz)", 5.0), ("g_ms", "峰值導納 (mS)", 20.0),
                  ("width_mhz", "線寬 (MHz)", 50.0), ("loss", "損耗 (Np/rad)", 0.002)],
}


def cell_abcd(f_hz: np.ndarray, model: str, p: dict, z0: float = Z0) -> np.ndarray:
    f_hz = np.asarray(f_hz, float)
    w = 2 * np.pi * f_hz
    loss = p.get("loss", 0.0)
    if model == "step":
        t1 = 2 * np.pi * f_hz * p["tau1_ns"] * 1e-9
        t2 = 2 * np.pi * f_hz * p["tau2_ns"] * 1e-9
        m1 = tl_abcd(t1 * (1 - 1j * loss), z0)
        m2 = tl_abcd(t2 * (1 - 1j * loss), z0 * p["z_ratio"])
        return m1 @ m2
    th = 2 * np.pi * f_hz * p["tau_ns"] * 1e-9 * (1 - 1j * loss)
    half = tl_abcd(th / 2, z0)
    if model == "loaded":
        y = 1j * w * p["c_pf"] * 1e-12
    elif model == "resonator":
        # shunt series RLC near resonance: Y = g / (1 + 2i(f − f_r)/w)  (g = 1/R, w = R/(2πL))
        y = p["g_ms"] * 1e-3 / (1 + 2j * (f_hz - p["f_res_ghz"] * 1e9) / (p["width_mhz"] * 1e6))
    else:
        raise ValueError(f"未知的單胞模型 {model}")
    return half @ shunt_abcd(y) @ half


def bloch(m: np.ndarray) -> np.ndarray:
    """Complex Bloch phase per cell k·a (rad): Re = phase, Im ≥ 0 = attenuation (Np/cell)."""
    q = (m[..., 0, 0] + m[..., 1, 1]) / 2
    ka = np.arccos(q.astype(complex))
    return np.where(np.imag(ka) < 0, np.conj(ka), ka)


def finite_s(m_cell: np.ndarray, n_cells: int, z0: float = Z0) -> tuple[np.ndarray, np.ndarray]:
    """S21 and S11 of n identical cells between z0 ports."""
    mt = np.linalg.matrix_power(m_cell, int(n_cells))
    a, b, c, d = mt[..., 0, 0], mt[..., 0, 1], mt[..., 1, 0], mt[..., 1, 1]
    den = a + b / z0 + c * z0 + d
    return 2 / den, (a + b / z0 - c * z0 - d) / den


def abcd_from_s(s11, s21, s12=None, s22=None, z0: float = Z0) -> np.ndarray:
    """Two-port S → ABCD (Pozar, Table 4.2). Missing S12 / S22: reciprocal and symmetric."""
    s11, s21 = np.asarray(s11, complex), np.asarray(s21, complex)
    s12 = s21 if s12 is None else np.asarray(s12, complex)
    s22 = s11 if s22 is None else np.asarray(s22, complex)
    m = np.empty(s11.shape + (2, 2), dtype=complex)
    den = 2 * s21
    m[..., 0, 0] = ((1 + s11) * (1 - s22) + s12 * s21) / den
    m[..., 0, 1] = z0 * ((1 + s11) * (1 + s22) - s12 * s21) / den
    m[..., 1, 0] = ((1 - s11) * (1 - s22) - s12 * s21) / (z0 * den)
    m[..., 1, 1] = ((1 - s11) * (1 + s22) + s12 * s21) / den
    return m


def measured_bloch(f_hz: np.ndarray, s11: np.ndarray, s21: np.ndarray, n_cells: int, s22=None,
                   min_s21: float = 0.01, s12=None) -> np.ndarray:
    """Cell Bloch phase from the whole structure: cos(N·ka) = (A + D)/2, branch chosen near −arg(S21)/N."""
    total = abcd_from_s(s11, s21, s12, s22)
    nka = bloch(total)                                  # N·ka on the principal branch
    # continuous guide: −unwrapped arg(S21) / N, its 2π offset fixed by the group delay (pass bands: arg ≈ −ω·τ_g)
    phase = -np.unwrap(np.angle(s21))
    f_hz = np.asarray(f_hz, float)
    if f_hz.size > 3:
        good = np.abs(s21) > 0.3 * np.nanmax(np.abs(s21))
        slope = np.gradient(phase, f_hz)
        tau_g = float(np.median(slope[good])) if good.any() else float(np.median(slope))
        turns = np.round((2 * np.pi * f_hz[0] * tau_g - phase[0]) / (2 * np.pi))
        phase = phase + 2 * np.pi * turns
    guide = phase / n_cells
    # branch: the first point nearest the guide; then, as frequency rises, the Bloch phase of a passive structure
    # in the extended zone never decreases, so take the nearest candidate that is not below the previous value
    out = np.empty(nka.shape, dtype=complex)
    prev = None
    step = 0.0
    tol = 1e-6
    reliable = np.abs(np.asarray(s21)) >= min_s21      # below ≈ −40 dB the S data are noise: no phase there
    gap_open = False
    for i, (v, g) in enumerate(zip(nka, guide)):
        if not reliable[i]:
            out[i] = np.nan + 1j * np.nan
            gap_open = prev is not None
            continue
        if gap_open:                                    # inside a gap Re(k·a) sits at a multiple of π
            prev, step, gap_open = np.pi * np.round(prev / np.pi), 0.0, False
        cands = np.array([(sign * v.real + 2 * np.pi * m) / n_cells
                          for m in range(-2 * n_cells - 2, 4 * n_cells + 3) for sign in (1, -1)])
        if prev is None:
            best = cands[np.argmin(np.abs(cands - g))]
        else:
            up = cands[(cands >= prev - tol) & (cands <= prev + np.pi / n_cells)]   # no jumps (noise)
            target = prev + step
            best = up[np.argmin(np.abs(up - target))] if up.size else prev
            step = min(max(best - prev, 0.0), np.pi / n_cells / 4)
        prev = best
        out[i] = best + 1j * abs(v.imag) / n_cells
    # the absolute branch (a multiple of 2π/N) is fixed by k·a → 0 at f → 0: extrapolate the first pass band
    passing = (np.abs(nka.imag) < 0.2) & reliable
    first = np.flatnonzero(passing)
    if first.size >= 4 and f_hz.size == out.size:
        run = first[:np.argmax(np.diff(first) > 1) + 1] if np.any(np.diff(first) > 1) else first
        run = run[:max(4, int(run.size * 0.4))]         # the start of the band: least bent towards the gap edge
        if run.size >= 4:
            c1, c0 = np.polyfit(f_hz[run], out.real[run], 1) if np.all(np.isfinite(out.real[run])) else (0.0, 0.0)
            out = out - 2 * np.pi / n_cells * np.round(c0 / (2 * np.pi / n_cells))
    return out


@dataclass
class BlochResult:
    model: str
    params: dict
    se: dict
    n_cells: int
    f_hz: np.ndarray
    ka: np.ndarray                   # model Bloch phase per cell (complex)
    model_s21_db: np.ndarray
    measured_db: np.ndarray
    measured_ka: np.ndarray | None   # from measured S11 + S21, if available
    gaps: list[dict]                 # model band gaps (|Tr M/2| > 1)
    r2_db: float
    verdict: str
    notes: list[str]


def model_gaps(f_hz, ka, min_width_hz=0.0, min_np=0.05):
    inside = np.imag(ka) > min_np
    gaps = []
    idx = np.flatnonzero(inside)
    if idx.size:
        for run in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1):
            lo, hi = float(f_hz[run[0]]), float(f_hz[run[-1]])
            if hi - lo >= min_width_hz:
                gaps.append(dict(lo_hz=lo, hi_hz=hi, max_np=float(np.max(np.imag(ka[run])))))
    return gaps


def fit_bloch(f_hz, t_db, n_cells: int, model: str = "step", start: dict | None = None,
              s11=None, s21=None, measured_bands: list[dict] | None = None, span: float = 3.0,
              cancel: Event | None = None, s22=None, s12=None, port_names: dict | None = None) -> BlochResult:
    """Fit the finite N-cell transmission |S21| (dB) with a unit-cell model; Bloch phase from the fitted cell."""
    from scipy.optimize import least_squares

    f_hz = np.asarray(f_hz, float)
    t_db = np.asarray(t_db, float)
    ok = np.isfinite(t_db)
    keys = [k for k, _l, _d in CELL_PARAMS[model]]
    p0 = {k: d for k, _l, d in CELL_PARAMS[model]}
    if start:
        p0.update({k: v for k, v in start.items() if k in p0 and v})
    scale = np.array([abs(p0[k]) or 1.0 for k in keys])

    def to_dict(x):
        return dict(zip(keys, x * scale))

    def resid(x):
        p = to_dict(x)
        s21m, _ = finite_s(cell_abcd(f_hz[ok], model, p), n_cells)
        with np.errstate(divide="ignore"):
            mdb = 20 * np.log10(np.abs(s21m) + 1e-12)
        return np.clip(mdb, -80, 10) - np.clip(t_db[ok], -80, 10)

    # bounds: a factor ``span`` around the start (loss 0 … 0.05 Np/rad, f_r inside the data); the dB residual has
    # many local minima (each gap edge), so a global search (differential evolution) comes first, then a polish
    lo = np.empty(len(keys))
    hi = np.empty(len(keys))
    for i, k in enumerate(keys):
        if k == "loss":
            lo[i], hi[i] = 0.0, 0.05 / scale[i]
        elif k == "f_res_ghz":
            lo[i], hi[i] = f_hz.min() / 1e9 / scale[i], f_hz.max() / 1e9 / scale[i]
        else:
            lo[i], hi[i] = 1 / span, span

    def cost(x):
        r = resid(x)
        return float(r @ r)

    from scipy.optimize import differential_evolution

    calls = [0]

    def stop(_xk, convergence=0.0):
        calls[0] += 1
        return bool(cancel is not None and cancel.is_set())

    x0 = np.clip(np.ones(len(keys)), lo, hi)
    x0[[i for i, k in enumerate(keys) if k == "loss"]] = np.clip(1.0, lo[keys.index("loss")], hi[keys.index("loss")]) \
        if "loss" in keys else x0[[0]]
    starts = [x0]
    try:
        de = differential_evolution(cost, list(zip(lo, hi)), x0=x0, seed=0, maxiter=120, popsize=12, tol=1e-6,
                                    polish=False, callback=stop, init="sobol")
        starts.insert(0, de.x)
    except Exception:                                   # noqa: BLE001 - fall back to the start alone
        pass
    _check(cancel)
    best = None
    for xs in starts:
        try:
            res = least_squares(resid, np.clip(xs, lo, hi), bounds=(lo, hi), max_nfev=400, x_scale="jac")
        except Exception:                               # noqa: BLE001
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise ValueError("單胞模型擬合失敗。")
    p = to_dict(best.x)
    try:
        dof = max(1, best.fun.size - best.x.size)
        se_v = np.sqrt(np.clip(np.diag(np.linalg.pinv(best.jac.T @ best.jac) * float(best.fun @ best.fun) / dof), 0, None))
        se = dict(zip(keys, se_v * scale))
    except Exception:                                   # noqa: BLE001
        se = {}
    mcell = cell_abcd(f_hz, model, p)
    ka = bloch(mcell)
    s21m, _ = finite_s(mcell, n_cells)
    with np.errstate(divide="ignore"):
        mdb = 20 * np.log10(np.abs(s21m) + 1e-12)
    ss = float(np.sum((t_db[ok] - t_db[ok].mean()) ** 2))
    r2 = 1 - float(np.sum((mdb[ok] - t_db[ok]) ** 2)) / ss if ss > 0 else float("nan")
    meas_ka = measured_bloch(f_hz, s11, s21, n_cells, s22, s12=s12) if s11 is not None and s21 is not None else None
    gaps = model_gaps(f_hz, ka)
    notes = [f"單胞模型：{CELL_MODELS[model]}；N = {n_cells}；|S21| (dB) 擬合 R² = {r2:.4f}。",
             "Bloch 條件 cos(k·a) = (A + D)/2；|(A + D)/2| > 1 的頻帶為禁帶（Pozar 第 8 章）。"]
    matched = []
    for band in measured_bands or []:
        best_gap = min(gaps, key=lambda g: abs((g["lo_hz"] + g["hi_hz"]) / 2 - (band["lo_hz"] + band["hi_hz"]) / 2),
                       default=None)
        if best_gap is not None:
            tol = 0.1 * (band["hi_hz"] - band["lo_hz"]) + 2 * float(np.median(np.diff(f_hz)))
            matched.append(abs(best_gap["lo_hz"] - band["lo_hz"]) <= tol and abs(best_gap["hi_hz"] - band["hi_hz"]) <= tol
                           or (best_gap["lo_hz"] <= band["lo_hz"] and best_gap["hi_hz"] >= band["hi_hz"]))
    if r2 >= 0.9 and gaps and (not measured_bands or all(matched)):
        verdict = "帶隙支持：單胞模型重現阻帶，Bloch 條件給出禁帶"
    elif gaps:
        verdict = "Bloch 模型有禁帶，但與量測不完全一致"
    else:
        verdict = "Bloch 模型在量測範圍內沒有禁帶"
    if meas_ka is not None:
        nm = {k: (port_names or {}).get(k) or k.upper() for k in ("s11", "s21", "s12", "s22")}
        used = [nm["s11"], nm["s21"]] + ([nm["s12"]] if s12 is not None else []) + ([nm["s22"]] if s22 is not None else [])
        assume = []
        if s12 is None:
            assume.append(f"互易（{nm['s12']} = {nm['s21']}）")
        if s22 is None:
            assume.append(f"對稱（{nm['s22']} = {nm['s11']}；非對稱單胞如 Z₁|Z₂ 會使禁帶衰減偏差）")
        notes.append("另由量測的 " + "、".join(used) + "（整體結構" + ("，假設" + "、".join(assume) if assume else "")
                     + "）直接求出 cos(N·k·a) = (A + D)/2，分支取 k·a 隨頻率不減、f → 0 時 k·a → 0。")
    else:
        notes.append("沒有複數反射通道：只用透射大小擬合單胞模型；有輸入端反射（複數）時可另外直接從量測求 Bloch 相位。")
    return BlochResult(model, p, se, n_cells, f_hz, ka, mdb, t_db, meas_ka, gaps, r2, verdict, notes)
