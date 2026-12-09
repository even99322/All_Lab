"""D. Giant atom / GSE — interference of the coupling points (v1.1.0 Animation Demo).

Model simulation built on Topic Analysis › Giant Spin Ensemble: each coupling point k of a giant atom (strength
a_k, delay τ_k, phase φ_k — the same numbers as κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|²) sends a wave both ways
along the line. Their sum to the right of all points has |·|² = κ_rad(f); at the frequencies where the waves
cancel, the giant atom hardly radiates (a dark state).

Positions are delays (ns) along the line, relative to the first point; one linewidth curve cannot tell the order
or the mirror image of the points — the picture shows one possible arrangement.

With two GSEs and the coupling model, both sets of points are drawn and the exchange coupling g and the collective
decay Γ_coll at the chosen frequency come from ``topic/theory.rates`` (Kockum's coefficients).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class GSEBranch:
    points: list[tuple[float, float, float]]     # (a √MHz, τ ns, φ rad)
    f_hz: np.ndarray                             # resonance frequencies with data
    krad_mhz: np.ndarray                         # measured radiative width there
    verdict: str = ""

    def krad(self, f_hz) -> np.ndarray:
        x = np.asarray(f_hz, float) / 1e9
        s = np.zeros(np.shape(x), complex)
        for a, tau, phi in self.points:
            s = s + a * np.exp(1j * (2 * np.pi * x * tau + phi))
        return np.abs(s) ** 2


@dataclass
class GSEModel:
    branches: list[GSEBranch]
    coupled: list[dict] | None = None            # GiantMode fields of the coupling model, if fitted
    topologies: dict = field(default_factory=dict)
    source: str = ""

    def to_dict(self) -> dict:
        return {"kind": "gse",
                "branches": [{"points": [[float(v) for v in p] for p in b.points],
                              "f_hz": [float(v) for v in b.f_hz], "krad_mhz": [float(v) for v in b.krad_mhz],
                              "verdict": b.verdict} for b in self.branches],
                "coupled": self.coupled, "topologies": {str(k): v for k, v in self.topologies.items()},
                "source": self.source}

    @classmethod
    def from_dict(cls, data: dict) -> "GSEModel":
        if data.get("kind") != "gse":
            raise ValueError("Not a Giant Spin Ensemble result.")
        branches = [GSEBranch([tuple(float(v) for v in p) for p in b["points"]], np.asarray(b["f_hz"], float),
                              np.asarray(b["krad_mhz"], float), str(b.get("verdict", ""))) for b in data["branches"]]
        if not branches or not all(b.points for b in branches):
            raise ValueError("The result has no coupling points.")
        return cls(branches, data.get("coupled"), dict(data.get("topologies") or {}), str(data.get("source", "")))

    def modes(self):
        from app.analysis.topic.theory import GiantMode

        if not self.coupled:
            return None
        return [GiantMode(list(m["points_ns"]), list(m["gammas_mhz"]), float(m["f0_hz"]), float(m["slope_hz"]),
                          float(m["kint_mhz"])) for m in self.coupled]


def model_from_gse(res, source: str = "") -> GSEModel:
    """The GSE result of Topic Analysis (``MultiGSEResult``), with the coupling model when it was fitted."""
    branches = []
    for br in getattr(res, "branches", []) or []:
        fit = br.get("fit")
        if fit is None or not fit.points:
            continue
        ok = np.isfinite(fit.f_hz) & np.isfinite(fit.krad_mhz)
        branches.append(GSEBranch([(p.amplitude, p.tau_ns, p.phase) for p in fit.points], np.asarray(fit.f_hz)[ok],
                                  np.asarray(fit.krad_mhz)[ok], str(fit.verdict)))
    if not branches:
        raise ValueError("This GSE result has no fitted coupling points.")
    coupled, topologies = None, {}
    c = getattr(res, "coupled", None)
    if c is not None and getattr(c, "modes", None):
        coupled = [{"points_ns": [float(v) for v in m.points_ns], "gammas_mhz": [float(v) for v in m.gammas_mhz],
                    "f0_hz": float(m.f0_hz), "slope_hz": float(m.slope_hz), "kint_mhz": float(m.kint_mhz)}
                   for m in c.modes]
        topologies = {f"{j + 1}-{k + 1}": v for (j, k), v in (c.topologies or {}).items()}
    return GSEModel(branches, coupled, topologies, source)


@dataclass
class Wave:
    x_ns: np.ndarray             # positions along the line (delay, ns)
    field: np.ndarray            # complex field (right- plus left-going) for a unit drive at frequency f
    right: complex               # amplitude far to the right: |right|² = κ_rad(f)
    left: complex


def wave(branch: GSEBranch, f_hz: float, n: int = 1200) -> Wave:
    """The waves of every coupling point along the line at frequency ``f_hz``."""
    taus = np.array([p[1] for p in branch.points])
    span = max(float(np.ptp(taus)), 0.0)
    wavelength = 1e9 / max(f_hz, 1.0)                       # one period in ns
    margin = max(2.5 * wavelength, 0.25 * span, 0.5)
    x = np.linspace(taus.min() - margin, taus.max() + margin, n)
    k = 2 * np.pi * f_hz * 1e-9
    field = np.zeros(n, complex)
    right = left = 0j
    for a, tau, phi in branch.points:
        source_r = a * np.exp(1j * (k * tau + phi))         # the point's share of the right-going wave
        source_l = a * np.exp(-1j * (k * tau + phi))        # and of the left-going one (|Σ|² = κ_rad on both sides)
        field += np.where(x >= tau, source_r * np.exp(-1j * k * x), 0)
        field += np.where(x < tau, source_l * np.exp(1j * k * x), 0)
        right += source_r
        left += source_l
    return Wave(x, field, right, left)


def rates_at(model: GSEModel, f_hz: float) -> dict | None:
    modes = model.modes()
    if not modes or len(modes) < 2:
        return None
    from app.analysis.topic.theory import rates

    return rates(f_hz, modes)
