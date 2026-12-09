"""Fitting window step layout (General / Topic Analysis) and the first BIC, GSE and Band Gap analyses.
Synthetic data only."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.analysis.topic import core

# Every widget the analysis window had (attribute paths) before the step layout; all must still exist.
ORIGINAL_WIDGETS = ['annotation_button', 'batch_panel.btn_clear', 'batch_panel.btn_export', 'batch_panel.btn_goto', 'batch_panel.btn_import', 'batch_panel.btn_to_p0', 'batch_panel.chk_err', 'batch_panel.chk_live', 'batch_panel.chk_ok_only', 'batch_panel.chk_skip_fixed', 'batch_panel.chk_track', 'batch_panel.cmb_param', 'batch_panel.cmb_x', 'batch_panel.table', 'btn_add_lib', 'btn_apply', 'btn_b_end_cur', 'btn_b_start_cur', 'btn_b_w2_same', 'btn_batch', 'btn_batch_cancel', 'btn_builder', 'btn_cancel', 'btn_copy', 'btn_excl_clear', 'btn_export', 'btn_fit', 'btn_formula', 'btn_full', 'btn_guess', 'btn_library', 'btn_load_cfg', 'btn_open', 'btn_outdir', 'btn_outdir_open', 'btn_preview', 'btn_reload', 'btn_save_cfg', 'chk_auto_batch', 'chk_auto_single', 'chk_b_bound', 'chk_b_stop', 'chk_excl_drag', 'chk_roll_clip', 'chk_spike', 'chk_weight', 'chk_zoom', 'cmb_axis', 'cmb_b_init', 'cmb_b_track', 'cmb_b_track2', 'cmb_func', 'cmb_loss', 'cmb_method', 'cmb_s', 'cmb_sp_comp', 'cmb_tol', 'cpaep.bg_already', 'cpaep.bg_reference', 'cpaep.bg_wings', 'cpaep.cal_auto', 'cpaep.cal_c', 'cpaep.cal_off', 'cpaep.cancel_button', 'cpaep.channel', 'cpaep.choose_traces', 'cpaep.do_map', 'cpaep.do_merging', 'cpaep.do_quartic', 'cpaep.export_button', 'cpaep.geometry', 'cpaep.import_traces', 'cpaep.reference_button', 'cpaep.refine_trace', 'cpaep.refine_viewer', 'cpaep.result_picker', 'cpaep.run_button', 'cpaep.settings_button', 'cpaep.table', 'cpaep.trace_mode', 'data_plot.cmb_drag_scope', 'data_plot.copy_button', 'data_plot.pointer_button', 'data_plot.save_button', 'data_plot.share_button', 'data_plot.view_all_button', 'ep_scaling.add_to_report', 'ep_scaling.auto', 'ep_scaling.back', 'ep_scaling.center', 'ep_scaling.channel', 'ep_scaling.db', 'ep_scaling.enabled', 'ep_scaling.entry', 'ep_scaling.equations', 'ep_scaling.exclude_noise', 'ep_scaling.export', 'ep_scaling.fixed', 'ep_scaling.from_viewer', 'ep_scaling.noise', 'ep_scaling.offset', 'ep_scaling.phase', 'ep_scaling.primary', 'ep_scaling.report', 'ep_scaling.residual', 'ep_scaling.run', 'ep_scaling.show_all', 'ep_scaling.start', 'ep_scaling.stop', 'ep_scaling.taylor', 'ep_scaling.transform', 'ep_scaling.unwrap', 'ep_scaling.use_ep_input', 'ep_scaling.view', 'ep_scaling.x_formula', 'ep_scaling.x_unit', 'ep_scaling.y_formula', 'ep_scaling.y_is_power', 'fit_plot.btn_copy', 'fit_plot.btn_focus', 'fit_plot.btn_grid', 'fit_plot.btn_pointer', 'fit_plot.btn_reset_layout', 'fit_plot.btn_save', 'fit_plot.btn_share', 'fit_plot.btn_view_all', 'fit_plot.cmb_drag_scope', 'phase_panel.btn_apply_shared', 'phase_panel.btn_coarse_cancel', 'phase_panel.btn_coarse_run', 'phase_panel.btn_default_roles', 'phase_panel.btn_detect', 'phase_panel.btn_estimate', 'phase_panel.btn_export', 'phase_panel.btn_export_points', 'phase_panel.btn_from_nodes', 'phase_panel.btn_global', 'phase_panel.btn_global_cancel', 'phase_panel.btn_link_batch', 'phase_panel.btn_redraw', 'phase_panel.btn_to_batch', 'phase_panel.chk_coarse_enabled', 'phase_panel.chk_coarse_manual_threshold', 'phase_panel.chk_fit_T', 'phase_panel.chk_fit_phi', 'phase_panel.chk_fix_shared', 'phase_panel.chk_kappa_sin', 'phase_panel.chk_ok_only', 'phase_panel.chk_show_nodes', 'phase_panel.chk_skip', 'phase_panel.cmb_coarse_mode', 'phase_panel.cmb_freq', 'phase_panel.cmb_kappa', 'phase_panel.cmb_link_mode', 'phase_panel.cmb_phase', 'phase_panel.cmb_source', 'phase_panel.results_table', 'phase_panel.role_table', 'phase_panel.spin_T', 'phase_panel.spin_coarse_distance', 'phase_panel.spin_coarse_prominence', 'phase_panel.spin_coarse_smoothing', 'phase_panel.spin_coarse_threshold', 'phase_panel.spin_coarse_window', 'phase_panel.spin_fref', 'phase_panel.spin_gnfev', 'phase_panel.spin_guard', 'phase_panel.spin_kb', 'phase_panel.spin_period', 'phase_panel.spin_phi_ref', 'phase_panel.spin_soft', 'phase_panel.spin_stride', 'phase_panel.spin_thr', 'phase_panel.spin_tmax', 'phase_panel.txt', 'phase_panel.txt_nodes', 'roll_table', 'slider_idx', 'spin_b_end', 'spin_b_off2', 'spin_b_r2', 'spin_b_start', 'spin_b_step', 'spin_b_w2', 'spin_eps', 'spin_f1', 'spin_f2', 'spin_idx', 'spin_maxfev', 'spin_scale', 'spin_sp_dil', 'spin_sp_half', 'spin_sp_k', 'table', 'txt_excl', 'txt_outdir', 'txt_result']



@pytest.fixture(autouse=True)
def _chinese_interface():
    """These panels are written in Chinese and the checks read their Chinese texts: run them in Chinese, whatever
    language an earlier test left the interface in (v1.1.0: the English interface now shows them in English)."""
    from app.localization import manager as localization

    active = localization._ACTIVE or localization.get_localization_manager()   # conftest starts each test fresh
    active.set_language("zh_TW")
    yield

@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def _experiment(f, z, sweep, unit="mA", source="/tmp/topic_synthetic.nc"):
    meta = SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=f, n_entries=z.shape[1], complex=True,
                           n_points=f.size, channel=SimpleNamespace(unit="", name="VNA - S21"))
    axis = SimpleNamespace(channel=SimpleNamespace(name="Current", unit=unit), values=np.asarray(sweep, float))
    return SimpleNamespace(vector_traces={"VNA - S21": meta}, step_axes=[axis], channels={},
                           get_data=lambda name, transform="raw", entry_slice=None: z,
                           get_step_values=lambda name: np.asarray(sweep, float),
                           display_name="topic_synthetic", data_identity=f"topic-{source}", source_path=source)


def _noise(rng, shape, level):
    return (rng.normal(size=shape) + 1j * rng.normal(size=shape)) * level


def _bic_data(rng):
    """Two modes with an avoided crossing; the lower branch's radiative width vanishes at δ = +8 MHz."""
    f = np.linspace(4.98e9, 5.06e9, 1601)
    deltas = np.linspace(-40, 40, 33)
    cols = []
    for d in deltas:
        s = np.sqrt(d * d / 4 + 36)
        k_rad = 3.0 * (d - 8) ** 2 / ((d - 8) ** 2 + 49)
        lo = core.Mode(5.02e9 + (d / 2 - s) * 1e6, 0.35 + k_rad, k_rad, 0.0)
        hi = core.Mode(5.02e9 + (d / 2 + s) * 1e6, 0.35 + 6.4 - k_rad, 6.4 - k_rad, 0.2)
        cols.append(core.notch_model(f, 1.0, [lo, hi]) + _noise(rng, f.size, 0.002))
    return f, np.stack(cols, axis=1), deltas


