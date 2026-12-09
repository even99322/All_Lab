"""General fitting summary report (v1.1.0): one folder like the EP export, with a combined PDF.

    <output folder>/<common name or General_<data>_<time>>/
        <name>_General_擬合總報告.pdf  (or General_fit_report.pdf)
        csv/      single fit, continuous fit and global fit tables (whatever this session has)
        圖檔/ (images/)  the plots of those results

The PDF explains how the numbers were obtained (data selection, model, parameter limits, the least-squares
method, weights, how errors and statistics are computed) and then lists the results. Every page has the
fitting tool footer. Written in the report language chosen in Settings · Output.
"""

from __future__ import annotations

import math
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .report_lang import T, language, report_language

PDF_NAMES = {"zh": "General_擬合總報告.pdf", "en": "General_fit_report.pdf"}
IMAGE_DIRS = {"zh": "圖檔", "en": "images"}
CSV_DIR = "csv"


def pdf_name() -> str:
    return PDF_NAMES[language()]


def _num(value, digits=7) -> str:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{value:.{digits}g}" if math.isfinite(value) else "—"


def _value_error(value, error) -> str:
    return _num(value) if not (error is not None and math.isfinite(float(error))) else f"{_num(value)} ± {_num(error, 3)}"


# --------------------------------------------------------------------------------------------------
# collecting what this session has
# --------------------------------------------------------------------------------------------------
def available(controller) -> dict:
    """Which results exist: {"single": bool, "batch": bool, "global": bool}."""
    phase = getattr(controller, "phase", None)
    batch = getattr(controller, "batch", None)
    return {"single": bool(getattr(controller, "fit_result", None)),
            "batch": bool(batch is not None and getattr(batch, "records", None)),
            "global": bool(phase is not None and getattr(phase, "gres", None) is not None)}


def _has_phase_line(controller) -> bool:
    """A phase line was estimated (Phase / Node) even without a global fit."""
    return getattr(getattr(controller, "phase", None), "line_info", None) is not None


def _white_plots():
    """PDF reports use white plots only (the user's rule, 2026-12-04)."""
    from contextlib import nullcontext

    try:
        from app.theme import get_theme_manager

        manager = get_theme_manager()
    except Exception:  # noqa: BLE001
        manager = None
    return manager.white_export() if manager is not None and hasattr(manager, "white_export") else nullcontext()


def _write_tables(controller, csv_dir: Path, image_dir: Path, stem: str) -> dict:
    """Use the tool's own CSV writers, then move their plots into the image folder (plots on white)."""
    with _white_plots():
        return _write_tables_white(controller, csv_dir, image_dir, stem)


def _write_tables_white(controller, csv_dir: Path, image_dir: Path, stem: str) -> dict:
    have = available(controller)
    written = {}
    if have["single"]:
        meta = controller.fit_ctx["meta"]
        path = csv_dir / f"{stem}_{meta['func']}_slice{meta['idx']}.csv"
        controller.write_single_result(str(path))
        written["single"] = path
    if have["batch"]:
        meta = controller.batch.meta
        path = csv_dir / f"{stem}_{meta['func']}_batch.csv"
        controller.batch.write_export(str(path))
        written["batch"] = path
    if have["global"]:
        meta, recs = controller.phase.global_records()
        path = csv_dir / f"{stem}_{meta['func']}_global.csv"
        controller.phase.write_global(str(path), meta, recs)
        written["global"] = path
    for picture in list(csv_dir.glob("*.png")):
        shutil.move(str(picture), str(image_dir / picture.name))
    return written


