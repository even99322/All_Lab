"""可調的工程設定（報告第 10 節：初始工程值，不是普適物理門檻；要用實際量測重複性校準）。"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, Optional, Tuple

from .frame import config_hash


@dataclasses.dataclass
class EPConfig:
    # ---- 目標容差（Hz）---------------------------------------------------------------------------
    eps_gap_Hz: float = 50e3          # εΔ：零點距離容差
    eps_imag_Hz: float = 10e3         # εη：零點中心虛部容差（也用於「單一零點接近實軸」）
    # ---- 品質閘門 --------------------------------------------------------------------------------
    min_points: int = 21
    #: 背景振幅低於（中位數 × 此值）的頻點：不可校準（BG-02，不用 epsilon 偷補）
    bg_min_rel: float = 1e-3
    #: 頻率看起來不是 Hz（最大值低於此值）→ 單位可疑，拒絕（D-02，不默默換尺度）
    min_plausible_Hz: float = 1e3
    # ---- 擬合 ------------------------------------------------------------------------------------
    #: 擬合頻帶（Hz）；None = 整條 trace
    window_Hz: Optional[Tuple[float, float]] = None
    n_starts: int = 4
    max_nfev: int = 4000
    #: 不同起點中，cost 在最佳值 (1+此值) 以內的解若 Δz 差超過容差的這個比例 → START_SENSITIVE
    start_tol_cost: float = 0.05
    start_tol_gap_frac: float = 0.5
    #: 受限模型（二重實零點）殘差 / 自由模型殘差 小於此值 → 「受限模型相容」（只是診斷，不是 p 值）
    restricted_ok_ratio: float = 2.0
    #: 相對複數 RMS（RMS / 中位數 |S|）高於此值 → 模型失配
    max_rel_rms: float = 0.05
    #: 近抵消：min|z−p| < 此值 × |Im p| → NEAR_CANCELLATION（第二模態不可辨識）
    cancel_frac: float = 0.1
    #: 1/1 模型殘差 / 2/2 模型殘差 小於此值 → ORDER_REDUCED（有效階數降低，第二模態不可辨識）
    order_reduced_ratio: float = 1.05
    #: 根在擬合頻帶外超過（此值 × 半寬）→ ROOT_OUTSIDE_WINDOW
    outside_frac: float = 1.5
    # ---- 指標 -------------------------------------------------------------------------------------
    #: 局部冪次的頻帶（|f − fc|，Hz）
    power_bands_Hz: Tuple[Tuple[float, float], ...] = ((10e3, 40e3), (40e3, 160e3), (80e3, 400e3))
    #: 局部斜率的窗口半寬（Hz）
    slope_windows_Hz: Tuple[float, ...] = (20e3, 50e3, 100e3)
    # ---- 完整校驗（audit）--------------------------------------------------------------------------
    #: 子窗口（相對整個擬合頻帶的寬度比例；以 Re zc 為中心）
    audit_window_fracs: Tuple[float, ...] = (1.0, 0.6, 0.35)
    audit_shift_frac: float = 0.15
    #: 窗口間 Δz 的相對散佈超過此值 → WINDOW_SENSITIVE
    window_rel_spread: float = 0.3

    def as_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    def hash(self) -> str:
        return config_hash(self.as_dict())

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EPConfig":
        names = {f.name for f in dataclasses.fields(cls)}
        kw = {}
        for k, v in (d or {}).items():
            if k in names:
                if isinstance(v, list):
                    v = tuple(tuple(x) if isinstance(x, list) else x for x in v)
                kw[k] = v
        return cls(**kw)
