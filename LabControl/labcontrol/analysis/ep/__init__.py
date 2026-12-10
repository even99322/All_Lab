"""EP / CPAEP 即時複數擬合（單埠 YIG 反射，經環行器讀入 VNA S21）。

依「VNA 即時複數擬合與手動 YIG 高度調參 技術報告 v1.0（2026-12-09）」實作：

    MeasurementFrame（不可變、保留原始複數）
      → gates（DATA-01..05）＋ background（BG-01..03，複數相除）
      → fit（FIT-01 自由 2 零點 2 pole；FIT-02 二重複零點、二重實零點）
      → metrics（Δz、Im zc、判別式、poles、近抵消、斜率、冪次）
      → state（INVALID / FIT_UNRELIABLE / TRACKING / REAL_ZERO_CANDIDATE / DOUBLE_ZERO_CANDIDATE /
               CPAEP_COMPATIBLE；物理與校準驗證未完成時最高只到 DOUBLE_ZERO_CANDIDATE）
      → FitResult（JSON：frame_id、height_id、background_id、fit_config_hash…）

這裡只做分析：不送任何儀器指令、不動線圈、不動高度（RT-06）。
即時視窗（目前只有 n 次方擬合）在 labcontrol/apps/qt/live/ep_window.py；離線回放：python -m labcontrol.analysis.ep.replay。
"""
from __future__ import annotations

from .frame import MeasurementFrame, new_frame_id
from .background import Background
from .config import EPConfig
from .pipeline import analyze_frame
from .states import State

__all__ = ["MeasurementFrame", "new_frame_id", "Background", "EPConfig", "analyze_frame", "State"]
