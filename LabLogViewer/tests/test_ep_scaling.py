import time
from types import SimpleNamespace

import numpy as np
import pytest

from app.analysis.yig_fitting.core.ep_scaling import (
    Settings, analyze, fit_power, fit_taylor, log_diagnostic, prepare_trace, select_points,
)
from app.core.transform_store import TransformSpec


CENTER = 5.0197e9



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

    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("exponent,expected", [(2, "quadratic"), (4, "quartic")])
def test_known_scaling_recovers_offset_center_and_exponent(exponent, expected):
    freq = CENTER + np.linspace(-2.5, 2.4, 301) * 1e6
    power = 0.0001 + 0.0002 * np.abs((freq - (CENTER + 3100)) / 1e6) ** exponent
    result = analyze(prepare_trace(freq, power, y_is_power=True), Settings((freq.min(), freq.max())))

    free = result.fits["free"]
    assert free.exponent == pytest.approx(exponent, abs=1e-5)
    assert free.center == pytest.approx(CENTER + 3100, abs=1)
    assert free.offset == pytest.approx(0.0001, abs=1e-8)
    assert free.amplitude == pytest.approx(0.0002, abs=1e-8)
    assert min(result.fits.values(), key=lambda fit: fit.aicc).model == expected
    assert sum(not window.issue for window in result.windows) >= 5


def test_noisy_quartic_has_window_intervals_and_explicit_noise_exclusion(tmp_path):
    from app.analysis.yig_fitting.core.ep_scaling_report import format_report, write_csv

    freq = CENTER + np.linspace(-2.4, 2.4, 401) * 1e6
    detuning = (freq - CENTER) / 1e6
    power = 1e-4 + 2e-4 * detuning ** 4 + np.random.default_rng(37).normal(0, 2e-6, freq.size)
    trace = prepare_trace(freq, power, y_is_power=True)
    result = analyze(trace, Settings((freq.min(), freq.max()), noise=0.00011, exclude_noise=True))
    fitted = result.fits["free"]
    assert abs(fitted.exponent - 4.0) < 0.03
    low, high = fitted.interval("exponent")
    assert low < fitted.exponent < high
    assert fitted.stderr["exponent"] > 0
    assert fitted.rmse > 0
    assert result.fits["quartic"].bic < result.fits["quadratic"].bic
    assert result.excluded["below noise floor"] > 0
    assert any(window.issue for window in result.windows)
    assert "Inconclusive" in result.assessment()
    report = format_report(trace, result, "Synthetic S11")
    assert "95% CI" in report and "AICc" in report and "Log–Log diagnostic" in report
    csv_path = tmp_path / "ep.csv"
    write_csv(csv_path, trace, result, "Synthetic S11")
    csv = csv_path.read_text(encoding="utf-8-sig")
    assert "Frequency (Hz),Experimental power" in csv and "Half-width (MHz)" in csv


