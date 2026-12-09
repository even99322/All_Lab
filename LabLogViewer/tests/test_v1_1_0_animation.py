"""v1.1.0 Animation Demo: stage 1 (window, play bar, export) and A, the pulse from the measurement (synthetic data)."""

from __future__ import annotations

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _pump(qapp, ms=200):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def test_pulse_arrives_after_the_delay_and_echoes_show():
    from app.animation.pulse import propagate

    f = np.linspace(4e9, 6e9, 2001)
    one = propagate(f, 0.8 * np.exp(-2j * np.pi * f * 3e-9))
    assert one.peak_delay_ns == pytest.approx(3.0, abs=0.01)
    assert one.transmitted == pytest.approx(0.64, rel=1e-3)               # |S21|² of the energy
    assert one.resolution_ns == pytest.approx(1.0) and one.window_ns == pytest.approx(1000)
    two = propagate(f, 0.6 * np.exp(-2j * np.pi * f * 2e-9) + 0.3 * np.exp(-2j * np.pi * f * 8e-9))
    from scipy.signal import find_peaks

    peaks, _ = find_peaks(two.output, height=0.1)
    assert two.t_ns[peaks] == pytest.approx([2.0, 8.0], abs=0.01)         # main pulse and the echo
    sweep = propagate(f, np.stack([0.8 * np.exp(-2j * np.pi * f * d) for d in (1e-9, 2e-9, 4e-9)], axis=1))
    assert sweep.output.shape[0] == 3 and sweep.peak_delay_ns == pytest.approx([1, 2, 4], abs=0.01)


def test_wrap_warning_when_the_echo_is_later_than_the_time_window():
    from app.animation.pulse import propagate

    f = np.linspace(4e9, 4.2e9, 41)                                         # 5 MHz steps: 200 ns window
    late = propagate(f, np.exp(-2j * np.pi * f * 190e-9))
    assert "wrap" in late.warnings


def test_power_only_channel_is_refused():
    from app.animation.pulse import propagate

    with pytest.raises(ValueError):
        propagate(np.linspace(1e9, 2e9, 101), np.ones(101))


def _viewer(qapp, tmp_path):
    from tests.test_v1_1_0_viewer_fixes import _viewer as make

    return make(qapp, tmp_path)


