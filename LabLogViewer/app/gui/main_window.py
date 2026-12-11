"""
app/gui/main_window.py — Phase 5A / Phase 6

Main application window. This module (and everything under app/gui/)
must NEVER import h5py. Data access goes exclusively through:

    app.core.labber_parser.load_experiment()   (returns an Experiment;
                                                  internally uses HDF5Reader,
                                                  which the GUI never touches)
    app.core.cache.CachedExperiment             (wraps Experiment.get_data()
                                                  and Experiment.get_2d_data()
                                                  with an LRU cache)
    app.core.channel_manager.ChannelManager     (channel listing / metadata)

Phase 5A scope: File > Open, Channel Browser, Experiment Summary, 1D
plot with X/Y axis selection and complex-data transform.

Phase 6 scope (this update): a Plot Mode selector (1D / 2D); in 2D
mode, X/Y/Z axis selection (X/Y candidates derived structurally from
ChannelManager.get_2d_axis_candidates(), never hardcoded to a channel
name), a full heatmap via Plot2DWidget, colormap selection, and
auto/manual color range. 1D mode is unchanged and still works exactly
as in Phase 5A.

Explicitly NOT in this phase: N-dimensional slice explorer, line
cuts, folder database, tags/favorites, Raw HDF5 Explorer Mode — all
deferred to later phases per the project plan.
"""

from __future__ import annotations

from app.core.prefs import prefs

from datetime import datetime, timezone
from dataclasses import replace
from pathlib import Path
import os
import threading
import sys
import weakref

import numpy as np

from PySide6.QtCore import (
    QByteArray, QEvent, QObject, QPoint, QRect, QSettings, QSize, QSignalBlocker, QStandardPaths,
    QTimer, Qt, Signal,
)
from PySide6.QtGui import QAction, QGuiApplication, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QGridLayout,
    QFileDialog,
    QHeaderView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStatusBar,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.palette import STATUS
from app.core.cache import CachedExperiment, LRUDataCache
from app.gui.glass import GlassToolBar
from app.solara.frames import floating_panel_flags
from app.core.axis_preset_store import AxisPreset, AxisPresetStore, AxisRef
from app.core.channel_manager import AxisCandidate, ChannelManager
from app.core.data_model import ChannelNotFound, Data2DError, Experiment, Grid2DData, SliceError
from app.core.data_table import DEFAULT_MAX_ROWS, build_1d_table
from app.core.hdf5_reader import HDF5ReadError
from app.core.labber_parser import UnsupportedLabberFormat, load_experiment
from app.core.mark_model import (
    CROSSHAIR,
    HORIZONTAL_LINE,
    HORIZONTAL_RANGE,
    MARK_TOOLS,
    RECT_RANGE,
    MAX_MARKS,
    POINT_MARK,
    RANGE,
    TOOL_LABELS,
    VERTICAL_LINE,
    HalfPeakResult,
    MarkManager,
)
from app.core.mark_store import MarkStore
from app.core.overlay_store import OverlayStore, SavedOverlay
from app.core.local_analysis import (
    AROUND_MARK, AUTO_NEARBY, BETWEEN_MARKS, SELECTED_RANGE, VISIBLE_RANGE,
    AnalysisError, HALF_PEAK, LocalAnalyzer, OPERATIONS, PEAK, REGION_MODES, TROUGH,
)
from app.core.transform_store import TransformSpec, TransformStore
from app.core.viewer_display_state_store import ViewerDisplayStateStore
from app.core.comment_store import CommentStore
from app.core.named_view_store import NamedViewStore
from app.core.plot_config import (
    OP_FFT, OP_HIST, OP_HIST2D, OP_NONE, PlotConfig, apply_grid_operations, apply_trace_operation,
    calculate_fixed_rotation, calculate_phase_delay_ns, calculate_rotation_per_x, delay_phasor, fft_rows, histogram_columns,
    sparam_ports, zna_port_delays, phase_span_deg,
    histogram_iq, operation_unit, principal_angle_deg, principal_angles_deg, rotate_complex, rotation_phasor,
)
from app.core.formula import FormulaError, apply_formulas, apply_formulas_grid, formula_terms, formula_to_display, parse_formula
from app.core.formula import _latex_bare as _latex_bare_root
from app.core.data_export import (
    ACTIVE_TRACE,
    CURRENT_TRANSFORM,
    DISPLAYED,
    FULL_DATA,
    FULL_RANGE,
    RAW,
    SELECTED_TRACES,
    VISIBLE_TRACES,
    VISIBLE_X_RANGE,
    ExportColumn,
    ExportDataset,
    complex_columns,
    long_grid_dataset,
    nd_dataset,
    safe_filename,
    write_csv,
    write_mat,
    write_npz,
)
from app.core.animation_export import (
    ALL_TRACES, GIF, MP4, AnimationExportError, AnimationOptions,
    encoder_available, finite_global_range, gif_duration_seconds, GIF_FRAME_DURATION_SECONDS,
    gif_frame_ids, scope_trace_ids, target_frame_size,
)
from app.core.trace_overlay import COLOR_MODES, SEQUENTIAL
from app.plotting.complex_transform import VALID_TRANSFORMS, apply_transform, unwrap_phase

from app.gui.channel_browser import ChannelBrowser
from app.gui.plot_widget import Plot1DWidget
from app.gui.range_spinbox import RangeSpinBox
from app.gui.plot_2d_widget import Plot2DWidget, COLORMAPS, DEFAULT_COLORMAP  # noqa: F401
from app.gui.colormap_combo import ColormapCombo
from app.gui.plot_config_panel import PlotConfigPanel
from app.gui.slice_widget import SliceExplorerWidget
from app.gui.cross_section_window import CrossSectionWindow
from app.gui.iq_histogram_dialog import IQHistogramDialog
from app.gui.linecut_widget import CutWindow
from app.gui.metadata_dialog import MetadataDialog
from app.gui.log_entries_widget import LogEntriesWidget
from app.gui.mark_overlay import MarkOverlay
from app.gui.mark_tool_icons import mark_tool_icon
from app.gui.plot_export import PaneRenderSurface, render_composite_image, write_png, write_raster_svg, write_svg
from app.gui.drag_share import DragShareController, DragShareManager
from app.gui.plot_interaction import PlotInteractionControls
from app.icons import icon, make_icon_only
from app.localization import get_localization_manager
from app.theme import TOOLBAR_ICON_SIZE, WHITE_PLOT, ThemeManager, get_theme_manager
from app.gui.data_export_dialog import DataExportDialog, ExportOptions
from app.gui.animation_export_dialog import AnimationExportDialog
from app.gui.animation_renderer import AnimationEncodeWorker, AnimationPane, AnimationRenderSession
from app.visualization3d.mapping import (
    GeometryType, TRANSFORM_LABELS_3D, mapping_values, prepare_point_cloud,
    prepare_trajectory_trace,
    prepare_waterfall_grid, transform_grid_3d,
)
from app.visualization3d.processing import (
    EXTRA_LABELS, EXTRA_TRANSFORMS, X_OPERATIONS, Y_OPERATIONS, ThreeDProcessing, log_grid, process_grid,
)
from app.gui.multi_pane import (
    FOUR_PANES, ONE_PANE, PANE_LAYOUTS, THREE_PANES, TWO_SIDE, TWO_STACKED,
    PaneFrame, PaneState,
)
from app import __version__

# False: with several panes the X/Y cross-section opens in its own window.

TRANSFORM_LABELS = {
    "raw": "Raw (complex)",
    "real": "Real",
    "imag": "Imag",
    "magnitude": "Magnitude",
    "magnitude_db": "Magnitude (dB)",
    "phase_deg": "Phase (deg)",
    "phase_rad": "Phase (rad)",
}



class _ShowFilter(QObject):
    """Calls ``callback`` whenever the watched widget becomes visible."""

    def __init__(self, widget, callback):
        super().__init__(widget)
        self._callback = callback

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show:
            self._callback()
        return False



def _smooth_heatmap_setting() -> bool:
    from PySide6.QtCore import QSettings

    from app.gui.plot_2d_widget import Plot2DWidget

    on = str(prefs().value("view/smooth_heatmap", "true")).lower() != "false"
    Plot2DWidget.smooth = on
    return on


def _set_smooth_heatmap(on: bool) -> None:
    from PySide6.QtCore import QSettings

    from app.gui.plot_2d_widget import Plot2DWidget

    prefs().setValue("view/smooth_heatmap", "true" if on else "false")
    Plot2DWidget.set_smooth_all(on)

class _FormulaFocusWatcher(QObject):
    """Shows / hides the formula preview pop-up when an equation box gains or loses focus."""

    def __init__(self, on_focus_in, on_focus_out, parent=None):
        super().__init__(parent)
        self._in, self._out = on_focus_in, on_focus_out

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.FocusIn:
            self._in(obj)
        elif event.type() == QEvent.Type.FocusOut:
            self._out(obj)
        return False



def _row_group(*widgets) -> QWidget:
    """A label and its control(s) kept on one line inside a wrapping toolbar row (v1.1.0)."""
    group = QWidget()
    layout = QHBoxLayout(group)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    for widget in widgets:
        layout.addWidget(widget)
    return group

class MainWindow(QMainWindow):
    workspace_state_changed = Signal()
    _grid_ready = Signal(int, object, object)

    def __init__(self, transform_store: TransformStore | None = None,
                 axis_preset_store: AxisPresetStore | None = None,
                 overlay_store: OverlayStore | None = None,
                 mark_store: MarkStore | None = None,
                 viewer_display_state_store: ViewerDisplayStateStore | None = None,
                 comment_store: CommentStore | None = None,
                 named_view_store: NamedViewStore | None = None,
                 comment_context: tuple[str, str] | None = None,
                 theme_manager: ThemeManager | None = None):
        super().__init__()
        self.setWindowTitle(f"LabLogViewer v{__version__}")
        self.resize(1200, 780)

        self.experiment: Experiment | None = None
        self.cached: CachedExperiment | None = None
        self.mgr: ChannelManager | None = None
        self.transform_store = transform_store or TransformStore()
        self.axis_preset_store = axis_preset_store or AxisPresetStore()
        self.overlay_store = overlay_store or OverlayStore()
        self.mark_store = mark_store or MarkStore()
        self.viewer_display_state_store = viewer_display_state_store or ViewerDisplayStateStore()
        self.comment_store = comment_store or CommentStore()
        self.named_view_store = named_view_store or NamedViewStore()
        self._comment_context = comment_context
        self._restoring_session = False
        self._loading_file = False
        self._open_async_2d = False
        self._loading_1d_hidden_ok = False
        self._grid_job = 0
        self._grid_pending = False
        self._grid_ready.connect(self._on_grid_ready)
        self._display_state_timer = QTimer(self)
        self._display_state_timer.setSingleShot(True)
        self._display_state_timer.setInterval(500)
        self._display_state_timer.timeout.connect(lambda: self._flush_display_state(background=True))
        # (same JSON file) but each Viewer's transform_combo only
        # reflects it at populate time — a Save in one Viewer becomes
        # visible in another after that Viewer next opens/reloads a file.
        self._axis_candidates: list[AxisCandidate] = []
        self._mark_managers = {0: MarkManager(), 1: MarkManager()}
        self._mark_overlays: dict[int, MarkOverlay] = {}
        self._range_starts: dict[int, tuple[float, float]] = {}
        self._analysis_target_id: str | None = None
        self._analysis_preview_signature: tuple | None = None
        self._overlay_plot_signature: tuple | None = None
        self._preserve_overlay_view_once = False
        self._normal_transform_state: dict | None = None
        self._updating_multi_trace_panel = False
        self._pending_mark_tool: str | None = None
        self._pane_states: dict[int, PaneState] = {}
        self._pane_frames: dict[int, PaneFrame] = {}
        self._active_pane_id = 1
        self._multi_pane_loading = False
        self._op_x_label = None
        self._syncing_pane_view = False
        self._multi_pane_maximized = False
        self._single_mark_managers = None
        self._single_mark_overlays = None
        self._trace_manager_requested = False
        self._pane_layout_root: QSplitter | None = None
        self._pane_splitters: list[QSplitter] = []
        self._cut_windows: dict[str, CutWindow] = {}
        self._node_antinode_window = None
        self._yig_fitting_windows: dict[str, QWidget] = {}
        self._three_d_window = None
        # Pointer / Drag to Share for the 3D window (its own toolbar toggle).
        self._three_d_share_mode = False
        self._context_export_pane_id: int | None = None
        self._plot_shortcuts: list[QShortcut] = []
        self._drag_share_controllers: list[DragShareController] = []
        self._drag_share_manager = DragShareManager()
        self.operation_journal = None
        self.localizer = get_localization_manager()
        self.theme_manager = theme_manager or get_theme_manager(
            QApplication.instance(), self.localizer.store
        )
        self._animation_jobs: list[dict[str, object]] = []
        # The lower Log Entries/Traces area is a true workspace splitter.  Its
        # ratio survives the widget's intentional reparenting for Multi-Pane.
        self._trace_area_ratio = 0.22
        # Menu actions retain their standard shortcut metadata, while this
        # intentionally inert owner prevents Qt from treating the entire
        # MainWindow (including text/table children) as a shortcut target.
        self._export_shortcut_owner = QWidget(self)
        self._export_shortcut_owner.hide()

        self._build_menu()
        self._build_application_toolbar()
        self._build_central_widget()
        self._register_export_surface(
            self.plot_widget.plot_widget, self.plot_widget.plot_widget.getPlotItem()
        )
        self._register_export_surface(self.plot_2d_widget.graphics_widget, self.plot_2d_widget.plot_item)
        self._register_export_surface(
            self.plot_widget_nd.plot_widget, self.plot_widget_nd.plot_widget.getPlotItem()
        )
        self._register_export_surface(self.plot_2d_widget_nd.graphics_widget, self.plot_2d_widget_nd.plot_item)
        self._cross_section_window: CrossSectionWindow | None = None
        self._iq_histogram_dialog: IQHistogramDialog | None = None
        self._cut_windows = {
            "x": CutWindow("x", self),
            "y": CutWindow("y", self),
        }
        self._initialize_mark_overlays()
        self._initialize_multi_pane()
        self._install_annotation()
        self.plot_interaction_controls.set_multi_pane_available(False)
        self._connect_display_state_signals()
        self._update_export_action_labels()
        self.localizer.bind(self)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("No file loaded. File → Open to begin.")
        # v2.1.6: Esc full view, M Point Mark, 1 / 2 Plot Mode, F Maximize Plot … (Settings > Shortcuts)
        from app.gui.viewer_shortcuts import install as install_viewer_shortcuts

        self.key_shortcuts = install_viewer_shortcuts(self)

        # v0.9A: Up/Down = sequential Trace navigation, regardless of
        # which child widget technically has keyboard focus (spec's
        # explicit "不要要求使用者點擊一個很小的 hidden widget" requirement).
        # Installed at the QApplication level so it fires BEFORE a
        # focused child widget (e.g. a QComboBox, which also responds
        # to Up/Down itself) would otherwise consume the key first.
        # Guarded by isActiveWindow() so it only affects the currently
        # focused Viewer - independent Viewer windows never interfere
        # with each other's trace navigation.
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def import_to_labber_database(self, files=None):
        """v1.0.10: the open .nc into a Labber database."""
        from app.gui.labber_db_dialog import open_labber_database

        if files is None:
            source = getattr(self.experiment, "source_path", "") if getattr(self, "experiment", None) else ""
            files = [source] if source and str(source).lower().endswith(".nc") else []
        return open_labber_database(self, files)

    def open_convert(self, to: str, files=None):
        """File ▸ Convert: the open file when it has the right type, otherwise ask for files."""
        from app.gui.convert_dialog import open_convert

        if files is None:
            source = getattr(self.experiment, "source_path", "") if getattr(self, "experiment", None) else ""
            files = [source] if source else []
        return open_convert(self, to, files)

    # ---- UI construction --------------------------------------------------

    def _build_menu(self) -> None:
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")

        self.open_action = QAction("&Open...", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.setIcon(icon("open"))
        self.open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(self.open_action)

        self.reload_action = QAction("&Reload", self)
        self.reload_action.setShortcut("Ctrl+R")
        self.reload_action.setIcon(icon("reload"))
        self.reload_action.triggered.connect(self._reload_current_file)
        file_menu.addAction(self.reload_action)

        file_menu.addSeparator()
        self.save_view_action = QAction("Save View Preset...", self)
        self.save_view_action.triggered.connect(self._save_named_view)
        file_menu.addAction(self.save_view_action)
        self.load_view_action = QAction("Manage View Presets...", self)
        self.load_view_action.triggered.connect(self._open_named_view_manager)
        file_menu.addAction(self.load_view_action)

        file_menu.addSeparator()
        self.copy_plot_action = QAction("Copy Plot", self._export_shortcut_owner)
        self.copy_plot_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.copy_plot_action.setShortcutContext(Qt.WidgetShortcut)
        self.copy_plot_action.triggered.connect(self._copy_active_pane)
        self.copy_context_action = QAction("Copy Plot", self._export_shortcut_owner)
        self.copy_context_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.copy_context_action.setShortcutContext(Qt.WidgetShortcut)
        self.copy_context_action.triggered.connect(self._copy_context_pane)
        self.copy_all_panes_action = QAction("Copy All Panes", self._export_shortcut_owner)
        self.copy_all_panes_action.setShortcut(
            QKeySequence("Meta+Shift+C" if sys.platform == "darwin" else "Ctrl+Shift+C")
        )
        self.copy_all_panes_action.setShortcutContext(Qt.WidgetShortcut)
        self.copy_all_panes_action.triggered.connect(self._copy_all_panes)
        self.save_plot_action = QAction("Save Plot As...", self._export_shortcut_owner)
        self.save_plot_action.triggered.connect(self._save_active_pane_dialog)
        self.save_context_action = QAction("Save Plot As...", self._export_shortcut_owner)
        self.save_context_action.triggered.connect(self._save_context_pane)
        self.save_all_panes_action = QAction("Save All Panes As...", self._export_shortcut_owner)
        self.save_all_panes_action.triggered.connect(self._save_all_panes_dialog)
        self.export_data_action = QAction("Export Data...", self)
        self.export_data_action.triggered.connect(self._export_active_pane_data)
        # A plot context menu has an explicit pointer pane, whereas File/Menu
        # commands intentionally use the Active Pane.  Both route through the
        # same export command implementation.
        self.export_data_context_action = QAction("Export Data...", self)
        self.export_data_context_action.triggered.connect(self._export_context_pane_data)
        # 2026-12-05: ⌘S / Ctrl+S saves the plot, ⌘E / Ctrl+E exports its data (File › Export holds them, so they
        # work anywhere in the window); the right-click copies only display the keys (no second, ambiguous binding)
        self.save_plot_action.setShortcut(QKeySequence.StandardKey.Save)
        self.export_data_action.setShortcut(QKeySequence("Ctrl+E"))
        for action, keys in ((self.save_context_action, QKeySequence.StandardKey.Save),
                             (self.export_data_context_action, QKeySequence("Ctrl+E"))):
            action.setShortcut(keys)
            action.setShortcutContext(Qt.WidgetShortcut)
        # macOS hides shortcuts in context menus by default (Windows shows them): show them on both
        for action in (self.copy_plot_action, self.copy_context_action, self.copy_all_panes_action,
                       self.save_plot_action, self.save_context_action,
                       self.export_data_action, self.export_data_context_action):
            action.setShortcutVisibleInContextMenu(True)
        self.export_menu = QMenu("&Export", file_menu)
        self.export_menu.addAction(self.copy_plot_action)
        self.export_menu.addAction(self.copy_all_panes_action)
        self.export_menu.addSeparator()
        self.export_menu.addAction(self.save_plot_action)
        self.export_menu.addAction(self.save_all_panes_action)
        self.export_menu.addSeparator()
        self.export_menu.addAction(self.export_data_action)
        self.export_menu.addSeparator()
        self.export_animation_action = QAction("Export Animation...", self)
        self.export_animation_action.triggered.connect(self._export_animation_dialog)
        self.export_menu.addAction(self.export_animation_action)
        self.export_menu.aboutToShow.connect(self._update_export_action_labels)
        file_menu.addMenu(self.export_menu)
        # v1.0.7: Lab Control .nc <-> Labber .hdf5
        self.convert_menu = QMenu("&Convert", file_menu)
        self.convert_menu.setObjectName("viewerConvertMenu")
        self.convert_to_labber_action = QAction("Lab Control .nc → Labber .hdf5...", self)
        self.convert_to_labber_action.triggered.connect(lambda _checked=False: self.open_convert("hdf5"))
        self.convert_to_nc_action = QAction("Labber .hdf5 → Lab Control .nc...", self)
        self.convert_to_nc_action.triggered.connect(lambda _checked=False: self.open_convert("nc"))
        self.convert_menu.addAction(self.convert_to_labber_action)
        self.convert_menu.addAction(self.convert_to_nc_action)
        # v1.0.10: into a Labber database (Database.hdf5)
        self.labber_db_action = QAction("Import into Labber Database...", self)
        self.labber_db_action.setObjectName("viewerLabberDatabase")
        self.labber_db_action.triggered.connect(lambda _checked=False: self.import_to_labber_database())
        self.convert_menu.addAction(self.labber_db_action)
        file_menu.addMenu(self.convert_menu)

        file_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        view_menu = menu.addMenu("&View")
        self.traces_action = QAction("&Traces", self)
        self.traces_action.setIcon(icon("trace"))
        self.traces_action.triggered.connect(self._show_trace_manager)
        view_menu.addAction(self.traces_action)
        self.metadata_action = QAction("&Metadata", self)
        self.metadata_action.triggered.connect(self._show_metadata_dialog)
        self.data_table_action = QAction("&Data Table", self)
        self.data_table_action.triggered.connect(self._show_data_table_dialog)
        # v1.0.5: X Cut / Y Cut are shown inside the 2D plot (top / left), each on its own; the histogram and
        # contrast controls open from the "Contrast" button in the corner. Several panes: own windows as before.
        self.show_x_cut_action = QAction("Show X Cut", self)
        self.show_x_cut_action.setCheckable(True)
        self.show_x_cut_action.triggered.connect(lambda on: self._toggle_cut_part("x", on))
        self.show_y_cut_action = QAction("Show Y Cut", self)
        self.show_y_cut_action.setCheckable(True)
        self.show_y_cut_action.triggered.connect(lambda on: self._toggle_cut_part("y", on))
        self.show_menu = QMenu("&Show", self)
        self.show_menu.addAction(self.metadata_action)
        self.show_menu.addAction(self.data_table_action)
        self.show_menu.addSeparator()
        self.show_cross_section_action = QAction("Show 2D X/Y Cross-section", self)   # kept for code / presets
        self.show_cross_section_action.triggered.connect(self._toggle_cross_section)
        self.show_menu.addAction(self.show_x_cut_action)
        self.show_menu.addAction(self.show_y_cut_action)
        self.show_menu.aboutToShow.connect(self._sync_cut_actions)
        view_menu.addMenu(self.show_menu)
        # v2.1.5: interpolate sparse heatmaps for display (readouts / cuts / exports keep the real samples)
        self.smooth_heatmap_action = QAction("Smooth 2D Heatmap", self)
        self.smooth_heatmap_action.setCheckable(True)
        self.smooth_heatmap_action.setChecked(_smooth_heatmap_setting())
        self.smooth_heatmap_action.setToolTip("Interpolate between measured rows / columns on screen. Off: one block "
                                              "per sample (exact). Hover readouts always use the measured samples.")
        self.smooth_heatmap_action.toggled.connect(_set_smooth_heatmap)
        view_menu.addAction(self.smooth_heatmap_action)

        analysis_menu = menu.addMenu("&Analysis")
        self.node_antinode_action = QAction("Open Coarse Detector", self)
        self.node_antinode_action.setEnabled(False)
        self.node_antinode_action.setVisible(False)
        self.node_antinode_action.triggered.connect(self._open_coarse_in_analysis)
        self.yig_fitting_action = QAction("YIG Mirror Analysis...", self)
        self.yig_fitting_action.setEnabled(False)
        self.yig_fitting_action.triggered.connect(self._open_yig_fitting_window)
        analysis_menu.addAction(self.yig_fitting_action)
        self.surface_3d_action = QAction("3D Surface...", self)
        self.surface_3d_action.setEnabled(False)
        self.surface_3d_action.triggered.connect(self.open_3d_window)
        analysis_menu.addAction(self.surface_3d_action)
        self.animation_action = QAction("Animation Demo (Beta)...", self)        # v1.1.0: app/animation
        self.animation_action.setEnabled(False)
        self.animation_action.triggered.connect(self.open_animation_window)
        analysis_menu.addAction(self.animation_action)
        self.compare_action = QAction("Compare Traces (Beta)...", self)   # v1.1.0: Beta like Animation Demo
        self.compare_action.triggered.connect(self._open_compare_window)
        analysis_menu.addAction(self.compare_action)
        self.analysis_menu = analysis_menu
        from app.settings.dialog import install_settings_menu
        self.help_key = "Shift+F1"          # v1.0.7: F1–F4 select the plot tools in the Viewer
        self.settings_menu = install_settings_menu(self)

    def _build_application_toolbar(self) -> None:
        """Permanent application actions, separate from plot-local controls."""
        toolbar = GlassToolBar("Viewer", self)
        toolbar.setObjectName("viewerApplicationToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        toolbar.setIconSize(QSize(TOOLBAR_ICON_SIZE, TOOLBAR_ICON_SIZE))
        self.addToolBar(Qt.TopToolBarArea, toolbar)
        toolbar.addAction(self.open_action)
        toolbar.addAction(self.reload_action)
        toolbar.addSeparator()
        toolbar.addAction(self.traces_action)
        self.show_tool_button = QToolButton(toolbar)
        make_icon_only(self.show_tool_button, "show_trace", "Show", TOOLBAR_ICON_SIZE)
        self.show_tool_button.setMenu(self.show_menu)
        self.show_tool_button.setPopupMode(QToolButton.InstantPopup)
        toolbar.addWidget(self.show_tool_button)
        self.export_tool_button = QToolButton(toolbar)
        make_icon_only(self.export_tool_button, "export", "Export", TOOLBAR_ICON_SIZE)
        self.export_tool_button.setMenu(self.export_menu)
        self.export_tool_button.setPopupMode(QToolButton.InstantPopup)
        toolbar.addWidget(self.export_tool_button)
        toolbar.addSeparator()
        self.analysis_tool_button = QToolButton(toolbar)
        make_icon_only(self.analysis_tool_button, "analysis", "Analysis", TOOLBAR_ICON_SIZE)
        self.analysis_tool_button.setMenu(self.analysis_menu)
        self.analysis_tool_button.setPopupMode(QToolButton.InstantPopup)
        toolbar.addWidget(self.analysis_tool_button)
        toolbar.addSeparator()
        self.plot_interaction_controls = PlotInteractionControls(toolbar, zoom=True)
        self.plot_interaction_controls.mode_changed.connect(self._set_drag_share_mode)
        from app.gui.plot_gestures import RectZoom

        self.rect_zoom = RectZoom(self)                  # rectangle Zoom tool (1D / 2D)
        self.plot_interaction_controls.zoom_changed.connect(self.rect_zoom.set_enabled)
        self.rect_zoom.user_zoomed = self._note_data_operation
        from app.gui.plot_gestures import PanTool, install_pointer_lock

        self.pan_tool = PanTool(self)                    # v1.0.7: Move tool (drag = move the plot)
        install_pointer_lock()                           # v1.0.8: Pointer (F1) never drags the data
        self.plot_interaction_controls.pan_changed.connect(self.pan_tool.set_enabled)
        self.plot_interaction_controls.install_shortcuts(self)       # F1–F4
        toolbar.addWidget(self.plot_interaction_controls)
        # v1.0.7: one click for the X + Y cut of the 2D map
        self.cuts_button = QToolButton(toolbar)
        self.cuts_button.setObjectName("viewerCutsButton")
        make_icon_only(self.cuts_button, "cross_section", self.localizer.text("interaction.cuts")
                       if hasattr(self, "localizer") else "X / Y Cut", TOOLBAR_ICON_SIZE, flat=True)
        self.cuts_button.setToolTip(self.localizer.text("interaction.cuts_tip"))
        self.cuts_button.setCheckable(True)
        self.cuts_button.clicked.connect(self._toggle_both_cuts)
        toolbar.addWidget(self.cuts_button)
        # Annotation sits at the top right in every window.
        from app.gui.annotation import make_annotation_button, toolbar_stretch
        toolbar.addWidget(toolbar_stretch())
        self.annotation_button = make_annotation_button(TOOLBAR_ICON_SIZE)
        toolbar.addWidget(self.annotation_button)
        self.application_toolbar = toolbar
        from app.gui.network_panel import install_network_bar

        install_network_bar(self)                      # Network Workspace status, first row

    # ---- per-data Quick Preview display state -------------------------------

    def _connect_display_state_signals(self) -> None:
        """Persist only meaningful display choices, never mouse/repaint noise."""
        widgets = (
            self.mode_combo, self.x_combo, self.y_combo, self.transform_combo,
            self.db_checkbox, self.unwrap_checkbox, self.z_combo_2d,
            self.x_combo_2d, self.y_combo_2d, self.transform_combo_2d,
            self.colormap_combo, self.auto_range_checkbox, self.zmin_spin, self.zmax_spin,
            self.x_combo_nd, self.y_combo_nd, self.z_combo_nd, self.transform_combo_nd,
            self.geometry_combo, self.phase_unwrap_axis_combo,
            self.surface_rendering_combo, self.surface_color_source_combo,
            self.surface_color_transform_combo, self.colormap_combo_nd,
            self.auto_range_checkbox_nd, self.zmin_spin_nd, self.zmax_spin_nd,
            self.surface_z_scale_slider, self.surface_z_auto_checkbox,
            self.surface_projection_combo, self.surface_opacity_slider,
            self.surface_b_transform_combo, self.surface_b_opacity_slider,
            self.surface_projection_checkbox, self.surface_reference_combo,
            self.surface_reference_value, self.surface_top_colorbar_checkbox,
            self.point_x_mapping_combo, self.point_y_mapping_combo,
            self.point_z_mapping_combo, self.point_color_mapping_combo,
            self.point_size_spin,
        )
        for widget in widgets:
            if isinstance(widget, QCheckBox):
                widget.toggled.connect(self._schedule_display_state_save)
            elif isinstance(widget, (QDoubleSpinBox, QSpinBox, QSlider)):
                widget.valueChanged.connect(self._schedule_display_state_save)
            else:
                widget.currentIndexChanged.connect(self._schedule_display_state_save)
        self.log_entries.entry_selected.connect(lambda _entry: self._schedule_display_state_save())
        self.log_entries.selection_changed.connect(lambda: self.workspace_state_changed.emit())
        self.trace_color_combo.currentTextChanged.connect(lambda _text: self.workspace_state_changed.emit())

    def _schedule_display_state_save(self, *_args) -> None:
        if self.experiment is not None and not self._multi_pane_loading:
            state = self._current_viewer_display_state()
            if state is not None:
                # Browser Preview may be selected before the debounce expires;
                # stage the state in-process now and keep the write coalesced.
                self.viewer_display_state_store.stage(self.experiment.source_path, state)
            self._display_state_timer.start()
            if not self._restoring_session:
                self.workspace_state_changed.emit()

    def _three_d_state(self) -> dict | None:
        """The 3D controls' state (the inner "three_d" dict), or None if incomplete."""
        x_name = self.x_combo_nd.currentText()
        y_name = self.y_combo_nd.currentData()
        z_name = self.z_combo_nd.currentText()
        if not x_name or y_name is None or not z_name:
            return None
        return {
            "x": x_name,
            "y": str(y_name),
            "height_source": z_name,
            "geometry": self.geometry_combo.currentData() or "Surface",
            "height_transform": self.transform_combo_nd.currentData() or "raw",
            "unwrap_axis": int(self.phase_unwrap_axis_combo.currentData() or 0),
            "color_source": self.surface_color_source_combo.currentData(),
            "color_transform": self.surface_color_transform_combo.currentData() or "raw",
            "colormap": self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
            "auto_color": self.auto_range_checkbox_nd.isChecked(),
            "color_minimum": self.zmin_spin_nd.value(),
            "color_maximum": self.zmax_spin_nd.value(),
            "rendering_policy": self.surface_rendering_combo.currentData() or "Auto",
            "z_scale": self.surface_z_scale_slider.value(),
            "z_auto": self.surface_z_auto_checkbox.isChecked(),
            "projection": self.surface_projection_combo.currentData() or "perspective",
            "opacity": self.surface_opacity_slider.value(),
            "surface_b_transform": self.surface_b_transform_combo.currentData() or "imag",
            "surface_b_opacity": self.surface_b_opacity_slider.value(),
            "bottom_projection": self.surface_projection_checkbox.isChecked(),
            "reference_mode": self.surface_reference_combo.currentData() or "off",
            "reference_value": self.surface_reference_value.value(),
            "top_colorbar": self.surface_top_colorbar_checkbox.isChecked(),
            "point_x": self.point_x_mapping_combo.currentData(),
            "point_y": self.point_y_mapping_combo.currentData(),
            "point_z": self.point_z_mapping_combo.currentData(),
            "point_color": self.point_color_mapping_combo.currentData(),
            "point_size": self.point_size_spin.value(),
            "processing": self._nd_processing.to_dict(),
            "camera": (self.nd_surface_renderer.camera_state().to_dict()
                       if self.nd_surface_renderer is not None else None),
        }

    def _current_viewer_display_state(self) -> dict | None:
        if self.experiment is None:
            return None
        mode = 2 if self._three_d_active() else self.mode_combo.currentIndex()
        if mode == 0:
            x_candidate = self.x_combo.currentData()
            y_candidate = self.y_combo.currentData()
            if x_candidate is None or y_candidate is None:
                return None
            transform = self._current_transform_spec().resolve_transform_key()
            pane_state = self._pane_states.get(self._active_pane_id)
            return {
                "mode": "1d",
                "one_d": {
                    "channel": y_candidate.base_channel,
                    "x_axis": x_candidate.name,
                    "transform": transform,
                    "db": self.db_checkbox.isChecked(),
                    "unwrap": self.unwrap_checkbox.isChecked(),
                    "trace_index": self.log_entries.current_row(),
                    "x_formula": pane_state.x_formula if pane_state else "",
                    "y_formula": pane_state.y_formula if pane_state else "",
                    "formula_enabled": bool(pane_state and pane_state.formula_enabled),
                    "config": self._active_config().to_dict(),
                },
            }
        if mode == 1:
            z_name = self.z_combo_2d.currentText()
            x_name = self.x_combo_2d.currentText()
            y_name = self.y_combo_2d.currentText()
            transform = self.transform_combo_2d.currentData()
            if not all(isinstance(value, str) and value for value in (z_name, x_name, y_name, transform)):
                return None
            return {
                "mode": "2d",
                "two_d": {
                    "z": z_name,
                    "x": x_name,
                    "y": y_name,
                    "transform": transform,
                    "colormap": self.colormap_combo.currentText() or DEFAULT_COLORMAP,
                    "auto_color": self.auto_range_checkbox.isChecked(),
                    # The spinboxes intentionally display a compact rounded
                    # value; the ColorBarItem owns the exact visible levels.
                    "minimum": self.plot_2d_widget._z_min if self.plot_2d_widget._z_min is not None else self.zmin_spin.value(),
                    "maximum": self.plot_2d_widget._z_max if self.plot_2d_widget._z_max is not None else self.zmax_spin.value(),
                    "config": self._active_config().to_dict(),
                    "fixed_indices": {k: int(v) for k, v in self.slice_explorer_2d.current_fixed().items()},
                },
            }
        if mode == 2:
            state = self._three_d_state()
            return {"mode": "3d", "three_d": state} if state is not None else None
        return None

    def _flush_display_state(self, *, background: bool = False) -> None:
        if self._display_state_timer.isActive():
            self._display_state_timer.stop()
        if self.experiment is None:
            return
        state = self._current_viewer_display_state()
        if state is not None:
            self.viewer_display_state_store.stage(self.experiment.source_path, state)
            self.viewer_display_state_store.flush(background=background)

    # ---- v0.13C workspace session state -----------------------------------

    @staticmethod
    def _geometry_state(widget: QWidget) -> dict[str, object]:
        return {
            "geometry": bytes(widget.saveGeometry()).hex(),
            "maximized": bool(widget.isMaximized()),
        }

    @staticmethod
    def _restore_geometry(widget: QWidget, state: object) -> None:
        if not isinstance(state, dict):
            return
        encoded = state.get("geometry")
        if isinstance(encoded, str):
            try:
                widget.restoreGeometry(QByteArray(bytes.fromhex(encoded)))
            except (TypeError, ValueError):
                pass
        frame = widget.frameGeometry()
        screens = QGuiApplication.screens()
        if screens and not any(screen.availableGeometry().intersects(frame) for screen in screens):
            available = QGuiApplication.primaryScreen().availableGeometry()
            widget.move(available.center() - widget.rect().center())
        if state.get("maximized") is True:
            widget.showMaximized()

    @staticmethod
    def _pane_state_payload(state: PaneState) -> dict[str, object]:
        return {
            "plot_mode": state.plot_mode, "x_axis": state.x_axis, "y_axis": state.y_axis,
            "transform_name": state.transform_name, "db": state.db, "unwrap": state.unwrap,
            "show_data_points": state.show_data_points, "point_size_mode": state.point_size_mode,
            "manual_point_size": state.manual_point_size, "trace_index": state.trace_index,
            "z_name": state.z_name, "grid_x_name": state.grid_x_name,
            "grid_y_name": state.grid_y_name, "grid_transform": state.grid_transform,
            "colormap": state.colormap, "auto_color": state.auto_color,
            "color_min": state.color_min, "color_max": state.color_max,
            "x_range": list(state.x_range) if state.x_range is not None else None,
            "y_range": list(state.y_range) if state.y_range is not None else None,
            "x_formula": state.x_formula, "y_formula": state.y_formula,
            "formula_enabled": state.formula_enabled,
            "config": state.config.to_dict(),
            "fixed_indices": {str(k): int(v) for k, v in state.fixed_indices.items()},
        }

    @staticmethod
    def _apply_pane_state_payload(state: PaneState, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        fields = (
            "plot_mode", "x_axis", "y_axis", "transform_name", "db", "unwrap",
            "show_data_points", "point_size_mode", "manual_point_size", "trace_index",
            "z_name", "grid_x_name", "grid_y_name", "grid_transform", "colormap",
            "auto_color", "color_min", "color_max",
        )
        for field in fields:
            if field in payload:
                setattr(state, field, payload[field])
        for field in ("x_formula", "y_formula"):
            value = payload.get(field, getattr(state, field))
            if isinstance(value, str):
                try:
                    parse_formula(value)
                except FormulaError:
                    setattr(state, field, "")
                    state.formula_enabled = False
                    continue
                setattr(state, field, value)
        state.formula_enabled = bool(payload.get("formula_enabled", state.formula_enabled)) and bool(
            state.x_formula or state.y_formula
        )
        if "config" in payload:
            state.config = PlotConfig.from_dict(payload["config"])
        fixed = payload.get("fixed_indices")
        if isinstance(fixed, dict):
            state.fixed_indices = {
                str(k): int(v) for k, v in fixed.items() if isinstance(v, (int, float))
            }
        for axis in ("x", "y"):
            field = f"{axis}_range"
            if field not in payload:
                continue
            value = payload[field]
            setattr(state, field, None)
            if isinstance(value, list) and len(value) == 2:
                try:
                    bounds = (float(value[0]), float(value[1]))
                    if np.isfinite(bounds).all() and bounds[0] != bounds[1]:
                        setattr(state, field, bounds)
                except (TypeError, ValueError):
                    pass

    def session_state(self) -> dict[str, object] | None:
        """Return semantic Viewer state; Marks and external domains stay separate."""
        if self.experiment is None:
            return None
        self._capture_active_pane_state()
        selection = self.log_entries.selection_state
        panes = {
            str(pane_id): self._pane_state_payload(state)
            for pane_id, state in self._pane_states.items()
        }
        return {
            "source_path": self.experiment.data_identity,
            "display": self._current_viewer_display_state(),
            "trace_selection": {
                "selected": list(selection.ordered_selection()),
                "visible": list(selection.visible_selection()),
                "active": selection.active_trace,
                "reference": selection.reference_trace,
                "color_mode": self.trace_color_combo.currentText() or SEQUENTIAL,
            },
            "pane": {
                "layout": self.pane_layout_combo.currentText(),
                "active": self._active_pane_id,
                "states": panes,
                "sizes": self._pane_splitter_sizes(),
                "multi_sizes": self.multi_pane_splitter.sizes(),
                "sync_trace": self.sync_trace_checkbox.isChecked(),
                "sync_x": self.sync_x_checkbox.isChecked(),
            },
            "splitters": {
                "main": self._main_sizes(), "main_portrait": self._portrait, "right": self.right_splitter.sizes(),
                "plot_1d": self.plot_1d_splitter.sizes(), "plot_2d": self.plot_2d_splitter.sizes(),
                "trace_area_ratio": self._current_trace_area_ratio(),
            },
            "windows": {
                "viewer": self._geometry_state(self),
                "metadata": {"open": self.metadata_dialog.isVisible(),
                             **self._geometry_state(self.metadata_dialog)},
                "data_table": {"open": self.data_table_dialog.isVisible(),
                               **self._geometry_state(self.data_table_dialog)},
                "cuts": {
                    axis: {"open": window.isVisible(),
                           "follow": window.follow_main_plot_checkbox.isChecked(),
                           "always_on_top": window.always_on_top_checkbox.isChecked(),
                           "position": list(window._position) if window._position is not None else None,
                           "source_pane": window._source_pane,
                           **self._geometry_state(window)}
                    for axis, window in self._cut_windows.items()
                },
            },
        }

    def _restore_display_state(self, state: object) -> None:
        if not isinstance(state, dict):
            return
        mode = state.get("mode")
        if mode == "1d" and isinstance(state.get("one_d"), dict):
            one_d = state["one_d"]
            x_formula = one_d.get("x_formula", "")
            y_formula = one_d.get("y_formula", "")
            if not isinstance(x_formula, str) or not isinstance(y_formula, str):
                x_formula, y_formula = "", ""
            try:
                parse_formula(x_formula)
                parse_formula(y_formula)
            except FormulaError:
                x_formula, y_formula = "", ""
                self.formula_status_label.setText("Saved Formula was invalid; identity was restored.")
                self.formula_status_label.show()
            pane_state = self._pane_states.get(self._active_pane_id)
            if pane_state is not None:
                pane_state.x_formula = x_formula
                pane_state.y_formula = y_formula
                pane_state.formula_enabled = bool(one_d.get("formula_enabled", False)) and bool(x_formula or y_formula)
            with QSignalBlocker(self.x_formula_edit), QSignalBlocker(self.y_formula_edit), \
                    QSignalBlocker(self.formula_enable_button):
                self.x_formula_edit.setText(x_formula)
                self.y_formula_edit.setText(y_formula)
                self.formula_enable_button.setChecked(bool(pane_state and pane_state.formula_enabled))
            if pane_state is not None and isinstance(one_d.get("config"), dict):
                pane_state.config = PlotConfig.from_dict(one_d["config"])
                self._show_config_on_panels(pane_state.config)
            self._refresh_formula_previews()
            self.mode_combo.setCurrentIndex(0)
            for combo, key in ((self.x_combo, "x_axis"), (self.y_combo, "channel")):
                value = one_d.get(key)
                if isinstance(value, str) and combo.findText(value) >= 0:
                    combo.setCurrentText(value)
            transform = one_d.get("transform")
            base = {
                "real": "Real", "imag": "Imag", "magnitude": "Magnitude",
                "magnitude_db": "Magnitude", "phase_deg": "Phase", "phase_rad": "Phase",
            }.get(transform)
            if base and self.transform_combo.findText(base) >= 0:
                self.transform_combo.setCurrentText(base)
            self.db_checkbox.setChecked(transform == "magnitude_db" or bool(one_d.get("db")))
            self.unwrap_checkbox.setChecked(bool(one_d.get("unwrap")))
            return
        if mode == "2d" and isinstance(state.get("two_d"), dict):
            two_d = state["two_d"]
            self.mode_combo.setCurrentIndex(1)
            pane_state = self._pane_states.get(self._active_pane_id)
            if pane_state is not None:
                if isinstance(two_d.get("config"), dict):
                    pane_state.config = PlotConfig.from_dict(two_d["config"])
                    self._show_config_on_panels(pane_state.config)
                fixed = two_d.get("fixed_indices")
                if isinstance(fixed, dict):
                    pane_state.fixed_indices = {
                        str(k): int(v) for k, v in fixed.items() if isinstance(v, (int, float))}
            for combo, key in ((self.z_combo_2d, "z"), (self.x_combo_2d, "x"),
                               (self.y_combo_2d, "y"), (self.colormap_combo, "colormap")):
                value = two_d.get(key)
                if isinstance(value, str) and combo.findText(value) >= 0:
                    combo.setCurrentText(value)
            index = self.transform_combo_2d.findData(two_d.get("transform"))
            if index >= 0:
                self.transform_combo_2d.setCurrentIndex(index)
            self.auto_range_checkbox.setChecked(bool(two_d.get("auto_color", True)))
            for spin, key in ((self.zmin_spin, "minimum"), (self.zmax_spin, "maximum")):
                try:
                    spin.setValue(float(two_d.get(key, spin.value())))
                except (TypeError, ValueError):
                    pass
            return
        if mode == "3d" and isinstance(state.get("three_d"), dict):
            three_d = state["three_d"]
            self._pending_3d_camera_state = three_d.get("camera")
            blocked = (
                self.mode_combo, self.x_combo_nd, self.y_combo_nd, self.z_combo_nd,
                self.transform_combo_nd, self.geometry_combo, self.phase_unwrap_axis_combo,
                self.surface_color_source_combo, self.surface_color_transform_combo,
                self.colormap_combo_nd, self.auto_range_checkbox_nd,
                self.zmin_spin_nd, self.zmax_spin_nd, self.surface_rendering_combo,
                self.surface_z_scale_slider, self.surface_z_auto_checkbox,
                self.surface_projection_combo, self.surface_opacity_slider,
                self.surface_b_transform_combo, self.surface_b_opacity_slider,
                self.surface_projection_checkbox, self.surface_reference_combo,
                self.surface_reference_value, self.surface_top_colorbar_checkbox,
                self.point_x_mapping_combo, self.point_y_mapping_combo,
                self.point_z_mapping_combo, self.point_color_mapping_combo,
                self.point_size_spin,
            )
            previous_signal_states = [(widget, widget.blockSignals(True)) for widget in blocked]
            try:
                self._show_3d_window()
                for combo, key, by_data in (
                    (self.x_combo_nd, "x", False),
                    (self.y_combo_nd, "y", True),
                    (self.z_combo_nd, "height_source", False),
                    (self.geometry_combo, "geometry", True),
                    (self.transform_combo_nd, "height_transform", True),
                    (self.phase_unwrap_axis_combo, "unwrap_axis", True),
                    (self.surface_color_source_combo, "color_source", True),
                    (self.surface_color_transform_combo, "color_transform", True),
                    (self.colormap_combo_nd, "colormap", False),
                    (self.surface_rendering_combo, "rendering_policy", True),
                    (self.surface_projection_combo, "projection", True),
                    (self.surface_b_transform_combo, "surface_b_transform", True),
                    (self.surface_reference_combo, "reference_mode", True),
                ):
                    value = three_d.get(key)
                    index = combo.findData(value) if by_data else combo.findText(value) if isinstance(value, str) else -1
                    if index >= 0:
                        combo.setCurrentIndex(index)
                self._populate_point_mappings()
                for combo, key in (
                    (self.point_x_mapping_combo, "point_x"),
                    (self.point_y_mapping_combo, "point_y"),
                    (self.point_z_mapping_combo, "point_z"),
                    (self.point_color_mapping_combo, "point_color"),
                ):
                    index = combo.findData(three_d.get(key))
                    if index >= 0:
                        combo.setCurrentIndex(index)
                self.auto_range_checkbox_nd.setChecked(bool(three_d.get("auto_color", True)))
                self.surface_z_auto_checkbox.setChecked(bool(three_d.get("z_auto", True)))
                self.surface_projection_checkbox.setChecked(bool(three_d.get("bottom_projection", False)))
                self.surface_top_colorbar_checkbox.setChecked(bool(three_d.get("top_colorbar", False)))
                self.surface_opacity_slider.setValue(int(three_d.get("opacity", 100)))
                self.surface_b_opacity_slider.setValue(int(three_d.get("surface_b_opacity", 55)))
                self.surface_z_scale_slider.setValue(int(three_d.get("z_scale", 10)))
                self.surface_reference_value.setValue(float(three_d.get("reference_value", 0.0)))
                self.point_size_spin.setValue(float(three_d.get("point_size", 0.018)))
                self._nd_processing = ThreeDProcessing.from_dict(three_d.get("processing"))
                self._set_nd_processing_widgets(self._nd_processing)
                low = float(three_d.get("color_minimum", self.zmin_spin_nd.value()))
                high = float(three_d.get("color_maximum", self.zmax_spin_nd.value()))
                if np.isfinite([low, high]).all() and low < high:
                    self.zmin_spin_nd.setValue(low)
                    self.zmax_spin_nd.setValue(high)
            except (TypeError, ValueError, OverflowError):
                pass
            finally:
                for widget, previous in previous_signal_states:
                    widget.blockSignals(previous)
            self.zmin_spin_nd.setEnabled(not self.auto_range_checkbox_nd.isChecked())
            self.zmax_spin_nd.setEnabled(not self.auto_range_checkbox_nd.isChecked())
            self.surface_opacity_label.setText(f"{self.surface_opacity_slider.value()}%")
            self.surface_b_opacity_label.setText(f"{self.surface_b_opacity_slider.value()}%")
            self.surface_z_scale_label.setText(
                self.localizer.text("viewer.auto") if self.surface_z_auto_checkbox.isChecked()
                else f"{self.surface_z_scale_slider.value() / 10.0:.1f}×"
            )
            self._update_geometry_controls()
            self._rebuild_nd_plot()

    def restore_session_state(self, state: object) -> bool:
        """Restore one already-opened Viewer defensively and without write loops."""
        if self.experiment is None or not isinstance(state, dict):
            return False
        self._restoring_session = True
        try:
            self._restore_display_state(state.get("display"))
            pane = state.get("pane")
            if isinstance(pane, dict):
                layout = pane.get("layout")
                if isinstance(layout, str) and self.pane_layout_combo.findText(layout) >= 0:
                    self.pane_layout_combo.setCurrentText(layout)
                states = pane.get("states")
                if isinstance(states, dict):
                    for key, payload in states.items():
                        try:
                            pane_id = int(key)
                        except (TypeError, ValueError):
                            continue
                        if pane_id in self._pane_states:
                            self._apply_pane_state_payload(self._pane_states[pane_id], payload)
                active = pane.get("active")
                if isinstance(active, int) and active in self._pane_states:
                    self._activate_pane(active, capture=False)
                self.sync_trace_checkbox.setChecked(bool(pane.get("sync_trace", True)))
                self.sync_x_checkbox.setChecked(bool(pane.get("sync_x", False)))
                sizes = pane.get("sizes")
                if isinstance(sizes, list):
                    self._restore_pane_splitter_sizes(sizes)
                multi_sizes = pane.get("multi_sizes")
                if isinstance(multi_sizes, list) and len(multi_sizes) == self.multi_pane_splitter.count():
                    self.multi_pane_splitter.setSizes(multi_sizes)
                if not self.multi_pane_splitter.isHidden():
                    self._render_multi_panes()

            selection = state.get("trace_selection")
            if isinstance(selection, dict):
                self.log_entries.restore_selection(
                    selection.get("selected", []), active=selection.get("active"),
                    visible=selection.get("visible"), reference=selection.get("reference"),
                )
                color_mode = selection.get("color_mode")
                if isinstance(color_mode, str) and self.trace_color_combo.findText(color_mode) >= 0:
                    self.trace_color_combo.setCurrentText(color_mode)
            splitters = state.get("splitters")
            if isinstance(splitters, dict):
                if splitters.get("main_portrait", False) == self._portrait:
                    sizes = splitters.get("main")
                    if isinstance(sizes, list) and len(sizes) == 2 and sum(sizes) > 0:
                        self._restore_main_sizes({"main_sizes": sizes, "main_portrait": self._portrait})
                for splitter, key in ((self.right_splitter, "right"),
                                      (self.plot_1d_splitter, "plot_1d"), (self.plot_2d_splitter, "plot_2d")):
                    sizes = splitters.get(key)
                    if isinstance(sizes, list) and len(sizes) == splitter.count() and sum(sizes) > 0:
                        splitter.setSizes(sizes)
                ratio = splitters.get("trace_area_ratio")
                if isinstance(ratio, (int, float)):
                    self._restore_trace_area_ratio(float(ratio))
            windows = state.get("windows")
            cut_states = None
            if isinstance(windows, dict):
                self._restore_geometry(self, windows.get("viewer"))
                for dialog, key in ((self.metadata_dialog, "metadata"),
                                    (self.data_table_dialog, "data_table")):
                    window_state = windows.get(key)
                    if isinstance(window_state, dict):
                        self._restore_geometry(dialog, window_state)
                        if window_state.get("open") is True:
                            dialog.show()
                cut_states = windows.get("cuts")
            # Named View Presets store only scientific Cut/window state, not
            # full-session geometry. Accept that compact representation too.
            if not isinstance(cut_states, dict):
                cut_states = state.get("cuts")
            if isinstance(cut_states, dict):
                for axis, window in self._cut_windows.items():
                    cut_state = cut_states.get(axis)
                    if not isinstance(cut_state, dict):
                        continue
                    window.follow_main_plot_checkbox.setChecked(bool(cut_state.get("follow", True)))
                    window.always_on_top_checkbox.setChecked(bool(cut_state.get("always_on_top", False)))
                    if isinstance(windows, dict):
                        self._restore_geometry(window, cut_state)
                    if cut_state.get("open") is True:
                        self._show_cut_window(axis)
                    # Showing refreshes the live source grid. Apply the saved
                    # Cut coordinate afterward so the source's default
                    # crosshair does not overwrite the View/session position.
                    position = cut_state.get("position")
                    if isinstance(position, list) and len(position) == 2:
                        try:
                            window.set_position(float(position[0]), float(position[1]))
                        except (TypeError, ValueError):
                            pass
            analysis = state.get("analysis")
            if isinstance(analysis, dict):
                for combo, key in ((self.analysis_region_combo, "region"),
                                   (self.analysis_operation_combo, "operation")):
                    value = analysis.get(key)
                    if isinstance(value, str) and combo.findText(value) >= 0:
                        combo.setCurrentText(value)
                try:
                    self.analysis_window_spin.setValue(int(analysis.get("window", self.analysis_window_spin.value())))
                except (TypeError, ValueError):
                    pass
                target = analysis.get("target")
                self._analysis_target_id = target if isinstance(target, str) else None
            if isinstance(state.get("show_mark_values"), bool):
                self.show_mark_values_checkbox.setChecked(state["show_mark_values"])
            overlay_name = state.get("overlay_name")
            if isinstance(overlay_name, str):
                index = self.saved_overlay_combo.findText(overlay_name)
                if index >= 0:
                    self.saved_overlay_combo.setCurrentIndex(index)

            active = self._active_pane_id if self._active_pane_id in self._pane_states else 1
            if not self.multi_pane_splitter.isHidden():
                self._render_multi_panes()
            else:
                pane_state = self._pane_states.get(active)
                if pane_state is not None:
                    self._load_pane_controls(pane_state)
                    if pane_state.plot_mode == 0:
                        self.update_plot(preserve_view=True)
                        self.plot_widget.restore_trace_ranges(pane_state.x_range, pane_state.y_range)
                        view_box = None
                    elif pane_state.plot_mode == 1:
                        self._rebuild_2d_plot()
                        view_box = self.plot_2d_widget.view_box
                    else:
                        self._rebuild_nd_plot()
                        view_box = None
                    if view_box is not None and (pane_state.x_range is not None or pane_state.y_range is not None):
                        view_box.setRange(xRange=pane_state.x_range, yRange=pane_state.y_range, padding=0)
            self._apply_named_view_marks(state.get("marks"))
            if isinstance(analysis, dict):
                for combo, key in ((self.analysis_start_mark_combo, "start_mark"),
                                   (self.analysis_end_mark_combo, "end_mark")):
                    object_id = analysis.get(key)
                    index = combo.findData(object_id) if isinstance(object_id, str) else -1
                    if index >= 0:
                        combo.setCurrentIndex(index)
            display_state = state.get("display")
            if isinstance(display_state, dict) and display_state.get("mode") == "3d":
                self.open_3d_window()
            self._refresh_analysis_target()
            self._refresh_cut_windows()
            return True
        except Exception:
            return False
        finally:
            self._restoring_session = False

    def _apply_named_view_marks(self, payload: object, portable: bool = False) -> None:
        if not isinstance(payload, dict):
            return
        for pane_key, modes in payload.items():
            try:
                pane_id = int(pane_key)
            except (TypeError, ValueError):
                continue
            pane_state = self._pane_states.get(pane_id)
            if pane_state is None or not isinstance(modes, dict):
                continue
            for mode_key, entry in modes.items():
                try:
                    mode = int(mode_key)
                except (TypeError, ValueError):
                    continue
                manager = pane_state.mark_managers.get(mode)
                if manager is None or not manager.can_place or not isinstance(entry, dict):
                    continue
                own = self._portable_mark_context(manager.context_key) if portable else manager.context_key
                if entry.get("context") != self._mark_context_signature(own):
                    continue
                mark_state = entry.get("state")
                if not isinstance(mark_state, dict) or mark_state.get("mode") != manager.mode:
                    continue
                previous = manager.persistence_state()
                restored_count = manager.restore_persistence_state(mark_state)
                has_objects = bool(mark_state.get("marks") or mark_state.get("annotations"))
                if has_objects and restored_count == 0:
                    manager.restore_persistence_state(previous)
                    continue
                selected_id = entry.get("selected_id")
                manager.select_object(selected_id if isinstance(selected_id, str) else None)
                peaks = entry.get("half_peak")
                if isinstance(peaks, dict):
                    for object_id, values in peaks.items():
                        if not isinstance(object_id, str) or not isinstance(values, dict):
                            continue
                        try:
                            peak = HalfPeakResult(
                                extremum_x=float(values["extremum_x"]),
                                extremum_value=float(values["extremum_value"]),
                                baseline=float(values["baseline"]),
                                half_level=float(values["half_level"]),
                                left_crossing=float(values["left_crossing"]),
                                right_crossing=float(values["right_crossing"]),
                                width=float(values["width"]),
                                sample_index=int(values["sample_index"]),
                            )
                            manager.set_range_half_peak(object_id, peak)
                        except (KeyError, TypeError, ValueError, OverflowError):
                            continue
                if not self.multi_pane_splitter.isHidden():
                    frame = self._pane_frames.get(pane_id)
                    overlay = frame.mark_overlays.get(mode) if frame is not None else None
                elif pane_id == self._active_pane_id:
                    overlay = self._mark_overlays.get(mode)
                else:
                    overlay = None
                if overlay is not None:
                    self._sync_range_half_peak_visuals(manager, overlay)
                    overlay.render(manager.marks(), manager.annotations(), manager.selected_id,
                                   self.show_mark_values_checkbox.isChecked())
                self._persist_mark_manager(manager, pane_id)
        self._refresh_mark_ui()

    def _on_language_changed_limits(self, *_args) -> None:
        self._schedule_width_limits()

    def _schedule_width_limits(self) -> None:
        """Re-fit the sidebar width once the content settled (new language, mode, shown rows)."""
        timer = getattr(self, "_width_limits_timer", None)
        if timer is None:
            timer = self._width_limits_timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(60)
            timer.timeout.connect(self._content_settled)
        timer.start()

    def _content_settled(self) -> None:
        self._apply_controls_width_limits()
        # v1.1.0: portrait — the settings below the plot changed height (rows shown / hidden, a wrapped row,
        # another language): split the height again so they are never cut off.
        if getattr(self, "_portrait", False) and not getattr(self, "_portrait_user_sized", True):
            content = self.controls_scroll_area.widget()
            needed = content.sizeHint().height() if content is not None else 0
            if needed != getattr(self, "_portrait_fitted_for", None):
                self._fit_portrait_sizes()

    def _build_central_widget(self) -> None:
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(4, 4, 4, 4)

        self._portrait = False
        self._portrait_override: bool | None = None
        self._landscape_sizes: list[int] | None = None
        self.main_splitter = QSplitter(Qt.Horizontal)
        splitter = self.main_splitter

        # right: mode selector + controls/plot stack, over experiment summary
        self.right_splitter = QSplitter(Qt.Vertical)
        right_splitter = self.right_splitter

        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(4, 4, 4, 4)

        # v1.1.0: the toolbar rows wrap to a new line when the window is narrow (a 1080-px portrait screen),
        # so no row forces the window wider than the screen; a label stays with its control.
        from app.gui.flow_layout import WrapRow

        self.mode_row_host = WrapRow(spacing=6)
        self.mode_row_host.setObjectName("viewerModeRow")
        mode_row = self.mode_row_host.flow
        self.toggle_channels_button = QPushButton("\u25c0 Hide Controls")
        self.toggle_channels_button.setCheckable(True)
        self.toggle_channels_button.toggled.connect(self._on_toggle_channel_browser)
        mode_row.addWidget(self.toggle_channels_button)
        mode_row.addSpacing(6)
        plot_mode_label = QLabel("Plot Mode:")
        self.mode_combo = QComboBox()
        # 3D Surface lives in its own window (Analysis > 3D Surface...).
        self.mode_combo.addItems([
            self.localizer.text("viewer.one_d"),
            self.localizer.text("viewer.two_d"),
        ])
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.maximize_plot_button = make_icon_only(QToolButton(), "maximize", "Maximize Plot")
        self.maximize_plot_button.setCheckable(True)
        self.maximize_plot_button.toggled.connect(self._on_maximize_plot_toggled)
        mode_row.addWidget(_row_group(plot_mode_label, self.mode_combo, self.maximize_plot_button))
        mode_row.addSpacing(6)
        mark_tool_label = QLabel("Mark Tool:")
        self.mark_tool_combo = QComboBox()
        self.mark_tool_combo.setMinimumWidth(155)
        self.mark_tool_combo.addItem("Choose Mark", userData=None)
        for tool in MARK_TOOLS:
            self.mark_tool_combo.addItem(mark_tool_icon(tool), TOOL_LABELS[tool], userData=tool)
        self.mark_tool_combo.currentIndexChanged.connect(self._on_mark_tool_changed)
        mode_row.addWidget(_row_group(mark_tool_label, self.mark_tool_combo))
        self.add_mark_button = QPushButton("Add")
        self.add_mark_button.setCheckable(True)
        self.add_mark_button.setEnabled(False)
        self.add_mark_button.toggled.connect(self._on_add_mark_toggled)
        mode_row.addWidget(self.add_mark_button)
        self.delete_mark_button = QPushButton("Delete")
        self.delete_mark_button.setEnabled(False)
        self.delete_mark_button.clicked.connect(self._delete_selected_mark)
        mode_row.addWidget(self.delete_mark_button)
        self.clear_marks_button = QPushButton("Clear Tools")
        self.clear_marks_button.setEnabled(False)
        self.clear_marks_button.clicked.connect(self._clear_marks)
        mode_row.addWidget(self.clear_marks_button)
        self.marks_window_button = QPushButton("Marks")
        self.marks_window_button.setObjectName("marksWindowButton")
        self.marks_window_button.setToolTip("Show the Marks & Local Analysis window (or its place in the sidebar)")
        self.marks_window_button.clicked.connect(self._show_marks_panel)
        mode_row.addWidget(self.marks_window_button)
        central_layout.addWidget(self.mode_row_host)

        self.pane_controls_host = WrapRow(spacing=6)
        pane_controls = self.pane_controls_host.flow
        self.pane_layout_combo = QComboBox()
        self.pane_layout_combo.addItems(PANE_LAYOUTS)
        self.pane_layout_combo.setMinimumWidth(180)
        pane_controls.addWidget(_row_group(QLabel("Pane Layout:"), self.pane_layout_combo))
        self.sync_trace_checkbox = QCheckBox("Sync Trace")
        self.sync_trace_checkbox.setChecked(True)
        pane_controls.addWidget(self.sync_trace_checkbox)
        self.sync_x_checkbox = QCheckBox("Sync X Range")
        self.sync_x_checkbox.setChecked(False)
        pane_controls.addWidget(self.sync_x_checkbox)
        self.active_pane_label = QLabel("Active Pane: 1")
        self.active_pane_label.setStyleSheet("color: %s;" % STATUS["pane_label"])
        pane_controls.addWidget(self.active_pane_label)
        self.reset_layout_button = QPushButton("Reset Layout")
        self.reset_layout_button.clicked.connect(self._reset_pane_geometry)
        pane_controls.addWidget(self.reset_layout_button)
        self._pane_controls_layout = pane_controls      # the View Preset bar joins this row (built later)
        pane_controls.addStretch(1)
        central_layout.addWidget(self.pane_controls_host)

        self.mode_stack = QStackedWidget()
        self.mode_stack.addWidget(self._build_1d_page())
        self.mode_stack.addWidget(self._build_2d_page())
        self._nd_plot_page = self._build_nd_page()
        top_layout.addWidget(self.mode_stack)

        # 2026-12-05: in a multi-pane layout the Trace / Sweep row sits here, where it is in a single pane; the
        # jump acts on the active pane (all panes with Sync Trace)
        self.multi_trace_row_host = QWidget()
        self.multi_trace_row_host.setObjectName("multiTraceRowHost")
        multi_row_layout = QVBoxLayout(self.multi_trace_row_host)
        multi_row_layout.setContentsMargins(0, 0, 0, 0)
        self.multi_trace_row_host.hide()
        top_layout.addWidget(self.multi_trace_row_host)

        self.multi_pane_splitter = QSplitter(Qt.Vertical)
        self.pane_grid_host = QWidget()
        self.pane_grid = QVBoxLayout(self.pane_grid_host)
        self.pane_grid.setContentsMargins(0, 0, 0, 0)
        self.pane_grid.setSpacing(0)
        self.multi_pane_splitter.addWidget(self.pane_grid_host)
        self.multi_pane_splitter.setStretchFactor(0, 4)
        self.multi_pane_splitter.hide()
        top_layout.addWidget(self.multi_pane_splitter)

        self.marks_widget = self._build_marks_widget()
        self.controls_panel = self._build_controls_panel()
        splitter.addWidget(self.controls_panel)
        self._apply_controls_width_limits()
        self.localizer.language_changed.connect(self._on_language_changed_limits)
        self._controls_content_watch = self.controls_scroll_area.widget()
        if self._controls_content_watch is not None:
            self._controls_content_watch.installEventFilter(self)
        self._channel_browser_last_width = 280

        right_splitter.addWidget(top)

        self.metadata_dialog = MetadataDialog(self.comment_store, self)
        self.summary_text = self.metadata_dialog.summary_text
        self.data_table_widget = self._build_data_table_widget()
        self.data_table_dialog = self._create_tool_dialog("Data Table", self.data_table_widget, 720, 460)
        right_splitter.setStretchFactor(0, 1)

        splitter.addWidget(right_splitter)
        # Plot side gets the large majority of horizontal space too;
        # channel browser defaults to a modest width and can be
        # dragged smaller/larger or hidden entirely via the toggle
        # button above.
        splitter.setSizes([280, 920])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        central_layout.addWidget(splitter)
        self.setCentralWidget(central)
        self._plot_layout_state: dict | None = None
        self.pane_layout_combo.currentTextChanged.connect(self._on_pane_layout_changed)
        self.sync_trace_checkbox.toggled.connect(self._on_sync_trace_toggled)
        self.sync_x_checkbox.toggled.connect(lambda _checked: self.workspace_state_changed.emit())
        for splitter in (self.main_splitter, self.right_splitter, self.plot_1d_splitter,
                         self.plot_2d_splitter, self.multi_pane_splitter):
            splitter.splitterMoved.connect(lambda *_args: self.workspace_state_changed.emit())
        self.plot_1d_splitter.splitterMoved.connect(lambda *_args: self._remember_trace_area_ratio())
        self.main_splitter.splitterMoved.connect(self._on_main_splitter_moved)
        self.multi_pane_splitter.splitterMoved.connect(lambda *_args: self._remember_trace_area_ratio())

    def _create_tool_dialog(self, title: str, content: QWidget, width: int, height: int) -> QDialog:
        dialog = QDialog(self, Qt.Window)
        dialog.setWindowTitle(title)
        dialog.setModal(False)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(content)
        dialog.resize(width, height)
        return dialog

    def _show_metadata_dialog(self) -> None:
        self.metadata_dialog.show()
        self.metadata_dialog.raise_()
        self.metadata_dialog.activateWindow()
        self.workspace_state_changed.emit()

    def _show_data_table_dialog(self) -> None:
        self.data_table_dialog.show()
        self.data_table_dialog.raise_()
        self.data_table_dialog.activateWindow()
        self.workspace_state_changed.emit()

    def _open_node_antinode_window(self) -> None:
        """Compatibility entry point; coarse analysis now lives in the unified window."""
        self._open_coarse_in_analysis()

    def _open_coarse_in_analysis(self) -> None:
        if self._fitting_in_child():
            self._open_fitting_process(coarse=True)
            return
        self._open_yig_fitting_window()
        if self.experiment is None:
            return
        window = self._yig_fitting_windows.get(self.experiment.data_identity)
        if window is None:
            return
        window.tabs.setCurrentIndex(3)
        window.phase_panel.chk_coarse_enabled.setChecked(True)

    def _prepare_matplotlib_cache(self) -> None:
        if os.environ.get("MPLCONFIGDIR"):
            return
        # Rebuildable font cache: kept out of the user data folder.
        app_cache = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
        if app_cache:
            cache_dir = Path(app_cache) / "matplotlib"
            try:
                cache_dir.mkdir(parents=True, exist_ok=True)
                os.environ["MPLCONFIGDIR"] = str(cache_dir)
            except OSError:
                pass

    _analysis_prewarmed = False

    def _prewarm_analysis_modules(self) -> None:
        """Import the heavy analysis modules (matplotlib, scipy.ndimage, the fitting window) on a
        background thread once, so the first Analysis window opens without the ~1 s import."""
        if MainWindow._analysis_prewarmed:
            return
        MainWindow._analysis_prewarmed = True
        self._prepare_matplotlib_cache()

        def work() -> None:
            try:
                import app.gui.yig_fitting_window  # noqa: F401
                from matplotlib.backends.backend_agg import FigureCanvasAgg
                from matplotlib.figure import Figure

                figure = Figure()
                FigureCanvasAgg(figure)
                axes = figure.add_subplot(1, 1, 1)
                axes.set_xlabel("x")
                figure.canvas.draw()
            except Exception:
                pass

        threading.Thread(target=work, name="analysis-prewarm", daemon=True).start()

    def _fitting_in_child(self) -> bool:
        """The analysis window runs in the 3D process (so fitting never stalls the Viewer),
        except while a Network Workspace is in use: sharing it needs the window here."""
        if self.experiment is None or self._three_d_in_process():
            return False
        if getattr(self, "_network_mirror", False):
            return False
        try:
            from app.network.workspace import workspace

            if workspace().role != "offline":
                return False
        except Exception:
            return False
        return Path(str(self.experiment.source_path)).is_file()

    def _open_fitting_process(self, coarse: bool = False) -> None:
        if self.experiment is None:
            return
        host = self._three_d_host()
        host.open_fitting(str(self.experiment.source_path), coarse=coarse)
        host.relay_network()
        self._journal_operation("YIG Mirror Analysis opened (separate process)")

    # ---- Animation Demo (v1.1.0) -----------------------------------------------------------------------------
    def _animation_start(self) -> dict:
        """What the Animation Demo starts from: this Viewer's channel and trace."""
        try:
            trace = self._fitting_trace_snapshot()
        except Exception:
            trace = {}
        return {"channel": trace.get("channel"), "entry": int(trace.get("entry") or 0)}

    def open_animation_window(self, *_args, start: dict | None = None):
        """Analysis › Animation Demo…: in the analysis child process (like 3D), here when that is off."""
        if self.experiment is None:
            return None
        start = start or self._animation_start()
        if self._fitting_in_child():
            host = self._three_d_host()
            host.open_animation(str(self.experiment.source_path), start)
            host.relay_network()
            self._journal_operation("Animation Demo opened (separate process)")
            return None
        return self.show_animation_window(start)

    def send_to_animation(self, data: dict):
        """A fit result for the Animation Demo ("Send to Animation Demo" in a fitting window)."""
        window = self.show_animation_window()
        window.receive(data)
        return window

    def show_animation_window(self, start: dict | None = None):
        from app.animation.window import AnimationWindow

        window = getattr(self, "_animation_window", None)
        if window is None:
            window = self._animation_window = AnimationWindow(self, start or self._animation_start())
            window.closed.connect(lambda: setattr(self, "_animation_window", None))
            self.localizer.bind(window)
        window.showNormal()
        window.raise_()
        window.activateWindow()
        self._journal_operation("Animation Demo opened")
        return window

    def _fitting_trace_snapshot(self) -> dict:
        """What the analysis window's "From Viewer" needs: this Viewer's current trace."""
        if self.experiment is None:
            return {"identity": None}
        from app.gui.yig_fitting_window import YigMirrorFittingWindow

        channel, entry = YigMirrorFittingWindow._viewer_trace(self)
        return {
            "identity": self.experiment.data_identity,
            "channel": channel,
            "entry": int(entry),
            "selection": [int(index) for index in self.trace_selection.ordered_selection()],
        }

    def _open_yig_fitting_window(self) -> None:
        if self.experiment is None:
            return
        if self._fitting_in_child():
            self._open_fitting_process()
            return None
        self._journal_operation("YIG Mirror Analysis opened")
        identity = self.experiment.data_identity
        window = self._yig_fitting_windows.get(identity)
        if window is not None:
            window.show()
            window.raise_()
            window.activateWindow()
            return
        self._prepare_matplotlib_cache()
        from app.gui.yig_fitting_window import YigMirrorFittingWindow

        window = YigMirrorFittingWindow(self.experiment, self)
        self._yig_fitting_windows[identity] = window
        window_ref = weakref.ref(window)
        window.destroyed.connect(
            lambda _obj=None, key=identity, ref=window_ref: self._forget_yig_fitting_window(key, ref)
        )
        window.show()
        window.raise_()
        return window

    def _open_compare_window(self) -> None:
        self._journal_operation("Compare Traces opened")
        window = getattr(self, "_compare_window", None)
        from shiboken6 import isValid

        if window is not None and not (isValid(window) and window.isVisible()):
            window = self._compare_window = None          # closed: it is being deleted, open a new one
        if window is not None:
            window.show()
            window.raise_()
            window.activateWindow()
            return
        from app.gui.compare_window import CompareWindow

        window = CompareWindow(self.experiment, self)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.destroyed.connect(lambda *_a: setattr(self, "_compare_window", None))
        self._compare_window = window
        self.localizer.bind(window)
        window.show()
        window.raise_()

    def _journal_operation(self, label: str, **details) -> None:
        callback = self.operation_journal
        if callable(callback):
            callback(label, **details)

    # ---- screen annotation -----------------------------------------------------

    def _install_annotation(self) -> None:
        """Pen / laser overlay on the Viewer plots (display only, never saved)."""
        from app.gui.annotation import AnnotationSession, lock_widgets

        self.annotation = AnnotationSession(
            self, self.annotation_button,
            regions=lambda: [([self.mode_stack, self.multi_pane_splitter], False)],
            lock=lock_widgets(
                [self.mode_combo, self.pane_layout_combo, self.maximize_plot_button,
                 self.reset_layout_button],
                [self.multi_pane_splitter],
            ),
            localizer=self.localizer,
        )

    # ---- 3D Surface analysis window ------------------------------------------

    def _three_d_active(self) -> bool:
        window = getattr(self, "_three_d_window", None)
        return window is not None and window.isVisible()

    def _three_d_in_process(self) -> bool:
        from app.gui.three_d_process import process_mode_enabled

        return not process_mode_enabled()

    def _three_d_host(self):
        """The isolated 3D process for this Viewer (created on first use)."""
        if getattr(self, "_three_d_process", None) is None:
            from app.gui.three_d_process import ThreeDProcessHost
            from app.settings.store import add_settings_listener

            self._three_d_process = ThreeDProcessHost(self)
            self._three_d_process.crashed.connect(self._on_3d_process_crashed)
            self._three_d_process.message.connect(self._on_3d_process_message)
            self._three_d_settings_listener = lambda: self._three_d_process.send({"cmd": "settings"})
            add_settings_listener(self._three_d_settings_listener)
            from app.gui.network_panel import status_summary
            from app.network.workspace import workspace

            relay = lambda: self._three_d_process.send({"cmd": "network", "status": status_summary()})
            workspace().changed.connect(relay)
            self._three_d_process.relay_network = relay
        return self._three_d_process

    def _release_three_d_hooks(self) -> None:
        """Unhook this Viewer from the process-wide settings and network notifications;
        otherwise every Viewer that ever opened 3D stays referenced for the whole session."""
        listener = getattr(self, "_three_d_settings_listener", None)
        if listener is not None:
            from app.settings.store import remove_settings_listener
            remove_settings_listener(listener)
            self._three_d_settings_listener = None
        host = getattr(self, "_three_d_process", None)
        relay = getattr(host, "relay_network", None)
        if relay is not None:
            try:
                from app.network.workspace import workspace
                workspace().changed.disconnect(relay)
            except Exception:
                pass

    def _open_3d_process(self) -> None:
        if self.experiment is None:
            return
        self._flush_display_state()
        state = self._three_d_state()
        host = self._three_d_host()
        host.show(str(self.experiment.source_path), state)
        host.relay_network()
        self._journal_operation("3D Surface window opened (separate process)")

    def _on_3d_process_message(self, message: dict) -> None:
        if message.get("cmd") == "trace_request":
            try:
                trace = self._fitting_trace_snapshot()
            except Exception:
                trace = {"identity": None}
            self._three_d_host().send({"cmd": "trace_reply", "id": message.get("id"), "trace": trace})
            return
        if message.get("cmd") == "journal":
            details = message.get("details") if isinstance(message.get("details"), dict) else {}
            self._journal_operation(str(message.get("label", "")), **details)
            return
        if message.get("cmd") == "show_network":
            from app.gui.network_panel import open_network_panel

            open_network_panel(self)
        elif message.get("cmd") == "show_settings":
            from app.settings.dialog import show_settings

            page = message.get("page")
            show_settings(page if page in ("general", "appearance", "three_d", "debug", "about") else None,
                          self, self.localizer, getattr(self, "theme_manager", None))

    def _on_3d_process_crashed(self, reason: str) -> None:
        self._journal_operation(f"3D Surface process ended unexpectedly ({reason})")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(self.localizer.text("three_d.crash_title"))
        box.setText(self.localizer.text("three_d.crash_text"))
        box.setDetailedText(reason)
        reopen = box.addButton(self.localizer.text("three_d.reopen"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.setModal(False)
        opened = set(getattr(self._three_d_process, "opened", ()) or {"3d"})

        def reopen_windows(button) -> None:
            if button is not reopen:
                return
            if "3d" in opened:
                self._open_3d_process()
            if "fitting" in opened:
                self._open_fitting_process()
            if "animation" in opened:
                self.open_animation_window()

        box.buttonClicked.connect(reopen_windows)
        box.show()

    def _show_3d_window(self):
        """Create (once) and show the 3D window without rebuilding the scene."""
        from app.gui.three_d_window import ThreeDAnalysisWindow

        if not self._three_d_in_process():
            # Restoring a saved 3D view: open it in the isolated 3D process once
            # the rest of the saved state has been applied.
            QTimer.singleShot(0, self._open_3d_process)
            return None

        if self._three_d_window is None:
            self._three_d_window = ThreeDAnalysisWindow(self, self._nd_controls_page, self._nd_plot_page)
            self._three_d_window.closed.connect(self._on_3d_window_closed)
            self.localizer.bind(self._three_d_window)
        self._three_d_window.update_title()
        self._three_d_window.refresh_export_style()
        self._three_d_window.show()
        self._three_d_window.raise_()
        self._three_d_window.activateWindow()
        return self._three_d_window

    def open_3d_window(self, *_args):
        if self.experiment is None:
            return None
        if not self._three_d_in_process():
            self._open_3d_process()
            return None
        window = self._show_3d_window()
        self._journal_operation("3D Surface window opened")
        self.nd_plot_stack.setCurrentIndex(2)
        self._rebuild_nd_plot()
        self._apply_surface_projection()
        return window

    def _on_3d_window_closed(self) -> None:
        renderer = getattr(self, "nd_surface_renderer", None)
        if renderer is not None and renderer.is_preparing:
            renderer.clear()
        self._journal_operation("3D Surface window closed")

    def three_d_export_style(self) -> str:
        store = getattr(self.localizer, "store", None)
        getter = getattr(store, "three_d_export_style", None)
        return getter() if callable(getter) else "publication"

    def _render_3d_publication(self, image_format: str = "png") -> bytes | None:
        from app.visualization3d.publication_style import render_renderer_publication

        try:
            return render_renderer_publication(
                self.nd_surface_renderer, image_format=image_format,
                plot_colors=self._current_export_plot_colors(),
            )
        except Exception as error:
            self.statusBar().showMessage(f"3D publication export failed: {error}", 6000)
            return None

    def _current_export_plot_colors(self):
        manager = getattr(self, "theme_manager", None) or get_theme_manager()
        from app.theme import WHITE_PLOT
        return manager.export_plot_colors if manager is not None else WHITE_PLOT

    def _render_3d_image_for_export(self) -> QImage | None:
        if not self._has_3d_scene():
            self.statusBar().showMessage("No 3D scene is available for export.", 4000)
            return None
        if self.three_d_export_style() == "publication":
            data = self._render_3d_publication("png")
            if data:
                image = QImage.fromData(data, "PNG")
                if not image.isNull():
                    return image
        return self._render_3d_export_image()

    def copy_3d_plot(self) -> None:
        image = self._render_3d_image_for_export()
        if image is not None:
            QGuiApplication.clipboard().setImage(image)
            target = self._three_d_window.statusBar() if self._three_d_window else self.statusBar()
            target.showMessage(self.localizer.text("viewer.copied_3d"), 3000)

    def save_3d_plot_dialog(self) -> None:
        if not self._has_3d_scene():
            return
        publication = self.three_d_export_style() == "publication"
        filters = ("PNG image (*.png);;PDF document (*.pdf);;SVG image (*.svg)" if publication
                   else "PNG image (*.png);;SVG image (*.svg)")
        path, selected = QFileDialog.getSaveFileName(
            self._three_d_window or self, self.localizer.text("viewer.save_3d"),
            f"{self._drag_share_filename(None, False)}.png", filters,
        )
        if not path:
            return
        target = Path(path)
        if not target.suffix:
            target = target.with_suffix(".pdf" if "PDF" in selected else ".svg" if "SVG" in selected else ".png")
        ok = False
        if publication:
            data = self._render_3d_publication(target.suffix.lower().lstrip("."))
            if data:
                try:
                    target.write_bytes(data)
                    ok = True
                except OSError:
                    ok = False
        else:
            image = self._render_3d_export_image()
            if image is not None:
                ok = (write_raster_svg(image, str(target)) if target.suffix.lower() == ".svg"
                      else write_png(image, str(target)))
        if not ok:
            QMessageBox.warning(self._three_d_window or self, self.localizer.text("viewer.save_3d"),
                                "The 3D plot could not be saved.")

    def _forget_yig_fitting_window(self, identity: str, window_ref) -> None:
        if self._yig_fitting_windows.get(identity) is window_ref():
            self._yig_fitting_windows.pop(identity, None)

    # ---- plot copy and image export ---------------------------------------

    def _is_multi_pane_export(self) -> bool:
        return (
            not self.multi_pane_splitter.isHidden()
            and self._pane_count(self.pane_layout_combo.currentText()) > 1
        )

    def _drag_share_all_panes(self) -> bool:
        return self._is_multi_pane_export() and self.plot_interaction_controls.scope == "all"

    def _set_drag_share_mode(self, enabled: bool) -> None:
        self.plot_interaction_controls.set_share_mode(enabled)
        self.plot_interaction_controls.set_multi_pane_available(self._is_multi_pane_export())

    def set_3d_share_mode(self, enabled: bool) -> None:
        """Pointer (False) or Drag to Share (True) in the 3D Surface window."""
        self._three_d_share_mode = bool(enabled)
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer._share_mode = self._three_d_share_mode

    def _update_export_action_labels(self) -> None:
        """Keep the native File menu honest about the current pane scope."""
        multi = self._is_multi_pane_export()
        self.copy_plot_action.setText("Copy Active Pane" if multi else "Copy Plot")
        self.save_plot_action.setText("Save Active Pane As..." if multi else "Save Plot As...")
        self.copy_all_panes_action.setEnabled(multi)
        self.save_all_panes_action.setEnabled(multi)
        self.export_animation_action.setEnabled(self.log_entries.row_count() > 1)

    def _register_export_surface(self, surface: QWidget, plot_item, pane_id: int | None = None) -> None:
        """Attach shared shortcuts and augment this plot's native menu."""
        # QAction keeps the command metadata and is shared by menus.  Qt's
        # shortcut listeners live on the actual plot canvases, so Copy in a
        # table or text editor remains that widget's native Copy operation.
        for action in (self.copy_plot_action, self.copy_all_panes_action):
            shortcut = QShortcut(action.shortcut(), surface)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action.trigger)
            self._plot_shortcuts.append(shortcut)
        surface.setContextMenuPolicy(Qt.CustomContextMenu)
        surface.customContextMenuRequested.connect(
            lambda point, widget=surface, item=plot_item, pane=pane_id:
            self._show_plot_context_menu(widget, item, point, pane)
        )
        self._drag_share_controllers.append(
            DragShareController(
                surface, pane_id, self._drag_share_manager,
                self._render_drag_share_payload,
                lambda: self.plot_interaction_controls.share_mode and self._drag_share_is_available(),
                self._drag_share_all_panes,
                self,
            )
        )

    def _show_plot_context_menu(self, surface: QWidget, plot_item, point: QPoint,
                                pane_id: int | None) -> None:
        """Augment pyqtgraph's standard menu for the right-clicked pane.

        The pyqtgraph navigation actions are reused, rather than reimplemented.
        A fresh wrapper menu only prevents repeated right-clicks from
        accumulating duplicate actions while retaining View All, axes, mouse
        mode and plot options.
        """
        menu = self._build_plot_context_menu(surface, plot_item, pane_id)
        menu.exec(surface.mapToGlobal(point))

    def _build_plot_context_menu(self, surface: QWidget, plot_item,
                                 pane_id: int | None) -> QMenu:
        """Build one ephemeral augmented menu for a plot surface.

        Kept separate from ``_show_plot_context_menu`` so the exact command
        composition can be regression tested without simulating a native menu
        event.
        """
        self._update_export_action_labels()
        self._context_export_pane_id = pane_id or self._active_pane_id
        menu = QMenu(surface)
        # 2026-12-05 order: View All, X / Y axis, Mouse Mode, Plot Options first; then copy, save, export.
        # pyqtgraph's own navigation actions are reused (not reimplemented); its generic "Export..." is replaced
        # by LabLogViewer's explicit Save Plot / Export Data commands.
        view_box = plot_item.getViewBox() if plot_item is not None else None
        if view_box is not None:
            native_menu = view_box.getMenu(None)
            if native_menu is not None:
                menu.addActions(native_menu.actions())
        if plot_item is not None:
            plot_options = plot_item.getMenu()
            if plot_options is not None and plot_options.actions():
                menu.addMenu(plot_options)
            scene = plot_item.scene()
            if scene is not None and getattr(scene, "contextMenu", None):
                # pyqtgraph's own "Export..." is always scene.contextMenu[0]; it is merged into Export Data… (one
                # export item). Matched by identity, not by its text, which may be translated (Export…, 匯出⋯).
                native_export = scene.contextMenu[0] if scene.contextMenu else None
                menu.addActions([action for action in scene.contextMenu if action is not native_export])
        if menu.actions():
            menu.addSeparator()
        if self._is_multi_pane_export():
            self.copy_context_action.setText("Copy This Pane")
            self.save_context_action.setText("Save This Pane As...")
            menu.addAction(self.copy_context_action)
            menu.addAction(self.copy_all_panes_action)
            menu.addSeparator()
            menu.addAction(self.save_context_action)
            menu.addAction(self.save_all_panes_action)
        else:
            self.copy_context_action.setText("Copy Plot")
            self.save_context_action.setText("Save Plot As...")
            menu.addAction(self.copy_plot_action)
            menu.addAction(self.save_plot_action)
        menu.addAction(self.export_data_context_action)
        return menu

    def _copy_context_pane(self) -> None:
        self._copy_pane(self._context_export_pane_id or self._active_pane_id)

    def _save_context_pane(self) -> None:
        self._save_pane_dialog(self._context_export_pane_id or self._active_pane_id)

    def _single_export_surface(self) -> QWidget | None:
        if self.mode_combo.currentIndex() == 0:
            return self.plot_widget.plot_widget
        if self.mode_combo.currentIndex() == 1:
            return self.plot_2d_widget.graphics_widget
        if self._three_d_active():
            if self.nd_plot_stack.currentIndex() == 2:
                return None
            return (
                self.plot_2d_widget_nd.graphics_widget
                if self.nd_plot_stack.currentIndex() == 1
                else self.plot_widget_nd.plot_widget
            )
        return None

    def _single_export_controller(self):
        mode = self.mode_combo.currentIndex()
        if mode == 0:
            return self.plot_widget
        if mode == 1:
            return self.plot_2d_widget
        if mode == 2:
            if self.nd_plot_stack.currentIndex() == 1:
                return self.plot_2d_widget_nd
            if self.nd_plot_stack.currentIndex() == 0:
                return self.plot_widget_nd
        return None

    def _pane_export_controller(self, pane_id: int):
        frame = self._pane_frames.get(pane_id)
        state = self._pane_states.get(pane_id)
        if frame is None or state is None:
            return None
        return frame.plot_2d if state.plot_mode == 1 else frame.plot_1d

    def _plot_export_context(self, controller):
        manager = self.theme_manager
        if (controller is None or manager is None
                or manager.scientific_plot_appearance == manager.export_plot_background):
            return None
        temporary = getattr(controller, "temporary_scientific_plot_appearance", None)
        if not callable(temporary):
            return None
        return lambda: temporary(manager.export_plot_colors)

    def _export_background_color(self) -> str:
        if self.theme_manager is None:
            return WHITE_PLOT.background
        return self.theme_manager.export_plot_colors.background

    def _pane_export_surface(self, pane_id: int) -> QWidget | None:
        frame = self._pane_frames.get(pane_id)
        state = self._pane_states.get(pane_id)
        if frame is None or state is None:
            return None
        return frame.plot_2d.graphics_widget if state.plot_mode == 1 else frame.plot_1d.plot_widget

    @staticmethod
    def _safe_rect(rect: QRect) -> QRect:
        return QRect(rect.x(), rect.y(), max(1, rect.width()), max(1, rect.height()))

    def _virtual_multi_pane_rects(self, layout_name: str, sizes: list[list[int]], width: int, height: int) -> dict[int, QRect]:
        """Reconstruct logical pane bounds while an active pane is maximized."""
        full = QRect(0, 0, max(1, width), max(1, height))

        def split(rect: QRect, orientation: Qt.Orientation, values: list[int]) -> tuple[QRect, QRect]:
            first, second = (values + [1, 1])[:2]
            total = max(1, first + second)
            if orientation == Qt.Horizontal:
                first_width = max(1, round(rect.width() * first / total))
                return (
                    QRect(rect.x(), rect.y(), first_width, rect.height()),
                    QRect(rect.x() + first_width, rect.y(), max(1, rect.width() - first_width), rect.height()),
                )
            first_height = max(1, round(rect.height() * first / total))
            return (
                QRect(rect.x(), rect.y(), rect.width(), first_height),
                QRect(rect.x(), rect.y() + first_height, rect.width(), max(1, rect.height() - first_height)),
            )

        root = sizes[0] if sizes else [1, 1]
        if layout_name == TWO_SIDE:
            left, right = split(full, Qt.Horizontal, root)
            return {1: left, 2: right}
        if layout_name == TWO_STACKED:
            top, bottom = split(full, Qt.Vertical, root)
            return {1: top, 2: bottom}
        if layout_name == THREE_PANES:
            top, bottom = split(full, Qt.Vertical, root)
            left, right = split(bottom, Qt.Horizontal, sizes[1] if len(sizes) > 1 else [1, 1])
            return {1: top, 2: left, 3: right}
        top, bottom = split(full, Qt.Vertical, root)
        top_left, top_right = split(top, Qt.Horizontal, sizes[1] if len(sizes) > 1 else [1, 1])
        bottom_left, bottom_right = split(bottom, Qt.Horizontal, sizes[2] if len(sizes) > 2 else [1, 1])
        return {1: top_left, 2: top_right, 3: bottom_left, 4: bottom_right}

    def _all_pane_render_surfaces(self) -> tuple[list[PaneRenderSurface], QSize]:
        """Return plot-only pane surfaces and their visible or saved workspace layout."""
        host = self.pane_grid_host
        width, height = max(1, host.width()), max(1, host.height())
        count = self._pane_count(self.pane_layout_combo.currentText())
        if self._multi_pane_maximized and self._plot_layout_state is not None:
            layout_name = self._plot_layout_state.get("pane_layout", self.pane_layout_combo.currentText())
            rects = self._virtual_multi_pane_rects(
                layout_name, self._plot_layout_state.get("pane_sizes", []), width, height
            )
        else:
            rects = {}
            for pane_id in range(1, count + 1):
                surface = self._pane_export_surface(pane_id)
                if surface is None:
                    continue
                position = surface.mapTo(host, QPoint(0, 0))
                rects[pane_id] = self._safe_rect(QRect(position, surface.size()))
        surfaces = []
        for pane_id in range(1, count + 1):
            surface = self._pane_export_surface(pane_id)
            rect = rects.get(pane_id)
            if surface is not None and rect is not None:
                surfaces.append(PaneRenderSurface(
                    surface, self._safe_rect(rect),
                    appearance_context=self._plot_export_context(
                        self._pane_export_controller(pane_id)
                    ),
                ))
        return surfaces, QSize(width, height)

    def _pane_render_surfaces(self, pane_id: int | None = None, *, all_panes: bool = False) -> tuple[list[PaneRenderSurface], QSize]:
        if all_panes and self._is_multi_pane_export():
            return self._all_pane_render_surfaces()
        surface = self._pane_export_surface(pane_id or self._active_pane_id) if self._is_multi_pane_export() else self._single_export_surface()
        if surface is None:
            return [], QSize(1, 1)
        size = QSize(max(1, surface.width()), max(1, surface.height()))
        controller = (self._pane_export_controller(pane_id or self._active_pane_id)
                      if self._is_multi_pane_export() else self._single_export_controller())
        return [PaneRenderSurface(
            surface, QRect(0, 0, size.width(), size.height()),
            appearance_context=self._plot_export_context(controller),
        )], size

    def _drag_share_is_available(self) -> bool:
        """Marks own their placement drag; ordinary plot drags may share."""
        return self.experiment is not None and self._pending_mark_tool is None

    def _drag_share_filename(self, pane_id: int | None, all_panes: bool) -> str:
        """Build a useful destination filename from display-only plot context."""
        if self.experiment is None:
            return "LabLogViewer_plot"
        if all_panes:
            suffix = "AllPanes"
        elif self._is_multi_pane_export() and pane_id is not None:
            suffix = f"Pane{pane_id}"
        else:
            suffix = "Plot"
        channel = ""
        mode = self._export_mode_for_pane(pane_id or self._active_pane_id)
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            state = self._pane_states[pane_id]
            if mode == 1:
                channel = state.z_name
            elif isinstance(state.y_axis, dict):
                channel = str(state.y_axis.get("name") or state.y_axis.get("base_channel") or "")
            else:
                channel = str(state.y_axis or "")
        elif mode == 1:
            channel = self.z_combo_2d.currentText()
        else:
            candidate = self.y_combo.currentData()
            channel = candidate.base_channel if candidate is not None else self.y_combo.currentText()
        # Keep the routing suffix even when a verbose channel display name
        # needs shortening for a desktop file destination.
        prefix = safe_filename("_".join(str(part) for part in (self.experiment.display_name, channel) if part))
        return safe_filename(f"{prefix[:100]}_{suffix}")

    def _has_3d_scene(self) -> bool:
        return (self._three_d_active()
                and self.nd_plot_stack.currentIndex() == 2
                and self.nd_surface_renderer is not None
                and (self.nd_surface_renderer._source_height_grid is not None
                     or self.nd_surface_renderer._point_cloud is not None))

    def _render_3d_export_image(self) -> QImage | None:
        try:
            if not self._has_3d_scene():
                raise ValueError("No 3D scientific view is available for export.")
            image = self._with_3d_export_colors(self.nd_surface_renderer.render_plot_image)
            if image.isNull():
                raise ValueError("The native 3D renderer produced no image.")
            return image
        except Exception as error:
            self.statusBar().showMessage(f"3D export failed: {error}", 5000)
            return None

    def _with_3d_export_colors(self, render):
        """v1.0.11: the screen-style 3D capture uses the export colours (Settings: export plot "Always white" /
        "Follow theme"), then puts the on-screen colours back."""
        renderer = self.nd_surface_renderer
        manager = getattr(self, "theme_manager", None) or get_theme_manager()
        apply = getattr(renderer, "apply_scientific_plot_appearance", None)
        if manager is None or not callable(apply) \
                or manager.scientific_plot_appearance == manager.export_plot_background:
            return render()
        apply(manager.export_plot_colors)
        try:
            return render()
        finally:
            apply(manager.plot_colors)

    def _show_3d_export_menu(self, global_position: QPoint) -> None:
        menu = QMenu(self._three_d_window or self)
        menu.addAction(self.localizer.text("viewer.copy_3d"), self.copy_3d_plot)
        menu.addAction(self.localizer.text("viewer.save_3d"), self.save_3d_plot_dialog)
        menu.exec(global_position)

    def _start_3d_share_drag(self) -> None:
        if not self._drag_share_is_available():
            return
        image = self._render_3d_image_for_export()          # v1.0.11: same picture as Copy (style + colours)
        if image is None:
            return
        filename = self._drag_share_filename(None, False)
        try:
            self._drag_share_manager.start_drag(self.nd_surface_renderer, image, filename)
        except OSError as error:
            self.statusBar().showMessage(f"3D sharing failed: {error}", 5000)

    def _render_drag_share_payload(self, pane_id: int | None, all_panes: bool) -> tuple[object, str] | None:
        """Produce the one lazy graphical payload used by native drag/drop."""
        surfaces, size = self._pane_render_surfaces(pane_id, all_panes=all_panes)
        if not surfaces:
            self.statusBar().showMessage("No plot is available to share.", 3000)
            return None
        image = render_composite_image(surfaces, size, background=self._export_background_color())
        if image.isNull():
            self.statusBar().showMessage("The plot image could not be prepared for sharing.", 3000)
            return None
        self.statusBar().showMessage(
            "Sharing all panes." if all_panes else "Sharing this plot pane.", 2500
        )
        return image, self._drag_share_filename(pane_id, all_panes)

    def _copy_active_pane(self) -> None:
        self._copy_pane(self._active_pane_id)

    def _copy_pane(self, pane_id: int) -> None:
        surfaces, size = self._pane_render_surfaces(pane_id)
        if not surfaces:
            self.statusBar().showMessage("No plot is available to copy.", 3000)
            return
        # Copy and Save deliberately use the same composition renderer.  In
        # particular, direct QWidget.render() at a high-DPI clipboard scale
        # clipped pyqtgraph canvases on macOS while the saved PNG was correct.
        QGuiApplication.clipboard().setImage(render_composite_image(
            surfaces, size, background=self._export_background_color()
        ))
        self.statusBar().showMessage("Plot copied to clipboard.", 3000)

    def _copy_all_panes(self) -> None:
        surfaces, size = self._pane_render_surfaces(all_panes=True)
        if not surfaces:
            self.statusBar().showMessage("No pane workspace is available to copy.", 3000)
            return
        QGuiApplication.clipboard().setImage(render_composite_image(
            surfaces, size, background=self._export_background_color()
        ))
        self.statusBar().showMessage("All panes copied to clipboard.", 3000)

    def _save_active_pane_dialog(self) -> None:
        self._save_pane_dialog(self._active_pane_id)

    def _save_pane_dialog(self, pane_id: int) -> None:
        self._save_export_dialog(pane_id=pane_id, all_panes=False)

    def _save_all_panes_dialog(self) -> None:
        self._save_export_dialog(all_panes=True)

    def _save_export_dialog(self, *, pane_id: int | None = None, all_panes: bool = False) -> None:
        default_name = "all-panes.png" if all_panes else "plot.png"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Save Plot Image", default_name, "PNG image (*.png);;SVG image (*.svg)"
        )
        if not path:
            return
        if not Path(path).suffix:
            path += ".svg" if "SVG" in selected_filter else ".png"
        if self._save_export(path, pane_id=pane_id, all_panes=all_panes):
            self.statusBar().showMessage(f"Saved plot image: {Path(path).name}", 4000)
        else:
            QMessageBox.warning(self, "Save Plot", "The plot image could not be saved.")

    def _save_export(self, path: str, *, pane_id: int | None = None, all_panes: bool = False) -> bool:
        """Destination-independent export seam used by actions, tests, and menus."""
        surfaces, size = self._pane_render_surfaces(pane_id, all_panes=all_panes)
        if not surfaces:
            return False
        target = Path(path)
        if target.suffix.lower() == ".svg":
            return write_svg(surfaces, size, target, background=self._export_background_color())
        return write_png(render_composite_image(
            surfaces, size, background=self._export_background_color()
        ), target)

    # ---- animation export -------------------------------------------------

    def _animation_trace_ids(self, options: AnimationOptions) -> tuple[int, ...]:
        return scope_trace_ids(
            options.trace_scope, self.log_entries.row_count(),
            self.trace_selection.ordered_selection(), self.trace_selection.visible_selection(),
        )

    def _animation_pane_states(self) -> list[tuple[int, PaneState]]:
        """Capture the current semantic pane state before rendering starts."""
        self._capture_active_pane_state()
        if self._is_multi_pane_export():
            return [(pane_id, self._pane_states[pane_id])
                    for pane_id in range(1, self._pane_count(self.pane_layout_combo.currentText()) + 1)]
        return [(1, self._pane_states[1])]

    def _animation_snapshot(self, options: AnimationOptions) -> tuple[tuple[int, ...], tuple[AnimationPane, ...], QSize]:
        """Copy transformed trace arrays so a later UI change cannot affect export."""
        if self.experiment is None or self.cached is None or self.mgr is None:
            raise AnimationExportError("Open compatible data before exporting an animation.")
        trace_ids = self._animation_trace_ids(options)
        if len(trace_ids) < 2:
            raise AnimationExportError(f"{options.trace_scope} needs at least two valid traces.")
        surfaces, size = self._pane_render_surfaces(all_panes=True)
        rects = {pane_id: surface.target for pane_id, surface in zip(
            range(1, len(surfaces) + 1), surfaces
        )}
        panes: list[AnimationPane] = []
        for pane_id, state in self._animation_pane_states():
            target = rects.get(pane_id, QRect(0, 0, size.width(), size.height()))
            if state.plot_mode == 1:
                if not (state.z_name and state.grid_x_name and state.grid_y_name):
                    raise AnimationExportError("One animation pane has no compatible 2D grid.")
                try:
                    source_grid = self.cached.get_2d_data(
                        state.grid_x_name, state.grid_y_name, state.z_name,
                        transform=state.grid_transform,
                    )
                except Exception as error:
                    raise AnimationExportError(f"Cannot snapshot 2D pane {pane_id}: {error}") from error
                vector_grid = (
                    state.z_name in self.experiment.vector_traces
                    and source_grid.z_values.ndim == 2
                    and source_grid.z_values.shape[0] == self.log_entries.row_count()
                )
                if not vector_grid:
                    raise AnimationExportError(
                        f"2D pane {pane_id} cannot map its sweep entries to grid rows unambiguously."
                    )
                # Keep the exact measured surface and its orientation; the
                # animation renderer must never rebuild it from a later Viewer
                # selection or synthesize a different grid.
                grid = Grid2DData(
                    x_values=np.asarray(source_grid.x_values, dtype=float).copy(),
                    y_values=np.asarray(source_grid.y_values, dtype=float).copy(),
                    z_values=np.asarray(source_grid.z_values, dtype=float).copy(),
                    x_name=source_grid.x_name, x_unit=source_grid.x_unit,
                    y_name=source_grid.y_name, y_unit=source_grid.y_unit,
                    z_name=source_grid.z_name, z_unit=source_grid.z_unit,
                    transform=source_grid.transform, fixed_dims=dict(source_grid.fixed_dims),
                    acquisition=source_grid.acquisition,
                )
                z_range = (
                    (float(state.color_min), float(state.color_max))
                    if not state.auto_color and np.isfinite(state.color_min) and np.isfinite(state.color_max)
                    and state.color_min != state.color_max
                    else finite_global_range((grid.z_values[list(trace_ids), :],))
                )
                panes.append(AnimationPane(
                    target=target, title=f"{grid.z_name}  ({grid.y_name} × {grid.x_name})",
                    kind="2d", grid=grid, colormap=state.colormap or DEFAULT_COLORMAP,
                    z_range=z_range, reveal_trace_ids=trace_ids,
                ))
                continue
            if state.plot_mode != 0:
                raise AnimationExportError("Animation supports only compatible 1D or 2D panes.")
            x_cand = self._candidate_from_ref(state.x_axis)
            y_cand = self._candidate_from_ref(state.y_axis)
            if x_cand is None or y_cand is None or x_cand.domain != "points" or y_cand.domain != "points":
                raise AnimationExportError("Animation requires point-domain 1D axes in every pane.")
            if not self.mgr.axis_domains_compatible(x_cand, y_cand):
                raise AnimationExportError("One animation pane has incompatible axes.")
            frames: dict[int, np.ndarray] = {}
            x_reference: np.ndarray | None = None
            for trace in trace_ids:
                x_values, y_values, _ = self._pane_plot_arrays(x_cand, y_cand, trace, state)
                x_values = np.asarray(x_values, dtype=float).copy()
                y_values = np.asarray(y_values, dtype=float).copy()
                if x_values.size != y_values.size:
                    raise AnimationExportError(
                        f"Trace {trace + 1} in the selected scope has mismatched X/Y sample counts."
                    )
                if x_reference is None:
                    x_reference = x_values
                elif x_reference.shape != x_values.shape or not np.allclose(x_reference, x_values, equal_nan=True):
                    raise AnimationExportError("Animation requires one stable X axis across selected traces.")
                frames[trace] = y_values
            valid_ids = tuple(trace for trace in trace_ids if trace in frames)
            if len(valid_ids) != len(trace_ids):
                missing = next(trace for trace in trace_ids if trace not in frames)
                raise AnimationExportError(
                    f"Trace {missing + 1} in the selected scope has no complete displayed frame."
                )
            if len(valid_ids) < 2 or x_reference is None:
                raise AnimationExportError("Fewer than two selected traces contain valid displayed samples.")
            if valid_ids != trace_ids:
                raise AnimationExportError("Animation trace scope changed while creating its snapshot.")
            x_range = finite_global_range((x_reference,))
            y_range = finite_global_range(frames.values())
            transform = self._pane_transform_spec(state)
            suffix = transform.name + (" (unwrapped)" if transform.unwrap else "")
            y_label = f"{y_cand.name} — {suffix}" if suffix else y_cand.name
            panes.append(AnimationPane(
                target=target, title=f"{y_cand.name} vs {x_cand.name}",
                x_values=x_reference, frames=frames,
                x_label=f"{x_cand.name} [{x_cand.unit or '-'}]",
                y_label=y_label,
                x_range=x_range, y_range=y_range,
            ))
        if not panes:
            raise AnimationExportError("No compatible plot panes are available for animation.")
        dynamic_panes = [pane for pane in panes if pane.kind == "1d"]
        common = tuple(trace for trace in trace_ids if all(trace in pane.frames for pane in dynamic_panes))
        if len(common) < 2:
            raise AnimationExportError("Animation panes do not share two valid trace identities.")
        return common, tuple(panes), size

    def _animation_overlay_lines(self, trace: int, options: AnimationOptions) -> tuple[str, ...]:
        if options.format == GIF:
            return ()
        lines: list[str] = []
        if options.show_trace_number:
            lines.append(f"Trace {trace + 1} / {self.log_entries.row_count()}")
        if options.show_sweep_parameter:
            values = self._trace_sweep_values(trace)
            if values:
                name, value = next(iter(values.items()))
                unit = next((axis.channel.unit for axis in self.experiment.step_axes
                             if axis.channel.name == name), None)
                try:
                    value_text = f"{float(value):.6g}"
                except (TypeError, ValueError):
                    value_text = str(value)
                lines.append(f"{name} = {value_text} {unit or ''}".rstrip())
        return tuple(lines)

    def _export_animation_dialog(self) -> None:
        if self.log_entries.row_count() <= 1:
            self.statusBar().showMessage("Animation export needs at least two traces.", 4000)
            return
        dialog = AnimationExportDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        options = dialog.options()
        if not encoder_available(options.format):
            QMessageBox.warning(self, "Export Animation", f"{options.format} encoding is unavailable in this installation.")
            return
        extension = ".gif" if options.format == GIF else ".mp4"
        default_name = safe_filename(f"{self.experiment.display_name if self.experiment else 'LabLogViewer'}_animation") + extension
        path, _ = QFileDialog.getSaveFileName(self, "Export Animation", default_name,
                                               "GIF animation (*.gif)" if options.format == GIF else "MP4 video (*.mp4)")
        if not path:
            return
        output_path = Path(path)
        if output_path.suffix != extension:
            output_path = output_path.with_suffix(extension)
        try:
            trace_ids, panes, size = self._animation_snapshot(options)
        except AnimationExportError as error:
            QMessageBox.warning(self, "Export Animation", str(error))
            return
        self._start_animation_export(output_path, options, trace_ids, panes, size)

    def _start_animation_export(self, path: Path, options: AnimationOptions,
                                trace_ids: tuple[int, ...], panes: tuple[AnimationPane, ...], size: QSize) -> None:
        frame_ids = gif_frame_ids(trace_ids) if options.format == GIF else trace_ids
        if options.format == GIF:
            target_size = target_frame_size(size.width(), size.height(), "1080p")
            duration = GIF_FRAME_DURATION_SECONDS
            fps = 100
        else:
            target_size = target_frame_size(size.width(), size.height(), options.resolution)
            duration, fps = 1 / options.traces_per_second, options.traces_per_second
        session = AnimationRenderSession(panes, size)
        worker = AnimationEncodeWorker(
            path, options.format, fps=fps, duration=duration,
            expected_frames=len(frame_ids),
        )
        progress = QProgressDialog("Preparing animation…", "Cancel", 0, len(frame_ids), self)
        progress.setWindowTitle("Export Animation")
        progress.setAutoClose(False)
        progress.setMinimumDuration(0)
        progress.show()
        worker.start()
        job: dict[str, object] = {"session": session, "worker": worker, "progress": progress,
                                  "frames": frame_ids, "index": 0, "options": options,
                                  "target_size": target_size, "timer": None}
        self._animation_jobs.append(job)
        timer = QTimer(self)
        job["timer"] = timer

        def cancel() -> None:
            worker.cancel()
            timer.stop()
            worker.finish()

        def complete() -> None:
            if not worker.finished.is_set():
                QTimer.singleShot(50, complete)
                return
            session.close()
            progress.close()
            if job in self._animation_jobs:
                self._animation_jobs.remove(job)
            if worker.error:
                QMessageBox.warning(self, "Export Animation", f"Animation encoding failed: {worker.error}")
            elif worker.cancelled.is_set():
                self.statusBar().showMessage("Animation export cancelled.", 4000)
            else:
                if options.format == GIF:
                    total_duration = gif_duration_seconds(len(frame_ids))
                    self.statusBar().showMessage(
                        f"GIF exported: {len(trace_ids)} traces, "
                        f"{worker.validated_frame_count or worker.frames_written} frames, "
                        f"10 ms/frame, {total_duration:.2f} s total", 8000,
                    )
                else:
                    self.statusBar().showMessage(f"Animation exported: {path.name}", 5000)

        def step() -> None:
            if worker.cancelled.is_set() or worker.error:
                timer.stop()
                worker.finish()
                complete()
                return
            index = int(job["index"])
            if index >= len(frame_ids):
                timer.stop()
                worker.finish()
                complete()
                return
            trace = frame_ids[index]
            try:
                image = session.render(trace, target_size=target_size,
                                       overlay_lines=self._animation_overlay_lines(trace, options))
            except Exception as error:
                worker.error = str(error)
                worker.cancel()
                timer.stop()
                worker.finish()
                complete()
                return
            if not worker.submit(image):
                return
            job["index"] = index + 1
            progress.setValue(index + 1)
            progress.setLabelText(f"Rendering frame {index + 1} / {len(frame_ids)}")

        progress.canceled.connect(cancel)
        timer.timeout.connect(step)
        timer.start(0)

    # ---- numerical scientific data export ---------------------------------

    def _export_active_pane_data(self) -> None:
        if self.experiment is not None:
            from app.pet.hooks import research

            research("export", self.experiment.source_path, per_day=True)
        """File/menu export: the established command target is Active Pane."""
        self._open_data_export_dialog(self._active_pane_id)

    def _export_context_pane_data(self) -> None:
        """Plot context export: the pointer pane is the command target."""
        self._open_data_export_dialog(self._context_export_pane_id or self._active_pane_id)

    def _export_mode_for_pane(self, pane_id: int) -> int:
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            return self._pane_states[pane_id].plot_mode
        return self.mode_combo.currentIndex()

    def _export_visible_x_range(self, pane_id: int, mode: int) -> tuple[float, float] | None:
        try:
            if self._is_multi_pane_export():
                frame = self._pane_frames.get(pane_id)
                if frame is None:
                    return None
                view_box = frame.plot_2d.view_box if mode == 1 else frame.plot_1d.plot_widget.getViewBox()
            elif mode == 1:
                view_box = self.plot_2d_widget.view_box
            else:
                view_box = self.plot_widget.plot_widget.getViewBox()
            values = view_box.viewRange()[0]
            return float(min(values)), float(max(values))
        except Exception:
            return None

    def _export_base_metadata(self, pane_id: int, options: ExportOptions) -> dict[str, object]:
        assert self.experiment is not None
        return {
            "application": "LabLogViewer",
            "application_version": __version__,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "source": {
                "data_identity": self.experiment.data_identity,
                "display_name": self.experiment.display_name,
                "path": str(self.experiment.source_path),
            },
            "pane_id": int(pane_id),
            "scope": options.scope,
            "representation": options.representation,
            "range": {"kind": options.range_kind},
            "partial_acquisition": False,
        }

    def _open_data_export_dialog(self, pane_id: int) -> None:
        if self.experiment is None or self.cached is None:
            self.statusBar().showMessage("Open a Labber log before exporting data.", 3000)
            return
        mode = self._export_mode_for_pane(pane_id)
        if mode not in (0, 1):
            QMessageBox.information(self, "Export Data", "The current N-D view has no export context yet.")
            return
        channel = self._export_channel_name(pane_id, mode) or "data"
        suggested = safe_filename(
            f"{self.experiment.display_name}_{channel}_{'2d' if mode == 1 else '1d'}"
        ) + ".csv"
        dialog = DataExportDialog(
            self, is_2d=mode == 1, default_path=suggested,
            visible_range_available=self._export_visible_x_range(pane_id, mode) is not None,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        options = dialog.options()
        if not options.destination:
            return
        target = Path(options.destination)
        if not target.suffix:
            target = target.with_suffix(f".{options.format}")
        if target.exists() and str(target) != dialog.confirmed_path:
            from app.gui.save_target import ask_existing

            chosen = ask_existing(self, target)
            if chosen is None:
                return
            target = chosen
        try:
            dataset = self._build_export_dataset(pane_id, mode, options)
            if options.format == "npz":
                write_npz(target, dataset)
            elif options.format == "mat":
                write_mat(target, dataset)
            else:
                write_csv(target, dataset)
        except Exception as error:
            QMessageBox.warning(self, "Export Data", f"The data could not be exported:\n\n{error}")
            return
        self.statusBar().showMessage(f"Exported scientific data: {target.name}", 5000)

    def _export_channel_name(self, pane_id: int, mode: int) -> str | None:
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            state = self._pane_states[pane_id]
            return state.z_name if mode == 1 else (
                self._candidate_from_ref(state.y_axis).base_channel if self._candidate_from_ref(state.y_axis) else None
            )
        if mode == 1:
            return self.z_combo_2d.currentText() or None
        candidate = self.y_combo.currentData()
        return candidate.base_channel if candidate is not None else None

    def _export_1d_context(self, pane_id: int) -> tuple[AxisCandidate, AxisCandidate, TransformSpec, int]:
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            state = self._pane_states[pane_id]
            x_cand = self._candidate_from_ref(state.x_axis)
            y_cand = self._candidate_from_ref(state.y_axis)
            if x_cand is None or y_cand is None:
                raise ValueError("The selected pane has no compatible 1D axes.")
            active = self.log_entries.current_row() if self.sync_trace_checkbox.isChecked() else state.trace_index
            return x_cand, y_cand, self._pane_transform_spec(state), int(active)
        x_cand, y_cand = self.x_combo.currentData(), self.y_combo.currentData()
        if x_cand is None or y_cand is None:
            raise ValueError("Choose both a 1D X Axis and Y Axis before exporting.")
        return x_cand, y_cand, self._current_transform_spec(), self.log_entries.current_row()

    @staticmethod
    def _export_transform_key(candidate: AxisCandidate, spec: TransformSpec,
                              representation: str) -> str:
        if representation == RAW:
            return "raw"
        if candidate.is_complex:
            return spec.resolve_transform_key()
        if candidate.source == "derived":
            key = candidate.transform_key or "raw"
            if key == "magnitude" and spec.db:
                return "magnitude_db"
            return key
        return "raw"

    def _export_trace_indices(self, scope: str, active: int, points_domain: bool) -> tuple[int, ...]:
        if scope == FULL_DATA or not points_domain:
            return (int(active),)
        if scope == ACTIVE_TRACE:
            return (int(active),)
        if scope == SELECTED_TRACES:
            return self.trace_selection.ordered_selection() or (int(active),)
        if scope == VISIBLE_TRACES:
            if not self._export_config(getattr(self, "_export_pane_id", self._active_pane_id)).show_individual:
                return (int(active),)          # 2026-12-06: the plot shows only the active trace, so does the file
            return self.trace_selection.visible_selection() or (int(active),)
        return (int(active),)

    def _export_config(self, pane_id: int):
        """The plot settings of the pane being exported."""
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            return self._pane_states[pane_id].config
        return self._active_config()

    def _export_formula_on(self, pane_id: int) -> bool:
        state = self._pane_states.get(pane_id) or self._pane_states.get(self._active_pane_id)
        return bool(state and state.formula_enabled and ((state.x_formula or "").strip() or (state.y_formula or "").strip()))

    def _export_display_x(self, pane_id, x_cand, y_cand, spec, trace) -> np.ndarray:
        """X of one trace as drawn (formula applied): what the visible range on screen is measured in."""
        if self._is_multi_pane_export():
            x_values, _values, _t = self._pane_plot_arrays(x_cand, y_cand, trace, self._pane_states[pane_id],
                                                           apply_formula=True, apply_config=True)
        else:
            x_values, _values, _t, _s = self._plot_arrays_for_entry(x_cand, y_cand, trace, spec,
                                                                     apply_formula=True, apply_config=True)
        return np.asarray(x_values, float)

    def _trace_sweep_values(self, trace: int) -> dict[str, object]:
        """Recorded per-entry step values make exported trace rows traceable."""
        if self.cached is None or self.experiment is None:
            return {}
        result: dict[str, object] = {}
        for axis in self.experiment.step_axes:
            try:
                values = np.asarray(self.cached.get_data(axis.channel.name, transform="raw")).reshape(-1)
                if 0 <= trace < values.size:
                    result[axis.channel.name] = values[trace].item() if isinstance(values[trace], np.generic) else values[trace]
            except Exception:
                continue
        return result

    def _export_1d_trace_arrays(self, pane_id: int, x_cand: AxisCandidate,
                                 y_cand: AxisCandidate, spec: TransformSpec,
                                 trace: int, representation: str) -> tuple[np.ndarray, np.ndarray, str]:
        if self.cached is None:
            raise ValueError("No cached experiment is available.")
        if self._is_multi_pane_export():
            state = self._pane_states[pane_id]
            x_values, displayed_values, displayed_transform = self._pane_plot_arrays(
                x_cand, y_cand, trace, state,
                apply_formula=representation == DISPLAYED,
                apply_config=representation == DISPLAYED,
            )
        else:
            x_values, displayed_values, displayed_transform, _ = self._plot_arrays_for_entry(
                x_cand, y_cand, trace, spec,
                apply_formula=representation == DISPLAYED,
                apply_config=representation == DISPLAYED,
            )
        if representation == DISPLAYED:
            return np.asarray(x_values), np.asarray(displayed_values), displayed_transform
        if y_cand.source == "point_index":
            return np.asarray(x_values), np.asarray(self.mgr.get_axis_data(y_cand)), "raw"
        if y_cand.domain == "points":
            raw_values = np.asarray(
                self.cached.get_data(y_cand.base_channel, transform="raw", entry_slice=trace)
            ).reshape(-1)
        else:
            raw_values = np.asarray(self.cached.get_data(y_cand.base_channel, transform="raw")).reshape(-1)
        if representation == RAW:
            return np.asarray(x_values), raw_values, "raw"
        transform = self._export_transform_key(y_cand, spec, CURRENT_TRANSFORM)
        values = np.asarray(self.cached.get_data(
            y_cand.base_channel, transform=transform,
            entry_slice=trace if y_cand.domain == "points" else None,
        )).reshape(-1)
        if spec.unwrap and transform in ("phase_deg", "phase_rad"):
            values = unwrap_phase(values, unit="deg" if transform == "phase_deg" else "rad")
        return np.asarray(x_values), values, transform

    def _build_1d_trace_export(self, pane_id: int, options: ExportOptions,
                               traces: tuple[int, ...] | None = None) -> ExportDataset:
        assert self.experiment is not None
        x_cand, y_cand, spec, active = self._export_1d_context(pane_id)
        if not self.mgr.axis_domains_compatible(x_cand, y_cand):
            raise ValueError("The selected 1D axes are incompatible.")
        self._export_pane_id = pane_id
        if traces is None:
            traces = self._export_trace_indices(options.scope, active, x_cand.domain == y_cand.domain == "points")
        visible = self._export_visible_x_range(pane_id, 0) if options.range_kind == VISIBLE_X_RANGE else None
        x_label = f"{x_cand.name}_{x_cand.unit}" if x_cand.unit else x_cand.name
        rows: list[ExportColumn] = []
        trace_arrays: dict[str, np.ndarray] = {}
        trace_metadata: list[dict[str, object]] = []
        pieces: list[tuple[int, np.ndarray, np.ndarray, str]] = []
        for trace in traces:
            x_values, values, transform = self._export_1d_trace_arrays(
                pane_id, x_cand, y_cand, spec, trace, options.representation
            )
            if visible is not None:
                shown_x = x_values
                if options.representation != DISPLAYED and self._export_formula_on(pane_id):
                    # 2026-12-06: the range on screen is in the formula's X (e.g. GHz from x/1e9); compare there
                    candidate = self._export_display_x(pane_id, x_cand, y_cand, spec, trace)
                    if candidate.size == np.asarray(x_values).size:
                        shown_x = candidate
                shown_x = np.asarray(shown_x, float)
                mask = np.isfinite(shown_x) & (shown_x >= visible[0]) & (shown_x <= visible[1])
                x_values, values = np.asarray(x_values)[mask], np.asarray(values)[mask]
            pieces.append((trace, x_values, values, transform))
            trace_arrays[f"trace_{trace + 1}_x"] = x_values
            trace_arrays[f"trace_{trace + 1}_values"] = values
            trace_metadata.append({
                "index": trace,
                "reference": trace == self.trace_selection.reference_trace,
                "sweep_values": self._trace_sweep_values(trace),
            })
        transform_name = pieces[0][3] if pieces else "raw"
        if y_cand.source == "point_index":
            value_label = y_cand.name
        elif options.representation == RAW:
            value_label = y_cand.base_channel
        else:
            value_label = f"{y_cand.base_channel}_{TRANSFORM_LABELS.get(transform_name, transform_name)}"
        multi = len(pieces) > 1
        for trace, x_values, values, _transform in pieces:
            count = x_values.size
            if multi:
                rows.append(ExportColumn("trace", "Trace", np.full(count, trace + 1, dtype=int)))
                rows.append(ExportColumn("reference", "Reference", np.full(count, trace == self.trace_selection.reference_trace, dtype=bool)))
                for name, value in self._trace_sweep_values(trace).items():
                    label = f"{name}_{next((axis.channel.unit for axis in self.experiment.step_axes if axis.channel.name == name), None) or ''}".rstrip("_")
                    rows.append(ExportColumn(f"sweep_{name}", label, np.full(count, value)))
            rows.append(ExportColumn("x", x_label, x_values))
            rows.extend(complex_columns(value_label, values))
        # Long-form CSV needs one physical column per concept. Concatenate
        # per-trace chunks rather than creating duplicate header names.
        if multi:
            ordered_keys: list[tuple[str, str]] = []
            for column in rows:
                identity = (column.key, column.label)
                if identity not in ordered_keys:
                    ordered_keys.append(identity)
            columns = []
            for key, label in ordered_keys:
                values = [column.values for column in rows if (column.key, column.label) == (key, label)]
                columns.append(ExportColumn(key, label, np.concatenate(values)))
        else:
            columns = rows
        metadata = self._export_base_metadata(pane_id, options)
        status = None
        try:
            status = self.experiment.acquisition_status(y_cand.base_channel)
        except Exception:  # noqa: BLE001 - no status: treated as complete, as before
            status = None
        if status is not None and status.is_partial:       # 2026-12-06: 1D says so too (was always False)
            metadata["partial_acquisition"] = True
            metadata["acquisition"] = {"acquired_entries": int(status.acquired_entries),
                                       "nominal_entries": int(status.nominal_entries), "reason": str(status.reason)}
        metadata.update({
            "mode": "1d",
            "channel": y_cand.base_channel,
            "x_axis": {"name": x_cand.name, "unit": x_cand.unit},
            "transform": transform_name,
            "unwrap": bool(spec.unwrap and options.representation != RAW),
            "traces": trace_metadata,
            "x_column_key": "x",
        })
        return ExportDataset(columns, trace_arrays, metadata)

    def _build_full_data_export(self, pane_id: int, options: ExportOptions) -> ExportDataset:
        assert self.experiment is not None and self.cached is not None
        x_cand, y_cand, spec, _active = self._export_1d_context(pane_id)
        config = self._export_config(pane_id)
        changes_values = (self._export_formula_on(pane_id) or config.rotates()
                          or config.operation != OP_NONE or int(config.smooth or 1) > 1)
        if (options.representation == DISPLAYED and changes_values
                and x_cand.domain == y_cand.domain == "points"):
            # 2026-12-06: "Displayed" full data is what is drawn — every trace through the plot path (formula,
            # phase delay, rotation, operation, smoothing), not the stored array
            total = int(self.log_entries.total_entries() or self.log_entries.row_count())
            dataset = self._build_1d_trace_export(pane_id, options, traces=tuple(range(total)))
            dataset.metadata["scope_detail"] = "full data as displayed (every trace)"
            return dataset
        transform = self._export_transform_key(y_cand, spec, options.representation)
        dimensions, values = self.cached.get_full_nd_array(y_cand.base_channel, transform=transform)
        values = np.asarray(values)
        if spec.unwrap and options.representation != RAW and transform in ("phase_deg", "phase_rad") and values.ndim:
            flattened = values.reshape(values.shape[0], -1)
            values = np.column_stack([
                unwrap_phase(flattened[:, index], unit="deg" if transform == "phase_deg" else "rad")
                for index in range(flattened.shape[1])
            ]).reshape(values.shape)
        visible = self._export_visible_x_range(pane_id, 0) if options.range_kind == VISIBLE_X_RANGE else None
        if visible is not None:
            matching = next((index for index, dimension in enumerate(dimensions)
                             if dimension.name == x_cand.name), None)
            if matching is not None:
                axis = np.asarray(dimensions[matching].values)
                mask = np.isfinite(axis) & (axis >= visible[0]) & (axis <= visible[1])
                values = np.take(values, np.flatnonzero(mask), axis=matching)
                dimension = dimensions[matching]
                from app.core.data_model import Dimension
                dimensions[matching] = Dimension(
                    dimension.name, dimension.unit, int(np.count_nonzero(mask)), axis[mask],
                    dimension.is_uniform, dimension.step,
                )
        metadata = self._export_base_metadata(pane_id, options)
        metadata.update({"channel": y_cand.base_channel, "transform": transform,
                         "unwrap": bool(spec.unwrap and options.representation != RAW)})
        return nd_dataset(
            dimensions=dimensions, values=values, value_name=y_cand.base_channel,
            value_unit=self._transformed_unit(transform, y_cand.unit), metadata=metadata,
        )

    def _build_2d_export(self, pane_id: int, options: ExportOptions) -> ExportDataset:
        assert self.cached is not None
        if self._is_multi_pane_export() and pane_id in self._pane_states:
            state = self._pane_states[pane_id]
            z_name, x_name, y_name = state.z_name, state.grid_x_name, state.grid_y_name
            transform = state.grid_transform
        else:
            z_name, x_name, y_name = self.z_combo_2d.currentText(), self.x_combo_2d.currentText(), self.y_combo_2d.currentText()
            transform = self.transform_combo_2d.currentData() or "raw"
        if not all((z_name, x_name, y_name)):
            raise ValueError("Choose valid 2D Z, X and Y axes before exporting.")
        grid_transform = "raw" if options.representation == RAW else transform
        state = self._pane_states.get(pane_id if self._is_multi_pane_export() else self._active_pane_id)
        if state is None:
            raise ValueError("No Viewer pane is available to export.")
        if options.representation == DISPLAYED:
            grid = self._build_2d_grid(z_name, x_name, y_name, grid_transform, state)
        else:
            grid = self._fetch_2d_grid(z_name, x_name, y_name, grid_transform, state)
        x_values, z_values = np.asarray(grid.x_values), np.asarray(grid.z_values)
        visible = self._export_visible_x_range(pane_id, 1) if options.range_kind == VISIBLE_X_RANGE else None
        if visible is not None:
            mask = np.isfinite(x_values) & (x_values >= visible[0]) & (x_values <= visible[1])
            x_values, z_values = x_values[mask], z_values[:, mask]
        metadata = self._export_base_metadata(pane_id, options)
        metadata.update({"channel": z_name, "transform": grid_transform,
                         "unwrap": False, "color_range_influences_values": False,
                         "partial_acquisition": bool(grid.acquisition and grid.acquisition.is_partial)})
        return long_grid_dataset(
            x_values=x_values, y_values=grid.y_values, z_values=z_values,
            x_name=grid.x_name, x_unit=grid.x_unit, y_name=grid.y_name, y_unit=grid.y_unit,
            z_name=grid.z_name,
            z_unit=(self._grid_value_unit(grid) if options.representation == DISPLAYED
                    else self._transformed_unit(grid_transform, grid.z_unit)),
            metadata=metadata,
        )

    def _build_export_dataset(self, pane_id: int, mode: int, options: ExportOptions) -> ExportDataset:
        if mode == 1:
            return self._build_2d_export(pane_id, options)
        if options.scope == FULL_DATA:
            return self._build_full_data_export(pane_id, options)
        return self._build_1d_trace_export(pane_id, options)

    # ---- independent Cut windows -------------------------------------------

    def _cut_source_context(self) -> tuple[Plot2DWidget | None, str | None, int | None]:
        """Return one Viewer-owned Cut source and its display-only context."""
        display_name = self.experiment.log_name if self.experiment is not None else None
        if not self.multi_pane_splitter.isHidden():
            frame = self._pane_frames.get(self._active_pane_id)
            state = self._pane_states.get(self._active_pane_id)
            if frame is not None and state is not None and state.plot_mode == 1:
                pane = self._active_pane_id if self._pane_count(self.pane_layout_combo.currentText()) > 1 else None
                return (frame.plot_2d if frame.plot_2d._grid is not None else None), display_name, pane
            return None, display_name, None
        if self.mode_combo.currentIndex() == 1:
            return (self.plot_2d_widget if self.plot_2d_widget._grid is not None else None), display_name, None
        return None, display_name, None

    def _cut_source(self) -> Plot2DWidget | None:
        return self._cut_source_context()[0]

    def _toggle_cross_section(self) -> None:
        """Single pane: cut inside the Viewer's own 2D plot. Several panes: own window."""
        source = self._cut_source()
        _src, _name, pane_id = self._cut_source_context()
        if source is None:
            self.statusBar().showMessage("Open a 2D map first to use the X/Y cross-section.")
            return
        if pane_id is not None:
            self._show_cross_section_window()
            return
        source.set_cross_section_enabled(not source.cross_section_enabled)

    def _cut_parts(self, source) -> dict:
        cross = getattr(source, "_cross", None)
        if source is None or cross is None or not source.cross_section_enabled:
            return {"x": False, "y": False}
        return dict(cross.parts)

    def _sync_cut_actions(self) -> None:
        source, _name, pane_id = self._cut_source_context()
        parts = self._cut_parts(source) if pane_id is None else {"x": False, "y": False}
        for axis, action in (("x", self.show_x_cut_action), ("y", self.show_y_cut_action)):
            with QSignalBlocker(action):
                action.setChecked(parts[axis])
        button = getattr(self, "cuts_button", None)
        if button is not None:
            with QSignalBlocker(button):
                button.setChecked(parts["x"] or parts["y"])
            button.setEnabled(source is not None)

    def _toggle_cut_part(self, axis: str, on: bool) -> None:
        """v1.0.5: X / Y cut inside the 2D plot of a single pane; several panes → the cut's own window."""
        source, _name, pane_id = self._cut_source_context()
        if source is None:
            self._sync_cut_actions()
            self.statusBar().showMessage("Open a 2D map first to use the X/Y cross-section.")
            return
        if pane_id is not None:
            self._sync_cut_actions()
            self._show_cut_window(axis)
            return
        parts = self._cut_parts(source)
        parts[axis] = bool(on)
        if parts["x"] or parts["y"]:
            if not source.cross_section_enabled:
                if source._cross is not None:
                    source._cross.parts = dict(parts)
                source.set_cross_section_enabled(True)
            source._cross.set_parts(parts["x"], parts["y"])
        else:
            source.set_cross_section_enabled(False)
        self._sync_cut_actions()
        self.workspace_state_changed.emit()

    def _toggle_both_cuts(self, on: bool) -> None:
        """v1.0.7 toolbar button: X and Y cut together (each still has its own item in View → Show)."""
        source, _name, pane_id = self._cut_source_context()
        if source is None:
            self._sync_cut_actions()
            self.statusBar().showMessage("Open a 2D map first to use the X/Y cross-section.")
            return
        if pane_id is not None:
            self._sync_cut_actions()
            self._show_cut_window("x")
            self._show_cut_window("y")
            return
        if on:
            if not source.cross_section_enabled:
                if source._cross is not None:
                    source._cross.parts = {"x": True, "y": True}
                source.set_cross_section_enabled(True)
            source._cross.set_parts(True, True)
        else:
            source.set_cross_section_enabled(False)
        self._sync_cut_actions()
        self.workspace_state_changed.emit()

    def _show_cross_section_window(self) -> None:
        if self._cross_section_window is None:
            self._cross_section_window = CrossSectionWindow(self)
        self._refresh_cross_section(reset_contrast=True)
        window = self._cross_section_window
        window.show()
        window.raise_()
        window.activateWindow()

    def _refresh_cross_section(self, reset_contrast: bool = False) -> None:
        window = self._cross_section_window
        if window is None or not (reset_contrast or window.isVisible()):
            return
        source, display_name, pane_id = self._cut_source_context()
        title = display_name
        if title and pane_id:
            title = f"{title} — Pane {pane_id}"
        window.set_source_name(title if source is not None else None)
        if source is None or source._grid is None:
            window.set_grid(None)
            return
        z_min = source._z_min if reset_contrast or window.grid is None else None
        z_max = source._z_max if reset_contrast or window.grid is None else None
        window.set_grid(source._grid, colormap=source._colormap_name, z_min=z_min, z_max=z_max)

    def _refresh_cut_windows(self) -> None:
        self._refresh_cross_section()
        source, display_name, pane_id = self._cut_source_context()
        for window in self._cut_windows.values():
            window.set_source_context(display_name if source is not None else None, pane_id)
        if source is None or source._grid is None:
            for window in self._cut_windows.values():
                window.set_grid(None)
            return
        position = source.get_last_hover_or_default()
        for window in self._cut_windows.values():
            if position is not None:
                window.update_source(source._grid, position[0], position[1], force_position=True)
            else:
                window.set_grid(source._grid)

    def _on_cut_source_hover(self, source: Plot2DWidget, x: float, y: float, _z: float) -> None:
        if source is not self._cut_source():
            return
        for window in self._cut_windows.values():
            window.update_source(source._grid, x, y)

    def _show_cut_window(self, cut_axis: str) -> None:
        self._refresh_cut_windows()
        window = self._cut_windows[cut_axis]
        window.show()
        window.raise_()
        window.activateWindow()
        self.workspace_state_changed.emit()

    def _clear_cut_windows(self) -> None:
        for window in self._cut_windows.values():
            window.set_grid(None)

    def _report_partial_acquisition(self, data) -> None:
        """Keep valid incomplete measurements visible without overstating them."""
        status = getattr(data, "acquisition", None)
        if status is not None and status.is_partial:
            self.statusBar().showMessage(
                f"Partial acquisition: {status.acquired_entries} / {status.nominal_entries} "
                f"sweeps shown ({status.reason})."
            )

    def _sync_annotation_cut_position(self, mode: int, annotation) -> None:
        """Route a 2D Mark Crosshair through the cached Cut position source."""
        if mode != 1 or getattr(annotation, "annotation_type", None) != CROSSHAIR:
            return
        source = self._cut_source()
        if source is not None:
            source.set_crosshair_position(annotation.x, annotation.y)

    def _reload_current_file(self) -> None:
        if self.experiment is not None:
            self.open_file(str(self.experiment.source_path))

    def reload_keeping_view(self) -> bool:
        """Read the open file again (it grew: a running measurement) and keep the view:
        display, traces, panes and zoom. A file that cannot be read right now (still being
        written) keeps the data already shown; auto refresh tries again later."""
        if self.experiment is None:
            return False
        path = str(self.experiment.source_path)
        state = self.session_state()
        try:
            from app.core.labber_parser import load_experiment

            fresh = load_experiment(path)
        except Exception:
            return False
        previous = self.experiment.data_identity
        self.show_experiment(fresh, previous_identity=previous, live=True)
        if isinstance(state, dict):
            self.restore_session_state(state)
        return True

    def _show_trace_manager(self) -> None:
        self._trace_manager_requested = True
        self._refresh_multi_trace_panel()
        self.multi_trace_panel.show()
        self.trace_management_splitter.setSizes([max(self.trace_management_splitter.sizes()[0], 520), 320])
        self._restore_trace_area_ratio(self._trace_area_ratio)

    def _trace_area_splitter(self) -> QSplitter:
        """The current parent of Log Entries, independent from pane splitters."""
        return (
            self.multi_pane_splitter
            if self.trace_management_splitter.parent() is self.multi_pane_splitter
            else self.plot_1d_splitter
        )

    def _current_trace_area_ratio(self) -> float:
        sizes = self._trace_area_splitter().sizes()
        if len(sizes) != 2 or sum(sizes) <= 0:
            return self._trace_area_ratio
        return max(0.0, min(0.95, float(sizes[1]) / float(sum(sizes))))

    def _remember_trace_area_ratio(self) -> None:
        """Remember only a non-collapsed choice; zero means deliberately hidden."""
        ratio = self._current_trace_area_ratio()
        if ratio > 0.01:
            self._trace_area_ratio = ratio

    def _restore_trace_area_ratio(self, ratio: float | None = None) -> None:
        """Restore a proportional splitter size without mutating trace state."""
        ratio = self._trace_area_ratio if ratio is None else ratio
        ratio = max(0.02, min(float(ratio), 0.75))
        splitter = self._trace_area_splitter()
        total = max(2, sum(splitter.sizes()), splitter.height())
        trace = max(1, round(total * ratio))
        splitter.setSizes([max(1, total - trace), trace])
        self._trace_area_ratio = ratio

    # ---- named scientific Views -------------------------------------------

    def _portable_mark_context(self, context: object) -> object:
        """The Mark context with this computer's key for the Data replaced by a placeholder,
        so another computer showing the same measurement (Network Workspace) can match it."""
        if isinstance(context, tuple) and context and self.experiment is not None \
                and context[0] in (self._current_data_key(), str(self.experiment.source_path)):
            return ("@data", *context[1:])
        return context

    def marks_payload(self, portable: bool = False) -> dict[str, dict[str, object]]:
        """Every pane's Marks and annotations (named views; Network Workspace when portable)."""
        marks: dict[str, dict[str, object]] = {}
        for pane_id, pane_state in self._pane_states.items():
            pane_marks: dict[str, object] = {}
            for mode, manager in pane_state.mark_managers.items():
                if manager.context_key is None:
                    continue
                context = self._portable_mark_context(manager.context_key) if portable else manager.context_key
                pane_marks[str(mode)] = {
                    "context": self._mark_context_signature(context),
                    "state": manager.persistence_state(),
                    "selected_id": manager.selected_id,
                    "half_peak": {
                        annotation.object_id: {
                            key: getattr(annotation.half_peak, key)
                            for key in ("extremum_x", "extremum_value", "baseline", "half_level",
                                        "left_crossing", "right_crossing", "width", "sample_index")
                        }
                        for annotation in manager.annotations()
                        if annotation.half_peak is not None
                    },
                }
            marks[str(pane_id)] = pane_marks
        return marks

    def apply_marks_payload(self, payload: object, portable: bool = False) -> None:
        """Show Marks sent by another computer (portable contexts); see marks_payload."""
        self._apply_named_view_marks(payload, portable=portable)

    def _named_view_payload(self) -> dict[str, object] | None:
        """Capture a Data-bound scientific view without duplicating other stores."""
        state = self.session_state()
        if state is None:
            return None
        marks = self.marks_payload()
        cuts = state.get("windows", {}).get("cuts", {}) if isinstance(state.get("windows"), dict) else {}
        analysis = {
            "region": self.analysis_region_combo.currentText(),
            "operation": self.analysis_operation_combo.currentText(),
            "window": self.analysis_window_spin.value(),
            "start_mark": self.analysis_start_mark_combo.currentData(),
            "end_mark": self.analysis_end_mark_combo.currentData(),
            "target": self._analysis_target_id,
        }
        return {
            "preset_schema": 2,
            "data_identity": self.experiment.data_identity,
            "display": state.get("display"),
            "trace_selection": state.get("trace_selection"),
            "pane": state.get("pane"),
            "splitters": {
                "main": self._main_sizes(),
                "main_portrait": self._portrait,
                "right": self.right_splitter.sizes(),
                "plot_1d": self.plot_1d_splitter.sizes(),
                "plot_2d": self.plot_2d_splitter.sizes(),
                "trace_area_ratio": self._current_trace_area_ratio(),
            },
            "marks": marks,
            "show_mark_values": self.show_mark_values_checkbox.isChecked(),
            "analysis": analysis,
            "cuts": cuts,
            "overlay_name": self.saved_overlay_combo.currentText(),
        }

    @staticmethod
    def _mark_context_signature(context: object) -> str:
        import json
        return json.dumps(context, ensure_ascii=True, sort_keys=True, separators=(",", ":"), default=str)

    def _populate_view_preset_combo(self, selected: str | None = None) -> None:
        if not hasattr(self, "view_preset_combo"):
            return
        identity = self._current_data_key()
        names = self.named_view_store.list_names(identity) if identity else []
        previous = self.view_preset_combo.currentData() if selected is None else selected
        self.view_preset_combo.blockSignals(True)
        self.view_preset_combo.clear()
        self.view_preset_combo.addItem("Select Preset", userData=None)
        for name in names:
            self.view_preset_combo.addItem(name, userData=name)
        index = self.view_preset_combo.findData(previous)
        self.view_preset_combo.setCurrentIndex(index if index >= 0 else 0)
        self.view_preset_combo.blockSignals(False)
        self._update_view_preset_controls()

    def _update_view_preset_controls(self) -> None:
        selected = bool(getattr(self, "view_preset_combo", None)
                        and self.view_preset_combo.currentData())
        has_data = self.experiment is not None
        self.save_view_preset_button.setEnabled(has_data)
        self.update_view_preset_button.setEnabled(has_data and selected)
        self.delete_view_preset_button.setEnabled(has_data and selected)

    def _on_view_preset_selected(self, _index: int) -> None:
        self._update_view_preset_controls()
        name = self.view_preset_combo.currentData()
        if isinstance(name, str):
            self._load_named_view(name)

    def _save_view_preset(self) -> None:
        if self.experiment is None:
            return
        name, accepted = QInputDialog.getText(self, "Save View Preset", "Preset name:")
        if not accepted or not name.strip():
            return
        payload = self._named_view_payload()
        if payload is None:
            return
        identity = self.experiment.data_identity
        name = name.strip()
        try:
            self.named_view_store.save(identity, name, payload)
        except ValueError:
            if QMessageBox.question(
                self, "Replace View Preset?",
                f"A View Preset named '{name}' already exists for this Data. Replace it?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            ) != QMessageBox.Yes:
                return
            try:
                self.named_view_store.save(identity, name, payload, overwrite=True)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Save View Preset", str(error))
                return
        except OSError as error:
            QMessageBox.warning(self, "Save View Preset", str(error))
            return
        self._populate_view_preset_combo(name)
        self.statusBar().showMessage(f"Saved View Preset: {name}", 3500)

    def _update_view_preset(self) -> None:
        identity = self._current_data_key()
        name = self.view_preset_combo.currentData()
        payload = self._named_view_payload()
        if not identity or not isinstance(name, str) or payload is None:
            return
        try:
            self.named_view_store.save(identity, name, payload, overwrite=True)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Update View Preset", str(error))
            return
        self.statusBar().showMessage(f"Updated View Preset: {name}", 3500)

    def _delete_view_preset(self) -> None:
        identity = self._current_data_key()
        name = self.view_preset_combo.currentData()
        if not identity or not isinstance(name, str):
            return
        if QMessageBox.question(
            self, "Delete View Preset?", f"Delete '{name}' for this Data?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        self.named_view_store.delete(identity, name)
        self._populate_view_preset_combo()

    def _save_named_view(self) -> None:
        self._save_view_preset()

    def _load_named_view(self, name: str) -> bool:
        if self.experiment is None:
            return False
        payload = self.named_view_store.get(self.experiment.data_identity, name)
        if payload is None:
            return False
        payload_identity = payload.get("data_identity")
        if payload_identity is not None and payload_identity != self.experiment.data_identity:
            return False
        # ``restore_session_state`` already validates each axis/channel/pane
        # independently and intentionally ignores absent geometry/windows.
        restored = self.restore_session_state(payload)
        if restored:
            self._flush_display_state()
            self._populate_view_preset_combo(name)
            self.statusBar().showMessage(f"Loaded View Preset: {name}", 3000)
        return restored

    def _open_named_view_manager(self) -> None:
        if self.experiment is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Manage View Presets")
        dialog.setModal(False)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(dialog)
        view_list = QListWidget(dialog)
        view_list.addItems(self.named_view_store.list_names(self.experiment.data_identity))
        layout.addWidget(view_list)
        actions = QHBoxLayout()
        load_button = QPushButton("Load", dialog)
        rename_button = QPushButton("Rename", dialog)
        delete_button = QPushButton("Delete", dialog)
        close_button = QPushButton("Close", dialog)
        for button in (load_button, rename_button, delete_button, close_button):
            actions.addWidget(button)
        layout.addLayout(actions)

        def selected_name() -> str | None:
            item = view_list.currentItem()
            return item.text() if item is not None else None

        def load_selected() -> None:
            name = selected_name()
            if name and self._load_named_view(name):
                dialog.accept()

        def rename_selected() -> None:
            old_name = selected_name()
            if not old_name:
                return
            new_name, accepted = QInputDialog.getText(dialog, "Rename View", "View name:", text=old_name)
            if accepted and self.named_view_store.rename(self.experiment.data_identity, old_name, new_name):
                view_list.currentItem().setText(new_name.strip())
                self._populate_view_preset_combo(new_name.strip())

        def delete_selected() -> None:
            name = selected_name()
            if name and self.named_view_store.delete(self.experiment.data_identity, name):
                view_list.takeItem(view_list.currentRow())
                self._populate_view_preset_combo()

        load_button.clicked.connect(load_selected)
        view_list.itemDoubleClicked.connect(lambda _item: load_selected())
        rename_button.clicked.connect(rename_selected)
        delete_button.clicked.connect(delete_selected)
        close_button.clicked.connect(dialog.close)
        dialog.resize(360, 260)
        dialog.show()
        # Keep a Python reference for a genuinely modeless manager.
        self._named_view_dialog = dialog

    def _on_toggle_channel_browser(self, hidden: bool) -> None:
        sizes = self._main_sizes()
        total = max(sum(sizes), self._main_extent(), self._surface_controls_width + 500)
        if hidden:
            if sizes[0] > 0:
                self._channel_browser_last_width = sizes[0]
            self._set_main_sizes(0, total)
            self.controls_panel.hide()
            self.toggle_channels_button.setText(self.localizer.text("viewer.show_controls"))
        else:
            width = min(self._channel_browser_last_width, max(total - 200, 0))
            if self._portrait:
                width = min(max(width, 200), max(total - 200, 0))
            self.controls_panel.show()
            self._set_main_sizes(width, max(200, total - width))
            self.toggle_channels_button.setText(self.localizer.text("viewer.hide_controls"))

    def _set_surface_layout_mode(self, enabled: bool) -> None:
        """Keep the 3D control column fixed-width; other modes keep the splitter."""
        self._surface_layout_active = bool(enabled)
        if self._portrait:
            self._apply_controls_width_limits()
            return
        if enabled:
            if self.main_splitter.sizes()[0] > 0:
                self._surface_controls_width = self.main_splitter.sizes()[0]
            self._surface_controls_width = max(250, min(310, self._surface_controls_width))
            self.controls_panel.setMinimumWidth(self._surface_controls_width)
            self.controls_panel.setMaximumWidth(self._surface_controls_width)
            self.main_splitter.setHandleWidth(0)
            handle = self.main_splitter.handle(1)
            if handle is not None:
                handle.setEnabled(False)
            if not self.controls_panel.isHidden():
                total = max(sum(self.main_splitter.sizes()), self.main_splitter.width(),
                            self._surface_controls_width + 500)
                self.main_splitter.setSizes([
                    self._surface_controls_width,
                    max(200, total - self._surface_controls_width),
                ])
        else:
            self._apply_controls_width_limits()
            self.main_splitter.setHandleWidth(5)
            handle = self.main_splitter.handle(1)
            if handle is not None:
                handle.setEnabled(True)
            if not self.controls_panel.isHidden():
                total = max(sum(self.main_splitter.sizes()), self.main_splitter.width(), 500)
                width = min(max(self._channel_browser_last_width, 180), max(total - 200, 180))
                self.main_splitter.setSizes([width, total - width])

    def _on_maximize_plot_toggled(self, maximized: bool) -> None:
        """Collapse secondary panels and restore their exact prior layout."""
        if not self.multi_pane_splitter.isHidden():
            if maximized:
                self._capture_active_pane_state()
                self._multi_pane_maximized = True
                self._plot_layout_state = {
                    "pane_layout": self.pane_layout_combo.currentText(),
                    "main_sizes": self._main_sizes(), "main_portrait": self._portrait,
                    "right_sizes": self.right_splitter.sizes(),
                    "channels_hidden": self.controls_panel.isHidden(),
                    "toggle_hidden": self.toggle_channels_button.isHidden(),
                    "trace_hidden": self.trace_management_splitter.isHidden(),
                    "pane_sizes": self._pane_splitter_sizes(),
                }
                self.controls_panel.hide()
                self.toggle_channels_button.hide()
                self.trace_management_splitter.hide()
                self._clear_pane_layout()
                for pane_id, frame in self._pane_frames.items():
                    frame.setVisible(pane_id == self._active_pane_id)
                self.pane_grid.addWidget(self._pane_frames[self._active_pane_id])
                self._set_main_sizes(0, max(sum(self.main_splitter.sizes()), 1))
                make_icon_only(self.maximize_plot_button, "maximize", "Restore Layout")
                return
            state = self._plot_layout_state
            if not self._multi_pane_maximized or state is None or "trace_hidden" not in state:
                self._multi_pane_maximized = False
                self._plot_layout_state = None
                return
            self._multi_pane_maximized = False
            self.controls_panel.setHidden(state["channels_hidden"])
            self.toggle_channels_button.setHidden(state["toggle_hidden"])
            self.trace_management_splitter.setHidden(state["trace_hidden"])
            self._restore_main_sizes(state)
            self.right_splitter.setSizes(state["right_sizes"])
            self._layout_panes(state["pane_layout"])
            self._restore_pane_splitter_sizes(state["pane_sizes"])
            make_icon_only(self.maximize_plot_button, "maximize", "Maximize Plot")
            self._plot_layout_state = None
            self._render_multi_panes()
            return
        secondary_widgets = (self.trace_management_splitter,)
        if maximized:
            self._plot_layout_state = {
                "main_sizes": self._main_sizes(), "main_portrait": self._portrait,
                "right_sizes": self.right_splitter.sizes(),
                "plot_1d_sizes": self.plot_1d_splitter.sizes(),
                "plot_2d_sizes": self.plot_2d_splitter.sizes(),
                "hidden": {widget: widget.isHidden() for widget in secondary_widgets},
                "channels_hidden": self.controls_panel.isHidden(),
                "toggle_hidden": self.toggle_channels_button.isHidden(),
            }
            self.controls_panel.hide()
            self.toggle_channels_button.hide()
            for widget in secondary_widgets:
                widget.hide()
            self._set_main_sizes(0, max(sum(self.main_splitter.sizes()), 1))
            make_icon_only(self.maximize_plot_button, "maximize", "Restore Layout")
            return

        state = self._plot_layout_state
        if state is None or "hidden" not in state:
            self._plot_layout_state = None
            return
        self.controls_panel.setHidden(state["channels_hidden"])
        self.toggle_channels_button.setHidden(state["toggle_hidden"])
        for widget, was_hidden in state["hidden"].items():
            widget.setHidden(was_hidden)
        self._restore_main_sizes(state)
        self.right_splitter.setSizes(state["right_sizes"])
        self.plot_1d_splitter.setSizes(state["plot_1d_sizes"])
        self.plot_2d_splitter.setSizes(state["plot_2d_sizes"])
        make_icon_only(self.maximize_plot_button, "maximize", "Maximize Plot")
        self._plot_layout_state = None

    # Portrait screens: plot on top, tool panel below ------------------------
    def _main_sizes(self) -> list[int]:
        """Main splitter sizes as [tool panel, plot], whichever way it is laid out."""
        sizes = self.main_splitter.sizes()
        return [sizes[1], sizes[0]] if self._portrait else sizes

    def _set_main_sizes(self, controls: int, plot: int) -> None:
        self.main_splitter.setSizes([plot, controls] if self._portrait else [controls, plot])

    def _restore_main_sizes(self, state: dict) -> None:
        if state.get("main_portrait", False) == self._portrait:
            self._set_main_sizes(*state["main_sizes"])

    def _main_extent(self) -> int:
        return self.main_splitter.height() if self._portrait else self.main_splitter.width()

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
        splitter = self.main_splitter
        controls_hidden = self.controls_panel.isHidden()
        if portrait:
            self._landscape_sizes = list(splitter.sizes())
            self._landscape_trace_ratio = self._trace_area_ratio
        self._portrait = portrait
        from app.gui.portrait import apply_portrait_margin

        apply_portrait_margin(self, portrait)       # the bottom of a portrait monitor is hard to see
        self._set_controls_columns(portrait)
        splitter.setOrientation(Qt.Vertical if portrait else Qt.Horizontal)
        splitter.insertWidget(0, self.right_splitter if portrait else self.controls_panel)
        splitter.setStretchFactor(0 if portrait else 1, 1)
        splitter.setStretchFactor(1 if portrait else 0, 0)
        if portrait:
            splitter.setHandleWidth(5)
            handle = splitter.handle(1)
            if handle is not None:
                handle.setEnabled(True)
        total = max(self._main_extent(), 500)
        self._apply_controls_width_limits()
        if getattr(self, "_surface_layout_active", False) and not portrait:
            self._set_surface_layout_mode(True)
        if controls_hidden:
            self._set_main_sizes(0, total)
        elif portrait:
            self._portrait_user_sized = False
            self._fit_portrait_sizes()
            QTimer.singleShot(0, self._fit_portrait_sizes)           # again once the window has its size
        else:
            ratio = getattr(self, "_landscape_trace_ratio", None)
            if ratio is not None:
                self._restore_trace_area_ratio(ratio)
            sizes = self._landscape_sizes
            if sizes and len(sizes) == 2 and sum(sizes) > 0:
                splitter.setSizes(sizes)
            else:
                splitter.setSizes([280, max(200, total - 280)])
            self._apply_controls_width_limits()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().showEvent(event)
        self._update_orientation()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().moveEvent(event)
        self._update_orientation()

    PORTRAIT_PLOT_ASPECT = 1.25          # largest plot on portrait screens: width : height (still wider than tall)
    PORTRAIT_TRACE_HEIGHT = 230          # the Log Entries / Trace list under the 1D plot

    def _portrait_plot_area(self) -> tuple[int, int]:
        """(plot height, list height) for a portrait screen: the plot as wide as the window and
        PORTRAIT_PLOT_ASPECT wider than tall, the Trace list below it in 1D."""
        width = max(300, self.main_splitter.width())
        plot = int(width / self.PORTRAIT_PLOT_ASPECT)
        trace = self.PORTRAIT_TRACE_HEIGHT if self.mode_combo.currentIndex() == 0 else 0
        return plot, trace

    def _fit_portrait_sizes(self) -> None:
        """Portrait: plot on top at a landscape-like shape; the settings (two columns) get the rest."""
        if not self._portrait or getattr(self, "_portrait_user_sized", False) or self.controls_panel.isHidden():
            return
        total = self._main_extent()
        if total < 400:
            return
        plot, trace = self._portrait_plot_area()
        header = 48                                   # Trace n / N row above the plot
        content = self.controls_scroll_area.widget()
        needed = content.sizeHint().height() + 12 if content is not None else 300
        self._portrait_fitted_for = needed - 12
        room = total - max(needed, 300) - header - 8  # what the two columns of settings leave
        if trace:                                     # 1D: the plot up to 1.25 : 1, the list below gets the rest
            plot = max(200, min(plot, room - trace))
            trace = max(trace, room - plot)
        else:
            plot = max(200, min(plot, room))
            spare = room - plot                       # 2D: what is left after the plot reached 1.25 : 1
            gap = int(max(8, min(14, 8 + spare / 30)))
            if gap != getattr(self, "_portrait_gap", 8):
                self._portrait_gap = gap
                self._loosen_controls(True, gap)
                needed = content.sizeHint().height() + 12 if content is not None else 300
                plot = max(200, min(plot, total - max(needed, 300) - header - 8))
        area = min(total - 300, plot + trace + header + 8)
        area = max(area, min(total - 200, int(total * 0.55)))   # a short window: the plot still gets most of it
        self._set_main_sizes(total - area, area)
        if trace and self._trace_area_splitter() is self.plot_1d_splitter:
            self._restore_trace_area_ratio(trace / float(max(plot + trace, 1)))

    def _on_main_splitter_moved(self, *_args) -> None:
        if self._portrait:
            self._portrait_user_sized = True          # the user chose the split: keep it

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API spelling
        super().resizeEvent(event)
        if getattr(self, "_portrait", False) and not getattr(self, "_portrait_user_sized", True):
            QTimer.singleShot(0, self._fit_portrait_sizes)

    def _apply_controls_width_limits(self) -> None:
        # The left panel never goes narrower than its widest row, so no button is clipped.
        if self._portrait:
            big = 16777215
            self.controls_panel.setMinimumWidth(0)
            self.controls_panel.setMaximumWidth(big)
            self.controls_panel.setMinimumHeight(180)
            self.controls_panel.setMaximumHeight(big)
            return
        self.controls_panel.setMinimumHeight(0)
        self.controls_panel.setMaximumHeight(16777215)
        if getattr(self, "_surface_layout_active", False):
            return
        content = self.controls_scroll_area.widget()
        needed = content.minimumSizeHint().width() + 18 if content is not None else 0
        minimum = max(260, needed)
        self.controls_panel.setMinimumWidth(minimum)
        self.controls_panel.setMaximumWidth(max(320, minimum + 60))
        sizes = self.main_splitter.sizes()
        if self.main_splitter.isVisible() and sizes[0] and sizes[0] < minimum and not self.controls_panel.isHidden():
            self.main_splitter.setSizes([minimum, max(200, sizes[1] - (minimum - sizes[0]))])

    def _fit_plot_controls_stack(self, index: int) -> None:
        # A QStackedWidget reserves its tallest page; size it to the visible
        # page so 1D/2D settings are not followed by the 3D page's empty height.
        for page_index in range(self.plot_controls_stack.count()):
            page = self.plot_controls_stack.widget(page_index)
            policy = page.sizePolicy()
            policy.setVerticalPolicy(
                QSizePolicy.Policy.Preferred if page_index == index else QSizePolicy.Policy.Ignored
            )
            page.setSizePolicy(policy)
        self.plot_controls_stack.updateGeometry()

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-weight: 600; padding-top: 5px;")
        return label

    def _build_controls_panel(self) -> QWidget:
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        self.controls_scroll_area = QScrollArea(panel)
        self.controls_scroll_area.setWidgetResizable(True)
        self.controls_scroll_area.setFrameShape(QScrollArea.NoFrame)
        self.controls_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)
        layout.addWidget(self._section_label("PLOT SETTINGS"))
        self.plot_controls_stack = QStackedWidget()
        self.plot_controls_stack.addWidget(self._build_1d_controls_panel())
        self.plot_controls_stack.addWidget(self._build_2d_controls_panel())
        self._nd_controls_page = self._build_nd_controls_panel()
        # The 3D pages live outside the Viewer (3D window); register them so
        # language changes reach them even before that window is first opened.
        self.localizer.bind(self._nd_controls_page)
        self.localizer.bind(self._nd_plot_page)
        self.plot_controls_stack.currentChanged.connect(self._fit_plot_controls_stack)
        self.plot_controls_stack.currentChanged.connect(self._sync_controls_right_stack)
        self._fit_plot_controls_stack(self.plot_controls_stack.currentIndex())
        self.plot_controls_stack.currentChanged.connect(lambda *_: QTimer.singleShot(0, self._apply_controls_width_limits))
        layout.addWidget(self.plot_controls_stack)
        # View Preset: on the pane row before Sync Trace (it saves the whole view, not one plot setting)
        self.view_preset_bar = QWidget()
        self.view_preset_bar.setObjectName("viewPresetBar")
        preset_buttons = QHBoxLayout(self.view_preset_bar)
        preset_buttons.addWidget(QLabel("View Preset:"))
        self.view_preset_combo = QComboBox()
        self.view_preset_combo.setObjectName("viewPresetSelector")
        self.view_preset_combo.setMinimumWidth(160)
        self.view_preset_combo.addItem("Select View Preset", userData=None)
        preset_buttons.addWidget(self.view_preset_combo)
        # 2026-12-05: real buttons (icon + word) like Reset Layout, so they are seen and look like Solara buttons
        self.save_view_preset_button = QPushButton(icon("save"), "Save")
        self.save_view_preset_button.setToolTip("Save View Preset")
        self.save_view_preset_button.setAccessibleName("Save View Preset")
        self.update_view_preset_button = QPushButton(icon("reload"), "Update")
        self.update_view_preset_button.setToolTip("Update selected View Preset")
        self.update_view_preset_button.setAccessibleName("Update View Preset")
        self.delete_view_preset_button = QPushButton(icon("delete"), "Delete")
        self.delete_view_preset_button.setToolTip("Delete selected View Preset")
        self.delete_view_preset_button.setAccessibleName("Delete View Preset")
        for button in (self.save_view_preset_button, self.update_view_preset_button,
                       self.delete_view_preset_button):
            button.setObjectName("viewPresetButton")
            button.setIconSize(QSize(15, 15))
            preset_buttons.addWidget(button)
        preset_buttons.setContentsMargins(8, 0, 8, 0)
        preset_buttons.setSpacing(4)
        row = getattr(self, "_pane_controls_layout", None)
        if row is not None:
            row.insertWidget(row.indexOf(self.sync_trace_checkbox), self.view_preset_bar)
            row.insertWidget(row.indexOf(self.sync_trace_checkbox), self.colormap_bar)
            self._show_mode_bars(self.mode_combo.currentIndex())
        else:
            layout.addWidget(self.view_preset_bar)
        self.view_preset_combo.currentIndexChanged.connect(self._on_view_preset_selected)
        self.save_view_preset_button.clicked.connect(self._save_view_preset)
        self.update_view_preset_button.clicked.connect(self._update_view_preset)
        self.delete_view_preset_button.clicked.connect(self._delete_view_preset)
        self._update_view_preset_controls()

        formula_head = QWidget()
        formula_head_layout = QHBoxLayout(formula_head)
        formula_head_layout.setContentsMargins(0, 0, 0, 0)
        formula_head_layout.setSpacing(6)
        formula_head_layout.addWidget(self._section_label("FORMULA"))
        formula_hint = QLabel("(blank = that axis unchanged)")
        formula_hint.setObjectName("formulaHint")
        formula_hint.setStyleSheet("color: palette(placeholder-text); padding-top: 5px;")
        formula_head_layout.addWidget(formula_hint)
        formula_head_layout.addStretch(1)
        # v1.1.0: whether the equations act on this pane, visible even with the boxes scrolled away
        self.formula_on_badge = QLabel("● Enabled")
        self.formula_on_badge.setObjectName("formulaOnBadge")
        self.formula_on_badge.setStyleSheet("color: %s; font-weight: 600; padding-top: 5px;" % STATUS["ok"])
        self.formula_on_badge.hide()
        formula_head_layout.addWidget(self.formula_on_badge)
        layout.addWidget(formula_head)
        self.formula_controls = QWidget()
        formula_layout = QVBoxLayout(self.formula_controls)
        formula_layout.setContentsMargins(0, 0, 0, 0)
        formula_layout.setSpacing(2)
        self.x_formula_edit = QLineEdit()
        self.x_formula_edit.setObjectName("xFormulaInput")
        self.x_formula_edit.setPlaceholderText("x")
        self.y_formula_edit = QLineEdit()
        self.y_formula_edit.setObjectName("yFormulaInput")
        self.y_formula_edit.setPlaceholderText("y")
        from app.gui.math_render import FormulaPreviewLabel

        self.x_formula_preview = FormulaPreviewLabel("x′ = x")
        self.y_formula_preview = FormulaPreviewLabel("y′ = y")
        for preview in (self.x_formula_preview, self.y_formula_preview):
            preview.setWordWrap(True)
            preview.setMinimumHeight(24)
            preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
            preview.setObjectName("formulaPreview")
        # v1.1.0: one line per axis ("x = [x]", "y = [y]"), two lines shorter so the sidebar needs no scroll bar.
        for label, editor in (("x", self.x_formula_edit), ("y", self.y_formula_edit)):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            name = QLabel(f"{label} =")
            name.setObjectName("formulaAxisName")
            line.addWidget(name)
            line.addWidget(editor, 1)
            formula_layout.addLayout(line)
        # The typeset preview (fractions as real fractions) pops up under the box being typed in and
        # disappears when you leave it, instead of taking two permanent lines.
        self.formula_popup = QFrame(self, floating_panel_flags())
        self.formula_popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.formula_popup.setObjectName("formulaPreviewPopup")
        self.formula_popup.setFrameShape(QFrame.Shape.NoFrame)   # its round G3 panel: app/solara/frames.py
        popup_layout = QVBoxLayout(self.formula_popup)
        popup_layout.setContentsMargins(8, 4, 8, 4)
        popup_layout.addWidget(self.x_formula_preview)
        popup_layout.addWidget(self.y_formula_preview)
        self.formula_popup.hide()
        self._formula_focus_watcher = _FormulaFocusWatcher(self._formula_box_focused, self._formula_box_left, self)
        for editor in (self.x_formula_edit, self.y_formula_edit):
            editor.installEventFilter(self._formula_focus_watcher)
            editor.returnPressed.connect(self.formula_popup.hide)
        self.formula_status_label = QLabel("")
        self.formula_status_label.setWordWrap(True)
        self.formula_status_label.hide()             # appears only when there is something to report
        formula_layout.addWidget(self.formula_status_label)
        self.formula_enable_button = QPushButton("Equations: Off")
        self.formula_enable_button.setObjectName("formulaEnableButton")
        self.formula_enable_button.setCheckable(True)
        self.formula_enable_button.setToolTip(
            "Switch the x / y equations on or off. The typed text is kept, so you can flip "
            "between e.g. y^2 and y without retyping. Works for 1D traces and 2D maps."
        )
        formula_layout.addWidget(self.formula_enable_button)
        self._formula_preview_timer = QTimer(self)
        self._formula_preview_timer.setSingleShot(True)
        self._formula_preview_timer.setInterval(180)
        self._formula_preview_timer.timeout.connect(self._refresh_formula_previews)
        self._formula_apply_timer = QTimer(self)
        self._formula_apply_timer.setSingleShot(True)
        self._formula_apply_timer.setInterval(500)
        self._formula_apply_timer.timeout.connect(self._apply_formula_inputs)
        self.x_formula_edit.textChanged.connect(self._on_formula_text_changed)
        self.y_formula_edit.textChanged.connect(self._on_formula_text_changed)
        self.formula_enable_button.toggled.connect(self._on_formula_toggled)
        layout.addWidget(self.formula_controls)

        # Marks & Local Analysis: a small window by default; can be put back into this sidebar
        self.marks_dock_section = QWidget()
        self.marks_dock_section.setObjectName("marksDockSection")
        self._marks_dock_layout = QVBoxLayout(self.marks_dock_section)
        self._marks_dock_layout.setContentsMargins(0, 0, 0, 0)
        marks_head = QHBoxLayout()
        self._marks_dock_layout.addLayout(marks_head)   # attach first, then fill (see batch_panel)
        marks_head.addWidget(self._section_label("MARKS"))
        marks_head.addStretch(1)
        self.marks_popout_button = QToolButton()
        self.marks_popout_button.setText("Pop Out")
        self.marks_popout_button.setToolTip("Show Marks & Local Analysis in their own small window")
        self.marks_popout_button.clicked.connect(lambda: self._set_marks_docked(False))
        marks_head.addWidget(self.marks_popout_button)
        layout.addWidget(self.marks_dock_section)
        layout.addStretch(1)     # leftover height goes below everything, not into the plot settings
        self.marks_window = QWidget(self, Qt.WindowType.Tool)
        self.marks_window.setObjectName("marksWindow")
        self.marks_window.setWindowTitle("Marks & Local Analysis")
        self._marks_window_layout = QVBoxLayout(self.marks_window)
        self._marks_window_layout.setContentsMargins(6, 6, 6, 6)
        window_head = QHBoxLayout()
        self._marks_window_layout.addLayout(window_head)
        self.marks_on_top_checkbox = QCheckBox("Always on top")
        self.marks_on_top_checkbox.toggled.connect(self._set_marks_on_top)
        window_head.addWidget(self.marks_on_top_checkbox)
        window_head.addStretch(1)
        self.marks_dock_button = QToolButton()
        self.marks_dock_button.setText("Dock to Sidebar")
        self.marks_dock_button.setToolTip("Put Marks & Local Analysis back into the left sidebar")
        self.marks_dock_button.clicked.connect(lambda: self._set_marks_docked(True))
        window_head.addWidget(self.marks_dock_button)
        self.marks_window.resize(380, 620)
        store = prefs()
        self.marks_on_top_checkbox.setChecked(store.value("viewer/marks_on_top", False, type=bool))
        self._set_marks_docked(store.value("viewer/marks_docked", False, type=bool), show=False)
        # Portrait screens: the settings sit below the plot in two columns. The right column takes the
        # Fixed Rotation / Traces / Third dimension box (see _set_controls_columns); in landscape it is
        # hidden and the panel is exactly the single column it always was.
        columns = QWidget()
        columns_layout = QHBoxLayout(columns)
        columns_layout.setContentsMargins(0, 0, 0, 0)
        columns_layout.setSpacing(0)
        columns_layout.addWidget(content, 1)
        self.controls_right_column = QWidget()
        self.controls_right_column.setObjectName("controlsRightColumn")
        right_layout = QVBoxLayout(self.controls_right_column)
        right_layout.setContentsMargins(6, 4, 6, 4)
        right_layout.setSpacing(4)
        self.controls_right_stack = QStackedWidget()
        right_layout.addWidget(self.controls_right_stack)
        right_layout.addStretch(1)
        self.controls_right_column.hide()
        columns_layout.addWidget(self.controls_right_column, 1)
        self._controls_columns_portrait = False
        self._config_form_rows: dict = {}
        self.controls_scroll_area.setWidget(columns)
        panel_layout.addWidget(self.controls_scroll_area)
        return panel

    def _set_controls_columns(self, portrait: bool) -> None:
        """Portrait: move the plot config boxes (Fixed Rotation, Traces / Third dimension) into the right
        column, so the settings are two columns of normal height instead of one long strip."""
        if portrait == self._controls_columns_portrait:
            return
        self._controls_columns_portrait = portrait
        pairs = ((getattr(self, "_controls_form_1d", None), self.plot_config_1d),
                 (getattr(self, "_controls_form_2d", None), self.plot_config_2d))
        for form, panel in pairs:
            if form is None:
                continue
            if portrait:
                row, _role = form.getWidgetPosition(panel)
                if row < 0:
                    continue
                self._config_form_rows[id(panel)] = row
                form.takeRow(panel)
                self.controls_right_stack.addWidget(panel)   # the stack shows only the current mode's box
            else:
                self.controls_right_stack.removeWidget(panel)
                form.insertRow(self._config_form_rows.get(id(panel), form.rowCount()), panel)
                panel.show()
        self.controls_right_column.setVisible(portrait)
        self._loosen_controls(portrait)
        self._sync_controls_right_stack()
        self._fit_plot_controls_stack(self.plot_controls_stack.currentIndex())

    def _loosen_controls(self, portrait: bool, gap: int = 8) -> None:
        """Portrait: more air between the rows of the two columns (they have the height); ``gap`` px."""
        content = self.controls_scroll_area.widget()
        layouts = [content.layout()] if content is not None else []
        layouts.append(self.controls_right_column.layout())
        for form in (getattr(self, "_controls_form_1d", None), getattr(self, "_controls_form_2d", None)):
            if form is not None:
                layouts.append(form)
        layouts += [panel.layout() for panel in (self.plot_config_1d, self.plot_config_2d)]
        saved = self.__dict__.setdefault("_landscape_spacing", {})
        for layout in layouts:
            if layout is None:
                continue
            key = id(layout)
            if portrait:
                if key not in saved:
                    saved[key] = (layout.spacing(),
                                  layout.verticalSpacing() if hasattr(layout, "verticalSpacing") else None)
                spacing, vertical = saved[key]
                if hasattr(layout, "setVerticalSpacing"):
                    layout.setVerticalSpacing(max(gap, vertical if vertical is not None and vertical >= 0 else 0))
                else:
                    layout.setSpacing(max(gap + 2, spacing))
            elif key in saved:
                spacing, vertical = saved.pop(key)
                if hasattr(layout, "setVerticalSpacing") and vertical is not None:
                    layout.setVerticalSpacing(vertical)
                else:
                    layout.setSpacing(spacing)

    def _sync_controls_right_stack(self, *_args) -> None:
        if not getattr(self, "_controls_columns_portrait", False):
            return
        index = self.plot_controls_stack.currentIndex()
        panel = (self.plot_config_1d, self.plot_config_2d)[index] if index in (0, 1) else None
        stack = self.controls_right_stack
        for page_index in range(stack.count()):
            page = stack.widget(page_index)
            policy = page.sizePolicy()
            policy.setVerticalPolicy(QSizePolicy.Policy.Preferred if page is panel else QSizePolicy.Policy.Ignored)
            page.setSizePolicy(policy)
        if panel is not None and stack.indexOf(panel) >= 0:
            stack.setCurrentWidget(panel)
        for page_index in range(stack.count()):      # v1.1.0: only that box: the other mode's box was shown on
            page = stack.widget(page_index)          # top of it (the "Traces" / Fixed Rotation overlap)
            page.setVisible(page is stack.currentWidget())
        self.controls_right_column.setVisible(panel is not None)
        stack.updateGeometry()

    # ---- Plot config (Fixed Rotation / Third dimension) --------------------------

    def _connect_plot_config_panel(self, panel: PlotConfigPanel) -> None:
        panel.changed.connect(lambda panel=panel: self._on_plot_config_changed(panel))
        panel.calculate_requested.connect(self._calculate_rotation)
        panel.db_toggled.connect(lambda checked, panel=panel: self._on_plot_in_db_toggled(panel, checked))

    def _on_plot_in_db_toggled(self, panel: PlotConfigPanel, checked: bool) -> None:
        if panel is self.plot_config_1d:
            if self.db_checkbox.isEnabled():
                self.db_checkbox.setChecked(checked)
            return
        combo = self.transform_combo_2d
        target = combo.findData("magnitude_db" if checked else "magnitude")
        if target >= 0 and combo.currentData() in ("magnitude", "magnitude_db"):
            combo.setCurrentIndex(target)
            self._note_data_operation()

    def _sync_db_panels(self, *_args) -> None:
        self.plot_config_1d.set_db_state(self.db_checkbox.isChecked(), self.db_checkbox.isEnabled())
        key = self.transform_combo_2d.currentData()
        self.plot_config_2d.set_db_state(key == "magnitude_db", key in ("magnitude", "magnitude_db"))

    def _active_config(self) -> PlotConfig:
        state = self._pane_states.get(self._active_pane_id)
        return state.config if state is not None else PlotConfig()

    def _show_config_on_panels(self, config: PlotConfig) -> None:
        for panel in (self.plot_config_1d, self.plot_config_2d):
            panel.set_config(config)
        self._apply_trace_list_visibility(config)

    def _apply_trace_list_visibility(self, config: PlotConfig) -> None:
        if hasattr(self, "log_entries"):
            self.log_entries.setVisible(config.show_trace_list or self.mode_combo.currentIndex() != 1)

    def _on_plot_config_changed(self, panel: PlotConfigPanel) -> None:
        if self._multi_pane_loading or self.experiment is None:
            return
        state = self._pane_states.get(self._active_pane_id)
        if state is None:
            return
        previous_op = state.config.operation
        state.config = panel.config()
        if (panel is self.plot_config_1d and state.config.operation == OP_HIST2D
                and previous_op != OP_HIST2D):
            self._show_iq_histogram(state.config)
        other = self.plot_config_2d if panel is self.plot_config_1d else self.plot_config_1d
        other.set_config(state.config)
        self._apply_trace_list_visibility(state.config)
        self._note_data_operation()
        self._redraw_current_plot()
        self._schedule_display_state_save()

    def _show_iq_histogram(self, config: PlotConfig) -> None:
        y_cand = self.y_combo.currentData()
        if self.experiment is None or y_cand is None:
            return
        try:
            x_values, z_values = self._rotation_probe()
            if np.iscomplexobj(z_values):
                z_values = rotate_complex(x_values, z_values, config, self._probe_x_unit(), self._delay_channel())
        except Exception as error:
            self.statusBar().showMessage(f"Histogram-2D unavailable: {error}")
            return
        if self._iq_histogram_dialog is None:
            self._iq_histogram_dialog = IQHistogramDialog(self)
        dialog = self._iq_histogram_dialog
        if not dialog.show_trace(z_values, config.bins, unit=y_cand.unit, name=y_cand.name):
            self.statusBar().showMessage("Histogram-2D needs complex (I/Q) data; this channel is real.")
        dialog.show()
        dialog.raise_()

    def _calculate_rotation(self, kind: str) -> None:
        """Fill Rotation/x or Fixed Rotation from the data on screen."""
        if self.experiment is None:
            return
        config = self._active_config()
        try:
            x_values, z_values = self._rotation_probe()
        except Exception as error:
            self.statusBar().showMessage(f"Cannot calculate rotation: {error}")
            return
        if not np.iscomplexobj(z_values):
            self.statusBar().showMessage("Rotation needs complex (I/Q) data; this channel is real.")
            return
        panel = self.plot_config_2d if self.mode_combo.currentIndex() == 1 else self.plot_config_1d
        if kind == "phase_delay":
            tau = calculate_phase_delay_ns(x_values, z_values, self._probe_x_unit(),
                                           current_ns=config.delay_for(self._delay_channel()))
            self._auto_delay_key = self._auto_delay_probe_key()
            panel.apply_auto_delay(tau)
            span = phase_span_deg(x_values, z_values, tau, self._probe_x_unit())
            self.statusBar().showMessage(
                f"Phase delay τ = {tau:.4g} ns: the phase now spans {span:.0f}° "
                + ("(no unwrap needed)" if span < 360 else "(still more than 360°: resonance or noise)"), 8000)
            return
        delay = config.delay_for(self._delay_channel())
        if delay:                                       # Rotation/x and Fixed are fitted after the delay
            z_values = z_values * delay_phasor(x_values, delay, self._probe_x_unit())
        if kind == "rotation_per_x":
            panel.rotation_per_x_spin.setValue(calculate_rotation_per_x(x_values, z_values))
        else:
            panel.fixed_rotation_spin.setValue(
                calculate_fixed_rotation(x_values, z_values, config.rotation_per_x)
            )

    def _delay_channel(self) -> str | None:
        """Channel of the trace on screen (picks the per-port Phase delay and the ZNA port offsets)."""
        try:
            if self.mode_combo.currentIndex() == 1:
                return self.z_combo_2d.currentText() or None
            y_cand = self.y_combo.currentData()
            return getattr(y_cand, "base_channel", None) or getattr(y_cand, "name", None)
        except Exception:
            return None

    def _update_delay_context(self) -> None:
        """Tell both Plot config panels which S-parameter is on screen and the file's ZNA port offsets."""
        channel = self._delay_channel()
        key = (id(self.experiment), channel)
        if getattr(self, "_zna_delay_key", None) != key:
            try:
                self._zna_delay = zna_port_delays(self.experiment, channel) if self.experiment is not None else {}
            except Exception:
                self._zna_delay = {}
            self._zna_delay_key = key
        pair = sparam_ports(channel)
        for panel in (self.plot_config_1d, self.plot_config_2d):
            panel.set_delay_context(pair, self._zna_delay)

    def _auto_delay_probe_key(self):
        try:
            entry = self.log_entries.current_row() if self.mode_combo.currentIndex() == 0 else None
        except Exception:
            entry = None
        x = self.x_combo_2d.currentText() if self.mode_combo.currentIndex() == 1 else self.x_combo.currentText()
        return (id(self.experiment), self.mode_combo.currentIndex(), self._delay_channel(), x, entry)

    def _auto_phase_delay(self) -> None:
        """Phase delay "Auto": refit when the trace on screen changed (file, channel, X axis, entry)."""
        config = self._active_config()
        if not config.phase_delay_auto or self.experiment is None:
            return
        key = self._auto_delay_probe_key()
        if key == getattr(self, "_auto_delay_key", None):
            return
        self._auto_delay_key = key
        try:
            x_values, z_values = self._rotation_probe()
        except Exception:
            return
        if not np.iscomplexobj(z_values):
            return
        tau = calculate_phase_delay_ns(x_values, z_values, self._probe_x_unit(),
                                       current_ns=self._active_config().delay_for(self._delay_channel()))
        panel = self.plot_config_2d if self.mode_combo.currentIndex() == 1 else self.plot_config_1d
        panel.apply_auto_delay(tau)

    def _probe_x_unit(self) -> str | None:
        """Unit of the X axis that ``_rotation_probe`` returns (for the phase delay: Hz, MHz, GHz …)."""
        try:
            if self.mode_combo.currentIndex() == 1:
                state = self._pane_states[self._active_pane_id]
                return self._fetch_2d_grid(
                    self.z_combo_2d.currentText(), self.x_combo_2d.currentText(),
                    self.y_combo_2d.currentText(), "raw", state,
                ).x_unit
            x_cand = self.x_combo.currentData()
            return getattr(x_cand, "unit", None)
        except Exception:
            return None

    def _rotation_probe(self):
        """(x, complex z) of the trace, or the average trace of the map, before any rotation."""
        if self.mode_combo.currentIndex() == 1:
            state = self._pane_states[self._active_pane_id]
            grid = self._fetch_2d_grid(
                self.z_combo_2d.currentText(), self.x_combo_2d.currentText(),
                self.y_combo_2d.currentText(), "raw", state,
            )
            z = np.asarray(grid.z_values)
            if np.iscomplexobj(z):
                rows = z[:: max(1, z.shape[0] // 50)]
                phase = np.unwrap(np.angle(rows), axis=1)
                mean_phase = np.nanmedian(phase - phase[:, :1], axis=0) + np.angle(rows[:, 0]).mean()
                return grid.x_values, np.nanmean(np.abs(rows), axis=0) * np.exp(1j * mean_phase)
            return grid.x_values, z
        x_cand, y_cand = self.x_combo.currentData(), self.y_combo.currentData()
        entry = self.log_entries.current_row()
        x = self._axis_data_with_modifiers(x_cand, entry)
        z = np.asarray(self.cached.get_data(
            y_cand.base_channel, transform="raw", entry_slice=entry)).reshape(-1)
        return x, z

    def _redraw_current_plot(self) -> None:
        if getattr(self, "_disposed", False):
            return
        if self.mode_combo.currentIndex() == 1:
            self._rebuild_2d_plot()
        else:
            self.update_plot(preserve_view=False)

    def _on_third_channel_selected(self, name: str) -> None:
        if name and self.y_combo_2d.findText(name) >= 0 and self.y_combo_2d.currentText() != name:
            self.y_combo_2d.setCurrentText(name)

    def _sync_third_channel_combo(self) -> None:
        names = [self.y_combo_2d.itemText(i) for i in range(self.y_combo_2d.count())]
        self.plot_config_2d.set_third_channels(names, self.y_combo_2d.currentText())

    def _on_2d_slice_changed(self) -> None:
        state = self._pane_states.get(self._active_pane_id)
        if state is not None:
            state.fixed_indices = self.slice_explorer_2d.current_fixed()
        if not self._multi_pane_loading:
            self._rebuild_2d_plot()

    def _refresh_2d_slice_dimensions(self) -> None:
        """Offer a slider for every dimension that is neither X nor Y of the 2D map."""
        if self.experiment is None or self.mgr is None:
            self.slice_explorer_2d.clear()
            self.slice_explorer_2d.setVisible(False)
            return
        z_name = self.z_combo_2d.currentText()
        shown = {self.x_combo_2d.currentText(), self.y_combo_2d.currentText()}
        try:
            dimensions = self.mgr.list_dimensions(z_name) if z_name else []
        except Exception:
            dimensions = []
        remaining = [dim for dim in dimensions if dim.name not in shown] if len(dimensions) > 2 else []
        state = self._pane_states.get(self._active_pane_id)
        preserve = dict(state.fixed_indices) if state is not None else {}
        preserve.update(self.slice_explorer_2d.current_fixed())
        with QSignalBlocker(self.slice_explorer_2d):
            self.slice_explorer_2d.set_dimensions(remaining, preserve_indices=preserve)
        self.slice_explorer_2d.setVisible(bool(remaining))
        if state is not None:
            state.fixed_indices = self.slice_explorer_2d.current_fixed()

    def _fetch_2d_grid(self, z_name: str, x_name: str, y_name: str, transform: str, state):
        """Cached 2D (or N-D slice) grid, honouring the pane's slice indices."""
        dimensions = self.mgr.list_dimensions(z_name)
        if len(dimensions) > 2:
            return self.cached.get_nd_slice(
                z_name, x_name, y_name, fixed=dict(state.fixed_indices), transform=transform,
            )
        return self.cached.get_2d_data(x_name, y_name, z_name, transform=transform)

    def _build_2d_grid(self, z_name: str, x_name: str, y_name: str, transform: str, state):
        """Fetch + rotation + component + Operation/Smooth + equations for one pane."""
        config = state.config
        grid = self._fetch_2d_grid(z_name, x_name, y_name, transform, state)
        phase_transform = transform in ("phase_deg", "phase_rad")
        z = np.asarray(grid.z_values)
        raw_complex = None
        if config.rotates() or config.operation in (OP_HIST2D,) or (
                config.unwrap_angle and phase_transform):
            raw = np.asarray(self._fetch_2d_grid(z_name, x_name, y_name, "raw", state).z_values)
            if np.iscomplexobj(raw):
                raw_complex = raw
        if raw_complex is not None:
            rotated = raw_complex
            delay = config.delay_for(z_name)
            if delay:
                rotated = rotated * delay_phasor(grid.x_values, delay, grid.x_unit)[None, :]
            if config.rotation_per_x or config.fixed_rotation:
                rotated = rotated * rotation_phasor(
                    grid.x_values, config.rotation_per_x, config.fixed_rotation)[None, :]
            if config.auto_rotate:
                angles = principal_angles_deg(rotated)
                rotated = rotated * np.exp(-1j * np.deg2rad(angles))[:, None]
            if config.operation == OP_HIST2D:
                re, im, counts = histogram_iq(rotated, config.bins)
                return replace(
                    grid, x_values=re, y_values=im, z_values=counts, x_name="Real", y_name="Imag",
                    x_unit=grid.z_unit, y_unit=grid.z_unit, z_name="Counts", z_unit=None,
                    transform="counts", operation_label="Histogram-2D", display_unit="",
                    fixed_dims=dict(grid.fixed_dims),
                )
            z = apply_transform(rotated, transform)
        if config.unwrap_angle and phase_transform:
            unit = "deg" if transform == "phase_deg" else "rad"
            z = np.stack([unwrap_phase(row, unit=unit) for row in np.asarray(z, dtype=float)])
        z = np.real(z) if np.iscomplexobj(z) else np.asarray(z, dtype=float)
        x_values, y_values = np.asarray(grid.x_values), np.asarray(grid.y_values)
        x_name, x_unit, y_name_out, y_unit = grid.x_name, grid.x_unit, grid.y_name, grid.y_unit
        z_name_out, labels = grid.z_name, []
        if config.operation in (OP_HIST2D, OP_HIST):
            centres, counts = histogram_columns(z, config.bins)
            return replace(
                grid, y_values=centres, z_values=counts, y_name=grid.z_name, y_unit=grid.z_unit,
                z_name="Counts", z_unit=None, transform="counts",
                operation_label="Histogram", display_unit="", fixed_dims=dict(grid.fixed_dims),
            )
        if config.operation == OP_FFT:
            freq, amp = fft_rows(z, x_values)
            if freq.size:
                grid = replace(grid, x_values=freq, x_name=f"1/{x_name}",
                               x_unit=f"1/{x_unit}" if x_unit else None)
                z, x_values = amp, freq
                labels.append("FFT")
        else:
            z, unit_mode = apply_grid_operations(z, x_values, y_values, config)
        if config.operation != OP_FFT:
            unit_mode = unit_mode
            if config.operation not in ("None", "FFT") or config.third_operation != "None":
                labels.extend(
                    name for name in (config.operation, config.third_operation) if name != "None")
            base_unit = self._transformed_unit(grid.transform, grid.z_unit)
            display_unit = operation_unit(base_unit, unit_mode, x_unit, y_unit)
        else:
            z, _unit = apply_grid_operations(z, x_values, y_values, replace(config, operation="None", smooth=1))
            display_unit = None
        if config.ignore_x_data:
            grid = replace(grid, x_values=np.arange(len(grid.x_values), dtype=float),
                           x_name="Point number", x_unit=None)
        if state.formula_enabled and (state.x_formula or state.y_formula):
            new_x, z = apply_formulas_grid(grid.x_values, z, state.x_formula, state.y_formula)
            grid = replace(grid, x_values=new_x,
                           x_name=f"{grid.x_name} [Formula]" if state.x_formula else grid.x_name)
            if state.y_formula:
                labels.append("Formula")
                display_unit = ""
        return replace(
            grid, z_values=z, operation_label=" · ".join(labels),
            display_unit=display_unit if (labels or display_unit is not None) else None,
            fixed_dims=dict(grid.fixed_dims),
        )

    def _plot_2d_grid_before_formula(self):
        state = self._pane_states.get(self._active_pane_id)
        if state is None:
            return None
        formula_state = replace(state, formula_enabled=False)
        return self._build_2d_grid(
            self.z_combo_2d.currentText(), self.x_combo_2d.currentText(),
            self.y_combo_2d.currentText(), self.transform_combo_2d.currentData() or "raw",
            formula_state,
        )

    @staticmethod
    def _grid_value_unit(grid) -> str | None:
        if grid.display_unit is not None:
            return grid.display_unit or None
        return MainWindow._transformed_unit(grid.transform, grid.z_unit)

    def _formula_box_focused(self, editor) -> None:
        self._formula_editor = editor
        self._refresh_formula_previews()

    def _formula_box_left(self, _editor) -> None:
        self._formula_editor = None
        self.formula_popup.hide()

    def _place_formula_popup(self) -> None:
        """Show the preview of the box that has focus, just under it."""
        editor = getattr(self, "_formula_editor", None)
        if editor is None or not editor.hasFocus() or not editor.isVisible():
            self.formula_popup.hide()
            return
        self.x_formula_preview.setVisible(editor is self.x_formula_edit)
        self.y_formula_preview.setVisible(editor is self.y_formula_edit)
        self.formula_popup.setFixedWidth(max(160, editor.width()))
        self.formula_popup.adjustSize()
        self.formula_popup.move(editor.mapToGlobal(editor.rect().bottomLeft()) + QPoint(0, 2))
        self.formula_popup.show()
        self.formula_popup.raise_()

    def _on_formula_text_changed(self, *_args) -> None:
        self._formula_preview_timer.start()
        self._formula_apply_timer.start()

    def _refresh_formula_previews(self) -> None:
        for axis, editor, preview in (
            ("x", self.x_formula_edit, self.x_formula_preview),
            ("y", self.y_formula_edit, self.y_formula_preview),
        ):
            source = editor.text().strip()
            try:
                tree = parse_formula(source)
                expression = formula_to_display(tree)
                latex = _latex_bare_root(tree) if tree is not None else axis
            except FormulaError as error:
                editor.setStyleSheet("QLineEdit { border: 1px solid %s; }" % STATUS["error"])
                preview.set_formula(f"{axis} preview unavailable")
                preview.setToolTip(str(error))
                continue
            editor.setStyleSheet("")
            preview.setToolTip(source or "Identity transformation")
            # Typeset like hand-written math; the Unicode text stays as text() / fallback.
            preview.set_formula(f"{axis}′ = {expression}", rf"{axis}' = {latex}",
                                lhs=f"{axis}'", terms=formula_terms(tree))
        self.formula_status_label.setStyleSheet("")
        self.formula_status_label.setText(
            "Equations are on." if self.formula_enable_button.isChecked()
            else "Equations are off; switch Equations: Off to On to use them. Blank means identity."
        )
        self.formula_status_label.hide()             # the button already shows on / off
        self._place_formula_popup()
        self._refresh_formula_availability()

    def _refresh_formula_availability(self) -> None:
        available = self.experiment is not None and self.mode_combo.currentIndex() in (0, 1)
        self.formula_controls.setEnabled(available)
        if not available:
            self.formula_status_label.setText("Equations are available for 1D and 2D plots only.")
            self.formula_status_label.show()
        self._sync_formula_indicator()

    def _sync_formula_indicator(self) -> None:
        """v1.1.0: the switch reads On / Off (accent fill when on) and FORMULA gets a ● Enabled badge
        while equations really change this pane's plot (switch on and at least one axis typed)."""
        button = self.formula_enable_button
        on = button.isChecked()
        text = "Equations: On" if on else "Equations: Off"
        if button.text() != text:
            button.setText(text)
        if bool(button.property("primary")) != on:
            button.setProperty("primary", on)        # Solara paints it as the accent (primary) button
            button.update()
        typed = bool(self.x_formula_edit.text().strip() or self.y_formula_edit.text().strip())
        available = self.experiment is not None and self.mode_combo.currentIndex() in (0, 1)
        self.formula_on_badge.setVisible(on and typed and available)

    def _formula_probe(self):
        """Current pre-formula data used to test an equation before it is committed."""
        if self.mode_combo.currentIndex() == 1:
            grid = self._plot_2d_grid_before_formula()
            return None if grid is None else ("2d", grid)
        x_candidate, y_candidate = self.x_combo.currentData(), self.y_combo.currentData()
        if x_candidate is None or y_candidate is None:
            raise FormulaError("Choose valid X and Y axes before using equations.")
        x_values, y_values, _, _ = self._plot_arrays_for_entry(
            x_candidate, y_candidate, self.log_entries.current_row(),
            self._current_transform_spec(), apply_formula=False,
        )
        return ("1d", (x_values, y_values))

    def _apply_formula_inputs(self) -> bool:
        """Commit the typed equations if valid (invalid ones keep the previous plot) and redraw."""
        self._formula_apply_timer.stop()
        if self.experiment is None or self.mode_combo.currentIndex() not in (0, 1):
            return False
        state = self._pane_states.get(self._active_pane_id)
        if state is None:
            return False
        x_formula, y_formula = self.x_formula_edit.text().strip(), self.y_formula_edit.text().strip()
        try:
            parse_formula(x_formula)
            parse_formula(y_formula)
            if self.formula_enable_button.isChecked() and (x_formula or y_formula):
                probe = self._formula_probe()
                if probe is not None and probe[0] == "1d":
                    apply_formulas(probe[1][0], probe[1][1], x_formula, y_formula)
                elif probe is not None:
                    apply_formulas_grid(probe[1].x_values, probe[1].z_values, x_formula, y_formula)
        except (FormulaError, ValueError, TypeError, FloatingPointError) as error:
            self.formula_status_label.setText(str(error))
            self.formula_status_label.show()
            self.formula_status_label.setStyleSheet("color: %s;" % STATUS["error"])
            return False
        changed = (state.x_formula, state.y_formula) != (x_formula, y_formula)
        state.x_formula, state.y_formula = x_formula, y_formula
        enabled = self.formula_enable_button.isChecked() and bool(x_formula or y_formula)
        redraw = changed and state.formula_enabled or enabled != state.formula_enabled
        state.formula_enabled = enabled
        self.formula_status_label.setStyleSheet("color: %s;" % STATUS["ok"] if enabled else "")
        self.formula_status_label.setText(
            "Equations applied to the displayed data." if enabled else
            "Equations are off; switch Equations: Off to On to use them. Blank means identity."
        )
        self.formula_status_label.hide()             # routine: the plot and the button already show it
        self._sync_formula_indicator()
        if redraw:
            self._note_data_operation()
            self._redraw_current_plot()
            self._schedule_display_state_save()
        return True

    def _on_formula_toggled(self, _checked: bool) -> None:
        self._sync_formula_indicator()
        if self._multi_pane_loading:
            return
        self._apply_formula_inputs()

    def _reset_formula_inputs(self) -> None:
        self.formula_enable_button.blockSignals(True)
        self.formula_enable_button.setChecked(False)
        self.formula_enable_button.blockSignals(False)
        self.x_formula_edit.clear()
        self.y_formula_edit.clear()
        self._sync_formula_indicator()
        state = self._pane_states.get(self._active_pane_id)
        if state is not None:
            state.x_formula = ""
            state.y_formula = ""
            state.formula_enabled = False
        self.formula_status_label.setStyleSheet("")
        self.formula_status_label.setText("Equations cleared; both axes use identity values.")
        self.formula_status_label.show()
        if self.experiment is not None and self.mode_combo.currentIndex() in (0, 1):
            self._redraw_current_plot()
            self._schedule_display_state_save()

    @staticmethod
    def _form_row(form: QFormLayout, label: str, widget: QWidget) -> None:
        form.addRow(label, widget)

    def _build_1d_controls_panel(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for combo in (self.x_combo, self.y_combo, self.transform_combo, self.axis_preset_combo):
            combo.setMinimumWidth(145)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._form_row(form, "X Axis", self.x_combo)
        self._form_row(form, "Y Axis", self.y_combo)
        self._form_row(form, "Transform", self.transform_combo)
        self._form_row(form, "Axis Preset", self.axis_preset_combo)
        form.setRowVisible(self.axis_preset_combo, False)   # presets are entries of the Transform list
        form.addRow(self.save_transform_button)
        preset_management = QWidget()
        preset_management_layout = QHBoxLayout(preset_management)
        preset_management_layout.setContentsMargins(0, 0, 0, 0)
        preset_management_layout.setSpacing(2)
        for button in self.axis_preset_management_buttons:
            preset_management_layout.addWidget(button)
        form.addRow(preset_management)
        modifier_row = QWidget()
        modifier_layout = QHBoxLayout(modifier_row)
        modifier_layout.setContentsMargins(0, 0, 0, 0)
        modifier_layout.addWidget(self.db_checkbox)
        form.addRow(modifier_row)
        modifier_row.hide()     # dB: the box's "Plot in dB" is the same switch (kept in sync); Unwrap: in the box
        form.addRow(self.show_data_points_checkbox)
        point_size_row = QWidget()
        point_size_layout = QHBoxLayout(point_size_row)
        point_size_layout.setContentsMargins(0, 0, 0, 0)
        point_size_layout.setSpacing(0)
        point_size_layout.addWidget(self.point_size_mode_combo)
        point_size_layout.addWidget(self.manual_point_size_spin)
        form.addRow("Point Size", point_size_row)
        self.plot_config_1d = PlotConfigPanel("1d")
        self.plot_config_1d.add_row_after_db(self.unwrap_checkbox)   # with Plot in dB, in the same box
        form.addRow(self.plot_config_1d)
        self._controls_form_1d = form
        self._connect_plot_config_panel(self.plot_config_1d)
        return page

    def _build_2d_controls_panel(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(4)                        # compact: no scroll bar at 1500 x 900
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for combo in (self.z_combo_2d, self.x_combo_2d, self.y_combo_2d,
                      self.transform_combo_2d, self.colormap_combo):
            combo.setMinimumWidth(145)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.swap_axes_2d_button = QPushButton("")
        self.swap_axes_2d_button.setObjectName("swapAxes2dButton")
        self.swap_axes_2d_button.setIcon(icon("swap_axes"))
        self.swap_axes_2d_button.setToolTip("Swap X / Y: exchange the X and Y axes (transpose the 2D plot)")
        self.swap_axes_2d_button.setAccessibleName("Swap X / Y")
        self.swap_axes_2d_button.setFixedSize(24, 22)
        self.swap_axes_2d_button.clicked.connect(self._swap_2d_axes)
        y_label = QWidget()                              # "Y ⇅": the swap button sits beside the Y label
        y_label_layout = QHBoxLayout(y_label)
        y_label_layout.setContentsMargins(0, 0, 0, 0)
        y_label_layout.setSpacing(4)
        y_label_layout.addWidget(QLabel("Y"))
        y_label_layout.addWidget(self.swap_axes_2d_button)
        y_label_layout.addStretch(1)
        for label, widget in (("Z", self.z_combo_2d), ("X", self.x_combo_2d), (y_label, self.y_combo_2d),
                              ("Transform", self.transform_combo_2d)):
            form.addRow(label, widget)
        # Colormap: on the pane row in 2D, where View Preset is in the other modes
        self.colormap_bar = QWidget()
        self.colormap_bar.setObjectName("colormapBar")
        colormap_layout = QHBoxLayout(self.colormap_bar)
        colormap_layout.setContentsMargins(8, 0, 8, 0)
        colormap_layout.setSpacing(4)
        colormap_layout.addWidget(QLabel("Colormap:"))
        colormap_layout.addWidget(self.colormap_combo)
        self.colormap_bar.hide()
        self.auto_range_checkbox.hide()                  # Auto Range / Full Range / typing Min-Max set the mode
        range_values = QWidget()
        range_values_layout = QHBoxLayout(range_values)
        range_values_layout.setContentsMargins(0, 0, 0, 0)
        range_values_layout.setSpacing(4)
        for spin in (self.zmin_spin, self.zmax_spin):
            spin.setMinimumWidth(80)                      # a narrower default sidebar (v2.2: -10 %)
        range_values_layout.addWidget(self.zmin_spin, 1)
        range_values_layout.addWidget(QLabel("–"))
        range_values_layout.addWidget(self.zmax_spin, 1)
        # Auto Range / Full Range as two compact buttons at the end of the Range row (saves a row)
        for button, short, name in ((self.auto_range_button, "Auto", "Auto Range"),
                                    (self.full_range_button, "Full", "Full Range")):
            button.setText(short)
            button.setAccessibleName(name)
            button.setToolTip(f"{name}: {button.toolTip()}")
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            button.setStyleSheet("padding: 3px 5px;")    # compact: only the short word inside
            range_values_layout.addWidget(button)
        form.addRow("Range", range_values)
        self.slice_explorer_2d = SliceExplorerWidget()
        self.slice_explorer_2d.setVisible(False)
        self.slice_explorer_2d.slice_changed.connect(self._on_2d_slice_changed)
        form.addRow(self.slice_explorer_2d)
        self.plot_config_2d = PlotConfigPanel("2d")
        form.addRow(self.plot_config_2d)
        self._controls_form_2d = form
        self._connect_plot_config_panel(self.plot_config_2d)
        self.plot_config_2d.third_channel_selected.connect(self._on_third_channel_selected)
        return page

    def _build_nd_controls_panel(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._three_d_control_rows = {}

        def add_control_row(form, key: str, title: str, widget: QWidget) -> None:
            label = QLabel(title)
            form.addRow(label, widget)
            self._three_d_control_rows[key] = (label, widget)

        # v1.0.11: seven groups in G3 group boxes — Data, Processing, Appearance, Color, Reference & Marks,
        # View Angle, Advanced (each control in the group it belongs to; nothing added or removed)
        def group(title: str) -> tuple[QGroupBox, QVBoxLayout]:
            box = QGroupBox(title)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(6, 4, 6, 6)
            box_layout.setSpacing(4)
            return box, box_layout

        def form() -> QFormLayout:
            created = QFormLayout()
            created.setContentsMargins(0, 0, 0, 0)
            return created

        data_box, data_layout = group("Data Mapping")
        data_form = form()
        add_control_row(data_form, "geometry", "Geometry Type", self.geometry_combo)
        add_control_row(data_form, "x_axis", self.localizer.text("viewer.axis_x"), self.x_combo_nd)
        add_control_row(data_form, "y_axis", self.localizer.text("viewer.axis_y"), self.y_combo_nd)
        add_control_row(data_form, "height_axis", self.localizer.text("viewer.height_z"), self.z_combo_nd)
        add_control_row(data_form, "height_transform", self.localizer.text("viewer.transform"), self.transform_combo_nd)
        add_control_row(data_form, "unwrap_axis", "Unwrap Along", self.phase_unwrap_axis_combo)
        self.surface_log_z_check = QCheckBox("Logarithmic Z")
        self.surface_log_z_check.setToolTip("log₁₀ of the height (positive values: Magnitude, Power)")
        add_control_row(data_form, "log_z", "", self.surface_log_z_check)
        add_control_row(data_form, "point_x", "Point X", self.point_x_mapping_combo)
        add_control_row(data_form, "point_y", "Point Y", self.point_y_mapping_combo)
        add_control_row(data_form, "point_z", "Point Z", self.point_z_mapping_combo)
        add_control_row(data_form, "point_color", "Point Color", self.point_color_mapping_combo)
        add_control_row(data_form, "point_size", "Point Size", self.point_size_spin)
        data_layout.addLayout(data_form)

        processing_box, processing_layout = group("Processing")
        processing_layout.addLayout(self._build_nd_processing_form())

        look_box, look_layout = group("Appearance")
        look = form()
        look.addRow(self.localizer.text("viewer.rendering"), self.surface_rendering_combo)
        opacity_row = QWidget()
        opacity_layout = QHBoxLayout(opacity_row)
        opacity_layout.setContentsMargins(0, 0, 0, 0)
        opacity_layout.addWidget(self.surface_opacity_slider, 1)
        opacity_layout.addWidget(self.surface_opacity_label)
        add_control_row(look, "opacity", "Opacity", opacity_row)
        dual_opacity_row = QWidget()
        dual_opacity_layout = QHBoxLayout(dual_opacity_row)
        dual_opacity_layout.setContentsMargins(0, 0, 0, 0)
        dual_opacity_layout.addWidget(self.surface_b_opacity_slider, 1)
        dual_opacity_layout.addWidget(self.surface_b_opacity_label)
        add_control_row(look, "surface_b", "Surface B Mapping", self.surface_b_transform_combo)
        add_control_row(look, "opacity_b", "Surface B Opacity", dual_opacity_row)
        z_scale_row = QWidget()
        z_scale_layout = QHBoxLayout(z_scale_row)
        z_scale_layout.setContentsMargins(0, 0, 0, 0)
        z_scale_layout.addWidget(self.surface_z_scale_slider, 1)
        z_scale_layout.addWidget(self.surface_z_scale_label)
        z_scale_layout.addWidget(self.surface_z_auto_checkbox)
        look.addRow(self.localizer.text("viewer.z_scale"), z_scale_row)
        look.addRow(self.surface_z_reset_button)
        look_layout.addLayout(look)

        color_box, color_layout = group(self.localizer.text("viewer.color"))
        color = form()
        self._surface_color_source_label = QLabel(self.localizer.text("viewer.color_source"))
        self._surface_color_transform_label = QLabel(self.localizer.text("viewer.transform"))
        color.addRow(self._surface_color_source_label, self.surface_color_source_combo)
        color.addRow(self._surface_color_transform_label, self.surface_color_transform_combo)
        color.addRow(self.localizer.text("viewer.colormap"), self.colormap_combo_nd)
        color.addRow(self.auto_range_checkbox_nd)
        color.addRow(self.localizer.text("viewer.minimum"), self.zmin_spin_nd)
        color.addRow(self.localizer.text("viewer.maximum"), self.zmax_spin_nd)
        color.addRow(self.auto_range_button_nd)
        self.surface_log_color_check = QCheckBox("Logarithmic colour")
        self.surface_log_color_check.setToolTip("log₁₀ of the colour values (positive values: Magnitude, Power)")
        add_control_row(color, "log_color", "", self.surface_log_color_check)
        add_control_row(color, "top_colorbar", "", self.surface_top_colorbar_checkbox)
        color_layout.addLayout(color)

        marks_box, marks_layout = group("Reference and Marks")
        marks = form()
        add_control_row(marks, "reference", "Reference Plane", self.surface_reference_combo)
        add_control_row(marks, "reference_value", "Plane Value", self.surface_reference_value)
        self.surface_contour_spin = QSpinBox()
        self.surface_contour_spin.setRange(0, 50)
        self.surface_contour_spin.setSpecialValueText("Off")
        self.surface_contour_spin.setToolTip("Contour lines on the surface and the bottom projection (number of levels)")
        add_control_row(marks, "contours", "Contours", self.surface_contour_spin)
        add_control_row(marks, "projection", "", self.surface_projection_checkbox)
        self.nd_cut_controls = {}
        for axis in ("x", "y"):
            check = QCheckBox()
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 0)
            slider.setEnabled(False)
            value = QLabel("—")
            value.setMinimumWidth(64)
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(4)
            line.addWidget(check)
            line.addWidget(slider, 1)
            line.addWidget(value)
            self.nd_cut_controls[axis] = (check, slider, value)
            add_control_row(marks, f"cut_{axis}", "X cut" if axis == "x" else "Y cut", holder)
            check.toggled.connect(slider.setEnabled)
            check.toggled.connect(self._push_nd_overlays)
            slider.valueChanged.connect(self._push_nd_overlays)
        self.nd_ridge_combo = QComboBox()
        for label, mode in (("Off", "off"), ("Dip (minimum)", "min"), ("Peak (maximum)", "max")):
            self.nd_ridge_combo.addItem(label, userData=mode)
        self.nd_ridge_combo.setToolTip("Trace each trace's dip or peak along X on the surface")
        add_control_row(marks, "ridge", "Follow", self.nd_ridge_combo)
        self.nd_ridge_combo.currentIndexChanged.connect(self._push_nd_overlays)
        marks_layout.addLayout(marks)
        self.surface_contour_spin.valueChanged.connect(self._push_nd_overlays)
        self.surface_log_z_check.toggled.connect(self._rebuild_nd_plot)
        self.surface_log_color_check.toggled.connect(self._rebuild_nd_plot)

        view_box, view_layout = group("View Angle")
        # v1.0.11: a view cube instead of the Top / Front / Side / Isometric buttons (26 views, drag to orbit)
        from app.visualization3d.view_cube import ViewCube

        camera_row = QHBoxLayout()
        camera_row.setContentsMargins(0, 0, 0, 0)
        self.surface_view_cube = ViewCube()
        self.surface_view_cube.setToolTip("Click a face, edge or corner to look from there; drag to turn the view; "
                                          "drag the ring to turn around the vertical only.")
        self.surface_view_cube.apply_angles = self._apply_view_cube_angles
        self.surface_view_cube.view_requested.connect(self.surface_view_cube.animate_to)
        self.surface_view_cube.orbit.connect(self._orbit_from_view_cube)
        camera_row.addWidget(self.surface_view_cube)
        camera_row.addSpacing(6)
        camera_actions = QVBoxLayout()
        self.surface_reset_view_button = QPushButton(self.localizer.text("viewer.reset_view"))
        self.surface_view_all_button = QPushButton(self.localizer.text("viewer.view_all"))
        self.surface_reset_view_button.clicked.connect(self._reset_surface_view)
        self.surface_view_all_button.clicked.connect(self._view_all_surface)
        self.surface_turntable_button = QPushButton("Turntable")
        self.surface_turntable_button.setCheckable(True)
        self.surface_turntable_button.setToolTip("Rotate the camera around the scene continuously (20°/s)")
        self.surface_turntable_button.toggled.connect(self._toggle_turntable)
        camera_actions.addStretch(1)
        for button in (self.surface_reset_view_button, self.surface_view_all_button, self.surface_turntable_button):
            camera_actions.addWidget(button)
        camera_actions.addStretch(1)
        camera_row.addLayout(camera_actions, 1)
        view_layout.addLayout(camera_row)
        projection_form = form()
        projection_form.addRow(self.localizer.text("viewer.projection"), self.surface_projection_combo)
        view_layout.addLayout(projection_form)
        self._view_cube_timer = QTimer(self)
        self._view_cube_timer.setInterval(80)                 # the cube follows the camera
        self._view_cube_timer.timeout.connect(self._sync_view_cube)
        self._view_cube_timer.start()

        advanced_box, advanced_box_layout = group("")          # the toggle below is its title
        self.surface_advanced_button = QToolButton()
        self.surface_advanced_button.setText(self.localizer.text("viewer.advanced"))
        self.surface_advanced_button.setCheckable(True)
        self.surface_advanced_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.surface_advanced_button.setArrowType(Qt.ArrowType.RightArrow)
        self.surface_advanced_content = QWidget()
        advanced_layout = QVBoxLayout(self.surface_advanced_content)
        advanced_layout.setContentsMargins(4, 2, 2, 2)
        self.surface_performance_label = QLabel()
        self.surface_performance_label.setWordWrap(True)
        advanced_layout.addWidget(self.surface_performance_label)
        self.surface_slice_label = QLabel(self.localizer.text("viewer.slice_dimensions"))
        advanced_layout.addWidget(self.surface_slice_label)
        advanced_layout.addWidget(self.slice_explorer)
        self.surface_advanced_content.hide()
        self.surface_advanced_button.toggled.connect(self._toggle_surface_advanced)
        advanced_box_layout.addWidget(self.surface_advanced_button)
        advanced_box_layout.addWidget(self.surface_advanced_content)

        self._nd_groups = {"data": data_box, "processing": processing_box, "look": look_box, "color": color_box,
                           "marks": marks_box, "view": view_box, "advanced": advanced_box}
        for box in self._nd_groups.values():
            layout.addWidget(box)
        layout.addStretch(1)
        self._nd_controls_layout = layout
        self._nd_controls_page_widget = page
        self._update_geometry_controls()
        self._align_nd_form_labels()
        self.localizer.language_changed.connect(lambda *_a: QTimer.singleShot(0, self._align_nd_form_labels))
        return page

    def _align_nd_form_labels(self) -> None:
        """All 3D settings fields start at the same x (v1.0.11): every form's label column gets the width of
        the widest label in any group, so the boxes line up from Data down to View Angle."""
        page = getattr(self, "_nd_controls_page_widget", None)
        if page is None:
            return
        labels = []
        for form in page.findChildren(QFormLayout):
            # macOS centres forms and right-aligns their labels; here every form starts at the left edge
            form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    labels.append(widget)
        if not labels:
            return
        for label in labels:
            label.setMinimumWidth(0)
        width = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setMinimumWidth(width)

    ND_PORTRAIT_COLUMNS = (("data", "processing", "marks", "advanced"), ("look", "color", "view"))

    def set_nd_controls_portrait(self, portrait: bool) -> None:
        """Portrait: the seven groups in two columns under the surface — left: Data, Processing, Reference &
        Marks, Advanced; right: Appearance, Color, View Angle. Landscape: one column in their usual order."""
        layout = getattr(self, "_nd_controls_layout", None)
        groups = getattr(self, "_nd_groups", None)
        if layout is None or not groups:
            return
        if getattr(self, "_nd_columns", None) is None:
            self._nd_columns = []
            for _names in self.ND_PORTRAIT_COLUMNS:
                column = QWidget()
                column_layout = QVBoxLayout(column)
                column_layout.setContentsMargins(0, 0, 0, 0)
                column_layout.setSpacing(8)
                column.hide()
                self._nd_columns.append(column)
        for box in groups.values():
            layout.removeWidget(box)
        for column in self._nd_columns:
            layout.removeWidget(column)
            while column.layout().count():
                column.layout().takeAt(0)
        if portrait:
            for column, names in zip(self._nd_columns, self.ND_PORTRAIT_COLUMNS):
                for name in names:
                    column.layout().addWidget(groups[name])
                column.layout().addStretch(1)
            for index, column in enumerate(self._nd_columns):
                layout.insertWidget(index, column, 1)
                layout.setAlignment(column, Qt.AlignmentFlag.AlignTop)
                column.show()
        else:
            for column in self._nd_columns:
                column.hide()
            for index, box in enumerate(groups.values()):
                layout.insertWidget(index, box, 0)
        for box in groups.values():
            box.show()
        layout.setDirection(QBoxLayout.Direction.LeftToRight if portrait else QBoxLayout.Direction.TopToBottom)
        layout.setSpacing(12 if portrait else 4)
        layout.setStretch(layout.count() - 1, 0 if portrait else 1)   # the trailing spacer: below / none

    def _build_nd_processing_form(self) -> QFormLayout:
        """v1.0.11: the 2D sidebar's phase and Operation tools for 3D, plus a reference trace."""
        self._nd_processing = getattr(self, "_nd_processing", None) or ThreeDProcessing()
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(4)

        def spin(low, high, decimals, suffix=""):
            box = QDoubleSpinBox()
            box.setRange(low, high)
            box.setDecimals(decimals)
            box.setSuffix(suffix)
            box.setKeyboardTracking(False)
            box.setMinimumWidth(70)
            return box

        def row(*widgets, stretch_first=True):
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(4)
            for index, widget in enumerate(widgets):
                line.addWidget(widget, 1 if (stretch_first and index == 0) else 0)
            return holder

        self.nd_delay_spin = spin(-1e6, 1e6, 4, " ns")
        self.nd_from_2d_button = QPushButton("From 2D")
        self.nd_from_2d_button.setToolTip("Copy the phase delay and rotation of the 2D map on screen.")
        self.nd_from_2d_button.clicked.connect(self._nd_processing_from_2d)
        form.addRow(QLabel("Phase delay"), row(self.nd_delay_spin, self.nd_from_2d_button))
        self.nd_rotation_x_spin = spin(-1e9, 1e9, 6, " °")
        form.addRow(QLabel("Rotation/x"), self.nd_rotation_x_spin)
        self.nd_fixed_rotation_spin = spin(-360.0, 360.0, 4, " °")
        self.nd_auto_rotate_check = QCheckBox("Auto")
        form.addRow(QLabel("Fixed Rotation"), row(self.nd_fixed_rotation_spin, self.nd_auto_rotate_check))
        self.nd_x_operation_combo = QComboBox()
        self.nd_x_operation_combo.addItems(X_OPERATIONS)
        self.nd_x_smooth_spin = QSpinBox()
        self.nd_x_smooth_spin.setRange(1, 10001)
        self.nd_x_smooth_spin.setPrefix("× ")
        self.nd_x_smooth_spin.setToolTip("Smooth: running average over this many points along X")
        form.addRow(QLabel("Along X"), row(self.nd_x_operation_combo, self.nd_x_smooth_spin))
        self.nd_y_operation_combo = QComboBox()
        self.nd_y_operation_combo.addItems(Y_OPERATIONS)
        self.nd_y_smooth_spin = QSpinBox()
        self.nd_y_smooth_spin.setRange(1, 10001)
        self.nd_y_smooth_spin.setPrefix("× ")
        self.nd_y_smooth_spin.setToolTip("Smooth: running average over this many points along Y")
        form.addRow(QLabel("Along Y"), row(self.nd_y_operation_combo, self.nd_y_smooth_spin))
        self.nd_reference_check = QCheckBox("Reference trace")
        self.nd_reference_check.setToolTip(
            "Divide by (Magnitude, Power) or subtract (dB, phase, ...) one trace, e.g. one far from resonance.")
        self.nd_reference_spin = QSpinBox()
        self.nd_reference_spin.setRange(0, 1_000_000)
        self.nd_reference_spin.setPrefix("# ")
        form.addRow(row(self.nd_reference_check, self.nd_reference_spin))
        self._nd_processing_timer = QTimer(self)
        self._nd_processing_timer.setSingleShot(True)
        self._nd_processing_timer.setInterval(150)
        self._nd_processing_timer.timeout.connect(self._rebuild_nd_plot)
        self._set_nd_processing_widgets(self._nd_processing)
        for widget in (self.nd_delay_spin, self.nd_rotation_x_spin, self.nd_fixed_rotation_spin,
                       self.nd_x_smooth_spin, self.nd_y_smooth_spin, self.nd_reference_spin):
            widget.valueChanged.connect(self._on_nd_processing_changed)
        for widget in (self.nd_auto_rotate_check, self.nd_reference_check):
            widget.toggled.connect(self._on_nd_processing_changed)
        for widget in (self.nd_x_operation_combo, self.nd_y_operation_combo):
            widget.currentIndexChanged.connect(self._on_nd_processing_changed)
        return form

    def _sync_nd_cut_sliders(self, grid) -> None:
        """Cut sliders run over the X / Y samples of the current height grid (keeping their relative place)."""
        for axis, values in (("x", grid.x_values), ("y", grid.y_values)):
            check, slider, _label = self.nd_cut_controls[axis]
            count = int(np.size(values))
            old_max = max(1, slider.maximum())
            fraction = slider.value() / old_max if slider.maximum() > 0 else 0.5
            with QSignalBlocker(slider):
                slider.setRange(0, max(0, count - 1))
                slider.setValue(int(round(fraction * max(0, count - 1))))
        self._push_nd_overlays()

    def _push_nd_overlays(self, *_args) -> None:
        """Contours, X / Y cuts and the traced dip / peak go to the Qt Graphs renderer."""
        grid = getattr(self, "_nd_height_grid", None)
        cuts = {}
        for axis in ("x", "y"):
            check, slider, label = self.nd_cut_controls[axis]
            values = None if grid is None else np.asarray(grid.x_values if axis == "x" else grid.y_values)
            if values is None or values.size == 0:
                label.setText("—")
                cuts[axis] = None
                continue
            value = float(values[min(slider.value(), values.size - 1)])
            label.setText(f"{value:.6g}")
            cuts[axis] = value if check.isChecked() else None
        renderer = self.nd_surface_renderer
        if renderer is None or not hasattr(renderer, "set_cuts"):
            return
        renderer.set_contours(self.surface_contour_spin.value())
        renderer.set_cuts(cuts["x"], cuts["y"])
        renderer.set_ridge(self.nd_ridge_combo.currentData() or "off")

    def _toggle_turntable(self, enabled: bool) -> None:
        renderer = self.nd_surface_renderer
        if renderer is not None and hasattr(renderer, "set_turntable"):
            renderer.set_turntable(enabled)
            return
        timer = getattr(self, "_turntable_timer", None)
        if timer is None:
            timer = self._turntable_timer = QTimer(self)
            timer.setInterval(33)
            timer.timeout.connect(self._turntable_step)
        timer.start() if enabled else timer.stop()

    def _turntable_step(self) -> None:
        renderer = self.nd_surface_renderer
        if renderer is None or not hasattr(renderer, "camera_state"):
            return
        state = renderer.camera_state()
        renderer.apply_camera_state(replace(state, x_rotation=(state.x_rotation + 0.66) % 360.0))

    def _nd_processing_widgets(self) -> tuple:
        return (self.nd_delay_spin, self.nd_rotation_x_spin, self.nd_fixed_rotation_spin, self.nd_auto_rotate_check,
                self.nd_x_operation_combo, self.nd_x_smooth_spin, self.nd_y_operation_combo, self.nd_y_smooth_spin,
                self.nd_reference_check, self.nd_reference_spin)

    def _set_nd_processing_widgets(self, config: ThreeDProcessing) -> None:
        blocked = [(widget, widget.blockSignals(True)) for widget in self._nd_processing_widgets()]
        try:
            self.nd_delay_spin.setValue(config.phase_delay_ns)
            self.nd_rotation_x_spin.setValue(config.rotation_per_x)
            self.nd_fixed_rotation_spin.setValue(config.fixed_rotation)
            self.nd_auto_rotate_check.setChecked(config.auto_rotate)
            self.nd_x_operation_combo.setCurrentText(config.x_operation)
            self.nd_x_smooth_spin.setValue(config.x_smooth)
            self.nd_y_operation_combo.setCurrentText(config.y_operation)
            self.nd_y_smooth_spin.setValue(config.y_smooth)
            self.nd_reference_check.setChecked(config.reference)
            self.nd_reference_spin.setValue(config.reference_index)
            self.nd_reference_spin.setEnabled(config.reference)
        finally:
            for widget, was in blocked:
                widget.blockSignals(was)

    def _on_nd_processing_changed(self, *_args) -> None:
        self._nd_processing = ThreeDProcessing(
            phase_delay_ns=self.nd_delay_spin.value(), rotation_per_x=self.nd_rotation_x_spin.value(),
            fixed_rotation=self.nd_fixed_rotation_spin.value(), auto_rotate=self.nd_auto_rotate_check.isChecked(),
            x_operation=self.nd_x_operation_combo.currentText(), x_smooth=self.nd_x_smooth_spin.value(),
            y_operation=self.nd_y_operation_combo.currentText(), y_smooth=self.nd_y_smooth_spin.value(),
            reference=self.nd_reference_check.isChecked(), reference_index=self.nd_reference_spin.value(),
        )
        self.nd_reference_spin.setEnabled(self._nd_processing.reference)
        self._nd_processing_timer.start()

    def _nd_processing_from_2d(self) -> None:
        config = self._active_config()
        self.nd_delay_spin.blockSignals(True)
        self.nd_delay_spin.setValue(float(config.delay_for(self.z_combo_nd.currentText())))
        self.nd_delay_spin.blockSignals(False)
        self.nd_rotation_x_spin.blockSignals(True)
        self.nd_rotation_x_spin.setValue(float(config.rotation_per_x))
        self.nd_rotation_x_spin.blockSignals(False)
        self.nd_fixed_rotation_spin.blockSignals(True)
        self.nd_fixed_rotation_spin.setValue(float(config.fixed_rotation))
        self.nd_fixed_rotation_spin.blockSignals(False)
        self.nd_auto_rotate_check.setChecked(bool(config.auto_rotate))
        self._on_nd_processing_changed()

    def _build_1d_page(self) -> QWidget:
        """v0.9B: X Axis and Y Axis are now both freely, independently
        selectable from the CURRENT file's dynamically-discovered
        AxisCandidate list (spec §4) — no more fixed
        Frequency/Point + channel-name split from v0.9A. Transform
        stays a genuinely separate system (spec §5): it only matters
        when the selected Y is a complex/vector channel, and is driven
        by TransformStore (defaults + user-saved custom transforms).
        Trace selection is now primarily the Log Entries table below
        the plot, with the Sweep spinbox kept as a secondary quick-jump
        (spec §9/§10) — both, plus keyboard Up/Down, funnel through
        LogEntriesWidget.select_row(), the single source of truth."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("X Axis:"))
        self.x_combo = QComboBox()
        self.x_combo.setMinimumWidth(0)
        self.x_combo.setMinimumContentsLength(9)
        self.x_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        controls.addWidget(self.x_combo)

        controls.addWidget(QLabel("Y Axis:"))
        self.y_combo = QComboBox()
        self.y_combo.setMinimumWidth(0)
        self.y_combo.setMinimumContentsLength(9)
        self.y_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        controls.addWidget(self.y_combo)

        controls.addWidget(QLabel("Transform:"))
        self.transform_combo = QComboBox()
        controls.addWidget(self.transform_combo)

        self.db_checkbox = QCheckBox("dB")
        self.db_checkbox.setEnabled(False)
        controls.addWidget(self.db_checkbox)

        self.unwrap_checkbox = QCheckBox("Unwrap Phase")
        self.unwrap_checkbox.setEnabled(False)
        controls.addWidget(self.unwrap_checkbox)

        self.show_data_points_checkbox = QCheckBox("Show Data Points")
        self.point_size_mode_combo = QComboBox()
        self.point_size_mode_combo.addItems(["Auto", "Manual"])
        self.point_size_mode_combo.setMinimumWidth(0)
        self.point_size_mode_combo.setMaximumWidth(65)
        self.manual_point_size_spin = QDoubleSpinBox()
        self.manual_point_size_spin.setMinimumWidth(0)
        self.manual_point_size_spin.setMaximumWidth(62)
        self.manual_point_size_spin.setToolTip("Manual marker diameter in pixels")
        self.manual_point_size_spin.setRange(1.0, 12.0)
        self.manual_point_size_spin.setSingleStep(0.5)
        self.manual_point_size_spin.setValue(4.0)
        self.manual_point_size_spin.setSuffix("")
        self.manual_point_size_spin.setEnabled(False)

        self.axis_preset_combo = QComboBox()
        self.axis_preset_combo.setMinimumWidth(0)

        self.save_transform_button = QPushButton("Save as Transform...")
        self.save_transform_button.setObjectName("saveAxisPresetButton")
        self.save_transform_button.setEnabled(False)
        self.update_axis_preset_button = QToolButton()
        self.update_axis_preset_button.setObjectName("updateAxisPresetButton")
        self.update_axis_preset_button.setText("Update")
        self.update_axis_preset_button.setToolTip("Overwrite the selected saved transform with the current X / Y / transform (built-in ones cannot be changed)")
        self.rename_axis_preset_button = QToolButton()
        self.rename_axis_preset_button.setObjectName("renameAxisPresetButton")
        self.rename_axis_preset_button.setText("Rename")
        self.rename_axis_preset_button.setToolTip("Rename the selected saved transform (built-in ones cannot be changed)")
        self.delete_axis_preset_button = QToolButton()
        self.delete_axis_preset_button.setObjectName("deleteAxisPresetButton")
        self.delete_axis_preset_button.setText("Delete")
        self.delete_axis_preset_button.setToolTip("Delete the selected saved transform (built-in ones cannot be deleted)")
        self.axis_preset_management_buttons = (
            self.update_axis_preset_button,
            self.rename_axis_preset_button,
            self.delete_axis_preset_button,
        )
        for button in self.axis_preset_management_buttons:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setMinimumWidth(0)
            button.setEnabled(False)

        controls.addStretch(1)
        # Controls are placed in the shared left settings column.

        self.trace_row_widget = QWidget()             # 2026-12-05: moved above the panes in multi-pane layouts
        self.trace_row_widget.setObjectName("traceRow")
        trace_row = QHBoxLayout(self.trace_row_widget)
        trace_row.setContentsMargins(0, 0, 0, 0)
        self.trace_display_label = QLabel("Trace \u2014")
        trace_font = self.trace_display_label.font()
        trace_font.setPointSize(trace_font.pointSize() + 3)
        trace_font.setBold(True)
        self.trace_display_label.setFont(trace_font)
        trace_row.addWidget(self.trace_display_label)

        trace_row.addWidget(QLabel("  (click a Log Entry, \u2191/\u2193, or Sweep \u2192)"))
        trace_row.addSpacing(16)

        trace_row.addWidget(QLabel("Sweep (jump to entry):"))
        self.entry_spin = QSpinBox()                      # 2026-12-05: numbered from 1, like "Trace n / N" and "#"
        self.entry_spin.setMinimum(1)
        self.entry_spin.setMaximum(1)
        trace_row.addWidget(self.entry_spin)
        self.entry_label = QLabel("")
        trace_row.addWidget(self.entry_label)
        trace_row.addStretch(1)
        layout.addWidget(self.trace_row_widget)
        self._trace_row_home = (layout, layout.indexOf(self.trace_row_widget))

        # Plot stays the dominant element (v0.8's layout-priority rule);
        # Log Entries is a resizable, modest-by-default panel below it,
        # not competing for the majority of screen space.
        self.plot_widget = Plot1DWidget(auto_fit_traces=True)
        self.log_entries = LogEntriesWidget()
        self.trace_selection = self.log_entries.selection_state
        self.trace_color_combo = QComboBox()
        self.trace_color_combo.addItems(COLOR_MODES)
        self.trace_color_combo.setCurrentText(SEQUENTIAL)
        self.trace_color_combo.setToolTip("Color mapping for selected 1D traces")
        self.overlay_status_label = QLabel("Single Trace")
        self.overlay_status_label.setStyleSheet("color: %s;" % STATUS["muted"])
        self.overlay_status_label.setMinimumWidth(180)

        self.trace_management_splitter = QSplitter(Qt.Horizontal)
        self.trace_management_splitter.setChildrenCollapsible(True)
        self.trace_management_splitter.addWidget(self.log_entries)
        self.multi_trace_panel = self._build_multi_trace_panel()
        self.trace_management_splitter.addWidget(self.multi_trace_panel)
        self.trace_management_splitter.setSizes([700, 300])
        self.trace_management_splitter.setStretchFactor(0, 3)
        self.trace_management_splitter.setStretchFactor(1, 1)
        self.multi_trace_panel.hide()

        self.plot_1d_splitter = QSplitter(Qt.Vertical)
        plot_splitter = self.plot_1d_splitter
        plot_splitter.setChildrenCollapsible(True)
        plot_splitter.setHandleWidth(5)
        plot_splitter.addWidget(self.plot_widget)
        plot_splitter.addWidget(self.trace_management_splitter)
        self.plot_widget.setMinimumHeight(1)
        self.trace_management_splitter.setMinimumHeight(1)
        plot_splitter.setSizes([780, 220])
        plot_splitter.setStretchFactor(0, 1)
        plot_splitter.setStretchFactor(1, 0)
        layout.addWidget(plot_splitter)

        # signal wiring
        self.x_combo.currentIndexChanged.connect(self._on_axis_changed)
        self.y_combo.currentIndexChanged.connect(self._on_axis_changed)
        self.transform_combo.currentIndexChanged.connect(self._on_transform_changed)
        self.transform_combo.activated.connect(self._note_data_operation)   # user choice only
        self.db_checkbox.toggled.connect(self.update_plot)
        self.db_checkbox.toggled.connect(self._sync_db_panels)
        self.unwrap_checkbox.toggled.connect(self.update_plot)
        self.show_data_points_checkbox.toggled.connect(self._on_data_point_settings_changed)
        self.point_size_mode_combo.currentTextChanged.connect(self._on_data_point_settings_changed)
        self.manual_point_size_spin.valueChanged.connect(self._on_data_point_settings_changed)
        self.axis_preset_combo.currentIndexChanged.connect(self._on_axis_preset_changed)
        self.axis_preset_combo.currentIndexChanged.connect(self._update_axis_preset_controls)
        self.save_transform_button.clicked.connect(self._on_save_transform_clicked)
        self.update_axis_preset_button.clicked.connect(self._update_axis_preset)
        self.rename_axis_preset_button.clicked.connect(self._rename_axis_preset)
        self.delete_axis_preset_button.clicked.connect(self._delete_axis_preset)
        self.trace_color_combo.currentTextChanged.connect(self._on_trace_color_changed)
        self.entry_spin.valueChanged.connect(self._on_sweep_spin_changed)
        self.log_entries.entry_selected.connect(self._on_log_entry_selected)
        self.log_entries.selection_changed.connect(self._on_trace_selection_changed)

        return page

    def _build_multi_trace_panel(self) -> QWidget:
        # The outer scroll area is intentionally the splitter child.  The
        # trace workspace may become arbitrarily short, while its controls
        # remain laid out in a scrollable viewport instead of painting over
        # one another or forcing the splitter back to a preset height.
        scroll = QScrollArea()
        scroll.setObjectName("multiTraceScrollArea")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(1)
        panel = QWidget()
        panel.setObjectName("multiTraceContent")
        panel.setMinimumWidth(270)
        panel.setMinimumHeight(180)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._section_label("TRACES"))
        layout.addWidget(self.overlay_status_label)

        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("Trace Colors"))
        color_row.addWidget(self.trace_color_combo, 1)
        layout.addLayout(color_row)

        # Icon-only buttons (the text is the tooltip) sit directly under the header, so they stay
        # visible and uncut however short the Traces area is made.
        self.clear_reference_button = QToolButton()
        self.remove_trace_button = QToolButton()
        self.save_overlay_button = QToolButton()
        self.rename_overlay_button = QToolButton()
        self.delete_overlay_button = QToolButton()
        self.load_overlay_button = QToolButton()
        self.clear_reference_button.clicked.connect(self._clear_reference_trace)
        self.remove_trace_button.clicked.connect(self._remove_trace_from_manager)
        self.save_overlay_button.clicked.connect(self._save_overlay_dialog)
        self.rename_overlay_button.clicked.connect(self._rename_overlay_dialog)
        self.delete_overlay_button.clicked.connect(self._delete_selected_overlay)
        self.load_overlay_button.clicked.connect(self._load_selected_overlay)
        self.saved_overlay_combo = QComboBox()
        self.saved_overlay_combo.setMinimumWidth(80)
        actions = QHBoxLayout()
        actions.setSpacing(3)
        for button, icon_name, text in (
            (self.clear_reference_button, "clear_reference", "Clear Ref"),
            (self.remove_trace_button, "remove", "Remove"),
            (self.save_overlay_button, "save", "Save..."),
            (self.rename_overlay_button, "rename", "Rename..."),
            (self.delete_overlay_button, "delete", "Delete"),
        ):
            make_icon_only(button, icon_name, text, 18)
            button.setFixedSize(30, 28)
            actions.addWidget(button)
        actions.addStretch(1)
        layout.addLayout(actions)
        saved_row = QHBoxLayout()
        saved_row.setSpacing(3)
        saved_row.addWidget(self.saved_overlay_combo, 1)
        make_icon_only(self.load_overlay_button, "load", "Load", 18)
        self.load_overlay_button.setFixedSize(30, 28)
        saved_row.addWidget(self.load_overlay_button)
        layout.addLayout(saved_row)

        self.multi_trace_tree = QTreeWidget()
        self.multi_trace_tree.setColumnCount(4)
        self.multi_trace_tree.setHeaderLabels(["Show", "Active", "Ref", "Trace"])
        self.multi_trace_tree.setRootIsDecorated(False)
        self.multi_trace_tree.setAlternatingRowColors(True)
        self.multi_trace_tree.setMinimumHeight(96)
        self.multi_trace_tree.itemClicked.connect(self._on_multi_trace_item_clicked)
        layout.addWidget(self.multi_trace_tree, 1)
        self.multi_trace_content = panel
        scroll.setWidget(panel)
        return scroll

    def _build_2d_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Z:"))
        self.z_combo_2d = QComboBox()
        self.z_combo_2d.setMinimumWidth(140)
        row1.addWidget(self.z_combo_2d)

        row1.addWidget(QLabel("X:"))
        self.x_combo_2d = QComboBox()
        self.x_combo_2d.setMinimumWidth(140)
        row1.addWidget(self.x_combo_2d)

        row1.addWidget(QLabel("Y:"))
        self.y_combo_2d = QComboBox()
        self.y_combo_2d.setMinimumWidth(140)
        row1.addWidget(self.y_combo_2d)

        row1.addWidget(QLabel("Transform:"))
        self.transform_combo_2d = QComboBox()
        for key in VALID_TRANSFORMS:
            self.transform_combo_2d.addItem(TRANSFORM_LABELS.get(key, key), userData=key)
        self.transform_combo_2d.setCurrentIndex(list(VALID_TRANSFORMS).index("magnitude_db"))
        row1.addWidget(self.transform_combo_2d)
        row1.addStretch(1)
        # Controls are placed in the shared left settings column.

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Colormap:"))
        self.colormap_combo = ColormapCombo()            # v1.0.5: ramps, Reverse, Custom Colors...
        row2.addWidget(self.colormap_combo)

        row2.addWidget(QLabel("Color range:"))
        self.auto_range_checkbox = QCheckBox("Auto")
        self.auto_range_checkbox.setChecked(True)
        row2.addWidget(self.auto_range_checkbox)

        row2.addWidget(QLabel("Min:"))
        self.zmin_spin = RangeSpinBox()
        row2.addWidget(self.zmin_spin)

        row2.addWidget(QLabel("Max:"))
        self.zmax_spin = RangeSpinBox()
        row2.addWidget(self.zmax_spin)

        self.auto_range_button = QPushButton("Auto Range")
        self.auto_range_button.setToolTip("Color range from the data, ignoring the few most extreme pixels")
        row2.addWidget(self.auto_range_button)
        self.full_range_button = QPushButton("Full Range")          # v1.0.5
        self.full_range_button.setObjectName("fullRangeButton")
        self.full_range_button.setToolTip("Color range = the data's full minimum to maximum")
        row2.addWidget(self.full_range_button)
        row2.addStretch(1)
        # Color controls are placed in the shared left settings column.

        self.plot_2d_widget = Plot2DWidget()
        self.plot_2d_splitter = QSplitter(Qt.Vertical)
        self.plot_2d_splitter.addWidget(self.plot_2d_widget)
        self.plot_2d_splitter.setSizes([740])
        self.plot_2d_splitter.setStretchFactor(0, 1)
        layout.addWidget(self.plot_2d_splitter)

        # signal wiring
        self.z_combo_2d.currentIndexChanged.connect(self._on_z_2d_changed)
        self.x_combo_2d.currentIndexChanged.connect(self._on_x_2d_changed)
        self.y_combo_2d.currentIndexChanged.connect(self._on_y_2d_changed)
        self.transform_combo_2d.currentIndexChanged.connect(self._rebuild_2d_plot)
        self.transform_combo_2d.currentIndexChanged.connect(self._sync_db_panels)
        self.transform_combo_2d.activated.connect(self._note_data_operation)
        self.colormap_combo.currentTextChanged.connect(self._on_colormap_changed)
        self.auto_range_checkbox.toggled.connect(self._on_auto_range_toggled)
        self.zmin_spin.valueChanged.connect(self._on_range_spin_changed)
        self.zmax_spin.valueChanged.connect(self._on_range_spin_changed)
        self.auto_range_button.clicked.connect(self._on_auto_range_button_clicked)
        self.full_range_button.clicked.connect(self._on_full_range_button_clicked)
        self.plot_2d_widget.hover_moved.connect(
            lambda x, y, z: self._on_cut_source_hover(self.plot_2d_widget, x, y, z)
        )
        self.plot_2d_widget.color_range_changed.connect(self._on_colorbar_range_changed)

        return page

    def _build_nd_page(self) -> QWidget:
        """3D Surface page backed by the existing general N-D slice model."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.z_combo_nd = QComboBox()
        self.x_combo_nd = QComboBox()
        self.y_combo_nd = QComboBox()
        for combo in (self.z_combo_nd, self.x_combo_nd, self.y_combo_nd):
            combo.setMinimumWidth(0)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(10)
        self.transform_combo_nd = QComboBox()
        for key in VALID_TRANSFORMS:
            self.transform_combo_nd.addItem(TRANSFORM_LABELS.get(key, key), userData=key)
        self.transform_combo_nd.addItem("Unwrapped Phase (deg)", userData="phase_unwrapped_deg")
        self.transform_combo_nd.addItem("Unwrapped Phase (rad)", userData="phase_unwrapped_rad")
        for key in EXTRA_TRANSFORMS:                           # v1.0.11: Power |S|², Group delay (ns)
            self.transform_combo_nd.addItem(EXTRA_LABELS[key], userData=key)
        self.transform_combo_nd.setCurrentIndex(list(VALID_TRANSFORMS).index("magnitude_db"))
        self.geometry_combo = QComboBox()
        for geometry in GeometryType:
            self.geometry_combo.addItem(geometry.value, userData=geometry.value)
        self.geometry_combo.setObjectName("threeDGeometryType")
        self.surface_rendering_combo = QComboBox()
        for label_key, policy in (
            ("viewer.policy_auto", "Auto"),
            ("viewer.policy_full", "Full Resolution"),
            ("viewer.policy_adaptive", "Adaptive LOD"),
            ("viewer.policy_performance", "Performance"),
        ):
            self.surface_rendering_combo.addItem(self.localizer.text(label_key), userData=policy)
        self.surface_z_scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.surface_z_scale_slider.setRange(1, 100)
        self.surface_z_scale_slider.setValue(10)
        self.surface_z_scale_slider.setEnabled(False)
        self.surface_z_scale_slider.setToolTip(self.localizer.text("viewer.z_scale_range"))
        self.surface_z_scale_label = QLabel("Auto")
        self.surface_z_scale_label.setMinimumWidth(42)
        self.surface_z_auto_checkbox = QCheckBox(self.localizer.text("viewer.auto"))
        self.surface_z_auto_checkbox.setChecked(True)
        self.surface_z_reset_button = QPushButton(self.localizer.text("viewer.reset_z_scale"))
        self.surface_projection_combo = QComboBox()
        self.surface_projection_combo.addItem(
            self.localizer.text("viewer.perspective"), userData="perspective"
        )
        self.surface_projection_combo.addItem(
            self.localizer.text("viewer.orthographic"), userData="orthographic"
        )
        self.surface_color_source_combo = QComboBox()
        self.surface_color_source_combo.addItem(
            self.localizer.text("viewer.same_as_height"), userData=None
        )
        self.surface_color_transform_combo = QComboBox()
        for key in VALID_TRANSFORMS:
            self.surface_color_transform_combo.addItem(TRANSFORM_LABELS.get(key, key), userData=key)
        self.surface_color_transform_combo.addItem("Unwrapped Phase (deg)", userData="phase_unwrapped_deg")
        self.surface_color_transform_combo.addItem("Unwrapped Phase (rad)", userData="phase_unwrapped_rad")
        for key in EXTRA_TRANSFORMS:
            self.surface_color_transform_combo.addItem(EXTRA_LABELS[key], userData=key)
        self.surface_color_transform_combo.setCurrentIndex(list(VALID_TRANSFORMS).index("magnitude_db"))
        self.phase_unwrap_axis_combo = QComboBox()
        self.phase_unwrap_axis_combo.addItem("Along X", userData=1)
        self.phase_unwrap_axis_combo.addItem("Along Y", userData=0)
        self.surface_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.surface_opacity_slider.setRange(0, 100)
        self.surface_opacity_slider.setValue(100)
        self.surface_opacity_slider.setEnabled(True)
        self.surface_opacity_slider.setToolTip(
            "Qt Surface transparency may remain opaque in both the Viewer and exported scene."
        )
        self.surface_opacity_label = QLabel("100%")
        self.surface_b_transform_combo = QComboBox()
        for key in ("real", "imag", "magnitude", "phase_deg", "phase_rad",
                    "phase_unwrapped_deg", "phase_unwrapped_rad"):
            self.surface_b_transform_combo.addItem(TRANSFORM_LABELS_3D[key], userData=key)
        self.surface_b_transform_combo.setCurrentIndex(self.surface_b_transform_combo.findData("imag"))
        self.surface_b_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.surface_b_opacity_slider.setRange(0, 100)
        self.surface_b_opacity_slider.setValue(55)
        self.surface_b_opacity_slider.setEnabled(True)
        self.surface_b_opacity_slider.setToolTip(
            "Qt Surface transparency may remain opaque in both the Viewer and exported scene."
        )
        self.surface_b_opacity_label = QLabel("55%")
        self.surface_projection_checkbox = QCheckBox("Bottom Projection")
        self.surface_reference_combo = QComboBox()
        for label, mode in (("Off", "off"), ("Minimum", "minimum"),
                            ("Custom", "custom"), ("Zero Plane", "zero")):
            self.surface_reference_combo.addItem(label, userData=mode)
        self.surface_reference_value = QDoubleSpinBox()
        self.surface_reference_value.setRange(-1e12, 1e12)
        self.surface_reference_value.setDecimals(6)
        self.surface_reference_value.setEnabled(False)
        self.surface_top_colorbar_checkbox = QCheckBox("Top Interactive Colorbar")
        self.point_x_mapping_combo = QComboBox()
        self.point_y_mapping_combo = QComboBox()
        self.point_z_mapping_combo = QComboBox()
        self.point_color_mapping_combo = QComboBox()
        self.point_size_spin = QDoubleSpinBox()
        self.point_size_spin.setRange(0.001, 0.2)
        self.point_size_spin.setSingleStep(0.005)
        self.point_size_spin.setDecimals(3)
        self.point_size_spin.setValue(0.018)
        self.colormap_combo_nd = ColormapCombo()
        self.auto_range_checkbox_nd = QCheckBox(self.localizer.text("viewer.auto"))
        self.auto_range_checkbox_nd.setChecked(True)
        self.zmin_spin_nd = RangeSpinBox()
        self.zmin_spin_nd.setEnabled(False)
        self.zmax_spin_nd = RangeSpinBox()
        self.zmax_spin_nd.setEnabled(False)
        self.auto_range_button_nd = QPushButton(self.localizer.text("viewer.auto_range"))

        # The 1D and heatmap widgets remain available as data/overlay helpers;
        # Plot Mode exposes only this Surface page for the third mode.
        self.nd_plot_stack = QStackedWidget()
        self.plot_widget_nd = Plot1DWidget()
        self.plot_2d_widget_nd = Plot2DWidget()
        self.nd_surface_host = QWidget()
        self.nd_surface_layout = QVBoxLayout(self.nd_surface_host)
        self.nd_surface_layout.setContentsMargins(0, 0, 0, 0)
        self.nd_surface_placeholder = QLabel(self.localizer.text("viewer.surface_3d"))
        self.nd_surface_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nd_surface_layout.addWidget(self.nd_surface_placeholder)
        self.nd_surface_renderer = None
        self._nd_height_grid = None
        self.nd_plot_stack.addWidget(self.plot_widget_nd)
        self.nd_plot_stack.addWidget(self.plot_2d_widget_nd)
        self.nd_plot_stack.addWidget(self.nd_surface_host)
        self.nd_plot_stack.setCurrentIndex(2)
        layout.addWidget(self.nd_plot_stack, 1)
        self.slice_explorer = SliceExplorerWidget()
        self._nd_dims: list = []
        self._confirmed_full_resolution_shapes: set[tuple[int, int]] = set()
        self._surface_controls_width = 280
        self._surface_z_scale_timer = QTimer(self)
        self._surface_z_scale_timer.setSingleShot(True)
        self._surface_z_scale_timer.setInterval(100)
        self._surface_z_scale_timer.timeout.connect(self._apply_surface_z_scale)

        # signal wiring
        self.z_combo_nd.currentIndexChanged.connect(self._on_z_nd_changed)
        self.x_combo_nd.currentIndexChanged.connect(self._on_x_nd_changed)
        self.y_combo_nd.currentIndexChanged.connect(self._on_xy_nd_changed)
        self.transform_combo_nd.currentIndexChanged.connect(self._rebuild_nd_plot)
        self.transform_combo_nd.activated.connect(self._note_data_operation)
        self.geometry_combo.currentIndexChanged.connect(self._on_3d_geometry_changed)
        self.phase_unwrap_axis_combo.currentIndexChanged.connect(self._rebuild_nd_plot)
        self.surface_opacity_slider.valueChanged.connect(self._on_surface_opacity_changed)
        self.surface_b_opacity_slider.valueChanged.connect(self._on_surface_b_opacity_changed)
        self.surface_b_transform_combo.currentIndexChanged.connect(self._rebuild_nd_plot)
        self.surface_projection_checkbox.toggled.connect(self._on_surface_projection_toggled)
        self.surface_reference_combo.currentIndexChanged.connect(self._on_surface_reference_changed)
        self.surface_reference_value.valueChanged.connect(self._on_surface_reference_changed)
        self.surface_top_colorbar_checkbox.toggled.connect(self._on_top_colorbar_toggled)
        for combo in (self.point_x_mapping_combo, self.point_y_mapping_combo,
                      self.point_z_mapping_combo, self.point_color_mapping_combo):
            combo.currentIndexChanged.connect(self._rebuild_nd_plot)
        self.point_size_spin.valueChanged.connect(self._rebuild_nd_plot)
        self.colormap_combo_nd.currentTextChanged.connect(self._on_colormap_nd_changed)
        self.auto_range_checkbox_nd.toggled.connect(self._on_auto_range_nd_toggled)
        self.zmin_spin_nd.valueChanged.connect(self._on_range_spin_nd_changed)
        self.zmax_spin_nd.valueChanged.connect(self._on_range_spin_nd_changed)
        self.auto_range_button_nd.clicked.connect(self._on_auto_range_nd_button_clicked)
        self.surface_color_source_combo.currentIndexChanged.connect(self._rebuild_nd_color_source)
        self.surface_color_transform_combo.currentIndexChanged.connect(self._rebuild_nd_color_source)
        self.surface_rendering_combo.currentIndexChanged.connect(self._apply_surface_rendering_policy)
        self.surface_z_scale_slider.valueChanged.connect(self._on_surface_z_scale_changed)
        self.surface_z_auto_checkbox.toggled.connect(self._on_surface_z_auto_toggled)
        self.surface_z_reset_button.clicked.connect(self._reset_surface_z_scale)
        self.surface_projection_combo.currentIndexChanged.connect(self._apply_surface_projection)
        self.slice_explorer.slice_changed.connect(self._rebuild_nd_plot)
        self.plot_2d_widget_nd.hover_moved.connect(
            lambda x, y, z: self._on_cut_source_hover(self.plot_2d_widget_nd, x, y, z)
        )

        return page

    def _show_mode_bars(self, index: int) -> None:
        """Pane row: Colormap in 2D, View Preset in the other modes (same place)."""
        two_d = index == 1
        if hasattr(self, "colormap_bar"):
            self.colormap_bar.setVisible(two_d)
        if hasattr(self, "view_preset_bar"):
            self.view_preset_bar.setVisible(not two_d)

    def _on_mode_changed(self, index: int) -> None:
        if getattr(self, "_portrait", False):
            if getattr(self, "_portrait_gap", 8) != 8:
                self._portrait_gap = 8
                self._loosen_controls(True, 8)
            QTimer.singleShot(0, self._fit_portrait_sizes)       # 1D has the Trace list under the plot, 2D not
        self._show_mode_bars(index)
        self._cancel_mark_placement()
        if (index != 2 and getattr(self, "nd_surface_renderer", None) is not None
                and self.nd_surface_renderer.is_preparing):
            self.nd_surface_renderer.clear()
        if index == 2:
            with QSignalBlocker(self.pane_layout_combo):
                self.pane_layout_combo.setCurrentIndex(0)
            self._leave_multi_pane(render=False)
            with QSignalBlocker(self.mode_combo):
                self.mode_combo.setCurrentIndex(2)
            self.plot_interaction_controls.set_multi_pane_available(False)
        self.pane_controls_host.setVisible(index != 2)
        # 2026-12-06: the Trace list follows the picture shown (2D may hide it; 1D always shows it) — before,
        # it stayed hidden after 2D → 1D until another plot setting (e.g. Show individual) was changed
        self._apply_trace_list_visibility(self._active_config())
        if not self.multi_pane_splitter.isHidden() and not self._multi_pane_loading:
            self._set_surface_layout_mode(False)
            self.plot_controls_stack.setCurrentIndex(index)
            self._refresh_formula_availability()
            self._capture_active_pane_state()
            self._render_multi_panes()
            return
        self._set_surface_layout_mode(index == 2)
        self.mode_stack.setCurrentIndex(index)
        if index == 2:
            self._journal_operation("3D Surface rendering requested")
        if hasattr(self, "plot_controls_stack"):
            self.plot_controls_stack.setCurrentIndex(index)
        if index == 0:
            self.update_plot(preserve_view=bool(self.plot_widget._trace_data))
            self._refit_if_nothing_shows(self.plot_widget._trace_data)     # back from 2D: never an empty view
        elif index == 1:
            self._clear_data_table()
            self._rebuild_2d_plot()
        elif index == 2:
            self.nd_plot_stack.setCurrentIndex(2)
            self._rebuild_nd_plot()
            self._apply_surface_projection()
        self._refresh_formula_availability()
        self._refresh_mark_ui()
        self._refresh_cut_windows()

    def _refit_if_nothing_shows(self, traces: dict) -> None:
        """A kept 1D view that shows none of the data (for example a range left from another picture) is refitted."""
        view = self.plot_widget.plot_widget.getViewBox()
        (x0, x1), (y0, y1) = view.viewRange()
        for x, y in traces.values():
            x, y = np.asarray(x, float), np.asarray(y, float)
            if np.any((x >= min(x0, x1)) & (x <= max(x0, x1)) & (y >= min(y0, y1)) & (y <= max(y0, y1))):
                return
        if traces:
            view.enableAutoRange()
            view.updateAutoRange()

    def _build_marks_widget(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)

        self.marks_info_label = QLabel("No marks")
        layout.addWidget(self.marks_info_label)

        self.show_mark_values_checkbox = QCheckBox("Show values on plot")
        self.show_mark_values_checkbox.setChecked(True)
        self.show_mark_values_checkbox.toggled.connect(self._refresh_mark_ui)
        layout.addWidget(self.show_mark_values_checkbox)

        self.sync_point_marks_checkbox = QCheckBox("Sync Point Marks across panes")
        self.sync_point_marks_checkbox.setToolTip(
            "Multi-Pane: a Point Mark placed, moved, hidden or deleted in one pane appears on the same "
            "data point in every other pane (for example the same frequency in Magnitude and Phase)."
        )
        self.sync_point_marks_checkbox.toggled.connect(self._on_sync_point_marks_toggled)
        layout.addWidget(self.sync_point_marks_checkbox)

        self.marks_table = QTableWidget()
        self.marks_table.setColumnCount(1)
        self.marks_table.setHorizontalHeaderLabels(["Object"])
        self.marks_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.marks_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.marks_table.setSelectionMode(QTableWidget.SingleSelection)
        self.marks_table.setAlternatingRowColors(True)
        self.marks_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.marks_table.itemSelectionChanged.connect(self._on_mark_table_selection_changed)
        self.marks_table.itemChanged.connect(self._on_mark_visibility_changed)
        layout.addWidget(self.marks_table)

        self.selected_mark_details = QLabel("Select an object to inspect its values.")
        self.selected_mark_details.setWordWrap(True)
        self.selected_mark_details.setStyleSheet("padding: 3px 1px;")
        layout.addWidget(self.selected_mark_details)

        self.numeric_editor = QWidget()
        editor = QFormLayout(self.numeric_editor)
        editor.setContentsMargins(0, 4, 0, 0)
        self.numeric_x_edit = QLineEdit()
        self.numeric_y_edit = QLineEdit()
        self.numeric_x2_edit = QLineEdit()
        self.numeric_y2_edit = QLineEdit()
        self.numeric_x_label = QLabel("X")
        self.numeric_y_label = QLabel("Y")
        self.numeric_x2_label = QLabel("End")
        self.numeric_y2_label = QLabel("Y End")
        editor.addRow(self.numeric_x_label, self.numeric_x_edit)
        editor.addRow(self.numeric_y_label, self.numeric_y_edit)
        editor.addRow(self.numeric_x2_label, self.numeric_x2_edit)
        editor.addRow(self.numeric_y2_label, self.numeric_y2_edit)
        self.numeric_apply_button = QPushButton("Apply Position")
        self.numeric_apply_button.clicked.connect(self._apply_numeric_position)
        editor.addRow(self.numeric_apply_button)
        self.numeric_error_label = QLabel("")
        self.numeric_error_label.setStyleSheet("color: %s;" % STATUS["error"])
        self.numeric_error_label.setWordWrap(True)
        editor.addRow(self.numeric_error_label)
        layout.addWidget(self.numeric_editor)
        self.numeric_editor.hide()

        layout.addWidget(self._section_label("LOCAL ANALYSIS"))
        self.analysis_target_label = QLabel("Target: select a Point Mark or Range")
        self.analysis_target_label.setWordWrap(True)
        layout.addWidget(self.analysis_target_label)
        analysis_form = QFormLayout()
        analysis_form.setContentsMargins(0, 0, 0, 0)
        self.analysis_region_combo = QComboBox()
        self.analysis_region_combo.addItems(REGION_MODES)
        analysis_form.addRow("Region", self.analysis_region_combo)
        self.analysis_operation_combo = QComboBox()
        self.analysis_operation_combo.addItems(OPERATIONS)
        analysis_form.addRow("Operation", self.analysis_operation_combo)
        self.analysis_window_spin = QSpinBox()
        self.analysis_window_spin.setRange(1, 100000)
        self.analysis_window_spin.setValue(20)
        self.analysis_window_spin.setSuffix(" samples")
        self.analysis_window_label = QLabel("Window")
        analysis_form.addRow(self.analysis_window_label, self.analysis_window_spin)
        self.analysis_between_widget = QWidget()
        between_layout = QHBoxLayout(self.analysis_between_widget)
        between_layout.setContentsMargins(0, 0, 0, 0)
        between_layout.setSpacing(4)
        self.analysis_start_mark_combo = QComboBox()
        self.analysis_end_mark_combo = QComboBox()
        between_layout.addWidget(self.analysis_start_mark_combo)
        between_layout.addWidget(QLabel("to"))
        between_layout.addWidget(self.analysis_end_mark_combo)
        self.analysis_between_label = QLabel("Marks")
        analysis_form.addRow(self.analysis_between_label, self.analysis_between_widget)
        layout.addLayout(analysis_form)
        preview_buttons = QHBoxLayout()
        self.analysis_preview_button = QPushButton("Preview Region")
        self.analysis_preview_button.clicked.connect(self._preview_analysis_region)
        self.analysis_clear_preview_button = QPushButton("Clear Preview")
        self.analysis_clear_preview_button.clicked.connect(self._clear_analysis_preview)
        preview_buttons.addWidget(self.analysis_preview_button)
        preview_buttons.addWidget(self.analysis_clear_preview_button)
        layout.addLayout(preview_buttons)
        self.analysis_find_button = QPushButton("Find")
        self.analysis_find_button.clicked.connect(self._run_local_analysis)
        layout.addWidget(self.analysis_find_button)
        self.analysis_result_label = QLabel("Select a target, then Find.")
        self.analysis_result_label.setWordWrap(True)
        self.analysis_result_label.setMinimumHeight(54)
        layout.addWidget(self.analysis_result_label)
        self.analysis_region_combo.currentTextChanged.connect(
            self._on_analysis_configuration_changed
        )
        self.analysis_operation_combo.currentTextChanged.connect(
            self._on_analysis_configuration_changed
        )
        self.analysis_window_spin.valueChanged.connect(
            self._on_analysis_configuration_changed
        )
        self.analysis_start_mark_combo.currentIndexChanged.connect(
            self._on_analysis_configuration_changed
        )
        self.analysis_end_mark_combo.currentIndexChanged.connect(
            self._on_analysis_configuration_changed
        )
        return container

    def _initialize_mark_overlays(self) -> None:
        self._mark_overlays = {
            0: MarkOverlay(
                self.plot_widget.plot_widget.getPlotItem(),
                self.plot_widget.plot_widget,
                self,
            ),
            1: MarkOverlay(
                self.plot_2d_widget.plot_item,
                self.plot_2d_widget.graphics_widget,
                self,
            ),
        }
        for mode, overlay in self._mark_overlays.items():
            overlay.place_requested.connect(
                lambda x, y, plot_mode=mode: self._place_mark(plot_mode, x, y)
            )
            overlay.move_requested.connect(
                lambda number, x, y, plot_mode=mode:
                self._move_mark(plot_mode, number, x, y)
            )
            overlay.move_preview_requested.connect(
                lambda number, x, y, plot_mode=mode:
                self._live_move_mark(plot_mode, number, x, y)
            )
            overlay.annotation_moved.connect(
                lambda object_id, x, y, x2, y2, plot_mode=mode:
                self._move_annotation(plot_mode, object_id, x, y, x2, y2)
            )
            overlay.annotation_preview.connect(
                lambda object_id, x, y, x2, y2, plot_mode=mode:
                self._live_move_annotation(plot_mode, object_id, x, y, x2, y2)
            )
        self._refresh_mark_ui()

    # ---- Multi-Pane Viewer -------------------------------------------------

    def _initialize_multi_pane(self) -> None:
        """Seed Pane 1 from the accepted single-view state.

        Pane layouts are intentionally session-only.  They all render through
        ``self.cached`` and never own an Experiment or an HDF5 reader.
        """
        state = PaneState(1)
        state.mark_managers = self._mark_managers
        self._pane_states = {1: state}

    @staticmethod
    def _pane_count(layout_name: str) -> int:
        return {
            ONE_PANE: 1, TWO_SIDE: 2, TWO_STACKED: 2,
            THREE_PANES: 3, FOUR_PANES: 4,
        }.get(layout_name, 1)

    def _capture_active_pane_state(self) -> None:
        if self._multi_pane_loading or self._active_pane_id not in self._pane_states:
            return
        state = self._pane_states[self._active_pane_id]
        previous_mode = state.plot_mode
        state.plot_mode = min(self.mode_combo.currentIndex(), 1)
        state.x_axis = self._axis_ref_dict(self.x_combo.currentData())
        state.y_axis = self._axis_ref_dict(self.y_combo.currentData())
        state.transform_name = self._base_transform_name() or "Magnitude"
        state.db = self.db_checkbox.isChecked()
        state.unwrap = self.unwrap_checkbox.isChecked()
        state.show_data_points = self.show_data_points_checkbox.isChecked()
        state.point_size_mode = self.point_size_mode_combo.currentText() or "Auto"
        state.manual_point_size = self.manual_point_size_spin.value()
        state.trace_index = self.log_entries.current_row()
        state.z_name = self.z_combo_2d.currentText()
        state.grid_x_name = self.x_combo_2d.currentText()
        state.grid_y_name = self.y_combo_2d.currentText()
        state.grid_transform = self.transform_combo_2d.currentData() or "raw"
        state.colormap = self.colormap_combo.currentText() or DEFAULT_COLORMAP
        state.auto_color = self.auto_range_checkbox.isChecked()
        state.color_min = self.zmin_spin.value()
        state.color_max = self.zmax_spin.value()
        state.config = (self.plot_config_2d if state.plot_mode == 1 else self.plot_config_1d).config()
        if state.plot_mode == 1 and self.slice_explorer_2d.isVisible():
            state.fixed_indices = self.slice_explorer_2d.current_fixed()
        if not self.multi_pane_splitter.isHidden():
            frame = self._pane_frames.get(self._active_pane_id)
            if state.plot_mode != previous_mode:
                state.x_range = state.y_range = None
            # The destination has its own ViewBox. Until it has drawn real
            # data, viewRange() describes Qt's empty plot, not the viewport.
            view_box = None
            if frame is not None and state.plot_mode == 1 and frame.plot_2d._grid is not None:
                view_box = frame.plot_2d.view_box
            elif frame is not None and state.plot_mode == 0 and frame.plot_1d._trace_data:
                view_box = frame.plot_1d.plot_widget.getViewBox()
        elif state.plot_mode == 1 and self.plot_2d_widget._grid is not None:
            view_box = self.plot_2d_widget.view_box
        elif state.plot_mode == 0 and self.plot_widget._trace_data:
            view_box = self.plot_widget.plot_widget.getViewBox()
        else:
            view_box = None
        if view_box is not None:
            try:
                ranges = view_box.viewRange()
                auto_x, auto_y = view_box.autoRangeEnabled() if state.plot_mode == 0 else (False, False)
                state.x_range = None if auto_x else tuple(float(value) for value in ranges[0])
                state.y_range = None if auto_y else tuple(float(value) for value in ranges[1])
            except (TypeError, ValueError, IndexError):
                pass

    def _default_pane_state(self, pane_id: int) -> PaneState:
        base = self._pane_states[1]
        state = PaneState(
            pane_id, plot_mode=base.plot_mode, x_axis=base.x_axis, y_axis=base.y_axis,
            transform_name=base.transform_name, db=base.db, unwrap=base.unwrap,
            show_data_points=base.show_data_points,
            point_size_mode=base.point_size_mode,
            manual_point_size=base.manual_point_size,
            trace_index=base.trace_index, z_name=base.z_name,
            grid_x_name=base.grid_x_name, grid_y_name=base.grid_y_name,
            grid_transform=base.grid_transform, colormap=base.colormap,
            auto_color=base.auto_color, color_min=base.color_min,
            color_max=base.color_max,
            x_formula=base.x_formula, y_formula=base.y_formula,
            formula_enabled=base.formula_enabled,
            config=replace(base.config), fixed_indices=dict(base.fixed_indices),
        )
        if pane_id == 2 and self.transform_combo.findText("Phase") >= 0:
            state.transform_name, state.db, state.unwrap = "Phase", False, False
        elif pane_id == 3:
            iq = self._built_in_iq_preset()
            if iq is not None:
                state.x_axis = {
                    "name": iq.x_axis.name, "source": iq.x_axis.source,
                    "base_channel": iq.x_axis.base_channel,
                    "transform_key": iq.x_axis.transform_key,
                }
                state.y_axis = {
                    "name": iq.y_axis.name, "source": iq.y_axis.source,
                    "base_channel": iq.y_axis.base_channel,
                    "transform_key": iq.y_axis.transform_key,
                }
                state.transform_name, state.db, state.unwrap = "Magnitude", False, False
        elif pane_id == 4 and state.z_name and state.grid_x_name and state.grid_y_name:
            state.plot_mode = 1
        return state

    def _create_pane_frame(self, pane_id: int) -> PaneFrame:
        frame = PaneFrame(pane_id, self.pane_grid_host)
        self._register_export_surface(
            frame.plot_1d.plot_widget, frame.plot_1d.plot_widget.getPlotItem(), pane_id
        )
        self._register_export_surface(frame.plot_2d.graphics_widget, frame.plot_2d.plot_item, pane_id)
        frame.activated.connect(self._activate_pane)
        frame.view_range_changed.connect(self._on_pane_view_range_changed)
        trace_view = frame.plot_1d.plot_widget.getViewBox()
        trace_view.sigStateChanged.connect(
            lambda view, p=pane_id: self._on_pane_trace_axis_mode_changed(p, view)
        )
        trace_view.view_all_fitted.connect(
            lambda view, p=pane_id: self._on_pane_x_range_changed(
                p, *view.viewRange()[0], automatic=True, align=True,
            )
        )
        frame.hover_moved.connect(
            lambda _pane_id, x, y, z, source=frame.plot_2d:
            self._on_cut_source_hover(source, x, y, z)
        )
        frame.plot_2d.color_range_changed.connect(
            lambda low, high, p=pane_id: self._on_pane_colorbar_range_changed(p, low, high)
        )
        for mode, overlay in frame.mark_overlays.items():
            overlay.place_requested.connect(
                lambda x, y, p=pane_id, m=mode: self._pane_place_mark(p, m, x, y)
            )
            overlay.move_requested.connect(
                lambda number, x, y, p=pane_id, m=mode:
                self._pane_move_mark(p, m, number, x, y, False)
            )
            overlay.move_preview_requested.connect(
                lambda number, x, y, p=pane_id, m=mode:
                self._pane_move_mark(p, m, number, x, y, True)
            )
            overlay.annotation_moved.connect(
                lambda object_id, x, y, x2, y2, p=pane_id, m=mode:
                self._pane_move_annotation(p, m, object_id, x, y, x2, y2, False)
            )
            overlay.annotation_preview.connect(
                lambda object_id, x, y, x2, y2, p=pane_id, m=mode:
                self._pane_move_annotation(p, m, object_id, x, y, x2, y2, True)
            )
        return frame

    def _on_pane_colorbar_range_changed(self, pane_id: int, low: float, high: float) -> None:
        """Persist a manual ColorBarItem range in that pane's local state."""
        if self._multi_pane_loading:
            return
        state = self._pane_states.get(pane_id)
        if state is None:
            return
        state.auto_color = False
        state.color_min = float(low)
        state.color_max = float(high)
        if pane_id == self._active_pane_id and not self.multi_pane_splitter.isHidden():
            with QSignalBlocker(self.auto_range_checkbox), QSignalBlocker(self.zmin_spin), QSignalBlocker(self.zmax_spin):
                self.auto_range_checkbox.setChecked(False)
                self.zmin_spin.setValue(low)
                self.zmax_spin.setValue(high)
            self.zmin_spin.setEnabled(True)
            self.zmax_spin.setEnabled(True)
        if not self._restoring_session:
            self.workspace_state_changed.emit()

    def _pane_place_mark(self, pane_id: int, mode: int, x: float, y: float) -> None:
        self._activate_pane(pane_id)
        self._place_mark(mode, x, y)

    def _pane_move_mark(self, pane_id: int, mode: int, number: int,
                        x: float, y: float, preview: bool) -> None:
        self._activate_pane(pane_id)
        (self._live_move_mark if preview else self._move_mark)(mode, number, x, y)

    def _pane_move_annotation(self, pane_id: int, mode: int, object_id: str,
                              x: float, y: float, x2: float | None,
                              y2: float | None, preview: bool) -> None:
        self._activate_pane(pane_id)
        (self._live_move_annotation if preview else self._move_annotation)(
            mode, object_id, x, y, x2, y2
        )

    def _on_pane_layout_changed(self, layout_name: str) -> None:
        if not hasattr(self, "mode_stack"):
            return
        count = self._pane_count(layout_name)
        self.plot_interaction_controls.set_multi_pane_available(count > 1)
        if count == 1:
            self._leave_multi_pane()
            self._update_export_action_labels()
            self.workspace_state_changed.emit()
            return
        self._enter_multi_pane(count)
        self._layout_panes(layout_name)
        self._render_multi_panes()
        # Reparenting a trace panel changes the splitter's available height
        # only after Qt has laid out the new pane tree.  Reapply the saved
        # proportional choice on that next layout pass, not as a fixed preset.
        QTimer.singleShot(0, lambda ratio=self._trace_area_ratio: self._restore_trace_area_ratio(ratio))
        self._update_export_action_labels()
        if self.sync_x_checkbox.isChecked() and not self._restoring_session:
            source = self._pane_states.get(self._active_pane_id)
            frame = self._pane_frames.get(self._active_pane_id)
            if source is not None and source.plot_mode == 0 and frame is not None and frame.plot_1d._trace_data:
                view = frame.plot_1d.plot_widget.getViewBox()
                self._on_pane_x_range_changed(self._active_pane_id, *view.viewRange()[0],
                                            automatic=bool(view.autoRangeEnabled()[0]))
        self.workspace_state_changed.emit()

    def _enter_multi_pane(self, count: int) -> None:
        if self.multi_pane_splitter.isHidden():
            self._capture_active_pane_state()
            self._remember_trace_area_ratio()
            self._single_mark_managers = self._mark_managers
            self._single_mark_overlays = self._mark_overlays
            self.multi_pane_splitter.addWidget(self.trace_management_splitter)
            self._restore_trace_area_ratio(self._trace_area_ratio)
            self.mode_stack.hide()
            self.multi_trace_row_host.layout().addWidget(self.trace_row_widget)
            self.trace_row_widget.show()
            self.multi_trace_row_host.show()
            self.multi_pane_splitter.show()
        for pane_id in range(1, count + 1):
            if pane_id not in self._pane_states:
                self._pane_states[pane_id] = self._default_pane_state(pane_id)
            if pane_id not in self._pane_frames:
                self._pane_frames[pane_id] = self._create_pane_frame(pane_id)
            self._pane_frames[pane_id].show()
        for pane_id, frame in self._pane_frames.items():
            if pane_id > count:
                frame.hide()
        if self._active_pane_id > count:
            self._active_pane_id = 1
        self._activate_pane(self._active_pane_id, capture=False)

    def _leave_multi_pane(self, *, render: bool = True) -> None:
        if self.multi_pane_splitter.isHidden():
            return
        self._capture_active_pane_state()
        self._remember_trace_area_ratio()
        self.plot_1d_splitter.addWidget(self.trace_management_splitter)
        self._restore_trace_area_ratio(self._trace_area_ratio)
        self.multi_pane_splitter.hide()
        self.multi_trace_row_host.hide()
        home, index = self._trace_row_home
        home.insertWidget(index, self.trace_row_widget)
        self.trace_row_widget.show()
        self.mode_stack.show()
        state = self._pane_states[1]
        self._mark_managers = state.mark_managers
        self._mark_overlays = self._single_mark_overlays
        self._active_pane_id = 1
        self.active_pane_label.setText("Active Pane: 1")     # was left at the last active pane
        self._load_pane_controls(state)
        if not render:
            return
        self.mode_stack.setCurrentIndex(state.plot_mode)
        if state.plot_mode == 1:
            self._clear_data_table()
            self._rebuild_2d_plot(view_range=(state.x_range, state.y_range))
        else:
            self.update_plot(preserve_view=True)
            self.plot_widget.restore_trace_ranges(state.x_range, state.y_range)

    def _layout_panes(self, layout_name: str) -> None:
        self._clear_pane_layout()
        count = self._pane_count(layout_name)
        frames = [self._pane_frames[pane_id] for pane_id in range(1, count + 1)]
        for frame in frames:
            frame.show()
        if len(frames) == 1:
            self.pane_grid.addWidget(frames[0])
            return
        root = self._new_pane_splitter(Qt.Horizontal if layout_name == TWO_SIDE else Qt.Vertical)
        if layout_name == TWO_SIDE or layout_name == TWO_STACKED:
            root.addWidget(frames[0])
            root.addWidget(frames[1])
        elif layout_name == THREE_PANES:
            root.addWidget(frames[0])
            lower = self._new_pane_splitter(Qt.Horizontal)
            lower.addWidget(frames[1])
            lower.addWidget(frames[2])
            root.addWidget(lower)
        else:
            top_row = self._new_pane_splitter(Qt.Horizontal)
            bottom_row = self._new_pane_splitter(Qt.Horizontal)
            top_row.addWidget(frames[0])
            top_row.addWidget(frames[1])
            bottom_row.addWidget(frames[2])
            bottom_row.addWidget(frames[3])
            root.addWidget(top_row)
            root.addWidget(bottom_row)
        self._pane_layout_root = root
        self.pane_grid.addWidget(root)
        self._reset_pane_geometry()

    def _new_pane_splitter(self, orientation: Qt.Orientation) -> QSplitter:
        splitter = QSplitter(orientation)
        splitter.setChildrenCollapsible(True)
        splitter.setHandleWidth(5)
        self._pane_splitters.append(splitter)
        return splitter

    def _clear_pane_layout(self) -> None:
        """Detach pane frames before replacing splitter topology, never state."""
        for frame in self._pane_frames.values():
            if frame.parent() is not self.pane_grid_host:
                frame.setParent(self.pane_grid_host)
        while self.pane_grid.count():
            item = self.pane_grid.takeAt(0)
            widget = item.widget()
            if widget is not None and widget is not self._pane_layout_root:
                widget.setParent(None)
        if self._pane_layout_root is not None:
            self._pane_layout_root.deleteLater()
        self._pane_layout_root = None
        self._pane_splitters = []

    def _pane_splitter_sizes(self) -> list[list[int]]:
        return [splitter.sizes() for splitter in self._pane_splitters]

    def _restore_pane_splitter_sizes(self, sizes: list[list[int]]) -> None:
        for splitter, values in zip(self._pane_splitters, sizes):
            if len(values) == splitter.count() and sum(values) > 0:
                splitter.setSizes(values)

    def _reset_pane_geometry(self) -> None:
        """Reset only visual splitter proportions; plot and Mark state stay intact."""
        if self.multi_pane_splitter.isHidden():
            self.plot_2d_splitter.setSizes([560, 160])
            return
        for splitter in self._pane_splitters:
            splitter.setSizes([500] * splitter.count())

    def _activate_pane(self, pane_id: int, *, capture: bool = True) -> None:
        if pane_id not in self._pane_states:
            return
        if capture:
            self._capture_active_pane_state()
        self._active_pane_id = pane_id
        state = self._pane_states[pane_id]
        self._mark_managers = state.mark_managers
        frame = self._pane_frames.get(pane_id)
        if frame is not None:
            self._mark_overlays = frame.mark_overlays
        for key, item in self._pane_frames.items():
            item.set_active(key == pane_id)
        self.active_pane_label.setText(f"Active Pane: {pane_id}")
        self._load_pane_controls(state)
        self._refresh_mark_ui()
        self._refresh_cut_windows()

    def _load_pane_controls(self, state: PaneState) -> None:
        self._multi_pane_loading = True
        controlled = (
            self.mode_combo, self.x_combo, self.y_combo, self.transform_combo,
            self.db_checkbox, self.unwrap_checkbox, self.z_combo_2d,
            self.x_combo_2d, self.y_combo_2d, self.transform_combo_2d,
            self.colormap_combo, self.auto_range_checkbox,
            self.zmin_spin, self.zmax_spin, self.show_data_points_checkbox,
            self.point_size_mode_combo, self.manual_point_size_spin,
            self.x_formula_edit, self.y_formula_edit, self.formula_enable_button,
            self.plot_config_1d, self.plot_config_2d, self.slice_explorer_2d,
        )
        blockers = [QSignalBlocker(widget) for widget in controlled]
        try:
            self.mode_combo.setCurrentIndex(state.plot_mode)
            for combo, value in ((self.x_combo, state.x_axis), (self.y_combo, state.y_axis)):
                if value:
                    index = self._find_axis_ref_index(combo, AxisRef(**value))
                    if index >= 0:
                        combo.setCurrentIndex(index)
            index = self.transform_combo.findText(state.transform_name)
            if index >= 0:
                self.transform_combo.setCurrentIndex(index)
            self.db_checkbox.setChecked(state.db and self.db_checkbox.isEnabled())
            self.unwrap_checkbox.setChecked(state.unwrap and self.unwrap_checkbox.isEnabled())
            self.show_data_points_checkbox.setChecked(state.show_data_points)
            self.point_size_mode_combo.setCurrentText(state.point_size_mode)
            self.manual_point_size_spin.setValue(state.manual_point_size)
            for combo, text in ((self.z_combo_2d, state.z_name),
                                (self.x_combo_2d, state.grid_x_name),
                                (self.y_combo_2d, state.grid_y_name),
                                (self.colormap_combo, state.colormap)):
                if text and combo.findText(text) >= 0:
                    combo.setCurrentText(text)
            index = self.transform_combo_2d.findData(state.grid_transform)
            if index >= 0:
                self.transform_combo_2d.setCurrentIndex(index)
            self.auto_range_checkbox.setChecked(state.auto_color)
            self.zmin_spin.setValue(state.color_min)
            self.zmax_spin.setValue(state.color_max)
            self.x_formula_edit.setText(state.x_formula)
            self.y_formula_edit.setText(state.y_formula)
            self.formula_enable_button.setChecked(state.formula_enabled)
            self.plot_controls_stack.setCurrentIndex(state.plot_mode)
            self._show_config_on_panels(state.config)
            self._sync_third_channel_combo()
        finally:
            del blockers
            self._multi_pane_loading = False
        self._refresh_2d_slice_dimensions()
        self._sync_modifier_checkboxes()
        self._configure_axis_transform_controls(sync_derived_y=False)
        self.db_checkbox.blockSignals(True)
        self.unwrap_checkbox.blockSignals(True)
        self.db_checkbox.setChecked(state.db and self.db_checkbox.isEnabled())
        self.unwrap_checkbox.setChecked(state.unwrap and self.unwrap_checkbox.isEnabled())
        self.db_checkbox.blockSignals(False)
        self.unwrap_checkbox.blockSignals(False)
        if hasattr(self, "plot_config_1d"):
            self._sync_db_panels()
        self.manual_point_size_spin.setEnabled(self.point_size_mode_combo.currentText() == "Manual")
        self._refresh_formula_previews()
        self._refresh_formula_availability()

    def _on_data_point_settings_changed(self, *_args) -> None:
        manual = self.point_size_mode_combo.currentText() == "Manual"
        self.manual_point_size_spin.setEnabled(manual)
        if self._multi_pane_loading:
            return
        if not self.multi_pane_splitter.isHidden():
            self._capture_active_pane_state()
            frame = self._pane_frames.get(self._active_pane_id)
            if frame is not None:
                state = self._pane_states[self._active_pane_id]
                frame.plot_1d.set_data_points(
                    state.show_data_points, state.point_size_mode, state.manual_point_size,
                )
            return
        self.plot_widget.set_data_points(
            self.show_data_points_checkbox.isChecked(),
            self.point_size_mode_combo.currentText(), self.manual_point_size_spin.value(),
        )

    @staticmethod
    def _sync_range_half_peak_visuals(manager: MarkManager, overlay: MarkOverlay) -> None:
        for annotation in manager.annotations():
            if annotation.annotation_type == RANGE and annotation.half_peak is None:
                overlay.clear_analysis_result(annotation.object_id)

    def _candidate_from_ref(self, value: dict | None) -> AxisCandidate | None:
        if not value:
            return None
        reference = AxisRef(**value)
        return next((item for item in self._axis_candidates
                     if self._axis_ref_matches(item, reference)), None)

    def _pane_transform_spec(self, state: PaneState) -> TransformSpec:
        base = next((item for item in self.transform_store.list_all()
                     if item.name == state.transform_name), None)
        if base is None:
            base = TransformSpec(name="Magnitude", base="magnitude")
        return TransformSpec(
            name=base.name, base=base.base,
            db=state.db if base.base == "magnitude" else False,
            unwrap=state.unwrap if base.base in ("phase_deg", "phase_rad") else False,
        )

    def _pane_axis_data(self, candidate: AxisCandidate, entry: int,
                        state: PaneState) -> np.ndarray:
        if candidate.domain == "entries":
            return np.asarray(self.cached.get_data(candidate.base_channel, transform="raw")).reshape(-1)
        if candidate.source in ("trace_axis", "point_index"):
            return np.asarray(self.mgr.get_axis_data(candidate)).reshape(-1)
        transform = candidate.transform_key or "raw" if candidate.source == "derived" else "raw"
        if candidate.source == "derived" and candidate.transform_key == "magnitude" and state.db:
            transform = "magnitude_db"
        values = self._entry_from_full_data(
            self.cached.get_data(candidate.base_channel, transform=transform), entry
        )
        if (candidate.source == "derived" and candidate.transform_key in ("phase_deg", "phase_rad")
                and state.unwrap):
            values = unwrap_phase(values, unit="deg" if candidate.transform_key == "phase_deg" else "rad")
        return np.asarray(values)

    def _mark_quantity_name(self, base: str, x_cand: AxisCandidate, y_cand: AxisCandidate,
                            state: PaneState) -> str:
        """The Y quantity a Mark reports: the channel plus the transform that is on screen."""
        if state.formula_enabled and state.y_formula:
            return f"{base} \u2014 Formula"
        if (self._is_transformable_y_candidate(y_cand)
                and not self._is_iq_axis_pair(x_cand, y_cand)):
            return f"{base} \u2014 {self._pane_transform_spec(state).name}"
        return base

    def _pane_plot_arrays(self, x_cand: AxisCandidate, y_cand: AxisCandidate,
                          entry: int, state: PaneState, *, apply_formula: bool = True,
                          apply_config: bool = True):
        config = state.config if apply_config else PlotConfig()
        x_data = self._pane_axis_data(x_cand, entry, state)
        spec = self._pane_transform_spec(state)
        if (self._is_transformable_y_candidate(y_cand)
                and not self._is_iq_axis_pair(x_cand, y_cand)):
            raw = self._entry_from_full_data(
                self.cached.get_data(y_cand.base_channel, transform="raw"), entry
            )
            if config.rotates() and np.iscomplexobj(raw):
                raw = rotate_complex(x_data, raw, config, x_cand.unit, y_cand.base_channel)
            y_data = spec.apply(raw)
            transform = spec.resolve_transform_key()
        else:
            y_data = self._pane_axis_data(y_cand, entry, state)
            transform = (
                "magnitude_db" if y_cand.source == "derived"
                and y_cand.transform_key == "magnitude" and state.db
                else (y_cand.transform_key or "raw")
            )
        if config.operation != "None" or config.smooth > 1:
            x_data, y_data, _label, _suffix = self._apply_1d_config(x_data, y_data, config)
        if apply_formula and state.plot_mode == 0 and state.formula_enabled:
            x_data, y_data = apply_formulas(x_data, y_data, state.x_formula, state.y_formula)
        return x_data, y_data, transform

    def _render_multi_panes(self) -> None:
        if self.multi_pane_splitter.isHidden() or self.experiment is None:
            return
        if not self._restoring_session:
            self._capture_active_pane_state()
        count = self._pane_count(self.pane_layout_combo.currentText())
        was_syncing = self._syncing_pane_view
        self._syncing_pane_view = True
        try:
            for pane_id in range(1, count + 1):
                self._render_pane(pane_id)
        finally:
            self._syncing_pane_view = was_syncing
        self._refresh_mark_ui()
        self._refresh_cut_windows()

    def _render_pane(self, pane_id: int) -> None:
        state, frame = self._pane_states[pane_id], self._pane_frames[pane_id]
        frame.set_mode(state.plot_mode)
        if state.plot_mode == 1:
            if not (state.z_name and state.grid_x_name and state.grid_y_name):
                frame.clear()
                frame.set_title("2D · unavailable")
                return
            try:
                grid = self._build_2d_grid(
                    state.z_name, state.grid_x_name, state.grid_y_name,
                    state.grid_transform, state,
                )
            except Exception as error:
                frame.set_title(f"2D · {error}")
                return
            if (frame.plot_2d._grid is not None and not self._restoring_session
                    and not frame.plot_2d.has_same_axes(grid)):
                state.x_range = state.y_range = None
            if self._value_kind_changed(frame.plot_2d,
                                        self._value_kind(state.z_name, state.grid_transform, state)):
                state.auto_color = True                       # new transform / dB: colours fit the new values
                if pane_id == self._active_pane_id:
                    blocked = self.auto_range_checkbox.blockSignals(True)
                    self.auto_range_checkbox.setChecked(True)
                    self.auto_range_checkbox.blockSignals(blocked)
            frame.plot_2d.plot(
                grid, colormap=state.colormap,
                z_min=None if state.auto_color else state.color_min,
                z_max=None if state.auto_color else state.color_max,
                auto_range=state.x_range is None or state.y_range is None,
            )
            if state.x_range is not None or state.y_range is not None:
                frame.plot_2d.view_box.setRange(
                    xRange=state.x_range, yRange=state.y_range, padding=0,
                )
            context = (self._current_data_key(), state.z_name,
                       state.grid_x_name, state.grid_y_name)
            manager = state.mark_managers[1]
            if manager.context_key != context:
                self._persist_mark_manager(manager, pane_id)
            context_changed = manager.set_2d_context(
                context,
                grid.x_values, grid.y_values, grid.z_values,
                x_name=grid.x_name, y_name=grid.y_name, value_name=grid.z_name,
                x_unit=grid.x_unit, y_unit=grid.y_unit,
                value_unit=self._grid_value_unit(grid),
            )
            if context_changed:
                self._restore_mark_manager(manager, pane_id)
            frame.mark_overlays[1].render(
                manager.marks(), manager.annotations(), manager.selected_id,
                self.show_mark_values_checkbox.isChecked(),
            )
            frame.set_title(f"2D · {state.z_name}")
            return

        x_cand, y_cand = self._candidate_from_ref(state.x_axis), self._candidate_from_ref(state.y_axis)
        if x_cand is None or y_cand is None or not self.mgr.axis_domains_compatible(x_cand, y_cand):
            frame.clear()
            frame.set_title("1D · unavailable axes")
            return
        active = (self.log_entries.current_row() if self.sync_trace_checkbox.isChecked()
                  else state.trace_index)
        state.trace_index = active
        selected = self.trace_selection.visible_selection()
        if (x_cand.domain != "points" or y_cand.domain != "points"
                or not state.config.show_individual):
            selected = (active,)
        traces = {}
        for trace in selected:
            try:
                x_data, y_data, _ = self._pane_plot_arrays(x_cand, y_cand, trace, state)
                traces[trace] = (x_data, y_data)
            except Exception:
                continue
        had_traces = bool(frame.plot_1d._trace_data)
        frame.plot_1d.plot_traces(
            traces, active_trace=active,
            x_label=(f"{x_cand.name} [Formula]" if state.formula_enabled and state.x_formula
                     else f"{x_cand.name} [{x_cand.unit or '-'}]"),
            y_label=(f"{y_cand.name} — Formula" if state.formula_enabled
                     else f"{y_cand.name}"), title=f"{y_cand.name} vs {x_cand.name}",
            trace_labels={trace: f"Trace {trace + 1}" for trace in traces},
            color_mode=self.trace_color_combo.currentText() or SEQUENTIAL,
        )
        if not had_traces or self._restoring_session:
            # Older sessions may already contain the empty viewport. Keep
            # saved zooms that intersect the displayed trace data.
            traces_on_plot = frame.plot_1d._trace_data.values()
            for axis, field in enumerate(("x_range", "y_range")):
                limits = getattr(state, field)
                if limits == (0, 1) and traces_on_plot and not any(
                    values[axis].min() <= limits[1] and values[axis].max() >= limits[0]
                    for values in traces_on_plot
                ):
                    setattr(state, field, None)
        frame.plot_1d.restore_trace_ranges(state.x_range, state.y_range)
        frame.plot_1d.set_data_points(
            state.show_data_points, state.point_size_mode, state.manual_point_size,
        )
        try:
            x_data, y_data, transform = self._pane_plot_arrays(x_cand, y_cand, active, state)
            context = (self._current_data_key(), self._axis_mark_identity(x_cand),
                       self._axis_mark_identity(y_cand), active)
            if state.formula_enabled:
                context += ("formula", state.x_formula, state.y_formula)
            manager = state.mark_managers[0]
            if manager.context_key != context:
                self._persist_mark_manager(manager, pane_id)
            context_changed = manager.set_1d_context(
                context,
                x_data, y_data, x_name=x_cand.name,
                y_name=self._mark_quantity_name(y_cand.name, x_cand, y_cand, state),
                x_unit=None if state.formula_enabled and state.x_formula else x_cand.unit,
                y_unit=(None if state.formula_enabled and state.y_formula
                        else self._transformed_unit(transform, y_cand.unit)),
            )
            if context_changed:
                self._restore_mark_manager(manager, pane_id)
            self._sync_range_half_peak_visuals(manager, frame.mark_overlays[0])
            frame.mark_overlays[0].render(
                manager.marks(), manager.annotations(), manager.selected_id,
                self.show_mark_values_checkbox.isChecked(),
            )
        except Exception:
            pass
        frame.set_title(f"1D · {state.transform_name} · Trace {active + 1}")

    def _on_sync_trace_toggled(self, checked: bool) -> None:
        if checked:
            active = self.log_entries.current_row()
            for state in self._pane_states.values():
                state.trace_index = active
        self._render_multi_panes()

    def _on_pane_view_range_changed(self, pane_id: int, ranges, changed) -> None:
        if self._syncing_pane_view or self.multi_pane_splitter.isHidden():
            return
        state = self._pane_states.get(pane_id)
        if state is None:
            return
        frame = self._pane_frames[pane_id]
        view = frame.plot_1d.plot_widget.getViewBox() if state.plot_mode == 0 else None
        auto_x, auto_y = view.autoRangeEnabled() if view is not None else (False, False)
        if changed[1]:
            state.y_range = None if auto_y else tuple(float(value) for value in ranges[1])
        if changed[0]:
            self._on_pane_x_range_changed(pane_id, *map(float, ranges[0]), automatic=bool(auto_x))
        self.workspace_state_changed.emit()

    def _on_pane_trace_axis_mode_changed(self, pane_id: int, view) -> None:
        if self._syncing_pane_view or self.multi_pane_splitter.isHidden():
            return
        state = self._pane_states[pane_id]
        if state.plot_mode != 0 or not self._pane_frames[pane_id].plot_1d._trace_data:
            return
        auto_x, auto_y = map(bool, view.autoRangeEnabled())
        changed = auto_x != (state.x_range is None), auto_y != (state.y_range is None)
        if any(changed):
            self._on_pane_view_range_changed(pane_id, view.viewRange(), changed)

    def _on_pane_x_range_changed(self, pane_id: int, low: float, high: float, *,
                                 automatic: bool = False, align: bool = False) -> None:
        if self._syncing_pane_view or pane_id not in self._pane_states:
            return
        self._pane_states[pane_id].x_range = None if automatic else (low, high)
        if not self.sync_x_checkbox.isChecked():
            return
        self._syncing_pane_view = True
        try:
            count = self._pane_count(self.pane_layout_combo.currentText())
            source = self._pane_states[pane_id]
            for other_id in range(1, count + 1):
                other = self._pane_states[other_id]
                if other_id == pane_id or source.plot_mode != 0 or other.plot_mode != 0:
                    continue
                if source.x_axis != other.x_axis:
                    continue
                other.x_range = source.x_range
                view = self._pane_frames[other_id].plot_1d.plot_widget.getViewBox()
                if automatic:
                    # Share the switch to Auto. Copying auto-generated bounds in
                    # both directions makes panes with different padding refit continuously.
                    if not view.autoRangeEnabled()[0]:
                        view.enableAutoRange(x=True)
                    if align:
                        view.set_synced_auto_x_range(low, high)
                else:
                    view.setXRange(low, high, padding=0)
        finally:
            self._syncing_pane_view = False

    def _current_mark_mode(self) -> int | None:
        index = self.mode_combo.currentIndex()
        return index if index in self._mark_managers else None

    def _current_mark_manager(self) -> MarkManager | None:
        mode = self._current_mark_mode()
        return self._mark_managers.get(mode) if mode is not None else None

    def _current_mark_tool(self) -> str | None:
        return self._pending_mark_tool

    def _on_mark_tool_changed(self) -> None:
        tool = self.mark_tool_combo.currentData()
        if tool is None:
            self._cancel_mark_placement(reset_selector=False)
            return
        self._cancel_mark_placement(reset_selector=False)
        self._pending_mark_tool = tool
        manager = self._current_mark_manager()
        self.add_mark_button.setEnabled(bool(manager and manager.can_place))
        self.add_mark_button.setChecked(True)

    def _on_add_mark_toggled(self, checked: bool) -> None:
        mode = self._current_mark_mode()
        manager = self._current_mark_manager()
        tool = self._current_mark_tool()
        if checked and (mode is None or manager is None or not manager.can_place):
            self._cancel_mark_placement()
            return
        if checked and tool == POINT_MARK and len(manager.marks()) >= MAX_MARKS:
            self.statusBar().showMessage(f"Maximum of {MAX_MARKS} Marks reached.", 4000)
            self._cancel_mark_placement()
            return
        for plot_mode, overlay in self._mark_overlays.items():
            overlay.set_placement_mode(bool(checked and plot_mode == mode))
        if checked:
            prompt = ("Click Start..." if tool in (RANGE, HORIZONTAL_RANGE)
                      else "Click Corner..." if tool == RECT_RANGE else "Click Plot...")
            self.add_mark_button.setText(prompt)
        else:
            self.add_mark_button.setText("Add")

    def _cancel_mark_placement(self, *, reset_selector: bool = True) -> None:
        self._range_starts.clear()
        for overlay in self._mark_overlays.values():
            overlay.set_placement_mode(False)
        self.add_mark_button.blockSignals(True)
        self.add_mark_button.setChecked(False)
        self.add_mark_button.blockSignals(False)
        self.add_mark_button.setText("Add")
        self._pending_mark_tool = None
        if reset_selector and self.mark_tool_combo.currentIndex() != 0:
            self.mark_tool_combo.blockSignals(True)
            self.mark_tool_combo.setCurrentIndex(0)
            self.mark_tool_combo.blockSignals(False)

    def _place_mark(self, mode: int, x: float, y: float) -> None:
        manager = self._mark_managers[mode]
        tool = self._current_mark_tool()
        if tool is None:
            self._cancel_mark_placement()
            return
        created = None
        if tool in (RANGE, HORIZONTAL_RANGE, RECT_RANGE) and mode not in self._range_starts:
            self._range_starts[mode] = (x, y)
            self._mark_overlays[mode].show_range_preview(
                y if tool == HORIZONTAL_RANGE else x, horizontal=tool == HORIZONTAL_RANGE,
            )
            self.add_mark_button.setText(
                "Click Opposite Corner..." if tool == RECT_RANGE else "Click End..."
            )
            return
        if tool == POINT_MARK:
            created = manager.add_nearest(x, y)
        elif tool == RANGE:
            created = manager.add_range(self._range_starts[mode][0], x)
        elif tool == HORIZONTAL_RANGE:
            created = manager.add_horizontal_range(self._range_starts[mode][1], y)
        elif tool == RECT_RANGE:
            start_x, start_y = self._range_starts[mode]
            created = manager.add_rect_range(start_x, x, start_y, y)
        elif tool == HORIZONTAL_LINE:
            created = manager.add_horizontal_line(y)
        elif tool == VERTICAL_LINE:
            created = manager.add_vertical_line(x)
        elif tool == CROSSHAIR:
            created = manager.add_crosshair(x, y)
        self._cancel_mark_placement()
        if created is None:
            message = (f"Maximum of {MAX_MARKS} Marks reached."
                       if tool == POINT_MARK else "Could not create this tool.")
            self.statusBar().showMessage(message, 4000)
            return
        self._persist_mark_manager(manager)
        self._sync_point_marks(mode)
        self._refresh_mark_ui()
        self._note_data_operation()

    def _on_sync_point_marks_toggled(self, checked: bool) -> None:
        if checked:
            mode = self._current_mark_mode()
            if mode is not None:
                self._sync_point_marks(mode)

    def _sync_point_marks(self, mode: int, persist: bool = True) -> None:
        """Copy the active pane's Point Marks onto the same data points of every other pane."""
        if (not self.sync_point_marks_checkbox.isChecked() or self.multi_pane_splitter.isHidden()):
            return
        source = self._mark_managers.get(mode)
        if source is None:
            return
        marks = source.marks()
        show_values = self.show_mark_values_checkbox.isChecked()
        for pane_id, state in self._pane_states.items():
            frame = self._pane_frames.get(pane_id)
            if pane_id == self._active_pane_id or frame is None or frame.isHidden():
                continue
            target = state.mark_managers.get(mode)
            if target is None or not target.mirror_point_marks(marks):
                continue
            frame.mark_overlays[mode].render(
                target.marks(), target.annotations(), target.selected_id, show_values,
            )
            if persist:
                self._persist_mark_manager(target, pane_id)

    def _note_data_operation(self) -> None:
        """A real operation on the open measurement (counts toward unlocking Personal colours)."""
        if self.experiment is None:
            return
        from app._guard import gate

        gate.note_operation(self.experiment.source_path)

    def _move_mark(self, mode: int, number: int, x: float, y: float) -> None:
        if self._mark_managers[mode].move_nearest(number, x, y) is not None:
            self._clear_analysis_preview()
            self._persist_mark_manager(self._mark_managers[mode])
            self._sync_point_marks(mode)
            self._refresh_mark_ui()

    def _live_move_mark(self, mode: int, number: int, x: float, y: float) -> None:
        manager = self._mark_managers[mode]
        moved = manager.move_nearest(number, x, y)
        if moved is not None:
            self._mark_overlays[mode].update_object(
                moved, self.show_mark_values_checkbox.isChecked()
            )
            self._sync_point_marks(mode, persist=False)
            if mode == self._current_mark_mode():
                self._refresh_mark_readout_only()

    def _move_annotation(
        self, mode: int, object_id: str, x: float, y: float, x2: float,
        y2: float = float("nan"),
    ) -> None:
        manager = self._mark_managers[mode]
        moved = manager.move_annotation(
            object_id,
            x=None if np.isnan(x) else x,
            y=None if np.isnan(y) else y,
            x2=None if np.isnan(x2) else x2,
            y2=None if np.isnan(y2) else y2,
        )
        if moved is not None:
            self._sync_range_half_peak_visuals(manager, self._mark_overlays[mode])
            self._clear_analysis_preview()
            self._sync_annotation_cut_position(mode, moved)
            self._persist_mark_manager(manager)
            self._refresh_mark_ui()

    def _live_move_annotation(
        self, mode: int, object_id: str, x: float, y: float, x2: float,
        y2: float = float("nan"),
    ) -> None:
        manager = self._mark_managers[mode]
        moved = manager.move_annotation(
            object_id,
            x=None if np.isnan(x) else x,
            y=None if np.isnan(y) else y,
            x2=None if np.isnan(x2) else x2,
            y2=None if np.isnan(y2) else y2,
        )
        if moved is not None:
            self._sync_range_half_peak_visuals(manager, self._mark_overlays[mode])
            self._mark_overlays[mode].update_object(
                moved, self.show_mark_values_checkbox.isChecked()
            )
            self._sync_annotation_cut_position(mode, moved)
            if mode == self._current_mark_mode():
                self._refresh_mark_readout_only()

    def _delete_selected_mark(self) -> None:
        manager = self._current_mark_manager()
        if manager is not None and manager.selected_id is not None:
            deleted_id = manager.selected_id
            deleted = manager.object(deleted_id)
            manager.delete_object(deleted_id)
            if getattr(deleted, "annotation_type", None) == RANGE:
                mode = self._current_mark_mode()
                if mode is not None:
                    self._mark_overlays[mode].clear_analysis_result(deleted_id)
            if self._analysis_target_id == deleted_id:
                self._analysis_target_id = None
                self.analysis_result_label.setText("Analysis target was deleted.")
            self._persist_mark_manager(manager)
            if self._current_mark_mode() is not None:
                self._sync_point_marks(self._current_mark_mode())
        self._clear_analysis_preview()
        self._refresh_mark_ui()

    def _clear_marks(self) -> None:
        manager = self._current_mark_manager()
        if manager is not None:
            manager.clear()
            self._persist_mark_manager(manager)
            if self._current_mark_mode() is not None:
                self._sync_point_marks(self._current_mark_mode())
        self._analysis_target_id = None
        self.analysis_result_label.setText("Select a target, then Find.")
        self._clear_analysis_preview()
        self._cancel_mark_placement()
        self._refresh_mark_ui()

    def _clear_all_marks(self) -> None:
        self._range_starts.clear()
        self._analysis_target_id = None
        self._analysis_preview_signature = None
        for manager in self._mark_managers.values():
            manager.clear()
            manager.context_key = None
            manager.mode = None
        for overlay in self._mark_overlays.values():
            overlay.clear()
        self._refresh_mark_ui()

    def _on_mark_table_selection_changed(self) -> None:
        manager = self._current_mark_manager()
        if manager is None:
            return
        row = self.marks_table.currentRow()
        id_item = self.marks_table.item(row, 0) if row >= 0 else None
        object_id = id_item.data(Qt.UserRole) if id_item is not None else None
        manager.select_object(object_id)
        selected = manager.object(object_id) if object_id else None
        if selected is not None and (
            hasattr(selected, "mark_id") or selected.annotation_type == RANGE
        ):
            self._analysis_target_id = selected.object_id
            if hasattr(selected, "mark_id"):
                if self.analysis_region_combo.currentText() == SELECTED_RANGE:
                    self.analysis_region_combo.setCurrentText(AUTO_NEARBY)
            else:
                self.analysis_region_combo.setCurrentText(SELECTED_RANGE)
            self.analysis_result_label.setText("Ready. Press Find to analyze this local region.")
        self._clear_analysis_preview()
        mode = self._current_mark_mode()
        if mode is not None:
            self._mark_overlays[mode].render(
                manager.marks(), manager.annotations(), manager.selected_id,
                self.show_mark_values_checkbox.isChecked(),
            )
        self.delete_mark_button.setEnabled(manager.selected_id is not None)
        self._populate_numeric_editor()
        self._refresh_analysis_target()

    def _on_mark_visibility_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        object_id = item.data(Qt.UserRole)
        manager = self._current_mark_manager()
        if manager is not None and object_id:
            manager.set_visible(object_id, item.checkState() == Qt.Checked)
            self._persist_mark_manager(manager)
            mode = self._current_mark_mode()
            if mode is not None:
                self._sync_point_marks(mode)
            if mode is not None:
                self._mark_overlays[mode].render(
                    manager.marks(), manager.annotations(), manager.selected_id,
                    self.show_mark_values_checkbox.isChecked(),
                )

    @staticmethod
    def _parse_optional_number(field: QLineEdit) -> float | None:
        text = field.text().strip()
        if not text:
            return None
        value = float(text)
        if not np.isfinite(value):
            raise ValueError("Values must be finite numbers")
        return value

    def _apply_numeric_position(self) -> None:
        manager = self._current_mark_manager()
        obj = manager.object(manager.selected_id) if manager and manager.selected_id else None
        if obj is None:
            return
        try:
            x = self._parse_optional_number(self.numeric_x_edit)
            y = self._parse_optional_number(self.numeric_y_edit)
            x2 = self._parse_optional_number(self.numeric_x2_edit)
            y2 = self._parse_optional_number(self.numeric_y2_edit)
            if x is None and y is None and x2 is None and y2 is None:
                self.numeric_error_label.setText("Enter at least one coordinate.")
                return
            if hasattr(obj, "mark_id"):
                updated = manager.position_mark(obj.number, x=x, y=y)
            else:
                updated = manager.position_annotation(obj.object_id, x=x, y=y, x2=x2, y2=y2)
            if updated is not None:
                obj = updated
        except (ValueError, OverflowError):
            self.numeric_error_label.setText("Invalid number or out of valid range.")
            return
        self.numeric_error_label.clear()
        mode = self._current_mark_mode()
        if mode is not None:
            self._sync_range_half_peak_visuals(manager, self._mark_overlays[mode])
            self._sync_annotation_cut_position(mode, obj)
        self._persist_mark_manager(manager)
        if self._current_mark_mode() is not None:
            self._sync_point_marks(self._current_mark_mode())
        self._refresh_mark_ui()

    def _populate_numeric_editor(self) -> None:
        manager = self._current_mark_manager()
        obj = manager.object(manager.selected_id) if manager and manager.selected_id else None
        self.numeric_editor.setVisible(obj is not None)
        self.numeric_apply_button.setEnabled(obj is not None)
        if obj is None:
            for label, field in (
                (self.numeric_x_label, self.numeric_x_edit),
                (self.numeric_y_label, self.numeric_y_edit),
                (self.numeric_x2_label, self.numeric_x2_edit),
                (self.numeric_y2_label, self.numeric_y2_edit),
            ):
                label.hide()
                field.hide()
                field.clear()
            self.numeric_error_label.clear()
            return
        fields = (
            (self.numeric_x_label, self.numeric_x_edit),
            (self.numeric_y_label, self.numeric_y_edit),
            (self.numeric_x2_label, self.numeric_x2_edit),
            (self.numeric_y2_label, self.numeric_y2_edit),
        )
        for label, field in fields:
            label.show()
            field.show()
            field.setEnabled(True)
            field.clear()
        self.numeric_error_label.clear()
        if hasattr(obj, "mark_id"):
            self.numeric_x_label.setText(f"X [{obj.x_unit or '-'}]")
            self.numeric_x_edit.setPlaceholderText(f"Current: {obj.x:.8g}")
            self.numeric_y_label.setText(f"Y [{obj.y_unit or '-'}]")
            self.numeric_y_edit.setPlaceholderText(f"Current: {obj.y:.8g}")
            self.numeric_y_label.setVisible(obj.mode == "2d")
            self.numeric_y_edit.setVisible(obj.mode == "2d")
            self.numeric_x2_label.hide()
            self.numeric_x2_edit.hide()
            self.numeric_y2_label.hide(); self.numeric_y2_edit.hide()
        elif obj.annotation_type == HORIZONTAL_RANGE:
            self.numeric_y_label.setText(f"Y Start [{obj.y_unit or '-'}]")
            self.numeric_y_edit.setPlaceholderText(f"Current: {obj.y:.8g}")
            self.numeric_y2_label.setText(f"Y End [{obj.y_unit or '-'}]")
            self.numeric_y2_edit.setPlaceholderText(f"Current: {obj.y2:.8g}")
            self.numeric_x_label.hide(); self.numeric_x_edit.hide()
            self.numeric_x2_label.hide(); self.numeric_x2_edit.hide()
        elif obj.annotation_type == RECT_RANGE:
            self.numeric_x_label.setText(f"X Start [{obj.x_unit or '-'}]")
            self.numeric_x_edit.setPlaceholderText(f"Current: {obj.x:.8g}")
            self.numeric_x2_label.setText(f"X End [{obj.x_unit or '-'}]")
            self.numeric_x2_edit.setPlaceholderText(f"Current: {obj.x2:.8g}")
            self.numeric_y_label.setText(f"Y Start [{obj.y_unit or '-'}]")
            self.numeric_y_edit.setPlaceholderText(f"Current: {obj.y:.8g}")
            self.numeric_y2_label.setText(f"Y End [{obj.y_unit or '-'}]")
            self.numeric_y2_edit.setPlaceholderText(f"Current: {obj.y2:.8g}")
        elif obj.annotation_type == RANGE:
            self.numeric_x_label.setText(f"Start [{obj.x_unit or '-'}]")
            self.numeric_x_edit.setPlaceholderText(f"Current: {obj.x:.8g}")
            self.numeric_x2_label.setText(f"End [{obj.x_unit or '-'}]")
            self.numeric_x2_edit.setPlaceholderText(f"Current: {obj.x2:.8g}")
            self.numeric_y_label.hide()
            self.numeric_y_edit.hide()
            self.numeric_y2_label.hide(); self.numeric_y2_edit.hide()
        elif obj.annotation_type == HORIZONTAL_LINE:
            self.numeric_y_label.setText(f"Y [{obj.y_unit or '-'}]")
            self.numeric_y_edit.setPlaceholderText(f"Current: {obj.y:.8g}")
            self.numeric_x_label.hide(); self.numeric_x_edit.hide()
            self.numeric_x2_label.hide(); self.numeric_x2_edit.hide()
            self.numeric_y2_label.hide(); self.numeric_y2_edit.hide()
        elif obj.annotation_type == VERTICAL_LINE:
            self.numeric_x_label.setText(f"X [{obj.x_unit or '-'}]")
            self.numeric_x_edit.setPlaceholderText(f"Current: {obj.x:.8g}")
            self.numeric_y_label.hide(); self.numeric_y_edit.hide()
            self.numeric_x2_label.hide(); self.numeric_x2_edit.hide()
            self.numeric_y2_label.hide(); self.numeric_y2_edit.hide()
        else:
            self.numeric_x_label.setText(f"X [{obj.x_unit or '-'}]")
            self.numeric_y_label.setText(f"Y [{obj.y_unit or '-'}]")
            self.numeric_x_edit.setPlaceholderText(f"Current: {obj.x:.8g}")
            self.numeric_y_edit.setPlaceholderText(f"Current: {obj.y:.8g}")
            self.numeric_x2_label.hide(); self.numeric_x2_edit.hide()
            self.numeric_y2_label.hide(); self.numeric_y2_edit.hide()

    def _refresh_mark_readout_only(self) -> None:
        manager = self._current_mark_manager()
        selected = manager.object(manager.selected_id) if manager and manager.selected_id else None
        if selected is None:
            return
        self.selected_mark_details.setText(self._mark_details_text(selected))
        if hasattr(selected, "mark_id") or selected.annotation_type in (
                RANGE, VERTICAL_LINE, CROSSHAIR, RECT_RANGE):
            if getattr(selected, "x", None) is not None:
                self.numeric_x_edit.setPlaceholderText(f"Current: {selected.x:.8g}")
        if getattr(selected, "y", None) is not None:
            self.numeric_y_edit.setPlaceholderText(f"Current: {selected.y:.8g}")
        if getattr(selected, "x2", None) is not None:
            self.numeric_x2_edit.setPlaceholderText(f"Current: {selected.x2:.8g}")
        if getattr(selected, "y2", None) is not None:
            self.numeric_y2_edit.setPlaceholderText(f"Current: {selected.y2:.8g}")

    def _populate_analysis_mark_choices(self, manager: MarkManager | None) -> None:
        combos = (self.analysis_start_mark_combo, self.analysis_end_mark_combo)
        previous = [combo.currentData() for combo in combos]
        marks = manager.marks() if manager and manager.mode == "1d" else []
        for combo, old in zip(combos, previous):
            combo.blockSignals(True)
            combo.clear()
            for mark in marks:
                combo.addItem(mark.display_name, mark.object_id)
            found = combo.findData(old)
            combo.setCurrentIndex(found if found >= 0 else min(combo.count() - 1, 0))
            combo.blockSignals(False)
        if len(marks) > 1 and previous[1] is None:
            self.analysis_end_mark_combo.blockSignals(True)
            self.analysis_end_mark_combo.setCurrentIndex(1)
            self.analysis_end_mark_combo.blockSignals(False)

    def _analysis_target(self):
        manager = self._current_mark_manager()
        return manager.object(self._analysis_target_id) if manager and self._analysis_target_id else None

    def _analysis_ready(self) -> tuple[bool, str]:
        manager = self._current_mark_manager()
        if manager is None or manager.mode != "1d":
            return False, "Target: Select a 1D Point Mark or Range"
        if self._is_iq_plot():
            return False, "Target: Local Analysis is unavailable for IQ trajectories"
        mode = self.analysis_region_combo.currentText()
        operation = self.analysis_operation_combo.currentText()
        if operation == HALF_PEAK and not self._half_peak_supported():
            return False, "Target: Half-Peak requires Magnitude or Magnitude + dB"
        if mode == AROUND_MARK and operation == HALF_PEAK:
            return False, "Target: Half-Peak requires Auto, Range, Between Marks, or Current View"
        target = self._analysis_target()
        if mode in (AUTO_NEARBY, AROUND_MARK):
            if target is None:
                visible_marks = [mark for mark in manager.marks() if mark.visible]
                if len(visible_marks) == 1:
                    target = visible_marks[0]
                    self._analysis_target_id = target.object_id
            valid = target is not None and hasattr(target, "mark_id") and target.visible
            return valid, (f"Target: {target.display_name}" if valid
                           else "Target: select a visible Point Mark")
        if mode == SELECTED_RANGE:
            if target is None:
                visible_ranges = [
                    item for item in manager.annotations()
                    if item.annotation_type == RANGE and item.visible
                ]
                if len(visible_ranges) == 1:
                    target = visible_ranges[0]
                    self._analysis_target_id = target.object_id
            valid = target is not None and getattr(target, "annotation_type", None) == RANGE \
                and target.visible
            return valid, (f"Target: {target.display_name}" if valid
                           else "Target: select a visible Range")
        if mode == BETWEEN_MARKS:
            start_id = self.analysis_start_mark_combo.currentData()
            end_id = self.analysis_end_mark_combo.currentData()
            start = manager.object(start_id) if start_id else None
            end = manager.object(end_id) if end_id else None
            valid = bool(start and end and start_id != end_id and start.visible and end.visible)
            return valid, (f"Target: {start.display_name} to {end.display_name}" if valid
                           else "Target: choose two different visible Marks")
        return True, "Target: current visible X range"

    def _refresh_analysis_target(self) -> None:
        manager = self._current_mark_manager()
        self._populate_analysis_mark_choices(manager)
        mode = self.analysis_region_combo.currentText()
        self.analysis_window_spin.setVisible(mode == AROUND_MARK)
        self.analysis_window_label.setVisible(mode == AROUND_MARK)
        self.analysis_between_widget.setVisible(mode == BETWEEN_MARKS)
        self.analysis_between_label.setVisible(mode == BETWEEN_MARKS)
        ready, target_text = self._analysis_ready()
        self.analysis_target_label.setText(target_text)
        self.analysis_find_button.setEnabled(ready)
        self.analysis_preview_button.setEnabled(ready)
        self.analysis_clear_preview_button.setEnabled(self._analysis_preview_signature is not None)

    def _on_analysis_configuration_changed(self, *_args) -> None:
        self._clear_analysis_preview()
        self._refresh_analysis_target()

    def _clear_analysis_preview(self) -> None:
        self._analysis_preview_signature = None
        for overlay in self._mark_overlays.values():
            overlay.clear_analysis_region()
        if hasattr(self, "analysis_clear_preview_button"):
            self.analysis_clear_preview_button.setEnabled(False)

    def _resolve_analysis_region(self):
        manager = self._current_mark_manager()
        ready, message = self._analysis_ready()
        if not ready or manager is None:
            raise AnalysisError(message.removeprefix("Target: "))
        operation = self.analysis_operation_combo.currentText()
        mode = self.analysis_region_combo.currentText()
        x, y, source_indices = manager.analysis_trace()
        analyzer = LocalAnalyzer(x, y, source_indices)
        target = self._analysis_target()
        destination = None

        if mode == AUTO_NEARBY:
            center = manager.trace_position_for_mark(target.number)
            auto = analyzer.auto_region(center, operation)
            positions = auto.positions
            bounds = auto.x_bounds(x)
            destination = target
            detail = (target.object_id, auto.start_position, auto.end_position,
                      auto.feature_position, auto.max_radius)
        elif mode == AROUND_MARK:
            if operation == HALF_PEAK:
                raise AnalysisError("Half-Peak requires Auto, Range, Between Marks, or Current View.")
            center = manager.trace_position_for_mark(target.number)
            positions = analyzer.point_window_positions(center, self.analysis_window_spin.value())
            destination = target
            bounds = (float(np.min(x[positions])), float(np.max(x[positions]))) if positions.size else (0, 0)
            detail = (target.object_id, center, self.analysis_window_spin.value())
        elif mode == SELECTED_RANGE:
            positions = analyzer.range_positions(target.x, target.x2)
            bounds = tuple(sorted((float(target.x), float(target.x2))))
            detail = (target.object_id, *bounds)
        elif mode == BETWEEN_MARKS:
            start = manager.object(self.analysis_start_mark_combo.currentData())
            end = manager.object(self.analysis_end_mark_combo.currentData())
            bounds = tuple(sorted((float(start.x), float(end.x))))
            positions = analyzer.range_positions(*bounds)
            detail = (start.object_id, end.object_id, *bounds)
        else:
            view = self.plot_widget.plot_widget.getPlotItem().getViewBox().viewRange()[0]
            bounds = tuple(sorted((float(view[0]), float(view[1]))))
            positions = analyzer.range_positions(*bounds)
            selected = manager.object(manager.selected_id) if manager.selected_id else None
            if selected is not None and hasattr(selected, "mark_id") and selected.visible:
                destination = selected
            detail = bounds
        if positions.size == 0:
            raise AnalysisError("No valid data in the selected region.")
        signature = (manager.context_key, mode, operation, detail)
        return analyzer, positions, destination, bounds, signature

    def _preview_analysis_region(self) -> None:
        try:
            _analyzer, _positions, _destination, bounds, signature = self._resolve_analysis_region()
        except AnalysisError as error:
            self.analysis_result_label.setText(str(error))
            return
        self._mark_overlays[0].show_analysis_region(*bounds)
        self._analysis_preview_signature = signature
        self.analysis_clear_preview_button.setEnabled(True)
        self.analysis_result_label.setText(
            f"Preview: {self._format_mark_value(bounds[0], None)} to "
            f"{self._format_mark_value(bounds[1], None)}"
        )

    def _half_peak_supported(self) -> bool:
        y_candidate: AxisCandidate | None = self.y_combo.currentData()
        if y_candidate is None:
            return False
        if y_candidate.source == "derived":
            return y_candidate.transform_key == "magnitude"
        return bool(y_candidate.is_complex and self._current_transform_spec().base == "magnitude")

    def _is_iq_plot(self) -> bool:
        x_candidate: AxisCandidate | None = self.x_combo.currentData()
        y_candidate: AxisCandidate | None = self.y_combo.currentData()
        return self._is_iq_axis_pair(x_candidate, y_candidate)

    @staticmethod
    def _is_iq_axis_pair(
        x_candidate: AxisCandidate | None, y_candidate: AxisCandidate | None,
    ) -> bool:
        return bool(
            x_candidate and y_candidate
            and x_candidate.source == y_candidate.source == "derived"
            and x_candidate.base_channel == y_candidate.base_channel
            and {x_candidate.transform_key, y_candidate.transform_key} == {"real", "imag"}
        )

    def _run_local_analysis(self) -> None:
        manager = self._current_mark_manager()
        operation = self.analysis_operation_combo.currentText()
        mode = self.analysis_region_combo.currentText()
        if operation == HALF_PEAK and not self._half_peak_supported():
            self.analysis_result_label.setText("Half-Peak requires a Magnitude or Magnitude + dB trace.")
            return
        try:
            analyzer, positions, destination, bounds, signature = self._resolve_analysis_region()
            if mode == AUTO_NEARBY and operation == HALF_PEAK \
                    and self._analysis_preview_signature != signature:
                self._mark_overlays[0].show_analysis_region(*bounds)
                self._analysis_preview_signature = signature
                self.analysis_clear_preview_button.setEnabled(True)
                self.analysis_result_label.setText("Review the Auto Region preview, then press Find again.")
                return
            result = analyzer.analyze(operation, positions)
        except AnalysisError as error:
            self.analysis_result_label.setText(str(error))
            return
        if destination is not None:
            result_mark = manager.move_to_trace_position(destination.number, result.position)
        else:
            result_mark = manager.add_at_trace_position(result.position)
            if result_mark is None:
                self.analysis_result_label.setText("No free Point Mark (M1-M10 are occupied).")
                return
        self._clear_analysis_preview()
        self._persist_mark_manager(manager)
        self._refresh_mark_ui()
        lines = [
            f"{operation}: {result_mark.display_name}",
            f"X {self._format_mark_value(result.x, result_mark.x_unit)}",
            f"Y {self._format_mark_value(result.y, result_mark.y_unit)}",
            f"Index {result.sample_index}",
        ]
        if operation in (PEAK, TROUGH):
            lines.append(f"Prominence {result.prominence:.6g}")
        if operation == HALF_PEAK:
            lines.extend((
                f"Extremum {self._format_mark_value(result.x, result_mark.x_unit)}",
                f"Extremum Value {self._format_mark_value(result.y, result_mark.y_unit)}",
                f"Baseline {self._format_mark_value(result.baseline, result_mark.y_unit)}",
                f"Half Level {self._format_mark_value(result.half_level, result_mark.y_unit)}",
                f"Left {self._format_mark_value(result.left_half_x, result_mark.x_unit)}",
                f"Right {self._format_mark_value(result.right_half_x, result_mark.x_unit)}",
                f"Half-Level Width {self._format_mark_value(result.half_level_width, result_mark.x_unit)}",
            ))
            target = self._analysis_target()
            range_id = (target.object_id if mode == SELECTED_RANGE
                        and getattr(target, "annotation_type", None) == RANGE else None)
            if range_id is not None:
                manager.set_range_half_peak(range_id, HalfPeakResult(
                    extremum_x=result.x, extremum_value=result.y,
                    baseline=result.baseline, half_level=result.half_level,
                    left_crossing=result.left_half_x, right_crossing=result.right_half_x,
                    width=result.half_level_width, sample_index=result.sample_index,
                ))
            self._mark_overlays[0].show_half_peak_result(
                result.left_half_x, result.right_half_x, result.half_level, range_id=range_id,
            )
        self.analysis_result_label.setText("\n".join(lines))
    @staticmethod
    def _format_mark_value(value: float, unit: str | None) -> str:
        suffix = f" {unit}" if unit else ""
        return f"{value:.8g}{suffix}"

    def _refresh_mark_ui(self) -> None:
        for mode, manager in self._mark_managers.items():
            overlay = self._mark_overlays.get(mode)
            if overlay is not None:
                overlay.render(
                    manager.marks(), manager.annotations(), manager.selected_id,
                    self.show_mark_values_checkbox.isChecked(),
                )

        manager = self._current_mark_manager()
        supported = manager is not None
        objects = manager.objects() if manager is not None else []
        point_count = len(manager.marks()) if manager is not None else 0
        self.add_mark_button.setEnabled(bool(
            supported and manager.can_place and self._pending_mark_tool is not None
        ))
        self.delete_mark_button.setEnabled(
            bool(supported and manager.selected_id is not None)
        )
        self.clear_marks_button.setEnabled(bool(objects))

        self.marks_table.blockSignals(True)
        self.marks_table.clearSelection()
        self.marks_table.setRowCount(len(objects))
        if not supported:
            self.marks_info_label.setText("Marks are available in 1D and 2D Plot modes")
        else:
            self.marks_info_label.setText(
                f"{len(objects)} objects ({point_count} / {MAX_MARKS} Point Marks)"
            )
        if hasattr(self, "marks_window_button"):
            self.marks_window_button.setText(f"Marks ({len(objects)})" if supported and objects else "Marks")
        for row, obj in enumerate(objects):
            id_item = QTableWidgetItem(obj.display_name)
            id_item.setData(Qt.UserRole, obj.object_id)
            id_item.setFlags(id_item.flags() | Qt.ItemIsUserCheckable)
            id_item.setCheckState(Qt.Checked if obj.visible else Qt.Unchecked)
            self.marks_table.setItem(row, 0, id_item)
            if obj.object_id == manager.selected_id:
                self.marks_table.selectRow(row)
        self.marks_table.blockSignals(False)
        selected = manager.object(manager.selected_id) if manager and manager.selected_id else None
        if selected is None:
            self.selected_mark_details.setText("Select an object to inspect its values.")
        else:
            self.selected_mark_details.setText(self._mark_details_text(selected))
        self._populate_numeric_editor()
        self._refresh_analysis_target()

    @staticmethod
    def _axis_text(name, unit) -> str:
        return f"{name} [{unit}]" if unit else str(name)

    def _mark_details_text(self, obj) -> str:
        x_text, y_text, value_text = self._annotation_table_values(obj)
        axes = (f"Axes: X = {self._axis_text(obj.x_name, obj.x_unit)}; "
                f"Y = {self._axis_text(obj.y_name, obj.y_unit)}")
        if getattr(obj, "mode", None) == "2d" or (
                hasattr(obj, "annotation_type") and obj.value is not None):
            axes += f"; Value = {self._axis_text(obj.value_name, obj.value_unit)}"
        return (f"{obj.display_name}\n{axes}\nX / Start: {x_text}\n"
                f"Y / End: {y_text}\nValue / Delta: {value_text}")

    def _annotation_table_values(self, obj) -> tuple[str, str, str]:
        if hasattr(obj, "mark_id"):
            value = (self._format_mark_value(obj.value, obj.value_unit)
                     if obj.mode == "2d" else "-")
            return (
                self._format_mark_value(obj.x, obj.x_unit),
                self._format_mark_value(obj.y, obj.y_unit),
                value,
            )
        if obj.annotation_type == RANGE:
            return (
                self._format_mark_value(obj.x, obj.x_unit),
                self._format_mark_value(obj.x2, obj.x_unit),
                self._format_mark_value(obj.width, obj.x_unit),
            )
        if obj.annotation_type == HORIZONTAL_RANGE:
            return (
                self._format_mark_value(obj.y, obj.y_unit),
                self._format_mark_value(obj.y2, obj.y_unit),
                self._format_mark_value(obj.height, obj.y_unit),
            )
        if obj.annotation_type == RECT_RANGE:
            return (
                f"{self._format_mark_value(obj.x, obj.x_unit)} to "
                f"{self._format_mark_value(obj.x2, obj.x_unit)}",
                f"{self._format_mark_value(obj.y, obj.y_unit)} to "
                f"{self._format_mark_value(obj.y2, obj.y_unit)}",
                f"W {self._format_mark_value(obj.width, obj.x_unit)}, "
                f"H {self._format_mark_value(obj.height, obj.y_unit)}",
            )
        if obj.annotation_type == HORIZONTAL_LINE:
            return "-", self._format_mark_value(obj.y, obj.y_unit), "-"
        if obj.annotation_type == VERTICAL_LINE:
            return self._format_mark_value(obj.x, obj.x_unit), "-", "-"
        value = (self._format_mark_value(obj.value, obj.value_unit)
                 if obj.value is not None else "-")
        return (
            self._format_mark_value(obj.x, obj.x_unit),
            self._format_mark_value(obj.y, obj.y_unit),
            value,
        )

    def _build_data_table_widget(self) -> QWidget:
        """Phase 9: a simple Index | X | Y table reflecting whatever
        1D-shaped data is currently on screen (1D Plot mode, or the
        N-D Slice Explorer's 1D sub-mode). Deliberately does NOT try
        to show a full 2D heatmap as a table - an 855x501 real sample
        would be ~430,000 rows, impractical for a Qt table and not
        what a 'data table view' is for; 2D data gets a proper matrix
        CSV export instead (Phase 10)."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)

        self.data_table_info_label = QLabel("(no data)")
        layout.addWidget(self.data_table_info_label)

        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Index", "X", "Y"])
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setAlternatingRowColors(True)
        layout.addWidget(table)
        self.data_table = table
        self._pending_table = None
        container.installEventFilter(_ShowFilter(container, self._fill_data_table))

        return container

    def _update_data_table(self, x_values, y_values, *, x_name: str, x_unit: str | None,
                            y_name: str, y_unit: str | None, transform: str) -> None:
        """Populates the modeless Data Table window from any 1D-shaped (x, y)
        pair. Called from the 1D Plot page and the N-D page's 1D
        sub-mode - never from 2D Heatmap mode (see
        _build_data_table_widget's docstring).

        While the table is not visible the arrays are only remembered and the table is
        filled when it is shown; rebuilding up to thousands of cells on every trace
        change made trace switching slow for nothing."""
        self._pending_table = (x_values, y_values, x_name, x_unit, y_name, y_unit, transform)
        if self.data_table_widget.isVisible():
            self._fill_data_table()

    def _fill_data_table(self) -> None:
        pending = getattr(self, "_pending_table", None)
        if pending is None:
            return
        self._pending_table = None
        x_values, y_values, x_name, x_unit, y_name, y_unit, transform = pending
        table_data = build_1d_table(
            x_values, y_values, x_name=x_name, x_unit=x_unit,
            y_name=y_name, y_unit=y_unit, transform=transform,
        )
        self.data_table.setUpdatesEnabled(False)
        self.data_table.setRowCount(len(table_data.rows))
        x_header = f"{table_data.x_name} [{table_data.x_unit or '-'}]"
        y_header = f"{table_data.y_name} [{table_data.y_unit or '-'}]"
        self.data_table.setHorizontalHeaderLabels(["Index", x_header, y_header])

        for row in table_data.rows:
            self.data_table.setItem(row.index, 0, QTableWidgetItem(str(row.index)))
            self.data_table.setItem(row.index, 1, QTableWidgetItem(f"{row.x:.6g}"))
            y_str = f"{row.y:.6g}" if isinstance(row.y, (int, float)) else str(row.y)
            self.data_table.setItem(row.index, 2, QTableWidgetItem(y_str))
        self.data_table.setUpdatesEnabled(True)

        note = ""
        if table_data.truncated:
            note = f"  (showing first {len(table_data.rows)} of {table_data.total_rows} rows)"
        self.data_table_info_label.setText(
            f"{y_header} vs {x_header} \u2014 {len(table_data.rows)} rows{note}"
        )

    def _clear_data_table(self, message: str = "(2D data - switch to 1D Plot mode, "
                                                 "or use a Line Cut, to view a table)") -> None:
        self._pending_table = None
        self.data_table.setRowCount(0)
        self.data_table_info_label.setText(message)

    # ---- file loading -------------------------------------------------------

    def open_file_dialog(self, *_args, parent=None) -> str | None:
        path, _ = QFileDialog.getOpenFileName(
            parent or self, "Open measurement log", "", "Measurement logs (*.hdf5 *.h5 *.nc);;Labber HDF5 (*.hdf5 *.h5);;Lab Control NetCDF (*.nc);;All files (*)"
        )
        if path:
            self.open_file(path)
        return path or None

    def open_file(self, path: str) -> None:
        from app.pet.hooks import research

        research("measurement", path)                 # pet EXP: once per measurement file
        from app.gui.net_fetch import fetch

        if not fetch(self, path):                     # v2.1.6: copy from the network drive first (VPN)
            return
        if not self._confirm_closing_fitting():
            return
        if not MainWindow._analysis_prewarmed:
            QTimer.singleShot(10000, self._prewarm_analysis_modules)
        previous_identity = self.experiment.data_identity if self.experiment is not None else None
        self._flush_display_state(background=True)
        self.metadata_dialog.flush_comment()
        if self._comment_context is not None:
            database_id, relative_path = self._comment_context
            try:
                if Path(database_id, relative_path).resolve() != Path(path).resolve():
                    self._comment_context = None
            except OSError:
                self._comment_context = None
        try:
            experiment = load_experiment(path)
        except HDF5ReadError as e:
            if getattr(e, "transient", False):
                QMessageBox.warning(
                    self, "File temporarily busy",
                    f"{e}\n\nThe file itself is not damaged. A network drive was busy; wait a moment "
                    f"and open it again.")
                return
            QMessageBox.critical(
                self,
                "Cannot open file",
                f"This file could not be parsed as a Labber measurement log:\n\n{e}\n\n"
                f"(Raw HDF5 Explorer Mode fallback is not implemented yet in this phase.)",
            )
            return
        except UnsupportedLabberFormat as e:
            QMessageBox.critical(
                self,
                "Cannot open file",
                f"This file could not be parsed as a Labber measurement log:\n\n{e}\n\n"
                f"(Raw HDF5 Explorer Mode fallback is not implemented yet in this phase.)",
            )
            return
        except Exception as e:  # defensive: never let an unexpected error crash the app silently
            import traceback
            box = QMessageBox(QMessageBox.Icon.Critical, "Unexpected error",
                              f"Failed to open file:\n\n{type(e).__name__}: {e}", parent=self)
            box.setDetailedText(traceback.format_exc())
            box.exec()
            return
        remembered = self.viewer_display_state_store.get(path)     # read before showing records a new one
        self._open_async_2d = True
        try:
            self.show_experiment(experiment, previous_identity)
            self._apply_opening_view(remembered)
        finally:
            self._open_async_2d = False

    def _apply_opening_view(self, state: dict | None) -> None:
        """How a file opens: the way it was left last time (data worked on before), else 2D
        when the measurement has a sweep (1D when it holds a single trace). A session being
        restored, or a named view, is applied afterwards and wins."""
        import os

        if self.experiment is None or self._restoring_session:
            return
        if isinstance(state, dict) and state.get("mode") in ("1d", "2d"):
            try:
                self._restore_display_state(state)
                return
            except Exception:
                pass                                   # an unusable old record: open as new
        if os.environ.get("LABLOGVIEWER_FIRST_OPEN_2D", "1") == "0":
            return                                     # the older behaviour (1D), used by earlier tests
        if self.mode_combo.currentIndex() != 0 or not self._two_d_possible():
            return
        self.mode_combo.setCurrentIndex(1)

    def _two_d_possible(self) -> bool:
        """A 2D heatmap can be built for the current Z / X / Y choice (no warning when not)."""
        try:
            if int(getattr(self.experiment, "total_dimensions", 1) or 1) < 2 or self.cached is None:
                return False
            z_name, x_name, y_name = (self.z_combo_2d.currentText(), self.x_combo_2d.currentText(),
                                      self.y_combo_2d.currentText())
            if not (z_name and x_name and y_name) or x_name == y_name:
                return False
            if self._grid_is_heavy(z_name):
                return len(self.mgr.list_dimensions(z_name)) == 2
            self.cached.get_2d_data(x_name, y_name, z_name, transform=self.transform_combo_2d.currentData() or "raw")
            return True
        except Exception:
            return False

    def show_experiment(self, experiment, previous_identity: str | None = None, *, live: bool = False) -> None:
        """Display an already-built Experiment (a local file or a Network Workspace mirror).
        ``live``: a reload of a file that is still growing (auto refresh)."""
        path = str(experiment.source_path)
        self._grid_job += 1
        self._grid_pending = False
        from app.core import fingerprint

        if not live:                          # a growing file is fingerprinted once it is opened normally
            fingerprint.remember(path, experiment.log_name, experiment.creation_time)   # for moved-file re-linking
        if previous_identity is None and self.experiment is not None:
            previous_identity = self.experiment.data_identity
        # Preserve the old context before replacing it; HDF5 remains read-only.
        self._persist_all_marks()
        # close any previously open experiment before replacing it
        if self.experiment is not None:
            if self._node_antinode_window is not None:
                self._node_antinode_window.close()
                self._node_antinode_window.deleteLater()
                self._node_antinode_window = None
            for window in tuple(self._yig_fitting_windows.values()):
                window.close()
            self._yig_fitting_windows.clear()
            self.experiment.close()

        self.experiment = experiment
        self.node_antinode_action.setEnabled(True)
        self.yig_fitting_action.setEnabled(True)
        self.surface_3d_action.setEnabled(True)
        self.animation_action.setEnabled(True)
        if self._three_d_window is not None:
            self._three_d_window.update_title()
        host = getattr(self, "_three_d_process", None)
        if host is not None and host.is_running():
            host.follow_file(str(experiment.source_path))
        if previous_identity is not None and previous_identity != experiment.data_identity:
            for pane_state in self._pane_states.values():
                pane_state.x_formula = ""
                pane_state.y_formula = ""
                pane_state.formula_enabled = False
                pane_state.config = PlotConfig()
                pane_state.fixed_indices = {}
                pane_state.x_range = pane_state.y_range = None
            with QSignalBlocker(self.x_formula_edit), QSignalBlocker(self.y_formula_edit), \
                    QSignalBlocker(self.formula_enable_button):
                self.x_formula_edit.clear()
                self.y_formula_edit.clear()
                self.formula_enable_button.setChecked(False)
            self._show_config_on_panels(PlotConfig())
            self._refresh_formula_previews()
        self.cached = CachedExperiment(experiment, LRUDataCache())
        self.mgr = ChannelManager(experiment)
        self._overlay_plot_signature = None
        self.plot_widget.clear()
        if previous_identity != experiment.data_identity:
            self.plot_2d_widget.clear()
        self._clear_all_marks()
        for state in self._pane_states.values():
            for manager in state.mark_managers.values():
                manager.clear()
                manager.context_key = None
                manager.mode = None
        for frame in self._pane_frames.values():
            frame.clear()

        self._clear_cut_windows()

        # Populate every control so mode switching remains immediate, but do
        # not eagerly construct all three scientific representations.  The
        # old path loaded 1D, 2D, and N-D arrays before the first paint even
        # though only one mode can be visible.
        self._loading_file = True
        try:
            self._populate_summary()
            self._populate_axis_combos()
            self._populate_view_preset_combo(selected="")
            self._populate_saved_overlay_combo()
            self._populate_z_combo_2d()
            self._populate_z_combo_nd()
        finally:
            self._loading_file = False
        self._on_mode_changed(self.mode_combo.currentIndex())

        self.statusBar().showMessage(f"Loaded: {Path(path).name}  "
                                      f"({experiment.format_variant})")
        if not self._grid_pending:
            self._report_partial_acquisition(self.plot_2d_widget._grid)
        self._active_pane_id = 1
        self._capture_active_pane_state()
        self._pane_states[1].x_range = None
        self._pane_states[1].y_range = None
        for pane_id in tuple(self._pane_states):
            if pane_id != 1:
                self._pane_states[pane_id] = self._default_pane_state(pane_id)
        if not self.multi_pane_splitter.isHidden():
            self._activate_pane(1, capture=False)
            self._render_multi_panes()
        self._refresh_cut_windows()
        self._schedule_display_state_save()
        if not self._restoring_session:
            self.workspace_state_changed.emit()

    # ---- 1D combo population --------------------------------------------------

    def _populate_axis_combos(self) -> None:
        """Build semantic X/Y choices from the current experiment model."""
        self._axis_candidates = self.mgr.list_axis_candidates()
        x_candidates = self.mgr.list_x_axis_candidates()
        y_candidates = self.mgr.list_y_axis_candidates()

        self.x_combo.blockSignals(True)
        self.x_combo.clear()
        self._add_axis_groups(self.x_combo, x_candidates)
        self.x_combo.blockSignals(False)

        self.y_combo.blockSignals(True)
        self.y_combo.clear()
        self._add_axis_groups(self.y_combo, y_candidates)
        self.y_combo.blockSignals(False)

        # sensible default: a vector/complex channel for Y (the most
        # common "what do I want to look at" case) paired with its own
        # trace axis for X, falling back to the first/last candidates
        # if no vector channel is present.
        default_y = next((c for c in self._axis_candidates if c.source == "vector_channel"), None)
        default_x = None
        if default_y is not None:
            default_x = next(
                (c for c in self._axis_candidates
                 if c.source == "trace_axis" and self.mgr.shares_axis(c.base_channel, default_y.base_channel)),
                None,
            )
        if default_x is None and self._axis_candidates:
            default_x = self._axis_candidates[0]
        if default_y is None and self._axis_candidates:
            default_y = self._axis_candidates[-1]

        if default_x is not None:
            self.x_combo.blockSignals(True)
            self.x_combo.setCurrentIndex(self.x_combo.findText(default_x.name))
            self.x_combo.blockSignals(False)
        if default_y is not None:
            self.y_combo.blockSignals(True)
            self.y_combo.setCurrentText(default_y.name)
            self.y_combo.blockSignals(False)

        self._populate_transform_combo()
        self._populate_axis_preset_combo()
        self._populate_log_entries()
        self._on_axis_changed()

    @staticmethod
    def _add_axis_group(combo: QComboBox, title: str,
                        candidates: list[AxisCandidate]) -> None:
        if not candidates:
            return
        combo.addItem(title, userData=None)
        header = combo.model().item(combo.count() - 1)
        header.setEnabled(False)
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        for candidate in candidates:
            combo.addItem(candidate.name, userData=candidate)

    @classmethod
    def _add_axis_groups(cls, combo: QComboBox,
                         candidates: list[AxisCandidate]) -> None:
        physical = [candidate for candidate in candidates
                    if candidate.source in ("step", "trace_axis", "point_index")]
        measurements = [candidate for candidate in candidates
                        if candidate.source in ("log_scalar", "vector_channel")]
        cls._add_axis_group(combo, "Physical", physical)
        cls._add_axis_group(combo, "Measurements", measurements)

        derived_channels: dict[str, list[AxisCandidate]] = {}
        for candidate in candidates:
            if candidate.source == "derived":
                derived_channels.setdefault(candidate.base_channel, []).append(candidate)
        for channel_name, derived in derived_channels.items():
            cls._add_axis_group(combo, f"Derived — {channel_name}", derived)

    def _base_transform_spec(self) -> TransformSpec | None:
        """The transform behind the Transform dropdown: the selected one, or the one a saved preset uses."""
        data = self.transform_combo.currentData()
        if isinstance(data, AxisPreset):
            name = data.transform_name or "Magnitude"
            return self.transform_store.get(name) or self.transform_store.get("Magnitude")
        return data

    def _base_transform_name(self) -> str:
        spec = self._base_transform_spec()
        return spec.name if spec is not None else ""

    def _sync_presets_into_transform_list(self) -> None:
        """Axis presets (IQ and the saved ones) are entries of the Transform list, after the transforms."""
        combo = self.transform_combo
        current = combo.currentText()
        combo.blockSignals(True)
        for index in range(combo.count() - 1, -1, -1):
            if isinstance(combo.itemData(index), AxisPreset) or combo.itemText(index) == "":
                combo.removeItem(index)
        presets = [self.axis_preset_combo.itemData(i) for i in range(self.axis_preset_combo.count())]
        presets = [p for p in presets if isinstance(p, AxisPreset)]
        if presets:
            combo.insertSeparator(combo.count())
            for preset in presets:
                combo.addItem(preset.name, userData=preset)
        index = combo.findText(current)
        if index >= 0:
            combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def _show_preset_in_transform_list(self, name: str | None) -> None:
        index = self.transform_combo.findText(name) if name else -1
        if index >= 0 and isinstance(self.transform_combo.itemData(index), AxisPreset):
            self.transform_combo.blockSignals(True)
            self.transform_combo.setCurrentIndex(index)
            self.transform_combo.blockSignals(False)

    def _show_base_transform_in_list(self) -> None:
        """A preset was shown but the axes changed by hand: show its plain transform instead."""
        if isinstance(self.transform_combo.currentData(), AxisPreset):
            index = self.transform_combo.findText(self._base_transform_name())
            if index >= 0:
                self.transform_combo.blockSignals(True)
                self.transform_combo.setCurrentIndex(index)
                self.transform_combo.blockSignals(False)

    def _populate_transform_combo(self) -> None:
        self.transform_combo.blockSignals(True)
        self.transform_combo.clear()
        for spec in self.transform_store.list_all():
            self.transform_combo.addItem(spec.name, userData=spec)
        # default to Magnitude (dB) - matches the sensible default used
        # by earlier versions, rather than leaving it at index 0 ("Real")
        idx = self.transform_combo.findText("Magnitude")
        if idx >= 0:
            self.transform_combo.setCurrentIndex(idx)
        self.transform_combo.blockSignals(False)
        self._on_transform_changed()
        if idx >= 0:
            self.db_checkbox.setChecked(True)  # overrides the plain-Magnitude
            # default's db=False - dB is the more useful starting view

    def _populate_log_entries(self) -> None:
        self.log_entries.populate(self.mgr)
        n = self.log_entries.total_entries()
        self.entry_spin.blockSignals(True)
        self.entry_spin.setMaximum(max(n, 1))
        self.entry_spin.setEnabled(n > 1)
        self.entry_spin.setValue(self.log_entries.current_row() + 1)
        self.entry_spin.blockSignals(False)
        self._update_trace_display()
        self._refresh_multi_trace_panel()
        self._update_export_action_labels()

    def _on_axis_changed(self) -> None:
        """Fires when X Axis or Y Axis changes. The Transform system
        (spec §5) only applies when Y is a complex/vector channel —
        this is where that coupling is decided, kept minimal and
        one-directional so Axis and Transform stay conceptually
        separate."""
        if self.experiment is None:
            return
        self._show_base_transform_in_list()
        x_cand: AxisCandidate | None = self.x_combo.currentData()
        y_cand: AxisCandidate | None = self.y_combo.currentData()
        if x_cand is not None and x_cand.source != "derived":
            self._plain_x_ref = AxisRef.from_candidate(x_cand)   # where X goes back to after IQ (v1.1.0)
        self._configure_axis_transform_controls(sync_derived_y=True)
        compatible = bool(
            x_cand and y_cand and self.mgr.axis_domains_compatible(x_cand, y_cand)
        )

        self.save_transform_button.setText("Save as Transform...")
        self.save_transform_button.setEnabled(compatible)

        if not self._loading_file:
            self.update_plot()
        self._update_axis_preset_controls()

    def _configure_axis_transform_controls(self, *, sync_derived_y: bool) -> None:
        """Enable only operations meaningful for the selected 1D axes.

        A raw complex Y axis is transformed by the Transform selector; derived
        axes remain transformable but follow the selected representation. The
        IQ real/imaginary pair is the exception: both axes are already occupied
        by the two components of one complex trace.
        """
        x_cand: AxisCandidate | None = self.x_combo.currentData()
        y_cand: AxisCandidate | None = self.y_combo.currentData()
        transformable_y = (
            self._is_transformable_y_candidate(y_cand)
            and not self._is_iq_axis_pair(x_cand, y_cand)
        )
        derived_mode = bool(
            x_cand and y_cand
            and (x_cand.source == "derived" or y_cand.source == "derived")
        )
        if sync_derived_y and y_cand is not None and y_cand.source == "derived":
            self._align_transform_to_derived_axis(y_cand)
            self._sync_modifier_checkboxes()
        elif sync_derived_y and transformable_y and not derived_mode:
            self._sync_modifier_checkboxes()

        spec: TransformSpec | None = self._base_transform_spec()
        keys = {
            candidate.transform_key
            for candidate in (x_cand, y_cand)
            if candidate is not None and candidate.source == "derived"
        }
        db_applicable = "magnitude" in keys or bool(
            transformable_y and spec is not None and spec.base == "magnitude"
        )
        unwrap_applicable = bool(keys & {"phase_deg", "phase_rad"}) or bool(
            transformable_y and spec is not None and spec.base in ("phase_deg", "phase_rad")
        )

        # 2026-12-05: IQ (X = Real, Y = Imaginary) no longer locks Transform: it shows "IQ Transform", and choosing
        # another transform puts the trace back on its own axis (X back to Frequency) — see _on_transform_changed
        iq_pair = self._is_iq_axis_pair(x_cand, y_cand)
        if iq_pair:
            iq_index = self.transform_combo.findText("IQ Transform")
            if iq_index >= 0 and self.transform_combo.currentIndex() != iq_index:
                with QSignalBlocker(self.transform_combo):
                    self.transform_combo.setCurrentIndex(iq_index)
        self.transform_combo.setEnabled(transformable_y or iq_pair)
        self.db_checkbox.setEnabled(db_applicable)
        self.unwrap_checkbox.setEnabled(unwrap_applicable)
        if not db_applicable:
            self.db_checkbox.setChecked(False)
        if not unwrap_applicable:
            self.unwrap_checkbox.setChecked(False)

    def _is_transformable_y_candidate(self, candidate: AxisCandidate | None) -> bool:
        if candidate is None or candidate.domain != "points":
            return False
        if candidate.source not in ("vector_channel", "derived") or self.experiment is None:
            return False
        channel = self.experiment.channels.get(candidate.base_channel)
        return bool(channel and channel.is_complex)

    def _align_transform_to_derived_axis(self, candidate: AxisCandidate) -> None:
        """Keep an explicit derived Y choice and Transform control in sync."""
        key = candidate.transform_key
        spec = next((item for item in self.transform_store.list_all()
                     if item.base == key and not item.db and not item.unwrap), None)
        if spec is None:
            return
        index = self.transform_combo.findText(spec.name)
        if index >= 0 and index != self.transform_combo.currentIndex():
            self.transform_combo.blockSignals(True)
            self.transform_combo.setCurrentIndex(index)
            self.transform_combo.blockSignals(False)

    def _align_derived_axis_to_transform(self) -> None:
        candidate: AxisCandidate | None = self.y_combo.currentData()
        spec: TransformSpec | None = self._base_transform_spec()
        if candidate is None or candidate.source != "derived" or spec is None:
            return
        key = spec.resolve_transform_key()
        if key == "magnitude_db":
            key = "magnitude"
        match = next((item for item in self._axis_candidates
                      if item.source == "derived"
                      and item.base_channel == candidate.base_channel
                      and item.transform_key == key), None)
        if match is None and spec.base == "phase_rad":
            match = next((item for item in self._axis_candidates
                          if item.source == "vector_channel"
                          and item.base_channel == candidate.base_channel), None)
        if match is None:
            return
        index = self._find_axis_ref_index(self.y_combo, AxisRef.from_candidate(match))
        if index >= 0 and index != self.y_combo.currentIndex():
            self.y_combo.blockSignals(True)
            self.y_combo.setCurrentIndex(index)
            self.y_combo.blockSignals(False)

    def _sync_modifier_checkboxes(self) -> None:
        """Keeps dB/Unwrap enabled-state in sync with the currently
        selected TransformSpec's base — dB only ever applies to a
        Magnitude base, Unwrap only ever to a Phase base (spec §7:
        explicit, no double-application)."""
        spec: TransformSpec | None = self._base_transform_spec()
        if spec is None:
            self.db_checkbox.setEnabled(False)
            self.unwrap_checkbox.setEnabled(False)
            return
        is_magnitude = spec.base == "magnitude"
        is_phase = spec.base in ("phase_deg", "phase_rad")
        self.db_checkbox.setEnabled(is_magnitude)
        self.unwrap_checkbox.setEnabled(is_phase)
        self.db_checkbox.blockSignals(True)
        self.db_checkbox.setChecked(spec.db if is_magnitude else False)
        self.db_checkbox.blockSignals(False)
        self.unwrap_checkbox.blockSignals(True)
        self.unwrap_checkbox.setChecked(spec.unwrap if is_phase else False)
        self.unwrap_checkbox.blockSignals(False)
        if hasattr(self, "plot_config_1d"):
            self._sync_db_panels()

    def _on_transform_changed(self) -> None:
        data = self.transform_combo.currentData()
        if isinstance(data, AxisPreset):                     # a preset in the Transform list: apply it
            index = self.axis_preset_combo.findText(data.name)
            if index >= 0:
                if index == self.axis_preset_combo.currentIndex():
                    self._on_axis_preset_changed()
                else:
                    self.axis_preset_combo.setCurrentIndex(index)
            self._update_axis_preset_controls()
            return
        if self.axis_preset_combo.currentIndex() > 0 and not getattr(self, "_applying_preset", False):
            # leaving a preset for a plain transform
            chosen = self.transform_combo.currentText()
            self.axis_preset_combo.blockSignals(True)
            self.axis_preset_combo.setCurrentIndex(0)
            self.axis_preset_combo.blockSignals(False)
            self._restore_normal_transform_state()
            index = self.transform_combo.findText(chosen)
            if index >= 0:
                self.transform_combo.blockSignals(True)
                self.transform_combo.setCurrentIndex(index)
                self.transform_combo.blockSignals(False)
            self._update_axis_preset_controls()
        self._align_derived_axis_to_transform()
        self._restore_x_after_component_axis()
        self._sync_modifier_checkboxes()
        if self.experiment is not None:
            self._configure_axis_transform_controls(sync_derived_y=False)
        if not self._loading_file:
            self.update_plot()

    def _restore_x_after_component_axis(self) -> None:
        """v1.1.0: a transform plots the trace against its sweep axis, not against one of its own components.

        IQ (also when chosen by hand: X = Real, Y = Imaginary) puts a component of the complex trace on X. When
        another transform is chosen, X goes back to the axis it had before (normally Frequency), or to the trace's
        own axis, or to the point number.
        """
        x_cand: AxisCandidate | None = self.x_combo.currentData()
        y_cand: AxisCandidate | None = self.y_combo.currentData()
        if x_cand is None or y_cand is None or x_cand.source != "derived":
            return
        if self._is_iq_axis_pair(x_cand, y_cand):
            return                                           # IQ itself keeps its two components
        if y_cand.base_channel and x_cand.base_channel != y_cand.base_channel:
            return                                           # a different channel on X is the user's choice
        index = -1
        remembered = getattr(self, "_plain_x_ref", None)
        if remembered is not None:
            index = self._find_axis_ref_index(self.x_combo, remembered)
        if index < 0:
            channel = y_cand.base_channel
            trace_axis = next((candidate for candidate in self._axis_candidates
                               if candidate.source == "trace_axis" and channel
                               and self.mgr.shares_axis(candidate.base_channel, channel)), None)
            if trace_axis is not None:
                index = self._find_axis_ref_index(self.x_combo, AxisRef.from_candidate(trace_axis))
        if index < 0:
            index = next((i for i in range(self.x_combo.count())
                          if str(self.x_combo.itemText(i)).startswith("# Number of Point")), -1)
        if index >= 0 and index != self.x_combo.currentIndex():
            self.x_combo.blockSignals(True)
            self.x_combo.setCurrentIndex(index)
            self.x_combo.blockSignals(False)

    def _current_transform_spec(self) -> TransformSpec:
        """The EFFECTIVE transform for plotting right now: the
        selected base TransformSpec, with dB/Unwrap overridden by the
        checkboxes' live state (which may differ from what a saved
        preset originally had, until the user explicitly re-saves)."""
        base_spec: TransformSpec | None = self._base_transform_spec()
        if base_spec is None:
            return TransformSpec(name="Magnitude", base="magnitude")
        return TransformSpec(
            name=base_spec.name,
            base=base_spec.base,
            db=self.db_checkbox.isChecked() if base_spec.base == "magnitude" else False,
            unwrap=self.unwrap_checkbox.isChecked() if base_spec.base in ("phase_deg", "phase_rad") else False,
        )

    def _on_save_transform_clicked(self) -> None:
        x_cand: AxisCandidate | None = self.x_combo.currentData()
        y_cand: AxisCandidate | None = self.y_combo.currentData()
        if x_cand and y_cand:
            self._save_axis_preset(x_cand, y_cand)

    def _current_data_key(self) -> str | None:
        if self.experiment is None:
            return None
        return self.experiment.data_identity

    def _legacy_mark_context(self, context: tuple) -> tuple | None:
        """Return the pre-v0.12H raw-path context when it differs from identity."""
        if self.experiment is None or not context:
            return None
        raw_source = str(self.experiment.source_path)
        if context[0] == raw_source:
            return None
        return (raw_source, *context[1:])

    def _mark_pane_id(self, manager: MarkManager) -> int:
        for pane_id, state in self._pane_states.items():
            if manager in state.mark_managers.values():
                return pane_id
        return 1

    def _persist_mark_manager(self, manager: MarkManager, pane_id: int | None = None) -> None:
        data_key = self._current_data_key()
        if data_key is None or manager.context_key is None or manager.mode is None:
            return
        pane = self._mark_pane_id(manager) if pane_id is None else pane_id
        state = manager.persistence_state()
        if not state.get("marks") and not state.get("annotations") \
                and self.mark_store.get(data_key, pane, manager.context_key) is None:
            # Nothing to remember and nothing stored: do not add an empty record for every
            # trace that is merely looked at (it made marks.json grow without limit).
            return
        self.mark_store.save(data_key, pane, manager.context_key, state)

    def _restore_mark_manager(self, manager: MarkManager, pane_id: int) -> None:
        data_key = self._current_data_key()
        if data_key is None or manager.context_key is None:
            return
        state = self.mark_store.get(data_key, pane_id, manager.context_key)
        legacy_context = None
        if state is None:
            legacy_context = self._legacy_mark_context(manager.context_key)
            if legacy_context is not None:
                state = self.mark_store.get(data_key, pane_id, legacy_context)
        restored = manager.restore_persistence_state(state)
        if restored and legacy_context is not None:
            # Keep legacy records readable while future restores use the stable key.
            self.mark_store.save(data_key, pane_id, manager.context_key, manager.persistence_state())

    def _persist_all_marks(self) -> None:
        seen: set[int] = set()
        for pane_id, state in self._pane_states.items():
            for manager in state.mark_managers.values():
                if id(manager) not in seen:
                    self._persist_mark_manager(manager, pane_id)
                    seen.add(id(manager))
        for manager in self._mark_managers.values():
            if id(manager) not in seen:
                self._persist_mark_manager(manager)
                seen.add(id(manager))

    def _built_in_iq_preset(self) -> AxisPreset | None:
        imaginary = next(
            (c for c in self._axis_candidates
             if c.source == "derived" and c.transform_key == "imag"), None
        )
        if imaginary is None:
            return None
        real = next(
            (c for c in self._axis_candidates
             if c.source == "derived" and c.transform_key == "real"
             and c.base_channel == imaginary.base_channel
             and c.domain == imaginary.domain), None
        )
        if real is None:
            return None
        return AxisPreset(
            "IQ Transform", AxisRef.from_candidate(imaginary), AxisRef.from_candidate(real)
        )

    def _populate_axis_preset_combo(self) -> None:
        current = self.axis_preset_combo.currentText()
        self.axis_preset_combo.blockSignals(True)
        self.axis_preset_combo.clear()
        self.axis_preset_combo.addItem("Select...", userData=None)
        iq_preset = self._built_in_iq_preset()
        if iq_preset is not None:
            self.axis_preset_combo.addItem(iq_preset.name, userData=iq_preset)
        for preset in self._available_axis_presets():
            self.axis_preset_combo.addItem(preset.name, userData=preset)
        index = self.axis_preset_combo.findText(current)
        self.axis_preset_combo.setCurrentIndex(index if index >= 0 else 0)
        self.axis_preset_combo.blockSignals(False)
        self._sync_presets_into_transform_list()
        self._update_axis_preset_controls()

    def _save_axis_preset(self, x_cand: AxisCandidate, y_cand: AxisCandidate) -> None:
        name, ok = QInputDialog.getText(self, "Save Axis Preset", "Name for this axis preset:")
        if not ok or not name.strip():
            return
        name = name.strip()
        if self.experiment is None:
            return
        if name == "IQ Transform" or self._axis_preset_scope(name)[0]:
            QMessageBox.warning(self, "Preset name in use", "Choose a different Axis Preset name.")
            return
        preset = self._axis_preset_from_current(name, x_cand, y_cand)
        try:
            self.axis_preset_store.save(preset, None)        # this computer: every file can use it
        except Exception as error:
            QMessageBox.warning(self, "Cannot Save Axis Preset", str(error))
            return
        self._populate_axis_preset_combo()
        index = self.axis_preset_combo.findText(preset.name)
        if index >= 0:
            self.axis_preset_combo.setCurrentIndex(index)

    def _axis_preset_from_current(self, name: str, x_cand: AxisCandidate,
                                  y_cand: AxisCandidate) -> AxisPreset:
        keys = {x_cand.transform_key, y_cand.transform_key}
        spec = self._current_transform_spec()
        # A Real / Imaginary pair (either order) is a polar plot of the trace itself: no transform
        # belongs to it, and storing one would turn Y back into Magnitude when the preset is applied.
        transformable = (self._is_transformable_y_candidate(y_cand)
                         and not self._is_iq_axis_pair(x_cand, y_cand))
        return AxisPreset(
            name=name,
            x_axis=AxisRef.from_candidate(x_cand),
            y_axis=AxisRef.from_candidate(y_cand),
            transform_name=spec.name if transformable else None,
            db=self.db_checkbox.isChecked()
            if ("magnitude" in keys or (transformable and spec.base == "magnitude")) else False,
            unwrap=self.unwrap_checkbox.isChecked()
            if (keys & {"phase_deg", "phase_rad"}
                or (transformable and spec.base in {"phase_deg", "phase_rad"})) else False,
        )

    def _available_axis_presets(self) -> list[AxisPreset]:
        """The presets saved on this computer, then this file's own presets from earlier versions."""
        shared = self.axis_preset_store.list_all(None)
        names = {preset.name for preset in shared}
        data_key = self._current_data_key()
        own = [preset for preset in self.axis_preset_store.list_all(data_key)
               if preset.name not in names] if data_key is not None else []
        return shared + own

    def _axis_preset_scope(self, name: str) -> tuple[bool, str | None]:
        """(found, namespace) of a saved preset: None is this computer, a data key is one file (older versions)."""
        if self.axis_preset_store.contains(name, None):
            return True, None
        data_key = self._current_data_key()
        if data_key is not None and self.axis_preset_store.contains(name, data_key):
            return True, data_key
        return False, None

    def _selected_custom_axis_preset(self) -> AxisPreset | None:
        preset = self.axis_preset_combo.currentData()
        if (self.experiment is None or not isinstance(preset, AxisPreset)
                or preset.name == "IQ Transform"):
            return None
        found, scope = self._axis_preset_scope(preset.name)
        return self.axis_preset_store.get(preset.name, scope) if found else None

    def _update_axis_preset_controls(self, *_args) -> None:
        enabled = self._selected_custom_axis_preset() is not None
        for button in getattr(self, "axis_preset_management_buttons", ()):
            button.setEnabled(enabled)

    def _update_axis_preset(self) -> None:
        preset = self._selected_custom_axis_preset()
        x_cand, y_cand = self.x_combo.currentData(), self.y_combo.currentData()
        if preset is None or x_cand is None or y_cand is None:
            return
        data_key = self._axis_preset_scope(preset.name)[1]
        updated = self._axis_preset_from_current(preset.name, x_cand, y_cand)
        try:
            saved = self.axis_preset_store.update(preset.name, updated, data_key)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Update Axis Preset", str(error))
            return
        if saved:
            self._populate_axis_preset_combo()
            self.axis_preset_combo.setCurrentText(preset.name)
            self.statusBar().showMessage(f"Axis Preset '{preset.name}' updated.", 4000)

    def _rename_axis_preset(self) -> None:
        preset = self._selected_custom_axis_preset()
        if preset is None:
            return
        data_key = self._axis_preset_scope(preset.name)[1]
        new_name, accepted = QInputDialog.getText(
            self, "Rename Axis Preset", "New name:",
            QLineEdit.EchoMode.Normal, preset.name,
        )
        new_name = new_name.strip()
        if not accepted or not new_name:
            return
        if new_name != preset.name and self._axis_preset_scope(new_name)[0]:
            QMessageBox.warning(self, "Preset name in use", "Choose a different Axis Preset name.")
            return
        if new_name == "IQ Transform":
            QMessageBox.warning(
                self, "Cannot Rename Axis Preset",
                "'IQ Transform' is reserved for the built-in preset.",
            )
            return
        try:
            renamed = self.axis_preset_store.rename(preset.name, new_name, data_key)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Rename Axis Preset", str(error))
            return
        if renamed:
            self._populate_axis_preset_combo()
            self.axis_preset_combo.setCurrentText(new_name)

    def _delete_axis_preset(self) -> None:
        preset = self._selected_custom_axis_preset()
        if preset is None:
            return
        data_key = self._axis_preset_scope(preset.name)[1]
        answer = QMessageBox.question(
            self, "Delete Axis Preset", f"Delete '{preset.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            deleted = self.axis_preset_store.delete(preset.name, data_key)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Delete Axis Preset", str(error))
            return
        if deleted:
            self._populate_axis_preset_combo()
            self.axis_preset_combo.setCurrentIndex(0)
            self.statusBar().showMessage(f"Axis Preset '{preset.name}' deleted.", 4000)

    @staticmethod
    def _axis_ref_matches(candidate: AxisCandidate, reference: AxisRef) -> bool:
        return (
            candidate.name == reference.name
            and candidate.source == reference.source
            and candidate.base_channel == reference.base_channel
            and candidate.transform_key == reference.transform_key
        )

    _TRACE_SOURCES = ("derived", "vector_channel", "trace_axis", "point_index")

    def _axis_preset_channel_map(self, preset: AxisPreset) -> dict[str, str]:
        """A preset saved on another file names its trace channel (e.g. VNA - S21). When this file does not have
        it, the preset is used on this file's trace channel instead: the one now on Y, else the first one."""
        present = [candidate.base_channel for candidate in self._axis_candidates
                   if candidate.source == "vector_channel"]
        if not present:
            return {}
        current = self.y_combo.currentData()
        order = ([current.base_channel] if current is not None and current.base_channel in present else []) \
            + [name for name in present if current is None or name != current.base_channel]
        mapping: dict[str, str] = {}
        for reference in (preset.x_axis, preset.y_axis):
            channel = reference.base_channel
            if reference.source not in self._TRACE_SOURCES or channel in present or channel in mapping:
                continue
            if reference.source in ("trace_axis", "point_index") and any(
                    self._find_axis_ref_index(combo, reference) >= 0 for combo in (self.x_combo, self.y_combo)):
                continue
            unused = [name for name in order if name not in mapping.values()]
            mapping[channel] = (unused or order)[0]
        return mapping

    def _resolve_axis_ref_index(self, combo: QComboBox, reference: AxisRef,
                                channel_map: dict[str, str]) -> int:
        index = self._find_axis_ref_index(combo, reference)
        if index >= 0 or reference.source not in self._TRACE_SOURCES:
            return index
        channel = channel_map.get(reference.base_channel, reference.base_channel)
        fallback = -1
        for index in range(combo.count()):
            candidate = combo.itemData(index)
            if candidate is None or candidate.source != reference.source:
                continue
            if reference.source in ("derived", "vector_channel"):
                if candidate.base_channel == channel and candidate.transform_key == reference.transform_key:
                    return index
            elif self.mgr.shares_axis(candidate.base_channel, channel):
                return index
            elif reference.source == "point_index" and fallback < 0:
                fallback = index
        return fallback

    def _find_axis_ref_index(self, combo: QComboBox, reference: AxisRef) -> int:
        for index in range(combo.count()):
            candidate = combo.itemData(index)
            if candidate is not None and self._axis_ref_matches(candidate, reference):
                return index
        return -1

    def _on_axis_preset_changed(self) -> None:
        self._applying_preset = True                         # its own transform change is not "leaving" it
        try:
            self._apply_selected_axis_preset()
        finally:
            self._applying_preset = False
        self._update_axis_preset_controls()

    def _apply_selected_axis_preset(self) -> None:
        preset: AxisPreset | None = self.axis_preset_combo.currentData()
        if self.experiment is None:
            return
        if preset is None:
            self._restore_normal_transform_state()
            return
        if preset.name == "IQ Transform" and not self._is_iq_plot():
            self._normal_transform_state = {
                "x": self._axis_ref_dict(self.x_combo.currentData()),
                "y": self._axis_ref_dict(self.y_combo.currentData()),
                "transform": self._base_transform_name(),
                "db": self.db_checkbox.isChecked(),
                "unwrap": self.unwrap_checkbox.isChecked(),
            }
        channel_map = self._axis_preset_channel_map(preset)
        x_index = self._resolve_axis_ref_index(self.x_combo, preset.x_axis, channel_map)
        y_index = self._resolve_axis_ref_index(self.y_combo, preset.y_axis, channel_map)
        if x_index < 0 or y_index < 0:
            QMessageBox.warning(
                self, "Axis preset unavailable",
                f"'{preset.name}' uses a channel or axis that is not present in this file.",
            )
            return
        self.x_combo.blockSignals(True)
        self.y_combo.blockSignals(True)
        self.x_combo.setCurrentIndex(x_index)
        self.y_combo.setCurrentIndex(y_index)
        self.x_combo.blockSignals(False)
        self.y_combo.blockSignals(False)
        self._on_axis_changed()
        polar = self._is_iq_axis_pair(self.x_combo.currentData(), self.y_combo.currentData())
        if preset.transform_name and not polar:          # presets saved before 1.1.0 kept "Magnitude" here
            transform_index = self.transform_combo.findText(preset.transform_name)
            if transform_index >= 0:
                self.transform_combo.setCurrentIndex(transform_index)
                self._on_transform_changed()
        self.db_checkbox.setChecked(preset.db and self.db_checkbox.isEnabled())
        self.unwrap_checkbox.setChecked(preset.unwrap and self.unwrap_checkbox.isEnabled())
        self._show_preset_in_transform_list(preset.name)
        self._update_axis_preset_controls()
        self.update_plot()
        if channel_map:
            self.statusBar().showMessage(
                f"Axis Preset '{preset.name}' applied to {', '.join(sorted(set(channel_map.values())))}.", 5000)

    def _restore_normal_transform_state(self) -> None:
        state = self._normal_transform_state
        if state is None and not self._is_iq_plot():
            return
        if state is not None:
            x_ref = AxisRef(**state["x"]) if state.get("x") else None
            y_ref = AxisRef(**state["y"]) if state.get("y") else None
            x_index = self._find_axis_ref_index(self.x_combo, x_ref) if x_ref else -1
            y_index = self._find_axis_ref_index(self.y_combo, y_ref) if y_ref else -1
        else:
            y_candidate = next(
                (candidate for candidate in self._axis_candidates
                 if candidate.source == "vector_channel"), None
            )
            x_candidate = next(
                (candidate for candidate in self._axis_candidates
                 if y_candidate and candidate.source == "trace_axis"
                 and self.mgr.shares_axis(candidate.base_channel, y_candidate.base_channel)), None
            )
            x_index = self.x_combo.findText(x_candidate.name) if x_candidate else -1
            y_index = self.y_combo.findText(y_candidate.name) if y_candidate else -1
        if x_index < 0 or y_index < 0:
            return
        self.x_combo.blockSignals(True)
        self.y_combo.blockSignals(True)
        self.x_combo.setCurrentIndex(x_index)
        self.y_combo.setCurrentIndex(y_index)
        self.x_combo.blockSignals(False)
        self.y_combo.blockSignals(False)
        self._on_axis_changed()
        transform_name = state.get("transform", "Magnitude") if state else "Magnitude"
        transform_index = self.transform_combo.findText(transform_name)
        if transform_index >= 0:
            self.transform_combo.setCurrentIndex(transform_index)
            self._on_transform_changed()
        self.db_checkbox.setChecked(bool(state.get("db", True)) if state else True)
        self.unwrap_checkbox.setChecked(bool(state.get("unwrap", False)) if state else False)
        self._normal_transform_state = None
        self.update_plot()

    # ---- Trace / Log Entries / Sweep (single source of truth) ----------------

    def _on_log_entry_selected(self, row: int) -> None:
        self.entry_spin.blockSignals(True)
        self.entry_spin.setValue(row + 1)
        self.entry_spin.blockSignals(False)
        self._update_trace_display()

    def _on_trace_selection_changed(self) -> None:
        """1.0.1: while traces are being stepped through quickly (arrow keys held down, scrolling the list) and a
        redraw takes a while, only the last trace is drawn — the key presses no longer queue up behind redraws."""
        from time import perf_counter

        self._update_trace_display()
        now = perf_counter()
        rapid = now - getattr(self, "_last_trace_change", 0.0) < 0.3 and getattr(self, "_last_trace_redraw_s", 0.0) > 0.03
        self._last_trace_change = now
        if rapid:
            timer = getattr(self, "_trace_redraw_timer", None)
            if timer is None:
                timer = self._trace_redraw_timer = QTimer(self)
                timer.setSingleShot(True)
                timer.setInterval(10)
                timer.timeout.connect(self._redraw_after_trace_change)
            timer.start()
            return
        self._redraw_after_trace_change()

    def _redraw_after_trace_change(self) -> None:
        from time import perf_counter

        started = perf_counter()
        self._refresh_multi_trace_panel()
        if not self.multi_pane_splitter.isHidden():
            if self.sync_trace_checkbox.isChecked():
                active = self.log_entries.current_row()
                for state in self._pane_states.values():
                    state.trace_index = active
            else:
                self._pane_states[self._active_pane_id].trace_index = self.log_entries.current_row()
            self._render_multi_panes()
        else:
            self.update_plot(preserve_view=True)
        self._last_trace_redraw_s = perf_counter() - started

    def _on_trace_color_changed(self, _mode: str) -> None:
        self._preserve_overlay_view_once = True
        if not self.multi_pane_splitter.isHidden():
            self._render_multi_panes()
        else:
            self.update_plot()

    def _on_sweep_spin_changed(self, value: int) -> None:
        """Sweep is a quick-jump INTO the same single source of truth
        (LogEntriesWidget's selected row) — not a second, independent
        trace-index variable (spec §9's explicit requirement)."""
        self._select_sweep(value - 1, QApplication.keyboardModifiers())     # the box counts from 1

    def _select_sweep(self, value: int, modifiers=Qt.NoModifier) -> None:
        if self.log_entries.check_mode and not modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.MetaModifier):
            self.log_entries.jump_to(value)                # ticked traces stay; the typed one joins them
            return
        self.log_entries.select_row(value, modifiers)

    def _update_trace_display(self) -> None:
        total = self.log_entries.total_entries()
        if total <= 0:
            self.trace_display_label.setText("Trace \u2014")
            return
        current = self.log_entries.current_row() + 1
        count = self.trace_selection.selected_count
        suffix = f" \u00b7 {count} selected" if count > 1 else ""
        self.trace_display_label.setText(f"Trace {current} / {total}{suffix}")
        if count > 1:
            self.overlay_status_label.setText(
                f"Overlay active · {count} traces\nActive: Trace {current}"
            )
        else:
            self.overlay_status_label.setText("Single Trace")

    def _refresh_multi_trace_panel(self) -> None:
        if not hasattr(self, "multi_trace_tree"):
            return
        selected = self.trace_selection.ordered_selection()
        visible = self.trace_selection.visible_selection()
        listed = tuple(range(self.log_entries.row_count())) if self._trace_manager_requested else selected
        self.multi_trace_panel.setVisible(self._trace_manager_requested or len(selected) > 1)
        self._updating_multi_trace_panel = True
        existing = tuple(
            self.multi_trace_tree.topLevelItem(row).data(3, Qt.UserRole)
            for row in range(self.multi_trace_tree.topLevelItemCount())
        )
        # ResizeToContents re-measures every row on each item change, which made
        # large Trace Managers quadratic. Suspend it for the bulk update; the
        # modes are restored below, which measures the columns once.
        header = self.multi_trace_tree.header()
        for column in (0, 1, 2):
            header.setSectionResizeMode(column, QHeaderView.Fixed)
        if existing != listed:
            self.multi_trace_tree.clear()
            self._multi_trace_row_states = {}
            items = []
            for trace in listed:
                item = QTreeWidgetItem(["", "", "", f"#{trace + 1}"])
                item.setData(3, Qt.UserRole, trace)
                for column in (0, 1, 2):
                    item.setTextAlignment(column, Qt.AlignCenter)
                items.append(item)
            self.multi_trace_tree.addTopLevelItems(items)
        row_states = getattr(self, "_multi_trace_row_states", {})
        self._multi_trace_row_states = row_states
        for row, trace in enumerate(listed):
            trace_visible = self.trace_selection.is_visible(trace)
            state = (
                trace_visible,
                trace == self.trace_selection.active_trace,
                trace == self.trace_selection.reference_trace,
            )
            if row_states.get(trace) == state:
                continue
            row_states[trace] = state
            item = self.multi_trace_tree.topLevelItem(row)
            item.setIcon(0, icon("show" if trace_visible else "hide"))
            item.setToolTip(0, "Visible · click to hide" if trace_visible else "Hidden · click to show")
            item.setText(1, "●" if state[1] else "○")
            item.setText(2, "★" if state[2] else "☆")
        self._updating_multi_trace_panel = False
        self.overlay_status_label.setText(
            f"{len(selected)} selected · {len(visible)} visible"
            + (f"\nActive: Trace {self.trace_selection.active_trace + 1}"
               if self.trace_selection.active_trace is not None else "")
        )
        self.clear_reference_button.setEnabled(self.trace_selection.reference_trace is not None)
        current = self.multi_trace_tree.currentItem()
        current_trace = current.data(3, Qt.UserRole) if current is not None else None
        self.remove_trace_button.setEnabled(
            self.trace_selection.selected_count > 1 and self.trace_selection.is_selected(current_trace)
        )
        self.multi_trace_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.multi_trace_tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.multi_trace_tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.multi_trace_tree.header().setSectionResizeMode(3, QHeaderView.Stretch)

    def _toggle_trace_visibility(self, item: QTreeWidgetItem) -> None:
        trace = item.data(3, Qt.UserRole)
        visible = not self.trace_selection.is_visible(trace)
        if not self.trace_selection.is_selected(trace):
            self.log_entries.select_row(trace, Qt.ControlModifier)
            self.trace_selection.set_visible(trace, visible)
            self._refresh_multi_trace_panel()
            return
        self.trace_selection.set_visible(trace, visible)
        self._refresh_multi_trace_panel()
        self._preserve_overlay_view_once = True
        self.update_plot()

    def _on_multi_trace_item_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        trace = item.data(3, Qt.UserRole)
        if column == 0:
            self._toggle_trace_visibility(item)
        elif column == 1:
            if not self.trace_selection.is_selected(trace):
                self.log_entries.select_row(trace, Qt.ControlModifier)
            self.log_entries.set_active(trace)
        elif column == 2:
            if not self.trace_selection.is_selected(trace):
                self.log_entries.select_row(trace, Qt.ControlModifier)
            self.trace_selection.set_reference(
                None if self.trace_selection.reference_trace == trace else trace
            )
            self._refresh_multi_trace_panel()
        elif column == 3 and not self.trace_selection.is_selected(trace):
            self.log_entries.select_row(trace, Qt.ControlModifier)

    def _clear_reference_trace(self) -> None:
        self.trace_selection.set_reference(None)
        self._refresh_multi_trace_panel()

    def _remove_trace_from_manager(self) -> None:
        item = self.multi_trace_tree.currentItem()
        trace = item.data(3, Qt.UserRole) if item is not None else None
        if self.trace_selection.selected_count > 1 and self.trace_selection.is_selected(trace):
            self.log_entries.select_row(trace, Qt.ControlModifier)

    @staticmethod
    def _axis_ref_dict(candidate: AxisCandidate | None) -> dict | None:
        if candidate is None:
            return None
        reference = AxisRef.from_candidate(candidate)
        return {
            "name": reference.name,
            "source": reference.source,
            "base_channel": reference.base_channel,
            "transform_key": reference.transform_key,
        }

    def _capture_overlay(self, name: str) -> SavedOverlay:
        return SavedOverlay(
            name=name,
            selected_traces=list(self.trace_selection.ordered_selection()),
            visible_traces=list(self.trace_selection.visible_selection()),
            active_trace=self.trace_selection.active_trace or 0,
            reference_trace=self.trace_selection.reference_trace,
            color_mode=self.trace_color_combo.currentText() or SEQUENTIAL,
            x_axis=self._axis_ref_dict(self.x_combo.currentData()),
            y_axis=self._axis_ref_dict(self.y_combo.currentData()),
            transform_name=self._base_transform_name() or None,
            db=self.db_checkbox.isChecked(),
            unwrap=self.unwrap_checkbox.isChecked(),
            plot_mode=self.mode_combo.currentIndex(),
            two_d={
                "z": self.z_combo_2d.currentText(),
                "x": self.x_combo_2d.currentText(),
                "y": self.y_combo_2d.currentText(),
                "transform": self.transform_combo_2d.currentData() or "raw",
                "colormap": self.colormap_combo.currentText(),
                "auto_range": self.auto_range_checkbox.isChecked(),
                "minimum": self.zmin_spin.value(),
                "maximum": self.zmax_spin.value(),
            },
        )

    def _populate_saved_overlay_combo(self, selected_name: str | None = None) -> None:
        if not hasattr(self, "saved_overlay_combo"):
            return
        data_key = self._current_data_key()
        overlays = self.overlay_store.list_all(data_key) if data_key else []
        current = selected_name or self.saved_overlay_combo.currentText()
        self.saved_overlay_combo.blockSignals(True)
        self.saved_overlay_combo.clear()
        self.saved_overlay_combo.addItems([overlay.name for overlay in overlays])
        index = self.saved_overlay_combo.findText(current)
        if index >= 0:
            self.saved_overlay_combo.setCurrentIndex(index)
        self.saved_overlay_combo.blockSignals(False)
        available = bool(overlays)
        self.load_overlay_button.setEnabled(available)
        self.rename_overlay_button.setEnabled(available)
        self.delete_overlay_button.setEnabled(available)

    def _save_overlay(self, name: str) -> bool:
        data_key = self._current_data_key()
        if not data_key or not name.strip():
            return False
        try:
            self.overlay_store.save(data_key, self._capture_overlay(name.strip()))
        except ValueError as error:
            self.statusBar().showMessage(str(error), 5000)
            return False
        self._populate_saved_overlay_combo(name.strip())
        return True

    def _save_overlay_dialog(self) -> None:
        name, accepted = QInputDialog.getText(self, "Save Overlay", "Overlay name:")
        if accepted:
            self._save_overlay(name)

    def _load_selected_overlay(self) -> None:
        data_key = self._current_data_key()
        overlay = self.overlay_store.get(data_key, self.saved_overlay_combo.currentText()) \
            if data_key else None
        if overlay is not None:
            self._apply_overlay(overlay)

    def _apply_overlay(self, overlay: SavedOverlay) -> bool:
        if self.experiment is None:
            return False
        x_ref = AxisRef(**overlay.x_axis) if overlay.x_axis else None
        y_ref = AxisRef(**overlay.y_axis) if overlay.y_axis else None
        x_index = self._find_axis_ref_index(self.x_combo, x_ref) if x_ref else -1
        y_index = self._find_axis_ref_index(self.y_combo, y_ref) if y_ref else -1
        if x_index < 0 or y_index < 0:
            self.statusBar().showMessage("Saved Overlay axes are unavailable for this Data.", 5000)
            return False
        self.x_combo.blockSignals(True)
        self.y_combo.blockSignals(True)
        self.x_combo.setCurrentIndex(x_index)
        self.y_combo.setCurrentIndex(y_index)
        self.x_combo.blockSignals(False)
        self.y_combo.blockSignals(False)
        transform_index = self.transform_combo.findText(overlay.transform_name or "")
        if transform_index >= 0:
            self.transform_combo.setCurrentIndex(transform_index)
        self._on_axis_changed()
        self.db_checkbox.setChecked(overlay.db and self.db_checkbox.isEnabled())
        self.unwrap_checkbox.setChecked(overlay.unwrap and self.unwrap_checkbox.isEnabled())
        self.trace_color_combo.setCurrentText(overlay.color_mode)

        state = overlay.two_d
        for combo, key in ((self.z_combo_2d, "z"), (self.x_combo_2d, "x"),
                           (self.y_combo_2d, "y"), (self.colormap_combo, "colormap")):
            text = state.get(key)
            if text and combo.findText(text) >= 0:
                combo.blockSignals(True)
                combo.setCurrentText(text)
                combo.blockSignals(False)
        transform_2d = self.transform_combo_2d.findData(state.get("transform"))
        if transform_2d >= 0:
            self.transform_combo_2d.blockSignals(True)
            self.transform_combo_2d.setCurrentIndex(transform_2d)
            self.transform_combo_2d.blockSignals(False)
        auto = bool(state.get("auto_range", True))
        self.auto_range_checkbox.blockSignals(True)
        self.auto_range_checkbox.setChecked(auto)
        self.auto_range_checkbox.blockSignals(False)
        self.zmin_spin.setEnabled(True)            # always editable: typing a value switches to manual
        self.zmax_spin.setEnabled(True)
        if not auto:
            self.zmin_spin.blockSignals(True)
            self.zmax_spin.blockSignals(True)
            self.zmin_spin.setValue(float(state.get("minimum", self.zmin_spin.value())))
            self.zmax_spin.setValue(float(state.get("maximum", self.zmax_spin.value())))
            self.zmin_spin.blockSignals(False)
            self.zmax_spin.blockSignals(False)
        restored = self.log_entries.restore_selection(
            overlay.selected_traces,
            active=overlay.active_trace,
            visible=overlay.visible_traces,
            reference=overlay.reference_trace,
        )
        if restored:
            self.mode_combo.setCurrentIndex(max(0, min(overlay.plot_mode, 2)))
            if overlay.plot_mode == 1:
                self._rebuild_2d_plot()
            self._refresh_multi_trace_panel()
        return restored

    def _rename_overlay_dialog(self) -> None:
        old_name = self.saved_overlay_combo.currentText()
        if not old_name:
            return
        new_name, accepted = QInputDialog.getText(
            self, "Rename Overlay", "New name:", text=old_name
        )
        data_key = self._current_data_key()
        if accepted and data_key and self.overlay_store.rename(data_key, old_name, new_name.strip()):
            self._populate_saved_overlay_combo(new_name.strip())

    def _delete_selected_overlay(self) -> None:
        data_key = self._current_data_key()
        name = self.saved_overlay_combo.currentText()
        if data_key and name and self.overlay_store.delete(data_key, name):
            self._populate_saved_overlay_combo()

    def _navigate_trace(self, delta: int, *, extend: bool = False) -> None:
        """Sequential trace navigation (keyboard Up/Down) - delegates
        to LogEntriesWidget.select_row(), which clamps to the valid
        range internally, so boundary handling comes for free."""
        if self.log_entries.row_count() <= 1:
            return
        self.log_entries.move_active(delta, extend=extend)

    # ---- 1D plotting --------------------------------------------------------------

    def _axis_data_with_modifiers(self, candidate: AxisCandidate, entry_idx: int):
        """Fetch an axis and apply only modifiers meaningful to derived data."""
        if candidate.domain == "entries":
            return np.asarray(
                self.cached.get_data(candidate.base_channel, transform="raw")
            ).reshape(-1)
        if candidate.source in ("trace_axis", "point_index"):
            return np.asarray(self.mgr.get_axis_data(candidate)).reshape(-1)
        transform = "raw"
        if candidate.source == "derived":
            transform = candidate.transform_key or "raw"
            if candidate.transform_key == "magnitude" and self.db_checkbox.isChecked():
                transform = "magnitude_db"
        # A normal 1D trace only needs one sweep entry.  Asking the existing
        # reader for that slice avoids materialising every trace merely to
        # discard all but the active one during Viewer first paint.
        values = self.cached.get_data(
            candidate.base_channel, transform=transform, entry_slice=entry_idx
        )
        values = np.asarray(values).reshape(-1)
        if candidate.transform_key in ("phase_deg", "phase_rad") and self.unwrap_checkbox.isChecked():
            unit = "deg" if candidate.transform_key == "phase_deg" else "rad"
            return unwrap_phase(values, unit=unit)
        return values

    @staticmethod
    def _entry_from_full_data(values, entry_idx: int) -> np.ndarray:
        array = np.asarray(values)
        if array.ndim <= 1:
            return array.reshape(-1)
        return np.take(array, int(entry_idx), axis=-1).reshape(-1)

    def _apply_1d_config(self, x_data, y_data, config: PlotConfig):
        """Operation/Smooth along X; returns (x, y, x_label_override, y_suffix)."""
        if config.operation in ("None", OP_HIST2D) and config.smooth <= 1:
            return np.asarray(x_data), np.asarray(y_data), None, None
        y_real = np.real(y_data) if np.iscomplexobj(y_data) else y_data
        result = apply_trace_operation(x_data, y_real, config)
        suffix = result.y_label if config.operation not in ("None", OP_HIST2D) else None
        return result.x, result.y, result.x_label, suffix

    def _plot_arrays_for_entry(
        self, x_cand: AxisCandidate, y_cand: AxisCandidate,
        entry_idx: int, spec: TransformSpec,
        *, apply_formula: bool = True, apply_config: bool = True,
    ) -> tuple[np.ndarray, np.ndarray, str, str | None]:
        """Resolve one trace through the same cached axis/transform path."""
        x_data = self._axis_data_with_modifiers(x_cand, entry_idx)
        transform_label = "raw"
        y_label_suffix = None
        config = self._active_config() if apply_config else PlotConfig()
        self._op_x_label = None
        if (self._is_transformable_y_candidate(y_cand)
                and not self._is_iq_axis_pair(x_cand, y_cand)):
            complex_data = np.asarray(
                self.cached.get_data(y_cand.base_channel, transform="raw", entry_slice=entry_idx)
            ).reshape(-1)
            if config.rotates() and np.iscomplexobj(complex_data):
                complex_data = rotate_complex(x_data, complex_data, config, x_cand.unit, y_cand.base_channel)
            y_data = spec.apply(complex_data)
            transform_label = spec.resolve_transform_key()
            y_label_suffix = spec.name + (" (unwrapped)" if spec.unwrap else "")
        else:
            y_data = self._axis_data_with_modifiers(y_cand, entry_idx)
            if (y_cand.source == "derived" and y_cand.transform_key == "magnitude"
                    and self.db_checkbox.isChecked()):
                y_label_suffix = "Magnitude (dB)"
                transform_label = "magnitude_db"
            elif (y_cand.source == "derived"
                  and y_cand.transform_key in ("phase_deg", "phase_rad")
                  and self.unwrap_checkbox.isChecked()):
                y_label_suffix = "Phase (unwrapped)"
                transform_label = y_cand.transform_key
        x_data, y_data = np.asarray(x_data), np.asarray(y_data)
        if config.operation != "None" or config.smooth > 1:
            x_data, y_data, self._op_x_label, op_suffix = self._apply_1d_config(x_data, y_data, config)
            if op_suffix:
                y_label_suffix = (f"{y_label_suffix} · {op_suffix}" if y_label_suffix else op_suffix)
            elif config.smooth > 1 and not y_label_suffix:
                y_label_suffix = f"smoothed ({config.smooth})"
        state = self._pane_states.get(self._active_pane_id)
        if (apply_formula and state is not None and state.plot_mode == 0
                and state.formula_enabled):
            x_data, y_data = apply_formulas(
                x_data, y_data, state.x_formula, state.y_formula,
            )
            y_label_suffix = "Formula"
        return np.asarray(x_data), np.asarray(y_data), transform_label, y_label_suffix

    @staticmethod
    def _axis_mark_identity(candidate: AxisCandidate) -> tuple:
        return (
            candidate.name,
            candidate.domain,
            candidate.source,
            candidate.base_channel,
            candidate.transform_key,
        )

    def _axis_display_unit(self, candidate: AxisCandidate) -> str | None:
        if candidate.source != "derived":
            return candidate.unit
        if candidate.transform_key == "magnitude" and self.db_checkbox.isChecked():
            return "dB"
        if candidate.transform_key == "phase_deg":
            return "deg"
        if candidate.transform_key == "phase_rad":
            return "rad"
        return candidate.unit

    def _axis_coordinate_semantic(self, candidate: AxisCandidate) -> tuple:
        modifier = None
        if candidate.source == "derived":
            if candidate.transform_key == "magnitude" and self.db_checkbox.isChecked():
                modifier = "db"
            elif (candidate.transform_key in ("phase_deg", "phase_rad")
                  and self.unwrap_checkbox.isChecked()):
                modifier = "unwrap"
        return self._axis_mark_identity(candidate), modifier

    @staticmethod
    def _transformed_unit(transform: str, source_unit: str | None) -> str | None:
        if transform == "magnitude_db":
            return "dB"
        if transform == "phase_deg":
            return "deg"
        if transform == "phase_rad":
            return "rad"
        return source_unit

    def update_plot(self, _signal_value=None, *, preserve_view: bool = False) -> None:
        """v0.9B: X and Y are both arbitrary AxisCandidates. Domain
        compatibility (spec §13) is checked before touching any data —
        an incompatible pairing shows a clear message and leaves the
        previous plot untouched, never crashes."""
        if getattr(self, "_disposed", False):
            return
        if self._loading_file or self.experiment is None or self.cached is None or self.mgr is None:
            return
        if not self.multi_pane_splitter.isHidden() and not self._multi_pane_loading:
            self._capture_active_pane_state()
            self._render_multi_panes()
            return
        if self.mode_combo.currentIndex() != 0 and not self._loading_1d_hidden_ok:
            return                              # the 1D plot is redrawn when 1D mode is selected
        preserve_view = preserve_view or self._preserve_overlay_view_once
        self._preserve_overlay_view_once = False
        x_name = self.x_combo.currentText()
        y_name = self.y_combo.currentText()
        if not x_name or not y_name:
            return
        x_cand: AxisCandidate | None = self.x_combo.currentData()
        y_cand: AxisCandidate | None = self.y_combo.currentData()
        if x_cand is None or y_cand is None:
            return
        self._update_delay_context()
        self._auto_phase_delay()

        if not self.mgr.axis_domains_compatible(x_cand, y_cand):
            QMessageBox.warning(
                self, "Incompatible axes",
                f"'{x_name}' and '{y_name}' cannot be plotted against each other — "
                f"they vary over different things (e.g. one is a per-sweep-entry "
                f"value, the other varies within a single trace). Pick two axes "
                f"from the same domain.",
            )
            return  # keep the existing plot untouched

        spec = self._current_transform_spec()
        entry_idx = self.log_entries.current_row()

        try:
            x_data, y_data, transform_label, y_label_suffix = self._plot_arrays_for_entry(
                x_cand, y_cand, entry_idx, spec
            )
            formula_state = self._pane_states.get(self._active_pane_id)
            formula_on = bool(formula_state and formula_state.formula_enabled)

            self._update_entry_label(entry_idx)

            title_suffix = ""
            if y_cand.domain == "points":
                title_suffix = f"  (Trace {entry_idx + 1}/{self.log_entries.total_entries()})"

            y_label = (f"{y_name} \u2014 Formula" if formula_on else
                       (f"{y_name} \u2014 {y_label_suffix}" if y_label_suffix
                        else f"{y_name} [{y_cand.unit or '-'}]"))

            op_x_label = self._op_x_label
            config = self._active_config()
            selected = self.trace_selection.visible_selection()
            if (x_cand.domain != "points" or y_cand.domain != "points"
                    or not config.show_individual):
                selected = (entry_idx,)
            traces: dict[int, tuple[np.ndarray, np.ndarray]] = {}
            skipped = []
            for trace in selected:
                try:
                    tx, ty, _, _ = self._plot_arrays_for_entry(x_cand, y_cand, trace, spec)
                    if tx.size != ty.size or not np.any(np.isfinite(tx) & np.isfinite(ty)):
                        raise ValueError("no compatible finite samples")
                    traces[trace] = (tx, ty)
                except Exception as error:
                    skipped.append((trace, str(error)))

            # 2026-12-05: a kept view only makes sense for the same picture. A different axis, transform, dB,
            # unwrap, operation or formula (often changed while in 2D) fits the new data instead.
            kind = (x_name, y_name, transform_label, bool(spec.unwrap), getattr(spec, "db", None), op_x_label,
                    formula_on, getattr(formula_state, "x_formula", ""), getattr(formula_state, "y_formula", ""),
                    config.operation)
            if preserve_view and getattr(self, "_last_1d_kind", None) not in (None, kind):
                preserve_view = False
            self._last_1d_kind = kind
            valid = self.plot_widget.plot_traces(
                traces,
                active_trace=entry_idx,
                x_label=(f"{x_name} [Formula]" if formula_on and formula_state.x_formula
                         else (op_x_label if op_x_label else f"{x_name} [{x_cand.unit or '-'}]")),
                y_label=y_label,
                title=f"{y_name} vs {x_name}{title_suffix}",
                trace_labels={trace: f"Trace {trace + 1}" for trace in traces},
                color_mode=self.trace_color_combo.currentText() or SEQUENTIAL,
                auto_range=not preserve_view,
            )
            if preserve_view:
                self.plot_widget.plot_widget.getViewBox().updateAutoRange()
            self.plot_widget.set_data_points(
                self.show_data_points_checkbox.isChecked(),
                self.point_size_mode_combo.currentText(), self.manual_point_size_spin.value(),
            )
            self._overlay_plot_signature = (
                self._current_data_key(), self._axis_mark_identity(x_cand),
                self._axis_mark_identity(y_cand), transform_label, bool(spec.unwrap),
            )
            if formula_on:
                self._overlay_plot_signature += (formula_state.x_formula, formula_state.y_formula)
            if skipped:
                self.statusBar().showMessage(
                    f"Rendered {len(valid)} traces; skipped {len(skipped)} incompatible trace(s)."
                )
            context = (
                self._current_data_key(),
                self._axis_mark_identity(x_cand),
                self._axis_mark_identity(y_cand),
                entry_idx if x_cand.domain == "points" else None,
            )
            if formula_on:
                context += ("formula", formula_state.x_formula, formula_state.y_formula)
            y_unit = (self._transformed_unit(transform_label, y_cand.unit)
                      if y_cand.is_complex else self._axis_display_unit(y_cand))
            if formula_on and formula_state.y_formula:
                y_unit = None
            manager = self._mark_managers[0]
            if manager.context_key != context:
                self._persist_mark_manager(manager, 1)
            context_changed = manager.set_1d_context(
                context,
                x_data,
                y_data,
                x_name=x_name,
                y_name=(f"{y_name} \u2014 {y_label_suffix}" if y_label_suffix else y_name),
                x_unit=self._axis_display_unit(x_cand),
                y_unit=y_unit,
                x_semantic=self._axis_coordinate_semantic(x_cand),
                y_semantic=(
                    self._axis_mark_identity(y_cand), transform_label, bool(spec.unwrap)
                ) if y_cand.is_complex else self._axis_coordinate_semantic(y_cand),
            )
            if context_changed:
                self._analysis_target_id = None
                self._restore_mark_manager(manager, 1)
            self._sync_range_half_peak_visuals(self._mark_managers[0], self._mark_overlays[0])
            self._clear_analysis_preview()
            self._refresh_mark_ui()
            if self.mode_combo.currentIndex() == 0:
                self._update_data_table(
                    x_data, y_data, x_name=x_name, x_unit=x_cand.unit,
                    y_name=y_name, y_unit=(None if y_label_suffix or formula_on else y_cand.unit),
                    transform=transform_label,
                )
        except ChannelNotFound as e:
            QMessageBox.warning(self, "Channel not found", str(e))
        except Exception as e:
            QMessageBox.warning(self, "Plot error", f"Could not plot this selection:\n\n{e}")

    def _update_entry_label(self, entry_idx: int) -> None:
        """Shows the active step axis value at the selected sweep
        entry, e.g. 'Average Current = 162.615 mA', so the user knows
        what point they're looking at without needing to cross-reference
        the Log Entries table."""
        if not self.experiment.step_axes:
            self.entry_label.setText(f"(entry {entry_idx})")
            return
        parts = []
        for axis in self.experiment.step_axes:
            if entry_idx < len(axis.values):
                val = axis.values[entry_idx]
                unit = axis.channel.unit or ""
                parts.append(f"{axis.channel.name} = {val:.6g} {unit}".strip())
        self.entry_label.setText("  |  ".join(parts))

    # ---- 2D combo population (Phase 6) ------------------------------------------

    def _populate_z_combo_2d(self) -> None:
        self.z_combo_2d.blockSignals(True)
        self.z_combo_2d.clear()
        for name in self.mgr.list_2d_z_candidates():
            self.z_combo_2d.addItem(name)
        self.z_combo_2d.blockSignals(False)
        self._on_z_2d_changed()

    def _on_z_2d_changed(self) -> None:
        if self.experiment is None:
            return
        z_name = self.z_combo_2d.currentText()
        if not z_name:
            self.x_combo_2d.clear()
            self.y_combo_2d.clear()
            return

        x_candidates, y_candidates = self.mgr.get_2d_axis_candidates(z_name)

        self.x_combo_2d.blockSignals(True)
        self.x_combo_2d.clear()
        self.x_combo_2d.addItems(x_candidates)
        self.x_combo_2d.setEnabled(bool(x_candidates))
        self.x_combo_2d.blockSignals(False)

        self._2d_y_candidates = y_candidates
        self._populate_2d_y_candidates()
        self._sync_third_channel_combo()

        is_vector = z_name in self.experiment.vector_traces
        self.transform_combo_2d.setEnabled(is_vector)

        self._rebuild_2d_plot()

    def _populate_2d_y_candidates(self) -> None:
        """Keep X and Y distinct while preserving a valid prior Y choice."""
        x_name = self.x_combo_2d.currentText()
        previous_y = self.y_combo_2d.currentText()
        available = [name for name in getattr(self, "_2d_y_candidates", []) if name != x_name]

        self.y_combo_2d.blockSignals(True)
        self.y_combo_2d.clear()
        self.y_combo_2d.addItems(available)
        if previous_y in available:
            self.y_combo_2d.setCurrentText(previous_y)
        self.y_combo_2d.setEnabled(bool(available))
        self.y_combo_2d.blockSignals(False)
        self._sync_third_channel_combo()

    def _on_y_2d_changed(self, *_args) -> None:
        self._sync_third_channel_combo()
        self._rebuild_2d_plot()

    def _on_x_2d_changed(self) -> None:
        self._populate_2d_y_candidates()
        self._rebuild_2d_plot()

    def _swap_2d_axes(self) -> None:
        """Exchange the X and Y dimensions of the 2D plot (the heatmap is transposed)."""
        x_name = self.x_combo_2d.currentText()
        y_name = self.y_combo_2d.currentText()
        if not x_name or not y_name or x_name == y_name:
            return
        self.x_combo_2d.blockSignals(True)
        self.x_combo_2d.setCurrentText(y_name)
        self.x_combo_2d.blockSignals(False)
        self._populate_2d_y_candidates()
        self.y_combo_2d.blockSignals(True)
        self.y_combo_2d.setCurrentText(x_name)
        self.y_combo_2d.blockSignals(False)
        self._rebuild_2d_plot()

    # ---- 2D plotting (Phase 6) -----------------------------------------------------

    def _rebuild_2d_plot(self, *, view_range=None) -> None:
        """Fetches (possibly cached) 2D grid data and does a full
        re-plot, including current colormap/range settings. Called
        whenever the Z/X/Y/Transform selection changes - NOT called
        for colormap-only or range-only changes, which use the
        lighter-weight Plot2DWidget.set_colormap()/set_color_range()
        paths instead so they never re-fetch data."""
        if self._loading_file or self.experiment is None or self.cached is None:
            return
        if not self.multi_pane_splitter.isHidden() and not self._multi_pane_loading:
            self._capture_active_pane_state()
            self._render_multi_panes()
            return
        z_name = self.z_combo_2d.currentText()
        x_name = self.x_combo_2d.currentText()
        y_name = self.y_combo_2d.currentText()
        if not (z_name and x_name and y_name):
            return
        self._update_delay_context()
        self._auto_phase_delay()

        transform = self.transform_combo_2d.currentData() or "raw"

        state = self._pane_states.get(self._active_pane_id)
        if state is None:
            return
        state.config = self.plot_config_2d.config()
        self._refresh_2d_slice_dimensions()
        self._grid_job += 1
        self._grid_pending = False
        # 1.0.1: a large map is rebuilt on a worker thread for every change (Transform, Operation, Smooth …),
        # not only when the file opens: the window stays responsive, the old picture stays until the new one is ready
        if not self._restoring_session and self._grid_is_heavy(z_name):
            self._start_async_2d_build(view_range=view_range)
            return
        try:
            grid = self._build_2d_grid(z_name, x_name, y_name, transform, state)
        except Data2DError as e:
            # spec §12: do not crash, show a clear message, keep the
            # existing plot exactly as it was.
            QMessageBox.warning(self, "Cannot build 2D surface", str(e))
            return
        except ChannelNotFound as e:
            QMessageBox.warning(self, "Channel not found", str(e))
            return
        except Exception as e:
            QMessageBox.warning(self, "2D plot error", f"Could not build this 2D surface:\n\n{e}")
            return

        self._finish_2d_plot(grid, z_name, x_name, y_name, view_range=view_range)

    def wait_for_pending_grid(self, timeout: float = 60.0) -> bool:
        """Block (while keeping the UI alive) until a background 2D build has been shown."""
        import time
        deadline = time.monotonic() + timeout
        app = QApplication.instance()
        while self._grid_pending and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.005)
        return not self._grid_pending

    def _grid_is_heavy(self, z_name: str) -> bool:
        """A grid big enough (>500k points) that building it would stall the window."""
        try:
            total = 1
            for dim in self.mgr.list_dimensions(z_name):
                total *= int(dim.size)
            return total > 500_000                      # 1.0.1: 1 M → 500 k points
        except Exception:
            return False

    def _start_async_2d_build(self, *, view_range=None) -> None:
        """Build a very large 2D grid on a worker thread so the window stays responsive.
        Starts after the current event (several controls may still be settling)."""
        self._grid_pending = True
        job = self._grid_job
        self.statusBar().showMessage("Loading large 2D data…")

        def launch() -> None:
            if job != self._grid_job or self.experiment is None or self.cached is None:
                return
            z_name = self.z_combo_2d.currentText()
            x_name = self.x_combo_2d.currentText()
            y_name = self.y_combo_2d.currentText()
            transform = self.transform_combo_2d.currentData() or "raw"
            live = self._pane_states.get(self._active_pane_id)
            if live is None or not (z_name and x_name and y_name):
                self._grid_pending = False
                return
            state = replace(live, fixed_indices=dict(live.fixed_indices))

            def work() -> None:
                try:
                    result, error = self._build_2d_grid(z_name, x_name, y_name, transform, state), None
                except Exception as exc:
                    result, error = None, exc
                try:
                    self._grid_ready.emit(job, (z_name, x_name, y_name), (result, error, view_range))
                except RuntimeError:
                    pass

            import threading
            threading.Thread(target=work, name="lablog-2d-build", daemon=True).start()

        QTimer.singleShot(0, launch)

    def _on_grid_ready(self, job: int, names, payload) -> None:
        if job != self._grid_job or self.experiment is None:
            return
        self._grid_pending = False
        grid, error, view_range = payload
        z_name, x_name, y_name = names
        if error is not None:
            if isinstance(error, ChannelNotFound):
                QMessageBox.warning(self, "Channel not found", str(error))
            elif isinstance(error, Data2DError):
                QMessageBox.warning(self, "Cannot build 2D surface", str(error))
            else:
                QMessageBox.warning(self, "2D plot error", f"Could not build this 2D surface:\n\n{error}")
            return
        self._finish_2d_plot(grid, z_name, x_name, y_name, view_range=view_range)
        self.statusBar().showMessage(f"Loaded: {Path(str(self.experiment.source_path)).name}  "
                                     f"({self.experiment.format_variant})")

    @staticmethod
    def _value_kind(z_name, transform, state) -> tuple:
        """What the 2D colours mean: channel, transform (dB, phase …), unwrap and operation."""
        config = getattr(state, "config", None)
        return (z_name, transform, getattr(config, "unwrap_angle", None), getattr(config, "operation", None))

    def _value_kind_changed(self, widget, kind) -> bool:
        """2026-12-05: a new transform / dB / unwrap / operation puts the 2D colour range back to automatic
        (the old manual range, e.g. −60…−10 dB, means nothing for the new values)."""
        previous = getattr(widget, "_lv_value_kind", None)
        widget._lv_value_kind = kind
        return previous is not None and previous != kind and not self._restoring_session

    def _finish_2d_plot(self, grid, z_name: str, x_name: str, y_name: str, *, view_range=None) -> None:
        colormap = self.colormap_combo.currentText() or DEFAULT_COLORMAP
        transform = self.transform_combo_2d.currentData() or "raw"
        if self._value_kind_changed(self.plot_2d_widget,
                                    self._value_kind(z_name, transform, self._pane_states.get(self._active_pane_id))):
            blocked = self.auto_range_checkbox.blockSignals(True)
            self.auto_range_checkbox.setChecked(True)
            self.auto_range_checkbox.blockSignals(blocked)
        auto_color = self.auto_range_checkbox.isChecked()
        self.plot_2d_widget.plot(
            grid, colormap=colormap,
            z_min=None if auto_color else self.zmin_spin.value(),
            z_max=None if auto_color else self.zmax_spin.value(),
            auto_range=not self.plot_2d_widget.has_same_axes(grid),
        )
        if auto_color:
            self._sync_range_spins_from_widget()
        if view_range is not None and any(limits is not None for limits in view_range):
            self.plot_2d_widget.view_box.setRange(xRange=view_range[0], yRange=view_range[1], padding=0)

        self._report_partial_acquisition(grid)

        self._refresh_cut_windows()
        context = (self._current_data_key(), z_name, x_name, y_name)
        manager = self._mark_managers[1]
        if manager.context_key != context:
            self._persist_mark_manager(manager, 1)
        context_changed = manager.set_2d_context(
            context,
            grid.x_values,
            grid.y_values,
            grid.z_values,
            x_name=grid.x_name,
            y_name=grid.y_name,
            value_name=grid.z_name,
            x_unit=grid.x_unit,
            y_unit=grid.y_unit,
            value_unit=self._grid_value_unit(grid),
        )
        if context_changed:
            self._analysis_target_id = None
            self._restore_mark_manager(manager, 1)
        self._clear_analysis_preview()
        self._refresh_mark_ui()

    def _on_colormap_changed(self, name: str) -> None:
        if not name:
            return
        self.plot_2d_widget.set_colormap(name)

    def _on_auto_range_toggled(self, checked: bool) -> None:
        if checked:
            self.plot_2d_widget.auto_range_color()
            self._sync_range_spins_from_widget()
        else:
            self.plot_2d_widget.set_color_range(self.zmin_spin.value(), self.zmax_spin.value())

    def _on_range_spin_changed(self) -> None:
        if self.auto_range_checkbox.isChecked():
            # no Auto box any more: a value the user types (the box has focus) switches to a manual range;
            # updates made by the program (auto ranging, restoring) do not
            if not (self.zmin_spin.hasFocus() or self.zmax_spin.hasFocus()):
                return
            with QSignalBlocker(self.auto_range_checkbox):
                self.auto_range_checkbox.setChecked(False)
        self.plot_2d_widget.set_color_range(self.zmin_spin.value(), self.zmax_spin.value())

    def _on_auto_range_button_clicked(self) -> None:
        self.auto_range_checkbox.blockSignals(True)
        self.auto_range_checkbox.setChecked(True)
        self.auto_range_checkbox.blockSignals(False)
        self.plot_2d_widget.auto_range_color()
        self._sync_range_spins_from_widget()

    def _on_full_range_button_clicked(self) -> None:
        """v1.0.5: the data's whole minimum..maximum as a manual range (Min / Max show it)."""
        limits = self.plot_2d_widget.full_range_color()
        if limits is None:
            return
        with QSignalBlocker(self.auto_range_checkbox), QSignalBlocker(self.zmin_spin), QSignalBlocker(self.zmax_spin):
            self.auto_range_checkbox.setChecked(False)
            self.zmin_spin.setValue(limits[0])
            self.zmax_spin.setValue(limits[1])
        self.zmin_spin.setEnabled(True)
        self.zmax_spin.setEnabled(True)
        self._schedule_display_state_save()

    def _on_colorbar_range_changed(self, low: float, high: float) -> None:
        """Make an interactive colorbar adjustment a real 2D display choice."""
        if self._multi_pane_loading:
            return
        with QSignalBlocker(self.auto_range_checkbox), QSignalBlocker(self.zmin_spin), QSignalBlocker(self.zmax_spin):
            self.auto_range_checkbox.setChecked(False)
            self.zmin_spin.setValue(low)
            self.zmax_spin.setValue(high)
        self.zmin_spin.setEnabled(True)
        self.zmax_spin.setEnabled(True)
        self._schedule_display_state_save()

    def _sync_range_spins_from_widget(self) -> None:
        """Reflects the widget's current (possibly auto-computed)
        z_min/z_max back into the spinboxes for display, without
        triggering another plot rebuild."""
        if self.plot_2d_widget._z_min is None:
            return
        self.zmin_spin.blockSignals(True)
        self.zmax_spin.blockSignals(True)
        self.zmin_spin.setValue(self.plot_2d_widget._z_min)
        self.zmax_spin.setValue(self.plot_2d_widget._z_max)
        self.zmin_spin.blockSignals(False)
        self.zmax_spin.blockSignals(False)

    # ---- 3D Surface / N-D data slicing ---------------------------------------

    def _populate_z_combo_nd(self) -> None:
        self.z_combo_nd.blockSignals(True)
        self.z_combo_nd.clear()
        for name in self.mgr.list_2d_z_candidates():
            self.z_combo_nd.addItem(name)
        self.z_combo_nd.blockSignals(False)
        selected_color = self.surface_color_source_combo.currentData()
        self.surface_color_source_combo.blockSignals(True)
        self.surface_color_source_combo.clear()
        self.surface_color_source_combo.addItem(
            self.localizer.text("viewer.same_as_height"), userData=None
        )
        for name in self.mgr.list_2d_z_candidates():
            self.surface_color_source_combo.addItem(name, userData=name)
        if selected_color is not None:
            index = self.surface_color_source_combo.findData(selected_color)
            if index >= 0:
                self.surface_color_source_combo.setCurrentIndex(index)
        self.surface_color_source_combo.blockSignals(False)
        self._on_z_nd_changed()

    def _on_z_nd_changed(self) -> None:
        if self.experiment is None:
            return
        z_name = self.z_combo_nd.currentText()
        if not z_name:
            self._nd_dims = []
            self.x_combo_nd.clear()
            self.y_combo_nd.clear()
            self.slice_explorer.clear()
            self._nd_height_grid = None
            self._clear_surface(self.localizer.text("viewer.surface_select_data"))
            return

        dims = self.mgr.list_dimensions(z_name)
        self._nd_dims = dims

        self.x_combo_nd.blockSignals(True)
        self.x_combo_nd.clear()
        for d in dims:
            self.x_combo_nd.addItem(d.name)
        self.x_combo_nd.blockSignals(False)

        self._on_x_nd_changed()  # repopulates Y (excluding X) and rebuilds everything downstream

    def _on_x_nd_changed(self) -> None:
        """Repopulates the Y dropdown to exclude whatever is now
        selected as X (so the same dimension can never be picked for
        both), preserving the previous Y choice if it's still valid -
        this is what makes 'swap X and Y' (spec §4) behave naturally
        instead of forcing the user to re-pick Y every time."""
        if self.experiment is None:
            return
        x_name = self.x_combo_nd.currentText()
        prev_y_data = self.y_combo_nd.currentData() if self.y_combo_nd.count() else None

        self.y_combo_nd.blockSignals(True)
        self.y_combo_nd.clear()
        for d in self._nd_dims:
            if d.name != x_name:
                self.y_combo_nd.addItem(d.name, d.name)
        if self.y_combo_nd.count() == 0:
            self.y_combo_nd.addItem(self.localizer.text("viewer.no_second_dimension"), None)

        restored = False
        if prev_y_data is not None:
            idx = self.y_combo_nd.findData(prev_y_data)
            if idx >= 0:
                self.y_combo_nd.setCurrentIndex(idx)
                restored = True
        if not restored:
            self.y_combo_nd.setCurrentIndex(0)
        self.y_combo_nd.blockSignals(False)

        self._on_xy_nd_changed()

    def _on_xy_nd_changed(self) -> None:
        if self.experiment is None:
            return
        x_name = self.x_combo_nd.currentText()
        y_name = self.y_combo_nd.currentData()

        varying = {x_name} | ({y_name} if y_name else set())
        remaining = [d for d in self._nd_dims if d.name not in varying]
        preserve = self.slice_explorer.current_fixed()
        self.slice_explorer.set_dimensions(remaining, preserve_indices=preserve)
        has_slice_dimensions = bool(remaining)
        self.surface_slice_label.setVisible(has_slice_dimensions)
        self.slice_explorer.setVisible(has_slice_dimensions)
        self.phase_unwrap_axis_combo.setItemText(
            0, f"Along X ({x_name})" if x_name else "Along X"
        )
        self.phase_unwrap_axis_combo.setItemText(
            1, f"Along Y ({y_name})" if y_name else "Along Y"
        )
        self._populate_point_mappings()

        z_name = self.z_combo_nd.currentText()
        is_vector = bool(z_name) and z_name in self.experiment.vector_traces
        self.transform_combo_nd.setEnabled(is_vector)
        self.surface_color_transform_combo.setEnabled(
            self.surface_color_source_combo.currentData() is not None
        )
        self._rebuild_nd_plot()

    def _ensure_nd_surface_renderer(self):
        from app.visualization3d.graphs_renderer import SURFACE_GEOMETRIES, GraphsSurfaceRenderer, graphs_available
        from app.visualization3d.renderer import SurfaceRenderer
        from app.visualization3d.transparent_renderer import TransparentSurfaceRenderer

        # Surface-family geometries use Qt Graphs 3D (GPU via RHI, true
        # transparency); Trajectory/Scatter keep the Data Visualization point
        # graph. Without Qt Graphs (e.g. offscreen), the previous renderers apply.
        geometry = self.geometry_combo.currentData() or "Surface"
        if graphs_available() and geometry in SURFACE_GEOMETRIES:
            kind, renderer_type = "graphs", GraphsSurfaceRenderer
        elif geometry == "Transparent Surface":
            kind, renderer_type = "transparent", TransparentSurfaceRenderer
        else:
            kind, renderer_type = "native", SurfaceRenderer
        active_kind = getattr(self, "_nd_surface_renderer_kind", None)
        if self.nd_surface_renderer is not None and active_kind == kind:
            return self.nd_surface_renderer

        camera_state = None
        if self.nd_surface_renderer is not None:
            if {active_kind, kind} <= {"native", "transparent"}:
                camera_state = self.nd_surface_renderer.camera_state()
            self.nd_surface_layout.removeWidget(self.nd_surface_renderer)
            self.nd_surface_renderer.hide()

        cache_name = f"_{kind}_nd_surface_renderer"
        renderer = getattr(self, cache_name, None)
        if renderer is None:
            renderer = renderer_type(self.nd_surface_host, self.localizer)
            renderer.surface_ready.connect(
                lambda grid, owner=renderer: self._surface_renderer_ready(owner, grid)
            )
            renderer.surface_failed.connect(
                lambda reason, owner=renderer: self._surface_renderer_failed(owner, reason)
            )
            renderer.color_range_changed.connect(self._on_3d_colorbar_range_changed)
            renderer.point_render_stage.connect(self._journal_operation)
            renderer.export_context_requested.connect(self._show_3d_export_menu)
            renderer.share_drag_requested.connect(self._start_3d_share_drag)
            renderer._share_mode = self._three_d_share_mode
            copy_shortcut = QShortcut(self.copy_plot_action.shortcut(), renderer)
            copy_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            copy_shortcut.activated.connect(self.copy_plot_action.trigger)
            self._plot_shortcuts.append(copy_shortcut)
            self.localizer.language_changed.connect(renderer.retranslate)
            setattr(self, cache_name, renderer)

        self.nd_surface_layout.removeWidget(self.nd_surface_placeholder)
        self.nd_surface_placeholder.hide()
        self.nd_surface_layout.addWidget(renderer)
        renderer.show()
        self.nd_surface_renderer = renderer
        self._nd_surface_renderer_kind = kind
        if camera_state is not None:
            renderer.apply_camera_state(camera_state)
        return renderer

    def _populate_point_mappings(self) -> None:
        dimensions = []
        x_name, y_name = self.x_combo_nd.currentText(), self.y_combo_nd.currentData()
        if x_name:
            dimensions.append((x_name, x_name))
        if y_name:
            dimensions.append((str(y_name), str(y_name)))
        derived = [
            ("Point / Index", "point_index"),
            ("Real", "real"), ("Imaginary", "imag"), ("Magnitude", "magnitude"),
            ("Magnitude (dB)", "magnitude_db"), ("Phase (deg)", "phase_deg"),
            ("Phase (rad)", "phase_rad"), ("Unwrapped Phase (deg)", "phase_unwrapped_deg"),
            ("Unwrapped Phase (rad)", "phase_unwrapped_rad"),
            *((EXTRA_LABELS[key], key) for key in EXTRA_TRANSFORMS),
        ]
        options = dimensions + derived
        defaults = {
            "Trajectory": ("real", "imag", x_name or "frequency", "magnitude_db"),
            "Scatter": (x_name or "frequency", str(y_name or "sweep"),
                        self.transform_combo_nd.currentData() or "magnitude_db", "magnitude_db"),
        }
        geometry = self.geometry_combo.currentData()
        default_values = defaults.get(geometry, defaults["Scatter"])
        for combo, default in zip((self.point_x_mapping_combo, self.point_y_mapping_combo,
                                   self.point_z_mapping_combo, self.point_color_mapping_combo),
                                  default_values):
            with QSignalBlocker(combo):
                combo.clear()
                for label, key in options:
                    combo.addItem(label, userData=key)
                index = combo.findData(default)
                combo.setCurrentIndex(index if index >= 0 else 0)

    def _update_geometry_controls(self) -> None:
        geometry = self.geometry_combo.currentData() or "Surface"
        structured = geometry in {"Surface", "Transparent Surface", "Dual Surface", "Waterfall"}
        point_mode = geometry in {"Trajectory", "Scatter"}
        visibility = {
            "x_axis": structured, "y_axis": structured, "height_axis": structured,
            "height_transform": structured,
            "unwrap_axis": structured and (
                "phase" in str(self.transform_combo_nd.currentData())
                or "phase" in str(self.surface_color_transform_combo.currentData())
            ),
            "opacity": geometry in {"Surface", "Transparent Surface", "Dual Surface"},
            "projection": True,
            "reference": True,
            "reference_value": self.surface_reference_combo.currentData() == "custom",
            "surface_b": geometry == "Dual Surface",
            "opacity_b": geometry == "Dual Surface",
            "point_x": point_mode, "point_y": point_mode, "point_z": point_mode,
            "point_color": point_mode, "point_size": point_mode,
            "top_colorbar": geometry != "Transparent Surface",
            "contours": geometry in {"Surface", "Dual Surface"}, "log_z": structured, "log_color": structured,
            "cut_x": geometry in {"Surface", "Dual Surface"}, "cut_y": geometry in {"Surface", "Dual Surface"},
            "ridge": geometry in {"Surface", "Dual Surface"},
        }
        for key, (label, widget) in self._three_d_control_rows.items():
            shown = visibility.get(key, True)
            label.setVisible(shown)
            widget.setVisible(shown)
        if "opacity" in self._three_d_control_rows:
            self._three_d_control_rows["opacity"][0].setText(
                self.localizer.text("viewer.transparency") if geometry == "Transparent Surface"
                else self.localizer.text("viewer.surface_a_opacity") if geometry == "Dual Surface"
                else self.localizer.text("viewer.opacity")
            )
        self._surface_color_source_label.setVisible(not point_mode)
        self.surface_color_source_combo.setVisible(not point_mode)
        self._surface_color_transform_label.setVisible(not point_mode)
        self.surface_color_transform_combo.setVisible(not point_mode)
        self.point_size_spin.setEnabled(point_mode)
        self.surface_reference_value.setEnabled(self.surface_reference_combo.currentData() == "custom")

    def _on_3d_geometry_changed(self, *_args) -> None:
        geometry = self.geometry_combo.currentData() or "Surface"
        if geometry == "Transparent Surface":
            with QSignalBlocker(self.surface_opacity_slider):
                self.surface_opacity_slider.setValue(35)
            self.surface_opacity_label.setText("35%")
        elif self.sender() is self.geometry_combo:
            with QSignalBlocker(self.surface_opacity_slider):
                self.surface_opacity_slider.setValue(100)
            self.surface_opacity_label.setText("100%")
        previous = getattr(self, "_geometry_before_dual", None)
        if geometry == "Dual Surface" and previous is None:
            # Dual defaults to Real vs Imaginary; remember the user's height
            # transform so leaving Dual restores it.
            self._geometry_before_dual = self.transform_combo_nd.currentData()
            with QSignalBlocker(self.transform_combo_nd):
                index = self.transform_combo_nd.findData("real")
                if index >= 0:
                    self.transform_combo_nd.setCurrentIndex(index)
            self.surface_b_transform_combo.setCurrentIndex(
                self.surface_b_transform_combo.findData("imag")
            )
        elif geometry != "Dual Surface" and previous is not None:
            self._geometry_before_dual = None
            with QSignalBlocker(self.transform_combo_nd):
                index = self.transform_combo_nd.findData(previous)
                if index >= 0:
                    self.transform_combo_nd.setCurrentIndex(index)
        self._populate_point_mappings()
        self._update_geometry_controls()
        self._rebuild_nd_plot()

    def _on_surface_opacity_changed(self, value: int) -> None:
        self.surface_opacity_label.setText(f"{int(value)}%")
        if self.nd_surface_renderer is not None:
            opacity = 1.0 - int(value) / 100.0 if (
                self.geometry_combo.currentData() == "Transparent Surface"
            ) else int(value) / 100.0
            self.nd_surface_renderer.set_opacity(opacity)

    def _on_surface_b_opacity_changed(self, value: int) -> None:
        self.surface_b_opacity_label.setText(f"{int(value)}%")
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_secondary_opacity(int(value) / 100.0)

    def _on_surface_projection_toggled(self, checked: bool) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_bottom_projection(checked)

    def _on_surface_reference_changed(self, *_args) -> None:
        mode = self.surface_reference_combo.currentData() or "off"
        self.surface_reference_value.setEnabled(mode == "custom")
        self._update_geometry_controls()
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_reference_plane(mode, self.surface_reference_value.value())

    def _on_top_colorbar_toggled(self, checked: bool) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_horizontal_colorbar_visible(checked)

    def _on_3d_colorbar_range_changed(self, low: float, high: float) -> None:
        with QSignalBlocker(self.auto_range_checkbox_nd):
            self.auto_range_checkbox_nd.setChecked(False)
        self.zmin_spin_nd.setEnabled(True)
        self.zmax_spin_nd.setEnabled(True)
        with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
            self.zmin_spin_nd.setValue(float(low))
            self.zmax_spin_nd.setValue(float(high))
        # Route through the normal range handler so the Heatmap, renderer,
        # projection, and colorbar all consume the same range state.
        self._on_range_spin_nd_changed()

    def _clear_surface(self, message: str) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.clear()
        self.nd_surface_placeholder.setText(message)
        self.nd_surface_placeholder.show()
        self.nd_plot_stack.setCurrentIndex(2)

    def _surface_async_ready(self, _grid) -> None:
        if (not self._three_d_active()
                or self.nd_surface_renderer._source_height_grid is not self._nd_height_grid):
            self.nd_surface_renderer.clear()
            return
        self._finish_surface_render()

    def _surface_renderer_ready(self, renderer, grid) -> None:
        if renderer is self.nd_surface_renderer:
            self._surface_async_ready(grid)

    def _surface_renderer_failed(self, renderer, reason: str) -> None:
        if renderer is self.nd_surface_renderer:
            self._surface_async_failed(reason)

    def _surface_async_failed(self, reason: str) -> None:
        if self._three_d_active():
            self._clear_surface(self.localizer.text("viewer.surface_error", reason=reason))

    def _finish_surface_render(self) -> None:
        renderer = self.nd_surface_renderer
        if renderer is None or renderer.surface_grid is None:
            return
        height_grid = self._nd_height_grid
        self.nd_surface_placeholder.hide()
        self.surface_performance_label.setText(self.localizer.text(
            "viewer.surface_performance_details",
            source_rows=height_grid.z_values.shape[0],
            source_columns=height_grid.z_values.shape[1],
            render_rows=renderer.surface_grid.shape[0],
            render_columns=renderer.surface_grid.shape[1],
            policy=renderer.rendering_decision.effective.value,
            vertices=renderer.surface_grid.vertex_count,
        ))
        actual_range = renderer.color_range
        if actual_range is not None:
            with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                self.zmin_spin_nd.setValue(actual_range[0])
                self.zmax_spin_nd.setValue(actual_range[1])
        projection_index = self.surface_projection_combo.currentIndex()
        renderer.set_projection(self.surface_projection_combo.itemData(projection_index))
        if not self.surface_z_auto_checkbox.isChecked():
            renderer.set_z_scale(self.surface_z_scale_slider.value() / 10.0)
        self._apply_pending_3d_camera()

    def _apply_pending_3d_camera(self) -> None:
        raw = getattr(self, "_pending_3d_camera_state", None)
        if raw is None or self.nd_surface_renderer is None:
            return
        from app.visualization3d.state import CameraState3D
        self.nd_surface_renderer.apply_camera_state(CameraState3D.from_dict(raw))
        self._pending_3d_camera_state = None

    def _toggle_surface_advanced(self, expanded: bool) -> None:
        self.surface_advanced_content.setVisible(expanded)
        self.surface_advanced_button.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )

    def _surface_color_grid(self, height_grid):
        channel_name = self.surface_color_source_combo.currentData()
        if channel_name is None:
            color = getattr(self, "_nd_height_linear", None) or height_grid   # same as height, before log Z
        else:
            color = self._get_3d_grid(channel_name, self.surface_color_transform_combo.currentData() or "raw")
        if self.surface_log_color_check.isChecked():
            try:
                color = log_grid(color)
            except ValueError as error:
                self.statusBar().showMessage(str(error), 6000)
                with QSignalBlocker(self.surface_log_color_check):
                    self.surface_log_color_check.setChecked(False)
        return color

    def _get_3d_grid(self, channel_name: str, transform: str):
        """The 3D grid for one channel and transform, with Settings of the 3D "Processing" section applied
        (phase delay / rotation, reference trace, Smooth and Operations along X and Y). "raw" is untouched."""
        def fetch(plain: str):
            return self.cached.get_nd_slice(
                channel_name, x_dim=self.x_combo_nd.currentText(),
                y_dim=self.y_combo_nd.currentData(), fixed=self.slice_explorer.current_fixed(),
                transform=plain,
            )

        if transform == "raw":
            return fetch("raw")
        return process_grid(fetch, transform, getattr(self, "_nd_processing", None) or ThreeDProcessing(),
                            unwrap_axis=int(self.phase_unwrap_axis_combo.currentData() or 0))

    def _point_mapping_values(self, channel_name: str, raw_grid, key):
        """Point X / Y / Z / Colour: axes and indices from the raw grid, values through _get_3d_grid."""
        if key in TRANSFORM_LABELS_3D or key in EXTRA_TRANSFORMS:
            return np.asarray(self._get_3d_grid(channel_name, key).z_values)
        return mapping_values(raw_grid, key)

    def _surface_color_limits(self, values: np.ndarray | None = None):
        if values is None:
            if (self.geometry_combo.currentData() in {"Trajectory", "Scatter"}
                    and self.nd_surface_renderer is not None
                    and self.nd_surface_renderer._point_cloud is not None):
                values = self.nd_surface_renderer._point_cloud.color_values
            if self.nd_surface_renderer is not None and self.nd_surface_renderer.surface_grid is not None:
                if values is None:
                    values = self.nd_surface_renderer.surface_grid.color_values
            elif values is None and self._nd_height_grid is not None:
                values = np.asarray(self._nd_height_grid.z_values)
        if values is None:
            return None
        from app.gui.plot_2d_widget import robust_color_limits
        return robust_color_limits(values, keep_low=self._surface_color_is_db())

    def _surface_color_is_db(self, color_grid=None) -> bool:
        """v1.0.11: the 3D colour is a Magnitude (dB) level, so Auto range keeps the dip (drops only the top 1 %)."""
        from app.gui.plot_2d_widget import is_db_magnitude

        if self.geometry_combo.currentData() in {"Trajectory", "Scatter"}:
            return self.point_color_mapping_combo.currentData() == "magnitude_db"
        if color_grid is not None:
            return is_db_magnitude(color_grid)
        if self.surface_color_source_combo.currentData() is not None:
            return self.surface_color_transform_combo.currentData() == "magnitude_db"
        return is_db_magnitude(self._nd_height_grid) if self._nd_height_grid is not None else \
            self.transform_combo_nd.currentData() == "magnitude_db"

    def _update_surface_color_display(self, *, limits=None) -> None:
        if (self.nd_surface_renderer is not None and self.nd_surface_renderer.is_preparing
                and self._nd_height_grid is not None):
            self._render_current_surface(self._nd_height_grid)
            return
        if self.nd_surface_renderer is None:
            return
        if limits is None and not self.auto_range_checkbox_nd.isChecked():
            limits = (self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
        if self.geometry_combo.currentData() in {"Trajectory", "Scatter"}:
            if not hasattr(self.nd_surface_renderer, "set_point_color_settings"):
                return
            self.nd_surface_renderer.set_point_color_settings(
                colormap=self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
                color_range=limits,
            )
            return
        if self.nd_surface_renderer.surface_grid is None:
            return
        try:
            self.nd_surface_renderer.set_color_settings(
                colormap=self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
                color_range=limits,
            )
        except ValueError:
            return
        actual = self.nd_surface_renderer.color_range
        if actual is not None:
            with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                self.zmin_spin_nd.setValue(actual[0])
                self.zmax_spin_nd.setValue(actual[1])

    def _render_current_surface(self, height_grid) -> None:
        if not self._three_d_active():
            return
        geometry = self.geometry_combo.currentData() or "Surface"
        if geometry in {"Surface", "Transparent Surface", "Dual Surface", "Waterfall"} and self.y_combo_nd.currentData() is None:
            self._clear_surface(self.localizer.text("viewer.surface_needs_xy"))
            return
        requested_policy = self.surface_rendering_combo.currentData() or "Auto"
        if not self._confirm_large_surface_request(height_grid, requested_policy):
            with QSignalBlocker(self.surface_rendering_combo):
                auto_index = self.surface_rendering_combo.findData("Auto")
                if auto_index >= 0:
                    self.surface_rendering_combo.setCurrentIndex(auto_index)
            requested_policy = "Auto"
        self.nd_plot_stack.setCurrentIndex(2)
        self.nd_surface_placeholder.setText(self.localizer.text("viewer.surface_loading"))
        self._journal_operation(
            f"3D {geometry} rendering started",
            rows=int(height_grid.z_values.shape[0]),
            columns=int(height_grid.z_values.shape[1]),
            policy=requested_policy,
        )
        try:
            color_grid = self._surface_color_grid(height_grid)
            if self.auto_range_checkbox_nd.isChecked():
                from app.gui.plot_2d_widget import is_db_magnitude, robust_color_limits
                limits = robust_color_limits(color_grid.z_values, keep_low=is_db_magnitude(color_grid))
            else:
                limits = (self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
            if geometry in {"Trajectory", "Scatter"}:
                self._journal_operation(f"3D {geometry} preparation started")
                raw_grid = self._get_3d_grid(self.z_combo_nd.currentText(), "raw")
                point_keys = [combo.currentData() for combo in (
                    self.point_x_mapping_combo, self.point_y_mapping_combo,
                    self.point_z_mapping_combo, self.point_color_mapping_combo,
                )]

                def mapped(key):
                    return self._point_mapping_values(self.z_combo_nd.currentText(), raw_grid, key)

                point_arrays = [mapped(key) for key in point_keys]
                point_count = int(np.size(point_arrays[2]))
                if any(key is None for key in point_keys):
                    raise ValueError("Select valid X, Y, Z and Color mappings before rendering.")
                if self.auto_range_checkbox_nd.isChecked():
                    from app.gui.plot_2d_widget import robust_color_limits
                    limits = robust_color_limits(point_arrays[3], keep_low=point_keys[3] == "magnitude_db")
                if geometry == "Trajectory":
                    trace_index = self.log_entries.current_row()
                    cloud = prepare_trajectory_trace(
                        *point_arrays, trace_index=trace_index, max_points=20_000,
                    )
                else:
                    cloud = prepare_point_cloud(*point_arrays, max_points=20_000)
                if (cloud.coordinates.ndim != 2 or cloud.coordinates.shape[1] != 3
                        or len(cloud.coordinates) < (2 if geometry == "Trajectory" else 1)
                        or not np.isfinite(cloud.coordinates).all()
                        or not np.isfinite(cloud.color_values).all()):
                    raise ValueError("The selected 3D mapping has no valid finite point geometry.")
                self._journal_operation(
                    f"3D {geometry} data validated", points=len(cloud.coordinates)
                )

                def mapping_label(key):
                    if key == raw_grid.x_name or key in ("x", "frequency"):
                        return raw_grid.x_name, raw_grid.x_unit
                    if key == raw_grid.y_name or key in ("y", "sweep"):
                        return raw_grid.y_name, raw_grid.y_unit
                    if key == "real":
                        return f"Re({raw_grid.z_name})", raw_grid.z_unit
                    if key in ("imag", "imaginary"):
                        return f"Im({raw_grid.z_name})", raw_grid.z_unit
                    if key == "magnitude":
                        return f"|{raw_grid.z_name}|", raw_grid.z_unit
                    if key == "magnitude_db":
                        return f"|{raw_grid.z_name}|", "dB"
                    if str(key).startswith("phase"):
                        return f"Phase({raw_grid.z_name})", "deg" if "rad" not in str(key) else "rad"
                    return str(key), None

                axis_labels = tuple(mapping_label(key) for key in point_keys[:3])
                renderer = self._ensure_nd_surface_renderer()
                self._journal_operation(
                    f"3D {geometry} renderer update started", points=len(cloud.coordinates)
                )
                renderer.set_point_cloud(
                    cloud, geometry=geometry, axis_labels=axis_labels,
                    color_label=mapping_label(point_keys[3])[0],
                    color_range=limits,
                    colormap=self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
                    point_size=self.point_size_spin.value(),
                )
                renderer.set_horizontal_colorbar_visible(self.surface_top_colorbar_checkbox.isChecked())
                renderer.set_bottom_projection(self.surface_projection_checkbox.isChecked())
                renderer.set_reference_plane(
                    self.surface_reference_combo.currentData() or "off",
                    self.surface_reference_value.value(),
                )
                with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                    self.zmin_spin_nd.setValue(float(limits[0]))
                    self.zmax_spin_nd.setValue(float(limits[1]))
                self.zmin_spin_nd.setEnabled(not self.auto_range_checkbox_nd.isChecked())
                self.zmax_spin_nd.setEnabled(not self.auto_range_checkbox_nd.isChecked())
                self.nd_surface_placeholder.hide()
                self.surface_performance_label.setText(
                    f"{geometry}: {len(cloud.coordinates):,} rendered samples / {point_count:,} source points. "
                    "Point rendering is capped at 20,000 samples."
                )
                self._apply_pending_3d_camera()
                return

            renderer = self._ensure_nd_surface_renderer()
            renderer.set_geometry_type(geometry)
            shared_height_limits = None
            secondary_grid = None
            use_background_prepare = False
            if geometry == "Dual Surface":
                renderer.clear_secondary_grid()
                selected_channel = self.z_combo_nd.currentText()
                secondary_transform = self.surface_b_transform_combo.currentData() or "imag"
                secondary_grid = self._get_3d_grid(selected_channel, secondary_transform)
                primary_values = np.asarray(height_grid.z_values, dtype=np.float64)
                secondary_values = np.asarray(secondary_grid.z_values, dtype=np.float64)
                finite = np.concatenate((primary_values[np.isfinite(primary_values)],
                                         secondary_values[np.isfinite(secondary_values)]))
                if finite.size == 0:
                    raise ValueError("Dual Surface mappings contain no finite values.")
                shared_height_limits = (float(np.min(finite)), float(np.max(finite)))
                if shared_height_limits[0] == shared_height_limits[1]:
                    shared_height_limits = (shared_height_limits[0] - 0.5,
                                            shared_height_limits[1] + 0.5)

            if geometry == "Waterfall":
                sample_count = int(height_grid.z_values.size)
                if requested_policy == "Performance":
                    budget = 50_000
                elif requested_policy == "Full Resolution":
                    budget = min(2_000_000, max(8, sample_count * 2))
                elif requested_policy == "Adaptive LOD" or sample_count > 1_000_000:
                    budget = 100_000
                else:
                    budget = min(1_000_000, max(8, sample_count * 2))
                waterfall = prepare_waterfall_grid(height_grid, color_grid, max_vertices=budget)
                renderer.set_waterfall_grid(
                    waterfall, colormap=self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
                    color_range=limits, rendering_policy="Auto",
                )
                self.surface_performance_label.setText(
                    f"Waterfall: {height_grid.z_values.shape[0]:,} traces; "
                    f"{waterfall.grid.z_values.size:,} display vertices; "
                    f"frequency features retained by extrema/curvature selection."
                )
            else:
                use_background_prepare = (
                    geometry in {"Surface", "Transparent Surface"}
                    and height_grid.z_values.size > 1_000_000
                    and requested_policy != "Full Resolution"
                )
                set_grid = renderer.set_grid_async if use_background_prepare else renderer.set_grid
                set_grid(
                    height_grid, color_grid=color_grid,
                    colormap=self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP,
                    color_range=limits, rendering_policy=requested_policy,
                    **({} if use_background_prepare else {
                        "shared_height_limits": shared_height_limits,
                    }),
                )
                if secondary_grid is not None:
                    renderer.set_secondary_grid(
                        secondary_grid, opacity=self.surface_b_opacity_slider.value() / 100.0
                    )

            renderer.set_opacity(self.surface_opacity_slider.value() / 100.0)
            renderer.set_bottom_projection(self.surface_projection_checkbox.isChecked())
            renderer.set_reference_plane(
                self.surface_reference_combo.currentData() or "off",
                self.surface_reference_value.value(),
            )
            renderer.set_horizontal_colorbar_visible(self.surface_top_colorbar_checkbox.isChecked())
            self._push_nd_overlays()                         # v1.0.11: contours, cuts, traced dip / peak
            if self.surface_turntable_button.isChecked():
                self._toggle_turntable(True)
            if use_background_prepare:
                return
            self._finish_surface_render()
        except Exception as error:
            self._journal_operation(f"3D {geometry} rendering failed", error=str(error))
            self._clear_surface(self.localizer.text("viewer.surface_error", reason=str(error)))
            self.statusBar().showMessage(
                self.localizer.text("viewer.surface_error", reason=str(error)), 6000
            )

    def _rebuild_nd_color_source(self, *_args) -> None:
        self._update_geometry_controls()
        self.surface_color_transform_combo.setEnabled(
            self.surface_color_source_combo.currentData() is not None
        )
        if not self._three_d_active() or self._nd_height_grid is None:
            return
        geometry = self.geometry_combo.currentData() or "Surface"
        if geometry in {"Trajectory", "Scatter"}:
            return
        if geometry == "Waterfall":
            self._render_current_surface(self._nd_height_grid)
            return
        if self.nd_surface_renderer is not None and self.nd_surface_renderer.is_preparing:
            self._render_current_surface(self._nd_height_grid)
            return
        try:
            color_grid = self._surface_color_grid(self._nd_height_grid)
            if self.nd_surface_renderer is None:
                self._render_current_surface(self._nd_height_grid)
                return
            self.nd_surface_renderer.set_color_grid(color_grid)
            self._update_surface_color_display()
            self.surface_performance_label.setText(self.localizer.text(
                "viewer.surface_performance_details",
                source_rows=self._nd_height_grid.z_values.shape[0],
                source_columns=self._nd_height_grid.z_values.shape[1],
                render_rows=self.nd_surface_renderer.surface_grid.shape[0],
                render_columns=self.nd_surface_renderer.surface_grid.shape[1],
                policy=self.nd_surface_renderer.rendering_decision.effective.value,
                vertices=self.nd_surface_renderer.surface_grid.vertex_count,
            ))
        except Exception as error:
            self._clear_surface(self.localizer.text("viewer.surface_error", reason=str(error)))

    def _rebuild_nd_plot(self) -> None:
        if self._loading_file or self.experiment is None or self.cached is None:
            return
        z_name = self.z_combo_nd.currentText()
        x_name = self.x_combo_nd.currentText()
        y_name = self.y_combo_nd.currentData()
        if not (z_name and x_name and y_name):
            if self._three_d_active():
                self._clear_surface(self.localizer.text("viewer.surface_needs_xy"))
            return

        self._update_geometry_controls()
        transform = self.transform_combo_nd.currentData() or "raw"
        fixed = self.slice_explorer.current_fixed()

        try:
            result = self._get_3d_grid(z_name, transform)
        except SliceError as e:
            # spec §12: show a clear message, keep the existing plot untouched
            QMessageBox.warning(self, "Cannot build slice", str(e))
            return
        except ChannelNotFound as e:
            QMessageBox.warning(self, "Channel not found", str(e))
            return
        except Exception as e:
            QMessageBox.warning(self, "Slice error", f"Could not build this slice:\n\n{e}")
            return

        self._nd_height_linear = result
        if self.surface_log_z_check.isChecked():
            try:
                result = log_grid(result)
            except ValueError as error:
                self.statusBar().showMessage(str(error), 6000)
                with QSignalBlocker(self.surface_log_z_check):
                    self.surface_log_z_check.setChecked(False)
        self._nd_height_grid = result
        self._sync_nd_cut_sliders(result)
        colormap = self.colormap_combo_nd.currentText() or DEFAULT_COLORMAP
        plot_result = result
        if self._three_d_active():
            geometry = self.geometry_combo.currentData() or "Surface"
            if geometry in {"Surface", "Transparent Surface", "Dual Surface", "Waterfall"}:
                plot_result = self._surface_color_grid(result)
            elif geometry in {"Trajectory", "Scatter"}:
                raw_grid = self._get_3d_grid(z_name, "raw")
                color_key = self.point_color_mapping_combo.currentData() or "magnitude_db"
                color_values = self._point_mapping_values(z_name, raw_grid, color_key)
                plot_result = replace(result, z_values=color_values, transform=str(color_key))
        if not (self._three_d_active() and result.z_values.size > 1_000_000):
            if self.auto_range_checkbox_nd.isChecked():
                self.plot_2d_widget_nd.plot(plot_result, colormap=colormap, z_min=None, z_max=None)
                self._sync_range_spins_nd_from_widget()
            else:
                self.plot_2d_widget_nd.plot(
                    plot_result, colormap=colormap, z_min=self.zmin_spin_nd.value(),
                    z_max=self.zmax_spin_nd.value(),
                )
        self._refresh_cut_windows()
        if self._three_d_active():
            self._clear_data_table()
            self._render_current_surface(result)

    def _on_colormap_nd_changed(self, name: str) -> None:
        if not name:
            return
        self.plot_2d_widget_nd.set_colormap(name)
        if self._three_d_active():
            self._update_surface_color_display()

    def _on_auto_range_nd_toggled(self, checked: bool) -> None:
        self.zmin_spin_nd.setEnabled(not checked)
        self.zmax_spin_nd.setEnabled(not checked)
        if self.geometry_combo.currentData() in {"Trajectory", "Scatter"}:
            limits = self._surface_color_limits()
            if limits is not None:
                with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                    self.zmin_spin_nd.setValue(limits[0])
                    self.zmax_spin_nd.setValue(limits[1])
                self._update_surface_color_display(limits=limits)
            return
        if checked:
            self.plot_2d_widget_nd.auto_range_color()
            limits = self._surface_color_limits()
            if limits is not None:
                with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                    self.zmin_spin_nd.setValue(limits[0])
                    self.zmax_spin_nd.setValue(limits[1])
            self._update_surface_color_display(limits=limits)
        else:
            self.plot_2d_widget_nd.set_color_range(self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
            self._update_surface_color_display(
                limits=(self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
            )

    def _on_range_spin_nd_changed(self) -> None:
        if self.auto_range_checkbox_nd.isChecked():
            return
        self.plot_2d_widget_nd.set_color_range(self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
        self._update_surface_color_display(
            limits=(self.zmin_spin_nd.value(), self.zmax_spin_nd.value())
        )

    def _on_auto_range_nd_button_clicked(self) -> None:
        self.auto_range_checkbox_nd.blockSignals(True)
        self.auto_range_checkbox_nd.setChecked(True)
        self.auto_range_checkbox_nd.blockSignals(False)
        self.zmin_spin_nd.setEnabled(False)
        self.zmax_spin_nd.setEnabled(False)
        if self.geometry_combo.currentData() in {"Trajectory", "Scatter"}:
            limits = self._surface_color_limits()
            if limits is not None:
                with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                    self.zmin_spin_nd.setValue(limits[0])
                    self.zmax_spin_nd.setValue(limits[1])
                self._update_surface_color_display(limits=limits)
            return
        self.plot_2d_widget_nd.auto_range_color()
        limits = self._surface_color_limits()
        if limits is not None:
            with QSignalBlocker(self.zmin_spin_nd), QSignalBlocker(self.zmax_spin_nd):
                self.zmin_spin_nd.setValue(limits[0])
                self.zmax_spin_nd.setValue(limits[1])
        self._update_surface_color_display(limits=limits)

    def _apply_surface_rendering_policy(self, *_args) -> None:
        if self.nd_surface_renderer is None:
            return
        if self.geometry_combo.currentData() in {
            "Transparent Surface", "Dual Surface", "Waterfall", "Trajectory", "Scatter"
        }:
            if self._nd_height_grid is not None:
                self._render_current_surface(self._nd_height_grid)
            return
        if self.nd_surface_renderer.is_preparing and self._nd_height_grid is not None:
            self._render_current_surface(self._nd_height_grid)
            return
        requested = self.surface_rendering_combo.currentData() or "Auto"
        previous = self.nd_surface_renderer.rendering_decision
        previous_policy = previous.requested.value if previous is not None else "Auto"
        if not self._confirm_large_surface_request(self._nd_height_grid, requested):
            with QSignalBlocker(self.surface_rendering_combo):
                index = self.surface_rendering_combo.findData(previous_policy)
                self.surface_rendering_combo.setCurrentIndex(index if index >= 0 else 0)
            return
        try:
            grid = self.nd_surface_renderer.set_rendering_policy(
                requested
            )
            if grid is not None:
                decision = self.nd_surface_renderer.rendering_decision
                if decision.warning:
                    self.statusBar().showMessage(self.localizer.text("viewer.surface_large_warning"), 7000)
                self.surface_performance_label.setText(self.localizer.text(
                    "viewer.surface_performance_details",
                    source_rows=grid.source_shape[0], source_columns=grid.source_shape[1],
                    render_rows=grid.shape[0], render_columns=grid.shape[1],
                    policy=decision.effective.value, vertices=grid.vertex_count,
                ))
        except Exception as error:
            self.statusBar().showMessage(self.localizer.text("viewer.surface_error", reason=str(error)), 6000)

    def _confirm_large_surface_request(self, grid, requested: str) -> bool:
        if grid is None or requested != "Full Resolution":
            return True
        shape = (int(grid.z_values.shape[0]), int(grid.z_values.shape[1]))
        if shape in self._confirmed_full_resolution_shapes:
            return True
        from app.visualization3d.policy import resolve_rendering_policy
        decision = resolve_rendering_policy(*shape, requested)
        if not decision.warning:
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Full Resolution Safety")
        box.setText("Full Resolution may require significant memory and GPU resources.")
        box.setInformativeText(
            f"The requested surface contains {decision.source_points:,} points. "
            "Continue with the full mesh?"
        )
        box.addButton("Continue", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is None or box.buttonRole(clicked) != QMessageBox.ButtonRole.AcceptRole:
            return False
        self._confirmed_full_resolution_shapes.add(shape)
        return True

    def _on_surface_z_scale_changed(self, value: int) -> None:
        scale = value / 10.0
        self.surface_z_scale_label.setText(f"{scale:.1f}×")
        if not self.surface_z_auto_checkbox.isChecked():
            self._surface_z_scale_timer.start()

    def _on_surface_z_auto_toggled(self, automatic: bool) -> None:
        self.surface_z_scale_slider.setEnabled(not automatic)
        self.surface_z_scale_label.setText(
            self.localizer.text("viewer.auto") if automatic
            else f"{self.surface_z_scale_slider.value() / 10.0:.1f}×"
        )
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_z_scale(1.0 if automatic else self.surface_z_scale_slider.value() / 10.0)

    def _apply_surface_z_scale(self) -> None:
        if self.nd_surface_renderer is not None and not self.surface_z_auto_checkbox.isChecked():
            self.nd_surface_renderer.set_z_scale(self.surface_z_scale_slider.value() / 10.0)

    def _reset_surface_z_scale(self) -> None:
        self.surface_z_scale_slider.setValue(10)
        self.surface_z_auto_checkbox.setChecked(True)

    def _apply_surface_projection(self, *_args) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_projection(
                self.surface_projection_combo.currentData() or "perspective"
            )

    def _sync_view_cube(self) -> None:
        cube = getattr(self, "surface_view_cube", None)
        renderer = getattr(self, "nd_surface_renderer", None)
        if cube is None or renderer is None or not cube.isVisible() or not hasattr(renderer, "camera_state"):
            return
        try:
            state = renderer.camera_state()
        except Exception:
            return
        cube.set_angles(float(state.x_rotation), float(state.y_rotation))

    def _apply_view_cube_angles(self, azimuth: float, elevation: float) -> None:
        renderer = getattr(self, "nd_surface_renderer", None)
        if renderer is None or not hasattr(renderer, "camera_state"):
            return
        from dataclasses import replace as _replace

        state = renderer.camera_state()
        renderer.apply_camera_state(_replace(state, x_rotation=float(azimuth),
                                             y_rotation=max(0.0, min(90.0, float(elevation)))))

    def _orbit_from_view_cube(self, d_azimuth: float, d_elevation: float) -> None:
        renderer = getattr(self, "nd_surface_renderer", None)
        if renderer is None or not hasattr(renderer, "camera_state"):
            return
        # 2026-12-06: dragging the cube did not turn the view — each step was added to the angles the 3D graph
        # reported, which lag behind what was just set, so the steps cancelled out. The cube keeps the angles.
        cube = self.surface_view_cube
        azimuth = ((float(cube.azimuth) + d_azimuth * 0.5 + 180.0) % 360.0) - 180.0
        elevation = max(0.0, min(90.0, float(cube.elevation) + d_elevation * 0.5))
        cube.azimuth, cube.elevation = azimuth, elevation
        cube.update()
        self._apply_view_cube_angles(azimuth, elevation)

    def _set_surface_camera_preset(self, preset: str) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.set_camera_preset(preset)

    def _reset_surface_view(self) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.reset_view()

    def _view_all_surface(self) -> None:
        if self.nd_surface_renderer is not None:
            self.nd_surface_renderer.view_all()

    def _sync_range_spins_nd_from_widget(self) -> None:
        if self.plot_2d_widget_nd._z_min is None:
            return
        self.zmin_spin_nd.blockSignals(True)
        self.zmax_spin_nd.blockSignals(True)
        self.zmin_spin_nd.setValue(self.plot_2d_widget_nd._z_min)
        self.zmax_spin_nd.setValue(self.plot_2d_widget_nd._z_max)
        self.zmin_spin_nd.blockSignals(False)
        self.zmax_spin_nd.blockSignals(False)

    # ---- summary panel (Phase 9: now backed by ChannelManager.get_metadata_summary) --

    def _populate_summary(self) -> None:
        """Metadata tab content. Uses ONLY ChannelManager.get_metadata_summary()
        — a structured API over already-parsed data — never touches
        Experiment/HDF5 internals directly from the GUI (spec's
        'GUI 不可以直接 import h5py' / 'all info via core API')."""
        mgr = self.mgr
        log_channels = mgr.list_log_channels()
        primary_channel = log_channels[0].name if log_channels else None
        summary = mgr.get_metadata_summary(primary_channel)

        lines = [
            f"File name       : {summary['file_name']}",
            f"Experiment name : {summary['experiment_name']}",
            f"Format variant  : {summary['format_variant']}",
            f"Project         : {summary['project']}",
            f"User            : {summary['user']}",
            f"Tags            : {summary['tags']}",
            f"Original Labber Comment (read-only): {summary['comment']!r}",
            f"Labber version  : {summary['version']}",
            "",
            f"Step channels   : {summary['n_step_channels']}",
            f"Log channels    : {summary['n_log_channels']}",
        ]

        if summary["channel"]:
            ch = summary["channel"]
            lines += [
                "",
                f"Primary channel : {ch['name']}",
                f"  unit          : {ch['unit'] or '-'}",
                f"  instrument    : {ch['instrument'] or '-'}",
                f"  vector/complex: {ch['is_vector']} / {ch['is_complex']}",
                f"  data shape    : {ch['shape']}",
                "",
                "Dimensions:",
            ]
            for d in summary["dimensions"]:
                uniform = "uniform" if d["is_uniform"] else "non-uniform"
                step_str = f", step={d['step']:.6g}" if d["step"] is not None else ""
                lines.append(
                    f"  - {d['name']} [{d['unit'] or '-'}]: size={d['size']}, "
                    f"min={d['min']:.6g}, max={d['max']:.6g} ({uniform}{step_str})"
                )

        lines.append("")
        lines.append("Step Channels")
        lines.append("-------------")
        active_names = set(mgr.list_active_sweep_axes())
        for channel in mgr.list_step_channels():
            kind = "active sweep" if channel.name in active_names else "fixed"
            lines.append(
                f"  {channel.name} | {channel.unit or '-'} | "
                f"{channel.instrument or '-'} | {kind}"
            )
        lines.append("")
        lines.append("Log Channels")
        lines.append("------------")
        for channel in mgr.list_log_channels():
            kind = ChannelBrowser._log_kind_label(channel)
            lines.append(
                f"  {channel.name} | {channel.unit or '-'} | "
                f"{channel.instrument or '-'} | {kind}"
            )
        lines.append("")
        lines.append(f"Source file: {summary['file_path']}")

        database_id, relative_path = self._comment_context or (None, None)
        self.metadata_dialog.set_metadata(
            "\n".join(lines), self.experiment.source_path if self.experiment else None,
            database_id=database_id, relative_path=relative_path,
        )

    # ---- keyboard trace navigation (v0.9A) -------------------------------------

    def eventFilter(self, obj, event) -> bool:
        """Application-wide Up/Down key interception for sequential
        Trace navigation on the 1D Plot page. Only acts when THIS
        window is the active one (so independent Viewer windows never
        steal each other's key events) and the 1D Plot mode is
        selected (trace navigation is specific to that page).

        Wrapped defensively: during interpreter/widget teardown (e.g.
        a test that constructs a MainWindow without calling close()),
        the underlying C++ objects this filter references can already
        be destroyed while the QApplication-level filter is still
        registered, which previously caused PySide6's error-recovery
        path to redeliver the event and re-enter this method in a
        long (though finite) cascade. Any exception here is treated as
        "not our event" rather than being allowed to propagate back
        into Qt's event dispatch."""
        if obj is getattr(self, "_controls_content_watch", None) and event.type() == QEvent.Type.LayoutRequest:
            self._schedule_width_limits()                 # the sidebar's minimum width may have changed
        try:
            if (event.type() in (QEvent.Type.ShortcutOverride, QEvent.KeyPress) and self.isActiveWindow()
                    and hasattr(self, "log_entries") and event.key() == Qt.Key_Escape
                    and (self.trace_selection.selected_count > 1 or self.log_entries.check_mode)
                    and self.mode_combo.currentIndex() == 0):
                # 2026-12-05: Esc with several traces chosen goes back to one trace (the active one) and hides the
                # tick boxes; Esc keeps its usual job (reset the view) only when one trace is shown. Claiming the
                # ShortcutOverride stops the Esc shortcut from firing first.
                event.accept()
                if event.type() == QEvent.KeyPress:
                    self.log_entries.set_check_mode(False)
                    if self.trace_selection.selected_count > 1:
                        self.log_entries.select_row(self.log_entries.current_row())
                return True
            if event.type() == QEvent.KeyPress and self.isActiveWindow() and hasattr(self, "log_entries"):
                # 2026-12-05: Shift / Command / Ctrl shows the tick boxes in front of "#"
                if event.key() in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Meta):
                    self.log_entries.set_check_mode(True)
            if (
                event.type() == QEvent.KeyPress
                and self.isActiveWindow()
                and self.mode_combo.currentIndex() == 0
                and self.log_entries.row_count() > 1
            ):
                key = event.key()
                modifiers = event.modifiers()
                if modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier):
                    return False
                if key == Qt.Key_Up:
                    self._navigate_trace(-1, extend=bool(modifiers & Qt.ShiftModifier))
                    return True
                if key == Qt.Key_Down:
                    self._navigate_trace(1, extend=bool(modifiers & Qt.ShiftModifier))
                    return True
        except Exception:
            return False
        return False

    # ---- lifecycle --------------------------------------------------------

    # ---- Marks & Local Analysis: small window or sidebar ---------------------------------

    def _set_marks_docked(self, docked: bool, show: bool = True) -> None:
        """Move the Marks & Local Analysis panel between its window and the left sidebar (user's choice,
        remembered)."""
        self._marks_docked = bool(docked)
        if docked:
            if self.marks_window.isVisible():
                prefs().setValue("viewer/marks_window_geometry",
                                                              self.marks_window.saveGeometry())
            self.marks_window.hide()
            self._marks_dock_layout.addWidget(self.marks_widget)
            self.marks_dock_section.show()
        else:
            self.marks_dock_section.hide()
            self._marks_window_layout.addWidget(self.marks_widget, 1)
            if show:
                self._open_marks_window()
        self.marks_widget.show()
        prefs().setValue("viewer/marks_docked", self._marks_docked)

    def _open_marks_window(self) -> None:
        geometry = prefs().value("viewer/marks_window_geometry")
        if geometry and not self.marks_window.isVisible():
            self.marks_window.restoreGeometry(geometry)
        elif not self.marks_window.isVisible():
            top_right = self.mapToGlobal(self.rect().topRight())
            self.marks_window.move(max(0, top_right.x() - self.marks_window.width() - 24), top_right.y() + 120)
        self.marks_window.show()
        self.marks_window.raise_()
        self.marks_window.activateWindow()

    def _show_marks_panel(self) -> None:
        if getattr(self, "_marks_docked", False):
            self.controls_scroll_area.ensureWidgetVisible(self.marks_dock_section)
        elif self.marks_window.isVisible():
            self.marks_window.raise_()
            self.marks_window.activateWindow()
        else:
            self._open_marks_window()

    def _set_marks_on_top(self, enabled: bool) -> None:
        visible = self.marks_window.isVisible()
        self.marks_window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(enabled))
        if visible:
            self.marks_window.show()
        prefs().setValue("viewer/marks_on_top", bool(enabled))

    def _confirm_closing_fitting(self) -> bool:
        """Analysis windows normally run in the separate process and survive this Viewer.
        While a Network Workspace keeps them here, ask before they are closed with it."""
        if self._three_d_in_process():                    # tests / LABLOGVIEWER_3D_PROCESS=0
            return True
        shown = [window for window in self._yig_fitting_windows.values() if window.isVisible()]
        if not shown:
            return True
        answer = QMessageBox.question(
            self, "YIG analysis is open",
            "The YIG analysis window of this Viewer will close and any fit in progress stops "
            "(its settings are saved). Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Yes

    def closeEvent(self, event) -> None:
        if not self._confirm_closing_fitting():
            event.ignore()
            return
        if getattr(self, "marks_window", None) is not None and self.marks_window.isVisible():
            prefs().setValue("viewer/marks_window_geometry",
                                                          self.marks_window.saveGeometry())
            self.marks_window.hide()
        if getattr(self, "_network_mirror", False) and not getattr(self, "_network_closing", False):
            # Closing a Client mirror means leaving the session. Accept the close
            # (so quitting the app is never blocked) and disconnect right after.
            from PySide6.QtCore import QTimer
            from app.network.workspace import workspace

            self._network_closing = True
            QTimer.singleShot(0, workspace().disconnect)
        if self._three_d_window is not None:
            self._three_d_window.close()
        if getattr(self, "_three_d_process", None) is not None:
            self._three_d_process.detach()               # analysis windows (and their fits) keep running
        for job in tuple(self._animation_jobs):
            timer = job.get("timer")
            if timer is not None:
                timer.stop()
            worker = job["worker"]
            worker.cancel()
            worker.finish()
            job["session"].close()
            job["progress"].close()
        self._animation_jobs.clear()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        if self._node_antinode_window is not None:
            self._node_antinode_window.close()
            self._node_antinode_window = None
        for window in tuple(self._yig_fitting_windows.values()):
            window.close()
        self._yig_fitting_windows.clear()
        self.metadata_dialog.flush_comment()
        for window in self._cut_windows.values():
            window.close()
        self._flush_display_state()
        self._persist_all_marks()
        if not self._restoring_session:
            self.workspace_state_changed.emit()
        if self.experiment is not None:
            self.experiment.close()
        super().closeEvent(event)
        if event.isAccepted():
            self._release_three_d_hooks()
            from app.gui.disposal import dispose_widgets

            dispose_widgets(self)
            self._disposed = True  # late signals (e.g. app-wide settings) must not redraw a torn-down plot
