"""1.0.36：外觀分兩種風格——經典（淺色 / 深色 / 跟隨系統）與 Solara｜日影（淺色 / 深色 / 時刻變換）。"""
import os

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("QT_QPA_PLATFORM") and os.name != "nt" and not os.environ.get("DISPLAY"),
    reason="需要 Qt 顯示環境（可設 QT_QPA_PLATFORM=offscreen）")


@pytest.fixture
def win(station, tmp_path, monkeypatch):
    pytest.importorskip("PyQt6")
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.workbench import LabControlWindow
    from labcontrol.scheme import Scheme
    from labcontrol.settings import settings

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    cfg = tmp_path / "settings.yaml"
    cfg.write_text("# 註解\napp: {theme: light}\n", encoding="utf-8")
    monkeypatch.setattr(settings(), "path", cfg)
    w = LabControlWindow(station, Scheme("t"))
    w.resize(1200, 800)
    w.show()
    app.processEvents()
    yield w, cfg
    theme.set_style("classic", save=False)
    theme.set_mode("light", save=False)
    w.doc.dirty = False
    w.close()
    app.processEvents()


def test_classic_cycle(win):
    from labcontrol.apps.qt import theme

    w, cfg = win
    theme.set_style("classic")
    theme.set_mode("dark")
    order = []
    for _ in range(3):
        theme.cycle()
        order.append((theme.current_mode(), w.act_theme.text()))
    assert order == [("system", "🖥"), ("light", "☀"), ("dark", "🌙")]
    assert "按一下換成 🖥 跟隨系統" in w.act_theme.toolTip() and "設定 → 外觀" in w.act_theme.toolTip()
    assert "style: classic" in cfg.read_text(encoding="utf-8") and "theme: dark" in cfg.read_text(encoding="utf-8")


def test_solara_cycle_colors_and_sky(win):
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara.light import DAYLIGHT, MOONLIGHT
    from labcontrol.apps.qt.solara.skywash import SkyWash

    w, cfg = win
    app = QtWidgets.QApplication.instance()
    light_plot = theme.LIGHT["plot_bg"]
    theme.set_style("classic")
    theme.set_mode("light")
    theme.set_style("solara")
    theme.set_mode("moonlight")
    app.processEvents()
    assert theme.style() == "solara" and theme.is_dark()
    assert theme.c("window") == MOONLIGHT.palette.bg
    assert theme.c("plot_bg") not in (theme.DARK["plot_bg"], theme.LIGHT["plot_bg"])           # 圖表跟著光影
    assert theme.c("plot_fg") == MOONLIGHT.palette.sub
    assert theme.c("err") == theme.DARK["err"]
    sky = w.findChild(SkyWash, "solaraSkyWash")
    assert sky is not None and sky.isVisible()
    order = []
    for _ in range(3):
        theme.cycle()
        order.append((theme.current_mode(), w.act_theme.text()))
    assert order == [("solar", "🌗"), ("daylight", "☀"), ("moonlight", "🌙")]
    theme.set_mode("daylight")
    assert not theme.is_dark() and theme.c("window") == DAYLIGHT.palette.bg and theme.c("plot_bg") != light_plot
    text = cfg.read_text(encoding="utf-8")
    assert "style: solara" in text and "solara: daylight" in text and "theme: light" in text   # 各自記得
    # 換回經典：經典自己的模式還在，天空光層收起來
    theme.set_style("classic")
    assert theme.style() == "classic" and theme.current_mode() == "light" and not sky.isVisible()
    assert theme.c("window") == theme.LIGHT["window"] and theme.c("plot_bg") == light_plot    # 經典：原本的白底


def test_solar_follows_time(win):
    from labcontrol.apps.qt import theme

    w, _cfg = win
    theme.set_style("solara", save=False)
    theme.set_mode("solar", save=False)
    eng = theme._solara_engine()
    seen = {}
    for hour in (12.5, 17.6, 22.0):
        eng.simulate(hour)
        theme.apply(mode="solar", style_name="solara")
        seen[hour] = (theme.c("window"), theme.is_dark(), theme.solara_period())
    eng.simulate(None)
    assert len({v[0] for v in seen.values()}) == 3
    assert seen[12.5][1] is False and seen[22.0][1] is True
    assert seen[12.5][2] == "正午" and seen[17.6][2] == "夕陽"
    assert "現在是" in w.act_theme.toolTip()


def test_appearance_menu(win):
    from labcontrol.apps.qt import theme

    w, _cfg = win
    menu = theme.make_menu(w)
    theme.set_style("classic", save=False)
    menu.aboutToShow.emit()
    texts = [a.text() for a in menu.actions() if a.text()]
    assert texts[:3] == ["介面風格", "經典", "Solara｜日影"] and "🖥 跟隨系統" in texts
    theme.set_style("solara", save=False)
    menu.aboutToShow.emit()
    texts = [a.text() for a in menu.actions() if a.text()]
    assert "☀ 淺色（日光）" in texts and any(t.startswith("🌗 時刻變換") for t in texts) and "🖥 跟隨系統" not in texts
    checked = [a.text() for a in menu.actions() if a.isChecked()]
    assert "Solara｜日影" in checked


def test_sky_leaves_plots_alone(win):
    import pyqtgraph as pg
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara.skywash import SkyWash

    w, _cfg = win
    theme.set_style("solara", save=False)
    w.show_measure_window()
    QtWidgets.QApplication.processEvents()
    mw = w.measure_window
    sky = mw.findChild(SkyWash, "solaraSkyWash")
    assert sky is not None
    sky._rebuild_mask()
    plots = [p for p in mw.findChildren(pg.PlotWidget) if p.isVisibleTo(mw)]
    assert plots
    p = plots[0]
    center = p.mapTo(mw, p.rect().center())
    assert not sky.mask().contains(center)                # 數據圖不蓋天空光
    assert p.backgroundBrush().color().name().upper() == theme.c("plot_bg").upper()   # 圖表底色跟著 Solara


