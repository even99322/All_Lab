"""Global presentation theme; scientific data styling remains independent."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import sys
from pathlib import Path
import weakref

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QWidget

from app.settings.store import SettingsStore


_THEME_APPLICATION_ACTIVE = False
SOLARA_MODES = ("moonlight", "solar", "daylight")      # Solara light styles
GLASS_MODES = ("light", "dark", "system")              # Solara off: liquid glass in this shade
PLOT_TINT_EASE = 0.10                                  # plots that follow Solara: 10 % lighter than the canvas
APPEARANCE_BUTTON_SIZE = 40
TOOLBAR_ICON_SIZE = 32
ANALYSIS_ICON_SIZE = 20


# All colors live in app/palette.py; these names are kept for existing imports.
from app.palette import (  # noqa: E402
    APP_DARK as DARK, APP_LIGHT as LIGHT, ARROW, BUTTON_GLASS, CAPSULE_HOVER,
    PLOT_DARK as DARK_PLOT, PLOT_WHITE as WHITE_PLOT, ScientificPlotColors, ThemeColors, rgba_css,
)


class ThemeManager(QObject):
    """Own the persisted mode and apply its resolved palette app-wide."""

    _active_managers: weakref.WeakKeyDictionary[QApplication, ThemeManager] = weakref.WeakKeyDictionary()

    mode_changed = Signal(str)
    theme_changed = Signal(str)
    scientific_plot_appearance_changed = Signal(str)
    export_plot_background_changed = Signal(str)
    glass_material_changed = Signal(float, float, bool)

    def __init__(self, app: QApplication, store: SettingsStore, parent=None):
        super().__init__(parent or app)
        previous = self._active_managers.get(app)
        if previous is not None:
            previous.detach()
        self._active_managers[app] = self
        self.app = app
        self.store = store
        self._themed_widgets: weakref.WeakSet[QWidget] = weakref.WeakSet()
        self._applying_show_event = False
        self._mode = store.appearance()
        # Solara: the interface follows the one shared light (never the OS dark mode).
        from app.solara.engine import engine

        import time as _time
        from PySide6.QtCore import QTimer

        self._light = engine()
        self._light.set_mode(self._mode if self._mode in SOLARA_MODES else "off", animate=False)
        self._target_mode: str | None = None
        self._applied_palette = self._light.state.palette
        self._light.applied_palette = self._applied_palette
        self._last_recolor = _time.monotonic()
        self._pending_since: float | None = None
        self._last_input = _time.monotonic()
        self._recolor_check = QTimer(self)
        self._recolor_check.setInterval(5000)
        self._recolor_check.timeout.connect(self._check_pending)
        self._switch_hold = QTimer(self)                 # the switch: let the particles fly first
        self._switch_hold.setSingleShot(True)
        self._switch_hold.setInterval(980)
        self._switch_hold.timeout.connect(lambda: self.recolor())
        self._from_switch = False
        self.recolor_batches_ms: list[float] = []
        self.recolor_count = 0
        self._light.sample.connect(self._on_sample)
        density = getattr(store, "solara_density", None)
        if callable(density):
            self._light.set_density(density())
        # Plots that follow the theme are told when the interface colours change.
        self.theme_changed.connect(lambda _theme: self._plot_appearance == "theme"
                                   and self.scientific_plot_appearance_changed.emit("theme"))
        self._light.mode_changed.connect(self._on_light_mode)
        self._plot_appearance = store.scientific_plot_appearance()
        self._export_plot_background = store.export_plot_background()
        self._glass_material = store.glass_material()
        self._initial_system_dark = app.palette().color(QPalette.ColorRole.Window).lightness() < 128
        self._resolved = self._resolve_mode()
        self.app.installEventFilter(self)
        hints = self.app.styleHints()
        signal = getattr(hints, "colorSchemeChanged", None)
        if signal is not None:
            signal.connect(self._system_scheme_changed)
            self._system_scheme_signal = signal
        else:
            self._system_scheme_signal = None
        self._apply_theme()

    def detach(self) -> None:
        self.app.removeEventFilter(self)
        if self._active_managers.get(self.app) is self:
            self._active_managers.pop(self.app, None)
        if self._system_scheme_signal is not None:
            try:
                self._system_scheme_signal.disconnect(self._system_scheme_changed)
            except (RuntimeError, TypeError):
                pass

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def resolved_theme(self) -> str:
        return self._resolved

    @property
    def colors(self) -> ThemeColors:
        if self._glass:                      # the program's own look
            from app.core.personal import effective

            return effective("app_dark", DARK) if self._resolved == "dark" else effective("app_light", LIGHT)
        return self._applied_palette.theme_colors()

    @property
    def _glass(self) -> bool:
        return getattr(self, "_mode", "system") in GLASS_MODES

    @property
    def solara_on(self) -> bool:
        return not self._glass

    @property
    def solara_palette(self):
        return self._applied_palette

    @property
    def scientific_plot_appearance(self) -> str:
        return self._plot_appearance

    def _theme_plot_colors(self) -> ScientificPlotColors:
        """Plots that follow the interface. Liquid glass: dark themes use their dark plot colours; light themes
        their window colour eased 10 % toward white (v1.1.0; "Always white" stays white). Solara: the canvas
        colour of the light, with its text and seams."""
        from app.core.personal import effective

        if self._glass:
            if self._resolved == "dark":
                return effective("plot_dark", DARK_PLOT)
            from app.palette import _tint_plot

            colors = self.colors                       # v1.1.0: light themes tint their plots too ("Always white"
            tint = _tint_plot(colors.window)           # keeps plain white)
            return ScientificPlotColors(background=tint, panel=tint, text=colors.text,
                                        secondary=colors.secondary, border=colors.border)
        colors = self.colors
        palette = self._applied_palette
        # The canvas colour (clearly tinted by the time of day), 10 % of the way back to the editor colour
        # so the plot stays a little lighter than the canvas behind documents.
        canvas, editor = palette.canvas.lstrip("#"), palette.editor.lstrip("#")
        mixed = "#" + "".join(f"{round(int(canvas[i:i + 2], 16) + PLOT_TINT_EASE * (int(editor[i:i + 2], 16) - int(canvas[i:i + 2], 16))):02X}"
                              for i in (0, 2, 4))
        return ScientificPlotColors(background=mixed, panel=mixed, text=colors.text,
                                    secondary=colors.secondary, border=colors.border)

    @property
    def plot_colors(self) -> ScientificPlotColors:
        from app.core.personal import effective

        return self._theme_plot_colors() if self._plot_appearance == "theme" \
            else effective("plot_white", WHITE_PLOT)

    @property
    def export_plot_background(self) -> str:
        return self._export_plot_background

    @property
    def export_plot_colors(self) -> ScientificPlotColors:
        from app.core.personal import effective

        if getattr(self, "_force_white_export", 0):
            return WHITE_PLOT
        return self._theme_plot_colors() if self._export_plot_background == "theme" \
            else effective("plot_white", WHITE_PLOT)

    @contextmanager
    def white_export(self):
        """Plots drawn for a PDF report are always on plain white (v1.1.0), whatever the export setting."""
        self._force_white_export = getattr(self, "_force_white_export", 0) + 1
        try:
            yield
        finally:
            self._force_white_export -= 1

    def refresh_personal(self) -> None:
        """Re-apply after the user changed Personal colours (Settings > Personal)."""
        self._apply_theme()
        self._apply_plot_appearance()
        self.theme_changed.emit(self._resolved)
        self.scientific_plot_appearance_changed.emit(self._plot_appearance)

    @property
    def glass_material(self) -> tuple[float, float]:
        """(thickness, frost) dials for the toolbar glass, each 0..1."""
        return self._glass_material

    def set_glass_material(self, thickness: float, frost: float, *, final: bool = True) -> None:
        """Update the live glass dials; only a final value is persisted."""
        values = (min(max(float(thickness), 0.0), 1.0), min(max(float(frost), 0.0), 1.0))
        changed = values != self._glass_material
        self._glass_material = values
        if final:
            self.store.set_glass_material(*values)
        if changed or final:
            self.glass_material_changed.emit(values[0], values[1], final)

    def set_mode(self, mode: str, from_switch: bool = False) -> None:
        from app.settings.store import APPEARANCE_MODES

        if mode not in APPEARANCE_MODES:
            raise ValueError(f"Unsupported appearance mode: {mode}")
        if mode == self._mode and not (from_switch and self._switch_hold.isActive()):
            return
        if mode in GLASS_MODES and self._glass:
            self._set_glass_shade(mode)               # glass to glass: the released behaviour
            return
        self._from_switch = from_switch
        self._target_mode = mode
        self._light.set_mode(mode if mode in SOLARA_MODES else "off")   # the light glides; colours follow

    def _set_glass_shade(self, mode: str) -> None:
        """Light / Dark / Follow System within liquid glass (unchanged from the released version)."""
        self.store.set_appearance(mode)
        self._mode = mode
        self.mode_changed.emit(mode)
        before = self._resolved
        after = self._resolve_mode()
        try:
            from app.gui.effects import theme_transition
        except Exception:
            self._resolve_and_apply()
            return
        from app.core.personal import effective

        rival = (effective("app_light", LIGHT) if after == "dark" else effective("app_dark", DARK)).window
        theme_transition(self._resolve_and_apply, same_look=(before == after),
                         theme_color=self.colors.accent, rival_color=rival)

    def _on_light_mode(self, engine_mode: str) -> None:
        mode = self._target_mode or (engine_mode if engine_mode in SOLARA_MODES else
                                     (self._mode if self._glass else "system"))
        self._target_mode = None
        if mode != self._mode:
            self.store.set_appearance(mode)
            self._mode = mode
            self.mode_changed.emit(mode)
        self._pending_since = None
        if self._from_switch and mode in SOLARA_MODES:
            self._switch_hold.start()                # last choice wins: the hold restarts
        else:
            self._switch_hold.stop()
            self.recolor()
        self._from_switch = False

    # -- recolouring (spec v0.6 section 8) -----------------------------------------------------
    def recolor(self, palette=None) -> None:
        """Apply the light's colours: old picture on top, restyle in batches, then sweep in."""
        import time as _time
        from app.solara.motion import reduce_motion
        from app.solara.transition import begin_sweep, finish_sweep

        light = self._light
        target = palette or light.target.palette
        layers = begin_sweep(light.target.direction(), light.target.light, reduce_motion())
        if not self._glass:
            self._applied_palette = target
            light.applied_palette = target
        self._resolved = self._resolve_mode()
        self._last_recolor = _time.monotonic()
        self._pending_since = None
        self.recolor_count += 1
        def window_done(window) -> None:              # this window is restyled: sweep its new picture in
            finish_sweep([layer for layer in layers if _alive_child_of(layer, window)])

        self._batched_apply(lambda: (self.theme_changed.emit(self._resolved), self._update_skywash()),
                            window_done=window_done)

    def _batched_apply(self, done, window_done=None) -> None:
        """Palette now, then window by window: the window in use first (stylesheet, then its plots), its
        colour sweep starts at once; the other windows wait behind their old picture until that sweep has
        played (v1.0.11: restyling them during it froze the animation), then follow one per step.
        Each step is timed against the 8 ms frame budget (recolor_batches_ms)."""
        import time as _time
        from PySide6.QtCore import QTimer

        from app.solara.transition import DURATION_MS

        started = _time.perf_counter()
        self._apply_palette_only()
        self.recolor_batches_ms.append((_time.perf_counter() - started) * 1000.0)
        active = self.app.activeWindow()
        windows = [w for w in self.app.topLevelWidgets() if w.isVisible()]
        windows.sort(key=lambda w: w is not active)
        themed = [w for w in tuple(self._themed_widgets)]

        def owner(widget):
            try:
                return widget.window()
            except RuntimeError:
                return None

        steps = []
        for index, window in enumerate(windows):
            steps.append(("window", window))
            mine = [w for w in themed if owner(w) is window]
            steps += [("widgets", mine[i:i + 60]) for i in range(0, len(mine), 60)]
            steps.append(("finish", window))
            if index == 0 and len(windows) > 1:
                steps.append(("wait", DURATION_MS + 80))
        rest = [w for w in themed if owner(w) not in windows]
        steps += [("widgets", rest[i:i + 60]) for i in range(0, len(rest), 60)]

        def run(index: int = 0) -> None:
            if index >= len(steps):
                done()
                return
            begin = _time.perf_counter()
            kind, item = steps[index]
            delay = 0
            try:
                if kind == "window":
                    self._apply_window_style(item)
                elif kind == "widgets":
                    for widget in item:
                        try:
                            if widget.isVisible():
                                self._apply_widget(widget)
                        except RuntimeError:
                            self._themed_widgets.discard(widget)
                elif kind == "finish":
                    if window_done is not None:
                        window_done(item)
                else:
                    delay = int(item)
            except RuntimeError:
                pass
            if kind != "wait":
                self.recolor_batches_ms.append((_time.perf_counter() - begin) * 1000.0)
            QTimer.singleShot(delay, lambda: run(index + 1))

        run()

    def _on_sample(self, state) -> None:
        """A new light sample in Solar Cycle: recolour only for a visible change (spec 8)."""
        if self._mode != "solar":
            return
        if not _visible_change(self._applied_palette, state.palette):
            return
        if self._light.simulated_hour is not None:   # the test window: show it at once
            self.recolor(state.palette)
            return
        import time as _time

        if self._pending_since is None:
            self._pending_since = _time.monotonic()
        if not self._recolor_check.isActive():
            self._recolor_check.start()

    def _check_pending(self) -> None:
        import time as _time

        if self._pending_since is None or self._mode != "solar":
            self._recolor_check.stop()
            return
        now = _time.monotonic()
        if now - self._last_recolor < 600:            # at least 10 minutes apart
            return
        if now - self._last_input >= 15 or now - self._pending_since >= 45 * 60:
            self._recolor_check.stop()
            self.recolor(self._light.state.palette)

    def _update_skywash(self) -> None:
        from app.solara.skywash import SkyWash

        for window in self.app.topLevelWidgets():
            skies = window.findChildren(SkyWash)
            if not skies and not self._glass and window.isVisible() and window.inherits("QMainWindow") \
                    and not window.property("solaraNoSky"):
                SkyWash(window)                            # windows opened while glass was on
                continue
            for sky in skies:
                sky.setVisible(not self._glass)
        from app.gui.backdrop import refresh_all

        refresh_all()                                      # the glass background picture shows in glass only

    # -- Solara light intensity, glass quality, scroll bars (Settings › Appearance) --------------
    def set_solara_density(self, density: str) -> None:
        self.store.set_solara_density(density)
        self._light.set_density(density)

    def set_glass_quality(self, quality: str) -> None:
        self.store.set_glass_quality(quality)
        self.glass_material_changed.emit(*self._glass_material, True)     # glass hosts refresh
        for window in self.app.topLevelWidgets():
            if window.isVisible():
                window.update()

    def set_scrollbar_fade(self, fade: bool) -> None:
        self.store.set_scrollbar_fade(fade)
        from PySide6.QtWidgets import QAbstractScrollArea, QScrollBar

        for widget in self.app.allWidgets():                 # transient or permanent scroll bars
            if isinstance(widget, (QAbstractScrollArea, QScrollBar)):
                QApplication.sendEvent(widget, QEvent(QEvent.Type.StyleChange))
                widget.updateGeometry()

    def set_scientific_plot_appearance(self, appearance: str) -> None:
        appearance = {"dark": "theme"}.get(appearance, appearance)
        if appearance not in {"white", "theme"}:
            raise ValueError(f"Unsupported scientific plot appearance: {appearance}")
        if appearance == self._plot_appearance:
            return
        self.store.set_scientific_plot_appearance(appearance)
        self._plot_appearance = appearance
        self._apply_plot_appearance()
        self.scientific_plot_appearance_changed.emit(appearance)

    def set_export_plot_background(self, appearance: str) -> None:
        appearance = {"dark": "theme"}.get(appearance, appearance)
        if appearance not in {"white", "theme"}:
            raise ValueError(f"Unsupported export plot background: {appearance}")
        if appearance == self._export_plot_background:
            return
        self.store.set_export_plot_background(appearance)
        self._export_plot_background = appearance
        self.export_plot_background_changed.emit(appearance)

    def _resolve_mode(self) -> str:
        """light / dark of the surfaces now (icons and plots use it); Solara never asks the OS,
        Off resolves like the original Follow System."""
        if self._mode == "light":
            return "light"
        if self._mode == "dark":
            return "dark"
        if self._glass:
            return self._resolve_system_mode()
        return "dark" if self._applied_palette.dark else "light"

    def _resolve_system_mode(self) -> str:
        try:
            scheme = self.app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
        except (AttributeError, RuntimeError):
            pass
        windows_scheme = _windows_app_color_scheme()
        if windows_scheme is not None:
            return windows_scheme
        return "dark" if self._initial_system_dark else "light"

    def _system_scheme_changed(self, *_args) -> None:
        if self._mode == "system":                 # Solara follows natural time; only glass asks the OS
            self._resolve_and_apply()

    def _resolve_and_apply(self) -> None:
        resolved = self._resolve_mode()
        if resolved == self._resolved:
            return
        self._resolved = resolved
        self._apply_theme()
        self.theme_changed.emit(resolved)

    def _apply_theme(self) -> None:
        global _THEME_APPLICATION_ACTIVE
        if self._applying_show_event or _THEME_APPLICATION_ACTIVE:
            return
        _THEME_APPLICATION_ACTIVE = True
        self._applying_show_event = True
        try:
            self._apply_theme_contents()
        finally:
            self._applying_show_event = False
            _THEME_APPLICATION_ACTIVE = False

    def _apply_theme_contents(self) -> None:
        self._apply_palette_only()
        for window in self.app.topLevelWidgets():
            if window.isVisible():
                self._apply_window_style(window)
        for widget in tuple(self._themed_widgets):
            try:
                if widget.isVisible():
                    self._apply_widget(widget)
            except RuntimeError:
                self._themed_widgets.discard(widget)

    def _apply_palette_only(self) -> None:
        colors = self.colors
        palette = QPalette(self.app.palette())
        roles = {
            QPalette.ColorRole.Window: colors.window,
            QPalette.ColorRole.WindowText: colors.text,
            QPalette.ColorRole.Base: colors.input,
            QPalette.ColorRole.AlternateBase: colors.alternate,
            QPalette.ColorRole.ToolTipBase: colors.panel,
            QPalette.ColorRole.ToolTipText: colors.text,
            QPalette.ColorRole.Text: colors.text,
            QPalette.ColorRole.Button: colors.control,
            QPalette.ColorRole.ButtonText: colors.text,
            QPalette.ColorRole.Highlight: colors.selected,
            QPalette.ColorRole.HighlightedText: colors.text,
            QPalette.ColorRole.Link: colors.accent,
            QPalette.ColorRole.PlaceholderText: colors.secondary,
        }
        for role, color in roles.items():
            palette.setColor(role, QColor(color))
        disabled = colors.secondary if self._glass else self._applied_palette.faint
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(disabled))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(disabled))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(disabled))
        if self.app.palette() != palette:
            self.app.setPalette(palette)

    def _apply_widget(self, widget: QWidget) -> None:
        if widget.isWindow():
            self._apply_window_style(widget)
            if not self._glass and widget.inherits("QMainWindow") and not widget.property("solaraNoSky"):
                from app.solara.skywash import SkyWash

                if widget.findChild(SkyWash, "solaraSkyWash") is None:
                    SkyWash(widget)
            if widget.inherits("QMainWindow"):
                from app.gui.backdrop import ensure_layer

                ensure_layer(widget)                   # v1.0.11: the glass background picture, if one is set
        apply_theme = getattr(widget, "apply_lablog_theme", None)
        if callable(apply_theme):
            apply_theme(self.colors)
        apply_plot_appearance = getattr(widget, "apply_scientific_plot_appearance", None)
        if callable(apply_plot_appearance):
            apply_plot_appearance(self.plot_colors)
        _theme_pyqtgraph_widget(widget, self.plot_colors)
        _theme_matplotlib_figure(widget, self.plot_colors)
        if callable(apply_theme) or callable(getattr(widget, "getPlotItem", None)) or any(
            hasattr(getattr(widget, name, None), "get_axes") for name in ("figure", "fig")
        ) or callable(apply_plot_appearance):
            self._themed_widgets.add(widget)

    def _apply_window_style(self, widget: QWidget) -> None:
        stylesheet = _stylesheet(self.colors) if self._glass else _solara_stylesheet(self.colors)
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)

    def _apply_plot_appearance(self) -> None:
        for widget in tuple(self._themed_widgets):
            try:
                if widget.isVisible():
                    apply = getattr(widget, "apply_scientific_plot_appearance", None)
                    if callable(apply):
                        apply(self.plot_colors)
                    _theme_pyqtgraph_widget(widget, self.plot_colors)
                    _theme_matplotlib_figure(widget, self.plot_colors)
            except RuntimeError:
                self._themed_widgets.discard(widget)

    def eventFilter(self, watched: QObject, event) -> bool:  # noqa: N802 - Qt API spelling
        global _THEME_APPLICATION_ACTIVE
        # Every event of the application passes here: leave at once unless it is one of
        # the four kinds this filter handles (this runs tens of thousands of times).
        kind = event.type()
        if kind not in _THEME_EVENTS or self._applying_show_event or _THEME_APPLICATION_ACTIVE:
            return False
        # Qt reports Unknown on some Windows configurations; the OS still
        # sends ThemeChange, so re-resolve Follow System from it.
        if kind in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            import time as _time

            self._last_input = _time.monotonic()      # recolouring waits for 15 s without input
            if kind == QEvent.Type.Wheel:
                return False
        if (kind == QEvent.Type.ThemeChange and self._mode == "system"
                and (watched is self.app or (isinstance(watched, QWidget) and watched.isWindow()))):
            self._resolve_and_apply()
            return False
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress) and isinstance(watched, QComboBox):
            _fit_combo_popup(watched)
        if kind == QEvent.Type.Show and isinstance(watched, QWidget):
            _THEME_APPLICATION_ACTIVE = True
            self._applying_show_event = True
            try:
                self._apply_widget(watched)
            finally:
                self._applying_show_event = False
                _THEME_APPLICATION_ACTIVE = False
        return False


