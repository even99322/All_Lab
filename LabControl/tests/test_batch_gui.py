"""整批分析視窗：開檔 → 選通道與方法 → 分析 → 看圖、P^n、來回掃描比較、匯出。"""
import numpy as np
import pytest

from labcontrol.analysis.ep.synth import response
from labcontrol.data.dataset import AxisSpec, ChannelSpec
from labcontrol.data.writers.netcdf import NetCDFWriter

from tests.test_batch_analysis import F0, WAVE, make, noise, tail, wave
from tests.test_domain_layout import gui, lab, pump, win  # noqa: F401


def _save(ds, path):
    return str(NetCDFWriter().export(ds, path))


@gui
def test_split_against_pump_power(win, tmp_path):  # noqa: F811
    from labcontrol.apps.qt.workbench.batch_window import BatchWindow

    dbm = [0.0, 5.0, 10.0, 15.0, 20.0]
    ax = AxisSpec("泵浦功率", "SHFQC1.sg1.power", "dBm", np.array(dbm), "dBm")
    path = _save(wave([((p,), tail(120e-9, 1e6, split=4e6 * 10 ** (p / 40))) for p in dbm], [ax], WAVE), tmp_path / "p.nc")
    w = BatchWindow(win, path)
    w.show()
    assert w.channel.currentText() == "WAVE" and [w.method.itemData(i) for i in range(w.method.count())] == ["decay", "pulse"]
    assert w.model.isVisible() and not w.band.isVisible() and w.ref_file.isVisible() and not w.b_law.isEnabled()
    w.run()
    assert w.b_run.text() == "停止" and pump(lambda: not w.busy) and "5 / 5 點" in w.text.text()
    assert w.view.currentText() == "分裂" and len(w.plot.getPlotItem().listDataItems()) == 2 and "兩個模態" in w.note.text()
    w.fit_law()
    assert "跟 0.25 一致" in w.text.text() and w.law.n == pytest.approx(0.25, abs=0.01)
    w._clicked(None, [type("P", (), {"data": lambda self: 3})()])
    assert "泵浦功率 = 15 dBm" in w.note.text() and len(w.row_plot.getPlotItem().listDataItems()) == 2
    w.view.setCurrentIndex(1)                                # τ：兩個模態各一條；換圖就不留舊的 P^n
    assert w.law is None and len(w.plot.getPlotItem().listDataItems()) == 4
    w.export(str(tmp_path / "o.csv"))
    assert "分裂 (MHz)" in (tmp_path / "o.csv").read_text(encoding="utf-8-sig")
    w.method.setCurrentIndex(1)                              # 換方法 → 舊結果收掉
    assert w.table is None and not w.b_csv.isEnabled() and not w.model.isVisible()
    w.close()


@gui
def test_zeros_over_two_axes(win, tmp_path):  # noqa: F811
    f = F0 + np.arange(-3e6, 3e6 + 1, 5e4)
    ch = ChannelSpec("S21", vector=True, complex=True, x_unit="Hz", x_values=f, source="VNA1")
    amps, dbm = np.array([0.1, 0.11, 0.12]), np.array([-20.0, -10.0])
    axes = [AxisSpec("電流", "magnet_A.level", "A", amps, "mA", 1e3), AxisSpec("功率", "VNA1.power", "dBm", dbm, "dBm")]

    def data(shift):
        return make(ch, axes, [((i, p), response(f, (F0 + 2e5j + (p > -15) * shift,), (F0 + 9e5j,)) + noise(f.size, 1e-3))
                               for i in amps for p in dbm])
    a, b = _save(data(2e5), tmp_path / "up.nc"), _save(data(0.0), tmp_path / "down.nc")
    win.open_batch(a)
    from labcontrol.apps.qt.workbench.batch_window import BatchWindow

    w = win.findChildren(BatchWindow)[-1]
    assert w.method.currentData() == "zeros" and w.band.isVisible() and w.axis.currentText() == "電流"
    w.band.setText("5.018 GHz")
    w.run()
    assert "起點 終點 單位" in w.text.text() and not w.busy
    w.band.setText("5.0175 5.0225 GHz")
    w.follow.setText("2 MHz")
    assert w.options() == {"model": "auto", "band": (pytest.approx(5.0175e9), pytest.approx(5.0225e9)), "leak": None,
                           "follow": pytest.approx(2e6)}
    w.run()
    assert pump(lambda: not w.busy) and w.group.count() == 2 and w.group.itemText(1) == "功率 = -10 dBm"
    w.view.setCurrentIndex(1)
    w.axis.setCurrentIndex(1)
    assert w.group.count() == 3 and "電流 = 100 mA" in w.note.text()
    w.check_changes()
    assert "3 / 3 點變了" in w.text.text()
    w.compare(b)
    assert "3 / 6 點變了" in w.text.text() and "down.nc" in w.text.text()
    w.axis.setCurrentIndex(0)
    w.fit_law()
    assert "不是功率" in w.text.text()
    (tmp_path / "x.nc").write_text("不是資料檔")
    w.load(str(tmp_path / "x.nc"))
    assert "讀不了" in w.text.text() and w.ds is not None
    w.close()
