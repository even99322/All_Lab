"""把量測方案（流程圖）編譯成 labcontrol 實驗設定，同時做檢查與估時。

    result = compile_scheme(scheme, build_catalog(station))
    result.issues          → 錯誤 / 警告（附方塊 id，UI 用來標紅）
    result.config          → 與 LAB/experiments/*.yaml 相同格式的 dict（有錯誤時為 None）
    result.experiment(st)  → labcontrol.measure.Experiment，可直接 create_runner()

對應規則：
    量測方塊所在的迴圈鏈（外 → 內）       → sweep 軸（外 → 內）
    固定值的 set 方塊                     → setup（開始前設定一次）
    量測方塊的儀器設定                     → setup[儀器]
    Data 方塊在第 d 層迴圈內               → output.split_by = 最外面 d 個軸（外圈每走一次一個檔）
    迴圈之後的「固定設定 → 量測 → Data」     → config.post[]（背景量測，主量測完成後執行，1.0.2）
    去背方塊                              → config.debg（主數據 ÷ 背景，存成 *_debg，1.0.2）
    第 2 個以後的 Data 方塊                → output.extra[]（各自的檔名、格式、分檔層數）
    set 方塊「電流異步」（交錯電磁鐵組）     → 軸步進 = step/2，setup 設定交錯網格（每台步進、原點）
    人工步驟方塊（1.0.45）                  → run.steps[]（Runner 走到那裡停下來等人）；當迴圈用時另外多一個掃描軸
    手動參數（scheme.manual）               → config.manual（跟著每個檔存）
    wait 方塊                             → 加到所在迴圈的 settle（最外層 → 開始前等待）
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from ..core import qa_range, waveform
from ..core.errors import LabControlError
from ..core.units import parse_quantity, split_unit
from ..measure.sweep import Axis
from ..settings import setting
from .catalog import Catalog, Measurer, Target
from .model import Block, Scheme


@dataclass
class Issue:
    level: str                 # error | warning | info
    message: str
    block_id: Optional[str] = None


@dataclass
class LoopInfo:
    block: Block
    target: Target
    axis_name: str
    values: np.ndarray          # SI
    display_unit: str
    display_scale: float
    settle: float

    @property
    def n(self) -> int:
        return int(len(self.values))


@dataclass
class CompileResult:
    config: Optional[Dict[str, Any]]
    issues: List[Issue] = field(default_factory=list)
    loops: List[LoopInfo] = field(default_factory=list)
    measures: List[Block] = field(default_factory=list)
    save: Optional[Block] = None
    saves: List[Block] = field(default_factory=list)
    extras: List[Dict[str, Any]] = field(default_factory=list)   # 第 2 個以後的 Data：{block, depth, split_by, file_name, formats, collision}
    post: List["CompileResult"] = field(default_factory=list)     # 1.0.2：主量測之後的背景量測
    post_blocks: List[List[str]] = field(default_factory=list)    # 每個背景階段的方塊 id
    debg: Optional[Block] = None                                  # 1.0.2：去背方塊
    split_depth: int = 0
    total_points: int = 0
    n_files: int = 0
    n_files_main: int = 0
    est_seconds: Optional[float] = None
    est_breakdown: Dict[str, float] = field(default_factory=dict)
    low_inputs: List["LowInput"] = field(default_factory=list)    # SHFQC：輸入範圍比輸出功率低的量測方塊（開始量測前先問）

    @property
    def ok(self) -> bool:
        return not any(i.level == "error" for i in self.issues)

    def issues_for(self, block_id: str) -> List[Issue]:
        return [i for i in self.issues if i.block_id == block_id]

    def experiment(self, station):
        from ..measure.experiment import Experiment

        if self.config is None:
            raise LabControlError("方案有錯誤，無法執行：" + "；".join(i.message for i in self.issues if i.level == "error"))
        return Experiment(station, self.config)


# ---------------------------------------------------------------------------
def default_axis_name(t: Target) -> str:
    if t.group in ("magnet", "source"):
        suffix = setting("editor.axis_name_suffix", {}) or {}
        return f"{t.short}{suffix.get(split_unit(t.unit)[0], '')}"
    return t.short


def repeat_count(b: Block) -> int:
    """「重複 N 次」的次數：points（新的）或 stop（相容）。"""
    try:
        return int(b.points or b.stop or 0)
    except (TypeError, ValueError):
        return 0


def step_name(b: Block) -> str:
    """人工步驟調的是什麼（YIG 高度…）。當迴圈用一定要有名字；單純停下來等可以沒有。"""
    return b.axis_name or ("手動參數" if b.is_loop else "")


def loop_name(lp: "LoopInfo") -> str:
    """說明文字裡怎麼稱呼這個迴圈。"""
    return lp.axis_name if lp.target.group in ("manual", "repeat") else lp.target.short


def _number(v: Any) -> Any:
    """手動填的值：看得出是數字就存數字，不然存文字（樣品編號…）。"""
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return str(v or "").strip()
    return x if math.isfinite(x) else str(v).strip()


def manual_values(items: List[Dict[str, Any]], skip=()) -> List[Dict[str, Any]]:
    """方案的手動參數 → 存檔用（沒名字或沒填的不存；skip：已經由人工步驟記錄的名稱）。"""
    out: Dict[str, Dict[str, Any]] = {}
    for m in items or []:
        name, value = str(m.get("name") or "").strip(), _number(m.get("value"))
        if not name or value == "" or name in skip:
            continue
        out[name] = {"name": name, "value": value, "unit": str(m.get("unit") or "").strip()}
        if str(m.get("note") or "").strip():
            out[name]["note"] = str(m["note"]).strip()
    return list(out.values())


def _seconds(v: Any) -> float:
    if v in (None, ""):
        return 0.0
    try:
        return float(parse_quantity(v, "s"))
    except Exception:  # noqa: BLE001
        return 0.0


def _axis_dict(b: Block, t: Target) -> Dict[str, Any]:
    d: Dict[str, Any] = {"target": target_param_ref(t), "unit": b.unit, "start": b.start, "stop": b.stop}
    if b.points:
        d["num"] = int(b.points)
        if b.interp == "log":
            d["interp"] = "log"
    elif b.interleave and b.step:
        d["step"] = abs(b.step) / 2              # 電流異步：每點只有一台前進 step → 平均走 step/2
    else:
        d["step"] = b.step
    if b.alternate:
        d["alternate"] = True
    return d


FORMATS = ("netcdf", "hdf5")


def norm_formats(formats: List[str]) -> List[str]:
    """存檔格式：netcdf（xarray .nc）、hdf5（原生）。0.0.20 起不再輸出 Labber：舊方案的 labber 換成 netcdf。"""
    out = ["netcdf" if f in ("labber", "nc", "xarray") else f for f in formats or []]
    return [f for f in dict.fromkeys(out) if f in FORMATS]


def file_settings(scheme: Scheme, save: Optional[Block] = None) -> Dict[str, Any]:
    """檔案設定：方案的 output（「檔案設置」面板）> Data 節點（舊格式）> settings.yaml。"""
    o = scheme.output
    if "formats" in o:
        formats = list(o.get("formats") or [])
    elif save is not None:
        formats = list(save.formats)
    else:
        formats = list(setting("data.default_formats", ["netcdf"]) or [])
    formats = norm_formats(formats)
    tags = o.get("tags")
    if tags is None:
        tags = [*(setting("data.tags", None) or setting("labber.tags", []) or []), scheme.name]
    return {
        "file_name": o.get("file_name") or (save.file_name if save and save.file_name else f"{scheme.name}.nc"),
        "formats": formats,
        "collision": o.get("collision") or (save.collision if save else None) or setting("data.collision",
                                                                                         "underscore"),
        "project": o.get("project") or setting("labber.project", "auto"),
        "user": o.get("user") if o.get("user") is not None else (setting("data.user", None)
                                                                  or setting("labber.user", "")),
        "tags": list(tags),
        "comment": o.get("comment", ""),
    }


def target_param_ref(t: Target) -> str:
    return f"{t.ref}.level" if t.group in ("magnet", "source") else t.ref


def block_caption(b: Block, cat: Catalog) -> str:
    """流程圖 / 表格共用的一行說明。"""
    if b.kind == "set":
        t = cat.target(b.target)
        name = t.short if t else (b.target or "（未選目標）")
        if t is not None and t.group == "manual":
            name = step_name(b)
            if not b.is_loop:
                goal = f"{name} = {_fmt(b.value)} {b.unit}".strip() if name and b.value is not None else name
                return f"人工步驟：{goal or b.prompt or '停下來等人'}"
        if b.is_loop:
            step = f"{b.points} 點" if b.points else f"步進 {_fmt(b.step)}"
            if b.interleave:
                step = f"異步：每台步進 {_fmt(b.step)}（平均 {_fmt(abs(b.step or 0) / 2)}）"
            return f"{name}：{_fmt(b.start)} → {_fmt(b.stop)} {b.unit}，{step}"
        return f"{name} = {_fmt(b.value)} {b.unit}"
    if b.kind == "measure":
        m = cat.measurer(b.instrument)
        return f"{m.label if m else b.instrument or '（未選儀器）'}：{', '.join(b.traces) or '—'}"
    if b.kind == "save":
        return f"{b.file_name or '（自動檔名）'}  [{', '.join(b.formats)}]"
    if b.kind == "wait":
        return f"等待 {_fmt(b.seconds)} s"
    if b.kind == "debg":
        return f"去背 → *{b.suffix or '_debg'}" + (f"（{b.dest}）" if b.dest else "")
    return ""


def _fmt(v: Any) -> str:
    if v is None:
        return "?"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def _wave_time(s: Dict[str, Any], coef: Dict[str, Any]) -> float:
    try:
        v = {k: parse_quantity(s[k], "s") for k in ("pulse_length", "record_length", "record_start", "time_step", "period")}
        pulse = v["pulse_length"]
        if s.get("waveform"):
            pulse = waveform.compile_waveform(s["waveform"], pulse, 1 << 20).size / waveform.FS
        need = max(v["record_start"] + v["record_length"], pulse)      # 週期不夠長時 driver 會加長
        return float(s["shots"]) * max(v["period"], need) + float(coef.get("fixed_s", 0.0))
    except Exception:  # noqa: BLE001
        return 0.1


def _spec_time(s: Dict[str, Any], coef: Dict[str, Any]) -> float:
    """頻譜：每半個 RBW 一點，每點積分 1 ÷ RBW，再乘平均次數。"""
    try:
        span, rbw = parse_quantity(s["spec_span"], "Hz"), parse_quantity(s["rbw"], "Hz")
        return (2 * span / rbw + 1) * float(s["spec_averages"]) / rbw * float(coef.get("overhead", 1.0)) + \
            float(coef.get("fixed_s", 0.0))
    except Exception:  # noqa: BLE001
        return 1.0


def _measure_time(b: Block, cat: Catalog) -> float:
    """每點量測時間估計；係數在 settings.yaml estimate.<MEASURE_KIND>。
    有 integration_time → 點數 × 平均 × 積分時間；有 if_bw → 點數 / IF BW × 平均。"""
    m = cat.measurer(b.instrument)
    est = setting("estimate", {}) or {}
    coef = est.get(m.kind if m else "", {}) or {}
    s = {**(m.defaults if m else {}), **(b.settings or {})}
    for special, fn in ((m.time_traces if m else (), _wave_time), (m.power_traces if m else (), _spec_time)):
        if any(t in special for t in b.traces):  # 時域波形、頻譜的算法不同；同一個方塊也量 S21 就再加上掃頻
            rest = [t for t in b.traces if t not in special]
            return fn(s, coef) + (_measure_time(replace(b, traces=rest), cat) if rest else 0.0)
    try:
        pts = float(s.get("points", 1))
        avg = max(1.0, float(s.get("averages", 1) or 1))
        if "integration_time" in s:
            base = pts * avg * parse_quantity(s["integration_time"], "s")
        elif "if_bw" in s:
            base = pts / parse_quantity(s["if_bw"], "Hz") * avg
        else:
            return float(coef.get("fixed_s", est.get("default_s", 0.1)))
        return base * float(coef.get("overhead", 1.0)) + float(coef.get("fixed_s", 0.0))
    except Exception:  # noqa: BLE001
        return float(est.get("default_s", 0.1))


# ---------------------------------------------------------------------------
def _has_measure(b: Block) -> bool:
    return b.kind == "measure" or any(_has_measure(c) for c in b.children)


def split_stages(scheme: Scheme):
    """方塊樹 → (主量測的方塊, [背景階段的方塊…], 去背方塊或 None)。

    主量測 = 第一個含量測的最上層方塊（通常是最外圈迴圈）以及之前的方塊，加上緊接在後面的 Data / 等待；
    之後若還有量測 → 背景階段（固定設定、等待、量測、Data），去背方塊放在最後。"""
    top = list(scheme.blocks)
    r = next((i for i, b in enumerate(top) if _has_measure(b)), None)
    debg = [b for b in top if b.kind == "debg"]
    if r is None:
        return [b for b in top if b.kind != "debg"], [], (debg[0] if debg else None)
    i = r + 1
    while i < len(top) and top[i].kind in ("save", "wait") and not any(_has_measure(b) for b in top[i:i + 1]):
        i += 1
    rest = [b for b in top[i:] if b.kind != "debg"]
    main = list(top[:i])
    if not any(_has_measure(b) for b in rest):
        return main + rest, [], (debg[0] if debg else None)     # 迴圈後只有固定設定（舊做法：開始前設定）
    stages: List[List[Block]] = []
    cur: List[Block] = []
    seen_measure = False
    for b in rest:
        if seen_measure and b.kind in ("set", "measure") and cur:
            stages.append(cur)
            cur, seen_measure = [], False
        cur.append(b)
        seen_measure = seen_measure or _has_measure(b)
    if cur:
        stages.append(cur)
    return main, stages, (debg[0] if debg else None)


def compile_scheme(scheme: Scheme, cat: Catalog) -> CompileResult:
    """量測方案 → 實驗設定。1.0.2：迴圈之後可以接背景量測與去背（主量測完成後依序執行）。"""
    from . import background as bgmod

    main, stages, debg = split_stages(scheme)
    auto = bgmod.enabled(scheme)
    conflict = auto and (bool(stages) or debg is not None)
    if auto and not conflict:
        stages, debg = bgmod.stage_blocks(scheme, main)      # 1.0.6：「背景＋去背」開關展開成背景階段
        stages = [stages]
    if not stages and debg is None:
        return _compile_stage(scheme, cat)
    sub = Scheme(name=scheme.name, blocks=main, snake=scheme.snake, run=dict(scheme.run), hooks=list(scheme.hooks),
                 output=dict(scheme.output), notes=scheme.notes, template=scheme.template, manual=scheme.manual)
    res = _compile_stage(sub, cat)
    for nid in scheme.loose_ids:
        res.issues.append(Issue("warning", "這個節點沒有接到流程上（從「開始」連不到），不會執行", nid))
    res.debg = debg
    main_stem = Path(res.config["output"]["file_name"] if res.config else
                     (scheme.output.get("file_name") or f"{scheme.name}.nc")).stem
    for k, blocks in enumerate(stages):
        for b in [b for b in blocks if b.is_loop]:
            res.issues.append(Issue("error", "迴圈之後的背景量測只能是「固定設定 → 量測 → Data」（不能再有迴圈）",
                                    b.id))
        saves = [b for b in blocks if b.kind == "save"]
        sv = saves[0] if saves else None
        name = (sv.file_name if sv and sv.file_name else f"{main_stem}_bg{'' if k == 0 else k + 1}.nc")
        out = {key: v for key, v in scheme.output.items() if key not in ("file_name", "formats")}
        out["file_name"] = name
        if sv is not None:
            out["formats"] = list(sv.formats) or list(scheme.output.get("formats") or ["netcdf"])
        bg = Scheme(name=f"{scheme.name}（背景）", blocks=list(blocks), run=dict(scheme.run), output=out,
                    manual=scheme.manual)
        pr = _compile_stage(bg, cat)
        said = {it.message for it in res.issues} if auto else set()      # 「背景＋去背」照抄主量測的設定：同一句不說兩次
        for it in pr.issues:
            if it.level in ("error", "warning") and it.message not in said:
                res.issues.append(it)
        if sv is None:
            res.issues.append(Issue("warning", "背景量測後面沒有 Data：背景不會存檔（去背仍可使用）",
                                    next((b.id for b in blocks if b.kind == "measure"), None)))
        res.post.append(pr)
        res.post_blocks.append([b.id for b in blocks])
        res.n_files += pr.n_files
        if res.est_seconds is not None and pr.est_seconds is not None:
            res.est_seconds += pr.est_seconds
            res.est_breakdown["背景量測"] = res.est_breakdown.get("背景量測", 0.0) + pr.est_seconds
    if debg is not None:
        if not stages:
            res.issues.append(Issue("error", "去背需要背景：在迴圈之後接「固定設定（例如電流）→ 量測 → Data（背景）」，"
                                             "再接去背", debg.id))
        else:
            main_tr = {(m.instrument, t) for m in res.measures for t in m.traces}
            bg_tr = {(m.instrument, t) for p in res.post[:1] for m in p.measures for t in m.traces}
            if main_tr and bg_tr and {t for _, t in main_tr} - {t for _, t in bg_tr}:
                res.issues.append(Issue("error", "背景量測的通道要包含主量測的通道（例如都量 S21）", debg.id))
            if res.config is not None:
                res.n_files += res.n_files_main
    if auto:
        if conflict:
            res.issues.append(Issue("error", "流程圖裡已經有背景／去背節點：關掉「背景＋去背」開關，或刪掉那些節點",
                                    bgmod.BG_ID))
        else:
            if not bgmod.config(scheme)["sets"]:
                res.issues.append(Issue("error", "背景＋去背：至少勾選一台電源並設定背景電流", bgmod.BG_ID))
            if not bgmod._measures(main):
                res.issues.append(Issue("error", "背景＋去背：主流程沒有量測，無法複製 VNA 設定", bgmod.BG_ID))
            seen = set()
            for it in res.issues:                  # 展開的方塊沒有畫在流程圖上：問題都指向「背景＋去背」方塊
                if bgmod.is_background_id(it.block_id):
                    it.block_id = bgmod.BG_ID
            res.issues[:] = [it for it in res.issues
                             if not ((it.level, it.message, it.block_id) in seen or seen.add((it.level, it.message,
                                                                                              it.block_id)))]
    ok = res.ok and all(p.config is not None for p in res.post)
    if ok and res.config is not None:
        res.config["post"] = [p.config for p in res.post]
        if debg is not None:
            res.config["debg"] = {"dest": debg.dest or "", "suffix": debg.suffix or "_debg"}
        res.config["scheme"] = scheme.to_dict()
    else:
        res.config = None
    return res


def _compile_stage(scheme: Scheme, cat: Catalog) -> CompileResult:
    res = CompileResult(config=None)
    issues = res.issues
    err = lambda msg, b=None: issues.append(Issue("error", msg, b.id if b else None))  # noqa: E731
    warn = lambda msg, b=None: issues.append(Issue("warning", msg, b.id if b else None))  # noqa: E731
    info = lambda msg, b=None: issues.append(Issue("info", msg, b.id if b else None))  # noqa: E731

    flat = scheme.flat()
    for nid in scheme.loose_ids:
        warn("這個節點沒有接到流程上（從「開始」連不到），不會執行", scheme.graph.nodes[nid])
    if not flat:
        err("方案是空的：按流程圖的「＋ 新增節點」（或從「🎛 儀器參數」拖進來）加入電源與量測，並從「開始」連線")
        return res
    for b in flat:
        if b.kind == "debg":
            err("去背方塊要放在最後：迴圈之後「固定設定 → 量測 → Data（背景）→ 去背」", b)
    flat = [b for b in flat if b.kind != "debg"]
    order = {b.id: i for i, b in enumerate(flat)}
    measures = [b for b in flat if b.kind == "measure"]
    saves = [b for b in flat if b.kind == "save"]
    res.measures = measures

    # ---- 量測方塊 ----
    if not measures:
        err("沒有量測方塊")
    kinds = set()
    for m in measures:
        mm = cat.measurer(m.instrument)
        if mm is None:
            err(f"找不到量測儀器 '{m.instrument}'", m)
            continue
        kinds.add(mm.kind)
        if not m.traces:
            err("請至少選一個量測通道（例如 S21）", m)
    for group in setting("rules.exclusive_measure_kinds", []) or []:
        used = [k for k in group if k in kinds]
        if len(used) > 1:
            err(f"{' 與 '.join(k.upper() for k in used)} 不同時量測：同一個方案請只用其中一種"
                "（settings.yaml rules.exclusive_measure_kinds）")

    chain: List[Block] = []
    if measures:
        chains = [[a.id for a in scheme.ancestors(m.id)] for m in measures]
        if any(c != chains[0] for c in chains):
            for m in measures[1:]:
                err("所有量測方塊必須在同一層迴圈內", m)
        chain = scheme.ancestors(measures[0].id)
    chain_ids = {b.id for b in chain}
    for b in flat:
        if b.is_loop and b.id not in chain_ids:
            err("這個迴圈裡沒有量測方塊（或與量測不在同一條迴圈鏈上）", b)

    # ---- 迴圈 → 掃描軸 ----
    swept_refs = set()
    names_seen: Dict[str, str] = {}
    steps: List[Dict[str, Any]] = []             # 1.0.45：人工步驟
    for b in chain:
        t = cat.target(b.target)
        if t is None:
            err(f"找不到掃描目標 '{b.target}'", b)
            continue
        if t.group == "repeat":                  # 1.0.31：重複 N 次（不設定儀器，只多一個「重複」軸）
            n = repeat_count(b)
            if n < 1:
                err("請填重複次數（至少 1 次）", b)
                continue
            if n > int(setting("rules.max_points_per_axis", 100000)):
                err(f"重複次數過多（{n}）", b)
                continue
            name = b.axis_name or "Repeat"           # 存檔的變數名用英文（.nc 變數名只能英數）
            if name in names_seen:
                err(f"資料軸名稱重複：{name}", b)
            names_seen[name] = b.id
            settle = float(b.settle or 0) + sum(float(c.seconds or 0) for c in b.children if c.kind == "wait")
            res.loops.append(LoopInfo(b, t, name, np.arange(1, n + 1, dtype=float), "", 1.0, settle))
            continue
        want = split_unit(t.unit)[0]
        if want and split_unit(b.unit)[0] != want:
            err(f"單位應為 {want} 系列（目前 '{b.unit}'）", b)
            continue
        if b.start is None or b.stop is None or (not b.step and not b.points):
            err("請填起點、終點，以及步進或點數", b)
            continue
        if b.interleave and not t.interleave:
            err(f"「電流異步」只適用於兩台交錯的電磁鐵組（virtual.interleaved_pair），{t.short} 不是", b)
            continue
        if b.interleave and b.points:
            err("「電流異步」請用步進（每台每次前進的電流）設定，不要用點數", b)
            continue
        d = _axis_dict(b, t)
        if b.interp == "log" and not b.points:
            err("對數間隔請用「點數」設定", b)
            continue
        try:
            ax = Axis.from_config(d)
        except LabControlError as e:
            err(str(e), b)
            continue
        if len(ax.values) < 2:
            warn("掃描只有 1 點", b)
        if len(ax.values) > int(setting("rules.max_points_per_axis", 100000)):
            err(f"點數過多（{len(ax.values)}）", b)
            continue
        if t.limits and (ax.values.min() < t.limits[0] - 1e-15 or ax.values.max() > t.limits[1] + 1e-15):
            err(f"範圍超出 {t.short} 的安全上下限 [{t.limits[0] * ax.display_scale:g}, "
                f"{t.limits[1] * ax.display_scale:g}] {ax.display_unit}", b)
        name = step_name(b) if t.group == "manual" else b.axis_name or default_axis_name(t)
        if name in names_seen:
            err(f"資料軸名稱重複：{name}", b)
        names_seen[name] = b.id
        settle = float(b.settle or 0) + sum(float(c.seconds or 0) for c in b.children if c.kind == "wait")
        if t.group == "manual":
            k = len(res.loops)
            steps.append({"id": b.id, "name": name, "unit": b.unit, "prompt": b.prompt, "depth": k + 1, "axis": k,
                          "channel": f"{name}（實際）" if k else "", "settle": settle})
        else:
            swept_refs.add(t.ref)
        res.loops.append(LoopInfo(b, t, name, ax.values, ax.display_unit, ax.display_scale, settle))
    delay = _seconds(scheme.run.get("point_delay"))
    if delay and res.loops:   # Labber「Delay between step and measure」：最內圈每一點至少等這麼久
        res.loops[-1].settle = max(res.loops[-1].settle, delay)

    # ---- 固定設定 ----
    setup: Dict[str, Any] = {}
    for b in flat:
        if b.kind != "set" or b.is_loop:
            continue
        t = cat.target(b.target)
        if t is None:
            err(f"找不到設定目標 '{b.target}'", b)
            continue
        if t.group == "repeat":
            err("「重複 N 次」要當迴圈用：把要重複的方塊接在它後面、包進括號", b)
            continue
        if t.group == "manual":
            depth, name = len(scheme.ancestors(b.id)), step_name(b)
            if name and name in names_seen:
                err(f"資料軸名稱重複：{name}", b)
            names_seen[name] = b.id
            if measures and order[b.id] > max(order[m.id] for m in measures):
                warn("人工步驟放在量測後面：會改成在量測之前停下來。要在量測前調整，把它接到量測方塊前面", b)
            steps.append({"id": b.id, "name": name, "unit": b.unit, "value": b.value, "prompt": b.prompt,
                          "depth": depth, "axis": None, "channel": name if depth else "",
                          "settle": float(b.settle or 0)})
            continue
        if b.value is None:
            err("請填設定值", b)
            continue
        if t.ref in swept_refs:
            err(f"{t.short} 同時被固定設定與掃描", b)
            continue
        try:
            v = parse_quantity(b.value, b.unit)
        except LabControlError as e:
            err(str(e), b)
            continue
        if t.limits and not (t.limits[0] <= v <= t.limits[1]):
            err(f"設定值超出 {t.short} 的安全上下限", b)
        if scheme.ancestors(b.id):
            info("迴圈內的固定設定只會在開始前設定一次", b)
        setup[target_param_ref(t)] = v
    # 兩台交錯的電磁鐵組：每次量測都明確設定交錯網格（異步 = 每台步進、原點 = 起點；其他 = 0 → resolution）
    for b in flat:
        if b.kind != "set":
            continue
        t = cat.target(b.target)
        if t is None or not t.interleave:
            continue
        scale = split_unit(b.unit)[1] or 1.0
        async_ = b.is_loop and b.interleave and b.step and b.start is not None
        setup[f"{t.ref}.interleave_step"] = abs(b.step) * scale if async_ else 0.0
        setup[f"{t.ref}.interleave_origin"] = b.start * scale if async_ else 0.0
    for m in measures:
        mm = cat.measurer(m.instrument)
        if mm is None:
            continue
        settings = {}
        for k, v in (m.settings or {}).items():
            if f"{m.instrument}.{k}" in swept_refs or f"{m.instrument}.{k}" in setup:
                info(f"{mm.field_label(k)}由設定 / 掃描方塊控制，量測方塊裡的值不使用", m)
                continue
            settings[k] = v
        if m.instrument in setup and setup[m.instrument] != settings:
            err(f"{m.instrument} 在兩個量測方塊中的設定不同", m)
        setup[m.instrument] = settings

    # ---- Data（可以有多個：每個 Data 各自決定分檔與檔名）----
    split_by: List[str] = []
    save = saves[0] if saves else None
    res.save = save
    res.saves = list(saves)
    fs = file_settings(scheme, save)
    extras: List[Dict[str, Any]] = []
    if save is None:
        if fs["formats"]:
            info("沒有 Data 節點：整個量測存成一個檔（要每個外圈值一個檔，把 Data 節點接在外圈迴圈裡）")
        else:
            warn("沒有選存檔格式：量完不會存檔")
    names_files = {}
    for k, sv in enumerate(saves):
        if measures and order[sv.id] < max(order[m.id] for m in measures):
            err("Data 必須放在量測方塊之後", sv)
        anc = scheme.ancestors(sv.id)
        if [a.id for a in anc] != [c.id for c in chain[:len(anc)]]:
            err("Data 必須在量測所在的迴圈鏈上", sv)
            continue
        depth = len(anc)
        by = [lp.axis_name for lp in res.loops[:depth]]
        if chain and depth == len(chain):
            warn("Data 在最內層迴圈裡：每一個點都會存成一個檔", sv)
        if k == 0:
            res.split_depth = depth
            split_by = by
            if not fs["formats"]:
                warn("沒有選存檔格式：量完不會存檔", sv)
        else:
            if not sv.formats:
                warn("這個 Data 沒有選存檔格式，不會存檔", sv)
            extras.append({"block": sv.id, "depth": depth, "split_by": by,
                           "file_name": sv.file_name or f"{scheme.name}_{k + 1}.hdf5",
                           "formats": list(sv.formats), "collision": sv.collision or fs["collision"],
                           "split_pattern": sv.name_pattern or "", "label_style": sv.label_style or ""})
        key = ((fs["file_name"] if k == 0 else (sv.file_name or f"{scheme.name}_{k + 1}.hdf5")), depth)
        if key in names_files:
            warn(f"和另一個 Data 的檔名與分檔方式相同（{key[0]}），會存成 _2、_3…", sv)
        names_files[key] = sv.id
    res.extras = extras

    settle_first = sum(float(b.seconds or 0) for b in scheme.blocks if b.kind == "wait")
    if delay and not res.loops:
        settle_first += delay

    # ---- 估算 ----
    ns = [lp.n for lp in res.loops]
    res.total_points = int(np.prod(ns)) if ns else 1
    res.n_files = (int(np.prod(ns[:res.split_depth])) if res.split_depth else 1) if fs["formats"] else 0
    res.n_files_main = res.n_files
    for e in extras:
        if e["formats"]:
            res.n_files += int(np.prod(ns[:e["depth"]])) if e["depth"] else 1
    t_meas = sum(_measure_time(m, cat) for m in measures) * res.total_points
    t_settle = 0.0
    t_reset = 0.0
    resets = []   # (迴圈, 每次秒數, 次數)
    for k, lp in enumerate(res.loops):
        outer = int(np.prod(ns[:k])) if k else 1
        t_settle += lp.settle * lp.n * outer
        if k and not (scheme.snake or lp.block.alternate) and outer > 1:
            span = float(abs(lp.values[-1] - lp.values[0]))
            rate, jump = lp.target.ramp_rate, lp.target.max_jump
            if rate and jump is not None and span > jump:
                t_reset += (outer - 1) * span / rate
                resets.append((lp, span / rate, outer - 1))
    res.est_breakdown = {"量測": t_meas, "等待": t_settle + settle_first, "內圈回到起點（斜坡）": t_reset}
    res.est_seconds = sum(res.est_breakdown.values())
    if steps:
        _check_steps(res, steps, {t for m in measures for t in m.traces})
        # 每一筆量測夠快才邊等邊量（調的人看得到曲線）；太慢的話按「繼續」要等很久
        quick = t_meas / max(res.total_points, 1) <= STEP_PREVIEW_S
        steps = [{**s, "preview": quick} for s in sorted(steps, key=lambda s: s["depth"])]
    for lp, each, count in resets:
        if each * count > 0.2 * max(res.est_seconds, 1e-9):
            info(f"{lp.axis_name}每圈結束要斜坡回起點約 {each:.0f} s（共 {count} 次，約 {format_duration(each * count)}）；"
                 f"在這個掃描節點勾選「來回掃」可省下這段時間", lp.block)

    _check_waveforms(measures, cat, res.loops, setup, err, warn)
    for m in measures:
        low = low_input(cat.measurer(m.instrument), m, res.loops, setup)
        if low is not None:
            res.low_inputs.append(low)
            warn(f"{low.label} 的{low}：線路的衰減不夠會過載", m)
    _check_triggers(scheme, measures, err, warn)

    if not res.ok:
        return res

    # ---- 產生實驗設定 ----
    readouts = []
    for m in measures:
        mm = cat.measurer(m.instrument)
        for tr in m.traces:
            readouts.append({"ref": m.instrument, "trace": tr, "export_name": f"{mm.labber_name} - {tr}"})
    sweep = []
    for lp in res.loops:
        if lp.target.group == "repeat":
            sweep.append({"target": "", "name": lp.axis_name, "values": [int(v) for v in lp.values],
                          "settle": lp.settle})
            continue
        d = _axis_dict(lp.block, lp.target)
        d.update(name=lp.axis_name, settle=lp.settle)
        if lp.target.group == "manual":
            d["target"] = ""                     # 不設定儀器：Runner 停下來等人調
        sweep.append(d)
    park = {}
    for lp in res.loops:     # Labber「After last step」：每一軸各自設定
        b = lp.block
        if b.after == "stay":
            park[lp.axis_name] = "none"
        elif b.after == "value" and b.after_value is not None:
            park[lp.axis_name] = f"{b.after_value} {b.unit}"
        else:
            park[lp.axis_name] = "start"
    if not sweep:   # 沒有迴圈：只量一次
        sweep = [{"target": "", "name": "Repeat", "values": [0]}]
    fs = file_settings(scheme, save)
    lab_project = (scheme.output.get("lab_project") or {}).get("name", "")

    def _export_list(formats: List[str]) -> List[Dict[str, Any]]:
        out = []
        for f in norm_formats(formats):
            if f == "netcdf":
                out.append({"type": "netcdf", "user": fs["user"], "tags": fs["tags"], "project": lab_project,
                            **({"comment": fs["comment"]} if fs["comment"] else {})})
            else:
                out.append({"type": f})
        return out
    export = _export_list(fs["formats"])
    output = {k: v for k, v in scheme.output.items()
              if k not in ("formats", "project", "user", "tags", "comment", "file_name", "collision")}
    from ..measure.experiment import raw_backup

    output.update(raw=raw_backup(), export=export, file_name=fs["file_name"],
                  collision=fs["collision"])
    if split_by:
        output["split_by"] = split_by
    if save is not None and save.name_pattern:
        output["split_pattern"] = save.name_pattern
    if save is not None and save.label_style:
        output["label_style"] = save.label_style

    if extras:
        output["extra"] = [{"file_name": e["file_name"], "collision": e["collision"], "split_by": e["split_by"],
                            "export": _export_list(e["formats"]),
                            **({"split_pattern": e["split_pattern"]} if e["split_pattern"] else {}),
                            **({"label_style": e["label_style"]} if e["label_style"] else {})}
                           for e in extras if e["formats"]]
    run = {k: v for k, v in scheme.run.items() if k != "point_delay"}
    if settle_first:
        run["settle_first"] = settle_first
    if any(v != "start" for v in park.values()):
        run["park"] = park
    if steps:
        run["steps"] = steps
    res.config = {"name": scheme.name, "procedure": {"type": "trace_sweep", "readouts": readouts},
                  "setup": setup, "sweep": sweep, "snake": scheme.snake, "run": run,
                  "hooks": list(scheme.hooks), "output": output, "scheme": scheme.to_dict()}
    manual = manual_values(scheme.manual, {s["name"] for s in steps})
    if manual:
        res.config["manual"] = manual
    return res


#: 等人調的時候邊等邊量：一筆預估超過這麼多秒就不量（s）
STEP_PREVIEW_S = 15.0


def _check_steps(res: CompileResult, steps: List[Dict[str, Any]], traces: set) -> None:
    """人工步驟：名稱不能跟量測通道撞在一起；算出總共要停幾次。"""
    ns = [lp.n for lp in res.loops]
    total = 0
    for s in steps:
        if s["name"] in traces:
            res.issues.append(Issue("error", f"人工步驟的名稱 {s['name']} 跟量測通道一樣，請換一個", s["id"]))
        count = int(np.prod(ns[:s["depth"]])) if s["depth"] else 1
        total += count
        k = s["axis"]
        if k:
            res.issues.append(Issue("warning", f"{s['name']}要人調，卻不在最外圈：外圈每走一步都要從頭調一次，"
                                               f"共 {count} 次。放到最外圈只要調 {ns[k]} 次", s["id"]))
    res.issues.append(Issue("info", f"量測中會停下來 {total} 次等人調整；預估時間不含這些等待"))


@dataclass
class LowInput:
    """SHFQC 的輸入範圍比輸出功率低。"""
    instrument: str
    label: str
    power: float                              # 方案裡最大的輸出功率（dBm）
    input_range: float                        # 最小的輸入範圍（dBm）
    fixable: bool = True                      # 輸入範圍寫在量測方塊裡（不是設定 / 掃描方塊），可以直接改

    def __str__(self) -> str:
        return f"輸入範圍 {self.input_range:g} dBm 比輸出功率 {self.power:g} dBm 低"


def low_input(m: Optional[Measurer], b: Block, loops=(), setup: Optional[Dict[str, Any]] = None) -> Optional[LowInput]:
    """這個量測方塊會不會用比輸出功率低的輸入範圍（有掃描、固定方塊就看它們的值）；不會、或用不到 → None。"""
    if m is None or any(m.field(k) is None or not m.uses(k, b.traces) for k in ("power", "input_range")):
        return None
    s, setup = {**m.defaults, **(b.settings or {})}, setup or {}
    refs = {k: f"{b.instrument}.{k}" for k in ("power", "input_range")}
    swept = {lp.target.ref: lp.values for lp in loops}

    def level(key: str, pick) -> float:
        ref = refs[key]
        return float(pick(swept[ref])) if ref in swept else parse_quantity(setup.get(ref, s[key]), "dBm")

    try:
        power, rng = level("power", max), level("input_range", min)
    except (KeyError, TypeError, ValueError, LabControlError):
        return None                                     # 看不懂的值：別的檢查會說
    if not qa_range.too_low(power, rng):
        return None
    return LowInput(b.instrument, m.label, power, rng,
                    refs["input_range"] not in swept and refs["input_range"] not in setup)


def raise_input(scheme: Scheme, low: List[LowInput]) -> None:
    """量測方塊的輸入範圍改成跟輸出功率一樣（直接改 scheme）。同一台儀器在每個量測方塊的設定要相同，所以一起改。"""
    want: Dict[str, float] = {}
    for x in low:
        if x.fixable:
            want[x.instrument] = max(x.power, want.get(x.instrument, x.power))
    for b in (scheme.graph.nodes.values() if scheme.graph is not None else scheme.flat()):
        if b.kind == "measure" and b.instrument in want:
            b.settings = {**(b.settings or {}), "input_range": f"{qa_range.match(want[b.instrument]):g} dBm"}


def follow_power(b: Block, old: Any) -> None:
    """量測方塊的功率剛從 old 改成現在的值：輸入範圍本來跟輸出一樣就跟著改。"""
    s = b.settings or {}
    try:
        rng = qa_range.follow(parse_quantity(old, "dBm"), parse_quantity(s["input_range"], "dBm"),
                              parse_quantity(s["power"], "dBm"))
    except (KeyError, TypeError, ValueError, LabControlError):
        return
    if rng is not None:
        b.settings = {**s, "input_range": f"{rng:g} dBm"}


def _check_waveforms(measures, cat, loops, setup, err, warn) -> None:
    """自己編的脈衝波形：寫錯、超過 4096 點或振幅超過 1，開始量之前就要知道（掃脈衝長度時最短與最長都看）。"""
    for m in measures:
        mm = cat.measurer(m.instrument)
        if mm is None or mm.field("waveform") is None or not set(m.traces) & set(mm.time_traces):
            continue
        s = {**mm.defaults, **(m.settings or {})}
        text, ref = s.get("waveform"), f"{m.instrument}.pulse_length"
        swept = next((lp.values for lp in loops if lp.target.ref == ref), None)
        try:
            lengths = [float(swept.min()), float(swept.max())] if swept is not None else \
                [parse_quantity(setup.get(ref, s["pulse_length"]), "s")]
            segs = waveform.parse(text)
            limit = 1 << 20 if waveform.is_plain_square(segs) else waveform.MAX_POINTS     # 沒編輯過的方波可以更長（driver 檢查）
            sizes = [waveform.compile_waveform(text, v, limit).size for v in lengths]
        except LabControlError as e:
            err(str(e), m)
            continue
        if swept is not None and sizes[0] == sizes[-1] and not waveform.uses_length(segs):
            warn("正在掃描脈衝長度，但脈衝波形裡沒有用到 L：每一點送的波形都一樣", m)


def _check_triggers(scheme, measures, err, warn) -> None:
    """1.0.36：條件觸發的設定寫錯 / 通道不在量測裡 → 列在「檢查與估時」。"""
    cfg = scheme.run.get("triggers")
    if not cfg or not isinstance(cfg, dict) or cfg.get("enabled", True) is False:
        return
    from ..core.errors import ConfigError
    from ..measure.conditions import TriggerSpec

    try:
        spec = TriggerSpec.from_config(cfg)
    except ConfigError as e:
        err(f"條件觸發設定有誤：{e}")
        return
    if spec is None or not spec.group.conditions:
        warn("條件觸發已啟用，但還沒有任何條件")
        return
    traces = {t for m in measures for t in m.traces}
    conds = list(spec.group.conditions) + (list(spec.leave.conditions) if spec.leave is not None else [])
    for c in conds:
        if c.channel not in traces:
            err(f"條件觸發用到的通道 {c.channel} 不在這個方案的量測裡（量測通道：{', '.join(sorted(traces)) or '無'}）")


def format_duration(sec: Optional[float]) -> str:
    if sec is None or not math.isfinite(sec):
        return "—"
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h} 小時 {m:02d} 分" if h else f"{m} 分 {s:02d} 秒"
