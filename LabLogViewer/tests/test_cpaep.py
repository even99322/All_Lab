"""CPAEP fitting (spec §8) — synthetic data only, fast versions of validate.py."""

import csv
import io
import json
import time
from dataclasses import replace
from threading import Event
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest
from pypdf import PdfReader

from app.analysis.yig_fitting.cpaep import validate as V
from app.analysis.yig_fitting.cpaep.config import CPAEPConfig
from app.analysis.yig_fitting.cpaep.fit_quartic import analyse_trace, runs_test, select_trace
from app.analysis.yig_fitting.cpaep.models import (
    GEOMETRIES, cpa_ep_power, eigen_2x2, half_power_detuning, lr_matrices, power_family, ratio, zeros_poles,
)
from app.analysis.yig_fitting.cpaep.pipeline import run_analysis, run_trace_selection
from app.analysis.yig_fitting.cpaep.preprocess import (
    Dataset, estimate_delay, fit_calibration, normalise, sweep_segments, wing_mask,
)



@pytest.fixture(autouse=True)
def _chinese_interface():
    """These panels are written in Chinese and the checks read their Chinese texts: run them in Chinese, whatever
    language an earlier test left the interface in (v1.1.0: the English interface now shows them in English)."""
    from app.localization import manager as localization

    active = localization._ACTIVE or localization.get_localization_manager()   # conftest starts each test fresh
    active.set_language("zh_TW")
    yield

def test_closed_form_matches_det_ratio():
    assert V.check_closed_form() < 1e-9


def test_lr_degenerate_point_has_double_zero_and_double_pole():
    k = 0.5
    h_res, h_z = lr_matrices(5000.0, 5000.0, k, k, k, k)
    z = eigen_2x2(*h_z.ravel())
    p = eigen_2x2(*h_res.ravel())
    assert np.allclose(z, 5000.0, atol=1e-6)
    assert np.allclose(p, 5000.0 - 2j * k, atol=1e-6)


def test_half_power_points():
    assert half_power_detuning(4) == pytest.approx(1.554, abs=1e-3)
    assert half_power_detuning(2) == pytest.approx(1.0)


def test_quartic_high_dynamic_range_passes():
    s, r = V.synthetic_trace(50, 2, seed=1)
    res = analyse_trace(V.F_GRID, r, V.light_config(), s=s)
    assert res.overall == "PASS"
    assert res.reference.fits["free"].values["n"] == pytest.approx(4, abs=0.1)
    assert res.reference.profile.ci[0] <= 4 <= res.reference.profile.ci[1]


def test_quartic_low_dynamic_range_is_inconclusive():
    s, r = V.synthetic_trace(20, 2, seed=2)
    res = analyse_trace(V.F_GRID, r, V.light_config(), s=s)
    assert res.overall == "INCONCLUSIVE"
    assert "動態範圍" in res.conclusion


def test_quadratic_data_is_not_called_quartic():
    s, r = V.synthetic_trace(50, 1, seed=3)
    res = analyse_trace(V.F_GRID, r, V.light_config(), s=s)
    assert res.reference.fits["free"].values["n"] == pytest.approx(2, abs=0.1)
    assert res.overall == "FAIL"


def test_floor_and_slope_do_not_shift_n():
    s, r = V.synthetic_trace(50, 2, seed=4, floor=2e-5, slope=0.01)
    res = analyse_trace(V.F_GRID, r, V.light_config(), s=None)
    assert res.reference.fits["free"].values["n"] == pytest.approx(4, abs=0.15)
    # Power-only data has a constant σ_R (~4e-3), so a 3e-5 floor is below the noise and F is
    # not identifiable; the spec's requirement (§8.3) is only that n is not shifted.
    assert 0 <= res.reference.fits["free"].values["F"] < 1e-3


