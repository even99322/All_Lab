"""1.0.38：量測途中 VNA 點數被改 → 數據不能混進不同點數的筆（不然整個檔存不進去）。"""
import threading

import numpy as np
import pytest

from labcontrol.core.errors import InstrumentError
from labcontrol.data.dataset import AxisSpec, Dataset, PointRecord
from labcontrol.data.writers.netcdf import NetCDFWriter
from labcontrol.measure.procedure import RunContext
from labcontrol.measure.procedures import TraceSweep
from labcontrol.testing.fake_scpi import fake_station

SETUP = {"VNA1": {"start_freq": "5.0198 GHz", "stop_freq": "5.0298 GHz", "points": 2001}}


@pytest.fixture
def st():
    s = fake_station()
    s.connect(["VNA1"])
    yield s
    s.close()


def _start(st, setup=SETUP):
    p = TraceSweep(st, {"readouts": [{"ref": "VNA1", "trace": "S21"}]}, setup=setup)
    logs = []
    st.bus.subscribe("log", lambda t, m: logs.append(str(m)))
    ctx = RunContext(st, "r1", threading.Event())
    chans = p.setup(ctx)
    ds = Dataset("t", [AxisSpec("I", "DC1", "A", np.arange(3) * 1e-3)], chans)
    ctx.dataset = ds
    return p, ctx, ds, logs


def test_points_changed_mid_run_are_restored_and_file_saves(st, tmp_path):
    p, ctx, ds, logs = _start(st)
    t = st.instruments["VNA1"].transport
    ds.add(PointRecord(0, {"I": 0.0}, [p.measure(ctx)]))
    t.s["points"] = 501                                   # 前面板改成 501 點
    shot = p.measure(ctx)
    assert len(shot["S21"]) == 2001 and t.s["points"] == 2001
    ds.add(PointRecord(1, {"I": 1e-3}, [shot]))
    assert NetCDFWriter().export(ds, tmp_path / "a.nc").is_file()
    assert any("跟這次量測的 2001 點不同" in m for m in logs) and any("已改回流程圖的設定" in m for m in logs)


def test_refuses_when_it_cannot_be_restored(st, tmp_path):
    """流程圖沒設點數（改不回來）而且已經有數據 → 這一筆不收、說明原因；之前的數據照常存檔。"""
    p, ctx, ds, _ = _start(st, setup={})
    t = st.instruments["VNA1"].transport
    n = len(p.measure(ctx)["S21"])
    ds.add(PointRecord(0, {"I": 0.0}, [p.measure(ctx)]))
    t.s["points"] = n // 2
    with pytest.raises(InstrumentError, match="存不進同一個檔"):
        p.measure(ctx)
    assert NetCDFWriter().export(ds, tmp_path / "b.nc").is_file()


def test_stale_axis_at_start_is_reread(st):
    """開始時讀到的頻率軸跟第一筆不同、還沒有任何數據 → 重新讀頻率軸。"""
    p, ctx, ds, logs = _start(st, setup={})
    t = st.instruments["VNA1"].transport
    t.s["points"] = 301
    shot = p.measure(ctx)
    assert len(shot["S21"]) == 301 and len(ds.channels[0].x_values) == 301
    assert any("頻率軸重新讀取為 301 點" in m for m in logs)


def test_no_extra_queries_when_points_match(st):
    p, ctx, _ds, _ = _start(st)
    t = st.instruments["VNA1"].transport
    t.log.clear()
    p.measure(ctx)
    assert not [c for c in t.log if "SWE:POIN" in c or "DATA:STIM" in c]