# --------------------------------------------------------------------------------------------------
# the PDF
# --------------------------------------------------------------------------------------------------
def _method_pages(pages, controller, have):
    w = controller.w
    options = controller.fit_options()
    pages.page()
    pages.paragraph(T("運算邏輯與方式", "How the results are computed"), "section")
    pages.paragraph(T("1. 資料與範圍", "1. Data and range"), "sub")
    pages.paragraph(T("在選定的 S 參數、切片與頻率範圍內取複數量測 S(f)。前處理排除的點不參與擬合，報告列出排除點數。"
                      "可再加第二個頻率範圍，兩段一起擬合。",
                      "The complex data S(f) of the chosen S parameter, slice and frequency range are used. Points "
                      "excluded in Preprocessing take no part in the fit; the report lists how many. A second frequency "
                      "range can be added and both are fitted together."))
    pages.paragraph(T("2. 模型", "2. Model"), "sub")
    pages.paragraph(T("模型是使用者選的公式檔中的函數 f(f; p)。程式先用初始值試算一次，依輸出決定擬合方式："
                      "回傳複數 → 同時擬合實部與虛部（complex）；回傳 2N 個值 → 視為 [實部, 虛部]；"
                      "回傳 N 個實數 → 擬合幅度 |S|（magnitude）。",
                      "The model is the function f(f; p) of the chosen model file. It is evaluated once at the initial "
                      "values and its output decides the fit: complex output → real and imaginary parts are fitted "
                      "together (complex); 2N values → taken as [real, imaginary]; N real values → the magnitude |S| "
                      "is fitted (magnitude)."))
    try:
        rows = controller.w.table.rows()
    except Exception:  # noqa: BLE001
        rows = []
    if rows:
        pages.paragraph(T("目前參數表的初始值、上下限與固定參數（輸出當下的設定）：",
                          "Initial values, bounds and fixed parameters in the parameter table (as at export):"), "small")
        pages.table((T("參數", "Parameter"), T("單位", "Unit"), T("初始值", "Initial"), T("下限", "Lower"),
                     T("上限", "Upper"), T("固定", "Fixed")),
                    [(r.get("name", ""), r.get("unit", "") or "—", r.get("p0", ""), r.get("lo", ""), r.get("hi", ""),
                      T("是", "yes") if r.get("fixed") else "") for r in rows], (1.4, .9, 1.2, 1.2, 1.2, .7))
    pages.paragraph(T("3. 最小平方法", "3. Least squares"), "sub")
    pages.paragraph(T(f"以 SciPy curve_fit 做有界非線性最小平方：方法 {options['method']}、損失函數 {options['loss']}、"
                      f"x_scale = jac、ftol = xtol = {options['tol']:g}、最多 {options['maxfev']} 次函數呼叫。"
                      "固定的參數不參與擬合；初始值會先夾在上下限之內。",
                      f"Bounded nonlinear least squares with SciPy curve_fit: method {options['method']}, loss "
                      f"{options['loss']}, x_scale = jac, ftol = xtol = {options['tol']:g}, at most {options['maxfev']} "
                      "function calls. Fixed parameters are not fitted; initial values are first clipped into the bounds."))
    if options.get("weight"):
        pages.formula(f"σ<sub>i</sub> = |S<sub>i</sub>| + ε,  ε = {options.get('eps', 0.05):g}")
        pages.paragraph(T("共振權重開啟：殘差除以 σ，讓共振谷底（|S| 小）的點權重較大。",
                          "Resonance weighting is on: residuals are divided by σ, so points at the dip (small |S|) "
                          "weigh more."), "small")
    else:
        pages.paragraph(T("共振權重關閉：每個點權重相同。", "Resonance weighting is off: every point weighs the same."), "small")
    pages.paragraph(T("4. 誤差與統計量", "4. Errors and statistics"), "sub")
    pages.paragraph(T("參數誤差為共變異數矩陣對角線的平方根（absolute_sigma = False，已依殘差尺度調整）；"
                      "固定參數沒有誤差。",
                      "Parameter errors are the square roots of the covariance diagonal (absolute_sigma = False, so "
                      "they are scaled by the residuals); fixed parameters have none."))
    pages.formula("χ<super>2</super><sub>red</sub> = Σ r<sub>i</sub><super>2</super> / (N − p)")
    pages.paragraph(T("r 為（加權後的）殘差，N 為擬合的數值個數，p 為自由參數數。R²（dB）比較 dB 幅度，"
                      "R²（complex）比較複數值。",
                      "r are the (weighted) residuals, N the number of fitted values, p the free parameters. R² (dB) "
                      "compares the dB magnitude, R² (complex) the complex values."), "small")
    if have["batch"]:
        meta = controller.batch.meta
        from .core.batch import INIT_MODES

        init = meta.get("init_mode") or meta.get("init")
        pages.paragraph(T("5. 連續擬合", "5. Continuous fit"), "sub")
        pages.paragraph(T("對每個切片重複同樣的擬合。下一片的初始值來源："
                          f"{INIT_MODES.get(init, init) if init else '見設定'}；頻率窗可隨共振追蹤移動。",
                          "The same fit is repeated for every slice. Initial values for the next slice come from: "
                          f"{INIT_MODES.get(init, init) if init else 'see the settings'}; the frequency window can "
                          "follow the resonance."))
    if have["global"]:
        pages.paragraph(T("6. 整體連結擬合", "6. Global linked fit"), "sub")
        pages.paragraph(T("所有切片一起擬合：共用參數在所有切片取同一個值，其餘各片自己的值；"
                          "相位依延遲連結。",
                          "All slices are fitted together: shared parameters take one value for every slice, the "
                          "others their own; the phase is linked through the delay."))
        pages.formula("φ = φ<sub>ref</sub> + 2π T (f − f<sub>ref</sub>)")


