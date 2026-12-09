"""量測結束 → 讀檔程式寵物經驗值：暫停時間、量測資訊、開檔/只記經驗、遠端 80% / 20%。
全部用模擬儀器與假的本機連線，不連任何實機、不啟動讀檔程式。"""
from __future__ import annotations

import json
import threading
import time

import numpy as np
import pytest

from labcontrol.data.dataset import AxisSpec, ChannelSpec, Dataset, PointRecord
from labcontrol.integrations import lablogviewer as llv


def _ds(n=5, planned=10, dt=6.0, paused=0.0, run_id="r1") -> Dataset:
    ax = AxisSpec("I", "pair.level", "A", np.arange(planned) * 1e-3, "mA", 1e3)
    ch = ChannelSpec("S21", vector=False, complex=False)
    ds = Dataset("t", [ax], [ch], {"run_id": run_id} if run_id else {})
    for i in range(n):
        ds.add(PointRecord(i, {"I": i * 1e-3}, [{"S21": 1.0}], timestamp=1000.0 + i * dt))
    if paused:
        ds.metadata["paused_seconds"] = paused
    return ds


def test_measurement_info_minutes_fraction_and_pause():
    info = llv.measurement_info(_ds(n=5, planned=10, dt=6.0, paused=6.0), paths=["a.nc"])
    # 5 點、間隔 6 s → 24 s + 一點 6 s = 30 s，扣暫停 6 s = 24 s
    assert info["run_id"] == "r1" and info["minutes"] == pytest.approx(0.4)
    assert info["fraction"] == 0.5 and info["share"] == 1.0 and info["paths"][0].endswith("a.nc")
    assert llv.measurement_info(_ds(run_id="")) is None
    assert llv.measurement_info(_ds(run_id=""), run_id="x")["run_id"] == "x"


@pytest.fixture
def captured(monkeypatch):
    sent, launched = [], []
    monkeypatch.setattr(llv, "send", lambda m, timeout_ms=1500: sent.append(m) or True)
    monkeypatch.setattr(llv, "_launch", lambda args: launched.append(args) or "started")
    monkeypatch.setattr(llv, "enabled", lambda: True)
    return sent, launched


def test_after_measure_open_carries_exp_and_split_sends_exp_only(captured, tmp_path):
    sent, _ = captured
    f = tmp_path / "a.nc"
    f.touch()
    info = llv.measurement_info(_ds(), paths=[f])
    assert llv.after_measure([f], False, info) == "sent"
    assert sent[-1]["cmd"] == "open" and sent[-1]["measurement"]["run_id"] == "r1"
    assert llv.after_measure([f], True, info) is None                     # 分檔：不開視窗
    assert sent[-1] == {"cmd": "exp", "measurement": info}
    assert llv.after_measure([f], False, None) == "sent" and "measurement" not in sent[-1]


def test_viewer_not_running_starts_with_pet_exp(monkeypatch, tmp_path):
    launched = []
    monkeypatch.setattr(llv, "send", lambda m, timeout_ms=1500: False)
    monkeypatch.setattr(llv, "_launch", lambda args: launched.append(args) or "started")
    info = {"run_id": "r", "minutes": 1.0, "fraction": 1.0, "share": 0.2, "paths": []}
    llv.notify_exp(info)
    assert launched[-1][0] == "--pet-exp" and json.loads(launched[-1][1]) == info   # 沒有要開的檔：記完就結束
    f = tmp_path / "b.nc"
    llv.open_file(f, info)
    assert launched[-1][0] == str(f.resolve()) and launched[-1][1] == "--pet-exp"


def test_pet_exp_setting_off(monkeypatch, captured):
    sent, _ = captured
    monkeypatch.setattr(llv, "pet_exp_enabled", lambda: False)
    assert llv.notify_exp({"run_id": "r"}) is None and sent == []


def test_remote_split_measurer_20_initiator_80(captured):
    from labcontrol.apps.qt.workbench.remote_mixin import RemoteMixin
    from labcontrol.remote.node import NodeService

    sent, _ = captured
    pet = NodeService._pet_exp(None, _ds(run_id=""), "run-7")            # 量測的電腦
    assert sent[-1]["cmd"] == "exp" and sent[-1]["measurement"]["share"] == 0.2
    assert pet == {"run_id": "run-7", "minutes": sent[-1]["measurement"]["minutes"],
                   "fraction": sent[-1]["measurement"]["fraction"]}
    mine = RemoteMixin._remote_pet_info({"run_id": "run-7", "pet": pet})    # 發起的電腦
    assert mine["share"] == 0.8 and mine["run_id"] == "run-7"
    assert RemoteMixin._remote_pet_info({"run_id": "run-7"}) is None


def test_runner_records_pause_time(station, tmp_path):
    from labcontrol.measure import Experiment

    from .conftest import experiment_cfg

    station.sim_time_scale = 0.0
    exp = Experiment(station, experiment_cfg(stop=158.62))
    runner = exp.create_runner(exp.plan_output(root=tmp_path))
    paused = threading.Event()

    def on_point(*_a, **_k):
        if not paused.is_set():
            paused.set()
            runner.pause()

    tok = station.bus.subscribe("run.progress", on_point)
    try:
        runner.start()
        assert paused.wait(30)
        t0 = time.time()
        while runner.state.value != "paused" and time.time() - t0 < 10:
            time.sleep(0.02)
        time.sleep(0.6)
        runner.resume()
        assert runner.wait(60)
    finally:
        station.bus.unsubscribe(tok)
    ds = runner.dataset
    assert ds.metadata.get("paused_seconds", 0) >= 0.5
    info = llv.measurement_info(ds)
    assert info["run_id"] == runner.run_id and info["fraction"] == 1.0


def test_exp_from_background_thread_goes_through_main_thread(captured):
    """1.0.36：量測節點在背景執行緒送經驗值 → 排到主執行緒送（在背景執行緒用 Qt 連線會讓程式閃退）。"""
    import threading
    import time

    from PyQt6 import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    llv.use_gui_thread()
    sent, _ = captured
    where = []
    orig = llv.notify_exp
    llv.notify_exp = lambda info: where.append(threading.current_thread() is threading.main_thread()) or orig(info)
    try:
        r = []
        t = threading.Thread(target=lambda: r.append(llv.notify_exp_any_thread({"run_id": "bg-1", "minutes": 1.0})))
        t.start()
        t.join(5)
        assert r == ["queued"] and sent == []                 # 背景執行緒沒有直接送
        end = time.time() + 3
        while not sent and time.time() < end:
            app.processEvents()
            time.sleep(0.01)
        assert where == [True] and sent[-1]["cmd"] == "exp" and sent[-1]["measurement"]["run_id"] == "bg-1"
        assert llv.notify_exp_any_thread({"run_id": "main-1"}) == "sent"      # 主執行緒：照原本直接送
    finally:
        llv.notify_exp = orig
