"""Coupled giant spin ensembles (Kockum PRL 120, 140404) and Bloch dispersion (Pozar ch. 8): simulate, then fit.
Synthetic data only."""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.analysis.topic import core, theory
from app.analysis.topic.theory import GiantMode



@pytest.fixture(autouse=True)
def _chinese_interface():
    """These panels are written in Chinese and the checks read their Chinese texts: run them in Chinese, whatever
    language an earlier test left the interface in (v1.1.0: the English interface now shows them in English)."""
    from app.localization import manager as localization

    active = localization._ACTIVE or localization.get_localization_manager()   # conftest starts each test fresh
    active.set_language("zh_TW")
    yield

def _cal(modes, sweep, f, noise=0.004, seed=1):
    rng = np.random.default_rng(seed)
    v = np.stack([theory.coupled_s21(f, x, modes, 0.95 * np.exp(0.3j), 0.0, f.mean()) for x in sweep], axis=1)
    v = v + noise * (rng.standard_normal(v.shape) + 1j * rng.standard_normal(v.shape))
    return core.Calibrated(f, v, True, np.asarray(sweep, float), "Current", "mA", "S21", "ref",
                           np.ones(len(sweep), bool), np.full(len(sweep), np.nan))


D = (0.25 + 10) / 5.0          # a quarter period at 5 GHz (+ 10 periods): φ = π/2 between neighbouring points


# ---- coupled giant spin ensembles -----------------------------------------------------------------------------
def test_one_coupling_point_is_the_notch_model():
    f = np.linspace(4.99e9, 5.01e9, 401)
    s = theory.coupled_s21(f, 0.0, [GiantMode([0.0], [0.6], 5.0e9, 0.0, 0.3)])
    assert np.max(np.abs(s - core.notch_model(f, 1.0, [core.Mode(5.0e9, 0.9, 0.6, 0.0)]))) < 1e-12


def test_one_giant_atom_dip_depth_is_its_interference_width():
    f = np.linspace(4.99e9, 5.01e9, 2001)
    mode = GiantMode([0.0, 1.03], [0.4, 0.4], 5.0e9, 0.0, 0.2)
    r = theory.rates(5.0e9, [mode])
    phi = 2 * np.pi * 5.0 * 1.03
    assert r["gamma"][0] == pytest.approx(0.8 + 0.8 * np.cos(phi))           # Γ = Σ_{n,m} √γγ cos φ
    assert r["lamb"][0] == pytest.approx(0.4 * np.sin(phi))                  # Σ_{n<m} √γγ sin φ
    s = theory.coupled_s21(f, 0.0, [mode])
    assert np.max(np.abs(1 - s)) == pytest.approx(r["gamma"][0] / (r["gamma"][0] + 0.2), rel=2e-3)


def test_nested_pair_matches_wang_2022():
    """Wang et al., Nat. Commun. 13, 7580: J ∝ sin φ₁ + sin(φ₁ + φ₂), Γ_coll ∝ cos φ₁ + cos(φ₁ + φ₂)."""
    a, b = GiantMode([0.0, 3.1], [0.5, 0.5], 5e9, 0, 0), GiantMode([0.7, 2.2], [0.3, 0.3], 5e9, 0, 0)
    r = theory.rates(5.3e9, [a, b])
    p1, p2 = 2 * np.pi * 5.3 * 0.7, 2 * np.pi * 5.3 * 1.5      # outer→inner and inner→inner phases
    pairs = [0.7, 2.2, 3.1 - 0.7, 3.1 - 2.2]
    k = np.sqrt(0.5 * 0.3)
    assert r["g"][(0, 1)] == pytest.approx(sum(k / 2 * np.sin(2 * np.pi * 5.3 * d) for d in pairs))
    assert r["coll"][(0, 1)] == pytest.approx(sum(k * np.cos(2 * np.pi * 5.3 * d) for d in pairs))
    # symmetric nesting (inner centred): the four terms pair up into Wang's two-term form
    a2, b2 = GiantMode([0.0, 2.9], [0.5, 0.5], 5e9, 0, 0), GiantMode([0.7, 2.2], [0.3, 0.3], 5e9, 0, 0)
    r2 = theory.rates(5.3e9, [a2, b2])
    assert r2["g"][(0, 1)] == pytest.approx(k * (np.sin(p1) + np.sin(p1 + p2)))
    assert r2["coll"][(0, 1)] == pytest.approx(2 * k * (np.cos(p1) + np.cos(p1 + p2)))


