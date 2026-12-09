"""Fixed Rotation / Third dimension controls of the Viewer's Plot config."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from app.core.plot_config import (
    DELAY_UNITS, MAX_DELAY_PORTS, OPERATIONS, THIRD_OPERATIONS, PlotConfig, zna_total_ns,
)
from app.gui.digit_spinbox import DigitSpinBox

_DELAY_FIELDS = ("phase_delay_ns", "phase_delay_advanced", "phase_delay_port1_ns", "phase_delay_port2_ns",
                 "phase_delay_port3_ns", "phase_delay_port4_ns", "phase_delay_unit", "phase_delay_auto")
_DELAY_DECIMALS = {"s": 13, "ms": 10, "µs": 7, "ns": 4, "ps": 1}       # 0.1 ps in every unit
_DELAY_LIMIT_NS = 1e5


class PlotConfigPanel(QWidget):
    """Edits one PlotConfig; emits ``changed`` (debounced) and ``calculate_requested``."""

    changed = Signal()
    calculate_requested = Signal(str)      # "phase_delay" | "rotation_per_x" | "fixed_rotation"
    db_toggled = Signal(bool)              # "Plot in dB" ticked / unticked
    third_channel_selected = Signal(str)   # the user picked another heatmap Y axis

    def __init__(self, mode: str, parent=None):
        super().__init__(parent)
        self.mode = mode
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self.changed.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.fixed_group = QGroupBox("Fixed Rotation")
        form = QFormLayout(self.fixed_group)
        form.setContentsMargins(8, 4, 8, 6)               # compact: the 2D sidebar fits without scrolling
        form.setVerticalSpacing(4)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        # Phase delay — remove the electrical (cable) delay τ: z·exp(+i·2π·f·τ), f = the X axis.
        # The box shows the TOTAL delay of the trace on screen: what the ZNA already removed (its port
        # offsets, recorded in the file and already in the data) + the extra delay removed here.
        self._delay = PlotConfig()                 # the delay part of the config being edited
        self._pair: tuple[int, int] | None = None  # S-parameter ports of the trace on screen
        self._zna: dict[int, float] = {}           # ZNA port offsets in this file (ns)
        self._undo_state: dict | None = None
        self.phase_delay_spin = DigitSpinBox()
        self.phase_delay_spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.phase_delay_spin.setObjectName("phaseDelaySpin")
        self.phase_delay_spin.setToolTip(
            "Total electrical delay τ of this trace: the ZNA port offsets already in the data + the extra "
            "delay removed here as z·exp(+i·2π·f·τ).\n"
            "Click the box, then scroll or press ↑↓: the digit left of the cursor (or the last selected "
            "digit) changes; Shift = 10×."
        )
        self.phase_delay_unit_combo = QComboBox()
        self.phase_delay_unit_combo.setObjectName("phaseDelayUnit")
        for unit in DELAY_UNITS:
            self.phase_delay_unit_combo.addItem(unit, unit)
        self.phase_delay_unit_combo.setCurrentText("ns")
        self.phase_delay_auto = QPushButton("Auto")
        self.phase_delay_auto.setObjectName("phaseDelayAuto")
        self.phase_delay_auto.setCheckable(True)
        self.phase_delay_auto.setToolTip(
            "Find the delay that makes the whole phase smooth (no 360° jumps without unwrapping), again "
            "whenever the trace on screen changes. Typing or scrolling a value turns it off."
        )
        self.phase_delay_calc = self.phase_delay_auto      # older name
        self.phase_delay_undo = QToolButton()
        self.phase_delay_undo.setObjectName("phaseDelayUndo")
        self.phase_delay_undo.setText("↶")
        self.phase_delay_undo.setToolTip("Undo the last Phase delay change")
        self.phase_delay_undo.setVisible(False)
        delay_row = QWidget()
        delay_layout = QHBoxLayout(delay_row)
        delay_layout.setContentsMargins(0, 0, 0, 0)
        delay_layout.setSpacing(2)
        delay_layout.addWidget(self.phase_delay_spin, 1)
        delay_layout.addWidget(self.phase_delay_unit_combo)
        delay_layout.addWidget(self.phase_delay_auto)
        delay_layout.addWidget(self.phase_delay_undo)
        form.addRow("Phase delay", delay_row)
        self.phase_delay_advanced_check = QCheckBox("Per port")
        self.phase_delay_advanced_check.setObjectName("phaseDelayAdvanced")
        self.phase_delay_advanced_check.setToolTip(
            "Show and set the delay of each VNA port. A trace Sij gets port i + port j (S11: 2 × port 1)."
        )
        self.phase_delay_note = QLabel("")
        self.phase_delay_note.setObjectName("phaseDelayNote")
        self.phase_delay_note.setStyleSheet("color: palette(placeholder-text);")
        self.phase_delay_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.phase_delay_note.setMinimumWidth(1)       # never widens the sidebar; full text in the tooltip
        note_row = self.phase_delay_note_row = QWidget()
        note_layout = QHBoxLayout(note_row)
        note_layout.setContentsMargins(0, 0, 0, 0)
        note_layout.addWidget(self.phase_delay_advanced_check)
        self.ports_button = QToolButton()
        self.ports_button.setObjectName("phaseDelayPortsButton")
        self.ports_button.setText("Ports…")
        self.ports_button.setToolTip("Show the delay of each VNA port")
        self.ports_button.clicked.connect(self._open_ports_popup)
        self.ports_button.setVisible(False)
        note_layout.addWidget(self.ports_button)
        note_layout.addWidget(self.phase_delay_note, 1)
        form.addRow(note_row)
        self.port_rows: dict[int, tuple[QWidget, DigitSpinBox, QLabel]] = {}
        self.ports_box = QWidget()
        ports_form = QFormLayout(self.ports_box)
        ports_form.setContentsMargins(12, 0, 0, 0)
        ports_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for port in range(1, MAX_DELAY_PORTS + 1):
            spin = DigitSpinBox()
            spin.setObjectName(f"phaseDelayPort{port}")
            spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            spin.setToolTip("Total delay of this port: its ZNA offset (already in the data) + the extra delay set here")
            zna_label = QLabel("")
            zna_label.setStyleSheet("color: palette(placeholder-text);")
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(spin, 1)
            row_layout.addWidget(zna_label)
            ports_form.addRow(f"Port {port}", row)
            self.port_rows[port] = (row, spin, zna_label)
            spin.valueChanged.connect(lambda value, p=port: self._port_edited(p, value))
        # The per-port boxes live in a small pop-up under the Per port line (closes on a click outside), so
        # ticking Per port never makes the sidebar longer.
        self.ports_popup = QFrame(self, Qt.WindowType.Popup)
        self.ports_popup.setObjectName("phaseDelayPortsPopup")
        self.ports_popup.setFrameShape(QFrame.Shape.StyledPanel)
        popup_layout = QVBoxLayout(self.ports_popup)
        popup_layout.setContentsMargins(8, 6, 8, 8)
        popup_layout.setSpacing(4)
        popup_title = QLabel("Delay of each port (Sij = port i + port j)")
        popup_title.setStyleSheet("color: palette(placeholder-text);")
        popup_layout.addWidget(popup_title)
        popup_layout.addWidget(self.ports_box)
        self.ports_box.layout().setContentsMargins(0, 0, 0, 0)
        self.ports_popup.hide()
        self.phase_delay_advanced_check.clicked.connect(lambda on: on and self._open_ports_popup())
        self.phase_delay_spin.valueChanged.connect(self._total_edited)
        self.phase_delay_unit_combo.currentIndexChanged.connect(self._unit_changed)
        self.phase_delay_advanced_check.toggled.connect(self._advanced_toggled)
        self.phase_delay_auto.toggled.connect(self._auto_toggled)
        self.phase_delay_undo.clicked.connect(self._undo_delay)
        self.rotation_per_x_spin = self._angle_spin(1e6)
        self.rotation_per_x_calc = QPushButton("Calculate")
        form.addRow("Rotation/x", self._with_button(self.rotation_per_x_spin, self.rotation_per_x_calc))
        self.fixed_rotation_spin = self._angle_spin(1e4)
        self.fixed_rotation_calc = QPushButton("Calculate")
        form.addRow("Fixed Rotation", self._with_button(self.fixed_rotation_spin, self.fixed_rotation_calc))
        self.auto_rotate_check = QCheckBox("Auto-rotate")
        self.auto_rotate_check.setToolTip(
            "Rotate every trace so that its main axis of variation lies on the real axis"
        )
        form.addRow(self.auto_rotate_check)
        self.unwrap_angle_check = QCheckBox("Unwrap angle")
        self.unwrap_angle_check.setToolTip("Remove 360° jumps of a Phase map along X")
        self.db_row = QWidget()                       # Plot in dB and the unwrap switch share one line
        self._db_row_layout = QHBoxLayout(self.db_row)
        self._db_row_layout.setContentsMargins(0, 0, 0, 0)
        form.addRow(self.db_row)
        self.plot_in_db_check = QCheckBox("Plot in dB")
        self.plot_in_db_check.setToolTip(
            "Show the Magnitude in dB (20·log10). Only available when the plotted quantity is Magnitude"
        )
        self.plot_in_db_check.setEnabled(False)
        self.plot_in_db_check.toggled.connect(self.db_toggled.emit)
        self._db_row_layout.addWidget(self.plot_in_db_check)
        self._db_row_layout.addWidget(self.unwrap_angle_check)
        self._db_row_layout.addStretch(1)
        self.operation_combo = QComboBox()
        for name in OPERATIONS:
            self.operation_combo.addItem(name)
        form.addRow("Operation", self.operation_combo)
        self.bins_spin = QSpinBox()
        self.bins_spin.setRange(2, 100000)
        self.bins_spin.setValue(50)
        form.addRow("Bins", self.bins_spin)
        self.smooth_spin = QSpinBox()
        self.smooth_spin.setRange(1, 10001)
        self.smooth_spin.setToolTip("Running average over this many points (1 = off)")
        form.addRow("Smooth", self.smooth_spin)
        layout.addWidget(self.fixed_group)

        self.show_individual_check = QCheckBox("Show individual")
        self.show_individual_check.setChecked(True)
        self.show_individual_check.setToolTip("Draw every selected trace; off draws only the active trace")
        self.traces_group = QGroupBox("Traces")
        traces_layout = QVBoxLayout(self.traces_group)
        traces_layout.addWidget(self.show_individual_check)
        layout.addWidget(self.traces_group)

        self.third_group = QGroupBox("Third dimension")
        third = QFormLayout(self.third_group)
        third.setContentsMargins(8, 4, 8, 6)
        third.setVerticalSpacing(4)
        third.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.third_channel_combo = QComboBox()
        self.third_channel_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.third_channel_combo.setMinimumWidth(110)
        third.addRow("Channel", self.third_channel_combo)
        self.third_operation_combo = QComboBox()
        for name in THIRD_OPERATIONS:
            self.third_operation_combo.addItem(name)
        third.addRow("Operation", self.third_operation_combo)
        self.third_smooth_spin = QSpinBox()
        self.third_smooth_spin.setRange(1, 10001)
        third.addRow("Smooth", self.third_smooth_spin)
        self.show_trace_list_check = QCheckBox("Show trace list")
        third.addRow(self.show_trace_list_check)
        self.ignore_x_check = QCheckBox("Ignore x-data")
        self.ignore_x_check.setToolTip("Plot against the point number instead of the X values")
        third.addRow(self.ignore_x_check)
        layout.addWidget(self.third_group)

        two_d = mode == "2d"
        self.traces_group.setVisible(not two_d)
        self.third_group.setVisible(two_d)
        self.unwrap_angle_check.setVisible(two_d)

        for spin in (self.rotation_per_x_spin, self.fixed_rotation_spin):
            spin.valueChanged.connect(self._edited)
        for spin in (self.bins_spin, self.smooth_spin, self.third_smooth_spin):
            spin.valueChanged.connect(self._edited)
        for check in (self.auto_rotate_check, self.unwrap_angle_check, self.show_individual_check,
                      self.show_trace_list_check, self.ignore_x_check):
            check.toggled.connect(self._edited)
        for combo in (self.operation_combo, self.third_operation_combo):
            combo.currentIndexChanged.connect(self._edited)
        self.rotation_per_x_calc.clicked.connect(lambda: self.calculate_requested.emit("rotation_per_x"))
        self.fixed_rotation_calc.clicked.connect(lambda: self.calculate_requested.emit("fixed_rotation"))
        self.operation_combo.currentIndexChanged.connect(self._update_visibility)
        self.third_channel_combo.activated.connect(
            lambda _i: self.third_channel_selected.emit(self.third_channel_combo.currentData() or "")
        )
        self._update_visibility()
        self._show_delay()

    @staticmethod
    def _angle_spin(limit: float) -> QDoubleSpinBox:
        spin = DigitSpinBox()                       # digit stepping; the wheel needs a click first
        spin.setRange(-limit, limit)
        spin.setDecimals(4)
        spin.setSingleStep(1.0)
        spin.setSuffix(" °")
        spin.setKeyboardTracking(False)
        spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return spin

    @staticmethod
    def _with_button(spin: QDoubleSpinBox, button: QPushButton) -> QWidget:
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(2)
        row_layout.addWidget(spin, 1)
        row_layout.addWidget(button)
        return row

    def _edited(self, *_args) -> None:
        if not self._loading:
            self._update_visibility()
            self._timer.start()

    def _update_visibility(self, *_args) -> None:
        histogram = self.operation_combo.currentText() in ("Histogram", "Histogram-2D")
        self.bins_spin.setVisible(histogram)
        self.fixed_group.layout().labelForField(self.bins_spin).setVisible(histogram)

    def add_row_after_db(self, widget) -> None:
        """Put another display switch (the 1D Unwrap Phase) on the "Plot in dB" line of this box."""
        self._db_row_layout.insertWidget(self._db_row_layout.count() - 1, widget)

    def set_db_state(self, checked: bool, enabled: bool) -> None:
        with QSignalBlocker(self.plot_in_db_check):
            self.plot_in_db_check.setChecked(checked)
        self.plot_in_db_check.setEnabled(enabled)

    def set_third_channels(self, names: list[str], current: str = "") -> None:
        with QSignalBlocker(self.third_channel_combo):
            self.third_channel_combo.clear()
            for name in names:
                self.third_channel_combo.addItem(name, name)
            index = self.third_channel_combo.findData(current)
            self.third_channel_combo.setCurrentIndex(max(index, 0))
            self.third_channel_combo.setEnabled(bool(names))

    def set_config(self, config: PlotConfig) -> None:
        self._loading = True
        try:
            widgets = (
                self.rotation_per_x_spin, self.fixed_rotation_spin, self.auto_rotate_check,
                self.unwrap_angle_check, self.operation_combo, self.bins_spin, self.smooth_spin,
                self.show_individual_check, self.third_operation_combo,
                self.third_smooth_spin, self.show_trace_list_check, self.ignore_x_check,
            )
            blockers = [QSignalBlocker(widget) for widget in widgets]
            self._delay = PlotConfig(**{f: getattr(config, f) for f in _DELAY_FIELDS})
            self.rotation_per_x_spin.setValue(config.rotation_per_x)
            self.fixed_rotation_spin.setValue(config.fixed_rotation)
            self.auto_rotate_check.setChecked(config.auto_rotate)
            self.unwrap_angle_check.setChecked(config.unwrap_angle)
            self.operation_combo.setCurrentText(config.operation)
            self.bins_spin.setValue(config.bins)
            self.smooth_spin.setValue(config.smooth)
            self.show_individual_check.setChecked(config.show_individual)
            self.third_operation_combo.setCurrentText(config.third_operation)
            self.third_smooth_spin.setValue(config.third_smooth)
            self.show_trace_list_check.setChecked(config.show_trace_list)
            self.ignore_x_check.setChecked(config.ignore_x_data)
            del blockers
        finally:
            self._loading = False
        self._update_visibility()
        self._show_delay()

    def config(self) -> PlotConfig:
        return PlotConfig(
            **{f: getattr(self._delay, f) for f in _DELAY_FIELDS},
            rotation_per_x=self.rotation_per_x_spin.value(),
            fixed_rotation=self.fixed_rotation_spin.value(),
            auto_rotate=self.auto_rotate_check.isChecked(),
            unwrap_angle=self.unwrap_angle_check.isChecked(),
            operation=self.operation_combo.currentText(),
            smooth=self.smooth_spin.value(),
            bins=self.bins_spin.value(),
            show_individual=self.show_individual_check.isChecked(),
            third_operation=self.third_operation_combo.currentText(),
            third_smooth=self.third_smooth_spin.value(),
            show_trace_list=self.show_trace_list_check.isChecked(),
            ignore_x_data=self.ignore_x_check.isChecked(),
        )

    # ---- Phase delay ------------------------------------------------------------------------------
    def set_delay_context(self, pair: tuple[int, int] | None, zna: dict[int, float] | None) -> None:
        """The trace on screen (its S-parameter ports) and the ZNA port offsets recorded in the file (ns)."""
        zna = dict(zna or {})
        if pair == self._pair and zna == self._zna:
            return
        self._pair, self._zna = pair, zna
        self._show_delay()

    def _factor(self) -> float:
        return DELAY_UNITS.get(self._delay.phase_delay_unit, 1.0)

    def _zna_total(self) -> float:
        return zna_total_ns(self._zna, self._pair)

    def _extra_now(self) -> float:
        return self._delay.delay_for(f"S{self._pair[0]}{self._pair[1]}" if self._pair else None)

    def _per_port(self) -> bool:
        return bool(self._delay.phase_delay_advanced and self._pair)

    def _show_delay(self) -> None:
        unit, factor = self._delay.phase_delay_unit, self._factor()
        decimals = _DELAY_DECIMALS.get(unit, 4)
        spins = [self.phase_delay_spin] + [row[1] for row in self.port_rows.values()]
        blockers = [QSignalBlocker(w) for w in spins + [self.phase_delay_unit_combo, self.phase_delay_advanced_check,
                                                        self.phase_delay_auto]]
        for spin in spins:
            spin.setDecimals(decimals)
            spin.setRange(-_DELAY_LIMIT_NS / factor, _DELAY_LIMIT_NS / factor)
        self.phase_delay_unit_combo.setCurrentText(unit)
        self.phase_delay_advanced_check.setChecked(self._delay.phase_delay_advanced)
        self.phase_delay_auto.setChecked(self._delay.phase_delay_auto)
        self.phase_delay_spin.setValue((self._zna_total() + self._extra_now()) / factor)
        per_port = self._per_port()
        self.phase_delay_spin.setReadOnly(per_port)
        self.phase_delay_spin.setButtonSymbols(
            QDoubleSpinBox.ButtonSymbols.NoButtons if per_port else QDoubleSpinBox.ButtonSymbols.UpDownArrows)
        shown = set(self._pair or ())
        ports = self._delay.port_delays_ns()
        for port, (row, spin, label) in self.port_rows.items():
            visible = per_port and port in shown
            self.ports_box.layout().labelForField(row).setVisible(visible)
            row.setVisible(visible)
            spin.setValue((self._zna.get(port, 0.0) + ports[port - 1]) / factor)
            label.setText("ZNA {}".format(self._fmt(self._zna.get(port, 0.0), decimals)) if self._zna else "")
        self.ports_box.setVisible(True)
        self.ports_button.setVisible(per_port)
        if not per_port:
            self.ports_popup.hide()
        self.phase_delay_advanced_check.setEnabled(self._pair is not None)
        if self._zna and self._pair:
            text = "ZNA already removed"
            tip = ("The Phase delay box is the total: what the ZNA already removed (in the data) "
                   "+ what this program removes")
        elif self._pair:
            text, tip = "No recorded", "No ZNA port offsets recorded in this file"
        else:
            text = tip = ""
        self.phase_delay_note.setText(text)
        self.phase_delay_note.setToolTip(tip)
        self.phase_delay_note_row.setVisible(self._pair is not None)     # S-parameter channels only
        del blockers

    def _open_ports_popup(self) -> None:
        """The per-port delays, just under the Per port line."""
        if not self._per_port():
            return
        anchor = self.phase_delay_note_row
        self.ports_popup.setFixedWidth(max(220, anchor.width()))
        self.ports_popup.adjustSize()
        self.ports_popup.move(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        self.ports_popup.show()

    def _fmt(self, value_ns: float, decimals: int) -> str:
        return f"{value_ns / self._factor():.{decimals}f}"

    def _remember_undo(self) -> None:
        self._undo_state = {f: getattr(self._delay, f) for f in _DELAY_FIELDS}

    def _delay_edited(self) -> None:
        self.phase_delay_undo.setVisible(self._undo_state is not None)
        self._show_delay()
        if not self._loading:
            self._timer.start()

    def _manual_change(self) -> None:
        self._remember_undo()
        self._delay.phase_delay_auto = False

    def _total_edited(self, value: float) -> None:
        if self._loading or self._per_port():
            return
        self._manual_change()
        self._delay.phase_delay_ns = value * self._factor() - self._zna_total()
        self._delay_edited()

    def _port_edited(self, port: int, value: float) -> None:
        if self._loading:
            return
        self._manual_change()
        self._delay.set_port_delay_ns(port, value * self._factor() - self._zna.get(port, 0.0))
        self._delay_edited()

    def _unit_changed(self, *_args) -> None:
        unit = self.phase_delay_unit_combo.currentData() or "ns"
        if unit != self._delay.phase_delay_unit:
            self._delay.phase_delay_unit = unit
            self._delay_edited()

    def _split(self, extra: float) -> None:
        """Put ``extra`` (ns, for the trace on screen) on its ports: S11 → half on port 1;
        S21 → in the ratio the two ports have now (equal halves when both are 0)."""
        i, j = self._pair
        ports = self._delay.port_delays_ns()
        if i == j:
            self._delay.set_port_delay_ns(i, extra / 2.0)
            return
        a, b = ports[i - 1], ports[j - 1]
        if abs(a + b) > 1e-12:
            self._delay.set_port_delay_ns(i, extra * a / (a + b))
            self._delay.set_port_delay_ns(j, extra * b / (a + b))
        else:
            self._delay.set_port_delay_ns(i, extra / 2.0)
            self._delay.set_port_delay_ns(j, extra / 2.0)

    def _advanced_toggled(self, on: bool) -> None:
        self._remember_undo()
        if on and self._pair and not any(self._delay.port_delays_ns()) and self._delay.phase_delay_ns:
            self._split(self._delay.phase_delay_ns)
        if not on and self._pair:
            self._delay.phase_delay_advanced = True
            self._delay.phase_delay_ns = self._extra_now()
        self._delay.phase_delay_advanced = on
        self._delay_edited()

    def _auto_toggled(self, on: bool) -> None:
        self._remember_undo()
        self._delay.phase_delay_auto = on
        self._delay_edited()
        if on:
            self.calculate_requested.emit("phase_delay")

    def apply_auto_delay(self, extra_ns: float) -> bool:
        """The fitted extra delay (ns) for the trace on screen; False when it is already set."""
        if abs(extra_ns - self._extra_now()) < 1e-6:
            return False
        if self._per_port():
            self._split(extra_ns)
        else:
            self._delay.phase_delay_ns = extra_ns
        self._delay_edited()
        return True

    def _undo_delay(self) -> None:
        if self._undo_state is None:
            return
        for name, value in self._undo_state.items():
            setattr(self._delay, name, value)
        self._undo_state = None
        self._delay_edited()

    def delay_state(self) -> dict:
        return {f: getattr(self._delay, f) for f in _DELAY_FIELDS}

    def set_delay_off(self) -> None:
        """No extra delay (the ZNA part stays: it is in the data)."""
        self._remember_undo()
        self._delay.phase_delay_ns = 0.0
        for port in range(1, MAX_DELAY_PORTS + 1):
            self._delay.set_port_delay_ns(port, 0.0)
        self._delay.phase_delay_auto = False
        self._delay_edited()

    def restore_delay_state(self, state: dict) -> None:
        self._remember_undo()
        for name, value in (state or {}).items():
            if name in _DELAY_FIELDS:
                setattr(self._delay, name, value)
        self._delay_edited()

    def has_extra_delay(self) -> bool:
        return bool(self._delay.phase_delay_ns or any(self._delay.port_delays_ns()))
