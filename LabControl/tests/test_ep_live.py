"""VNA 即時圖的 EP 工具：漏訊校正、零點擬合、四個 S 參數（用已知答案的模擬樣品）。"""
import csv

import numpy as np
import pytest

from labcontrol.analysis.ep.synth import response

from tests.test_domain_layout import gui, lab, pump, win  # noqa: F401

F0 = 5.0248e9
ZEROS = (F0 - 0.6e6 + 1e5j, F0 + 0.6e6 + 1e5j)
POLES = (F0 - 0.9e6 + 1.5e6j, F0 + 0.9e6 + 1.6e6j)


class Bench:
    """接在 VNA 上的東西：循環器（漏訊 −20 dB）＋目前接著什麼。"""

    def __init__(self, vna, monkeypatch):
        self.vna, self.end, self.zeros = vna, "yig", ZEROS
        self.rng = np.random.default_rng(1)
        monkeypatch.setattr(vna, "acquire", self.acquire)

    def acquire(self, name=None):
        f = self.vna.x_axis().values
        line = 0.1 * np.exp(-2j * np.pi * (f - F0) * 40e-9)
        noise = 1e-5 * (self.rng.normal(size=f.size) + 1j * self.rng.normal(size=f.size))
        if name in ("S11", "S22"):
            return 0.5 * response(f, (F0 + 2e5j,), (F0 + 9e5j,)) + noise
        if name == "S12":
            return 0.3 * response(f, (F0 + 5e6j,), (F0 + 9e5j,)) + noise
        g = {"yig": response(f, self.zeros, POLES), "load": 0 * f, "short": 0 * f - 1, "open": 0 * f + 1}[self.end]
        return line * (g + 0.1 * np.exp(1j * (0.7 + (f - F0) / 9e6))) + noise


@pytest.fixture
def bench(win, monkeypatch):  # noqa: F811
    b = Bench(win.station.instruments["VNA1"], monkeypatch)
    win.station.connect_all()
    vna = win.live.vna
    vna.reload()
    assert pump(lambda: vna.name == "VNA1" and vna.last is not None and vna.cont.isChecked())
    yield b
    if vna.four.window is not None:
        vna.four.window.close()


@gui
def test_leak_correction_moves_the_zeros_back(win, bench):  # noqa: F811
    vna = win.live.vna
    z, leak = vna.zero, vna.leak
    assert z.button.isVisible() and leak.button.isVisible() and vna.four.button.isVisible() and not z.row.isVisible()
    z.button.click()
    assert pump(lambda: z.result is not None) and z.row.isVisible() and "沒有扣循環器漏訊" in z.label.text()
    assert abs(z.result.gap - 1.2e6) > 1e5 or abs(z.result.center.imag - 1e5) > 5e4      # 沒扣：零點不在原來的地方

    leak.button.click()
    d = leak.dialog
    assert d.isVisible() and not d.apply.isEnabled() and "50 Ω" in d.text.text()
    for kind in ("load", "short", "open"):
        bench.end = kind
        d.b_measure[kind].click()
        assert d.b_measure[kind].text() == "量測中…" and not d.b_measure["bare"].isEnabled()
        assert pump(lambda: not d.measuring) and d.state[kind].text().startswith("✓") and not d.error
    bench.end = "yig"
    assert leak.on and d.apply.isChecked() and "漏訊、線路損耗、來源匹配都校正" in d.text.text() and "20.0 dB" in d.text.text()
    assert leak.button.text() == "漏訊校正：開" and leak.path.exists() and vna.cont.isChecked()          # 量完自己恢復循環

    n = z.count
    assert pump(lambda: z.count > n + 2) and "沒有扣" not in z.label.text()
    assert z.result.gap == pytest.approx(1.2e6, abs=2e4) and z.result.center.imag == pytest.approx(1e5, abs=1e4)
    f, s = np.asarray(vna.last[1]), vna.shown["S21"]                                   # 圖上是樣品的反射，last 還是原始的
    assert np.abs(s - response(f, ZEROS, POLES)).max() < 0.01 and abs(vna.last[2]["S21"]).max() < 0.2
    assert vna.minimum_frequency() == pytest.approx(F0 - 0.6e6, abs=1e5) or vna.minimum_frequency() == pytest.approx(F0 + 0.6e6, abs=1e5)
    lines = [i for _vb, i in z._items if type(i).__name__ == "InfiniteLine"]
    assert [i.value() for i in lines] == pytest.approx([F0 - 0.6e6, F0 + 0.6e6], abs=2e4)
    assert np.size(z._curves["S21:db"].getData()[0]) == f.size

    d.apply.click()                                                                     # 關掉 → 圖回到原始
    assert not leak.on and np.allclose(vna.shown["S21"], vna.last[2]["S21"])
    d.restart()
    assert leak.cal is None and not d.apply.isEnabled()
    d.load(str(sorted(leak_folder().glob("*.npz"))[-1]))
    assert leak.on and set(leak.cal.standards) == {"load", "short", "open"}
    vna.leak.select("另一台")                                                              # 每台儀器各用自己的
    assert leak.cal is None
    vna.leak.select("VNA1")
    assert leak.on and leak.cal is not None
    z.button.click()
    assert not z.row.isVisible() and not z._items
    d.close()


