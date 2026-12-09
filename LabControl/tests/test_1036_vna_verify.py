"""1.0.36：手動步進時在 VNA 前面板（go to local）改了點數 / 平均 → 下一次量之前改回流程圖的設定。"""
import threading

import pytest

from labcontrol.core.errors import InstrumentError
from labcontrol.measure.procedure import RunContext
from labcontrol.measure.procedures import TraceSweep
from labcontrol.testing.fake_scpi import fake_station


@pytest.fixture
def st():
    s = fake_station()
    s.connect(["VNA1"])
    yield s
    s.close()


def _proc(st):
    p = TraceSweep(st, {"readouts": [{"ref": "VNA1", "trace": "S21"}]},
                   setup={"VNA1": {"start_freq": "5.0198 GHz", "stop_freq": "5.0298 GHz", "points": 2001,
                                   "if_bw": "10 kHz", "power": "-10 dBm", "averages": 4}})
    logs = []
    st.bus.subscribe("log", lambda t, m: logs.append(m))
    ctx = RunContext(st, "r1", threading.Event())
    p.setup(ctx)
    return p, ctx, logs


def test_front_panel_change_is_undone_before_the_next_shot(st):
    p, ctx, logs = _proc(st)
    t = st.instruments["VNA1"].transport
    assert (t.s["points"], t.s["aver"], t.s["count"]) == (2001, True, 4)
    out = p.measure(ctx)
    assert len(out["S21"]) == 2001
    t.s.update(points=501, aver=False, count=1)               # go to local：501 點、平均關
    out = p.measure(ctx)
    assert len(out["S21"]) == 2001 and (t.s["points"], t.s["aver"], t.s["count"]) == (2001, True, 4)
    msg = " ".join(str(m) for m in logs)
    assert "點數 2001 → 501" in msg and "平均 4 次 → 關" in msg and "已改回" in msg


def test_nothing_rewritten_when_unchanged(st):
    p, ctx, _ = _proc(st)
    t = st.instruments["VNA1"].transport
    p.measure(ctx)
    t.log.clear()
    p.measure(ctx)
    assert not [c for c in t.log if c.startswith("W :SENS1:SWE:POIN")]


def test_stops_when_the_instrument_refuses(st):
    p, ctx, _ = _proc(st)
    t = st.instruments["VNA1"].transport
    t.s["points"] = 501
    t.rules.insert(0, (__import__("re").compile(r":?SENS(?:e)?1:SWE(?:ep)?:POIN(?:ts)? (\S+)$", 2), lambda v: None))
    with pytest.raises(InstrumentError, match="仍然不同"):
        p.measure(ctx)
