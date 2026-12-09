"""即時一致性（報告第 13 節：RT-02..RT-05），不依賴 Qt，方便測試。

- 每個 frame 進來就存進 append-only 清單（原始資料不因跳過分析而遺失；RT-03）
- 快速擬合只做「最新的一個」，等待中的舊工作被合併掉時計數（skipped）
- 結果只在 frame / height_id / background_id / fit_config_hash 都符合目前狀態時才被採用（RT-02）
- 換高度、背景、頻帶或模型 → generation 加一，舊的 audit 作廢（RT-04）
- 分析失敗保留最後有效結果，但標示過期（RT-05）
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from .background import Background
from .config import EPConfig
from .frame import MeasurementFrame


class LiveSession:
    def __init__(self, cfg: Optional[EPConfig] = None, max_frames: int = 20000) -> None:
        self.cfg = cfg or EPConfig()
        self.bg: Optional[Background] = None
        self.background_id = "none"
        self.height_id = ""
        self.height_N: Optional[float] = None
        self.height_A: Optional[float] = None
        self.height_unit = "unknown"
        self.motion_state = "unknown"
        self.generation = 0
        self.frames: List[MeasurementFrame] = []
        self.max_frames = max_frames
        self.dropped_frames = 0          # 超過記憶體上限時，最舊的從記憶體移除（量測檔本身照常存）
        self.results: List[Dict[str, Any]] = []
        self.rejected: List[Dict[str, Any]] = []
        self.skipped = 0
        self.pending: Optional[MeasurementFrame] = None
        self.last_valid: Optional[Dict[str, Any]] = None
        self.lock = threading.Lock()
        self.log: List[Dict[str, Any]] = []

    # ---- 狀態變更（RT-04）------------------------------------------------------------------------
    def _bump(self, why: str) -> None:
        self.generation += 1
        self.log.append({"t": time.time(), "event": "generation", "generation": self.generation, "why": why})

    def set_height(self, height_id: str, h_N: Optional[float] = None, h_A: Optional[float] = None,
                   unit: str = "unknown") -> None:
        with self.lock:
            self.height_id, self.height_N, self.height_A, self.height_unit = height_id, h_N, h_A, unit
            self._bump(f"height {height_id}")

    def set_motion(self, state: str) -> None:
        with self.lock:
            self.motion_state = state
            self.log.append({"t": time.time(), "event": "motion", "state": state})

    def set_background(self, bg: Optional[Background], pre_id: str = "none") -> None:
        with self.lock:
            self.bg = bg
            self.background_id = bg.background_id if bg is not None else pre_id
            self._bump(f"background {self.background_id}")

    def set_config(self, cfg: EPConfig) -> None:
        with self.lock:
            self.cfg = cfg
            self._bump(f"config {cfg.hash()}")

    # ---- frames ---------------------------------------------------------------------------------
    def stamp(self, frame: MeasurementFrame) -> MeasurementFrame:
        """補上目前的高度、動作狀態與背景版本（frame 本身不可變，回傳複本）。"""
        return frame.with_changes(height_id=self.height_id, height_N=self.height_N, height_A=self.height_A,
                                  height_unit=self.height_unit, motion_state=self.motion_state,
                                  background_id=self.background_id)

    def submit(self, frame: MeasurementFrame) -> MeasurementFrame:
        with self.lock:
            fr = self.stamp(frame)
            self.frames.append(fr)
            if len(self.frames) > self.max_frames:
                self.frames.pop(0)
                self.dropped_frames += 1
            if self.pending is not None:
                self.skipped += 1          # 舊的等待中分析被合併（frame 本身已保存）
            self.pending = fr
            return fr

    def take(self) -> Optional[tuple]:
        """worker 取下一個要分析的 frame（連同當下的背景、設定、generation）。"""
        with self.lock:
            fr, self.pending = self.pending, None
            if fr is None:
                return None
            return fr, self.bg, self.cfg, self.generation

    def accept(self, result: Dict[str, Any], generation: int) -> bool:
        """結果只在仍符合目前狀態時採用（RT-02）；不符合的記進 rejected（稽核用，不丟）。"""
        with self.lock:
            ok = (generation == self.generation and result.get("height_id") == self.height_id
                  and result.get("background_id") == self.background_id
                  and result.get("fit_config_hash") == self.cfg.hash())
            if not ok:
                self.rejected.append({"frame_id": result.get("frame_id"), "height_id": result.get("height_id"),
                                      "generation": generation, "current_generation": self.generation})
                return False
            self.results.append(result)
            if result.get("state") not in ("INVALID", "FIT_UNRELIABLE"):
                self.last_valid = result
            return True

    def stale_view(self) -> Optional[Dict[str, Any]]:
        """分析失敗 / 換了狀態時：最後有效結果標成過期（RT-05）。"""
        if self.last_valid is None:
            return None
        r = dict(self.last_valid)
        if r.get("height_id") != self.height_id or r.get("background_id") != self.background_id:
            r["display_state"] = "STALE"
        return r

    def stable_frames(self, height_id: str, I_A: Optional[float], tol_A: float = 1e-9) -> List[MeasurementFrame]:
        with self.lock:
            return [fr for fr in self.frames if fr.height_id == height_id and fr.motion_state != "moving"
                    and (I_A is None or (fr.I_node_A is not None and abs(fr.I_node_A - I_A) <= tol_A))]
