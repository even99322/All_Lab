"""1.0.36：條件觸發（自動掃描中符合條件 → 手動步進（可自動結束）/ 暫停 / 停止）。"""
import time

import numpy as np
import pytest

from labcontrol.core.errors import ConfigError
from labcontrol.measure import Experiment, State
from labcontrol.measure.conditions import (Condition, ConditionGroup, TriggerSpec, format_result,
                                           parse_value)
from labcontrol.remote.codec import encode_event

from .conftest import experiment_cfg

X = np.linspace(5.0e9, 5.1e9, 101)


def wait_for(pred, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.005)
    raise TimeoutError


def trace(base=0.5, dips=()):
    """|S21| = base（0.5 ≈ −6 dB）；dips = [(索引, 複數值)]。"""
    z = np.full(X.size, base, complex)
    for k, v in dips:
        z[k] = v
    return z


# ==========================================================================================
# 計算
# ==========================================================================================
def test_parse_value_units():
    assert parse_value("-20 dB") == -20
    assert parse_value("1 µ") == pytest.approx(1e-6)
    assert parse_value("1u") == pytest.approx(1e-6)
    assert parse_value("1 μ") == pytest.approx(1e-6)       # 希臘字母 mu 也認得
    assert parse_value("5.12 GHz") == pytest.approx(5.12e9)
    assert parse_value("45°") == 45
    assert parse_value(3) == 3.0
    with pytest.raises(ConfigError):
        parse_value("3 furlong")


def test_polar_circle_and_magnitude():
    z = trace(dips=[(40, 0.5e-6 + 0.3e-6j)])
    near = Condition("S21", "polar", "any", "<", "1 µ", center=[0, 0])
    r = near.evaluate(X, z)
    assert r.ok and r.x == pytest.approx(X[40]) and r.value == pytest.approx(abs(0.5e-6 + 0.3e-6j))
    assert not Condition("S21", "polar", "any", "<", "0.5 µ").evaluate(X, z).ok   # 圓形：距離 0.58 µ
    # 方框 ±0.6 µ 會成立、圓形 0.55 µ 不成立 → 確定是用距離
    assert not Condition("S21", "polar", "any", "<", "0.55 µ").evaluate(X, z).ok
    assert Condition("S21", "db", "any", ">", "-20 dB").evaluate(X, z).ok
    assert not Condition("S21", "db", "all", ">", "-20 dB").evaluate(X, z).ok      # 第 40 點很深
    assert Condition("S21", "polar", "any", "<", "1 µ", center=[0.5, 0]).evaluate(X, trace()).ok


def test_where_variants():
    z = trace(dips=[(10, 0.01)])                     # −40 dB @ X[10]
    assert Condition("S21", "db", "min", "<", -30).evaluate(X, z).x == pytest.approx(X[10])
    assert Condition("S21", "db", "at", "<", -30, at=X[10] + 1e5).evaluate(X, z).ok
    assert not Condition("S21", "db", "at", "<", -30, at=X[50]).evaluate(X, z).ok
    assert Condition("S21", "db", "range", "<", -30, range=[X[5], X[15]]).evaluate(X, z).ok
    assert not Condition("S21", "db", "range", "<", -30, range=[X[20], X[90]]).evaluate(X, z).ok
    assert Condition("S21", "lin", "mean", "between", [0.4, 0.6]).evaluate(X, z).ok
    assert Condition("S21", "lin", "max", "outside", [0, 0.4]).evaluate(X, z).ok
    assert Condition("S21", "phase", "any", "near", 0, tol=1).evaluate(X, z).ok
    # 純量通道
    assert Condition("T", "re", "any", ">", 3).evaluate(None, 4.2).ok
    assert not Condition("T", "re", "any", ">", 5).evaluate(None, 4.2).ok


