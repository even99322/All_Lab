"""Solara UI, spec v0.6: light, colour table, G3 corners, engine, recolour timing, switch, SkyWash, style."""

from __future__ import annotations

import math
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from app.solara.style import SolaraStyle

    if not isinstance(app.style(), SolaraStyle):
        app.setStyle(SolaraStyle())
    return app


def _pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.004)


# -- section 3: light -------------------------------------------------------------------------
def test_sun_and_moon_follow_the_spec_formulas():
    from app.solara.light import state_at

    noon = state_at(12.0)
    assert noon.azimuth == pytest.approx(0.0) and noon.elevation == pytest.approx(66.0)
    assert noon.power == pytest.approx(1.0) and noon.moon is False
    morning = state_at(9.0)
    p = 0.25
    assert morning.azimuth == pytest.approx(-90 + 180 * p)
    assert morning.elevation == pytest.approx(66 * math.sin(math.pi * p))
    night = state_at(22.5)
    p = min(max(((22.5 - 18) % 24 - 0.6) / 10.8, 0), 1)
    assert night.moon and night.power == pytest.approx(0.38)
    assert night.elevation == pytest.approx(max(4.0, 48 * math.sin(math.pi * p)))
    dusk = state_at(18.3)                                    # moon below 4 deg: floored, shadows faded out
    assert dusk.elevation == pytest.approx(4.0) and dusk.fade == pytest.approx(0.0)
    assert dusk.rim == pytest.approx(0.30)


def test_shadow_direction_and_length():
    from app.solara.light import MAX_SHADOW_FACTOR, STRENGTH, state_at

    morning = state_at(8.0)
    dx, dy = morning.direction()
    a = math.radians(morning.azimuth)
    x, y = -math.sin(a), 0.85 * math.cos(a) + 0.35
    assert (dx, dy) == pytest.approx((x / math.hypot(x, y), y / math.hypot(x, y)))
    assert dx > 0 and dy > 0                                 # light upper left -> shadow lower right
    low = state_at(6.1)
    assert low.shadow_length(4) == pytest.approx(MAX_SHADOW_FACTOR * 4 * STRENGTH)   # capped at 3.2 h
    noon = state_at(12.0)
    assert noon.shadow_length(4) == pytest.approx(4 / math.tan(math.radians(66)) * STRENGTH)
    assert noon.shadow_length(4, "studio") == pytest.approx(noon.shadow_length(4) * 1.55)
    assert noon.shadow_alpha(0.3, "minimal") == pytest.approx(0.3 * noon.power * 0.60 * STRENGTH * noon.fade)


def test_colour_table_keyframes_and_dark_light_crossing():
    from app.solara.light import PALETTES, contrast, mix_palettes, palette_at

    assert palette_at(0.0) == PALETTES["NIGHT"]
    assert palette_at(12.5) == PALETTES["NOON"]
    assert palette_at(17.4) == PALETTES["SUNSET"]
    assert palette_at(9.0) == PALETTES["MORNING"]
    mid = mix_palettes(PALETTES["DUSK"], PALETTES["DAWN"], 0.5)        # crosses dark -> light
    best = max((PALETTES["DUSK"], PALETTES["DAWN"]), key=lambda p: contrast(p.ink, mid.bg))
    assert (mid.ink, mid.sub, mid.faint) == (best.ink, best.sub, best.faint)
    early = mix_palettes(PALETTES["DUSK"], PALETTES["DAWN"], 0.49)
    late = mix_palettes(PALETTES["DUSK"], PALETTES["DAWN"], 0.51)
    assert early.bg != late.bg                                # f' jumps across the muddy middle


def test_fixed_modes_light_and_periods():
    from app.solara.light import DAYLIGHT, MOONLIGHT, period, sample_hour, state_at

    assert DAYLIGHT == state_at(9.0) and MOONLIGHT == state_at(22.5)
    assert [period(h) for h in (0, 4.6, 6.6, 11, 14, 17, 19, 20, 23.6)] == [
        "night", "dawn", "morning", "noon", "afternoon", "sunset", "dusk", "moonlight", "night"]
    assert sample_hour(6.0 + 7.5 / 60) == pytest.approx(6.0 + 7 / 60)       # 1 min around sunrise
    assert sample_hour(11.0 + 7.5 / 60) == pytest.approx(11.0 + 5 / 60)     # 5 min otherwise


