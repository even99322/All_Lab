"""假的 zhinst.toolkit（只有 SHFQC driver 用到的節點），讓 zi.shfqc 在沒有儀器時也能測。

節點名稱照 SHFQC+ User Manual 26.10 的節點樹（qachannels / sgchannels / synthesizers）與
zhinst-toolkit 的 shfqa_sweeper（rf / sweep / average）。寫入都記在 Device.writes。
時域波形：qachannels[0] 的 oscs / spectroscopy / generator ＋ scopes[0]；示波器依「真的寫進去的節點」算出波形，
漏設、設錯（觸發、輸入、振盪器頻率…）就量不到對的結果。SG 的同步脈衝也一樣：AWG 的程式、觸發來源、波形、調變、
振幅都對，而且 AWG 正在等觸發，才會出現在收到的波形裡（當作直接接到 QA 輸入）。
"""
from __future__ import annotations

import json
import re
import types
from typing import Any, Dict, List

import numpy as np


class V:
    """一個節點：v() 讀、v(x) 寫。"""

    def __init__(self, log: List, path: str, value: Any = 0, readonly: bool = False) -> None:
        self.log, self.path, self.value, self.readonly = log, path, value, readonly

    def __call__(self, *a: Any) -> Any:
        if a:
            if self.readonly:
                raise RuntimeError(f"{self.path} is read-only")
            self.value = a[0]
            self.log.append((self.path, a[0]))
            return None
        return self.value


class Center(V):
    """合成器中心頻率：跟 LabOne 24.10 以後一樣，自己改成最近的 200 MHz 倍數、不報錯。"""

    grid = 200e6

    def __call__(self, *a: Any) -> Any:
        return super().__call__(round(a[0] / self.grid) * self.grid) if a else super().__call__()


class N:
    """節點群組（屬性）。"""

    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


def _io(log: List, base: str) -> N:
    return N(on=V(log, base + "/on", 0), range=V(log, base + "/range", 0.0), rflfpath=V(log, base + "/rflfpath", 1),
             overrangecount=V(log, base + "/overrangecount", 0))


def _sine(log: List, base: str) -> N:
    def iq(x: str) -> N:
        return N(enable=V(log, f"{base}/{x}/enable", 0), cos=N(amplitude=V(log, f"{base}/{x}/cos/amplitude", 0.0)),
                 sin=N(amplitude=V(log, f"{base}/{x}/sin/amplitude", 0.0)))
    return N(oscselect=V(log, base + "/oscselect", 0), harmonic=V(log, base + "/harmonic", 1), i=iq("i"), q=iq("q"),
             phaseshift=V(log, base + "/phaseshift", 0.0))


class Waveforms(dict):
    """zhinst.toolkit.Waveforms：{slot: (I, Q)}。"""

    def assign_waveform(self, slot: int, wave1: np.ndarray, wave2: np.ndarray = None) -> None:
        self[slot] = (np.asarray(wave1), np.asarray(wave2))


class Awg:
    """SG 通道的序列器。"""

    def __init__(self, log: List, base: str) -> None:
        self.log, self.base, self.program, self.waves = log, base, "", {}
        self.enable = V(log, base + "/enable", 0)
        self.modulation = N(enable=V(log, base + "/modulation/enable", 0))
        self.outputamplitude = V(log, base + "/outputamplitude", 1.0)
        self.outputs = [N(gains=[V(log, f"{base}/outputs/{i}/gains/{j}", 0.0) for j in range(2)]) for i in range(2)]
        self.auxtriggers = [N(channel=V(log, base + "/auxtriggers/0/channel", ""), slope=V(log, base + "/auxtriggers/0/slope", ""))]
        self.ready = N(wait_for_state_change=lambda value, timeout=2.0: None)

    def load_sequencer_program(self, text: str) -> None:
        if self.enable():
            raise RuntimeError("AWG running")
        self.program, self.waves = text, {}
        self.log.append((self.base + "/program", text))

    def write_to_waveform_memory(self, ws: Waveforms) -> None:
        want = int(re.search(r"placeholder\((\d+)\)", self.program).group(1))
        if any(np.size(w) != want for w in ws[0]):
            raise RuntimeError("waveform length does not match the placeholder")
        self.waves = dict(ws)
        self.log.append((self.base + "/waves", want))

    def enable_sequencer(self, *, single: bool) -> None:
        self.enable(1)


class Generator:
    """QA 通道的序列器：記下載入的程式；enable_sequencer = 開始跑（觸發示波器）。"""

    def __init__(self, dev: "Device") -> None:
        self.dev, self.program = dev, ""
        self.enable = V(dev.writes, "qa/generator/enable", 0)
        self.ready = N(wait_for_state_change=lambda value, timeout=2.0: None)

    def load_sequencer_program(self, text: str) -> None:
        self.program = text
        self.dev.writes.append(("qa/generator/program", text))

    def enable_sequencer(self, *, single: bool) -> None:
        self.enable(1)
        self.dev.scopes[0].trigger()


