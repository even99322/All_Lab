"""1.0.40：即時數據的 EP n 擬合改用讀檔程式 CPA-EP §4 的同一份程式與參數。"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pytest

from labcontrol.analysis.ep import cpaep_live as cl

REPO = Path(__file__).resolve().parents[2]


def ep_trace(n_zero=2, seed=1, f=None, gamma=1.2, s=0.3, center=4970.3, noise=0.004):
    """δ² /((δ + iΓ)² − s²)（雙重零點，n = 4）或 δ/(δ + iΓ)（單一零點，n = 2），頻率 Hz。"""
    rng = np.random.default_rng(seed)
    f = np.linspace(4950e6, 4990e6, 2001) if f is None else f
    d = (f - center * 1e6) / 1e6
    S = 0.8 * np.exp(0.4j) * (d * d / ((d + 1j * gamma) ** 2 - s ** 2) if n_zero == 2 else d / (d + 1j * gamma))
    return f, S + noise * (rng.normal(size=f.size) + 1j * rng.normal(size=f.size))


def test_vendored_copy_matches_lablogviewer():
    if not (REPO / "LabLogViewer" / "app" / "analysis" / "yig_fitting" / "cpaep").is_dir():
        pytest.skip("沒有讀檔程式的原始碼")
    sys.path.insert(0, str(REPO / "LabControl" / "tools"))
    try:
        import sync_cpaep
    finally:
        sys.path.pop(0)
    assert sync_cpaep.main(["--check"]) == 0, "讀檔程式的 cpaep 改過了：跑 LabControl/tools/sync_cpaep.py"


def test_defaults_are_lablogviewer_defaults():
    from labcontrol.analysis.ep.cpaep.config import CPAEPConfig

    assert cl.DEFAULT == CPAEPConfig()
    assert cl.DEFAULT.reference_k == 2.0 and cl.DEFAULT.multistart == 20 and cl.DEFAULT.n_free_bounds == (1.0, 8.0)


def test_quick_fit_equals_full_section4_reference_window():
    f, S = ep_trace(2)
    cfg = cl.DEFAULT.with_changes(bootstrap=30)        # 測試快一點；n 與 profile 不受影響
    t = time.perf_counter()
    q = cl.fit_n(f, S, cfg)
    quick_s = time.perf_counter() - t
    full = cl.full_analysis(f, S, cfg)
    assert q["ok"] and full["ok"]
    assert abs(q["n"] - 4) < 0.15 and abs(full["n"] - q["n"]) < 0.02      # 同一個主要窗口、同一個模型
    assert abs(q["f0_Hz"] - full["f0_Hz"]) < 2e3 and abs(q["Gamma_Hz"] / full["Gamma_Hz"] - 1) < 0.02
    lo, hi = full["n_ci"]
    assert lo < 4 < hi and full["overall"] in ("PASS", "WARN")
    assert q["n_ci"][0] < q["n"] < q["n_ci"][1] and q["dAIC_n2_n4"] > cfg.aic_strong
    assert "n = 4 強支持" in cl.aic_text(q["dAIC_n2_n4"], cfg)
    assert quick_s < 10                                                         # 即時用得起來（實際約 1 秒）
    # 畫圖用：極點修正後 y = x^n
    use = q["_ll_in"]
    assert use.sum() > 20
    slope = np.polyfit(np.log10(q["_ll_x"][use]), np.log10(q["_ll_y"][use]), 1)[0]
    assert abs(slope - q["n"]) < 0.3


def test_single_zero_reads_two():
    f, S = ep_trace(1)
    q = cl.fit_n(f, S)
    assert q["ok"] and abs(q["n"] - 2) < 0.15 and q["dAIC_n2_n4"] < -cl.DEFAULT.aic_strong


def test_band_selects_one_of_two_dips():
    f = np.linspace(4950e6, 4990e6, 4001)
    _, a = ep_trace(2, f=f, center=4962.0, noise=0.0)
    _, b = ep_trace(1, f=f, center=4980.0, noise=0.0)
    S = a * b / 0.8 + 0.003 * (np.random.default_rng(3).normal(size=f.size) + 1j)
    qa = cl.fit_n(f, S, band_Hz=(4955e6, 4970e6))
    qb = cl.fit_n(f, S, band_Hz=(4972e6, None))
    assert abs(qa["f0_Hz"] - 4962e6) < 0.1e6 and abs(qa["n"] - 4) < 0.3
    assert abs(qb["f0_Hz"] - 4980e6) < 0.1e6 and abs(qb["n"] - 2) < 0.3


def test_too_few_points_is_reported():
    f, S = ep_trace(2, f=np.linspace(4950e6, 4990e6, 20))
    q = cl.fit_n(f, S)
    assert not q["ok"] and "30" in q["reason"]


def test_config_overrides_roundtrip():
    cfg = cl.config_from({"multistart": 10, "window_k": [1, 2], "pole_model": "double", "bogus": 1,
                          "reference_k": "abc"})
    assert cfg.multistart == 10 and cfg.window_k == (1.0, 2.0) and cfg.pole_model == "double"
    assert cfg.reference_k == cl.DEFAULT.reference_k                     # 寫錯的略過
    ch = cl.config_overrides(cfg)
    assert ch == {"multistart": 10, "window_k": [1.0, 2.0], "pole_model": "double"}
    assert cl.config_from(ch) == cfg and cl.config_overrides(cl.DEFAULT) == {}
    assert cl.parse_field("scale_profile_by_reduced_chi2", "false") is False
    with pytest.raises(ValueError):
        cl.parse_field("n_free_bounds", "1, 2, 3")
    assert "擬合窗口" in cl.FIELD_LABELS["window_k"]


# ---- 視窗 ------------------------------------------------------------------------------------------
@pytest.fixture
def win(monkeypatch, tmp_path):
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    if QtWidgets.QApplication.instance() is None:
        pytest.skip("沒有 QApplication")
    import labcontrol.apps.qt.live.ep_window as epw

    monkeypatch.setattr(epw, "lab_path", lambda *p: tmp_path.joinpath(*p))
    w = epw.EPWindow()
    w.show()
    yield w
    w.hide()
    w.deleteLater()


def _wait(cond, timeout=60.0):
    from PyQt6 import QtWidgets

    app = QtWidgets.QApplication.instance()
    t = time.time()
    while time.time() - t < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_window_fits_with_cpaep_and_runs_full(win, tmp_path):
    from labcontrol.apps.qt.live import ep_window as epw

    w = win
    w.set_background(None, "", pre=True)                     # 合成數據已經是去背後的
    f, S = ep_trace(2)
    assert w.take_trace("VNA1", f, {"S21": S}, "Hz") is False   # 沒有 then：不等
    assert _wait(lambda: w.history, 30)
    e = w.history[-1]
    assert e["mode"] == "quick" and abs(e["n"] - 4) < 0.15 and e["n_ci_low"] < e["n"] < e["n_ci_high"]
    assert "n = " in w.nlabel.text()
    assert "讀檔程式預設參數" in w.nlabel.text()
    # 參數：改了記在這台電腦，再開還在
    w.cfg = cl.DEFAULT.with_changes(bootstrap=20)
    w._save_prefs()
    w2 = epw.EPWindow()
    assert w2.cfg.bootstrap == 20 and w2.cfg.multistart == cl.DEFAULT.multistart
    w2.deleteLater()
    dlg = epw.CPAEPConfigDialog(w.cfg, w)
    dlg.edits["multistart"].setText("8")
    assert dlg.result_config().multistart == 8 and dlg.labels["multistart"].font().bold()
    dlg.edits["reference_k"].setText("5")
    with pytest.raises(ValueError):
        dlg.result_config()
    dlg.deleteLater()
    # 完整 §4：同一筆，換成讀檔程式完整分析的結果
    w.run_full()
    assert _wait(lambda: not w._full_busy, 120)
    assert w.current["fit"]["mode"] == "full" and w.current["fit"]["overall"]
    assert w.history[-1]["mode"] == "full" and w.history[-1]["overall"] == w.current["fit"]["overall"]
    assert "完整 §4" in w.nlabel.text()
    out = w.export(tmp_path / "out")
    import json

    info = json.loads((out / "session.json").read_text(encoding="utf-8"))
    assert info["cpaep_changed"] == {"bootstrap": 20} and info["cpaep_version"] == cl.VERSION
    for d in epw.QtWidgets.QApplication.topLevelWidgets():
        if isinstance(d, epw.FullReportDialog):
            d.close()