def test_group_same_point_vs_separate():
    big = Condition("S21", "lin", "any", ">", 0.9)               # 「Magnitude 夠大」
    near = Condition("S21", "polar", "any", "<", "1 µ")
    apart = {"S21": trace(dips=[(20, 0.95), (60, 0.2e-6)])}      # 兩個條件各在不同點成立
    same = {"S21": trace(dips=[(20, 0.95 + 0j)])}
    xmap = {"S21": X}
    g = ConditionGroup([big, near], "all", same_point=False)
    assert g.evaluate(apart, xmap).ok
    g.same_point = True
    assert not g.evaluate(apart, xmap).ok
    g2 = ConditionGroup([Condition("S21", "lin", "any", ">", 0.9), Condition("S21", "lin", "any", "<", 1.0)],
                        "all", same_point=True)
    r = g2.evaluate(same, xmap)
    assert r.ok and r.x == pytest.approx(X[20])
    assert ConditionGroup([big, near], "any").evaluate({"S21": trace(dips=[(3, 0.95)])}, xmap).ok
    assert not ConditionGroup([big, near], "all").evaluate({"S21": trace(dips=[(3, 0.95)])}, xmap).ok


def test_missing_channel_and_text():
    g = ConditionGroup([Condition("S21", "db", "any", ">", -20), Condition("S11", "db", "any", ">", -20)], "all")
    r = g.evaluate({"S21": trace()}, {"S21": X})
    assert not r.ok and r.missing == ["S11"]
    g.combine = "any"
    assert g.evaluate({"S21": trace()}, {"S21": X}).ok
    txt = format_result(g.evaluate({"S21": trace(dips=[(40, 0.5e-6)])}, {"S21": X}))
    assert "S21 Magnitude" in txt and "S11：沒有這個通道" in txt


def test_trigger_spec_config_roundtrip_and_errors():
    cfg = {"action": "manual", "combine": "all", "same_point": True, "confirm": 2,
           "conditions": [{"channel": "S21", "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"},
                          {"channel": "S21", "quantity": "polar", "op": "<", "value": "1 µ", "center": [0, 0]}],
           "auto_end": {"until": "leave", "leave": {"conditions": [
               {"channel": "S21", "quantity": "polar", "op": ">", "value": "5 µ"}]}, "leave_confirm": 3,
               "then": "manual"}}
    t = TriggerSpec.from_config(cfg)
    assert t.active and t.confirm == 2 and t.auto_end and t.end_until == "leave" and t.leave_confirm == 3
    assert t.then == "manual" and t.retain
    t2 = TriggerSpec.from_config(t.to_config())
    assert t2.to_config() == t.to_config()
    assert "而且" in t.describe() and "同一頻率點" in t.describe() and "保持手動" in t.describe()
    off = TriggerSpec.from_config({**cfg, "auto_end": {**cfg["auto_end"], "enabled": False}})
    assert not off.auto_end and off.to_config()["auto_end"]["until"] == "leave"     # 關著也記得設定
    assert not TriggerSpec.from_config({**cfg, "auto_end": False}).auto_end
    assert TriggerSpec.from_config(None) is None
    assert not TriggerSpec.from_config({"enabled": False}).active
    for bad in ({"action": "explode", "conditions": []},
                {"action": "multi", "conditions": []},                  # 單點多掃已併入手動步進
                {"conditions": [], "auto_end": {"then": "sideways"}},
                {"conditions": [{"channel": "S21", "quantity": "volume"}]},
                {"conditions": [{"channel": "S21", "op": "between", "value": 3}]},
                {"conditions": [{"channel": "S21", "where": "at"}]},
                {"conditions": [{"channel": "S21", "colour": "red"}]}):
        with pytest.raises(ConfigError):
            TriggerSpec.from_config(bad)


def test_leave_defaults_to_trigger_no_longer_true():
    t = TriggerSpec.from_config({"conditions": [{"channel": "S21", "quantity": "polar", "op": "<", "value": "1 µ"}],
                                 "auto_end": {"until": "leave"}})
    assert not t.left({"S21": trace(dips=[(5, 0)])}, {"S21": X}).ok
    assert t.left({"S21": trace()}, {"S21": X}).ok


# ==========================================================================================
# 量測引擎
# ==========================================================================================
NEAR = [{"channel": "S21", "quantity": "polar", "where": "any", "op": "<", "value": "1 µ", "center": [0, 0]},
        {"channel": "S21", "quantity": "db", "where": "any", "op": ">", "value": "-20 dB"}]