def _single_pages(pages, controller, image_dir):
    meta, res = controller.fit_ctx["meta"], controller.fit_result
    names, units = controller.fit_ctx["names"], controller.fit_ctx["units"]
    pages.page()
    pages.paragraph(T("單一擬合結果", "Single fit"), "section")
    span = f"{meta['f1'] / 1e9:.6f}–{meta['f2'] / 1e9:.6f} GHz"
    if meta.get("f1b") is not None and np.isfinite(meta.get("f1b") or np.nan):
        span += f"  ∪  {meta['f1b'] / 1e9:.6f}–{meta['f2b'] / 1e9:.6f} GHz"
    pages.table((T("項目", "Item"), T("內容", "Detail")), [
        (T("模型", "Model"), f"{meta['func']}  ({meta.get('model_id', meta['func'])} / {meta.get('model_version', '—')})"),
        (T("切片", "Slice"), f"#{meta['idx']}  ({meta['axis']} = {_num(meta['axis_val'])})"),
        (T("頻率範圍", "Frequency range"), T(f"{span}（{meta['npts']} 點）", f"{span} ({meta['npts']} points)")),
        (T("前處理排除", "Excluded in preprocessing"), str(meta.get("nclean", 0))),
        (T("擬合方式", "Fit mode"), f"{res['mode']} · nfev = {res['nfev']} · {res['elapsed']:.2f} s"),
        (T("統計量", "Statistics"), f"R² (dB) = {res['r2']:.6f} · R² (complex) = {res['r2_complex']:.6f} · "
                                    f"χ²_red = {_num(res['chi2_red'], 4)}"),
    ], (1, 3.4))
    pages.table((T("參數", "Parameter"), T("單位", "Unit"), T("數值 ± 誤差", "Value ± error")),
                [(n, u or "—", _value_error(v, e) if math.isfinite(e) else f"{_num(v)}  ({T('固定', 'fixed')})")
                 for n, u, v, e in zip(names, units, res["params"], res["errors"])], (1.2, .8, 3))
    _figures(pages, image_dir, "_slice")


def _batch_pages(pages, controller, image_dir):
    meta, records = controller.batch.meta, controller.batch.records
    names = meta.get("names", [])
    ok = [r for r in records if r.get("ok")]
    pages.page(wide=True)
    pages.paragraph(T("連續擬合結果", "Continuous fit"), "section")
    pages.paragraph(T(f"{len(records)} 個切片，成功 {len(ok)} 個。完整數值在 csv 資料夾。",
                      f"{len(records)} slices, {len(ok)} succeeded. All values are in the csv folder."), "small")
    head = ["#", meta.get("axis", T("掃描值", "sweep")), "R² (dB)", "χ²_red", *names[:6]]
    rows = []
    for r in records:
        values = (["—"] * min(6, len(names)) if r.get("params") is None
                  else [_value_error(v, e) for v, e in list(zip(r["params"], r["errors"]))[:6]])
        rows.append((r["idx"], _num(r["axis_val"]), _num(r.get("r2"), 5), _num(r.get("chi2_red"), 4), *values))
    pages.table(head, rows)
    if len(names) > 6:
        pages.paragraph(T("只列出前 6 個參數；其餘在 CSV。", "Only the first 6 parameters are listed; the rest are in the CSV."),
                        "small")
    _figures(pages, image_dir, "_batch")


