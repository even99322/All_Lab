"""送出的脈衝波形（SHFQC+ 時域）：一段一段接起來的描述 ↔ 儀器要的取樣點。

描述是一行文字，存在量測方案與資料檔裡，之後照樣可以重現：

    square(L)                                   方波，長度 = 「脈衝長度」（所以能在流程圖掃描）
    flattop(L, rise=20)                         平頂高斯：前後各 20 ns 的高斯邊
    square(200, amp=1); square(1500, amp=0.4)   一段接一段；長度都是 ns
    square(1000); zero(200); gauss(200, sigma=40, phase=90)
    ramp(1500, amp=0, to=1)                     線性上升（t·e^{iωt}）；rise(1500, tau=150) 指數上升（虛擬吸收用）
    chirp(2000, start=-6, stop=6)               頻率從 −6 掃到 +6 MHz：一發就含整段頻率，換算出整條 S21
    expr(500, f="exp(-t/100)")                  公式：t = 這一段開始後幾 ns，T = 這一段多長
    data(1024, "…")                             匯入的取樣點（壓縮過的 I/Q）

每一段都可以加 amp（0–1，1 = 設定的功率）、phase（度）、freq（MHz，相對中心頻率的偏移）。
只解析數字、L 與上面列的函式，不會執行任意程式碼。
"""
from __future__ import annotations

import ast
import base64
import math
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from .axis_math import FUNCS
from .errors import ConfigError

FS = 2e9                 # 取樣率 2 GSa/s：1 點 = 0.5 ns
MAX_POINTS = 4096        # 波形記憶體一格 4 kSa（SHFQC+ 手冊 5.2.4）
GRAIN = 4                # 長度是 4 點的倍數，不足的補 0
DEFAULT = "square(L)"

#: 種類 → (中文名稱, {自己的參數: (中文名稱, 預設值)})
KINDS: Dict[str, Tuple[str, Dict[str, Tuple[str, Any]]]] = {
    "square": ("方波", {}),
    "flattop": ("平頂高斯", {"rise": ("上升時間 (ns)", 20.0)}),
    "gauss": ("高斯", {"sigma": ("σ (ns)", "T/6")}),
    "ramp": ("斜坡", {"to": ("結束振幅", 0.0)}),
    "rise": ("指數上升", {"tau": ("τ (ns)", 100.0)}),
    "chirp": ("掃頻脈衝", {"start": ("從 (MHz)", -10.0), "stop": ("到 (MHz)", 10.0)}),
    "zero": ("空白", {}),
    "expr": ("公式", {"f": ("公式（t、T：ns）", "exp(-t/100)")}),
    "data": ("匯入的波形", {}),
}
COMMON = {"amp": 1.0, "phase": 0.0, "freq": 0.0}

Num = Union[float, str]          # 數字，或含 L / T 的算式


@dataclass
class Segment:
    kind: str = "square"
    length: Num = "L"            # ns；可以寫 L、L/2、0.5*L
    amp: float = 1.0
    phase: float = 0.0           # 度
    freq: float = 0.0            # MHz
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return KINDS[self.kind][0]


# ---- 文字 ↔ 段 --------------------------------------------------------------------------------
def _scalar(expr: Num, **names: float) -> float:
    """數字或只含 names、四則運算的算式。"""
    if isinstance(expr, (int, float)):
        return float(expr)
    try:
        tree = ast.parse(str(expr).strip(), mode="eval").body
    except SyntaxError as e:
        raise ConfigError(f"波形：看不懂「{expr}」") from e

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in names:
            return float(names[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ev(n.operand)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Div):
                if b == 0:
                    raise ConfigError(f"波形：「{expr}」除以 0")
                return a / b
            return a + b if isinstance(n.op, ast.Add) else a - b if isinstance(n.op, ast.Sub) else a * b
        raise ConfigError(f"波形：「{expr}」只能用數字{'、' + '、'.join(names) if names else ''} 和 + - * /")
    return ev(tree)


def _value(n: ast.AST, text: str) -> Any:
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str)) and not isinstance(n.value, bool):
        return n.value
    s = ast.get_source_segment(text, n) or ""
    try:
        return _scalar(s)                                   # 只有數字的算式（-0.5、1/3）
    except ConfigError:
        return s                                            # 含 L / T 的算式：用的時候才算


