"""1.0.36：電源「關閉時記住、開啟時升回去」、自動量程（真的 GS200 驅動 + 模擬 SCPI 端）。"""
import time

import pytest

from labcontrol.core import source_resume as sr
from labcontrol.core.errors import ConfigError
from labcontrol.core.grouping import GroupRamp
from labcontrol.remote.backend import LocalBackend
from labcontrol.testing.fake_scpi import fake_station

FAST = 2.0     # A/s：測試裡斜坡快一點


@pytest.fixture
def st():
    s = fake_station()
    s.connect(["DC1", "DC2"])
    for n in ("DC1", "DC2"):
        rp = s.instruments[n].channels["ch1"].ramp_policy      # 測試：一步大一點、儀器斜坡快一點
        rp.max_jump, rp.rate = 0.01, 10.0
    sr.forget(s, ["DC1.ch1.level", "DC2.ch1.level"])
    yield s
    s.close()


def _wait(jid):
    j = GroupRamp.jobs[jid]
    for _ in range(500):
        if j.done:
            return j
        time.sleep(0.01)
    raise AssertionError("斜坡沒有結束")


def _dev(st, n):
    return st.instruments[n].transport.s


def test_off_remembers_then_on_ramps_back(st):
    ref = "DC1.ch1.level"
    assert _dev(st, "DC1")["out"] and abs(_dev(st, "DC1")["level"] - 0.1586) < 1e-9
    j = _wait(sr.power_off(st, [ref], FAST))
    assert not j.error and j.view()["then"] == "off"
    assert _dev(st, "DC1")["level"] == 0 and not _dev(st, "DC1")["out"]
    mem = sr.remembered(st, [ref])[ref]
    assert abs(mem["level"] - 0.1586) < 1e-9 and mem["func"] == "CURR" and mem["range"] == 0.2
    assert "USB0::FAKE::DC1::INSTR#ch1" in sr._load()                 # 依位址 + 通道記
    sr.power_off(st, [ref], FAST)                                      # 已經關了再按：不覆蓋記憶
    assert abs(sr.remembered(st, [ref])[ref]["level"] - 0.1586) < 1e-9
    j = _wait(sr.power_on(st, [ref], rate=FAST))
    assert not j.error and _dev(st, "DC1")["out"] and abs(_dev(st, "DC1")["level"] - 0.1586) < 1e-9


def test_on_uses_the_200mA_current_range_and_smallest_voltage_range(st):
    """電流：開啟時用工作量程 200 mA（server.yokogawa_current_range），不是最小夠用的
    （以前從 0 開啟 → 1 mA 檔，之後量 2 mA 就超出量程、輸出開著又不能換）。電壓：最小夠用的。"""
    ref = "DC2.ch1.level"
    _wait(sr.power_off(st, [ref], FAST))
    st.instruments["DC2"].channels["ch1"].parameters["range"].set(0.001)          # 先在 1 mA 檔
    _wait(sr.power_on(st, [ref], target=0.0, rate=FAST))
    assert _dev(st, "DC2")["range"] == 0.2
    _wait(sr.power_off(st, [ref], FAST))
    _wait(sr.power_on(st, [ref], target=0.005, rate=FAST))
    assert _dev(st, "DC2")["range"] == 0.2 and abs(_dev(st, "DC2")["level"] - 0.005) < 1e-9
    _wait(sr.power_off(st, [ref], FAST))
    _wait(sr.power_on(st, [ref], target=0.05, rate=FAST, func="VOLT"))
    d = _dev(st, "DC2")
    assert d["func"] == "VOLT" and d["range"] == 0.1 and abs(d["level"] - 0.05) < 1e-9


def test_go_to_changes_range_only_when_off(st):
    ref = "DC2.ch1.level"
    _wait(sr.power_off(st, [ref], FAST))
    st.instruments["DC2"].channels["ch1"].parameters["range"].set(0.01)           # 輸出關著：先放在 10 mA 檔
    st.instruments["DC2"].channels["ch1"].set_output(True)                        # 10 mA 量程、輸出開著
    with pytest.raises(ConfigError, match="先關閉輸出"):
        sr.prepare_range(st, [ref], 0.05)
    assert sr.prepare_range(st, [ref], 0.008) == []                   # 夠用：不換
    _wait(sr.power_off(st, [ref], FAST))
    assert sr.prepare_range(st, [ref], 0.05) and _dev(st, "DC2")["range"] == 0.1


def test_group_and_stop_keeps_output_on(st):
    refs = ["DC1.ch1.level", "DC2.ch1.level"]
    jid = sr.power_off(st, refs, 0.001)                                # 很慢：馬上停
    GroupRamp.jobs[jid].stop()
    j = _wait(jid)
    assert _dev(st, "DC1")["out"] and _dev(st, "DC2")["out"]          # 停下來 = 不關輸出
    assert set(sr.remembered(st, refs)) == set(refs)


def test_local_backend_and_default_rate(st):
    be = LocalBackend(st)
    ref = "DC1.ch1.level"
    _wait(be.power_off([ref], FAST))
    assert ref in be.remembered([ref])
    assert abs(sr.default_rate() - 0.01) < 1e-12                       # 10 mA/s（ccukit sweep(…, 0.05, 0.5e-3)）


def test_virtual_pair_sets_the_range_of_both_real_supplies(st):
    """「電流源1」這類虛擬電源（interleaved_pair = 兩台 GS 異步）：開啟並升回時要換背後兩台實體的量程。
    以前虛擬電源沒有量程 → 整個略過，兩台留在舊量程，升到目標就超過量程。"""
    st.connect(["magnet_A"])
    rp = st.instruments["magnet_A"].ramp_policy                     # 測試：虛擬電源的斜坡也快一點
    rp.max_jump, rp.rate = 0.01, 10.0
    ref = "magnet_A.level"
    sr.forget(st, [ref])
    _wait(sr.power_off(st, [ref], FAST))
    assert not _dev(st, "DC1")["out"] and not _dev(st, "DC2")["out"]
    for n in ("DC1", "DC2"):                                                         # 兩台先在 1 mA 檔
        st.instruments[n].channels["ch1"].parameters["range"].set(0.001)
    j = _wait(sr.power_on(st, [ref], target=0.005, rate=FAST))
    assert not j.error
    assert _dev(st, "DC1")["range"] == 0.2 and _dev(st, "DC2")["range"] == 0.2       # 電流工作量程 200 mA
    assert abs(sr._src(st, ref).get_level() - 0.005) < 1e-6
    _wait(sr.power_off(st, [ref], FAST))
    j = _wait(sr.power_on(st, [ref], target=0.15, rate=FAST))
    assert not j.error, j.error
    assert _dev(st, "DC1")["range"] == 0.2 and _dev(st, "DC2")["range"] == 0.2
    assert abs(sr._src(st, ref).get_level() - 0.15) < 1e-6
    notes = sr.prepare_range(st, [ref], 0.15)
    assert notes == []                                                               # 已經夠用：不換
