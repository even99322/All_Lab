"""YIG Mirror Analysis workspace layout."""
from PySide6.QtCore import QEvent, QObject, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QPushButton, QLabel,
    QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QSplitter, QTabWidget, QToolButton, QButtonGroup,
    QPlainTextEdit, QSlider, QScrollArea, QProgressBar, QLineEdit, QStackedWidget, QFrame, QSizePolicy,
)

from .plots import DataPlotWidget
from .analysis_pane import FitPlotWidget
from .param_table import ParamTable
from .batch_panel import BatchPanel
from .phase_panel import PhasePanel
from .roll_table import RollTable
from .latex_view import FormulaImage
from ..core.batch import INIT_MODES
from app.localization import get_localization_manager
from app.gui.fonts import mono_family
from app.gui.flow_layout import WrapRow


class _CurrentPageStack(QStackedWidget):
    """Sized by the page on show, not by the widest page (the step settings differ a lot in width)."""

    def sizeHint(self):  # noqa: N802 - Qt API
        page = self.currentWidget()
        return page.sizeHint() if page is not None else super().sizeHint()

    def minimumSizeHint(self):  # noqa: N802 - Qt API
        page = self.currentWidget()
        return page.minimumSizeHint() if page is not None else super().minimumSizeHint()


class _OverlayHost(QWidget):
    """The plots' area; tells the window when it is resized so the settings panel can follow."""
    resized = Signal()

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self.resized.emit()


class _PanelMover(QObject):
    """Unpinned settings panel (v1.1.0): drag its title strip to move it, drag its right / bottom edge
    to resize it. It stays inside the plots' area; the place is remembered (prefs)."""

    EDGE = 7
    HEADER = 30

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.panel = window.settings_panel
        self.panel.setMouseTracking(True)
        self.panel.installEventFilter(self)
        self._drag = None                              # (kind, press point in area, start rect)

    def _active(self) -> bool:
        w = self.window
        return not w.btn_settings_pin.isChecked() and not getattr(w, "_portrait", False)

    def _kind(self, pos) -> str | None:
        rect = self.panel.rect()
        right = pos.x() >= rect.width() - self.EDGE
        bottom = pos.y() >= rect.height() - self.EDGE
        if right and bottom:
            return "corner"
        if right:
            return "right"
        if bottom:
            return "bottom"
        if pos.y() <= self.HEADER:
            return "move"
        return None

    def eventFilter(self, watched, event):  # noqa: N802 - Qt API
        kind = event.type()
        if watched is not self.panel or kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove,
                                                       QEvent.Type.MouseButtonRelease, QEvent.Type.Leave):
            return False
        if not self._active():
            self.panel.unsetCursor()
            return False
        if kind == QEvent.Type.Leave:
            if self._drag is None:
                self.panel.unsetCursor()
            return False
        pos = event.position().toPoint()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            part = self._kind(pos)
            if part is None:
                return False
            self._drag = (part, self.panel.mapToParent(pos), QRect(self.panel.geometry()))
            if part == "move":
                self.panel.setCursor(Qt.CursorShape.ClosedHandCursor)
            return True
        if kind == QEvent.Type.MouseMove:
            if self._drag is None:
                part = self._kind(pos)
                shape = {"move": Qt.CursorShape.OpenHandCursor, "right": Qt.CursorShape.SizeHorCursor,
                         "bottom": Qt.CursorShape.SizeVerCursor, "corner": Qt.CursorShape.SizeFDiagCursor}.get(part)
                if shape is None:
                    self.panel.unsetCursor()
                else:
                    self.panel.setCursor(shape)
                return False
            part, start, rect = self._drag
            delta = self.panel.mapToParent(pos) - start
            new = QRect(rect)
            if part == "move":
                new.moveTo(rect.topLeft() + delta)
            if part in ("right", "corner"):
                new.setWidth(rect.width() + delta.x())
            if part in ("bottom", "corner"):
                new.setHeight(rect.height() + delta.y())
            self.window._float_rect = self.window._clamp_float(new)
            self.panel.setGeometry(self.window._float_rect)
            return True
        if kind == QEvent.Type.MouseButtonRelease and self._drag is not None:
            self._drag = None
            self.panel.setCursor(Qt.CursorShape.OpenHandCursor if self._kind(pos) == "move" else Qt.CursorShape.ArrowCursor)
            self.window._save_float_rect()
            return True
        return False


