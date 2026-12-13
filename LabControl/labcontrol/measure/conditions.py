"""1.0.36：條件觸發——自動掃描中，某一點量到的數據符合條件 → 進入手動步進 / 暫停 / 停止。

方案或實驗的 run: 區塊（也可以放 settings.yaml run_defaults.triggers 當預設）：

    triggers:
      enabled: true
      combine: all            # all = 全部成立 | any = 任一成立
      same_point: false       # true = 必須在同一個頻率點同時成立（只看向量通道）
      confirm: 1              # 連續幾筆都成立才觸發（第 2 筆起在同一點再量，全部保留）
      action: manual          # manual 進入手動步進 | pause | stop
      sound: true             # 觸發時前端播提示音
      sound_style: chime      # chime 叮咚 | beep 嗶 | system 系統提示音 | double_beep … electronic_alarm（音檔，見 SOUNDS）
      sound_repeat: 3
      retain: true            # 手動步進：保留此點所有暫存（觸發時幫你勾上「保留此點所有暫存」）
      conditions:
        - {channel: S21, quantity: db,    where: any, op: ">", value: -20 dB}
        - {channel: S21, quantity: polar, where: any, op: "<", value: 1 µ, center: [0, 0]}
      auto_end:               # 手動步進自動結束（= 以前說的「單點多掃」）；不寫 / false = 等你按「記錄並下一點」
        until: count          # count = 量滿 count 筆 | leave = 符合「離開條件」連續 leave_confirm 筆
        count: 20
        leave:                # 寫法同上（combine / same_point / conditions）；沒寫 → 觸發條件不再成立
          conditions: [{channel: S21, quantity: polar, where: any, op: ">", value: 5 µ}]
        leave_confirm: 3
        then: auto            # 結束後：auto 回到自動掃描 | manual 保持手動（跟平常手動步進一樣）
        max_shots: 400        # 上限保護（兩種結束方式都適用）
        max_seconds: 600 s
      cooldown:               # 1.0.38：切回自動掃描後先不觸發（a b c d 連續成立，在 b 切回自動時 c 不會馬上又停）
        enabled: true
        until: count          # count = 接下來 points 點不觸發 | leave = 直到遇到條件不成立的點才重新啟用
        points: 5

量（quantity）與即時數據視窗相同：db、lin、phase、uphase、re、im、delay；
polar = 到 center (Re, Im) 的距離 |z − c|（圓形範圍）。
where：any（任一點）| all（每一點）| at（at: 頻率）| range（range: [起, 訖]）| min | max | mean。
op：> < >= <=、between / outside（value: [下, 上]）、near（value ± tol）。

本模組只做計算，不碰儀器、不碰介面。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..core.errors import ConfigError

QUANTITIES: Dict[str, Tuple[str, str]] = {   # key → (顯示名稱, 單位)
    "db": ("Magnitude", "dB"),
    "lin": ("Lin Mag", ""),
    "phase": ("Phase", "°"),
    "uphase": ("Unwrap Phase", "°"),
    "re": ("Real", ""),
    "im": ("Imag", ""),
    "polar": ("Polar 距離", ""),
    "delay": ("Delay", "ns"),
}
WHERES = {"any": "任一點", "all": "每一點", "at": "指定頻率", "range": "頻率範圍內",
          "min": "最小值", "max": "最大值", "mean": "平均"}
OPS = {">": ">", "<": "<", ">=": "≥", "<=": "≤", "between": "在範圍內", "outside": "在範圍外", "near": "≈"}
ACTIONS = {"manual": "進入手動步進", "pause": "暫停", "stop": "停止"}
SOUNDS = {"chime": "叮咚", "beep": "嗶", "system": "系統提示音",
          # 1.0.41：音檔（labcontrol/apps/qt/sounds/）
          "double_beep": "雙嗶聲", "tech_sweep": "科技掃頻", "triple_urgent": "三連急促嗶",
          "rising_alert": "上升警示音", "two_tone": "雙音警示", "electronic_alarm": "電子警報（1.8 秒）"}

_PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9}
_NUM = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(\S*)\s*$")
#: 這些單位不換算（數值已經是該量的單位）
_PLAIN = {"", "dB", "deg", "°", "ns"}


def parse_value(v: Any) -> float:
    """'-20 dB' → -20；'1 µ' / '1u' → 1e-6；'5.12 GHz' → 5.12e9；'45°' → 45；數字原樣。"""
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    if v is None:
        raise ConfigError("條件缺少數值")
    m = _NUM.match(str(v))
    if not m:
        raise ConfigError(f"條件數值無法解析：'{v}'")
    num, unit = float(m.group(1)), m.group(2)
    if unit in _PLAIN:
        return num
    if unit in _PREFIX:                                  # 單獨的倍率字首：1 µ、3 m
        return num * _PREFIX[unit]
    for base in ("Hz", "s", "V", "A", "dBm"):
        if unit.endswith(base):
            pre = unit[: -len(base)]
            if pre == "":
                return num
            if pre in _PREFIX:
                return num * _PREFIX[pre]
    raise ConfigError(f"條件數值的單位看不懂：'{v}'")


def _pair(v: Any, what: str) -> Tuple[float, float]:
    if isinstance(v, str):
        v = [s for s in re.split(r"[,;~]", v) if s.strip()]
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise ConfigError(f"{what} 需要兩個值，例如 [下限, 上限]")
    return parse_value(v[0]), parse_value(v[1])


# ==========================================================================================
@dataclass
class Condition:
    channel: str
    quantity: str = "db"
    where: str = "any"
    op: str = ">"
    value: Any = 0.0
    tol: Any = 0.0
    at: Any = None
    range: Any = None
    center: Any = (0.0, 0.0)

    def __post_init__(self) -> None:
        if not self.channel:
            raise ConfigError("條件缺少通道（channel）")
        if self.quantity not in QUANTITIES:
            raise ConfigError(f"條件的量不認得：{self.quantity}（可用：{', '.join(QUANTITIES)}）")
        if self.where not in WHERES:
            raise ConfigError(f"條件的位置不認得：{self.where}（可用：{', '.join(WHERES)}）")
        if self.op not in OPS:
            raise ConfigError(f"條件的比較不認得：{self.op}（可用：{', '.join(OPS)}）")
        if self.op in ("between", "outside"):
            self._lim = _pair(self.value, f"「{OPS[self.op]}」")
        else:
            self._lim = (parse_value(self.value), parse_value(self.tol or 0))
        self._at = parse_value(self.at) if self.where == "at" else None
        if self.where == "at" and self.at is None:
            raise ConfigError("「指定頻率」需要 at")
        self._range = _pair(self.range, "頻率範圍") if self.where == "range" else None
        c = self.center if self.center is not None else (0.0, 0.0)
        if isinstance(c, complex):
            c = (c.real, c.imag)
        cr, ci = _pair(c, "Polar 中心")
        self._center = complex(cr, ci)

    @classmethod
    def from_config(cls, d: Dict[str, Any]) -> "Condition":
        known = {"channel", "quantity", "where", "op", "value", "tol", "at", "range", "center"}
        extra = set(d) - known
        if extra:
            raise ConfigError(f"條件有不認得的欄位：{', '.join(sorted(extra))}")
        return cls(**d)

    def to_config(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"channel": self.channel, "quantity": self.quantity, "where": self.where,
                             "op": self.op, "value": self.value}
        if self.op == "near":
            d["tol"] = self.tol
        if self.where == "at":
            d["at"] = self.at
        if self.where == "range":
            d["range"] = self.range
        if self.quantity == "polar":
            d["center"] = [self._center.real, self._center.imag]
        return d

    # ---- 計算 ---------------------------------------------------------------------------
    def values(self, x: Optional[np.ndarray], z: Any) -> Tuple[np.ndarray, np.ndarray]:
        """(x, y)：這個量沿整條曲線的值；純量通道 → 長度 1。"""
        z = np.atleast_1d(np.asarray(z))
        if not np.iscomplexobj(z):
            z = z.astype(complex)
        x = np.arange(z.size, dtype=float) if x is None or np.size(x) != z.size else np.asarray(x, float)
        q = self.quantity
        if q == "db":
            y = 20 * np.log10(np.maximum(np.abs(z), 1e-15))
        elif q == "lin":
            y = np.abs(z)
        elif q == "re":
            y = z.real
        elif q == "im":
            y = z.imag
        elif q == "phase":
            y = np.degrees(np.angle(z))
        elif q == "uphase":
            y = np.degrees(np.unwrap(np.angle(z)))
        elif q == "polar":
            y = np.abs(z - self._center)
        else:  # delay
            if z.size < 2:
                y = np.full(z.shape, np.nan)
            else:
                with np.errstate(divide="ignore", invalid="ignore"):
                    y = -np.gradient(np.unwrap(np.angle(z)), x) / (2 * np.pi) * 1e9
        return x, np.asarray(y, float)

    def _test(self, y: np.ndarray) -> np.ndarray:
        a, b = self._lim
        with np.errstate(invalid="ignore"):
            if self.op == ">":
                m = y > a
            elif self.op == "<":
                m = y < a
            elif self.op == ">=":
                m = y >= a
            elif self.op == "<=":
                m = y <= a
            elif self.op == "between":
                m = (y >= min(a, b)) & (y <= max(a, b))
            elif self.op == "outside":
                m = (y < min(a, b)) | (y > max(a, b))
            else:  # near
                m = np.abs(y - a) <= abs(b)
        return np.asarray(m & np.isfinite(y), bool)

    def _score(self, y: np.ndarray) -> np.ndarray:
        """越大越「接近成立」——用來挑代表點（沒成立時顯示最接近的那一點）。"""
        a, b = self._lim
        if self.op in (">", ">="):
            s = y - a
        elif self.op in ("<", "<="):
            s = a - y
        elif self.op == "between":
            s = np.minimum(y - min(a, b), max(a, b) - y)
        elif self.op == "outside":
            s = np.maximum(min(a, b) - y, y - max(a, b))
        else:
            s = abs(b) - np.abs(y - a)
        return np.where(np.isfinite(s), s, -np.inf)

    def evaluate(self, x: Optional[np.ndarray], z: Any) -> "CondResult":
        xs, y = self.values(x, z)
        vector = y.size > 1
        w = self.where
        if w in ("min", "max", "mean") or (w == "at" and vector):
            if w == "at":
                k = int(np.nanargmin(np.abs(xs - self._at)))
                v, xv = float(y[k]), float(xs[k])
            elif w == "mean":
                v, xv = float(np.nanmean(y)), None
            else:
                k = int(np.nanargmin(y) if w == "min" else np.nanargmax(y))
                v, xv = float(y[k]), float(xs[k])
            ok = bool(self._test(np.array([v]))[0])
            mask = np.full(y.shape, ok)          # 純量結論：同一點比對時每一點都算成立 / 不成立
            return CondResult(self, ok, v, xv, mask, xs)
        sel = np.ones(y.shape, bool)
        if w == "range" and vector:
            lo, hi = sorted(self._range)          # type: ignore[arg-type]
            sel = (xs >= lo) & (xs <= hi)
        m = self._test(y) & sel
        if w == "all":
            ok = bool(sel.any() and m[sel].all())
        else:                                      # any / range / at（純量）
            ok = bool(m.any())
        score = np.where(sel, self._score(y), -np.inf)
        if w == "all" and sel.any():
            score = np.where(sel, -self._score(y), -np.inf)   # 每一點：顯示最差的那一點
        k = int(np.argmax(score)) if np.isfinite(score).any() else 0
        return CondResult(self, ok, float(y[k]) if y.size else float("nan"),
                          float(xs[k]) if vector else None, m, xs)

    def describe(self) -> str:
        qn, qu = QUANTITIES[self.quantity]
        where = WHERES[self.where]
        if self.where == "at":
            where = f"@ {self.at}"
        elif self.where == "range":
            where = f"{self.range[0]}–{self.range[1]}" if isinstance(self.range, (list, tuple)) else str(self.range)
        if self.quantity == "polar":
            qn = f"|z − ({self._center.real:g}{self._center.imag:+g}j)|"
        if self.op in ("between", "outside"):
            cmp_ = f"{OPS[self.op]} [{self._lim[0]:g}, {self._lim[1]:g}]"
        elif self.op == "near":
            cmp_ = f"≈ {self.value} ± {self.tol}"
        else:
            cmp_ = f"{OPS[self.op]} {self.value}"
        return f"{self.channel} {qn} {where} {cmp_}"


@dataclass
class CondResult:
    cond: Condition
    ok: bool
    value: float
    x: Optional[float]
    mask: np.ndarray = field(repr=False)
    xs: np.ndarray = field(repr=False)

    def summary(self) -> Dict[str, Any]:
        return {"cond": self.cond.describe(), "ok": self.ok, "value": self.value, "x": self.x,
                "quantity": self.cond.quantity, "channel": self.cond.channel}


# ==========================================================================================
@dataclass
class ConditionGroup:
    conditions: List[Condition]
    combine: str = "all"
    same_point: bool = False

    def __post_init__(self) -> None:
        if self.combine not in ("all", "any"):
            raise ConfigError(f"combine 只能是 all 或 any（目前：{self.combine}）")

    @classmethod
    def from_config(cls, d: Dict[str, Any]) -> "ConditionGroup":
        conds = [c if isinstance(c, Condition) else Condition.from_config(dict(c))
                 for c in (d.get("conditions") or [])]
        return cls(conds, str(d.get("combine", "all")), bool(d.get("same_point", False)))

    def to_config(self) -> Dict[str, Any]:
        return {"combine": self.combine, "same_point": self.same_point,
                "conditions": [c.to_config() for c in self.conditions]}

    def evaluate(self, shot: Dict[str, Any], xmap: Optional[Dict[str, Any]] = None) -> "GroupResult":
        xmap = xmap or {}
        parts: List[CondResult] = []
        missing: List[str] = []
        for c in self.conditions:
            if c.channel not in shot or shot[c.channel] is None:
                missing.append(c.channel)
                continue
            parts.append(c.evaluate(xmap.get(c.channel), shot[c.channel]))
        if not self.conditions:
            return GroupResult(False, parts, None, missing)
        if missing:      # 缺通道：全部成立 → 不成立；任一成立 → 只看有的
            if self.combine == "all":
                return GroupResult(False, parts, None, missing)
        oks = [p.ok for p in parts]
        if not self.same_point or len(parts) < 2:
            ok = all(oks) if self.combine == "all" else any(oks)
            return GroupResult(bool(ok) and bool(parts), parts, None, missing)
        # 同一頻率點：每個條件的逐點結果合起來（長度要一樣）；純量結論的條件會廣播
        n = max(p.mask.size for p in parts)
        masks = []
        for p in parts:
            if p.mask.size == n:
                masks.append(p.mask)
            elif p.mask.size == 1:
                masks.append(np.full(n, bool(p.mask[0])))
            else:
                raise ConfigError("「同一頻率點」需要條件用同樣點數的曲線")
        joint = np.logical_and.reduce(masks) if self.combine == "all" else np.logical_or.reduce(masks)
        xs = next((p.xs for p in parts if p.xs.size == n), None)
        x = float(xs[int(np.argmax(joint))]) if joint.any() and xs is not None and n > 1 else None
        return GroupResult(bool(joint.any()), parts, x, missing)

    def describe(self) -> str:
        j = " 而且 " if self.combine == "all" else " 或者 "
        s = j.join(c.describe() for c in self.conditions)
        return s + ("（同一頻率點）" if self.same_point and len(self.conditions) > 1 else "")


@dataclass
class GroupResult:
    ok: bool
    parts: List[CondResult]
    x: Optional[float] = None          # 同一頻率點時：成立的第一個頻率
    missing: List[str] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        return {"ok": self.ok, "x": self.x, "parts": [p.summary() for p in self.parts], "missing": self.missing}


# ==========================================================================================
@dataclass
class TriggerSpec:
    group: ConditionGroup
    enabled: bool = True
    action: str = "manual"
    confirm: int = 1
    sound: bool = True
    sound_style: str = "chime"
    sound_repeat: int = 3
    retain: bool = True                 # 手動步進：保留此點所有暫存
    auto_end: bool = False              # 手動步進自動結束（不用按「記錄並下一點」）
    end_until: str = "count"            # count | leave
    end_count: int = 20
    leave: Optional[ConditionGroup] = None
    leave_confirm: int = 1
    then: str = "auto"                  # 自動結束後：auto 回到自動掃描 | manual 保持手動
    max_shots: int = 400
    max_seconds: float = 600.0
    #: 1.0.38 觸發冷卻：手動步進切回自動掃描（自己按，或自動結束後回到自動）後先不觸發
    cooldown: bool = False
    cooldown_until: str = "count"       # count = 接下來 cooldown_points 點 | leave = 直到條件不成立的點
    cooldown_points: int = 5

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise ConfigError(f"觸發動作不認得：{self.action}（可用：{', '.join(ACTIONS)}）")
        if self.end_until not in ("count", "leave"):
            raise ConfigError("自動結束方式只能是 count 或 leave")
        if self.then not in ("auto", "manual"):
            raise ConfigError("自動結束後只能是 auto（回到自動掃描）或 manual（保持手動）")
        if self.sound_style not in SOUNDS and not str(self.sound_style).startswith("user:"):   # user: = 匯入的音檔
            raise ConfigError(f"提示音不認得：{self.sound_style}（可用：{', '.join(SOUNDS)}）")
        self.sound_repeat = min(20, max(1, int(self.sound_repeat)))
        self.confirm = max(1, int(self.confirm))
        self.end_count = max(1, int(self.end_count))
        self.leave_confirm = max(1, int(self.leave_confirm))
        self.max_shots = max(1, int(self.max_shots))
        self.max_seconds = max(0.0, float(self.max_seconds))
        if self.cooldown_until not in ("count", "leave"):
            raise ConfigError("冷卻方式只能是 count（固定點數）或 leave（直到條件不成立）")
        self.cooldown_points = max(1, int(self.cooldown_points))

    @property
    def active(self) -> bool:
        return self.enabled and bool(self.group.conditions)

    @classmethod
    def from_config(cls, d: Any) -> Optional["TriggerSpec"]:
        if d is None or d is False or d == {}:
            return None
        if isinstance(d, TriggerSpec):
            return d
        d = dict(d)
        end = d.get("auto_end")
        auto_end = bool(end) and (not isinstance(end, dict) or end.get("enabled", True) is not False)
        end = dict(end) if isinstance(end, dict) else {}
        leave = end.get("leave")
        cool = d.get("cooldown")
        cool_on = bool(cool) and (not isinstance(cool, dict) or cool.get("enabled", True) is not False)
        cool = dict(cool) if isinstance(cool, dict) else {}
        from ..core.units import parse_quantity

        return cls(
            group=ConditionGroup.from_config(d),
            enabled=bool(d.get("enabled", True)),
            action=str(d.get("action", "manual")),
            confirm=int(d.get("confirm", 1) or 1),
            sound=bool(d.get("sound", True)),
            sound_style=str(d.get("sound_style", "chime")),
            sound_repeat=int(d.get("sound_repeat", 3) or 3),
            retain=bool(d.get("retain", True)),
            auto_end=auto_end,
            end_until=str(end.get("until", "count")),
            end_count=int(end.get("count", 20) or 20),
            leave=ConditionGroup.from_config(leave) if leave else None,
            leave_confirm=int(end.get("leave_confirm", 1) or 1),
            then=str(end.get("then", "auto")),
            max_shots=int(end.get("max_shots", 400) or 400),
            max_seconds=parse_quantity(end.get("max_seconds", 600), "s"),
            cooldown=cool_on,
            cooldown_until=str(cool.get("until", "count")),
            cooldown_points=int(cool.get("points", 5) or 5),
        )

    def to_config(self) -> Dict[str, Any]:
        d = {"enabled": self.enabled, "action": self.action, "confirm": self.confirm, "sound": self.sound,
             "sound_style": self.sound_style, "sound_repeat": self.sound_repeat,
             "retain": self.retain, **self.group.to_config()}
        end: Dict[str, Any] = {"enabled": self.auto_end, "until": self.end_until, "count": self.end_count,
                               "leave_confirm": self.leave_confirm, "then": self.then,
                               "max_shots": self.max_shots, "max_seconds": self.max_seconds}
        if self.leave is not None:
            end["leave"] = self.leave.to_config()
        d["auto_end"] = end          # 關著也存，下次打開設定視窗還在
        d["cooldown"] = {"enabled": self.cooldown, "until": self.cooldown_until, "points": self.cooldown_points}
        return d

    def cooldown_text(self) -> str:
        if self.cooldown_until == "leave":
            return "切回自動掃描後，直到條件不成立才重新觸發"
        return f"切回自動掃描後，接下來 {self.cooldown_points} 點不觸發"


    def left(self, shot: Dict[str, Any], xmap: Optional[Dict[str, Any]] = None) -> GroupResult:
        """自動結束「離開目標」：有寫離開條件就用它；沒寫 = 觸發條件不再成立。"""
        if self.leave is not None and self.leave.conditions:
            return self.leave.evaluate(shot, xmap)
        r = self.group.evaluate(shot, xmap)
        return GroupResult(not r.ok and not r.missing, r.parts, r.x, r.missing)

    def end_text(self) -> str:
        goal = f"量滿 {self.end_count} 筆" if self.end_until == "count" else f"離開目標連續 {self.leave_confirm} 筆"
        return f"{goal}自動結束，之後{'回到自動掃描' if self.then == 'auto' else '保持手動'}"

    def describe(self) -> str:
        s = f"{self.group.describe()} → {ACTIONS[self.action]}"
        if self.action == "manual":
            extra = (["保留所有暫存"] if self.retain else []) + ([self.end_text()] if self.auto_end else []) + \
                ([self.cooldown_text()] if self.cooldown else [])
            if extra:
                s += "（" + "，".join(extra) + "）"
        return s


def channel_x(channels: Sequence[Any]) -> Dict[str, Any]:
    """Dataset.channels → {通道名稱: x 軸（頻率）}。"""
    return {c.name: c.x_values for c in channels if getattr(c, "x_values", None) is not None}


def format_result(r: GroupResult) -> str:
    """監控視窗 / 記錄用的一行文字：S21 Magnitude = −18.3 dB @5.121 GHz ✓ …"""
    out = []
    for p in r.parts:
        qn, qu = QUANTITIES[p.cond.quantity]
        v = p.value
        if p.cond.quantity in ("polar", "lin", "re", "im") and np.isfinite(v):
            val = _eng(v)
        else:
            val = f"{v:.4g}{(' ' + qu) if qu else ''}"
        at = f" @{p.x / 1e9:.6g} GHz" if p.x is not None and abs(p.x) >= 1e6 else ""
        out.append(f"{p.cond.channel} {qn} = {val}{at} {'✓' if p.ok else '✗'}")
    for m in r.missing:
        out.append(f"{m}：沒有這個通道")
    return "；".join(out)


def _eng(v: float) -> str:
    a = abs(v)
    if a >= 1e-3 or a == 0:
        return f"{v:.4g}"
    for k, p, lo in ((1e-6, "µ", 1e-8), (1e-9, "n", 1e-9)):
        if a >= lo:
            return f"{v / k:.4g} {p}"
    return f"{v / 1e-12:.4g} p"