# -- section 5: G3 -------------------------------------------------------------------------------
def test_g3_bezier_meets_the_edges_with_zero_curvature_and_its_change():
    from app.solara.geometry import CONTROL, bezier, button_radius, control_radius, derivative

    assert CONTROL[0] == (0.0, 0.0) and CONTROL[-1] == (1.0, 1.0)
    assert bezier(0.0) == pytest.approx((0, 0)) and bezier(1.0) == pytest.approx((1, 1))
    for order in (1, 2, 3):
        assert derivative(0.0, order)[1] == pytest.approx(0.0, abs=1e-12)     # stays on the edge y = 0
        assert derivative(1.0, order)[0] == pytest.approx(0.0, abs=1e-12)     # leaves along x = 1
    assert derivative(0.0, 1)[0] > 0 and derivative(1.0, 1)[1] > 0
    assert button_radius(200, 40) == 13.0 and button_radius(20, 20) == pytest.approx(8.4)
    assert control_radius(200, 40) == 10.0


# -- engine ------------------------------------------------------------------------------------------
def test_engine_modes_glide_stop_and_resync(qapp, monkeypatch):
    from app.solara.engine import LightEngine
    from app.solara.light import DAYLIGHT, MOONLIGHT

    light = LightEngine(mode="moonlight")
    assert light.state == MOONLIGHT
    light.simulate(3.0)
    assert light.state == MOONLIGHT                           # locked modes ignore time
    light.set_mode("daylight")
    assert light.animating
    _pump(qapp, 0.3)
    mid = light.state
    light.set_mode("moonlight")                               # the last choice wins, from where it is
    _pump(qapp, 0.03)
    assert abs((light.state.azimuth - mid.azimuth + 180) % 360 - 180) < 30
    _pump(qapp, 1.3)
    assert not light.animating and light.state == MOONLIGHT
    light.set_mode("daylight", animate=False)
    assert light.state == DAYLIGHT
    light.set_mode("off")
    assert not light.active
    calls = []
    monkeypatch.setattr(light, "resync", lambda: calls.append(1))
    light._last_wall -= 3600
    light._check()
    assert calls


# -- section 8: recolouring ---------------------------------------------------------------------------
def test_visible_change_rule():
    from app.solara.light import PALETTES, palette_at
    from app.theme import _visible_change

    assert not _visible_change(palette_at(12.5), palette_at(12.6))
    assert _visible_change(PALETTES["NOON"], PALETTES["AFTERNOON"])
    assert _visible_change(PALETTES["SUNSET"], PALETTES["DUSK"])               # crosses dark / light


def test_recolour_waits_for_ten_minutes_and_idle(qapp, tmp_path, monkeypatch):
    from app.settings.store import SettingsStore
    from app.solara.light import state_at
    from app.theme import ThemeManager

    store = SettingsStore(tmp_path / "s.json")
    manager = ThemeManager(qapp, store)
    try:
        manager.set_mode("solar")
        _pump(qapp, 1.6)
        manager._applied_palette = state_at(12.5).palette
        calls = []
        monkeypatch.setattr(manager, "recolor", lambda palette=None: calls.append(palette))
        manager._light._simulated_hour = None
        manager._on_sample(state_at(17.6))                   # a visible change becomes pending
        assert manager._pending_since is not None and not calls
        manager._last_recolor = time.monotonic() - 300       # only 5 minutes since the last one
        manager._last_input = time.monotonic() - 60
        manager._check_pending()
        assert not calls
        manager._last_recolor = time.monotonic() - 700
        manager._last_input = time.monotonic() - 3           # still typing
        manager._check_pending()
        assert not calls
        manager._last_input = time.monotonic() - 16          # 15 s without input
        manager._check_pending()
        assert len(calls) == 1
        calls.clear()
        manager._pending_since = time.monotonic() - 46 * 60   # waited 45 min: apply anyway
        manager._last_input = time.monotonic()
        manager._recolor_check.start()
        manager._check_pending()
        assert len(calls) == 1
    finally:
        manager.detach()


