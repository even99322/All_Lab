"""2026-12-09: Figure Builder defaults (copper metal, glossy black YIG, spin direction off) and no Chinese
left in English labels (light switch tooltip, Model Builder roles)."""

from __future__ import annotations

import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

CJK = re.compile(r"[㐀-鿿]")


def test_new_yig_has_spin_direction_off_and_glossy_black():
    from app.figure_builder.scene import COLORS, Yig

    yig = Yig(1, 0.0, 0.0)
    assert yig.show_spins is False
    assert yig.color == COLORS["yig"] == "#121418"
    assert COLORS["copper"] == "#C47A4C"


def test_older_figure_files_keep_their_spin_arrows():
    from app.figure_builder.scene import Scene, Yig

    scene = Scene(mode="MS", layers=[])
    scene.yigs.append(Yig(1, 0.0, 0.0))
    data = scene.to_dict()
    for row in data["yigs"]:
        row.pop("show_spins")                          # a file saved before 1.1.0
    assert Scene.from_dict(data).yigs[0].show_spins is True
    data = scene.to_dict()                             # saved now: stays off
    assert Scene.from_dict(data).yigs[0].show_spins is False


def test_spins_are_drawn_only_when_shown():
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QGuiApplication, QPainter

    from app.figure_builder import render

    QGuiApplication.instance() or QGuiApplication([])
    calls = []
    original = render.spin_glyph
    render.spin_glyph = lambda center, size: calls.append(center) or original(center, size)
    try:
        from app.figure_builder.scene import Scene, Yig
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage

        scene = Scene(mode="MS", layers=[])
        yig = Yig(1, 0.0, 0.0)
        scene.yigs.append(yig)
        image = QImage(200, 200, QImage.Format.Format_ARGB32)
        for shown in (False, True):
            yig.show_spins = shown
            calls.clear()
            painter = QPainter(image)
            try:
                render.draw_scene(painter, scene, QRectF(0, 0, 200, 200))
            except Exception:  # noqa: BLE001 - an empty board may not frame; the YIG call is what matters
                pass
            painter.end()
            assert bool(calls) is shown
    finally:
        render.spin_glyph = original


def test_light_switch_names_follow_the_interface_language(monkeypatch):
    from app.solara import particle_switch

    monkeypatch.setattr(particle_switch, "_chinese", lambda: False)
    assert [particle_switch.label(m) for m in ("moonlight", "solar", "daylight")] == \
        ["Moonlight", "Solar Cycle", "Daylight"]
    monkeypatch.setattr(particle_switch, "_chinese", lambda: True)
    assert [particle_switch.label(m) for m in ("moonlight", "solar", "daylight")] == ["月光", "日月循環", "晨光"]


def test_model_builder_roles_are_english_in_the_english_interface(monkeypatch):
    from app.analysis.yig_fitting.core import codegen

    import app.localization as localization

    class English:
        language = "en"

    monkeypatch.setattr(localization, "get_localization_manager", lambda: English())
    labels = codegen.role_labels()
    assert set(labels) == {"pos", "width", "other"}
    assert not any(CJK.search(text) for text in labels.values())


def test_fit_exp_is_half_a_measurement_on_a_curve():
    from app.pet import progress

    assert round(progress.fit_exp(1), 2) == round(5 + 15 * __import__("math").log1p(0.1) / __import__("math").log1p(20), 2)
    assert progress.fit_exp(1) < progress.fit_exp(41) < progress.fit_exp(200) == 20.0
    assert progress.fit_exp(10_000) == 20.0                                     # capped
    assert progress.fit_exp(200) <= progress.measurement_exp(10_000) / 2         # never above a measurement
    assert 5.0 <= progress.fit_exp(1) < 6.0                                     # one trace: about 5


def test_the_same_fit_pays_once_a_day():
    from app.pet import progress

    state = {"current": "shiba", "levels": {"shiba": 1}, "exp": {}, "streak": 0}
    assert progress.award_fit(state, "continuous:S11#0-40|/data/a.hdf5", 41) > 0
    assert progress.award_fit(state, "continuous:S11#0-40|/data/a.hdf5", 41) == -1
    assert progress.award_fit(state, "single:S11#20|/data/a.hdf5", 1) >= 0


def test_fit_done_without_a_pet_window_writes_the_record(tmp_path, monkeypatch):
    from app.pet import hooks, manager, progress, store

    monkeypatch.setattr(manager, "_MANAGER", None)                 # the analysis process: no pet manager
    saved = {}
    state = {"current": "shiba", "levels": {"shiba": 1}, "exp": {}, "streak": 0}
    monkeypatch.setattr(store, "load", lambda: state)
    monkeypatch.setattr(store, "save", lambda s: saved.setdefault("state", s))
    hooks.fit_done("single", tmp_path / "a.hdf5", 1, "S11#3")
    assert saved and saved["state"]["exp"]["shiba"] > 0
    assert len(state["seen"]) == 1                                               # remembered: once a day