def _alive_child_of(layer, window) -> bool:
    try:
        return layer.parentWidget() is window
    except RuntimeError:
        return False


def _visible_change(applied, candidate) -> bool:
    """Spec 8: any RGB channel of bg, surface, ink or accent moved by 24/255, or bg crossed dark/light."""
    if applied is None:
        return True
    if applied.dark != candidate.dark:
        return True
    for name in ("bg", "surface", "ink", "accent"):
        a, b = getattr(applied, name).lstrip("#"), getattr(candidate, name).lstrip("#")
        if any(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) >= 24 for i in (0, 2, 4)):
            return True
    return False


_DEFAULT_MANAGER: ThemeManager | None = None
_THEME_EVENTS = frozenset({QEvent.Type.ThemeChange, QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress,
                           QEvent.Type.Wheel,
                           QEvent.Type.Show})


def _fit_combo_popup(combo: QComboBox) -> None:
    """Make the popup list at least as wide as its longest entry.

    Narrow sidebar combos otherwise clipped entries such as "3D Surface".
    """
    view = combo.view()
    if view is None or combo.count() == 0:
        return
    content = view.sizeHintForColumn(0)
    if content <= 0:
        return
    extra = 2 * view.frameWidth() + view.verticalScrollBar().sizeHint().width() + 12
    view.setMinimumWidth(max(combo.width(), content + extra))


