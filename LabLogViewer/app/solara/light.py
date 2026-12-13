"""Light state, colour table and the Solar Cycle — Solara spec v0.6 (sections 2-4).

Everything is a function of the local hour (0..24). Daylight is the light of
09:00 and Moonlight the light of 22:30, both locked. The interface colours come
from the keyframed colour table; the light's own colour from a separate set of
keyframes. Screen y points down.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.palette import ThemeColors

STRENGTH = 0.75          # global effect strength
RAISE = 1.45             # raised surfaces cast more than recesses
MIN_SHADOW_ELEVATION = 14.0
MAX_SHADOW_FACTOR = 3.2
DENSITIES = {"minimal": (0.55, 0.60), "natural": (1.00, 1.00), "studio": (1.55, 1.35)}   # (length, depth)
DAYLIGHT_HOUR = 9.0
MOONLIGHT_HOUR = 22.5

L4, L3, L2, L1, L0, L_1 = 12.0, 8.0, 4.0, 2.0, 0.0, -2.0

# -- period names (display only) --------------------------------------------------
PERIODS = ((0.0, "night"), (4.5, "dawn"), (6.5, "morning"), (10.5, "noon"), (13.5, "afternoon"),
           (16.5, "sunset"), (18.5, "dusk"), (19.75, "moonlight"), (23.5, "night"))
PERIOD_NAMES = {"night": ("深夜", "Night"), "dawn": ("黎明", "Dawn"), "morning": ("晨光", "Morning"),
                "noon": ("正午", "Noon"), "afternoon": ("午後", "Afternoon"), "sunset": ("夕陽", "Sunset"),
                "dusk": ("暮光", "Dusk"), "moonlight": ("月光", "Moonlight")}


def period(hour: float) -> str:
    name = PERIODS[0][1]
    for start, label in PERIODS:
        if hour % 24.0 >= start:
            name = label
    return name


# -- colour table ---------------------------------------------------------------------
FIELDS = ("bg", "surface", "recess", "raised", "field", "editor", "canvas", "ink", "sub", "faint", "accent", "seam")
_TABLE = {
    "NIGHT":     "#131A2C #1A2339 #0C1222 #2A3555 #141C30 #172036 #10172A #E6ECFA #A6B3CF #56627E #9DB8FF #0A0F1C",
    "DUSK":      "#3A2D45 #44364F #2E2338 #574765 #3A2E44 #40334B #2C2236 #F2E6EE #C4AEC0 #7E6A80 #F09A6A #241B2C",
    "DAWN":      "#E8D9CB #F3E8DD #DCC9B8 #FFF7EF #EADBCC #F7EFE6 #DFCDBC #2A231D #6E6156 #B3A595 #D27F45 #CDB9A6",
    "MORNING":   "#E8ECE6 #F7F9F4 #DADFD6 #FFFFFD #EBEEE7 #FAFBF7 #DDE2D9 #1E2220 #5A615C #A9B0A9 #3F78D8 #D0D6CC",
    "NOON":      "#EAEBE6 #F8F9F5 #DEDFD8 #FFFFFF #ECEDE8 #FBFBF8 #E0E1DA #1C1C1E #5F6064 #AEB0B3 #2F6BE0 #D3D4CD",
    "AFTERNOON": "#F2E2BF #FDF5E2 #E7D2A8 #FFFCF2 #F4E6C9 #FEF9EC #EAD5AC #261E10 #6B5A3A #B9A47C #2F6BE0 #DEC799",
    "SUNSET":    "#EDBE92 #F8D9B8 #E0A97A #FFEEDB #F2CCA5 #FBE6CF #E5B588 #2E1C10 #704A2E #B88A64 #D2541E #D99D6C",
}
KEYFRAMES = ((0.0, "NIGHT"), (4.8, "NIGHT"), (5.8, "DUSK"), (6.6, "DAWN"), (8.0, "MORNING"), (10.0, "MORNING"),
             (12.5, "NOON"), (14.5, "AFTERNOON"), (16.3, "AFTERNOON"), (17.4, "SUNSET"), (18.4, "SUNSET"),
             (19.0, "DUSK"), (19.8, "NIGHT"), (24.0, "NIGHT"))
LIGHT_KEYS = ((0.0, (205, 220, 255)), (5.8, (205, 220, 255)), (6.6, (255, 214, 170)), (9.0, (255, 244, 214)),
              (12.5, (255, 252, 242)), (15.5, (255, 226, 160)), (17.5, (255, 186, 120)), (18.6, (240, 160, 140)),
              (19.8, (205, 220, 255)), (24.0, (205, 220, 255)))
SHADOW_MOON, SHADOW_DAY, SHADOW_SUNSET = (2, 6, 20), (58, 42, 28), (90, 40, 15)


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _hex(rgb) -> str:
    return "#" + "".join(f"{min(max(round(c), 0), 255):02X}" for c in rgb)


@dataclass(frozen=True)
class SolaraPalette:
    bg: str
    surface: str
    recess: str
    raised: str
    field: str
    editor: str
    canvas: str
    ink: str
    sub: str
    faint: str
    accent: str
    seam: str

    @property
    def dark(self) -> bool:
        return is_dark_rgb(_rgb(self.bg))

    def theme_colors(self) -> ThemeColors:
        """The program's 12 interface roles from the Solara table."""
        selected = _hex(_mix(_rgb(self.surface), _rgb(self.accent), 0.24))
        return ThemeColors(window=self.bg, panel=self.surface, alternate=self.recess, text=self.ink,
                           secondary=self.sub, border=self.seam, accent=self.accent, selected=selected,
                           plot_background=self.editor, plot_panel=self.surface, control=self.raised,
                           input=self.field)


