"""Zurich Instruments SHFQC+（1.0.43；**未實機驗證**，依 SHFQC+ User Manual 26.10 與 zhinst-toolkit 撰寫）。

QA 通道 Output → 樣品 → QA 通道 Input，兩種量測（量測方塊的「量測通道」）：

* S21：跟 VNA 一樣掃頻，用 SHFQA Sweeper（頻譜模式）。設定：中心頻率、span、點數、功率、輸入範圍、平均、
  積分時間（相當於 VNA 的 IF 頻寬）。
* WAVE（時域波形）：在中心頻率送一個脈衝，用示波器記錄收到的波形，看得到上升、穩態與脈衝結束後的衰減。
  設定：脈衝波形（方波或自己編的，最多 4096 點；core/waveform.py）、脈衝長度、記錄長度、記錄起點、時間解析度、平均次數、重複週期。做法見 _acquire_wave。

SG 通道（sg1–sg6，連線時依實際台數）可以當連續波輸出：輸出開關、頻率、功率，都能在流程圖固定或掃描。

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
      host: localhost           # LabOne Data Server（裝 LabOne 的電腦；預設這台）
      interface: 1GbE           # 或 USB
      # port: 8004              # Data Server 埠（預設 8004）
      # sg_channels: 6          # 最多用幾個 SG 通道（實際以儀器為準）
      # normalize: true         # S21 = 收到的電壓 / 送出的電壓（loopback ≈ 0 dB）；false = Sweeper 原始值（V rms）

zhinst 套件要跟 LabOne Data Server 同版本（LabOne 25.04 → zhinst 25.4.*，見 requirements.txt）。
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
from ...core.registry import register_driver

GRID = 200e6                 # 合成器中心頻率的步進（RF path；手冊 1.9.1、5.2.1。給別的值 LabOne 會自己改成最近的倍數）
BAND = 500e6                 # 一次頻寬 ±500 MHz（RF path，手冊 6.2 Table 6.4）
QA_SYNTH = (1e9, 8e9)        # QA 合成器範圍
SG_SYNTH = (0.6e9, 8e9)      # SG 合成器範圍
OUT_RANGE = (-30.0, 10.0)    # 輸出功率範圍（RF path），5 dB 一級
IN_RANGE = (-50.0, 10.0)     # 輸入功率範圍（RF path），5 dB 一級
QA = 0                       # SHFQC+ 只有一個 QA 通道
MAX_SG = 6


def _db_step(v: float, lo: float, hi: float, up: bool = True) -> float:
    """取 5 dB 一級（up：不小於 v 的最小一級）並限制在範圍內。"""
    s = math.ceil(v / 5 - 1e-9) * 5 if up else round(v / 5) * 5
    return float(min(hi, max(lo, s)))


FS = 2e9                     # QA 取樣率（示波器與脈衝波形都是 2 GSa/s 的複數）
SCOPE_GRAIN, SCOPE_MAX = 16, 1 << 16        # 示波器記錄長度：16 點的倍數，單通道最多 64 kSa（手冊 Scope Tab）
PULSE_MAX = 1 << 15          # 沒編輯過的方波最多 32 kSa（有 16W 選配 64 kSa；手冊 Table 5.19）；編輯的波形最多 wf.MAX_POINTS = 4096 點
DELAY_GRAIN = 4              # 示波器觸發延遲：2 ns = 4 點
SEQ_GRAIN = 16               # playZero 的長度是 16 點的倍數
SETTLE_SAMPLES = 160         # 振盪器相位歸零 → 觸發（80 ns，跟官方 Sweeper 的 settling time 一樣）
WAVE_MARGIN = 1e-6           # 記錄與脈衝都結束後，至少再等這麼久才送下一發
WAVE_KEYS = ("waveform", "pulse_length", "record_length", "record_start", "time_step", "shots", "period")


def plan_wave(s: Dict[str, Any], long_pulse: bool = False) -> Dict[str, Any]:
    """時域波形的設定 → 儀器用的點數（也給預估時間用）。

    n：記錄幾點；m：每幾點平均成一點；env：脈衝的取樣點（|A| ≤ 1）；pulse：脈衝幾點；period：每一發的長度（點，含 SETTLE_SAMPLES）；
    t：每一點的時間（s，從觸發 = 脈衝開始送出算起）；duration：全部平均完要多久（s）。"""
    text, top = s.get("waveform") or wf.DEFAULT, PULSE_MAX * (2 if long_pulse else 1)
    if wf.is_plain_square(wf.parse(text)):
        env = wf.compile_waveform(text, float(s["pulse_length"]), 1 << 20)
        if env.size > top:
            raise ConfigError(f"脈衝長度 {env.size / FS * 1e6:.6g} µs 超過這台 SHFQC 的上限 {top / FS * 1e6:.6g} µs")
    else:
        env = wf.compile_waveform(text, float(s["pulse_length"]))
    pulse = env.size
    n = max(SCOPE_GRAIN, int(math.ceil(float(s["record_length"]) * FS / SCOPE_GRAIN - 1e-6)) * SCOPE_GRAIN)
    if n > SCOPE_MAX:
        raise ConfigError(f"記錄長度 {float(s['record_length']) * 1e6:.6g} µs 超過 SHFQC 一次可記錄的 "
                          f"{SCOPE_MAX / FS * 1e6:.6g} µs")
    m = max(1, int(round(float(s["time_step"]) * FS)))
    if m > n:
        raise ConfigError(f"時間解析度 {float(s['time_step']) * 1e9:.6g} ns 比記錄長度還長")
    start = round(float(s["record_start"]) * FS / DELAY_GRAIN) * DELAY_GRAIN / FS       # 示波器延遲 2 ns 一格（手冊 Table 5.55）
    need = max(start + n / FS, pulse / FS) + WAVE_MARGIN            # 重複週期不夠長時自動加長
    period = int(math.ceil(max(float(s["period"]), need) * FS / SEQ_GRAIN - 1e-6)) * SEQ_GRAIN
    shots = max(1, int(s["shots"]))
    k = n // m
    return {"n": n, "m": m, "env": env, "pulse": pulse, "start": start, "period": period, "shots": shots,
            "t": start + (np.arange(k) * m + (m - 1) / 2) / FS, "duration": shots * period / FS}


def wave_program(shots: int, period: int) -> str:
    """每一發：振盪器相位歸零（每次的相位才一樣，平均不會互相抵消）→ 80 ns 後觸發脈衝與示波器。

    順序照官方 Sweeper 的序列程式（zhinst.utils.shf_sweeper）；已用 zhinst-core 25.4.0 的編譯器編過。"""
    return (f"setTrigger(0);\n"
            f"repeat ({int(shots)}) {{\n"
            f"  playZero({SETTLE_SAMPLES});\n"
            f"  resetOscPhase();\n"
            f"  playZero({int(period) - SETTLE_SAMPLES});\n"
            f"  setTrigger(1);\n"
            f"  setTrigger(0);\n"
            f"}}\n")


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


class SGChannel(Channel):
    """SG 通道：連續波輸出（正弦產生器，不用 AWG）。頻率是實際輸出頻率 = 合成器中心 + 振盪器頻率。"""

    PARAMS = [
        ParamSpec("output", label="輸出", kind="bool", default=False,
                  doc="sgchannels/n/output/on（手冊 4.1.1）"),
        ParamSpec("freq", label="頻率", unit="Hz", display_unit="GHz", limits=(0.1e9, 8.5e9), default="5 GHz",
                  sweepable=True,
                  doc="合成器中心（200 MHz 倍數，SG1&2、3&4、5&6 共用）＋ 振盪器 oscs/0/freq（±500 MHz）"),
        ParamSpec("power", label="功率", unit="dBm", display_unit="dBm", limits=(-100, 10), default="-30 dBm",
                  sweepable=True,
                  doc="輸出範圍 output/range（5 dB 一級）＋ 正弦振幅 sines/0/i,q（手冊 4.1.1）；★上機確認實際功率"),
    ]

    @property
    def index(self) -> int:
        return int(self.key[2:]) - 1

    def __init__(self, parent: "SHFQC", key: str) -> None:
        self._s: Dict[str, Any] = {"output": False, "freq": 5e9, "power": -30.0}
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


@register_driver("zi.shfqc")
class SHFQC(Instrument, TraceAcquirer):
    sim_driver = "sim.shfqc"
    MEASURE_KIND = "shfqc"
    TRACES = ["S21", "WAVE"]
    TIME_TRACES = ("WAVE",)
    TRACE_LABELS = {"S21": "掃頻", "WAVE": "時域波形"}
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
                  measure_setting=True, sweepable=True,
                  doc="輸出範圍（5 dB 一級）＋ 振盪器振幅；功率 = 範圍 + 20·log10(振幅)"),
        ParamSpec("input_range", label="輸入範圍", unit="dBm", display_unit="dBm", default="-20 dBm",
                  limits=IN_RANGE, measure_setting=True,
                  doc="QA 輸入能收的最大功率（5 dB 一級）；收到的訊號要小於它，太大會飽和（面板 Over 燈亮紅）"),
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
        ParamSpec("pulse_length", label="脈衝長度", unit="s", display_unit="us", default="2 us",
                  limits=(2e-9, 2 * PULSE_MAX / FS), measure_setting=True, sweepable=True, traces=["WAVE"],
                  doc="波形裡的 L。沒編輯過的方波最長 16.384 µs（有 16W 選配 32.768 µs），其他波形最長 2.048 µs；\n"
                      "波形沒有用到 L 時，改這個不會有作用"),
        ParamSpec("record_length", label="記錄長度", unit="s", display_unit="us", default="5 us",
                  limits=(SCOPE_GRAIN / FS, SCOPE_MAX / FS), measure_setting=True, traces=["WAVE"],
                  doc="示波器記錄多久，最長 32.768 µs；要看脈衝結束後的衰減就設得比脈衝長"),
        ParamSpec("record_start", label="記錄起點", unit="s", display_unit="us", default="0 us",
                  limits=(-4e-6, 131e-6), measure_setting=True, traces=["WAVE"],
                  doc="從脈衝開始送出後多久開始記錄（0 = 同時）；訊號經過儀器內部與線路，大約晚 0.2 µs 才出現"),
        ParamSpec("time_step", label="時間解析度", unit="s", display_unit="ns", default="10 ns",
                  limits=(1 / FS, 1e-6), measure_setting=True, traces=["WAVE"],
                  doc="幾 ns 平均成一點（最細 0.5 ns）；越長雜訊越小、檔案越小，太長會看不到快的變化"),
        ParamSpec("shots", label="波形平均", kind="int", limits=(1, 1 << 16), default=1000, measure_setting=True,
                  traces=["WAVE"], doc="同樣的脈衝重複幾次、在儀器裡平均"),
        ParamSpec("period", label="重複週期", unit="s", display_unit="us", default="20 us",
                  limits=(1e-6, 0.1), measure_setting=True, traces=["WAVE"],
                  doc="兩個脈衝間隔多久，要讓樣品完全回復；比記錄長度短時自動加長"),
        ParamSpec("output", label="輸出", kind="bool", default=True,
                  doc="QA 通道 Input 與 Output 開關（量測開始時自動開）"),
        ParamSpec("overload", label="過載", kind="str", snapshot=False,
                  doc="最近 0.2 秒 QA 輸入 / 輸出有沒有超過範圍（空白 = 沒有）。輸入過載：波形失真，也可能損壞儀器——\n"
                      "把功率調低，或把輸入範圍調高"),
    ]

    def __init__(self, name: str, **kw: Any) -> None:
        self._s: Dict[str, Any] = {"center_freq": 5.0248e9, "span": 10e6, "points": 501, "power": -30.0,
                                   "input_range": -20.0, "averages": 1, "integration_time": 10e-6,
                                   "average_mode": "sequential", "output": False,
                                   "waveform": wf.DEFAULT, "pulse_length": 2e-6, "record_length": 5e-6, "record_start": 0.0,
                                   "time_step": 10e-9, "shots": 1000, "period": 20e-6}
        super().__init__(name, **kw)
        self._lock = threading.RLock()
        self._session: Any = None
        self._dev: Any = None
        self._sweeper: Any = None
        self._applied: Dict[str, Any] = {}       # 最後寫到儀器的中心頻率 / 範圍（有變才等 settle_s）
        self._x: Optional[np.ndarray] = None
        self._wave_set: Dict[str, Any] = {}      # 時域波形最後寫進儀器的設定（沒變就不重寫）
        self._long_pulse = False                 # 有 16W 選配：脈衝最長 32.768 µs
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
                              "請更新 Lab Control，或在它的 Python 環境執行 pip install \"zhinst==25.4.*\"") from e
        host = str(self.options.get("host") or "localhost")
        try:
            port = self.options.get("port")
            self._session = Session(host, int(port)) if port else Session(host)
            kw = {"interface": str(self.options["interface"])} if self.options.get("interface") else {}
            self._dev = self._session.connect_device(serial, **kw)
        except Exception as e:  # noqa: BLE001
            self._session = self._dev = None
            raise InstrumentError(f"[{self.name}] 連不到 SHFQC {serial}（Data Server {host}）：{e}。"
                                  "確認 LabOne 開著、序號對、網路線或 USB 有接") from e
        try:
            self._dev.check_compatibility()
        except Exception as e:  # noqa: BLE001
            self._session = self._dev = None
            raise InstrumentError(f"[{self.name}] zhinst 套件、LabOne Data Server、儀器韌體版本不一致：{e}。"
                                  "三者要同一版（例如 LabOne 25.04 配 zhinst 25.4.*），先在 LabOne 更新韌體") from e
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
            self._wave_set = {}
            qa = dev.qachannels[QA]
            self._s["output"] = bool(int(qa.output.on()))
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
    del _mk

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
        """instruments.yaml 有寫 traces（舊版的設定）時也一定有時域波形。"""
        return list(dict.fromkeys([*super().trace_list(), *self.TIME_TRACES]))

    def trace_names(self) -> List[str]:
        return self.trace_list()

    def _trace(self, name: Optional[str]) -> str:
        n = str(name or "S21")
        n = self.TRACE_ALIASES.get(n, n)
        if n not in self.trace_list():
            raise ConfigError(f"[{self.name}] 沒有 {name} 這條量測（可用：{self.trace_list()}）")
        return n

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        if self._trace(name) in self.TIME_TRACES:
            return XAxis(plan_wave(self._s, self._long_pulse)["t"], "Time", "s")
        if self._x is None:
            p = self.plan()
            self._x = p["center"] + np.linspace(p["start"], p["stop"], p["points"])
        return XAxis(np.asarray(self._x, dtype=float), "Frequency", "Hz")

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        trace = self._trace(name)
        with self._lock:
            dev = self._need()
            if trace in self.TIME_TRACES:
                return self._acquire_wave(dev)
            p = self.plan()
            self._front_end(dev, p)
            self._wave_set = {}                 # Sweeper 會換掉脈衝波形、觸發與序列程式：下次量時域要重寫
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
            sw.average.integration_time(p["integration_time"])
            sw.average.num_averages(p["averages"])
            sw.average.mode(p["average_mode"])
            try:
                res = sw.run()
            except Exception as e:  # noqa: BLE001
                raise InstrumentError(f"[{self.name}] SHFQC 掃頻失敗：{e}") from e
            vec = np.asarray(res["vector"] if isinstance(res, dict) else res, dtype=complex).ravel()
            self._x = p["center"] + np.linspace(p["start"], p["stop"], vec.size)
            if self.options.get("normalize", True):
                # Sweeper 的結果是收到的電壓（V rms，zhinst.utils 的 plot 用 volt_rms_to_dbm 換成 dBm）；
                # 除以送出的電壓（輸出功率換成 50 Ω 上的 V rms）→ 跟 VNA 一樣的 S21（★上機用 loopback 確認 ≈ 0 dB）
                vec = vec / v_rms(p["out"] + 20 * math.log10(max(p["gain"], 1e-12)))
            return vec

    def _front_end(self, dev: Any, p: Dict[str, Any]) -> None:
        """中心頻率、範圍、輸入輸出開關先寫到儀器，有變就等 settle_s（手冊 5.2.1：換完至少等 0.5 秒再量）。"""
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
        if is_live_reading():             # 即時曲線：輸出開或關都照讀、不替使用者開；只確定接收端是開的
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
        w = plan_wave(self._s, self._long_pulse)
        out_rng, gain = plan_power(float(self._s["power"]))
        center = plan_center(c, c, QA_SYNTH, "脈衝頻率")
        f_osc = c - center
        self._front_end(dev, {"center": center, "out": out_rng, "in": _db_step(float(self._s["input_range"]), *IN_RANGE)})
        qa, scope = dev.qachannels[QA], dev.scopes[0]
        try:
            self._write_wave(qa, scope, w, f_osc, gain)
            scope.run(single=True)                       # 示波器先等觸發，再讓序列器開始送
            qa.generator.enable_sequencer(single=True)
            self._wait_scope(qa, scope, w["duration"])
            data, _range, _time = scope.read(timeout=10)
        except (InstrumentBusy, InstrumentError):
            raise
        except Exception as e:  # noqa: BLE001
            self._wave_set = {}
            raise InstrumentError(f"[{self.name}] SHFQC 時域量測失敗：{e}") from e
        z = fold_wave(data[0], f_osc, w)
        if self.options.get("normalize", True):
            z = z / v_rms(out_rng + 20 * math.log10(max(gain, 1e-12)))
        return z

    def _write_wave(self, qa: Any, scope: Any, w: Dict[str, Any], f_osc: float, gain: float) -> None:
        """把有變的設定寫進儀器（即時圖一直讀時大多沒變：只要重新觸發）。"""
        old = self._wave_set
        new = {"osc": (f_osc, gain), "pulse": w["env"].tobytes(), "prog": (w["shots"], w["period"]),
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
        if old.get("prog") != new["prog"]:
            qa.generator.load_sequencer_program(wave_program(w["shots"], w["period"]))
            qa.generator.ready.wait_for_state_change(1, timeout=10)
        if old.get("scope") != new["scope"]:
            scope.configure(input_select={0: "channel0_signal_input"}, num_samples=w["n"],
                            trigger_input="channel0_sequencer_trigger0", num_averages=w["shots"],
                            trigger_delay=w["start"])
        if old != new:
            self._session.sync()                        # 確定設定都到儀器了才開始觸發
        self._wave_set = new

    def _wait_scope(self, qa: Any, scope: Any, duration: float) -> None:
        """等示波器收完（enable 變回 0）；即時曲線在等的時候，量測拿走儀器就停下來讓出。"""
        end = time.monotonic() + duration * 1.5 + 5.0
        while int(scope.enable()):
            if self.taken_by_other():
                self._stop_wave(qa, scope)
                raise InstrumentBusy(f"[{self.name}] 量測開始，即時曲線先讓出儀器")
            if time.monotonic() > end:
                self._stop_wave(qa, scope)
                raise InstrumentError(f"[{self.name}] SHFQC 示波器等不到觸發（等了 {duration * 1.5 + 5:.0f} s）："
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
                    "time_step": "Time step", "shots": "# of waveform averages", "period": "Repetition period"}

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

    def _sg_apply(self, ch: SGChannel, **new: float) -> None:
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
        s0.i.cos.amplitude(amp)                         # 單邊帶：I = cos、Q = sin（手冊 4.1.1 Table 4.2）
        s0.i.sin.amplitude(0.0)
        s0.q.sin.amplitude(amp)
        s0.q.cos.amplitude(0.0)
        s0.i.enable(1)
        s0.q.enable(1)
        if wait and self.settle_s > 0:
            time.sleep(self.settle_s)