def initialize_theme(app: QApplication, store: SettingsStore) -> ThemeManager:
    global _DEFAULT_MANAGER
    if _DEFAULT_MANAGER is not None:
        _DEFAULT_MANAGER.detach()
        _DEFAULT_MANAGER.deleteLater()
    _DEFAULT_MANAGER = ThemeManager(app, store, app)
    from app.gui.app_icon import apply_app_icon

    apply_app_icon(store)                     # every process: main, 3D, Figure Builder
    return _DEFAULT_MANAGER


def get_theme_manager(app: QApplication | None = None, store: SettingsStore | None = None) -> ThemeManager | None:
    global _DEFAULT_MANAGER
    if _DEFAULT_MANAGER is None:
        app = app or QApplication.instance()
        if app is not None:
            if store is None:
                from app.localization import get_localization_manager

                store = get_localization_manager().store
            _DEFAULT_MANAGER = ThemeManager(app, store, app)
    return _DEFAULT_MANAGER


def current_theme_colors() -> ThemeColors:
    app = QApplication.instance()
    manager = ThemeManager._active_managers.get(app) if app is not None else None
    manager = manager or _DEFAULT_MANAGER
    return manager.colors if manager is not None else LIGHT


def _windows_app_color_scheme() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
    except (ImportError, OSError):
        return None
    return "light" if value else "dark"