PALETTES = {name: SolaraPalette(*row.split()) for name, row in _TABLE.items()}


# -- WCAG helpers ------------------------------------------------------------------------
def relative_luminance(rgb) -> float:
    def channel(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _lightness(rgb) -> float:
    """0..1 brightness of bg used for the dark / light split (spec: bg brightness 0.5)."""
    r, g, b = (c / 255.0 for c in rgb)
    return (max(r, g, b) + min(r, g, b)) / 2.0


_DARK_SPLIT = 0.5


def is_dark_rgb(rgb) -> bool:
    return _lightness(rgb) < _DARK_SPLIT


def contrast(a: str, b: str) -> float:
    la, lb = relative_luminance(_rgb(a)), relative_luminance(_rgb(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def on_accent(accent: str, *candidates: str) -> str:
    """Text colour for a label on the accent (2026-12-11): white when it has a contrast of 3 or more
    (WCAG, large / bold text), else the first candidate that reads well (contrast >= 4.5), so the label
    keeps the palette's own colour (Moonlight's pale accent #9DB8FF gets its navy background, not an
    unreadable white); failing that, whichever of the candidates or black contrasts most."""
    if contrast(accent, "#FFFFFF") >= 3.0:
        return "#FFFFFF"
    for colour in candidates:
        if contrast(accent, colour) >= 4.5:
            return colour
    return max((*candidates, "#000000"), key=lambda colour: contrast(accent, colour))


def is_dark(colors) -> bool:
    """For a ThemeColors or SolaraPalette."""
    window = getattr(colors, "bg", None) or colors.window
    return is_dark_rgb(_rgb(window))


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _segment(keys, hour):
    hour = hour % 24.0
    for (h0, v0), (h1, v1) in zip(keys, keys[1:]):
        if h0 <= hour <= h1:
            return v0, v1, (0.0 if h1 == h0 else (hour - h0) / (h1 - h0))
    return keys[-1][1], keys[-1][1], 0.0


def mix_palettes(a: SolaraPalette, b: SolaraPalette, f: float) -> SolaraPalette:
    """RGB mix; across the dark / light split the progress is pushed past the muddy middle and
    ink / sub / faint switch together to whichever set reads better on the current bg."""
    crossing = a.dark != b.dark
    if crossing:
        s = 2.0 * f - 1.0
        f = 0.5 + math.copysign(1.0, s) * (0.3 + 0.7 * math.sqrt(abs(s))) / 2.0 if s != 0 else 0.5
    values = {name: _hex(_mix(_rgb(getattr(a, name)), _rgb(getattr(b, name)), f)) for name in FIELDS}
    if crossing:
        side = a if contrast(a.ink, values["bg"]) >= contrast(b.ink, values["bg"]) else b
        values.update(ink=side.ink, sub=side.sub, faint=side.faint)
    return SolaraPalette(**values)


def palette_at(hour: float) -> SolaraPalette:
    a, b, f = _segment(KEYFRAMES, hour)
    return mix_palettes(PALETTES[a], PALETTES[b], f)


def light_rgb_at(hour: float) -> tuple[float, float, float]:
    a, b, f = _segment(LIGHT_KEYS, hour)
    return _mix(a, b, f)


def _smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


@dataclass(frozen=True)
class LightState:
    hour: float
    azimuth: float              # degrees
    elevation: float            # degrees (moon floored at 4)
    raw_elevation: float
    power: float
    fade: float                 # horizon fade of shadows
    rim: float                  # strength of lit edges
    light: tuple                # RGB 0..255 of the light
    shadow: tuple               # RGB 0..255 of shadows
    moon: bool
    period: str
    palette: SolaraPalette

    # -- shadows -----------------------------------------------------------------------
    def direction(self) -> tuple[float, float]:
        """Unit vector on screen along which shadows fall (y down)."""
        a = math.radians(self.azimuth)
        x, y = -math.sin(a), 0.85 * math.cos(a) + 0.35
        n = math.hypot(x, y) or 1.0
        return x / n, y / n

    def shadow_length(self, height: float, density: str = "natural") -> float:
        length_mult = DENSITIES[density][0]
        theta = math.radians(max(self.elevation, MIN_SHADOW_ELEVATION))
        h = abs(height)
        return min(h / math.tan(theta), MAX_SHADOW_FACTOR * h) * length_mult * STRENGTH

    def shadow_offset(self, height: float, density: str = "natural") -> tuple[float, float]:
        dx, dy = self.direction()
        length = self.shadow_length(height, density)
        return dx * length, dy * length

    def shadow_alpha(self, base: float, density: str = "natural") -> float:
        return base * self.power * DENSITIES[density][1] * STRENGTH * self.fade

    @property
    def light_f(self) -> tuple[float, float, float]:
        return tuple(c / 255.0 for c in self.light)

    @property
    def shadow_f(self) -> tuple[float, float, float]:
        return tuple(c / 255.0 for c in self.shadow)


def state_at(hour: float) -> LightState:
    """The light at a local hour (0..24), spec section 3."""
    hour = hour % 24.0
    if 6.0 <= hour <= 18.0:
        p = (hour - 6.0) / 12.0
        raw = 66.0 * math.sin(math.pi * p)
        elevation = raw
        azimuth = -90.0 + 180.0 * p
        power = 0.55 + 0.45 * math.sin(math.pi * p)
        moon = False
    else:
        n = (hour - 18.0) % 24.0
        p = min(max((n - 0.6) / 10.8, 0.0), 1.0)
        raw = 48.0 * math.sin(math.pi * p)
        elevation = max(4.0, raw)
        azimuth = -90.0 + 180.0 * p
        power = 0.38
        moon = True
    fade = _smoothstep(0.0, 10.0, raw)
    rim = 0.30 + 0.70 * fade
    if moon:
        shadow = SHADOW_MOON
    else:
        sunset = _smoothstep(16.2, 17.0, hour)
        shadow = tuple(_mix(SHADOW_DAY, SHADOW_SUNSET, sunset))
    return LightState(hour=hour, azimuth=azimuth, elevation=elevation, raw_elevation=raw, power=power,
                      fade=fade, rim=rim, light=tuple(light_rgb_at(hour)), shadow=tuple(shadow), moon=moon,
                      period=period(hour), palette=palette_at(hour))


DAYLIGHT = state_at(DAYLIGHT_HOUR)
MOONLIGHT = state_at(MOONLIGHT_HOUR)


def mix(a: LightState, b: LightState, t: float) -> LightState:
    """In-between light for glides (angles the short way; palette mixed by the table rules)."""
    t = min(max(t, 0.0), 1.0)
    d_az = (b.azimuth - a.azimuth + 180.0) % 360.0 - 180.0
    lerp = lambda x, y: x + (y - x) * t  # noqa: E731
    return LightState(
        hour=b.hour if t >= 0.5 else a.hour, azimuth=a.azimuth + d_az * t, elevation=lerp(a.elevation, b.elevation),
        raw_elevation=lerp(a.raw_elevation, b.raw_elevation), power=lerp(a.power, b.power),
        fade=lerp(a.fade, b.fade), rim=lerp(a.rim, b.rim), light=tuple(_mix(a.light, b.light, t)),
        shadow=tuple(_mix(a.shadow, b.shadow, t)), moon=b.moon if t >= 0.5 else a.moon,
        period=b.period if t >= 0.5 else a.period, palette=mix_palettes(a.palette, b.palette, t))


def sample_hour(hour: float) -> float:
    """Light sampling grid: 1 minute around sunrise / sunset, 5 minutes otherwise (spec 8)."""
    minutes = hour * 60.0
    step = 1.0 if (5.5 <= hour < 7.5 or 17.0 <= hour < 20.0) else 5.0
    return math.floor(minutes / step) * step / 60.0


def palette_for(state: LightState) -> ThemeColors:
    return state.palette.theme_colors()


def light_color(state: LightState) -> tuple[float, float, float]:
    return state.light_f