def parse(text: Optional[str]) -> List[Segment]:
    """一行描述 → 各段。空白 = 預設的方波。"""
    src = (text or "").strip() or DEFAULT
    try:
        body = ast.parse(src).body
    except (SyntaxError, ValueError) as e:
        raise ConfigError(f"波形寫法有誤：{src[:60]}（每一段像 square(200, amp=0.5)，段與段之間用 ; 隔開）") from e
    out: List[Segment] = []
    for st in body:
        c = st.value if isinstance(st, ast.Expr) else None
        if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in KINDS):
            raise ConfigError(f"波形：不認得「{(ast.get_source_segment(src, st) or '')[:40]}」；可以用 {'、'.join(KINDS)}")
        kind, own = c.func.id, KINDS[c.func.id][1]
        seg = Segment(kind, extra={k: d for k, (_l, d) in own.items()})
        pos = [_value(a, src) for a in c.args]
        if pos:
            seg.length = pos[0]
        if kind == "data":
            if len(pos) != 2 or not isinstance(pos[1], str):
                raise ConfigError("波形：data 要有點數與資料，請用「匯入」產生")
            seg.extra["raw"] = pos[1]
        elif len(pos) > 1:
            raise ConfigError(f"波形：{kind}( ) 只有長度可以不寫名稱，其他要寫成 amp=…、phase=…")
        for kw in c.keywords:
            v = _value(kw.value, src)
            if kw.arg == "len":
                seg.length = v
            elif kw.arg in COMMON:
                setattr(seg, kw.arg, _scalar(v))
            elif kw.arg in own:
                seg.extra[kw.arg] = v
            else:
                raise ConfigError(f"波形：{kind} 沒有「{kw.arg}」；可以用 {'、'.join([*COMMON, *own])}")
        out.append(seg)
    if not out:
        raise ConfigError("波形是空的")
    return out


def num_text(v: Any) -> str:
    return f"{v:.10g}" if isinstance(v, (int, float)) else str(v)


def to_text(segs: List[Segment]) -> str:
    """各段 → 一行描述（跟預設值一樣的不寫）。"""
    out = []
    for s in segs:
        args = [num_text(s.length)]
        if s.kind == "data":
            args.append(f'"{s.extra.get("raw", "")}"')
        args += [f"{k}={num_text(float(getattr(s, k)))}" for k, d in COMMON.items() if float(getattr(s, k)) != d]
        for k, (_l, d) in KINDS[s.kind][1].items():
            v = s.extra.get(k, d)
            if v != d or k == "f":
                args.append(f"{k}={_quote(v)}" if k == "f" else f"{k}={num_text(v)}")
        out.append(f"{s.kind}({', '.join(args)})")
    return "; ".join(out)


def _quote(v: Any) -> str:
    return '"' + str(v).replace("\\", "").replace('"', "'") + '"'


# ---- 段 → 取樣點 ------------------------------------------------------------------------------
_EXPR_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load, ast.Call, ast.Compare, ast.Add, ast.Sub, ast.Mult,
               ast.Div, ast.Pow, ast.USub, ast.UAdd, ast.Lt, ast.LtE, ast.Gt, ast.GtE)


