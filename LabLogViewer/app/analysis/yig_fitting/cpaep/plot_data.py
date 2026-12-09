"""Numeric companions to the figures produced by the EP analysis."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from matplotlib.collections import PathCollection
from ..report_lang import T


def _csv(archive, name, header, rows):
    with archive.open(name, "w", force_zip64=True) as member:
        with io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)


def _series(figures):
    for name, figure in figures.items():
        for panel, axes in enumerate(figure.axes, start=1):
            if axes.get_label() == "<colorbar>":
                continue
            prefix = (name, panel, axes.get_title(), axes.get_xlabel(), axes.get_ylabel())
            for index, line in enumerate(axes.lines, start=1):
                coords = "data"
                if line.get_transform() == axes.get_xaxis_transform():
                    coords = "x=data; y=axes fraction"
                elif line.get_transform() == axes.get_yaxis_transform():
                    coords = "x=axes fraction; y=data"
                label = line.get_label()
                label = "" if label.startswith("_") else label
                for x, y in line.get_xydata():
                    yield (*prefix, f"line_{index}", label, coords, x, y, "")
            for index, item in enumerate(axes.collections, start=1):
                if not isinstance(item, PathCollection):
                    continue
                offsets = np.ma.filled(item.get_offsets(), np.nan)
                values = item.get_array()
                label = item.get_label()
                label = "" if label.startswith("_") else label
                if name == "fig_complex_plane":
                    label = "zero" if index % 2 else "pole"
                color = [""] * len(offsets) if values is None else np.ma.filled(values, np.nan)
                for (x, y), c in zip(offsets, color, strict=True):
                    yield (*prefix, f"scatter_{index}", label, "data", x, y, c)


def _image_data(archive, name, figure, frequencies, sweep, unit):
    for axes in figure.axes:
        for image in axes.images:
            label = image.get_label()
            if label.startswith("_") or not label:
                label = {"data |S| (dB)": "measurement_db", "|residual| / σ": "residual_over_sigma",
                         "dips per trace": "measurement_db"}.get(axes.get_title(), "fit_db")
            array = np.ma.filled(image.get_array(), np.nan)
            if array.shape != (len(frequencies), len(sweep)):
                raise ValueError("EP 圖格大小與頻率／掃描軸不一致。")
            rows = ((frequency, *row.tolist()) for frequency, row in zip(frequencies, array, strict=True))
            _csv(archive, f"plots/{name}/{label}.csv",
                 (f"frequency_MHz / sweep ({unit})" if unit else "frequency_MHz / sweep", *sweep), rows)


def _trace_csv(archive, q):
    header = ["frequency_MHz", "normalized_power", "sigma_power"]
    columns = [q.f_mhz, q.r, q.sigma]
    if q.s is not None:
        header.extend(("normalized_S_real", "normalized_S_imag"))
        columns.extend((q.s.real, q.s.imag))
    _csv(archive, "plots/quartic_trace.csv", header, zip(*columns, strict=True))


def write_data_archive(path, bundle, figures, files):
    """Stream current result tables and plot coordinates into one PDF attachment."""
    unit = bundle.dataset.sweep_unit
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        for file in files:
            archive.write(file, file.name)
        archive.writestr(T("作圖資料說明.txt", "plot_data_readme.txt"), T(
            "圖檔中的曲線和散點在 plots/series.csv，panel 為圖內的子圖次序。\n"
            "fig_complex_plane 的 color_value 為 Δ21（MHz）。\n"
            "熱圖 CSV 第一欄為頻率（MHz），首列其他欄是各掃描值。\n"
            "二維整體擬合熱圖對應這次模型使用的頻率與掃描取樣。\n"
            "quartic_trace.csv 是本次 §4 使用的已處理 Trace。\n"
            "section_values.json 記錄電流換算、EP 位置和凹陷間距擬合的數值。\n",
            "The curves and points of the figures are in plots/series.csv; panel is the sub-plot order in a figure.\n"
            "In fig_complex_plane, color_value is Δ21 (MHz).\n"
            "In a heat-map CSV the first column is frequency (MHz); the other columns of the first row are the sweep values.\n"
            "The global 2D fit heat maps use the frequency and sweep samples of this run's model.\n"
            "quartic_trace.csv is the processed trace used by §4 in this run.\n"
            "section_values.json holds the current conversion, the EP position and the dip spacing fit.\n"))
        _csv(archive, "plots/series.csv",
             ("figure", "panel", "panel_title", "x_axis", "y_axis", "series", "label", "coordinates", "x", "y",
              "color_value"), _series(figures))
        values = {}
        if bundle.quartic:
            _trace_csv(archive, bundle.quartic)
        if bundle.map:
            m = bundle.map
            if "fig_map_fit" in figures:
                _image_data(archive, "fig_map_fit", figures["fig_map_fit"], m.data.f, m.data.current, unit)
            values["map"] = {
                "delta_ep_MHz": m.delta_ep, "sweep_ep": m.current_ep, "sweep_unit": unit,
                "nearest_entry_in_segment_1based": m.ep_entry + 1 if m.ep_entry >= 0 else None,
                "delta_at_nearest_entry_MHz": m.delta_trace, "calibration": asdict(m.calibration),
            }
        if bundle.merging:
            mg = bundle.merging
            if "fig_W_merging" in figures:
                _image_data(archive, "fig_W_merging", figures["fig_W_merging"], bundle.dataset.f_mhz, mg.current, unit)
            delta_label = "detuning_MHz" if mg.delta_is_frequency else f"sweep_offset_{unit}" if unit else "sweep_offset"
            dips = ((index, current, delta, len(freqs), *(list(freqs) + [""] * (2 - len(freqs))), spacing)
                    for index, (current, delta, freqs, spacing) in enumerate(
                        zip(mg.current, mg.delta, mg.dips, mg.spacing, strict=True), start=1))
            _csv(archive, "plots/w_dips.csv",
                 ("entry_in_segment_1based", f"sweep_{unit}" if unit else "sweep", delta_label, "dip_count",
                  "dip1_MHz", "dip2_MHz", "spacing_MHz"), dips)
            values["merging"] = {"spacing_fit": mg.fit, "delta_is_frequency": mg.delta_is_frequency,
                                 "calibration": asdict(mg.calibration) if mg.calibration else None}
        archive.writestr("section_values.json", json.dumps(values, ensure_ascii=False, indent=2,
                         default=lambda value: value.tolist()))