def test_topology_classification():
    assert theory.topology([0, 1], [2, 3]) == "separate"
    assert theory.topology([0, 3], [1, 2]) == "nested"
    assert theory.topology([1, 2], [0, 3]) == "nested"
    assert theory.topology([0, 2], [1, 3]) == "braided"


def test_braided_pair_has_decoherence_free_interaction():
    modes = [GiantMode([0, 2 * D], [0.5, 0.5], 5e9, 0, 0), GiantMode([D, 3 * D], [0.5, 0.5], 5e9, 0, 0)]
    r = theory.rates(5e9, modes)
    assert max(abs(x) for x in r["gamma"]) < 1e-9 and abs(r["coll"][(0, 1)]) < 1e-9
    assert r["g"][(0, 1)] == pytest.approx(0.5)


@pytest.mark.parametrize("name, pa, pb", [("braided", [0, 2 * D], [D, 3 * D]), ("nested", [0, 3 * D], [D, 2 * D]),
                                          ("separate", [0, D], [3 * D, 4 * D])])
def test_coupled_fit_recovers_topology_and_rates(name, pa, pb):
    f = np.linspace(4.93e9, 5.07e9, 351)
    sweep = np.linspace(-3, 3, 17)
    true = [GiantMode(list(pa), [0.5, 0.5], 5.0e9, 10e6, 0.2), GiantMode(list(pb), [0.5, 0.5], 5.0e9, -10e6, 0.2)]
    cal = _cal(true, sweep, f)
    start = [GiantMode([0, pa[1] - pa[0]], [0.45, 0.55], 5.0005e9, 9.7e6, 0.25),
             GiantMode([0, pb[1] - pb[0]], [0.55, 0.45], 4.9995e9, -10.3e6, 0.25)]
    res = theory.fit_coupled(cal, start, conj=False)
    rt, rf = theory.rates(5e9, true), res.at_crossing
    assert res.topologies[(0, 1)] == name, res.verdict
    assert abs(rf["g"][(0, 1)]) == pytest.approx(abs(rt["g"][(0, 1)]), abs=0.06)
    assert rf["coll"][(0, 1)] * np.sign(rf["g"][(0, 1)]) == pytest.approx(
        rt["coll"][(0, 1)] * np.sign(rt["g"][(0, 1)]), abs=0.06)
    assert rf["gamma"] == pytest.approx(rt["gamma"], abs=0.06)
    if name == "braided":
        assert any("無退相干" in n for n in res.notes)


# ---- Bloch dispersion -----------------------------------------------------------------------------------------
def test_s_to_abcd_round_trip_and_quarter_wave_bragg_gap():
    f = np.linspace(1e9, 8e9, 701)
    m = theory.cell_abcd(f, "step", dict(z_ratio=2.0, tau1_ns=0.1, tau2_ns=0.1, loss=0.0))
    s21, s11 = theory.finite_s(m, 6)
    mt = np.linalg.matrix_power(m, 6)
    a_, b_, c_, d_ = mt[:, 0, 0], mt[:, 0, 1] / 50, mt[:, 1, 0] * 50, mt[:, 1, 1]
    s22 = (-a_ + b_ - c_ + d_) / (a_ + b_ + c_ + d_)                       # the Z₁|Z₂ cell is not symmetric
    assert np.max(np.abs(theory.abcd_from_s(s11, s21, s21, s22) - mt)) < 1e-9
    gaps = theory.model_gaps(f, theory.bloch(m))
    centres = [(g["lo_hz"] + g["hi_hz"]) / 2 for g in gaps]
    assert centres[0] == pytest.approx(2.5e9, rel=0.01)                     # quarter-wave stack: f = 1/(4τ)
    # analytic edges: cos(ka) = cos²θ − ½(r + 1/r) sin²θ = −1  →  cos θ = ±(r − 1)/(r + 1)
    theta_edge = np.arccos((2.0 - 1) / (2.0 + 1))
    assert gaps[0]["lo_hz"] == pytest.approx(theta_edge / (2 * np.pi * 0.1e-9), rel=0.01)