def test_menu_window_play_bar_and_label(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        assert window.animation_action.isEnabled()
        assert window.animation_action in window.analysis_menu.actions()
        anim = window.show_animation_window()
        _pump(qapp, 300)
        assert [anim.tabs.tabText(i) for i in range(4)] == ["A  Pulse", "B  Band gap", "C  EP", "D  GSE"]
        page = anim.page
        assert page.result is not None and page.frame_count() > 10
        texts = [t.get_text() for t in page.main.fig.texts]
        assert any("inverse Fourier" in t or "反傅立葉" in t for t in texts)          # the basis label
        anim.toggle_play()
        _pump(qapp, 400)
        assert anim.slider.value() > 0                                        # it plays
        anim.pause()
        anim.step(1)
        assert page.frame == anim.slider.value()
        page.mode.setCurrentIndex(1)                                          # sweep map: one frame per trace
        _pump(qapp, 200)
        assert page.frame_count() == 6 and anim.slider.maximum() == 5
        page.mode.setCurrentIndex(2)                                          # 3D surface
        _pump(qapp, 200)
        anim.slider.setValue(3)
        assert page.frame == 3
        anim.tabs.setCurrentIndex(2)                                          # EP: needs a fit first
        assert anim.page.missing.isVisibleTo(anim) and not anim.play_button.isEnabled()
        anim.close()
    finally:
        window.close()


@pytest.mark.parametrize("kind", ["MP4", "GIF"])
def test_video_export_white_with_the_label(qapp, tmp_path, kind):
    window = _viewer(qapp, tmp_path)
    try:
        anim = window.show_animation_window()
        _pump(qapp, 300)
        path = anim.write_video(str(tmp_path / "out"), "Run 1", kind, 15, 1.0, 720, True)
        assert os.path.isfile(path) and os.path.basename(path).startswith("Run 1_")
        if kind == "GIF":
            from PIL import Image

            image = Image.open(path)
            assert image.n_frames == 15
            assert image.convert("RGB").getpixel((image.width - 3, image.height - 3)) == (255, 255, 255)
        else:
            assert os.path.getsize(path) > 1000
        anim.close()
    finally:
        window.close()


# -- C: EP ---------------------------------------------------------------------------------------------------------
def _lr_model():
    from app.analysis.yig_fitting.cpaep.models import GEOMETRIES
    from app.animation.ep import EPModel

    g1 = g2 = 1.0
    k1 = (g1 + g2) / 2                       # 2κ1 = γ1 + γ2
    k2 = g2 ** 2 / (4 * k1)                  # g = 2√(κ1κ2) = γ2: the CPA EP of the zeros at Δ21 = 0
    return EPModel("LR", dict(f1=5000.0, g1=g1, g2=g2, k1=k1, k2=k2, c=1.0, f_off=0.0), GEOMETRIES["LR"],
                   0.0, 0.0, "PASS", "", 1.02, "synthetic")


def test_ep_three_regimes_and_no_oscillation_at_the_ep():
    from app.animation.ep import default_duration, evolve

    m = _lr_model()
    t = np.linspace(0, default_duration(m), 600)
    at = evolve(m.matrices(0.0)[1], t, scale=m.rate_scale())
    assert at.regime == "at" and abs(at.split) < 1e-6
    turns = np.sum(np.diff(np.sign(np.diff(at.share[:, 0]))) != 0)
    assert turns <= 1                                               # no back-and-forth at the EP
    below = evolve(m.matrices(0.0, g2=0.3)[1], t, scale=m.rate_scale())
    above = evolve(m.matrices(0.0, g2=2.0)[1], t, scale=m.rate_scale())
    assert below.regime == "below" and above.regime == "above"
    assert np.sum(np.diff(np.sign(np.diff(below.share[:, 0]))) != 0) >= 3   # energy goes back and forth
    assert at.share[0, 0] == pytest.approx(1.0)                     # starts in YIG 1


def test_one_loop_around_the_ep_swaps_the_eigenvalues():
    from app.animation.ep import riemann

    s = riemann(_lr_model(), n=30, loops=2, points=200)
    half = s.loop.shape[0] // 2
    assert abs(s.loop_values[half, 0] - s.loop_values[0, 1]) < 0.05     # one loop: swapped
    assert abs(s.loop_values[-1, 0] - s.loop_values[0, 0]) < 0.05       # two loops: back


def test_ep_page_receives_a_model_and_plays(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        anim = window.send_to_animation(_lr_model().to_dict())
        _pump(qapp, 300)
        assert anim.tabs.currentIndex() == 2
        page = anim.page
        assert not page.missing.isVisibleTo(anim) and page.frame_count() == 240
        assert any("two coupled modes" in t.get_text() or "兩模耦合" in t.get_text() for t in page.main.fig.texts)
        assert "EP" in page.readout.text()
        anim.slider.setValue(120)
        assert page.frame == 120
        page.delta.setValue(3.0)
        page._delta_typed()
        assert page.evolution.regime == "below"
        page._go_to_ep()
        assert page.evolution.regime == "at"
        page.gamma2.setValue(0.3)                                         # less loss on YIG 2: real split
        page._rebuild()
        assert page.evolution.regime == "below" and "μs" in page.readout.text()
        page._reset_gamma2()
        assert page.evolution.regime == "at"
        page.view.setCurrentIndex(1)                                      # Riemann surface
        _pump(qapp, 200)
        assert page.surface is not None and anim.slider.maximum() == page.surface.loop.shape[0] - 1
        anim.slider.setValue(100)
        headers, rows = page.frame_rows()
        assert headers[0] == "delta_MHz" and rows
        anim.close()
    finally:
        window.close()


def test_ep_model_from_a_real_run_and_its_export_file(tmp_path):
    import json

    from app.analysis.yig_fitting.cpaep import validate as V
    from app.analysis.yig_fitting.cpaep.config import CPAEPConfig
    from app.analysis.yig_fitting.cpaep.pipeline import run_analysis
    from app.analysis.yig_fitting.cpaep.preprocess import Dataset
    from app.analysis.yig_fitting.cpaep.report import export
    from app.animation.ep import EPModel, model_from_bundle

    f, current, s = V.synthetic_map("LR")
    ds = Dataset(f * 1e6, s, True, current, "I", "mA", "S21", "synthetic")
    cfg = CPAEPConfig(bootstrap=0, multistart=4, map_bootstrap=0, profile_n_grid=(2.0, 6.0, 0.2))
    bundle = run_analysis(ds, cfg, normalisation="already", sections=("quartic", "map"))
    model = model_from_bundle(bundle)
    assert model.geometry == bundle.map.full.model and np.isfinite(model.chi2_red)
    out = export(bundle, tmp_path / "ep")
    saved = json.loads((out / "csv" / "animation_ep_model.json").read_text(encoding="utf-8"))
    assert EPModel.from_dict(saved).delta_ep == pytest.approx(model.delta_ep)


# -- B: band gap ---------------------------------------------------------------------------------------------------
def _step_model():
    from app.analysis.topic.theory import cell_abcd, bloch, model_gaps
    from app.animation.bloch import BlochModel

    m = BlochModel("step", dict(z_ratio=2.0, tau1_ns=0.05, tau2_ns=0.05, loss=0.002), 10, 2e9, 8e9, 0.98,
                   "band gap supported")
    f = np.linspace(m.f_lo_hz, m.f_hi_hz, 600)
    m.model_gaps = model_gaps(f, bloch(cell_abcd(f, m.model, m.params)))
    return m


def test_wave_matches_the_cell_model_and_decays_in_the_gap():
    from app.analysis.topic.theory import cell_abcd, finite_s
    from app.animation.bloch import field_at

    m = _step_model()
    gap = m.model_gaps[0]
    for f in (3e9, 0.5 * (gap["lo_hz"] + gap["hi_hz"])):
        fd = field_at(m, f)
        s21, s11 = finite_s(cell_abcd(np.array([f]), m.model, m.params), m.n_cells)
        assert abs(fd.s21) == pytest.approx(abs(s21[0]), rel=1e-6)       # same transmission as the fit model
        assert abs(fd.voltage[-1]) == pytest.approx(abs(s21[0]), rel=1e-6)
        assert abs(fd.s11) == pytest.approx(abs(s11[0]), rel=1e-6)
    fd = field_at(m, 0.5 * (gap["lo_hz"] + gap["hi_hz"]))
    v, x = np.abs(fd.voltage), fd.x_cells
    per_cell = np.log(v[np.argmin(abs(x - 1))] / v[np.argmin(abs(x - 5))]) / 4
    assert per_cell == pytest.approx(fd.ka.imag, rel=0.1)                # decays at Im(k·a) per cell


def test_band_gap_page_views(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        anim = window.send_to_animation(_step_model().to_dict())
        _pump(qapp, 300)
        page = anim.page
        assert anim.tabs.currentIndex() == 1 and page.frame_count() == page.CYCLE
        assert any("Bloch" in t.get_text() for t in page.main.fig.texts)
        anim.slider.setValue(10)
        for view, frames in ((1, page.SWEEP), (3, page.SWEEP)):
            page.view.setCurrentIndex(view)
            _pump(qapp, 200)
            assert page.frame_count() == frames
            anim.slider.setValue(frames // 2)
            assert page.frame == frames // 2
        page.view.setCurrentIndex(2)                                      # pulse
        _pump(qapp, 200)
        assert page.frame_count() > 50
        anim.slider.setValue(20)
        headers, rows = page.frame_rows()
        assert headers == ["position_cells", "envelope"] and rows
        anim.close()
    finally:
        window.close()


# -- D: GSE --------------------------------------------------------------------------------------------------------
def _gse_model():
    from app.animation.gse import GSEBranch, GSEModel

    f = np.linspace(4.8e9, 5.2e9, 41)
    branch = GSEBranch([(1.0, 0.0, 0.0), (0.8, 2.0, 0.3)], f, np.zeros_like(f), "multi-point interference")
    branch.krad_mhz = branch.krad(f)
    return GSEModel([branch], source="synthetic")


def test_far_field_is_the_radiative_width_and_cancels_at_the_dark_frequency():
    from app.animation.gse import GSEBranch, wave

    b = GSEBranch([(1.0, 0.0, 0.0), (1.0, 2.0, 0.0)], np.array([]), np.array([]))
    for f in (5.0e9, 5.1e9, 5.25e9):
        w = wave(b, f)
        assert abs(w.right) ** 2 == pytest.approx(float(b.krad(f)), abs=1e-9)
        assert abs(w.field[-1]) ** 2 == pytest.approx(float(b.krad(f)), abs=1e-9)
        assert abs(w.left) ** 2 == pytest.approx(float(b.krad(f)), abs=1e-9)
    assert float(b.krad(5.25e9)) < 1e-12                                   # 2πfτ = 21π: the waves cancel


def test_gse_page_views_and_dark_frequency(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        model = _gse_model()
        anim = window.send_to_animation(model.to_dict())
        _pump(qapp, 300)
        page = anim.page
        assert anim.tabs.currentIndex() == 3 and page.frame_count() == page.CYCLE
        assert any("giant-atom" in t.get_text() or "巨原子" in t.get_text() for t in page.main.fig.texts)
        page._go_dark()
        f = page.freq.value() * 1e9
        lo, hi = page._range()
        assert float(model.branches[0].krad(f)) <= float(np.min(model.branches[0].krad(np.linspace(lo, hi, 400)))) + 1e-3
        assert "dark" in page.readout.text() or "暗態" in page.readout.text()
        page.view.setCurrentIndex(1)
        _pump(qapp, 200)
        assert page.frame_count() == page.SWEEP
        anim.slider.setValue(50)
        headers, rows = page.frame_rows()
        assert headers[0] == "position_ns" and rows
        anim.close()
    finally:
        window.close()


def test_every_tab_has_a_page_and_no_placeholder_is_left(qapp, tmp_path):
    from app.animation import window as module

    assert not hasattr(module, "ModelPage")
    window = _viewer(qapp, tmp_path)
    try:
        anim = window.show_animation_window()
        kinds = [type(page).__name__ for page in anim.pages]
        assert kinds == ["PulsePage", "BandGapPage", "EPPage", "GSEPage"]
        anim.close()
    finally:
        window.close()


def test_export_background_white_or_same_as_the_screen(qapp, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QFileDialog

    window = _viewer(qapp, tmp_path)
    try:
        anim = window.show_animation_window()
        _pump(qapp, 300)
        assert anim.export_background.currentData() == "white"                # white by default
        figure = anim.page.main.fig
        figure.set_facecolor("#202124")                                         # a dark screen theme
        screen = anim.write_video(str(tmp_path / "v"), "", "GIF", 15, 1.0, 720, False)
        corner = Image.open(screen).convert("RGB").getpixel((2, 2))
        assert max(corner) < 80                                                 # same colour as the screen
        white = anim.write_video(str(tmp_path / "v"), "", "GIF", 15, 1.0, 720, True)
        assert Image.open(white).convert("RGB").getpixel((2, 2)) == (255, 255, 255)
        for choice, check in (("white", lambda c: c == (255, 255, 255)), ("screen", lambda c: max(c) < 80)):
            anim.export_background.setCurrentIndex(anim.export_background.findData(choice))
            target = str(tmp_path / f"frame_{choice}.png")
            monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, t=target, **k: (t, ""))
            figure.set_facecolor("#202124")
            anim.export_frame()
            assert check(Image.open(target).convert("RGB").getpixel((2, 2)))
        anim.close()
    finally:
        window.close()


# -- A with the reflection and a second trace (2026-12-06) ------------------------------------------------------
def _two_port_viewer(qapp, tmp_path):
    from app.core.axis_preset_store import AxisPresetStore
    from app.core.overlay_store import OverlayStore
    from app.gui.main_window import MainWindow
    from tests.test_v015b_debackground import _build_labber_file

    f = np.linspace(4.9e9, 5.1e9, 401)
    current = np.linspace(0, 1, 6)
    s21 = np.stack([0.9 * np.exp(-2j * np.pi * f * (20e-9 + c * 10e-9)) for c in current], axis=1)
    s11 = np.stack([0.4 * np.exp(-2j * np.pi * f * 40e-9) * np.ones_like(f) for _ in current], axis=1)
    path = _build_labber_file(tmp_path / "two_port.hdf5", {"VNA - S21": s21, "VNA - S11": s11}, f,
                              step_values=current)
    window = MainWindow(axis_preset_store=AxisPresetStore(tmp_path / "a.json"),
                        overlay_store=OverlayStore(tmp_path / "o.json"))
    window.resize(1400, 900)
    window.show()
    window.open_file(str(path))
    _pump(qapp, 400)
    return window


def test_pulse_shows_the_reflection_beside_the_transmission(qapp, tmp_path):
    window = _two_port_viewer(qapp, tmp_path)
    try:
        anim = window.show_animation_window({"channel": "VNA - S21", "entry": 0})
        _pump(qapp, 300)
        page = anim.pages[0]
        assert page.channel.currentData() == "VNA - S21" and page.reflection.currentData() == "VNA - S11"
        assert len(page._panels) == 2                                           # through and reflected
        through, reflected = page.results[("through", 0)], page.results[("reflected", 0)]
        assert float(through.peak_delay_ns) == pytest.approx(20.0, abs=1.0)
        assert float(reflected.peak_delay_ns) == pytest.approx(40.0, abs=1.0)
        assert "reflected" in page.readout.text() or "反射" in page.readout.text()
        headers, rows = page.frame_rows()
        assert headers[:4] == ["time_ns", "incident", "reflected", "through"] or "reflected" in headers
        page.compare.setChecked(True)                                           # a second trace: 2 × 2
        page.trace_b.setValue(6)
        _pump(qapp, 300)
        assert len(page._panels) == 4
        assert float(page.results[("through", 1)].peak_delay_ns) == pytest.approx(30.0, abs=1.0)
        anim.slider.setValue(50)                                               # one clock for all four
        times = {round(float(line.get_xdata()[-1]), 3) for _res, _part, line, _c, _d in page._panels}
        assert len(times) == 1
        page.mode.setCurrentIndex(1)                                            # sweep map: two maps
        _pump(qapp, 300)
        assert len(page._sweep_lines) == 2
        page.reflection.setCurrentIndex(0)                                      # "None": transmission only
        _pump(qapp, 300)
        assert len(page._sweep_lines) == 1
        anim.close()
    finally:
        window.close()


def test_ep_compares_two_detunings_on_one_clock(qapp, tmp_path):
    window = _viewer(qapp, tmp_path)
    try:
        anim = window.send_to_animation(_lr_model().to_dict())
        _pump(qapp, 300)
        page = anim.page
        page.gamma2.setValue(0.3)                                      # make "away from the EP" exchange energy
        page.compare.setChecked(True)
        page.delta_b.setValue(0.0)
        page.delta.setValue(0.0)
        page._reset_gamma2()                                           # left column: at the EP
        page.gamma2.setValue(1.0)
        page.delta_b.setValue(2.0)
        page.delta_b.editingFinished.emit()
        _pump(qapp, 200)
        assert page.evolution.regime == "at" and page.evolution_b.regime != "at"
        assert len(page._columns) == 2
        anim.slider.setValue(100)
        cursors = {round(float(c.get_xdata()[0]), 6) for _e, _b, _l, c in page._columns}
        assert len(cursors) == 1                                       # the same moment in both
        headers, rows = page.frame_rows()
        assert "compared_share_YIG1" in headers and rows
        assert "Compared Δ21" in page.readout.text() or "對照 Δ21" in page.readout.text()
        page.compare.setChecked(False)
        _pump(qapp, 100)
        assert len(page._columns) == 1
        anim.close()
    finally:
        window.close()


def test_texts_in_the_plots_follow_the_plot_colours(qapp, tmp_path):
    """EP labels and titles drawn in the plots are light on a dark plot theme and dark on white (2026-12-06)."""
    from matplotlib.colors import to_hex

    from app.theme import DARK_PLOT, WHITE_PLOT

    window = _viewer(qapp, tmp_path)
    try:
        anim = window.send_to_animation(_lr_model().to_dict())
        _pump(qapp, 300)
        canvas = anim.page.main
        marked = [t for ax in canvas.fig.get_axes() for t in ax.texts if getattr(t, "_lv_foreground", False)]
        assert len(marked) >= 3                                          # YIG 1, YIG 2 and the title
        canvas.apply_scientific_plot_appearance(DARK_PLOT, draw=False)
        assert {to_hex(t.get_color()) for t in marked} == {to_hex(DARK_PLOT.text)}
        canvas.apply_scientific_plot_appearance(WHITE_PLOT, draw=False)
        assert {to_hex(t.get_color()) for t in marked} == {to_hex(WHITE_PLOT.text)}
        anim.close()
    finally:
        window.close()