def _formula(text: str, t: np.ndarray, T: float) -> np.ndarray:
    names = {"t": t, "T": T, "pi": math.pi, "e": math.e, "j": 1j}
    fns = {**FUNCS, "where": np.where}
    try:
        tree = ast.parse(str(text).replace("^", "**").strip(), mode="eval")
    except SyntaxError as e:
        raise ConfigError(f"波形公式寫法有誤：{text}") from e
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and type(n.value) is int:
            n.value = float(n.value)                        # 9**9**9 用整數會算到天荒地老；浮點數立刻溢位
        ok = isinstance(n, _EXPR_NODES) or \
            (isinstance(n, ast.Constant) and isinstance(n.value, (int, float, complex)) and not isinstance(n.value, bool)) or \
            (isinstance(n, ast.Name) and (n.id in names or n.id in fns))
        if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in fns and not n.keywords):
            ok = False
        if not ok:
            raise ConfigError(f"波形公式「{text}」只能用 t、T、pi、數字、+ - * / ** 與函式 "
                              "exp、sin、cos、cosh、sqrt、abs、where…")
    try:
        with np.errstate(all="ignore"):
            y = eval(compile(tree, "<wave>", "eval"), {"__builtins__": {}}, {**fns, **names})  # noqa: S307 — 上面檢查過
        y = np.broadcast_to(np.asarray(y, dtype=complex), t.shape).copy()
    except ConfigError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"波形公式「{text}」算不出來：{e}") from e
    if not np.isfinite(y).all():
        raise ConfigError(f"波形公式「{text}」有些點不是數字（除以 0、對負數開根號…）")
    return y


def _edge(u: np.ndarray, sigma: float, reach: float) -> np.ndarray:
    """高斯邊，離平頂 u（ns）；在 reach 處剛好到 0。"""
    g, g0 = np.exp(-u ** 2 / (2 * sigma ** 2)), math.exp(-reach ** 2 / (2 * sigma ** 2))
    return (g - g0) / (1 - g0)


def _segment(s: Segment, L: float) -> np.ndarray:
    if s.kind == "data":
        y = decode(str(s.extra.get("raw", "")), int(_scalar(s.length)))
    else:
        T = _scalar(s.length, L=L)
        n = int(round(T * FS * 1e-9))
        if n < 1:
            raise ConfigError(f"波形：{s.label}的長度 {T:g} ns 太短（一點 0.5 ns）")
        if n > 1 << 20:
            raise ConfigError(f"波形：{s.label}的長度 {T:g} ns 太長")
        t = (np.arange(n) + 0.5) / FS * 1e9
        if s.kind == "square":
            y = np.ones(n, complex)
        elif s.kind == "zero":
            return np.zeros(n, complex)
        elif s.kind == "gauss":
            sig = _scalar(s.extra.get("sigma", "T/6"), L=L, T=T)
            if sig <= 0:
                raise ConfigError("波形：高斯的 σ 要大於 0")
            y = _edge(t - T / 2, sig, T / 2).astype(complex)
        elif s.kind == "flattop":
            rise = _scalar(s.extra.get("rise", 20.0), L=L, T=T)
            if not 0 <= rise <= T / 2:
                raise ConfigError(f"波形：平頂高斯的上升時間 {rise:g} ns 要在 0 到長度的一半（{T / 2:g} ns）之間")
            y = np.ones(n, complex)
            if rise > 0:
                for edge in (t < rise, t > T - rise):
                    u = np.where(t < rise, rise - t, t - (T - rise))[edge]
                    y[edge] = _edge(u, rise / 2.5, rise)
        elif s.kind == "ramp":
            y = (s.amp + (_scalar(s.extra.get("to", 0.0)) - s.amp) * t / T).astype(complex)
        elif s.kind == "rise":
            tau = _scalar(s.extra.get("tau", 100.0), L=L, T=T)
            if tau <= 0:
                raise ConfigError("波形：指數上升的 τ 要大於 0")
            y = np.exp((t - T) / tau).astype(complex)
        elif s.kind == "chirp":
            f0, f1 = (_scalar(s.extra.get(k, d), L=L, T=T) * 1e-3 for k, d in (("start", -10.0), ("stop", 10.0)))   # 每 ns 幾圈
            edge = max(min(0.05 * T, T / 2), 1e-9)                      # 頭尾各 5% 用餘弦邊，減少頻譜漣漪
            y = np.sin(np.pi / 2 * np.clip(np.minimum(t, T - t) / edge, 0, 1)) ** 2 * \
                np.exp(2j * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * T)))
        else:
            y = _formula(s.extra.get("f", "1"), t, T)
    n = y.size
    if s.kind != "ramp":
        y = y * s.amp
    ph = math.radians(s.phase) + 2 * np.pi * s.freq * 1e6 * np.arange(n) / FS
    return y * np.exp(1j * ph)


