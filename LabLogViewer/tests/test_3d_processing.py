"""v1.0.11: 3D Processing (phase delay / rotation, Operations along X and Y, reference trace, Power, Group delay)."""

from dataclasses import dataclass, field

import numpy as np
import pytest

from app.visualization3d.processing import (
    ThreeDProcessing, display_unit, group_delay_ns, operate, process_grid,
)


@dataclass
class Grid:
    x_values: np.ndarray
    y_values: np.ndarray
    z_values: np.ndarray
    x_name: str = "Frequency"
    x_unit: str | None = "GHz"
    y_name: str = "Current"
    y_unit: str | None = "mA"
    z_name: str = "S21"
    z_unit: str | None = None
    transform: str = "raw"
    fixed_dims: dict = field(default_factory=dict)
    acquisition: object = None
    operation_label: str = ""
    display_unit: str | None = None


def _raw(tau_ns=2.0):
    f = np.linspace(5.0, 5.1, 201)                                       # GHz
    y = np.linspace(0.0, 1.0, 11)
    z = np.exp(-1j * 2 * np.pi * f[None, :] * tau_ns) * (1.0 + 0.1 * y[:, None])
    return Grid(f, y, z)


def _fetch(raw):
    from app.plotting.complex_transform import apply_transform

    def fetch(transform):
        if transform == "raw":
            return raw
        return Grid(raw.x_values, raw.y_values, np.asarray(apply_transform(raw.z_values, transform)),
                    transform=transform)
    return fetch


def test_group_delay_of_a_pure_delay():
    raw = _raw(tau_ns=2.0)
    tau = group_delay_ns(raw.z_values, raw.x_values, raw.x_unit)
    assert np.allclose(tau, 2.0, atol=1e-6)
    grid = process_grid(_fetch(raw), "group_delay_ns", ThreeDProcessing())
    assert np.allclose(grid.z_values, 2.0, atol=1e-6) and grid.display_unit == "ns"
    with pytest.raises(ValueError):
        group_delay_ns(np.ones((2, 3)), [1, 2, 3], "GHz")


def test_phase_delay_removes_the_slope_and_power_is_magnitude_squared():
    raw = _raw(tau_ns=2.0)
    flat = process_grid(_fetch(raw), "phase_unwrapped_deg", ThreeDProcessing(phase_delay_ns=2.0))
    assert np.ptp(flat.z_values, axis=1).max() < 1e-6                     # delay removed: flat phase
    power = process_grid(_fetch(raw), "power", ThreeDProcessing())
    assert np.allclose(power.z_values, np.abs(raw.z_values) ** 2)


def test_operations_along_x_and_y_and_reference():
    x = np.linspace(0, 1, 50)
    y = np.arange(4.0)
    z = (x[None, :] ** 2) + y[:, None]
    config = ThreeDProcessing(x_operation="d2/dx2")
    out, labels = operate(z, x, y, "real", config)
    assert np.allclose(out[:, 5:-5], 2.0, atol=1e-6) and labels == ["d2/dx2"]
    out, _ = operate(z, x, y, "real", ThreeDProcessing(y_operation="d/dy"))
    assert np.allclose(out, 1.0)
    out, labels = operate(z, x, y, "magnitude_db", ThreeDProcessing(reference=True, reference_index=1))
    assert np.allclose(out[1], 0.0) and np.allclose(out[3], 2.0) and labels == ["− trace 1"]
    out, labels = operate(z + 1, x, y, "magnitude", ThreeDProcessing(reference=True, reference_index=0))
    assert np.allclose(out[0], 1.0) and labels == ["÷ trace 0"]
    out, _ = operate(z, x, y, "real", ThreeDProcessing(x_operation="y-<y>"))
    assert np.allclose(out.mean(axis=1), 0.0)


def test_labels_units_and_db_rule():
    from app.gui.plot_2d_widget import is_db_magnitude

    raw = _raw()
    plain = process_grid(_fetch(raw), "magnitude_db", ThreeDProcessing())
    assert plain.operation_label == "" and is_db_magnitude(plain)
    derived = process_grid(_fetch(raw), "magnitude_db", ThreeDProcessing(x_operation="d/dx"))
    assert derived.operation_label == "d/dx" and derived.display_unit == "dB/GHz" and not is_db_magnitude(derived)
    assert display_unit("dB", "magnitude_db", ThreeDProcessing(x_operation="Normalize"), "GHz", "mA") is None


