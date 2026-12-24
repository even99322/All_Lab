"""內建量測程序。"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from ..core.capabilities import POWER_UNIT, TraceAcquirer
from ..core.errors import InstrumentError
from ..core.registry import register_procedure
from ..data.dataset import ChannelSpec
from .procedure import Procedure, RunContext, parse_readouts, readout_is_trace


@register_procedure("trace_sweep")
class TraceSweep(Procedure):
    """最通用的「掃參數 → 讀資料」程序。

    readouts 可以混合：
        - {ref: VNA1, trace: S21}          向量（TraceAcquirer）
        - {ref: DC5.ch1.measured}          純量（任何可讀參數）

    舊 sweep_main.py 的「調 DC → 量 VNA」就是：
        sweep 掃 magnet_A.level，readouts = [{ref: VNA1, trace: S21}]
    換成 SHFQC、換成別台 VNA、多加一台電表，都只要改 YAML。
    """

    def __init__(self, station, config: Dict[str, Any], setup=None) -> None:
        super().__init__(station, config, setup)
        self.readouts = parse_readouts(self.config.get("readouts", []))

    def refs(self) -> List[str]:
        return super().refs() + [r.ref for r in self.readouts]

    def setup(self, ctx: RunContext) -> List[ChannelSpec]:
        super().setup(ctx)
        specs = []
        self._specs: Dict[str, int] = {}          # trace 通道名 → specs 裡的位置（點數檢查用）
        self._channels = specs
        for r in self.readouts:
            if readout_is_trace(self.station, r):
                acq: TraceAcquirer = self.station.acquirer(r.ref)
                ax = acq.x_axis(r.trace)
                inst = self.station.instruments[r.ref.split(".")[0]]
                group = inst.options.get("labber_name", inst.name)
                self._specs[r.name] = len(specs)
                specs.append(ChannelSpec(
                    name=r.name, vector=True, complex=True, x_name=ax.name, x_unit=ax.unit,
                    unit=POWER_UNIT if r.trace in acq.POWER_TRACES else "",
                    x_values=np.asarray(ax.values), export_name=r.export_name or f"{group} - {r.name}",
                    source=r.ref, labber_group=group, labber_settings=acq.labber_settings(r.trace),
                ))
            else:
                p = self.station.parameter(r.ref)
                specs.append(ChannelSpec(name=r.name, unit=p.unit, export_name=r.export_name, source=r.ref))
        return specs

    def measure(self, ctx: RunContext) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for r in self.readouts:
            if readout_is_trace(self.station, r):
                acq = self.station.acquirer(r.ref)
                z = acq.acquire(r.trace)
                self._note_overload(ctx, r, acq)
                out[r.name] = self._same_points(ctx, r, z)
            else:
                out[r.name] = float(self.station.parameter(r.ref).get())
        return out

    def _note_overload(self, ctx: RunContext, r, acq: Any) -> None:
        """這一筆量的時候輸入 / 輸出過載（SHFQC）：記進資料檔的 metadata（第幾筆、哪一邊），第一次發生時也寫進記錄。"""
        over = getattr(acq, "last_overload", "")
        ds = getattr(ctx, "dataset", None)
        if not over or ds is None or getattr(ctx, "preview", False):
            return
        seen = ds.metadata.setdefault("overload", [])
        if not seen:
            ctx.log(f"⚠️ {r.ref} {r.trace}：{over}過載，波形可能失真（功率調低或輸入範圍調高）；"
                    "過載的是哪幾筆會寫進資料檔", "warning")
        seen.append({"point": len(ds), "trace": r.name, "where": over})

    def _same_points(self, ctx: RunContext, r, z):
        """1.0.38：這一筆的點數要跟這次量測的頻率軸一樣，不然整個檔存不進去（np.stack / netCDF 維度衝突）。
        只比長度、不送查詢。不一樣（例如量測途中在 VNA 前面板改了點數）：
          1. 改回流程圖的設定（setup 裡有這台 VNA 時）再量一次；
          2. 還沒有任何一點的數據時：重新讀頻率軸（開始時讀到的可能是舊的），一致就改用新的；
          3. 都不行 → InstrumentError：這一筆不收；Runner 重試一次後自動暫停，排除後按「繼續」。前面的數據照常存檔。"""
        idx = getattr(self, "_specs", {}).get(r.name)
        if idx is None:
            return z
        spec = self._channels[idx]
        want = len(spec.x_values) if spec.x_values is not None else None
        if want is None or np.size(z) == want:
            return z
        got = int(np.size(z))
        inst_ref = r.ref.split(".")[0]
        ctx.log(f"⚠️ {r.ref} {r.trace} 這一筆有 {got} 點，跟這次量測的 {want} 點不同"
                f"（可能在 VNA 前面板改了點數）", "warning")
        obj = self.station.get(inst_ref)
        settings = self.setup_block.get(inst_ref)
        if isinstance(settings, dict) and hasattr(obj, "configure"):
            from ..core.units import to_si_dict

            obj.configure(**to_si_dict(settings))
            z = self.station.acquirer(r.ref).acquire(r.trace)
            if np.size(z) == want:
                ctx.log(f"↩️ {inst_ref} 已改回流程圖的設定，重量這一筆（{want} 點）", "warning")
                return z
        ds = getattr(ctx, "dataset", None)
        if ds is not None and not len(ds):
            acq = self.station.acquirer(r.ref)
            cache = getattr(acq, "_stimulus", None)
            if isinstance(cache, dict):
                cache.pop(r.trace, None)
            x = np.asarray(acq.x_axis(r.trace).values)
            if len(x) == np.size(z):
                spec.x_values = x
                ctx.log(f"↩️ {r.ref} {r.trace} 的頻率軸重新讀取為 {len(x)} 點", "warning")
                return z
        raise InstrumentError(
            f"{r.ref} {r.trace} 有 {int(np.size(z))} 點，這次量測的頻率軸是 {want} 點，數據存不進同一個檔。"
            f"請把 VNA 點數改回 {want}（或結束後重新開始量測）；之前的數據會照常存檔")

    def on_error(self, ctx: RunContext, error: Exception) -> None:
        for r in self.readouts:
            inst = self.station.instruments[r.ref.split(".")[0]]
            if hasattr(inst, "recover"):
                try:
                    inst.recover()
                except Exception:  # noqa: BLE001
                    pass
