"""合成資料（報告第 15 節：真實參數、取樣 / 噪聲 seed、背景與完整生成式）。

所有頻率用 Hz。zeros / poles 的虛部符號照 VNA IQ 的經驗約定（poles 在上半平面）。
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

import numpy as np

from .frame import MeasurementFrame


def response(f: np.ndarray, zeros: Sequence[complex], poles: Sequence[complex], gain: complex = 1.0,
             delay_s: float = 0.0, f_ref: Optional[float] = None) -> np.ndarray:
    f_ref = float(np.mean(f)) if f_ref is None else f_ref
    num = np.ones_like(f, dtype=complex)
    den = np.ones_like(f, dtype=complex)
    for z in zeros:
        num *= (f - z)
    for p in poles:
        den *= (f - p)
    # 讓分子分母同次時 |S| 在遠處 ≈ |gain|
    return gain * np.exp(-2j * np.pi * (f - f_ref) * delay_s) * num / den


def physics_S(f: np.ndarray, fN: float, fA: float, gN: float, gA: float, RA: float, J: float) -> np.ndarray:
    """報告第 03 節理想模型（r=1，exp(-iωt)；全用 Hz）：S = det(f−H_z) / det(f−H_p)。"""
    Hp = np.array([[fN - 1j * gN, J], [J, fA - 1j * (gA + RA)]])
    Hz = np.array([[fN - 1j * gN, J], [J, fA - 1j * gA + 1j * RA]])
    zz = np.linalg.eigvals(Hz)
    pp = np.linalg.eigvals(Hp)
    return response(f, zz, pp)


def physics_S_network(f: np.ndarray, fN: float, fA: float, gN: float, gA: float, RA: float, J: float) -> np.ndarray:
    """獨立計算（耦合模輸入輸出）：S = 1 − 2i R_A [(f − H_p)^{-1}]_AA（node 球不直接輻射）。"""
    Hp = np.array([[fN - 1j * gN, J], [J, fA - 1j * (gA + RA)]])
    out = np.empty(f.shape, complex)
    for k, ff in enumerate(f):
        G = np.linalg.inv(ff * np.eye(2) - Hp)
        out[k] = 1 - 2j * RA * G[1, 1]
    return out


def add_noise(S: np.ndarray, sigma: float, seed: int, if_corr: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(S.shape) + 1j * rng.standard_normal(S.shape)
    if if_corr > 1:                      # 相鄰頻點相關（IF 濾波）
        k = np.ones(if_corr) / np.sqrt(if_corr)
        n = np.convolve(n, k, mode="same")
    return S + sigma * n / np.sqrt(2)


def make_frame(f: np.ndarray, S: np.ndarray, **kw: Any) -> MeasurementFrame:
    kw.setdefault("channel_name", "S21")
    kw.setdefault("time_convention", "vna_iq")
    return MeasurementFrame(frequency_Hz=f, S_raw=S, **kw)


#: 報告第 15 節 F-01..F-08 的合成條件（中心 5.02 GHz，±1.5 MHz，2 kHz 格距；pole 線寬 ~0.6 MHz）
F0 = 5.02e9
GRID = F0 + np.arange(-1.5e6, 1.5e6 + 1, 2e3)
POLES = (F0 - 0.9e6 + 0.6e6j, F0 + 0.9e6 + 0.7e6j)


def case(name: str, seed: int = 1, sigma: float = 2e-4) -> Dict[str, Any]:
    f = GRID.copy()
    z: Sequence[complex]
    p: Sequence[complex] = POLES
    if name == "F-01":          # 單一簡單實零點（另一個零點遠離實軸）
        z = (F0 + 0j, F0 + 0.4e6 + 0.5e6j)
    elif name == "F-02":        # 兩零點接近但不重合，其中一根近實軸
        z = (F0 - 60e3 + 1e3j, F0 + 60e3 + 30e3j)
    elif name == "F-03":        # 二重複零點，Im zc ≠ 0
        z = (F0 + 80e3j, F0 + 80e3j)
    elif name == "F-04":        # 二重實零點
        z = (F0 + 0j, F0 + 0j)
    elif name == "F-05":        # H_z = λI 的非缺陷退化 → 一個零點被同頻 pole 抵消（單埠最小實現降階）
        z = (F0 + 0j, F0 + 0.3e6 + 0.5e6j)
        p = (F0 + 0.3e6 + 0.5e6j, POLES[1])
    elif name == "F-06":        # 只有 poles 合併、零點不合併
        z = (F0 - 0.5e6 + 20e3j, F0 + 0.5e6 + 30e3j)
        p = (F0 + 0.65e6j, F0 + 0.65e6j + 5e3)
    elif name == "F-07":        # 一對 zero / pole 接近抵消
        z = (F0 - 0.2e6 + 10e3j, F0 + 0.5e6 + 0.3e6j)
        p = (F0 + 0.5e6 + 0.3e6j + 3e3, POLES[0])
    elif name == "F-08":        # 二重實零點＋IF 相關雜訊＋float16 量化＋有限頻帶
        z = (F0 + 0j, F0 + 0j)
        f = F0 + np.arange(-0.4e6, 0.4e6 + 1, 2e3)
    else:
        raise ValueError(name)
    S0 = response(f, z, p, gain=0.8 * np.exp(0.7j), delay_s=40e-9)
    S = add_noise(S0, sigma, seed, if_corr=5 if name == "F-08" else 0)
    if name == "F-08":
        S = S.real.astype(np.float16).astype(float) + 1j * S.imag.astype(np.float16).astype(float)
    return {"name": name, "f": f, "S": S, "S_clean": S0, "zeros": z, "poles": p, "seed": seed, "sigma": sigma,
            "generator": "synth.response(gain=0.8·e^{0.7i}, delay=40 ns)"}