def make_runner(station, tmp_path, triggers, n_points=6, script=None, **run):
    """script(index, k) → S21；k = 這一點第幾筆（0 起）。預設第 2 點有一個 0.2 µ 的零點。"""
    stop = 158.60 + 0.0005 * (n_points - 1)
    exp = Experiment(station, experiment_cfg(stop=stop, loop_interval="0 s", triggers=triggers, **run))
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    counts = {}
    script = script or (lambda i, k: trace(dips=[(40, 0.2e-6)]) if i == 2 else trace())
    orig = r.procedure.measure

    def fake(ctx):
        d = orig(ctx)
        k = counts.get(ctx.index, 0)
        counts[ctx.index] = k + 1
        d["S21"] = script(ctx.index, k)
        return d

    r.procedure.measure = fake
    return r, counts


def test_trigger_enters_manual_mode_and_stays_manual(station, tmp_path):
    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual"})
    events, waiting, manual = [], [], []
    station.bus.subscribe("run.trigger", lambda t, p: events.append(p))
    station.bus.subscribe("manual.waiting", lambda t, p: waiting.append(p["index"]))
    station.bus.subscribe("run.manual", lambda t, p: manual.append(p["enabled"]))
    r.start()
    wait_for(lambda: waiting == [2])
    assert events[0]["action"] == "manual" and events[0]["sound"] is True and events[0]["index"] == 2
    assert manual == [True] and r.manual
    wait_for(lambda: counts.get(2, 0) >= 3)              # 手動步進預設循環量測
    r.accept()
    wait_for(lambda: waiting == [2, 3])                  # 跟之前一樣：下一點還是手動
    r.set_manual(False)                                  # 使用者自己取消「手動步進」→ 回到自動
    assert r.wait(20) and r.state == State.FINISHED
    recs = r.dataset.records
    assert len(recs) == 6
    assert recs[2].notes["trigger"]["action"] == "manual" and recs[2].notes["trigger"]["end"] == "手動"
    assert "S21" in recs[2].notes["trigger"]["result"]
    assert all("trigger" not in recs[k].notes for k in (0, 1, 3, 4, 5))


def test_manual_accept_uses_retain_default(station, tmp_path):
    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual", "retain": True})
    waiting = []
    station.bus.subscribe("manual.waiting", lambda t, p: waiting.append(p["index"]))
    r.start()
    wait_for(lambda: waiting == [2] and counts.get(2, 0) >= 4)
    r.accept()                         # 沒指定 → 用條件設定的「保留此點所有暫存」
    wait_for(lambda: waiting == [2, 3])
    r.accept(False)                    # 介面的勾選框（取消勾）優先
    r.set_manual(False)
    assert r.wait(20)
    recs = r.dataset.records
    assert recs[2].retained and len(recs[2].shots) >= 4
    assert not recs[3].retained and len(recs[3].shots) == 1


def test_auto_end_count_then_back_to_auto(station, tmp_path):
    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                                "auto_end": {"until": "count", "count": 5}})
    ends, manual = [], []
    station.bus.subscribe("trigger.end", lambda t, p: ends.append(p))
    station.bus.subscribe("run.manual", lambda t, p: manual.append(p["enabled"]))
    assert r.run() is not None and r.state == State.FINISHED
    recs = r.dataset.records
    assert [len(x.shots) for x in recs] == [1, 1, 5, 1, 1, 1]
    assert recs[2].retained and recs[2].notes["trigger"]["end"] == "量滿 5 筆"
    assert ends[-1]["done"] and ends[-1]["count"] == 5
    assert manual == [] and not r.manual                 # 結束後直接回到自動掃描


def test_auto_end_then_stay_manual(station, tmp_path):
    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                                "auto_end": {"until": "count", "count": 3, "then": "manual"}})
    waiting = []
    station.bus.subscribe("manual.waiting", lambda t, p: waiting.append(p["index"]))
    r.start()
    wait_for(lambda: waiting == [3])                     # 第 2 點自動結束後，第 3 點進入手動
    assert r.manual
    r.set_manual(False)
    assert r.wait(20) and r.state == State.FINISHED
    assert len(r.dataset.records[2].shots) == 3