_GLYPHS = {
    "branch_closed": '<path d="M4.5 2.5 L8 6 L4.5 9.5"/>',
    "branch_open": '<path d="M2.5 4.5 L6 8 L9.5 4.5"/>',
    "spin_up": '<path d="M2.5 7.5 L6 4 L9.5 7.5"/>',
    "spin_down": '<path d="M2.5 4.5 L6 8 L9.5 4.5"/>',
}


def _glyph_url(kind: str, color: str) -> str:
    """Stylesheet url() for a small arrow drawn in ``color`` (palette ARROW).

    Generated on demand (cached by color) so a changed palette recolors the
    tree and spin-box arrows without editing icon files.
    """
    import tempfile

    folder = Path(tempfile.gettempdir()) / "lablogviewer-glyphs"
    path = folder / f"{kind}_{color.lstrip('#').lower()}.svg"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<g fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" '
            f'stroke-linejoin="round">{_GLYPHS[kind]}</g></svg>', encoding="utf-8")
    return path.as_posix()


def _branch_rules(colors: ThemeColors) -> str:
    """Explicit tree expand/collapse arrows.

    With the application stylesheet active, the native macOS branch arrows are
    drawn in a color that disappears on the Light theme, so every tree view
    gets theme-colored chevrons.
    """
    arrow = ARROW["dark" if QColor(colors.window).lightness() < 128 else "light"]
    closed = _glyph_url("branch_closed", arrow)
    opened = _glyph_url("branch_open", arrow)
    return f"""
        QTreeView::branch {{ background: transparent; border-image: none; }}
        QTreeView::branch:has-children:!has-siblings:closed,
        QTreeView::branch:closed:has-children:has-siblings {{ image: url("{closed}"); }}
        QTreeView::branch:open:has-children:!has-siblings,
        QTreeView::branch:open:has-children:has-siblings {{ image: url("{opened}"); }}
    """