class MainWindow(QMainWindow):
    closing = Signal()
    step_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.localizer = get_localization_manager()
        self.setWindowTitle("YIG Mirror Analysis")
        self.resize(1500, 950)
        self.setMinimumSize(960, 620)
        from .trust_dialog import install as install_trust_prompt
        install_trust_prompt()                 # unknown .py models ask before they run
        self._build()
        from app.settings.dialog import install_settings_menu
        self.settings_menu = install_settings_menu(self)
        from app.gui.network_panel import install_network_bar

        install_network_bar(self)
        self.localizer.bind(self)

    def closeEvent(self, ev):
        self.closing.emit()
        super().closeEvent(ev)

    # Steps of the two analysis kinds; the topic steps are added by the analysis window (EP, BIC, GSE, Band Gap).
    GENERAL_STEPS = (("single", "1", "Single Fit"), ("batch", "2", "Continuous Fit"),
                     ("phase", "3", "Phase / Node"), ("global", "4", "Global Linked Fit"))

    def _build(self):
        self.data_group = self._build_data_group()
        self.clean_group = self._build_clean_group()
        self.formula_group = self._build_formula_group()
        self.option_group = self._build_option_group()
        self.action_group = self._build_action_group()
        self.output_group = self._build_output_group()
        self.batch_group = self._build_batch_group()

        self.tabs = QTabWidget()
        self.tabs.setObjectName("analysisPages")
        self.data_plot = DataPlotWidget()
        self.fit_plot = FitPlotWidget()
        self.tabs.addTab(self.data_plot, "Data Preview")
        self.tabs.addTab(self.fit_plot, "Fit Results")
        self.batch_panel = BatchPanel()
        self.tabs.addTab(self.batch_panel, "Continuous Fit")
        self.phase_panel = PhasePanel()
        self.tabs.addTab(self.phase_panel, "Phase / Node")
        self.tabs.tabBar().hide()              # the step list and the view buttons choose the page

        self.table = ParamTable()
        self.txt_result = QPlainTextEdit()
        self.txt_result.setReadOnly(True)
        self.txt_result.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.txt_result.setStyleSheet(f"font-family: '{mono_family()}';")

        # parameter table: left column under the steps; fit report: right column under the settings
        self.param_box = QWidget()
        tv = QVBoxLayout(self.param_box)
        tv.setContentsMargins(0, 0, 0, 0)
        table_label = QLabel("Parameter Table (expressions such as pi, pi/2, np.deg2rad(30) are accepted)")
        table_label.setWordWrap(True)
        tv.addWidget(table_label)
        tv.addWidget(self.table, 1)
        from PySide6.QtWidgets import QHeaderView
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)   # readable values; scroll sideways
        header.setStretchLastSection(True)
        self.report_box = QWidget()
        rv_ = QVBoxLayout(self.report_box)
        rv_.setContentsMargins(0, 0, 0, 0)
        rv_.addWidget(QLabel("Fit Report"))
        rv_.addWidget(self.txt_result, 1)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(160)
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.lbl_engine = QLabel("Fitting engine: starting...")
        self.statusBar().addPermanentWidget(self.lbl_engine)
        self.statusBar().addPermanentWidget(self.progress)
        self._build_shell()

    # ------------------------------------------------------------------ new layout
    def _build_shell(self):
        """Top bar (General / Topic Analysis) · shared data strip · [steps | view | this step's settings] · action bar.

        Every widget built by the group builders above is placed somewhere here; nothing is dropped."""
        self._steps = {}
        self._mode = "general"
        self._current_step = {"general": "single", "topic": "ep"}
        self._syncing = False

        # -- top bar
        self.top_bar = QWidget()
        self.top_bar.setObjectName("analysisTopBar")
        top = QHBoxLayout(self.top_bar)
        top.setContentsMargins(8, 6, 8, 4)
        self.mode_general = QToolButton()
        self.mode_general.setText("General Analysis")
        self.mode_general.setToolTip("General fitting with the full tool set: single, continuous, phase / Node and global fits")
        self.mode_topic = QToolButton()
        self.mode_topic.setText("Topic Analysis")
        self.mode_topic.setToolTip("Analyses for one physics topic: EP, BIC / dark states, Giant Spin Ensemble, Band Gap")
        self.mode_group = QButtonGroup(self)
        for button, key in ((self.mode_general, "general"), (self.mode_topic, "topic")):
            button.setCheckable(True)
            button.setObjectName(f"analysisMode_{key}")
            button.setMinimumWidth(110)
            self.mode_group.addButton(button)
            button.clicked.connect(lambda _c=False, k=key: self.set_mode(k))
        self.mode_general.setChecked(True)
        top.addWidget(self.mode_general)
        top.addWidget(self.mode_topic)
        top.addSpacing(12)
        top.addWidget(self.btn_open)
        top.addWidget(self.lbl_file, 1)
        self.top_tools = QHBoxLayout()           # annotation pen and similar window tools
        top.addLayout(self.top_tools)
        self.btn_output_toggle = QToolButton()
        self.btn_output_toggle.setText("Settings & Output")
        self.btn_output_toggle.setToolTip("Output folder, automatic saving, and saving / loading the analysis settings")
        self.btn_output_toggle.setCheckable(True)
        top.addWidget(self.btn_output_toggle)
        self.btn_output_toggle.hide()            # v1.1.0: all of it is in the export window now

        # -- shared data strip (the former DATA group)
        self.data_strip = WrapRow(spacing=10)          # v1.1.0: as tall as its lines (never inflates the window)
        self.data_strip.setObjectName("analysisDataStrip")
        flow = self.data_strip.flow
        flow.setContentsMargins(8, 2, 8, 2)

        def field(label, *widgets, tip=""):
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(4)
            if label:
                lay.addWidget(QLabel(label))
            for wdg in widgets:
                lay.addWidget(wdg)
            if tip:
                box.setToolTip(tip)
            flow.addWidget(box)
            return box

        self.slider_idx.setMinimumWidth(120)
        for combo in (self.cmb_s, self.cmb_axis):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            combo.setMinimumContentsLength(12)
        field("S Parameter", self.cmb_s)
        field("Sweep Axis", self.cmb_axis)
        field("Axis Scale", self.spin_scale)
        field("Slice", self.slider_idx, self.spin_idx)
        field("Frequency Start", self.spin_f1)
        field("Frequency Stop", self.spin_f2)
        field("", self.btn_full, self.lbl_npts)
        field("", self.chk_zoom)
        self.btn_clean_toggle = QToolButton()
        self.btn_clean_toggle.setText("Preprocessing")
        self.btn_clean_toggle.setToolTip("Hampel outlier filter and manual exclusions (used by every step)")
        self.btn_clean_toggle.setCheckable(True)
        field("", self.btn_clean_toggle)
        hint = QLabel("Drag on the 1D trace to select a frequency range; click the 2D map to select a slice.")
        hint.setObjectName("analysisHint")
        field("", hint)
        self.data_group.setParent(self.top_bar)    # emptied: its widgets now live in the strip
        self.data_group.hide()

        # rows the strip can open
        self.clean_group.setVisible(False)
        self.btn_clean_toggle.toggled.connect(self.clean_group.setVisible)
        self.output_row = QWidget()
        out = QHBoxLayout(self.output_row)
        out.setContentsMargins(8, 0, 8, 0)
        out.addWidget(self.output_group, 1)
        self.settings_group = QGroupBox("SETTINGS")
        sg = QVBoxLayout(self.settings_group)
        sg.addWidget(self.btn_save_cfg)
        sg.addWidget(self.btn_load_cfg)
        sg.addStretch()
        out.addWidget(self.settings_group)
        self.output_row.setVisible(False)                # v1.1.0: kept for its widgets, never shown

        # -- step row: this mode's steps, then the view buttons of the current step
        self.nav = QWidget()
        self.nav.setObjectName("analysisSteps")
        nav_lay = QHBoxLayout(self.nav)
        nav_lay.setContentsMargins(6, 2, 6, 2)
        nav_lay.setSpacing(10)
        self.nav_stack = _CurrentPageStack()
        nav_lay.addWidget(self.nav_stack, 1)
        self._nav_pages = {}
        self.step_group = QButtonGroup(self)
        self.step_group.setExclusive(True)
        for mode in ("general", "topic"):
            page = QWidget()
            lay = QHBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(3)
            lay.addStretch()                           # add_step puts the buttons before it
            self.nav_stack.addWidget(page)
            self._nav_pages[mode] = page
        self.view_bar = QWidget()
        self.view_bar.setObjectName("analysisViews")
        self.view_layout = QHBoxLayout(self.view_bar)
        self.view_layout.setContentsMargins(0, 0, 0, 0)
        self.view_group = QButtonGroup(self)
        nav_lay.addWidget(self.view_bar)

        # -- plots over the results (parameter table | fit report), both full width
        self.right_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.right_splitter.addWidget(self.param_box)
        self.right_splitter.addWidget(self.report_box)
        self.right_splitter.setChildrenCollapsible(False)
        self.right_splitter.setSizes([700, 420])
        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.addWidget(self.tabs)
        self.main_splitter.addWidget(self.right_splitter)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(7)
        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setSizes([700, 200])

        # -- this step's settings: a panel pulled out from the left edge over the plots (pinned: beside them)
        self.side_stack = _CurrentPageStack()
        self.control_scroll = QScrollArea()
        self.control_scroll.setWidget(self.side_stack)
        self.control_scroll.setWidgetResizable(True)
        self.control_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.main_area = _OverlayHost()
        area = QHBoxLayout(self.main_area)
        self._main_area_layout = area
        area.setContentsMargins(4, 0, 4, 0)
        area.setSpacing(4)
        self.btn_settings = QToolButton()
        self.btn_settings.setObjectName("analysisSettingsEdge")
        self.btn_settings.setText("⚙")
        self.btn_settings.setToolTip("Show this step's settings")
        self.btn_settings.setCheckable(True)
        self.btn_settings.setFixedWidth(28)
        self.btn_settings.setStyleSheet("font-size: 17px;")
        self.btn_settings.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        area.addWidget(self.btn_settings)
        self.settings_spacer = QWidget()               # holds the place of a pinned panel
        self.settings_spacer.hide()
        area.addWidget(self.settings_spacer)
        area.addWidget(self.main_splitter, 1)
        self.settings_panel = QFrame(self.main_area)
        self.settings_panel.setObjectName("analysisSettingsPanel")
        self.settings_panel.setFrameShape(QFrame.Shape.StyledPanel)
        self.settings_panel.setAutoFillBackground(True)
        panel = QVBoxLayout(self.settings_panel)
        panel.setContentsMargins(6, 4, 6, 6)
        panel.setSpacing(4)
        head = QHBoxLayout()
        panel.addLayout(head)                          # attach before adding widgets (see batch_panel)
        head.addWidget(QLabel("Settings"))
        head.addStretch()
        self.btn_settings_pin = QToolButton()
        self.btn_settings_pin.setText("📌")
        self.btn_settings_pin.setToolTip("Pin: keep the settings open beside the plots instead of over them")
        self.btn_settings_pin.setCheckable(True)
        head.addWidget(self.btn_settings_pin)
        self.btn_settings_close = QToolButton()
        self.btn_settings_close.setText("✕")
        self.btn_settings_close.setToolTip("Close the settings")
        head.addWidget(self.btn_settings_close)
        panel.addWidget(self.control_scroll, 1)
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        shadow = QGraphicsDropShadowEffect(self.settings_panel)
        shadow.setBlurRadius(18)
        shadow.setOffset(2, 2)
        self.settings_panel.setGraphicsEffect(shadow)
        self.settings_panel.hide()
        self.btn_settings_pin.setChecked(True)          # opens pulled out beside the plots; close or unpin it any time
        self.btn_settings.setChecked(True)
        self._settings_width = 360
        self._has_side = True
        self._float_rect = self._load_float_rect()        # v1.1.0: where the unpinned panel was left
        self._panel_mover = _PanelMover(self)
        self.main_area.resized.connect(self._place_settings)
        self.btn_settings.toggled.connect(lambda _on: self._place_settings())
        self.btn_settings_pin.toggled.connect(lambda _on: self._place_settings())
        self.btn_settings_close.clicked.connect(lambda: self.btn_settings.setChecked(False))

        # -- action bar (one page per step)
        self.action_stack = QStackedWidget()
        self.action_stack.setObjectName("analysisActions")

        root = QWidget()
        rv = QVBoxLayout(root)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        for wdg in (self.top_bar, self.data_strip, self.clean_group, self.nav):
            rv.addWidget(wdg)
        rv.addWidget(self.main_area, 1)
        rv.addWidget(self.action_stack)
        self.setCentralWidget(root)

        self._add_general_steps()
        self.tabs.currentChanged.connect(self._page_changed)
        self.set_mode("general")

    def _place_settings(self):
        """Position the settings panel: over the plots, or (pinned) beside them."""
        open_ = self.btn_settings.isChecked() and self._has_side
        pinned = self.btn_settings_pin.isChecked()
        if getattr(self, "_portrait", False):
            self._arrange_side_page(self.side_stack.currentWidget(), True)
            height = self._portrait_settings_height()
            self.settings_spacer.setMinimumWidth(0)
            self.settings_spacer.setMaximumWidth(16777215)
            self.settings_spacer.setFixedHeight(height)
            self.settings_spacer.setVisible(open_ and pinned)
            self.settings_panel.setVisible(open_)
            if open_:
                top = self.btn_settings.geometry().bottom() + 4
                self.settings_panel.setGeometry(0, top, self.main_area.width(), height)
                self.settings_panel.raise_()
            return
        width = self._settings_width
        self.settings_spacer.setFixedWidth(width)
        self.settings_spacer.setVisible(open_ and pinned)
        self.settings_panel.setVisible(open_)
        if open_:
            x = self.btn_settings.geometry().right() + 4
            docked = QRect(x, 0, width, max(100, self.main_area.height()))
            if pinned:
                self.settings_panel.setGeometry(docked)
            else:                                       # unpinned: wherever the user dragged it
                if self._float_rect is None:            # first time: a little off the edge, 80 % tall
                    self._float_rect = QRect(x + 12, 12, width, int(docked.height() * 0.8))
                self._float_rect = self._clamp_float(self._float_rect)
                self.settings_panel.setGeometry(self._float_rect)
            self.settings_panel.raise_()

    # ---- unpinned settings panel: moved and resized inside the plots' area (v1.1.0) ----------------
    def _clamp_float(self, rect: QRect) -> QRect:
        area = self.main_area.rect()
        width = max(260, min(rect.width(), area.width()))
        height = max(160, min(rect.height(), area.height()))
        left = max(0, min(rect.x(), area.width() - width))
        top = max(0, min(rect.y(), area.height() - height))
        return QRect(left, top, width, height)

    def _load_float_rect(self):
        try:
            from app.core.prefs import prefs
            value = prefs().value("analysis/settings_panel_float", "")
            parts = [int(float(v)) for v in str(value).split(",")] if value else []
            return QRect(*parts) if len(parts) == 4 else None
        except Exception:  # noqa: BLE001 - a bad saved value just means the default place
            return None

    def _save_float_rect(self) -> None:
        rect = self._float_rect
        if rect is None:
            return
        try:
            from app.core.prefs import prefs
            prefs().setValue("analysis/settings_panel_float", f"{rect.x()},{rect.y()},{rect.width()},{rect.height()}")
        except Exception:  # noqa: BLE001
            pass

    # ---- portrait screens (v1.0.11): plots on top, this step's settings in columns at the bottom -----
    def _screen_is_portrait(self) -> bool:
        override = getattr(self, "_portrait_override", None)
        if override is not None:
            return override
        screen = self.screen()
        if screen is None:
            return False
        geometry = screen.geometry()
        return geometry.height() > geometry.width()

    def _portrait_settings_height(self) -> int:
        side = self.side_stack.currentWidget()
        needed = (side.sizeHint().height() if side is not None else 260) + 40
        return max(200, min(needed, int(self.main_area.height() * 0.42)))

    def _update_orientation(self) -> None:
        if not hasattr(self, "_main_area_layout"):
            return
        portrait = self._screen_is_portrait()
        if portrait == getattr(self, "_portrait", False):
            return
        self._portrait = portrait
        from app.gui.portrait import apply_portrait_margin

        apply_portrait_margin(self, portrait)       # the bottom of a portrait monitor is hard to see
        area = self._main_area_layout
        area.setDirection(QBoxLayout.Direction.TopToBottom if portrait else QBoxLayout.Direction.LeftToRight)
        for widget in (self.btn_settings, self.settings_spacer, self.main_splitter):
            area.removeWidget(widget)
        order = ((self.main_splitter, 1), (self.btn_settings, 0), (self.settings_spacer, 0)) if portrait else \
            ((self.btn_settings, 0), (self.settings_spacer, 0), (self.main_splitter, 1))
        for widget, stretch in order:
            area.addWidget(widget, stretch)
        if portrait:
            self.btn_settings.setMinimumWidth(0)
            self.btn_settings.setMaximumWidth(16777215)
            self.btn_settings.setFixedHeight(22)
            self.btn_settings.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.btn_settings.setMinimumHeight(0)
            self.btn_settings.setMaximumHeight(16777215)
            self.btn_settings.setFixedWidth(28)
            self.btn_settings.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            self.settings_spacer.setMinimumHeight(0)
            self.settings_spacer.setMaximumHeight(16777215)
        for index in range(self.side_stack.count()):        # portrait: the settings groups in columns
            self._arrange_side_page(self.side_stack.widget(index), portrait)
        self.control_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff if portrait else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        if portrait:
            self._landscape_fit_sizes = (self.main_splitter.sizes(), self.right_splitter.sizes())
        else:
            sizes = getattr(self, "_landscape_fit_sizes", None)
            if sizes:
                self.main_splitter.setSizes(sizes[0])
                self.right_splitter.setSizes(sizes[1])
        self._place_settings()
        QTimer.singleShot(0, self._fit_portrait_sizes)

    # v1.1.0: as many columns as the width holds (each group keeps its full width); the rest wrap below
    def _side_columns_width(self) -> int:
        bar = self.control_scroll.verticalScrollBar().sizeHint().width()
        return max(200, self.main_area.width() - bar - 16)

    def _arrange_side_page(self, page, portrait: bool) -> None:
        layout = page.layout() if page is not None else None
        if not isinstance(layout, QBoxLayout):
            return
        groups = getattr(page, "_lv_groups", None)
        if groups is None:
            groups = [layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget()]
            page._lv_groups = groups
            page._lv_columns = 0
        if not groups:
            return
        count = 0
        if portrait:
            widest = max(group.minimumSizeHint().width() for group in groups) + 8
            count = max(1, min(len(groups), self._side_columns_width() // max(widest, 1)))
        if count == getattr(page, "_lv_columns", 0):
            return
        page._lv_columns = count
        while layout.count():                                    # take everything out (groups stay alive)
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None and widget not in groups:
                widget.hide()
                widget.deleteLater()                             # an old column holder
        if not count:                                            # landscape: one column, as built
            layout.setDirection(QBoxLayout.Direction.TopToBottom)
            for group in groups:
                layout.addWidget(group)
            layout.addStretch()
            return
        layout.setDirection(QBoxLayout.Direction.LeftToRight)
        heights = [group.sizeHint().height() for group in groups]
        target = sum(heights) / count
        columns, current, filled = [], [], 0
        for group, height in zip(groups, heights):                # reading order, columns of about equal height
            if current and filled + height / 2 > target and len(columns) < count - 1:
                columns.append(current)
                current, filled = [], 0
            current.append(group)
            filled += height
        columns.append(current)
        for members in columns:
            holder = QWidget(page)
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            for group in members:
                column.addWidget(group)
            column.addStretch()
            layout.addWidget(holder, 1)
            holder.show()

    def _fit_portrait_sizes(self) -> None:
        if not getattr(self, "_portrait", False):
            return
        self._arrange_side_page(self.side_stack.currentWidget(), True)
        self._place_settings()
        total = sum(self.main_splitter.sizes()) or self.main_splitter.height()
        if total < 400 or not self.right_splitter.isVisible():
            return
        table = max(260, int(total * 0.24))
        self.main_splitter.setSizes([total - table, table])
        width = max(400, self.right_splitter.width())
        self.right_splitter.setSizes([int(width * 0.62), width - int(width * 0.62)])

    def showEvent(self, event):  # noqa: N802 - Qt API
        super().showEvent(event)
        self._update_orientation()

    def moveEvent(self, event):  # noqa: N802 - Qt API
        super().moveEvent(event)
        self._update_orientation()

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if getattr(self, "_portrait", False):
            QTimer.singleShot(0, self._fit_portrait_sizes)

    @staticmethod
    def _column(*widgets):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(6, 6, 6, 6)
        for wdg in widgets:
            lay.addWidget(wdg)
        lay.addStretch()
        for label in page.findChildren(QLabel):
            label.setWordWrap(True)
        return page

    @staticmethod
    def _bar(*items):
        """Action bar: widgets, "|" for a separator, None for a gap before the last group.

        v1.1.0: the bar wraps to a second line in a narrow window (portrait screen) instead of cutting the
        button labels off."""
        bar = WrapRow(spacing=6)
        lay = bar.flow
        lay.setContentsMargins(8, 4, 8, 6)
        for item in items:
            if item is None:
                lay.addSpacing(18)
            elif item == "|":
                line = QFrame()
                line.setFrameShape(QFrame.Shape.VLine)
                line.setFrameShadow(QFrame.Shadow.Sunken)
                lay.addWidget(line)
            else:
                lay.addWidget(item)
        return bar

    def _add_general_steps(self):
        p = self.phase_panel
        # v1.1.0: one summary report (PDF + tables + plots) from any General step
        self.report_buttons = []
        for _ in range(4):
            button = QPushButton("Export Summary Report…")
            button.setObjectName("analysisSummaryReport")
            button.setToolTip("One folder with a summary PDF (how the fit works and every result), the CSV tables "
                              "and the plots of this session")
            self.report_buttons.append(button)
        r1, r2, r3, r4 = self.report_buttons
        single_side = self._column(self.formula_group, self.option_group)
        self.action_group.setParent(self.top_bar)  # emptied: its buttons are in the action bar / Settings & Output
        self.action_group.hide()
        self.add_step("single", "general", "1", "Single Fit",
                      views=[("Data Preview", self.data_plot), ("Fit Results", self.fit_plot)],
                      side=single_side,
                      bar=self._bar(self.btn_guess, self.btn_preview, self.btn_fit, self.btn_cancel,
                                    self.lbl_fit_progress, "|", self.btn_apply, self.btn_copy, None, self.btn_export, r1),
                      bottom=True, strip=True)
        bp = self.batch_panel
        self.add_step("batch", "general", "2", "Continuous Fit",
                      views=[("Continuous Fit", bp), ("Data Preview", self.data_plot)],
                      side=self._column(self.batch_group),
                      bar=self._bar(self.btn_batch, self.btn_batch_cancel, self.batch_progress, "|",
                                    bp.btn_to_p0, bp.btn_goto, bp.btn_import, bp.btn_clear, None, bp.btn_export, r2),
                      bottom=True, strip=True)
        p.scroll.hide()                        # its groups now sit in the Phase / Node and Global steps
        self.add_step("phase", "general", "3", "Phase / Node",
                      views=[("Phase / Node", p), ("Data Preview", self.data_plot)],
                      side=self._column(p.map_group, p.line_group, p.coarse_group, p.link_group),
                      bar=self._bar(p.btn_estimate, p.btn_link_batch, "|", p.btn_redraw, None, p.btn_export_points, r3),
                      bottom=True, strip=True)
        self.add_step("global", "general", "4", "Global Linked Fit",
                      views=[("Phase / Node", p), ("Data Preview", self.data_plot)],
                      side=self._column(p.global_group),
                      bar=self._bar(p.btn_global, p.btn_global_cancel, p.lbl_gprog, "|", p.btn_apply_shared,
                                    p.btn_to_batch, None, p.btn_export, r4),
                      bottom=True, strip=True)

    def add_step(self, key, mode, number, label, views, side=None, bar=None, bottom=False, strip=False):
        """Register one step. ``views`` = [(label, page widget)]; pages not yet in ``tabs`` are added to it."""
        for title, page in views:
            if self.tabs.indexOf(page) < 0:
                self.tabs.addTab(page, title)
        button = QToolButton()
        button.setText(f"{number}  {label}")
        button.setCheckable(True)
        button.setObjectName(f"analysisStep_{key}")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.clicked.connect(lambda _c=False, k=key: self.show_step(k))
        self.step_group.addButton(button)
        lay = self._nav_pages[mode].layout()
        lay.insertWidget(lay.count() - 1, button)
        if side is not None:
            self.side_stack.addWidget(side)
        if bar is not None:
            self.action_stack.addWidget(bar)
        self._steps[key] = dict(mode=mode, label=label, views=list(views), side=side, bar=bar,
                                bottom=bottom, strip=strip, button=button)
        return button

    def step(self):
        return self._current_step[self._mode]

    def set_mode(self, mode):
        self._mode = mode
        self.mode_general.setChecked(mode == "general")
        self.mode_topic.setChecked(mode == "topic")
        self.nav_stack.setCurrentWidget(self._nav_pages[mode])
        key = self._current_step[mode]
        if key not in self._steps:
            key = next((k for k, st in self._steps.items() if st["mode"] == mode), None)
        if key is not None:
            self.show_step(key)

    def show_step(self, key, page=None):
        st = self._steps[key]
        self._mode = st["mode"]
        self._current_step[self._mode] = key
        self.mode_general.setChecked(self._mode == "general")
        self.mode_topic.setChecked(self._mode == "topic")
        self.nav_stack.setCurrentWidget(self._nav_pages[self._mode])
        st["button"].setChecked(True)
        # view buttons
        # old view buttons: Qt deletes them (deleteLater) while they keep their parent. Giving them
        # setParent(None) as well would hand them to Python too, and a second delete corrupts memory
        # (random crashes a few windows later).
        for button in self.view_group.buttons():
            self.view_group.removeButton(button)
            self.view_layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        while self.view_layout.count():
            item = self.view_layout.takeAt(0)            # the stretch: owned by Python from here on
            del item
        target = page if page is not None and any(v is page for _t, v in st["views"]) else st["views"][0][1]
        if len(st["views"]) > 1:
            for title, view in st["views"]:
                button = QToolButton()
                button.setText(title)
                button.setCheckable(True)
                button.setChecked(view is target)
                button.clicked.connect(lambda _c=False, v=view: self.tabs.setCurrentWidget(v))
                self.view_group.addButton(button)
                self.view_layout.addWidget(button)
            self.view_layout.addStretch()
        self.view_bar.setVisible(len(st["views"]) > 1)
        self._has_side = st["side"] is not None
        self.control_scroll.setVisible(self._has_side)
        self.btn_settings.setVisible(self._has_side)
        self.right_splitter.setVisible(st["bottom"])          # parameter table and fit report
        if self._has_side:
            self.side_stack.setCurrentWidget(st["side"])
            self.side_stack.updateGeometry()
            bar = self.control_scroll.verticalScrollBar().sizeHint().width()
            self._settings_width = min(560, max(320, st["side"].minimumSizeHint().width() + bar + 18))
        self.action_stack.setVisible(st["bar"] is not None)
        if st["bar"] is not None:
            self.action_stack.setCurrentWidget(st["bar"])
            for index in range(self.action_stack.count()):   # v1.1.0: the stack is as tall as the bar shown
                page = self.action_stack.widget(index)
                page.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Fixed if page is st["bar"] else QSizePolicy.Policy.Ignored)
            self.action_stack.updateGeometry()
        self.data_strip.setVisible(st["strip"])
        self.clean_group.setVisible(st["strip"] and self.btn_clean_toggle.isChecked())
        self._place_settings()
        self._syncing = True
        try:
            self.tabs.setCurrentWidget(target)
        finally:
            self._syncing = False
        self.step_changed.emit(key)

    def _page_changed(self, _index):
        """Code (or a restored session) switched the page directly: follow it with the step list."""
        if self._syncing:
            return
        page = self.tabs.currentWidget()
        current = self._steps.get(self.step())
        if current and any(v is page for _t, v in current["views"]):
            for button in self.view_group.buttons():
                button.setChecked(False)
            for button, (_t, view) in zip(self.view_group.buttons(), current["views"]):
                button.setChecked(view is page)
            return
        for key, st in self._steps.items():
            if any(v is page for _t, v in st["views"]):
                self.show_step(key, page)
                return

    def _build_data_group(self):
        g = QGroupBox("DATA")
        gl = QGridLayout(g)
        self.btn_open = QPushButton("Source: Current Viewer Data")
        self.btn_open.setEnabled(False)
        self.btn_open.setToolTip("The analysis window uses a read-only snapshot of its source Viewer Data.")
        self.lbl_file = QLabel("No Data loaded")
        self.lbl_file.setWordWrap(True)
        self.cmb_s = QComboBox()
        self.cmb_axis = QComboBox()
        self.spin_scale = QDoubleSpinBox()
        self.spin_scale.setDecimals(6)
        self.spin_scale.setRange(-1e12, 1e12)
        self.spin_scale.setValue(1.0)
        self.spin_scale.setKeyboardTracking(False)
        self.slider_idx = QSlider(Qt.Orientation.Horizontal)
        self.spin_idx = QSpinBox()
        self.spin_f1 = QDoubleSpinBox()
        self.spin_f2 = QDoubleSpinBox()
        for sp in (self.spin_f1, self.spin_f2):
            sp.setDecimals(6)
            sp.setRange(0, 1e4)
            sp.setSuffix(" GHz")
            sp.setKeyboardTracking(False)
        self.btn_full = QPushButton("Full Range")
        self.lbl_npts = QLabel("")
        self.chk_zoom = QCheckBox("Preview follows fit range")
        self.chk_zoom.setChecked(True)
        r = 0
        gl.addWidget(self.btn_open, r, 0, 1, 3); r += 1
        gl.addWidget(self.lbl_file, r, 0, 1, 3); r += 1
        gl.addWidget(QLabel("S Parameter"), r, 0); gl.addWidget(self.cmb_s, r, 1, 1, 2); r += 1
        gl.addWidget(QLabel("Sweep Axis"), r, 0); gl.addWidget(self.cmb_axis, r, 1, 1, 2); r += 1
        gl.addWidget(QLabel("Axis Scale"), r, 0); gl.addWidget(self.spin_scale, r, 1, 1, 2); r += 1
        gl.addWidget(QLabel("Slice"), r, 0); gl.addWidget(self.slider_idx, r, 1); gl.addWidget(self.spin_idx, r, 2); r += 1
        gl.addWidget(QLabel("Frequency Start"), r, 0); gl.addWidget(self.spin_f1, r, 1, 1, 2); r += 1
        gl.addWidget(QLabel("Frequency Stop"), r, 0); gl.addWidget(self.spin_f2, r, 1, 1, 2); r += 1
        gl.addWidget(self.btn_full, r, 1); gl.addWidget(self.lbl_npts, r, 2); r += 1
        gl.addWidget(self.chk_zoom, r, 0, 1, 3); r += 1
        gl.addWidget(QLabel("Drag on the 1D trace to select a frequency range; click the 2D map to select a slice."), r, 0, 1, 3)
        return g

    def _build_clean_group(self):
        g = QGroupBox("PREPROCESSING")
        cl = QGridLayout(g)
        self.chk_spike = QCheckBox("Hampel outlier filter")
        self.spin_sp_half = QSpinBox()
        self.spin_sp_half.setRange(2, 500)
        self.spin_sp_half.setValue(5)
        self.spin_sp_half.setSuffix(" points")
        self.spin_sp_half.setToolTip("Half-width of the rolling median window.")
        self.spin_sp_k = QDoubleSpinBox()
        self.spin_sp_k.setRange(1.0, 1000.0)
        self.spin_sp_k.setDecimals(1)
        self.spin_sp_k.setValue(5.0)
        self.spin_sp_k.setSuffix(" σ")
        self.spin_sp_k.setToolTip("Outlier threshold in local-noise standard deviations.")
        self.spin_sp_dil = QSpinBox()
        self.spin_sp_dil.setRange(0, 100)
        self.spin_sp_dil.setValue(1)
        self.spin_sp_dil.setSuffix(" points")
        self.spin_sp_dil.setToolTip("Additional points excluded on each side of a detected spike.")
        self.cmb_sp_comp = QComboBox()
        self.cmb_sp_comp.addItem("Magnitude |S|", "abs")
        self.cmb_sp_comp.addItem("Magnitude, Re, Im", "all")
        self.txt_excl = QLineEdit()
        self.txt_excl.setPlaceholderText("Excluded frequency ranges (GHz), e.g. 3.0564-3.0569, 3.0528-3.0532")
        self.chk_excl_drag = QCheckBox("Drag on trace to add exclusion range")
        self.btn_excl_clear = QPushButton("Clear Exclusions")
        self.lbl_clean = QLabel("")
        r = 0
        cl.addWidget(self.chk_spike, r, 0, 1, 3); r += 1
        cl.addWidget(QLabel("Window Half-Width"), r, 0); cl.addWidget(self.spin_sp_half, r, 1, 1, 2); r += 1
        cl.addWidget(QLabel("Threshold"), r, 0); cl.addWidget(self.spin_sp_k, r, 1, 1, 2); r += 1
        cl.addWidget(QLabel("Dilation"), r, 0); cl.addWidget(self.spin_sp_dil, r, 1, 1, 2); r += 1
        cl.addWidget(QLabel("Components"), r, 0); cl.addWidget(self.cmb_sp_comp, r, 1, 1, 2); r += 1
        cl.addWidget(QLabel("Manual Exclusion"), r, 0); cl.addWidget(self.txt_excl, r, 1, 1, 2); r += 1
        cl.addWidget(self.chk_excl_drag, r, 0, 1, 2); cl.addWidget(self.btn_excl_clear, r, 2); r += 1
        cl.addWidget(self.lbl_clean, r, 0, 1, 3)
        return g

    def _build_formula_group(self):
        g = QGroupBox("FIT MODEL")
        fl = QGridLayout(g)
        self.btn_formula = QPushButton("Load Model .py...")
        self.btn_reload = QPushButton("Reload Model")
        self.btn_builder = QPushButton("Model Builder...")
        self.btn_builder.setToolTip("Define an ideal S-parameter model and optionally include Fano phase and environment terms.")
        self.lbl_formula = QLabel("No model loaded")
        self.lbl_formula.setWordWrap(True)
        self.cmb_func = QComboBox()
        self.lbl_sig = QLabel("")
        self.lbl_sig.setWordWrap(True)
        self.btn_library = QPushButton("Model Library...")
        self.btn_library.setStyleSheet("font-weight: bold;")
        self.btn_library.setToolTip("Choose a saved model and view its equation and notes.")
        self.btn_add_lib = QPushButton("Add to Library")
        self.img_formula = FormulaImage(fontsize=14, max_height=160, fit_width=True)
        self.img_formula.setVisible(False)
        self.lbl_lib_notes = QLabel("")
        self.lbl_lib_notes.setWordWrap(True)
        self.lbl_lib_notes.setVisible(False)
        fl.addWidget(self.btn_library, 0, 0); fl.addWidget(self.btn_builder, 0, 1)
        fl.addWidget(self.btn_formula, 1, 0); fl.addWidget(self.btn_reload, 1, 1)
        fl.addWidget(self.lbl_formula, 2, 0, 1, 2)
        fl.addWidget(QLabel("Model Function"), 3, 0); fl.addWidget(self.cmb_func, 3, 1)
        fl.addWidget(self.lbl_sig, 4, 0, 1, 2)
        fl.addWidget(self.img_formula, 5, 0, 1, 2)
        fl.addWidget(self.lbl_lib_notes, 6, 0, 1, 2)
        fl.addWidget(self.btn_add_lib, 7, 0, 1, 2)
        return g

    def _build_option_group(self):
        g = QGroupBox("FIT SETTINGS")
        sl = QGridLayout(g)
        self.chk_weight = QCheckBox("Resonance weighting: σ = |S| + ε")
        self.chk_weight.setChecked(True)
        self.spin_eps = QDoubleSpinBox()
        self.spin_eps.setDecimals(4); self.spin_eps.setRange(1e-4, 10); self.spin_eps.setValue(0.05)
        self.cmb_method = QComboBox(); self.cmb_method.addItems(["trf", "dogbox"])
        self.cmb_loss = QComboBox(); self.cmb_loss.addItems(["linear", "soft_l1", "huber", "cauchy", "arctan"])
        self.spin_maxfev = QSpinBox(); self.spin_maxfev.setRange(100, 10_000_000); self.spin_maxfev.setValue(300000)
        self.cmb_tol = QComboBox(); self.cmb_tol.addItems(["1e-12", "1e-10", "1e-8", "1e-6"])
        sl.addWidget(self.chk_weight, 0, 0, 1, 2)
        sl.addWidget(QLabel("ε"), 1, 0); sl.addWidget(self.spin_eps, 1, 1)
        sl.addWidget(QLabel("method"), 2, 0); sl.addWidget(self.cmb_method, 2, 1)
        sl.addWidget(QLabel("loss"), 3, 0); sl.addWidget(self.cmb_loss, 3, 1)
        sl.addWidget(QLabel("maxfev"), 4, 0); sl.addWidget(self.spin_maxfev, 4, 1)
        sl.addWidget(QLabel("ftol / xtol"), 5, 0); sl.addWidget(self.cmb_tol, 5, 1)
        return g

    def _build_action_group(self):
        g = QGroupBox("SINGLE FIT")
        al = QGridLayout(g)
        self.btn_guess = QPushButton("Auto Guess")
        self.btn_preview = QPushButton("Preview Initial Fit")
        self.btn_fit = QPushButton("Start Fit")
        self.btn_fit.setStyleSheet("font-weight: bold; padding: 6px;")
        self.btn_cancel = QPushButton("Cancel")
        self.lbl_fit_progress = QLabel("")
        self.btn_apply = QPushButton("Fitted → Initial")
        self.btn_copy = QPushButton("Copy Fit Report")
        self.btn_save_cfg = QPushButton("Save Settings")
        self.btn_load_cfg = QPushButton("Load Settings")
        self.btn_export = QPushButton("Export Result CSV")
        al.addWidget(self.btn_guess, 0, 0); al.addWidget(self.btn_preview, 0, 1)
        al.addWidget(self.btn_fit, 1, 0); al.addWidget(self.btn_cancel, 1, 1)
        al.addWidget(self.lbl_fit_progress, 2, 0, 1, 2)
        al.addWidget(self.btn_apply, 3, 0); al.addWidget(self.btn_copy, 3, 1)
        al.addWidget(self.btn_save_cfg, 4, 0); al.addWidget(self.btn_load_cfg, 4, 1)
        al.addWidget(self.btn_export, 5, 0, 1, 2)
        return g

    def _build_output_group(self):
        g = QGroupBox("OUTPUT")
        ol = QGridLayout(g)
        self.txt_outdir = QLineEdit()
        self.txt_outdir.setPlaceholderText("Blank uses fit_results beside the source Data.")
        self.btn_outdir = QPushButton("Browse...")
        self.btn_outdir_open = QPushButton("Open")
        self.lbl_outdir = QLabel("")
        self.lbl_outdir.setWordWrap(True)
        self.chk_auto_single = QCheckBox("Save single-fit CSV and plot automatically")
        self.chk_auto_batch = QCheckBox("Export Continuous Fit results automatically")
        # v1.1.0: a common name for every output (folder + file prefix) and the report language
        self.txt_out_name = QLineEdit()
        self.txt_out_name.setObjectName("analysisOutputName")
        self.txt_out_name.setPlaceholderText("Optional: folder and file names start with it")
        self.cmb_report_lang = QComboBox()
        self.cmb_report_lang.setObjectName("analysisReportLanguage")
        from ..report_lang import LANGUAGE_NAMES, program_language
        for code, label in LANGUAGE_NAMES.items():
            self.cmb_report_lang.addItem(label, code)
        self.cmb_report_lang.setCurrentIndex(self.cmb_report_lang.findData(program_language()))
        # v1.1.0: folder, common name and report language are asked when exporting (ExportDialog); these
        # widgets only hold the last answers (automatic saves use them) and are not shown.
        from .export_dialog import remembered
        last = remembered()
        self.txt_outdir.setText(last["folder"])
        self.txt_out_name.setText(last["name"])
        self.cmb_report_lang.setCurrentIndex(max(0, self.cmb_report_lang.findData(last["language"])))
        for hidden in (self.txt_outdir, self.btn_outdir, self.btn_outdir_open, self.txt_out_name,
                       self.cmb_report_lang):
            hidden.setParent(g)
            hidden.hide()
        ol.addWidget(self.lbl_outdir, 0, 0, 1, 3)
        ol.addWidget(self.chk_auto_single, 1, 0, 1, 3)
        ol.addWidget(self.chk_auto_batch, 2, 0, 1, 3)
        return g

    def ask_export(self, *, report=False, default_folder="", preview=None, title="Export"):
        """Ask folder, common name (and the report language); None when cancelled (v1.1.0)."""
        from .export_dialog import ExportDialog

        dialog = ExportDialog(self, report=report, default_folder=default_folder, preview=preview, title=title,
                              auto_saves=(self.chk_auto_single, self.chk_auto_batch),
                              settings_buttons=(self.btn_save_cfg.click, self.btn_load_cfg.click))
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return None
        values = dialog.values()
        self.txt_outdir.setText(dialog.folder.text().strip())
        self.txt_out_name.setText(values["name"])
        if values["language"]:
            self.cmb_report_lang.setCurrentIndex(self.cmb_report_lang.findData(values["language"]))
        return values

    def report_language(self) -> str:
        """The language chosen for reports (defaults to the program language)."""
        return self.cmb_report_lang.currentData() or "zh"

    def output_common_name(self) -> str:
        from ..cpaep.report import clean_prefix
        return clean_prefix(self.txt_out_name.text())

    def _build_batch_group(self):
        g = QGroupBox("CONTINUOUS FIT SETTINGS")
        bl = QGridLayout(g)
        self.spin_b_start = QSpinBox()
        self.spin_b_end = QSpinBox()
        self.btn_b_start_cur = QPushButton("Current")
        self.btn_b_end_cur = QPushButton("Current")
        self.spin_b_step = QSpinBox()
        self.spin_b_step.setRange(1, 100000)
        self.cmb_b_track = QComboBox()
        self.cmb_b_track2 = QComboBox()
        self.spin_b_w2 = QDoubleSpinBox()
        self.spin_b_w2.setDecimals(4)
        self.spin_b_w2.setRange(0.0001, 1e6)
        self.spin_b_w2.setValue(10.0)
        self.spin_b_w2.setSuffix(" MHz")
        self.spin_b_w2.setKeyboardTracking(False)
        self.btn_b_w2_same = QPushButton("= Window 1")
        self.spin_b_off2 = QDoubleSpinBox()
        self.spin_b_off2.setDecimals(4)
        self.spin_b_off2.setRange(-1e6, 1e6)
        self.spin_b_off2.setSuffix(" MHz")
        self.spin_b_off2.setKeyboardTracking(False)
        self.cmb_b_init = QComboBox()
        for key, label in INIT_MODES.items():
            self.cmb_b_init.addItem(label, key)
        self.chk_b_bound = QCheckBox("Bound frequency parameters to fit window")
        self.chk_b_bound.setChecked(True)
        self.spin_b_r2 = QDoubleSpinBox()
        self.spin_b_r2.setDecimals(3)
        self.spin_b_r2.setRange(-10, 1)
        self.spin_b_r2.setSingleStep(0.05)
        self.spin_b_r2.setValue(0.9)
        self.chk_b_stop = QCheckBox("Stop on failure")
        self.roll_table = RollTable()
        self.chk_roll_clip = QCheckBox("Keep rolling bounds within parameter bounds")
        self.lbl_b_window = QLabel("")
        self.lbl_b_window.setWordWrap(True)
        self.btn_batch = QPushButton("Start Continuous Fit")
        self.btn_batch.setStyleSheet("font-weight: bold; padding: 6px;")
        self.btn_batch_cancel = QPushButton("Cancel")
        self.batch_progress = QProgressBar()
        self.batch_progress.setFormat("%v / %m")
        self.batch_progress.setValue(0)

        r = 0
        bl.addWidget(QLabel("Start Slice"), r, 0); bl.addWidget(self.spin_b_start, r, 1); bl.addWidget(self.btn_b_start_cur, r, 2); r += 1
        bl.addWidget(QLabel("End Slice"), r, 0); bl.addWidget(self.spin_b_end, r, 1); bl.addWidget(self.btn_b_end_cur, r, 2); r += 1
        bl.addWidget(QLabel("Stride"), r, 0); bl.addWidget(self.spin_b_step, r, 1, 1, 2); r += 1
        bl.addWidget(QLabel("Tracking Parameter 1"), r, 0); bl.addWidget(self.cmb_b_track, r, 1, 1, 2); r += 1
        bl.addWidget(QLabel("Tracking Parameter 2"), r, 0); bl.addWidget(self.cmb_b_track2, r, 1, 1, 2); r += 1
        bl.addWidget(QLabel("Window 2 Width"), r, 0); bl.addWidget(self.spin_b_w2, r, 1); bl.addWidget(self.btn_b_w2_same, r, 2); r += 1
        bl.addWidget(QLabel("Window 2 Offset"), r, 0); bl.addWidget(self.spin_b_off2, r, 1, 1, 2); r += 1
        bl.addWidget(QLabel("Initial Guess Source"), r, 0); bl.addWidget(self.cmb_b_init, r, 1, 1, 2); r += 1
        bl.addWidget(QLabel("R² Threshold"), r, 0); bl.addWidget(self.spin_b_r2, r, 1, 1, 2); r += 1
        bl.addWidget(self.chk_b_bound, r, 0, 1, 3); r += 1
        bl.addWidget(self.chk_b_stop, r, 0, 1, 3); r += 1
        lbl_roll = QLabel("Rolling parameter tracking (e.g. φ): use the previous value or extrapolation with local bounds.")
        lbl_roll.setWordWrap(True)
        bl.addWidget(lbl_roll, r, 0, 1, 3); r += 1
        bl.addWidget(self.roll_table, r, 0, 1, 3); r += 1
        bl.addWidget(self.chk_roll_clip, r, 0, 1, 3); r += 1
        bl.addWidget(self.lbl_b_window, r, 0, 1, 3); r += 1
        bl.addWidget(self.btn_batch, r, 0, 1, 2); bl.addWidget(self.btn_batch_cancel, r, 2); r += 1
        bl.addWidget(self.batch_progress, r, 0, 1, 3); r += 1
        note = QLabel("Window 1 follows Tracking Parameter 1 using the current fit-window width.\n"
                      "Optional Window 2 follows Tracking Parameter 2 with a fixed width and offset.\n"
                      "When enabled, fits use the union of both windows; the first slice uses the parameter-table initial values.")
        note.setWordWrap(True)
        bl.addWidget(note, r, 0, 1, 3)
        return g
