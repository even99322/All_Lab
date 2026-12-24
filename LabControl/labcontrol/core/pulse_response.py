"""脈衝判讀：送出的波形 x(t) 與收到的波形 y(t) → 這段頻率的 S(f)、載波附近的零點。

脈衝期間的回波看的是 S 的**零點**（脈衝結束後的尾巴看的是極點，見 core/ringdown.py）。在零點附近
S(f) ≈ s0 + s1·δ + s2·δ²（δ = 相對載波的頻率），送平滑的脈衝時

    單零點：y ∝ x 的一次微分 → 高斯回來 2 瓣，線性上升剩固定一截
    雙零點：y ∝ x 的二次微分 → 高斯回來 3 瓣，線性上升歸零

所以「幾瓣」只是 s0、s1、s2 誰最大。這裡直接算出 S(f) = Y/X，再用有理式擬合出最近的兩個零點與誤差。

x(t) 有兩種來源：
  * 參考波形（磁場移開、沒有 YIG 時量的那一條）：線路的增益、延遲、濾波都已經包含在裡面 → 最準；
  * 沒有參考：用設定的脈衝波形，延遲另外找，線路的複數增益不知道 → 看得到零點，看不到絕對大小。
循環器的漏訊沒有扣掉時，算出來的是「漏訊＋反射」的零點，不是 YIG 的（見說明「時域」）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

from .errors import LabControlError
from .waveform import FS


#: 沒有參考波形時，送出 → 收到的一般延遲（儀器內部約 224 ns，手冊 4.2；線路每 10 m 再加約 50 ns）
DELAY = 0.224e-6
#: 脈衝結束後至少還要記多久（s）：尾巴切掉的話，零點會被算歪
TAIL = 0.3e-6
#: 零點那個頻率的 |S| 至少要比這段頻率的最大值低這麼多，才算「有零點」（淺的是擬合雜訊生出來的，零點旁邊剛好有極點抵消）
DIP = 0.8


class ResponseFailed(LabControlError):
    pass


@dataclass
class Response:
    f: np.ndarray                      # 相對載波（Hz），由小到大，只有脈衝頻譜夠強的那一段
    s: np.ndarray                      # S(f) = 收到 ÷ 送出（有參考：÷ 參考）
    err: np.ndarray                    # 每一點的標準誤差（只算雜訊）
    delay: float                       # 送出 → 收到（s）；有參考 → 0
    referenced: bool
    lobes: int                         # 回波有幾瓣
    zeros: List[complex] = field(default_factory=list)       # 最近的零點（Hz，相對載波；實部由小到大）
    zero_err: List[float] = field(default_factory=list)      # 每個零點的誤差（Hz）
    gap: float = float("nan")          # |z1 − z2|
    gap_err: float = float("nan")
    gap_max: float = float("nan")      # 相距的上限（分不開時看這個）
    resolved: bool = False             # 兩個零點確定分開
    fit: Optional[np.ndarray] = None   # 擬合的 S(f)

    @property
    def s0(self) -> float:
        """載波上的 |S|（dB）。"""
        v = np.interp(0.0, self.f, np.abs(self.fit if self.fit is not None else self.s))
        return 20 * math.log10(max(float(v), 1e-15))


def envelope_on(t: np.ndarray, env: np.ndarray, delay: float = 0.0) -> np.ndarray:
    """脈衝的取樣點（2 GSa/s）→ 記錄的時間軸上（跟儀器一樣每格取平均）。"""
    t = np.asarray(t, float)
    m = max(1, int(round((t[1] - t[0]) * FS))) if t.size > 1 else 1
    e = np.asarray(env, complex)
    k = (t - delay) * FS - (m - 1) / 2                      # 每格第一個取樣點是脈衝的第幾點
    c = np.concatenate([[0], np.cumsum(e)])
    grid = np.arange(c.size, dtype=float)

    def upto(u: np.ndarray) -> np.ndarray:
        u = np.clip(u, 0, e.size)
        return np.interp(u, grid, c.real) + 1j * np.interp(u, grid, c.imag)
    return (upto(k + m) - upto(k)) / m


def count_lobes(z: np.ndarray, noise: float = 0.0) -> int:
    """|z| 有幾個分開的峰：峰與峰之間要掉到兩邊較小那個的一半以下，峰要大過雜訊 5 倍、大過最高峰的 8%。"""
    a = np.abs(np.asarray(z))
    if a.size < 5:
        return 0
    w = max(1, a.size // 200)
    a = np.convolve(a, np.ones(w) / w, "same")
    floor = max(5 * noise / math.sqrt(w), 0.08 * float(a.max()))
    n, peak, low = 0, 0.0, 0.0
    up = False
    for v in a:
        if not up:                                         # 找下一個峰：從谷底升起來
            low = min(low, v) if n else 0.0
            if v > floor and (n == 0 or v > 2 * low):
                up, peak = True, v
                n += 1
        elif v > peak:
            peak = v
        elif v < peak / 2:
            up, low = False, v
    return n


def _noise(z: np.ndarray, quiet: np.ndarray) -> float:
    """每一點的雜訊（複數的標準差）：優先用脈衝還沒到的那一段，沒有就看相鄰點的二次差。"""
    if int(quiet.sum()) >= 16:
        q = z[quiet]
        return float(np.sqrt(np.mean(np.abs(q - q.mean()) ** 2)))
    d = z[2:] - 2 * z[1:-1] + z[:-2]
    return float(np.median(np.abs(d)) / math.sqrt(6 * math.log(2))) if z.size > 8 else 0.0


def is_bell(env: np.ndarray) -> bool:
    """平滑、頭尾到 0、相位固定的單一波峰（高斯那一類）：只有這種數瓣數才有意義。"""
    e = np.asarray(env, complex)
    a = np.abs(e)
    if e.size < 16 or max(a[0], a[-1]) > 0.05 * a.max() or np.abs(np.diff(a)).max() > 0.05 * a.max():
        return False
    k = int(np.argmax(a))
    return bool(np.abs(e * np.conj(e[k]) / a[k] - a).max() < 0.02 * a.max() and (np.diff(a[:k + 1]) >= -1e-9).all()
                and (np.diff(a[k:]) <= 1e-9).all())


#: 試哪些次數（分子, 分母），由簡單到複雜；單埠一顆 YIG = (1, 1)、兩顆 = (2, 2)，窄的脈衝看不到遠的極點時次數會少
_ORDERS = ((0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (2, 2))


def _rational(f: np.ndarray, s: np.ndarray, w: np.ndarray, num: int, den: int):
    """s ≈ (a0 + a1 u + …)/(1 + b1 u + …)，加權的複數最小平方。→ (a, b, a 的協方差, χ²)

    先反覆修正分母（線性，不用起始值），再用高斯牛頓法把真正的殘差降到最小——只做前一步時雜訊會讓結果偏掉。"""
    P = np.stack([f ** k for k in range(num + 1)], axis=1).astype(complex)
    U = np.stack([f ** (k + 1) for k in range(den)], axis=1).astype(complex) if den else np.zeros((f.size, 0), complex)
    A = np.concatenate([P, -s[:, None] * U], axis=1)
    p = np.zeros(num + 1 + den, complex)

    def at(p: np.ndarray):
        d = 1 + U @ p[num + 1:]
        if not np.isfinite(d).all() or np.abs(d).min() < 1e-6:
            return None
        m = P @ p[:num + 1] / d
        return m, d, float(np.sum(np.abs((m - s) * w) ** 2))
    for _ in range(12):
        got = at(p)
        if got is None:
            return None
        g = w / np.abs(got[1])
        new, *_ = np.linalg.lstsq(A * g[:, None], s * g, rcond=None)
        done = np.abs(new - p).max() < 1e-9 * max(np.abs(new).max(), 1e-30)
        p = new
        if done or not den:
            break
    got = at(p)
    if got is None:
        return None
    for _ in range(30 if den else 1):
        m, d, chi = got
        J = np.concatenate([P / d[:, None], -(m / d)[:, None] * U], axis=1) * w[:, None]
        step, *_ = np.linalg.lstsq(J, (s - m) * w, rcond=None)
        for k in range(8):                                 # 步子太大就縮小
            nxt = at(p + step / 2 ** k)
            if nxt is not None and nxt[2] <= chi:
                break
        else:
            break
        p, small = p + step / 2 ** k, chi - nxt[2] < 1e-9 * chi
        got = nxt
        if small:
            break
    m, d, chi = got
    J = np.concatenate([P / d[:, None], -(m / d)[:, None] * U], axis=1) * w[:, None]
    cov = np.linalg.pinv(J.conj().T @ J) * max(chi / max(f.size - p.size, 1), 1e-300)
    return p[:num + 1], p[num + 1:], cov[:num + 1, :num + 1], chi


def _pick(u: np.ndarray, s: np.ndarray, w: np.ndarray, orders=_ORDERS, over: int = 1):
    """資料支持的最簡單的有理式。→ (bic, a, b, cov) 或 None。over：相鄰幾點其實是同一份資訊（補零造成的）。"""
    best, m = None, s.size
    for num, den in orders:
        k = num + 1 + den
        if m < k + 3:
            continue
        r = _rational(u, s, w, num, den)
        if r is None:
            continue
        a, b, cov, chi = r
        free = 2 * m / over
        bic = free * math.log(max(chi, 1e-300) / (2 * m)) + 2 * k * math.log(max(free, 2.0))
        if best is None or bic < best[0] - 6:
            best = (bic, a, b, cov * over)
    return best


def _deep_only(r: Response) -> Response:
    """拿掉「|S| 根本沒有凹下去」的零點；兩個拿掉一個時就沒有相距可說。"""
    a = np.abs(r.fit)
    keep = [i for i, z in enumerate(r.zeros) if np.interp(z.real, r.f, a) <= DIP * a.max()]
    if len(keep) < len(r.zeros):
        r.zeros, r.zero_err = [r.zeros[i] for i in keep], [r.zero_err[i] for i in keep]
        r.gap = r.gap_err = r.gap_max = float("nan")
        r.resolved = False
    return r


def analyze(t: np.ndarray, z: np.ndarray, env: np.ndarray, ref: Optional[np.ndarray] = None,
            band: float = 0.15) -> Response:
    """t、z：收到的波形；env：脈衝的取樣點（2 GSa/s）；ref：同樣設定、沒有樣品時量的波形。band：脈衝頻譜 ≥ 最大值這麼多的頻率才用。"""
    t, z = np.asarray(t, float), np.asarray(z, complex)
    if t.size < 32 or z.size != t.size:
        raise ResponseFailed("記錄太短，沒辦法判讀：記錄長度加長或時間解析度調細")
    if ref is not None and np.size(ref) != z.size:
        raise ResponseFailed("參考波形的點數跟現在不同：改過設定之後要重量參考")
    dt = (t[-1] - t[0]) / (t.size - 1)
    need = np.size(env) / FS + DELAY + TAIL
    if t[-1] < need:
        raise ResponseFailed(f"記錄太短，脈衝之後的尾巴被切掉了：記錄長度至少 {math.ceil(need * 1e7) / 10:g} µs")
    n = 1 << int(math.ceil(math.log2(t.size * 4)))
    f = np.fft.fftshift(np.fft.fftfreq(n, dt))
    x0 = np.asarray(ref, complex) if ref is not None else envelope_on(t, env, DELAY)
    X, Y = (np.fft.fftshift(np.fft.fft(v, n)) for v in (x0, z))
    on = np.abs(X) >= band * np.abs(X).max()
    i0 = int(np.argmin(np.abs(f)))
    if not on[i0]:
        raise ResponseFailed("送出的波形在載波上幾乎沒有能量，看不到載波附近的零點：換成高斯、線性上升或掃頻脈衝")
    lo, hi = i0, i0                                        # 只用包含載波、連續的那一段
    while lo > 0 and on[lo - 1]:
        lo -= 1
    while hi < n - 1 and on[hi + 1]:
        hi += 1
    over = max(1, int(math.ceil(3e-6 / (t.size * dt) - 1e-6)))     # 記錄短時頻率點太疏：取密一點，誤差照實際的資訊量算
    step = max(1, n // (t.size * over))                    # 補零讓相鄰點相關：擬合只用獨立的點
    F, X, Y = f[lo:hi + 1], X[lo:hi + 1], Y[lo:hi + 1]
    if F.size < 8 * step:
        raise ResponseFailed("這個脈衝的頻率範圍太窄，看不出零點：換成高斯、線性上升或掃頻脈衝（「編輯」→ 範本）")
    unit = float(np.abs(F).max())
    u = F[::step] / unit
    sig = _noise(z, t < np.interp(0.02, np.maximum.accumulate(np.abs(x0)) / np.abs(x0).max(), t) - 30e-9)

    def at(extra: float):
        """線路比 DELAY 再多 extra 秒時的 S(f)、誤差與擬合。"""
        S = Y / X * np.exp(2j * np.pi * F * extra)
        err = sig * math.sqrt(t.size) / np.abs(X) * (np.sqrt(1 + np.abs(S) ** 2) if ref is not None else 1)
        ss, ee = S[::step], err[::step]
        return S, err, _pick(u, ss, 1 / np.maximum(ee, 1e-3 * np.abs(ss).max()), over=over)
    extra = 0.0
    S, err, best = at(0.0)
    if ref is None and best is not None:                   # 延遲不知道：找擬合最好的（差不多好時選最接近一般值的）
        score = best[0]
        for d in np.arange(-0.10e-6, 0.2501e-6, 25e-9):
            got = at(float(d))
            if got[2] is not None and got[2][0] + (d / 50e-9) ** 2 * 4 < score:
                score, extra, (S, err, best) = got[2][0] + (d / 50e-9) ** 2 * 4, float(d), got
    out = Response(F, S, err, 0.0 if ref is not None else DELAY + extra, ref is not None,
                   count_lobes(z, sig) if is_bell(env) else 0)
    if best is None:
        return out
    _bic, a, b, C = best
    uu = F / unit
    out.fit = np.polyval(a[::-1], uu) / (1 + sum((b[k] * uu ** (k + 1) for k in range(b.size)), np.zeros(uu.size, complex)))
    if a.size == 2:                                        # 一個零點
        z0 = -a[0] / a[1]
        g = np.array([-1 / a[1], a[0] / a[1] ** 2])
        out.zeros, out.zero_err = [complex(z0) * unit], [math.sqrt(max((g @ C @ g.conj()).real, 0.0)) * unit]
        return _deep_only(out)
    if a.size < 3:
        return out
    r = np.roots(a[::-1])

    def spread(a: np.ndarray, C: np.ndarray) -> Tuple[complex, float]:
        """判別式與誤差。兩個零點快重合時，各自的誤差會爆掉：從判別式算相距才準。"""
        gd = np.array([-4 * a[2], 2 * a[1], -4 * a[0]])
        return a[1] ** 2 - 4 * a[2] * a[0], math.sqrt(max(float((gd @ C @ gd.conj()).real), 0.0))
    disc, e_disc = spread(a, C)
    gm = np.array([0, -1 / (2 * a[2]), a[1] / (2 * a[2] ** 2)])
    e_mid = math.sqrt(max(float((gm @ C @ gm.conj()).real), 0.0))
    gap = abs(np.sqrt(disc + 0j) / a[2])
    top = math.sqrt(abs(disc) + 3 * e_disc) / abs(a[2])    # 相距的上限
    out.resolved = bool(abs(disc) > 3.5 * e_disc)
    if out.resolved and b.size < 2:                        # 雜訊大時會選到太簡單的式子：完整的 2/2 也要說分得開才算
        full = _pick(u, S[::step], 1 / np.maximum(err[::step], 1e-3 * np.abs(S[::step]).max()), ((2, 2),), over)
        if full is not None:
            d2, e2 = spread(full[1], full[3][:3, :3])
            out.resolved = bool(abs(d2) > 3.5 * e2)
            top = max(top, math.sqrt(abs(d2) + 3 * e2) / abs(full[1][2]))
    e_gap = e_disc / (2 * math.sqrt(abs(disc)) * abs(a[2])) if out.resolved else top - gap
    with np.errstate(all="ignore"):
        dp = 2 * a[2] * r + a[1]
        G = np.stack([-(r ** k) / dp for k in range(3)], axis=1)
        e1 = np.sqrt(np.clip(np.einsum("ij,jk,ik->i", G, C, G.conj()).real, 0, None))
    e1 = np.minimum(np.where(np.isfinite(e1), e1, np.inf), math.hypot(e_mid, top / 2))
    o = np.argsort(r.real)
    out.zeros, out.zero_err = [complex(v) * unit for v in r[o]], [float(v) * unit for v in e1[o]]
    out.gap, out.gap_err, out.gap_max = float(gap) * unit, float(e_gap) * unit, top * unit
    return _deep_only(out)


def _mhz(v: float, e: float) -> str:
    if not math.isfinite(e) or e <= 0:
        return f"{v / 1e6:.4g}"
    dec = min(4, max(0, -int(math.floor(math.log10(e / 1e6)))))
    return f"{v / 1e6:.{dec}f} ± {e / 1e6:.{dec}f}"


def verdict(r: Response) -> str:
    """一句話的判讀。只說資料支持的：分不開就說分不開到多小，不直接說「是 EP」。"""
    half = float(np.abs(r.f).max())
    near = [(z, e) for z, e in zip(r.zeros, r.zero_err) if abs(z) < 0.8 * half and e < half]
    if not near:
        return "載波附近沒有零點：把中心頻率移到谷底再看"
    if len(near) == 1:
        z, e = min(near, key=lambda v: abs(v[0]))
        return f"附近只有一個零點（單零點），虛部 {_mhz(z.imag, e)} MHz"
    mid = sum(z for z, _e in near) / 2
    if r.resolved:
        return f"兩個零點還沒重合，相距 {_mhz(r.gap, r.gap_err)} MHz（平均虛部 {mid.imag / 1e6:.3g} MHz）"
    return (f"兩個零點分不開，相距小於 {r.gap_max / 1e6:.2g} MHz（平均虛部 {mid.imag / 1e6:.3g} MHz）："
            "雙零點候選，還要扣漏訊、掃電流確認")


def summary(r: Response) -> Tuple[str, ...]:
    out = [verdict(r)]
    if r.lobes:
        out.append(f"回波 {r.lobes} 瓣")
    if r.referenced:
        out.append(f"載波上 |S| = {r.s0:.1f} dB")
    lim = 1.5 * float(np.abs(r.f).max())
    out += [f"零點 {k + 1}：{_mhz(z.real, e)} MHz，虛部 {_mhz(z.imag, e)} MHz"
            for k, (z, e) in enumerate(zip(r.zeros, r.zero_err)) if abs(z) < lim and e < lim]
    return tuple(out)