def _spin_rules(colors: ThemeColors) -> str:
    """Visible spin-box step buttons in both themes.

    Styling QSpinBox borders makes Qt draw the step buttons itself, and the
    default arrows vanished on Light and Dark alike.
    """
    arrow = ARROW["dark" if QColor(colors.window).lightness() < 128 else "light"]
    up = _glyph_url("spin_up", arrow)
    down = _glyph_url("spin_down", arrow)
    return f"""
        QAbstractSpinBox {{ padding-right: 15px; }}
        QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
            subcontrol-origin: border; width: 14px; background: transparent;
            border-left: 1px solid {colors.border}; }}
        QAbstractSpinBox::up-button {{ subcontrol-position: top right;
            border-bottom: 1px solid {colors.border}; }}
        QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; }}
        QAbstractSpinBox::up-arrow {{ image: url("{up}"); width: 9px; height: 9px; }}
        QAbstractSpinBox::down-arrow {{ image: url("{down}"); width: 9px; height: 9px; }}
        QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off,
        QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: none; }}
    """


def _rgba(color: str, alpha: float) -> str:
    value = QColor(color)
    return f"rgba({value.red()}, {value.green()}, {value.blue()}, {round(alpha * 255)})"


def _g3_rules(colors: ThemeColors) -> str:
    """v1.0.11 G3 corners (both looks): these surfaces keep every box metric but are transparent here;
    app/solara/frames.py paints their fill and border on G3 outlines underneath (and the menus,
    tooltips and drop-down lists as translucent windows with a G3 panel)."""
    clear = "transparent"
    return f"""
        *[g3Kind="view"], *[g3Kind="area"] {{ background-color: {clear}; border: 1px solid {clear}; }}
        QGroupBox[g3Kind="group"] {{ background-color: {clear}; border: 1px solid {clear}; border-radius: 0px; }}
        QTabWidget[g3Kind="tabs"]::pane {{ background-color: {clear}; border: 1px solid {clear}; }}
        QLabel#formulaPreview[g3Kind="label"] {{ background-color: {clear}; border: 1px solid {clear}; }}
        QMenu {{ background-color: {clear}; border: 1px solid {clear}; padding: 4px; }}
        QMenu::item:selected {{ background-color: {clear}; }}
        QToolTip {{ color: {colors.text}; background-color: {clear}; border: 1px solid {clear}; padding: 2px 4px; }}
        *[g3Kind="popup"] {{ background-color: {clear}; border: 0px; }}
        QComboBox QAbstractItemView {{ background-color: {clear}; border: 0px; outline: 0px;
            selection-background-color: {colors.selected}; selection-color: {colors.text}; }}
    """


