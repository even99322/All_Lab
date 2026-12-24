"""量測引擎（Runner）：把 SweepPlan + Procedure + Hooks + Writers 串起來執行。

保留舊 sweep_main.py MeasurementThread 的所有行為，但與 UI 完全解耦：
    暫停 / 繼續 / 中斷          pause() resume() stop()
    退回上一點                  rollback()
    手動步進模式                set_manual(True) → measure_once() / loop_start() / loop_stop() / accept(retain)
    人工步驟（1.0.45）          RunOptions.steps：走到那裡停下來等人調好 → step_done(實際值)
    條件觸發（1.0.36）          RunOptions.triggers：自動掃描中符合條件 → 手動步進（可自動結束）/ 暫停 / 停止
                                set_triggers(dict | None) 量測中更換條件
    斜坡到起點、結束後停靠      RunOptions.approach_rate / park / park_rate
    吸收峰型態變化自動暫停      hooks（dip_shape_pause）
新增：
    錯誤重試與自動暫停          RunOptions.retries / on_error
    儀器 lease                  量測期間其他前端無法寫入同一台儀器
    逐點寫檔                    writers（當機不丟資料）

所有控制方法都是執行緒安全的（只是把指令丟進 queue），任何前端都可以呼叫。
Runner 本身不 import 任何 GUI 套件。
"""
from __future__ import annotations

import datetime as _dt
import logging
import math
import queue
import threading
import time
import traceback
import weakref
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.capabilities import Source
from ..core.instrument import Parameter, acting_as
from ..core.station import Station
from ..core.units import parse_quantity
from ..core import timing
from ..data.dataset import ChannelSpec, Dataset, PointRecord
from .conditions import GroupResult, TriggerSpec, channel_x, format_result
from .hooks import Hook
from .procedure import Procedure, RunContext
from .sweep import SweepPlan

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "idle"
    PREPARING = "preparing"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    ABORTED = "aborted"
    FAILED = "failed"


class Cmd(str, Enum):
    PAUSE = "pause"
    RESUME = "resume"
    STOP = "stop"
    ROLLBACK = "rollback"
    MANUAL_ON = "manual_on"
    MANUAL_OFF = "manual_off"
    MEASURE_ONCE = "measure_once"
    LOOP_START = "loop_start"
    LOOP_STOP = "loop_stop"
    ACCEPT = "accept"
    TRIGGERS = "triggers"
    STEP_DONE = "step_done"


_MANUAL_CMDS = {Cmd.MEASURE_ONCE, Cmd.LOOP_START, Cmd.LOOP_STOP, Cmd.ACCEPT}

#: 人工步驟邊等邊量：兩筆之間的間隔、一筆超過多久就不再量（s）
PREVIEW_EVERY_S = 0.2
PREVIEW_LIMIT_S = 15.0


@dataclass
class RunOptions:
    manual: bool = False
    approach_rate: Optional[float] = None   # 移動到第一點的斜坡速率（SI/s）；None=用儀器預設
    park: Any = "start"                     # 結束後：start | none | 數值 | {軸名稱或 target: start | none | 數值}
    park_rate: Optional[float] = None
    settle_first: float = 0.0               # 移動到第一點後額外等待（s）
    retries: int = 1                        # 量測失敗自動重試次數
    on_error: str = "pause"                 # 重試仍失敗：pause（等人處理）| stop
    max_shots: int = 400                    # 手動模式每點最多暫存幾筆
    repeat_shots: int = 1                   # 1.0.7：自動模式每點量幾次（> 1 → 全部保留，量完在 QC 視窗挑）
    loop_interval: float = 0.01
    manual_loop: bool = True                # 1.0.10：手動步進時每一點一進來就循環量測（按「循環量測」可以停）
    triggers: Optional[Dict[str, Any]] = None   # 1.0.36：條件觸發（寫法見 measure/conditions.py）
    steps: Optional[List[Dict[str, Any]]] = None   # 1.0.45：人工步驟（scheme/compile.py 產生；外層在前）

    @classmethod
    def from_config(cls, d: Optional[Dict[str, Any]]) -> "RunOptions":
        """實驗 / 方案的 run: 區塊；沒寫的欄位用 settings.yaml 的 run_defaults。"""
        from ..settings import setting

        d = {**(setting("run_defaults", {}) or {}), **dict(d or {})}
        if d.get("repeat_shots") is not None:
            try:
                d["repeat_shots"] = max(1, int(d["repeat_shots"]))
            except (TypeError, ValueError):
                d["repeat_shots"] = 1
        if d.get("loop_interval") is not None:
            d["loop_interval"] = parse_quantity(d["loop_interval"], "s")
        if d.get("settle_first") is not None:
            d["settle_first"] = parse_quantity(d["settle_first"], "s")
        for k in ("approach_rate", "park_rate"):
            if d.get(k) is not None:
                d[k] = parse_quantity(d[k])
        if isinstance(d.get("park"), str) and d["park"] not in ("start", "none", "stay"):
            d["park"] = parse_quantity(d["park"])
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})


