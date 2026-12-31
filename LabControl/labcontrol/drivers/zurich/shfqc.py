"""Zurich Instruments SHFQC+（1.0.43；**未實機驗證**，依 SHFQC+ User Manual 26.10 與 zhinst-toolkit 撰寫）。

QA 通道 Output → 樣品 → QA 通道 Input，三種量測（量測方塊的「量測通道」）：

* S21：跟 VNA 一樣掃頻，用 SHFQA Sweeper（頻譜模式）。設定：中心頻率、span、點數、功率、輸入範圍、平均、
  積分時間（相當於 VNA 的 IF 頻寬）。
* WAVE（時域波形）：在中心頻率送一個脈衝，用示波器記錄收到的波形，看得到上升、穩態與脈衝結束後的衰減。
  設定：脈衝波形（方波或自己編的，最多 4096 點；core/waveform.py）、脈衝長度、記錄長度、記錄起點、時間解析度、平均次數、重複週期。做法見 _acquire_wave。
* SPEC（頻譜）：QA 不送訊號，只量收到的功率隨頻率的分佈（像頻譜分析儀），看泵浦時自己長出來的頻率梳。做法見 _acquire_spec。

SG 通道（sg1–sg6，連線時依實際台數）的頻率、功率、相位都能在流程圖固定或掃描，輸出方式有兩種：

* cw：連續波（泵浦、頻率梳的第二個音）。
* pulse：每一發時域量測（WAVE）送一個脈衝，跟 QA 的脈衝同步，可以早一點或晚一點（泵浦–探測、從第二個 port 送相干的輸入）。

也可以用外部 10 MHz 參考時鐘、讓外部訊號決定時域量測何時開始（trigger）、把觸發送出去給別台儀器（trigger_out）。

儀器本身的限制（手冊 3.1、5.2.1、6.2）由 driver 處理，使用者照 VNA 的方式填就好：

* 中心頻率只能是 200 MHz 的倍數（LabOne 24.10 起；以前是 100 MHz）、一次頻寬 ±500 MHz：依 center / span 自動選合成器中心，掃描用相對偏移。
  QA 合成器 1–8 GHz；SG 合成器 0.6–8 GHz，而且 SG1&2、3&4、5&6 共用一個合成器。
* 功率範圍以 5 dB 一級（輸出 −30 ~ +10 dBm，輸入 −50 ~ +10 dBm）：功率 = 輸出範圍 + 20·log10(振幅)，
  自動選「不小於功率的最小一級」再用振幅（0–1）補。
* 換中心頻率或功率範圍後至少等 0.5 秒才量（`settle_s`），擷取中不改。
* 連線只讀，不開輸出；量測開始（configure）時才開 QA 輸出，跟 VNA 一樣。即時曲線（live_reading）
  不改輸出、只開接收端（Sweeper 本身不檢查也不切換輸入輸出：zhinst.utils.shf_sweeper）。

instruments.yaml：

    SHFQC1:
      driver: zi.shfqc
      device: devXXXXX          # 背板序號（不要寫進 repo）
      host: localhost           # LabOne Data Server（裝 LabOne 的電腦，不是儀器的 IP；預設這台）
      interface: 1GbE           # 或 USB
      # port: 8004              # Data Server 埠（預設 8004）
      # sg_channels: 6          # 最多用幾個 SG 通道（實際以儀器為準）
      # normalize: true         # S21 = 收到的電壓 / 送出的電壓（loopback ≈ 0 dB）；false = Sweeper 原始值（V rms）

zhinst 套件、LabOne Data Server、儀器韌體要同一版（1.0.47 起：LabOne 26.10 → zhinst 26.10.0，見 requirements.txt）。
連線不用打開 LabOne 的畫面：Data Server 沒在跑就自己啟動，見 labone.py。
"""
from __future__ import annotations

import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ...core import waveform as wf
from ...core.capabilities import TraceAcquirer, XAxis
from ...core.driverkit import ParamSpec
from ...core.errors import ConfigError, InstrumentBusy, InstrumentError
from ...core.instrument import Channel, Instrument, is_live_reading
from ...core.progress import ReadProgress
from ...core.qa_range import IN_RANGE
from ...core.qa_range import db_step as _db_step
from ...core.registry import register_driver
from . import labone

GRID = 200e6                 # 合成器中心頻率的步進（RF path；手冊 1.9.1、5.2.1。給別的值 LabOne 會自己改成最近的倍數）
BAND = 500e6                 # 一次頻寬 ±500 MHz（RF path，手冊 6.2 Table 6.4）
QA_SYNTH = (1e9, 8e9)        # QA 合成器範圍
SG_SYNTH = (0.6e9, 8e9)      # SG 合成器範圍
OUT_RANGE = (-30.0, 10.0)    # 輸出功率範圍（RF path），5 dB 一級
QA = 0                       # SHFQC+ 只有一個 QA 通道
MAX_SG = 6
SWEEP_GAP_S = 0.4e-6         # Sweeper 每一點積分以外的時間（積分延遲 224 ns ＋ 換頻率 80 ns ＋ 取整，只用來估剩餘時間）


FS = 2e9                     # QA 取樣率（示波器與脈衝波形都是 2 GSa/s 的複數）
SCOPE_GRAIN, SCOPE_MAX = 16, 1 << 16        # 示波器記錄長度：16 點的倍數，單通道最多 64 kSa（手冊 Scope Tab）
PULSE_MAX = 1 << 15          # 沒編輯過的方波最多 32 kSa（有 16W 選配 64 kSa；手冊 Table 5.19）；編輯的波形最多 wf.MAX_POINTS = 4096 點
DELAY_GRAIN = 4              # 示波器觸發延遲：2 ns = 4 點
SEQ_GRAIN = 16               # playZero 的長度是 16 點的倍數
SETTLE_SAMPLES = 160         # 振盪器相位歸零 → 觸發（80 ns，跟官方 Sweeper 的 settling time 一樣）
WAVE_MARGIN = 1e-6           # 記錄與脈衝都結束後，至少再等這麼久才送下一發
WAVE_KEYS = ("waveform", "pulse_length", "record_length", "record_start", "time_step", "shots", "period")
SPEC_KEYS = ("spec_span", "rbw", "spec_averages")
SPEC_MAX_POINTS = 100001
SG_GRAIN, SG_MIN = 16, 32    # SG 的波形與 playZero：16 點的倍數、最短 32 點（手冊 Table 5.33 以下）


def pulse_env(text: Any, length_s: float, top: int = PULSE_MAX) -> np.ndarray:
    """波形的描述 → 取樣點。沒編輯過的方波最長 top 點，其他最多 4096 點。"""
    text = text or wf.DEFAULT
    if not wf.is_plain_square(wf.parse(text)):
        return wf.compile_waveform(text, float(length_s))
    env = wf.compile_waveform(text, float(length_s), 1 << 20)
    if env.size > top:
        raise ConfigError(f"脈衝長度 {env.size / FS * 1e6:.6g} µs 超過這台 SHFQC 的上限 {top / FS * 1e6:.6g} µs")
    return env


def plan_wave(s: Dict[str, Any], long_pulse: bool = False, sg_end: float = 0.0, lead: int = 0) -> Dict[str, Any]:
    """時域波形的設定 → 儀器用的點數（也給預估時間用）。

    n：記錄幾點；m：每幾點平均成一點；env：脈衝的取樣點（|A| ≤ 1）；pulse：脈衝幾點；period：每一發的長度（點，含 SETTLE_SAMPLES）；
    t：每一點的時間（s，從觸發 = 脈衝開始送出算起）；duration：全部平均完要多久（s）。
    sg_end：SG 的脈衝在觸發後多久結束（s）；lead：SG 的觸發比 QA 早幾點（見 plan_sg）。"""
    env = pulse_env(s.get("waveform"), float(s["pulse_length"]), PULSE_MAX * (2 if long_pulse else 1))
    pulse = env.size
    n = max(SCOPE_GRAIN, int(math.ceil(float(s["record_length"]) * FS / SCOPE_GRAIN - 1e-6)) * SCOPE_GRAIN)
    if n > SCOPE_MAX:
        raise ConfigError(f"記錄長度 {float(s['record_length']) * 1e6:.6g} µs 超過 SHFQC 一次可記錄的 "
                          f"{SCOPE_MAX / FS * 1e6:.6g} µs")
    m = max(1, int(round(float(s["time_step"]) * FS)))
    if m > n:
        raise ConfigError(f"時間解析度 {float(s['time_step']) * 1e9:.6g} ns 比記錄長度還長")
    start = round(float(s["record_start"]) * FS / DELAY_GRAIN) * DELAY_GRAIN / FS       # 示波器延遲 2 ns 一格（手冊 Table 5.55）
    need = lead / FS + max(start + n / FS, pulse / FS, sg_end) + WAVE_MARGIN        # 重複週期不夠長時自動加長
    every = max(float(s["period"]), need)
    if s.get("trigger") == "external":                              # 觸發由外面決定：這一發收完就馬上等下一個，才不會漏掉
        every, wait = need, every
    else:
        wait = every
    period = int(math.ceil(every * FS / SEQ_GRAIN - 1e-6)) * SEQ_GRAIN
    shots = max(1, int(s["shots"]))
    k = n // m
    return {"n": n, "m": m, "env": env, "pulse": pulse, "start": start, "period": period, "shots": shots,
            "t": start + (np.arange(k) * m + (m - 1) / 2) / FS, "duration": shots * max(wait, period / FS)}


