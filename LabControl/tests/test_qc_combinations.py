"""QC 進階多組合匯出、五種命名、分檔接續命名、QC 顯示（Transform / y² / 公式）、流程圖預覽。
全部用模擬儀器（sim）或純邏輯，不連任何實機。"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from labcontrol.data.dataset import AxisSpec, ChannelSpec, Dataset, PointRecord
from labcontrol.measure.combinations import (CombinationPlan, duplicate_rows, full_row, next_sequential, picks_text,
                                             plan_stems, point_numbers)


def _fake_ds(n_points=4, shots=5) -> Dataset:
    ax = AxisSpec("I", "pair.level", "A", np.arange(n_points) * 1e-3, "mA", 1e3)
    ch = ChannelSpec("S21", vector=True, complex=True, x_name="Frequency", x_unit="Hz",
                     x_values=np.linspace(5e9, 5.01e9, 11))
    ds = Dataset("t", [ax], [ch])
    for i in range(n_points):
        multi = i in (1, 3)
        k = shots if multi else 1
        ds.add(PointRecord(i, {"I": i * 1e-3}, [{"S21": np.full(11, i + 10 * j + 0j)} for j in range(k)],
                           selected=k - 1, retained=multi))
    return ds


# ---- 命名（純邏輯）----------------------------------------------------------------------
def test_sequential_continues_after_existing_numbers(tmp_path):
    for name in ("A.nc", "A_1.nc", "A_2.nc"):
        (tmp_path / name).touch()
    ds = _fake_ds()
    plan = CombinationPlan(rows=[{1: 0, 3: 0}, {1: 1, 3: 0}, {1: 2, 3: 0}, {1: 3, 3: 0}])
    stems, problems = plan_stems(tmp_path, "A.nc", [".nc"], plan, ds)
    assert problems == [] and stems == ["A_3", "A_4", "A_5", "A_6"]


def test_sequential_starts_with_plain_name_in_empty_folder(tmp_path):
    assert next_sequential(set(), "A", [".nc"]) == "A"
    stems, _ = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=[{1: 0}, {1: 1}, {1: 2}]), _fake_ds())
    assert stems == ["A", "A_2", "A_3"]                                     # 1.0.36：跳過 _1


def test_other_naming_modes(tmp_path):
    ds = _fake_ds()
    rows = [{1: 3, 3: 1}, {1: 3, 3: 4}]
    nums = point_numbers(ds)
    assert nums == {1: 1, 3: 2} and picks_text(rows[0], nums) == "點1第4筆_點2第2筆"
    (tmp_path / "A_10.nc").touch()
    s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="start", start=10), ds)
    assert p == [] and s == ["A_11", "A_12"]                      # 已存在的號碼跳過
    s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="picks"), ds)
    assert s == ["A_點1第4筆_點2第2筆", "A_點1第4筆_點2第5筆"]
    s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="template", template="{date}_{name}_v{n}"),
                      ds, today=dt.date(2026, 12, 1))
    assert s == ["20261201_A_v1", "20261201_A_v2"]
    s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="custom", names=["x1.nc", "x2"]), ds)
    assert p == [] and s == ["x1", "x2"]


def test_naming_problems_are_reported_not_written(tmp_path):
    ds = _fake_ds()
    rows = [{1: 0}, {1: 1}]
    (tmp_path / "taken.nc").touch()
    _s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="custom", names=["taken", "a/b"]), ds)
    assert any("已經有" in x for x in p) and any("不能用在檔名" in x for x in p)
    _s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="template", template="{bogus}"), ds)
    assert any("不認得" in x for x in p)
    _s, p = plan_stems(tmp_path, "A.nc", [".nc"], CombinationPlan(rows=rows, mode="custom", names=["same", "same"]), ds)
    assert any("重複" in x for x in p)


def test_rows_fill_and_duplicates():
    ds = _fake_ds()
    assert full_row(ds, {1: 2}) == {1: 2, 3: 4}                   # 沒寫的點用目前的選擇（最後一筆）
    assert duplicate_rows([{1: 0}, {1: 1}, {1: 0}]) == [2]


# ---- 流程圖預覽（純邏輯）--------------------------------------------------------------
def test_preview_steps_nested_loops_and_fast_forward():
    from labcontrol.scheme.graph import SchemeGraph
    from labcontrol.scheme.model import Block
    from labcontrol.scheme.preview import iterations, preview_steps

    assert iterations(3) == [0, 1, 2] and iterations(10) == [0, 1, 2, None, 9]
    a = Block("set", target="magnet_A", mode="sweep", start=0, stop=2, points=3, unit="mA")
    b = Block("set", target="magnet_B", mode="sweep", start=0, stop=9, points=10, unit="mA")
    vna = Block("measure", instrument="VNA1")
    b.children = [vna]
    a.children = [b]
    g = SchemeGraph.from_blocks([a, Block("save")])
    steps = preview_steps(g)
    assert steps[0].node == "start" and steps[-1].node == "end"
    measures = [s for s in steps if s.node == vna.id]
    assert len(measures) == 3 * 4                                # 外圈 3 圈 × 內圈播 4 圈（3 + 最後 1）
    ff = [s for s in steps if s.skipped]
    assert len(ff) == 3 and ff[0].skipped[1:] == (4, 9)
    assert any(s.counters.get(b.id) == (10, 10) for s in measures)   # 計數器顯示真實圈數
    assert steps[-2].node == g.links[(a.id, "next")]                 # 外圈做完才走「完成後」


# ---- 公式（與讀檔程式同一套）-----------------------------------------------------------
def test_formula_spellings_match():
    from labcontrol.analysis.formula import FormulaError, apply_formulas

    x, y = np.array([1e9, 2e9]), np.array([0.1, 0.01])
    for fx, fy in (("x/1e9", "20*log10(y)"), (r"\frac{x}{10^9}", "20log10(y)"), ("x/10^9", "20*np.log10(y)")):
        ox, oy = apply_formulas(x, y, fx, fy)
        np.testing.assert_allclose(ox, [1, 2])
        np.testing.assert_allclose(oy, [-20, -40])
    with pytest.raises(FormulaError):
        apply_formulas(x, y, "", "__import__('os')")


# ---- 匯出（模擬儀器，不連實機）---------------------------------------------------------
def test_export_combinations_writes_one_file_per_combination(station, tmp_path):
    from labcontrol.data.readers import open_dataset
    from labcontrol.measure import Experiment

    from .conftest import experiment_cfg

    station.sim_time_scale = 0.0
    exp = Experiment(station, experiment_cfg(stop=158.602, repeat_shots=3))
    out = exp.plan_output(root=tmp_path)
    ds = exp.create_runner(out).run()
    recs = [r for r in ds.records if r.retained and len(r.shots) > 1]
    assert len(recs) >= 2
    a, b = recs[0].index, recs[1].index
    plan = CombinationPlan(rows=[{a: 0, b: 0}, {a: 1, b: 0}, {a: 2, b: 0}])
    before = {r.index: r.selected for r in ds.records}
    paths = exp.export_combinations(ds, out, plan, notebook=False)
    names = [p.name for p in paths]
    assert names == ["0929 test.h5", "0929 test_2.h5", "0929 test_3.h5"]
    assert {r.index: r.selected for r in ds.records} == before          # 選擇還原
    files = [open_dataset(p) for p in paths]
    rec_of = lambda d, idx: next(r for r in d.records if r.index == idx)  # noqa: E731
    for k, f in enumerate(files):
        np.testing.assert_array_equal(np.asarray(rec_of(f, a).data["S21"]), np.asarray(recs[0].shots[k]["S21"]))
        np.testing.assert_array_equal(np.asarray(rec_of(f, b).data["S21"]), np.asarray(recs[1].shots[0]["S21"]))
        assert f.metadata["qc_combination"]["combination"] == k + 1
    others = [r.index for r in ds.records if r.index not in (a, b)]
    for idx in others:                                                    # 其他點完全一樣
        np.testing.assert_array_equal(np.asarray(rec_of(files[0], idx).data["S21"]),
                                      np.asarray(rec_of(files[2], idx).data["S21"]))


def test_split_export_appends_combinations_after_last_segment(tmp_path):
    from tests.test_102 import _split_scheme, _station
    from labcontrol.scheme import build_catalog
    from labcontrol.scheme.compile import compile_scheme

    st = _station()
    try:
        scheme = _split_scheme(dict(start=158.6, stop=158.6, points=3))
        scheme.run = {"repeat_shots": 2}
        r = compile_scheme(scheme, build_catalog(st))
        exp = r.experiment(st)
        out = exp.plan_output(root=str(tmp_path))
        ds = exp.create_runner(out).run()
        seg2 = [x for x in ds.records if exp.plan.multi_index(x.index)[0] == 1 and x.retained]
        seg3 = [x for x in ds.records if exp.plan.multi_index(x.index)[0] == 2 and x.retained]
        base = {x.index: 0 for x in ds.records if x.retained}
        with_seg2, with_seg3 = dict(base), dict(base)
        with_seg2[seg2[0].index] = 1
        with_seg3[seg3[0].index] = 1
        plan = CombinationPlan(rows=[dict(base), with_seg2, with_seg3])
        paths = exp.export_combinations(ds, out, plan, notebook=False)
        assert sorted(p.name for p in paths) == ["data_p1.nc", "data_p2.nc", "data_p3.nc", "data_p4.nc", "data_p5.nc"]
        import xarray as xr

        extra = xr.open_dataset(Path(out.folder) / "data_p4.nc")
        assert "p2" in extra.attrs["labcontrol"]                         # p4 是 p2 的另一種組合
    finally:
        st.close()


# ---- QC 視窗（Qt）---------------------------------------------------------------------
def test_qc_display_transforms():
    from labcontrol.apps.qt.workbench.qc_window import display_values

    x = np.array([1e9, 2e9])
    z = np.array([0.1 + 0j, 0.01 + 0j])
    _x, y, _l = display_values(x, z, "db", False)
    np.testing.assert_allclose(y, [-20, -40])
    _x, y, _l = display_values(x, z, "linear", True)
    np.testing.assert_allclose(y, [0.01, 0.0001])                         # |S|²
    ox, y, label = display_values(x, z, "linear", False, ("x/1e9", "y^2"))
    np.testing.assert_allclose(ox, [1, 2])
    np.testing.assert_allclose(y, [0.01, 0.0001])
    assert "公式" in label


def test_qc_window_builds_combinations_from_checked_traces():
    from PyQt6 import QtCore

    from labcontrol.apps.qt.workbench.qc_window import QCWindow

    ds = _fake_ds()
    w = QCWindow(ds, final=False, name_planner=lambda plan: ([f"A_{k}" for k in range(len(plan.rows))], []))
    try:
        w.adv.setChecked(True)
        w.points.setCurrentRow(0)
        for row in range(w.traces.count()):
            if w.mapping[row] in (3, 4):
                w.traces.item(row).setCheckState(QtCore.Qt.CheckState.Checked)
        w.add_from_checked()
        assert len(w.plan.rows) == 2 and {r[1] for r in w.plan.rows} == {3, 4}
        w.add_row()
        assert w.plan.rows[-1] == w.plan.rows[-2]                         # 複製上一列 → 重複
        assert w.preview_names() is not None
        w.apply()
        assert ds.qc_combinations is not None and len(ds.qc_combinations.rows) == 2   # 重複的列不匯出
    finally:
        w._emitted = True
        w.close()
