"""A. Pulse through the sample — worked out from the measurement only (v1.1.0 Animation Demo).

A Gaussian pulse with carrier f_c is sent in; what comes out is the inverse Fourier transform of S(f)·P(f). Nothing
is modelled: the measured complex S on its own band, a window to tame the band edges, and the pulse spectrum P.

Everything is a complex envelope about f_c (the GHz carrier itself is far too fast to draw), so the curves are
the envelope |x(t)|, |y(t)| — what a scope with a mixer would show.

Limits worked out and shown with the result:
* time resolution ≈ 1 / bandwidth of the pulse (and of the data);
* time window = 1 / frequency step — echoes later than that wrap around (a warning when the ends are not quiet).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

WINDOWS = ("hann", "kaiser", "none")
PAD = 4                                 # zero padding: smoother curves, same information


@dataclass
class PulseResult:
    t_ns: np.ndarray                    # (T,) time axis, 0 = when the input peak passes the input port
    incident: np.ndarray                # (T,) |x(t)| envelope of the pulse sent in (peak 1)
    output: np.ndarray                  # (T,) or (M, T): |y(t)| of each trace, same scale as incident
    f_hz: np.ndarray                    # (N,) uniform grid used
    s: np.ndarray                       # (N,) or (M, N) S on that grid
    spectrum: np.ndarray                # (N,) pulse spectrum P(f) (peak 1)
    group_delay_ns: np.ndarray          # (N,) or (M, N)
    center_hz: float
    bandwidth_hz: float
    resolution_ns: float
    window_ns: float
    peak_delay_ns: np.ndarray           # () or (M,) time of the output peak
    transmitted: np.ndarray             # () or (M,) energy out / energy in
    warnings: list[str] = field(default_factory=list)

    @property
    def is_map(self) -> bool:
        return self.output.ndim == 2


def _uniform(f_hz: np.ndarray, s: np.ndarray):
    """The data on a uniform grid of the same number of points (linear interpolation of Re and Im)."""
    f_hz = np.asarray(f_hz, float)
    order = np.argsort(f_hz)
    f_hz, s = f_hz[order], np.asarray(s)[..., order]
    grid = np.linspace(f_hz[0], f_hz[-1], f_hz.size)
    if np.allclose(np.diff(f_hz), grid[1] - grid[0], rtol=1e-6, atol=0):
        return grid, s
    flat = s.reshape(-1, f_hz.size)
    out = np.array([np.interp(grid, f_hz, row.real) + 1j * np.interp(grid, f_hz, row.imag) for row in flat])
    return grid, out.reshape(s.shape[:-1] + (grid.size,))


def _window(n: int, kind: str) -> np.ndarray:
    if kind == "hann":
        return np.hanning(n) if n > 2 else np.ones(n)
    if kind == "kaiser":
        return np.kaiser(n, 6.0)
    return np.ones(n)


def group_delay_ns(f_hz: np.ndarray, s: np.ndarray) -> np.ndarray:
    """τ_g = −dφ/dω (ns), from the unwrapped phase."""
    phase = np.unwrap(np.angle(s), axis=-1)
    return -np.gradient(phase, 2 * np.pi * f_hz, axis=-1) * 1e9


def propagate(f_hz, s, *, center_hz: float | None = None, bandwidth_hz: float | None = None,
              window: str = "hann") -> PulseResult:
    """The pulse response of one trace (``s`` shape (N,)) or of every trace of a sweep (``s`` shape (N, M))."""
    s = np.asarray(s)
    if not np.iscomplexobj(s):
        raise ValueError("The channel has no phase (not complex): a pulse cannot be worked out.")
    if s.ndim == 2:
        s = s.T                                           # (M, N)
    f, s = _uniform(f_hz, s)
    n = f.size
    if n < 8:
        raise ValueError("Too few frequency points for a pulse.")
    df = f[1] - f[0]
    span = f[-1] - f[0]
    fc = float(center_hz) if center_hz else 0.5 * (f[0] + f[-1])
    bw = float(bandwidth_hz) if bandwidth_hz else 0.5 * span
    bw = max(bw, 4 * df)
    sigma = bw / 2.355                                    # bandwidth = FWHM of the pulse spectrum
    spectrum = np.exp(-0.5 * ((f - fc) / sigma) ** 2) * _window(n, window)
    size = PAD * n
    dt = 1.0 / (size * df)
    t = (np.arange(size) - size // 2) * dt

    def envelope(values):
        line = np.zeros(values.shape[:-1] + (size,), complex)
        line[..., :n] = values
        # baseband about f_c: the first sample sits at f[0] − f_c
        out = np.fft.ifft(line, axis=-1) * size
        out = out * np.exp(2j * np.pi * (f[0] - fc) * (np.arange(size) * dt))
        return np.fft.fftshift(out, axes=-1)

    incident_c = envelope(spectrum)
    scale = np.max(np.abs(incident_c)) or 1.0
    incident = np.abs(incident_c) / scale
    output = np.abs(envelope(s * spectrum)) / scale
    t_ns = t * 1e9
    peak = t_ns[np.argmax(output, axis=-1)]
    energy_in = np.sum(incident ** 2)
    transmitted = np.sum(output ** 2, axis=-1) / energy_in
    warnings = []
    edge = max(1, size // 40)
    ends = np.maximum(np.max(output[..., :edge], axis=-1), np.max(output[..., -edge:], axis=-1))
    loudest = np.max(output, axis=-1).clip(min=1e-30)
    early = t_ns < -2e9 / bw                             # output before the pulse arrives: a wrapped late echo
    if np.any(ends > 0.05 * loudest) or np.any(np.max(output[..., early], axis=-1) > 0.05 * loudest):
        warnings.append("wrap")
    if span < 4 * df:
        warnings.append("narrow")
    return PulseResult(t_ns, incident, output, f, s, spectrum, group_delay_ns(f, s), fc, bw,
                       resolution_ns=1e9 / bw, window_ns=1e9 / df, peak_delay_ns=peak,
                       transmitted=transmitted, warnings=warnings)
