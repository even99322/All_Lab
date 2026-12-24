"""Zurich Instruments SHFQC+（1.0.43；**未實機驗證**，依 SHFQC+ User Manual 26.10 與 zhinst-toolkit 撰寫）。

用法跟 VNA 量 S21 一樣：QA 通道 Output → 樣品 → QA 通道 Input，用 SHFQA Sweeper（頻譜模式）掃頻。
量測方塊的設定：中心頻率、span、點數、功率、輸入範圍、平均、積分時間（相當於 VNA 的 IF 頻寬）。
SG 通道（sg1–sg6，連線時依實際台數）可以當連續波輸出：輸出開關、頻率、功率，都能在流程圖固定或掃描。

儀器本身的限制（手冊 3.1、5.2.1、6.2）由 driver 處理，使用者照 VNA 的方式填就好：

* 中心頻率只能是 100 MHz 的倍數、一次頻寬 ±500 MHz：依 center / span 自動選合成器中心，掃描用相對偏移。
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

from ...core.capabilities import TraceAcquirer, XAxis
from ...core.driverkit import ParamSpec
from ...core.errors import ConfigError, InstrumentError
from ...core.instrument import Channel, Instrument, is_live_reading
from ...core.registry import register_driver

GRID = 100e6                 # 合成器中心頻率的步進（手冊 4.1.5、5.2.1）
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
    """[f_lo, f_hi] 要落在 合成器中心 ±500 MHz 內：選最靠近中間、100 MHz 倍數的中心。"""
    if f_hi - f_lo > 2 * BAND + 1e-3:
        raise ConfigError(f"{what}範圍 {(f_hi - f_lo) / 1e6:.6g} MHz 超過 SHFQC 一次可掃的 1 GHz")
    lo = max(synth[0], f_hi - BAND)
    hi = min(synth[1], f_lo + BAND)
    c = round((f_lo + f_hi) / 2 / GRID) * GRID
    c = min(max(c, math.ceil(lo / GRID - 1e-9) * GRID), math.floor(hi / GRID + 1e-9) * GRID)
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
                  doc="合成器中心（100 MHz 倍數，SG1&2、3&4、5&6 共用）＋ 振盪器 oscs/0/freq（±500 MHz）"),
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
    TRACES = ["S21"]
    TRACE_ALIASES = {"QA0": "S21", "QA1": "S21"}       # 1.0.42 以前的方案用 QA0
    ERROR_QUERY = None
    PARAMS = [
        ParamSpec("center_freq", label="中心頻率", unit="Hz", display_unit="GHz", default="5.0248 GHz",
                  limits=(0.5e9, 8.5e9), measure_setting=True, sweepable=True),
        ParamSpec("span", label="頻寬(span)", unit="Hz", display_unit="MHz", default="10 MHz",
                  limits=(0, 1e9), measure_setting=True, sweepable=True, doc="一次最多 1 GHz"),
        ParamSpec("points", label="點數", kind="int", limits=(1, 100000), default=501, measure_setting=True),
        ParamSpec("power", label="功率", unit="dBm", display_unit="dBm", default="-30 dBm", limits=(-100, 10),
                  measure_setting=True, sweepable=True,
                  doc="輸出範圍（5 dB 一級）＋ 振盪器振幅；功率 = 範圍 + 20·log10(振幅)"),
        ParamSpec("input_range", label="輸入範圍", unit="dBm", display_unit="dBm", default="-20 dBm",
                  limits=IN_RANGE, measure_setting=True,
                  doc="QA 輸入能收的最大功率（5 dB 一級）；收到的訊號要小於它，太大會飽和（面板 Over 燈亮紅）"),
        ParamSpec("averages", label="平均次數", kind="int", limits=(1, 1 << 20), default=1, measure_setting=True),
        ParamSpec("integration_time", label="積分時間", unit="s", display_unit="us", default="10 us",
                  limits=(1e-6, 16.7e-3), measure_setting=True, sweepable=True,
                  doc="每一點積分多久（相當於 VNA 的 1/IF 頻寬）；頻譜模式最長 16.7 ms"),
        ParamSpec("average_mode", label="平均方式", kind="enum", choices=["sequential", "cyclic"],
                  default="sequential", measure_setting=True,
                  doc="sequential：每一點平均完再換頻率；cyclic：整條掃完再重掃平均"),
        ParamSpec("output", label="輸出", kind="bool", default=True,
                  doc="QA 通道 Input 與 Output 開關（量測開始時自動開）"),
    ]

    def __init__(self, name: str, **kw: Any) -> None:
        self._s: Dict[str, Any] = {"center_freq": 5.0248e9, "span": 10e6, "points": 501, "power": -30.0,
                                   "input_range": -20.0, "averages": 1, "integration_time": 10e-6,
                                   "average_mode": "sequential", "output": False}
        super().__init__(name, **kw)
        self._lock = threading.RLock()
        self._session: Any = None
        self._dev: Any = None
        self._sweeper: Any = None
        self._applied: Dict[str, Any] = {}       # 最後寫到儀器的中心頻率 / 範圍（有變才等 settle_s）
        self._x: Optional[np.ndarray] = None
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
    del _mk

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

    def trace_names(self) -> List[str]:
        return self.trace_list()

    def _trace(self, name: Optional[str]) -> str:
        n = str(name or "S21")
        n = self.TRACE_ALIASES.get(n, n)
        if n not in self.trace_list():
            raise ConfigError(f"[{self.name}] 沒有 {name} 這條量測（可用：{self.trace_list()}）")
        return n

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        if self._x is None:
            p = self.plan()
            self._x = p["center"] + np.linspace(p["start"], p["stop"], p["points"])
        return XAxis(np.asarray(self._x, dtype=float), "Frequency", "Hz")

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        self._trace(name)
        with self._lock:
            dev = self._need()
            p = self.plan()
            qa = dev.qachannels[QA]
            # 中心頻率、範圍先寫到儀器，有變就等 settle_s（手冊 5.2.1：換完至少等 0.5 秒再量）
            wait = False
            if self._settle("center", p["center"]):
                qa.centerfreq(p["center"])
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

    def acquire_many(self, names: List[str], temporary: bool = False) -> Dict[str, np.ndarray]:
        z = self.acquire(names[0] if names else None)
        return {n: z for n in dict.fromkeys(names)}

    # ---- Labber 檔的設定欄 ----------------------------------------------------------
    LABBER_NAMES = {"enabled": "{trace} - Enabled", "output": "Output enabled", "power": "Output power",
                    "center": "Center frequency", "span": "Span", "points": "# of points",
                    "averages": "# of averages", "integration": "Integration time",
                    "in_range": "Input range", "out_range": "Output range", "synth": "Synthesizer frequency"}

    def labber_settings(self, name: Optional[str] = "S21") -> List[list]:
        return self.labber_settings_for(name, dict(self._s), self._x, self.options)

    @classmethod
    def labber_settings_for(cls, name: Optional[str], values: Dict[str, Any], x: Optional[np.ndarray],
                            options: Dict[str, Any]) -> List[list]:
        names = {k: v.replace("{trace}", str(name or "S21")) for k, v in
                 {**cls.LABBER_NAMES, **(options.get("labber_setting_names") or {})}.items()}
        c = values.get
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
