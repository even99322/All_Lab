"""Three-state particle light switch — spec v0.6 section 7.

186 x 46 capsule, left to right Moonlight | Solar Cycle | Daylight, two thin
dividers. At rest only the selected cell shows its particle emblem and its raised
pedestal. About 420 particles (radius about 1.05 px, sizes vary slightly):

* Moonlight: a crescent, about 55 % of the particles along the outer edge;
* Solar Cycle: a thin orbit ring, warm upper half and cool lower half, a sun on
  the left, a crescent on the right, a visible gap between;
* Daylight: a solid sun disc with ten alternating long and short rays.

On a change, particles sorted by angle are paired with the target emblem's
particles sorted the same way, so the cloud flows from one shape into the next:
quadratic Bézier paths arching upward with a small sideways bend and wobble,
the ones nearest their destination leave first (stagger 0.26), cubic in-out
easing over about 950 ms, about 30 % dimmer mid-flight. The glow follows the
cloud and the pedestal slides along. A new choice mid-flight continues from the
current particles, glow and pedestal. At rest the trough, dividers and emblem
are cached and nothing is redrawn.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.solara.engine import engine
from app.solara.paint import paint_raised, paint_well

MODES = ("moonlight", "solar", "daylight")
LABELS = {"moonlight": "Moonlight 月光", "solar": "Solar Cycle 日月循環", "daylight": "Daylight 晨光"}
_LABELS_EN = {"moonlight": "Moonlight", "solar": "Solar Cycle", "daylight": "Daylight"}
_LABELS_ZH = {"moonlight": "月光", "solar": "日月循環", "daylight": "晨光"}


def _chinese() -> bool:
    try:
        from app.localization import get_localization_manager

        return get_localization_manager().language == "zh_TW"
    except Exception:  # noqa: BLE001
        return False


def label(mode: str) -> str:
    """The mode's name in the interface language (1.1.0: no Chinese in the English tooltip and vice versa)."""
    return (_LABELS_ZH if _chinese() else _LABELS_EN).get(mode, mode)


@dataclass
class SwitchConfig:
    particles: int = 420
    duration_ms: int = 950
    stagger: float = 0.26
    radius: float = 1.05
    size_jitter: float = 0.28
    glow_alpha: float = 0.26
    glow_radius: float = 0.95                 # x capsule height
    dim: float = 0.30                         # darkest mid-flight
    night: dict = field(default_factory=lambda: {
        "moonlight": ((236, 244, 255), (176, 212, 240)),
        "solar": ((255, 226, 168), (190, 214, 255)),
        "daylight": ((255, 246, 222), (255, 200, 110)),
    })
    day: dict = field(default_factory=lambda: {
        "moonlight": ((48, 72, 120), (92, 124, 172)),
        "solar": ((184, 108, 18), (64, 94, 152)),
        "daylight": ((196, 116, 14), (222, 152, 40)),
    })


# -- emblems: (x, y, role) in about -1..1; role 0 = core colour, 1 = edge colour ----------------
def _crescent(rng: random.Random, n: int):
    pts = []
    rim = int(n * 0.55)
    while len(pts) < rim:                                  # 55 % along the outer edge
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.86, 0.98)
        x, y = r * math.cos(a), r * math.sin(a)
        if (x - 0.42) ** 2 + (y + 0.26) ** 2 > 0.66:
            pts.append((x, y, 1))
    while len(pts) < n:                                    # the inside more sparse
        x, y = rng.uniform(-0.95, 0.95), rng.uniform(-0.95, 0.95)
        if x * x + y * y <= 0.74 and (x - 0.42) ** 2 + (y + 0.26) ** 2 > 0.74:
            pts.append((x, y, 0))
    return pts


def _cycle(rng: random.Random, n: int):
    pts = []
    ring = int(n * 0.5)
    gap = 0.38                                              # radians kept empty on each side
    while len(pts) < ring:
        a = rng.uniform(0, 2 * math.pi)
        if min(abs((a - g + math.pi) % (2 * math.pi) - math.pi) for g in (math.pi / 2, -math.pi / 2)) < gap * 0.5:
            continue                                        # a readable gap top and bottom
        r = 0.88 + rng.uniform(-0.03, 0.03)
        y = r * math.sin(a)
        pts.append((r * math.cos(a), y, 0 if y < 0 else 1))   # upper warm (core), lower cool (edge)
    sun = (n - ring) // 2
    while len(pts) < ring + sun:                            # sun on the left
        x, y = rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)
        if x * x + y * y <= 0.078:
            pts.append((-0.42 + x, y, 0))
    while len(pts) < n:                                     # crescent on the right
        x, y = rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)
        if x * x + y * y <= 0.08 and (x - 0.13) ** 2 + (y + 0.07) ** 2 > 0.052:
            pts.append((0.42 + x, y, 1))
    return pts


