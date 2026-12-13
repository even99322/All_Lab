"""Topic analyses, first versions: shared calibration, BIC / dark-state candidates, Giant Spin Ensemble, Band Gap.

Pure numpy / scipy, no Qt. Frequencies are in Hz on input; linewidths are reported in MHz (full width κ).

* **Calibration** reuses the EP pre-processing (``cpaep.preprocess.normalise``): S / S_ref, wing baseline, or
  already de-backgrounded data, optional residual delay. A resonance branch is tracked entry by entry from the
  dip of |1 − S| and entries can be excluded (mask).
* **Notch model** for a resonance coupled to a transmission line:
  S(f) = a · [1 − Σ_k κ_ext,k e^{iθ_k} / (κ_k + 2i(f − f_k))], κ_k = total full width, κ_ext,k = radiative part.
* **BIC / dark state**: two modes per entry; a branch whose radiative width κ_ext drops far below its typical
  value is a dark-state / BIC *candidate*. With one complex channel only an upper bound of κ_rad is reported.
* **GSE**: κ_rad(f) = |Σ_k a_k e^{i(2πfτ_k + φ_k)}|² with any number of coupling points (fixed, or chosen by AICc up
  to a limit; 2-point closed form ``fit_gse`` kept); several GSEs = several resonance branches, each fitted on its
  own. Without geometry the result stays a *multi-point interference candidate*.
* **Combined analyses**: any two or more of BIC, GSE and Band Gap on the same calibration, with cross-checks
  (dark state inside a stop band is not a BIC; radiation suppressed inside the gap; dark state at an interference zero).
* **Band Gap**: 20·log10|S21/S_ref| below a threshold for at least a minimum width → stop-band *candidate*;
  with the number of unit cells N the attenuation per cell is −T_dB / N.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event

import numpy as np

C_LIGHT = 299_792_458.0


class Cancelled(Exception):
    pass


def _check(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise Cancelled()


# ---------------------------------------------------------------------------------------------------------------
# entries and calibration
# ---------------------------------------------------------------------------------------------------------------
def parse_positions(text: str) -> list[list[float]]:
    """'0, 3.2, 7; 0, 2.5' → [[0, 3.2, 7], [0, 2.5]] (mm; one group per GSE, separated by ';')."""
    groups = []
    for chunk in str(text or "").replace("；", ";").split(";"):
        values = []
        for part in chunk.replace("，", ",").replace("、", ",").split(","):
            try:
                values.append(float(part))
            except ValueError:
                pass
        groups.append(values)
    return groups if any(groups) else []


def parse_entries(text: str, count: int) -> set[int]:
    """'3, 7-9' (1-based, as shown to the user) → {2, 6, 7, 8}; out-of-range numbers are ignored."""
    out: set[int] = set()
    for part in str(text or "").replace("，", ",").replace("、", ",").split(","):
        part = part.strip()
        if not part:
            continue
        lo, sep, hi = part.partition("-")
        try:
            a = int(lo)
            b = int(hi) if sep else a
        except ValueError:
            continue
        for n in range(min(a, b), max(a, b) + 1):
            if 1 <= n <= count:
                out.add(n - 1)
    return out


@dataclass
class Calibrated:
    f_hz: np.ndarray                 # (N,)
    values: np.ndarray               # (N, M): complex S / S_ref, or real power ratio when not complex
    is_complex: bool
    sweep: np.ndarray | None         # (M,)
    sweep_name: str
    sweep_unit: str
    channel: str
    mode: str
    mask: np.ndarray                 # (M,) True = use this entry
    branch_hz: np.ndarray            # (M,) tracked resonance frequency (NaN = not found / excluded)
    notes: list[str] = field(default_factory=list)

    @property
    def n_entries(self) -> int:
        return int(self.values.shape[1])

    def x_axis(self) -> tuple[np.ndarray, str]:
        if self.sweep is not None and self.sweep.size == self.n_entries:
            return self.sweep, f"{self.sweep_name} ({self.sweep_unit})" if self.sweep_unit else self.sweep_name
        return np.arange(1, self.n_entries + 1, dtype=float), "Trace"

    def transmission_db(self) -> np.ndarray:
        """(N, M) 20·log10|S/S_ref| (power data: 10·log10)."""
        with np.errstate(divide="ignore", invalid="ignore"):
            if self.is_complex:
                return 20 * np.log10(np.abs(self.values))
            return 10 * np.log10(np.abs(self.values))


def local_baseline(column: np.ndarray, width: int | None = None) -> np.ndarray:
    """Slowly varying background of one trace (running median, much wider than a resonance)."""
    from scipy.ndimage import median_filter

    n = column.size
    w = int(width or max(31, n // 40)) | 1
    if np.iscomplexobj(column):
        return median_filter(column.real, w, mode="nearest") + 1j * median_filter(column.imag, w, mode="nearest")
    return median_filter(np.asarray(column, float), w, mode="nearest")


def dip_metric(values: np.ndarray, is_complex: bool) -> np.ndarray:
    """How far each point is from its local background: |1 − S/background| (robust to a stop band or ripple)."""
    values = np.asarray(values)
    single = values.ndim == 1
    cols = values[:, None] if single else values
    out = np.empty(cols.shape, float)
    for j in range(cols.shape[1]):
        base = local_baseline(cols[:, j])
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = cols[:, j] / np.where(np.abs(base) > 0, base, np.nan)
        out[:, j] = np.abs(1.0 - ratio) if is_complex else np.abs(1.0 - np.real(ratio))
    return out[:, 0] if single else out


def _path_track(f_hz, metric, mask, n_cand=8, jump_fraction=0.05, cancel=None):
    """Best continuous path through the dips of all entries (dynamic programming, two passes).

    Each entry offers its ``n_cand`` strongest local maxima, scored 0–1 relative to that entry's strongest dip.
    Pass 1: a jump costs |Δf| / (``jump_fraction`` × span). Pass 2: the branch's local drift v (running median of
    pass-1 steps) is expected, and a step costs |Δf − v| / s, with s a few times the typical deviation — a steadily
    moving resonance costs nothing while a sudden jump to a fixed background dip or another mode costs a lot."""
    from scipy.ndimage import median_filter
    from scipy.signal import find_peaks

    f_hz = np.asarray(f_hz, float)
    span = float(np.ptp(f_hz)) or 1.0
    bin_hz = float(np.median(np.diff(f_hz))) if f_hz.size > 1 else 1.0
    cols = [j for j in range(metric.shape[1]) if mask[j] and np.any(np.isfinite(metric[:, j]))]
    out = np.full(metric.shape[1], np.nan)
    if not cols:
        return out
    cands, scores = [], []
    for j in cols:
        m = np.nan_to_num(metric[:, j], nan=0.0)
        peaks, _ = find_peaks(m)
        if peaks.size == 0:
            peaks = np.array([int(np.argmax(m))])
        peaks = peaks[np.argsort(m[peaks])[::-1][:n_cand]]
        top = float(m[peaks[0]]) or 1.0
        cands.append(f_hz[peaks])
        scores.append(m[peaks] / top)

    def solve(drift, scale):
        total, back = scores[0].copy(), []
        for k in range(1, len(cols)):
            _check(cancel)
            step = cands[k][:, None] - cands[k - 1][None, :] - drift[k]
            trans = total[None, :] - np.abs(step) / scale[k]
            idx = np.argmax(trans, axis=1)
            total = scores[k] + trans[np.arange(idx.size), idx]
            back.append(idx)
        path = np.empty(len(cols))
        strength = np.empty(len(cols))
        i = int(np.argmax(total))
        for k in range(len(cols) - 1, -1, -1):
            path[k] = cands[k][i]
            strength[k] = scores[k][i]
            if k:
                i = int(back[k - 1][i])
        return path, strength

    n = len(cols)
    path, strength = solve(np.zeros(n), np.full(n, jump_fraction * span))
    if n >= 5:
        steps = np.r_[0.0, np.diff(path)]
        drift = median_filter(steps, size=min(21, n | 1), mode="nearest")
        dev = np.abs(steps - drift)[1:]
        s = max(3 * 1.4826 * float(np.median(dev)), 3 * bin_hz)
        path, strength = solve(drift, np.full(n, s))
        # a jump far beyond the drift means the branch was lost (left the band, faded) and the path moved to
        # something else: keep the longest continuous piece, mark the rest as not found
        steps = np.r_[0.0, np.diff(path)]
        cut = np.flatnonzero(np.abs(steps - drift) > max(20 * s, 0.1 * span))
        if cut.size:
            pieces = np.split(np.arange(n), cut)
            keep = max(pieces, key=len)
            lost = np.ones(n, bool)
            lost[keep] = False
            path[lost] = np.nan
    # a "dip" much weaker than the strongest one in its entry is noise the path walked along (the resonance
    # left the band or faded): not found
    path[strength < 0.15] = np.nan
    out[cols] = path
    return out


def track_branch(f_hz: np.ndarray, values: np.ndarray, is_complex: bool, mask: np.ndarray,
                 window_hz: float | None = None, cancel: Event | None = None) -> np.ndarray:
    """Resonance frequency per entry. Without ``window_hz``: the best continuous path through all entries'
    dips; with it: the deepest dip within ``window_hz`` of the previous entry."""
    metric = dip_metric(values, is_complex)
    if not window_hz:
        return _path_track(np.asarray(f_hz, float), metric, mask, cancel=cancel)
    out = np.full(values.shape[1], np.nan)
    prev = np.nan
    for j in range(values.shape[1]):
        _check(cancel)
        if not mask[j]:
            continue
        m = metric[:, j]
        if not np.any(np.isfinite(m)):
            continue
        if window_hz and np.isfinite(prev):
            sel = np.abs(f_hz - prev) <= window_hz
            if sel.sum() >= 3 and np.any(np.isfinite(m[sel])):
                idx = np.flatnonzero(sel)[int(np.nanargmax(m[sel]))]
                out[j] = prev = f_hz[idx]
                continue
        out[j] = prev = f_hz[int(np.nanargmax(m))]
    return out


def environment_normalise(f_hz: np.ndarray, values: np.ndarray, is_complex: bool) -> np.ndarray:
    """1.1.2: divide every trace by one environment term, not by a fitted wing polynomial.

    Complex data: S / (a·e^{iα}·e^{−2πi(f − f_c)τ}), with τ from the slope of the unwrapped phase over the whole span
    (weighted by |S|, so the dips count little) and a·e^{iα} the median of the delay-corrected trace — the
    environment of Probst et al. (2015). Power data: divided by the trace's median. The resonance shapes are left
    alone; the notch fit still fits its own a and residual τ."""
    out = np.array(values, copy=True)
    f = np.asarray(f_hz, float)
    fc = float(np.mean(f)) if f.size else 0.0
    for j in range(out.shape[1]):
        col = out[:, j]
        ok = np.isfinite(col)
        if ok.sum() < 3:
            continue
        if is_complex:
            mag = np.abs(col[ok])
            phase = np.unwrap(np.angle(col[ok]))
            try:
                slope = np.polyfit((f[ok] - fc) / 1e9, phase, 1, w=np.sqrt(np.maximum(mag, 1e-12)))[0]
            except (np.linalg.LinAlgError, ValueError):
                slope = 0.0
            tau = -slope / (2 * np.pi) * 1e-9
            corrected = col * np.exp(2j * np.pi * (f - fc) * tau)
            ref = np.nanmedian(corrected.real[ok]) + 1j * np.nanmedian(corrected.imag[ok])
            if abs(ref) < 1e-15:
                ref = complex(np.nanmedian(np.abs(corrected[ok])))
            out[:, j] = corrected / ref if abs(ref) > 0 else corrected
        else:
            ref = float(np.nanmedian(np.abs(col[ok])))
            if ref > 0:
                out[:, j] = col / ref
    return out


def calibrate(ds, mode: str, reference=None, remove_delay: bool = False, exclude: set[int] = frozenset(),
              window_hz: float | None = None, cancel: Event | None = None) -> Calibrated:
    """EP pre-processing (S / S_ref, wings, already de-backgrounded) + mask + branch tracking."""
    from app.analysis.yig_fitting.cpaep.preprocess import normalise

    norm = normalise(ds, "already" if mode in ("median", "environment") else mode, reference, remove_delay=remove_delay)
    values = np.asarray(norm.dataset.values)
    m = values.shape[1]
    mask = np.array([np.all(np.isfinite(values[:, j])) for j in range(m)], dtype=bool)
    missing = int((~mask).sum())
    for j in exclude:
        if 0 <= j < m:
            mask[j] = False
    notes = [n if not n.startswith("線路延遲：不從側翼斜率扣除") else "沒有扣除線路延遲（需要時勾選「扣除殘餘線路延遲」）。"
             for n in norm.notes if not (mode in ("median", "environment") and n.startswith("資料標示為已去背景"))]
    if mode == "environment":
        values = environment_normalise(np.asarray(ds.frequency_hz, float), values, bool(ds.is_complex))
        notes.insert(0, "沒有參考線：每條 trace 只除以整體的背景振幅、相位與線路延遲 a·e^{iα}·e^{−2πifτ}（Probst et al., "
                        "Rev. Sci. Instrum. 86, 024706 (2015) 的環境模型），不做兩翼多項式；剩下的背景由共振擬合中的 a、τ 處理。")
    elif mode == "wings":
        notes.insert(0, "注意：兩側翼基線是 EP 分析用的做法（共振在頻段中央、兩翼離共振夠遠）。BIC、GSE、Band Gap 的共振會移動、"
                        "阻帶可能延伸到兩翼，建議改用參考線或「背景振幅、相位與線路延遲」。")
    if mode == "median":
        use = mask if mask.sum() >= 3 else np.ones(m, bool)
        cols = values[:, use]
        ref = (np.nanmedian(cols.real, axis=1) + 1j * np.nanmedian(cols.imag, axis=1)) if np.iscomplexobj(cols) \
            else np.nanmedian(cols, axis=1)
        if np.any(np.abs(ref) == 0):
            raise ValueError("中位數參考線含 0，無法相除。")
        values = values / ref[:, None]
        notes.insert(0, f"沒有參考線：用 {int(use.sum())} 條 trace 逐頻點的中位數當參考線（背景不隨掃描變、共振隨掃描移動時適用；"
                        "共振在某頻率停留超過一半的 trace 時，該處會被當成背景）。")
    if mode in ("wings", "median", "environment"):
        with np.errstate(divide="ignore", invalid="ignore"):
            level = float(np.nanmedian(20 * np.log10(np.abs(values[:, mask]))) if np.iscomplexobj(values)
                          else np.nanmedian(10 * np.log10(np.abs(values[:, mask]))))
        if np.isfinite(level) and abs(level) > 3:
            notes.append(f"警告：歸一化後的中位數是 {level:+.1f} dB（應接近 0 dB）：基線不可靠，"
                         "請改用參考線檔或其他歸一化方式，阻帶與線寬結論要保留。")
    if missing:
        notes.append(f"{missing} 條 trace 有缺測點，已自動排除。")
    if exclude:
        notes.append(f"手動排除 {len([j for j in exclude if 0 <= j < m])} 條 trace。")
    branch = track_branch(ds.frequency_hz, values, ds.is_complex, mask, window_hz, cancel)
    lost = int((mask & ~np.isfinite(branch)).sum())
    if lost:
        notes.append(f"{lost} 條 trace 追不到同一條共振分支（共振離開頻段、太淡，或跳到另一個模態）：這些 trace 的分支標為未找到。"
                     "兩個模態交會的資料（例如 EP、BIC 掃描）分支本來就會換手，這時看兩模態擬合即可，不受影響。")
    return Calibrated(np.asarray(ds.frequency_hz, float), values, bool(ds.is_complex), ds.sweep,
                      ds.sweep_name, ds.sweep_unit, ds.channel, mode, mask, branch, notes)


# ---------------------------------------------------------------------------------------------------------------
# notch (one or two modes) fit
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class Mode:
    f0_hz: float
    kappa_mhz: float          # total full width
    kext_mhz: float           # radiative (external) part
    theta: float
    err: dict = field(default_factory=dict)   # 1σ of f0_hz, kappa_mhz, kext_mhz

    @property
    def kint_mhz(self) -> float:
        return self.kappa_mhz - self.kext_mhz

    @property
    def visibility(self) -> float:
        """Dip depth |1 − S/a| at resonance = κ_ext / κ (1 = critical, 0 = invisible)."""
        return float(np.clip(self.kext_mhz / self.kappa_mhz, 0.0, 2.0)) if self.kappa_mhz > 0 else 0.0


@dataclass
class NotchFit:
    modes: list[Mode]
    a: complex
    r2: float
    ok: bool
    msg: str = ""
    tau_ns: float = 0.0              # residual background delay inside the fit window
    fc_hz: float = 0.0
    noise_ratio: float = float("nan")  # residual RMS / measurement noise (≈ 1 for a good fit, even for a shallow dip)
    span_mhz: float = float("nan")

    def usable(self, min_r2: float = 0.8) -> bool:
        """Good enough to use: R² high, or residual at the noise level; widths physical for the window."""
        if not self.modes:
            return False
        good = (np.isfinite(self.r2) and self.r2 >= min_r2) or (np.isfinite(self.noise_ratio) and self.noise_ratio <= 1.6)
        if not good:
            return False
        for md in self.modes:
            if np.isfinite(self.span_mhz) and md.kappa_mhz > 0.5 * self.span_mhz:
                return False
            if md.kext_mhz > 1.3 * md.kappa_mhz:
                return False
        return True


def notch_model(f_hz: np.ndarray, a: complex, modes: list[Mode], tau_ns: float = 0.0, fc_hz: float = 0.0) -> np.ndarray:
    """a·e^{−2πi(f − f_c)τ}·[1 − Σ κ_ext e^{iθ}/(κ + 2i(f − f₀))]: the delay term takes up a residual line delay."""
    s = np.ones_like(f_hz, dtype=complex)
    for md in modes:
        s -= md.kext_mhz * np.exp(1j * md.theta) / (md.kappa_mhz + 2j * (f_hz - md.f0_hz) / 1e6)
    if tau_ns:
        s = s * np.exp(-2j * np.pi * (f_hz - fc_hz) * tau_ns * 1e-9)
    return a * s


def _initial_modes(f_hz, z, a0, n_modes):
    from scipy.signal import find_peaks, peak_widths

    metric = np.abs(1.0 - z / a0)
    peaks, props = find_peaks(metric, prominence=0.05 * max(np.nanmax(metric), 1e-12))
    if peaks.size == 0:
        peaks = np.array([int(np.nanargmax(metric))])
        props = {"prominences": np.array([metric[peaks[0]]])}
    order = np.argsort(props["prominences"])[::-1][:n_modes]
    peaks = np.sort(peaks[order])
    df = float(np.median(np.diff(f_hz))) if f_hz.size > 1 else 1.0
    widths = peak_widths(metric, peaks, rel_height=0.5)[0] * df
    guesses = []
    for p, w in zip(peaks, widths):
        kappa = max(w / 1e6, 3 * df / 1e6)
        depth = float(metric[p])
        guesses.append(Mode(float(f_hz[p]), kappa, max(depth * kappa, 1e-6), float(np.angle(1.0 - z[p] / a0))))
    while len(guesses) < n_modes:                       # a second mode hidden in the first one
        g = guesses[0]
        guesses.append(Mode(g.f0_hz + 1.5 * g.kappa_mhz * 1e6, g.kappa_mhz, 0.5 * g.kext_mhz, g.theta))
    return sorted(guesses, key=lambda m: m.f0_hz)


def fit_notch(f_hz: np.ndarray, z: np.ndarray, n_modes: int = 1, guesses: list[Mode] | None = None) -> NotchFit:
    """Least-squares fit of the notch model on complex data (real and imaginary parts together)."""
    from scipy.optimize import least_squares

    f_hz = np.asarray(f_hz, float)
    z = np.asarray(z, complex)
    ok = np.isfinite(f_hz) & np.isfinite(z)
    f_hz, z = f_hz[ok], z[ok]
    if f_hz.size < 4 * n_modes + 4:
        return NotchFit([], 1.0 + 0j, float("nan"), False, "點數不夠")
    edge = max(3, f_hz.size // 10)
    fc = float(np.mean(f_hz))
    # residual delay from the phase slope of both ends (each end unwrapped on its own)
    tau0 = 0.0
    try:
        rows, ys = [], []
        for k, idx in enumerate((np.arange(edge), np.arange(f_hz.size - edge, f_hz.size))):
            block = np.zeros((idx.size, 3))
            block[:, 0] = (f_hz[idx] - fc) / 1e9
            block[:, 1 + k] = 1.0
            rows.append(block)
            ys.append(np.unwrap(np.angle(z[idx])))
        tau0 = float(-np.linalg.lstsq(np.vstack(rows), np.concatenate(ys), rcond=None)[0][0] / (2 * np.pi))
    except Exception:                                   # noqa: BLE001
        tau0 = 0.0
    zc = z * np.exp(2j * np.pi * (f_hz - fc) * tau0 * 1e-9)
    a0 = complex(np.median(np.r_[zc[:edge], zc[-edge:]]))
    if abs(a0) == 0:
        a0 = 1.0 + 0j
    if guesses is None or len(guesses) != n_modes:
        guesses = _initial_modes(f_hz, zc, a0, n_modes)
    span = float(np.ptp(f_hz)) / 1e6
    tau_lim = max(abs(tau0) * 2, 0.5e3 / max(span, 1e-6))     # ns: up to half a turn per MHz-span
    x0 = [a0.real, a0.imag, tau0]
    lo = [-np.inf, -np.inf, -tau_lim]
    hi = [np.inf, np.inf, tau_lim]
    for g in guesses:
        x0 += [(g.f0_hz - fc) / 1e6, max(g.kappa_mhz, 1e-6), max(g.kext_mhz, 1e-9), g.theta]
        lo += [(f_hz.min() - fc) / 1e6, 1e-6, 0.0, -2 * np.pi]
        hi += [(f_hz.max() - fc) / 1e6, max(span * 3, 1e-3), max(span * 6, 1e-3), 2 * np.pi]
    x0 = np.clip(np.asarray(x0, float), np.asarray(lo) + 1e-12, np.asarray(hi) - 1e-12)

    def unpack(p):
        modes = [Mode(fc + p[3 + 4 * k] * 1e6, p[4 + 4 * k], p[5 + 4 * k], p[6 + 4 * k]) for k in range(n_modes)]
        return complex(p[0], p[1]), modes

    def resid(p):
        a, modes = unpack(p)
        d = notch_model(f_hz, a, modes, p[2], fc) - z
        return np.r_[d.real, d.imag]

    try:
        res = least_squares(resid, x0, bounds=(lo, hi), x_scale="jac", max_nfev=4000)
    except Exception as error:                          # noqa: BLE001 - reported per entry
        return NotchFit([], a0, float("nan"), False, str(error))
    a, modes = unpack(res.x)
    r = res.fun
    dof = max(1, r.size - res.x.size)
    s2 = float(r @ r) / dof
    try:
        cov = np.linalg.pinv(res.jac.T @ res.jac) * s2
        se = np.sqrt(np.clip(np.diag(cov), 0, None))
    except Exception:                                   # noqa: BLE001
        se = np.full(res.x.size, np.nan)
    for k, md in enumerate(modes):
        md.err = {"f0_hz": se[3 + 4 * k] * 1e6, "kappa_mhz": se[4 + 4 * k], "kext_mhz": se[5 + 4 * k]}
        md.theta = float((md.theta + np.pi) % (2 * np.pi) - np.pi)
    tau = float(res.x[2])
    resid_c = notch_model(f_hz, a, modes, tau, fc) - z
    ss_tot = float(np.sum(np.abs(z - z.mean()) ** 2))
    r2 = 1 - float(np.sum(np.abs(resid_c) ** 2)) / ss_tot if ss_tot > 0 else float("nan")
    from app.analysis.yig_fitting.cpaep.preprocess import robust_sigma

    noise = np.hypot(robust_sigma(z.real), robust_sigma(z.imag)) / np.sqrt(2)
    rms = float(np.sqrt(np.mean(np.r_[resid_c.real, resid_c.imag] ** 2)))
    ratio = rms / noise if noise > 0 else float("nan")
    return NotchFit(sorted(modes, key=lambda m: m.f0_hz), a, r2, bool(res.success), "" if res.success else res.message,
                    tau, fc, float(ratio), span)


def _thin(f, z, max_points: int = 1500, per_width: int = 12):
    """Dense traces (e.g. 10 001 points) make every fit slow: keep every k-th point, but at least ``per_width``
    points across the narrowest dip so the line shape is still resolved."""
    if z.size <= max_points:
        return f, z
    from scipy.signal import find_peaks, peak_widths

    # the trace is already normalised: |1 − S| shows the dips at their full width (a local baseline would not,
    # when a resonance is a sizeable part of the span)
    from scipy.ndimage import uniform_filter1d

    m = np.nan_to_num(np.abs(1.0 - z), nan=0.0)
    m = uniform_filter1d(m - float(np.median(m)), size=max(3, z.size // 400))   # noise would split a dip into spikes
    peaks, _ = find_peaks(m, prominence=0.3 * float(m.max() or 1.0))   # real dips, not bumps on a shoulder
    width = float(np.min(peak_widths(m, peaks, rel_height=0.5)[0])) if peaks.size else float(z.size)
    stride = max(1, min(z.size // max_points, int(width // per_width)))
    return (f[::stride], z[::stride]) if stride > 1 else (f, z)


def fit_entries(cal: Calibrated, n_modes: int, half_window_hz: float | None = None, progress=None,
                cancel: Event | None = None) -> list[NotchFit | None]:
    """Notch fit per entry (masked entries → None). One mode: a window around the tracked branch."""
    if not cal.is_complex:
        raise ValueError("這項分析需要複數資料（有相位）；目前的通道只有大小。")
    out: list[NotchFit | None] = []
    prev: list[Mode] | None = None
    for j in range(cal.n_entries):
        _check(cancel)
        if progress:
            progress(j, cal.n_entries)
        if not cal.mask[j] or (n_modes == 1 and half_window_hz and not np.isfinite(cal.branch_hz[j])):
            out.append(None)                            # excluded, or the branch was lost in this entry
            continue
        f, z = cal.f_hz, cal.values[:, j]
        if n_modes == 1 and half_window_hz and np.isfinite(cal.branch_hz[j]):
            sel = np.abs(f - cal.branch_hz[j]) <= half_window_hz
            if sel.sum() >= 12:
                f, z = f[sel], z[sel]
        f, z = _thin(f, z)
        guess = None
        if prev is not None:
            guess = [Mode(m.f0_hz, m.kappa_mhz, m.kext_mhz, m.theta) for m in prev]
            if n_modes == 1 and np.isfinite(cal.branch_hz[j]):
                guess[0].f0_hz = cal.branch_hz[j]
        fit = fit_notch(f, z, n_modes, guess)
        if not fit.usable(0.5) and guess is not None:
            fresh = fit_notch(f, z, n_modes, None)        # tracking lost: start again from the data
            if fresh.usable(0.5) or (np.isfinite(fresh.r2) and (not np.isfinite(fit.r2) or fresh.r2 > fit.r2)):
                fit = fresh
        out.append(fit)
        if fit.usable(0.5):
            prev = fit.modes
    return out


def fit_entries_windowed(cal: Calibrated, n_modes: int, half_window_hz: float, progress=None,
                         cancel: Event | None = None, min_r2: float = 0.8) -> list[NotchFit | None]:
    """Several separate resonances per entry (several GSEs): find the ``n_modes`` deepest dips and fit each in a
    window of ± ``half_window_hz``; dips closer than two windows are fitted together. Faster and more robust than
    one fit over the whole span when the resonances are far apart."""
    from scipy.signal import find_peaks

    if not cal.is_complex:
        raise ValueError("這項分析需要複數資料（有相位）；目前的通道只有大小。")
    f = cal.f_hz
    df = float(np.median(np.diff(f))) if f.size > 1 else 1.0
    out: list[NotchFit | None] = []
    for j in range(cal.n_entries):
        _check(cancel)
        if progress:
            progress(j, cal.n_entries)
        if not cal.mask[j]:
            out.append(None)
            continue
        z = cal.values[:, j]
        metric = dip_metric(z, True)
        peaks, props = find_peaks(metric, prominence=0.05 * float(np.nanmax(metric)),
                                  distance=max(1, int(0.5 * half_window_hz / df)))
        if peaks.size == 0:
            out.append(NotchFit([], 1.0 + 0j, float("nan"), False, "找不到共振"))
            continue
        peaks = np.sort(peaks[np.argsort(props["prominences"])[::-1][:n_modes]])
        clusters = [[peaks[0]]]
        for pk in peaks[1:]:
            if (f[pk] - f[clusters[-1][-1]]) < 2 * half_window_hz:
                clusters[-1].append(pk)
            else:
                clusters.append([pk])
        modes, r2s, ratios, a = [], [], [], 1.0 + 0j
        for cl in clusters:
            sel = (f >= f[cl[0]] - half_window_hz) & (f <= f[cl[-1]] + half_window_hz)
            fit = fit_notch(*_thin(f[sel], z[sel]), len(cl))
            if fit.modes:
                modes.extend(fit.modes)
                r2s.append(fit.r2)
                ratios.append(fit.noise_ratio)
                a = fit.a
        r2 = float(min(r2s)) if r2s else float("nan")
        merged = NotchFit(sorted(modes, key=lambda m: m.f0_hz), a, r2, bool(modes))
        merged.noise_ratio = max(ratios) if ratios else float("nan")
        merged.span_mhz = 2 * half_window_hz / 1e6
        out.append(merged)
    return out


# ---------------------------------------------------------------------------------------------------------------
# BIC / dark-state candidates
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class BICResult:
    x: np.ndarray                    # detuning (MHz) or sweep offset from the crossing
    x_label: str
    f_lo: np.ndarray
    f_hi: np.ndarray
    k_lo: np.ndarray
    k_hi: np.ndarray
    ke_lo: np.ndarray
    ke_hi: np.ndarray
    vis_lo: np.ndarray
    vis_hi: np.ndarray
    ke_err_lo: np.ndarray
    ke_err_hi: np.ndarray
    r2: np.ndarray
    crossing_index: int
    candidate: dict | None
    verdict: str
    notes: list[str]


def fit_quality(fits: list[NotchFit | None], min_r2: float = 0.8) -> tuple[float, list[str]]:
    """Fraction of attempted fits that are usable, and notes on why the others were rejected."""
    tried = [f for f in fits if f is not None]
    if not tried:
        return 0.0, []
    reasons = {"wide": 0, "kext": 0, "poor": 0}
    delays = []
    for f in tried:
        if f.usable(min_r2):
            if np.isfinite(f.span_mhz):
                delays.append(abs(f.tau_ns) * 1e-9 * f.span_mhz * 1e6 * 2 * np.pi)
            continue
        if not ((np.isfinite(f.r2) and f.r2 >= min_r2) or (np.isfinite(f.noise_ratio) and f.noise_ratio <= 1.6)):
            reasons["poor"] += 1
        elif any(np.isfinite(f.span_mhz) and md.kappa_mhz > 0.5 * f.span_mhz for md in f.modes):
            reasons["wide"] += 1
        else:
            reasons["kext"] += 1
    frac = 1 - sum(reasons.values()) / len(tried)
    notes = []
    if reasons["wide"]:
        notes.append(f"{reasons['wide']} 條 trace 的線寬超過擬合頻寬的一半而不採用：掃描頻寬對這些線寬太窄，"
                     "或基線把背景當成了共振（沒有參考線時常見）。")
    if reasons["kext"]:
        notes.append(f"{reasons['kext']} 條 trace 的 κ_ext 明顯大於 κ（不物理）而不採用：常見於兩個模態重疊或交會（例如 EP 附近），"
                     "兩個獨立共振的模型在那裡不適用。")
    if reasons["poor"]:
        notes.append(f"{reasons['poor']} 條 trace 擬合不佳（R² 與殘差都不夠好）而不採用。")
    if delays and float(np.median(delays)) > 1.0:
        notes.append("擬合需要很大的背景延遲（擬合窗內超過 1 rad 的相位斜率）：背景校正可能不對，"
                     "建議用參考線檔或掃描中位數 trace 重新校正。")
    return frac, notes


def analyze_bic(cal: Calibrated, fits: list[NotchFit | None], k_int_mhz: float | None = None,
                visibility_threshold: float = 0.15, drop_fraction: float = 0.2,
                mhz_per_unit: float | None = None, min_r2: float = 0.8) -> BICResult:
    m = cal.n_entries
    arr = {k: np.full(m, np.nan) for k in ("f_lo", "f_hi", "k_lo", "k_hi", "ke_lo", "ke_hi", "v_lo", "v_hi",
                                           "e_lo", "e_hi", "r2")}
    for j, fit in enumerate(fits):
        if fit is None or len(fit.modes) != 2 or not fit.usable(min_r2):
            continue
        lo, hi = fit.modes
        for tag, md in (("lo", lo), ("hi", hi)):
            arr[f"f_{tag}"][j] = md.f0_hz
            arr[f"k_{tag}"][j] = md.kappa_mhz
            arr[f"ke_{tag}"][j] = md.kext_mhz
            arr[f"v_{tag}"][j] = md.visibility
            arr[f"e_{tag}"][j] = md.err.get("kext_mhz", np.nan)
        arr["r2"][j] = fit.r2
    notes = list(cal.notes)
    good = np.isfinite(arr["f_lo"]) & np.isfinite(arr["f_hi"])
    if good.sum() < 3:
        return BICResult(np.arange(m, dtype=float), "Trace", *(arr[k] for k in ("f_lo", "f_hi", "k_lo", "k_hi",
                         "ke_lo", "ke_hi", "v_lo", "v_hi", "e_lo", "e_hi", "r2")), -1, None,
                         "可用的雙模擬合太少", notes + ["少於 3 條 trace 的雙模擬合達到 R² 門檻，無法判讀。"])
    split = np.where(good, arr["f_hi"] - arr["f_lo"], np.inf)
    cross = int(np.argmin(split))
    sweep, label = cal.x_axis()
    if mhz_per_unit:
        x = (sweep - sweep[cross]) * float(mhz_per_unit)
        label = "失諧 δ (MHz)"
    else:
        x = sweep - sweep[cross]
        label = f"{label} − 交叉點"
    notes.append(f"最小分裂 {split[cross] / 1e6:.4g} MHz，位於第 {cross + 1} 條 trace。")
    candidate = None
    for tag, name in (("lo", "下分支"), ("hi", "上分支")):
        ke = arr[f"ke_{tag}"]
        okb = np.isfinite(ke)
        if okb.sum() < 5:
            continue
        typical = float(np.nanmedian(ke[okb]))
        j = int(np.nanargmin(np.where(okb, ke, np.inf)))
        if typical <= 0 or ke[j] > drop_fraction * typical:
            continue
        err = arr[f"e_{tag}"][j]
        upper = ke[j] + 2 * (err if np.isfinite(err) else 0.0)
        cand = dict(branch=name, index=j, x=float(x[j]), f_hz=float(arr[f"f_{tag}"][j]),
                    kappa_mhz=float(arr[f"k_{tag}"][j]), kext_mhz=float(ke[j]), krad_upper_mhz=float(upper),
                    typical_kext_mhz=typical, visibility=float(arr[f"v_{tag}"][j]))
        if k_int_mhz is not None and np.isfinite(k_int_mhz):
            cand["kappa_minus_kint_mhz"] = float(arr[f"k_{tag}"][j] - k_int_mhz)
        cand["weak"] = bool(arr[f"v_{tag}"][j] < visibility_threshold)
        if candidate is None or ke[j] / typical < candidate["kext_mhz"] / candidate["typical_kext_mhz"]:
            candidate = cand
    if candidate is None:
        verdict = "沒有找到暗態候選"
        notes.append(f"沒有分支的輻射線寬降到典型值的 {drop_fraction:.0%} 以下。")
    else:
        verdict = "暗態／BIC 候選"
        if candidate["weak"]:
            notes.append("候選位置的可見度低於門檻：訊號太弱，κ_rad 只能給上限。")
        notes.append("只有一個複數通道：κ_rad 只給上限。要升級為「輻射通道證據」需要單顆線寬基準、候選兩側重測、"
                     "另一個端口或對稱破缺擾動。")
    frac, quality = fit_quality(fits, min_r2)
    notes.extend(quality)
    if candidate is not None and frac < 0.5:
        verdict = "暗態／BIC 候選（可信度低：可用的擬合不到一半）"
    return BICResult(x, label, arr["f_lo"], arr["f_hi"], arr["k_lo"], arr["k_hi"], arr["ke_lo"], arr["ke_hi"],
                     arr["v_lo"], arr["v_hi"], arr["e_lo"], arr["e_hi"], arr["r2"], cross, candidate, verdict, notes)


# ---------------------------------------------------------------------------------------------------------------
# Giant Spin Ensemble
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class GSEResult:
    f_hz: np.ndarray                 # resonance frequencies used
    krad_mhz: np.ndarray             # κ_ext per entry
    kappa_mhz: np.ndarray            # total width per entry
    tau_ns: float
    r: float
    phi0: float
    K_mhz: float
    se: dict
    taus_ns: np.ndarray              # periodogram grid
    rss: np.ndarray
    explained: float                 # fraction of κ_rad variance the interference model explains
    tau_geometry_ns: float | None
    verdict: str
    notes: list[str]

    def model(self, f_hz: np.ndarray) -> np.ndarray:
        ph = 2 * np.pi * f_hz / 1e9 * self.tau_ns + self.phi0
        return self.K_mhz * (1 + self.r ** 2 + 2 * self.r * np.cos(ph))


def fit_gse(f_hz: np.ndarray, krad_mhz: np.ndarray, kappa_mhz: np.ndarray | None = None, tau_max_ns: float = 20.0,
            n_tau: int = 4000, distance_mm: float | None = None, velocity_fraction: float | None = None,
            min_explained: float = 0.5) -> GSEResult:
    from scipy.optimize import least_squares

    f_hz = np.asarray(f_hz, float)
    y = np.asarray(krad_mhz, float)
    ok = np.isfinite(f_hz) & np.isfinite(y)
    f, y = f_hz[ok], y[ok]
    kap = np.asarray(kappa_mhz, float)[ok] if kappa_mhz is not None else np.full(y.shape, np.nan)
    notes: list[str] = []
    tau_geo = None
    if distance_mm and velocity_fraction:
        tau_geo = distance_mm * 1e-3 / (velocity_fraction * C_LIGHT) * 1e9
    empty = GSEResult(f, y, kap, float("nan"), float("nan"), float("nan"), float("nan"), {}, np.array([]),
                      np.array([]), 0.0, tau_geo, "點數不夠", notes)
    if f.size < 8:
        notes.append("至少要 8 個有效的共振點。")
        return empty
    x = f / 1e9
    span = float(np.ptp(x))
    if span <= 0:
        notes.append("共振頻率沒有變化，無法看週期。")
        return empty
    tau_min = 0.5 / span
    taus = np.linspace(tau_min, max(tau_max_ns, tau_min * 1.01), n_tau)
    rss = np.empty_like(taus)
    ones = np.ones_like(x)
    for i, tau in enumerate(taus):
        ph = 2 * np.pi * x * tau
        design = np.c_[ones, np.cos(ph), np.sin(ph)]
        coef, res, *_ = np.linalg.lstsq(design, y, rcond=None)
        rss[i] = float(res[0]) if res.size else float(np.sum((design @ coef - y) ** 2))
    best = int(np.argmin(rss))
    tau = float(taus[best])
    ph = 2 * np.pi * x * tau
    c0, c1, c2 = np.linalg.lstsq(np.c_[ones, np.cos(ph), np.sin(ph)], y, rcond=None)[0]
    m = float(np.hypot(c1, c2))
    q = min(m / c0, 0.999) if c0 > 0 else 0.0
    r0 = (1 - np.sqrt(1 - q * q)) / q if q > 1e-9 else 0.0
    K0 = c0 / (1 + r0 * r0) if c0 > 0 else max(float(np.mean(y)), 1e-6)
    phi0 = float(np.arctan2(-c2, c1))

    def resid(p):
        K, r, t, phi = p
        return K * (1 + r * r + 2 * r * np.cos(2 * np.pi * x * t + phi)) - y

    dtau = max((taus[1] - taus[0]) * 4, 1e-6)
    p0 = [max(K0, 1e-9), float(np.clip(r0, 0, 1)), tau, phi0]
    res = least_squares(resid, p0, bounds=([0, 0, max(tau - dtau, 1e-9), -4 * np.pi], [np.inf, 1, tau + dtau, 4 * np.pi]))
    K, r, tau, phi0 = (float(v) for v in res.x)
    dof = max(1, y.size - 4)
    s2 = float(res.fun @ res.fun) / dof
    try:
        se_v = np.sqrt(np.clip(np.diag(np.linalg.pinv(res.jac.T @ res.jac) * s2), 0, None))
    except Exception:                                   # noqa: BLE001
        se_v = np.full(4, np.nan)
    se = dict(zip(("K_mhz", "r", "tau_ns", "phi0"), (float(v) for v in se_v)))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    explained = 1 - float(res.fun @ res.fun) / ss_tot if ss_tot > 0 else 0.0
    phi0 = float((phi0 + np.pi) % (2 * np.pi) - np.pi)
    if explained < min_explained:
        verdict = "沒有明顯的多點干涉"
        notes.append(f"干涉模型只解釋 {explained:.0%} 的線寬變化（門檻 {min_explained:.0%}）。")
    elif tau_geo is None:
        verdict = "多點干涉候選"
        notes.append("沒有耦合點的距離資料：延遲只由頻譜決定。要升級為「GSE」需要耦合點沿線距離（DXF／HFSS）或一份單點對照量測。")
    else:
        tol = max(3 * (se.get("tau_ns") or 0.0), 0.1 * tau_geo)
        if abs(tau - tau_geo) <= tol:
            verdict = "GSE：週期與幾何一致"
        else:
            verdict = "週期與幾何不一致"
        notes.append(f"幾何延遲 τ_geo = {tau_geo:.4g} ns（距離 {distance_mm:g} mm、群速 {velocity_fraction:g} c）。")
    notes.append(f"干涉週期 1/τ ≈ {1 / tau:.4g} GHz；強度比 a₂/a₁ = {r:.3g}。")
    return GSEResult(f, y, kap, tau, r, phi0, K, se, taus, rss, explained, tau_geo, verdict, notes)


# ---------------------------------------------------------------------------------------------------------------
# Band Gap
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class GapResult:
    f_hz: np.ndarray
    t_db: np.ndarray
    bands: list[dict]
    threshold_db: float
    min_width_hz: float
    per_cell_db: np.ndarray | None
    n_cells: int | None
    reflection_db: np.ndarray | None
    verdict: str
    notes: list[str]


def _crossing(f, y, i, j, level):
    """Frequency between samples i and j where y crosses level (linear)."""
    if y[j] == y[i]:
        return float(f[i])
    return float(f[i] + (level - y[i]) * (f[j] - f[i]) / (y[j] - y[i]))


def stopbands(f_hz: np.ndarray, t_db: np.ndarray, threshold_db: float, min_width_hz: float) -> list[dict]:
    f_hz = np.asarray(f_hz, float)
    t = np.asarray(t_db, float)
    below = np.isfinite(t) & (t < threshold_db)
    bands = []
    idx = np.flatnonzero(below)
    if idx.size == 0:
        return bands
    for run in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1):
        a, b = int(run[0]), int(run[-1])
        lo = _crossing(f_hz, t, a - 1, a, threshold_db) if a > 0 else float(f_hz[a])
        hi = _crossing(f_hz, t, b, b + 1, threshold_db) if b < f_hz.size - 1 else float(f_hz[b])
        width = hi - lo
        if width < min_width_hz:
            continue
        inside = t[a:b + 1]
        bands.append(dict(lo_hz=lo, hi_hz=hi, width_hz=width, min_db=float(np.nanmin(inside)),
                          mean_db=float(np.nanmean(inside)), open_lo=a == 0, open_hi=b == f_hz.size - 1))
    return bands


def analyze_gap(cal: Calibrated, entry: int | None, threshold_db: float, min_width_hz: float,
                n_cells: int | None = None, reflection_db: np.ndarray | None = None) -> GapResult:
    """``entry`` None = power average of all used entries."""
    tdb = cal.transmission_db()
    notes = list(cal.notes)
    if entry is None:
        used = np.flatnonzero(cal.mask)
        if used.size == 0:
            raise ValueError("沒有可用的 trace。")
        power = np.nanmean(10 ** (tdb[:, used] / 10), axis=1)
        with np.errstate(divide="ignore"):
            t = 10 * np.log10(power)
        notes.append(f"使用 {used.size} 條 trace 的功率平均。")
    else:
        t = tdb[:, entry]
    if cal.mode not in ("reference", "already"):
        notes.append("沒有用參考線校正：阻帶深度是相對於這份資料自己的背景估計，阻帶本身可能拉低估計的背景；"
                     "要報告絕對衰減請配對參考線（沒有週期結構的同一條傳輸線，或磁場飽和／失諧時的量測）。")
    bands = stopbands(cal.f_hz, t, threshold_db, min_width_hz)
    for band in bands:
        if band["open_lo"] or band["open_hi"]:
            notes.append(f"{band['lo_hz'] / 1e9:.4g}–{band['hi_hz'] / 1e9:.4g} GHz 的阻帶延伸到量測範圍邊緣，邊界可能更寬。")
    per_cell = -t / n_cells if n_cells else None
    if bands:
        verdict = "阻帶候選"
        notes.append("要升級為「帶隙支持」需要：兩種以上週期數 N、單胞模擬、無週期參考件。")
    else:
        verdict = "沒有低於門檻的頻帶"
    return GapResult(cal.f_hz, t, bands, threshold_db, min_width_hz, per_cell, n_cells, reflection_db, verdict, notes)


# ---------------------------------------------------------------------------------------------------------------
# Giant Spin Ensemble with any number of coupling points, and several GSEs
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class GSEPoint:
    amplitude: float                 # √MHz: this point's radiative amplitude
    tau_ns: float                    # delay relative to the first point
    phase: float                     # constant phase relative to the first point
    se: dict = field(default_factory=dict)


@dataclass
class GSEMultiResult:
    f_hz: np.ndarray                 # resonance frequencies used
    krad_mhz: np.ndarray
    kappa_mhz: np.ndarray
    n_points: int                    # chosen number of coupling points
    points: list[GSEPoint]
    equal_spacing: bool
    candidates: list[dict]           # per tested N: n, rss, aicc, explained
    explained: float
    taus_ns: np.ndarray              # periodogram of the data (for the plot)
    power: np.ndarray
    tau_geometry_ns: list[float] | None
    verdict: str
    notes: list[str]
    excluded: int = 0                # points left out (e.g. inside a stop band)
    n_resolved: int | None = None    # coupling points the bandwidth can tell apart (close delays = one point)

    def model(self, f_hz: np.ndarray) -> np.ndarray:
        return multi_point_model(np.asarray(f_hz, float) / 1e9, self.points)


def multi_point_model(x_ghz: np.ndarray, points: list[GSEPoint]) -> np.ndarray:
    """κ_rad(f) = |Σ_k a_k e^{i(2πfτ_k + φ_k)}|²  (f in GHz, τ in ns)."""
    s = np.zeros_like(np.asarray(x_ghz, float), dtype=complex)
    for p in points:
        s += p.amplitude * np.exp(1j * (2 * np.pi * x_ghz * p.tau_ns + p.phase))
    return np.abs(s) ** 2


def _unpack(p, n, equal):
    a = list(p[:n])
    if equal:
        tau = [0.0] + [k * p[n] for k in range(1, n)]
        phi = [0.0] + list(p[n + 1:])
    else:
        tau = [0.0] + list(p[n:2 * n - 1])
        phi = [0.0] + list(p[2 * n - 1:])
    return [GSEPoint(float(a[k]), float(tau[k]), float(phi[k])) for k in range(n)]


def _pack(points, equal):
    n = len(points)
    a = [pt.amplitude for pt in points]
    if equal:
        return a + [points[1].tau_ns if n > 1 else 1.0] + [pt.phase for pt in points[1:]]
    return a + [pt.tau_ns for pt in points[1:]] + [pt.phase for pt in points[1:]]


def _periodogram(x, y, taus, basis=None):
    """Power of the best a·cos + b·sin fit at each delay (vectorised; ``basis`` = cached (C, S, cc, ss, cs))."""
    if basis is None:
        basis = _basis(x, taus)
    C, S, cc, ss, cs = basis
    yc = y - y.mean()
    cy, sy = yc @ C, yc @ S
    det = cc * ss - cs * cs
    det = np.where(np.abs(det) < 1e-12, np.inf, det)
    a = (ss * cy - cs * sy) / det
    b = (cc * sy - cs * cy) / det
    return a * a * cc + 2 * a * b * cs + b * b * ss


def _basis(x, taus):
    ph = 2 * np.pi * np.outer(x, taus)
    C, S = np.cos(ph), np.sin(ph)
    return C, S, np.sum(C * C, 0), np.sum(S * S, 0), np.sum(C * S, 0)


def _peaks(taus, power, count):
    from scipy.signal import find_peaks

    idx, _ = find_peaks(power)
    if idx.size == 0:
        idx = np.array([int(np.argmax(power))])
    order = idx[np.argsort(power[idx])[::-1]][:count]
    return [float(taus[i]) for i in order]


def _refine(x, y, points, equal, tau_lo, tau_hi, max_nfev=3000):
    """Least squares with the exact Jacobian of |Σ a_k e^{iψ_k}|² (ψ_k = 2πxτ_k + φ_k)."""
    from scipy.optimize import least_squares

    n = len(points)
    p0 = np.asarray(_pack(points, equal), float)
    lo = [0.0] * n
    hi = [np.inf] * n
    if n > 1:
        if equal:
            lo += [tau_lo]
            hi += [tau_hi]
        else:
            lo += [tau_lo] * (n - 1)
            hi += [tau_hi] * (n - 1)
        lo += [-4 * np.pi] * (n - 1)
        hi += [4 * np.pi] * (n - 1)
    lo, hi = np.asarray(lo), np.asarray(hi)
    p0 = np.clip(p0, lo + 1e-12, np.where(np.isfinite(hi), hi - 1e-12, p0 + 1))
    two_pi_x = 2 * np.pi * x

    def parts(p):
        pts = _unpack(p, n, equal)
        units = np.array([np.exp(1j * (two_pi_x * pt.tau_ns + pt.phase)) for pt in pts])
        terms = np.array([pt.amplitude for pt in pts])[:, None] * units
        return pts, units, terms, terms.sum(0)

    def resid(p):
        s = parts(p)[3]
        return np.abs(s) ** 2 - y

    def jac(p):
        pts, units, terms, s = parts(p)
        cs = np.conj(s)
        cols = [2 * np.real(cs * units[k]) for k in range(n)]      # ∂/∂a_k
        dtau = [2 * np.real(cs * 1j * two_pi_x * terms[k]) for k in range(n)]
        dphi = [2 * np.real(cs * 1j * terms[k]) for k in range(1, n)]
        if n > 1:
            if equal:
                cols.append(sum(k * dtau[k] for k in range(1, n)))
            else:
                cols.extend(dtau[1:])
            cols.extend(dphi)
        return np.column_stack(cols)

    return least_squares(resid, p0, jac=jac, bounds=(lo, hi), max_nfev=max_nfev)


def _aicc(rss, n_data, k):
    if n_data - k - 1 <= 0 or rss <= 0:
        return float("inf")
    return n_data * np.log(rss / n_data) + 2 * k + 2 * k * (k + 1) / (n_data - k - 1)


def fit_gse_multi(f_hz, krad_mhz, kappa_mhz=None, n_points: int | None = None, max_points: int = 5,
                  equal_spacing: bool = False, tau_max_ns: float = 20.0, positions_mm: list[float] | None = None,
                  velocity_fraction: float | None = None, min_explained: float = 0.5,
                  exclude_bands: list[dict] | None = None, cancel: Event | None = None) -> GSEMultiResult:
    """Radiative width of one giant atom with N coupling points; N fixed or chosen by AICc from 1..max_points.

    Only delay *differences* enter |Σ a_k e^{iφ_k}|²: the delays are reported relative to the first point and the
    order / mirror image cannot be told apart from one linewidth curve."""
    f_hz = np.asarray(f_hz, float)
    y_all = np.asarray(krad_mhz, float)
    kap_all = np.asarray(kappa_mhz, float) if kappa_mhz is not None else np.full(y_all.shape, np.nan)
    ok = np.isfinite(f_hz) & np.isfinite(y_all)
    excluded = 0
    if exclude_bands:
        inside = np.zeros_like(ok)
        for band in exclude_bands:
            inside |= (f_hz >= band["lo_hz"]) & (f_hz <= band["hi_hz"])
        excluded = int((ok & inside).sum())
        ok &= ~inside
    f, y, kap = f_hz[ok], y_all[ok], kap_all[ok]
    notes: list[str] = []
    if excluded:
        notes.append(f"排除阻帶內的 {excluded} 個點（帶隙內沒有可傳播的通道，輻射線寬不適用干涉模型）。")
    tau_geo = None
    if positions_mm and velocity_fraction:
        pos = np.sort(np.asarray(positions_mm, float))
        tau_geo = list((pos - pos[0]) * 1e-3 / (velocity_fraction * C_LIGHT) * 1e9)
    x = f / 1e9
    span = float(np.ptp(x)) if x.size else 0.0
    if x.size < 8 or span <= 0:
        notes.append("至少要 8 個有效、頻率不同的共振點。")
        return GSEMultiResult(f, y, kap, 0, [], equal_spacing, [], 0.0, np.array([]), np.array([]), tau_geo,
                              "點數不夠", notes, excluded)
    tau_lo = 0.25 / span
    taus = np.linspace(tau_lo, max(tau_max_ns, tau_lo * 1.01), 3000)
    basis = _basis(x, taus)
    power = _periodogram(x, y, taus, basis)
    ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1e-30
    top = _peaks(taus, power, 6)
    fixed = n_points is not None
    upper = int(n_points if fixed else max(1, max_points))
    # each extra point adds 3 parameters (2 for equal spacing after the second): keep enough data per parameter
    upper = max(1, min(upper, (x.size - 2) // 3))
    best_by_n: dict[int, tuple] = {}
    mean_a = float(np.sqrt(max(np.mean(y), 1e-12)))
    best_by_n[1] = ([GSEPoint(mean_a, 0.0, 0.0)], float(np.sum((mean_a ** 2 - y) ** 2)))
    beam: list[tuple] = [best_by_n[1]]               # a few good solutions per N, expanded to N + 1
    rng = np.random.default_rng(12345)               # fixed seed: the same data always give the same answer
    t_hi = float(taus[-1])

    def run(start, n, max_nfev=200):
        try:
            res = _refine(x, y, start, equal_spacing, tau_lo, t_hi, max_nfev)
        except Exception:                               # noqa: BLE001 - one start failing is fine
            return None
        return (_unpack(res.x, n, equal_spacing), float(res.fun @ res.fun), res)

    for n in range(2, upper + 1):
        _check(cancel)
        starts = []
        a = mean_a / np.sqrt(n)
        if n == 2 or equal_spacing:
            for t in top:
                for ph in (0.0, np.pi / 2, np.pi, -np.pi / 2):
                    starts.append([GSEPoint(a, k * t, ph * k) for k in range(n)])
        else:
            for prev, _rss, *_ in beam:
                resid = y - multi_point_model(x, prev)
                new_taus = set()
                for t in _peaks(taus, _periodogram(x, resid, taus, basis), 4):
                    new_taus.add(t)
                    for pt in prev[1:]:
                        for cand in (pt.tau_ns + t, pt.tau_ns - t):
                            if tau_lo <= cand <= t_hi:
                                new_taus.add(cand)
                small = 0.3 * float(np.mean([pt.amplitude for pt in prev]))
                for t in sorted(new_taus)[:10]:
                    for ph in (0.0, np.pi):
                        starts.append([GSEPoint(pt.amplitude, pt.tau_ns, pt.phase) for pt in prev] + [GSEPoint(small, t, ph)])
            reach = min(t_hi, 1.3 * max(top) * max(1, n - 1))
            for _ in range(8 * n):                     # random restarts: delays spread over the observed range
                tt = np.sort(rng.uniform(tau_lo, reach, n - 1))
                starts.append([GSEPoint(a, 0.0, 0.0)] + [GSEPoint(a, float(t), float(rng.uniform(-np.pi, np.pi))) for t in tt])
        found = [r for r in (run(st, n) for st in starts) if r is not None]
        _check(cancel)
        if not found:
            break
        found.sort(key=lambda r: r[1])
        if not equal_spacing:                          # move each point of the best solution once (local exchange)
            best_pts = found[0][0]
            for k in range(1, n):
                others = [GSEPoint(p.amplitude, p.tau_ns, p.phase) for i, p in enumerate(best_pts) if i != k]
                resid = y - multi_point_model(x, others)
                for t in _peaks(taus, _periodogram(x, resid, taus, basis), 3):
                    r = run(others + [GSEPoint(best_pts[k].amplitude, t, best_pts[k].phase)], n)
                    if r is not None:
                        found.append(r)
            found.sort(key=lambda r: r[1])
        polished = run(found[0][0], n, 3000)          # exploratory starts are short; polish the winner
        best_by_n[n] = polished if polished is not None and polished[1] <= found[0][1] else found[0]
        beam = [best_by_n[n]] + found[1:4]
    # A point with almost no strength is spurious: drop it and refit with fewer points (this also rescues a
    # fewer-point fit that the greedy search missed but a larger fit found plus one empty point).
    if not equal_spacing:
        for n in sorted(best_by_n, reverse=True):
            pts = best_by_n[n][0]
            biggest = max(pt.amplitude for pt in pts)
            keep = [pt for pt in pts if pt.amplitude >= 0.1 * biggest]
            if 1 < len(keep) < n:
                _check(cancel)
                ref = keep[int(np.argmin([pt.tau_ns for pt in keep]))]
                start = [GSEPoint(pt.amplitude, pt.tau_ns - ref.tau_ns, pt.phase - ref.phase) for pt in keep]
                start.sort(key=lambda pt: pt.tau_ns)
                try:
                    res = _refine(x, y, start, False, tau_lo, taus[-1])
                except Exception:                       # noqa: BLE001
                    continue
                rss = float(res.fun @ res.fun)
                m = len(keep)
                if m not in best_by_n or rss < best_by_n[m][1]:
                    best_by_n[m] = (_unpack(res.x, m, False), rss, res)

    resolution = 1.0 / span                             # a delay difference must give one full period in the data

    def valid(n):
        pts = best_by_n[n][0]
        return n == 1 or min(pt.amplitude for pt in pts) >= 0.1 * max(pt.amplitude for pt in pts)

    candidates = []
    for n, item in sorted(best_by_n.items()):
        k = 1 if n == 1 else (2 * n if equal_spacing else 3 * n - 2)
        candidates.append(dict(n=n, rss=item[1], aicc=_aicc(item[1], x.size, k), explained=1 - item[1] / ss_tot,
                               valid=valid(n)))
    if fixed and n_points in best_by_n:
        chosen = int(n_points)
    else:
        chosen = min((c for c in candidates if c["valid"]), key=lambda c: c["aicc"])["n"]
    points, rss = best_by_n[chosen][0], best_by_n[chosen][1]
    if chosen > 1 and len(best_by_n[chosen]) > 2:
        res = best_by_n[chosen][2]
        dof = max(1, x.size - res.x.size)
        try:
            se = np.sqrt(np.clip(np.diag(np.linalg.pinv(res.jac.T @ res.jac) * float(res.fun @ res.fun) / dof), 0, None))
        except Exception:                               # noqa: BLE001
            se = np.full(res.x.size, np.nan)
        se_pts = _unpack(se, chosen, equal_spacing)
        for pt, s in zip(points, se_pts):
            pt.se = {"amplitude": s.amplitude, "tau_ns": s.tau_ns, "phase": s.phase}
    # report delays from the earliest point, ascending
    order = np.argsort([pt.tau_ns for pt in points])
    t0, ph0 = points[order[0]].tau_ns, points[order[0]].phase
    points = [GSEPoint(points[i].amplitude, points[i].tau_ns - t0, (points[i].phase - ph0 + np.pi) % (2 * np.pi) - np.pi,
                       points[i].se) for i in order]
    explained = 1 - rss / ss_tot
    # delays closer than the resolution do not complete one period in the data: together they are one coupling
    # point whose strength changes slowly with frequency (e.g. coupling ∝ f), not separate points
    groups = []
    for pt in points:
        if groups and pt.tau_ns - groups[-1][-1].tau_ns < resolution:
            groups[-1].append(pt)
        else:
            groups.append([pt])
    n_resolved = len(groups)
    if n_resolved < chosen:
        notes.append(f"頻寬 {span:.3g} GHz 只分辨得出相差 ≥ {resolution:.3g} ns 的延遲；擬合的 {chosen} 點中有些靠得更近，"
                     f"合起來算一個強度隨頻率緩變的耦合點：可分辨的耦合點 {n_resolved} 個。")
    if chosen <= 1 or n_resolved <= 1 or explained < min_explained:
        verdict = "沒有明顯的多點干涉"
        notes.append(f"最佳模型 {chosen} 點，解釋 {explained:.0%} 的線寬變化（門檻 {min_explained:.0%}）。")
    elif tau_geo is None:
        verdict = f"多點干涉候選（{n_resolved} 點）"
        notes.append("沒有耦合點位置：延遲只由頻譜決定。要升級為「GSE」需要耦合點位置（DXF／HFSS）或單點對照量測。")
        if n_resolved >= 3:
            heads = [g[0].tau_ns for g in groups[1:]]
            base = heads[0]
            multiples = [t for t in heads[1:] if abs(t / base - round(t / base)) < 0.08 and round(t / base) >= 2]
            if multiples:
                notes.append(f"延遲 {'、'.join(f'{t:.3g}' for t in multiples)} ns 接近 {base:.3g} ns 的整數倍："
                             "可能是兩個反射面之間的多次反射（共振腔），不一定是更多耦合點。")
        if n_resolved == 2:
            notes.append("單一耦合點加反射終端（鏡面、短路或開路）也給出同樣的兩項干涉：第二點是鏡像，延遲差 = 到鏡面的來回時間。"
                         "要區分兩個真實耦合點與鏡像，需要幾何或拿掉終端的對照量測。")
    else:
        fitted = np.array([pt.tau_ns for pt in points])
        if len(tau_geo) != chosen:
            verdict = f"多點干涉候選（{chosen} 點，與幾何的 {len(tau_geo)} 點不同）"
        else:
            geo = np.asarray(tau_geo)
            mirror = geo[-1] - geo[::-1]
            dev = min(np.max(np.abs(fitted - geo)), np.max(np.abs(fitted - mirror)))
            err = max([pt.se.get("tau_ns", 0.0) or 0.0 for pt in points] + [0.0])
            tol = max(3 * err, 0.1 * max(geo[-1], 1e-9))
            verdict = f"GSE：{chosen} 點，延遲與幾何一致" if dev <= tol else f"{chosen} 點，延遲與幾何不一致"
        notes.append("幾何延遲 τ_geo = " + "、".join(f"{t:.4g}" for t in tau_geo) + " ns。")
    notes.append("延遲是相對第一個耦合點的差；單一線寬曲線分不出耦合點的順序與鏡像。")
    if equal_spacing:
        notes.append("假設耦合點等距。")
    return GSEMultiResult(f, y, kap, chosen, points, equal_spacing, candidates, explained, taus, power, tau_geo,
                          verdict, notes, excluded, n_resolved)


@dataclass
class MultiGSEResult:
    """Several giant atoms (one resonance branch each), each fitted with its own coupling points."""
    branches: list[dict]             # per branch: f_hz, kappa, kext, fit (GSEMultiResult)
    coupling: list[dict]             # adjacent branches: min splitting, linewidths there
    verdict: str
    notes: list[str]


def analyze_gse(cal: Calibrated, fits: list[NotchFit | None], n_gse: int = 1, min_r2: float = 0.8,
                positions_mm: list[list[float]] | None = None, progress=None, cancel: Event | None = None,
                **kw) -> MultiGSEResult:
    """``positions_mm``: coupling-point positions per GSE (optional, may be shorter than the number of GSEs)."""
    m = cal.n_entries
    f0 = np.full((n_gse, m), np.nan)
    kap = np.full((n_gse, m), np.nan)
    kext = np.full((n_gse, m), np.nan)
    for j, fit in enumerate(fits):
        if fit is None or len(fit.modes) != n_gse or not fit.usable(min_r2):
            continue
        for b, md in enumerate(fit.modes):            # modes are sorted by frequency: branch b = b-th lowest
            f0[b, j], kap[b, j], kext[b, j] = md.f0_hz, md.kappa_mhz, md.kext_mhz
    branches = []
    for b in range(n_gse):
        _check(cancel)
        if progress:
            progress(b, n_gse)
        pos = positions_mm[b] if positions_mm and b < len(positions_mm) and positions_mm[b] else None
        res = fit_gse_multi(f0[b], kext[b], kap[b], positions_mm=pos, cancel=cancel, **kw)
        branches.append(dict(index=b, f_hz=f0[b], kappa=kap[b], kext=kext[b], fit=res))
    coupling = []
    notes = []
    for b in range(n_gse - 1):
        split = f0[b + 1] - f0[b]
        if not np.any(np.isfinite(split)):
            continue
        j = int(np.nanargmin(split))
        coupling.append(dict(pair=(b, b + 1), index=j, split_mhz=float(split[j] / 1e6),
                             kappa_lo=float(kap[b, j]), kappa_hi=float(kap[b + 1, j]),
                             kext_lo=float(kext[b, j]), kext_hi=float(kext[b + 1, j])))
    if n_gse > 1:
        notes.append("相鄰 GSE 的最小頻率分裂 2g 反映相干耦合；分裂處兩支線寬一寬一窄則有耗散（集體輻射）耦合的跡象。"
                     "這是唯象指標，完整的巢狀／交織 GSE 耦合模型還沒做。")
    verdicts = [br["fit"].verdict for br in branches]
    verdict = verdicts[0] if n_gse == 1 else "；".join(f"GSE {b + 1}：{v}" for b, v in enumerate(verdicts))
    _frac, quality = fit_quality(fits, min_r2)
    notes.extend(quality)
    return MultiGSEResult(branches, coupling, verdict, notes)


# ---------------------------------------------------------------------------------------------------------------
# combined analyses
# ---------------------------------------------------------------------------------------------------------------
@dataclass
class ComboResult:
    parts: dict                      # name → result (GapResult / MultiGSEResult / BICResult)
    checks: list[dict]               # each: text, level ("ok" | "warn" | "info")
    notes: list[str]


def _in_bands(f_hz, bands):
    return any(b["lo_hz"] <= f_hz <= b["hi_hz"] for b in bands)


def combine(gap: GapResult | None = None, gse: MultiGSEResult | None = None, bic: BICResult | None = None) -> ComboResult:
    """Cross-checks between whichever analyses were run on the same calibrated data (any subset of two or more)."""
    parts = {k: v for k, v in (("gap", gap), ("gse", gse), ("bic", bic)) if v is not None}
    checks: list[dict] = []
    if gap is not None and bic is not None and bic.candidate is not None:
        fc = bic.candidate["f_hz"]
        if _in_bands(fc, gap.bands):
            checks.append(dict(level="warn", text=f"暗態候選 {fc / 1e9:.6g} GHz 位於阻帶內：沒有可傳播的連續譜，"
                                                  "應歸為「帶隙內束縛態候選」，不是 BIC。"))
        else:
            checks.append(dict(level="ok", text=f"暗態候選 {fc / 1e9:.6g} GHz 位於傳播頻帶：符合「連續譜中的束縛態」（BIC 候選）。"))
    if gap is not None and gse is not None and gap.bands:
        for br in gse.branches:
            f, k = br["f_hz"], br["kext"]
            ok = np.isfinite(f) & np.isfinite(k)
            inside = np.array([_in_bands(v, gap.bands) for v in f]) & ok
            outside = ok & ~inside
            if inside.sum() >= 2 and outside.sum() >= 2:
                ratio = float(np.mean(k[inside]) / max(np.mean(k[outside]), 1e-12))
                level = "ok" if ratio < 0.3 else "info"
                checks.append(dict(level=level, text=f"GSE {br['index'] + 1}：阻帶內平均輻射線寬是阻帶外的 {ratio:.0%}"
                                   + ("（輻射被帶隙抑制）。" if ratio < 0.3 else "（沒有明顯抑制）。")))
            elif inside.sum() < 2:
                checks.append(dict(level="info", text=f"GSE {br['index'] + 1}：阻帶內沒有足夠的可用共振點（共振不在阻帶內，"
                                                      "或被帶隙抑制到擬合不出來），無法比較帶隙對輻射的抑制。"))
    if gse is not None and bic is not None and bic.candidate is not None:
        fc = bic.candidate["f_hz"]
        for br in gse.branches:
            fit = br["fit"]
            if not fit.points or fit.n_points < 2:
                continue
            grid = np.linspace(np.nanmin(fit.f_hz), np.nanmax(fit.f_hz), 4000)
            model = fit.model(grid)
            zeros = grid[(model < 0.1 * np.max(model))]
            if zeros.size and np.min(np.abs(zeros - fc)) < 0.02 * np.ptp(grid):
                checks.append(dict(level="ok", text=f"暗態候選靠近 GSE {br['index'] + 1} 的干涉相消頻率：可能是多點干涉造成的暗態。"))
    bloch = getattr(gap, "bloch", None) if gap is not None else None
    coupled = getattr(gse, "coupled", None) if gse is not None else None
    if bloch is not None and gap.bands:
        hit = sum(any(g["lo_hz"] <= (b["lo_hz"] + b["hi_hz"]) / 2 <= g["hi_hz"] for g in bloch.gaps) for b in gap.bands)
        checks.append(dict(level="ok" if hit == len(gap.bands) else "warn",
                           text=f"Bloch 單胞模型的禁帶涵蓋 {hit}/{len(gap.bands)} 個量測阻帶的中心。"))
    if coupled is not None and coupled.crossing:
        fx = coupled.crossing["f_hz"]
        bands = (bloch.gaps if bloch is not None else []) or (gap.bands if gap is not None else [])
        if bands:
            inside = _in_bands(fx, bands)
            checks.append(dict(level="info", text=f"GSE 耦合的交叉頻率 {fx / 1e9:.6g} GHz "
                               + ("位於禁帶內：波導不傳播，波導媒介的 g 與 Γ_coll 不適用（應改看帶隙束縛態的交互作用）。"
                                  if inside else "位於傳播頻帶：波導媒介耦合模型適用。")))
    if coupled is not None and bic is not None and bic.candidate is not None and coupled.at_crossing:
        g = abs(coupled.at_crossing["g"].get((0, 1), 0.0))
        if g > 0 and max(abs(v) for v in coupled.at_crossing["gamma"][:2]) < 0.1 * g:
            checks.append(dict(level="info", text="耦合模型在交叉處各自的輻射寬度近乎零而 g 仍在：暗態候選可能來自巨原子干涉"
                                                  "（無退相干交互作用）。"))
    notes = []
    if len(parts) < 2:
        notes.append("組合分析至少要兩項。")
    if not checks and len(parts) >= 2:
        notes.append("這個組合目前沒有可以交叉檢查的結果（例如沒有阻帶或沒有候選）。")
    return ComboResult(parts, checks, notes)