def test_every_window_is_reported_and_seed_is_reproducible():
    s, r = V.synthetic_trace(45, 2, seed=5)
    cfg = CPAEPConfig(bootstrap=20, multistart=6, profile_n_grid=(2.0, 6.0, 0.1))
    a = analyse_trace(V.F_GRID, r, cfg, s=s)
    b = analyse_trace(V.F_GRID, r, cfg, s=s)
    assert [w.k for w in a.windows] == list(cfg.window_k)
    assert a.reference.fits["free"].values == b.reference.fits["free"].values
    # Same seed → same draws; only ~1e-8 BLAS threading noise may differ.
    np.testing.assert_allclose(a.bootstrap_n, b.bootstrap_n, rtol=1e-6)


@pytest.mark.parametrize("kind", ["LR", "LR_general", "RSMEP"])
def test_map_recovers_parameters_and_geometry(kind):
    out = V.check_map(kind)
    for name, value in out["true"].items():
        assert out["fit"][name] == pytest.approx(value, abs=0.02), name
    assert out["dAIC_other_minus_true"] > 10


def test_general_cpa_ep_matches_wang_s49_and_conditions():
    # Wang SM Eq. S26 in this lab's symbols: 2κ1 = γ1 + γ2, g = γ2 (γ1 ≠ γ2 allowed).
    g1, g2, k1 = 0.3, 0.7, 0.5
    k2 = g2 ** 2 / (4 * k1)
    d = np.linspace(-4, 4, 101)
    np.testing.assert_allclose(np.abs(ratio(d, 0, 0, g1, g2, k1, k2, *GEOMETRIES["LR"])) ** 2,
                               cpa_ep_power(d, g1, g2), atol=1e-12)
    z, p = zeros_poles(0, 0, g1, g2, k1, k2, *GEOMETRIES["LR"])
    assert np.allclose(z, 0, atol=1e-7)
    assert abs(p[0] - p[1]) > 0.1          # generic CPA EP: poles stay apart


def test_rsmep_zeros_merge_at_four_root_kappa():
    # Braiding Eq. 6: γj = 2κj → R-zeros real, EP at |Δ21| = 4√(κ1κ2).
    k1, k2 = 0.4, 0.6
    d = 4 * np.sqrt(k1 * k2)
    z, _ = zeros_poles(-d / 2, d / 2, 2 * k1, 2 * k2, k1, k2, *GEOMETRIES["LA"])
    assert np.allclose(z, 0, atol=1e-6)
    z, _ = zeros_poles(-d, d, 2 * k1, 2 * k2, k1, k2, *GEOMETRIES["LA"])
    assert np.all(np.abs(z.imag) < 1e-9) and abs(z[1] - z[0]) > 0.1      # two real RSMs beyond threshold


@pytest.mark.parametrize("shape", ["cpa_general", "rsmep"])
def test_quartic_general_ep_lineshapes_pass(shape):
    s, r = V.synthetic_trace(50, 2, seed=11, shape=shape)
    res = analyse_trace(V.F_GRID, r, V.light_config(), s=s)
    assert res.overall == "PASS"
    assert res.reference.profile.ci[0] <= 4 <= res.reference.profile.ci[1]


def test_old_double_pole_model_is_biased_on_general_ep():
    s, r = V.synthetic_trace(50, 2, seed=11, shape="cpa_general")
    res = analyse_trace(V.F_GRID, r, V.light_config(pole_model="double"), s=s)
    assert not (res.reference.profile.ci[0] <= 4 <= res.reference.profile.ci[1])


@pytest.fixture(scope="module")
def full_ep_run():
    f, current, s = V.synthetic_map("LR")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    cfg = CPAEPConfig(bootstrap=10, multistart=6, map_bootstrap=0, profile_n_grid=(2.0, 6.0, 0.1))
    return run_analysis(ds, cfg, normalisation="already", sections=("quartic", "merging", "map"))


def _quick_guide_text(pdf):
    pages = [page.extract_text() for page in pdf.pages]
    guide = next(i for i, text in enumerate(pages) if "擬合意義與快速解讀" in text)
    details = next(i for i, text in enumerate(pages) if "資料與前處理" in text)
    assert 0 < guide < details
    return "".join(pages[guide:details])


