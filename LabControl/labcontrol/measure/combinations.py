"""QC 進階：多組合匯出（同一次量測，保留多筆的點各挑不同筆 → 每個組合一個檔）。

組合 = {記錄 index: 用第幾筆（0 起）}。一般模式（沒有組合）時完全不經過這裡。

命名（不分檔）：
  sequential  接續編號（預設）：跟平常同名自動加編號一樣，從資料夾裡已有的最後一號往下接
              （已有 A_2 → A_3、A_4…；連 A 都沒有時第一個是 A，接著 A_2、A_3…，不會出現 A_1）
  start       自訂起始號：A_<起始號>、A_<起始號+1>…（已存在的號碼跳過）
  picks       加上組合內容：A_點1第4筆_點3第2筆
  template    自訂樣板：{name}（原檔名）{n}（組合序號）{picks}（組合內容）{date}（今天 YYYYMMDD）
  custom      每個組合自己打檔名

分檔（每段一個檔）時不用上面的規則，改依分檔規則接續：
  * 段落標籤是 p 編號（重複掃描 p1…p5）：多出來的組合接在最後面繼續編號（p6、p7…，依段落順序）
  * 段落標籤是數值（52mA…）：同一個標籤後面加編號（A_53mA_2、A_53mA_3…）
這個模組不 import Qt。
"""
from __future__ import annotations

import datetime as _dt
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

NAMING_MODES = {
    "sequential": "接續編號（預設）",
    "start": "自訂起始號",
    "picks": "加上組合內容",
    "template": "自訂樣板",
    "custom": "每個組合自己打檔名",
}
TEMPLATE_FIELDS = "{name} 原檔名、{n} 組合序號、{picks} 組合內容、{date} 今天（YYYYMMDD）"
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class CombinationPlan:
    rows: List[Dict[int, int]] = field(default_factory=list)       # 記錄 index → 第幾筆（0 起）
    names: List[str] = field(default_factory=list)                 # custom 模式：每列的檔名
    mode: str = "sequential"
    start: int = 1
    template: str = "{name}_{n}"

    def active(self) -> bool:
        return bool(self.rows)

    def to_dict(self) -> Dict[str, Any]:
        return {"rows": [{str(k): v for k, v in r.items()} for r in self.rows], "names": list(self.names),
                "mode": self.mode, "start": self.start, "template": self.template}

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "CombinationPlan":
        d = d or {}
        return cls(rows=[{int(k): int(v) for k, v in (r or {}).items()} for r in d.get("rows") or []],
                   names=[str(x) for x in d.get("names") or []], mode=str(d.get("mode") or "sequential"),
                   start=int(d.get("start") or 1), template=str(d.get("template") or "{name}_{n}"))


# ---- 點與組合內容 ------------------------------------------------------------------
def multi_records(dataset) -> List[Any]:
    """保留多筆、可以挑的點（順序與 QC 視窗左邊清單相同）。"""
    return [r for r in dataset.records if r.retained and len(r.shots) > 1]


def point_numbers(dataset) -> Dict[int, int]:
    """記錄 index → QC 清單上的第幾個點（1 起）。"""
    return {r.index: k + 1 for k, r in enumerate(multi_records(dataset))}


def full_row(dataset, row: Dict[int, int], fallback: Optional[Dict[int, int]] = None) -> Dict[int, int]:
    """補齊：沒寫到的點用 fallback（通常是第一個組合），再沒有就用目前的選擇。"""
    out = {}
    for r in multi_records(dataset):
        i = row.get(r.index, (fallback or {}).get(r.index, r.selected % len(r.shots)))
        out[r.index] = int(i) % len(r.shots)
    return out


def picks_text(row: Dict[int, int], numbers: Dict[int, int]) -> str:
    return "_".join(f"點{numbers[idx]}第{shot + 1}筆" for idx, shot in sorted(row.items(), key=lambda t: numbers.get(t[0], 0))
                    if idx in numbers)


def apply_row(dataset, row: Dict[int, int]) -> None:
    for r in multi_records(dataset):
        if r.index in row:
            r.select(int(row[r.index]) % len(r.shots))


def combination_info(dataset, row: Dict[int, int], number: int, total: int, **extra) -> Dict[str, Any]:
    """寫進檔案 labcontrol 屬性的說明：這是第幾個組合、每個點用第幾筆。"""
    nums = point_numbers(dataset)
    recs = {r.index: r for r in multi_records(dataset)}
    return {"combination": number, "of": total, "picks": picks_text(row, nums),
            "points": [{"point": nums[i], "record_index": i, "shot": s + 1, "shots": len(recs[i].shots),
                        "setpoints": dict(recs[i].setpoints)} for i, s in sorted(row.items(), key=lambda t: nums.get(t[0], 0))
                       if i in recs],
            **extra}