def _gse_data(rng):
    """One YIG coupled at two points: κ_ext(f) = 0.4·|1 + 0.6 e^{i(2πfτ + 0.5)}|², τ = 2.3 ns."""
    f = np.linspace(4.0e9, 6.0e9, 4001)
    f0s = np.linspace(4.2e9, 5.8e9, 48)
    cols = []
    for f0 in f0s:
        kext = 0.4 * (1 + 0.36 + 1.2 * np.cos(2 * np.pi * f0 / 1e9 * 2.3 + 0.5))
        cols.append(core.notch_model(f, 1.0, [core.Mode(f0, kext + 0.3, kext, 0.0)]) + _noise(rng, f.size, 0.002))
    return f, np.stack(cols, axis=1), np.arange(f0s.size, dtype=float)


def _gap_data(rng):
    f = np.linspace(4e9, 6e9, 2001)
    inside = 1 / (1 + np.exp(-(f - 4.82e9) / 18e6)) / (1 + np.exp((f - 5.31e9) / 18e6))
    t = 10 ** ((-1 - 36 * inside + rng.normal(size=f.size) * 0.4) / 20) * np.exp(-2j * np.pi * f * 2e-9)
    return f, np.stack([t, t * 1.01], axis=1), np.array([0.0, 1.0])


