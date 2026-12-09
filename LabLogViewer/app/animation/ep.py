"""C. EP — energy exchange of the two modes and the Riemann surface (v1.1.0 Animation Demo).

Model simulation built on the EP §5 map fit: the same Hamiltonians as the fit (``cpaep/models.py``):

    H_res — the poles: how the two YIG modes actually ring down after a kick (free decay);
    H_RZ  — the zeros: the matrix whose exceptional point the EP analysis looks for (CPA / reflection zeros).

The two-mode amplitudes follow  i da/dt = 2π H a  (H in MHz, t in μs), started with only YIG 1 excited. The
shared decay (or gain) of both modes, Im tr H / 2, is taken out and shown as a separate number, so the picture
shows how the energy is *shared* between the modes:

* below the EP the modes trade energy back and forth (the eigenvalues differ in their real part);
* at the EP there is no oscillation: the sharing follows a polynomial in t (the hallmark of an EP);
* above the EP one mode outlives the other (the eigenvalues differ in their imaginary part).

Riemann surface: the eigenvalues over (Δ21, γ2). Going once around the EP swaps the two eigenvalues; twice brings
them back.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.analysis.yig_fitting.cpaep.models import elements


@dataclass
class EPModel:
    geometry: str
    values: dict                   # f1, g1, g2, k1, k2, c, f_off, (ph1, ph2) — MHz
    phases: tuple[float, float]
    delta_ep: float                # Δ21 at the EP of the zeros (MHz)
    current_ep: float
    overall: str = ""
    conclusion: str = ""
    chi2_red: float = float("nan")
    source: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"kind": "ep", "geometry": self.geometry, "values": {k: float(v) for k, v in self.values.items()},
                "phases": [float(x) for x in self.phases], "delta_ep": float(self.delta_ep),
                "current_ep": float(self.current_ep), "overall": self.overall, "conclusion": self.conclusion,
                "chi2_red": float(self.chi2_red), "source": self.source}

    @classmethod
    def from_dict(cls, data: dict) -> "EPModel":
        if data.get("kind") != "ep":
            raise ValueError("Not an EP result.")
        return cls(str(data["geometry"]), {k: float(v) for k, v in data["values"].items()},
                   tuple(float(x) for x in data["phases"]), float(data["delta_ep"]), float(data["current_ep"]),
                   str(data.get("overall", "")), str(data.get("conclusion", "")),
                   float(data.get("chi2_red", float("nan"))), str(data.get("source", "")))

    def matrices(self, delta: float, g2: float | None = None):
        """(H_res, H_RZ) as 2×2 arrays at detuning Δ21 = f2 − f1 (MHz)."""
        v = self.values
        res, rz = elements(v["f1"], v["f1"] + delta, v["g1"], v["g2"] if g2 is None else g2, v["k1"], v["k2"],
                           *self.phases)
        return np.array([[res[0], res[1]], [res[2], res[3]]]), np.array([[rz[0], rz[1]], [rz[2], rz[3]]])

    def rate_scale(self) -> float:
        v = self.values
        return float(max(v["g1"], v["g2"], v["k1"], v["k2"], 2 * np.sqrt(v["k1"] * v["k2"]), 1e-6))


def model_from_bundle(bundle) -> EPModel:
    """The §5 result of a finished EP analysis (``cpaep`` bundle)."""
    m = getattr(bundle, "map", None)
    if m is None:
        raise ValueError("This EP result has no §5 map fit.")
    from app.analysis.yig_fitting.cpaep.fit_map import phases

    fit = m.full
    chi2_red = fit.chi2 / max(fit.n_res - fit.k, 1)
    source = f"{getattr(bundle.dataset, 'source', '')} · {getattr(bundle.dataset, 'channel', '')}"
    return EPModel(fit.model, dict(fit.values), tuple(float(x) for x in phases(fit.model, fit.values)),
                   float(m.delta_ep), float(m.current_ep), str(m.overall), str(m.conclusion), float(chi2_red),
                   source)


@dataclass
class Evolution:
    t_us: np.ndarray               # (T,)
    share: np.ndarray              # (T, 2) |a_j|² / (|a1|² + |a2|²)
    energy: np.ndarray             # (T, 2) |a_j|² with the shared decay removed (start 1, 0)
    total: np.ndarray              # (T,) |a1|² + |a2|² as it really is (shared decay included)
    eigen: np.ndarray              # (2,) eigenvalues (MHz) of the matrix used
    regime: str                    # "below" | "at" | "above"
    split: complex                 # λ+ − λ−


def evolve(matrix: np.ndarray, t_us: np.ndarray, *, at_tolerance: float = 0.05,
           scale: float | None = None) -> Evolution:
    """Exact 2×2 evolution a(t) = exp(−i2πHt)·(1, 0), with the shared Im tr H/2 taken out."""
    h = np.asarray(matrix, complex)
    mean = np.trace(h) / 2
    k = h - mean * np.eye(2)                      # traceless part: eigenvalues ±q
    q = np.sqrt(-np.linalg.det(k) + 0j)
    t = np.asarray(t_us, float)
    w = 2 * np.pi * t
    # exp(−iKw) = cos(qw)·1 − i·sin(qw)/q·K   (sin(qw)/q → w as q → 0: the EP)
    cos = np.cos(q * w)
    sinc = np.where(np.abs(q) > 1e-12, np.sin(q * w) / np.where(np.abs(q) > 1e-12, q, 1), w)
    a1 = cos - 1j * sinc * k[0, 0]
    a2 = -1j * sinc * k[1, 0]
    energy = np.stack([np.abs(a1) ** 2, np.abs(a2) ** 2], axis=1)
    shared = np.exp(2 * np.imag(mean) * w)          # what the common decay / gain does to the total
    total = energy.sum(axis=1) * shared
    share = energy / np.maximum(energy.sum(axis=1, keepdims=True), 1e-300)
    eigen = np.linalg.eigvals(h)
    split = 2 * q
    size = scale or max(float(np.max(np.abs(h - np.diag(np.diag(h))))), 1e-9)
    if abs(split) < at_tolerance * size:
        regime = "at"
    elif abs(np.real(split)) >= abs(np.imag(split)):
        regime = "below"
    else:
        regime = "above"
    return Evolution(t, share, energy, total, eigen, regime, complex(split))


def default_duration(model: EPModel) -> float:
    """About four exchange periods of the coupling (μs)."""
    g = 2 * np.sqrt(model.values["k1"] * model.values["k2"])
    return float(4.0 / max(g, 0.1 * model.rate_scale(), 1e-6))


@dataclass
class Surface:
    delta: np.ndarray              # (N,)
    g2: np.ndarray                 # (M,)
    upper: np.ndarray              # (M, N) eigenvalue sheet 1
    lower: np.ndarray              # (M, N) sheet 2
    loop: np.ndarray               # (K, 2) loop around the EP in (Δ, γ2)
    loop_values: np.ndarray        # (K, 2) the two eigenvalues followed continuously along the loop


def riemann(model: EPModel, which: str = "zeros", n: int = 120, loops: int = 2, points: int = 240) -> Surface:
    """Eigenvalue sheets of H_RZ (zeros) or H_res (poles) over (Δ21, γ2) around the EP, and a loop around it."""
    v = model.values
    scale = model.rate_scale()
    delta = model.delta_ep + np.linspace(-3, 3, n) * scale
    g2 = v["g2"] + np.linspace(-1.5, 1.5, n) * scale * 0.5
    g2 = g2[g2 > 0] if np.any(g2 > 0) else g2
    upper = np.empty((g2.size, delta.size), complex)
    lower = np.empty_like(upper)
    index = 1 if which == "zeros" else 0
    for i, gg in enumerate(g2):
        for j, d in enumerate(delta):
            ev = np.linalg.eigvals(model.matrices(d, gg)[index])
            ev = ev[np.argsort(ev.real)]
            lower[i, j], upper[i, j] = ev[0], ev[1]
    angle = np.linspace(0, 2 * np.pi * loops, points * loops)
    loop = np.stack([model.delta_ep + 1.2 * scale * np.cos(angle),
                     v["g2"] + 0.35 * scale * np.sin(angle)], axis=1)
    loop[:, 1] = np.maximum(loop[:, 1], 1e-6)
    followed = np.empty((loop.shape[0], 2), complex)
    previous = None
    for k, (d, gg) in enumerate(loop):
        ev = np.linalg.eigvals(model.matrices(d, gg)[index])
        if previous is not None and abs(ev[0] - previous[1]) + abs(ev[1] - previous[0]) < \
                abs(ev[0] - previous[0]) + abs(ev[1] - previous[1]):
            ev = ev[::-1]                                # follow each eigenvalue continuously
        followed[k] = ev
        previous = ev
    return Surface(delta, g2, upper, lower, loop, followed)
