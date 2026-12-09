"""v1.0.11: resonance-matched phase comparison moved into LabLogViewer (Compare Traces).

The physics checks are the standalone tool's tests (phase_compare_tool_claude/test_compare_phase.py),
plus: reading through LabLogViewer's reader gives exactly the tool's input, results match the tool
point for point, and the outputs open again."""

import importlib.util
from pathlib import Path

import h5py
import numpy as np
import pytest

from app.core import delay_compare as delay
from app.core import phase_compare as tool

ORIGINAL = Path(__file__).resolve().parents[2] / "phase_compare_tool_claude" / "compare_phase.py"


def synthetic(centers, phase_deg=0., delay_s=0.):
    start, step = 4e9, 2e5
    f = start + np.arange(10001) * step
    z = 1 - .6 / (1 + 1j * (f[:, None] - centers[None, :]) / 4e6)
    z *= np.exp(1j * (np.deg2rad(phase_deg) + 2 * np.pi * f[:, None] * delay_s))
    return tool.RawSweep(Path('synthetic.hdf5'), 'VNA - S21', start, step, z, abs(z) ** 2,
                         np.ones(len(centers), dtype=bool))


def config(**changes):
    cfg = tool.CompareConfig(no_plots=True)
    for key, value in changes.items():
        setattr(cfg, key, value)
    return cfg


# ---- the standalone tool's physics checks ---------------------------------------------------

def test_wrap_and_undefined_zero():
    a = np.exp(1j * np.deg2rad(np.array([179., -179.])))
    b = np.exp(1j * np.deg2rad(np.array([-179., 179.])))
    np.testing.assert_allclose(tool.phase_difference(a, b), [2., -2.], atol=1e-12)
    assert np.isnan(tool.phase_difference(np.array([0j]), np.array([1j]))[0])


def test_known_constant_phase():
    centers = np.linspace(4.1e9, 5.9e9, 61)
    result = tool.analyze(synthetic(centers), synthetic(centers, phase_deg=17), config())
    np.testing.assert_allclose(result['phase'], 17., atol=1e-7)
    assert result['mask'].all()


def test_different_resonance_sampling():
    first = synthetic(np.linspace(4.1e9, 5.9e9, 61))
    second = synthetic(np.linspace(4.112123456e9, 5.888654321e9, 59), phase_deg=-23)
    result = tool.analyze(first, second, config())
    zero = len(result['detuning']) // 2
    assert np.max(abs(tool.phase_change(-23., result['phase'][zero]))) < .05


def test_preserves_delay_phase_slope():
    centers = np.linspace(4.1e9, 5.9e9, 61)
    result = tool.analyze(synthetic(centers), synthetic(centers, phase_deg=17, delay_s=2e-9), config())
    absolute = result['f0'][None, :] + result['detuning'][:, None]
    expected = np.rad2deg(np.angle(np.exp(1j * (np.deg2rad(17) + 2 * np.pi * absolute * 2e-9))))
    assert np.max(abs(tool.phase_change(expected, result['phase']))) < .15


def _delay_sweep(centers, tau_s, offset_deg):
    start, step = 4e9, 1e6
    f = start + np.arange(2001) * step
    z = (1 - .6 / (1 + 1j * (f[:, None] - centers[None, :]) / 4e6)) * np.exp(
        1j * (np.deg2rad(offset_deg) - 2 * np.pi * f[:, None] * tau_s))
    return tool.RawSweep(Path('s.hdf5'), 'VNA - S21', start, step, z, abs(z) ** 2, np.ones(len(centers), dtype=bool))


def test_known_delay_removes_phase_and_wrong_sign_is_flagged():
    a = _delay_sweep(np.linspace(4.1e9, 5.9e9, 1500), 50e-9, 0.)
    b = _delay_sweep(np.linspace(4.113e9, 5.887e9, 1400), 25e-9, 33.)
    d = delay.evaluate(tool.analyze(a, b, config()), -25e-9)
    s = d['stats']
    assert s['delay_removed_global_offset']['rms_deg'] < 0.3
    assert s['no_delay_removed_global_offset']['rms_deg'] > 20 and d['explained_global'] > 0.99
    assert s['sign_check_opposite_delay_global_offset']['rms_deg'] > 10 * s['delay_removed_global_offset']['rms_deg']


# ---- LabLogViewer's reader gives the tool's input ---------------------------------------------

