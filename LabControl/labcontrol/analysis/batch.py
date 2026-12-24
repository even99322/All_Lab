"""整批分析：一個量測檔的每一點各擬合一次，看結果隨掃描軸（電流、泵浦功率、高度…）怎麼變。

    方法         用在哪種資料      每一點得到
    decay        時域波形          尾巴的 τ、κ/2π、Δ；兩個模態時的分裂（core/ringdown.py）
    pulse        時域波形          從脈衝形狀算出的兩個零點與相距（core/pulse_response.py）
    zeros        S21               複數擬合的兩個零點、兩個極點與相距（analysis/zeros.py）；可以先扣循環器漏訊（analysis/leak.py）
    four         四個 S 參數        同調輸入最多吸收多少、要用什麼輸入、det S 的兩個零點（analysis/four_s.py）
    comb         頻譜              頻率梳的間隔、根數、總功率（core/spectrum.py）

另外兩件事：
    power_law    分裂對泵浦功率擬合 A·P^n，跟 1/4 比（泵浦誘發模態的分裂 ∝ P^(1/4)）
    changes      同一個檔對功率最低的那一點、或兩個檔（來回掃描）相同設定的兩點，差多少個雜訊

算不出來的點填 NaN 並寫原因，不會拿別點的值補。誤差只算雜訊：漏訊、背景沒扣乾淨造成的偏移不在裡面。頻率、時間都用 SI，顯示的單位在 Column 裡。
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..core import pulse_response, ringdown, spectrum
from ..core import waveform as wf
from ..core.errors import LabControlError
from ..data.dataset import AxisSpec, ChannelSpec, Dataset, PointRecord
from . import four_s, zeros
from .leak import LeakCal, LeakError

METHODS = {"decay": "衰減（τ、分裂）", "pulse": "脈衝判讀（零點）", "zeros": "零點／極點", "comb": "頻率梳", "four": "四個 S 參數（吸收、輸入）"}
NAN = float("nan")


class BatchFailed(LabControlError):
    pass


@dataclass
class Column:
    key: str
    label: str
    unit: str = ""                     # 顯示單位
    scale: float = 1.0                 # SI × scale = 顯示
    values: List[float] = field(default_factory=list)
    errors: List[float] = field(default_factory=list)

    def shown(self) -> Tuple[np.ndarray, np.ndarray]:
        return np.asarray(self.values, float) * self.scale, np.asarray(self.errors, float) * self.scale

    @property
    def title(self) -> str:
        return f"{self.label} ({self.unit})" if self.unit else self.label


@dataclass
class Table:
    method: str
    channel: str
    axes: List[AxisSpec]
    setpoints: List[Dict[str, float]] = field(default_factory=list)          # 每一列（SI）
    columns: List[Column] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)                           # 每一列：判讀或算不出來的原因
    fits: List[Any] = field(default_factory=list)                            # 每一列的擬合：(x, 量到的, 擬合的) 或 None

    def col(self, key: str) -> Column:
        return next(c for c in self.columns if c.key == key)

    def axis(self, name: str) -> AxisSpec:
        return next(a for a in self.axes if a.name == name)

    def x(self, axis: str) -> np.ndarray:
        """橫軸（顯示單位）。"""
        return np.array([s[axis] for s in self.setpoints], float) * self.axis(axis).display_scale

    def groups(self, axis: str) -> List[Tuple[str, List[int]]]:
        """其他軸固定時的每一條線：[(說明, 列的索引)…]，照 axis 由小到大。"""
        out: Dict[Tuple, List[int]] = {}
        others = [a for a in self.axes if a.name != axis]
        for i, s in enumerate(self.setpoints):
            out.setdefault(tuple(s[a.name] for a in others), []).append(i)
        return [("、".join(f"{a.name} = {v * a.display_scale:.6g} {a.display_unit or a.unit}".rstrip() for a, v in zip(others, k)),
                 sorted(rows, key=lambda i: self.setpoints[i][axis])) for k, rows in out.items()]


# ---- 每一種方法的欄位 ------------------------------------------------------------------------------
_MHZ, _NS, _GHZ = ("MHz", 1e-6), ("ns", 1e9), ("GHz", 1e-9)
_COLS: Dict[str, Tuple[Tuple[str, str, Tuple[str, float]], ...]] = {
    "decay": (("tau", "τ（振幅）", _NS), ("kappa", "κ/2π", _MHZ), ("delta", "共振 − 載波", _MHZ),
              ("split", "分裂", _MHZ), ("tau2", "τ（第二個模態）", _NS), ("delta2", "共振 − 載波（第二個模態）", _MHZ), ("r2", "R²", ("", 1.0))),
    "pulse": (("gap", "零點相距", _MHZ), ("gap_max", "零點相距上限", _MHZ), ("z1_re", "零點 1", _MHZ), ("z1_im", "零點 1 虛部", _MHZ),
              ("z2_re", "零點 2", _MHZ), ("z2_im", "零點 2 虛部", _MHZ), ("s0", "載波上的 |S|", ("dB", 1.0))),
    "zeros": (("gap", "零點相距", _MHZ), ("gap_max", "零點相距上限", _MHZ), ("center", "零點中心", _GHZ), ("center_im", "零點中心虛部", _MHZ),
              ("z1_re", "零點 1", _GHZ), ("z1_im", "零點 1 虛部", _MHZ), ("z2_re", "零點 2", _GHZ), ("z2_im", "零點 2 虛部", _MHZ),
              ("pole_gap", "極點相距", _MHZ), ("p1_re", "極點 1", _GHZ), ("p1_im", "極點 1 虛部", _MHZ),
              ("p2_re", "極點 2", _GHZ), ("p2_im", "極點 2 虛部", _MHZ),
              ("dip_f", "谷底頻率", _GHZ), ("dip_db", "谷底 |S21|", ("dB", 1.0)), ("resid", "擬合殘差 ÷ |S|", ("%", 100.0))),
    "comb": (("spacing", "梳齒間隔", _MHZ), ("teeth", "梳齒根數", ("", 1.0)), ("top_f", "最強譜線", _GHZ), ("top_dbm", "最強譜線功率", ("dBm", 1.0)),
             ("total_dbm", "總功率", ("dBm", 1.0)), ("floor_dbm", "雜訊底", ("dBm", 1.0))),
    "four": (("absorb", "同調輸入最多吸收", ("%", 100.0)), ("best_f", "吸收最多的頻率", _GHZ), ("left_db", "出來的剩", ("dB", 1.0)),
             ("ratio", "輸入功率比（port 編號大 ÷ 小）", ("dB", 1.0)), ("phase", "輸入相位差（port 編號大 − 小）", ("°", 1.0)),
             ("one_a", "只從編號小的 port 吸收", ("%", 100.0)), ("one_b", "只從編號大的 port 吸收", ("%", 100.0)),
             ("gap", "det S 零點相距", _MHZ), ("gap_max", "det S 零點相距上限", _MHZ),
             ("center", "det S 零點中心", _GHZ), ("center_im", "det S 零點中心虛部", _MHZ)),
}


def methods_for(ch: ChannelSpec, names: Sequence[str] = ()) -> List[str]:
    """這個通道能用哪些方法。names：檔裡全部的通道（湊得齊四個 S 參數時多一種）。"""
    if not ch.vector or ch.x_values is None:
        return []
    if ch.x_unit == "s":
        return ["decay", "pulse"]
    if ch.unit == "sqrt(mW)":
        return ["comb"]
    if ch.x_unit != "Hz" or not ch.complex:
        return []
    return ["zeros"] + (["four"] if _pair(ch.name, names) else [])


def _pair(channel: str, names: Sequence[str]) -> Optional[Tuple[int, int]]:
    """這個通道屬於哪一組湊得齊四個 S 參數的 port。"""
    return next((p for p in four_s.pairs(names) if channel.upper() in four_s.names_of(p)), None)


def setting(ds: Dataset, rec: PointRecord, source: str, key: str) -> Any:
    """量這一點時儀器的設定（SI）：有掃描它就用掃描值，不然用量測開始時記下的。"""
    for a in ds.axes:
        if a.target == f"{source}.{key}":
            return rec.setpoints[a.name]
    p = (((ds.metadata.get("snapshot") or {}).get(source) or {}).get("parameters") or {}).get(key)
    return p.get("value") if isinstance(p, dict) else p


# ---- 一點 --------------------------------------------------------------------------------------
def _decay(t: np.ndarray, z: np.ndarray, pulse_s: Optional[float], model: str):
    t0 = ringdown.tail_start(t, z, pulse_s)
    r = ringdown.best(t, z, t0, float(t[-1]), model)
    v: Dict[str, Tuple[float, float]] = {"r2": (r.r2, NAN)}
    if isinstance(r, ringdown.TwoModes):
        for k, i in (("", 0), ("2", 1)):
            v[f"tau{k}"], v[f"delta{k}"] = (r.tau[i], r.tau_err[i]), (r.delta[i], r.delta_err[i])
        if not r.merged:
            v["split"] = (r.split, r.split_err)
        note = "兩個模態分不開（A + Bt 的形狀）" if r.merged else "兩個模態"
    else:
        v["tau"], v["delta"] = (r.tau, r.tau_err), (r.delta, r.delta_err)
        note = "一個模態"
    tau, e = v["tau"]
    v["kappa"] = (1 / (math.pi * tau), e / (math.pi * tau ** 2))
    fit = np.where((t >= r.t0) & (t <= r.t1), r.curve(t), np.nan)
    return v, note, (t, z, fit)


def _pulse(t: np.ndarray, z: np.ndarray, env: np.ndarray, ref: Optional[np.ndarray]):
    r = pulse_response.analyze(t, z, env, ref)
    v: Dict[str, Tuple[float, float]] = {"gap_max": (r.gap_max, NAN)}
    if r.resolved:
        v["gap"] = (r.gap, r.gap_err)
    if r.referenced:
        v["s0"] = (r.s0, NAN)
    for i, (z0, e) in enumerate(zip(r.zeros, r.zero_err), 1):
        v[f"z{i}_re"], v[f"z{i}_im"] = (z0.real, e), (z0.imag, e)
    return v, pulse_response.verdict(r), (r.f, r.s, r.fit if r.fit is not None else np.full(r.f.size, np.nan))


def _zeros(f: np.ndarray, s: np.ndarray):
    r = zeros.fit_zeros(f, s)
    v: Dict[str, Tuple[float, float]] = {"center": (r.center.real, r.center_err[0]), "center_im": (r.center.imag, r.center_err[1]),
                                         "resid": (r.residual, NAN), "dip_f": (r.dip[0], NAN), "dip_db": (r.dip[1], NAN)}
    for name, roots in (("z", r.zeros), ("p", r.poles)):
        for i, z in enumerate(roots, 1):
            e = r.zero_err if name == "z" else NAN
            v[f"{name}{i}_re"], v[f"{name}{i}_im"] = (z.real, e), (z.imag, e)
    if not r.single:
        v["gap"], v["gap_max"] = (r.gap, r.gap_err), (r.gap_max, NAN)
        v["pole_gap"] = (abs(r.poles[0] - r.poles[1]), NAN)
    return v, r.verdict() + (f"；{r.bad}" if r.bad else ""), (f, s, r.fit)


def _four(f: np.ndarray, data: Dict[str, np.ndarray], pair: Tuple[int, int], half: Optional[float]):
    r = four_s.analyze(f, data, pair, half, names=(four_s.DET,))
    i = r.best
    v: Dict[str, Tuple[float, float]] = {
        "absorb": (r.absorbed, NAN), "best_f": (float(f[i]), NAN), "left_db": (10 * math.log10(max(float(r.out_min[i]), 1e-15)), NAN),
        "ratio": (float(r.ratio_db[i]), NAN), "phase": (float(r.phase_deg[i]), NAN),
        "one_a": (float(r.single[0][i]), NAN), "one_b": (float(r.single[1][i]), NAN)}
    z = r.fits.get(four_s.DET)
    note = f"det S：{r.failed.get(four_s.DET, '')}"
    if z is not None:
        v["center"], v["center_im"] = (z.center.real, z.center_err[0]), (z.center.imag, z.center_err[1])
        if not z.single:
            v["gap"], v["gap_max"] = (z.gap, z.gap_err), (z.gap_max, NAN)
        note = f"det S {z.verdict()}" + (f"；{z.bad}" if z.bad else "")
    if r.gain:
        note += "；出來的功率比進去的多，VNA 沒有做雙埠校正"
    return v, note, (f, r.det, z.fit if z is not None and z.fit.size == f.size else np.full(f.size, np.nan))


def _comb(f: np.ndarray, z: np.ndarray, rbw: float, averages: int):
    mw = np.abs(z) ** 2
    c = spectrum.find_comb(f, mw, rbw, averages)

    def dbm(p: float) -> float:
        return 10 * math.log10(max(p, 1e-30))
    v: Dict[str, Tuple[float, float]] = {"teeth": (float(len(c.teeth)), NAN), "floor_dbm": (dbm(c.floor), NAN),
                                         "total_dbm": (dbm(sum(p for _f, p in c.lines)), NAN) if c.lines else (NAN, NAN)}
    if c.lines:
        v["top_f"], v["top_dbm"] = (c.strongest[0], NAN), (dbm(c.strongest[1]), NAN)
    if c.is_comb:
        v["spacing"] = (c.spacing, c.spacing_err)
    return v, spectrum.summary(c)[0], (f, z, np.full(f.size, np.nan))


# ---- 整個檔 --------------------------------------------------------------------------------------
def _match(ref: Dataset, channel: str, rec: PointRecord, k: int, x: np.ndarray) -> np.ndarray:
    """參考檔裡對應這一點的那一條：只有一條 → 都用它；不然找共同的軸最接近的。"""
    ch = ref.channel(channel) if any(c.name == channel for c in ref.channels) else next(
        (c for c in ref.channels if c.x_unit == "s"), None)
    if ch is None or ch.x_values is None or np.shape(ch.x_values) != np.shape(x) or not np.allclose(ch.x_values, x):
        raise BatchFailed("參考檔的橫軸跟這個檔不一樣：要用同樣的設定量")
    if not ref.records:
        raise BatchFailed("參考檔沒有資料")
    if len(ref.records) == 1:
        return np.asarray(ref.records[0].data[ch.name])
    names = [a.name for a in ref.axes if a.name in rec.setpoints]
    if not names:
        return np.mean([np.asarray(r.data[ch.name]) for r in ref.records], axis=0)
    span = {a.name: float(np.ptp(a.values)) or 1.0 for a in ref.axes}
    r = min(ref.records, key=lambda r: sum(((r.setpoints[n] - rec.setpoints[n]) / span[n]) ** 2 for n in names))
    return np.asarray(r.data[ch.name])


def analyze(ds: Dataset, channel: str, method: str, model: str = "auto", band: Optional[Tuple[float, float]] = None,
            follow: Optional[float] = None, ref: Optional[Dataset] = None, leak: Optional[LeakCal] = None,
            progress: Optional[Callable[[int, int], bool]] = None) -> Table:
    """每一點各算一次。

    band：只用這段頻率（Hz）；follow：只用谷底左右各這麼寬（Hz，共振隨磁場移動時用）。ref：沒有 YIG 的檔（時域：相減／當參考）。
    leak：循環器漏訊校正（只對它校正的那個 S 參數，擬合前先扣）。
    progress(做完幾點, 共幾點) 回傳 False → 停下來，傳回已經算好的部分。
    """
    ch = ds.channel(channel)
    names = [c.name for c in ds.channels]
    if method not in methods_for(ch, names):
        raise BatchFailed(f"{channel} 不能用「{METHODS.get(method, method)}」" + ("：檔裡沒有同一組 port 的四個 S 參數" if method == "four" else ""))
    if leak is not None and method == "zeros" and leak.parameter.upper() != channel.upper():
        raise BatchFailed(f"這份漏訊校正是量 {leak.parameter} 的，不能用在 {channel}")
    out = Table(method, channel, list(ds.axes))
    out.columns = [Column(k, label, u, s) for k, label, (u, s) in _COLS[method]]
    x = np.asarray(ch.x_values, float)
    try:
        terms = leak.terms(x) if leak is not None and method == "zeros" else None
    except LeakError as e:
        raise BatchFailed(str(e)) from e
    for k, rec in enumerate(ds.records):
        if progress is not None and progress(k, len(ds.records)) is False:
            break
        z = np.asarray(rec.data[channel])
        got: Dict[str, Tuple[float, float]] = {}
        fit: Any = None
        try:
            if not np.isfinite(z).all():
                raise BatchFailed("這一點有缺資料（NaN）")
            get = lambda key: setting(ds, rec, ch.source, key)  # noqa: E731
            if method in ("decay", "pulse"):
                pulse_s = get("pulse_length")
                text = str(get("waveform") or "") or wf.DEFAULT
                r = _match(ref, channel, rec, k, x) if ref is not None else None
                env = wf.compile_waveform(text, float(pulse_s), 1 << 20) if pulse_s else None
                if method == "decay":
                    end = env.size / wf.FS if env is not None else None
                    got, note, fit = _decay(x, z - r if r is not None else z, end, model)
                elif env is None:
                    raise BatchFailed("檔案裡沒有記送出的波形，不能判讀")
                else:
                    got, note, fit = _pulse(x, z, env, r)
            elif method == "comb":
                rbw = float(get("rbw") or 1.5 * (x[1] - x[0]))
                got, note, fit = _comb(x, z, rbw, int(get("spec_averages") or 1))
            elif method == "four":
                pair = _pair(channel, names)
                got, note, fit = _four(x, {n: np.asarray(rec.data[n]) for n in names if n.upper() in four_s.names_of(pair)}, pair, follow)
            else:
                z = terms.apply(z) if terms is not None else z
                on = np.ones(x.size, bool) if band is None else (x >= min(band)) & (x <= max(band))
                if follow and on.any():
                    f0 = x[on][int(np.argmin(np.abs(z[on])))]
                    on &= np.abs(x - f0) <= follow
                got, note, fit = _zeros(x[on], z[on])
        except LabControlError as e:
            note = f"⚠ {e}"
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as e:
            note = f"⚠ 算不出來：{e}"
        out.setpoints.append(dict(rec.setpoints))
        out.notes.append(note)
        out.fits.append(fit)
        for c in out.columns:
            v, e = got.get(c.key, (NAN, NAN))
            c.values.append(float(v))
            c.errors.append(float(e))
    return out


def write_csv(path: str | Path, t: Table) -> Path:
    """第一列是欄名（含單位），誤差在每個量的右邊一欄；Excel 直接開中文不會亂碼。"""
    cols = [c for c in t.columns if np.isfinite(c.values).any()]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        head = [f"{a.name} ({a.display_unit or a.unit})" if a.display_unit or a.unit else a.name for a in t.axes]
        for c in cols:
            head += [c.title] + ([f"{c.label} 誤差" + (f" ({c.unit})" if c.unit else "")] if np.isfinite(c.errors).any() else [])
        w.writerow(head + ["說明"])
        for i, s in enumerate(t.setpoints):
            row = [f"{s[a.name] * a.display_scale:.10g}" for a in t.axes]
            for c in cols:
                v, e = c.shown()
                row.append(f"{v[i]:.10g}" if np.isfinite(v[i]) else "")
                if np.isfinite(c.errors).any():
                    row.append(f"{e[i]:.4g}" if np.isfinite(e[i]) else "")
            w.writerow(row + [t.notes[i]])
    return Path(path)


# ---- 分裂 ∝ P^n --------------------------------------------------------------------------------
@dataclass
class PowerLaw:
    n: float
    n_err: float
    amp: float                         # P = 1 mW 時的值（跟 y 同單位）
    used: int
    chi2: float                        # 每個自由度；遠大於 1 → 不是單純的 P^n
    p: np.ndarray                      # 用到的功率（mW）

    def curve(self, p_mw: np.ndarray) -> np.ndarray:
        return self.amp * np.asarray(p_mw, float) ** self.n


def to_mw(x: Sequence[float], unit: str) -> np.ndarray:
    x = np.asarray(x, float)
    u = unit.strip()
    if u.lower() == "dbm":
        return 10 ** (x / 10)
    for name, k in (("W", 1e3), ("mW", 1.0), ("µW", 1e-3), ("uW", 1e-3), ("nW", 1e-6)):
        if u == name:
            return x * k
    raise BatchFailed(f"橫軸的單位「{unit}」不是功率：要掃描功率（dBm）才能擬合 P^n")


def power_law(p_mw: Sequence[float], y: Sequence[float], err: Optional[Sequence[float]] = None) -> PowerLaw:
    """log y = log A + n·log P 的加權直線擬合。err：y 的標準誤差（沒有 → 每點一樣重）。"""
    p, y = np.asarray(p_mw, float), np.asarray(y, float)
    e = np.asarray(err, float) if err is not None else np.full(y.size, NAN)
    ok = np.isfinite(p) & np.isfinite(y) & (p > 0) & (y > 0)
    known = ok & np.isfinite(e) & (e > 0)
    weighted = known.sum() >= 3
    ok = known if weighted else ok
    if ok.sum() < 3 or np.unique(p[ok]).size < 3:
        raise BatchFailed(f"只有 {int(ok.sum())} 個點分得出分裂，至少要 3 個不同的功率")
    lx, ly = np.log(p[ok]), np.log(y[ok])
    s = np.maximum(e[ok] / y[ok], 1e-3) if weighted else np.ones(int(ok.sum()))
    A = np.stack([np.ones(lx.size), lx], axis=1) / s[:, None]
    C = np.linalg.inv(A.T @ A)
    a, n = C @ (A.T @ (ly / s))
    dof = lx.size - 2
    chi2 = float(np.sum(((ly - a - n * lx) / s) ** 2)) / dof
    k = chi2 if not weighted else max(chi2, 1.0)                     # 散布比誤差大：誤差跟著放大
    return PowerLaw(float(n), float(math.sqrt(C[1, 1] * k)), float(math.exp(a)), int(ok.sum()), chi2 if weighted else NAN, p[ok])


def power_text(r: PowerLaw, target: float = 0.25) -> str:
    off = abs(r.n - target) / r.n_err if r.n_err > 0 else float("inf")
    says = f"跟 {target:g} 一致" if off < 2 else f"跟 {target:g} 差 {off:.1f} 個標準誤差"
    more = "；各點離直線比誤差大很多，不是單純的 P^n（功率範圍太寬、接近門檻或混到別的模態）" if r.chi2 > 5 else ""
    decades = math.log10(r.p.max() / r.p.min())
    narrow = f"；功率只跨 {10 * decades:.0f} dB，範圍越寬越準" if decades < 1 else ""
    dec = min(5, max(2, 1 - math.floor(math.log10(r.n_err)))) if r.n_err > 0 else 3
    return f"∝ P^n，n = {r.n:.{dec}f} ± {r.n_err:.{dec}f}（{r.used} 點），{says}{more}{narrow}"


# ---- 功率、來回掃描有沒有改變 --------------------------------------------------------------------------
@dataclass
class Change:
    setpoints: Dict[str, float]
    other: Dict[str, float]            # 跟哪一點比（同一個檔時）
    sigma: float                       # 差了幾個雜訊（1 = 只有雜訊）
    percent: float                     # 差的大小 ÷ |S|（%）
    worst_x: float                     # 差最多的地方（橫軸，SI）

    @property
    def changed(self) -> bool:
        return self.sigma > 2.0 and self.percent > 0.5


def noise_of(z: np.ndarray) -> float:
    """相鄰點的二次差估出的雜訊（複數的標準差）：平滑的訊號不會算進去。"""
    d = np.diff(np.asarray(z), 2)
    return float(np.sqrt(np.median(np.abs(d) ** 2) / math.log(2) / 6)) if d.size else 0.0


def _diff(x: np.ndarray, a: np.ndarray, b: np.ndarray) -> Tuple[float, float, float]:
    d = b - a
    rms = float(np.sqrt(np.mean(np.abs(d) ** 2)))
    base = math.hypot(noise_of(a), noise_of(b))
    size = float(np.sqrt(np.mean(np.abs(a) ** 2))) or 1e-30
    return rms / max(base, 1e-9 * size), 100 * rms / size, float(x[int(np.argmax(np.abs(d)))])


def changes(ds: Dataset, channel: str, axis: str) -> List[Change]:
    """同一個檔：其他軸相同時，每一點跟 axis 最小（功率最低）的那一點比。"""
    ch = ds.channel(channel)
    x = np.asarray(ch.x_values, float)
    others = [a.name for a in ds.axes if a.name != axis]
    rows: Dict[Tuple, List[PointRecord]] = {}
    for r in ds.records:
        rows.setdefault(tuple(r.setpoints[n] for n in others), []).append(r)
    out = []
    for recs in rows.values():
        first = min(recs, key=lambda r: r.setpoints[axis])
        out += [Change(dict(r.setpoints), dict(first.setpoints), *_diff(x, np.asarray(first.data[channel]), np.asarray(r.data[channel])))
                for r in recs if r is not first]
    if not out:
        raise BatchFailed(f"{axis} 只有一個值，沒有東西可以比")
    return out


def compare(a: Dataset, b: Dataset, channel: str) -> List[Change]:
    """兩個檔（例如電流往上掃、往下掃）：設定相同的兩點互相比。"""
    ca, cb = a.channel(channel), b.channel(channel)
    x = np.asarray(ca.x_values, float)
    if np.shape(cb.x_values) != x.shape or not np.allclose(cb.x_values, x):
        raise BatchFailed("兩個檔的橫軸不一樣：要用同樣的設定量")
    names = [n.name for n in a.axes if any(m.name == n.name for m in b.axes)]
    if not names:
        raise BatchFailed("兩個檔沒有共同的掃描軸")
    tol = {}
    for n in names:
        v = np.unique(next(q for q in a.axes if q.name == n).values)
        tol[n] = 0.1 * float(np.min(np.diff(v))) if v.size > 1 else max(1e-12, 1e-6 * abs(float(v[0])))
    out = []
    for r in a.records:
        q = min(b.records, key=lambda q: sum(abs(q.setpoints[n] - r.setpoints[n]) / tol[n] for n in names), default=None)
        if q is None or any(abs(q.setpoints[n] - r.setpoints[n]) > tol[n] for n in names):
            continue
        out.append(Change(dict(r.setpoints), dict(q.setpoints), *_diff(x, np.asarray(r.data[channel]), np.asarray(q.data[channel]))))
    if not out:
        raise BatchFailed("兩個檔沒有設定相同的點")
    return out


def change_text(rows: Sequence[Change], what: str) -> str:
    bad = [c for c in rows if c.changed]
    if not bad:
        return f"{what}：{len(rows)} 點都沒有超過雜訊的變化"
    w = max(bad, key=lambda c: c.percent)
    return f"{what}：{len(bad)} / {len(rows)} 點變了，最多差 {w.percent:.2g} %（雜訊的 {w.sigma:.3g} 倍）"