def wave_program(shots: int, period: int, lead: Optional[int] = None, external: bool = False) -> str:
    """每一發：振盪器相位歸零（每次的相位才一樣，平均不會互相抵消）→ 80 ns 後觸發脈衝與示波器。

    lead：SG 通道的觸發（Sequencer Trigger Output 2）比 QA 的（Output 1）早幾點，0 = 同時；None = 沒有用到 SG。
    external：每一發等 QA 的 Trig In A；最後多一個 playZero 會擋到這一發結束，才開始等下一個觸發（太早來的觸發略過）。
    順序照官方 Sweeper 的序列程式（zhinst.utils.shf_sweeper）；已用 zhinst-core 26.10.0 的編譯器編過。"""
    lead_n = int(lead or 0)
    body = ["waitDigTrigger(1);"] if external else []
    body += [f"playZero({SETTLE_SAMPLES});", "resetOscPhase();"]
    if lead_n:
        body += [f"playZero({lead_n});", "setTrigger(2);", "setTrigger(0);"]
    body += [f"playZero({int(period) - SETTLE_SAMPLES - lead_n});", f"setTrigger({3 if lead == 0 else 1});", "setTrigger(0);"]
    if external:
        body.append(f"playZero({SG_MIN});")
    return f"setTrigger(0);\nrepeat ({int(shots)}) {{\n" + "".join(f"  {b}\n" for b in body) + "}\n"


def sg_program(n: int, gap: int) -> str:
    """SG 通道的序列程式：每次收到 QA 的觸發，隔 gap 點後播一次波形（I、Q 兩個分量，n 點）。

    振盪器相位跟著觸發歸零 → 每一發跟 QA 的相位關係都一樣。已用 zhinst-core 26.10.0 的編譯器編過。"""
    return (f"wave wI = placeholder({int(n)});\n"
            f"wave wQ = placeholder({int(n)});\n"
            f"assignWaveIndex(1, 2, wI, 1, 2, wQ, 0);\n"
            f"while (true) {{\n"
            f"  waitDigTrigger(1);\n"
            f"  resetOscPhase();\n"
            + (f"  playZero({int(gap)});\n" if gap else "")
            + "  playWave(1, 2, wI, 1, 2, wQ);\n"
              "}\n")


def sg_lead(delays: List[float]) -> int:
    """最早的 SG 脈衝比 QA 早多久 → SG 的觸發要提早幾點（16 點的倍數、至少 32 點；都不早於 QA → 0）。"""
    first = min([0.0, *delays])
    return max(SG_MIN, int(math.ceil(-first * FS / SG_GRAIN - 1e-6)) * SG_GRAIN) if first < -0.25 / FS else 0


def plan_sg(env: np.ndarray, delay_s: float, lead: int) -> Tuple[int, np.ndarray]:
    """SG 脈衝 → (觸發後先等幾點, 要上傳的波形)。延遲不是 16 點倍數的部分用波形前面補零，解析度 0.5 ns。"""
    d = int(round(delay_s * FS)) + lead
    gap = d // SG_GRAIN * SG_GRAIN
    if gap < SG_MIN:
        gap = 0
    n = max(SG_MIN, int(math.ceil((d - gap + env.size) / SG_GRAIN)) * SG_GRAIN)
    w = np.zeros(n, complex)
    w[d - gap:d - gap + env.size] = env
    return gap, w


def plan_spec(s: Dict[str, Any]) -> Dict[str, Any]:
    """頻譜的設定 → 頻率點（相對中心）、積分時間。每一格寬 = RBW = 1 ÷ 積分時間；兩格之間隔半個 RBW，單一頻率的功率最多少讀 0.9 dB。"""
    span, rbw, avg = float(s["spec_span"]), float(s["rbw"]), max(1, int(s["spec_averages"]))
    n = int(round(span / (rbw / 2))) + 1
    if n > SPEC_MAX_POINTS:
        raise ConfigError(f"頻譜 {span / 1e6:.6g} MHz 用 {rbw / 1e3:.6g} kHz 解析度要 {n} 點，太多了：頻寬調小或解析度調粗")
    return {"points": n, "span": span, "rbw": rbw, "integration_time": 1 / rbw, "averages": avg, "duration": n * avg / rbw}


def fold_wave(raw: np.ndarray, f_osc: float, plan: Dict[str, Any]) -> np.ndarray:
    """示波器原始波形（2 GSa/s，還帶著振盪器的偏移頻率）→ 解調到載波、每 m 點平均成一點。"""
    n, m = plan["n"], plan["m"]
    raw = np.asarray(raw, dtype=complex).ravel()
    if raw.size != n:
        raise InstrumentError(f"示波器傳回 {raw.size} 點，應該是 {n} 點")
    t = plan["start"] + np.arange(n) / FS
    z = raw * np.exp(-2j * np.pi * f_osc * t)
    k = n // m
    return z[:k * m].reshape(k, m).mean(axis=1)


def v_rms(power_dbm: float, ohm: float = 50.0) -> float:
    """dBm → 50 Ω 上的 V rms。"""
    return math.sqrt(ohm * 10 ** ((power_dbm - 30) / 10))


def plan_power(power_dbm: float) -> Tuple[float, float]:
    """功率（dBm）→（輸出範圍 dBm, 振幅 0–1）。振幅是電壓比例：功率差 20·log10(振幅)。"""
    p = float(power_dbm)
    if p > OUT_RANGE[1] + 1e-9:
        raise ConfigError(f"功率 {p:g} dBm 超過 SHFQC 輸出上限 {OUT_RANGE[1]:g} dBm")
    rng = _db_step(p, *OUT_RANGE)
    return rng, float(min(1.0, 10 ** ((p - rng) / 20)))


def plan_center(f_lo: float, f_hi: float, synth: Tuple[float, float] = QA_SYNTH,
                what: str = "頻率") -> float:
    """[f_lo, f_hi] 要落在 合成器中心 ±500 MHz 內：選最靠近中間、200 MHz 倍數的中心。"""
    if f_hi - f_lo > 2 * BAND + 1e-3:
        raise ConfigError(f"{what}範圍 {(f_hi - f_lo) / 1e6:.6g} MHz 超過 SHFQC 一次可掃的 1 GHz")
    lo = max(synth[0], f_hi - BAND)
    hi = min(synth[1], f_lo + BAND)
    mid = (f_lo + f_hi) / 2
    c = round(mid / GRID) * GRID
    c = min(max(c, math.ceil(lo / GRID - 1e-9) * GRID), math.floor(hi / GRID + 1e-9) * GRID)
    if not (lo - 1e-3 <= c <= hi + 1e-3) and synth[0] - BAND <= f_lo and f_hi <= synth[1] + BAND:
        near = min(max(round(mid / GRID) * GRID, synth[0]), synth[1])        # 頻寬接近 1 GHz：中心對不到 200 MHz 的格點
        raise ConfigError(f"{what} {f_lo / 1e9:.6g}–{f_hi / 1e9:.6g} GHz 一次掃不完：SHFQC 的合成器只能停在 200 MHz 的倍數。"
                          f"把中心改成 {near / 1e9:g} GHz，或頻寬縮到 {2 * (BAND - abs(mid - near)) / 1e6:.6g} MHz 以內")
    if not (lo - 1e-3 <= c <= hi + 1e-3):
        raise ConfigError(f"{what} {f_lo / 1e9:.6g}–{f_hi / 1e9:.6g} GHz 不在 SHFQC 的範圍內"
                          f"（合成器 {synth[0] / 1e9:g}–{synth[1] / 1e9:g} GHz ±0.5 GHz）")
    return float(c)


CW, PULSE = "cw", "pulse"