def test_raw_values_and_viewer_transform_order():
    freq = np.array([5e9, 5.001e9, 5.002e9])
    complex_values = np.array([1 + 2j, 3 + 4j, .1j], dtype=np.complex64)
    power = np.array([5., 25., .01])
    db = 10 * np.log10(power)
    linear = np.array([-0.2, 0, 0.6], dtype=np.float32)
    for raw, unit in ((complex_values, ""), (db, "dB"), (linear, ""), (linear, "linear power")):
        trace = prepare_trace(freq, raw, value_unit=unit)
        np.testing.assert_array_equal(trace.x, freq)
        np.testing.assert_array_equal(trace.values, raw)
        assert trace.values.dtype == raw.dtype
        assert trace.linear_power == (unit == "linear power")
    magnitude = TransformSpec("Magnitude", "magnitude")
    transformed = prepare_trace(freq, complex_values, transform=magnitude)
    np.testing.assert_array_equal(transformed.values, np.abs(complex_values))
    assert not transformed.linear_power
    db_magnitude = TransformSpec("Magnitude", "magnitude", db=True)
    transformed = prepare_trace(freq, complex_values, transform=db_magnitude)
    np.testing.assert_allclose(transformed.values, 20 * np.log10(np.abs(complex_values)))
    assert not transformed.linear_power
    transformed = prepare_trace(freq / 1e6, complex_values, frequency_unit="MHz", transform=magnitude,
                                x_formula="x / 1000", x_unit="GHz", y_formula="y^2", y_is_power=True)
    np.testing.assert_allclose(transformed.frequency, freq)
    np.testing.assert_allclose(transformed.x, freq / 1e9)
    np.testing.assert_array_equal(transformed.values, np.abs(complex_values) ** 2)
    assert transformed.linear_power
    np.testing.assert_allclose(prepare_trace(freq, complex_values, transform="power").values, power)
    np.testing.assert_allclose(prepare_trace(freq, db, y_formula="10^(y/10)", y_is_power=True).values, power)
    transformed = prepare_trace(freq, linear, value_unit="linear power", y_formula="y - 0.1")
    np.testing.assert_allclose(transformed.values, linear - 0.1)
    np.testing.assert_array_equal(select_points(transformed, *freq[[0, -1]])[0], [True, True, True])
    with pytest.raises(ValueError):
        prepare_trace(freq, linear, y_formula="__import__('os')")


def test_mixed_fit_and_fixed_controls():
    freq = CENTER + np.linspace(-2, 2, 151) * 1e6
    delta = (freq - CENTER) / 1e6
    power = .03 * delta ** 2 + .007 * delta ** 4
    fit = fit_power(freq, power, "mixed", CENTER, fix_center=True, zero_offset=True)
    assert fit.center == CENTER and fit.offset == 0
    assert fit.quadratic == pytest.approx(.03)
    assert fit.amplitude == pytest.approx(.007)
    assert fit.interval("quadratic")[0] > 0


def test_log_slopes_use_both_sides_and_count_rejection_reasons():
    d = np.linspace(-2, 2, 81)
    freq = CENTER + d * 1e6
    power = 0.003 + .0002 * d ** 4
    fit = fit_power(freq, power, "quartic", CENTER, fix_center=True)
    log_input = power.copy()
    log_input[39] = -0.1
    log = log_diagnostic(freq, log_input, fit, noise=0.003001)
    assert log.excluded["zero detuning"] == 1
    assert log.excluded["nonpositive P − P₀"] == 1
    assert log.excluded["below noise floor"] > 0
    for side in log.sides.values():
        assert side.slope == pytest.approx(4, abs=1e-6)


def test_complex_taylor_recovers_both_components_and_rotates_c2():
    d = np.linspace(-1.5, 1.5, 301)
    coefficient = np.array([0, 0, .03 + .05j, -.01 + .017j])
    result = fit_taylor(CENTER + d * 1e6, np.polynomial.polynomial.polyval(d, coefficient), CENTER)
    np.testing.assert_allclose(result.coefficients, coefficient, atol=1e-10)
    assert result.stderr.shape == (4, 2)
    rotated = result.phase_aligned()
    assert rotated.coefficients[2].real == pytest.approx(abs(coefficient[2]))
    assert rotated.coefficients[2].imag == pytest.approx(0, abs=1e-10)