def _sun(rng: random.Random, n: int):
    pts = []
    disc = int(n * 0.55)
    while len(pts) < disc:                                  # solid disc
        x, y = rng.uniform(-0.48, 0.48), rng.uniform(-0.48, 0.48)
        if x * x + y * y <= 0.23:
            pts.append((x, y, 0))
    rays = n - disc
    for i in range(rays):                                   # ten rays, long and short in turn
        k = i % 10
        a = k * math.pi / 5 + rng.uniform(-0.035, 0.035)
        outer = 1.0 if k % 2 == 0 else 0.80
        r = rng.uniform(0.62, outer)
        pts.append((r * math.cos(a), r * math.sin(a), 1))
    return pts


_SHAPES = {"moonlight": _crescent, "solar": _cycle, "daylight": _sun}


def emblem(mode: str, n: int, seed: int = 7):
    """Particles of an emblem, sorted by angle around its centre (for shape-to-shape pairing)."""
    rng = random.Random(f"{mode}-{n}-{seed}")
    pts = _SHAPES[mode](rng, n)
    pts.sort(key=lambda p: (math.atan2(p[1], p[0]), math.hypot(p[0], p[1])))
    return pts


def _ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


class ParticleLightSwitch(QWidget):
    mode_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None, config: SwitchConfig | None = None, mode: str | None = None,
                 size: tuple[int, int] = (186, 46)):
        super().__init__(parent)
        self.config = config or SwitchConfig()
        light_mode = engine().mode
        self._mode = mode if mode in MODES else (light_mode if light_mode in MODES else "solar")
        self.reduce_motion = False
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._clock = QElapsedTimer()
        self._rng = random.Random(11)
        self._rest_cache: dict = {}
        self.frame_ms: list[float] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setProperty("solaraOwnCarrier", True)
        self._size = size
        self.setFixedSize(*size)
        self._build()
        self._update_accessibility()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(*self._size)

    # -- configuration ---------------------------------------------------------------------
    def set_particle_count(self, count: int) -> None:
        self.config.particles = max(60, int(count))
        self._build()
        self.update()

    def set_duration(self, ms: int) -> None:
        self.config.duration_ms = max(200, int(ms))

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def animating(self) -> bool:
        return self._timer.isActive()

    def _build(self) -> None:
        n = self.config.particles
        self._shapes = {mode: emblem(mode, n) for mode in MODES}
        self._sizes = [self.config.radius * (1.0 + self.config.size_jitter * (self._rng.random() * 2 - 1))
                       for _ in range(n)]
        self._wobble = [self._rng.uniform(0, 2 * math.pi) for _ in range(n)]
        self._bend = [self._rng.uniform(-1.0, 1.0) for _ in range(n)]
        self._rest_cache.clear()
        self._start = None
        self._done = True
        self._from_mode = self._mode
        self._pedestal_from = float(MODES.index(self._mode))
        self._glow_from = None
        self._delays = [0.0] * n

    # -- geometry ------------------------------------------------------------------------------
    def _cell(self, index: int) -> QRectF:
        w = self.width() / 3.0
        return QRectF(index * w, 0, w, self.height())

    def _unit(self) -> float:
        return min(self.width() / 3.0, self.height()) * 0.34

    def _night(self) -> bool:
        return engine().palette.dark

    def _colors(self, mode: str):
        return (self.config.night if self._night() else self.config.day)[mode]

    def _targets(self, mode: str):
        c = self._cell(MODES.index(mode)).center()
        u = self._unit()
        core, edge = self._colors(mode)
        return [(c.x() + x * u, c.y() + y * u, core if role == 0 else edge) for x, y, role in self._shapes[mode]]

    # -- state ------------------------------------------------------------------------------------
    def set_mode(self, mode: str, animate: bool = True) -> None:
        if mode not in MODES or (mode == self._mode and not self.animating):
            return
        current = self._particles_now()
        pedestal = self._pedestal_now()
        glow = self._glow_now(current)
        self._from_mode = self._mode
        self._mode = mode
        self._update_accessibility()
        if not animate or self.reduce_motion or not self.isVisible():
            self._start, self._done = None, True
            self._pedestal_from = float(MODES.index(mode))
            self._timer.stop()
            self.update()
            return
        self._start = current
        self._pedestal_from = pedestal
        self._glow_from = glow
        targets = self._targets(mode)
        # nearest their destination leave first
        dist = [math.hypot(t[0] - s[0], t[1] - s[1]) for s, t in zip(current, targets)]
        lo, hi = min(dist), max(dist) or 1.0
        span = (hi - lo) or 1.0
        self._delays = [self.config.stagger * (d - lo) / span for d in dist]
        self._bend = [self._rng.uniform(-1.0, 1.0) for _ in self._bend]
        self._done = False
        self._clock.start()
        self._timer.start()
        self.update()

    def _t(self) -> float:
        return 1.0 if self._done else min(self._clock.elapsed() / float(self.config.duration_ms), 1.0)

    def _pedestal_now(self) -> float:
        target = float(MODES.index(self._mode))
        return self._pedestal_from + (target - self._pedestal_from) * _ease(self._t())

    def _particles_now(self):
        """(x, y, rgb, alpha) for every particle right now."""
        targets = self._targets(self._mode)
        if self._done or self._start is None:
            return [(x, y, c, 1.0) for x, y, c in targets]
        t = self._t()
        out = []
        span = 1.0 - self.config.stagger
        for i, (sx, sy, sc, sa) in enumerate(self._start):
            tx, ty, tc = targets[i]
            local = _ease((t - self._delays[i]) / span)
            dx, dy = tx - sx, ty - sy
            dist = math.hypot(dx, dy) or 1.0
            mx, my = (sx + tx) / 2, (sy + ty) / 2
            arch = 0.22 * dist + 4.0                         # control point arches upward
            side = self._bend[i] * 0.12 * dist               # small sideways bend
            cx, cy = mx - dy / dist * side, my + dx / dist * side - arch
            u = 1 - local
            x = u * u * sx + 2 * u * local * cx + local * local * tx
            y = u * u * sy + 2 * u * local * cy + local * local * ty
            wob = math.sin(math.pi * local) * 1.2
            x += wob * math.sin(self._wobble[i] + 6.0 * local)
            y += wob * math.cos(self._wobble[i] + 5.0 * local)
            color = _mix(sc, tc, local)
            alpha = (sa + (1.0 - sa) * local) * (1.0 - self.config.dim * math.sin(math.pi * local))
            out.append((x, y, color, alpha))
        return out

    def _glow_now(self, particles):
        if not particles:
            c = self._cell(MODES.index(self._mode)).center()
            return c.x(), c.y()
        return (sum(p[0] for p in particles) / len(particles), sum(p[1] for p in particles) / len(particles))

    # -- painting ------------------------------------------------------------------------------------
    def _rest_layer(self) -> QPixmap:
        """Trough and dividers (cached while nothing moves and the light is unchanged)."""
        light = engine()
        dpr = self.devicePixelRatioF()
        state = light.state
        key = (self.width(), self.height(), round(dpr, 2), light.palette, round(state.azimuth, 1),
               round(state.elevation, 1), round(state.fade, 2), light.density)
        cached = self._rest_cache.get("trough")
        if cached is not None and cached[0] == key:
            return cached[1]
        pixmap = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        night = light.palette.dark
        paint_well(p, body, body.height() / 2, state, light.palette,
                   "#0B1020" if night else None, density=light.density, glass=night)    # smoked glass at night
        p.setPen(QPen(QColor(light.palette.seam), 1.0))
        for i in (1, 2):
            x = self.width() * i / 3.0
            inset = self.height() * 0.24
            p.drawLine(QPointF(x, inset), QPointF(x, self.height() - inset))
        p.end()
        self._rest_cache["trough"] = (key, pixmap)
        return pixmap

    def paintEvent(self, _event) -> None:  # noqa: N802
        started = time.perf_counter()
        light = engine()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(0, 0, self._rest_layer())
        cell_w = self.width() / 3.0
        pedestal_x = self._pedestal_now()
        pad = max(3.0, self.height() * 0.11)
        pedestal = QRectF(pedestal_x * cell_w + pad, pad, cell_w - 2 * pad, self.height() - 2 * pad)
        paint_raised(painter, pedestal, min(13.0, pedestal.height() / 2), 2.0, light.state, light.palette,
                     density=light.density)
        particles = self._particles_now()
        gx, gy = self._glow_now(particles)
        core, _edge = self._colors(self._mode)
        if not self._done and self._glow_from is not None:
            gx = self._glow_from[0] + (gx - self._glow_from[0])
            gy = self._glow_from[1] + (gy - self._glow_from[1])
        radius = self.height() * self.config.glow_radius
        gradient = QRadialGradient(QPointF(gx, gy), radius)
        gradient.setColorAt(0.0, QColor(core[0], core[1], core[2], int(255 * self.config.glow_alpha)))
        gradient.setColorAt(0.5, QColor(core[0], core[1], core[2], int(255 * self.config.glow_alpha * 0.3)))
        gradient.setColorAt(1.0, QColor(core[0], core[1], core[2], 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.setClipRect(self.rect().adjusted(2, 2, -2, -2))
        painter.drawEllipse(QPointF(gx, gy), radius, radius)
        for i, (x, y, color, alpha) in enumerate(particles):
            painter.setBrush(QColor(int(color[0]), int(color[1]), int(color[2]), int(255 * min(max(alpha, 0.0), 1.0))))
            s = self._sizes[i]
            painter.drawEllipse(QPointF(x, y), s, s)
        painter.setClipping(False)
        if self.hasFocus():
            ring = QColor(light.palette.accent)
            ring.setAlphaF(0.85)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, 1.6))
            from app.solara.geometry import g3_path

            painter.drawPath(g3_path(QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8), self.height() / 2))
        painter.end()
        if not self._done:
            self.frame_ms.append((time.perf_counter() - started) * 1000.0)
            if len(self.frame_ms) > 600:
                del self.frame_ms[:300]
            if self._t() >= 1.0:
                self._done, self._start, self._glow_from = True, None, None
                self._timer.stop()                         # landed: no more frames

    # -- input -----------------------------------------------------------------------------------------
    def _index_at(self, x: float) -> int:
        return min(max(int(x / (self.width() / 3.0)), 0), 2)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._choose(MODES[self._index_at(event.position().x())])

    def keyPressEvent(self, event) -> None:  # noqa: N802
        index = MODES.index(self._mode)
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._choose(MODES[max(index - 1, 0)])
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._choose(MODES[min(index + 1, 2)])
        elif key == Qt.Key.Key_Home:
            self._choose(MODES[0])
        elif key == Qt.Key.Key_End:
            self._choose(MODES[2])
        elif key in (Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3):
            self._choose(MODES[key - Qt.Key.Key_1])
        else:
            super().keyPressEvent(event)

    def _choose(self, mode: str) -> None:
        if mode != self._mode:
            self.set_mode(mode)
            self.mode_selected.emit(mode)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._rest_cache.clear()

    def _update_accessibility(self) -> None:
        self.setAccessibleName("Light mode")
        self.setAccessibleDescription(f"Selected: {_LABELS_EN[self._mode]}")
        keys = " · ".join(f"{n} {label(m)}" for n, m in ((1, "moonlight"), (2, "solar"), (3, "daylight")))
        self.setToolTip(f"{label(self._mode)}  ({keys})")


