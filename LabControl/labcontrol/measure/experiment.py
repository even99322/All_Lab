"""Experiment：把一份實驗 YAML 組裝成可執行的 Runner，並處理輸出路徑與匯出。

前端（CLI / Qt / web）的標準流程：
    exp = Experiment.from_file("LAB/experiments/dc_vna_sweep.yaml", station)
    out = exp.plan_output()                    # 今日資料夾、檔名、raw 路徑
    runner = exp.create_runner(out)
    runner.start()  (或 runner.run())
    ... 量測結束 ...
    if exp.needs_review(ds):  → 前端開 QC 視窗讓使用者挑選 → exp.export(ds, out)
    else:                     → exp.export(ds, out)
"""
from __future__ import annotations

import copy
import dataclasses
import os
import datetime as _dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.config import load_config
from ..core.errors import ConfigError
from ..core.registry import PROCEDURES, WRITERS
from ..core.station import Station
from ..data.dataset import Dataset
from ..data.naming import (data_root, day_folder, folder_pattern, project_folder, project_markers,  # noqa: F401
                           stale_date_in_filename, unique_filename, write_markers)
from ..data.writers.hdf5_native import HDF5Writer
from ..settings import setting
from .hooks import build_hook
from .runner import RunOptions, Runner
from .segments import SegmentExportHook, segment_dataset, segment_key, segment_label
from .sweep import SweepPlan


@dataclass
class OutputPlan:
    folder: Path
    file_name: str
    collision: str = "underscore"
    raw_path: Optional[Path] = None
    exporters: List[Dict[str, Any]] = field(default_factory=list)
    date_warning: Optional[Tuple[str, str, str]] = None   # (檔名日期, 今天, 建議檔名)；由前端決定是否採用
    split_pattern: str = "{stem}_{label}"                 # 分檔檔名；label 例如 100350mA、p2（1.0.2 起）
    label_style: str = "nodot"                            # 檔名數值：nodot（100350）| plain（100.35）| p（100p35）
    exported: Dict[tuple, List[Path]] = field(default_factory=dict)   # 已匯出的段落 → 檔案
    dirty: set = field(default_factory=set)                           # 回溯後需重新匯出的段落
    split_by: List[str] = field(default_factory=list)                 # 這個輸出的分檔軸（最外面幾層）
    extras: List["OutputPlan"] = field(default_factory=list)          # 其他 Data 方塊（output.extra）
    main_files: List[Path] = field(default_factory=list)              # 不分檔時存好的檔（去背用）
    project_dirs: List[Tuple[Path, Dict[str, Any]]] = field(default_factory=list)   # 1.0.10：專案 / 子專案資料夾標記


def split_name(pattern: str, stem: str, index: int, label: str) -> str:
    """分檔檔名：{stem} / {name}（檔名主體）、{label}（100350mA、p2）、{index:03d}、{n}（第幾個，1 起）。"""
    try:
        return (pattern or "{stem}_{label}").format(stem=stem, name=stem, label=label, index=index + 1, n=index + 1)
    except (KeyError, IndexError, ValueError):
        return f"{stem}_{label}"


def raw_backup() -> bool:
    """量測時要不要另存 _raw/<檔名>_<時間>.lm.h5（0.0.28 起預設不要）。
    舊的 settings.yaml 裡的 data.raw 不再看（以前預設檔寫的是 true）；要的話設 data.raw_backup: true。"""
    return bool(setting("data.raw_backup", False))