def test_analysis_tab_uses_raw_selected_trace_and_updates_when_trace_changes(qapp):
    from app.gui.yig_fitting_window import YigMirrorFittingWindow
    from PySide6.QtWidgets import QWidget

    freq = CENTER + np.linspace(-2, 2, 151) * 1e6
    delta = (freq - CENTER) / 1e6
    power = np.column_stack((1e-4 + 2e-4 * delta ** 2, 1e-4 + 2e-4 * delta ** 4))

    def read(channel, transform, entry_slice):
        assert channel == "S11" and transform == "raw"
        return power[:, entry_slice]

    metadata = SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=freq, n_entries=2,
                               complex=False, channel=SimpleNamespace(unit="linear power"))
    experiment = SimpleNamespace(vector_traces={"S11": metadata}, get_data=read, display_name="Synthetic",
                                 data_identity="synthetic", source_path="synthetic.nc")
    viewer = QWidget()
    window = YigMirrorFittingWindow(experiment, viewer)
    panel = window.ep_scaling

    def wait_for_exponent(n):
        deadline = time.monotonic() + 15
        while panel.result is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.015)
        assert panel.result is not None, panel.status.text()
        assert panel.result.fits["free"].exponent == pytest.approx(n, abs=1e-5)

    try:
        assert window.tabs.tabText(window.tabs.indexOf(window.ep_workspace)) == "EP"
        assert window.tabs.currentWidget() is window.ep_workspace
        assert window.ep_workspace.currentWidget() is window.cpaep
        assert "EP Scaling" not in [window.tabs.tabText(i) for i in range(window.tabs.count())]
        window.show()
        window.cpaep.refine_viewer.click()
        assert window.ep_workspace.currentWidget() is panel
        wait_for_exponent(2)
        panel.entry.setValue(2)
        panel.x_formula.setText("x/1e9")
        panel.x_unit.setCurrentText("GHz")
        panel.y_formula.setText("y / 2")
        panel.run.click()
        wait_for_exponent(4)
        assert panel.result.fits["free"].amplitude == pytest.approx(1e-4, abs=1e-8)
        assert panel.plot.fig.axes
        panel.view.setCurrentIndex(panel.view.findData("windows"))
        assert "half-width" in panel.plot.fig.axes[0].get_xlabel()
        panel.add_to_report.click()
        assert "請先完成" in panel.status.text()
        panel.back.click()
        assert window.ep_workspace.currentWidget() is window.cpaep
    finally:
        window.close()
        viewer.close()


