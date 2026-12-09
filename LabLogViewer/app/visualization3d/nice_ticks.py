"""Round tick values for the 3D axes (v1.0.11).

The axes used to divide the data range into equal parts, so the labels were values such as -52.8986.
Ticks now sit on round numbers: the step is 1 or 5 x 10^n (2 x 10^n only when those give fewer than 3 or
more than 9 ticks), about five ticks, and the
labels show only the digits the step needs (5.022 GHz, -55 dB). Exact values appear only where the
user asks for one, e.g. the reference plane's label.
"""

from __future__ import annotations

import math

import numpy as np

PREFERRED = (1.0, 5.0)        # multiples of 5 and 10 first
FALLBACK = (2.0,)             # only when 1 / 5 give fewer than 3 or more than 9 ticks
MIN_TICKS, MAX_TICKS = 3, 9


def _count(low: float, high: float, step: float) -> int:
    return int(math.floor(high / step + 1e-9) - math.ceil(low / step - 1e-9) + 1)


def nice_step(low: float, high: float, target: int = 5) -> float:
    """1 or 5 x 10^n (2 x 10^n only when neither gives 3–9 ticks), closest to ``target`` intervals."""
    span = abs(float(high) - float(low))
    if not math.isfinite(span) or span <= 0:
        return 1.0
    power = 10.0 ** math.floor(math.log10(span / max(target, 1)))

    def best_of(bases, fewest, most):
        best, best_error = None, float("inf")
        for exponent in (power / 10, power, power * 10):
            for base in bases:
                step = base * exponent
                count = _count(low, high, step)
                if fewest <= count <= most and abs(count - (target + 1)) < best_error - 1e-12:
                    best, best_error = step, abs(count - (target + 1))
        return best

    return (best_of(PREFERRED, MIN_TICKS, MAX_TICKS) or best_of(FALLBACK, MIN_TICKS, MAX_TICKS)
            or best_of(PREFERRED + FALLBACK, 2, 1000) or power)


def nice_ticks(low: float, high: float, target: int = 5) -> tuple[list[float], int]:
    """Round values between ``low`` and ``high`` and the decimals their labels need."""
    low, high = sorted((float(low), float(high)))
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return [low], 0
    step = nice_step(low, high, target)
    first = math.ceil(low / step - 1e-9)
    last = math.floor(high / step + 1e-9)
    values = [round(index * step, 12) for index in range(int(first), int(last) + 1)]
    decimals = max(0, -math.floor(math.log10(step) + 1e-9))
    return [0.0 if value == 0 else value for value in values], int(decimals)


def label(value: float, decimals: int) -> str:
    text = f"{value:.{decimals}f}"
    return "0" if text.strip("-0.") == "" else text


def axis_ticks(to_physical, axis_min: float, axis_max: float, target: int = 5, samples: int = 257):
    """Ticks for one Qt 3D axis: (normalised positions 0..1, label strings).

    ``to_physical`` maps an axis value to the number shown; it must be monotonic (linear or log).
    The inverse is taken numerically, so log axes get round labels at their true places."""
    if axis_max <= axis_min:
        return [], []
    scene = np.linspace(axis_min, axis_max, samples)
    shown = np.array([float(to_physical(float(value))) for value in scene])
    finite = np.isfinite(shown)
    if finite.sum() < 2:
        return [], []
    scene, shown = scene[finite], shown[finite]
    if shown[-1] < shown[0]:
        scene, shown = scene[::-1], shown[::-1]
    values, decimals = nice_ticks(shown[0], shown[-1], target)
    positions, texts = [], []
    for value in values:
        where = float(np.interp(value, shown, scene))
        positions.append((where - axis_min) / (axis_max - axis_min))
        texts.append(label(value, decimals))
    return positions, texts
