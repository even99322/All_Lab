"""Phase delay: total incl. the ZNA port offsets, per-port values, units, Auto, undo, digit stepping and the
wheel guard. Synthetic data only."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.plot_config import (PlotConfig, parse_port_delays, rotate_complex, sparam_ports, zna_port_delays,
                                  zna_total_ns)


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


# ---- model -------------------------------------------------------------------------------------------
def test_sparam_ports_and_zna_record():
    assert sparam_ports("VNA - S21") == (2, 1) and sparam_ports("S11") == (1, 1) and sparam_ports("Power") is None
    assert sparam_ports("VNA1 - S12") == (1, 2) and sparam_ports("XS21") is None
    assert parse_port_delays("P1=0 s; P2=4e-09 s") == {1: 0.0, 2: 4.0}
    zna = {1: 0.52, 2: 0.48}
    assert zna_total_ns(zna, (2, 1)) == pytest.approx(1.0) and zna_total_ns(zna, (1, 1)) == pytest.approx(1.04)
    assert zna_total_ns({}, (2, 1)) == 0.0 and zna_total_ns(zna, None) == 0.0


def test_zna_port_delays_from_nc_and_labber_files():
    nc = SimpleNamespace(instrument_config={"VNA1": {"parameters / port_delays / value": "P1=5.2e-10 s; P2=4.8e-10 s",
                                                     "parameters / power / value": -10}},
                         metadata_tree={}, channels={})
    assert zna_port_delays(nc, "VNA - S21") == pytest.approx({1: 0.52, 2: 0.48})
    meta = {"snapshot": {"VNA1": {"parameters": {"port_delays": {"value": "P1=1e-09 s; P2=0 s"}}}}}
    labber = SimpleNamespace(instrument_config={}, metadata_tree={"root_attrs": {"labcontrol": json.dumps(meta)}},
                             channels={})
    assert zna_port_delays(labber, "S21") == pytest.approx({1: 1.0, 2: 0.0})
    old = SimpleNamespace(instrument_config={"VNA": {"Power": -10}}, metadata_tree={"root_attrs": {}}, channels={})
    assert zna_port_delays(old, "S21") == {}
    two = SimpleNamespace(instrument_config={"VNA1": {"port_delays": "P1=1e-09 s"}, "VNA2": {"port_delays": "P1=2e-09 s"}},
                          metadata_tree={}, channels={"VNA2 - S11": SimpleNamespace(instrument="VNA2")})
    assert zna_port_delays(two, "VNA2 - S11") == pytest.approx({1: 2.0})


def test_per_port_delay_is_applied_per_trace():
    f = np.linspace(5.0, 5.03, 101)
    raw = np.exp(-2j * np.pi * f * 1e9 * 0.75e-9)
    cfg = PlotConfig(phase_delay_advanced=True, phase_delay_port1_ns=0.5, phase_delay_port2_ns=0.25)
    assert cfg.delay_for("S21") == pytest.approx(0.75) and cfg.delay_for("S11") == pytest.approx(1.0)
    flat = rotate_complex(f, raw, cfg, "GHz", "VNA - S21")
    assert np.ptp(np.unwrap(np.angle(flat))) < 1e-9                       # S21: port 1 + port 2 removes it all
    assert cfg.delay_for("Power") == 0.0                                 # not an S-parameter: the single value
    back = PlotConfig.from_dict(cfg.to_dict())
    assert back.delay_for("S22") == pytest.approx(0.5) and back.phase_delay_unit == "ns"


# ---- digit stepping ------------------------------------------------------------------------------------
def test_digit_stepping_follows_the_last_selected_digit(qapp):
    from app.gui.digit_spinbox import DigitSpinBox, target_place

    assert target_place("1.3250", 0, 2, 3) == -3 and target_place("1.3250", 0, 0, 3) == -1
    assert target_place("13.25", 3) == 0 and target_place("-0.50 °", 0) == 0
    s = DigitSpinBox()
    s.setRange(-1e5, 1e5)
    s.setDecimals(4)
    s.setValue(1.325)
    edit = s.lineEdit()
    edit.setSelection(2, 3)                                              # "325" → steps 0.001
    s.stepBy(1)
    assert s.value() == pytest.approx(1.326) and edit.selectedText() == "326"
    s.setValue(9.99)
    edit.setCursorPosition(4)                                            # 9.99| → 0.01
    s.stepBy(1)
    assert edit.text() == "10.0000" and edit.cursorPosition() == 5        # still the 0.01 digit after the carry
    s.setValue(1.0)
    edit.setCursorPosition(4)
    s.stepBy(-2)
    assert s.value() == pytest.approx(0.98)                               # borrow


def test_wheel_needs_a_click_first(qapp):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    from app.gui.digit_spinbox import DigitSpinBox

    s = DigitSpinBox()
    s.setDecimals(4)
    s.setValue(1.0)
    s.show()

    def wheel():
        ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(s, ev)
        return ev

    s.clearFocus()
    ev = wheel()
    assert s.value() == 1.0 and not ev.isAccepted()                      # passed on: the panel scrolls
    s.setFocus()
    qapp.processEvents()
    if s.hasFocus():                                                     # offscreen may refuse focus
        s.lineEdit().setCursorPosition(1)
        wheel()
        assert s.value() == pytest.approx(2.0)
    s.close()


# ---- panel ---------------------------------------------------------------------------------------------
def _panel(qapp):
    from app.gui.plot_config_panel import PlotConfigPanel

    p = PlotConfigPanel("1d")
    p.set_config(PlotConfig())
    return p


def test_total_includes_zna_and_extra_is_the_difference(qapp):
    p = _panel(qapp)
    p.set_delay_context((2, 1), {1: 0.52, 2: 0.48})
    assert p.phase_delay_spin.value() == pytest.approx(1.0)              # ZNA already removed 1 ns
    assert p.phase_delay_note.text() == "ZNA already removed"
    p.phase_delay_spin.setValue(1.5)
    assert p.config().phase_delay_ns == pytest.approx(0.5)               # only the difference is applied here
    p.phase_delay_unit_combo.setCurrentText("ps")
    assert p.phase_delay_spin.value() == pytest.approx(1500.0) and p.config().phase_delay_unit == "ps"
    p.phase_delay_unit_combo.setCurrentText("ns")
    p.set_delay_context(None, {})
    assert p.phase_delay_spin.value() == pytest.approx(0.5) and not p.phase_delay_advanced_check.isEnabled()


def test_per_port_rows_split_and_undo(qapp):
    p = _panel(qapp)
    p.set_delay_context((2, 1), {1: 0.52, 2: 0.48})
    p.phase_delay_spin.setValue(1.5)                                     # extra 0.5 on S21
    p.phase_delay_advanced_check.setChecked(True)
    cfg = p.config()
    assert cfg.phase_delay_advanced and cfg.phase_delay_port1_ns == pytest.approx(0.25)
    assert cfg.phase_delay_port2_ns == pytest.approx(0.25)
    assert p.port_rows[1][1].value() == pytest.approx(0.77) and p.port_rows[2][1].value() == pytest.approx(0.73)
    assert p.phase_delay_spin.isReadOnly() and not p.port_rows[3][0].isVisibleTo(p)
    p.port_rows[1][1].setValue(1.02)                                     # port 1 total 1.02 → extra 0.5
    assert p.config().phase_delay_port1_ns == pytest.approx(0.5)
    assert p.phase_delay_spin.value() == pytest.approx(1.75)
    p.set_delay_context((1, 1), {1: 0.52, 2: 0.48})                      # S11: 2 × port 1
    assert p.phase_delay_spin.value() == pytest.approx(2 * 1.02)
    p.phase_delay_undo.click()                                           # back to port 1 extra 0.25
    assert p.config().phase_delay_port1_ns == pytest.approx(0.25)
    p.phase_delay_advanced_check.setChecked(False)
    p.set_delay_context((2, 1), {1: 0.52, 2: 0.48})
    assert p.config().phase_delay_ns == pytest.approx(0.5)               # S11's 2 × 0.25 kept as the single value


def test_auto_fills_the_fit_and_typing_turns_it_off(qapp):
    p = _panel(qapp)
    asked = []
    p.calculate_requested.connect(asked.append)
    p.set_delay_context((2, 1), {1: 0.5, 2: 0.5})
    p.phase_delay_auto.setChecked(True)
    assert asked == ["phase_delay"] and p.config().phase_delay_auto
    assert p.apply_auto_delay(2.0) and not p.apply_auto_delay(2.0)       # same fit again: nothing to do
    assert p.phase_delay_spin.value() == pytest.approx(3.0)               # 1 ns ZNA + 2 ns fitted
    p.phase_delay_spin.setValue(2.5)
    assert not p.config().phase_delay_auto and p.config().phase_delay_ns == pytest.approx(1.5)


def test_viewer_uses_zna_record_and_auto(qapp, tmp_path, monkeypatch):
    from app.core.mark_store import MarkStore
    from app.core.named_view_store import NamedViewStore
    from app.core.viewer_display_state_store import ViewerDisplayStateStore
    from app.gui.main_window import MainWindow
    from tests.test_nd_slice_synthetic import _build_synthetic_labber_file
    import h5py

    path = tmp_path / "trace.hdf5"
    _build_synthetic_labber_file(path, [("Current", "A", np.linspace(0, 2, 4))], np.linspace(4e9, 6e9, 51))
    meta = {"snapshot": {"VNA1": {"parameters": {"port_delays": {"value": "P1=5e-10 s; P2=2.5e-10 s"}}}}}
    with h5py.File(path, "a") as f:
        f.attrs["labcontrol"] = json.dumps(meta)
    w = MainWindow(named_view_store=NamedViewStore(tmp_path / "v.json"), mark_store=MarkStore(tmp_path / "m.json"),
                   viewer_display_state_store=ViewerDisplayStateStore(tmp_path / "d.json"))
    try:
        monkeypatch.setattr(w, "_delay_channel", lambda: "VNA - S21")
        w.show()
        w.open_file(str(path))
        qapp.processEvents()
        w.update_plot()
        panel = w.plot_config_1d
        assert panel.phase_delay_spin.value() == pytest.approx(0.75)      # ZNA P1 + P2
        f = np.linspace(4, 6, 51)
        monkeypatch.setattr(w, "_rotation_probe", lambda: (f, np.exp(-2j * np.pi * f * 1e9 * 0.3e-9)))
        monkeypatch.setattr(w, "_probe_x_unit", lambda: "GHz")
        panel.phase_delay_auto.setChecked(True)
        qapp.processEvents()
        assert panel.config().phase_delay_ns == pytest.approx(0.3, abs=1e-6)
        assert panel.phase_delay_spin.value() == pytest.approx(1.05)
    finally:
        w.close()