@pytest.mark.parametrize("suffix", ["nc", "hdf5"])
def test_viewer_opens_local_synthetic_files_and_has_point_axes(qapp, tmp_path, suffix):
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin, write_nc
    from app.gui.main_window import MainWindow

    freq = CENTER + np.linspace(-2, 2, 121) * 1e6
    d = (freq - CENTER) / 1e6
    amplitude = np.stack([np.sqrt(1e-4 + 2e-4 * d ** 2), np.sqrt(1e-4 + 2e-4 * d ** 4)]) * np.exp(.38j)
    sweep = Sweep("Synthetic EP test", [Axis("Current", "mA", np.array([0., 1.]))],
                  [Chan("VNA - S11", "", amplitude, "VNA", "Frequency", "Hz", freq)])
    writer = write_nc if suffix == "nc" else write_labber_builtin
    path = writer(sweep, tmp_path / f"scaling.{suffix}")
    viewer = MainWindow()
    try:
        viewer.open_file(str(path))
        viewer.mode_combo.setCurrentIndex(0)
        x_original = viewer.x_combo.currentIndex()
        for combo in (viewer.x_combo, viewer.y_combo):
            option = combo.findText("# Number of Point")
            assert option >= 0
            info = combo.itemData(option)
            np.testing.assert_array_equal(viewer.mgr.get_axis_data(info), np.arange(1, freq.size + 1))
        viewer.x_combo.setCurrentIndex(viewer.x_combo.findText("# Number of Point"))
        viewer.update_plot()
        np.testing.assert_array_equal(viewer.plot_widget._curve.getData()[0], np.arange(1, freq.size + 1))
        viewer.x_combo.setCurrentIndex(x_original)
        y_original = viewer.y_combo.currentIndex()
        viewer.y_combo.setCurrentIndex(viewer.y_combo.findText("# Number of Point"))
        viewer.update_plot()
        np.testing.assert_array_equal(viewer.plot_widget._curve.getData()[1], np.arange(1, freq.size + 1))
        viewer.y_combo.setCurrentIndex(y_original)

        viewer.log_entries.select_row(1)
        window = viewer._open_yig_fitting_window()
        window.tabs.setCurrentWidget(window.ep_workspace)
        window.cpaep.refine_viewer.click()
        panel = window.ep_scaling

        def wait_for(check):
            deadline = time.monotonic() + 15
            while not check() and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.015)
            assert check(), panel.status.text()

        wait_for(lambda: panel.trace is not None)
        assert panel.entry.value() == 2
        selected = panel.channel.currentData()
        raw = viewer.experiment.get_data(selected, transform="raw", entry_slice=1)
        np.testing.assert_array_equal(panel.trace.values, raw)
        raw_lines = panel.plot.fig.axes[0].lines
        np.testing.assert_array_equal(raw_lines[0].get_ydata(), raw.real)
        np.testing.assert_array_equal(raw_lines[1].get_ydata(), raw.imag)
        assert panel.result is None

        viewer.transform_combo.setCurrentText("Magnitude")
        viewer.db_checkbox.setChecked(False)
        viewer.update_plot()
        panel.transform.setCurrentText("Magnitude")
        wait_for(lambda: panel.result is not None)
        xv, yv = viewer.plot_widget._curve.getData()
        np.testing.assert_array_equal(panel.trace.x, xv)
        np.testing.assert_array_equal(panel.trace.values, yv)
        np.testing.assert_array_equal(panel.trace.values, np.abs(raw))
        assert not panel.trace.linear_power

        if suffix == "nc":
            panel.transform.setCurrentIndex(panel.transform.findData("power"))
        else:
            panel.y_formula.setText("y^2")
            panel.y_is_power.setChecked(True)
            panel.run.click()
        wait_for(lambda: panel.result is not None)
        np.testing.assert_array_equal(panel.trace.values, np.abs(raw) ** 2)
        assert panel.trace.linear_power
        assert panel.result.fits["free"].exponent == pytest.approx(4, abs=2e-5)
        if suffix == "nc":
            panel.primary.setCurrentIndex(panel.primary.findData("quartic"))
            panel.offset.setCurrentIndex(panel.offset.findData(True))
            panel.show_all.setChecked(False)
            wait_for(lambda: panel.result is not None)
            assert panel.result.fits["quartic"].offset == 0
            assert panel.result.fits["quartic"].exponent == 4
            labels = [line.get_label() for line in panel.plot.fig.axes[0].lines]
            assert "Quartic" in labels and "Quadratic" not in labels and "Free Exponent" not in labels
    finally:
        viewer.close()
        qapp.processEvents()


# ---- v1.1.0 (2026-12-08): pole term, P₀ ≥ 0, dip-based range, pole-corrected Log–Log -------------------------
def _rsm_dip(n, noise=0.004, seed=1):
    from app.analysis.yig_fitting.cpaep.models import power_family

    freq = np.linspace(5019.6e6, 5029.7e6, 801)
    power = power_family(freq / 1e6, 5023.7, 1.6, n, 0.95, 0.0, 0.0)
    return freq, power + np.random.default_rng(seed).normal(0, noise, freq.size)


@pytest.mark.parametrize("n", [2, 4])
def test_whole_dip_gives_the_exponent_with_the_pole_term(n):
    freq, power = _rsm_dip(n)
    trace = prepare_trace(freq, power, y_is_power=True)
    result = analyze(trace, Settings((5020.4e6, 5026.8e6)))           # ±2Γ: the bare law read n ≈ 1.3 here
    free = result.fits["free"]
    assert free.exponent == pytest.approx(n, abs=0.15) and not free.issue
    assert free.gamma == pytest.approx(1.6, rel=0.1)
    assert free.offset >= 0
    assert result.log.corrected
    assert result.log.sides["Combined"].slope == pytest.approx(n, abs=0.3)
    valid = [w.exponent for w in result.windows if not w.issue]
    assert len(valid) >= 8 and np.median(valid) == pytest.approx(n, abs=0.3)


