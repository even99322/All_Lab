"""整批分析（analysis/batch.py）：用已知答案的資料，看每一點的結果、P^n、來回掃描比較、CSV。"""
import csv

import numpy as np
import pytest

from labcontrol.analysis import batch
from labcontrol.analysis.ep.synth import response
from labcontrol.core import waveform as wf
from labcontrol.data.dataset import AxisSpec, ChannelSpec, Dataset, PointRecord

F0 = 5.02e9
rng = np.random.default_rng(3)


def noise(n, s):
    return s / np.sqrt(2) * (rng.normal(size=n) + 1j * rng.normal(size=n))


def make(channel, axes, rows, settings=None, swap=False):
    """rows：[(各軸的 SI 值, 資料)…]"""
    ds = Dataset("t", axes, [channel], {"snapshot": {"SHFQC1": {"parameters": {k: {"value": v} for k, v in (settings or {}).items()}}}})
    for i, (sp, z) in enumerate(rows):
        ds.add(PointRecord(i, dict(zip([a.name for a in axes], sp)), [{channel.name: z}]))
    return ds


def s21(values, zeros, sigma=2e-4, name="電流", unit="mA", scale=1e3):
    f = F0 + np.arange(-6e6, 6e6 + 1, 2e4)
    ch = ChannelSpec("S21", vector=True, complex=True, x_unit="Hz", x_values=f, source="VNA1")
    poles = (F0 - 0.9e6 + 1.6e6j, F0 + 0.9e6 + 1.7e6j)
    rows = [((v,), 0.03 * response(f, zeros(v), poles, delay_s=20e-9) + noise(f.size, 0.03 * sigma)) for v in values]
    return make(ch, [AxisSpec(name, "magnet_A.level", "A", np.array(values), unit, scale)], rows)


def test_zeros_follow_the_current():
    vals = [0.1, 0.101, 0.102]
    half = {0.1: 0.8e6, 0.101: 0.4e6, 0.102: 0.0}
    ds = s21(vals, lambda v: (F0 - half[v] + 1e5j, F0 + half[v] + 1e5j))
    t = batch.analyze(ds, "S21", "zeros")
    gap, err = t.col("gap").shown()
    assert gap[:2] == pytest.approx([1.6, 0.8], abs=0.03) and (np.abs(gap[:2] - [1.6, 0.8]) < 4 * err[:2]).all()
    assert np.isnan(gap[2]) and t.col("gap_max").shown()[0][2] < 0.4 and "分不開" in t.notes[2]
    assert t.col("center").shown()[0] == pytest.approx([5.02] * 3, abs=2e-5) and t.col("center_im").shown()[0] == pytest.approx([0.1] * 3, abs=0.02)
    assert t.col("pole_gap").shown()[0] == pytest.approx([1.8] * 3, abs=0.05) and t.col("p1_im").shown()[0] == pytest.approx([1.6] * 3, abs=0.05)
    assert t.x("電流") == pytest.approx([100, 101, 102]) and t.groups("電流") == [("", [0, 1, 2])]


def test_single_zero_and_window():
    f = F0 + np.arange(-6e6, 6e6 + 1, 2e4)
    ch = ChannelSpec("S21", vector=True, complex=True, x_unit="Hz", x_values=f, source="VNA1")
    ax = AxisSpec("I", "magnet_A.level", "A", np.arange(3.0))
    z = [response(f, (F0 + k * 1e6 - 3e5j,), (F0 + k * 1e6 + 9e5j,)) + noise(f.size, 1e-3) for k in range(3)]
    ds = make(ch, [ax], [((k,), v) for k, v in enumerate(z)])
    for kw in ({}, {"follow": 2e6}, {"band": (F0 - 3e6, F0 + 5e6)}):
        t = batch.analyze(ds, "S21", "zeros", **kw)
        assert t.notes == ["一個零點"] * 3 and np.isnan(t.col("gap").values).all()
        v, e = t.col("z1_im").shown()
        assert v == pytest.approx([-0.3] * 3, abs=0.01) and (np.abs(v + 0.3) < 5 * e).all()      # 虛部 < 0 = 過耦合
        assert (t.col("z1_re").shown()[0] - 5.02) * 1e3 == pytest.approx([0, 1, 2], abs=0.01)
    t = batch.analyze(ds, "S21", "zeros", band=(F0, F0 + 1e5))
    assert all("至少要 20 點" in n for n in t.notes) and np.isnan(t.col("z1_re").values).all()


WAVE = {"pulse_length": 1e-6, "waveform": "square(L)", "center_freq": F0}


def wave(rows, axes, settings, length=2e-6, dt=1e-9, names=("WAVE",)):
    t = (np.arange(int(length / dt)) + 0.25) * dt
    ch = ChannelSpec(names[0], vector=True, complex=True, x_unit="s", x_values=t, source="SHFQC1")
    return make(ch, axes, [(sp, fn(t)) for sp, fn in rows], settings)