def test_switch_holds_colours_while_particles_fly(qapp, tmp_path):
    from app.settings.store import SettingsStore
    from app.theme import ThemeManager

    store = SettingsStore(tmp_path / "s.json")
    store.set_appearance("moonlight")
    manager = ThemeManager(qapp, store)
    try:
        before = manager.solara_palette
        manager.set_mode("solar", from_switch=True)
        _pump(qapp, 0.5)
        assert manager.solara_palette == before               # still the old colours mid-flight
        # changed mind: the hold restarts. (Not "solar" as the target: at night it IS the moonlight colours,
        # so the test failed every evening.)
        manager.set_mode("daylight", from_switch=True)
        _pump(qapp, 0.6)
        assert manager.solara_palette == before
        _pump(qapp, 1.0)
        assert manager.solara_palette != before and manager.mode == "daylight"
        manager.set_mode("system")                           # Solara off: liquid glass
        _pump(qapp, 0.3)
        assert manager.mode == "system" and store.appearance() == "system" and not manager.solara_on
        manager.set_mode("moonlight")
    finally:
        manager.detach()


# -- section 7: particle switch -----------------------------------------------------------------------
def test_switch_rest_shows_only_the_selected_cell(qapp):
    from app.solara.particle_switch import MODES, ParticleLightSwitch

    switch = ParticleLightSwitch(mode="solar")
    switch.show()
    assert (switch.width(), switch.height()) == (186, 46)
    cell = switch._cell(MODES.index("solar"))
    xs = [p[0] for p in switch._particles_now()]
    assert all(cell.left() <= x <= cell.right() for x in xs)
    switch.close()


def test_switch_pairs_by_angle_nearest_leave_first_and_retargets(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from app.solara.particle_switch import ParticleLightSwitch, emblem

    pts = emblem("daylight", 420)
    angles = [math.atan2(y, x) for x, y, _ in pts]
    assert angles == sorted(angles)
    switch = ParticleLightSwitch(mode="moonlight")
    switch.show()
    switch.set_mode("daylight")
    starts = switch._start
    targets = switch._targets("daylight")
    dist = [math.hypot(t[0] - s[0], t[1] - s[1]) for s, t in zip(starts, targets)]
    order = sorted(range(len(dist)), key=dist.__getitem__)
    assert switch._delays[order[0]] == pytest.approx(0.0) and switch._delays[order[-1]] == pytest.approx(0.26)
    _pump(qapp, 0.4)
    before = switch._particles_now()
    switch.set_mode("moonlight")
    after = switch._particles_now()
    assert max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(before, after)) < 3.0
    _pump(qapp, 1.3)
    assert not switch.animating and switch.mode == "moonlight"
    chosen = []
    switch.mode_selected.connect(chosen.append)
    QTest.keyClick(switch, Qt.Key.Key_3)
    QTest.keyClick(switch, Qt.Key.Key_Home)
    QTest.keyClick(switch, Qt.Key.Key_2)
    assert chosen == ["daylight", "moonlight", "solar"]
    switch.close()


