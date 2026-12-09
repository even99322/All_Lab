"""Solara test window (spec v0.6 section 9) — run with ``python main.py --solara-lab``.

One real window with the program's kind of parts: a toolbar of grouped tool
buttons with the particle switch and its period name, buttons in every state,
wells, a segmented control, cards, a popup menu, scroll bars and a document
preview (a white page with a coloured chart and thumbnails, kept in its own
colours). The right column is for development only: a 24-hour time line, the
light's parameters, density, particle tuning and timings.
"""

from __future__ import annotations

import statistics

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
    QProgressBar, QPushButton, QRadioButton, QScrollArea, QSlider, QSpinBox, QTabBar, QVBoxLayout, QWidget,
)

from app.solara.engine import engine
from app.solara.light import PERIOD_NAMES
from app.solara.paint import paint_paper_shadow
from app.solara.particle_switch import LightSwitchPanel


class Page(QWidget):
    """A document page: white paper, dark text, a coloured chart. Never re-coloured."""

    def __init__(self, parent=None, thumbnail: bool = False):
        super().__init__(parent)
        self.setProperty("solaraDocument", True)
        self.thumbnail = thumbnail

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        s = w / 300.0
        p.setPen(QColor("#111111"))
        font = QFont(p.font())
        font.setPointSizeF(max(10.0 * s, 3.0))
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(18 * s, 12 * s, w, 20 * s), "S21 resonance — sample report")
        font.setBold(False)
        font.setPointSizeF(max(7.5 * s, 2.5))
        p.setFont(font)
        for i in range(4):
            p.fillRect(QRectF(18 * s, (40 + i * 9) * s, (230 - 30 * (i % 2)) * s, 3 * s), QColor("#3A3A3A"))
        chart = QRectF(18 * s, 90 * s, w - 36 * s, h * 0.42)
        p.setPen(QPen(QColor("#888888"), max(0.6 * s, 0.4)))
        p.drawRect(chart)
        colors = ("#D62728", "#1F77B4", "#2CA02C", "#FF7F0E", "#9467BD")
        bw = chart.width() / 12
        for i, c in enumerate(colors):
            bh = chart.height() * (0.25 + 0.14 * ((i * 7) % 5))
            p.fillRect(QRectF(chart.left() + bw * (1 + 2 * i), chart.bottom() - bh, bw, bh), QColor(c))
        pen = QPen(QColor("#111111"), max(1.4 * s, 0.6))
        p.setPen(pen)
        pts = [QPointF(chart.left() + chart.width() * k / 20, chart.top() + chart.height() * (0.5 + 0.35 *
                       ((k % 7) - 3) / 3 * (1 if k % 2 else -0.6))) for k in range(21)]
        p.drawPolyline(pts)
        p.end()


