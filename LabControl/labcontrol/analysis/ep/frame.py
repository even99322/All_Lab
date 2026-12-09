"""資料契約：每個 frame 都可追溯（報告第 05 節）。

MeasurementFrame 建立後不可修改：頻率與原始複數陣列設成唯讀，所有分析都在複本上做。
新的分析輸入一律 float64 / complex128（DATA-04：不以 float16 儲存）；來源 dtype 另外記下。
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import hashlib
import json
import time
import uuid
from typing import Any, Dict, Optional

import numpy as np

SCHEMA_VERSION = "qel-ep-frame/1"

#: 讀出角色與時間約定（報告第 03、05 節）。VNA IQ 的經驗 poles 在上半平面；物理模型 exp(-iωt) 在下半平面。
TIME_CONVENTIONS = ("vna_iq", "exp_minus_iwt", "exp_plus_iwt", "unknown")
MOTION_STATES = ("stable", "moving", "sampling", "unknown")


def new_frame_id() -> str:
    return uuid.uuid4().hex


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(timespec="milliseconds")


def _ro(a: np.ndarray) -> np.ndarray:
    a = np.array(a, copy=True)
    a.setflags(write=False)
    return a


@dataclasses.dataclass(frozen=True)
class MeasurementFrame:
    frequency_Hz: np.ndarray
    S_raw: np.ndarray
    frame_id: str = dataclasses.field(default_factory=new_frame_id)
    run_id: str = ""
    source_dtype: str = ""
    channel_name: str = "S21"
    physical_role: str = "reflection_readout"
    time_convention: str = "vna_iq"
    acquired_at: str = dataclasses.field(default_factory=now_iso)
    completed_at: str = ""
    monotonic_s: float = dataclasses.field(default_factory=time.monotonic)
    #: 電流一律存 A（顯示時才換 mA）；None = 不知道
    I_node_A: Optional[float] = None
    I_anti_A: Optional[float] = None
    current_axis: str = ""
    interleave_mode: str = ""
    #: 高度：沒有校準的毫米時用相對刻度（turn / division），不捏造毫米值
    height_id: str = ""
    height_N: Optional[float] = None
    height_A: Optional[float] = None
    height_unit: str = "unknown"
    motion_state: str = "unknown"
    #: 背景、洩漏、校準版本：禁止只有「已去背景」布林值（雜湊或 "unknown"）
    background_id: str = "none"
    leakage_id: str = "unknown"
    calibration_id: str = "unknown"
    topology_id: str = "unknown"
    vna_settings: Dict[str, Any] = dataclasses.field(default_factory=dict)
    operator_notes: str = ""                    # 只當資料，不執行
    source: Dict[str, Any] = dataclasses.field(default_factory=dict)   # 檔案、索引、儲存精度…
    complete: bool = True

    def __post_init__(self) -> None:
        f = np.asarray(self.frequency_Hz)
        s = np.asarray(self.S_raw)
        if not self.source_dtype:
            object.__setattr__(self, "source_dtype", str(s.dtype))
        # 原始精度記在 source_dtype；分析輸入一律 float64 / complex128（不會「恢復」遺失的精度）
        object.__setattr__(self, "frequency_Hz", _ro(np.asarray(f, dtype=np.float64)))
        if np.iscomplexobj(s):
            object.__setattr__(self, "S_raw", _ro(np.asarray(s, dtype=np.complex128)))
        else:
            # 只有實數（例如只存 dB）：保留成 float64，閘門會判 INVALID（不從 dB 猜相位）
            object.__setattr__(self, "S_raw", _ro(np.asarray(s, dtype=np.float64)))
        if self.time_convention not in TIME_CONVENTIONS:
            raise ValueError(f"time_convention 要是 {TIME_CONVENTIONS} 之一")
        if self.motion_state not in MOTION_STATES:
            raise ValueError(f"motion_state 要是 {MOTION_STATES} 之一")

    # ---- 雜湊 ---------------------------------------------------------------------------------
    def input_hash(self) -> str:
        """頻率＋原始複數（含 dtype、shape）的 SHA-256：每個 PASS / 結果都追得到輸入。"""
        h = hashlib.sha256()
        for a in (self.frequency_Hz, self.S_raw):
            h.update(str(a.dtype).encode())
            h.update(str(a.shape).encode())
            h.update(np.ascontiguousarray(a).tobytes())
        return h.hexdigest()

    def meta(self) -> Dict[str, Any]:
        d = {k: getattr(self, k) for k in (
            "frame_id", "run_id", "source_dtype", "channel_name", "physical_role", "time_convention",
            "acquired_at", "completed_at", "I_node_A", "I_anti_A", "current_axis", "interleave_mode",
            "height_id", "height_N", "height_A", "height_unit", "motion_state", "background_id",
            "leakage_id", "calibration_id", "topology_id", "vna_settings", "operator_notes", "source", "complete")}
        d["schema_version"] = SCHEMA_VERSION
        d["n_points"] = int(self.frequency_Hz.size)
        d["input_hash"] = self.input_hash()
        return d

    def with_changes(self, **kw: Any) -> "MeasurementFrame":
        """複本（例如補上 height_id）；frame_id 不變，原始陣列共用（唯讀）。"""
        return dataclasses.replace(self, **kw)


def config_hash(cfg: Any) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:16]