@pytest.mark.parametrize("model, true", [
    ("step", dict(z_ratio=2.5, tau1_ns=0.12, tau2_ns=0.08, loss=0.003)),
    ("loaded", dict(tau_ns=0.2, c_pf=0.6, loss=0.002)),
])
def test_bloch_fit_recovers_the_cell_and_measured_bloch_phase(model, true):
    rng = np.random.default_rng(3)
    f = np.linspace(1e9, 8e9, 1401)
    m = theory.cell_abcd(f, model, true)
    s21, s11 = theory.finite_s(m, 8)
    mt = np.linalg.matrix_power(m, 8)
    s22 = (-mt[:, 0, 0] + mt[:, 0, 1] / 50 - mt[:, 1, 0] * 50 + mt[:, 1, 1]) * s21 / 2
    s22 = s22 + 0.002 * (rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size))
    s21 = s21 + 0.002 * (rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size))
    s11 = s11 + 0.002 * (rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size))
    tdb = 20 * np.log10(np.abs(s21))
    bands = core.stopbands(f, tdb, -10, 20e6)
    res = theory.fit_bloch(f, tdb, 8, model, {k: v * 1.25 for k, v in true.items()}, s11, s21, bands, s22=s22)
    assert res.r2_db > 0.98 and res.verdict.startswith("帶隙支持")
    for key in ("z_ratio", "tau1_ns", "tau_ns", "c_pf"):
        if key in true:
            assert res.params[key] == pytest.approx(true[key], rel=0.02)
    ka = theory.bloch(m)
    ok = (np.imag(ka) < 0.01) & np.isfinite(res.measured_ka.real)
    fold = np.mod(res.measured_ka.real[ok], 2 * np.pi)
    fold = np.where(fold > np.pi, 2 * np.pi - fold, fold)
    assert np.median(np.abs(fold - ka.real[ok])) < 0.03
    gap = (np.imag(ka) > 0.05) & np.isfinite(res.measured_ka.imag)
    assert np.median(np.abs(res.measured_ka.imag[gap] - ka.imag[gap])) < 0.03


# ---- in the window --------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def _no_plot_errors(canvas):
    texts = [t.get_text() for ax in canvas.fig.axes for t in ax.texts]
    return not any("無法畫圖" in t for t in texts)


