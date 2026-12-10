"""1.0.36：開始量測時，VNA 的設定跟流程圖不同（例如之前在前面板 go to local 改過）→ 套用流程圖的設定並提示。
量測途中不再回讀設定（以前每一筆都多問 7 個查詢，量測時間約變兩倍）。"""
import threading

import pytest

from labcontrol.measure.procedure import RunContext
from labcontrol.measure.procedures import TraceSweep
from labcontrol.testing.fake_scpi import fake_station

SETUP = {"VNA1": {"start_freq": "5.0198 GHz", "stop_freq": "5.0298 GHz", "points": 2001,
                  "if_bw": "10 kHz", "power": "-10 dBm", "averages": 4}}
READBACK = (":SENS1:SWE:POIN?", ":SENS1:FREQ:STAR?", ":SENS1:FREQ:STOP?", ":SENS1:BAND?", ":SOUR1:POW?",
            ":SENS1:AVER?", ":SENS1:AVER:COUN?")


@pytest.fixture
def st():
    s = fake_station()
    s.connect(["VNA1"])
    yield s
    s.close()


def _start(st):
    """開始量測：建立程序並執行 setup（流程圖或量測監控按「開始量測」時做的事）。"""
    p = TraceSweep(st, {"readouts": [{"ref": "VNA1", "trace": "S21"}]}, setup=SETUP)
    logs = []
    st.bus.subscribe("log", lambda t, m: logs.append(m))
    ctx = RunContext(st, "r1", threading.Event())
    p.setup(ctx)
    return p, ctx, logs


def test_front_panel_change_before_start_is_replaced_and_reported(st):
    t = st.instruments["VNA1"].transport
    _start(st)
    t.s.update(points=501, aver=False, count=1)               # 兩次量測之間在前面板 go to local：501 點、平均關
    _p, _ctx, logs = _start(st)
    assert (t.s["points"], t.s["aver"], t.s["count"]) == (2001, True, 4)
    msg = " ".join(str(m) for m in logs)
    assert "點數 501 → 2001" in msg and "平均 關 → 4 次" in msg and "開始量測時已改成流程圖的設定" in msg


def test_no_message_when_the_instrument_already_matches(st):
    _start(st)
    _p, _ctx, logs = _start(st)
    assert not [m for m in logs if "跟流程圖不同" in str(m)]


def test_shots_do_not_read_the_settings_back(st):
    """每一筆只掃描與讀資料，不再回讀設定（這是 1.0.36 量測變慢的原因）。"""
    p, ctx, _ = _start(st)
    t = st.instruments["VNA1"].transport
    t.log.clear()
    for _ in range(3):
        assert len(p.measure(ctx)["S21"]) == 2001
    asked = [c for c in t.log if c.startswith("Q ")]
    assert not [c for c in asked if any(c.endswith(q) or q.lstrip(":") in c for q in READBACK)], asked


def test_change_during_the_run_is_not_undone(st):
    """量測途中在前面板改的設定不會自動改回（只在開始量測時檢查）。
    例外是點數：點數不同存不進同一個檔，1.0.38 會改回（tests/test_1038_points_guard.py）。"""
    p, ctx, _ = _start(st)
    t = st.instruments["VNA1"].transport
    t.s.update(bw=1e3, aver=False, count=1)
    p.measure(ctx)
    assert (t.s["bw"], t.s["aver"]) == (1e3, False)


def test_check_can_be_turned_off(st, monkeypatch):
    import labcontrol.measure.procedure as proc
    real = proc.setting
    monkeypatch.setattr(proc, "setting", lambda k, d=None: False if k == "measure.verify_instrument_settings"
                        else real(k, d))
    t = st.instruments["VNA1"].transport
    _start(st)
    t.s.update(points=501)
    t.log.clear()
    _p, _ctx, logs = _start(st)
    assert t.s["points"] == 2001
    assert not [m for m in logs if "跟流程圖不同" in str(m)]