class SGChannel(Channel):
    """SG 通道：連續波（正弦產生器），或跟 QA 同步的脈衝（AWG 的波形 × 振盪器）。頻率是實際輸出頻率 = 合成器中心 + 振盪器頻率。"""

    PARAMS = [
        ParamSpec("output", label="輸出", kind="bool", default=False,
                  doc="sgchannels/n/output/on（手冊 4.1.1）"),
        ParamSpec("freq", label="頻率", unit="Hz", display_unit="GHz", limits=(0.1e9, 8.5e9), default="5 GHz",
                  sweepable=True,
                  doc="合成器中心（200 MHz 倍數，SG1&2、3&4、5&6 共用）＋ 振盪器 oscs/0/freq（±500 MHz）"),
        ParamSpec("power", label="功率", unit="dBm", display_unit="dBm", limits=(-100, 10), default="-30 dBm",
                  sweepable=True,
                  doc="輸出範圍 output/range（5 dB 一級）＋ 正弦振幅 sines/0/i,q（手冊 4.1.1）；★上機確認實際功率"),
        ParamSpec("mode", label="輸出方式", kind="enum", choices=[CW, PULSE], default=CW,
                  doc="cw：一直輸出的連續波（泵浦、第二個音）\n"
                      "pulse：每一發時域量測（WAVE）送一個脈衝，跟 QA 的脈衝同步；沒有在量時域時不輸出"),
        ParamSpec("phase", label="相位", unit="deg", display_unit="deg", limits=(-360, 360), default="0 deg", sweepable=True,
                  doc="sines/0/phaseshift。兩路相干輸入的相對相位就掃這個；\n★改過中心頻率後，跟 QA 的相位差可能不同，要重新對一次"),
        ParamSpec("waveform", label="脈衝波形", kind="str", default=wf.DEFAULT,
                  doc="輸出方式是 pulse 時送的波形，寫法跟 QA 的「脈衝波形」一樣（例如 square(L)、gauss(1600, sigma=200)）"),
        ParamSpec("pulse_length", label="脈衝長度", unit="s", display_unit="us", default="1 us",
                  limits=(2e-9, PULSE_MAX / FS), sweepable=True, doc="波形裡的 L"),
        ParamSpec("delay", label="脈衝延遲", unit="s", display_unit="ns", default="0 ns", limits=(-50e-6, 1e-3), sweepable=True,
                  doc="比 QA 的脈衝晚多久開始（負的 = 比較早），0.5 ns 一格。泵浦–探測就掃這個；\n"
                      "★兩路從觸發到輸出的時間差要用接線校正一次"),
    ]

    @property
    def index(self) -> int:
        return int(self.key[2:]) - 1

    def __init__(self, parent: "SHFQC", key: str) -> None:
        self._s: Dict[str, Any] = {"output": False, "freq": 5e9, "power": -30.0, "mode": CW, "phase": 0.0,
                                   "waveform": wf.DEFAULT, "pulse_length": 1e-6, "delay": 0.0}
        super().__init__(parent, key)

    def _get_output(self) -> bool:
        return self.parent._sg_read_output(self)

    def _set_output(self, on: Any) -> None:
        self.parent._sg_output(self, bool(on))

    def _get_freq(self) -> float:
        return self._s["freq"]

    def _set_freq(self, f: float) -> None:
        self.parent._sg_apply(self, freq=float(f))

    def _get_power(self) -> float:
        return self._s["power"]

    def _set_power(self, p: float) -> None:
        self.parent._sg_apply(self, power=float(p))

    def _get_mode(self) -> str:
        return self._s["mode"]

    def _set_mode(self, m: Any) -> None:
        self.parent._sg_apply(self, mode=str(m))

    def _get_phase(self) -> float:
        return self._s["phase"]

    def _set_phase(self, p: float) -> None:
        self.parent._sg_apply(self, phase=float(p))

    # 波形、長度、延遲：下一次量時域時才寫進儀器（_sg_prepare）
    def _get_waveform(self) -> str:
        return self._s["waveform"]

    def _set_waveform(self, text: Any) -> None:
        text = str(text or wf.DEFAULT)
        pulse_env(text, self._s["pulse_length"])          # 寫錯現在就說
        self._s["waveform"] = text

    def _get_pulse_length(self) -> float:
        return self._s["pulse_length"]

    def _set_pulse_length(self, v: float) -> None:
        self._s["pulse_length"] = float(v)

    def _get_delay(self) -> float:
        return self._s["delay"]

    def _set_delay(self, v: float) -> None:
        self._s["delay"] = float(v)