def is_plain_square(segs: List[Segment]) -> bool:
    """沒有編輯過的方波 square(L)：只有這種可以超過 4096 點（頻譜模式的 envelope 最長 32 kSa，由 driver 檢查）。"""
    return to_text(segs) == DEFAULT


def uses_length(segs: List[Segment]) -> bool:
    """有沒有用到 L（脈衝長度）；沒有的話改脈衝長度不會有作用。"""
    return any("L" in str(v) for s in segs
               for v in (s.length, *(v for k, v in s.extra.items() if k not in ("raw", "f"))))


@lru_cache(maxsize=64)
def _compiled(text: str, L: float) -> np.ndarray:
    segs = parse(text)
    y = np.concatenate([_segment(s, L) for s in segs])
    y = np.concatenate([y, np.zeros(-y.size % GRAIN, complex)])
    y.setflags(write=False)
    return y


def compile_waveform(text: Optional[str], length_s: float, max_points: int = MAX_POINTS) -> np.ndarray:
    """描述 → 2 GSa/s 的複數取樣點（|A| ≤ 1），長度是 4 點的倍數。超過點數或振幅上限 → ConfigError。"""
    text = (text or "").strip() or DEFAULT
    y = _compiled(text, float(length_s) * 1e9)
    if y.size > max_points:
        raise ConfigError(f"波形有 {y.size} 點（{y.size / FS * 1e6:.6g} µs），最多 {max_points} 點"
                          f"（{max_points / FS * 1e6:.6g} µs）")
    top = float(np.abs(y).max())
    if top > 1 + 1e-6:
        raise ConfigError(f"波形的振幅最大到 {top:.4g}，不能超過 1（1 = 設定的功率）；要更大請調高功率")
    if top == 0:
        raise ConfigError("波形全部是 0，沒有東西送出")
    return y


def describe(text: Optional[str], length_s: float, most: int = 4) -> str:
    """給人看的一行：方波 2 µs；方波 200 ns → 空白 100 ns → 高斯 200 ns。"""
    L = float(length_s) * 1e9
    parts = []
    for s in parse(text):
        ns = _scalar(s.length) / FS * 1e9 if s.kind == "data" else _scalar(s.length, L=L)
        parts.append(f"{s.label} {ns / 1e3:.4g} µs" if ns >= 1000 else f"{s.label} {ns:.4g} ns")
    if len(parts) <= most:
        return " → ".join(parts)
    return f"{' → '.join(parts[:most - 1])} → …（共 {len(parts)} 段）"


# ---- 匯入 / 匯出取樣點 --------------------------------------------------------------------------
def encode(y: np.ndarray) -> str:
    """取樣點 → 文字（I/Q 各 16 bit，比 DAC 的 14 bit 細）。"""
    y = np.asarray(y, complex).ravel()
    iq = np.empty(2 * y.size, "<i2")
    iq[0::2], iq[1::2] = (np.round(np.clip(v, -1, 1) * 32767).astype("<i2") for v in (y.real, y.imag))
    return base64.b64encode(zlib.compress(iq.tobytes(), 9)).decode("ascii")


