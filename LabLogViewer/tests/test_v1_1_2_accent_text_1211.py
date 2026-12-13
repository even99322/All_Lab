"""1.1.2 (2026-12-11): the label of a primary (accent) button reads in every Solara light.

Moonlight's accent #9DB8FF and dusk's #F09A6A are pale: white text on them had a contrast under 3.
The Solara stylesheet now gives default / primary buttons white only when it reads (>= 3), else the
palette's own dark colour. Liquid glass is unchanged (its default button is not filled with the accent)."""

from __future__ import annotations

import re

import pytest

from app.solara.light import _TABLE, FIELDS, SolaraPalette, contrast, on_accent, palette_at


def test_on_accent_keeps_white_when_it_reads_and_otherwise_the_palettes_dark():
    assert on_accent("#2F6BE0", "#EAEBE6", "#1C1C1E") == "#FFFFFF"
    assert on_accent("#9DB8FF", "#131A2C", "#E6ECFA") == "#131A2C"        # moonlight: its navy
    assert on_accent("#F09A6A", "#3A2D45", "#F2E6EE") == "#3A2D45"        # dusk
    assert on_accent("#FFFF00") == "#000000"                               # no candidate reads: black


@pytest.mark.parametrize("name", list(_TABLE))
def test_every_keyframe_label_reads(name):
    values = dict(zip(FIELDS, _TABLE[name].split()))
    text = on_accent(values["accent"], values["bg"], values["ink"])
    assert contrast(values["accent"], text) >= 3.0


@pytest.mark.parametrize("hour", [0.0, 5.8, 9.0, 12.5, 18.0, 19.0, 22.5])
def test_solara_stylesheet_colours_the_primary_label(hour):
    from app.theme import _solara_stylesheet

    colors = palette_at(hour).theme_colors()
    sheet = _solara_stylesheet(colors)
    found = re.search(r'QPushButton:default:enabled, QPushButton\[primary="true"\]:enabled \{ color: (#[0-9A-Fa-f]{6}); \}',
                      sheet)
    assert found, "primary label rule missing"
    assert contrast(colors.accent, found.group(1)) >= 3.0


def test_glass_stylesheet_is_unchanged():
    from app.palette import APP_DARK, APP_LIGHT
    from app.theme import _stylesheet

    for colors in (APP_LIGHT, APP_DARK):
        assert ":default:enabled" not in _stylesheet(colors)