def tail(tau, delta, amp=0.3, bg=0.0, split=0.0):
    def fn(t):
        x = t - 1.224e-6
        on = (t > 0.224e-6) & (x < 0)
        s = sum(np.exp((-1 / tau + 2j * np.pi * (delta + d)) * x) for d in ((-split / 2, split / 2) if split else (0,)))
        return np.where(x >= 0, amp * s * (1 + 0j), 0.0) + 0.8 * on + bg * (t > 0.3e-6) + noise(t.size, 1e-4)
    return fn


def test_decay_follows_the_power_and_the_pulse_length():
    """分裂 ∝ P^(1/4)；掃脈衝長度時，衰減從哪裡開始要跟著那一點的設定。"""
    dbm = [0.0, 5.0, 10.0, 15.0, 20.0]
    ax = AxisSpec("泵浦", "SHFQC1.sg1.power", "dBm", np.array(dbm))
    ds = wave([((p,), tail(120e-9, 1e6, split=4e6 * 10 ** (p / 40))) for p in dbm], [ax], WAVE)
    t = batch.analyze(ds, "WAVE", "decay")
    y, e = t.col("split").shown()
    assert y == pytest.approx([4 * 10 ** (p / 40) for p in dbm], rel=0.01) and set(t.notes) == {"兩個模態"}
    r = batch.power_law(batch.to_mw(t.x("泵浦"), "dBm"), y, e)
    assert abs(r.n - 0.25) < 3 * r.n_err < 0.03 and r.amp == pytest.approx(4, rel=0.01) and "跟 0.25" in batch.power_text(r)
    assert t.col("tau").shown()[0] == pytest.approx([120] * 5, rel=0.03)

    ax = AxisSpec("脈衝", "SHFQC1.pulse_length", "s", np.array([1e-6]))
    ds = wave([((1e-6,), tail(80e-9, 0.0))], [ax], {**WAVE, "pulse_length": 0.2e-6})
    t = batch.analyze(ds, "WAVE", "decay", model="one")
    assert t.col("tau").shown()[0][0] == pytest.approx(80, rel=0.02) and t.col("kappa").shown()[0][0] == pytest.approx(3.98, rel=0.02)


def test_decay_with_a_background_file():
    ax = AxisSpec("I", "magnet_A.level", "A", np.array([0.0, 1.0]))
    ds = wave([((k,), tail(80e-9, 0.0, bg=0.05)) for k in (0.0, 1.0)], [ax], WAVE)
    ref = wave([((), lambda t: 0.05 * (t > 0.3e-6) + 0.8 * ((t > 0.224e-6) & (t < 1.224e-6)) + noise(t.size, 1e-4))], [], WAVE, names=("bg",))
    t = batch.analyze(ds, "WAVE", "decay", model="one", ref=ref)
    assert t.col("tau").shown()[0] == pytest.approx([80, 80], rel=0.02)
    short = wave([((), lambda t: 0j * t)], [], WAVE, length=1e-6)
    assert "橫軸" in batch.analyze(ds, "WAVE", "decay", ref=short).notes[0]


def test_pulse_reading_per_row():
    from tests.test_pulse_response import ep, flat, rec, split

    text = "gauss(1600, sigma=200)"
    t, z, _ = rec(text, split)
    ch = ChannelSpec("WAVE", vector=True, complex=True, x_unit="s", x_values=t, source="SHFQC1")
    ds = make(ch, [AxisSpec("I", "m.level", "A", np.arange(2.0))], [((0.0,), z), ((1.0,), rec(text, ep)[1])], {"waveform": text, "pulse_length": 1e-6})
    ref = make(ch, [], [((), rec(text, flat, seed=5)[1])])
    out = batch.analyze(ds, "WAVE", "pulse", ref=ref)
    gap = out.col("gap").shown()[0]
    assert gap[0] == pytest.approx(1.8, abs=0.1) and np.isnan(gap[1]) and out.col("gap_max").shown()[0][1] < 0.5 and "候選" in out.notes[1]
    ds.metadata.clear()
    assert "沒有記送出的波形" in batch.analyze(ds, "WAVE", "pulse").notes[0]


def test_comb_per_row():
    f = F0 + np.arange(-5e6, 5e6 + 1, 25e3)
    ch = ChannelSpec("SPEC", unit="sqrt(mW)", vector=True, complex=False, x_unit="Hz", x_values=f, source="SHFQC1")

    def spec(teeth):
        p = 1e-10 * (1 + 0.1 * rng.normal(size=f.size))
        for k in teeth:
            p = p + 1e-6 * np.sinc((f - F0 - 0.3e6 - k * 0.8e6) / 50e3) ** 2
        return np.sqrt(np.abs(p))
    ds = make(ch, [AxisSpec("P", "x.power", "dBm", np.arange(2.0))], [((0.0,), spec([0])), ((1.0,), spec(range(-3, 4)))],
              {"rbw": 50e3, "spec_averages": 100})
    assert batch.methods_for(ch) == ["comb"]
    t = batch.analyze(ds, "SPEC", "comb")
    assert t.col("teeth").values == [0, 7] and np.isnan(t.col("spacing").values[0])
    assert t.col("spacing").shown()[0][1] == pytest.approx(0.8, abs=0.002) and t.col("total_dbm").shown()[0] == pytest.approx([-60, -51.5], abs=0.4)