def test_linear_power_offset_is_never_negative():
    freq, power = _rsm_dip(4)
    fit = fit_power(freq, power - 0.02, "free", 5023.7e6, nonnegative_offset=True)
    assert fit.offset == 0 and any("P₀ held at 0" in note for note in fit.notes)


def test_suggested_range_follows_the_dip():
    from app.analysis.yig_fitting.core.ep_scaling import suggest_bounds

    freq, power = _rsm_dip(4)
    start, stop, center = suggest_bounds(freq, power)
    assert center == pytest.approx(5023.7e6, abs=0.1e6)
    assert 5.0 < (stop - start) / 1e6 < 8.0                              # ±1.5 half-depth widths (≈ ±3.2 MHz)
    assert suggest_bounds(freq, np.full_like(freq, 0.5)) is None


def test_tilted_dip_with_split_poles_keeps_both_sides_together():
    """A real dip is not symmetric. The first v1.1.0 model (one symmetric pole) pulled f₀ aside, and the two
    Log–Log sides then read different n (user's RSM EP trace: 5.5 / 4.6, free n 4.95)."""
    from app.analysis.yig_fitting.cpaep.models import power_family
    from app.analysis.yig_fitting.core.ep_scaling import suggest_bounds

    freq = np.linspace(5019.6e6, 5029.7e6, 801)
    power = power_family(freq / 1e6, 5023.7, 1.6, 4, 0.95, 0.08, 0.002, 0.8, 0.3)
    power = power + np.random.default_rng(2).normal(0, 0.004, freq.size)
    start, stop, _ = suggest_bounds(freq, power)
    result = analyze(prepare_trace(freq, power, y_is_power=True), Settings((start, stop)))
    free = result.fits["free"]
    assert free.exponent == pytest.approx(4, abs=0.2) and not free.issue
    assert free.center == pytest.approx(5023.7e6, abs=0.02e6)
    assert free.tilt == pytest.approx(0.08, abs=0.02)
    sides = result.log.sides
    assert abs(sides["Low frequency"].slope - sides["High frequency"].slope) < 0.4
    assert "quartic" in result.assessment().lower()


def test_refinement_says_when_it_is_not_the_trace_section4_analysed(qapp):
    from app.analysis.yig_fitting.ui.ep_scaling import EPScalingPanel

    freq = CENTER + np.linspace(-2, 2, 151) * 1e6
    delta = (freq - CENTER) / 1e6
    power = np.column_stack([1e-4 + 2e-4 * delta ** 4] * 3)
    metadata = SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=freq, n_entries=3,
                               complex=False, channel=SimpleNamespace(unit="linear power"))
    experiment = SimpleNamespace(vector_traces={"S11": metadata}, display_name="Synthetic",
                                 get_data=lambda channel, transform, entry_slice: power[:, entry_slice],
                                 data_identity="synthetic", source_path="synthetic.nc")
    fit = SimpleNamespace(values={"n": 4.02})
    reference = SimpleNamespace(entry=1, dataset=SimpleNamespace(channel="S11"),
                                quartic=SimpleNamespace(reference=SimpleNamespace(fits={"free": fit})))
    holder = {"bundle": None}
    panel = EPScalingPanel(experiment, lambda: ("S11", 0), reference=lambda: holder["bundle"])
    try:
        panel.use_viewer_trace()
        assert panel.trace_note.isHidden()                       # no §4 result yet: nothing to compare
        holder["bundle"] = reference
        panel.use_viewer_trace()
        assert not panel.trace_note.isHidden()
        assert "Trace 1" in panel.trace_note.text() and "Trace 2" in panel.trace_note.text()
        panel.entry.setValue(2)                                  # the same trace as §4, raw data
        assert "原始資料" in panel.trace_note.text()
    finally:
        panel.deleteLater()