def test_full_pipeline_on_synthetic_lr_map(tmp_path, full_ep_run):
    bundle = full_ep_run
    assert bundle.quartic.reference.profile.ci[0] <= 4 + 0.15
    assert bundle.map.overall == "PASS" and bundle.map.geometry == "LR"
    assert bundle.map.full.g == pytest.approx(0.5, abs=0.02)
    from app.analysis.yig_fitting.cpaep.report import PDF_NAME, export

    out = export(bundle, tmp_path / "out")
    assert {item.name for item in out.iterdir()} == {PDF_NAME, "圖檔", "pdf", "csv"}
    for name in ("csv/table_quartic.csv", "csv/table_conditions.csv", "圖檔/fig_quartic_fit.png",
                 "pdf/fig_quartic_fit.pdf", "圖檔/fig_profile_n.png", "圖檔/fig_map_fit.png"):
        assert (out / name).is_file(), name
    pdf = PdfReader(out / PDF_NAME)
    assert "EP 擬合總報告" in pdf.pages[0].extract_text()
    assert "§6 W 形合併" in pdf.pages[0].extract_text()
    assert "自動產生" not in "".join(page.extract_text() for page in pdf.pages)
    guide = _quick_guide_text(pdf)
    assert "R(f) = F" in guide
    assert "det(f" in guide
    assert "追蹤量測凹陷的間距" in guide
    archive, = pdf.attachments["EP_results_and_plot_data.zip"]
    with ZipFile(io.BytesIO(archive)) as data:
        assert data.read("table_models.csv") == (out / "csv/table_models.csv").read_bytes()
        assert "LR（CPAEP）" in data.read("report.md").decode("utf-8")
        assert json.loads(data.read("run_info.json"))["entry_1based"] == bundle.entry + 1
        with data.open("plots/fig_map_fit/measurement_db.csv") as stream:
            axis, row, *_ = csv.reader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
        m = bundle.map.data
        np.testing.assert_array_equal(np.asarray(axis[1:], dtype=float), m.current)
        assert float(row[0]) == m.f[0]
        assert float(row[1]) == pytest.approx(20 * np.log10(max(abs(m.s[0, 0]), 1e-6)))
        with data.open("plots/w_dips.csv") as stream:
            dips = list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")))
        assert len(dips) == bundle.dataset.n_entries
        assert int(dips[0]["dip_count"]) == bundle.merging.dips[0].size


@pytest.mark.parametrize("sections, has_map, has_w, failed_map", [
    (("quartic",), False, False, False),
    (("quartic", "map"), True, True, False),
    (("quartic", "merging"), False, True, False),
    (("quartic", "map"), False, False, True),
])
def test_ep_pdf_follows_selected_sections(tmp_path, full_ep_run, sections, has_map, has_w, failed_map):
    from app.analysis.yig_fitting.cpaep.report import PDF_NAME, export

    error = "需要二維掃描（至少 5 條）。"
    bundle = replace(full_ep_run, run_info={**full_ep_run.run_info, "sections": sections},
                     map=full_ep_run.map if has_map else None, merging=full_ep_run.merging if has_w else None,
                     errors={"map": error} if failed_map else {})
    target = tmp_path / "export"
    target.mkdir()
    if sections == ("quartic",):
        (target / "table_checks.csv").write_text("previous export", encoding="utf-8")
    out = export(bundle, target)
    if sections == ("quartic",):
        assert out == tmp_path / "export_2"
        assert (target / "table_checks.csv").read_text(encoding="utf-8") == "previous export"
    else:
        assert out == target
    assert {item.name for item in out.iterdir()} == {PDF_NAME, "圖檔", "pdf", "csv"}
    pdf = PdfReader(out / PDF_NAME)
    summary = pdf.pages[0].extract_text()
    text = "".join(page.extract_text() for page in pdf.pages)
    guide = _quick_guide_text(pdf)
    assert "R(f) = F" in guide
    assert ("det(f" in guide) == has_map
    assert ("追蹤量測凹陷的間距" in guide) == has_w
    assert ("隨 §5 自動產生" in guide) == (has_map and has_w)
    assert "§4 四次方擬合" in summary
    assert ("§5 二維整體擬合" in summary) == ("map" in sections)
    assert ("§6 W 形合併" in summary) == ("merging" in sections)
    assert ("隨 §5 自動產生" in text) == (has_map and has_w)
    assert ("複平面的零點與極點" in text) == has_map
    assert ("凹陷追蹤與間距" in text) == has_w
    assert (error in summary) == failed_map
    archive, = pdf.attachments["EP_results_and_plot_data.zip"]
    with ZipFile(io.BytesIO(archive)) as data:
        assert ("table_models.csv" in data.namelist()) == has_map
        assert ("plots/w_dips.csv" in data.namelist()) == has_w