def duplicate_rows(rows: Sequence[Dict[int, int]]) -> List[int]:
    """與前面某一列完全相同的列（0 起）。"""
    seen, dup = set(), []
    for k, r in enumerate(rows):
        key = tuple(sorted(r.items()))
        if key in seen:
            dup.append(k)
        seen.add(key)
    return dup


# ---- 檔名 ------------------------------------------------------------------------
def _strip_number(base: str) -> str:
    while True:
        new = re.sub(r"_\d+$", "", re.sub(r"\s*\(\d+\)$", "", base))
        if new == base:
            return base
        base = new


def next_sequential(existing: Iterable[str], stem: str, exts: Sequence[str]) -> str:
    """與 data.naming.unique_filename（underscore）相同的規則，只是看的是「existing」這組檔名
    （資料夾裡已有的 ＋ 這次已經排好的），並且所有副檔名都不能撞名。"""
    names = set(existing)
    base = _strip_number(stem)
    pat = re.compile(re.escape(base) + r"(?: \((\d+)\)|_(\d+))(" + "|".join(re.escape(e) for e in exts) + r")$")
    max_num = 0
    for n in names:
        m = pat.match(n)
        if m:
            max_num = max(max_num, int(m.group(1) or m.group(2)))
    if max_num == 0 and not any(f"{stem}{e}" in names for e in exts):
        return stem
    k = max(max_num + 1, 2)                     # 1.0.36：跳過 _1（沒編號的 A 就是第 1 個）
    while any(f"{base}_{k}{e}" in names for e in exts):
        k += 1
    return f"{base}_{k}"


def check_stem(stem: str) -> Optional[str]:
    if not stem.strip():
        return "檔名是空的"
    if _INVALID.search(stem):
        return f"「{stem}」有不能用在檔名的字元（< > : \" / \\ | ? *）"
    if stem != stem.rstrip(". "):
        return f"「{stem}」結尾不能是空白或句點"
    return None


def plan_stems(folder: Path, file_name: str, exts: Sequence[str], plan: CombinationPlan, dataset,
               today: Optional[_dt.date] = None) -> Tuple[List[str], List[str]]:
    """每個組合的檔名主體（不含副檔名）與問題清單（有問題就不要寫檔）。"""
    folder = Path(folder)
    existing = set(os.listdir(folder)) if folder.is_dir() else set()
    base = Path(file_name).stem
    exts = list(dict.fromkeys(exts)) or [Path(file_name).suffix or ".nc"]
    nums = point_numbers(dataset)
    date = (today or _dt.date.today()).strftime("%Y%m%d")
    stems: List[str] = []
    problems: List[str] = []
    planned: set = set()
    k_start = max(1, int(plan.start or 1))
    for k, row in enumerate(plan.rows):
        mode = plan.mode if plan.mode in NAMING_MODES else "sequential"
        if mode == "sequential":
            stem = next_sequential(existing | planned, base, exts)
        elif mode == "start":
            b = _strip_number(base)
            while any(f"{b}_{k_start}{e}" in existing | planned for e in exts):
                k_start += 1
            stem = f"{b}_{k_start}"
            k_start += 1
        elif mode == "picks":
            stem = f"{base}_{picks_text(row, nums)}"
        elif mode == "template":
            try:
                stem = plan.template.format(name=base, n=k + 1, picks=picks_text(row, nums), date=date)
            except (KeyError, IndexError, ValueError) as e:
                problems.append(f"樣板「{plan.template}」有不認得的欄位：{e}（可用 {TEMPLATE_FIELDS}）")
                stem = f"{base}_{k + 1}"
        else:
            stem = (plan.names[k] if k < len(plan.names) else "").strip()
            for e in exts:
                if stem.lower().endswith(e.lower()):
                    stem = stem[: -len(e)]
        err = check_stem(stem)
        if err:
            problems.append(f"組合 {k + 1}：{err}")
        elif any(f"{stem}{e}" in planned for e in exts):
            problems.append(f"組合 {k + 1}：檔名「{stem}」跟前面的組合重複")
        elif any(f"{stem}{e}" in existing for e in exts):
            problems.append(f"組合 {k + 1}：資料夾裡已經有「{stem}」")
        stems.append(stem)
        planned |= {f"{stem}{e}" for e in exts}
    return stems, problems


_P_LABEL = re.compile(r"^p(\d+)$")


def is_p_label(label: str) -> bool:
    return bool(_P_LABEL.match(label or ""))


def p_number(label: str) -> int:
    m = _P_LABEL.match(label or "")
    return int(m.group(1)) if m else 0