# ---- core ---------------------------------------------------------------------------------------------------
def test_notch_fit_recovers_one_and_two_modes():
    rng = np.random.default_rng(1)
    f = np.linspace(5.0e9, 5.01e9, 801)
    z = core.notch_model(f, 0.9 * np.exp(0.4j), [core.Mode(5.004e9, 1.2, 0.7, 0.3)]) + _noise(rng, f.size, 0.003)
    m = core.fit_notch(f, z, 1).modes[0]
    assert m.f0_hz == pytest.approx(5.004e9, abs=2e3) and m.kappa_mhz == pytest.approx(1.2, rel=0.02)
    assert m.kext_mhz == pytest.approx(0.7, rel=0.02) and m.visibility == pytest.approx(0.7 / 1.2, rel=0.03)
    z2 = core.notch_model(f, 1.0, [core.Mode(5.003e9, 1.0, 0.6, 0.0), core.Mode(5.006e9, 0.8, 0.3, 0.5)])
    lo, hi = core.fit_notch(f, z2 + _noise(rng, f.size, 0.003), 2).modes
    assert lo.kext_mhz == pytest.approx(0.6, rel=0.03) and hi.kappa_mhz == pytest.approx(0.8, rel=0.03)
    assert core.parse_entries("3, 7-9, 99", 10) == {2, 6, 7, 8}


