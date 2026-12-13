"""v1.0.11: Solara for new installs, a one-time switch + question for existing users, glass background picture."""

from __future__ import annotations

import json
import os

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def real_defaults(monkeypatch):
    from app.settings import store

    monkeypatch.setattr(store, "NEW_INSTALL_APPEARANCE", "solar")
    monkeypatch.setattr(store, "SWITCH_OLD_USERS_TO_SOLARA", True)
    return store


def test_new_install_starts_in_solar_and_is_not_asked(real_defaults, tmp_path):
    store = real_defaults.SettingsStore(tmp_path / "settings.json")
    assert store.appearance() == "solar" and not store.style_question_pending()


def test_existing_glass_user_moves_once_and_can_go_back(real_defaults, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"general": {"appearance": "light"}}), encoding="utf-8")
    store = real_defaults.SettingsStore(path)
    assert store.appearance() == "solar" and store.style_question_pending()
    assert store.previous_appearance() == "light"
    assert json.loads(path.read_text())["general"]["appearance"] == "solar"      # saved at once
    assert store.answer_style_question(keep_solara=False) == "light"
    again = real_defaults.SettingsStore(path)                                      # never moved twice
    assert again.appearance() == "light" and not again.style_question_pending()


def test_existing_solara_user_is_left_alone(real_defaults, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"general": {"appearance": "daylight"}}), encoding="utf-8")
    store = real_defaults.SettingsStore(path)
    assert store.appearance() == "daylight" and not store.style_question_pending()


def test_style_question_keep(real_defaults, tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from app.gui.style_question import ask_style_if_pending

    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)          # closed without a choice

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"general": {"appearance": "dark"}}), encoding="utf-8")
    store = real_defaults.SettingsStore(path)
    assert ask_style_if_pending(None, store, None) == "solar"         # closing the box keeps Solara
    assert not store.style_question_pending()
    assert ask_style_if_pending(None, store, None) is None             # asked only once


def test_backdrop_settings_are_checked(tmp_path):
    from app.settings.store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json")
    assert store.backdrop() == {"file": "", "crop": None, "portrait_crop": None, "opacity": 0.15,
                                "plots": False, "animate": True, "rotation": 0}      # 1.1.2: rotation
    value = store.set_backdrop(file="/x.png", crop=[0.1, 0.1, 0.5, 0.5], portrait_crop=[0, 0, 2, 1], opacity=1.5)
    assert value["crop"] == [0.1, 0.1, 0.5, 0.5] and value["portrait_crop"] is None and value["opacity"] == 1.0
    assert store.set_backdrop(opacity=0.01)["opacity"] == 0.05


def test_cover_source_keeps_the_shape():
    from PySide6.QtCore import QRectF, QSize

    from app.gui.backdrop import cover_source

    wide = cover_source(QRectF(0, 0, 1600, 1000), QSize(800, 800))
    assert wide.width() == pytest.approx(1000) and wide.center().x() == pytest.approx(800)
    tall = cover_source(QRectF(0, 0, 1000, 1000), QSize(1000, 500))
    assert tall.height() == pytest.approx(500)


def test_crop_frame_keeps_the_screen_shape(qapp):
    from PySide6.QtGui import QImage

    from app.gui.backdrop_crop import CropCanvas

    image = QImage(2000, 1000, QImage.Format.Format_RGB32)
    canvas = CropCanvas(image, 16 / 10)
    canvas.resize(800, 500)
    x, y, w, h = canvas.fraction()
    assert (w * 2000) / (h * 1000) == pytest.approx(1.6) and h == pytest.approx(1.0)
    canvas.crop = canvas._fit(canvas.crop.adjusted(0, 0, -800, 0))
    assert canvas.crop.width() / canvas.crop.height() == pytest.approx(1.6)
    assert canvas.crop.right() <= 2000 and canvas.crop.bottom() <= 1000


