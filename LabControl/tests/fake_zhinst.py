"""假的 zhinst.toolkit（只有 SHFQC driver 用到的節點），讓 zi.shfqc 在沒有儀器時也能測。

節點名稱照 SHFQC+ User Manual 26.10 的節點樹（qachannels / sgchannels / synthesizers）與
zhinst-toolkit 的 shfqa_sweeper（rf / sweep / average）。寫入都記在 Device.writes。
"""
from __future__ import annotations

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


class N:
    """節點群組（屬性）。"""

    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


def _io(log: List, base: str) -> N:
    return N(on=V(log, base + "/on", 0), range=V(log, base + "/range", 0.0), rflfpath=V(log, base + "/rflfpath", 1))


def _sine(log: List, base: str) -> N:
    def iq(x: str) -> N:
        return N(enable=V(log, f"{base}/{x}/enable", 0), cos=N(amplitude=V(log, f"{base}/{x}/cos/amplitude", 0.0)),
                 sin=N(amplitude=V(log, f"{base}/{x}/sin/amplitude", 0.0)))
    return N(oscselect=V(log, base + "/oscselect", 0), harmonic=V(log, base + "/harmonic", 1), i=iq("i"), q=iq("q"))


class Device:
    device_type = "SHFQC"

    def __init__(self, serial: str, n_sg: int = 6, compatible: bool = True) -> None:
        self.serial = serial
        self.writes: List = []
        self.compatible = compatible
        w = self.writes
        self.qachannels = [N(centerfreq=V(w, "qa/centerfreq", 5e9), input=_io(w, "qa/input"), output=_io(w, "qa/output"),
                             mode=V(w, "qa/mode", 0))]
        self.sgchannels = [N(output=_io(w, f"sg{i}/output"), synthesizer=V(w, f"sg{i}/synthesizer", 1 + i // 2, True),
                             oscs=[N(freq=V(w, f"sg{i}/oscs/0/freq", 0.0))], sines=[_sine(w, f"sg{i}/sines/0")])
                           for i in range(n_sg)]
        self.synthesizers = [N(centerfreq=V(w, f"synth{k}/centerfreq", 5e9)) for k in range(4)]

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
                       num_points=V(log, "sweep/num_points"), oscillator_gain=V(log, "sweep/oscillator_gain"))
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
        s21 = 1 - w.eta / (1 + 2j * (f - w.f0) / w.kappa)
        p_out = self.rf.output_range() + 20 * np.log10(self.sweep.oscillator_gain())     # 送出的功率 dBm
        raw = s21 * np.sqrt(50 * 10 ** ((p_out - 30) / 10))
        if not qa.output.on():                        # 沒有輸出：照樣掃完，只剩雜訊
            raw = 1e-7 * np.random.default_rng(0).standard_normal(f.size) + 0j
        self.runs.append({"device_center": qa.centerfreq(), "device_in": qa.input.range(),
                          "device_out": qa.output.range(), "sleeps_before": list(w.sleeps)})
        return {"vector": raw}


class World:
    def __init__(self, serial: str = "dev0001", n_sg: int = 6, compatible: bool = True) -> None:
        self.devices = {serial.lower(): Device(serial, n_sg, compatible)}
        self.sweeper_log: List = []
        self.sweeper = Sweeper(self)
        self.f0, self.kappa, self.eta = 5.0248e9, 1e6, 0.9
        self.sleeps: List[float] = []
        self.sessions: List[Any] = []

    def module(self) -> types.ModuleType:
        world = self

        class Session:
            def __init__(self, host: str, port: Any = None) -> None:
                self.host, self.port = host, port
                self.modules = N(shfqa_sweeper=world.sweeper)
                world.sessions.append(self)

            def connect_device(self, serial: str, interface: Any = None) -> Device:
                d = world.devices.get(serial.lower())
                if d is None:
                    raise RuntimeError(f"device {serial} not found")
                d.interface = interface
                return d

        mod = types.ModuleType("zhinst.toolkit")
        mod.Session = Session
        return mod