def test_bic_candidate_found_where_the_radiative_width_vanishes():
    rng = np.random.default_rng(2)
    f, z, deltas = _bic_data(rng)
    ds = core.Calibrated(f, z, True, deltas, "Detuning", "MHz", "S21", "already", np.ones(z.shape[1], bool),
                         np.full(z.shape[1], np.nan))
    fits = core.fit_entries(ds, 2)
    res = core.analyze_bic(ds, fits, k_int_mhz=0.35, mhz_per_unit=1.0)
    assert res.verdict == "暗態／BIC 候選"
    c = res.candidate
    assert c["branch"] == "下分支" and abs((deltas[c["index"]]) - 8) <= 2.6
    assert c["kext_mhz"] < 0.2 and c["krad_upper_mhz"] >= c["kext_mhz"]
    assert c["kappa_mhz"] == pytest.approx(0.35, abs=0.15)
    assert abs(res.x[res.crossing_index]) == 0.0 and abs(deltas[res.crossing_index]) <= 2.6


def test_gse_recovers_the_delay_and_reports_its_evidence_level():
    rng = np.random.default_rng(3)
    f, z, idx = _gse_data(rng)
    ds = core.Calibrated(f, z, True, idx, "Field", "", "S21", "already", np.ones(z.shape[1], bool),
                         np.full(z.shape[1], np.nan))
    ds.branch_hz = core.track_branch(f, z, True, ds.mask)
    fits = core.fit_entries(ds, 1, 30e6)
    f0 = np.array([ft.modes[0].f0_hz for ft in fits])
    kext = np.array([ft.modes[0].kext_mhz for ft in fits])
    res = core.fit_gse(f0, kext, tau_max_ns=10)
    assert res.tau_ns == pytest.approx(2.3, rel=0.02) and res.r == pytest.approx(0.6, abs=0.05)
    assert res.verdict == "多點干涉候選"
    geo = core.fit_gse(f0, kext, tau_max_ns=10, distance_mm=2.3e-9 * 0.7 * core.C_LIGHT * 1e3, velocity_fraction=0.7)
    assert geo.verdict == "GSE：週期與幾何一致"
    flat = core.fit_gse(f0, 0.4 + rng.normal(size=f0.size) * 0.05, tau_max_ns=10)
    assert flat.verdict == "沒有明顯的多點干涉"


def test_band_gap_edges_and_per_cell_attenuation():
    rng = np.random.default_rng(4)
    f, z, sweep = _gap_data(rng)
    ds = core.Calibrated(f, z, True, sweep, "Run", "", "S21", "reference", np.ones(2, bool), np.full(2, np.nan))
    res = core.analyze_gap(ds, None, -10, 50e6, n_cells=8)
    assert res.verdict == "阻帶候選" and len(res.bands) == 1
    band = res.bands[0]
    assert band["lo_hz"] == pytest.approx(4.80e9, abs=10e6) and band["hi_hz"] == pytest.approx(5.33e9, abs=10e6)
    assert band["min_db"] < -30 and res.per_cell_db is not None
    assert core.analyze_gap(ds, 0, -60, 50e6).verdict == "沒有低於門檻的頻帶"


def test_calibration_divides_by_a_reference_file(tmp_path):
    from app.analysis.yig_fitting.cpaep.preprocess import dataset_from_experiment
    from app.core.labber_convert import Axis, Chan, Sweep, write_nc

    rng = np.random.default_rng(5)
    f = np.linspace(5.0e9, 5.02e9, 401)
    line = 0.5 * np.exp(-2j * np.pi * f * 3e-9)
    ref_path = write_nc(Sweep("ref", [Axis("Current", "mA", np.array([0.0]))],
                              [Chan("VNA - S21", "", line[None, :], "VNA", "Frequency", "Hz", f)]), tmp_path / "ref.nc")
    z = np.stack([line * core.notch_model(f, 1.0, [core.Mode(5.005e9 + k * 1e6, 1.0, 0.6, 0.0)]) for k in range(4)], axis=1)
    exp = _experiment(f, z + _noise(rng, z.shape, 1e-4), np.arange(4.0))
    from app.analysis.yig_fitting.cpaep.preprocess import load_dataset

    cal = core.calibrate(dataset_from_experiment(exp, "VNA - S21"), "reference", load_dataset(str(ref_path)),
                         exclude={3})
    assert np.nanmedian(np.abs(cal.values[:20, 0])) == pytest.approx(1.0, abs=0.01)
    assert list(cal.mask) == [True, True, True, False]
    np.testing.assert_allclose(cal.branch_hz[:3], [5.005e9, 5.006e9, 5.007e9], atol=1e5)