def _labber_file(tmp_path, name, centers_by_power, suffix="hdf5", phase=0.0):
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin, write_nc

    f = 4.9e9 + np.arange(1501) * 2e5
    current = np.arange(len(centers_by_power[0]), dtype=float)
    power = np.arange(len(centers_by_power), dtype=float)
    centers = np.array(centers_by_power)                                 # (power, current)
    z = (1 - .6 / (1 + 1j * (f[None, None, :] - centers.T[:, :, None]) / 3e6)) * np.exp(1j * np.deg2rad(phase))
    sweep = Sweep(name, [Axis("Current", "mA", current), Axis("Power", "dBm", power)],
                  [Chan("VNA - S21", "", z, "VNA", "Frequency", "Hz", f)])
    writer = write_labber_builtin if suffix == "hdf5" else write_nc
    return writer(sweep, tmp_path / f"{name}.{suffix}")


def test_reader_matches_the_tool_for_labber_and_nc_files(tmp_path):
    from app.core.labber_parser import load_experiment

    centers = [np.linspace(4.95e9, 5.10e9, 12), np.linspace(4.96e9, 5.11e9, 12)]
    path = _labber_file(tmp_path, "a", centers)
    with h5py.File(path, "r") as h:                                   # the tool's own reading
        raw = h['Traces/VNA - S21'][()]
        expected = raw[:, 0, :] + 1j * raw[:, 1, :]
        start, step = map(float, np.asarray(h['Traces/VNA - S21_t0dt'][()]).reshape(-1, 2)[0])
    experiment = load_experiment(str(path))
    try:
        sweep = tool.sweep_from_experiment(experiment, "VNA - S21")
    finally:
        experiment.close()
    np.testing.assert_array_equal(sweep.z, expected)                  # same traces, same order
    assert sweep.start_hz == pytest.approx(start) and sweep.step_hz == pytest.approx(step)
    nc = _labber_file(tmp_path, "b", centers, suffix="nc")
    experiment = load_experiment(str(nc))
    try:
        assert "VNA - S21" in tool.complex_channels(experiment)
        z = tool.sweep_from_experiment(experiment, "VNA - S21").z      # same traces (.nc orders its steps differently)
        key = lambda a: a[:, np.lexsort((a[700].imag, a[700].real))]
        np.testing.assert_allclose(key(z), key(expected))
    finally:
        experiment.close()


@pytest.mark.skipif(not ORIGINAL.exists(), reason="standalone tool not present")
def test_results_match_the_standalone_tool_point_for_point(tmp_path):
    spec = importlib.util.spec_from_file_location("compare_phase_original", ORIGINAL)
    original = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = original                                  # dataclasses look the module up
    try:
        spec.loader.exec_module(original)
    finally:
        sys.modules.pop(spec.name, None)
    centers = np.linspace(4.95e9, 5.10e9, 40)
    a = _labber_file(tmp_path, "first", [centers, centers + 1e6])
    b = _labber_file(tmp_path, "second", [centers + 3e5, centers + 1.3e6], phase=12.0)
    cfg = original.parse_args(['--first', str(a), '--second', str(b), '--no-plots', '--window-mhz', '5',
                               '--f0-step-mhz', '2'])
    theirs = original.analyze(original.read_sweep(a, 'VNA - S21'), original.read_sweep(b, 'VNA - S21'), cfg)
    from app.core.labber_parser import load_experiment
    ea, eb = load_experiment(str(a)), load_experiment(str(b))
    try:
        ours = tool.analyze(tool.sweep_from_experiment(ea, 'VNA - S21'), tool.sweep_from_experiment(eb, 'VNA - S21'),
                            config(window_mhz=5.0, f0_step_mhz=2.0))
    finally:
        ea.close(); eb.close()
    for key in ('f0', 'detuning', 'phase', 'mask', 'sensitivity'):
        np.testing.assert_array_equal(ours[key], theirs[key])


def test_outputs_open_again_for_labber_and_nc_sources(tmp_path):
    from app.core.labber_parser import load_experiment

    centers = np.linspace(4.95e9, 5.10e9, 40)
    for suffix in ("hdf5", "nc"):
        a = _labber_file(tmp_path, f"one_{suffix}", [centers, centers + 1e6], suffix=suffix)
        b = _labber_file(tmp_path, f"two_{suffix}", [centers + 3e5, centers + 1.3e6], suffix=suffix, phase=12.0)
        ea, eb = load_experiment(str(a)), load_experiment(str(b))
        try:
            first, second = tool.sweep_from_experiment(ea, 'VNA - S21'), tool.sweep_from_experiment(eb, 'VNA - S21')
        finally:
            ea.close(); eb.close()
        cfg = config(window_mhz=5.0, f0_step_mhz=2.0, channel='VNA - S21', output_dir=str(tmp_path / f"out_{suffix}"))
        result = tool.analyze(first, second, cfg)
        paths = tool.save_outputs(result, first, second, cfg)
        reopened = load_experiment(str(paths['unfiltered']))
        try:
            z = np.asarray(reopened.get_full_nd_array('VNA - S21', 'phase_deg')[1])
        finally:
            reopened.close()
        assert np.nanmax(np.abs(tool.phase_change(12.0, z))) < 0.5        # the stored phase is the difference
        assert paths['csv'].is_file() and paths['summary'].is_file()


