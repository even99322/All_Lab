"""FitResult 的 JSON / CSV 輸出（報告第 18 節）：

- 複數寫成 {"real", "imag"}（不依賴非標準 JSON complex）
- NaN / Inf 寫成 null，並在 "nonfinite" 記下欄位
- "_" 開頭的鍵（畫圖陣列）不寫進 JSON；要完整重現另存 NPZ
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List

import numpy as np


def jsonable(obj: Any, path: str = "", bad: List[str] = None) -> Any:
    bad = [] if bad is None else bad
    if isinstance(obj, dict):
        return {str(k): jsonable(v, f"{path}.{k}", bad) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v, f"{path}[{i}]", bad) for i, v in enumerate(obj)]
    if isinstance(obj, np.ndarray):
        return jsonable(obj.tolist(), path, bad)
    if isinstance(obj, (complex, np.complexfloating)):
        re, im = float(np.real(obj)), float(np.imag(obj))
        if not (math.isfinite(re) and math.isfinite(im)):
            bad.append(path)
            return None
        return {"real": re, "imag": im}
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        if not math.isfinite(v):
            bad.append(path)
            return None
        return v
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if hasattr(obj, "value") and hasattr(obj, "name"):      # Enum
        return obj.value
    return obj


def dumps(result: Dict[str, Any]) -> str:
    bad: List[str] = []
    d = jsonable(result, "", bad)
    if bad:
        d["nonfinite"] = bad
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


CSV_COLUMNS = [
    ("frame_id", "frame_id"), ("height_id", "height_id"), ("I_node_A", "I_node_A"),
    ("state", "state"), ("zero_gap_Hz", "zero_gap_Hz"), ("centroid_imag_Hz", "centroid_imag_Hz"),
    ("zero_centroid_real_Hz", None), ("zero_gap_upper_Hz", None), ("pole_gap_Hz", "pole_gap_Hz"),
    ("zero_pole_distance_Hz", "zero_pole_distance_Hz"), ("local_slope_per_Hz", "local_slope_per_Hz"),
    ("complex_rms", "complex_rms"), ("relative_rms", "relative_rms"), ("drz_rms_ratio", None),
    ("background_id", "background_id"), ("input_hash", "input_hash"), ("validity_flags", None),
]


def csv_row(r: Dict[str, Any]) -> Dict[str, Any]:
    row = {}
    for col, key in CSV_COLUMNS:
        if key:
            v = r.get(key)
        elif col == "zero_centroid_real_Hz":
            zc = r.get("zero_centroid_Hz")
            v = float(np.real(zc)) if zc is not None else None
        elif col == "zero_gap_upper_Hz":
            v = (r.get("uncertainty") or {}).get("zero_gap_upper_Hz")
        elif col == "drz_rms_ratio":
            v = ((r.get("model_comparisons") or {}).get("double_real_zero") or {}).get("rms_ratio_to_free")
        elif col == "validity_flags":
            v = ";".join(r.get("validity_flags") or [])
        row[col] = "" if v is None else v
    return row


def write_csv(path: Path, results: Iterable[Dict[str, Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=[c for c, _ in CSV_COLUMNS])
        w.writeheader()
        for r in results:
            w.writerow(csv_row(r))