# ---- window --------------------------------------------------------------------------------------------------
def _window(exp):
    from PySide6.QtWidgets import QWidget

    from app.gui.yig_fitting_window import YigMirrorFittingWindow

    viewer = QWidget()
    window = YigMirrorFittingWindow(exp, viewer)
    window.resize(1400, 900)
    window.show()
    return window, viewer


def _close(window, viewer):
    """Close and really delete the window before the next test builds one: leaving it to Python's garbage collector
    can free Qt objects in the middle of the next window's construction (intermittent segmentation fault)."""
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    topic = getattr(window, "topic", None)
    if topic is not None:
        topic.cancel_all()
        for panel in topic.panels():
            panel.wait(60000)
    window.close()
    viewer.close()
    window.deleteLater()
    viewer.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    gc.collect()


def _get(obj, path):
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def test_step_layout_keeps_every_original_widget_and_page_switch(qapp, tmp_path):
    rng = np.random.default_rng(6)
    f, z, sweep = _gap_data(rng)
    window, viewer = _window(_experiment(f, z, sweep, source=str(tmp_path / "steps.nc")))
    try:
        for path in ORIGINAL_WIDGETS:
            assert _get(window, path) is not None, path
        assert window.step() == "single" and window.mode_general.isChecked()
        window.set_mode("topic")
        assert window.mode_topic.isChecked() and window.step() in ("calib", "ep")
        window.tabs.setCurrentIndex(1)                       # what the controller does after a fit
        assert window.step() == "single" and window.tabs.currentWidget() is window.fit_plot
        window.tabs.setCurrentWidget(window.batch_panel)
        assert window.step() == "batch" and window.action_stack.isAncestorOf(window.btn_batch)
        window.show_step("global")
        assert window.side_stack.currentWidget().isAncestorOf(window.phase_panel.global_group)
        window.show_step("ep")
        assert window.tabs.currentWidget() is window.ep_workspace and not window.control_scroll.isVisible()
        window.btn_clean_toggle.setChecked(True)
        window.show_step("single")
        assert window.clean_group.isVisible()
    finally:
        _close(window, viewer)


@pytest.mark.parametrize("kind", ["gap", "gse", "bic"])
def test_topic_panels_run_from_the_window(qapp, tmp_path, kind):
    rng = np.random.default_rng(7)
    f, z, sweep = {"gap": _gap_data, "gse": _gse_data, "bic": _bic_data}[kind](rng)
    window, viewer = _window(_experiment(f, z, sweep, source=str(tmp_path / f"{kind}_debg.nc")))
    try:
        window.show_step(kind)
        panel = getattr(window.topic, kind)
        assert window.topic.calib.bg_already.isChecked()       # "_debg" in the file name
        if kind == "gse":
            panel.half.setValue(30)
            panel.tau_max.setValue(10)
        if kind == "bic":
            window.topic.calib.mhz_per_unit.setValue(2.5)
        panel.run_button.click()
        panel.wait(120000)
        assert panel.result is not None, panel.status.text()
        expected = {"gap": "阻帶候選", "gse": "多點干涉候選（2 點）", "bic": "暗態／BIC 候選"}[kind]
        assert panel.verdict.text() == expected
        assert window.topic.ctx.cal is not None                # calibration ran first, automatically
        assert panel.export_button.isEnabled()
        headers, rows = panel.export_rows()
        assert headers and rows
        # v1.1.0: what the Animation Demo can show (GSE: D; Band Gap needs a Bloch fit; BIC: nothing)
        payload = panel.animation_payload()
        assert (payload is not None) == (kind == "gse")
        assert panel.animation_button.isVisibleTo(panel.bar) == (kind == "gse")
        if kind == "gse":
            from app.animation.gse import GSEModel

            model = GSEModel.from_dict(payload)
            assert len(model.branches[0].points) == 2
    finally:
        _close(window, viewer)