def test_pipeline_picks_rsmep_ep_trace_from_map():
    f, current, s = V.synthetic_map("RSMEP")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic RSMEP")
    cfg = CPAEPConfig(bootstrap=0, multistart=6, map_bootstrap=0, profile_n_grid=(2.0, 6.0, 0.1))
    bundle = run_analysis(ds, cfg, normalisation="already", sections=("quartic", "map"))
    assert bundle.map.geometry == "LA"
    assert bundle.map.delta_ep == pytest.approx(4 * np.sqrt(0.24), abs=0.02)
    assert abs(current[bundle.entry] - 1.0) < 0.02
    assert bundle.quartic.overall == "PASS"


def test_preprocess_helpers():
    f = np.linspace(0, 100, 400)
    s = np.exp(-2j * np.pi * f * 0.003)
    assert estimate_delay(f, s, wing_mask(f, 0.15)) == pytest.approx(0.003, rel=1e-6)
    segments, warn = sweep_segments(np.r_[np.arange(10), np.arange(9, -1, -1)])
    assert len(segments) == 2 and warn
    assert sweep_segments(np.arange(5.0))[1] == ""
    cal = fit_calibration(np.arange(10.0), 3 * np.arange(10.0) + 7)
    assert cal.c == pytest.approx(3) and cal.f_off == pytest.approx(7)
    ref = Dataset(f * 1e6, np.full((400, 1), 2 + 0j), True, None, source="ref")
    data = Dataset(f * 1e6, np.full((400, 3), 4 + 0j), True, np.arange(3.0))
    np.testing.assert_allclose(normalise(data, "reference", ref).dataset.values, 2)


def test_runs_test_and_auto_selection():
    assert runs_test(np.tile([1.0, -1.0], 50)) < 0.05
    f = V.F_GRID
    r_map = np.column_stack([power_family(f, 5020, 1, 4, 1, 0, floor) for floor in (1e-2, 1e-5, 1e-3)])
    assert select_trace(f, r_map, CPAEPConfig())[0] == 1


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_cpaep_tab_runs_in_analysis_window(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

    from app.analysis.yig_fitting.cpaep.report import PDF_NAME
    from app.gui.yig_fitting_window import YigMirrorFittingWindow

    s, _ = V.synthetic_trace(45, 2, seed=9)
    freq = V.F_GRID * 1e6
    # A real-valued power channel keeps the window on its "real only" path, so the
    # reference fitter never tries to load this fake experiment (as the old test did).
    meta = SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=freq, n_entries=1, complex=False,
                           channel=SimpleNamespace(unit="linear power"))
    power = np.abs(s) ** 2
    experiment = SimpleNamespace(vector_traces={"VNA - S21": meta}, step_axes=[], channels={},
                                 get_data=lambda name, transform="raw", entry_slice=None: power[:, None],
                                 display_name="synthetic_5.02GHz_debg", data_identity="synthetic-cpaep",
                                 source_path="synthetic_5.02GHz_debg.nc")
    viewer = QWidget()
    window = YigMirrorFittingWindow(experiment, viewer)
    panel = window.cpaep
    try:
        assert window.tabs.tabText(window.tabs.indexOf(window.ep_workspace)) == "EP"
        window.tabs.setCurrentWidget(window.ep_workspace)
        panel.config = CPAEPConfig(bootstrap=10, multistart=4, profile_n_grid=(2.0, 6.0, 0.1))
        assert panel.bg_already.isChecked()
        assert not panel.do_map.isEnabled()
        panel.run_button.click()
        deadline = time.monotonic() + 120
        while panel.bundle is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        assert panel.bundle is not None, panel.status.text()
        assert panel.progress_bar.value() == 1000
        assert "已執行" in panel.elapsed.text()
        assert panel.table.rowCount() >= 6
        assert panel.tabs.count() >= 5
        assert "PASS" in panel.summary.text()
        monkeypatch.setattr(type(panel.window()), "ask_export",                     # v1.1.0: the export window
                            lambda _self, **_kw: {"folder": str(tmp_path), "name": "", "language": "zh"})
        monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: pytest.fail(text))
        panel.export_button.click()
        assert (tmp_path / "EP_synthetic_5.02GHz_debg" / PDF_NAME).is_file()
    finally:
        window.close()
        viewer.close()