def test_power_law_says_what_it_cannot_do():
    p = 10 ** (np.arange(0, 21, 4) / 10)
    r = batch.power_law(p, 3 * np.sqrt(p) * np.array([1.01, 0.99, 1.0, 1.01, 0.99, 1.0]))
    assert r.n == pytest.approx(0.5, abs=0.01) and "差" in batch.power_text(r)
    r = batch.power_law(p, 3 * p ** 0.25 * np.array([1.3, 0.8, 1.2, 0.8, 1.3, 0.9]), np.full(6, 0.02))
    assert "不是單純的" in batch.power_text(r) and r.n_err > 0.02                    # 散布大：誤差跟著放大
    with pytest.raises(batch.BatchFailed, match="至少要 3 個"):
        batch.power_law(p, [np.nan] * 4 + [1, 2])
    with pytest.raises(batch.BatchFailed, match="不是功率"):
        batch.to_mw([1, 2, 3], "mA")
    assert batch.to_mw([0, 10], "dBm") == pytest.approx([1, 10]) and batch.to_mw([1], "µW") == pytest.approx([1e-3])


def test_changes_with_power_and_direction():
    same = lambda v: (F0 - 5e5 + 1e5j, F0 + 5e5 + 1e5j)  # noqa: E731
    up = s21([0.1, 0.101, 0.102], same)
    down = s21([0.102, 0.101, 0.1], lambda v: same(v) if v != 0.101 else (F0 - 6e5 + 1e5j, F0 + 5e5 + 1e5j))
    assert not any(c.changed for c in batch.compare(up, s21([0.1, 0.101, 0.102], same), "S21"))
    got = batch.compare(up, down, "S21")
    assert [c.changed for c in got] == [False, True, False] and "1 / 3 點變了" in batch.change_text(got, "來回掃描")
    assert [c.changed for c in batch.changes(s21([0.0, 1.0, 2.0], lambda v: (F0 + v * 1e5 + 1e5j, F0 + 1e6 + 1e5j)), "S21", "電流")] == [True, True]
    assert "都沒有" in batch.change_text(batch.changes(s21([0.0, 1.0], same), "S21", "電流"), "功率")
    with pytest.raises(batch.BatchFailed, match="沒有設定相同"):
        batch.compare(up, s21([0.5, 0.6], same), "S21")


def test_two_axes_csv_and_stop(tmp_path):
    f = F0 + np.arange(-3e6, 3e6 + 1, 5e4)
    ch = ChannelSpec("S21", vector=True, complex=True, x_unit="Hz", x_values=f, source="VNA1")
    axes = [AxisSpec("電流", "magnet_A.level", "A", np.array([0.1, 0.2]), "mA", 1e3), AxisSpec("功率", "VNA1.power", "dBm", np.array([-20.0, -10.0]))]
    ds = make(ch, axes, [((i, p), response(f, (F0 + 2e5j,), (F0 + 9e5j,)) + noise(f.size, 1e-3)) for i in (0.1, 0.2) for p in (-10.0, -20.0)])
    ds.records[1].shots[0]["S21"] = np.full(f.size, np.nan)
    t = batch.analyze(ds, "S21", "zeros")
    assert [g for g, _r in t.groups("功率")] == ["電流 = 100 mA", "電流 = 200 mA"] and t.groups("功率")[0][1] == [1, 0]
    assert "缺資料" in t.notes[1] and len(batch.changes(ds, "S21", "功率")) == 2
    p = batch.write_csv(tmp_path / "a.csv", t)
    rows = list(csv.reader(open(p, encoding="utf-8-sig")))
    assert rows[0][:2] == ["電流 (mA)", "功率 (dBm)"] and len(rows) == 5 and rows[1][0] == "100" and rows[0][-1] == "說明"
    k = rows[0].index("零點 1 虛部 (MHz)")
    assert float(rows[1][k]) == pytest.approx(0.2, abs=0.01) and rows[2][k] == "" and rows[0][k + 1] == "零點 1 虛部 誤差 (MHz)"
    assert len(batch.analyze(ds, "S21", "zeros", progress=lambda i, _n: i < 2).notes) == 2
    with pytest.raises(batch.BatchFailed):
        batch.analyze(ds, "S21", "decay")