# ---- GSE with more coupling points, several GSEs, combined analyses -------------------------------------------
def _points(spec):
    return [core.GSEPoint(a, t, p) for a, t, p in spec]


@pytest.mark.parametrize("spec", [
    [(0.6, 0, 0), (0.5, 1.7, 0.4), (0.4, 4.1, -1.0)],
    [(0.5, 0, 0), (0.45, 1.3, 0.3), (0.4, 2.9, 1.1), (0.35, 4.6, -0.7)],
    [(0.5, 0, 0), (0.45, 1.1, 0.3), (0.4, 2.3, 1.1), (0.38, 3.8, -0.7), (0.3, 5.2, 2.0)],
])
def test_gse_chooses_the_number_of_coupling_points(spec):
    rng = np.random.default_rng(len(spec))
    f = np.linspace(4.0e9, 6.0e9, 80)
    y = core.multi_point_model(f / 1e9, _points(spec)) + rng.normal(size=f.size) * 0.01
    res = core.fit_gse_multi(f, y, tau_max_ns=8, max_points=5)
    got = sorted(pt.tau_ns for pt in res.points)
    true = [t for _a, t, _p in spec]
    mirror = sorted(true[-1] - t for t in true)                  # order / mirror cannot be told apart
    assert res.n_points == len(spec)
    assert np.allclose(got, true, atol=0.05) or np.allclose(got, mirror, atol=0.05)
    assert res.verdict == f"多點干涉候選（{len(spec)} 點）"
    fixed = core.fit_gse_multi(f, y, n_points=len(spec), tau_max_ns=8)
    assert fixed.n_points == len(spec)
    geo_true = core.fit_gse_multi(f, y, tau_max_ns=8, positions_mm=[t * 0.7 * core.C_LIGHT * 1e-6 for t in true],
                                  velocity_fraction=0.7)
    assert geo_true.verdict.startswith(f"GSE：{len(spec)} 點")


def test_gse_equal_spacing_and_no_overfitting():
    f = np.linspace(4.0e9, 6.0e9, 80)
    y = core.multi_point_model(f / 1e9, _points([(0.5, 0, 0), (0.5, 1.5, 0.2), (0.5, 3.0, 0.4)]))
    eq = core.fit_gse_multi(f, y, tau_max_ns=8, equal_spacing=True)
    assert eq.n_points == 3 and [round(pt.tau_ns, 2) for pt in eq.points] == [0.0, 1.5, 3.0]
    rng = np.random.default_rng(9)
    two = core.multi_point_model(f / 1e9, _points([(0.6, 0, 0), (0.45, 2.3, 0.5)])) + rng.normal(size=f.size) * 0.01
    assert core.fit_gse_multi(f, two, tau_max_ns=8).n_points == 2       # extra empty points are pruned


