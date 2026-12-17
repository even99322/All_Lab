// Two resonant modes coupled at the SAME point of one waveguide (one open
// continuum, two propagation directions): the Friedrich–Wintgen bound state
// in the continuum [BIC-01]. Project conventions: time exp(-iωt); Γ, l are
// ENERGY rates (rad/s), amplitudes decay at half the rate; g is the direct
// amplitude coupling (rad/s).
//
//   da/dt = -i H a + Dᵀ s+ ,   s- = C s+ + D a
//   H = [[ω1, g],[g, ω2]] - (i/2) [[Γ1+l1, √(Γ1Γ2)],[√(Γ1Γ2), Γ2+l2]]
//   D = -i [kᵀ; kᵀ],  k = (√(Γ1/2), √(Γ2/2)),  C = [[0,1],[1,0]]
//
// Port 1 = left, port 2 = right. A wave sent in from the left:
//   r = i kᵀ (H - ω)⁻¹ k,   t = 1 + r.
// Friedrich–Wintgen condition (lossless BIC): g(Γ1 − Γ2) = √(Γ1Γ2)(ω1 − ω2).
import {
  add,
  complex,
  divide,
  modulusSquared,
  multiply,
  phasor,
  scale,
  subtract,
  type Complex,
} from "../../core/complex.ts";
import { PhysicsInputError } from "../../core/errors.ts";
import { csqrt } from "../ep/model.ts";

export const BIC_MODEL_ID = "qel.bic.friedrich-wintgen.two-mode";

export type BicConfig = Readonly<{
  omega1: number;
  omega2: number;
  /** Radiative energy rates into the waveguide (both directions together). */
  gamma1: number;
  gamma2: number;
  /** Intrinsic (material) energy loss rates. */
  loss1: number;
  loss2: number;
  /** Direct amplitude coupling between the two modes. */
  g: number;
}>;

type C2 = readonly [Complex, Complex];
type M2 = readonly [C2, C2];

function check(c: BicConfig) {
  for (const [key, value] of Object.entries(c)) {
    if (!Number.isFinite(value))
      throw new PhysicsInputError(`${key} must be finite`);
    if (["gamma1", "gamma2", "loss1", "loss2"].includes(key) && value < 0)
      throw new PhysicsInputError(`${key} must be non-negative`);
  }
}

export function hamiltonian(c: BicConfig): M2 {
  const cross = Math.sqrt(c.gamma1 * c.gamma2) / 2;
  return [
    [complex(c.omega1, -(c.gamma1 + c.loss1) / 2), complex(c.g, -cross)],
    [complex(c.g, -cross), complex(c.omega2, -(c.gamma2 + c.loss2) / 2)],
  ];
}

/** Eigenvalues and normalised eigenvectors of the symmetric 2×2 H. */
export function eigenmodes(c: BicConfig) {
  check(c);
  const h = hamiltonian(c);
  const mean = scale(add(h[0][0], h[1][1]), 0.5);
  const half = scale(subtract(h[0][0], h[1][1]), 0.5);
  const root = csqrt(add(multiply(half, half), multiply(h[0][1], h[1][0])));
  const values = [subtract(mean, root), add(mean, root)] as const;
  const vectors = values.map((lambda) => {
    // (H - λ) v = 0  →  v ∝ (h12, λ − h11), or (λ − h22, h21) if degenerate.
    let v: C2 = [h[0][1], subtract(lambda, h[0][0])];
    if (modulusSquared(v[0]) + modulusSquared(v[1]) < 1e-30)
      v = [subtract(lambda, h[1][1]), h[1][0]];
    const n = Math.sqrt(modulusSquared(v[0]) + modulusSquared(v[1])) || 1;
    return [scale(v[0], 1 / n), scale(v[1], 1 / n)] as C2;
  });
  // Order by radiative+intrinsic width (−2 Im λ): narrow first.
  const order = [0, 1].sort((i, j) => -2 * values[i]!.im - -2 * values[j]!.im);
  return order.map((i) => ({
    value: values[i]!,
    width: -2 * values[i]!.im,
    vector: vectors[i]!,
  }));
}

