"""1.0.37：EP / CPAEP 即時擬合核心（M1）—— 報告第 14–18 節的校驗矩陣，加上輸出格式與即時一致性。"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pytest

from labcontrol.analysis.ep import EPConfig, MeasurementFrame, analyze_frame, synth
from labcontrol.analysis.ep import acceptance
from labcontrol.analysis.ep.audit import run_audit
from labcontrol.analysis.ep.live import LiveSession
from labcontrol.analysis.ep.result import dumps
from labcontrol.analysis.ep.tracking import Tracker


@pytest.fixture(scope="module")
def report():
    return acceptance.run({})


def test_acceptance_matrix_has_no_failures(report):
    fails = [r for r in report["rows"] if r["result"] == "FAIL"]
    assert not fails, json.dumps(fails, ensure_ascii=False, default=str)[:3000]
    ids = {r["test_id"] for r in report["rows"]}
    assert {"D-01", "D-02", "D-03", "D-04", "B-01", "B-02", "B-03", "B-04", "B-05", "F-01", "F-02", "F-03", "F-04",
            "F-05", "F-06", "F-07", "F-08", "P-01", "P-02", "R-01", "R-02", "R-03", "R-04", "E-01", "E-07"} <= ids
    # 沒有原始檔時，實測回歸與現場驗收明確列成未完成（不是假裝通過）
    nr = {r["test_id"] for r in report["incomplete"]}
    assert {"B-05", "R-01", "R-02", "R-03", "R-04", "E-01"} <= nr
    for r in report["rows"]:
        if r["result"] == "PASS" and r["test_id"].startswith(("D-", "B-", "F-")) and r["test_id"] != "FIT-02":
            assert r["input_hash"], r["test_id"]
    md = acceptance.markdown(report)
    assert "未完成項目" in md and "R-03" in md


def test_frame_is_immutable_and_float64():
    c = synth.case("F-04")
    fr = MeasurementFrame(frequency_Hz=c["f"], S_raw=c["S"].astype(np.complex64))
    assert fr.S_raw.dtype == np.complex128 and fr.source_dtype == "complex64"
    with pytest.raises(ValueError):
        fr.S_raw[0] = 0
    assert fr.input_hash() == MeasurementFrame(frequency_Hz=c["f"], S_raw=c["S"].astype(np.complex64)).input_hash()


def test_fitresult_json_contract():
    c = synth.case("F-04")
    r = analyze_frame(synth.make_frame(c["f"], c["S"], height_id="H1"))
    d = json.loads(dumps(r))
    for k in ("frame_id", "height_id", "input_hash", "background_id", "calibration_id", "fit_model", "fit_config_hash",
              "time_convention", "f_ref_Hz", "s_Hz", "coefficients", "zeros_Hz", "poles_Hz", "zero_discriminant_Hz2",
              "zero_gap_Hz", "centroid_imag_Hz", "local_slope_per_Hz", "complex_rms", "model_comparisons",
              "uncertainty_sources", "validity_flags", "state", "state_reasons", "solver_diagnostics", "acquired_at",
              "analyzed_at", "software_version"):
        assert k in d, k
    assert set(d["zeros_Hz"][0]) == {"real", "imag"} and "_plot" not in d
    assert d["state"] == "DOUBLE_ZERO_CANDIDATE"
    assert "CALIBRATION_UNKNOWN" in d["validity_flags"] and "PHYSICS_UNVERIFIED" in d["validity_flags"]
    # 距離 EP：逐項，不只一個分數
    de = d["distance_to_ep"]
    assert de["valid"] and de["gap_ratio"] < 1 and de["imag_ratio"] < 1


def test_cpaep_needs_calibration_physics_and_audit():
    c = synth.case("F-04")
    fr = synth.make_frame(c["f"], c["S"], height_id="H1", motion_state="stable", calibration_id="cal1", leakage_id="L1")
    r = analyze_frame(fr)
    reps = [synth.make_frame(c["f"], synth.add_noise(c["S_clean"], 2e-4, s), height_id="H1", motion_state="stable")
            for s in range(3)]
    a = run_audit(fr, r, repeats=reps)
    assert not a["flags"] and a["repeats"]["n"] == 3
    assert analyze_frame(fr, audit=a)["state"] == "DOUBLE_ZERO_CANDIDATE"            # 校準 / 物理未驗證
    top = analyze_frame(fr, audit=a, calibration_valid=True, physics_checked=True)
    assert top["state"] == "CPAEP_COMPATIBLE"
    assert any("不是證明精確 EP" in x for x in top["state_reasons"])


def test_audit_flags_window_sensitivity():
    f, F0 = synth.GRID, synth.F0
    S = synth.response(f, (F0 + 0j, F0 + 0j), synth.POLES, 0.8) * \
        synth.response(f, (F0 + 0.35e6 + 3e3j,), (F0 + 0.35e6 + 43e3j,), 1)
    fr = synth.make_frame(f, synth.add_noise(S, 2e-4, 2))
    r = analyze_frame(fr)
    a = run_audit(fr, r)
    assert "WINDOW_SENSITIVE" in a["flags"]
    assert analyze_frame(fr, audit=a)["state"] == "FIT_UNRELIABLE"


def test_live_session_keeps_frames_and_counts_skips():
    c = synth.case("F-02")
    ls = LiveSession()
    ls.set_height("H1")
    for _ in range(5):
        ls.submit(synth.make_frame(c["f"], c["S"]))
    assert len(ls.frames) == 5 and ls.skipped == 4
    fr, bg, cfg, gen = ls.take()
    assert ls.take() is None
    assert ls.accept(analyze_frame(fr, bg, cfg), gen)
    ls.set_motion("moving")
    fr2 = ls.submit(synth.make_frame(c["f"], c["S"]))
    assert fr2.motion_state == "moving" and fr2.height_id == "H1"


def test_tracker_best_current_not_lowest_db():
    tr = Tracker()
    for k, z in enumerate((150e3, 40e3, 10e3, 60e3)):
        f = synth.GRID
        zs = (synth.F0 - z / 2 + 0j, synth.F0 + z / 2 + 0j)
        S = synth.add_noise(synth.response(f, zs, synth.POLES, 0.8), 2e-4, k)
        r = analyze_frame(synth.make_frame(f, S, height_id="H1", I_node_A=0.1626 + k * 1e-5, motion_state="stable"),
                          restricted=False)
        tr.add(r)
    b = tr.summary()[0]
    assert abs(b["best_I_A"] - (0.1626 + 2e-5)) < 1e-9
    assert "需測鄰近高度" in tr.direction_hint()


def test_replay_labcontrol_nc(tmp_path):
    xr = pytest.importorskip("xarray")
    from labcontrol.analysis.ep.replay import replay

    c = synth.case("F-04")
    cur = np.array([160.0, 161.0, 162.0])
    data = np.stack([synth.add_noise(c["S_clean"], 2e-4, s) for s in range(3)])
    data[2] = np.nan                                                # 沒量到的格子
    ds = xr.Dataset({"S21": (("magnet_A", "frequency"), data)},
                    coords={"magnet_A": ("magnet_A", cur, {"units": "mA", "si_units": "A", "si_scale": 1000.0}),
                            "frequency": ("frequency", c["f"], {"units": "Hz"})},
                    attrs={"schema": "labcontrol-nc/1", "labcontrol": "{}"})
    p = tmp_path / "run.nc"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ds.to_netcdf(p, engine="h5netcdf", invalid_netcdf=True)
    s = replay(p, height_id="H0", out=tmp_path / "out")
    assert s["n"] == 2 and s["states"] == {"DOUBLE_ZERO_CANDIDATE": 2}
    lines = (tmp_path / "out" / "results.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["height_id"] == "H0"
    assert (tmp_path / "out" / "results.csv").read_text(encoding="utf-8").startswith("frame_id,height_id,I_node_A")
    assert (tmp_path / "out" / "fits.npz").exists()
    run = json.loads((tmp_path / "out" / "run.json").read_text(encoding="utf-8"))
    assert run["input"]["sha256"] and run["tracking"][0]["best_I_A"] in (0.16, 0.161)


def test_config_roundtrip():
    cfg = EPConfig(eps_gap_Hz=30e3, power_bands_Hz=((1e3, 2e3),))
    assert EPConfig.from_dict(json.loads(json.dumps(cfg.as_dict()))).hash() == cfg.hash()


# ---- 1.0.38 檢查後的修正 ----------------------------------------------------------------------
def _dev(f, f0=5.0248e9, n=4):
    return np.sqrt(1e-9 * np.abs((f - f0) / 1e3) ** n + 1e-6)


def _cable(f):
    return 0.3 * np.exp(-2j * np.pi * f * 60e-9)


def test_background_endpoint_rounding_is_not_out_of_band():
    """同一個範圍、點數不同：端點的浮點誤差不能讓整條判成背景沒涵蓋。"""
    from labcontrol.analysis.ep.background import Background
    from labcontrol.analysis.ep.power import deembed, fit_power

    fd = np.linspace(5.0198e9, 5.0298e9, 2001)
    fb = np.linspace(5.0198e9, 5.0298e9, 1601)
    fb[-1] -= 1e-6
    f, Sn, _ = deembed(fd, _dev(fd) * _cable(fd), Background(fb, _cable(fb)))
    assert Sn is not None and abs(fit_power(f, Sn, 400e3)["n"] - 4) < 0.01
    fb2 = np.linspace(5.03e9, 5.04e9, 101)                       # 真的沒涵蓋：仍然拒絕（不外推）
    assert deembed(fd, _dev(fd), Background(fb2, _cable(fb2)))[1] is None


def test_unusable_background_point_does_not_move_the_valley():
    """背景有一點近零（那點不可用）：谷底不能跑掉（以前 NaN 擴散到平滑，argmin 挑到 NaN）。"""
    from labcontrol.analysis.ep.background import Background
    from labcontrol.analysis.ep.power import deembed, fit_power

    fd = np.linspace(5.0198e9, 5.0298e9, 2001)
    B = _cable(fd).copy()
    B[200] = 1e-12
    f, Sn, _ = deembed(fd, _dev(fd) * _cable(fd), Background(fd, B))
    r = fit_power(f, Sn, 400e3)
    assert abs(r["f0_Hz"] - 5.0248e9) < 2e3 and abs(r["n"] - 4) < 0.01


def test_n_at_the_bound_is_flagged():
    from labcontrol.analysis.ep.power import fit_power

    fd = np.linspace(5.0198e9, 5.0298e9, 2001)
    S = np.sqrt(1e-30 * np.abs((fd - 5.0248e9) / 1e3) ** 14 + 1e-8)
    assert "n 碰到邊界" in fit_power(fd, S, 400e3).get("warning", "")
