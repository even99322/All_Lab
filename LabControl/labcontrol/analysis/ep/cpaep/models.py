# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/cpaep/models.py 複製，請勿直接修改。
"""Physical models, written from the papers rather than from fixed matrices.

References
----------
[W]  C. Wang et al., Science 373, 1261 (2021) and its SM (TCMT, Eqs. S5–S8,
     S26, S40–S41, S49).
[B]  "Braiding reflectionless states in non-Hermitian magnonics",
     Nat. Phys. 20, 1904 (2024), Eqs. (1), (4)–(6).

One-port magnon device: two YIG spheres above a waveguide that ends in a
reflective load (r ≈ 1).  With φ_j the round-trip-half propagation phase from
the load to YIG j ([B] Eq. 4 with θ2 = φ_near, θ1 = φ_far − φ_near) the
radiative self-energy is a mirror Green's function

    Σ_ij^(±) = −2 √(κ_i κ_j) · sin(φ_<) · e^{± i φ_>},

with φ_< / φ_> the phases of the nearer / farther sphere.  Then

    H_res = diag(ω_j − iγ_j) + Σ^(+),     H_RZ = diag(ω_j − iγ_j) + Σ^(−),
    S(ω)  = A e^{iφ} e^{−i2π(ω−ω_ref)τ} · det(ω − H_RZ) / det(ω − H_res).   ([B] Eq. 1)

Named geometries (labels as in this lab's spec: YIG 1 fixed, YIG 2 swept):
  LR (CPAEP):  YIG 1 nearer the load at an antinode (φ1 = π/2), YIG 2 at a node
               (φ2 = π).  Σ11 = −2iκ1, Σ22 = 0, Σ12 = 2√(κ1κ2) ≡ g (real).
               This is exactly the spec's H_res / H_Z and the one-channel
               TCMT model of [W] with γ_W = 2γ, γc1 = 4κ1, κ_W = g.
  LA (RSMEP):  both at antinodes (φ1 = π/2, φ2 = 3π/2).  Σ_jj = −2iκ_j,
               Σ12 = 2i√(κ1κ2) ([B] with θ1 = π, θ2 = π/2).
Units: MHz for every frequency and rate, μs for τ.
"""

from __future__ import annotations

import numpy as np
from .report_lang import BiDict, T

# Geometry presets: (phase of YIG 1, phase of YIG 2) measured from the load.
GEOMETRIES = {
    "LR": (np.pi / 2, np.pi),          # YIG 1 antinode (nearer), YIG 2 node
    "LA": (np.pi / 2, 3 * np.pi / 2),  # both antinodes
}
GEOMETRY_LABEL = BiDict({"LR": ("LR（CPAEP：YIG1 antinode、YIG2 node）", "LR (CPAEP: YIG1 antinode, YIG2 node)"),
                         "LA": ("LA（RSMEP：兩顆都在 antinode）", "LA (RSMEP: both at antinodes)"),
                         "none": ("無耦合（YIG2 不參與）", "No coupling (YIG2 not involved)"),
                         "general": ("一般位置（相位 φ1、φ2 自由）", "General position (phases φ1, φ2 free)")})


# --------------------------------------------------------------------------
# Hamiltonian elements
# --------------------------------------------------------------------------
def self_energy(k1, k2, ph1, ph2, sign):
    """Σ11, Σ22, Σ12 of the mirror-terminated waveguide; sign +1 → H_res, −1 → H_RZ."""
    near, far = (ph1, ph2) if ph1 <= ph2 else (ph2, ph1)
    s11 = -2 * k1 * np.sin(ph1) * np.exp(sign * 1j * ph1)
    s22 = -2 * k2 * np.sin(ph2) * np.exp(sign * 1j * ph2)
    s12 = -2 * np.sqrt(k1 * k2) * np.sin(near) * np.exp(sign * 1j * far)
    return s11, s22, s12


def elements(f1, f2, g1, g2, k1, k2, ph1, ph2):
    """(a, b, c, d) of H_res and of H_RZ.  f2 may be an array (broadcast)."""
    r11, r22, r12 = self_energy(k1, k2, ph1, ph2, +1)
    z11, z22, z12 = self_energy(k1, k2, ph1, ph2, -1)
    res = (f1 - 1j * g1 + r11, r12, r12, f2 - 1j * g2 + r22)
    rz = (f1 - 1j * g1 + z11, z12, z12, f2 - 1j * g2 + z22)
    return res, rz


def _det2(f, a, b, c, d):
    return (f - a) * (f - d) - b * c


def ratio(f, f1, f2, g1, g2, k1, k2, ph1, ph2):
    """det(f − H_RZ)/det(f − H_res)  ([B] Eq. 1)."""
    res, rz = elements(f1, f2, g1, g2, k1, k2, ph1, ph2)
    return _det2(f, *rz) / _det2(f, *res)


def eigen_2x2(a, b, c, d):
    """Eigenvalues of [[a, b], [c, d]] (broadcast), sorted by real part."""
    tr, det = a + d, a * d - b * c
    root = np.sqrt((tr / 2) ** 2 - det + 0j)
    e1, e2 = tr / 2 - root, tr / 2 + root
    swap = np.real(e1) > np.real(e2)
    return np.where(swap, e2, e1), np.where(swap, e1, e2)


def zeros_poles(f1, f2, g1, g2, k1, k2, ph1, ph2):
    res, rz = elements(f1, f2, g1, g2, k1, k2, ph1, ph2)
    return np.array(eigen_2x2(*rz)), np.array(eigen_2x2(*res))


