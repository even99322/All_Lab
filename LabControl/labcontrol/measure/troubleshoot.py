"""排錯模式（1.0.41）：量測異常偵測。平常關著（settings.yaml measure.troubleshoot: false，「設定 ▾」裡勾），
量測變慢、數據怪怪的時候再打開來用。關著的時候 Runner 完全不經過這裡，量測速度不受影響。

打開時每次量測做這些事（全部只寫訊息、不改任何儀器設定、不停止量測）：

  開始時（一次）
    * VNA 儀器回報的每次掃描時間
    * 多開了非量測 port：VNA 這個 channel 上有流程圖沒量的 trace，而且它要從別的 port 打訊號
      （Sij 由 port j 打訊號；例如只量 S31（port 1 打），畫面上卻還有 S42 → port 2 也要打一輪，每點約變兩倍）
    * 量測沒選到的 port 在接收（Sij 由 port i 接收；例如只量 S31，畫面上還有 S43 → port 4 在接收）
      只告知，程式不會幫使用者關（使用者 2026-12-13）。依 trace 判斷，讀不到 VNA 前面板 Port Settings 的開關
  每一點
    * 時間分解：設定電流、等待、VNA 掃描、VNA 讀數據、等通訊、存檔、後處理（寫進 LAB/logs/labcontrol.log）
    * 這一點特別慢：前 5 點之後，超過中位數 2 倍（而且多 0.5 秒以上）→ 提示多在哪一段
    * 數據異常：trace 有 NaN / 無限大、整條都是 0、整條完全一樣（沒有在掃描）
  結束時
    * 平均每點時間分解；存檔的 metadata["troubleshoot"] 有每點明細與所有提示

這個模組不 import Qt。
"""
from __future__ import annotations

import logging
import statistics
import time
from typing import Any, Dict, List, Optional, Set

import numpy as np

from ..core import sparams as sp
from ..core import timing

log = logging.getLogger(__name__)

KEYS = ("設定電流", "等待", "VNA 掃描（等儀器掃完）", "VNA 讀數據", "等通訊（VNA 被其他視窗使用中）",
        "量測其他", "存檔", "後處理", "合計")
WARMUP = 5               # 前幾點用來算「平常每點多久」
SLOW_FACTOR = 2.0
SLOW_MIN_EXTRA_S = 0.5
MAX_POINT_WARNINGS = 10  # 逐點提示的上限（之後只在結束時統計）


def enabled() -> bool:
    try:
        from ..settings import setting

        return bool(setting("measure.troubleshoot", False))
    except Exception:  # noqa: BLE001
        return False


def source_port(param: str) -> Optional[int]:
    """S 參數由哪個 port 打訊號（Sij → j）；不是 S 參數 → None。"""
    pp = sp.ports_of(param)
    return pp[1] if pp else None


def extra_source_ports(catalog: Dict[str, List[str]], measured: Set[str]) -> Dict[int, List[str]]:
    """{多打訊號的 port: [造成的 trace，例如 'Trc3=S42']}——channel 上流程圖沒量、而且要從別的 port 打訊號的 trace。"""
    measured = {m.upper() for m in measured}
    need = {source_port(m) for m in measured} - {None}
    out: Dict[int, List[str]] = {}
    for param, names in (catalog or {}).items():
        p = source_port(param)
        if p is None or p in need or param.upper() in measured:
            continue
        for n in names or [param]:
            out.setdefault(p, []).append(f"{n}={param.upper()}")
    return out


def unselected_receive_ports(catalog: Dict[str, List[str]], measured: Set[str]) -> Dict[int, List[str]]:
    """1.0.41：{在接收、但量測沒選到的 port: [造成的 trace]}——Sij 由 port i 接收；
    「選到的 port」= 流程圖量的 S 參數用到的所有 port（打訊號或接收）。"""
    measured = {m.upper() for m in measured}
    used: Set[int] = set()
    for m in measured:
        pp = sp.ports_of(m)
        if pp:
            used |= set(pp)
    out: Dict[int, List[str]] = {}
    for param, names in (catalog or {}).items():
        pp = sp.ports_of(param)
        if not pp or param.upper() in measured or pp[0] in used:
            continue
        for n in names or [param]:
            out.setdefault(pp[0], []).append(f"{n}={param.upper()}")
    return out