# ---- stage 2: what makes the runs differ; stage 3: resonance parameters ------------------------

def _environment_sweep(centers, tau_s, offset_deg, gain_db=0.0, slope_db_per_ghz=0.0, ripple_period=None,
                       ripple_deg=0.0):
    start, step = 4e9, 1e6
    f = start + np.arange(2001) * step
    environment = 10 ** ((gain_db + slope_db_per_ghz * (f - 5e9) / 1e9) / 20) * np.exp(
        1j * (np.deg2rad(offset_deg) - 2 * np.pi * f * tau_s))
    if ripple_period:
        environment = environment * np.exp(1j * np.deg2rad(ripple_deg) * np.sin(2 * np.pi * f / ripple_period))
    z = (1 - .6 / (1 + 1j * (f[:, None] - centers[None, :]) / 4e6)) * environment[:, None]
    return tool.RawSweep(Path('s.hdf5'), 'VNA - S21', start, step, z, abs(z) ** 2, np.ones(len(centers), dtype=bool))


def test_difference_breakdown_recovers_delay_offset_gain_and_ripple():
    from app.core import difference_model

    first = _environment_sweep(np.linspace(4.1e9, 5.9e9, 1500), 50e-9, 0.)
    second = _environment_sweep(np.linspace(4.113e9, 5.887e9, 1400), 25e-9, 33., gain_db=0.5, slope_db_per_ghz=1.0,
                                ripple_period=37e6, ripple_deg=3.0)
    result = tool.analyze(first, second, config(max_sensitivity_deg=5.0))
    d = difference_model.explain(result)                                 # delay unknown: estimated
    assert d["delay_estimated"] and d["delay_ns"] == pytest.approx(-25.0, abs=0.05)
    assert d["gain_slope_db_per_ghz"] == pytest.approx(1.0, abs=0.05)
    # gain alone (same delay in both runs: no interpolation bias, see difference_model's note)
    same = tool.analyze(_environment_sweep(np.linspace(4.1e9, 5.9e9, 1500), 0., 0.),
                        _environment_sweep(np.linspace(4.113e9, 5.887e9, 1400), 0., 0., gain_db=0.5,
                                           slope_db_per_ghz=1.0), config())
    g = difference_model.explain(same)
    at_5ghz = g["gain_db"] + g["gain_slope_db_per_ghz"] * (5.0 - g["gain_at_ghz"])     # the line, read at 5 GHz
    assert at_5ghz == pytest.approx(0.5, abs=0.01) and g["gain_slope_db_per_ghz"] == pytest.approx(1.0, abs=0.01)
    assert abs(g["delay_ns"]) < 0.02
    assert d["phase_rms_after_delay_deg"] < 3.0 < d["phase_rms_offset_only_deg"]
    assert d["ripple_phase"]["period_hz"] == pytest.approx(37e6, rel=0.1)
    known = difference_model.explain(result, known_delay_s=-25e-9)       # a given delay is used as is
    assert not known["delay_estimated"] and known["delay_ns"] == pytest.approx(-25.0)
    assert any("Ripple" in line for line in difference_model.summary_lines(d))


def test_resonance_parameters_per_trace():
    from app.core.resonance_params import trace_parameters

    centers = np.linspace(4.5e9, 5.5e9, 30)
    sweep = _environment_sweep(centers, 0.0, 0.0)
    p = trace_parameters(sweep)
    assert np.allclose(p["f0_hz"], centers, atol=1e5)                    # within a tenth of a step
    assert np.allclose(p["width_hz"], 8e6, rtol=0.08)                    # |S|²: half depth at f − fc = ±4 MHz
    assert np.allclose(p["depth_db"], 10 * np.log10(1 / 0.4 ** 2), atol=0.15)
    flat = tool.RawSweep(Path('f.hdf5'), 'VNA - S21', 4e9, 1e6, np.ones((200, 3), complex), np.ones((200, 3)),
                         np.ones(3, bool))
    assert np.isnan(trace_parameters(flat)["f0_hz"]).all()               # no dip: NaN, not a fake value
