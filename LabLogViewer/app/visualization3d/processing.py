"""3D processing: the 2D sidebar's phase and Operation tools, plus a few resonance views, for 3D grids.

Order (same as the 2D map): phase delay and rotation on the complex data, then the transform
(Real, Magnitude (dB), Power, Group delay, ...), then the reference trace, then Smooth and the
Operation along X, then Smooth and the Operation along Y. The result keeps the original
axes, so every 3D sample still maps back to one source sample.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace

import numpy as np

from app.core.plot_config import (
    delay_phasor, derivative, hz_per_x_unit, normalize, principal_angles_deg, rotation_phasor,
    smooth_values, sub_mean,
)

X_OPERATIONS = ("None", "y-<y>", "Normalize", "d/dx", "d2/dx2")
Y_OPERATIONS = ("None", "y-<y>", "Normalize", "d/dy")
EXTRA_TRANSFORMS = ("power", "group_delay_ns")
EXTRA_LABELS = {"power": "Power |S|²", "group_delay_ns": "Group delay (ns)"}
LINEAR_TRANSFORMS = ("magnitude", "power")       # a reference trace divides these; others subtract
MAX_SMOOTH = 10001


@dataclass
class ThreeDProcessing:
    phase_delay_ns: float = 0.0
    rotation_per_x: float = 0.0          # degrees per X unit
    fixed_rotation: float = 0.0          # degrees
    auto_rotate: bool = False
    x_operation: str = "None"
    x_smooth: int = 1
    y_operation: str = "None"
    y_smooth: int = 1
    reference: bool = False              # divide (linear) / subtract (dB, phase, ...) one trace
    reference_index: int = 0             # row (Y index) of the reference trace

    def rotates(self) -> bool:
        return bool(self.phase_delay_ns or self.rotation_per_x or self.fixed_rotation or self.auto_rotate)

    def operates(self) -> bool:
        return bool(self.reference or self.x_smooth > 1 or self.y_smooth > 1
                    or self.x_operation != "None" or self.y_operation != "None")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload) -> "ThreeDProcessing":
        config = cls()
        if not isinstance(payload, dict):
            return config
        for item in fields(cls):
            if item.name not in payload:
                continue
            default = getattr(config, item.name)
            try:
                value = type(default)(payload[item.name])
            except (TypeError, ValueError):
                continue
            if isinstance(value, float) and not np.isfinite(value):
                continue
            setattr(config, item.name, value)
        if config.x_operation not in X_OPERATIONS:
            config.x_operation = "None"
        if config.y_operation not in Y_OPERATIONS:
            config.y_operation = "None"
        config.x_smooth = max(1, min(int(config.x_smooth), MAX_SMOOTH))
        config.y_smooth = max(1, min(int(config.y_smooth), MAX_SMOOTH))
        config.reference_index = max(0, int(config.reference_index))
        return config


def rotate(raw: np.ndarray, x_values, x_unit, config: ThreeDProcessing) -> np.ndarray:
    """Phase delay, rotation per X, fixed rotation, auto rotation (complex data only)."""
    z = np.asarray(raw)
    if not np.iscomplexobj(z):
        return z
    if config.phase_delay_ns:
        z = z * delay_phasor(x_values, config.phase_delay_ns, x_unit)[None, :]
    if config.rotation_per_x or config.fixed_rotation:
        z = z * rotation_phasor(x_values, config.rotation_per_x, config.fixed_rotation)[None, :]
    if config.auto_rotate:
        z = z * np.exp(-1j * np.deg2rad(principal_angles_deg(z)))[:, None]
    return z


def group_delay_ns(z: np.ndarray, x_values, x_unit) -> np.ndarray:
    """-dφ/dω along X in ns (φ unwrapped along each trace; X must be a frequency)."""
    z = np.asarray(z)
    if not np.iscomplexobj(z):
        raise ValueError("Group delay needs complex data (an S-parameter).")
    scale = hz_per_x_unit(x_unit)
    omega = 2.0 * np.pi * np.asarray(x_values, dtype=float) * scale
    if omega.size < 2:
        return np.full(z.shape, np.nan)
    phase = np.unwrap(np.angle(z), axis=1)
    return -np.gradient(phase, omega, axis=1) * 1e9


def extra_transform(z: np.ndarray, transform: str, x_values, x_unit) -> np.ndarray:
    if transform == "power":
        return np.abs(np.asarray(z)) ** 2
    if transform == "group_delay_ns":
        return group_delay_ns(z, x_values, x_unit)
    raise ValueError(f"Unknown 3D transform: {transform}")


def operate(z: np.ndarray, x_values, y_values, transform: str, config: ThreeDProcessing) -> tuple[np.ndarray, list]:
    """Reference trace, then Smooth + Operation along X, then along Y. Returns (z, labels)."""
    z = np.asarray(z, dtype=float)
    labels = []
    if config.reference and z.shape[0] > 0:
        row = min(config.reference_index, z.shape[0] - 1)
        reference = z[row:row + 1, :]
        if transform in LINEAR_TRANSFORMS:
            with np.errstate(divide="ignore", invalid="ignore"):
                z = np.where(reference != 0, z / reference, np.nan)
            labels.append(f"÷ trace {row}")
        else:
            z = z - reference
            labels.append(f"− trace {row}")
    if config.x_smooth > 1:
        z = smooth_values(z, config.x_smooth, axis=1)
    if config.x_operation == "y-<y>":
        z = sub_mean(z, axis=1)
    elif config.x_operation == "Normalize":
        z = normalize(z, axis=1)
    elif config.x_operation == "d/dx":
        z = derivative(z, x_values, axis=1)
    elif config.x_operation == "d2/dx2":
        z = derivative(derivative(z, x_values, axis=1), x_values, axis=1)
    if config.x_operation != "None":
        labels.append(config.x_operation)
    if config.y_smooth > 1:
        z = smooth_values(z, config.y_smooth, axis=0)
    if config.y_operation == "y-<y>":
        z = sub_mean(z, axis=0)
    elif config.y_operation == "Normalize":
        z = normalize(z, axis=0)
    elif config.y_operation == "d/dy":
        z = derivative(z, y_values, axis=0)
    if config.y_operation != "None":
        labels.append(config.y_operation + " (Y)" if config.y_operation in ("y-<y>", "Normalize") else "d/dy")
    return z, labels


def display_unit(base_unit, transform: str, config: ThreeDProcessing, x_unit, y_unit):
    """The unit after the transform and Operations (None = no unit)."""
    if transform == "group_delay_ns":
        base_unit = "ns"
    elif transform == "power":
        base_unit = None
    if config.reference and transform in LINEAR_TRANSFORMS:
        base_unit = None
    if "Normalize" in (config.x_operation, config.y_operation):
        return None
    per = []
    if config.x_operation == "d/dx" and x_unit:
        per.append(x_unit)
    elif config.x_operation == "d2/dx2" and x_unit:
        per.append(f"{x_unit}²")
    if config.y_operation == "d/dy" and y_unit:
        per.append(y_unit)
    if not per:
        return base_unit
    return f"{base_unit or '1'}/{'/'.join(per)}"


def process_grid(fetch, transform: str, config: ThreeDProcessing, *, unwrap_axis: int = 1, base_unit=None):
    """``fetch(transform)`` returns the cached grid for a plain transform ("raw", "magnitude_db", ...)."""
    from app.visualization3d.mapping import transform_grid_3d

    needs_raw = config.rotates() or transform in EXTRA_TRANSFORMS
    if needs_raw:
        raw = fetch("raw")
        z = rotate(raw.z_values, raw.x_values, raw.x_unit, config)
        if transform in EXTRA_TRANSFORMS:
            grid = replace(raw, z_values=extra_transform(z, transform, raw.x_values, raw.x_unit), transform=transform)
        else:
            grid = transform_grid_3d(replace(raw, z_values=z, transform="raw"), transform, unwrap_axis=unwrap_axis)
    else:
        fetch_transform = {"phase_unwrapped_deg": "phase_deg", "phase_unwrapped_rad": "phase_rad"}.get(
            transform, transform)
        grid = fetch(fetch_transform)
        if fetch_transform != transform:
            grid = transform_grid_3d(grid, transform, unwrap_axis=unwrap_axis)
    if not config.operates() and transform not in EXTRA_TRANSFORMS:
        return grid
    if base_unit is None:
        base_unit = {"magnitude_db": "dB", "phase_deg": "deg", "phase_unwrapped_deg": "deg", "phase_rad": "rad",
                     "phase_unwrapped_rad": "rad"}.get(transform, grid.z_unit)
    z = np.real(grid.z_values) if np.iscomplexobj(grid.z_values) else np.asarray(grid.z_values, dtype=float)
    z, labels = operate(z, grid.x_values, grid.y_values, transform, config)
    unit = display_unit(base_unit, transform, config, grid.x_unit, grid.y_unit)
    label = " · ".join(labels) if config.operates() else getattr(grid, "operation_label", "")
    return replace(grid, z_values=z, operation_label=label, display_unit=unit if (labels or transform in
                   EXTRA_TRANSFORMS) else getattr(grid, "display_unit", None))


def log_grid(grid):
    """log₁₀ of the values (≤ 0 → NaN) for a logarithmic Z axis or colour scale. Raises when nothing is positive."""
    values = np.asarray(grid.z_values, dtype=np.float64)
    positive = np.isfinite(values) & (values > 0)
    if not positive.any():
        raise ValueError("A logarithmic scale needs positive values (use Magnitude or Power, not dB or phase).")
    with np.errstate(divide="ignore", invalid="ignore"):
        logged = np.where(positive, np.log10(np.where(positive, values, 1.0)), np.nan)
    label = getattr(grid, "operation_label", "") or ""
    unit = getattr(grid, "display_unit", None) or getattr(grid, "z_unit", None)
    return replace(grid, z_values=logged, operation_label=(label + " · " if label else "") + "log₁₀",
                   display_unit=f"log₁₀ {unit}" if unit else None)