def test_config_round_trip_and_validation():
    config = ThreeDProcessing(phase_delay_ns=1.5, x_operation="d/dx", y_smooth=3, reference=True, reference_index=4)
    assert ThreeDProcessing.from_dict(config.to_dict()) == config
    bad = ThreeDProcessing.from_dict({"x_operation": "FFT", "y_operation": "x", "x_smooth": 0,
                                      "phase_delay_ns": float("nan"), "reference_index": -3})
    assert bad.x_operation == "None" and bad.y_operation == "None" and bad.x_smooth == 1
    assert bad.phase_delay_ns == 0.0 and bad.reference_index == 0


def test_viewer_processing_controls(qapp_fixture=None):
    from PySide6.QtWidgets import QApplication

    from app.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert window.transform_combo_nd.findData("group_delay_ns") >= 0
        assert window.surface_color_transform_combo.findData("power") >= 0
        window.nd_x_operation_combo.setCurrentText("d/dx")
        window.nd_reference_check.setChecked(True)
        window.nd_reference_spin.setValue(2)
        assert window._nd_processing.x_operation == "d/dx" and window._nd_processing.reference_index == 2
        window._nd_processing = ThreeDProcessing(y_operation="Normalize", x_smooth=5)
        window._set_nd_processing_widgets(window._nd_processing)
        assert window.nd_y_operation_combo.currentText() == "Normalize" and window.nd_x_smooth_spin.value() == 5
        assert not window.nd_reference_spin.isEnabled()
        app.processEvents()
    finally:
        window.close()


def test_overlay_helpers():
    from PySide6.QtGui import QImage

    from app.visualization3d.overlays import (
        apply_contours, contour_levels, contour_mask, curtain, draw_marks, ridge_points, upsample,
    )

    values = np.add.outer(np.arange(5.0), np.arange(8.0))
    fine = upsample(values)
    assert min(fine.shape) >= 5 and np.isclose(fine[0, 0], 0) and np.isclose(fine[-1, -1], 11)
    levels = contour_levels((0.0, 11.0), 3)
    assert levels.size == 3 and contour_mask(fine, levels).any()
    rgba = np.zeros(fine.shape + (4,), np.uint8)
    assert (apply_contours(rgba, fine, levels, dark=False) != rgba).any()
    assert contour_levels((0, 1), 0).size == 0
    z = np.array([[3.0, 1.0, 2.0], [0.5, 2.0, 3.0], [np.nan, np.nan, np.nan]])
    assert ridge_points(z, [10, 20, 30], [1, 2, 3], "min") == [(20.0, 1.0), (10.0, 2.0)]
    assert ridge_points(z, [10, 20, 30], [1, 2, 3], "max") == [(10.0, 1.0), (30.0, 2.0)]
    assert ridge_points(z, [10, 20, 30], [1, 2, 3], "off") == []
    assert curtain(np.array([1.0, 2.0]), 0.0).tolist() == [[0.0, 1.0], [0.0, 2.0]]
    image = QImage(100, 50, QImage.Format.Format_RGBA8888)
    image.fill(0)
    marked = draw_marks(image, [0, 1], [0, 1], cut_x=0.5)
    assert marked.pixelColor(50, 25).alpha() > 0 and marked.pixelColor(10, 25).alpha() == 0


def test_log_grid():
    from app.visualization3d.processing import log_grid

    grid = Grid(np.arange(3.0), np.arange(2.0), np.array([[1.0, 10.0, -1.0], [100.0, 0.0, 1000.0]]),
                z_unit="V")
    out = log_grid(grid)
    assert np.allclose(out.z_values[0, :2], [0, 1]) and np.isnan(out.z_values[0, 2]) and np.isnan(out.z_values[1, 1])
    assert out.operation_label == "log₁₀" and out.display_unit == "log₁₀ V"
    assert log_grid(Grid(np.arange(1.0), np.arange(1.0), np.array([[2.0]]))).display_unit is None
    with pytest.raises(ValueError):
        log_grid(Grid(np.arange(2.0), np.arange(1.0), np.array([[-50.0, -60.0]])))