class Scope:
    """2 GSa/s 的示波器：收到觸發後給出帶著振盪器偏移頻率的複數波形（跟真的一樣還沒解調）。"""

    LATENCY = 224e-9

    def __init__(self, dev: "Device") -> None:
        self.dev, self.cfg, self.data, self.polls = dev, {}, None, 0
        self.time = V(dev.writes, "scope/time", 0)
        self._on = 0
        self.stuck = False                 # True：一直等不到觸發
        self.runs = 0

    def configure(self, *, input_select: Dict[int, str], num_samples: int, trigger_input: str,
                  num_averages: int = 1, trigger_delay: float = 0) -> None:
        if num_samples % 16 or not 16 <= num_samples <= 1 << 16:
            raise ValueError(f"num_samples {num_samples}")
        self.cfg = {"input": input_select, "n": num_samples, "trig": trigger_input, "avg": num_averages,
                    "delay": trigger_delay}
        self.dev.writes.append(("scope/configure", dict(self.cfg)))

    def run(self, *, single: bool = True) -> None:
        self._on, self.data = 1, None

    def enable(self, *a: Any) -> Any:
        if a:
            self._on = a[0]
            self.dev.writes.append(("scope/enable", a[0]))
            return None
        self.polls += 1
        return self._on

    def trigger(self) -> None:
        dev, c = self.dev, self.cfg
        qa, w = dev.qachannels[0], dev.world
        if self.stuck or not self._on or c.get("trig") != "channel0_sequencer_trigger0":
            return
        prog = qa.generator.program
        if "waitDigTrigger(1)" in prog and not (qa.generator.auxtriggers[0].channel() == "chan0trigin0" and w.ext_trigger):
            return                          # 等外部觸發，但沒有訊號或沒設定來源
        m = re.search(r"repeat \((\d+)\)", prog)
        if m is None or int(m.group(1)) != c["avg"] or "resetOscPhase" not in qa.generator.program:
            return                          # 觸發次數不等於平均次數：示波器收不完
        t = c["delay"] + np.arange(c["n"]) / 2e9 - self.LATENCY
        f_osc = qa.oscs[0].freq()
        f = qa.centerfreq() + f_osc
        env, sp = qa.spectroscopy.envelope, qa.spectroscopy
        on = np.zeros(t.size, complex)
        if sp.trigger.channel() == "chan0seqtrig0" and qa.mode() == "spectroscopy" and env.enable() and qa.output.on():
            wave, k = np.asarray(env.wave(), complex), np.floor(t * 2e9 + 1e-6).astype(int)
            on = np.where((k >= 0) & (k < wave.size), wave[np.clip(k, 0, wave.size - 1)], 0)
        amp = qa.oscs[0].gain() * np.sqrt(50 * 10 ** ((qa.output.range() - 30) / 10))
        s21 = 1 - w.eta / (1 + 2j * (f - w.f0) / w.kappa)
        self.data = on * amp * s21 * np.exp(2j * np.pi * f_osc * (t + self.LATENCY))
        self.data = self.data + sum((self._sg(sg, prog, t) for sg in dev.sgchannels), np.zeros(t.size, complex))
        if not qa.input.on() or c["input"] != {0: "channel0_signal_input"}:
            self.data = np.zeros(t.size, complex)
        self.runs += 1
        self._on = 0

    def _sg(self, sg: Any, prog: str, t: np.ndarray) -> np.ndarray:
        """SG 的脈衝（V rms，QA 的降頻座標）。t：從 QA 觸發算起，已扣延遲。"""
        awg, qa = sg.awg, self.dev.qachannels[0]
        if not (sg.output.on() and awg.enable() and awg.modulation.enable() and awg.waves):
            return np.zeros(t.size, complex)
        assert awg.auxtriggers[0].channel() == "chan0seqtrig1" and not sg.sines[0].i.enable()
        assert [[g() for g in o.gains] for o in awg.outputs] == [[1.0, -1.0], [1.0, 1.0]]
        both, early = "setTrigger(3)" in prog, re.search(r"playZero\((\d+)\);\s*setTrigger\(2\)", prog)
        if not both and not early:
            return np.zeros(t.size, complex)
        lead = int(early.group(1)) if early else 0
        gap = re.search(r"playZero\((\d+)\)", awg.program)
        since = t + lead / 2e9                                                # 從 SG 觸發（振盪器歸零）算起
        k = np.floor(since * 2e9 + 1e-6).astype(int) - (int(gap.group(1)) if gap else 0)
        env = awg.waves[0][0] + 1j * awg.waves[0][1]
        env = np.where((k >= 0) & (k < env.size), env[np.clip(k, 0, env.size - 1)], 0)
        f = self.dev.synthesizers[int(sg.synthesizer())].centerfreq() + sg.oscs[0].freq() - qa.centerfreq()
        amp = awg.outputamplitude() * np.sqrt(50 * 10 ** ((sg.output.range() - 30) / 10))
        return env * amp * np.exp(2j * np.pi * f * since + 1j * np.radians(sg.sines[0].phaseshift()))

    def read(self, *, timeout: float = 10) -> tuple:
        if self.data is None:
            raise TimeoutError("scope")
        return [self.data, None, None, None], [0.0] * 4, np.arange(self.cfg["n"]) / 2e9


