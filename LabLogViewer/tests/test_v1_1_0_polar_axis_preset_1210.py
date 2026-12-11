"""1.1.0 axis presets (Save as Transform...), simulated data only.

- X = Real, Y = Imaginary (the reverse of IQ) comes back as it was saved. Before the fix the preset also stored
  the Transform "Magnitude"; applying it turned Y into Magnitude and X back into Frequency.
- Presets are kept on this computer and offered for every file; on a file with another trace channel they are
  used on that file's channel.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.axis_preset_store import AxisPreset, AxisPresetStore, AxisRef


def _write(tmp_path, name, channel, start=4.9e9):
    from app.core.labber_convert import Chan, Sweep, write_labber_builtin
    f = np.linspace(start, start + 0.2e9, 201)
    s = 1 - 0.8 / (1 + 2j * (f - start - 0.1e9) / 6e6)
    path = tmp_path / f"{name}.hdf5"
    write_labber_builtin(Sweep(name, [], [Chan(channel, "", s, "VNA", "Frequency", "Hz", f)]), path)
    return str(path)


@pytest.fixture()
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LABLOGVIEWER_PREFS_FILE", str(tmp_path / "prefs.json"))
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from app.gui.main_window import MainWindow
    viewer = MainWindow(axis_preset_store=AxisPresetStore(tmp_path / "axis.json"))
    viewer.open_file(_write(tmp_path, "Resonator S21", "VNA - S21"))
    app.processEvents()
    yield viewer
    viewer.close()


def _save(window, monkeypatch, name):
    from app.gui import main_window
    monkeypatch.setattr(main_window.QInputDialog, "getText", staticmethod(lambda *a, **k: (name, True)))
    window.save_transform_button.click()


def _pick(combo, text):
    index = combo.findText(text)
    assert index >= 0, text
    combo.setCurrentIndex(index)


def test_saved_real_vs_imaginary_preset_comes_back(window, monkeypatch):
    _pick(window.x_combo, "Real")
    _pick(window.y_combo, "Imaginary")
    _save(window, monkeypatch, "polar")
    stored = window.axis_preset_store.get("polar")
    assert stored.transform_name is None
    assert (window.x_combo.currentText(), window.y_combo.currentText()) == ("Real", "Imaginary")
    for other in ("Magnitude", "Phase", "IQ Transform"):
        _pick(window.transform_combo, other)
        _pick(window.transform_combo, "polar")
        assert (window.x_combo.currentText(), window.y_combo.currentText()) == ("Real", "Imaginary"), other


def test_older_polar_preset_with_a_stored_magnitude_still_applies(window):
    key = window._current_data_key()
    real = AxisRef(name="Real", source="derived", base_channel="VNA - S21", transform_key="real")
    imag = AxisRef(name="Imaginary", source="derived", base_channel="VNA - S21", transform_key="imag")
    window.axis_preset_store.save(AxisPreset("old polar", real, imag, transform_name="Magnitude"), key)
    window._populate_axis_preset_combo()
    _pick(window.transform_combo, "old polar")
    assert (window.x_combo.currentText(), window.y_combo.currentText()) == ("Real", "Imaginary")


def _texts(combo):
    return [combo.itemText(i) for i in range(combo.count())]


def test_presets_are_kept_on_this_computer_and_used_on_other_files(window, monkeypatch, tmp_path):
    _pick(window.x_combo, "Real")
    _pick(window.y_combo, "Imaginary")
    _save(window, monkeypatch, "polar")
    _pick(window.x_combo, "Frequency")
    _pick(window.y_combo, "Phase")
    _save(window, monkeypatch, "phase")
    assert window._current_data_key() not in AxisPresetStore(tmp_path / "axis.json")._presets
    restarted = AxisPresetStore(tmp_path / "axis.json")
    assert {p.name for p in restarted.list_all(None)} == {"polar", "phase"}

    window.open_file(_write(tmp_path, "Mirror S11", "VNA - S11", start=4.6e9))     # another channel
    assert {"polar", "phase"} <= set(_texts(window.transform_combo))
    _pick(window.transform_combo, "polar")
    assert (window.x_combo.currentText(), window.y_combo.currentText()) == ("Real", "Imaginary")
    assert window.y_combo.currentData().base_channel == "VNA - S11"
    _pick(window.transform_combo, "phase")
    assert (window.x_combo.currentText(), window.y_combo.currentText()) == ("Frequency", "Phase")
    assert window.y_combo.currentData().base_channel == "VNA - S11"


def test_older_per_file_presets_stay_on_their_file_and_can_be_managed(window, monkeypatch, tmp_path):
    key = window._current_data_key()
    real = AxisRef(name="Real", source="derived", base_channel="VNA - S21", transform_key="real")
    imag = AxisRef(name="Imaginary", source="derived", base_channel="VNA - S21", transform_key="imag")
    window.axis_preset_store.save(AxisPreset("file only", real, imag), key)
    window._populate_axis_preset_combo()
    _pick(window.transform_combo, "file only")
    assert window.update_axis_preset_button.isEnabled()
    from app.gui import main_window
    monkeypatch.setattr(main_window.QInputDialog, "getText", staticmethod(lambda *a, **k: ("file only 2", True)))
    window._rename_axis_preset()
    assert window.axis_preset_store.get("file only 2", key) is not None
    _pick(window.x_combo, "Imaginary")
    _pick(window.y_combo, "Real")
    _save(window, monkeypatch, "shared")
    _pick(window.transform_combo, "shared")
    monkeypatch.setattr(main_window.QMessageBox, "question",
                        staticmethod(lambda *a, **k: main_window.QMessageBox.StandardButton.Yes))
    window._delete_axis_preset()
    assert window.axis_preset_store.get("shared") is None
    window.open_file(_write(tmp_path, "Other S21", "VNA - S21"))
    assert "file only 2" not in _texts(window.transform_combo)