# -- section 6: SkyWash and document areas ----------------------------------------------------------
def test_skywash_keeps_document_pixels_and_lets_clicks_through(qapp, tmp_path):
    import numpy as np

    from app.settings.store import SettingsStore
    from app.solara.engine import engine
    from app.solara.lab import SolaraTestWindow
    from app.solara.skywash import SkyWash, star_positions
    from app.theme import ThemeManager

    assert len(star_positions()) == 14 and all(0 <= y <= 0.22 for _, y in star_positions())
    store = SettingsStore(tmp_path / "s.json")
    manager = ThemeManager(qapp, store)
    window = SolaraTestWindow()
    try:
        window.resize(1200, 760)
        window.show()
        manager.set_mode("solar")
        _pump(qapp, 1.0)
        sky = window.findChild(SkyWash, "solaraSkyWash")
        assert sky is not None
        from PySide6.QtCore import Qt

        assert sky.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)      # clicks pass through
        page = window.canvas.page
        rect = page.geometry().translated(window.canvas.mapTo(window, window.canvas.rect().topLeft()))

        def crop(hour):
            from app.solara.transition import SweepLayer

            engine().simulate(hour)
            _pump(qapp, 1.6)
            end = time.monotonic() + 5
            while any(layer.isVisible() for layer in window.findChildren(SweepLayer)) and time.monotonic() < end:
                _pump(qapp, 0.1)
            _pump(qapp, 0.1)
            image = window.grab(rect).toImage().convertToFormat(window.grab().toImage().Format.Format_RGB888)
            rows = np.frombuffer(bytes(image.constBits()), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
            return rows[:, :image.width() * 3].copy()          # pixels only, not the row padding

        day, night = crop(12.5), crop(22.5)
        assert np.array_equal(day, night)                      # the document keeps its own colours
        engine().simulate(None)
    finally:
        window.close()
        manager.detach()


# -- section 5: controls -----------------------------------------------------------------------------------
def test_every_control_paints_in_every_mode(qapp):
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QGroupBox, QLineEdit, QMenu, QProgressBar, QPushButton,
                                   QRadioButton, QScrollBar, QSlider, QSpinBox, QTabBar, QToolButton)

    from app.solara.engine import engine

    menu = QMenu()
    menu.addAction("One")
    tabs = QTabBar()
    tabs.addTab("A")
    tabs.addTab("B")
    primary = QPushButton("P")
    primary.setDefault(True)
    widgets = [QPushButton("A"), primary, QToolButton(), QLineEdit("x"), QComboBox(), QSpinBox(), QCheckBox("c"),
               QRadioButton("r"), QSlider(), QScrollBar(), QProgressBar(), tabs, QGroupBox("g"), menu]
    for mode in ("moonlight", "solar", "daylight", "off", "solar"):
        engine().set_mode(mode, animate=False)
        for widget in widgets:
            widget.resize(160, 40)
            assert not widget.grab().isNull()


def test_settings_modes_keep_released_glass_values(tmp_path):
    import json

    from app.settings.store import APPEARANCE_MODES, SettingsStore

    assert APPEARANCE_MODES == {"light", "dark", "system", "moonlight", "solar", "daylight"}
    path = tmp_path / "settings.json"
    for value in ("light", "dark", "system", "solar"):           # released values stay as they are
        path.write_text(json.dumps({"general": {"appearance": value}}), encoding="utf-8")
        assert SettingsStore(path).appearance() == value
    assert SettingsStore(tmp_path / "new.json").appearance() == "system"   # new installs: glass


def test_translated_drop_down_still_gets_the_solara_well(qapp, monkeypatch):
    """v1.0.11: in Chinese a drop-down whose item is translated (頻率, 曲面) is painted by the localizer,
    which swallows the Paint event; it must still draw the Solara well first, like every other drop-down."""
    from PySide6.QtWidgets import QComboBox

    from app.localization import manager as localization
    from app.solara import style as solara_style
    from app.solara.engine import engine

    painted = []
    monkeypatch.setattr(solara_style.SolaraUnderlay, "_paint", lambda self, widget, painter: painted.append(widget))
    monkeypatch.setattr(type(engine()), "active", property(lambda self: True))
    style = solara_style.SolaraStyle()
    monkeypatch.setattr(qapp, "style", lambda: style)
    combo = QComboBox()
    combo.addItems(["Frequency", "Other"])
    combo.resize(160, 24)

    class Manager:
        @staticmethod
        def _translated(text):
            return "頻率" if text == "Frequency" else text

    combo.show()
    assert localization._paint_translated_combo(combo, Manager()) is True
    assert painted == [combo]
    combo.close()