class Canvas(QWidget):
    """The canvas behind the pages: follows the light; paper shadows only outside the pages."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.page = Page(self)
        self.thumbs = [Page(self, thumbnail=True) for _ in range(3)]
        self.setMinimumSize(360, 420)

    def resizeEvent(self, event):  # noqa: N802
        w, h = self.width(), self.height()
        page_w = min(w - 120, int((h - 40) / 1.3))
        self.page.setGeometry(24, 20, page_w, int(page_w * 1.3))
        for i, thumb in enumerate(self.thumbs):
            thumb.setGeometry(page_w + 48, 20 + i * 100, 64, 83)
        super().resizeEvent(event)

    def paintEvent(self, _event):  # noqa: N802
        light = engine()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(light.palette.canvas))
        if light.active:
            paint_paper_shadow(p, QRectF(self.page.geometry()), light.state, light.density, 2.0)
            for thumb in self.thumbs:
                paint_paper_shadow(p, QRectF(thumb.geometry()), light.state, light.density, 1.5)
        p.end()


class SolaraTestWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Solara — test window")
        self.light = engine()
        from app.gui.glass import GlassToolBar
        from app.icons import icon

        toolbar = GlassToolBar("Lab", self)
        toolbar.setMovable(False)
        for group in (("open", "reload"), ("star", "tag", "filter", "back"), ("debackground",)):
            for name in group:
                action = QAction(icon(name), name.title(), self)
                action.setCheckable(name in ("star", "filter"))
                toolbar.addAction(action)
            toolbar.addSeparator()
        toolbar.actions()[3].setChecked(True)                       # a selected segment (star)
        spacer = QWidget()
        spacer.setProperty("glassSpacer", True)
        from PySide6.QtWidgets import QSizePolicy

        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        self.panel = LightSwitchPanel()
        self.switch = self.panel.switch
        toolbar.addWidget(self.panel)
        self.addToolBar(toolbar)
        self.toolbar = toolbar

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(14)

        controls = QVBoxLayout()
        controls.setSpacing(10)
        root.addLayout(controls, 3)
        buttons = QGroupBox("Buttons")
        row = QHBoxLayout(buttons)
        row.setContentsMargins(10, 18, 10, 10)
        self.plain = QPushButton("Normal")
        primary = QPushButton("Primary")
        primary.setDefault(True)
        toggle = QPushButton("Selected")
        toggle.setCheckable(True)
        toggle.setChecked(True)
        disabled = QPushButton("Disabled")
        disabled.setEnabled(False)
        self.menu_button = QPushButton("Menu…")
        self.menu = QMenu(self)
        for text in ("Open Database…", "Export Figure…", "Settings…"):
            self.menu.addAction(text)
        self.menu.addSeparator()
        self.menu.addAction("Quit")
        self.menu_button.setMenu(self.menu)
        for b in (self.plain, primary, toggle, disabled, self.menu_button):
            row.addWidget(b)
        row.addStretch(1)
        controls.addWidget(buttons)

        self.segments = QTabBar()
        for text in ("Files", "Library", "Style"):
            self.segments.addTab(text)
        self.segments.setDrawBase(True)
        controls.addWidget(self.segments)

        fields = QGroupBox("Wells")
        grid = QGridLayout(fields)
        grid.setContentsMargins(10, 18, 10, 10)
        grid.addWidget(QLabel("Text"), 0, 0)
        self.text = QLineEdit("Inset text field")
        grid.addWidget(self.text, 0, 1)
        grid.addWidget(QLabel("Choice"), 1, 0)
        combo = QComboBox()
        combo.addItems(["S11", "S21", "S31"])
        grid.addWidget(combo, 1, 1)
        grid.addWidget(QLabel("Number"), 2, 0)
        spin = QSpinBox()
        spin.setValue(42)
        grid.addWidget(spin, 2, 1)
        checks = QHBoxLayout()
        on = QCheckBox("On")
        on.setChecked(True)
        checks.addWidget(on)
        checks.addWidget(QCheckBox("Off"))
        r1, r2 = QRadioButton("One"), QRadioButton("Two")
        r1.setChecked(True)
        checks.addWidget(r1)
        checks.addWidget(r2)
        checks.addStretch(1)
        grid.addLayout(checks, 3, 1)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setValue(60)
        grid.addWidget(QLabel("Slider"), 4, 0)
        grid.addWidget(slider, 4, 1)
        progress = QProgressBar()
        progress.setValue(64)
        progress.setTextVisible(False)
        grid.addWidget(QLabel("Progress"), 5, 0)
        grid.addWidget(progress, 5, 1)
        controls.addWidget(fields)

        scroll = QScrollArea()
        scroll.setMinimumHeight(120)
        lines = QLabel("\n".join(f"Log entry {i:02d} — 150.{i:03d} mA, sweep 5.020–5.030 GHz" + "  ·" * 14
                                 for i in range(40)))
        lines.setMargin(8)
        scroll.setWidget(lines)
        controls.addWidget(scroll, 1)

        self.canvas = Canvas()
        root.addWidget(self.canvas, 3)

        # -- development column (test window only) --------------------------------------------------
        dev = QVBoxLayout()
        dev.setSpacing(6)
        root.addLayout(dev, 2)
        dev.addWidget(QLabel("<b>Time (24 h)</b>"))
        self.time_slider = QSlider(Qt.Orientation.Horizontal)
        self.time_slider.setRange(0, 24 * 60 - 1)
        self.time_slider.valueChanged.connect(self._simulate)
        dev.addWidget(self.time_slider)
        real = QPushButton("Back to real time")
        real.clicked.connect(self._real_time)
        dev.addWidget(real)
        modes = QHBoxLayout()
        for mode in ("moonlight", "solar", "daylight", "off"):
            b = QPushButton(mode.title())
            b.clicked.connect(lambda _c=False, m=mode: self._set_mode(m))
            modes.addWidget(b)
        dev.addLayout(modes)
        density = QComboBox()
        density.addItems(["minimal", "natural", "studio"])
        density.setCurrentText("natural")
        density.currentTextChanged.connect(self.light.set_density)
        dev.addWidget(density)
        self.readout = QLabel()
        self.readout.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dev.addWidget(self.readout)
        self.count = QSlider(Qt.Orientation.Horizontal)
        self.count.setRange(120, 800)
        self.count.setValue(self.switch.config.particles)
        self.count.valueChanged.connect(self.switch.set_particle_count)
        dev.addWidget(QLabel("Particles"))
        dev.addWidget(self.count)
        reduce = QCheckBox("Reduce motion (switch)")
        reduce.toggled.connect(lambda v: setattr(self.switch, "reduce_motion", v))
        dev.addWidget(reduce)
        self.perf = QLabel()
        self.perf.setWordWrap(True)
        dev.addWidget(self.perf)
        dev.addStretch(1)

        self.light.frame.connect(lambda _s: self._refresh())
        self.light.sample.connect(lambda _s: self._refresh())
        timer = QTimer(self)
        timer.setInterval(1000)
        timer.timeout.connect(self._refresh_perf)
        timer.start()
        self._refresh()
        self.resize(1440, 860)

    # -- development controls --------------------------------------------------------------------------
    def _set_mode(self, mode: str):
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        (manager.set_mode(mode) if manager is not None else self.light.set_mode(mode))

    def _simulate(self, minutes: int):
        if self.light.mode != "solar":
            self._set_mode("solar")
        self.light.simulate(minutes / 60.0)

    def _real_time(self):
        self.light.simulate(None)

    def _refresh(self):
        s = self.light.state
        zh, en = PERIOD_NAMES.get(s.period, ("", ""))
        h = int(s.hour)
        m = int(round((s.hour - h) * 60)) % 60
        pal = self.light.palette
        self.readout.setText(
            f"Mode: {self.light.mode}<br>Time: {h:02d}:{m:02d} ({zh} {en})<br>"
            f"Azimuth: {s.azimuth:+.1f}°<br>Elevation: {s.elevation:.1f}° (raw {s.raw_elevation:.1f}°)<br>"
            f"Power: {s.power:.2f}<br>Fade: {s.fade:.2f}<br>Rim: {s.rim:.2f}<br>"
            f"Light: {tuple(round(c) for c in s.light)}<br>Shadow: {tuple(round(c) for c in s.shadow)}<br>"
            f"Applied bg: {pal.bg}")

    def _refresh_perf(self):
        lines = []
        frames = self.switch.frame_ms[-120:]
        if frames:
            lines.append(f"Switch frame {statistics.mean(frames):.1f} ms avg / {max(frames):.1f} max")
        style = self.style()
        if getattr(style, "repaint_ms", None):
            lines.append(f"Light repaint request {statistics.mean(style.repaint_ms[-60:]):.2f} ms")
        from app.theme import get_theme_manager

        manager = get_theme_manager()
        if manager is not None and manager.recolor_batches_ms:
            batches = manager.recolor_batches_ms[-40:]
            lines.append(f"Recolour step {statistics.mean(batches):.1f} ms avg / {max(batches):.1f} max")
        self.perf.setText("<br>".join(lines))


ComponentLab = SolaraTestWindow


def run_lab(argv: list[str]) -> int:
    import sys

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    from app.localization import initialize_localization
    from app.theme import initialize_theme

    localizer = initialize_localization(app)
    initialize_theme(app, localizer.store)
    window = SolaraTestWindow()
    window.show()
    return app.exec()
