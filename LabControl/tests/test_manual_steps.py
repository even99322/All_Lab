"""1.0.45：手動參數（YIG 高度、樣品…）與人工步驟（量到一半停下來等人調好、填實際值再繼續）。"""
import json
import threading

import numpy as np
import pytest

from labcontrol.data.manual import manual_items, manual_text
from labcontrol.data.writers.netcdf import NetCDFWriter, var_name
from labcontrol.remote.codec import decode_event, encode_event
from labcontrol.scheme import Block, Scheme, build_catalog, compile_scheme
from labcontrol.scheme.catalog import MANUAL, REPEAT
from tests.test_scheme import MAG_LAB, errors, mst  # noqa: F401


@pytest.fixture
def cat(mst):  # noqa: F811
    return build_catalog(mst)


def meas():
    return Block("measure", instrument="VNA1", traces=["S21"], settings={"points": 11})


def height(*children, start=1.0, stop=3.0, points=3, **kw):
    return Block("set", target=MANUAL, mode="sweep", axis_name="YIG 高度", unit="mm", start=start, stop=stop,
                 points=points, children=list(children), **kw)


def step(name="", value=None, **kw):
    return Block("set", target=MANUAL, mode="fixed", axis_name=name, value=value, unit="mm" if name else "", **kw)


def current(*children, start=50, stop=51, n=2):
    return Block("set", target="magnet_A", mode="sweep", start=start, stop=stop, points=n, unit="mA",
                 children=list(children))


def scheme(*blocks, **kw):
    s = Scheme(name="manual", blocks=[*blocks, Block("save", formats=["netcdf"])], **kw)
    s.run.update(approach_rate="50 mA/s", park="none")
    return s


def texts(res, level):
    return [i.message for i in res.issues if i.level == level]


class Person:
    """坐在儀器前面的人：每次停下來就照 answers 回答（None = 直接按繼續、字串 = 按別的鍵）。"""

    def __init__(self, runner, answers, after=0):
        self.runner, self.answers, self.after = runner, list(answers), after
        self.asked, self.done, self.previews = [], [], 0
        self._tok = [runner.bus.subscribe("manual.step", self._step), runner.bus.subscribe("point.shot", self._shot)]
        self._wait = None

    def _step(self, _t, p):
        if not p["active"]:
            self.done.append(p)
            return
        self.asked.append((p["index"], p["name"], p["value"]))
        self._wait = p
        if not self.after:
            self._answer()

    def _shot(self, _t, p):
        if p.get("preview"):
            self.previews += 1
            if self._wait is not None and self.previews >= self.after:
                self._answer()

    def _answer(self):
        p, self._wait = self._wait, None
        a = self.answers.pop(0) if self.answers else None
        if isinstance(a, str):
            getattr(self.runner, a)()
        elif a is None:
            self.runner.resume()
        else:
            self.runner.step_done(a, p["id"])


def run(res, st, tmp_path, answers=(), after=0):
    exp = res.experiment(st)
    out = exp.plan_output(root=tmp_path)
    r = exp.create_runner(out)
    who = Person(r, answers, after)
    ds = r.run()
    assert r.error is None, r.error
    return exp, out, ds, who


# ---- 方案 -----------------------------------------------------------------------------------
def test_scheme_and_catalog(cat):
    t = cat.target(MANUAL)
    assert t is not None and t.group == "manual" and cat.targets[-1].ref == REPEAT
    s = scheme(height(current(meas()), prompt="轉千分尺"), manual=[{"name": "樣品", "value": "A1", "unit": ""}])
    s2 = Scheme.from_dict(json.loads(json.dumps(s.to_dict())))
    assert s2.blocks[0].prompt == "轉千分尺" and s2.manual == s.manual
    assert "prompt" not in scheme(height(meas())).blocks[0].to_dict() and "manual" not in scheme(meas()).to_dict()
    res = compile_scheme(s2, cat)
    assert res.ok, errors(res)
    assert [lp.axis_name for lp in res.loops] == ["YIG 高度", "magnet_A Current"] or res.loops[0].axis_name == "YIG 高度"
    assert res.config["sweep"][0]["target"] == "" and res.config["sweep"][0]["unit"] == "mm"
    (st,) = res.config["run"]["steps"]
    assert (st["name"], st["depth"], st["axis"], st["channel"], st["prompt"]) == ("YIG 高度", 1, 0, "", "轉千分尺")
    assert st["preview"] is True
    assert any("停下來 3 次" in m for m in texts(res, "info")) and not texts(res, "warning")
    assert res.config["manual"] == [{"name": "樣品", "value": "A1", "unit": ""}]