def _glass_button_rules(colors: ThemeColors) -> str:
    """Liquid-glass push / tool buttons: the box metrics only. Since v1.0.11 the glass body (specular
    top rim, split body gradient, soft edge, accent states) is painted on a G3 outline by
    app/solara/frames.py (paint_glass_control); the stylesheet keeps the text colours and sizes."""
    clear = "transparent"
    return f"""
        QPushButton, QToolButton {{ color: {colors.text}; background-color: {clear};
            border: 1px solid {clear}; border-radius: 10px; padding: 3px 12px; min-height: 18px; }}
        QPushButton:hover, QToolButton:hover, QPushButton:pressed, QToolButton:pressed,
        QPushButton:checked, QPushButton:checked:hover, QToolButton:checked, QToolButton:checked:hover {{
            background-color: {clear}; border: 1px solid {clear}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {colors.secondary}; background-color: {clear};
            border-color: {clear}; }}
        QToolButton {{ padding: 2px 6px; min-height: 16px; }}
        QPushButton:focus, QToolButton:focus {{ outline: none; }}
        QPushButton:default {{ border-color: {clear}; }}
    """


def _capsule_button_rules(colors: ThemeColors) -> str:
    """Buttons inside glass capsules: round hover lenses, painted by app/solara/frames.py (metrics here)."""
    hosts = ("QWidget#browserGlassToolbar QToolButton", "QToolBar#viewerApplicationToolbar QToolButton",
             "QToolBar#threeDToolbar QToolButton")
    def select(state: str = "") -> str:
        return ", ".join(f"{host}{state}" for host in hosts)
    radius = TOOLBAR_ICON_SIZE // 2 + 4
    return f"""
        {select()} {{ background-color: transparent; border: 1px solid transparent;
            border-radius: {radius}px; padding: 3px; }}
        {select(":hover")}, {select(":pressed")}, {select(":checked")}, {select(":checked:hover")},
        {select(":disabled")} {{ background-color: transparent; border: 1px solid transparent; }}
    """


def _stylesheet(colors: ThemeColors) -> str:
    return _glass_button_rules(colors) + _branch_rules(colors) + _spin_rules(colors) + f"""
        QWidget {{ color: {colors.text}; }}
        QMainWindow, QDialog, QMenuBar, QStatusBar {{ background-color: {colors.window}; }}
        QToolBar {{ background-color: {colors.alternate}; border: 0; }}
        QGroupBox {{ color: {colors.text}; background-color: {colors.panel};
            border: 1px solid {colors.border}; margin-top: 8px; }}
        QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left;
            left: 6px; padding: 0 3px; color: {colors.secondary}; }}
        QTreeWidget, QTableWidget, QListWidget, QPlainTextEdit, QTextEdit {{
            color: {colors.text}; background-color: {colors.input};
            selection-background-color: {colors.selected};
            selection-color: {colors.text}; border: 1px solid {colors.border};
        }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            color: {colors.text}; background-color: transparent;
            selection-background-color: {colors.selected};
            selection-color: {colors.text}; border: 1px solid transparent;
        }}
        QHeaderView::section {{ color: {colors.text}; background-color: {colors.alternate};
            border: 1px solid {colors.border}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 1px solid transparent; }}
        QTabWidget::pane {{ background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QTabBar::tab {{ color: {colors.secondary}; background-color: transparent;
            border: 1px solid transparent; border-bottom: 2px solid transparent;
            padding: 4px 12px; }}
        QTabBar::tab:selected {{ color: {colors.text}; background-color: transparent;
            border-bottom: 2px solid transparent; }}
        QSplitter::handle {{ background-color: transparent; }}
        QMenu {{ color: {colors.text}; background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QMenu::item:selected {{ background-color: {colors.selected}; }}
        QToolTip {{ color: {colors.text}; background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QToolButton::menu-indicator {{ image: none; width: 0px; }}
        QToolBar QToolButton, QToolButton[lvFlat="true"] {{ background-color: transparent;
            border: 1px solid transparent; border-radius: 6px; padding: 3px; }}
        QToolBar QToolButton:hover, QToolButton[lvFlat="true"]:hover,
        QToolBar QToolButton:pressed, QToolButton[lvFlat="true"]:pressed,
        QToolBar QToolButton:checked, QToolButton[lvFlat="true"]:checked,
        QToolBar QToolButton:checked:hover, QToolButton[lvFlat="true"]:checked:hover {{
            background-color: transparent; border: 1px solid transparent; }}
        QToolBar QToolButton:disabled, QToolButton[lvFlat="true"]:disabled {{
            background-color: transparent; border: 1px solid transparent; }}
        QLabel#formulaPreview {{ color: {colors.secondary}; background-color: {colors.alternate};
            border: 1px solid {colors.border}; padding: 2px 4px; }}
        QLabel#glassDialLabel {{ color: {colors.secondary}; background: transparent; font-size: 11px; }}
        QToolButton#appearanceToggle {{ background-color: {colors.control};
            border: 1px solid {colors.border}; border-radius: {APPEARANCE_BUTTON_SIZE // 2}px; }}
        QToolButton#appearanceToggle:hover {{ border: 1px solid {colors.accent}; }}
        QToolButton#appearanceToggle:pressed {{ background-color: {colors.selected}; }}
        QTabBar#yigAnalysisTabs::tab {{ padding: 10px 14px; }}
        QToolButton#annotationToggleLarge {{ background-color: {colors.control};
            border: 1px solid {colors.border}; border-radius: 17px; padding: 4px; }}
        QToolButton#annotationToggleLarge:hover {{ border: 1px solid {colors.accent}; }}
        QToolButton#annotationToggleLarge:checked {{ background-color: {colors.selected};
            border: 1px solid {colors.accent}; }}
    """ + _capsule_button_rules(colors) + _g3_rules(colors)


