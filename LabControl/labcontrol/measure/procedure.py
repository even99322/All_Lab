"""量測程序（Procedure）：定義「每一個點要量什麼」。

掃描、暫停、回溯、手動模式、錯誤重試、斜坡、lease、存檔……全部由 Runner 負責，
所以一個新的量測邏輯通常只要實作 setup() 與 measure() 兩個方法。
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from ..core.capabilities import TraceAcquirer
from ..core.errors import ConfigError
from ..core.instrument import Parameter
from ..core.units import to_si_dict
from ..data.dataset import ChannelSpec
from ..settings import setting

if TYPE_CHECKING:  # pragma: no cover
    from ..core.station import Station
    from ..data.dataset import Dataset


@dataclass
class RunContext:
    station: "Station"
    run_id: str
    stop_event: threading.Event
    index: int = 0
    setpoints: Dict[str, float] = field(default_factory=dict)
    dataset: Optional["Dataset"] = None
    shared: Dict[str, Any] = field(default_factory=dict)   # 程序與 hooks 之間共享的暫存
    preview: bool = False                                  # 1.0.45：人工步驟邊等邊量的曲線，不會存檔

    def log(self, msg: str, level: str = "info") -> None:
        self.station.bus.log(msg, level)


class Procedure:
    """子類別用 @register_procedure("名稱") 註冊，實驗 YAML 以 procedure.type 指定。"""

    #: 1.0.41：開始量測時回讀比對（只在使用者按「開始量測」的那次；主量測後自動接著量的背景量測設為 False）
    verify_setup: bool = True

    def __init__(self, station: "Station", config: Dict[str, Any], setup: Optional[Dict[str, Any]] = None) -> None:
        self.station = station
        self.config = dict(config or {})
        self.setup_block: Dict[str, Any] = dict(setup or {})

    # 用到哪些儀器（Runner 用來連線與 lease）
    def refs(self) -> List[str]:
        return list(self.setup_block)

    def apply_setup(self, ctx: RunContext) -> None:
        """套用實驗 YAML 的 setup 區塊：
            VNA1: {start_freq: 5.0198 GHz, ...}   → VNA1.configure(**settings)
            DC1.range: 0.2                        → 參數直接設定

        1.0.36：開始量測時（流程圖或量測監控按「開始量測」）先讀一次 VNA 目前的設定，套用流程圖的設定後
        跟它比；不一樣（例如之前在前面板 go to local 改過點數 / 平均）就記一行提示。只在開始時做一次——
        量測途中不再回讀（以前每一筆都問 7 個查詢，量測時間會變成約兩倍）。

        1.0.41：每次按「開始量測」都一定比對並寫一行結果（一樣 / 不同 / 流程圖沒指定的項目沿用儀器目前的值），
        不跳視窗；主量測後自動接著量的背景量測不再比對（verify_setup = False，設定照樣套用）。"""
        verify = setting("measure.verify_instrument_settings", True) and self.verify_setup
        for ref, value in self.setup_block.items():
            obj = self.station.get(ref)
            if isinstance(obj, Parameter):
                obj.set(to_si_dict({"v": value})["v"])
            elif isinstance(value, dict) and hasattr(obj, "configure"):
                before = obj.settings_readback() if verify and hasattr(obj, "settings_readback") else None
                obj.configure(**to_si_dict(value))
                if verify:
                    self._warn_output_off(ctx, ref, obj)
                if before is None:
                    continue
                # 1.0.41：以流程圖為主——直接套用，不跳視窗；結果只寫在訊息裡（使用者 2026-12-13）
                diff = obj.settings_changed_from(before) if before else []
                kept = obj.settings_not_given(before, value) if hasattr(obj, "settings_not_given") else []
                if diff:
                    ctx.log(f"⚠️ {ref} 的設定跟流程圖不同（{'、'.join(diff)}），開始量測時已改成流程圖的設定",
                            "warning")
                else:
                    ctx.log(f"✔ {ref}：開始量測時檢查過，儀器設定跟流程圖一樣")
                if kept:
                    ctx.log(f"ℹ {ref}：流程圖沒指定的項目沿用儀器目前的值（{'、'.join(kept)}）；"
                            f"要固定的話，在量測方塊的儀器設定裡填上")
            else:
                raise ConfigError(f"setup 無法套用到 {ref}")

    @staticmethod
    def _warn_output_off(ctx: RunContext, ref: str, inst: Any) -> None:
        """開始量測時讀一次輸出開關：關著就寫一行警告（不自動打開，也不擋量測）。"""
        p = getattr(inst, "parameters", {}).get("output")
        try:
            if p is not None and not p.get():
                ctx.log(f"⚠️ {ref} 的 RF 輸出是關的：量到的會是雜訊", "warning")
        except Exception:  # noqa: BLE001 — 讀不到就算了，不影響量測
            pass

    def setup(self, ctx: RunContext) -> List[ChannelSpec]:
        """回傳這個程序會產生的資料通道。"""
        self.apply_setup(ctx)
        return []

    def measure(self, ctx: RunContext) -> Dict[str, Any]:
        """量一次（一個 shot），回傳 {channel_name: value}。"""
        raise NotImplementedError

    def on_error(self, ctx: RunContext, error: Exception) -> None:
        """measure 出錯、重試之前呼叫；可在此做儀器恢復（例如 VNA recover）。"""

    def teardown(self, ctx: RunContext) -> None:
        pass

    def metadata(self) -> Dict[str, Any]:
        return {"type": getattr(self, "registered_name", type(self).__name__),
                "config": self.config, "setup": self.setup_block}


# ---------------------------------------------------------------------------
@dataclass
class Readout:
    ref: str
    name: str
    trace: Optional[str] = None
    export_name: Optional[str] = None


def parse_readouts(items: List[Dict[str, Any]]) -> List[Readout]:
    out = []
    for d in items or []:
        if "ref" not in d:
            raise ConfigError(f"readout 缺少 ref：{d}")
        name = d.get("name") or d.get("trace") or d["ref"].split(".")[-1]
        out.append(Readout(d["ref"], name, d.get("trace"), d.get("export_name")))
    names = [r.name for r in out]
    if len(set(names)) != len(names):
        raise ConfigError(f"readout 名稱重複：{names}")
    return out


def readout_is_trace(station: "Station", r: Readout) -> bool:
    return r.trace is not None or isinstance(station.get(r.ref), TraceAcquirer)
