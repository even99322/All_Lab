"""1.0.41 Windows：量測監控把一連串的量測結果合併重畫（模擬手動循環量測每秒約 30 筆時視窗沒有回應）。"""
from __future__ import annotations

import time

import numpy as np

from tests.test_0031 import _pump
from tests.test_102 import _split_scheme, _station, qapp  # noqa: F401


def _panel(qapp, tmp_path, st):
    from labcontrol.apps.qt.workbench.monitor_panel import MonitorPanel
    from labcontrol.scheme import build_catalog
    from labcontrol.scheme.compile import compile_scheme

    r = compile_scheme(_split_scheme(dict(start=158.6, stop=158.61, step=0.01)), build_catalog(st))
    exp = r.experiment(st)
    panel = MonitorPanel(st)
    panel.show()
    panel.run(exp, exp.plan_output(root=str(tmp_path)))
    assert _pump(20, lambda: not panel.busy)
    _pump(0.3)
    return panel


def test_flood_of_shots_is_drawn_once(qapp, tmp_path):
    st = _station()
    try:
        panel = _panel(qapp, tmp_path, st)
        draws = []
        real = panel.heat_plot.show_heat
        panel.heat_plot.show_heat = lambda *a, **k: (draws.append(1), real(*a, **k))
        shot = dict(panel.last_shot)
        panel.heat[:] = np.nan
        panel.outer_key = None
        cols = panel.heat.shape[1]
        t0 = time.perf_counter()
        for k in range(300):                       # 300 筆一口氣到（像畫面跟不上時積下來的）
            panel._on_shot({"shot": shot, "index": k % cols, "setpoints": {}})
        assert time.perf_counter() - t0 < 0.5      # 收下來不重畫
        assert not draws
        assert _pump(3, lambda: bool(draws))
        _pump(0.3)
        assert len(draws) == 1                     # 合併成一次重畫
        assert np.isfinite(panel.heat).all()       # 沒畫到的那幾筆，熱圖那一欄照樣填
        panel.close()
    finally:
        st.close()


def test_finished_run_draws_every_column(qapp, tmp_path):
    st = _station()
    try:
        panel = _panel(qapp, tmp_path, st)
        assert not panel._shot_queue and np.isfinite(panel.heat).all()
        panel.close()
    finally:
        st.close()