class Device:
    device_type = "SHFQC"

    def __init__(self, serial: str, n_sg: int = 6, compatible: bool = True, world: Any = None) -> None:
        self.world = world
        self.options = ""
        self.features = N(options=lambda: self.options)
        self.serial = serial
        self.writes: List = []
        self.compatible = compatible
        self.flags = 0                                # /zi/devices 的 STATUSFLAGS（韌體新舊、正在更新）
        w = self.writes
        self.qachannels = [N(centerfreq=Center(w, "qa/centerfreq", 5e9), input=_io(w, "qa/input"), output=_io(w, "qa/output"),
                             mode=V(w, "qa/mode", 0))]
        self.sgchannels = [N(output=_io(w, f"sg{i}/output"), synthesizer=V(w, f"sg{i}/synthesizer", 1 + i // 2, True),
                             oscs=[N(freq=V(w, f"sg{i}/oscs/0/freq", 0.0))], sines=[_sine(w, f"sg{i}/sines/0")],
                             awg=Awg(w, f"sg{i}/awg"))
                           for i in range(n_sg)]
        self.synthesizers = [N(centerfreq=Center(w, f"synth{k}/centerfreq", 5e9)) for k in range(4)]
        qa, sp = self.qachannels[0], "qa/spectroscopy"
        qa.oscs = [N(freq=V(w, "qa/oscs/0/freq", 0.0), gain=V(w, "qa/oscs/0/gain", 0.0))]
        qa.spectroscopy = N(envelope=N(wave=V(w, sp + "/envelope/wave", []), enable=V(w, sp + "/envelope/enable", 0),
                                       delay=V(w, sp + "/envelope/delay", 0.0)),
                            trigger=N(channel=V(w, sp + "/trigger/channel", "")))
        qa.generator = Generator(self)
        qa.generator.auxtriggers = [N(channel=V(w, "qa/generator/auxtriggers/0/channel", ""))]
        qa.triggers = [N(level=V(w, "qa/triggers/0/level", 0.0), imp50=V(w, "qa/triggers/0/imp50", 0))]
        qa.markers = [N(source=V(w, "qa/markers/0/source", ""))]
        clk = "system/clocks/referenceclock"
        src = V(w, clk + "/in/source", 0)
        self.system = N(clocks=N(referenceclock=N(
            in_=N(source=src, sourceactual=lambda: src() if world is None or world.ref_ok else 0,
                  status=lambda: 0 if src() == 0 or world.ref_ok else 1, freq=lambda: 10e6),
            out=N(enable=V(w, clk + "/out/enable", 0), freq=V(w, clk + "/out/freq", 10e6)))))
        self.scopes = [Scope(self)]

    def check_compatibility(self) -> None:
        if not self.compatible:
            raise RuntimeError("LabOne Data Server 25.4 and zhinst 26.1 are incompatible")


class Sweeper:
    """shfqa_sweeper：run() 回傳一條 notch 共振（f0、kappa），跟真的一樣是收到的電壓（V rms）。"""

    def __init__(self, world: "World") -> None:
        log = world.sweeper_log
        self.world = world
        self.device = V(log, "device", None)
        self.rf = N(channel=V(log, "rf/channel"), center_freq=V(log, "rf/center_freq"),
                    input_range=V(log, "rf/input_range"), output_range=V(log, "rf/output_range"))
        self.sweep = N(start_freq=V(log, "sweep/start_freq"), stop_freq=V(log, "sweep/stop_freq"),
                       num_points=V(log, "sweep/num_points"), oscillator_gain=V(log, "sweep/oscillator_gain"),
                       psd=V(log, "sweep/psd", False))
        self.average = N(integration_time=V(log, "average/integration_time"),
                         num_averages=V(log, "average/num_averages"), mode=V(log, "average/mode"))
        self.runs: List[Dict[str, Any]] = []

    def run(self) -> Dict[str, Any]:
        dev = self.device()
        qa = dev.qachannels[0]
        if not qa.input.on():                         # 真的 Sweeper 不會報錯，只會讀到沒有意義的值；測試要抓到漏開接收端
            raise RuntimeError("input off")
        f = self.rf.center_freq() + np.linspace(self.sweep.start_freq(), self.sweep.stop_freq(), self.sweep.num_points())
        w = self.world
        if self.sweep.psd():                          # 功率頻譜密度（V rms² / Hz）：雜訊底 ＋ 外面進來的單頻訊號
            t = self.average.integration_time()
            psd = np.full(f.size, 10 ** ((w.floor_dbm_hz - 30) / 10) * 50)
            for f0, dbm in w.tones:
                psd = psd + 10 ** ((dbm - 30) / 10) * 50 * t * np.sinc((f - f0) * t) ** 2
            if self.sweep.oscillator_gain():
                psd = psd + 1.0                       # 忘了關輸出：整條都不對
            return {"vector": psd}
        s21 = 1 - w.eta / (1 + 2j * (f - w.f0) / w.kappa)
        p_out = self.rf.output_range() + 20 * np.log10(self.sweep.oscillator_gain())     # 送出的功率 dBm
        raw = s21 * np.sqrt(50 * 10 ** ((p_out - 30) / 10))
        if not qa.output.on():                        # 沒有輸出：照樣掃完，只剩雜訊
            raw = 1e-7 * np.random.default_rng(0).standard_normal(f.size) + 0j
        qa.spectroscopy.envelope.enable(0)            # 真的 Sweeper：連續波掃頻會關掉脈衝、換掉序列程式與觸發
        qa.spectroscopy.trigger.channel("chan0swtrig0")
        qa.generator.load_sequencer_program("// sweeper")
        self.runs.append({"device_center": qa.centerfreq(), "device_in": qa.input.range(),
                          "device_out": qa.output.range(), "sleeps_before": list(w.sleeps)})
        return {"vector": raw}


class World:
    def __init__(self, serial: str = "dev0001", n_sg: int = 6, compatible: bool = True) -> None:
        self.devices = {serial.lower(): Device(serial, n_sg, compatible, self)}
        self.sweeper_log: List = []
        self.sweeper = Sweeper(self)
        self.f0, self.kappa, self.eta = 5.0248e9, 1e6, 0.9
        self.sleeps: List[float] = []
        self.sessions: List[Any] = []
        self.syncs = 0
        self.ref_ok = True                            # 背板 Ref In 有乾淨的 10 MHz
        self.ext_trigger = False                      # Trig In A 有訊號
        self.floor_dbm_hz = -150.0
        self.tones: List[Any] = []                    # 外面進來的單頻訊號 [(Hz, dBm)]
        self.labone = "26.10.0.988"                   # Data Server 的版本
        self.package = "26.10.0.988"                  # zhinst 套件的版本
        self.hidden = 0                               # 前幾次問都還看不到儀器（剛啟動 Data Server）
        self.taken = False                            # 別台電腦的 Data Server 正連著它

    def module(self) -> types.ModuleType:
        world = self

        class Session:
            def __init__(self, host: str, port: Any = None, *, allow_version_mismatch: bool = False) -> None:
                if world.labone.split(".")[:2] != world.package.split(".")[:2] and not allow_version_mismatch:
                    raise RuntimeError("ZIAPIVersionException: data server is on a different version")
                self.host, self.port = host, port
                self.about = N(fullversion=lambda: world.labone)
                self.daq_server = N(getString=self._string)
                self.modules = N(shfqa_sweeper=world.sweeper)
                world.sessions.append(self)

            def _string(self, path: str) -> str:
                if path == "/zi/devices/visible":
                    world.hidden -= 1
                    return "" if world.hidden >= 0 else ",".join(k.upper() for k in world.devices)
                if path == "/zi/devices":
                    return json.dumps({k.upper(): {"STATUSFLAGS": d.flags} for k, d in world.devices.items()})
                return ""

            def sync(self) -> None:
                world.syncs += 1

            def connect_device(self, serial: str, interface: Any = None) -> Device:
                d = world.devices.get(serial.lower())
                if d is None:
                    raise RuntimeError(f"device {serial} not found")
                if world.taken:
                    raise RuntimeError("device is in use")
                d.interface = interface
                return d

        mod = types.ModuleType("zhinst.toolkit")
        mod.Session = Session
        mod.Waveforms = Waveforms
        return mod

    def core(self) -> types.ModuleType:
        mod = types.ModuleType("zhinst.core")
        mod.__version__ = self.package
        return mod