def test_band_gap_panel_runs_bloch(qapp, tmp_path):
    from tests.test_topic_analysis import _close, _experiment, _window

    f = np.linspace(1e9, 8e9, 1401)
    s21, _ = theory.finite_s(theory.cell_abcd(f, "loaded", dict(tau_ns=0.2, c_pf=0.6, loss=0.002)), 8)
    z = np.stack([s21, s21], axis=1)
    window, viewer = _window(_experiment(f, z, [0.0, 1.0], source=str(tmp_path / "bloch_debg.nc")))
    try:
        window.show_step("gap")
        panel = window.topic.gap
        panel.cells.setValue(8)
        panel.bloch.setChecked(True)
        panel.cell_model.setCurrentIndex(list(theory.CELL_MODELS).index("loaded"))
        assert panel.cell_pages.currentIndex() == 1
        panel.run_button.click()
        panel.wait(180000)
        assert panel.result is not None and panel.result.bloch is not None, panel.status.text()
        assert "帶隙支持" in panel.verdict.text()
        for canvas in (panel.bloch_plot, panel.cellfit_plot):
            panel.center.setCurrentWidget(canvas)
            qapp.processEvents()
            assert _no_plot_errors(canvas)
        # v1.1.0: the Bloch fit goes to the Animation Demo (B) and is saved for Load Result…
        assert panel.animation_button.isVisibleTo(panel.bar)
        from app.animation.window import AnimationWindow

        def send(data):                                   # what the Viewer (MainWindow) does
            shown = AnimationWindow(viewer)
            shown.receive(data)
            return shown

        viewer.send_to_animation = send
        anim = panel.send_to_animation()
        assert anim is not None and anim.tabs.currentIndex() == 1 and anim.page.model.n_cells == 8
        saved = panel.write_animation_result(str(tmp_path / "gap.csv"))
        import json

        from app.animation.bloch import BlochModel

        assert BlochModel.from_dict(json.loads(open(saved, encoding="utf-8").read())).model == "loaded"
        anim.close()
    finally:
        _close(window, viewer)


def test_gse_panel_shows_the_coupled_model(qapp, tmp_path):
    from tests.test_topic_analysis import _close, _experiment, _window

    f = np.linspace(4.93e9, 5.07e9, 351)
    sweep = np.linspace(-3, 3, 17)
    true = [GiantMode([0, 2 * D], [0.5, 0.5], 5.0e9, 10e6, 0.2), GiantMode([D, 3 * D], [0.5, 0.5], 5.0e9, -10e6, 0.2)]
    cal = _cal(true, sweep, f)
    cres = theory.fit_coupled(cal, [GiantMode([0, 2 * D], [0.5, 0.5], 5e9, 10e6, 0.2),
                                    GiantMode([0, 2 * D], [0.5, 0.5], 5e9, -10e6, 0.2)], conj=False)
    window, viewer = _window(_experiment(f, cal.values, sweep, source=str(tmp_path / "cgse_debg.nc")))
    try:
        window.show_step("gse")
        panel = window.topic.gse
        assert panel.coupled.text() and panel.offset_lo is not None and panel.mirror.isChecked()
        res = core.MultiGSEResult([], [], "多點干涉候選", [])
        res.coupled, res.coupled_error, res.cal = cres, "", cal
        panel.show_result(res)
        assert "交織" in panel.verdict.text() and "無退相干" in panel.summary.text()
        for canvas in (panel.rate_plot, panel.layout_plot, panel.map_compare):
            panel.center.setCurrentWidget(canvas)
            qapp.processEvents()
            assert _no_plot_errors(canvas)
        assert len(panel.map_compare.fig.axes) == 2
    finally:
        _close(window, viewer)


# ---- any port pair (S11 … S44) ---------------------------------------------------------------------------------
def test_port_pairs_and_partner_channels():
    from app.analysis.topic import ports

    chans = ["VNA - S11", "VNA - S33", "VNA - S34", "VNA - S43", "VNA - S44", "ZNA - S43", "VNA - S21"]
    assert ports.s_label("VNA - S43") == "S43" and ports.describe("VNA - S43") == "透射 S43：埠 3 → 4"
    assert ports.describe("VNA - S22") == "反射 S22：埠 2" and ports.is_reflection("S22") and ports.is_transmission("S14")
    pr = ports.partners(chans, "VNA - S43")
    assert pr == dict(s11="VNA - S33", s21="VNA - S43", s12="VNA - S34", s22="VNA - S44")
    assert ports.partners(chans, "ZNA - S43")["s11"] == "VNA - S33"           # no ZNA S33: any instrument
    assert ports.partners(chans, "VNA - S21") == dict(s11="VNA - S11", s21="VNA - S21", s12=None, s22=None)
    for i in range(1, 5):
        for j in range(1, 5):
            name = f"S{i}{j}"
            assert ports.s_label(name) == name and ports.is_reflection(name) == (i == j)


