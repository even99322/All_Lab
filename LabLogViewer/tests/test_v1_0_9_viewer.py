"""v1.0.9: Labber-style 2D cuts (X top, Y right, read-out box, contrast panel left), Labber auto range,
bottom-right update notification."""
from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture()
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _grid():
    from app.core.data_model import Grid2DData

    x = np.linspace(0.0, 9.0, 10)
    y = np.linspace(100.0, 104.0, 5)
    z = 1000.0 + x[None, :] + 10.0 * y[:, None]
    return Grid2DData(x_values=x, y_values=y, z_values=z, x_name="Frequency", x_unit="GHz",
                      y_name="Current", y_unit="mA", z_name="S21", z_unit="dB", transform="raw")


def test_labber_layout_and_readout(qapp):
    from PySide6.QtCore import Qt

    from app.gui.plot_2d_widget import Plot2DWidget

    w = Plot2DWidget()
    w.resize(1100, 750)
    w.show()
    w.plot(_grid())
    w.set_cross_section_enabled(True)
    c = w._cross
    qapp.processEvents()
    ci = w.graphics_widget.ci
    pos = {id(item): cell for item, cell in ((it, ci.items[it]) for it in ci.items)}
    assert pos[id(c.x_cut_plot)][0] == (0, 1) and pos[id(w.plot_item)][0] == (1, 1)
    assert pos[id(c.y_cut_plot)][0] == (1, 0)                              # Y cut on the LEFT of the map
    assert pos[id(c.hist_plot)][0] == (0, 0) and c.hist_plot.isVisible()   # histogram in the top-left corner
    assert c.y_cut_plot.getViewBox().xInverted()                          # mirrored: it faces the map
    assert not c.panel.isVisible() and not c.controls.isVisible()          # no Max / Min / Auto / Full on screen
    c.set_parts(x=False)                                                    # one cut: no corner, no histogram
    assert c.hist_plot not in ci.items and ci.items[c.y_cut_plot][0] == (0, 0)
    assert ci.items[w.plot_item][0] == (0, 1)
    c.set_parts(x=True)
    assert c.hist_plot in ci.items
    c.set_line_position(7.0, 103.0)
    text = c.readout.textItem.toPlainText()
    assert text.splitlines() == ["z: 2037 dB", "y: 103 mA", "x: 7 GHz"]
    assert c.readout.pos().x() == 7.0 and c.readout.pos().y() == 103.0
    assert c.v_line.pen.color().name() == "#ffffff" and c.v_line.pen.style() == Qt.PenStyle.SolidLine   # solid white
    c.full_range()
    assert c.contrast() == (2000.0, 2049.0)
    w.set_cross_section_enabled(False)
    assert not w.left_panel_host.isVisible() and not c.readout.isVisible() and c.hist_plot not in ci.items
    w.close()


def test_auto_range_drops_outliers_like_labber():
    from app.gui.plot_2d_widget import robust_color_limits

    rng = np.random.default_rng(3)
    z = rng.normal(-25.0, 10.0, 100_000)
    z[rng.choice(z.size, 300, replace=False)] = rng.choice([-6e4, 6e4], 300)   # d/dx noise spikes
    low, high = robust_color_limits(z)
    assert -60 < low < -40 and -10 < high < 10                              # not squeezed by ±6e4