class Experiment:
    def __init__(self, station: Station, config: Dict[str, Any]) -> None:
        self.station = station
        self.skip_post = False                 # True：主量測之後的背景量測不做了（關閉程式）
        self.post_runner = None                # 正在量背景的 Runner
        self.config = copy.deepcopy(config)
        self.name = self.config.get("name", "experiment")
        proc_cfg = dict(self.config.get("procedure") or {})
        ptype = proc_cfg.pop("type", None)
        if not ptype:
            raise ConfigError("experiment 缺少 procedure.type")
        self.procedure = PROCEDURES.get(ptype)(station, proc_cfg, setup=self.config.get("setup"))
        self.plan = SweepPlan.from_config(self.config.get("sweep") or [], snake=bool(self.config.get("snake", False)))
        self.options = RunOptions.from_config(self.config.get("run"))
        self.hook_configs = list(self.config.get("hooks") or [])
        self.output_cfg = dict(self.config.get("output") or {})
        self.split_by: List[str] = list(self.output_cfg.get("split_by") or [])
        self.extra_cfg: List[Dict[str, Any]] = [dict(e) for e in self.output_cfg.get("extra") or []]
        for by in [self.split_by] + [list(e.get("split_by") or []) for e in self.extra_cfg]:
            outer = [a.name for a in self.plan.axes[:len(by)]]
            if by and outer != by:
                raise ConfigError(f"output.split_by 必須是最外層的連續掃描軸（依序 {outer}），目前是 {by}")
        self._segment_hooks: Dict[int, SegmentExportHook] = {}

    @classmethod
    def from_file(cls, path: str | Path, station: Station) -> "Experiment":
        return cls(station, load_config(path))

    # ---- 輸出 -------------------------------------------------------------------
    def plan_output(self, now: Optional[_dt.datetime] = None, file_name: Optional[str] = None,
                    root: Optional[str] = None) -> OutputPlan:
        now = now or _dt.datetime.now()
        o = self.output_cfg
        # 優先順序：呼叫參數 > 實驗 output: > settings.yaml data:
        root = data_root(root or o.get("root"))
        proj = self.output_project()
        folder = day_folder(root, folder_pattern(o.get("folder_pattern")), now, project_folder({**o, "lab_project": proj}))
        fname = file_name or o.get("file_name") or f"{self.name}.hdf5"
        raw = None
        if o.get("raw", raw_backup()):
            raw = folder / setting("data.raw_folder", "_raw") / f"{Path(fname).stem}_{now:%H%M%S}.lm.h5"
        exporters = [dict(e) for e in o.get("export", [])]
        pattern = o.get("split_pattern") or setting("data.split_pattern", "{stem}_{label}")
        style = o.get("label_style") or setting("data.label_style", "nodot")
        plan = OutputPlan(folder=folder, file_name=fname,
                          collision=o.get("collision") or setting("data.collision", "underscore"),
                          raw_path=raw, exporters=exporters, date_warning=stale_date_in_filename(fname, now),
                          split_pattern=pattern, label_style=style, split_by=list(self.split_by))
        if folder_pattern(o.get("folder_pattern")).startswith("{project}") and proj and not o.get("project_folder"):
            plan.project_dirs = project_markers(root, proj)
        for e in self.extra_cfg:
            plan.extras.append(OutputPlan(folder=folder, file_name=e.get("file_name") or f"{Path(fname).stem}_2.hdf5",
                                          collision=e.get("collision") or plan.collision,
                                          exporters=[dict(x) for x in e.get("export", [])],
                                          split_pattern=e.get("split_pattern") or pattern,
                                          label_style=e.get("label_style") or style,
                                          split_by=list(e.get("split_by") or [])))
        if plan.date_warning:
            old, today, suggest = plan.date_warning
            self.station.bus.log(f"📝 檔名日期 {old} 不是今天 {today}（建議：{suggest}）", "warning")
        return plan

    # ---- 執行 -------------------------------------------------------------------
    def saves_data(self) -> bool:
        """1.0.41：模擬模式量到的是假數據，預設不存檔（settings data.save_when_simulated: true 才存）。"""
        return not getattr(self.station, "simulate", False) or bool(setting("data.save_when_simulated", False))

    def _log_no_save(self) -> None:
        self.station.bus.log("🧪 模擬模式：數據不存檔（假數據，不寫進資料夾）", "info")

    def create_runner(self, output: Optional[OutputPlan] = None, **option_overrides: Any) -> Runner:
        opts = dataclasses.replace(self.options, **option_overrides)
        if output is not None and not self.saves_data():
            output = None                      # 模擬模式：不逐點備份、不分段存檔
        writers = [HDF5Writer(output.raw_path)] if (output and output.raw_path) else []
        meta = {"experiment": {k: v for k, v in self.config.items() if not k.startswith("_")}}
        if self.config.get("manual"):
            meta["manual"] = copy.deepcopy(self.config["manual"])      # 1.0.45：手動參數（人工步驟的實際值也加進來）
        if output:
            meta["output"] = {"folder": str(output.folder), "file_name": output.file_name}
        hooks = [build_hook(h) for h in self.hook_configs]
        self._segment_hooks = {}
        if output is not None:
            for plan in [output, *output.extras]:
                if plan.split_by and plan.exporters:
                    h = SegmentExportHook(self, plan)
                    self._segment_hooks[id(plan)] = h
                    hooks.append(h)
        return Runner(self.station, self.procedure, self.plan, options=opts, hooks=hooks, writers=writers,
                      name=self.name, metadata=meta)

    def output_project(self) -> Dict[str, str]:
        """這次量測屬於論文庫的哪個專案：{"id", "name"}（檔案設置的「論文庫專案」）；沒有 → {}。"""
        p = (self.config.get("output") or {}).get("lab_project") or {}
        if not (isinstance(p, dict) and p.get("id")):
            return {}
        out: Dict[str, Any] = {"id": str(p.get("id") or ""), "name": str(p.get("name") or "")}
        if isinstance(p.get("path"), list) and len(p["path"]) > 1:        # 1.0.10：子專案（上層的名稱與 id）
            out["path"] = [str(x) for x in p["path"]]
            if isinstance(p.get("path_ids"), list):
                out["path_ids"] = [str(x) for x in p["path_ids"]]
        return out

    def output_tags(self) -> List[str]:
        """這次量測的標籤（檔案設置的標籤 = 平台共用標籤；.nc 檔也寫同樣的 tags）。"""
        out = self.config.get("output") or {}
        tags: List[str] = list(out.get("tags") or [])
        for e in out.get("export") or []:
            tags += list(e.get("tags") or []) if isinstance(e, dict) else []
        for x in out.get("extra") or []:
            for e in x.get("export") or []:
                tags += list(e.get("tags") or []) if isinstance(e, dict) else []
        return [str(t) for t in dict.fromkeys(tags) if str(t).strip()]

    @staticmethod
    def needs_review(dataset: Optional[Dataset]) -> bool:
        return bool(dataset and dataset.retained)

    def export(self, dataset: Dataset, output: OutputPlan, notebook: bool = True) -> List[Path]:
        """依 output.export 設定匯出（同名檔在此時才決定遞增編號，與舊版相同）。
        notebook：存完後在 Hub 的實驗記錄自動新增一筆（1.0.31；背景量測不另外記）。"""
        if not self.saves_data():
            self._log_no_save()
            return []
        if not len(dataset):
            self.station.bus.log("⚠️ 無有效量測數據，取消存檔", "warning")
            return []
        output.folder.mkdir(parents=True, exist_ok=True)
        write_markers(output.project_dirs)
        paths: List[Path] = []
        for plan in [output, *output.extras]:
            paths.extend(self._export_plan(dataset, plan))
        paths.extend(self.run_post_stages(dataset, output))
        if notebook:
            try:
                from ..integrations.notebook import post_run

                post_run(self, dataset, paths)
            except Exception:  # noqa: BLE001
                pass
        return paths

    # ---- QC 進階：多組合匯出 ---------------------------------------------------------
    def plan_combination_names(self, dataset: Dataset, output: OutputPlan, plan) -> Tuple[List[str], List[str]]:
        """不分檔時每個組合的檔名主體與問題（QC 視窗預覽、匯出前檢查共用）。分檔時回傳 ([], [])。"""
        from .combinations import plan_stems

        if output.split_by:
            return [], []
        exts = [WRITERS.get(e["type"]).extension for e in output.exporters if WRITERS.get(e["type"])]
        return plan_stems(output.folder, output.file_name, exts, plan, dataset)

    def export_combinations(self, dataset: Dataset, output: OutputPlan, plan, notebook: bool = True) -> List[Path]:
        """每個組合一個檔（只有保留多筆的點用的筆不同，其他完全一樣）。沒有組合 → 一般匯出。

        * 背景量測只在第一個組合時做一次；之後的組合用同一個背景去背（不會再動儀器）。
        * 實驗記錄（notebook）整次只記一筆。
        * 匯出完把每個點的選擇還原成匯出前的樣子。
        """
        from .combinations import apply_row, combination_info, full_row

        rows = list(getattr(plan, "rows", None) or [])
        if not self.saves_data():
            self._log_no_save()
            return []
        if not rows:
            return self.export(dataset, output, notebook=notebook)
        if not len(dataset):
            self.station.bus.log("⚠️ 無有效量測數據，取消存檔", "warning")
            return []
        rows = [full_row(dataset, r, rows[0]) for r in rows]
        original = {r.index: r.selected for r in dataset.records}
        self._last_background = None
        paths: List[Path] = []
        try:
            if output.split_by:
                apply_row(dataset, rows[0])
                dataset.metadata["qc_combination"] = combination_info(dataset, rows[0], 1, len(rows))
                paths.extend(self.export(dataset, output, notebook=False))
                paths.extend(self._export_segment_variants(dataset, output, rows))
            else:
                stems, problems = self.plan_combination_names(dataset, output, plan)
                if problems:
                    raise ConfigError("多組合匯出的檔名有問題：\n" + "\n".join(problems))
                output.folder.mkdir(parents=True, exist_ok=True)
                write_markers(output.project_dirs)
                debg = self.config.get("debg")
                for k, (row, stem) in enumerate(zip(rows, stems)):
                    apply_row(dataset, row)
                    dataset.metadata["qc_combination"] = combination_info(dataset, row, k + 1, len(rows))
                    out_k = dataclasses.replace(output, file_name=stem + Path(output.file_name).suffix,
                                                collision="overwrite", main_files=[], exported={}, dirty=set())
                    for p in [out_k, *output.extras]:
                        paths.extend(self._export_plan(dataset, p))
                    if k == 0:
                        paths.extend(self.run_post_stages(dataset, out_k))
                    elif debg and self._last_background is not None:
                        try:
                            paths.extend(self.export_debackground(dataset, self._last_background, out_k, debg))
                        except Exception as e:  # noqa: BLE001
                            self.station.bus.log(f"❌ 組合 {k + 1} 去背失敗：{e}", "error")
                    self.station.bus.log(f"✅ 組合 {k + 1} / {len(rows)}：{stem}")
        finally:
            dataset.metadata.pop("qc_combination", None)
            for r in dataset.records:
                if r.index in original:
                    r.selected = original[r.index]
        if notebook:
            try:
                from ..integrations.notebook import post_run

                post_run(self, dataset, paths)
            except Exception:  # noqa: BLE001
                pass
        return paths

    def _export_segment_variants(self, dataset: Dataset, output: OutputPlan, rows) -> List[Path]:
        """分檔：每一段只看段內保留多筆的點；與第一個組合不同的變化另外存檔，命名接在後面：
        p 編號 → 接在最後一段後面（p6、p7…）；數值標籤 → 同標籤加編號（A_53mA_2…）。"""
        from ..analysis.debackground import debackground_dataset
        from .combinations import apply_row, combination_info, is_p_label, multi_records, p_number

        multi = {r.index for r in multi_records(dataset)}
        axes = [a.spec() for a in self.plan.axes]
        keys = list(dict.fromkeys(segment_key(output.split_by, r, self.plan) for r in dataset.records))
        labels = {key: segment_label(axes, output.split_by, key, by_index=True, style=output.label_style)
                  for key in keys}
        next_p = max([p_number(lab) for _i, lab in labels.values()] + [0]) + 1
        stem = Path(output.file_name).stem
        writers = []
        for e in output.exporters:
            e = dict(e)
            cls = WRITERS.get(e.pop("type"))
            writers.append((cls, e))
        exts = [cls.extension for cls, _e in writers]
        debg = self.config.get("debg")
        bg = getattr(self, "_last_background", None)
        paths: List[Path] = []
        for key in keys:
            seg_idx = [r.index for r in dataset.records if r.index in multi
                       and segment_key(output.split_by, r, self.plan) == key]
            if not seg_idx:
                continue
            variants: List[tuple] = []
            for row in rows:
                t = tuple(row[i] for i in seg_idx)
                if t not in variants:
                    variants.append(t)
            index, label = labels[key]
            for vi, t in enumerate(variants[1:], start=2):
                row = dict(zip(seg_idx, t))
                apply_row(dataset, row)
                seg = segment_dataset(dataset, output.split_by, key, self.plan)
                if is_p_label(label):
                    new_label = f"p{next_p}"
                    base = split_name(output.split_pattern, stem, next_p - 1, new_label)
                    next_p += 1
                else:
                    n = vi
                    base = f"{split_name(output.split_pattern, stem, index, label)}_{n}"
                    while any((output.folder / f"{base}{x}").exists() for x in exts):
                        n += 1
                        base = f"{split_name(output.split_pattern, stem, index, label)}_{n}"
                seg.metadata["qc_combination"] = combination_info(dataset, row, vi, len(variants),
                                                                  segment=label, variant_of=split_name(
                                                                      output.split_pattern, stem, index, label))
                for cls, e in writers:
                    path = output.folder / f"{base}{cls.extension}"
                    cls(**e).export(seg, path)
                    paths.append(path)
                    self.station.bus.log(f"✅ 已存檔（{label} 的第 {vi} 種組合）：{path.name}")
                    self.station.bus.publish("data.exported", path=str(path), writer=cls.registered_name,
                                             segment=key, tags=self.output_tags(), scheme=self.name,
                                             project=self.output_project().get("id", ""))
                    if debg and bg is not None:
                        try:
                            dest = Path(os.path.expandvars(os.path.expanduser(str(debg.get("dest") or "")))) \
                                if debg.get("dest") else output.folder
                            target = dest / f"{base}{debg.get('suffix') or '_debg'}{cls.extension}"
                            cls(**e).export(debackground_dataset(seg, bg), target)
                            paths.append(target)
                        except Exception as ex:  # noqa: BLE001
                            self.station.bus.log(f"❌ {base} 去背失敗：{ex}", "error")
        return paths

    # ---- 1.0.2：背景量測、去背 ------------------------------------------------------
    def run_post_stages(self, dataset: Dataset, output: OutputPlan) -> List[Path]:
        """主量測存好檔之後：依序量背景（config.post），再把主數據除以背景存成 *_debg（config.debg）。
        主量測沒有量完（中途停止）就不做。"""
        post = list(self.config.get("post") or [])
        debg = self.config.get("debg")
        if not post and not debg:
            return []
        if len(dataset) < dataset.planned_points:
            self.station.bus.log("ℹ 主量測沒有量完：不量背景、不去背", "info")
            return []
        paths: List[Path] = []
        background: Optional[Dataset] = None
        for k, cfg in enumerate(post):
            if self.skip_post:
                return paths
            self.station.bus.log(f"▶ 背景量測{'' if len(post) == 1 else f' {k + 1}'}：{cfg.get('name', '')}")
            exp = Experiment(self.station, cfg)
            exp.procedure.verify_setup = False            # 1.0.41：只在按「開始量測」時比對一次；背景量測照樣套用設定
            out = exp.plan_output(root=str(output.folder))
            out.folder = output.folder                     # 背景存在主數據旁邊
            runner = self.post_runner = exp.create_runner(out)
            ds = runner.run()
            if ds is None or not len(ds):
                self.station.bus.log("⚠ 背景量測沒有數據：不去背", "warning")
                return paths
            if len(ds) < ds.planned_points:
                self.station.bus.log("ℹ 背景量測被停止：不去背", "info")
                return paths
            paths.extend(exp.export(ds, out, notebook=False))
            background = background or ds
        self._last_background = background           # 多組合匯出：後面的組合用同一個背景去背，不再量一次
        if debg and background is not None:
            try:
                paths.extend(self.export_debackground(dataset, background, output, debg))
            except Exception as e:  # noqa: BLE001
                self.station.bus.log(f"❌ 去背失敗：{e}", "error")
        return paths

    def export_debackground(self, dataset: Dataset, background: Dataset, output: OutputPlan,
                            cfg: Dict[str, Any]) -> List[Path]:
        """主數據的每個檔 → 同名加 _debg（複數除以背景 trace，跟讀檔程式的去背一樣）。"""
        from ..analysis.debackground import debackground_dataset

        result = debackground_dataset(dataset, background)
        dest = Path(os.path.expandvars(os.path.expanduser(str(cfg.get("dest") or "")))) if cfg.get("dest") \
            else output.folder
        dest.mkdir(parents=True, exist_ok=True)
        suffix = str(cfg.get("suffix") or "_debg")
        paths: List[Path] = []
        if output.split_by:
            items = [(key, files, segment_dataset(result, output.split_by, key, self.plan))
                     for key, files in output.exported.items()]
        else:
            items = [(None, [p for p in self._main_files(output)], result)]
        for _key, files, ds in items:
            for f in files:
                f = Path(f)
                cls = next((WRITERS.get(e["type"]) for e in output.exporters
                            if WRITERS.get(e["type"]).extension == f.suffix), None)
                if cls is None:
                    continue
                e = dict(next(e for e in output.exporters if WRITERS.get(e["type"]).extension == f.suffix))
                e.pop("type")
                target = dest / unique_filename(dest, f"{f.stem}{suffix}{f.suffix}", output.collision)
                cls(**e).export(ds, target)
                self.station.bus.log(f"✅ 已去背：{target.name}")
                self.station.bus.publish("data.exported", path=str(target), writer=cls.registered_name,
                                         tags=self.output_tags(), scheme=self.name,
                                         project=self.output_project().get("id", ""))
                paths.append(target)
        return paths

    def _main_files(self, output: OutputPlan) -> List[Path]:
        return list(getattr(output, "main_files", []) or [])

    def _export_plan(self, dataset: Dataset, output: OutputPlan) -> List[Path]:
        if output.split_by:
            h = self._segment_hooks.get(id(output))
            if h is not None:
                h.finish()                          # 等背景段落匯出做完
            paths: List[Path] = []
            keys = list(dict.fromkeys(segment_key(output.split_by, r, self.plan) for r in dataset.records))
            for key in keys:
                if key in output.exported and key not in output.dirty:
                    paths.extend(output.exported[key])
                    continue
                paths.extend(self.export_segment(segment_dataset(dataset, output.split_by, key, self.plan),
                                                 output, key))
            return paths
        paths = []
        for e in output.exporters:
            e = dict(e)
            cls = WRITERS.get(e.pop("type"))
            writer = cls(**e)
            stem, ext = Path(output.file_name).stem, Path(output.file_name).suffix
            name = output.file_name if ext == writer.extension else stem + writer.extension
            name = unique_filename(output.folder, name, output.collision)
            path = writer.export(dataset, output.folder / name)
            output.main_files.append(Path(path))
            self.station.bus.log(f"✅ 已存檔：{path}")
            self.station.bus.publish("data.exported", path=str(path), writer=cls.registered_name,
                                     tags=self.output_tags(), scheme=self.name,
                                     project=self.output_project().get("id", ""))
            paths.append(path)
        return paths

    def export_segment(self, seg: Dataset, output: OutputPlan, key: tuple) -> List[Path]:
        """匯出一個段落（外圈某個值）。已匯出過的段落覆寫同一個檔名。"""
        output.folder.mkdir(parents=True, exist_ok=True)
        write_markers(output.project_dirs)
        index, label = segment_label([a.spec() for a in self.plan.axes], output.split_by or self.split_by, key,
                                     by_index=True, style=output.label_style)
        base = split_name(output.split_pattern, Path(output.file_name).stem, index, label)
        old = {p.suffix: p for p in output.exported.get(key, [])}
        paths: List[Path] = []
        for e in output.exporters:
            e = dict(e)
            cls = WRITERS.get(e.pop("type"))
            writer = cls(**e)
            path = old.get(writer.extension) or output.folder / unique_filename(
                output.folder, base + writer.extension, output.collision)
            writer.export(seg, path)
            self.station.bus.log(f"✅ 已存檔（{label}）：{path.name}")
            self.station.bus.publish("data.exported", path=str(path), writer=cls.registered_name, segment=key,
                                     tags=self.output_tags(), scheme=self.name,
                                     project=self.output_project().get("id", ""))
            paths.append(path)
        output.exported[key] = paths
        output.dirty.discard(key)
        return paths