class Troubleshooter:
    """Runner 在排錯模式打開時建立一個；start → point（每點）→ finish。"""

    def __init__(self, runner) -> None:
        self.runner = runner
        self.bus = runner.bus
        self.rows: List[Dict[str, float]] = []
        self.warnings: List[str] = []
        self.point_warnings = 0
        self.data_warned: Set[str] = set()
        self.sweep_time: Dict[str, float] = {}

    # ---- 共用 ----
    def _warn(self, msg: str) -> None:
        self.warnings.append(msg)
        self.bus.log(msg, "warning")
        log.warning(msg)

    def _info(self, msg: str) -> None:
        self.bus.log(msg)
        log.info(msg)

    # ---- 開始 ----
    def start(self, refs: List[str]) -> None:
        self._info("🩺 排錯模式：這次量測會記錄每點時間、檢查 VNA 多開的 port 與數據異常（只寫訊息，不改設定）")
        st = self.runner.station
        measured: Dict[str, Set[str]] = {}
        for r in getattr(self.runner.procedure, "readouts", []) or []:
            inst = r.ref.split(".")[0]
            if r.trace:
                measured.setdefault(inst, set()).add(str(r.trace).upper())
        for name in sorted({r.split(".")[0] for r in refs}):
            inst = st.instruments.get(name)
            if inst is None or not hasattr(inst, "troubleshoot_info"):
                continue
            try:
                info = inst.troubleshoot_info()
            except Exception as e:  # noqa: BLE001
                self._info(f"🩺 {name}：讀不到掃描時間 / trace 清單（{e}）")
                continue
            t = info.get("sweep_time")
            catalog = {k.upper(): list(v) for k, v in (info.get("catalog") or {}).items()}
            for m in measured.get(name, set()):
                catalog.setdefault(m, [m])
            if t is not None:
                self.sweep_time[name] = float(t)
                self._info(f"🩺 {name}：儀器回報每次掃描 {float(t) * 1e3:.3g} ms；channel 上的 trace："
                           + ("、".join(f"{'/'.join(v)}={k}" for k, v in sorted(catalog.items())) or "（讀不到）"))
            extra = extra_source_ports(catalog, measured.get(name, set()))
            if extra:
                need = sorted({source_port(m) for m in measured.get(name, set())} - {None})
                parts = "；".join(f"port {p}（{'、'.join(v)}）" for p, v in sorted(extra.items()))
                self._warn(f"⚠️ {name} 多開了非量測 port：流程圖只需要 port {'、'.join(map(str, need)) or '—'} 打訊號，"
                           f"但這個 channel 上還有 {parts}，每一點都會多掃一輪（時間約變 {1 + len(extra) / max(len(need), 1):.3g} 倍）。"
                           f"要加快：在 VNA 的 Trace Manager 刪掉這些 trace，或在 Port Settings 把那些 port 的 Source RF 關掉"
                           f"（程式不會幫你關）")
            rx = unselected_receive_ports(catalog, measured.get(name, set()))
            if rx:
                parts = "；".join(f"port {p}（{'、'.join(v)}）" for p, v in sorted(rx.items()))
                self._warn(f"ℹ {name} 有量測沒選到的 port 在接收：{parts}。接收不會拖慢量測，"
                           f"但不需要的話請在 VNA 的 Trace Manager 刪掉這些 trace（程式不會幫你關）")

    # ---- 每一點 ----
    def point(self, i: int, tp: List[float], parts: Dict[str, float], manual: bool, rec=None) -> None:
        acq = tp[3] - tp[2]
        known = sum(v for k, v in parts.items())
        row = {"設定電流": tp[1] - tp[0], "等待": tp[2] - tp[1],
               **{k: parts.get(k, 0.0) for k in KEYS[2:5]},
               "量測其他": max(acq - known, 0.0), "存檔": tp[4] - tp[3], "後處理": tp[5] - tp[4],
               "合計": tp[5] - tp[0]}
        log.info("🩺 第 %d 點%s %s", i + 1, "（手動）" if manual else "",
                 "｜".join(f"{k} {v:.3f}" for k, v in row.items() if v >= 0.0005 or k == "合計"))
        if rec is not None:
            self._check_data(i, rec)
        if manual:
            return                                 # 手動步進含等人按按鈕的時間，不算
        self.rows.append(row)
        n = len(self.rows)
        if n <= WARMUP:
            return
        base = statistics.median(r["合計"] for r in self.rows[:WARMUP])
        tot = row["合計"]
        if tot > base * SLOW_FACTOR and tot - base > SLOW_MIN_EXTRA_S:
            self.point_warnings += 1
            if self.point_warnings <= MAX_POINT_WARNINGS:
                med = {k: statistics.median(r[k] for r in self.rows[:WARMUP]) for k in KEYS[:-1]}
                worst = max(KEYS[:-1], key=lambda k: row[k] - med[k])
                self._warn(f"⚠️ 第 {i + 1} 點花了 {tot:.2f} s（平常約 {base:.2f} s），"
                           f"多在「{worst}」（{med[worst]:.2f} → {row[worst]:.2f} s）")
            elif self.point_warnings == MAX_POINT_WARNINGS + 1:
                self._info("🩺 變慢的點太多，之後不逐點提示（結束時統計）")

    def _check_data(self, i: int, rec) -> None:
        shots = getattr(rec, "shots", None) or []
        if not shots:
            return
        for name, v in (shots[-1] or {}).items():
            a = np.asarray(v)
            if a.ndim == 0 or a.size < 2 or name in self.data_warned:
                continue
            why = None
            if not np.all(np.isfinite(a)):
                why = "有 NaN / 無限大"
            elif not np.any(a):
                why = "整條都是 0"
            elif np.all(a == a.flat[0]):
                why = "整條完全一樣（儀器可能沒有在掃描）"
            if why:
                self.data_warned.add(name)
                self._warn(f"⚠️ 第 {i + 1} 點 {name} 的數據{why}；之後同一個通道不再提示")

    # ---- 結束 ----
    def finish(self, dataset) -> None:
        n = len(self.rows)
        if n:
            avg = {k: sum(r[k] for r in self.rows) / n for k in KEYS}
            text = "、".join(f"{k} {v:.3f}" for k, v in avg.items() if k != "合計" and v >= 0.0005)
            self._info(f"🩺 平均每點 {avg['合計']:.3f} s（{n} 點）：{text}")
            for name, t in self.sweep_time.items():
                vna = avg.get("VNA 掃描（等儀器掃完）", 0.0)
                if t > 0 and vna > t * 3 and vna - t > 0.2:
                    self._warn(f"⚠️ {name} 每點實際等掃描 {vna:.2f} s，比儀器回報的 {t:.2f} s 多很多："
                               f"可能有平均次數、別的 trace / port、或觸發設定讓它多掃")
            if self.point_warnings > MAX_POINT_WARNINGS:
                self._info(f"🩺 一共有 {self.point_warnings} 點比平常慢 {SLOW_FACTOR:g} 倍以上")
        else:
            avg = {}
        if dataset is not None:
            dataset.metadata["troubleshoot"] = {
                "unit": "s", "average": {k: round(v, 4) for k, v in avg.items()}, "columns": list(KEYS),
                "points": [[round(r.get(k, 0.0), 4) for k in KEYS] for r in self.rows],
                "sweep_time": self.sweep_time, "warnings": list(self.warnings)}
        if not self.warnings:
            self._info("🩺 排錯模式：這次量測沒有發現異常")


def now() -> float:
    return time.perf_counter()


def begin_point() -> None:
    timing.reset()


def end_point() -> Dict[str, float]:
    return timing.take()