def test_update_toast_bottom_right(qapp, tmp_path, monkeypatch):
    from PySide6.QtGui import QGuiApplication

    from app.core import notifications
    from app.gui import update_toast

    monkeypatch.setattr(notifications, "store_path", lambda: tmp_path / "n.json")
    opened = []
    monkeypatch.setattr(update_toast.QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString())))
    loc = type("L", (), {"language": "zh_TW", "text": staticmethod(lambda k: {
        "toast.update_title": "讀檔程式 {version} 可以更新", "toast.update_body": "目前是 {current}。",
        "toast.more": "⋯還有 {n} 項", "toast.later": "稍後", "toast.whats_new": "看更新內容",
        "toast.download": "下載", "update.now": "立即更新"}.get(k, k))})()
    bridge = update_toast._Bridge(loc)
    try:
        details = {"version": "9.9.9", "items": [{"category": "new", "zh": f"項目 {i}"} for i in range(6)],
                   "install": {"url": "http://hub/llv.exe", "platform": "linux"}}
        record = notifications.add("update", {"version": "9.9.9", "n": 6}, details=details, key="update:9.9.9")
        qapp.processEvents()
        toast = bridge.toast
        assert toast is not None and toast.isVisible() and toast.version == "9.9.9"
        area = (toast.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        assert toast.geometry().right() > area.center().x() and toast.geometry().bottom() > area.center().y()
        assert update_toast.pending_update()["id"] == record["id"]
        toast.update_button.click()                       # not an installed build → opens the download
        assert opened == ["http://hub/llv.exe"]
        assert bridge.show_for(record) is None            # once per version
    finally:
        notifications.remove_listener(bridge._listener)


def test_db_auto_range_keeps_the_dip():
    """v1.0.11: Magnitude (dB) Auto range drops only the top 1 %; the deepest dip stays in range."""
    from types import SimpleNamespace

    from app.gui.plot_2d_widget import is_db_magnitude, robust_color_limits

    rng = np.random.default_rng(5)
    z = rng.normal(-50.0, 0.3, 10_000)
    z[:50] = np.linspace(-80.0, -60.0, 50)                     # a deep resonance dip (0.5 %)
    z[50:80] = -20.0                                            # a few spikes at the top
    low, high = robust_color_limits(z, keep_low=True)
    assert low == z.min() == -80.0 and high < -40.0             # dip kept, spikes dropped
    plain_low, _ = robust_color_limits(z)
    assert plain_low > -60.0                                    # the usual rule cuts the dip
    assert is_db_magnitude(SimpleNamespace(transform="magnitude_db", operation_label=""))
    assert not is_db_magnitude(SimpleNamespace(transform="magnitude_db", operation_label="d/dx"))
    assert not is_db_magnitude(SimpleNamespace(transform="magnitude", operation_label=""))


def test_3d_color_auto_range_follows_the_db_rule(qapp):
    """v1.0.11: the 3D colour Auto range uses the same Magnitude (dB) rule as the 2D map."""
    from types import SimpleNamespace

    from app.gui.main_window import MainWindow

    window = MainWindow()
    try:
        index = window.geometry_combo.findData("Surface")
        if index >= 0:
            window.geometry_combo.setCurrentIndex(index)
        window.surface_color_source_combo.setCurrentIndex(0)
        if window.surface_color_source_combo.currentData() is None:
            window._nd_height_grid = SimpleNamespace(transform="magnitude_db", operation_label="")
            assert window._surface_color_is_db()
            window._nd_height_grid = SimpleNamespace(transform="phase_deg", operation_label="")
            assert not window._surface_color_is_db()
        assert window._surface_color_is_db(SimpleNamespace(transform="magnitude_db", operation_label=""))
        z = np.full(1000, -50.0)
        z[:3] = -75.0                                          # a 0.3 % dip
        window._nd_height_grid = SimpleNamespace(transform="magnitude_db", operation_label="", z_values=z)
        window.nd_surface_renderer = None
        assert window._surface_color_limits(z)[0] == -75.0
    finally:
        window._nd_height_grid = None
        window.close()


def test_3d_screen_export_uses_export_colours_and_drag_matches_copy(qapp, monkeypatch):
    """v1.0.11: screen-style 3D Copy / Save / Drag follow Settings > export plot ("Always white")."""
    from PySide6.QtGui import QImage

    from app.gui.main_window import MainWindow
    from app.theme import get_theme_manager

    manager = get_theme_manager()
    window = MainWindow()
    applied = []

    class Renderer:
        def apply_scientific_plot_appearance(self, colors):
            applied.append(colors.background)

        def render_plot_image(self):
            image = QImage(4, 4, QImage.Format.Format_ARGB32)
            image.fill(applied[-1] if applied else "#123456")
            return image

    window.nd_surface_renderer = Renderer()
    monkeypatch.setattr(window, "_has_3d_scene", lambda: True)
    monkeypatch.setattr(window, "three_d_export_style", lambda: "screen")
    try:
        monkeypatch.setattr(type(manager), "scientific_plot_appearance", property(lambda self: "theme"))
        monkeypatch.setattr(type(manager), "export_plot_background", property(lambda self: "white"))
        image = window._render_3d_image_for_export()
        assert applied == [manager.export_plot_colors.background, manager.plot_colors.background]   # swapped back
        assert image.pixelColor(0, 0).name() == manager.export_plot_colors.background.lower()
        applied.clear()
        monkeypatch.setattr(type(manager), "export_plot_background", property(lambda self: "theme"))
        window._render_3d_image_for_export()
        assert applied == []                                    # same colours: nothing to swap
        used = []
        monkeypatch.setattr(window, "_drag_share_is_available", lambda: True)
        monkeypatch.setattr(window, "_render_3d_image_for_export", lambda: used.append("copy path") or None)
        window._start_3d_share_drag()
        assert used == ["copy path"]
    finally:
        window.nd_surface_renderer = None
        window.close()