def test_two_gse_at_once_each_with_its_own_points():
    rng = np.random.default_rng(3)
    f = np.linspace(4.0e9, 6.0e9, 10001)
    f0a = np.linspace(4.2e9, 5.6e9, 50)
    a_pts = _points([(0.6, 0, 0), (0.5, 1.7, 0.4), (0.4, 4.1, -1.0)])
    b_pts = _points([(0.55, 0, 0), (0.45, 2.6, 0.8)])
    cols = []
    for fa in f0a:
        ka = core.multi_point_model(np.array([fa / 1e9]), a_pts)[0]
        kb = core.multi_point_model(np.array([(fa + 150e6) / 1e9]), b_pts)[0]
        z = core.notch_model(f, 1.0, [core.Mode(fa, ka + 0.3, ka, 0.0), core.Mode(fa + 150e6, kb + 0.3, kb, 0.2)])
        cols.append(z + _noise(rng, f.size, 0.002))
    cal = core.Calibrated(f, np.stack(cols, 1), True, np.arange(50.0), "I", "mA", "S21", "already",
                          np.ones(50, bool), np.full(50, np.nan))
    res = core.analyze_gse(cal, core.fit_entries_windowed(cal, 2, 20e6), 2, tau_max_ns=8,
                           positions_mm=[[], [0, 2.6e-9 * 0.7 * core.C_LIGHT * 1e3]], velocity_fraction=0.7)
    a, b = res.branches
    assert a["fit"].n_points == 3 and b["fit"].n_points == 2
    assert [round(pt.tau_ns, 1) for pt in b["fit"].points] == [0.0, 2.6]
    assert b["fit"].verdict == "GSE：2 點，延遲與幾何一致"
    assert res.coupling and res.coupling[0]["split_mhz"] == pytest.approx(150, abs=1)


def test_combination_cross_checks():
    gap = core.GapResult(np.array([5.0e9, 5.1e9]), np.zeros(2), [dict(lo_hz=5.01e9, hi_hz=5.03e9, width_hz=2e7, min_db=-30,
                         mean_db=-25, open_lo=False, open_hi=False)], -10, 1e6, None, None, None, "阻帶候選", [])
    bic = SimpleNamespace(candidate=dict(f_hz=5.02e9), verdict="暗態／BIC 候選", notes=[])
    res = core.combine(gap=gap, bic=bic)
    assert res.checks[0]["level"] == "warn" and "帶隙內束縛態" in res.checks[0]["text"]
    bic.candidate["f_hz"] = 5.05e9
    assert "傳播頻帶" in core.combine(gap=gap, bic=bic).checks[0]["text"]
    f = np.linspace(4.98e9, 5.06e9, 40)
    k = np.where((f >= 5.01e9) & (f <= 5.03e9), 0.05, 1.0)
    fit = core.fit_gse_multi(f, k, tau_max_ns=5, exclude_bands=gap.bands)
    assert fit.excluded == int(((f >= 5.01e9) & (f <= 5.03e9)).sum())
    gse = core.MultiGSEResult([dict(index=0, f_hz=f, kappa=k + 0.3, kext=k, fit=fit)], [], "x", [])
    text = core.combine(gap=gap, gse=gse).checks[0]["text"]
    assert "輻射被帶隙抑制" in text
    assert "至少要兩項" in core.combine(gap=gap).notes[0]


def test_combined_analysis_runs_from_the_window(qapp, tmp_path):
    rng = np.random.default_rng(11)
    f, z, sweep = _gse_data(rng)
    window, viewer = _window(_experiment(f, z, sweep, source=str(tmp_path / "combo_debg.nc")))
    try:
        window.show_step("combo")
        combo = window.topic.combo
        window.topic.gse.half.setValue(30)
        window.topic.gse.tau_max.setValue(10)
        combo.choice["bic"].setChecked(False)
        combo.choice["gap"].setChecked(False)
        combo.run_button.click()
        assert "至少要勾選兩項" in combo.status.text() and combo.job is None
        combo.choice["gap"].setChecked(True)
        combo.run_button.click()
        combo.wait(180000)
        assert combo.result is not None, combo.status.text()
        assert set(combo.result.parts) == {"gap", "gse"} and combo.verdict.text().startswith("組合：2 項")
        assert window.topic.ctx.latest["gse"] is combo.result.parts["gse"]
    finally:
        _close(window, viewer)