def test_auto_end_without_retain_keeps_last(station, tmp_path):
    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual", "retain": False,
                                                "auto_end": {"until": "count", "count": 4}})
    r.run()
    rec = r.dataset.records[2]
    assert counts[2] == 4 and len(rec.shots) == 1 and not rec.retained


def test_auto_end_until_leave(station, tmp_path):
    # 第 2 點：前 4 筆在零點上，之後離開；離開條件連續 2 筆 → 共 4 + 2 = 6 筆
    def script(i, k):
        return trace(dips=[(40, 0.2e-6)]) if i == 2 and k < 4 else trace()

    leave = {"conditions": [{"channel": "S21", "quantity": "polar", "op": ">", "value": "5 µ", "where": "min"}]}
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "auto_end": {"until": "leave", "leave": leave, "leave_confirm": 2}},
                       script=script)
    r.run()
    recs = r.dataset.records
    assert len(recs[2].shots) == 6
    assert recs[2].notes["trigger"]["end"].startswith("離開目標")


def test_auto_end_max_shots(station, tmp_path):
    def script(i, k):
        return trace(dips=[(40, 0.2e-6)]) if i == 2 else trace()       # 一直不離開

    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "manual",
                                           "auto_end": {"until": "leave", "max_shots": 7}}, script=script)
    r.run()
    assert len(r.dataset.records[2].shots) == 7
    assert r.dataset.records[2].notes["trigger"]["end"] == "達上限 7 筆"


def test_trigger_confirm_filters_noise(station, tmp_path):
    def script(i, k):        # 第 2 點只有第一筆碰到零點（雜訊）
        return trace(dips=[(40, 0.2e-6)]) if i == 2 and k == 0 else trace()

    r, counts = make_runner(station, tmp_path, {"conditions": NEAR, "action": "pause", "confirm": 2},
                            script=script)
    fired = []
    station.bus.subscribe("run.trigger", lambda t, p: fired.append(p))
    r.run()
    assert not fired and r.state == State.FINISHED
    assert len(r.dataset.records[2].shots) == 2 and counts[2] == 2         # 確認用的那筆也保留


def test_trigger_pause_then_resume(station, tmp_path):
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "pause"})
    r.start()
    wait_for(lambda: r.state == State.PAUSED)
    assert len(r.dataset) == 3                  # 觸發的那一點存好才暫停
    r.resume()
    assert r.wait(20) and r.state == State.FINISHED and len(r.dataset) == 6


def test_trigger_stop(station, tmp_path):
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "stop"})
    r.run()
    assert r.state == State.ABORTED and len(r.dataset) == 3


def test_set_triggers_live_and_validation(station, tmp_path):
    r, _ = make_runner(station, tmp_path, {"conditions": NEAR, "action": "stop"})
    cfgs = []
    station.bus.subscribe("trigger.config", lambda t, p: cfgs.append(p))
    r.set_triggers(None)                      # 開始前關掉 → 整個掃完
    r.run()
    assert r.state == State.FINISHED and cfgs[-1]["active"] is False
    with pytest.raises(ConfigError):
        r.set_triggers({"conditions": [{"channel": "S21", "quantity": "nope"}]})


def test_bad_trigger_config_fails_before_run(station):
    with pytest.raises(ConfigError):
        Experiment(station, experiment_cfg(triggers={"action": "nope", "conditions": NEAR})).create_runner()


def test_trigger_events_are_forwarded_to_remote():
    ev = encode_event("run.trigger", {"run_id": "x", "index": 2, "action": "manual", "text": "S21 ✓",
                                      "sound": True, "setpoints": {"I": 0.1}, "result": {"ok": True}})
    assert ev["t"] == "run.trigger" and ev["action"] == "manual" and ev["sound"] is True
    for t in ("run.manual", "manual.waiting", "trigger.eval", "trigger.end", "trigger.config"):
        assert encode_event(t, {"run_id": "x"}) is not None