def _solara_stylesheet(colors: ThemeColors) -> str:
    """The original stylesheet's box model (padding, borders, radii, minimum sizes) with Solara colours.

    Controls whose surface Solara paints underneath (buttons, fields, combo and spin boxes,
    tabs, toolbar buttons) keep every size but get transparent fills and borders, so the
    layout is exactly the original one."""
    clear = "transparent"
    from app.solara.light import on_accent

    on_primary = on_accent(colors.accent, colors.window, colors.text)   # 1.1.2: label on the accent button
    buttons = f"""
        QPushButton, QToolButton {{ color: {colors.text}; background-color: {clear};
            border: 1px solid {clear}; border-radius: 10px; padding: 3px 12px; min-height: 18px; }}
        QPushButton:hover, QToolButton:hover, QPushButton:pressed, QToolButton:pressed,
        QPushButton:checked, QPushButton:checked:hover, QToolButton:checked, QToolButton:checked:hover {{
            background-color: {clear}; border: 1px solid {clear}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {colors.secondary}; background-color: {clear};
            border-color: {clear}; }}
        QToolButton {{ padding: 2px 6px; min-height: 16px; }}
        QPushButton:focus, QToolButton:focus {{ outline: none; }}
        QPushButton:default {{ border-color: {clear}; }}
        QPushButton:default:enabled, QPushButton[primary="true"]:enabled {{ color: {on_primary}; }}
    """
    arrow = ARROW["dark" if QColor(colors.window).lightness() < 128 else "light"]
    up, down = _glyph_url("spin_up", arrow), _glyph_url("spin_down", arrow)
    spins = f"""
        QAbstractSpinBox {{ padding-right: 15px; }}
        QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
            subcontrol-origin: border; width: 14px; background: transparent; border-left: 1px solid {clear}; }}
        QAbstractSpinBox::up-button {{ subcontrol-position: top right; border-bottom: 1px solid {clear}; }}
        QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; }}
        QAbstractSpinBox::up-arrow {{ image: url("{up}"); width: 9px; height: 9px; }}
        QAbstractSpinBox::down-arrow {{ image: url("{down}"); width: 9px; height: 9px; }}
        QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off,
        QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: none; }}
    """
    hosts = ("QWidget#browserGlassToolbar QToolButton", "QToolBar#viewerApplicationToolbar QToolButton",
             "QToolBar#threeDToolbar QToolButton")
    radius = TOOLBAR_ICON_SIZE // 2 + 4
    capsule = ", ".join(hosts)
    capsule_states = ", ".join(f"{h}{s}" for h in hosts for s in (":hover", ":pressed", ":checked", ":checked:hover",
                                                                  ":disabled"))
    return buttons + _branch_rules(colors) + spins + f"""
        QWidget {{ color: {colors.text}; }}
        QAbstractSpinBox:disabled, QComboBox:disabled, QLineEdit:disabled, QTextEdit:disabled,
        QPlainTextEdit:disabled, QCheckBox:disabled, QRadioButton:disabled {{ color: {colors.secondary}; }}
        QMainWindow, QDialog, QMenuBar, QStatusBar {{ background-color: {colors.window}; }}
        QToolBar {{ background-color: {colors.alternate}; border: 0; }}
        QGroupBox {{ color: {colors.text}; background-color: {colors.panel};
            border: 1px solid {colors.border}; margin-top: 8px; border-radius: 6px; }}
        QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left;
            left: 6px; padding: 0 3px; color: {colors.secondary}; }}
        QTreeWidget, QTableWidget, QListWidget, QPlainTextEdit, QTextEdit {{
            color: {colors.text}; background-color: {colors.input};
            selection-background-color: {colors.selected};
            selection-color: {colors.text}; border: 1px solid {colors.border};
        }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            color: {colors.text}; background-color: {clear};
            selection-background-color: {colors.selected};
            selection-color: {colors.text}; border: 1px solid {clear};
        }}
        QHeaderView::section {{ color: {colors.text}; background-color: {colors.alternate};
            border: 1px solid {colors.border}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {clear}; }}
        QTabWidget::pane {{ background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QTabBar::tab {{ color: {colors.secondary}; background-color: {clear};
            border: 1px solid {clear}; border-bottom: 2px solid {clear}; padding: 4px 12px; }}
        QTabBar::tab:selected {{ color: {colors.text}; background-color: {clear};
            border-bottom: 2px solid {clear}; }}
        QSplitter::handle {{ background-color: transparent; }}
        QMenu {{ color: {colors.text}; background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QMenu::item:selected {{ background-color: {colors.selected}; }}
        QToolTip {{ color: {colors.text}; background-color: {colors.panel}; border: 1px solid {colors.border}; }}
        QToolButton::menu-indicator {{ image: none; width: 0px; }}
        QToolBar QToolButton, QToolButton[lvFlat="true"] {{ background-color: {clear};
            border: 1px solid {clear}; border-radius: 6px; padding: 3px; }}
        QToolBar QToolButton:hover, QToolButton[lvFlat="true"]:hover,
        QToolBar QToolButton:pressed, QToolButton[lvFlat="true"]:pressed,
        QToolBar QToolButton:checked, QToolButton[lvFlat="true"]:checked,
        QToolBar QToolButton:checked:hover, QToolButton[lvFlat="true"]:checked:hover,
        QToolBar QToolButton:disabled, QToolButton[lvFlat="true"]:disabled {{
            background-color: {clear}; border: 1px solid {clear}; }}
        QLabel#formulaPreview {{ color: {colors.secondary}; background-color: {colors.alternate};
            border: 1px solid {colors.border}; padding: 2px 4px; }}
        QLabel#glassDialLabel {{ color: {colors.secondary}; background: transparent; font-size: 11px; }}
        QToolButton#appearanceToggle {{ background-color: {clear};
            border: 1px solid {clear}; border-radius: {APPEARANCE_BUTTON_SIZE // 2}px; }}
        QTabBar#yigAnalysisTabs::tab {{ padding: 10px 14px; }}
        QToolButton#annotationToggleLarge {{ background-color: {clear};
            border: 1px solid {clear}; border-radius: 17px; padding: 4px; }}
        {capsule} {{ background-color: {clear}; border: 1px solid {clear};
            border-radius: {radius}px; padding: 3px; }}
        {capsule_states} {{ background-color: {clear}; border: 1px solid {clear}; }}
    """ + _g3_rules(colors)