def test_cancel_reaches_solver_residual(monkeypatch):
    from app.analysis.yig_fitting.cpaep import fit_quartic
    from app.analysis.yig_fitting.cpaep.progress import AnalysisCancelled, cancellation_scope, checkpoint

    event = Event()

    def cancel_before_evaluating(residual, guess, **kwargs):
        event.set()
        residual(guess)
        pytest.fail("The solver continued after cancellation.")

    monkeypatch.setattr(fit_quartic, "least_squares", cancel_before_evaluating)
    _, power = V.synthetic_trace(50, 2, seed=18)
    with pytest.raises(AnalysisCancelled), cancellation_scope(event.is_set):
        analyse_trace(V.F_GRID, power, V.light_config())
    checkpoint()


@pytest.mark.parametrize("section, callee", [("map", "analyse_map"), ("merging", "analyse_merging")])
def test_cancellation_escapes_optional_section_error_handlers(monkeypatch, section, callee):
    from app.analysis.yig_fitting.cpaep import pipeline
    from app.analysis.yig_fitting.cpaep.progress import AnalysisCancelled

    def cancel(*args, **kwargs):
        raise AnalysisCancelled

    f, current, s = V.synthetic_map("LR")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    quartic = SimpleNamespace(reference=SimpleNamespace(
        fits={"free": SimpleNamespace(values={"f0": 5020, "Gamma": 1})}))
    monkeypatch.setattr(pipeline, "analyse_trace", lambda *args, **kwargs: quartic)
    monkeypatch.setattr(pipeline, callee, cancel)
    with pytest.raises(AnalysisCancelled):
        run_analysis(ds, V.light_config(phase_convention="model"), normalisation="already",
                     sections=("quartic", section))


def test_batch_uses_valid_traces_and_runs_map_once(monkeypatch):
    from app.analysis.yig_fitting.cpaep import pipeline

    sweep = np.array([0, 1, 2, 3, 2, 1, 0])
    values = np.ones((V.F_GRID.size, sweep.size))
    ds = Dataset(V.F_GRID * 1e6, values, False, sweep, "I", "mA")
    calls = []

    def fit(prepared, notes, cfg, normalisation, reference, entry, sections, calibration,
            progress, started, *, entry_offset):
        original = entry + entry_offset
        calls.append((original, prepared.n_entries, sections))
        if original == 5:
            raise ValueError("Invalid trace")
        return pipeline.Bundle(prepared, normalisation, original)

    monkeypatch.setattr(pipeline, "_run_prepared", fit)
    run = run_trace_selection(ds, V.light_config(), normalisation="already", entries=(5, 6, 0, 6),
                              sections=("quartic", "map", "merging"))
    assert [bundle.entry for bundle in run.results] == [6, 0]
    assert run.failures == {5: "Invalid trace"}
    assert calls == [(5, 7, ("quartic", "map", "merging")), (6, 7, ("quartic", "map", "merging")),
                     (0, 1, ("quartic",))]