_REOPEN_SCRIPT = r'''
import faulthandler, os, sys, types
faulthandler.enable()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.getcwd())
import numpy as np
from PySide6.QtWidgets import QApplication, QWidget

def main():
    app = QApplication([])
    from app.gui.yig_fitting_window import YigMirrorFittingWindow
    f = np.linspace(4e9, 6e9, 801)
    z = np.stack([np.exp(-2j * np.pi * f * 2e-9)] * 2, 1)
    meta = types.SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=f, n_entries=2, complex=True,
                                 n_points=f.size, channel=types.SimpleNamespace(unit="", name="VNA - S21"))
    axis = types.SimpleNamespace(channel=types.SimpleNamespace(name="Current", unit="mA"), values=np.array([0., 1.]))
    keep = []
    for i in range(15):
        exp = types.SimpleNamespace(vector_traces={"VNA - S21": meta}, step_axes=[axis], channels={},
                                    get_data=lambda *a, **k: z, get_step_values=lambda n: np.array([0., 1.]),
                                    display_name="reopen", data_identity=f"reopen-{i}", source_path=f"/tmp/reopen{i}.nc")
        viewer = QWidget()
        window = YigMirrorFittingWindow(exp, viewer)
        window.show()
        app.processEvents()
        window.close()
        keep.append((window, viewer))
        app.processEvents()
    print("reopened", len(keep))

if __name__ == "__main__":
    main()
'''


def test_fitting_window_can_be_opened_again_and_again(tmp_path):
    """The step layout moves existing widgets into new bars. Widgets that had been added to a layout before that
    layout was attached crashed Qt a few windows later (segmentation fault), so open it many times in a fresh
    process and require a clean exit."""
    import subprocess
    import sys
    from pathlib import Path

    script = tmp_path / "reopen.py"
    script.write_text(_REOPEN_SCRIPT, encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, str(script)], cwd=root, capture_output=True, text=True, timeout=600,
                          env={**__import__("os").environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0 and "reopened 15" in done.stdout, done.stderr[-2000:]


@pytest.mark.parametrize("code, title, question", [
    ("zh", "專題分析報告", "暗態／BIC 候選怎麼判定？"),
    ("en", "Topic analysis report", "How is a dark-state / BIC candidate decided?"),
])
def test_topic_pdf_report_white_bilingual_with_questions(qapp, tmp_path, code, title, question):
    """v1.1.0: a Topic analysis exports a PDF report: result, plots on white, table, its questions, the footer."""
    from pypdf import PdfReader

    from app.analysis.topic.report import write_report
    from app.analysis.yig_fitting.report_lang import footer_text, report_language
    from app.localization.zh_source import has_chinese

    rng = np.random.default_rng(7)
    f, z, sweep = _bic_data(rng)
    window, viewer = _window(_experiment(f, z, sweep, source=str(tmp_path / "bic_debg.nc")))
    try:
        window.show_step("bic")
        panel = window.topic.bic
        window.topic.calib.mhz_per_unit.setValue(2.5)
        panel.run_button.click()
        panel.wait(120000)
        assert panel.report_button.isEnabled()
        target = panel.report_target(str(tmp_path / "out"), "Run 1", code)
        assert Path(target).name.startswith("Run 1_") and Path(target).parent.name == "Run 1"
        write_report(panel, target, code)
        pdf = PdfReader(target)
        text = "".join(page.extract_text() for page in pdf.pages).replace("\n", "")
        assert title in text and question.replace(" ", "")[:10] in text.replace(" ", "")
        with report_language(code):
            footer = footer_text()
        assert all(footer in page.extract_text() for page in pdf.pages)
        if code == "en":
            assert not has_chinese(text), [w for w in text.split() if has_chinese(w)][:10]
        images = [image for page in pdf.pages for image in page.images]
        assert images
        from io import BytesIO

        from PIL import Image

        corner = Image.open(BytesIO(images[0].data)).convert("RGB").getpixel((2, 2))
        assert corner == (255, 255, 255)                                  # plots on white
        again = panel.report_target(str(tmp_path / "out"), "Run 1", code)
        assert again != target                                            # never over an older report
    finally:
        _close(window, viewer)