FOREGROUND_LINE_GID = "lablog-foreground"
SECONDARY_LINE_GID = "lablog-secondary"   # neutral guide lines (centre, noise, zero): the theme's secondary colour


def _theme_matplotlib_figure(widget: QWidget, colors: ScientificPlotColors) -> None:
    for name in ("figure", "fig"):
        figure = getattr(widget, name, None)
        if figure is None or not hasattr(figure, "get_axes"):
            continue
        figure.set_facecolor(colors.plot_background)
        for axis in figure.get_axes():
            axis.set_facecolor(colors.plot_panel)
            axis.tick_params(axis="both", colors=colors.text)
            axis.xaxis.label.set_color(colors.text)
            axis.yaxis.label.set_color(colors.text)
            axis.title.set_color(colors.text)
            for spine in axis.spines.values():
                spine.set_color(colors.border)
            for label in (*axis.get_xticklabels(), *axis.get_yticklabels()):
                label.set_color(colors.text)
            for line in (*axis.get_xgridlines(), *axis.get_ygridlines()):
                if line.get_visible():
                    line.set_color(colors.border)
                    line.set_alpha(0.45)
            # Neutral data lines (e.g. Residual) follow the text color so they
            # stay visible on dark plot backgrounds; colored data lines keep their hue
            # but are lightened / darkened when they would not stand out (contrast < 3).
            for line in axis.get_lines():
                if line.get_gid() == FOREGROUND_LINE_GID:
                    line.set_color(colors.text)
                    continue
                if line.get_gid() == SECONDARY_LINE_GID:
                    continue                                  # recolour_guide_lines below
                _readable_line(line, colors.plot_panel)
            recolour_guide_lines(axis, colors.secondary)
            legend = axis.get_legend()
            if legend is not None:
                legend.get_frame().set_facecolor(colors.plot_panel)
                legend.get_frame().set_edgecolor(colors.border)
                for label in legend.get_texts():
                    label.set_color(colors.text)
        # Figure-level titles (fig.suptitle, e.g. the EP "Quartic test" title) follow the text colour too.
        for name in ("_suptitle", "_supxlabel", "_supylabel"):
            text = getattr(figure, name, None)
            if text is not None and hasattr(text, "set_color"):
                text.set_color(colors.text)
        canvas = getattr(widget, "canvas", None)
        if canvas is None and getattr(figure, "canvas", None) is widget:
            canvas = widget              # the widget is the matplotlib canvas itself: redraw it (v1.1.0)
        if canvas is not None and hasattr(canvas, "draw_idle"):
            canvas.draw_idle()


def recolour_guide_lines(axis, color: str) -> None:
    """Neutral guide lines (gid SECONDARY_LINE_GID: centre, noise floor, zero …) take the theme's secondary
    colour instead of a fixed grey that turns near-black on light plots; their legend entries follow (v1.1.0)."""
    labels = set()
    for line in axis.get_lines():
        if line.get_gid() == SECONDARY_LINE_GID:
            line.set_color(color)
            line.set_markeredgecolor(color)
            labels.add(line.get_label())
    legend = axis.get_legend()
    if legend is None or not labels:
        return
    handles = getattr(legend, "legend_handles", None) or getattr(legend, "legendHandles", [])
    for handle, text in zip(handles, legend.get_texts()):
        if text.get_text() in labels and hasattr(handle, "set_color"):
            handle.set_color(color)
            if hasattr(handle, "set_markeredgecolor"):
                handle.set_markeredgecolor(color)


def _readable_line(line, background: str) -> None:
    """Keep a coloured matplotlib line readable on ``background``; its own colour is remembered."""
    from matplotlib.colors import to_hex, to_rgb

    from app.core.trace_overlay import readable_on

    try:
        base = getattr(line, "_lablog_base_color", None)
        if base is None:
            base = to_hex(line.get_color())
            line._lablog_base_color = base
        rgb = tuple(round(c * 255) for c in to_rgb(base))
        line.set_color("#%02x%02x%02x" % readable_on(rgb, background))
    except (ValueError, TypeError):
        pass


def _theme_pyqtgraph_widget(widget: QWidget, colors: ScientificPlotColors) -> None:
    get_plot_item = getattr(widget, "getPlotItem", None)
    if not callable(get_plot_item):
        return
    widget.setBackground(colors.plot_background)
    plot_item = get_plot_item()
    for axis in plot_item.axes.values():
        axis_item = axis["item"]
        axis_item.setPen(colors.secondary)
        axis_item.setTextPen(colors.text)
        axis_item.setGrid(75)
        label = getattr(axis_item, "label", None)
        if label is not None and hasattr(label, "setColor"):
            label.setColor(colors.text)
    widget.update()
