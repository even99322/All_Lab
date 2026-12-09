"""物理驗證層（報告第 03、09 節；PHY-01、P-01）。

這一層只在相位、拓撲、頻帶與模態假設可支持時才用；M1 只提供：
- 理想 r=1 兩球模型的 H_p、H_z 與 S = det(f−H_z)/det(f−H_p)
- 獨立的耦合模計算 S = 1 − 2i R_A [(f − H_p)^{-1}]_AA，用來核對行列式公式（P-01 的 r=1 部分）
- 2×2 算符的 EP 缺陷檢查：D_H = ((a−d)/2)² + bc、N = H − λI、N² = 0、rank(N) = 1（容差由呼叫端給，
  連動線寬 / 噪聲 / 參數不確定度；不硬寫極小浮點容差）

尚未實作（列在未完成項目）：r<1 的非理想反射端（Rao 補充 Part 11 的 1/r 項）、頻率依賴相位、加性洩漏去嵌。
"""
from __future__ import annotations

from typing import Any, Dict

import numpy as np


def hamiltonians(fN: float, fA: float, gN: float, gA: float, RA: float, J: complex):
    Hp = np.array([[fN - 1j * gN, J], [J, fA - 1j * (gA + RA)]], complex)
    Hz = np.array([[fN - 1j * gN, J], [J, fA - 1j * gA + 1j * RA]], complex)
    return Hp, Hz


def ideal_targets(fN: float, fA: float, gN: float, gA: float, RA: float, J: complex) -> Dict[str, Any]:
    """理想相干 CPAEP 的三個聯合條件（各自的偏離量，MHz 或 Hz 跟輸入一致）。"""
    return {"detuning": fA - fN, "loss_balance": RA - (gN + gA), "coupling": abs(J) - gN}


def defect_check(H: np.ndarray, tol: float) -> Dict[str, Any]:
    """2×2 EP 缺陷檢查。tol：與 H 同單位的容差（例如線寬 × 相對容差）。"""
    a, b, c, d = H[0, 0], H[0, 1], H[1, 0], H[1, 1]
    D = ((a - d) / 2) ** 2 + b * c
    lam = (a + d) / 2
    N = H - lam * np.eye(2)
    nn = N @ N
    sv = np.linalg.svd(N, compute_uv=False)
    degenerate = abs(np.sqrt(D)) < tol
    nonzero = sv[0] > tol
    out = {"D_H": complex(D), "lambda": complex(lam), "N_norm": float(sv[0]), "N2_norm": float(np.abs(nn).max()),
           "rank_N": int(np.sum(sv > tol)), "degenerate": bool(degenerate)}
    if degenerate and not nonzero:
        out["kind"] = "non_defective_degeneracy"        # H ≈ λI：不是 EP
    elif degenerate and nonzero and out["rank_N"] == 1:
        out["kind"] = "EP"
    else:
        out["kind"] = "not_degenerate"
    return out


def S_det(f: np.ndarray, Hp: np.ndarray, Hz: np.ndarray) -> np.ndarray:
    I = np.eye(2)
    return np.array([np.linalg.det(ff * I - Hz) / np.linalg.det(ff * I - Hp) for ff in f])


def S_network(f: np.ndarray, Hp: np.ndarray, RA: float) -> np.ndarray:
    I = np.eye(2)
    return np.array([1 - 2j * RA * np.linalg.inv(ff * I - Hp)[1, 1] for ff in f])
