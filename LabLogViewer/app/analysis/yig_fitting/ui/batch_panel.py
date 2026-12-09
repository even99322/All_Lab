"""連續擬合結果面板：結果表 + 參數變化圖 + 單片擬合圖"""
from app.palette import STATUS
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QCheckBox, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QSplitter, QAbstractItemView, QTabWidget,
)

from .plots import ParamPlotWidget, LegacyFitPlotWidget as FitPlotWidget, AllParamsPlotWidget

X_MODES = [("track", "Tracked Frequency 1"), ("track2", "Tracked Frequency 2"), ("axis", "Sweep Axis"), ("index", "Slice Index")]
COLS = ["#", "Slice", "Sweep", "Track 1", "Track 2", "R²", "nfev", "Status"]


class BatchPanel(QWidget):
    rowSelected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        # v1.1.0: the plot toolbar wraps to a new line in a narrow window instead of cutting its labels off.
        from PySide6.QtWidgets import QWidget
        from app.gui.flow_layout import WrapRow
        bar_host = WrapRow(self, spacing=6)
        lay.addWidget(bar_host)
        bar = bar_host.flow
        self.cmb_param = QComboBox()
        self.cmb_param.setMinimumWidth(140)
        self.cmb_x = QComboBox()
        for key, label in X_MODES:
            self.cmb_x.addItem(label, key)
        self.chk_err = QCheckBox("Error Bars")
        self.chk_err.setChecked(True)
        self.chk_skip_fixed = QCheckBox("Hide Fixed Parameters")
        self.chk_skip_fixed.setChecked(True)
        self.chk_ok_only = QCheckBox("Successful Only")
        self.chk_track = QCheckBox("Show Trajectory on 2D Map")
        self.chk_track.setChecked(True)
        self.chk_live = QCheckBox("Show Latest Slice Live")
        self.chk_live.setChecked(True)
        self.btn_to_p0 = QPushButton("Selected Fit → Initial")
        self.btn_goto = QPushButton("Preview Selected Slice")
        self.btn_export = QPushButton("Export CSV")
        self.btn_import = QPushButton("Load CSV")
        self.btn_clear = QPushButton("Clear")
        for label, combo in (("Y:", self.cmb_param), ("X:", self.cmb_x)):
            pair = QWidget(bar_host)
            pair_layout = QHBoxLayout(pair)
            pair_layout.setContentsMargins(0, 0, 0, 0)
            pair_layout.setSpacing(4)
            pair_layout.addWidget(QLabel(label))
            pair_layout.addWidget(combo)
            bar.addWidget(pair)
        for wdg in (self.chk_err, self.chk_ok_only, self.chk_skip_fixed, self.chk_track, self.chk_live):
            bar.addWidget(wdg)
        bar.addStretch()
        from PySide6.QtWidgets import QToolButton
        from app.gui.plot_interaction import PlotInteractionControls
        from app.icons import make_icon_only
        from app.theme import ANALYSIS_ICON_SIZE
        self.plot_controls = PlotInteractionControls(self, ANALYSIS_ICON_SIZE, zoom=True)
        for wdg in (self.plot_controls.btn_share, self.plot_controls.scope_label, self.plot_controls.scope_combo):
            wdg.hide()
        bar.addWidget(self.plot_controls)
        self.plot_tools_row = bar
        self.plot_buttons = []
        for name, text, method in (("view_all", "View All", "view_all"), ("copy", "Copy Plot", "copy_plot"),
                                   ("save", "Save Plot...", "save_plot_dialog")):
            button = make_icon_only(QToolButton(self), name, text, ANALYSIS_ICON_SIZE, flat=True)
            button.clicked.connect(lambda _c=False, m=method: getattr(self._active_plot(), m)())
            bar.addWidget(button)
            self.plot_buttons.append(button)
        # Buttons on their own row so their labels are never cut off in a narrow window.
        buttons = QHBoxLayout()
        lay.addLayout(buttons)  # attach first: widgets added to a loose layout are owned by it in the bindings, and moving them later crashes
        for wdg in (self.btn_to_p0, self.btn_goto, self.btn_export, self.btn_import, self.btn_clear):
            wdg.setMinimumWidth(wdg.sizeHint().width())
            buttons.addWidget(wdg)
        buttons.addStretch()

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._on_sel)

        self.param_plot = ParamPlotWidget()
        self.all_plot = AllParamsPlotWidget()
        self.fit_plot = FitPlotWidget(min_height=460)
        self.param_plot.pointClicked.connect(self.select_row)
        self.all_plot.pointClicked.connect(self.select_row)
        from .plots import wire_navigation
        self._last_plot = self.fit_plot
        for plot in (self.all_plot, self.param_plot, self.fit_plot):
            plot.canvas.mpl_connect("button_press_event", lambda _e, p=plot: setattr(self, "_last_plot", p))
        wire_navigation(self.plot_controls, lambda: [p.toolbar for p in (self.all_plot, self.param_plot, self.fit_plot)])
        from .plots import attach_readout, readout_label
        self.readout = readout_label(self)
        attach_readout(self.readout, [p.canvas for p in (self.all_plot, self.param_plot, self.fit_plot)])
        self.plot_tools_row.addWidget(self.readout)

        # 參數圖：全部參數（小圖陣列）/ 單一參數
        self.plot_tabs = QTabWidget()
        self.plot_tabs.addTab(self.all_plot, "All Parameters")
        self.plot_tabs.addTab(self.param_plot, "Single Parameter")

        plots = QSplitter(Qt.Orientation.Vertical)
        plots.addWidget(self.plot_tabs)
        plots.addWidget(self.fit_plot)
        plots.setStretchFactor(0, 2)
        plots.setStretchFactor(1, 3)
        plots.setSizes([520, 380])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(self.table)
        main.addWidget(plots)
        main.setStretchFactor(0, 1)
        main.setStretchFactor(1, 3)
        main.setSizes([380, 1000])
        lay.addWidget(main)

    def _active_plot(self):
        """The plot the toolbar buttons act on: the last one clicked (the result fit by default)."""
        return getattr(self, "_last_plot", None) or self.fit_plot

    # ------------------------------------------------------------------
    def set_params(self, names, units):
        cur = self.cmb_param.currentData()
        self.cmb_param.blockSignals(True)
        self.cmb_param.clear()
        for n, u in zip(names, units):
            self.cmb_param.addItem(f"{n} [{u}]" if u else n, n)
        self.cmb_param.addItem("R² (magnitude)", "__r2")
        self.cmb_param.addItem("R² (complex)", "__r2c")
        self.cmb_param.addItem("Reduced χ²", "__chi2")
        i = self.cmb_param.findData(cur)
        self.cmb_param.setCurrentIndex(max(i, 0))
        self.cmb_param.blockSignals(False)

    def set_track_header(self, label, label2=None):
        self.table.setHorizontalHeaderItem(3, QTableWidgetItem(label))
        self.table.setHorizontalHeaderItem(4, QTableWidgetItem(label2 or "Track 2"))
        self.table.setColumnHidden(4, label2 is None)

    def set_axis_header(self, label):
        self.table.setHorizontalHeaderItem(2, QTableWidgetItem(label))

    def clear(self):
        self.table.setRowCount(0)
        self.param_plot.clear()
        self.all_plot.clear()
        self.fit_plot.fig.clear()
        self.fit_plot.canvas.draw_idle()

    def add_row(self, rec, track_val, track_val2=None):
        r = self.table.rowCount()
        self.table.insertRow(r)
        status = rec["msg"] or ("Good" if rec["ok"] else "Failed")

        def fmt(v):
            return "" if v is None or not np.isfinite(v) else f"{v:.7g}"
        vals = [str(r), str(rec["idx"]), f"{rec['axis_val']:.6g}", fmt(track_val), fmt(track_val2),
                "" if not np.isfinite(rec["r2"]) else f"{rec['r2']:.5f}",
                str(rec["nfev"]), status]
        color = None if rec["ok"] else (QColor(*STATUS["batch_skipped"]) if rec.get("skipped")
                                        else QColor(*STATUS["batch_failed"]))
        for c, v in enumerate(vals):
            it = QTableWidgetItem(v)
            if color is not None:
                it.setBackground(color)
            self.table.setItem(r, c, it)
        return r

    def selected_row(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def select_row(self, r):
        if 0 <= r < self.table.rowCount():
            self.table.selectRow(r)
            self.table.scrollToItem(self.table.item(r, 0))

    def _on_sel(self):
        r = self.selected_row()
        if r is not None:
            self.rowSelected.emit(r)

    def all_mode(self):
        return self.plot_tabs.currentWidget() is self.all_plot