def test_compile_warnings(cat):
    res = compile_scheme(scheme(current(height(meas()))), cat)
    assert res.ok and any("不在最外圈" in m and "共 6 次" in m for m in texts(res, "warning"))
    assert res.config["run"]["steps"][0]["channel"] == "YIG 高度（實際）"
    res = compile_scheme(scheme(current(meas(), step("相位", 90))), cat)
    assert any("放在量測後面" in m for m in texts(res, "warning"))
    assert any("重複" in m for m in errors(compile_scheme(scheme(height(step("YIG 高度"), meas())), cat)))
    assert any("量測通道一樣" in m for m in errors(compile_scheme(scheme(step("S21"), meas()), cat)))
    # 手動參數跟人工步驟同名：由步驟記錄；沒填的不存；數字存成數字
    res = compile_scheme(scheme(step("YIG 高度", 2), meas(), manual=[
        {"name": "YIG 高度", "value": "9", "unit": "mm"}, {"name": "相位", "value": "90", "unit": "deg", "note": "移相器"},
        {"name": "樣品", "value": ""}]), cat)
    assert res.config["manual"] == [{"name": "相位", "value": 90.0, "unit": "deg", "note": "移相器"}]
    # 一筆量測很慢：等人的時候不邊等邊量
    slow = meas()
    slow.settings.update(points=1001, if_bw="10 Hz")
    assert compile_scheme(scheme(step(), slow), cat).config["run"]["steps"][0]["preview"] is False


# ---- 量測 -----------------------------------------------------------------------------------
def test_height_axis_stores_what_the_person_typed(mst, cat, tmp_path):  # noqa: F811
    """最外圈手動軸：每個高度只停一次；填的實際值就是檔案裡的軸。"""
    xr = pytest.importorskip("xarray")
    res = compile_scheme(scheme(height(current(meas()))), cat)
    exp, out, ds, who = run(res, mst, tmp_path, [1.02, None, 3.1])
    assert who.asked == [(0, "YIG 高度", 1.0), (2, "YIG 高度", 2.0), (4, "YIG 高度", 3.0)]
    assert [r.setpoints["YIG 高度"] for r in ds.records] == [1.02, 1.02, 2.0, 2.0, 3.1, 3.1]
    assert [r["value"] for r in ds.metadata["manual_steps"]] == [1.02, 2.0, 3.1]
    assert ds.metadata["manual_steps"][0]["planned"] == 1.0 and ds.metadata["paused_seconds"] >= 0
    assert ds.metadata["sweep"][0]["first"] == 1.02 and ds.metadata["sweep"][0]["last"] == 3.1
    (path,) = exp.export(ds, out)
    with xr.open_dataset(path, engine="h5netcdf") as x:
        assert x.attrs["layout"] == "grid" and list(x["YIG_height"].values) == [1.02, 2.0, 3.1]
        assert x["YIG_height"].attrs["units"] == "mm" and x["YIG_height"].attrs["long_name"] == "YIG 高度"
        assert np.isfinite(x["S21"].values).all()


def test_one_file_per_height_keeps_the_height(mst, cat, tmp_path):  # noqa: F811
    xr = pytest.importorskip("xarray")
    s = Scheme(name="split", blocks=[height(current(meas()), Block("save", formats=["netcdf"]), points=2, stop=2.0)],
               manual=[{"name": "樣品", "value": "A1"}])
    s.run.update(approach_rate="50 mA/s", park="none")
    res = compile_scheme(s, cat)
    assert res.ok, errors(res)
    exp, out, ds, _ = run(res, mst, tmp_path, [1.25, 2.5])
    paths = exp.export(ds, out)
    assert len(paths) == 2
    got = []
    for p in paths:
        with xr.open_dataset(p, engine="h5netcdf") as x:
            got.append((float(x.attrs["manual_YIG_height"]), x.attrs["manual_YIG_height_units"], x.attrs["manual"]))
    assert got == [(1.25, "mm", "樣品 = A1；YIG 高度 = 1.25 mm"), (2.5, "mm", "樣品 = A1；YIG 高度 = 2.5 mm")]


