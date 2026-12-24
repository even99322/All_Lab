"""快速擬合（報告第 07 節：FIT-01..03）。

    x = (f − f_ref) / s
    自由 2/2（11 個實參數）：S(x) = e^{itx} (a2 x² + a1 x + a0) / (x² + b1 x + b0)
    二重複零點（9）：       分子 = a2 (x − z)²，z 複數
    二重實零點（8）：       分子 = a2 (x − z)²，z 實數
    1/1 對照（7）：         S(x) = e^{itx} (a1 x + a0) / (x + b0)        —— 辨認暗態／階數降低

a2 是複數增益（乘法背景），t 是線性相位（延遲）。初值用線性複數最小平方（Levy＋Sanathanan–Koerner 迭代，
t 先掃描），再對真正的複數誤差做非線性最小平方（scipy least_squares），多個起點並記錄起點間差異。
沒有 I/Q 協方差時是 unweighted，結果記在 diagnostics（不以 dB 權重放大谷底）。
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

MODELS = {"free_2_2": 11, "double_complex_zero": 9, "double_real_zero": 8, "free_1_1": 7}


@dataclasses.dataclass
class ModelFit:
    model: str
    params: np.ndarray
    x: np.ndarray
    y: np.ndarray
    converged: bool
    nfev: int
    message: str
    cost: float
    cov: Optional[np.ndarray] = None
    starts: List[Dict[str, Any]] = dataclasses.field(default_factory=list)

    @property
    def n_params(self) -> int:
        return MODELS[self.model]

    # ---- 係數 ------------------------------------------------------------------------------------
    def coeffs(self, p: Optional[np.ndarray] = None) -> Tuple[float, np.ndarray, np.ndarray]:
        """(t, 分子多項式係數（高次在前）, 分母多項式係數)"""
        return unpack(self.model, self.params if p is None else p)

    def predict(self, x: Optional[np.ndarray] = None, p: Optional[np.ndarray] = None) -> np.ndarray:
        return evaluate(self.model, self.params if p is None else p, self.x if x is None else x)

    @property
    def zeros_x(self) -> np.ndarray:
        return _roots(self.coeffs()[1])

    @property
    def poles_x(self) -> np.ndarray:
        return _roots(self.coeffs()[2])

    @property
    def residual(self) -> np.ndarray:
        return self.predict() - self.y

    @property
    def rms(self) -> float:
        r = self.residual
        return float(np.sqrt(np.mean(np.abs(r) ** 2)))


def _roots(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, dtype=complex)
    if c.size <= 1 or c[0] == 0:
        return np.zeros(0, complex)
    r = np.roots(c)
    return r[np.argsort(r.real)]


def unpack(model: str, p: np.ndarray) -> Tuple[float, np.ndarray, np.ndarray]:
    p = np.asarray(p, dtype=float)
    t = float(p[0])
    if model == "free_2_2":
        a2, a1, a0 = p[1] + 1j * p[2], p[3] + 1j * p[4], p[5] + 1j * p[6]
        b1, b0 = p[7] + 1j * p[8], p[9] + 1j * p[10]
        return t, np.array([a2, a1, a0]), np.array([1, b1, b0], complex)
    if model == "double_complex_zero":
        a2, z = p[1] + 1j * p[2], p[3] + 1j * p[4]
        b1, b0 = p[5] + 1j * p[6], p[7] + 1j * p[8]
        return t, a2 * np.array([1, -2 * z, z * z]), np.array([1, b1, b0], complex)
    if model == "double_real_zero":
        a2, z = p[1] + 1j * p[2], p[3] + 0j
        b1, b0 = p[4] + 1j * p[5], p[6] + 1j * p[7]
        return t, a2 * np.array([1, -2 * z, z * z]), np.array([1, b1, b0], complex)
    if model == "free_1_1":
        a1, a0, b0 = p[1] + 1j * p[2], p[3] + 1j * p[4], p[5] + 1j * p[6]
        return t, np.array([a1, a0]), np.array([1, b0], complex)
    raise ValueError(model)


def evaluate(model: str, p: np.ndarray, x: np.ndarray) -> np.ndarray:
    t, num, den = unpack(model, p)
    return np.exp(1j * t * x) * np.polyval(num, x) / np.polyval(den, x)


def _cplx(v: complex) -> List[float]:
    return [float(np.real(v)), float(np.imag(v))]


def pack_free(t: float, a: Sequence[complex], b: Sequence[complex]) -> np.ndarray:
    a2, a1, a0 = a
    b1, b0 = b
    return np.array([t] + _cplx(a2) + _cplx(a1) + _cplx(a0) + _cplx(b1) + _cplx(b0))


# ---- 線性初值 -----------------------------------------------------------------------------------
def levy(x: np.ndarray, y: np.ndarray, t: float, order: int = 2, sk_iter: int = 4) -> Tuple[np.ndarray, np.ndarray, float]:
    """固定 t 時，分子 order 次、分母 order 次（首項 1）的複數線性最小平方；回傳 (num, den, 相對殘差)。"""
    yt = y * np.exp(-1j * t * x)
    w = np.ones_like(x)
    num = den = None
    for _ in range(max(1, sk_iter)):
        cols = [x ** k for k in range(order, -1, -1)] + [-yt * x ** k for k in range(order - 1, -1, -1)]
        A = np.stack(cols, axis=1) * w[:, None]
        rhs = yt * x ** order * w
        scale = np.linalg.norm(A, axis=0)
        scale[scale == 0] = 1
        sol, *_ = np.linalg.lstsq(A / scale, rhs, rcond=None)
        sol = sol / scale
        num = sol[:order + 1]
        den = np.concatenate([[1], sol[order + 1:]])
        dv = np.abs(np.polyval(den, x))
        if not np.all(np.isfinite(dv)) or np.min(dv) == 0:
            break
        w = 1.0 / dv
    pred = np.exp(1j * t * x) * np.polyval(num, x) / np.polyval(den, x)
    rel = float(np.sqrt(np.mean(np.abs(pred - y) ** 2)) / max(1e-300, np.sqrt(np.mean(np.abs(y) ** 2))))
    return num, den, rel


def edge_phase_slope(x: np.ndarray, y: np.ndarray, frac: float = 0.15) -> float:
    """兩端各 frac 的連續相位斜率（rad / x 單位）：線性相位（延遲）的初估。"""
    n = len(x)
    k = max(3, int(n * frac))
    slopes = []
    for sl in (slice(0, k), slice(n - k, n)):
        ph = np.unwrap(np.angle(y[sl]))
        if len(ph) >= 3:
            slopes.append(np.polyfit(x[sl], ph, 1)[0])
    return float(np.mean(slopes)) if slopes else 0.0


def _residual_fn(model: str, x: np.ndarray, y: np.ndarray, w: Optional[np.ndarray]) -> Callable[[np.ndarray], np.ndarray]:
    def fn(p: np.ndarray) -> np.ndarray:
        r = evaluate(model, p, x) - y
        if w is not None:
            r = r * w
        return np.concatenate([r.real, r.imag])
    return fn


def _jac_fn(model: str, x: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """自由模型的微分（算式）：比數值微分快約 10 倍，也比較容易收斂到底。"""
    order = {"free_2_2": 2, "free_1_1": 1}[model]
    powers = np.stack([x ** k for k in range(order, -1, -1)], axis=1)

    def fn(p: np.ndarray) -> np.ndarray:
        t, num, den = unpack(model, p)
        base = np.exp(1j * t * x) / np.polyval(den, x)
        s = base * np.polyval(num, x)
        da = base[:, None] * powers                                     # 對分子係數
        db = -(s * base * np.exp(-1j * t * x))[:, None] * powers[:, 1:]    # 對分母係數（首項固定 1）
        d = np.empty((x.size, p.size), complex)
        d[:, 0] = 1j * x * s
        both = np.concatenate([da, db], axis=1)
        d[:, 1::2], d[:, 2::2] = both, 1j * both                        # 實部、虛部
        return np.concatenate([d.real, d.imag])
    return fn


def _lsq(model: str, p0: np.ndarray, x: np.ndarray, y: np.ndarray, max_nfev: int,
         w: Optional[np.ndarray] = None, exact: bool = False):
    from scipy.optimize import least_squares

    fn = _residual_fn(model, x, y, w)
    with np.errstate(all="ignore"):
        r0 = fn(p0)
    if not np.all(np.isfinite(r0)):
        return None
    try:
        with np.errstate(all="ignore"):
            res = least_squares(fn, p0, method="lm", x_scale="jac", max_nfev=max_nfev, xtol=1e-12, ftol=1e-12,
                                gtol=1e-12, jac=_jac_fn(model, x) if exact else "2-point")
    except Exception:  # noqa: BLE001 - 一個起點失敗不影響其他起點
        return None
    if not np.all(np.isfinite(res.x)):
        return None
    return res


def _cov(res, m: int) -> Optional[np.ndarray]:
    J = res.jac
    n = J.shape[1]
    if m <= n:
        return None
    s2 = 2 * res.cost / (m - n)
    try:
        return np.linalg.pinv(J.T @ J) * s2
    except np.linalg.LinAlgError:
        return None


def fit_free(x: np.ndarray, y: np.ndarray, n_starts: int = 4, max_nfev: int = 4000,
             seed: int = 0, exact: bool = False) -> Optional[ModelFit]:
    """自由 2/2 模型，多起點。exact：微分用算式（max_nfev 只算疊代次數）。"""
    t_edge = edge_phase_slope(x, y)
    cands: List[Tuple[float, np.ndarray, np.ndarray, str]] = []
    # t 掃描（每個 t 都是線性問題）
    best = None
    for t in t_edge + np.linspace(-3, 3, 25):
        num, den, rel = levy(x, y, float(t))
        if best is None or rel < best[0]:
            best = (rel, float(t), num, den)
    if best is not None:
        cands.append((best[1], best[2], best[3], "levy_t_scan"))
    for t, tag in ((t_edge, "levy_t_edge"), (0.0, "levy_t0")):
        num, den, _ = levy(x, y, t)
        cands.append((t, num, den, tag))
    rng = np.random.default_rng(seed)
    results = []
    for t, num, den, tag in cands:
        p0 = pack_free(t, num, den[1:])
        results.append((tag, p0))
    while len(results) < max(n_starts, 1) and results:
        base = results[0][1]
        results.append((f"perturbed{len(results)}", base * (1 + 0.05 * rng.standard_normal(base.size))))
    fits = []
    for tag, p0 in results[:max(n_starts, 1)]:
        res = _lsq("free_2_2", p0, x, y, max_nfev, exact=exact)
        if res is not None:
            fits.append((tag, res))
    if not fits:
        return None
    fits.sort(key=lambda tr: tr[1].cost)
    tag, res = fits[0]
    mf = ModelFit("free_2_2", res.x, x, y, bool(res.status > 0), int(res.nfev), str(res.message), float(res.cost),
                  _cov(res, 2 * len(x)))
    for tg, r in fits:
        zx = _roots(unpack("free_2_2", r.x)[1])
        mf.starts.append({"start": tg, "cost": float(r.cost), "converged": bool(r.status > 0),
                          "zeros_x": zx.tolist()})
    return mf


def fit_restricted(model: str, free: ModelFit, max_nfev: int = 4000) -> Optional[ModelFit]:
    """二重複零點 / 二重實零點：從自由模型的零點中心出發（同頻點、同權重、同背景族）。"""
    x, y = free.x, free.y
    t, num, den = free.coeffs()
    a2 = num[0] if abs(num[0]) > 0 else np.mean(y)
    zx = free.zeros_x
    zc = complex(np.mean(zx)) if zx.size else 0j
    k = int(np.argmin(np.abs(y)))
    starts = [zc, complex(x[k], 0)]
    best = None
    for z in starts:
        if model == "double_complex_zero":
            p0 = np.array([t] + _cplx(a2) + _cplx(z) + _cplx(den[1]) + _cplx(den[2]))
        elif model == "double_real_zero":
            p0 = np.array([t] + _cplx(a2) + [z.real] + _cplx(den[1]) + _cplx(den[2]))
        else:
            raise ValueError(model)
        res = _lsq(model, p0, x, y, max_nfev)
        if res is not None and (best is None or res.cost < best.cost):
            best = res
    if best is None:
        return None
    return ModelFit(model, best.x, x, y, bool(best.status > 0), int(best.nfev), str(best.message),
                    float(best.cost), _cov(best, 2 * len(x)))


def fit_one_one(x: np.ndarray, y: np.ndarray, max_nfev: int = 4000, exact: bool = False) -> Optional[ModelFit]:
    t = edge_phase_slope(x, y)
    num, den, _ = levy(x, y, t, order=1)
    p0 = np.array([t] + _cplx(num[0]) + _cplx(num[1]) + _cplx(den[1]))
    res = _lsq("free_1_1", p0, x, y, max_nfev, exact=exact)
    if res is None:
        return None
    return ModelFit("free_1_1", res.x, x, y, bool(res.status > 0), int(res.nfev), str(res.message),
                    float(res.cost), _cov(res, 2 * len(x)))
