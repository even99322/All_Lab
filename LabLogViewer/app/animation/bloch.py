"""B. Band gap — the wave inside the periodic structure (v1.1.0 Animation Demo).

Model simulation built on the Bloch unit-cell fit of Topic Analysis › Band Gap (``topic/theory.py``, same cell
matrices). A unit wave comes in at port 1, the far end is matched (Z₀); the voltage at every point of the N cells
follows from the ABCD matrices, walking back from the output. Each transmission-line section is cut into pieces so
the wave is drawn smoothly inside the cells.

In a pass band the wave runs through; inside a gap it decays within a few cells (Im k·a Np per cell) and most of
it is reflected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.analysis.topic.theory import CELL_MODELS, Z0, bloch, cell_abcd, shunt_abcd, tl_abcd

PIECES = 12                                    # pieces per transmission-line section (drawing only)


@dataclass
class BlochModel:
    model: str
    params: dict
    n_cells: int
    f_lo_hz: float
    f_hi_hz: float
    r2_db: float = float("nan")
    verdict: str = ""
    model_gaps: list = field(default_factory=list)      # [{lo_hz, hi_hz, max_np}]
    measured_bands: list = field(default_factory=list)  # [{lo_hz, hi_hz}]
    source: str = ""

    def to_dict(self) -> dict:
        return {"kind": "bloch", "model": self.model, "params": {k: float(v) for k, v in self.params.items()},
                "n_cells": int(self.n_cells), "f_lo_hz": float(self.f_lo_hz), "f_hi_hz": float(self.f_hi_hz),
                "r2_db": float(self.r2_db), "verdict": self.verdict,
                "model_gaps": [{k: float(v) for k, v in g.items() if k in ("lo_hz", "hi_hz", "max_np")}
                               for g in self.model_gaps],
                "measured_bands": [{k: float(v) for k, v in b.items() if k in ("lo_hz", "hi_hz")}
                                   for b in self.measured_bands],
                "source": self.source}

    @classmethod
    def from_dict(cls, data: dict) -> "BlochModel":
        if data.get("kind") != "bloch":
            raise ValueError("Not a Bloch (Band Gap) result.")
        if data["model"] not in CELL_MODELS:
            raise ValueError(f"Unknown cell model {data['model']}")
        return cls(str(data["model"]), {k: float(v) for k, v in data["params"].items()}, int(data["n_cells"]),
                   float(data["f_lo_hz"]), float(data["f_hi_hz"]), float(data.get("r2_db", float("nan"))),
                   str(data.get("verdict", "")), list(data.get("model_gaps", [])), list(data.get("measured_bands", [])),
                   str(data.get("source", "")))


def model_from_gap(gap, source: str = "") -> BlochModel:
    """The Bloch fit of a Band Gap result (``GapResult.bloch``)."""
    b = getattr(gap, "bloch", None)
    if b is None:
        raise ValueError("This Band Gap result has no Bloch unit-cell fit.")
    f = np.asarray(b.f_hz, float)
    return BlochModel(b.model, dict(b.params), int(b.n_cells), float(f.min()), float(f.max()), float(b.r2_db),
                      str(b.verdict), list(b.gaps), list(getattr(gap, "bands", []) or []), source)


def _pieces(f_hz: float, model: str, p: dict, z0: float = Z0, pieces: int = PIECES):
    """The cell as a list of (matrix, length fraction) — transmission lines cut into ``pieces``."""
    w = 2 * np.pi * f_hz
    loss = p.get("loss", 0.0)
    out = []
    if model == "step":
        t1 = w * p["tau1_ns"] * 1e-9 * (1 - 1j * loss)
        t2 = w * p["tau2_ns"] * 1e-9 * (1 - 1j * loss)
        total = p["tau1_ns"] + p["tau2_ns"]
        for theta, z, length in ((t1, z0, p["tau1_ns"]), (t2, z0 * p["z_ratio"], p["tau2_ns"])):
            for _ in range(pieces):
                out.append((tl_abcd(np.asarray(theta / pieces), z), length / pieces / total))
        return out
    th = w * p["tau_ns"] * 1e-9 * (1 - 1j * loss)
    if model == "loaded":
        y = 1j * w * p["c_pf"] * 1e-12
    else:
        y = p["g_ms"] * 1e-3 / (1 + 2j * (f_hz - p["f_res_ghz"] * 1e9) / (p["width_mhz"] * 1e6))
    half = [(tl_abcd(np.asarray(th / 2 / pieces), z0), 0.5 / pieces) for _ in range(pieces)]
    return half + [(shunt_abcd(np.asarray(y)), 0.0)] + half


@dataclass
class Field:
    x_cells: np.ndarray          # (P,) position in cells (0 … N)
    voltage: np.ndarray          # (P,) complex V(x) for a unit incident wave
    s21: complex
    s11: complex
    ka: complex                  # Bloch phase per cell at this frequency


def field_at(m: BlochModel, f_hz: float) -> Field:
    """V along the structure for a unit wave coming in at port 1, port 2 matched."""
    cell = _pieces(f_hz, m.model, m.params)
    v = np.array([1.0 + 0j, 1.0 / Z0])         # at the output: V = 1, I = V / Z0 (matched)
    voltages, positions = [v[0]], [float(m.n_cells)]
    x = float(m.n_cells)
    for _ in range(m.n_cells):
        for matrix, length in reversed(cell):
            v = matrix @ v
            x -= length
            if length > 0:
                voltages.append(v[0])
                positions.append(x)
    v_in, i_in = v
    incident = (v_in + Z0 * i_in) / 2           # the wave travelling into port 1
    reflected = (v_in - Z0 * i_in) / 2
    order = np.argsort(positions)
    voltage = np.asarray(voltages)[order] / incident
    m_cell = cell_abcd(np.array([f_hz]), m.model, m.params)[0]
    return Field(np.asarray(positions)[order], voltage, complex(1.0 / incident), complex(reflected / incident),
                 complex(bloch(m_cell[None])[0]))


def dispersion(m: BlochModel, n: int = 600):
    f = np.linspace(m.f_lo_hz, m.f_hi_hz, n)
    return f, bloch(cell_abcd(f, m.model, m.params))


def pulse(m: BlochModel, center_hz: float, bandwidth_hz: float, n_freq: int = 256, n_time: int = 200):
    """|V(x, t)| of a Gaussian pulse (envelope, carrier removed) — (times ns, x, |V|)."""
    f = np.linspace(max(m.f_lo_hz, center_hz - 1.5 * bandwidth_hz), min(m.f_hi_hz, center_hz + 1.5 * bandwidth_hz),
                    n_freq)
    sigma = bandwidth_hz / 2.355
    weights = np.exp(-0.5 * ((f - center_hz) / sigma) ** 2)
    fields = [field_at(m, fi) for fi in f]
    x = fields[0].x_cells
    v = np.array([fd.voltage for fd in fields])  # (F, P)
    delay = sum(p.get("tau1_ns", 0) + p.get("tau2_ns", 0) + p.get("tau_ns", 0) for p in (m.params,))
    t_end = 3 * m.n_cells * max(delay, 1e-3) + 6e9 / bandwidth_hz
    t = np.linspace(-3e9 / bandwidth_hz, t_end, n_time)
    phase = np.exp(2j * np.pi * (f - center_hz)[None, :] * t[:, None] * 1e-9)       # (T, F)
    envelope = np.abs(phase @ (weights[:, None] * v)) / np.sum(weights)
    return t, x, envelope