def test_backdrop_layer_skips_plots_unless_allowed(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QMainWindow, QSplitter, QWidget

    from app.gui import backdrop
    from app.localization.manager import _DEFAULT_STORE  # noqa: F401 - reset by conftest
    from app.settings.store import SettingsStore
    monkeypatch.setattr(backdrop, "_glass_on", lambda: True)          # the liquid glass look
    picture = tmp_path / "sky.png"
    image = QImage(320, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("#3366CC"))
    image.save(str(picture))
    store = SettingsStore()
    store.set_backdrop(file=str(backdrop.import_picture(picture)), crop=[0, 0, 1, 1])
    window = QMainWindow()
    split = QSplitter()
    plain = QWidget()
    plot = QWidget()
    plot.setProperty("solaraDocument", True)                  # stands for a data plot
    split.addWidget(plain)
    split.addWidget(plot)
    window.setCentralWidget(split)
    window.resize(600, 300)
    window.show()
    qapp.processEvents()
    layer = backdrop.ensure_layer(window)
    assert layer is not None and layer.isVisible()
    assert backdrop.folder() in backdrop.Path(store.backdrop()["file"]).parents   # copied into the data folder
    layer._rebuild_mask()
    centre = plot.mapTo(window, plot.rect().center())
    assert not layer.mask().contains(centre) and layer.mask().contains(plain.mapTo(window, QPoint(5, 5)))
    layer.reload(store.set_backdrop(plots=True))
    assert not layer.mask().contains(centre) and layer.plots_on()  # never over the plots; they draw it below
    layer.reload(store.set_backdrop(file=""))
    assert not layer.isVisible()
    window.close()


def test_settings_opacity_up_to_100_with_warning(qapp):
    from app.localization import initialize_localization
    from app.settings.dialog import SettingsDialog

    localizer = initialize_localization(qapp)
    dialog = SettingsDialog(localizer)
    slider = dialog.backdrop_opacity
    assert (slider.minimum(), slider.maximum()) == (5, 100)
    dialog._show_backdrop_opacity(15)
    assert "recommended" in dialog.backdrop_opacity_value.text() and dialog.backdrop_warning.text() == ""
    dialog._show_backdrop_opacity(80)
    assert dialog.backdrop_opacity_value.text() == "80 %" and "30 %" in dialog.backdrop_warning.text()
    dialog.close()


def test_picture_is_the_bottom_layer_of_a_plot(qapp, tmp_path, monkeypatch):
    import numpy as np
    import pyqtgraph as pg
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QMainWindow

    from app.gui import backdrop
    from app.settings.store import SettingsStore

    backdrop.install_plot_background()
    monkeypatch.setattr(backdrop, "_glass_on", lambda: True)
    picture = tmp_path / "red.png"
    image = QImage(200, 200, QImage.Format.Format_RGB32)
    image.fill(QColor(255, 0, 0))
    image.save(str(picture))
    store = SettingsStore()
    store.set_backdrop(file=str(backdrop.import_picture(picture)), crop=[0, 0, 1, 1], opacity=0.5)
    window = QMainWindow()
    plot = pg.PlotWidget(background="w")
    item = pg.ImageItem(np.zeros((10, 10)))                  # data: a black block in the middle
    plot.addItem(item)
    plot.setXRange(-5, 15, padding=0)
    plot.setYRange(-5, 15, padding=0)
    plot.hideAxis("left")
    plot.hideAxis("bottom")
    window.setCentralWidget(plot)
    window.resize(400, 400)
    window.show()
    qapp.processEvents()
    layer = backdrop.ensure_layer(window)

    def sample():
        plot.viewport().repaint()
        frame = plot.viewport().grab().toImage()
        return QColor(frame.pixel(8, 8)), QColor(frame.pixel(frame.width() // 2, frame.height() // 2))

    empty, data = sample()
    assert (empty.red(), empty.green()) == (255, 255) and data.red() < 10       # off: white and black
    layer.reload(store.set_backdrop(plots=True))
    empty, data = sample()
    assert empty.red() > 240 and empty.green() < 150                             # empty part: the picture
    assert data.red() < 10                                                        # the data stays on top
    from pyqtgraph.exporters import ImageExporter

    exported = ImageExporter(plot.plotItem).export(toBytes=True)
    corner = QColor(exported.pixel(3, 3))
    assert (corner.red(), corner.green(), corner.blue()) == (255, 255, 255)    # exports: no picture
    window.close()
