"""1.0.38：條件觸發冷卻——a b c d 連續成立，在 b 切回自動掃描後先不觸發（固定 x 點 / 直到條件不成立）。"""
import pytest

from labcontrol.measure import State
from labcontrol.measure.conditions import TriggerSpec

from .test_136_triggers import NEAR, make_runner, trace, wait_for

HIT = trace(dips=[(40, 0.2e-6)])


def _script(hits):
    return lambda i, k: HIT if i in hits else trace()


def _collect(station):
    ev = {"trigger": [], "waiting": [], "cool": []}
    station.bus.subscribe("run.trigger", lambda t, p: ev["trigger"].append(p["index"]))
    station.bus.subscribe("manual.waiting", lambda t, p: ev["waiting"].append(p["index"]))
    station.bus.subscribe("trigger.cooldown", lambda t, p: ev["cool"].append((p["active"], p.get("left"))))
    return ev


def test_config_roundtrip_and_text():
    t = TriggerSpec.from_config({"conditions": NEAR, "cooldown": {"until": "leave"}})
    assert t.cooldown and t.cooldown_until == "leave"
    assert TriggerSpec.from_config(t.to_config()).cooldown_until == "leave"
    off = TriggerSpec.from_config({"conditions": NEAR, "cooldown": {"enabled": False, "points": 3}})
    assert not off.cooldown and off.cooldown_points == 3            # 關著也記得點數
    assert "接下來 3 點不觸發" in TriggerSpec.from_config({"conditions": NEAR, "cooldown": {"points": 3}}).describe()
    with pytest.raises(Exception):
        TriggerSpec.from_config({"conditions": NEAR, "cooldown": {"until": "forever"}})


def test_without_cooldown_the_next_matching_point_triggers_again(station, tmp_path):
    """以前的行為（冷卻關著）：在 b 切回自動，c 又馬上觸發。"""
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual"}, n_points=8,
                       script=_script({2, 3, 4, 5}))
    ev = _collect(station)
    r.start()
    wait_for(lambda: ev["waiting"] == [2])
    r.accept()
    wait_for(lambda: ev["waiting"] == [2, 3])
    r.set_manual(False)
    wait_for(lambda: 4 in ev["trigger"])
    r.stop()
    assert r.wait(20)


def test_cooldown_fixed_points(station, tmp_path):
    """A：切回自動後接下來 2 點不觸發（4、5），之後恢復。"""
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "cooldown": {"until": "count", "points": 2}},
                       n_points=9, script=_script({2, 3, 4, 5, 6}))
    ev = _collect(station)
    r.start()
    wait_for(lambda: ev["waiting"] == [2])
    r.accept()                                      # a 記錄 → b 還是手動
    wait_for(lambda: ev["waiting"] == [2, 3])
    r.set_manual(False)                             # 在 b 切回自動
    wait_for(lambda: ev["waiting"] == [2, 3, 6])    # 4、5 冷卻；6 條件成立 → 又觸發
    assert ev["trigger"] == [2, 6]
    r.set_manual(False)
    assert r.wait(20) and r.state == State.FINISHED
    recs = r.dataset.records
    assert "trigger_cooldown" in recs[4].notes and recs[4].notes["trigger_cooldown"]["condition_ok"]
    assert "trigger_cooldown" in recs[5].notes and "trigger" not in recs[5].notes
    assert (True, 2) in ev["cool"] and (False, None) in ev["cool"]


def test_cooldown_until_condition_false(station, tmp_path):
    """B：直到遇到條件不成立的點才重新啟用：3 切回自動，4、5 成立不觸發，6 不成立 → 恢復，7 成立 → 觸發。"""
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "cooldown": {"until": "leave"}},
                       n_points=9, script=_script({2, 3, 4, 5, 7}))
    ev = _collect(station)
    r.start()
    wait_for(lambda: ev["waiting"] == [2])
    r.accept()
    wait_for(lambda: ev["waiting"] == [2, 3])
    r.set_manual(False)
    wait_for(lambda: ev["waiting"] == [2, 3, 7])
    assert ev["trigger"] == [2, 7]
    r.set_manual(False)
    assert r.wait(20)
    recs = r.dataset.records
    assert all("trigger_cooldown" in recs[k].notes for k in (4, 5, 6))
    assert not recs[6].notes["trigger_cooldown"]["condition_ok"]


def test_cooldown_after_auto_end(station, tmp_path):
    """自動結束、回到自動掃描後也冷卻：2 量滿 3 筆結束，3、4 冷卻（成立也不觸發），5 觸發。"""
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "auto_end": {"until": "count", "count": 3},
                                           "cooldown": {"points": 2}},
                       n_points=7, script=_script({2, 3, 4, 5}))
    ev = _collect(station)
    assert r.run() is not None and r.state == State.FINISHED
    assert ev["trigger"] == [2, 5]
    assert [len(x.shots) for x in r.dataset.records][:6] == [1, 1, 3, 1, 1, 3]


def test_turning_cooldown_off_mid_run_ends_it(station, tmp_path):
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "cooldown": {"points": 50}}, n_points=9, script=_script({2, 3, 6}))
    ev = _collect(station)
    r.start()
    wait_for(lambda: ev["waiting"] == [2])
    r.set_manual(False)
    wait_for(lambda: (True, 50) in ev["cool"] or (True, 49) in ev["cool"])
    r.set_triggers({"conditions": NEAR, "action": "manual", "cooldown": {"enabled": False}})
    wait_for(lambda: 6 in ev["waiting"])                # 冷卻關掉 → 6 照常觸發
    r.set_manual(False)
    assert r.wait(20)
