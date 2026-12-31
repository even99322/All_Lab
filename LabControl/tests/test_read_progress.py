"""SHFQC+ 讀取進度：掃頻、頻譜看儀器回報的點數，時域看時間；即時面板與量測中都看得到。"""
import time

import numpy as np
import pytest

from labcontrol.core.progress import ReadProgress, seconds
from labcontrol.drivers.zurich import labone

from tests.test_domain_layout import gui, lab, measure, pump, win  # noqa: F401
from tests.test_shfqc import _dev, world  # noqa: F401
from tests.test_shfqc_wave import WAVE
from tests.test_wave_gui import _live


def test_text(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    p = ReadProgress("掃頻", 10.0, points=501)
    now[0] += 2
    assert p.text() == "掃頻 20%（501 點），剩 8.0 s"                # 儀器還沒回報：用時間算
    p.update(167, 501)
    assert p.text() == "掃頻 33%（167/501 點），剩 4.0 s"             # 量得比預計快
    p.averages = 3
    p.update(501, 1503)
    assert p.text() == "掃頻 33%（501/1503，501 點 × 3 次平均），剩 4.0 s"
    w = ReadProgress("時域", 5.0, waiting="等外部觸發")
    now[0] += 1.5
    assert w.text() == "時域 1.5 s / 5.0 s，剩 3.5 s" and w.fraction == pytest.approx(0.3)
    now[0] += 5
    assert w.text() == "時域 已讀 6.5 s（預計 5.0 s），等外部觸發" and w.fraction == 0.99
    with w:
        now[0] += 0.3
    now[0] += 9
    assert not w.active and w.elapsed == pytest.approx(0.3)
    assert not ReadProgress("時域", 0.05).visible and p.visible
    assert [seconds(t) for t in (3.21, 65, 3723)] == ["3.2 s", "1:05", "1:02:03"]


def test_official_sweeper_reports():
    """官方 Sweeper 等結果時，進度交給我們而不是印到終端機；用完恢復原狀。"""
    mod = pytest.importorskip("zhinst.utils.shf_sweeper")

    class Daq:
        n = 0

        def poll(self, *_a, **_k):
            time.sleep(0.3)
            self.n += 100
            got = {"acquired": {"value": [self.n]}}
            if self.n == 400:
                got["data"] = [{"vector": np.zeros(400)}]
            return got

    sw, seen = mod.ShfSweeper(Daq(), "dev0001"), []
    with labone.sweep_progress(lambda done, total: seen.append((done, total))):
        sw._poll_results("data", "acquired", 400)
    assert seen[0] == (100, 400) and seen[-1] == (400, 400) and len(seen) >= 3
    n = len(seen)
    mod._print_sweep_progress(1, 2, 5e9)                     # 不在我們的掃頻裡：照原本的印
    assert len(seen) == n


def test_driver_keeps_progress(world, monkeypatch):  # noqa: F811
    d = _dev()
    d.connect()
    d.configure(points=201, averages=4, integration_time=1e-3)
    seen, run = [], world.sweeper.run

    def spy():
        p = d.read_progress
        p.update(402, 804)
        seen.append((p.what, p.active, p.points, p.averages, p.fraction, p.expect))
        return run()
    monkeypatch.setattr(world.sweeper, "run", spy)
    d.acquire("S21")
    assert seen[0][:5] == ("掃頻", True, 201, 4, 0.5) and seen[0][5] == pytest.approx(0.804, rel=0.01)
    assert not d.read_progress.active
    d.configure(**{**WAVE, "shots": 1000, "period": 10e-6})
    wait = d._wait_scope
    monkeypatch.setattr(d, "_wait_scope", lambda *a: (seen.append(d.read_progress), wait(*a))[1])
    d.acquire("WAVE")
    p = seen[-1]
    assert p.what == "時域" and p.expect == pytest.approx(0.01, rel=0.01) and p.points == 0 and not p.active


@gui
def test_live_panel_shows_progress(win, lab):  # noqa: F811
    vna = _live(win)
    assert vna.read_bar.isVisible() and vna.rate.isHidden()
    assert "儀器量" in vna.read_bar.format() and vna.read_bar.value() == 0
    lab.sim_time_scale = 1.0
    vna.edits["integration_time"].setText("3 ms")            # 501 點 × 3 ms = 1.5 s
    vna._mark("integration_time")
    vna.apply()
    assert pump(lambda: "掃頻" in vna.rate.text() and "/501 點" in vna.rate.text() and "剩" in vna.rate.text())
    assert 0 < vna.read_bar.value() < 1000 and vna.read_bar.format() == vna.rate.text()
    assert pump(lambda: "（儀器量 1.5" in vna.rate.text())
    vna.set_mode("time")
    assert pump(lambda: "shots" in vna.edits and vna.edits["shots"].text())
    for k, v in (("shots", "50000"), ("period", "30 us")):    # 5 萬次 × 30 µs = 1.5 s
        vna.edits[k].setText(v)
        vna._mark(k)
    vna.apply()
    assert pump(lambda: vna.rate.text().startswith("時域") and "/ 1.5 s" in vna.rate.text())
    vna.cont.setChecked(False)
    assert pump(lambda: not vna._reading) and vna.read_bar.value() == 0
    win.set_domain("freq")
    assert pump(lambda: vna.read_bar.isHidden() and not vna.rate.isHidden() and "讀取" in vna.rate.text())


@gui
def test_other_computer_shows_elapsed_time(win, monkeypatch):  # noqa: F811
    """儀器在別台電腦：沒有進度，只說讀了多久。"""
    vna = _live(win)
    vna.cont.setChecked(False)
    assert pump(lambda: not vna._reading)
    monkeypatch.setattr(type(vna.backend), "reading", lambda *_a: None)
    vna._reading, vna._read_since = True, time.monotonic() - 2.5
    vna._show_reading()
    assert vna.rate.text() == "讀取中 2.5 s"
    vna._reading = False


@gui
def test_monitor_shows_progress(win, lab, tmp_path):  # noqa: F811
    win.set_domain("time")
    b = measure(win.doc)
    win.root = str(tmp_path)

    def fn(s):
        s.graph.nodes[b.id].settings.update(integration_time="3 ms")
    win.doc.mutate(fn)
    lab.connect_all()
    lab.sim_time_scale = 1.0
    win.start_measurement()
    mon = win.monitor
    assert pump(lambda: mon.reading.text().startswith("SHFQC1　掃頻") and "/501 點" in mon.reading.text(), 20)
    mon.runner.stop()
    assert pump(lambda: not mon.busy, 20) and mon.reading.isHidden()
