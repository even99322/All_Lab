"""離線回放（M1）：讀 labcontrol-nc/1 或 Labber HDF5，逐條分析，輸出 JSONL / CSV / NPZ。

    python -m labcontrol.analysis.ep.replay 量測.nc [--bg 背景.nc] [--channel S21] [--height H0]
                                          [--window 5.019e9 5.021e9] [--audit] [--out 資料夾]

只讀檔、不碰儀器（RT-06）。輸出：
    results.jsonl   每條 trace 一行 FitResult（複數 {real, imag}；NaN → null）
    results.csv     欄名含單位
    fits.npz        頻率、正規化複數資料、擬合曲線（可完整重現）
    run.json        輸入檔雜湊、設定、程式版本
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from . import io as epio
from .audit import run_audit
from .config import EPConfig
from .pipeline import analyze_frame
from .result import dumps, write_csv
from .tracking import Tracker


def replay(path: Path, bg_path: Optional[Path] = None, channel: Optional[str] = None, height_id: str = "",
           cfg: Optional[EPConfig] = None, audit: bool = False, out: Optional[Path] = None,
           limit: Optional[int] = None, progress=None) -> Dict[str, Any]:
    cfg = cfg or EPConfig()
    frames, info = epio.read_any(path, channel)
    bg = epio.read_background(bg_path, channel) if bg_path else None
    if height_id:
        frames = [fr.with_changes(height_id=height_id) for fr in frames]
    if limit:
        frames = frames[:limit]
    results: List[Dict[str, Any]] = []
    tr = Tracker()
    for k, fr in enumerate(frames):
        r = analyze_frame(fr, bg, cfg)
        if audit and r["state"] in ("DOUBLE_ZERO_CANDIDATE", "REAL_ZERO_CANDIDATE", "TRACKING"):
            a = run_audit(fr, r, bg, cfg)
            r = analyze_frame(fr, bg, cfg, audit=a)
        results.append(r)
        tr.add(r)
        if progress:
            progress(k + 1, len(frames), r)
    summary = {"input": info, "background": bg.source if bg else None, "config": cfg.as_dict(),
               "config_hash": cfg.hash(), "n": len(results), "tracking": tr.summary(),
               "states": {s: sum(1 for r in results if r["state"] == s) for s in sorted({r["state"] for r in results})}}
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "results.jsonl", "w", encoding="utf-8") as fh:
            for r in results:
                fh.write(dumps(r) + "\n")
        write_csv(out / "results.csv", results)
        plots = [r.get("_plot") for r in results]
        np.savez_compressed(out / "fits.npz", **{f"{k}_{key}": v for k, p in enumerate(plots) if p
                                                 for key, v in p.items() if key in ("f_Hz", "S", "fit")})
        (out / "run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    summary["results"] = results
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="EP / CPAEP 離線回放（只讀檔）")
    ap.add_argument("file", type=Path)
    ap.add_argument("--bg", type=Path)
    ap.add_argument("--channel")
    ap.add_argument("--height", default="")
    ap.add_argument("--window", nargs=2, type=float, metavar=("F_LO_HZ", "F_HI_HZ"))
    ap.add_argument("--eps-gap", type=float, help="εΔ（Hz）")
    ap.add_argument("--eps-imag", type=float, help="εη（Hz）")
    ap.add_argument("--audit", action="store_true", help="每條再做窗口敏感度校驗（慢）")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", type=Path, default=Path("ep_replay"))
    a = ap.parse_args(argv)
    cfg = EPConfig()
    if a.window:
        cfg = dataclasses.replace(cfg, window_Hz=tuple(a.window))
    if a.eps_gap:
        cfg = dataclasses.replace(cfg, eps_gap_Hz=a.eps_gap)
    if a.eps_imag:
        cfg = dataclasses.replace(cfg, eps_imag_Hz=a.eps_imag)

    def prog(k, n, r):
        print(f"\r{k}/{n} {r['state']:<22}", end="", file=sys.stderr)

    s = replay(a.file, a.bg, a.channel, a.height, cfg, a.audit, a.out, a.limit, prog)
    print(file=sys.stderr)
    print(json.dumps({k: v for k, v in s.items() if k != "results"}, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