def test_inner_height_goes_to_its_own_channel(mst, cat, tmp_path):  # noqa: F811
    """不在最外圈：軸留計畫的值，實際值另外一欄（每次重調都不一樣）。"""
    res = compile_scheme(scheme(current(height(meas(), points=2, stop=2.0))), cat)
    _, _, ds, who = run(res, mst, tmp_path, [1.1, 2.1, 1.2, 2.2])
    assert len(who.asked) == 4
    assert list(ds.column("YIG 高度（實際）")) == [1.1, 2.1, 1.2, 2.2]
    assert [r.setpoints["YIG 高度"] for r in ds.records] == [1, 2, 1, 2]
    assert ds.channel("YIG 高度（實際）").unit == "mm" and ds.channel("S21").vector


def test_steps_inside_and_before_the_loop(mst, cat, tmp_path):  # noqa: F811
    """開始前的步驟 → 跟手動參數一起存；迴圈裡的步驟 → 純量通道；沒名字的只停下來。"""
    res = compile_scheme(scheme(step("間距", 5.0), current(step("相位"), step(prompt="蓋上蓋子"), meas())), cat)
    assert res.ok, errors(res)
    _, _, ds, who = run(res, mst, tmp_path, [5.2, 90, None, None, None])
    assert [(i, n) for i, n, _ in who.asked] == [(0, "間距"), (0, "相位"), (0, ""), (1, "相位"), (1, "")]
    assert who.asked[3][2] == 90                                    # 沒有建議值：帶上次填的
    assert list(ds.column("相位")) == [90, 90]
    assert manual_items(ds.metadata) == [{"name": "間距", "value": 5.2, "unit": "mm"}]
    # 都不填：不會讓存檔壞掉
    res = compile_scheme(scheme(current(step("相位"), meas())), cat)
    exp, out, ds, _ = run(res, mst, tmp_path)
    assert np.isnan(ds.column("相位")).all() and len(exp.export(ds, out)) == 1


def test_curve_keeps_moving_while_waiting(mst, cat, tmp_path):  # noqa: F811
    """等人的時候一直量給人看；這些不存進資料，也不記過載。"""
    res = compile_scheme(scheme(step("YIG 高度", 2.0), meas()), cat)
    exp = res.experiment(mst)
    seen = []
    real = exp.procedure.measure
    exp.procedure.measure = lambda ctx: (seen.append(ctx.preview), real(ctx))[1]
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    who = Person(r, [2.2], after=3)
    ds = r.run()
    assert who.previews == 3 and seen == [True, True, True, False]
    assert len(ds) == 1 and len(ds.records[0].shots) == 1


def test_preview_failure_only_stops_the_preview(mst, cat, tmp_path):  # noqa: F811
    res = compile_scheme(scheme(step("YIG 高度", 2.0), meas()), cat)
    exp = res.experiment(mst)
    real, calls = exp.procedure.measure, []

    def measure(ctx):
        calls.append(ctx.preview)
        if ctx.preview:
            threading.Timer(0.3, r.step_done).start()
            raise RuntimeError("timeout")
        return real(ctx)
    exp.procedure.measure = measure
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    ds = r.run()
    assert r.state.value == "finished" and len(ds) == 1 and calls == [True, False]
    assert manual_text(manual_items(ds.metadata)) == "YIG 高度 = 2 mm"


def test_rollback_and_stop_while_waiting(mst, cat, tmp_path):  # noqa: F811
    res = compile_scheme(scheme(height(meas())), cat)
    # 第二個高度停下來時按「退回」：上一個高度要重新調、重新量
    _, _, ds, who = run(res, mst, tmp_path, [1.1, "rollback", 1.2, 2.2, 3.3])
    assert [i for i, _, _ in who.asked] == [0, 1, 0, 1, 2] and who.asked[2][2] == 1.1
    assert [r.setpoints["YIG 高度"] for r in ds.records] == [1.2, 2.2, 3.3]
    assert [d["done"] for d in who.done] == [True, False, True, True, True]
    exp = compile_scheme(scheme(height(meas())), cat).experiment(mst)
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    Person(r, [None, "stop"])
    ds = r.run()
    assert r.state.value == "aborted" and len(ds) == 1