/** Friedrich–Wintgen detuning ω1 − ω2 that makes one mode a BIC. */
export function fwDetuning(c: BicConfig) {
  if (c.gamma1 * c.gamma2 === 0) return null;
  return (c.g * (c.gamma1 - c.gamma2)) / Math.sqrt(c.gamma1 * c.gamma2);
}

export type BicScattering = Readonly<{
  r: Complex;
  t: Complex;
  reflection: number;
  transmission: number;
  /** Σ l_j |a_j|² for unit incident power, computed independently. */
  absorption: number;
  modes: C2;
}>;

/** Steady state for a unit wave incident from the left at frequency ω. */
export function scatter(c: BicConfig, omega: number): BicScattering {
  check(c);
  const h = hamiltonian(c);
  const k = [Math.sqrt(c.gamma1 / 2), Math.sqrt(c.gamma2 / 2)] as const;
  // a = −(H − ω)⁻¹ k
  const m11 = subtract(h[0][0], complex(omega)),
    m22 = subtract(h[1][1], complex(omega)),
    m12 = h[0][1];
  const det = subtract(multiply(m11, m22), multiply(m12, m12));
  const x1 = divide(subtract(scale(m22, k[0]), scale(m12, k[1])), det);
  const x2 = divide(subtract(scale(m11, k[1]), scale(m12, k[0])), det);
  const modes: C2 = [scale(x1, -1), scale(x2, -1)];
  const kx = add(scale(x1, k[0]), scale(x2, k[1]));
  const r = multiply(complex(0, 1), kx);
  const t = add(complex(1), r);
  return {
    r,
    t,
    reflection: modulusSquared(r),
    transmission: modulusSquared(t),
    absorption:
      c.loss1 * modulusSquared(modes[0]) + c.loss2 * modulusSquared(modes[1]),
    modes,
  };
}

const cexp = (z: Complex) => scale(phasor(z.im), Math.exp(z.re));

/**
 * Free ring-down a(t) = e^{−iHt} a(0) with no input, via the exact 2×2
 * exponential e^{At} = e^{μt}[cosh(δt) I + sinh(δt)/δ (A − μI)], A = −iH.
 * Returns mode energies, total energy and the power radiated into the guide.
 */
export function ringdown(c: BicConfig, a0: C2, t: number, omegaRef = 0) {
  check(c);
  const h = hamiltonian(c);
  const mi = complex(0, -1);
  const A: M2 = [
    [multiply(mi, subtract(h[0][0], complex(omegaRef))), multiply(mi, h[0][1])],
    [multiply(mi, h[1][0]), multiply(mi, subtract(h[1][1], complex(omegaRef)))],
  ];
  const mu = scale(add(A[0][0], A[1][1]), 0.5);
  const half = scale(subtract(A[0][0], A[1][1]), 0.5);
  const delta = csqrt(add(multiply(half, half), multiply(A[0][1], A[1][0])));
  const dt = scale(delta, t);
  const ch = scale(add(cexp(dt), cexp(scale(dt, -1))), 0.5);
  const sh =
    Math.hypot(dt.re, dt.im) < 1e-6
      ? scale(add(complex(1), scale(multiply(dt, dt), 1 / 6)), t)
      : divide(scale(subtract(cexp(dt), cexp(scale(dt, -1))), 0.5), delta);
  const em = cexp(scale(mu, t));
  const E = (i: 0 | 1, j: 0 | 1) =>
    multiply(
      em,
      i === j
        ? add(ch, multiply(sh, subtract(A[i][i], mu)))
        : multiply(sh, A[i][j]),
    );
  const a: C2 = [
    add(multiply(E(0, 0), a0[0]), multiply(E(0, 1), a0[1])),
    add(multiply(E(1, 0), a0[0]), multiply(E(1, 1), a0[1])),
  ];
  const k = [Math.sqrt(c.gamma1 / 2), Math.sqrt(c.gamma2 / 2)] as const;
  const kx = add(scale(a[0], k[0]), scale(a[1], k[1]));
  return {
    t,
    a,
    energy1: modulusSquared(a[0]),
    energy2: modulusSquared(a[1]),
    energy: modulusSquared(a[0]) + modulusSquared(a[1]),
    /** Total power leaving through both directions, 2|kᵀa|². */
    radiated: 2 * modulusSquared(kx),
  };
}