@register_driver("zi.shfqc")
class SHFQC(Instrument, TraceAcquirer):
    sim_driver = "sim.shfqc"
    MEASURE_KIND = "shfqc"
    TRACES = ["S21", "WAVE", "SPEC"]
    TIME_TRACES = ("WAVE",)
    POWER_TRACES = ("SPEC",)
    TRACE_LABELS = {"S21": "掃頻", "WAVE": "時域波形", "SPEC": "頻譜（只收不送）"}
    TRACE_ALIASES = {"QA0": "S21", "QA1": "S21"}       # 1.0.42 以前的方案用 QA0
    ERROR_QUERY = None
    PARAMS = [
        ParamSpec("center_freq", label="中心頻率", unit="Hz", display_unit="GHz", default="5.0248 GHz",
                  limits=(0.5e9, 8.5e9), measure_setting=True, sweepable=True),
        ParamSpec("span", label="頻寬(span)", unit="Hz", display_unit="MHz", default="10 MHz",
                  limits=(0, 1e9), measure_setting=True, sweepable=True, doc="一次最多 1 GHz", traces=["S21"]),
        ParamSpec("points", label="點數", kind="int", limits=(1, 100000), default=501, measure_setting=True,
                  traces=["S21"]),
        ParamSpec("power", label="功率", unit="dBm", display_unit="dBm", default="-30 dBm", limits=(-100, 10),
                  measure_setting=True, sweepable=True, traces=["S21", "WAVE"],
                  doc="輸出範圍（5 dB 一級）＋ 振盪器振幅；功率 = 範圍 + 20·log10(振幅)"),
        ParamSpec("input_range", label="輸入範圍", unit="dBm", display_unit="dBm", default="-30 dBm",
                  limits=IN_RANGE, measure_setting=True,
                  doc="QA 輸入能收的最大功率（5 dB 一級）；收到的訊號要小於它，太大會飽和（面板 Over 燈亮紅）。\n"
                      "預設跟輸出功率一樣，改功率時跟著改；設得比輸出低會先問"),
        ParamSpec("averages", label="平均次數", kind="int", limits=(1, 1 << 20), default=1, measure_setting=True,
                  traces=["S21"]),
        ParamSpec("integration_time", label="積分時間", unit="s", display_unit="us", default="10 us",
                  limits=(1e-6, 16.7e-3), measure_setting=True, sweepable=True, traces=["S21"],
                  doc="每一點積分多久（相當於 VNA 的 1/IF 頻寬）；頻譜模式最長 16.7 ms"),
        ParamSpec("average_mode", label="平均方式", kind="enum", choices=["sequential", "cyclic"],
                  default="sequential", measure_setting=True, traces=["S21"],
                  doc="sequential：每一點平均完再換頻率；cyclic：整條掃完再重掃平均"),
        ParamSpec("waveform", label="脈衝波形", kind="str", default=wf.DEFAULT, measure_setting=True, traces=["WAVE"],
                  doc="送出的波形，按「編輯」用表格編（方波、高斯、公式、匯入…，最多 4096 點 = 2.048 µs）。\n"
                      "square(L) = 方波，長度是「脈衝長度」"),
        ParamSpec("pulse_length", label="脈衝長度", unit="s", display_unit="us", default="1 us",
                  limits=(2e-9, 2 * PULSE_MAX / FS), measure_setting=True, sweepable=True, traces=["WAVE"],
                  doc="波形裡的 L。沒編輯過的方波最長 16.384 µs（有 16W 選配 32.768 µs），其他波形最長 2.048 µs；\n"
                      "波形沒有用到 L 時，改這個不會有作用"),
        ParamSpec("record_length", label="記錄長度", unit="s", display_unit="us", default="2 us",
                  limits=(SCOPE_GRAIN / FS, SCOPE_MAX / FS), measure_setting=True, traces=["WAVE"],
                  doc="示波器記錄多久，最長 32.768 µs；要看脈衝結束後的衰減就設得比脈衝長"),
        ParamSpec("record_start", label="記錄起點", unit="s", display_unit="us", default="0 us",
                  limits=(-4e-6, 131e-6), measure_setting=True, traces=["WAVE"],
                  doc="從脈衝開始送出後多久開始記錄（0 = 同時）；訊號經過儀器內部與線路，大約晚 0.2 µs 才出現"),
        ParamSpec("time_step", label="時間解析度", unit="s", display_unit="ns", default="1 ns",
                  limits=(1 / FS, 1e-6), measure_setting=True, traces=["WAVE"],
                  doc="幾 ns 平均成一點（最細 0.5 ns）；越長雜訊越小、檔案越小，太長會看不到快的變化。\n"
                      "YIG 的壽命大約 20–200 ns，用 1–2 ns；高 Q 的腔可以用 10 ns 以上"),
        ParamSpec("shots", label="波形平均", kind="int", limits=(1, 1 << 16), default=10000, measure_setting=True,
                  traces=["WAVE"], doc="同樣的脈衝重複幾次、在儀器裡平均"),
        ParamSpec("period", label="重複週期", unit="s", display_unit="us", default="5 us",
                  limits=(1e-6, 0.1), measure_setting=True, traces=["WAVE"],
                  doc="兩個脈衝間隔多久，要讓樣品完全回復；比記錄長度短時自動加長。\n"
                      "觸發來源是 external 時，填外部觸發大約多久來一次（用來估時間、判斷等太久）"),
        ParamSpec("trigger", label="觸發來源", kind="enum", choices=["internal", "external"], default="internal",
                  measure_setting=True, traces=["WAVE"],
                  doc="internal：儀器自己依重複週期一直送\nexternal：QA 通道的 Trig In A 每來一次才送一發（跟其他儀器同步）"),
        ParamSpec("trigger_level", label="觸發電壓", unit="V", display_unit="V", default="0.5 V", limits=(-5, 5),
                  measure_setting=True, traces=["WAVE"], doc="Trig In A 高過這個電壓算一次觸發；只有 external 用得到"),
        ParamSpec("spec_span", label="頻譜範圍", unit="Hz", display_unit="MHz", default="20 MHz", limits=(1e3, 1e9),
                  measure_setting=True, sweepable=True, traces=["SPEC"], doc="以中心頻率為中心看多寬，一次最多 1 GHz"),
        ParamSpec("rbw", label="解析度 (RBW)", unit="Hz", display_unit="kHz", default="50 kHz", limits=(60, 1e6),
                  measure_setting=True, sweepable=True, traces=["SPEC"],
                  doc="每一格多寬（= 1 ÷ 積分時間）；要比頻率梳的間隔小 5 倍以上。越細雜訊底越低、量越久"),
        ParamSpec("spec_averages", label="頻譜平均", kind="int", limits=(1, 1 << 17), default=100, measure_setting=True,
                  traces=["SPEC"], doc="功率平均幾次。平均 N 次，雜訊底的起伏是 1/√N（100 次約 ±0.4 dB）"),
        ParamSpec("output", label="輸出", kind="bool", default=True,
                  doc="QA 通道 Input 與 Output 開關（量測開始時自動開）"),
        ParamSpec("ref_clock", label="參考時鐘", kind="enum", choices=["internal", "external"], default="internal",
                  doc="external：用背板 Ref In 的 10 MHz（或 100 MHz）當頻率基準，跟 VNA、訊號源同一個時鐘。\n"
                      "鎖不上會改回 internal 並說明原因"),
        ParamSpec("ref_status", label="時鐘狀態", kind="str", doc="現在用哪個時鐘、有沒有鎖定"),
        ParamSpec("ref_out", label="送出 10 MHz", kind="bool", default=False, doc="背板 Ref Out 送出 10 MHz 給其他儀器"),
        ParamSpec("trigger_out", label="送出觸發", kind="bool", default=False,
                  doc="QA 通道的 Marker A 在每一發時域量測的脈衝開始時送出一個短脈衝，給示波器或別台儀器觸發"),
        ParamSpec("overload", label="過載", kind="str", snapshot=False,
                  doc="最近 0.2 秒 QA 輸入 / 輸出有沒有超過範圍（空白 = 沒有）。輸入過載：波形失真，也可能損壞儀器——\n"
                      "把功率調低，或把輸入範圍調高"),
    ]

    def __init__(self, name: str, **kw: Any) -> None:
        self._s: Dict[str, Any] = {"center_freq": 5.0248e9, "span": 10e6, "points": 501, "power": -30.0,
                                   "input_range": -30.0, "averages": 1, "integration_time": 10e-6,
                                   "average_mode": "sequential", "output": False,
                                   "waveform": wf.DEFAULT, "pulse_length": 1e-6, "record_length": 2e-6, "record_start": 0.0,
                                   "time_step": 1e-9, "shots": 10000, "period": 5e-6, "trigger": "internal",
                                   "trigger_level": 0.5, "spec_span": 20e6, "rbw": 50e3, "spec_averages": 100,
                                   "ref_clock": "internal", "ref_out": False, "trigger_out": False}
        super().__init__(name, **kw)
        self._lock = threading.RLock()
        self._session: Any = None
        self._dev: Any = None
        self._sweeper: Any = None
        self._applied: Dict[str, Any] = {}       # 最後寫到儀器的中心頻率 / 範圍（有變才等 settle_s）
        self._x: Optional[np.ndarray] = None
        self._wave_set: Dict[str, Any] = {}      # 時域波形最後寫進儀器的設定（沒變就不重寫）
        self._long_pulse = False                 # 有 16W 選配：脈衝最長 32.768 µs
        self._sg_set: Dict[str, Any] = {}        # 各 SG 通道最後載入的脈衝（沒變就不重寫）
        self.last_overload = ""                  # 最近一次量測有沒有過載（量測程序寫進資料檔）
        self._n_sg = int(self.options.get("sg_channels", MAX_SG))
        self._turned_on = False
        for i in range(1, min(MAX_SG, self._n_sg) + 1):
            self.add_channel(SGChannel(self, f"sg{i}"))

    # ---- 連線 ------------------------------------------------------------------
    def open_transport(self):
        return None   # 走 zhinst-toolkit（LabOne Data Server），不用 VISA

    @property
    def settle_s(self) -> float:
        return float(self.options.get("settle_s", 0.5))

    def connect(self) -> None:
        if self.connected:
            return
        serial = str(self.options.get("device") or "").strip()
        if not serial:
            raise ConfigError(f"[{self.name}] instruments.yaml 要寫 device: <序號>（背板上的 devXXXXX）")
        try:
            from zhinst.toolkit import Session
        except ImportError as e:
            raise ConfigError(f"[{self.name}] 這台電腦沒有 zhinst 套件（{e}）。Lab Control 1.0.43 起會自動安裝；"
                              "請更新 Lab Control，或在它的 Python 環境執行 pip install -r requirements.txt") from e
        host = str(self.options.get("host") or "localhost").strip()
        port = int(self.options.get("port") or labone.PORT)
        seen: Optional[bool] = None                        # Data Server 有沒有看到這台儀器（None = 還沒連上 Data Server）
        try:
            started = labone.ensure_server(host, port)
            # 版本不同也先連上 Data Server，才說得出是哪一邊要更新（下面 check_server）
            self._session = Session(host, port, allow_version_mismatch=True)
            labone.check_server(self._session)
            seen = labone.wait_visible(self._session, serial, labone.FIND_WAIT_S if started else labone.SEEN_WAIT_S)
            labone.check_firmware(self._session, serial)
            kw = {"interface": str(self.options["interface"])} if self.options.get("interface") else {}
            self._dev = self._session.connect_device(serial, **kw)
        except InstrumentError as e:
            self._session = self._dev = None
            raise InstrumentError(f"[{self.name}] 連不到 SHFQC {serial}：{e}") from e
        except Exception as e:  # noqa: BLE001
            self._session = self._dev = None
            raise InstrumentError(f"[{self.name}] 連不到 SHFQC {serial}（Data Server {host}）：{e}。{labone.hint(host, seen)}") from e
        try:
            self._dev.check_compatibility()
        except Exception as e:  # noqa: BLE001
            self._session = self._dev = None
            raise InstrumentError(f"[{self.name}] zhinst 套件、LabOne Data Server、儀器韌體版本不一致：{e}。"
                                  "三者要同一版：LabOne 裝跟 Lab Control 搭配的版本，再用它更新儀器韌體") from e
        self.connected = True
        try:
            self._idn = self.idn()
            self.on_connect()
        except Exception:
            self.connected = False
            self._session = self._dev = None
            raise

    def idn(self) -> str:
        serial = str(self.options.get("device") or "")
        try:
            dtype = str(self._dev.device_type) if self._dev is not None else "SHFQC"
        except Exception:  # noqa: BLE001
            dtype = "SHFQC"
        return f"Zurich Instruments,{dtype},{serial}"

    def on_connect(self) -> None:
        """只讀：目前的中心頻率、範圍、輸出狀態，SG 通道數與各通道的頻率 / 功率。"""
        dev = self._dev
        with self._lock:
            try:
                n = len(dev.sgchannels)
            except Exception:  # noqa: BLE001
                n = MAX_SG
            self._n_sg = min(n, int(self.options.get("sg_channels", MAX_SG)), MAX_SG)
            try:
                self._long_pulse = "16W" in str(dev.features.options()).upper()
            except Exception:  # noqa: BLE001
                self._long_pulse = False
            self._wave_set, self._sg_set = {}, {}
            qa = dev.qachannels[QA]
            self._s["output"] = bool(int(qa.output.on()))
            try:
                ref = dev.system.clocks.referenceclock
                self._s["ref_clock"] = "external" if int(ref.in_.source()) == 1 else "internal"
                self._s["ref_out"] = bool(int(ref.out.enable()))
            except Exception:  # noqa: BLE001 - 讀不到就用預設值
                pass
            self._applied = {"center": float(qa.centerfreq()), "in": float(qa.input.range()),
                             "out": float(qa.output.range())}
            for ch in self.channels.values():
                if isinstance(ch, SGChannel) and ch.index < self._n_sg:
                    self._sg_read(ch)

    def close(self) -> None:
        with self._lock:
            if self._dev is not None and self._turned_on:
                try:                                   # 只關自己開的 QA 輸出；SG 輸出照使用者設定
                    self._dev.qachannels[QA].output.on(0)
                    self._dev.qachannels[QA].input.on(0)
                except Exception:  # noqa: BLE001
                    pass
            self._session = self._dev = self._sweeper = None
        self.connected = False

    def _need(self) -> Any:
        if self._dev is None:
            raise InstrumentError(f"[{self.name}] SHFQC 還沒連線")
        return self._dev

    def _settle(self, key: str, value: float) -> bool:
        changed = self._applied.get(key) is None or abs(float(self._applied[key]) - value) > 1e-6
        self._applied[key] = value
        return changed

    # ---- QA 參數（存在 driver，量測時一起寫到儀器）---------------------------------
    def _mk(name: str):  # noqa: N805 - 類別內產生 getter / setter
        def g(self) -> Any:
            return self._s[name]

        def s(self, v: Any) -> None:
            self._s[name] = v
            if name in ("center_freq", "span", "points"):
                self._x = None                      # 頻率軸跟著新的設定
        return g, s

    _get_center_freq, _set_center_freq = _mk("center_freq")
    _get_span, _set_span = _mk("span")
    _get_points, _set_points = _mk("points")
    _get_power, _set_power = _mk("power")
    _get_input_range, _set_input_range = _mk("input_range")
    _get_averages, _set_averages = _mk("averages")
    _get_integration_time, _set_integration_time = _mk("integration_time")
    _get_average_mode, _set_average_mode = _mk("average_mode")
    _get_waveform, _set_waveform = _mk("waveform")
    _get_pulse_length, _set_pulse_length = _mk("pulse_length")
    _get_record_length, _set_record_length = _mk("record_length")
    _get_record_start, _set_record_start = _mk("record_start")
    _get_time_step, _set_time_step = _mk("time_step")
    _get_shots, _set_shots = _mk("shots")
    _get_period, _set_period = _mk("period")
    _get_trigger, _set_trigger = _mk("trigger")
    _get_trigger_level, _set_trigger_level = _mk("trigger_level")
    _get_spec_span, _set_spec_span = _mk("spec_span")
    _get_rbw, _set_rbw = _mk("rbw")
    _get_spec_averages, _set_spec_averages = _mk("spec_averages")
    del _mk

    # ---- 參考時鐘、觸發輸出（馬上寫到儀器）------------------------------------------------
    CLOCK_WAIT_S = 15.0

    def _get_ref_clock(self) -> str:
        return self._s["ref_clock"]

    def _set_ref_clock(self, v: Any) -> None:
        want = str(v)
        with self._lock:
            if self._dev is not None:
                ref = self._dev.system.clocks.referenceclock
                code = 1 if want == "external" else 0
                if int(ref.in_.source()) != code:
                    ref.in_.source(code)
                self._applied, self._wave_set = {}, {}          # 換時鐘時合成器會重新鎖定：下次量之前重新等穩定
                if not self._wait_clock(code):
                    ref.in_.source(0)
                    self._s["ref_clock"] = "internal"
                    self._wait_clock(0)
                    raise InstrumentError(f"[{self.name}] 鎖不上外部參考時鐘，已改回 internal。"
                                          "確認背板 Ref In 有接乾淨的 10 MHz（或 100 MHz）、訊號源的 Ref Out 有打開")
            self._s["ref_clock"] = want

    def _wait_clock(self, code: int) -> bool:
        ref = self._dev.system.clocks.referenceclock
        end = time.monotonic() + self.CLOCK_WAIT_S
        while True:
            st = int(ref.in_.status())
            if st == 0 and int(ref.in_.sourceactual()) == code:
                return True
            if st == 1 or time.monotonic() > end:
                return False
            time.sleep(0.05)

    def _get_ref_status(self) -> str:
        dev = self._dev
        if dev is None or not self._lock.acquire(timeout=1.0):          # 正在量：不等
            return ""
        try:
            ref = dev.system.clocks.referenceclock
            src = {0: "內部", 1: "外部", 2: "ZSync"}.get(int(ref.in_.sourceactual()), "？")
            st = {0: "已鎖定", 1: "沒有鎖定", 2: "鎖定中"}.get(int(ref.in_.status()), "？")
            return f"{src}時鐘 {float(ref.in_.freq()) / 1e6:g} MHz，{st}"
        finally:
            self._lock.release()

    def _get_ref_out(self) -> bool:
        return bool(self._s["ref_out"])

    def _set_ref_out(self, on: Any) -> None:
        with self._lock:
            if self._dev is not None:
                out = self._dev.system.clocks.referenceclock.out
                if on:
                    out.freq(10e6)
                out.enable(int(bool(on)))
            self._s["ref_out"] = bool(on)

    def _get_trigger_out(self) -> bool:
        return bool(self._s["trigger_out"])

    def _set_trigger_out(self, on: Any) -> None:
        """Marker A ← 跟脈衝、示波器同一個觸發；關掉 → 改接用不到的軟體觸發。"""
        with self._lock:
            if self._dev is not None:
                self._dev.qachannels[QA].markers[0].source("chan0seqtrig0" if on else "swtrig0")
            self._s["trigger_out"] = bool(on)

    def _get_overload(self) -> str:
        """手冊 7.2：overrangecount = 最近 200 ms 過載幾次；輸入過載可能損壞儀器。"""
        dev = self._dev
        if dev is None or not self._lock.acquire(timeout=1.0):          # 正在量：不等
            return ""
        try:
            qa = dev.qachannels[QA]
            over = [t for t, io in (("輸入", qa.input), ("輸出", qa.output)) if int(io.overrangecount() or 0) > 0]
        finally:
            self._lock.release()
        return "、".join(over)

    def _get_output(self) -> bool:
        with self._lock:
            if self._dev is not None:
                try:
                    self._s["output"] = bool(int(self._dev.qachannels[QA].output.on()))
                except Exception:  # noqa: BLE001
                    pass
            return bool(self._s["output"])

    def _set_output(self, on: Any) -> None:
        on = bool(on)
        with self._lock:
            if self._dev is not None:
                was = self._get_output()
                qa = self._dev.qachannels[QA]
                qa.input.on(int(on))
                qa.output.on(int(on))
                if on and not was:
                    self._turned_on = True          # 程式關閉時只關自己打開的輸出
                elif not on:
                    self._turned_on = False
            self._s["output"] = on

    # ---- 量測 ------------------------------------------------------------------
    def configure(self, **settings: Any) -> None:
        settable = {k for k, p in self.parameters.items() if p.settable}
        unknown = set(settings) - settable
        if unknown:
            raise ConfigError(f"[{self.name}] 不認得的 SHFQC 設定：{sorted(unknown)}（可用：{sorted(settable)}）")
        self.guard_write()
        for k, v in settings.items():
            if v is not None and k != "output":
                self.parameters[k].set(v)
        self.plan()                                    # 範圍不合理的設定在量之前就報錯
        if any(settings.get(k) is not None for k in WAVE_KEYS):
            plan_wave(self._s, self._long_pulse)
        if any(settings.get(k) is not None for k in SPEC_KEYS):
            self._spec_plan()
        if settings.get("output") is not None:
            self.parameters["output"].set(settings["output"])
        elif self.options.get("output_on_configure", True):
            self.parameters["output"].set(True)

    def plan(self) -> Dict[str, Any]:
        """目前的設定 → 合成器中心、掃描偏移、輸出範圍與振幅、輸入範圍。"""
        s = self._s
        c, half = float(s["center_freq"]), float(s["span"]) / 2
        center = plan_center(c - half, c + half, QA_SYNTH, "掃描")
        out_rng, gain = plan_power(float(s["power"]))
        return {"center": center, "start": c - half - center, "stop": c + half - center,
                "points": int(s["points"]), "out": out_rng, "gain": gain,
                "in": _db_step(float(s["input_range"]), *IN_RANGE),
                "averages": int(s["averages"]), "integration_time": float(s["integration_time"]),
                "average_mode": str(s["average_mode"])}

    def trace_list(self) -> List[str]:
        """instruments.yaml 有寫 traces（舊版的設定）時也一定有時域波形與頻譜。"""
        return list(dict.fromkeys([*super().trace_list(), *self.TIME_TRACES, *self.POWER_TRACES]))

    def trace_names(self) -> List[str]:
        return self.trace_list()

    def _trace(self, name: Optional[str]) -> str:
        n = str(name or "S21")
        n = self.TRACE_ALIASES.get(n, n)
        if n not in self.trace_list():
            raise ConfigError(f"[{self.name}] 沒有 {name} 這條量測（可用：{self.trace_list()}）")
        return n

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        trace = self._trace(name)
        if trace in self.TIME_TRACES:
            return XAxis(plan_wave(self._s, self._long_pulse)["t"], "Time", "s")
        if trace in self.POWER_TRACES:
            p = self._spec_plan()
            return XAxis(float(self._s["center_freq"]) + np.linspace(-p["span"] / 2, p["span"] / 2, p["points"]),
                         "Frequency", "Hz")
        if self._x is None:
            p = self.plan()
            self._x = p["center"] + np.linspace(p["start"], p["stop"], p["points"])
        return XAxis(np.asarray(self._x, dtype=float), "Frequency", "Hz")

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        trace = self._trace(name)
        with self._lock:
            dev = self._need()
            out = (self._acquire_wave if trace in self.TIME_TRACES else
                   self._acquire_spec if trace in self.POWER_TRACES else self._acquire_s21)(dev)
            try:
                self.last_overload = self._get_overload()
            except Exception:  # noqa: BLE001 - 讀不到過載不影響這一筆
                self.last_overload = ""
            return out

    def _sweep(self, dev: Any, p: Dict[str, Any], psd: bool, what: str) -> np.ndarray:
        self._wave_set = {}                     # Sweeper 會換掉脈衝波形、觸發與序列程式：下次量時域要重寫
        sw = self._sweeper
        if sw is None:
            sw = self._sweeper = self._session.modules.shfqa_sweeper
        sw.device(dev)
        sw.rf.channel(QA)
        sw.rf.center_freq(p["center"])
        sw.rf.input_range(p["in"])
        sw.rf.output_range(p["out"])
        sw.sweep.start_freq(p["start"])
        sw.sweep.stop_freq(p["stop"])
        sw.sweep.num_points(p["points"])
        sw.sweep.oscillator_gain(p["gain"])
        sw.sweep.psd(psd)                       # 每次都寫：量完頻譜再量 S21 要關掉
        sw.average.integration_time(p["integration_time"])
        sw.average.num_averages(p["averages"])
        sw.average.mode(p["average_mode"])
        n = p["points"] * p["averages"]
        self.read_progress = prog = ReadProgress(what, n * (p["integration_time"] + SWEEP_GAP_S), p["points"], p["averages"])
        try:
            with prog, labone.sweep_progress(prog.update):
                res = sw.run()
        except Exception as e:  # noqa: BLE001
            raise InstrumentError(f"[{self.name}] SHFQC {what}失敗：{e}") from e
        return np.asarray(res["vector"] if isinstance(res, dict) else res, dtype=complex).ravel()

    def _acquire_s21(self, dev: Any) -> np.ndarray:
        p = self.plan()
        self._front_end(dev, p)
        vec = self._sweep(dev, p, False, "掃頻")
        self._x = p["center"] + np.linspace(p["start"], p["stop"], vec.size)
        if self.options.get("normalize", True):
            # Sweeper 的結果是收到的電壓（V rms，zhinst.utils 的 plot 用 volt_rms_to_dbm 換成 dBm）；
            # 除以送出的電壓（輸出功率換成 50 Ω 上的 V rms）→ 跟 VNA 一樣的 S21（★上機用 loopback 確認 ≈ 0 dB）
            vec = vec / v_rms(p["out"] + 20 * math.log10(max(p["gain"], 1e-12)))
        return vec

    def _spec_plan(self) -> Dict[str, Any]:
        p = plan_spec(self._s)
        c = float(self._s["center_freq"])
        p["center"] = plan_center(c - p["span"] / 2, c + p["span"] / 2, QA_SYNTH, "頻譜")
        return p

    def _acquire_spec(self, dev: Any) -> np.ndarray:
        """頻譜：振盪器的振幅設 0（不送訊號），用 Sweeper 的功率頻譜密度（PSD）模式一個頻率一個頻率量收到的功率（★未實機驗證）。

        結果是 V rms² / Hz；× RBW（= 1 ÷ 積分時間）÷ 50 Ω = 每一格的功率。傳回 √(功率，mW)，所以 20·log10 就是 dBm、
        平方就是 mW。不能用示波器做：硬體平均是把波形相加，跟觸發沒有固定相位的訊號會被平均掉。
        合成器中心（200 MHz 的倍數）那一點常有儀器自己的直流偏移，不是樣品的訊號。"""
        p = self._spec_plan()
        c = float(self._s["center_freq"])
        out_rng, _gain = plan_power(float(self._s["power"]))
        q = {"center": p["center"], "in": _db_step(float(self._s["input_range"]), *IN_RANGE), "out": out_rng,
             "start": c - p["span"] / 2 - p["center"], "stop": c + p["span"] / 2 - p["center"], "points": p["points"],
             "gain": 0.0, "integration_time": p["integration_time"], "averages": p["averages"], "average_mode": "sequential"}
        self._front_end(dev, q, send=False)
        psd = self._sweep(dev, q, True, "頻譜").real
        return np.sqrt(np.maximum(psd, 0.0) * p["rbw"] / 50.0 * 1e3).astype(complex)

    def _front_end(self, dev: Any, p: Dict[str, Any], send: bool = True) -> None:
        """中心頻率、範圍、輸入輸出開關先寫到儀器，有變就等 settle_s（手冊 5.2.1：換完至少等 0.5 秒再量）。

        send=False：只收（頻譜），輸出開關照原本的。"""
        qa = dev.qachannels[QA]
        wait = False
        for io in (qa.input, qa.output):  # RF path（0.5–8.5 GHz）；有人在 LabOne 切到 LF path 的話中心頻率不算數
            if not int(io.rflfpath()):
                io.rflfpath(1)
                wait = True
        if self._settle("center", p["center"]):
            qa.centerfreq(p["center"])
            self._same_center(p["center"], float(qa.centerfreq()))
            wait = True
        if self._settle("in", p["in"]):
            qa.input.range(p["in"])
            wait = True
        if self._settle("out", p["out"]):
            qa.output.range(p["out"])
            wait = True
        if is_live_reading() or not send:  # 即時曲線：輸出開或關都照讀、不替使用者開；只確定接收端是開的
            if not int(qa.input.on()):
                qa.input.on(1)
                wait = True
        elif not self._get_output():
            self._set_output(True)
            wait = True
        if wait and self.settle_s > 0:
            time.sleep(self.settle_s)

    def _same_center(self, want: float, got: float) -> None:
        """LabOne 會把不合格的中心頻率改成最近的合格值而不報錯：不一樣就停，免得整條曲線的頻率是錯的。"""
        if abs(want - got) > 1.0:
            self._applied.pop("center", None)
            raise InstrumentError(f"[{self.name}] 合成器中心頻率設 {want / 1e9:g} GHz，儀器實際是 {got / 1e9:g} GHz："
                                  "LabOne 版本的頻率步進跟程式不同")

    # ---- 時域波形 ---------------------------------------------------------------
    def _acquire_wave(self, dev: Any) -> np.ndarray:
        """送脈衝、記錄收到的波形（★未實機驗證）。

        頻譜模式的「脈衝」輸出：振盪器（中心頻率 − 合成器中心）× envelope（脈衝波形）。序列器每一發先把振盪器相位歸零，
        再用同一個觸發（Sequencer Trigger 1）同時啟動 envelope 與示波器；示波器在儀器裡平均 shots 次。
        示波器記錄的是降頻後的複數波形（以合成器中心為 0），所以還要乘 exp(−i2πf_osc·t) 解調。
        振幅跟 S21 用同一個基準（收到 / 送出，loopback = 0 dB）：脈衝的平坦段等於那個頻率的 S21
        （波形振幅 1 = 設定的功率；振幅設 0.5 的那段，讀到的也是一半）。"""
        c = float(self._s["center_freq"])
        sgs = [ch for ch in self.channels.values() if isinstance(ch, SGChannel) and ch.index < self._n_sg
               and ch._s["mode"] == PULSE and ch._s["output"]]
        lead = sg_lead([ch._s["delay"] for ch in sgs])
        envs = {ch.key: pulse_env(ch._s["waveform"], ch._s["pulse_length"]) for ch in sgs}
        w = plan_wave(self._s, self._long_pulse, max([ch._s["delay"] + envs[ch.key].size / FS for ch in sgs], default=0.0), lead)
        w["lead"], w["external"] = (lead if sgs else None), self._s["trigger"] == "external"
        out_rng, gain = plan_power(float(self._s["power"]))
        center = plan_center(c, c, QA_SYNTH, "脈衝頻率")
        f_osc = c - center
        self._front_end(dev, {"center": center, "out": out_rng, "in": _db_step(float(self._s["input_range"]), *IN_RANGE)})
        qa, scope = dev.qachannels[QA], dev.scopes[0]
        try:
            for ch in sgs:
                self._sg_load(ch, dev.sgchannels[ch.index], envs[ch.key], lead)
            self._write_wave(qa, scope, w, f_osc, gain)
            # 示波器不回報平均到第幾次：用「每一發的長度 × 平均次數」對時間
            self.read_progress = ReadProgress("時域", w["duration"], waiting="等外部觸發" if w["external"] else "")
            with self.read_progress:
                scope.run(single=True)                   # 示波器先等觸發，再讓序列器開始送
                qa.generator.enable_sequencer(single=True)
                self._wait_scope(qa, scope, w["duration"], w["external"])
                data, _range, _time = scope.read(timeout=10)
        except (InstrumentBusy, InstrumentError):
            raise
        except Exception as e:  # noqa: BLE001
            self._wave_set, self._sg_set = {}, {}
            raise InstrumentError(f"[{self.name}] SHFQC 時域量測失敗：{e}") from e
        z = fold_wave(data[0], f_osc, w)
        if self.options.get("normalize", True):
            z = z / v_rms(out_rng + 20 * math.log10(max(gain, 1e-12)))
        return z

    def _write_wave(self, qa: Any, scope: Any, w: Dict[str, Any], f_osc: float, gain: float) -> None:
        """把有變的設定寫進儀器（即時圖一直讀時大多沒變：只要重新觸發）。"""
        old = self._wave_set
        new = {"osc": (f_osc, gain), "pulse": w["env"].tobytes(),
               "trig": float(self._s["trigger_level"]) if w["external"] else None,
               "prog": (w["shots"], w["period"], w["lead"], w["external"]),
               "scope": (w["n"], w["shots"], w["start"])}
        self._wave_set = {}                             # 寫到一半失敗 → 下次全部重寫
        if not old:
            qa.generator.enable(0)
            qa.mode("spectroscopy")
            qa.spectroscopy.envelope.delay(0.0)
            qa.spectroscopy.envelope.enable(1)
            qa.spectroscopy.trigger.channel("chan0seqtrig0")
            scope.time(0)                               # 2 GSa/s
        if old.get("osc") != new["osc"]:
            qa.oscs[0].freq(f_osc)
            qa.oscs[0].gain(gain)
        if old.get("pulse") != new["pulse"]:
            qa.spectroscopy.envelope.wave(np.array(w["env"], dtype=np.complex128))
        if w["external"] and old.get("trig") != new["trig"]:
            qa.triggers[0].level(new["trig"])
            qa.triggers[0].imp50(1)
            qa.generator.auxtriggers[0].channel("chan0trigin0")
        if old.get("prog") != new["prog"]:
            qa.generator.load_sequencer_program(wave_program(*new["prog"]))
            qa.generator.ready.wait_for_state_change(1, timeout=10)
        if old.get("scope") != new["scope"]:
            scope.configure(input_select={0: "channel0_signal_input"}, num_samples=w["n"],
                            trigger_input="channel0_sequencer_trigger0", num_averages=w["shots"],
                            trigger_delay=w["start"])
        if old != new:
            self._session.sync()                        # 確定設定都到儀器了才開始觸發
        self._wave_set = new

    def _wait_scope(self, qa: Any, scope: Any, duration: float, external: bool = False) -> None:
        """等示波器收完（enable 變回 0）；即時曲線在等的時候，量測拿走儀器就停下來讓出。外部觸發：多給 3 倍時間。"""
        limit = duration * (4 if external else 1.5) + 5.0
        end = time.monotonic() + limit
        while int(scope.enable()):
            if self.taken_by_other():
                self._stop_wave(qa, scope)
                raise InstrumentBusy(f"[{self.name}] 量測開始，即時曲線先讓出儀器")
            if time.monotonic() > end:
                self._stop_wave(qa, scope)
                if external:
                    raise InstrumentError(f"[{self.name}] 外部觸發不夠（等了 {limit:.0f} s 還沒收滿平均次數）："
                                          "確認 QA 通道 Trig In A 有訊號、「觸發電壓」低於它的高電位、「重複週期」填的是它的間隔")
                raise InstrumentError(f"[{self.name}] SHFQC 示波器等不到觸發（等了 {limit:.0f} s）："
                                      "確認 LabOne 裡沒有別的程式在用這台的 Sequencer / Scope")
            time.sleep(min(0.02, max(0.002, duration / 20)))

    def _stop_wave(self, qa: Any, scope: Any) -> None:
        self._wave_set = {}
        for node in (qa.generator, scope):
            try:
                node.enable(0)
            except Exception:  # noqa: BLE001
                pass

    def acquire_many(self, names: List[str], temporary: bool = False) -> Dict[str, np.ndarray]:
        """同一種量測只量一次（QA0 / S21 是同一條）；S21 與時域波形各量一次。"""
        got: Dict[str, np.ndarray] = {}
        for n in dict.fromkeys(names or ["S21"]):
            k = self._trace(n)
            if k not in got:
                got[k] = self.acquire(k)
        return {n: got[self._trace(n)] for n in dict.fromkeys(names or ["S21"])}

    # ---- Labber 檔的設定欄 ----------------------------------------------------------
    LABBER_NAMES = {"enabled": "{trace} - Enabled", "output": "Output enabled", "power": "Output power",
                    "center": "Center frequency", "span": "Span", "points": "# of points",
                    "averages": "# of averages", "integration": "Integration time",
                    "in_range": "Input range", "out_range": "Output range", "synth": "Synthesizer frequency",
                    "pulse_length": "Pulse length", "record_length": "Record length", "record_start": "Record start",
                    "time_step": "Time step", "shots": "# of waveform averages", "period": "Repetition period",
                    "spec_span": "Spectrum span", "rbw": "Resolution bandwidth", "spec_averages": "# of spectrum averages"}

    def labber_settings(self, name: Optional[str] = "S21") -> List[list]:
        return self.labber_settings_for(name, dict(self._s), self._x, self.options)

    @classmethod
    def labber_settings_for(cls, name: Optional[str], values: Dict[str, Any], x: Optional[np.ndarray],
                            options: Dict[str, Any]) -> List[list]:
        names = {k: v.replace("{trace}", str(name or "S21")) for k, v in
                 {**cls.LABBER_NAMES, **(options.get("labber_setting_names") or {})}.items()}
        c = values.get
        if name in cls.TIME_TRACES:                    # 時域波形：載波、功率、範圍 ＋ 脈衝與記錄的設定
            try:
                rng = plan_power(float(c("power")))[0]
            except (ConfigError, TypeError):
                rng = float("nan")
            return [
                [names["enabled"], 1.0, ""],
                [names["output"], 1.0 if c("output") in (None, True) else 0.0, ""],
                [names["power"], float(c("power") if c("power") is not None else float("nan")), "dBm"],
                [names["center"], float(c("center_freq") or 0), "Hz"],
                [names["in_range"], float(c("input_range") if c("input_range") is not None else float("nan")), "dBm"],
                [names["out_range"], rng, "dBm"],
            ] + [[names[k], float(c(k) if c(k) is not None else float("nan")), "" if k == "shots" else "s"]
                 for k in WAVE_KEYS if k != "waveform"]              # Labber 的設定欄只放數字；波形在 .nc 與方案裡
        if name in cls.POWER_TRACES:                   # 頻譜：數值是 √(每一格的功率，mW)
            return [
                [names["enabled"], 1.0, ""],
                [names["center"], float(c("center_freq") or 0), "Hz"],
                [names["in_range"], float(c("input_range") if c("input_range") is not None else float("nan")), "dBm"],
            ] + [[names[k], float(c(k) if c(k) is not None else float("nan")), "" if k == "spec_averages" else "Hz"]
                 for k in SPEC_KEYS]
        span = float(c("span") or 0)
        center = float(c("center_freq") or 0)
        if x is not None and len(x) > 1:
            center, span = (float(x[0]) + float(x[-1])) / 2, float(x[-1]) - float(x[0])
        try:
            rng, _gain = plan_power(float(c("power") if c("power") is not None else -30))
            synth = plan_center(center - span / 2, center + span / 2)
        except ConfigError:
            rng, synth = float("nan"), float("nan")
        return [
            [names["enabled"], 1.0, ""],
            [names["output"], 1.0 if c("output") in (None, True) else 0.0, ""],
            [names["power"], float(c("power") if c("power") is not None else float("nan")), "dBm"],
            [names["center"], center, "Hz"],
            [names["span"], span, "Hz"],
            [names["points"], float(len(x)) if x is not None else float(c("points") or 0), ""],
            [names["averages"], float(c("averages") or 1), ""],
            [names["integration"], float(c("integration_time") or 0), "s"],
            [names["in_range"], float(c("input_range") if c("input_range") is not None else float("nan")), "dBm"],
            [names["out_range"], rng, "dBm"],
            [names["synth"], synth, "Hz"],
        ]

    # ---- SG 通道 ----------------------------------------------------------------
    def _sg_check(self, ch: SGChannel) -> Any:
        if ch.index >= self._n_sg:
            raise ConfigError(f"[{self.name}] 這台 SHFQC 只有 {self._n_sg} 個 SG 通道，沒有 {ch.key.upper()}")
        return self._dev.sgchannels[ch.index] if self._dev is not None else None

    def _sg_read_output(self, ch: SGChannel) -> bool:
        with self._lock:
            sg = self._sg_check(ch)
            if sg is not None:
                try:
                    ch._s["output"] = bool(int(sg.output.on()))
                except Exception:  # noqa: BLE001
                    pass
            return bool(ch._s["output"])

    def _sg_read(self, ch: SGChannel) -> None:
        """連線時讀 SG 通道目前的頻率、功率（只讀）。"""
        sg = self._dev.sgchannels[ch.index]
        try:
            synth = int(sg.synthesizer())
            center = float(self._dev.synthesizers[synth].centerfreq())
            ch._s["freq"] = center + float(sg.oscs[0].freq())
            amp = abs(complex(float(sg.sines[0].i.cos.amplitude()), float(sg.sines[0].q.cos.amplitude())))
            amp = max(amp, abs(complex(float(sg.sines[0].i.sin.amplitude()), float(sg.sines[0].q.sin.amplitude()))))
            rng = float(sg.output.range())
            ch._s["power"] = rng + 20 * math.log10(amp) if amp > 0 else -100.0
            ch._s["output"] = bool(int(sg.output.on()))
            ch._s["phase"] = float(sg.sines[0].phaseshift())
        except Exception:  # noqa: BLE001 - 讀不到就用預設值
            pass

    def _sg_output(self, ch: SGChannel, on: bool) -> None:
        with self._lock:
            sg = self._sg_check(ch)
            if sg is not None:
                if on:
                    self._sg_write(ch, sg)                  # 開之前先把頻率、功率寫好
                sg.output.on(int(on))
            ch._s["output"] = on

    def _sg_apply(self, ch: SGChannel, **new: Any) -> None:
        with self._lock:
            sg = self._sg_check(ch)
            old = dict(ch._s)
            ch._s.update(new)
            if sg is None:
                return
            try:
                self._sg_write(ch, sg)
            except Exception:
                ch._s.update(old)
                raise

    def _sg_write(self, ch: SGChannel, sg: Any) -> None:
        """頻率：合成器中心（兩個通道共用）＋ 振盪器；功率：範圍（5 dB 一級）＋ 正弦 I/Q 振幅（單邊帶）。"""
        dev = self._dev
        f, p = float(ch._s["freq"]), float(ch._s["power"])
        synth = int(sg.synthesizer())
        cur = float(dev.synthesizers[synth].centerfreq())
        wait = False
        if abs(f - cur) > BAND - 1e6:
            mates = [o for o in self.channels.values() if isinstance(o, SGChannel) and o is not ch
                     and o.index < self._n_sg and int(dev.sgchannels[o.index].synthesizer()) == synth]
            busy = [o for o in mates if bool(int(dev.sgchannels[o.index].output.on()))]
            if busy:
                raise ConfigError(
                    f"[{self.name}] {ch.key.upper()} 和 {busy[0].key.upper()} 共用同一個合成器（中心 {cur / 1e9:g} GHz），"
                    f"{busy[0].key.upper()} 開著時 {ch.key.upper()} 只能在 {(cur - BAND) / 1e9:g}–{(cur + BAND) / 1e9:g} GHz")
            cur = plan_center(f, f, SG_SYNTH, f"{ch.key.upper()} 頻率")
            dev.synthesizers[synth].centerfreq(cur)
            self._same_center(cur, float(dev.synthesizers[synth].centerfreq()))
            wait = True
        rng = _db_step(p, *OUT_RANGE)
        amp = float(min(1.0, 10 ** ((p - rng) / 20)))
        if abs(float(sg.output.range()) - rng) > 1e-6:
            sg.output.range(rng)
            wait = True
        sg.output.rflfpath(1)                           # RF path
        sg.oscs[0].freq(f - cur)
        s0 = sg.sines[0]
        s0.oscselect(0)
        s0.harmonic(1)
        s0.phaseshift(float(ch._s["phase"]))
        awg = sg.awg
        if ch._s["mode"] == PULSE:                      # AWG 的 I、Q 波形 × 振盪器（單邊帶；手冊 4.1.3 Table 4.7）
            s0.i.enable(0)
            s0.q.enable(0)
            awg.outputamplitude(amp)
            for i, gains in enumerate(((1.0, -1.0), (1.0, 1.0))):
                for j, g in enumerate(gains):
                    awg.outputs[i].gains[j](g)
            awg.modulation.enable(1)
        else:
            if self._sg_set.pop(ch.key, None) is not None:
                awg.enable(0)
            awg.modulation.enable(0)
            s0.i.cos.amplitude(amp)                     # 單邊帶：I = cos、Q = sin（手冊 4.1.1 Table 4.2）
            s0.i.sin.amplitude(0.0)
            s0.q.sin.amplitude(amp)
            s0.q.cos.amplitude(0.0)
            s0.i.enable(1)
            s0.q.enable(1)
        if wait and self.settle_s > 0:
            time.sleep(self.settle_s)

    def _sg_load(self, ch: SGChannel, sg: Any, env: np.ndarray, lead: int) -> None:
        """把 SG 的脈衝載進 AWG，讓它等 QA 的觸發（Sequencer Trigger Output 2）。沒變就不重寫；一直等著不會輸出。"""
        gap, wave = plan_sg(env, float(ch._s["delay"]), lead)
        old, new = self._sg_set.get(ch.key) or {}, {"prog": (wave.size, gap), "wave": wave.tobytes()}
        if old == new:
            return
        self._sg_set.pop(ch.key, None)                  # 寫到一半失敗 → 下次全部重寫
        from zhinst.toolkit import Waveforms

        awg = sg.awg
        awg.enable(0)
        if not old:
            awg.auxtriggers[0].channel("chan0seqtrig1")
            awg.auxtriggers[0].slope("rising_edge")
        if old.get("prog") != new["prog"]:
            awg.load_sequencer_program(sg_program(wave.size, gap))
            awg.ready.wait_for_state_change(1, timeout=10)
        ws = Waveforms()
        ws.assign_waveform(0, wave.real.copy(), wave.imag.copy())
        awg.write_to_waveform_memory(ws)
        self._session.sync()
        awg.enable_sequencer(single=True)               # 程式是無窮迴圈：一直等觸發
        self._sg_set[ch.key] = new