# Spec-compatible wrappers (kept for tests and for the spec's notation).
def lr_matrices(f1, f2, g1, g2, k1, g):
    k2 = g ** 2 / (4 * k1)
    res, rz = elements(f1, f2, g1, g2, k1, k2, *GEOMETRIES["LR"])
    return np.array([[res[0], res[1]], [res[2], res[3]]]), np.array([[rz[0], rz[1]], [rz[2], rz[3]]])


def lr_ratio(f, f1, f2, g1, g2, k1, g):
    return ratio(f, f1, f2, g1, g2, k1, g ** 2 / (4 * k1), *GEOMETRIES["LR"])


def la_ratio(f, f1, f2, g1, g2, k1, k2):
    return ratio(f, f1, f2, g1, g2, k1, k2, *GEOMETRIES["LA"])


def background(f, amplitude, phase, tau, f_ref=0.0):
    """A·e^{iφ}·e^{−i2π(f − f_ref)τ}."""
    return amplitude * np.exp(1j * phase) * np.exp(-2j * np.pi * (f - f_ref) * tau)


# --------------------------------------------------------------------------
# EP conditions from the papers
# --------------------------------------------------------------------------
def ep_conditions(geometry: str):
    """Functions of the parameters that vanish at the real-axis EP of R-zeros.

    LR / CPAEP ([W] SM Eq. S26 in this lab's symbols, Δ21 = f2 − f1):
        Δ21 = 0,  2κ1 = γ1 + γ2,  g = γ2      (g = 2√(κ1κ2))
      γ1 = γ2 is NOT required for the CPA EP; it is the extra condition that
      also merges the poles (non-generic CPA EP).  The spec's
      "γ1 = γ2 = κ1 = g" is that special point.
    LA / RSMEP ([B] Eq. 6):
        γ1 = 2κ1,  γ2 = 2κ2,  |Δ21| = 4√(κ1κ2)
    """
    if geometry == "LR":
        return {T("Δ21（EP 掃描）", "Δ21 (EP sweep)"): lambda v, d: d,
                "2κ1 − (γ1 + γ2)": lambda v, d: 2 * v["k1"] - v["g1"] - v["g2"],
                "g − γ2": lambda v, d: 2 * np.sqrt(v["k1"] * v["k2"]) - v["g2"]}
    if geometry == "LA":
        return {"γ1 − 2κ1": lambda v, d: v["g1"] - 2 * v["k1"],
                "γ2 − 2κ2": lambda v, d: v["g2"] - 2 * v["k2"],
                T("|Δ21| − 4√(κ1κ2)（EP 掃描）", "|Δ21| − 4√(κ1κ2) (EP sweep)"): lambda v, d: abs(d) - 4 * np.sqrt(v["k1"] * v["k2"])}
    return {}


def pole_merge_condition(geometry: str):
    """Informational: when do the poles merge as well (non-generic case)."""
    if geometry == "LR":
        return "γ1 − γ2", lambda v: v["g1"] - v["g2"]
    if geometry == "LA":
        return "κ1 − κ2", lambda v: v["k1"] - v["k2"]
    return None


# --------------------------------------------------------------------------
# §4 line shapes
# --------------------------------------------------------------------------
def pole_product(d, Gamma, sr, q):
    """(δ + iΓ)² − s², s = sr + i·q·Γ  (|q| < 1 keeps both poles in the lower half plane).

    The two poles are p = −iΓ ± s.  Their real-part centre sits at the double
    zero because Re tr H_res = Re tr H_RZ in this model, so three numbers
    (Γ, sr, q) describe any pole pair.  s = 0 is the double pole of the
    symmetric point, giving the spec's closed form (δ/(δ + iΓ))².
    """
    s = sr + 1j * q * Gamma
    return (d + 1j * Gamma) ** 2 - s ** 2


def closed_form_ep(delta, Gamma):
    """S(δ) = (δ/(δ + iΓ))² at the symmetric (double-pole) EP."""
    return (delta / (delta + 1j * Gamma)) ** 2


def cpa_ep_power(delta, g1, g2):
    """[W] SM Eq. S49 for the LR geometry at a general CPA EP (this lab's rates)."""
    d2 = np.asarray(delta, float) ** 2
    return d2 ** 2 / (d2 ** 2 + 4 * g1 * (g1 + g2) * d2 + 4 * g2 ** 2 * (g1 + g2) ** 2)


def power_family(f, f0, Gamma, n, B0, b1, F, sr=0.0, q=0.0):
    """R = B0 (1 + b1 δ) · (δ² / |(δ + iΓ)² − s²|)^{n/2} + F.

    n = 4 is exactly |S|² at a real double zero with an arbitrary pole pair
    ([W] Eq. S49, [B] at the RSM EP); n = 2 with s = 0 is the Lorentzian CPA.
    """
    d = np.asarray(f, dtype=float) - f0
    shape = (d * d / np.abs(pole_product(d, Gamma, sr, q))) ** (n / 2)
    return B0 * (1.0 + b1 * d) * shape + F


def complex_family(f, f0, Gamma, m, C, phi, sr=0.0, q=0.0, z2=0j):
    """S = C e^{iφ} (δ)(δ − z2)^{m−1… } / ((δ + iΓ)² − s²).

    m = 2: double zero at f0 (z2 ignored).  m = 1: one zero at f0 and a second
    zero z2 (complex, free).  m = 2 is m = 1 with z2 = 0, so the comparison
    asks whether the second zero sits on the first one.
    """
    d = np.asarray(f, dtype=float) - f0
    numerator = d * d if m == 2 else d * (d - z2)
    return C * np.exp(1j * phi) * numerator / pole_product(d, Gamma, sr, q)


def half_power_detuning(n: float) -> float:
    """|δ|/Γ where the double-pole family reaches B0/2."""
    q = 0.5 ** (2.0 / n)
    return float(np.sqrt(q / (1.0 - q)))
