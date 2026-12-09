"""電源「關閉時記住、開啟時升回去」（1.0.36）。

即時數據的電源卡片、手機網頁、遠端節點都用這裡，所以記憶是同一份（LAB/source_resume.json）：

    power_off(station, refs)            → 記住目前值 / 源功能 / 量程 → 斜坡降到 0 → 關輸出（背景工作，可停止）
    power_on(station, refs, target)     → 輸出關著時先設源功能、挑量程、值歸 0 → 開輸出 → 斜坡升到 target
                                          （target 省略 = 上次關閉前的值）
    remembered(station, refs)           → {ref: 記憶}（還沒記過 → 沒有這個 ref）
    prepare_range(station, refs, value) → 「前往」之前：輸出關著且目標超過目前量程 → 換到夠用的量程；
                                          輸出開著又超過 → 擋下來並說明（量程只在輸出關閉時換）

記憶依「儀器位址 + 通道」記（同一台電源換名字、換電腦也記得）；預設升降速率 10 mA/s
（實驗室筆記本 ccukit：sweep(目標, 0.05, 0.5e-3) = 每 0.05 秒 0.5 mA）。
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .errors import ConfigError

DEFAULT_RATE_A_S = 10e-3
_LOCK = threading.Lock()


def _path() -> Path:
    from ..paths import lab_path

    return lab_path("source_resume.json")


def _load() -> Dict[str, Any]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Dict[str, Any]) -> None:
    p = _path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


def default_rate() -> float:
    from ..settings import setting

    try:
        return float(setting("live.power_rate_mA_s", 10.0)) * 1e-3
    except (TypeError, ValueError):
        return DEFAULT_RATE_A_S


def _src(station, ref: str):
    from .grouping import _src as src

    return src(station, ref)


def ident(station, ref: str) -> str:
    """記憶的鍵：儀器位址（序號在裡面）＋ 通道；沒有位址（模擬）→ 用名稱。"""
    parts = ref.split(".")
    inst = station.instruments.get(parts[0])
    addr = str((inst.options.get("address") if inst is not None else "") or parts[0])
    ch = parts[1] if len(parts) == 3 else ""
    return f"{addr}#{ch}" if ch else addr


def snapshot(station, ref: str) -> Dict[str, Any]:
    src = _src(station, ref)
    out = {"ref": ref, "level": float(src.get_level()), "unit": getattr(src, "unit", "A") or "A",
           "t": time.strftime("%Y-%m-%d %H:%M:%S")}
    if hasattr(src, "func"):
        out["func"] = src.func
    if hasattr(src, "get_range"):
        try:
            out["range"] = src.get_range()
        except Exception:  # noqa: BLE001
            pass
    return out


def remember(station, refs: List[str]) -> Dict[str, Dict[str, Any]]:
    snaps = {r: snapshot(station, r) for r in refs}
    with _LOCK:
        data = _load()
        for r, s in snaps.items():
            data[ident(station, r)] = s
        _save(data)
    return snaps


def remembered(station, refs: List[str]) -> Dict[str, Dict[str, Any]]:
    data = _load()
    out = {}
    for r in refs:
        e = data.get(ident(station, r))
        if isinstance(e, dict) and e.get("level") is not None:
            out[r] = e
    return out


def forget(station, refs: List[str]) -> None:
    with _LOCK:
        data = _load()
        for r in refs:
            data.pop(ident(station, r), None)
        _save(data)


def _physical(src) -> List[Any]:
    """實體電源：虛擬電源（interleaved_pair / group）→ 它背後的每一台（可巢狀）；實體 → 自己。

    量程與源功能只存在實體電源上；以前虛擬電源（例如「電流源1」= DC6 + DC7 異步）會被整個略過，
    開啟並升回時兩台實體的量程都沒換，升到目標就超過量程。"""
    members = getattr(src, "members", None)
    if isinstance(members, list) and members:
        out: List[Any] = []
        for m in members:
            for p in _physical(m):
                if all(p is not q for q in out):
                    out.append(p)
        return out
    return [src]


def _physical_sources(station, refs: List[str]) -> List[tuple]:
    """[(顯示名稱, 實體電源)]，依 refs 順序、不重複。"""
    out: List[tuple] = []
    for r in refs:
        top = _src(station, r)
        for p in _physical(top):
            if all(p is not q for _, q in out):
                out.append((r if p is top else (getattr(p, "full_name", None) or r), p))
    return out


def _output_on(src) -> bool:
    try:
        return bool(src.get_output())
    except Exception:  # noqa: BLE001
        return False


def _working_range(src) -> Optional[float]:
    """開啟輸出時要用的量程：與連線時相同的設定——instruments.yaml on_connect.range，
    否則 settings server.yokogawa_current_range（電流預設 0.2 A = 200 mA）/ yokogawa_voltage_range（預設 keep）。
    沒有設定（keep）→ None。"""
    dev = getattr(src, "dev", None)
    if dev is None or not hasattr(dev, "connect_range"):
        return None
    try:
        cfg = dev.options.get("on_connect") or {}
        want = cfg.get("range") if cfg.get("range") is not None else dev.connect_range(src)
        return float(want) if want else None
    except Exception:  # noqa: BLE001
        return None


def prepare_range(station, refs: List[str], value: float, smallest: bool = False) -> List[str]:
    """量程要能輸出 value。輸出關著 → 換；輸出開著又不夠 → ConfigError。回傳換了量程的說明。

    smallest=False（「前往」）：只在不夠時往上換。
    smallest=True（⏻ 開啟輸出）：換到「工作量程」——連線時的量程設定（電流預設 200 mA），目標更大才再往上；
    沒有設定（電壓預設 keep）→ 最小夠用的。以前電流也挑最小的：從 0 開啟 → 1 mA 檔（上限 1.2 mA），
    之後量測要 2 mA 就失敗，而輸出開著又不能換量程。"""
    notes = []
    for r, src in _physical_sources(station, refs):      # 虛擬電源 → 背後每一台實體（每台約輸出 value）
        if not hasattr(src, "pick_range") or not hasattr(src, "range_info"):
            continue
        want = src.pick_range(value)
        if want is None:
            raise ConfigError(f"{r}：{value:g} 超過這台電源最大的量程")
        if smallest:
            work = _working_range(src)
            if work is not None:
                work = src.pick_range(work) or work
                want = max(want, work)
        info = src.range_info()
        fits = info is not None and abs(value) <= info[0] * (1 + 1e-9)
        if fits and not (smallest and src.range is not None and abs(want - src.range) > 1e-15):
            continue
        if _output_on(src):
            if fits:
                continue
            raise ConfigError(f"{r}：目標超過目前量程（{src.range:g}），量程只能在輸出關閉時換——先關閉輸出再前往")
        src.parameters["range"].set(want)
        notes.append(f"{r} 量程 → {want:g}")
    return notes


def power_off(station, refs: List[str], rate: Optional[float] = None) -> str:
    """記住 → 降到 0 → 關輸出。回傳斜坡工作 id（view()['then'] == 'off'）。"""
    from .grouping import GroupRamp

    on = [r for r in refs if _output_on(_src(station, r))]
    if on:
        remember(station, on)          # 已經關著的不覆蓋（保留上次關閉前的值）
    job = GroupRamp(station, refs, 0.0, rate or default_rate(), then="off")
    return job.start().id


def power_on(station, refs: List[str], target: Optional[float] = None, rate: Optional[float] = None,
             func: Optional[str] = None) -> str:
    """設源功能 / 量程（輸出關著時）→ 開輸出 → 升到 target（省略 = 記住的值；沒記過 = 0）。"""
    from .grouping import GroupRamp

    if target is None:
        mem = remembered(station, refs[:1])
        target = float(mem[refs[0]]["level"]) if mem else 0.0
        if func is None and mem:
            func = mem[refs[0]].get("func")
    target = float(target)
    for r, phys in _physical_sources(station, refs):      # 源功能在實體電源上（虛擬電源背後的每一台）
        if func and not _output_on(phys) and getattr(phys, "func", None) and func != phys.func:
            phys.parameters["function"].set(func)
    for r in refs:
        src = _src(station, r)
        if not _output_on(src):
            if abs(src.get_level()) > 0:
                src._raw_set(0.0)               # 輸出關著：直接歸 0（不會流過負載）
    prepare_range(station, refs, target, smallest=True)
    for r in refs:
        src = _src(station, r)
        if not _output_on(src):
            src.set_output(True)
    job = GroupRamp(station, refs, target, rate or default_rate(), then="on")
    return job.start().id