def leak_folder():
    from labcontrol.paths import lab_path

    return lab_path("ep", "leak")


@gui
def test_leak_out_of_range(win, bench):  # noqa: F811
    vna = win.live.vna
    bench.end = "load"
    out = []
    vna.leak.record("load", 2, out.append)
    assert pump(lambda: bool(out)) and out == [""] and vna.leak.on
    lo, hi = vna.leak.cal.range()
    bench.vna.parameters["stop_freq"].set(hi + 20e6)
    assert pump(lambda: bool(vna.leak.trouble)) and "重新量" in vna.leak.trouble and vna.leak.button.text() == "漏訊校正：超出範圍"
    assert np.allclose(vna.shown["S21"], vna.last[2]["S21"])                            # 不外推：畫原始的
    bench.vna.parameters["stop_freq"].set(hi - 1e6)                                     # 縮小範圍：插值照用
    assert pump(lambda: not vna.leak.trouble)


@gui
def test_zero_window_follows_and_exports(win, bench, tmp_path):  # noqa: F811
    vna = win.live.vna
    z = vna.zero
    vna.current_provider = lambda: [("A", 0.1 + 0.001 * z.count), ("B", None)]
    z.button.click()
    z.half.setText("亂寫")
    z.refresh()
    assert "數字" in z.label.text() or z._busy
    z.half.setText("3")
    assert pump(lambda: z.count >= 3 and z.result.f[-1] - z.result.f[0] <= 6.1e6)
    z.open_plot()
    w = z.window
    assert [w.axis.itemText(i) for i in range(w.axis.count())] == ["第幾筆", "A 的電流"]
    w.axis.setCurrentIndex(1)
    x, _y = w.im.getData()
    assert x[0] == pytest.approx(100) and x[1] == pytest.approx(101)
    w.save(str(tmp_path / "z.csv"))
    rows = list(csv.reader(open(tmp_path / "z.csv", encoding="utf-8-sig")))
    assert rows[0][:4] == ["第幾筆", "時間", "A (mA)", "相距 (MHz)"] and len(rows) > 3 and rows[1][-1] == "否"
    z.clear_history()
    w.close()


@gui
def test_four_s_reads_all(win, bench):  # noqa: F811
    vna = win.live.vna
    four = vna.four
    assert list(vna.last[2]) == ["S21"]
    four.button.click()
    w = four.window
    assert w.isVisible() and w.pair.currentData() == (1, 2)
    assert pump(lambda: w.result is not None) and set(vna.last[2]) == {"S11", "S21", "S12", "S22"}
    assert vna.selected_views() == ["S21:db"] and "最多吸收" in w.text.text() and "det S" in w.text.text()
    w.close()
    assert pump(lambda: four.window is None) and four.extra == []
    assert pump(lambda: list(vna.last[2]) == ["S21"])


@gui
def test_live_plot_follows_the_measurement(win, bench):  # noqa: F811
    vna = win.live.vna
    vna.zero.button.click()
    assert pump(lambda: vna.zero.count > 0)
    vna.set_busy(True)
    f = np.asarray(vna.last[1])
    n, moved = vna.zero.count, (F0 + 5e4j, F0 + 2e6 + 5e4j)
    s = 0.1 * response(f, moved, POLES)

    class Chan:
        name, vector, x_unit, x_values, source = "S21", True, "Hz", f, "VNA1"
    win.monitor.drawn.emit({"S21": s}, [Chan])
    # 量測開始前最後一條即時曲線可能還在擬合，它的結果先到；要等到的是量測這一條
    assert pump(lambda: vna.zero.count > n and vna.zero.result.gap == pytest.approx(2e6, rel=0.02))
    assert "量測中" in vna.rate.text()
    Chan.source = "VNA2"
    win.monitor.drawn.emit({"S21": 0 * s}, [Chan])                       # 別台的不畫
    assert np.allclose(vna.last[2]["S21"], s)
    vna.set_busy(False)