def test_solar_recolor_waits_for_idle(win, monkeypatch):
    """時刻變換的重新上色會卡一下：至少隔 10 分鐘、等 15 秒沒操作才做（最晚 45 分鐘）。"""
    from labcontrol.apps.qt import theme

    theme.set_style("solara", save=False)
    theme.set_mode("solar", save=False)
    calls = []
    monkeypatch.setattr(theme, "apply", lambda *a, **k: calls.append(k))
    clock = {"t": 10_000.0}
    monkeypatch.setattr("time.monotonic", lambda: clock["t"])
    r = theme._recolor
    r.update(last=clock["t"], pending=None, input=clock["t"])
    theme._on_sample(None)
    assert r["pending"] == clock["t"]
    clock["t"] += 300                       # 5 分鐘：還沒到 10 分鐘
    theme._check_recolor()
    assert not calls
    clock["t"] += 400
    r["input"] = clock["t"] - 3             # 剛剛還在操作
    theme._check_recolor()
    assert not calls
    r["input"] = clock["t"] - 20            # 20 秒沒操作 → 換
    theme._check_recolor()
    assert calls == [{"mode": "solar", "style_name": "solara"}]
    calls.clear()
    r.update(last=clock["t"] - 700, pending=clock["t"] - 46 * 60, input=clock["t"])   # 一直在操作，但已經 46 分鐘
    theme._check_recolor()
    assert calls


def test_solara_controls_only_in_solara(win, monkeypatch):
    """第二階段：按鈕凸起、輸入框凹槽、G3 圓角、換色掃光——只有 Solara 有；經典照原本的 Fusion。"""
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara import style as solara_style
    from labcontrol.apps.qt.solara import transition

    w, _cfg = win
    app = QtWidgets.QApplication.instance()
    theme.set_style("classic", save=False)
    assert solara_style.current() is None and "QCheckBox::indicator" in app.styleSheet()
    theme.set_style("solara", save=False)
    theme.set_mode("daylight", save=False)
    first = solara_style.current()
    assert first is not None
    sheet = app.styleSheet()
    assert "QCheckBox::indicator" not in sheet and "background:transparent; border:1px solid transparent" in sheet
    assert "border-radius:10px" in sheet
    swept = []
    real_begin = transition.begin_sweep
    monkeypatch.setattr(transition, "begin_sweep", lambda *a, **k: swept.append(a) or real_begin(*a, **k))
    theme.set_mode("moonlight", save=False)
    assert solara_style.current() is first                 # 換模式不重裝（重裝會讓全部元件重新 polish）
    # 輸入框的凹槽真的畫出來（外層的底色不能蓋掉它）
    e = w.files.fname
    img = e.grab().toImage()
    from labcontrol.apps.qt.solara.light import MOONLIGHT

    assert img.pixelColor(img.width() // 2, img.height() // 2).name().upper() == MOONLIGHT.palette.field.upper()
    assert swept                                            # 換色走掃光轉場（系統「減少動態效果」時直接換）
    theme.set_style("classic", save=False)
    assert solara_style.current() is None and not isinstance(app.style(), solara_style.SolaraStyle)
    assert "QCheckBox::indicator" in app.styleSheet()        # 經典的 stylesheet 回來了


def test_tab_bar_and_format_bar_are_grooves(win):
    """分頁列、圖表格式列：Solara 時是一條凹槽（挖孔），選中的凸起；經典不畫。"""
    from PyQt6 import QtWidgets

    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara.light import DAYLIGHT

    w, _cfg = win
    w.show_measure_window()
    seg = w.monitor.findChild(QtWidgets.QWidget, "formatSegments")
    assert seg is not None and seg.property("solaraSegmented")
    bar = w.files.tabBar()

    def gap_colors():
        QtWidgets.QApplication.processEvents()
        img = seg.grab().toImage()
        b0, b1 = seg.layout().itemAt(0).widget(), seg.layout().itemAt(1).widget()
        x = (b0.geometry().right() + b1.geometry().left()) // 2
        tab = bar.grab().toImage()
        last = bar.tabRect(bar.count() - 1)
        return img.pixelColor(x, img.height() // 2), tab.pixelColor(last.center().x(), last.center().y())

    def far(c, hex_):
        from PyQt6.QtGui import QColor

        o = QColor(hex_)
        return max(abs(c.red() - o.red()), abs(c.green() - o.green()), abs(c.blue() - o.blue())) > 2

    theme.set_style("solara", save=False)
    theme.set_mode("daylight", save=False)
    gap, tab = gap_colors()
    pal = DAYLIGHT.palette
    assert far(gap, pal.bg) and far(gap, pal.surface)       # 按鈕之間也是凹槽，不是一般底色
    assert far(tab, pal.surface) and far(tab, pal.bg)       # 沒選的分頁在凹槽裡


def test_surfaces_use_applied_colors_while_light_glides(win):
    """換模式時光源要滑行約 1 秒；這段時間凹槽、凸起要用已套用的顏色（跟 stylesheet 一致），不能用滑行中的顏色。"""
    from labcontrol.apps.qt import theme
    from labcontrol.apps.qt.solara.light import MOONLIGHT

    theme.set_style("solara", save=False)
    theme.set_mode("daylight", save=False)
    eng = theme._solara_engine()
    theme.set_mode("moonlight", save=False)
    assert eng.animating                                   # 光源還在滑行
    assert eng.palette == MOONLIGHT.palette and theme.c("window") == MOONLIGHT.palette.bg