def test_answer_for_another_step_is_ignored(mst, cat, tmp_path):  # noqa: F811
    """連續兩個步驟、按鈕多按一下：第二個步驟不會被當成已經調好。"""
    res = compile_scheme(scheme(step("間距", 5.0), step("相位", 90.0), meas()), cat)
    exp = res.experiment(mst)
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    asked = []

    def on(_t, p):
        if p["active"]:
            asked.append(p)
            r.step_done(5.5 if len(asked) == 1 else 91, p["id"])
            if len(asked) == 1:
                r.step_done(7.7, p["id"])
    mst.bus.subscribe("manual.step", on)
    ds = r.run()
    assert [(m["name"], m["value"]) for m in manual_items(ds.metadata)] == [("間距", 5.5), ("相位", 91.0)]


def test_background_stage_can_ask(mst, cat, tmp_path):  # noqa: F811
    """量完之後「拿掉 YIG → 量背景」：背景階段也會停下來等。"""
    s = Scheme(name="bg", blocks=[current(meas()), Block("save", formats=["netcdf"]), step(prompt="把 YIG 拿掉"), meas(),
                                  Block("save", formats=["netcdf"]), Block("debg")])
    s.run.update(approach_rate="50 mA/s", park="none")
    res = compile_scheme(s, cat)
    assert res.ok, errors(res)
    assert res.config["post"][0]["run"]["steps"][0]["prompt"] == "把 YIG 拿掉" and "steps" not in res.config["run"]
    exp, out, ds, _ = run(res, mst, tmp_path)
    asked = []

    def on(_t, p):
        if p["active"]:
            asked.append(p["text"])
            from labcontrol.measure.runner import Runner

            next(r for r in Runner.active_runners() if r.run_id == p["run_id"]).step_done()
    mst.bus.subscribe("manual.step", on)
    paths = exp.export(ds, out)
    assert asked == ["把 YIG 拿掉"] and len(paths) == 3


def test_native_file_gets_the_actual_heights(mst, cat, tmp_path):  # noqa: F811
    """逐點備份檔在開始時就寫了軸，量完要換成實際值。"""
    import h5py

    from labcontrol.data.writers.hdf5_native import HDF5Writer

    exp = compile_scheme(scheme(height(meas())), cat).experiment(mst)
    r = exp.create_runner(None)
    r.writers.append(HDF5Writer(tmp_path / "raw.h5"))
    Person(r, [1.5, 2.5, 3.5])
    r.run()
    with h5py.File(tmp_path / "raw.h5") as f:
        assert list(f["axes/0"][...]) == [1.5, 2.5, 3.5] and list(f["setpoints"][:, 0]) == [1.5, 2.5, 3.5]
        assert len(json.loads(f.attrs["metadata"])["manual_steps"]) == 3


# ---- 遠端、檔案 --------------------------------------------------------------------------------
def test_remote_sees_the_actual_height(mst, cat, tmp_path):  # noqa: F811
    exp = compile_scheme(scheme(height(meas())), cat).experiment(mst)
    r = exp.create_runner(exp.plan_output(root=tmp_path))
    state = {"ds": None, "steps": 0, "previews": 0}

    def forward(topic, p):
        ev = encode_event(topic, p, r)
        if ev is None:
            return
        t, q, state["ds"] = decode_event(json.loads(json.dumps(ev)), state["ds"])
        state["previews"] += t == "point.shot" and bool(q.get("preview"))
        if t == "manual.step" and q["active"]:
            state["steps"] += 1
            threading.Timer(0.05, r.step_done, (q["value"] + 0.5, q["id"])).start()
    mst.bus.subscribe("*", forward)
    r.run()
    ds = state["ds"]
    assert state["steps"] == 3 and state["previews"] >= 1
    assert list(ds.axes[0].values) == [1.5, 2.5, 3.5] == list(ds.plan.axes[0].values)


def test_names_in_files():
    assert var_name("YIG 高度") == "YIG_height" and var_name("YIG 高度（實際）") == "YIG_height_actual"
    assert var_name("相位") == "phase" and var_name("magnet_A Current") == "magnet_A_Current"
    assert var_name("電流") == "var"
    from labcontrol.data.dataset import Dataset

    x = NetCDFWriter().to_xarray(Dataset("d", [], [], {"manual": [{"name": "樣品", "value": "A1", "unit": ""},
                                                                 {"name": "相位", "value": 90.0, "unit": "deg"}]}))
    assert x.attrs["manual"] == "樣品 = A1；相位 = 90 deg"
    assert x.attrs["manual_sample"] == "A1" and x.attrs["manual_phase"] == 90.0 and x.attrs["manual_phase_units"] == "deg"
