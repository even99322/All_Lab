"""判定狀態（報告第 10 節）與旗標代碼。畫面用語避免誤導（第 12 節）。"""
from __future__ import annotations

from enum import Enum


class State(str, Enum):
    INVALID = "INVALID"
    STALE = "STALE"
    FIT_UNRELIABLE = "FIT_UNRELIABLE"
    TRACKING = "TRACKING"
    REAL_ZERO_CANDIDATE = "REAL_ZERO_CANDIDATE"
    DOUBLE_ZERO_CANDIDATE = "DOUBLE_ZERO_CANDIDATE"
    CPAEP_COMPATIBLE = "CPAEP_COMPATIBLE"


#: 畫面上的中文（不寫「EP 達成」、不只亮一個綠燈）
LABELS = {
    State.INVALID: "無效",
    State.STALE: "過期",
    State.FIT_UNRELIABLE: "不可辨識 / 擬合不可靠",
    State.TRACKING: "追蹤中（尚未接近容差）",
    State.REAL_ZERO_CANDIDATE: "單零點候選（接近實軸）",
    State.DOUBLE_ZERO_CANDIDATE: "二重零點候選（需穩態完整校驗）",
    State.CPAEP_COMPATIBLE: "在宣告容差內與 CPAEP 相容",
}

#: 旗標 → 說明
FLAGS = {
    "INVALID_INPUT": "輸入資料不完整（長度、非有限值或點數不足）",
    "NO_IQ": "沒有複數 I/Q（只有實數 / dB），不建立複數根",
    "FREQ_UNIT_SUSPECT": "頻率看起來不是 Hz（不默默換尺度）",
    "FREQ_DUPLICATE": "頻點重複",
    "FREQ_SORTED": "頻率不是遞增：已在複本上同步排序（記錄 permutation）",
    "INCOMPLETE": "掃描未完成",
    "STALE": "結果屬於舊的 frame / 高度 / 背景",
    "MOVING": "高度調整中：可顯示，不納入穩態統計",
    "PRECISION_FLOAT16": "資料實虛部為 float16 可表示值（已捨入過）：精度受限",
    "PRECISION_FLOAT32": "來源為 float32",
    "CLIPPED": "疑似截幅（重複的極值）",
    "BG_OOB": "背景頻帶沒有涵蓋資料頻帶（不外推）",
    "BG_NEAR_ZERO": "背景接近零的頻點不可校準（已排除）",
    "BG_INTERPOLATED": "背景與資料頻點不同：重疊頻帶內顯式插值",
    "BG_MODEL_SENSITIVE": "背景插值方式（直角 / 振幅相位）足以改變結論",
    "BG_PREAPPLIED": "資料已在別處做過背景相除（背景版本無法核對）",
    "NO_BACKGROUND": "沒有背景：直接擬合讀出值",
    "NOT_CONVERGED": "最佳化沒有收斂",
    "START_SENSITIVE": "不同起點得到不同的根",
    "MODEL_MISMATCH": "殘差過大或有結構：模型失配",
    "NEAR_CANCELLATION": "零點與 pole 近抵消：第二模態不可辨識",
    "ORDER_REDUCED": "1 零點 1 pole 就能描述：有效階數降低（暗態、非缺陷退化或 zero-pole 抵消），第二模態不可辨識",
    "ROOT_OUTSIDE_WINDOW": "有根落在擬合頻帶外很遠：該根不可靠",
    "WINDOW_SENSITIVE": "根對擬合窗口敏感",
    "POLE_EP_CANDIDATE": "poles 接近合併（pole EP 候選，不是零點 EP）",
    "COMPLEX_DOUBLE_ZERO": "二重零點但不在實軸（複零點 EP 候選，不是實頻 CPAEP）",
    "CALIBRATION_UNKNOWN": "校準 / 洩漏未知：不宣告絕對吸收",
    "PHYSICS_UNVERIFIED": "物理模型驗證未完成：不顯示已驗證的 γ / κ / J",
    "UNCERTAINTY_OPTIMIZER_ONLY": "誤差只有 optimizer 的條件式估計",
}