def test_ep_imports_viewer_selection_fits_and_exports_each_trace(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QFileDialog, QWidget

    from app.analysis.yig_fitting.cpaep.pdf_report import ATTACHMENT
    from app.analysis.yig_fitting.cpaep.report import PDF_NAME
    from app.analysis.yig_fitting.cpaep.progress import checkpoint
    from app.analysis.yig_fitting.ui import cpaep_panel
    from app.core.trace_selection import TraceSelectionState
    from app.gui.yig_fitting_window import YigMirrorFittingWindow

    power = np.column_stack([V.synthetic_trace(50, order, seed=i)[1] for i, order in enumerate((2, 2, 1))])
    meta = SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=V.F_GRID * 1e6, n_entries=3,
                           complex=False, channel=SimpleNamespace(unit="linear power"))
    axis = SimpleNamespace(channel=SimpleNamespace(name="Current", unit="mA"), values=np.arange(11, 14))
    experiment = SimpleNamespace(vector_traces={"VNA - S21": meta}, step_axes=[axis], channels={},
                                 get_data=lambda *args, entry_slice=None, **kwargs: (
                                     power if entry_slice is None else power[:, entry_slice]),
                                 display_name="batch_debg",
                                 data_identity="batch-test", source_path="batch_debg.nc")
    viewer = QWidget()
    viewer.experiment = experiment
    viewer._active_pane_id = 0
    viewer._export_mode_for_pane = lambda _pane: 0
    viewer._export_channel_name = lambda _pane, _mode: "VNA - S21"
    axis_candidate = SimpleNamespace(source="vector", domain="points", base_channel="VNA - S21")
    viewer._export_1d_context = lambda _pane: (axis_candidate, axis_candidate, None, 1)
    viewer.log_entries = SimpleNamespace(current_row=lambda: 1)
    viewer.trace_selection = TraceSelectionState(range(3), initial=1)
    viewer.trace_selection.toggle_select(2)
    window = YigMirrorFittingWindow(experiment, viewer)
    panel = window.cpaep
    panel.config = V.light_config(multistart=4, profile_n_grid=(1.5, 6.0, 0.15))

    def wait_for(check, seconds=45):
        deadline = time.monotonic() + seconds
        while not check() and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert check(), panel.status.text()

    def adjust_selection(dialog):
        assert dialog.items.item(1).checkState() == Qt.CheckState.Checked
        assert "13 mA" in dialog.items.item(2).text()
        dialog.items.item(1).setCheckState(Qt.CheckState.Unchecked)
        dialog.items.item(0).setCheckState(Qt.CheckState.Checked)
        return QDialog.DialogCode.Accepted

    entered = Event()

    def block_until_cancelled(*args, **kwargs):
        entered.set()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            checkpoint()
            time.sleep(0.005)
        pytest.fail("Cancellation did not reach the worker.")

    try:
        panel.import_traces.click()
        assert panel.trace_choices["VNA - S21"] == (1, 2)
        monkeypatch.setattr(cpaep_panel._TracePicker, "exec", adjust_selection)
        panel.choose_traces.click()
        assert panel.trace_choices["VNA - S21"] == (0, 2)
        with monkeypatch.context() as stop:
            stop.setattr(cpaep_panel, "run_trace_selection", block_until_cancelled)
            panel.run_button.click()
            wait_for(entered.is_set, seconds=3)
            assert panel.cancel_button.isEnabled()
            panel.cancel_button.click()
            wait_for(lambda: not panel.busy, seconds=3)
            assert "已中斷" in panel.status.text()
            assert panel.run_button.isEnabled() and panel.bundle is None
        panel.run_button.click()
        wait_for(lambda: not panel.busy)
        assert panel.result_picker.count() == 2
        assert [b.entry for b in panel.trace_run.results] == [0, 2]
        assert panel.bundle.quartic.reference.fits["free"].values["n"] == pytest.approx(4, abs=0.2)
        panel.result_picker.setCurrentIndex(1)
        assert panel.bundle.quartic.reference.fits["free"].values["n"] == pytest.approx(2, abs=0.2)
        assert "Trace 3" in panel.result_picker.currentText()
        scaling = window.ep_scaling
        panel.refine_trace.click()
        assert window.ep_workspace.currentWidget() is scaling
        assert scaling.entry.value() == 3
        assert scaling.use_ep_input.isChecked()
        wait_for(lambda: scaling.result is not None)
        np.testing.assert_allclose(scaling.trace.values, panel.bundle.quartic.r)
        scaling.use_ep_input.setChecked(False)
        wait_for(lambda: scaling.result is not None)
        np.testing.assert_allclose(scaling.trace.values, power[:, 2])
        scaling.use_ep_input.setChecked(True)
        wait_for(lambda: scaling.result is not None)
        scaling.add_to_report.click()
        assert "已加入 Trace 3" in scaling.status.text()
        assert panel.trace_run.results[0].scaling_report is None
        assert panel.bundle.scaling_report.result is scaling.result
        scaling.back.click()
        assert window.ep_workspace.currentWidget() is panel
        assert "已加入單條精調" in panel.summary.text()
        monkeypatch.setattr(type(panel.window()), "ask_export",                     # v1.1.0: the export window
                            lambda _self, **_kw: {"folder": str(tmp_path), "name": "", "language": "zh"})
        panel.export_button.click()
        wait_for(lambda: not panel.exporting)
        target, = tmp_path.glob("EP_batch_debg_多Trace_*")
        for name in ("Trace_0001", "Trace_0003"):
            assert {item.name for item in (target / name).iterdir()} == {PDF_NAME, "圖檔", "pdf", "csv"}
        plain, refined = target / "Trace_0001", target / "Trace_0003"
        assert not (plain / "csv" / "table_ep_scaling.csv").exists()
        assert (refined / "csv" / "table_ep_scaling.csv").is_file()
        assert (refined / "圖檔" / "fig_ep_scaling_fit.png").is_file()
        assert (refined / "pdf" / "fig_ep_scaling_windows.pdf").is_file()
        for directory, has_scaling in ((plain, False), (refined, True)):
            reader = PdfReader(directory / PDF_NAME)
            text = "\n".join(page.extract_text() for page in reader.pages)
            assert ("單條精調（EP Scaling）" in text) == has_scaling
            with ZipFile(io.BytesIO(reader.attachments[ATTACHMENT][0])) as archive:
                assert ("table_ep_scaling.csv" in archive.namelist()) == has_scaling
        index = target / "csv" / "table_traces.csv"
        with index.open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        assert [int(row["trace_1based"]) for row in rows] == [1, 3]
        assert all((index.parent / row["report_pdf"]).is_file() for row in rows)
    finally:
        window.close()
        viewer.close()