class Runner:
    _instances: "weakref.WeakSet[Runner]" = weakref.WeakSet()

    @classmethod
    def active_runners(cls) -> List["Runner"]:
        return [r for r in list(cls._instances) if r.is_active]

    @classmethod
    def stop_all(cls, wait: Optional[float] = 30.0) -> None:
        """關閉程式前呼叫：安全中斷所有量測（包含斜坡停靠）。"""
        rs = cls.active_runners()
        for r in rs:
            r.stop()
        for r in rs:
            r.wait(wait)

    def __init__(self, station: Station, procedure: Procedure, plan: SweepPlan, *,
                 options: Optional[RunOptions] = None, hooks: Sequence[Hook] = (),
                 writers: Sequence[Any] = (), name: str = "run",
                 metadata: Optional[Dict[str, Any]] = None) -> None:
        self.station = station
        self.bus = station.bus
        self.procedure = procedure
        self.plan = plan
        self.options = options or RunOptions()
        self.hooks: List[Hook] = list(hooks)
        self.writers = list(writers)
        self.name = name
        self.run_id = f"{name}@{_dt.datetime.now():%H%M%S}-{id(self) % 10000:04d}"
        self.metadata = dict(metadata or {})

        self.state = State.IDLE
        self.dataset: Optional[Dataset] = None
        self.error: Optional[BaseException] = None
        self.manual = self.options.manual
        self.index = 0
        #: 1.0.36：條件觸發；設定寫錯在這裡就報錯（開始量測前）
        self.trigger: Optional[TriggerSpec] = TriggerSpec.from_config(self.options.triggers)
        self._xmap: Dict[str, Any] = {}
        self._after: Optional[str] = None       # 觸發動作 pause / stop：這一點存檔後執行
        self._cool: Optional[Dict[str, Any]] = None   # 1.0.38 觸發冷卻：{"until": count|leave, "left": 剩幾點}
        #: 1.0.45 人工步驟：{步驟 id: 上次調好時外圈走到哪}、{通道: 這一段的實際值}、{步驟 id: 上次填的值}
        self.steps: List[Dict[str, Any]] = [dict(s) for s in self.options.steps or []]
        self._step_at: Dict[str, Tuple[int, ...]] = {}
        self._step_values: Dict[str, float] = {s["channel"]: float("nan") for s in self.steps if s.get("channel")}
        self._step_last: Dict[str, float] = {}

        self._cmds: "queue.Queue[Tuple[Cmd, Any]]" = queue.Queue()
        self._stop = threading.Event()
        self._rollback = 0          # 待處理的回溯次數（每按一次退一點）
        self._moved = False
        self._last_applied: Dict[str, float] = {}
        self._thread: Optional[threading.Thread] = None
        self._done = threading.Event()
        self._ctx: Optional[RunContext] = None
        Runner._instances.add(self)

    # ======================================================================
    # 公開控制 API（任何執行緒皆可呼叫）
    # ======================================================================
    def pause(self) -> None: self._send(Cmd.PAUSE)
    def resume(self) -> None: self._send(Cmd.RESUME)
    def rollback(self) -> None: self._send(Cmd.ROLLBACK)
    def measure_once(self) -> None: self._send(Cmd.MEASURE_ONCE)
    def loop_start(self) -> None: self._send(Cmd.LOOP_START)
    def loop_stop(self) -> None: self._send(Cmd.LOOP_STOP)
    def accept(self, retain: Optional[bool] = None) -> None:
        """retain=None：用預設（條件觸發設定的「保留此點所有暫存」，沒有就不保留）。"""
        self._send(Cmd.ACCEPT, retain)

    def step_done(self, value: Optional[float] = None, step: str = "") -> None:
        """人工步驟調好了，繼續量。value：實際調到多少（步驟的顯示單位）；None = 就是畫面上建議的值。
        step：哪一個步驟（manual.step 事件的 id）；不是正在等的那個就不算（按了兩下、遠端慢半拍）。"""
        self._send(Cmd.STEP_DONE, (None if value is None else float(value), str(step or "")))

    def set_manual(self, enabled: bool) -> None:
        self._send(Cmd.MANUAL_ON if enabled else Cmd.MANUAL_OFF)

    def set_triggers(self, config: Any) -> None:
        """量測中更換條件觸發（None / {} = 關閉）。設定寫錯會在呼叫端直接丟 ConfigError。"""
        self._send(Cmd.TRIGGERS, TriggerSpec.from_config(config))

    def toggle_pause(self) -> None:
        self.resume() if self.state == State.PAUSED else self.pause()

    def stop(self) -> None:
        self._stop.set()
        self._send(Cmd.STOP)

    def hook(self, name: str) -> Optional[Hook]:
        return next((h for h in self.hooks if h.name == name), None)

    @property
    def is_active(self) -> bool:
        return self.state in (State.PREPARING, State.RUNNING, State.PAUSED)

    def start(self) -> threading.Thread:
        """在背景執行緒開始量測（GUI / web 用）。非 daemon：確保程式關閉前完成安全停靠。"""
        if self._thread is not None:
            raise RuntimeError("Runner 只能啟動一次；請建立新的 Runner")
        self._thread = threading.Thread(target=self.run, name=self.run_id, daemon=False)
        self._thread.start()
        return self._thread

    def wait(self, timeout: Optional[float] = None) -> bool:
        return self._done.wait(timeout)

    # ======================================================================
    # 主流程
    # ======================================================================
    def run(self) -> Optional[Dataset]:
        """阻塞式執行（腳本 / Jupyter 用）。回傳 Dataset。"""
        status = State.FAILED
        ctx = RunContext(self.station, self.run_id, self._stop)
        self._ctx = ctx
        from .watchdog import StallWatchdog

        dog = StallWatchdog(self).start()          # 太久沒有進度 → 存執行緒狀態到 LAB/logs
        try:
            with acting_as(self.run_id):
                self._set_state(State.PREPARING)
                refs = sorted(set(self.procedure.refs() + [a.target for a in self.plan.axes if a.target]))
                self.station.ensure_connected(refs)
                with self.station.lease(self.run_id, refs):
                    status = self._run_leased(ctx, refs)
        except Exception as e:  # noqa: BLE001
            self.error = e
            status = State.FAILED
            self.bus.log(f"❌ 量測失敗：{e}", "error")
            log.debug(traceback.format_exc())
        finally:
            dog.stop()
            for w in self.writers:
                try:
                    w.close(self.dataset, status.value)
                except Exception:  # noqa: BLE001
                    log.exception("writer 關閉失敗")
            self._set_state(status)
            self.bus.publish("run.finished", run_id=self.run_id, dataset=self.dataset,
                             status=status.value, error=str(self.error) if self.error else None)
            self._done.set()
        return self.dataset

    def _run_leased(self, ctx: RunContext, refs: List[str]) -> State:
        channels = list(self.procedure.setup(ctx))
        channels += [ChannelSpec(name=s["channel"], unit=s.get("unit") or "", source="manual")
                     for s in self.steps if s.get("channel")]
        meta = {
            "run_id": self.run_id,
            "created": _dt.datetime.now().isoformat(timespec="seconds"),
            "procedure": self.procedure.metadata(),
            "sweep": [{"target": a.target, "name": a.name, "unit": a.unit, "display_unit": a.display_unit,
                       "n": int(len(a.values)), "first": float(a.values[0]), "last": float(a.values[-1]),
                       "settle": a.settle} for a in self.plan.axes],
            "run_options": asdict(self.options),
            "snapshot": self.station.snapshot(refs),
            **self.metadata,
        }
        self.dataset = Dataset(self.name, [a.spec() for a in self.plan.axes], channels, meta)
        ctx.dataset = self.dataset
        self._xmap = channel_x(channels)
        self._ts = None                                   # 1.0.41 排錯模式（平常關著：完全不經過）
        from . import troubleshoot

        if troubleshoot.enabled():
            self._ts = troubleshoot.Troubleshooter(self)
            try:
                self._ts.start(refs)
            except Exception as e:  # noqa: BLE001 - 排錯本身出錯不影響量測
                log.warning("排錯模式開始檢查失敗：%s", e)
        if self.trigger is not None and self.trigger.active:
            self.bus.log(f"🎯 條件觸發：{self.trigger.describe()}")
        for w in self.writers:
            w.open(self.dataset)
        for h in self.hooks:
            h.on_run_start(ctx)
        self.bus.publish("run.started", run_id=self.run_id, dataset=self.dataset)
        self._set_state(State.RUNNING)

        n_total = len(self.plan)
        try:
            self.bus.log(f"開始掃描（共 {n_total} 點）")
            self._apply(0, approach=True)
            if self.options.settle_first:
                self._sleep(self.options.settle_first)
            t0 = time.monotonic()
            i = 0
            while i < n_total:
                self.index = i
                self._drain()
                if self._stop.is_set():
                    break
                if self._rollback:
                    i = self._do_rollback(i)
                    continue
                if self.state == State.PAUSED:
                    self._wait_while_paused()
                    continue

                ctx.index, ctx.setpoints = i, self.plan.setpoints(i)
                ts = self._ts
                tp = [time.perf_counter()] if ts else None
                settle = self._apply(i)
                if ts:
                    tp.append(time.perf_counter())
                self._progress(i, n_total, t0)
                if self.steps:
                    ok, asked, extra = self._manual_steps(i, ctx)
                    if not ok:                   # 等人的時候按了停止或退回
                        continue
                    if asked:
                        settle = max(settle, extra)
                        self._progress(i, n_total, t0)      # 顯示實際調到的值
                if not self._sleep(settle):
                    continue
                if ts:
                    tp.append(time.perf_counter())
                    was_manual = self.manual
                    timing.reset()
                rec = self._acquire_manual(i, ctx) if self.manual else self._acquire_auto(i, ctx)
                if ts:
                    parts = timing.take()
                    tp.append(time.perf_counter())
                if rec is None:
                    continue
                self._commit(rec)
                if ts:
                    tp.append(time.perf_counter())
                action = self._run_hooks(ctx, rec)
                if ts:
                    tp.append(time.perf_counter())
                    try:
                        ts.point(i, tp, parts, was_manual, rec)
                    except Exception as e:  # noqa: BLE001
                        log.warning("排錯模式記錄失敗：%s", e)
                after, self._after = self._after, None
                if after == "stop" or (after == "pause" and action != "stop"):
                    action = after
                i += 1
                if action == "stop":
                    self._stop.set()
                elif action == "pause" and self.state == State.RUNNING:
                    self._set_state(State.PAUSED)
            self._progress(i, n_total, t0)
            if self._ts is not None:
                try:
                    self._ts.finish(self.dataset)
                except Exception as e:  # noqa: BLE001
                    log.warning("排錯模式結束統計失敗：%s", e)
            status = State.ABORTED if self._stop.is_set() and i < n_total else State.FINISHED
            self.bus.log("✅ 掃描結束" if status == State.FINISHED else "⚠️ 掃描已中斷")
            return status
        finally:
            for fn in (lambda: self.procedure.teardown(ctx), *[lambda h=h: h.on_run_end(ctx) for h in self.hooks]):
                try:
                    fn()
                except Exception:  # noqa: BLE001
                    log.exception("teardown 失敗")
            self._park()

    # ======================================================================
    # 指令處理
    # ======================================================================
    def _send(self, cmd: Cmd, arg: Any = None) -> None:
        self._cmds.put((cmd, arg))

    def _handle_global(self, cmd: Cmd, arg: Any) -> bool:
        if cmd == Cmd.PAUSE:
            if self.state == State.RUNNING:
                self._set_state(State.PAUSED)
                self.bus.log("⏸ 量測已暫停")
        elif cmd == Cmd.RESUME:
            if self.state == State.PAUSED:
                self._set_state(State.RUNNING)
                self.bus.log("▶ 繼續量測")
        elif cmd == Cmd.STOP:
            self._stop.set()
        elif cmd == Cmd.ROLLBACK:
            self._rollback += 1
        elif cmd in (Cmd.MANUAL_ON, Cmd.MANUAL_OFF):
            was = self.manual
            self.manual = cmd == Cmd.MANUAL_ON
            self.bus.publish("run.manual", run_id=self.run_id, enabled=self.manual)
            if was and not self.manual:
                self._start_cooldown("切回自動掃描")
        elif cmd == Cmd.TRIGGERS:
            self.trigger = arg
            on = arg is not None and arg.active
            if self._cool is not None and not (on and arg.cooldown):
                self._end_cooldown(None)              # 新設定關了冷卻（或關了條件觸發）→ 不再冷卻
            self.bus.log(f"🎯 條件觸發已更新：{arg.describe()}" if on else "🎯 條件觸發已關閉")
            self.bus.publish("trigger.config", run_id=self.run_id,
                             config=arg.to_config() if arg is not None else None, active=on)
        else:
            return False
        return True

    def _drain(self) -> None:
        while True:
            try:
                cmd, arg = self._cmds.get_nowait()
            except queue.Empty:
                return
            if not self._handle_global(cmd, arg):
                log.debug("忽略指令 %s（目前非手動模式）", cmd)

    def _wait_while_paused(self) -> None:
        t0 = time.monotonic()
        try:
            while self.state == State.PAUSED and not self._stop.is_set() and not self._rollback:
                try:
                    cmd, arg = self._cmds.get(timeout=0.1)
                except queue.Empty:
                    continue
                self._handle_global(cmd, arg)
        finally:
            # 暫停的總時間記進 metadata（寵物經驗值算「量測時間」時扣掉；不影響數據）
            ds = getattr(self, "dataset", None)
            if ds is not None:
                ds.metadata["paused_seconds"] = round(float(ds.metadata.get("paused_seconds", 0.0))
                                                      + time.monotonic() - t0, 3)

    def _sleep(self, seconds: float) -> bool:
        """可被中斷的等待；被 stop / rollback 打斷回傳 False。"""
        deadline = time.monotonic() + seconds
        while True:
            self._drain()
            if self._stop.is_set() or self._rollback:
                return False
            remain = deadline - time.monotonic()
            if remain <= 0:
                return True
            time.sleep(min(0.05, remain))

    def _do_rollback(self, i: int) -> int:
        steps, self._rollback = self._rollback, 0
        if i <= 0 or self.dataset is None:
            self.bus.log("⚠️ 已經是第一點，無法退回", "warning")
            return i
        new_i = max(0, i - steps)
        self.dataset.truncate(new_i)
        for w in self.writers:
            w.truncate(self.dataset, new_i)
        for h in self.hooks:
            h.on_rollback(self._ctx, new_i)
        sp = self.plan.setpoints(new_i)
        self.bus.log(f"⏪ 已回溯至第 {new_i + 1} 點 {self._fmt_sp(sp)}")
        self.bus.publish("point.rollback", run_id=self.run_id, index=new_i, setpoints=sp)
        if self.state == State.PAUSED:
            self._apply(new_i)   # 暫停中回溯：立刻把儀器設回該點（與舊版相同）
        return new_i

    # ======================================================================
    # 人工步驟（1.0.45）
    # ======================================================================
    def _manual_steps(self, i: int, ctx: RunContext) -> Tuple[bool, bool, float]:
        """這一點之前要人調的都問過一次（同一段外圈只問一次）。
        → (可以量了, 有問過, 調完要再等幾秒)；等的時候被停止 / 退回 → 不能量。"""
        mi = self.plan.multi_index(i)
        settle, asked = 0.0, False
        for s in self.steps:
            at = mi[:int(s.get("depth") or 0)]
            if self._step_at.get(s["id"]) == at:
                continue
            self._step_at.pop(s["id"], None)     # 開始問就算動過：退回上一段會再問一次
            if not self._ask(s, i, mi, ctx):
                return False, True, 0.0
            self._step_at[s["id"]] = at
            asked, settle = True, max(settle, float(s.get("settle") or 0.0))
        return True, asked, settle

    def _ask(self, s: Dict[str, Any], i: int, mi: Tuple[int, ...], ctx: RunContext) -> bool:
        """停下來等人調好；等的時候一直量（不存檔），調的人看得到曲線怎麼動。"""
        name, unit = str(s.get("name") or ""), str(s.get("unit") or "")
        k = s.get("axis")
        axis = self.plan.axes[k] if k is not None else None
        want = float(axis.values[mi[k]]) * axis.display_scale if axis is not None else s.get("value")
        if want is None:
            want = self._step_last.get(s["id"])
        goal = f"{name}調到 {want:.6g} {unit}".rstrip() if name and want is not None else f"調整{name}" if name else ""
        text = "，".join(x for x in (goal, str(s.get("prompt") or "")) if x) or "停在這裡等你處理"
        info = {"run_id": self.run_id, "index": i, "id": s["id"], "name": name, "unit": unit, "text": text}
        t0 = time.monotonic()
        self._set_state(State.PAUSED)
        self.bus.log(f"✋ 第 {i + 1} 點，人工步驟：{text}。好了按「調好了，繼續」", "warning")
        self.bus.publish("manual.step", active=True, value=want, prompt=str(s.get("prompt") or ""), **info)
        preview, due, got = bool(s.get("preview", True)), 0.0, None
        try:
            while self.state == State.PAUSED and not self._stop.is_set() and not self._rollback:
                wait = max(0.0, min(0.1, due - time.monotonic())) if preview else 0.1
                try:
                    cmd, arg = self._cmds.get(timeout=wait) if wait else self._cmds.get_nowait()
                except queue.Empty:
                    if preview and time.monotonic() >= due:
                        preview = self._preview(i, ctx)
                        due = time.monotonic() + PREVIEW_EVERY_S
                    continue
                if cmd == Cmd.STEP_DONE:
                    value, step = arg
                    if step in ("", s["id"]):
                        got = value if value is not None and math.isfinite(value) else None
                        self._set_state(State.RUNNING)
                else:
                    self._handle_global(cmd, arg)          # 「繼續」= 就是建議的值
        finally:
            took = time.monotonic() - t0
            md = self.dataset.metadata
            md["paused_seconds"] = round(float(md.get("paused_seconds", 0.0)) + took, 3)
        done = not self._stop.is_set() and not self._rollback
        if self._rollback and self.state == State.PAUSED:
            self._set_state(State.RUNNING)       # 停下來是因為這個步驟，不是使用者按暫停：退回後接著做
        value = got if got is not None else want
        if done and name and value is None:
            self.bus.log(f"⚠️ {name}沒有填實際的值，資料裡會是空的", "warning")
        elif done and name:
            self._record_step(s, i, mi, ctx, axis, float(value), want, took)
        self.bus.publish("manual.step", active=False, done=done, value=value if done else None,
                         axis=k if done and k == 0 else None, step=mi[0] if done and k == 0 else None, **info)
        return done

    def _record_step(self, s, i: int, mi, ctx: RunContext, axis, value: float, want, took: float) -> None:
        """把實際調到的值寫進資料：最外圈的掃描軸直接改軸上那一格；其他用同名的純量通道；開始前調的跟手動參數一起存。"""
        name, unit = s["name"], str(s.get("unit") or "")
        self._step_last[s["id"]] = value
        md = self.dataset.metadata
        if s.get("channel"):
            self._step_values[s["channel"]] = value
        elif axis is not None:
            axis.values[mi[s["axis"]]] = value / axis.display_scale      # Dataset 的軸是同一個陣列
            ctx.setpoints = self.plan.setpoints(i)
            self._last_applied[axis.name] = ctx.setpoints[axis.name]
            md["sweep"][s["axis"]].update(first=float(axis.values[0]), last=float(axis.values[-1]))
        else:
            rows = md.setdefault("manual", [])
            rows[:] = [r for r in rows if r.get("name") != name] + [{"name": name, "value": value, "unit": unit}]
        md.setdefault("manual_steps", []).append(
            {"point": i, "name": name, "value": value, "unit": unit, "planned": want, "waited_s": round(took, 1),
             "time": _dt.datetime.now().isoformat(timespec="seconds")})
        self.bus.log(f"✋ {name} = {value:.6g} {unit}".rstrip() + "，繼續量測")

    def _preview(self, i: int, ctx: RunContext) -> bool:
        """量一筆只給人看的。→ 要不要繼續邊等邊量。"""
        t0 = time.monotonic()
        ctx.preview = True
        try:
            data = self.procedure.measure(ctx)
        except Exception as e:  # noqa: BLE001 — 只是給人看的：停掉，不影響接下來的量測
            self.bus.log(f"⚠️ 等待調整時量不到曲線（{e}），先不更新", "warning")
            self.procedure.on_error(ctx, e)
            return False
        finally:
            ctx.preview = False
        self.bus.publish("point.shot", run_id=self.run_id, index=i, setpoints=dict(ctx.setpoints), shot=data,
                         preview=True)
        return time.monotonic() - t0 <= PREVIEW_LIMIT_S

    # ======================================================================
    # 量測
    # ======================================================================
    def _shot(self, i: int, ctx: RunContext) -> Optional[Dict[str, Any]]:
        attempt = 0
        while True:
            try:
                data = self.procedure.measure(ctx)
                data.update(self._step_values)
                self.bus.publish("point.shot", run_id=self.run_id, index=i, setpoints=dict(ctx.setpoints), shot=data)
                return data
            except Exception as e:  # noqa: BLE001
                attempt += 1
                self.bus.log(f"❌ 第 {i + 1} 點量測失敗（第 {attempt} 次）：{e}", "error")
                self.bus.publish("instrument.error", run_id=self.run_id, index=i, error=str(e))
                self.procedure.on_error(ctx, e)
                if attempt <= self.options.retries:
                    continue
                if self.options.on_error == "stop":
                    raise
                self._set_state(State.PAUSED)
                self.bus.log("⏸ 已自動暫停，排除問題後按「繼續」會重試這一點", "warning")
                self._wait_while_paused()
                if self._stop.is_set() or self._rollback:
                    return None
                attempt = 0

    def _acquire_auto(self, i: int, ctx: RunContext) -> Optional[PointRecord]:
        n = max(1, int(self.options.repeat_shots or 1))
        shots: List[Dict[str, Any]] = []
        for k in range(n):
            if k and (self._stop.is_set() or self._rollback):
                return None
            shot = self._shot(i, ctx)
            if shot is None:
                return None
            shots.append(shot)
            if n > 1:
                self.bus.publish("manual.shots", run_id=self.run_id, index=i, count=len(shots))
        tr = self.trigger
        if tr is not None and tr.active and not self.manual:
            if self._cool is not None:
                return self._cooling(i, ctx, tr, shots)
            return self._check_trigger(i, ctx, tr, shots)
        return PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=shots, selected=len(shots) - 1,
                           retained=n > 1)

    # ---- 1.0.36 條件觸發 ------------------------------------------------------------------
    def _check_trigger(self, i: int, ctx: RunContext, tr: TriggerSpec,
                       shots: List[Dict[str, Any]]) -> Optional[PointRecord]:
        res = self._eval(i, tr, shots[-1])
        for _ in range(tr.confirm - 1):           # 連續 N 筆都成立才算（在同一點再量，全部保留）
            if not res.ok:
                break
            s = self._shot(i, ctx)
            if s is None:
                return None
            shots.append(s)
            res = self._eval(i, tr, s)
        if not res.ok:
            return PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=shots, selected=len(shots) - 1,
                               retained=len(shots) > 1)
        text = format_result(res)
        note = {"action": tr.action, "conditions": tr.group.describe(), "result": text,
                "values": res.summary(), "time": _dt.datetime.now().isoformat(timespec="seconds")}
        self.bus.log(f"🎯 第 {i + 1} 點 {self._fmt_sp(ctx.setpoints)} 條件成立 → {tr.describe()}｜{text}", "warning")
        self.bus.publish("run.trigger", run_id=self.run_id, index=i, setpoints=dict(ctx.setpoints),
                         action=tr.action, text=text, sound=tr.sound, result=res.summary(),
                         retain=tr.retain, auto_end=tr.auto_end and tr.action == "manual",
                         sound_style=tr.sound_style, sound_repeat=tr.sound_repeat)
        if tr.action == "manual" and tr.auto_end:
            rec, end = self._acquire_auto_end(i, ctx, tr, shots)
            if rec is not None and tr.then == "manual":
                self._enter_manual()
            elif rec is not None and not self.manual:
                self._start_cooldown("自動結束後回到自動掃描")
        elif tr.action == "manual":
            self._enter_manual()
            rec = self._acquire_manual(i, ctx, seed=shots, retain_default=tr.retain)
            end = "手動"
        else:
            self._after = tr.action
            rec, end = PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=shots,
                                   selected=len(shots) - 1, retained=len(shots) > 1), tr.action
        if rec is not None:
            rec.notes["trigger"] = {**note, "end": end, "shots": len(rec.shots)}
        return rec

    # ---- 1.0.38 觸發冷卻 ------------------------------------------------------------------
    def _start_cooldown(self, why: str) -> None:
        tr = self.trigger
        if tr is None or not tr.active or not tr.cooldown:
            return
        self._cool = {"until": tr.cooldown_until, "left": tr.cooldown_points}
        self.bus.log(f"🎯 {why}：{tr.cooldown_text()}")
        self._publish_cooldown()

    def _publish_cooldown(self) -> None:
        c = self._cool
        self.bus.publish("trigger.cooldown", run_id=self.run_id, active=c is not None,
                         until=(c or {}).get("until"), left=(c or {}).get("left"))

    def _end_cooldown(self, why: Optional[str]) -> None:
        self._cool = None
        if why:
            self.bus.log(f"🎯 {why}，條件觸發恢復")
        self._publish_cooldown()

    def _cooling(self, i: int, ctx: RunContext, tr: TriggerSpec,
                 shots: List[Dict[str, Any]]) -> PointRecord:
        """冷卻中：照樣計算條件（量測監控看得到數值），但不觸發。
        count：每一點減 1，減到 0 恢復；leave：遇到條件不成立的點就恢復（下一點起照常觸發）。"""
        res = self._eval(i, tr, shots[-1])
        c = self._cool
        if c["until"] == "count":
            c["left"] -= 1
            done = c["left"] <= 0
            why = f"冷卻 {tr.cooldown_points} 點結束"
        else:
            done = not res.ok and not res.missing
            why = f"第 {i + 1} 點條件不成立"
        rec = PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=shots, selected=len(shots) - 1,
                          retained=len(shots) > 1)
        rec.notes["trigger_cooldown"] = {"until": c["until"], "left": c.get("left"), "condition_ok": bool(res.ok)}
        if res.ok:
            self.bus.log(f"🎯 第 {i + 1} 點 {self._fmt_sp(ctx.setpoints)} 條件成立，冷卻中不觸發")
        if done:
            self._end_cooldown(why)
        else:
            self._publish_cooldown()
        return rec

    def _eval(self, i: int, tr: TriggerSpec, shot: Dict[str, Any]) -> GroupResult:
        try:
            res = tr.group.evaluate(shot, self._xmap)
        except Exception as e:  # noqa: BLE001  —— 條件算不出來不影響量測
            self.bus.log(f"⚠️ 條件觸發計算失敗：{e}", "warning")
            return GroupResult(False, [])
        self.bus.publish("trigger.eval", run_id=self.run_id, index=i, ok=res.ok, text=format_result(res))
        return res

    def _enter_manual(self) -> None:
        self.manual = True
        self.bus.publish("run.manual", run_id=self.run_id, enabled=True, trigger=True)

    def _acquire_auto_end(self, i: int, ctx: RunContext, tr: TriggerSpec,
                          shots: List[Dict[str, Any]]) -> Tuple[Optional[PointRecord], str]:
        """手動步進＋自動結束（原「單點多掃」）：量滿 N 筆，或連續 M 筆「離開目標」；上限 max_shots / max_seconds；
        按「記錄並下一點」提早結束。保留此點所有暫存 → 全部存；沒勾 → 只存最後一筆。"""
        shots = list(shots)
        t0 = time.monotonic()
        run = 0
        self.bus.log(f"🔂 第 {i + 1} 點手動步進：{tr.end_text()}（最多 {tr.max_shots} 筆）")
        self.bus.publish("trigger.end", run_id=self.run_id, index=i, count=len(shots), until=tr.end_until,
                         target=tr.end_count if tr.end_until == "count" else tr.leave_confirm, done=False)
        end = ""
        while not end:
            while True:                      # 指令：暫停 / 停止 / 退回照常；「記錄並下一點」= 提早結束
                try:
                    cmd, arg = self._cmds.get_nowait()
                except queue.Empty:
                    break
                if cmd == Cmd.ACCEPT:
                    end = "手動結束"
                elif not self._handle_global(cmd, arg):
                    log.debug("自動結束中忽略指令 %s", cmd)
            if self._stop.is_set() or self._rollback:
                return None, ""
            if end:
                break
            if self.state == State.PAUSED:
                self._wait_while_paused()
                continue
            if tr.end_until == "count" and len(shots) >= tr.end_count:
                end = f"量滿 {tr.end_count} 筆"
                break
            if len(shots) >= tr.max_shots:
                end = f"達上限 {tr.max_shots} 筆"
                break
            if tr.max_seconds and time.monotonic() - t0 >= tr.max_seconds:
                end = f"達上限 {tr.max_seconds:g} 秒"
                break
            s = self._shot(i, ctx)
            if s is None:
                return None, ""
            shots.append(s)
            self.bus.publish("manual.shots", run_id=self.run_id, index=i, count=len(shots))
            if tr.end_until == "leave":
                try:
                    r = tr.left(s, self._xmap)
                except Exception as e:  # noqa: BLE001
                    self.bus.log(f"⚠️ 離開條件計算失敗：{e}", "warning")
                    r = GroupResult(False, [])
                run = run + 1 if r.ok else 0
                self.bus.publish("trigger.end", run_id=self.run_id, index=i, count=len(shots),
                                 until="leave", target=tr.leave_confirm, run=run, text=format_result(r), done=False)
                if run >= tr.leave_confirm:
                    end = f"離開目標（連續 {run} 筆）"
            elif self.options.loop_interval:
                time.sleep(self.options.loop_interval)
        kept = shots if tr.retain else shots[-1:]
        self.bus.log(f"🔂 自動結束：{end}，" + (f"保留 {len(kept)} 筆" if tr.retain else f"共量 {len(shots)} 筆，存最後一筆"))
        self.bus.publish("trigger.end", run_id=self.run_id, index=i, count=len(shots), done=True, end=end,
                         then=tr.then)
        return PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=kept, selected=len(kept) - 1,
                           retained=tr.retain and len(kept) > 1), end

    def _acquire_manual(self, i: int, ctx: RunContext, seed: Sequence[Dict[str, Any]] = (),
                        retain_default: bool = False) -> Optional[PointRecord]:
        shots: List[Dict[str, Any]] = list(seed)     # 1.0.36：條件觸發的那幾筆也留在暫存裡
        looping = bool(self.options.manual_loop)
        self.bus.publish("manual.waiting", run_id=self.run_id, index=i, setpoints=dict(ctx.setpoints), loop=looping)
        self.bus.log(f"🖐️ [手動模式] 第 {i + 1} 點" + ("循環量測中，按「記錄並下一點」繼續…" if looping else "等待指令…"))
        if shots:
            self.bus.publish("manual.shots", run_id=self.run_id, index=i, count=len(shots))

        def take() -> bool:
            s = self._shot(i, ctx)
            if s is None:
                return False
            shots.append(s)
            if len(shots) > self.options.max_shots:
                shots.pop(0)
            self.bus.publish("manual.shots", run_id=self.run_id, index=i, count=len(shots))
            return True

        while True:
            if self._stop.is_set() or self._rollback:
                return None
            fast = looping and self.state == State.RUNNING
            try:
                cmd, arg = self._cmds.get_nowait() if fast else self._cmds.get(timeout=0.05)
            except queue.Empty:
                cmd, arg = None, None

            if cmd is None:
                if fast:
                    if not take():
                        return None
                    time.sleep(self.options.loop_interval)
                continue

            if cmd in _MANUAL_CMDS:
                if cmd == Cmd.LOOP_START:
                    if not looping:
                        self.bus.log("🔁 開始循環量測")
                    looping = True
                    self.bus.publish("manual.loop", run_id=self.run_id, index=i, loop=True)
                elif cmd == Cmd.LOOP_STOP:
                    if looping:
                        self.bus.log("⏹ 循環量測已停止")
                    looping = False
                    self.bus.publish("manual.loop", run_id=self.run_id, index=i, loop=False)
                elif cmd == Cmd.MEASURE_ONCE and self.state == State.RUNNING:
                    if not take():
                        return None
                elif cmd == Cmd.ACCEPT:
                    if not shots:
                        self.bus.log("⚠️ 尚未量測任何數據，請先量測再確認", "warning")
                        continue
                    retain = retain_default if arg is None else bool(arg)
                    kept = list(shots) if retain else [shots[-1]]
                    if retain:
                        self.bus.log(f"📌 已保留 {len(kept)} 筆備選數據，進入下一點")
                    return PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=kept,
                                       selected=len(kept) - 1, retained=retain)
                continue

            self._handle_global(cmd, arg)        # 暫停時不量（fast 只在 RUNNING），繼續後照原本的循環狀態
            if not self.manual:   # 中途切回自動：用最後一筆，沒有就量一次
                if not shots and not take():
                    return None
                return PointRecord(index=i, setpoints=dict(ctx.setpoints), shots=[shots[-1]], selected=0)

    def _commit(self, rec: PointRecord) -> None:
        assert self.dataset is not None
        self.dataset.add(rec)
        for w in self.writers:
            w.write_point(self.dataset, rec)
        self.bus.publish("point.committed", run_id=self.run_id, record=rec, n=len(self.dataset))

    def _run_hooks(self, ctx: RunContext, rec: PointRecord) -> Optional[str]:
        worst: Optional[str] = None
        for h in self.hooks:
            if not h.enabled:
                continue
            try:
                res = h.after_point(ctx, rec)
            except Exception:  # noqa: BLE001
                log.exception("hook %s 失敗", h.name)
                continue
            if res is None:
                continue
            self.bus.log(f"⚠️ [{h.name}] {res.reason}", "warning")
            self.bus.publish("run.hook", run_id=self.run_id, hook=h.name, action=res.action, reason=res.reason)
            if res.action == "stop" or worst is None:
                worst = res.action
        return worst

    # ======================================================================
    # 設定儀器
    # ======================================================================
    def _source_of(self, target: str) -> Optional[Source]:
        if not target:
            return None
        obj = self.station.get(target)
        if isinstance(obj, Parameter):
            return obj.owner if (obj.name == "level" and isinstance(obj.owner, Source)) else None
        if isinstance(obj, Source):
            return obj
        return Station._sole_source(obj)

    def _apply(self, i: int, approach: bool = False) -> float:
        sp = self.plan.setpoints(i)
        settle = 0.0
        for axis in self.plan.axes:
            v = sp[axis.name]
            if self._last_applied.get(axis.name) == v:
                continue
            if not axis.target:                  # 1.0.31：「重複 N 次」——不設定儀器；第 2 次起照樣等 settle
                if axis.name in self._last_applied:
                    settle = max(settle, axis.settle)
                self._last_applied[axis.name] = v
                continue
            src = self._source_of(axis.target)
            if approach and src is not None:
                rate = self.options.approach_rate or src.ramp_policy.rate
                if rate is None:
                    self.bus.log(f"⚠️ {axis.target} 沒有設定斜坡速率，將直接跳到起點", "warning")
                else:
                    try:
                        cur = float(src.parameters["level"].get())  # type: ignore[attr-defined]
                        eta = abs(v - cur) / rate if rate else 0.0
                        tail = f"（目前 {cur:g} {src.unit}，約 {eta / 60:.1f} 分鐘）" if eta >= 1 else ""
                    except Exception:  # noqa: BLE001
                        tail = ""
                    self.bus.log(f"以 {rate:g} {src.unit}/s 斜坡移動 {axis.target} → {v:g} {src.unit}{tail}")
                src.ramp_to(v, rate=rate, stop_event=self._stop,
                            on_step=lambda x, t=axis.target, to=v, r=rate: self.bus.publish(
                                "run.ramp", run_id=self.run_id, target=t, value=x, to=to, rate=r))
            else:
                self.station.parameter(axis.target).set(v)
            self._moved = True
            self._last_applied[axis.name] = v
            settle = max(settle, axis.settle)
        return settle

    def _park(self) -> None:
        park = self.options.park
        if not self._moved or park in (None, "none", "stay"):
            return
        for axis in self.plan.axes:
            src = self._source_of(axis.target)
            if src is None:
                continue
            if park == "start":
                target = float(axis.values[0])
            elif isinstance(park, dict):
                if axis.target not in park and axis.name not in park:
                    continue
                p = park.get(axis.name, park.get(axis.target))
                if p in (None, "none", "stay"):
                    continue
                target = float(axis.values[0]) if p == "start" else parse_quantity(p)
            else:
                target = float(park)
            rate = self.options.park_rate or src.ramp_policy.rate
            try:
                self.bus.log(f"收尾：{axis.target} 斜坡回到 {target:g} {src.unit}")
                src.ramp_to(target, rate=rate)  # 不可被 stop 中斷
            except Exception as e:  # noqa: BLE001
                self.bus.log(f"❌ 收尾停靠失敗 {axis.target}：{e}", "error")

    # ======================================================================
    def _set_state(self, s: State) -> None:
        prev, self.state = self.state, s
        if prev != s:
            self.bus.publish("run.state", run_id=self.run_id, state=s.value, previous=prev.value)

    def _progress(self, i: int, n: int, t0: float) -> None:
        elapsed = time.monotonic() - t0
        eta = (elapsed / i) * (n - i) if i > 0 else None
        sp = self.plan.setpoints(min(i, n - 1))
        disp = {a.name: f"{sp[a.name] * a.display_scale:.6g} {a.display_unit}" for a in self.plan.axes}
        self.bus.publish("run.progress", run_id=self.run_id, index=i, total=n,
                         elapsed=elapsed, eta=eta, setpoints=sp, display=disp)

    def _fmt_sp(self, sp: Dict[str, float]) -> str:
        parts = []
        for a in self.plan.axes:
            parts.append(f"{a.name}={sp[a.name] * a.display_scale:.6g} {a.display_unit}")
        return "(" + ", ".join(parts) + ")"