def _multi_experiment(f, data, source):
    from types import SimpleNamespace

    def meta(name):
        return SimpleNamespace(x_name="Frequency", x_unit="Hz", x_values=f, n_entries=2, complex=True, n_points=f.size,
                               channel=SimpleNamespace(unit="", name=name))
    axis = SimpleNamespace(channel=SimpleNamespace(name="Current", unit="mA"), values=np.array([0.0, 1.0]))
    return SimpleNamespace(vector_traces={n: meta(n) for n in data}, step_axes=[axis], channels={},
                           get_data=lambda name, transform="raw", entry_slice=None: data[name],
                           get_step_values=lambda name: np.array([0.0, 1.0]), display_name="ports",
                           data_identity=f"ports-{source}", source_path=source)


def test_bloch_on_ports_3_to_4_uses_s34_and_s44(qapp, tmp_path):
    """An asymmetric Z₁|Z₂ cell measured from port 3 to port 4: the measured Bloch attenuation is right only with
    the output reflection S44, which the panel finds by itself."""
    from tests.test_topic_analysis import _close, _window

    rng = np.random.default_rng(4)
    f = np.linspace(1e9, 8e9, 1401)
    cell = theory.cell_abcd(f, "step", dict(z_ratio=2.5, tau1_ns=0.12, tau2_ns=0.08, loss=0.003))
    mt = np.linalg.matrix_power(cell, 8)
    a, b, c, d = mt[:, 0, 0], mt[:, 0, 1] / 50, mt[:, 1, 0] * 50, mt[:, 1, 1]
    den = a + b + c + d
    s = dict(s21=2 / den, s11=(a + b - c - d) / den, s22=(-a + b - c + d) / den, s12=2 * (a * d - b * c) / den)
    noise = lambda: 0.002 * (rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size))
    data = {f"VNA - S{k}": np.stack([v + noise(), v + noise()], axis=1)
            for k, v in (("43", s["s21"]), ("33", s["s11"]), ("34", s["s12"]), ("44", s["s22"]))}
    window, viewer = _window(_multi_experiment(f, data, str(tmp_path / "ports_debg.nc")))
    try:
        calib = window.topic.calib
        calib.channel.setCurrentIndex(calib.channel.findData("VNA - S43"))
        assert "埠 3 → 4" in calib.port_info.text() and "S33" in calib.port_info.text()
        window.show_step("gap")
        panel = window.topic.gap
        panel.cells.setValue(8)
        panel.bloch.setChecked(True)
        panel.cell_model.setCurrentIndex(0)
        for key, value in dict(z_ratio=3.0, tau1_ns=0.15, tau2_ns=0.1, loss=0.003).items():
            panel.cell_starts["step"][key].setValue(value)
        panel.run_button.click()
        panel.wait(240000)
        res = panel.result
        assert res is not None and res.bloch is not None, panel.status.text()
        assert res.reflection_channel == "VNA - S33"
        assert any("S33、S43、S34、S44" in n for n in res.bloch.notes)
        ka = theory.bloch(cell)
        gap = (np.imag(ka) > 0.05) & np.isfinite(res.bloch.measured_ka.imag)
        assert np.median(np.abs(res.bloch.measured_ka.imag[gap] - ka.imag[gap])) < 0.03
        assert "S43" in panel.gap_plot.fig.axes[0].get_ylabel() if panel.gap_plot.fig.axes else True
        # a reflection channel cannot give a Bloch dispersion
        calib.channel.setCurrentIndex(calib.channel.findData("VNA - S44"))
        window.topic.ctx.cal = None
        panel.run_button.click()
        panel.wait(240000)
        assert panel.result.bloch is None and "透射通道" in panel.result.bloch_error
    finally:
        _close(window, viewer)