def _global_pages(pages, controller, image_dir):
    phase = controller.phase
    pages.page()
    pages.paragraph(T("整體連結擬合結果", "Global linked fit"), "section")
    try:
        text = phase.global_report()
    except Exception:  # noqa: BLE001
        text = ""
    for block in (text or "").split("\n\n"):
        if block.strip():
            pages.paragraph(block.strip(), "small")
    _figures(pages, image_dir, "_global")


def _figures(pages, image_dir: Path, marker: str):
    from reportlab.platypus import Image, KeepTogether

    for picture in sorted(image_dir.glob(f"*{marker}*.png")):
        image = Image(str(picture))
        scale = min(pages.width / image.imageWidth, 300 / image.imageHeight)
        image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
        pages.story.append(KeepTogether([image]))
        pages.paragraph(picture.name, "small")


def _summary(pages, controller, have):
    from app import __version__

    data = controller.data or {}
    pages.paragraph(T("General 擬合總報告", "General fit report"), "title")
    pages.paragraph(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  ·  LabLogViewer {__version__}", "small")
    w = controller.w
    pages.table((T("量測資料", "Measurement"), T("設定", "Settings")), [
        (T("資料", "Data"), str(data.get("path", "—"))),
        (T("S 參數", "S parameter"), w.cmb_s.currentText() or "—"),
        (T("模型", "Model"), w.cmb_func.currentText() or "—"),
    ], (1, 3.9))
    pages.paragraph(T("本報告包含", "This report contains"), "section")
    label = {"single": T("單一擬合", "Single fit"), "batch": T("連續擬合", "Continuous fit"),
             "global": T("整體連結擬合", "Global linked fit")}
    pages.table((T("步驟", "Step"), T("結果", "Result")),
                [(label[key], T("有", "included") if on else T("這次沒有結果", "no result this session"))
                 for key, on in have.items()], (1, 3))


def write_pdf(controller, target: Path, image_dir: Path, have: dict) -> None:
    from .cpaep.pdf_report import _Pages

    pages = _Pages(target, image_dir, {}, title=T("General 擬合總報告", "General fit report"))
    _summary(pages, controller, have)
    _method_pages(pages, controller, have)
    if have["single"]:
        _single_pages(pages, controller, image_dir)
    if have["batch"]:
        _batch_pages(pages, controller, image_dir)
    if have["global"]:
        _global_pages(pages, controller, image_dir)
    from .cpaep.pdf_report import faq_pages
    from .faq import continuous_faq, general_faq, phase_faq

    faq_pages(pages, general_faq() + (continuous_faq() if have.get("batch") else [])
              + (phase_faq() if have.get("global") or _has_phase_line(controller) else []))                    # v1.1.0: the questions people ask
    pages.doc.build(pages.story)


# --------------------------------------------------------------------------------------------------
def export_general_report(controller, out_root, language_code="zh", common_name="") -> Path:
    """Write the folder and its summary PDF; returns the folder."""
    from .core.paths import safe_stem
    from .cpaep.report import add_prefix, clean_prefix, prefixed

    have = available(controller)
    if not any(have.values()):
        raise ValueError(T("還沒有任何擬合結果可以輸出。", "There are no fit results to export yet."))
    common = clean_prefix(common_name)
    root = Path(out_root)
    root.mkdir(parents=True, exist_ok=True)
    stem = safe_stem(str((controller.data or {}).get("path", "data")))
    with report_language(language_code):
        folder = root / (common or f"General_{stem}_{time.strftime('%Y%m%d-%H%M%S')}")
        with TemporaryDirectory(prefix=".general-report-", dir=root) as directory:
            payload = Path(directory) / "results"
            csv_dir, image_dir = payload / CSV_DIR, payload / IMAGE_DIRS[language()]
            csv_dir.mkdir(parents=True)
            image_dir.mkdir()
            _write_tables(controller, csv_dir, image_dir, stem)
            add_prefix(payload, common)                   # the PDF then names the files as they are kept
            write_pdf(controller, payload / prefixed(pdf_name(), common), image_dir, have)
            target = folder
            index = 2
            while target.exists():
                target = folder.with_name(f"{folder.name}_{index}")
                index += 1
            payload.rename(target)
    return target