def connect_to_engine(switch: ParticleLightSwitch) -> None:
    """User choices go through the theme manager (it times the recolour); else straight to the light."""
    def chosen(mode: str) -> None:
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        if manager is not None:
            manager.set_mode(mode, from_switch=True)
        else:
            engine().set_mode(mode)

    switch.mode_selected.connect(chosen)
    engine().mode_changed.connect(lambda mode: switch.set_mode(mode) if mode in MODES and mode != switch.mode else None)


class LightSwitchPanel(QWidget):
    """Formal interface: the switch with only the period name underneath (spec 2, 9)."""

    def __init__(self, parent: QWidget | None = None, mode: str | None = None, compact: bool = False):
        """``compact``: fits a toolbar row (173 x 43, the height of the Browser's button groups); the period
        name moves to the tooltip
        so the toolbar keeps its height."""
        from PySide6.QtWidgets import QLabel, QVBoxLayout

        super().__init__(parent)
        self.compact = compact
        self.setProperty("solaraOwnCarrier", True)
        layout = QVBoxLayout(self)
        # compact: a little air before the next toolbar group (part of the panel, so the glass styles,
        # where the panel is hidden, keep their released spacing)
        layout.setContentsMargins(0, 0, 8 if compact else 0, 0)
        layout.setSpacing(0)
        self.switch = ParticleLightSwitch(mode=mode, size=(173, 43) if compact else (186, 46))
        self.switch.setObjectName("solaraLightSwitch")
        layout.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignHCenter)
        self.period = QLabel()
        self.period.setObjectName("solaraPeriod")
        self.period.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        font = self.period.font()
        font.setPointSizeF(max(font.pointSizeF() - 2.0, 8.0))
        self.period.setFont(font)
        layout.addWidget(self.period)
        self.period.setVisible(not compact)
        connect_to_engine(self.switch)
        light = engine()
        light.sample.connect(lambda _s: self.refresh())
        light.mode_changed.connect(lambda _m: QTimer.singleShot(1000, self.refresh))
        self.refresh()

    def refresh(self) -> None:
        from app.solara.light import PERIOD_NAMES

        light = engine()
        if not light.active:
            self.period.setText("")
            return
        zh, en = PERIOD_NAMES.get(light.target.period, ("", ""))
        try:
            from app.localization import get_localization_manager

            chinese = get_localization_manager().language == "zh_TW"
        except Exception:
            chinese = False
        name = zh if chinese else en
        self.period.setText(name)
        if self.compact:
            self.switch.setToolTip(f"{name} — {label(self.switch.mode)}  (1 · 2 · 3)")
