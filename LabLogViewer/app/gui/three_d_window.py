"""Independent 3D Surface analysis window opened from the Viewer's Analysis menu.

The window follows its Viewer's current Data (like YIG Mirror Analysis). It
hosts the Viewer's existing 3D control panel and 3D plot page, so every 3D
setting, the renderer and the per-Data view state keep one implementation.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QLabel, QMainWindow, QScrollArea, QSplitter, QToolButton, QWidget

from app.gui.glass import GlassToolBar
from app.gui.plot_interaction import PlotInteractionControls
from app.icons import make_icon_only
from app.theme import TOOLBAR_ICON_SIZE


class ThreeDAnalysisWindow(QMainWindow):
    closed = Signal()

    CONTROLS_WIDTH = 300

    def __init__(self, viewer, controls: QWidget, plot_page: QWidget):
        super().__init__(None)
        self.viewer = viewer
        self.setObjectName("threeDAnalysisWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.resize(1320, 860)

        toolbar = GlassToolBar("3D", self)
        toolbar.setObjectName("threeDToolbar")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(TOOLBAR_ICON_SIZE, TOOLBAR_ICON_SIZE))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        self.open_button = make_icon_only(QToolButton(), "open", "Open HDF5...", TOOLBAR_ICON_SIZE, flat=True)
        self.open_button.clicked.connect(self.open_hdf5)
        toolbar.addWidget(self.open_button)
        toolbar.addSeparator()
        self.copy_button = make_icon_only(QToolButton(), "copy", "Copy 3D Plot", TOOLBAR_ICON_SIZE, flat=True)
        self.copy_button.clicked.connect(viewer.copy_3d_plot)
        self.save_button = make_icon_only(QToolButton(), "save", "Save 3D Plot...", TOOLBAR_ICON_SIZE, flat=True)
        self.save_button.clicked.connect(viewer.save_3d_plot_dialog)
        toolbar.addWidget(self.copy_button)
        toolbar.addWidget(self.save_button)
        toolbar.addSeparator()
        # Pointer / Drag to Share, as in the Viewer (one plot: no pane scope).
        self.interaction_controls = PlotInteractionControls(toolbar)
        self.interaction_controls.scope_label.hide()
        self.interaction_controls.scope_combo.hide()
        self.interaction_controls.set_share_mode(viewer._three_d_share_mode)
        self.interaction_controls.mode_changed.connect(self.set_share_mode)
        toolbar.addWidget(self.interaction_controls)
        toolbar.addSeparator()
        self.export_style_label = QLabel()
        self.export_style_label.setObjectName("threeDExportStyle")
        toolbar.addWidget(self.export_style_label)
        from app.gui.annotation import AnnotationSession, lock_widgets, make_annotation_button, toolbar_stretch
        toolbar.addWidget(toolbar_stretch())
        self.annotation_button = make_annotation_button(TOOLBAR_ICON_SIZE)
        toolbar.addWidget(self.annotation_button)
        self.refresh_export_style()

        self.controls_scroll = QScrollArea()
        self.controls_scroll.setWidgetResizable(True)
        self.controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.controls_scroll.setWidget(controls)
        self.controls_scroll.setMinimumWidth(240)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.controls_scroll)
        self.splitter.addWidget(plot_page)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([self.CONTROLS_WIDTH, 1000])
        self.setCentralWidget(self.splitter)
        self._plot_page = plot_page
        self._portrait = False
        self._portrait_override: bool | None = None
        self._landscape_sizes = None
        self._portrait_user_sized = False
        self.splitter.splitterMoved.connect(self._on_splitter_moved)
        controls.installEventFilter(self)              # v1.1.0: the settings column follows its content's width
        QTimer.singleShot(0, self._fit_controls_width)
        # Point geometries use the Data Visualization renderer, whose native
        # OpenGL window sits above Qt widgets: annotate it with a floating sheet.
        self.annotation = AnnotationSession(
            self, self.annotation_button,
            regions=lambda: [([plot_page], type(getattr(viewer, "nd_surface_renderer", None)).__name__
                              == "SurfaceRenderer")],
            lock=lock_widgets([viewer.geometry_combo]),
            localizer=viewer.localizer,
        )
        from app.settings.dialog import install_settings_menu
        self.settings_menu = install_settings_menu(self, opener=getattr(viewer, "settings_opener", None),
                                                   network_opener=getattr(viewer, "network_opener", None))
        from app.gui.network_panel import install_network_bar

        install_network_bar(self, opener=getattr(viewer, "network_opener", None))
        QShortcut(QKeySequence.StandardKey.Open, self, self.open_hdf5)
        QShortcut(QKeySequence.StandardKey.Copy, self, viewer.copy_3d_plot)
        QShortcut(QKeySequence.StandardKey.Save, self, viewer.save_3d_plot_dialog)
        self.update_title()

    # ---- portrait screens (v1.0.11): the surface on top, settings in three columns below ----------
    PORTRAIT_PLOT_ASPECT = 1.25          # largest surface: width : height (still wider than tall)

    def _screen_is_portrait(self) -> bool:
        if self._portrait_override is not None:
            return self._portrait_override
        screen = self.screen()
        if screen is None:
            return False
        geometry = screen.geometry()
        return geometry.height() > geometry.width()

    def _update_orientation(self) -> None:
        portrait = self._screen_is_portrait()
        if portrait == self._portrait:
            return
        self._portrait = portrait
        from app.gui.portrait import apply_portrait_margin

        apply_portrait_margin(self, portrait)       # the bottom of a portrait monitor is hard to see
        if portrait:
            self._landscape_sizes = self.splitter.sizes()
        self.splitter.setOrientation(Qt.Orientation.Vertical if portrait else Qt.Orientation.Horizontal)
        self.splitter.insertWidget(0, self._plot_page if portrait else self.controls_scroll)
        self.splitter.setStretchFactor(0, 1 if portrait else 0)
        self.splitter.setStretchFactor(1, 0 if portrait else 1)
        self.controls_scroll.setMinimumWidth(0 if portrait else 240)
        self.controls_scroll.setMinimumHeight(200 if portrait else 0)
        if not portrait:
            QTimer.singleShot(0, self._fit_controls_width)
        self.viewer.set_nd_controls_portrait(portrait)
        if portrait:
            self._portrait_user_sized = False
            self._fit_portrait_sizes()
            QTimer.singleShot(0, self._fit_portrait_sizes)
        elif self._landscape_sizes and sum(self._landscape_sizes) > 0:
            self.splitter.setSizes(self._landscape_sizes)

    def _fit_portrait_sizes(self) -> None:
        if not self._portrait or self._portrait_user_sized:
            return
        total = sum(self.splitter.sizes()) or self.splitter.height()
        if total < 400:
            return
        plot = int(max(300, self.splitter.width()) / self.PORTRAIT_PLOT_ASPECT) + 60   # + the help / FPS lines
        controls = self.controls_scroll.widget()
        needed = (controls.sizeHint().height() + 16) if controls is not None else 220
        plot = min(plot, total - max(needed, 220))
        self.splitter.setSizes([plot, total - plot])

    def _fit_controls_width(self) -> None:
        """Landscape (v1.1.0): the settings column is never narrower than its widest row, so no control is cut
        off on the right (it scrolls only vertically); the surface keeps the rest of the window."""
        if self._portrait:
            return
        controls = self.controls_scroll.widget()
        if controls is None:
            return
        bar = self.controls_scroll.verticalScrollBar().sizeHint().width()
        needed = max(240, controls.minimumSizeHint().width() + bar + 4)
        if self.controls_scroll.minimumWidth() != needed:
            self.controls_scroll.setMinimumWidth(needed)
        sizes = self.splitter.sizes()
        if len(sizes) == 2 and 0 < sizes[0] < needed:
            self.splitter.setSizes([needed, max(200, sum(sizes) - needed)])

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API spelling
        if event.type() == QEvent.Type.LayoutRequest and watched is self.controls_scroll.widget():
            QTimer.singleShot(0, self._fit_controls_width)   # a new language or other rows shown
        return super().eventFilter(watched, event)

    def _on_splitter_moved(self, *_args) -> None:
        if self._portrait:
            self._portrait_user_sized = True

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().showEvent(event)
        self._update_orientation()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().moveEvent(event)
        self._update_orientation()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().resizeEvent(event)
        if self._portrait and not self._portrait_user_sized:
            QTimer.singleShot(0, self._fit_portrait_sizes)

    def set_share_mode(self, enabled: bool) -> None:
        self.interaction_controls.set_share_mode(enabled)
        self.viewer.set_3d_share_mode(enabled)

    def open_hdf5(self) -> None:
        """Open another single HDF5 file; this window then shows its 3D surface."""
        before = getattr(self.viewer, "experiment", None)
        if self.viewer.open_file_dialog(parent=self) is None:
            return
        experiment = getattr(self.viewer, "experiment", None)
        if experiment is None or experiment is before:
            return                                   # load failed; the Viewer already reported why
        self.viewer.open_3d_window()

    def update_title(self) -> None:
        experiment = getattr(self.viewer, "experiment", None)
        name = getattr(experiment, "display_name", None) or getattr(experiment, "log_name", None) or ""
        self.setWindowTitle(f"3D Surface — {name}" if name else "3D Surface")

    def refresh_export_style(self) -> None:
        style = self.viewer.three_d_export_style()
        key = "viewer.export_style_publication" if style == "publication" else "viewer.export_style_screen"
        self.export_style_label.setText(self.viewer.localizer.text(key))

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        # The export style is a Browser setting; reflect changes on activation.
        if event.type() == event.Type.ActivationChange and self.isActiveWindow():
            self.refresh_export_style()
        super().changeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        self.annotation.set_active(False)
        self.closed.emit()
        super().closeEvent(event)