def test_progress_fractions_are_monotonic_and_reach_one():
    seen = []
    f, current, s = V.synthetic_map("LR")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    cfg = CPAEPConfig(bootstrap=20, multistart=4, map_bootstrap=2, profile_n_grid=(2.0, 6.0, 0.2))
    run_analysis(ds, cfg, normalisation="already", sections=("quartic", "merging", "map"),
                 progress=lambda message, fraction: seen.append(fraction))
    assert seen[-1] == 1.0
    assert all(b >= a - 1e-12 for a, b in zip(seen, seen[1:]))
    assert len(seen) > 30


def test_conjugate_phase_convention_is_detected():
    from dataclasses import replace

    from app.analysis.yig_fitting.cpaep.pipeline import apply_phase_convention

    f, current, s = V.synthetic_map("RSMEP")
    ds = Dataset(f * 1e6, np.conj(s), True, current, "I", "mA", "S21", "conj RSMEP")
    for entry in (30, 45):                       # at the EP and away from it
        fixed, note = apply_phase_convention(ds, entry, CPAEPConfig(multistart=6))
        assert "共軛" in note, note
        np.testing.assert_allclose(fixed.values, s)
        _, note = apply_phase_convention(replace(ds, values=s), entry, CPAEPConfig(multistart=6))
        assert "沿用" in note, note


def test_advanced_settings_dialog_opens_and_keeps_every_value():
    """v1.0.11: text settings (pole model, geometry, phase convention) crashed the dialog; the 8-digit seed was
    clamped to 10 000 000 on OK."""
    from PySide6.QtWidgets import QApplication

    from app.analysis.yig_fitting.cpaep.config import CPAEPConfig
    from app.analysis.yig_fitting.ui.cpaep_panel import SettingsDialog

    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(CPAEPConfig())
    assert dialog.result_config() == CPAEPConfig()
    dialog.editors["expected_geometry"].setCurrentText("LR")
    assert dialog.result_config().expected_geometry == "LR"
    dialog.close()
    app.processEvents()
