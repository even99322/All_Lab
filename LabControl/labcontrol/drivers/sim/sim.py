"""模擬儀器：讓整個框架可以在沒有硬體的電腦上開發、測試 UI 與量測邏輯。

settings.yaml 的 app.simulate: true（或 --sim），Station 會把有 sim_driver 的 driver
自動換成這裡的類別；每台儀器的 sim: {...} 選項會一併帶入。
模擬儀器沿用實機 driver 的參數表（標籤、單位、上下限、方塊庫資訊都一致），只是值存在記憶體。

SimVNA 會讀取 coupled_to 指定的電流源，產生一個隨電流移動的共振吸收峰，
並可在 split_region 內出現第二個吸收峰（用來測試「吸收峰型態變化自動暫停」）。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from ...core import timing
from ...core.capabilities import Source, TraceAcquirer, XAxis
from ...core.config import source_settings
from ...core.driverkit import build_memory_parameters
from ...core.errors import ConfigError
from ...core.instrument import Channel, Instrument
from ...core.progress import ReadProgress
from ...core.registry import DRIVERS, register_driver


def _real(options: Dict[str, Any], fallback: str):
    name = options.get("real_driver") or fallback
    return DRIVERS.get(name) if name in DRIVERS else DRIVERS.get(fallback)


class SimSourceChannel(Channel, Source):
    def __init__(self, parent: Instrument, key: str) -> None:
        Channel.__init__(self, parent, key)
        self._level = float(parent.options.get("initial_level", 0.0))
        self._on = bool(parent.options.get("initial_output", True))
        self.write_delay = float(parent.options.get("write_delay", 0.0))
        self.func = "CURR"
        self.range = float(parent.options.get("range", 0.2))
        cfg = source_settings(parent.options, key)
        self.init_source(**cfg)
        if self.resolution is None:
            self.resolution = float(parent.options.get("sim_resolution", 1e-6))
        self._store: Dict[str, Any] = {"function": "CURR", "range": self.range, "auto_range": False, "limiter": 30.0}
        from ..yokogawa.gs import GSChannel

        build_memory_parameters(self, GSChannel.PARAMS, self._store,
                                ((parent.options.get("channels") or {}).get(key) or {}).get("parameters"),
                                real_cls=GSChannel)

    def _write_level(self, value: float) -> None:
        if self.write_delay:
            time.sleep(self.write_delay)
        self._level = float(value)

    def _read_level(self) -> float:
        return self._level

    def _write_output(self, on: bool) -> None:
        self._on = on

    def _read_output(self) -> bool:
        return self._on


@register_driver("sim.current_source")
class SimCurrentSource(Instrument):
    def __init__(self, name: str, **kw: Any) -> None:
        super().__init__(name, **kw)
        real = _real(self.options, "yokogawa.gs200")
        n = int(self.options.get("n_channels", getattr(real, "N_CHANNELS", 1)))
        for i in range(1, n + 1):
            self.add_channel(SimSourceChannel(self, f"ch{i}"))

    def open_transport(self):
        return None

    def idn(self) -> str:
        return f"SIM,CurrentSource({self.options.get('real_driver', '-')}),{self.name}"


@register_driver("sim.vna")
class SimVNA(Instrument, TraceAcquirer):
    """簡單的 notch-type 共振模型：
        S21(f) = A · [1 − η / (1 + 2j(f − f0)/κ)] · e^{jφ(f)}
        f0 = f0_ref + Σ df_dI_k · (I_k − I0_k)      （coupling：多組電磁鐵各自移動共振頻率）
    功率越低雜訊越大、功率高時線寬變寬（示意）。所有係數都可在 instruments.yaml 的 sim: 設定。
    """

    FALLBACK_REAL = "rs.zna"

    def __init__(self, name: str, **kw: Any) -> None:
        super().__init__(name, **kw)
        o = self.options
        real = _real(o, self.FALLBACK_REAL)
        self.MEASURE_KIND = real.MEASURE_KIND
        self.TRACES = list(real.TRACES)
        self.TIME_TRACES = tuple(getattr(real, "TIME_TRACES", ()))
        self.POWER_TRACES = tuple(getattr(real, "POWER_TRACES", ()))
        self.TRACE_LABELS = dict(getattr(real, "TRACE_LABELS", {}))
        self.coupled_to: List[str] = list(o.get("coupled_to", []))
        self.coupling: Dict[str, Dict[str, float]] = {k: dict(v) for k, v in (o.get("coupling") or {}).items()}
        self.I0 = float(o.get("I0", 158.83e-3))
        self.f0 = float(o.get("f0", 5.0248e9))
        self.df_dI = float(o.get("df_dI", -1.5e10))
        self.kappa = float(o.get("kappa", 4e5))
        self.eta = float(o.get("eta", 0.995))
        self.baseline_db = float(o.get("baseline_db", -50.0))
        self.noise = float(o.get("noise", 2e-3))
        self.ref_power = float(o.get("ref_power", -10.0))
        self.split_region = o.get("split_region")
        self.split_offset = float(o.get("split_offset", 1.2e6))
        self.sweep_time = float(o.get("sweep_time", 0.02))
        self.electrical_delay = float(o.get("electrical_delay", 40e-9))
        self._rng = np.random.default_rng(int(o.get("seed", 1234)))
        self._s: Dict[str, Any] = {}
        # 實機 driver 已實作 SCPI 時，模擬的可寫性與實機相同（例如 sweep_time 只能讀）
        implemented = any(sp.set is not None for sp in real.PARAMS)
        build_memory_parameters(self, real.PARAMS, self._s, o.get("parameters"),
                                real_cls=real if implemented else None)
        for k, v in {"start_freq": 5.0198e9, "stop_freq": 5.0298e9, "points": 501, "power": -10.0,
                     "if_bw": 10e3, "averages": 1, "output": True, "sweep_time": self.sweep_time,
                     "sweep_time_auto": True,
                     # 與實機相同格式的只讀記錄（模擬儀器沒有設 offset）
                     "port_delays": "P1=0 s; P2=0 s",
                     "trace_offsets": "Trc1(S21): mag 0 dB, phase 0 deg, re 0, im 0"}.items():
            if self._s.get(k) in (None, "") and k in self.parameters:
                self._s[k] = v

    def open_transport(self):
        return None

    def idn(self) -> str:
        return f"SIM,{self.MEASURE_KIND.upper()},{self.name}"

    def dependencies(self) -> List[str]:
        return list(dict.fromkeys(self.coupled_to + list(self.coupling)))

    def configure(self, **settings: Any) -> None:
        unknown = set(settings) - {k for k, p in self.parameters.items() if p.settable}
        if unknown:
            raise ConfigError(f"[{self.name}] 不認得的設定：{sorted(unknown)}")
        self.guard_write()
        for k, v in settings.items():
            if v is not None:
                self.parameters[k].set(v)

    def trace_names(self) -> List[str]:
        return self.trace_list()

    # ---- port / S 參數（模擬：instruments.yaml sim: ports，預設 4）---------------------------
    ports: Optional[Dict[str, Any]] = None

    def detect_ports(self) -> Dict[str, Any]:
        from ...core import sparams as sp

        if self.MEASURE_KIND != "vna":
            raise ConfigError(f"[{self.name}] 不是 VNA，沒有 port")
        n = int(self.options.get("ports") or 4)
        have = [t for t in (self.options.get("traces") or sp.DEFAULT_ORDER)]
        self.ports = sp.detection(n, {t: [f"Trc{i + 1}"] for i, t in enumerate(have)}, "模擬（sim: ports）")
        return self.ports

    def known_ports(self) -> int:
        if self.MEASURE_KIND != "vna":
            return 0
        from ...core import vna_ports

        return vna_ports.known_ports(self)

    def trace_list(self) -> List[str]:
        if self.MEASURE_KIND != "vna":
            return list(dict.fromkeys([*(self.options.get("traces") or self.TRACES), *self.TIME_TRACES,
                                       *self.POWER_TRACES]))
        from ...core import vna_ports

        return vna_ports.trace_list(self, self.TRACES)

    def troubleshoot_info(self) -> Dict[str, Any]:
        """1.0.41 排錯模式：模擬的掃描時間與 trace（options 的 extra_traces 可以模擬畫面上多一條 trace，例如 S42）。"""
        if self.MEASURE_KIND != "vna":
            return {"sweep_time": None, "catalog": {}}
        t = self.sweep_time
        if self._s.get("sweep_time_auto") is False and self._s.get("sweep_time") is not None:
            t = float(self._s["sweep_time"])
        # 模擬沒有「畫面上的 trace」：只回報 extra_traces（排錯會再把量測用到的 trace 加進來）
        names = list(self.options.get("extra_traces") or [])
        return {"sweep_time": t, "catalog": {str(n).upper(): [f"Trc{i + 9}"] for i, n in enumerate(names)}}

    def _band(self) -> tuple:
        s = self._s
        if s.get("center_freq") is not None and s.get("span") is not None and "start_freq" not in self.parameters:
            return s["center_freq"] - s["span"] / 2, s["center_freq"] + s["span"] / 2
        return s["start_freq"], s["stop_freq"]

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        f0, f1 = self._band()
        return XAxis(np.linspace(f0, f1, int(self._s["points"])), "Frequency", "Hz")

    def _current(self) -> float:
        if not self.coupled_to or self.station is None:
            return self.I0
        vals = [self.station.source(r).get_level() for r in self.coupled_to]
        return float(np.mean(vals))

    def _resonance(self, current: float) -> float:
        """目前的共振頻率：跟著電磁鐵電流移動。"""
        f0 = self.f0 + self.df_dI * (current - self.I0) if self.coupled_to else self.f0
        for ref, c in self.coupling.items():
            f0 += float(c.get("df_dI", 0.0)) * (self.station.source(ref).get_level() - float(c.get("I0", 0.0)))
        return f0

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        t = self.sweep_time
        if self._s.get("sweep_time_auto") is False and self._s.get("sweep_time") is not None:
            t = float(self._s["sweep_time"])          # 模擬：固定掃描時間
        if t:
            with timing.span("VNA 掃描（等儀器掃完）"):
                time.sleep(t)
        f = self.x_axis().values
        I = self._current()
        amp = 10 ** (self.baseline_db / 20)
        f0 = self._resonance(I)
        power = float(self._s.get("power") if self._s.get("power") is not None else self.ref_power)
        kappa = self.kappa * (1 + 0.5 * 10 ** (power / 10))
        resp = 1 - self.eta / (1 + 2j * (f - f0) / kappa)
        if self.split_region and self.split_region[0] <= I <= self.split_region[1]:
            resp *= 1 - self.eta / (1 + 2j * (f - f0 - self.split_offset) / kappa)
        phase = np.exp(-2j * np.pi * f * self.electrical_delay)
        from ...core.sparams import ports_of

        pp = ports_of(name or "")
        if pp and pp[0] == pp[1]:                     # 反射 Sii：接近全反射，共振處有小凹陷
            resp = 10 ** (-self.baseline_db / 20) * 10 ** (-3 / 20) * (0.75 + 0.25 * resp)
        elif pp and not self._wired(pp):              # 1.0.10：沒接線的 port 之間只有雜訊（約 -100 dB）
            resp = resp * 1e-5
        elif pp and {pp[0], pp[1]} != {1, 2}:         # 其他有接線的 port 之間：較弱的耦合
            resp = resp * 10 ** (-6 / 20)
        n_avg = max(1, int(self._s.get("averages") or 1))
        snr = 10 ** ((power - self.ref_power) / 20)
        noise = (self._rng.normal(size=f.size) + 1j * self._rng.normal(size=f.size)) * self.noise / np.sqrt(n_avg) / snr
        return amp * (resp + noise) * phase

    def _wired(self, pp) -> bool:
        """sim: wired: [[1, 2], [2, 3]]（預設 1–2、2–3 有接線）。"""
        pairs = self.options.get("wired") or [[1, 2], [2, 3]]
        return any({int(a), int(b)} == {pp[0], pp[1]} for a, b in pairs)

    def acquire_many(self, names: List[str], temporary: bool = False) -> Dict[str, np.ndarray]:
        return {n: self.acquire(n) for n in dict.fromkeys(names)}

    def labber_settings(self, name: Optional[str] = None) -> List[list]:
        real = _real(self.options, self.FALLBACK_REAL)
        if hasattr(real, "labber_settings_for"):     # 與實機 driver 輸出相同的 Labber 結構
            values = {k: p.get() for k, p in self.parameters.items() if p.gettable}
            return real.labber_settings_for(name, values, self.x_axis(name).values, self.options)
        out = [[f"{name} - Enabled", 1.0, ""]]
        for k, p in self.parameters.items():
            spec = p.spec
            if spec is not None and spec.snapshot and spec.kind in ("float", "int") and p.get() is not None:
                out.append([spec.label or k, float(p.get()), spec.unit])
        return out

    def recover(self) -> None:
        pass


class SimSGChannel(Channel):
    """模擬 SHFQC 的 SG 通道（參數表取自 zi.shfqc 的 SGChannel，存在記憶體）。"""

    def __init__(self, parent: Instrument, key: str, specs) -> None:
        self._s: Dict[str, Any] = {}
        super().__init__(parent, key)
        build_memory_parameters(self, specs, self._s,
                                ((parent.options.get("channels") or {}).get(key) or {}).get("parameters"))


@register_driver("sim.shfqc")
class SimSHFQC(SimVNA):
    """模擬 SHFQC：S21 掃頻與時域波形（參數表取自 zi.shfqc）＋ SG 通道（sg1–sg6）。"""

    FALLBACK_REAL = "zi.shfqc"

    def __init__(self, name: str, **kw: Any) -> None:
        super().__init__(name, **kw)
        from ..zurich.shfqc import MAX_SG, SGChannel

        for i in range(1, min(MAX_SG, int(self.options.get("sg_channels", MAX_SG))) + 1):
            self.add_channel(SimSGChannel(self, f"sg{i}", SGChannel.PARAMS))
        self._s["ref_status"] = "內部時鐘 10 MHz，已鎖定"
        self.last_overload = ""

    #: 訊號經過儀器內部與線路的延遲（模擬；手冊的 integration delay 約 224 ns）
    LATENCY = 224e-9

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        if name in self.TIME_TRACES:
            from ..zurich.shfqc import plan_wave

            return XAxis(plan_wave(self._s)["t"], "Time", "s")
        if name in self.POWER_TRACES:
            return XAxis(self._spec_axis()[0], "Frequency", "Hz")
        return super().x_axis(name)

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        from ..zurich.shfqc import SHFQC

        if name in self.TIME_TRACES:
            return self._wave()
        if name in self.POWER_TRACES:
            return self._spectrum()
        n, avg = int(self._s["points"]), max(1, int(self._s.get("averages") or 1))
        self._pretend(ReadProgress("掃頻", n * avg * float(self._s["integration_time"]), n, avg))
        return super().acquire(SHFQC.TRACE_ALIASES.get(str(name), name))

    #: 模擬時一條最多等這麼久（秒）
    MAX_WAIT_S = 5.0

    def _pretend(self, prog: ReadProgress) -> None:
        """像真的儀器一樣花時間量，並回報進度。"""
        t = min(prog.expect, self.MAX_WAIT_S) * float(getattr(self.station, "sim_time_scale", 1.0) or 0.0)
        prog.expect, total = t, prog.points * prog.averages
        self.read_progress = prog
        with prog:
            while prog.elapsed < t:
                time.sleep(min(0.05, max(0.0, t - prog.elapsed)))
                if total:
                    prog.update(min(total, int(total * prog.elapsed / t)), total)

    def _wave(self) -> np.ndarray:
        """脈衝（方波或自己編的波形）通過同一個共振腔：穩態 = 那個頻率的 S21，腔的振幅以 exp(−πκt) 變化。"""
        from scipy.signal import lfilter

        from ..zurich.shfqc import FS, plan_wave

        w = plan_wave(self._s)
        self._pretend(ReadProgress("時域", w["duration"]))
        power = float(self._s.get("power") if self._s.get("power") is not None else self.ref_power)
        kappa = self.kappa * (1 + 0.5 * 10 ** (power / 10))
        delta = float(self._s["center_freq"]) - self._resonance(self._current())
        rate = np.pi * kappa + 2j * np.pi * delta               # 腔的振幅衰減 ＋ 失諧造成的拍頻
        n, m = w["n"], w["m"]
        k = np.arange(n) + int(round((w["start"] - self.LATENCY) * FS))     # 每個記錄點是脈衝開始後第幾點
        sent = np.zeros(max(int(k[-1]) + 1, 1), complex)
        sent[:w["pulse"]] = w["env"][:sent.size]
        a = np.exp(-rate / FS)
        out = sent - self.eta / (1 + 2j * delta / kappa) * lfilter([1 - a], [1, -a], sent)
        resp = np.where(k >= 0, out[np.maximum(k, 0)], 0)[:n // m * m].reshape(-1, m).mean(axis=1)
        n_avg = w["shots"] * m
        noise = self.noise * 10 / np.sqrt(n_avg) / 10 ** ((power - self.ref_power) / 20)
        for ch in self._sg_on("pulse"):                          # 第二路輸入（SG 的同步脈衝）：從另一邊進來，經過同一個共振腔
            from ..zurich.shfqc import pulse_env

            env = pulse_env(ch["waveform"], ch["pulse_length"])
            k = np.arange(n) + int(round((w["start"] - self.LATENCY - ch["delay"]) * FS))
            sent = np.zeros(max(int(k[-1]) + 1, 1), complex)
            sent[:env.size] = env[:sent.size]
            off = ch["freq"] - float(self._s["center_freq"])
            amp = 10 ** ((ch["power"] - power) / 20) * np.exp(1j * np.radians(ch["phase"]))
            sent = sent * amp * np.exp(2j * np.pi * off * np.arange(sent.size) / FS)
            got = self.eta / (1 + 2j * delta / kappa) * lfilter([1 - a], [1, -a], sent)
            resp = resp + np.where(k >= 0, got[np.maximum(k, 0)], 0)[:n // m * m].reshape(-1, m).mean(axis=1)
        rnd = self._rng.normal(size=resp.size) + 1j * self._rng.normal(size=resp.size)
        return 10 ** (self.baseline_db / 20) * (resp + noise * rnd)

    def _sg_on(self, mode: str) -> List[Dict[str, Any]]:
        """開著的、這種輸出方式的 SG 通道。"""
        got = []
        for ch in self.channels.values():
            if isinstance(ch, SimSGChannel):
                v = {k: p.get() for k, p in ch.parameters.items()}
                if v.get("output") and v.get("mode") == mode:
                    got.append(v)
        return got

    def _spec_axis(self):
        from ..zurich.shfqc import plan_spec

        p = plan_spec(self._s)
        return float(self._s["center_freq"]) + np.linspace(-p["span"] / 2, p["span"] / 2, p["points"]), p

    #: 模擬的頻率梳：SG 的連續波功率總和超過這麼多（dBm）就出現梳齒
    COMB_DBM = -10.0

    def _spectrum(self) -> np.ndarray:
        """雜訊底 ＋ 每一路 SG 連續波的譜線；總功率夠大時在最強的那條兩邊長出梳齒（間隔跟著功率變大）。"""
        f, p = self._spec_axis()
        self._pretend(ReadProgress("頻譜", p["duration"], p["points"], p["averages"]))
        rbw = p["rbw"]
        lines = [(ch["freq"], ch["power"] - 20.0) for ch in self._sg_on("cw")]
        if lines:
            top = max(lines, key=lambda v: v[1])
            total = 10 * np.log10(sum(10 ** ((v[1] + 20.0) / 10) for v in lines))
            if total > self.COMB_DBM:
                gap = 1.0e6 * 10 ** ((total - self.COMB_DBM) / 40)
                lines += [(top[0] + s * k * gap, top[1] - 12.0 * k) for k in range(1, 5) for s in (-1, 1)]
        mw = np.full(f.size, 10 ** ((-150.0 + 10 * np.log10(rbw)) / 10))
        for f0, dbm in lines:
            mw = mw + 10 ** (dbm / 10) * np.sinc((f - f0) / rbw) ** 2
        n = p["averages"]
        return np.sqrt(mw * self._rng.gamma(n, 1.0 / n, size=f.size)).astype(complex)
