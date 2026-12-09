"""LightEngine: the one light every Solara surface reads (spec v0.6 sections 1, 2, 8).

* Modes: ``solar`` (local time), ``daylight`` (09:00 locked), ``moonlight`` (22:30
  locked) and ``off`` (the program's own look; the light is not used).
* The light is sampled on the spec grid (1 min around sunrise / sunset, 5 min
  otherwise) and eased to the new sample; ``frame`` fires only while it moves.
* Surfaces paint with the *applied* palette (set by the theme manager) so painted
  and styled parts always match; the light only gives direction, length, colour.
* Sleep / wake, clock or time-zone changes and coming back to the foreground
  re-read the clock.
"""

from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal

from app.solara.light import (DAYLIGHT, DAYLIGHT_HOUR, DENSITIES, MOONLIGHT, MOONLIGHT_HOUR, LightState, mix,
                              sample_hour, state_at)

MODES_ALL = ("moonlight", "solar", "daylight", "off")


def _ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def local_hour(now: datetime | None = None) -> float:
    now = now or datetime.now()
    return now.hour + now.minute / 60.0 + now.second / 3600.0


class LightEngine(QObject):
    frame = Signal(object)            # LightState while the light moves
    sample = Signal(object)           # LightState at each new clock sample (for recolouring decisions)
    mode_changed = Signal(str)

    MODE_DURATION_MS = 950
    SAMPLE_DURATION_MS = 3000
    CHECK_MS = 15000

    def __init__(self, mode: str = "solar", parent=None):
        super().__init__(parent)
        self._mode = mode if mode in MODES_ALL else "solar"
        self._simulated_hour: float | None = None
        self._density = "natural"
        self.applied_palette = None                      # SolaraPalette the interface shows
        self._sample_hour = None
        first = self._mode_light(self._mode)
        self._from = self._target = self._state = first
        self._duration = 0
        self._clock = QElapsedTimer()
        self._ticker = QTimer(self)
        self._ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self._ticker.setInterval(16)
        self._ticker.timeout.connect(self._step)
        self._checker = QTimer(self)
        self._checker.setInterval(self.CHECK_MS)
        self._checker.timeout.connect(self._check)
        self._checker.start()
        self._last_wall, self._last_mono = time.time(), time.monotonic()
        self._last_zone = time.localtime().tm_gmtoff
        self.frames = 0
        self.frame_seconds = 0.0
        try:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                app.applicationStateChanged.connect(self._app_state)
        except Exception:
            pass

    # -- state ----------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return self._mode

    @property
    def active(self) -> bool:
        return self._mode != "off"

    @property
    def state(self) -> LightState:
        return self._state

    @property
    def target(self) -> LightState:
        return self._target

    @property
    def palette(self):
        """The palette surfaces paint with: the applied one, else the light's own."""
        return self.applied_palette if self.applied_palette is not None else self._state.palette

    @property
    def colors(self):
        return self.palette.theme_colors()

    @property
    def animating(self) -> bool:
        return self._ticker.isActive()

    @property
    def density(self) -> str:
        return self._density

    def set_density(self, density: str) -> None:
        if density in DENSITIES and density != self._density:
            self._density = density
            self.frame.emit(self._state)

    @property
    def simulated_hour(self) -> float | None:
        return self._simulated_hour

    def hour(self) -> float:
        if self._mode == "daylight":
            return DAYLIGHT_HOUR
        if self._mode == "moonlight":
            return MOONLIGHT_HOUR
        return self._simulated_hour if self._simulated_hour is not None else local_hour()

    # -- control ----------------------------------------------------------------------
    def set_mode(self, mode: str, animate: bool = True) -> None:
        if mode not in MODES_ALL:
            raise ValueError(f"Unknown Solara mode: {mode}")
        changed = mode != self._mode
        self._mode = mode
        if mode != "off":
            self._glide_to(self._mode_light(mode), self.MODE_DURATION_MS if animate else 0)
        if changed:
            self.mode_changed.emit(mode)

    def simulate(self, hour: float | None) -> None:
        """Test window: show the Solar Cycle at another time (None = the real clock)."""
        self._simulated_hour = None if hour is None else float(hour) % 24.0
        if self._mode == "solar":
            self._glide_to(self._mode_light("solar"), 0 if hour is not None else self.MODE_DURATION_MS)
            self.sample.emit(self._target)

    def resync(self) -> None:
        if self._mode == "solar":
            self._sample_hour = None
            self._glide_to(self._mode_light("solar"), self.MODE_DURATION_MS)
            self.sample.emit(self._target)

    # -- internals ------------------------------------------------------------------------
    def _mode_light(self, mode: str) -> LightState:
        if mode == "moonlight":
            return MOONLIGHT
        if mode == "daylight":
            return DAYLIGHT
        hour = self._simulated_hour if self._simulated_hour is not None else sample_hour(local_hour())
        self._sample_hour = hour
        return state_at(hour)

    def _glide_to(self, target: LightState, duration_ms: int) -> None:
        self._from, self._target = self._state, target
        self._duration = max(int(duration_ms), 0)
        if self._duration == 0:
            self._ticker.stop()
            self._set_state(target)
            return
        self._clock.start()
        if not self._ticker.isActive():
            self._ticker.start()

    def _step(self) -> None:
        t = self._clock.elapsed() / self._duration if self._duration else 1.0
        if t >= 1.0:
            self._ticker.stop()
            self._set_state(self._target)                  # land exactly on the target
            return
        self._set_state(mix(self._from, self._target, _ease(t)))

    def _set_state(self, state: LightState) -> None:
        started = time.perf_counter()
        self._state = state
        self.frame.emit(state)
        self.frames += 1
        self.frame_seconds += time.perf_counter() - started

    def _check(self) -> None:
        wall, mono = time.time(), time.monotonic()
        jumped = abs((wall - self._last_wall) - (mono - self._last_mono)) > 60.0
        self._last_wall, self._last_mono = wall, mono
        zone = time.localtime().tm_gmtoff
        if jumped or zone != self._last_zone:
            self._last_zone = zone
            self.resync()
            return
        if self._mode == "solar" and self._simulated_hour is None:
            hour = sample_hour(local_hour())
            if hour != self._sample_hour:
                self._glide_to(self._mode_light("solar"), self.SAMPLE_DURATION_MS)
                self.sample.emit(self._target)

    def _app_state(self, state) -> None:
        if state == Qt.ApplicationState.ApplicationActive:
            self.resync()                                  # back in the foreground: re-read the clock


_ENGINE: LightEngine | None = None


def engine() -> LightEngine:
    global _ENGINE
    if _ENGINE is None:
        from PySide6.QtWidgets import QApplication

        _ENGINE = LightEngine(parent=QApplication.instance())
    return _ENGINE


def set_engine(value: LightEngine | None) -> None:
    global _ENGINE
    _ENGINE = value
