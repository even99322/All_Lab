"""CLI (spec §9).  Runs entirely offline on local files.

    python -m app.analysis.yig_fitting.cpaep.run --data <file|folder> --out results/ \\
        --section quartic|map|merging|all [--reference bg.nc | --normalisation already|wings]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from .config import CPAEPConfig  # noqa: E402
from .pipeline import run_analysis  # noqa: E402
from .preprocess import Calibration, load_dataset  # noqa: E402
from .report import PDF_NAME, export  # noqa: E402

SUFFIXES = {".nc", ".hdf5", ".h5"}


def _printer():
    """Print each stage message with the overall percentage."""
    def show(message, fraction):
        if message:
            print(f"   [{fraction * 100:5.1f}%] {message}", flush=True)
    return show


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="EP 擬合與判斷")
    ap.add_argument("--data", required=True, help="資料檔或資料夾")
    ap.add_argument("--out", required=True, help="輸出資料夾")
    ap.add_argument("--section", default="quartic", choices=["quartic", "map", "merging", "all"])
    ap.add_argument("--reference", help="參考線檔（兩顆 YIG 都失諧）；給了就用 S/S_ref")
    ap.add_argument("--normalisation", choices=["reference", "already", "wings"],
                    help="預設：有 --reference 用 reference；檔名含 debg 用 already；否則 wings")
    ap.add_argument("--channel", help="VNA 通道名稱（預設第一個複數頻率通道）")
    ap.add_argument("--entry", type=int, help="指定掃描（從 1 開始）；預設自動選擇")
    ap.add_argument("--c", type=float, help="電流→頻率斜率 c（MHz / 掃描單位）")
    ap.add_argument("--f-off", type=float, help="電流→頻率截距 f_off（MHz）")
    ap.add_argument("--bootstrap", type=int, help="§4 bootstrap 次數（預設 1000）")
    ap.add_argument("--map-bootstrap", type=int, help="§5 bootstrap 次數（預設 30）")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--geometry", choices=["auto", "LR", "LA"], help="預期配置：LR=CPAEP、LA=RSMEP（預設 auto）")
    args = ap.parse_args(argv)

    cfg = CPAEPConfig()
    changes = {k: v for k, v in (("bootstrap", args.bootstrap), ("map_bootstrap", args.map_bootstrap),
                                 ("seed", args.seed), ("expected_geometry", args.geometry)) if v is not None}
    cfg = cfg.with_changes(**changes)
    sections = ("quartic", "merging", "map") if args.section == "all" else (
        ("quartic", args.section) if args.section != "quartic" else ("quartic",))
    calibration = None
    if (args.c is None) != (args.f_off is None):
        ap.error("--c 與 --f-off 要一起給")
    if args.c is not None:
        calibration = Calibration(args.c, args.f_off, source="使用者輸入")
    reference = load_dataset(args.reference, args.channel) if args.reference else None

    data = Path(args.data)
    files = sorted(p for p in data.rglob("*") if p.suffix.lower() in SUFFIXES) if data.is_dir() else [data]
    if reference is not None:
        files = [p for p in files if p.resolve() != Path(args.reference).resolve()]
    out_root = Path(args.out)
    status = 0
    for path in files:
        mode = args.normalisation or ("reference" if reference else "already" if "debg" in path.stem.lower() else "wings")
        target = out_root / path.stem if len(files) > 1 else out_root
        print(f"== {path.name}  [{mode}]")
        try:
            ds = load_dataset(str(path), args.channel)
            bundle = run_analysis(ds, cfg, normalisation=mode, reference=reference,
                                  entry=None if args.entry is None else args.entry - 1,
                                  sections=sections, calibration=calibration,
                                  progress=_printer())
            target = export(bundle, target)
        except Exception as error:  # report and continue with the next file
            print(f"   失敗：{error}")
            status = 1
            continue
        q = bundle.quartic
        print(f"   §4: {q.overall if q else '—'}   §5: {bundle.map.overall if bundle.map else bundle.errors.get('map', '—')}")
        print(f"   → {target / PDF_NAME}")
    return status


if __name__ == "__main__":
    sys.exit(main())