def decode(raw: str, n: int) -> np.ndarray:
    try:
        z = zlib.decompressobj()
        buf = z.decompress(base64.b64decode(raw, validate=True), 4 * (1 << 17))       # 上限：不展開過大的資料
        iq = np.frombuffer(buf, "<i2").astype(float) / 32767
    except Exception as e:  # noqa: BLE001
        raise ConfigError("波形：匯入的資料壞了，請重新匯入") from e
    if iq.size != 2 * n or n < 1:
        raise ConfigError(f"波形：匯入的資料是 {iq.size // 2} 點，寫的是 {n} 點")
    return iq[0::2] + 1j * iq[1::2]


def data_segment(y: np.ndarray) -> Segment:
    y = np.asarray(y, complex).ravel()
    return Segment("data", float(y.size), extra={"raw": encode(y)})


def read_csv(text: str) -> np.ndarray:
    """跟 LabOne 一樣的 CSV：一行一點，寫 0.5、0.5+0.5j，或兩欄 I, Q（逗號、分號、空白、Tab）。"""
    out: List[complex] = []
    for i, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = line.split("#")[0].strip()
        if not line:
            continue
        cells = [c for c in line.replace(";", ",").replace("\t", ",").split(",") if c.strip()]
        if len(cells) == 1 and " " in cells[0].strip() and "j" not in cells[0]:
            cells = cells[0].split()
        try:
            if len(cells) == 1:
                v = complex(cells[0].replace(" ", "").replace("i", "j"))
            elif len(cells) == 2:
                v = complex(float(cells[0]), float(cells[1]))
            else:
                raise ValueError
        except ValueError as e:
            if not out and any(ch.isalpha() for ch in line):       # 標題列
                continue
            raise ConfigError(f"第 {i} 行看不懂：{line[:40]}（一行一點：0.5、0.5+0.5j，或 I, Q 兩欄）") from e
        out.append(v)
    if not out:
        raise ConfigError("檔案裡沒有波形的點")
    if len(out) > MAX_POINTS:
        raise ConfigError(f"檔案有 {len(out)} 點，最多 {MAX_POINTS} 點")
    y = np.asarray(out, complex)
    if not np.isfinite(y).all():
        raise ConfigError("檔案裡有不是數字的點")
    if np.abs(y).max() > 1 + 1e-6:
        raise ConfigError(f"振幅最大到 {np.abs(y).max():.4g}：每一點的大小要在 1 以內（1 = 設定的功率）")
    return y


def write_csv(y: np.ndarray) -> str:
    return "".join(f"{v.real:.6g}{v.imag:+.6g}j\n" for v in np.asarray(y, complex).ravel())


#: 編輯器的「範本」：(名稱, 說明, 描述)
PRESETS: Tuple[Tuple[str, str, str], ...] = (
    ("方波", "最基本：一直送「脈衝長度」這麼久", "square(L)"),
    ("平頂高斯", "前後各 20 ns 的高斯邊：頻譜比較乾淨，也不容易過衝", "flattop(L, rise=20)"),
    ("高斯", "整個脈衝是一個高斯", "gauss(L)"),
    ("快速填滿再放空", "先用大振幅把共振腔填滿，中間維持，最後反相把腔放空",
     "square(200, amp=1); square(1400, amp=0.5); square(200, amp=0.5, phase=180)"),
    ("兩個脈衝", "兩個 300 ns 的方波，中間隔 400 ns", "square(300); zero(400); square(300)"),
    ("指數上升", "振幅照 exp 上升：過耦合（零點在實軸上方）時也能完全吸收；τ 用 1 ÷ (2π·零點虛部)", "rise(1500, tau=150)"),
    ("EP 高斯", "平滑的高斯：單零點回波 2 瓣、雙零點 3 瓣；搭配「脈衝判讀」看零點", "gauss(1600, sigma=200)"),
    ("EP 線性上升", "振幅線性上升：單零點剩固定一截、雙零點歸零", "ramp(1500, amp=0, to=1)"),
    ("掃頻脈衝", "2 µs 內從 −8 掃到 +8 MHz：一發換算出整條 S21，搭配「脈衝判讀」", "chirp(2000, start=-8, stop=8)"),
)
