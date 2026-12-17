// Two-port cavity coupled to one magnon mode, driven coherently from both
// ports: the coherent-perfect-absorption (CPA) exceptional point of
// Zhang et al., Nat. Commun. 8, 1368 (2017) [EP-01], rewritten in this
// project's conventions (time exp(-iωt); κ, γ are ENERGY decay rates in rad/s,
// amplitudes decay at half the rate; g is the amplitude coupling in rad/s).
//
//   da/dt = -i ωc a - (κ1+κ2+κint)/2 a - i g b + √κ1 s1+ + √κ2 s2+
//   db/dt = -i ωm b - γm/2 b          - i g a
//   sj-   = -sj+ + √κj a                     (direct two-port cavity, no through path)
//
// Zhang's Eq. (1)-(3) use amplitude (half-width) rates. With energy rates the
// PT-balance reads κ1+κ2-κint = γm and the CPA exceptional point sits at
// g = γm/2. Their γm/2π = 1.5 MHz (amplitude) is γm/2π = 3.0 MHz here.
import {
  add,
  complex,
  divide,
  multiply,
  modulusSquared,
  phasor,
  scale,
  subtract,
  type Complex,
} from "../../core/complex.ts";
import { PhysicsInputError } from "../../core/errors.ts";

export const EP_MODEL_ID = "qel.ep.cpa.cavity-magnon.two-port";
export const EP_MODEL_REVISION = "1.0.0";

export type EpConfig = Readonly<{
  /** Cavity and magnon angular frequencies, rad/s. */
  omegaC: number;
  omegaM: number;
  /** Port and intrinsic cavity energy decay rates, rad/s. */
  kappa1: number;
  kappa2: number;
  kappaInt: number;
  /** Magnon intrinsic energy decay rate, rad/s. */
  gammaM: number;
  /** Cavity–magnon amplitude coupling, rad/s. */
  g: number;
}>;

type C2 = readonly [Complex, Complex];
type M2 = readonly [C2, C2];

function check(config: EpConfig) {
  for (const [key, value] of Object.entries(config)) {
    if (!Number.isFinite(value))
      throw new PhysicsInputError(`${key} must be finite`);
    if (key !== "omegaC" && key !== "omegaM" && value < 0)
      throw new PhysicsInputError(`${key} must be non-negative`);
  }
  if (config.kappa1 + config.kappa2 === 0)
    throw new PhysicsInputError("At least one port must couple to the cavity");
}

export function csqrt(z: Complex): Complex {
  const r = Math.hypot(z.re, z.im);
  if (r === 0) return complex(0);
  const re = Math.sqrt((r + Math.abs(z.re)) / 2);
  const im = z.im / (2 * re);
  return z.re >= 0
    ? complex(re, im)
    : complex(Math.abs(im), z.im >= 0 ? re : -re);
}

/** Passive non-Hermitian Hamiltonian whose eigenvalues are the S-matrix poles. */
export function poleHamiltonian(c: EpConfig): M2 {
  const total = c.kappa1 + c.kappa2 + c.kappaInt;
  return [
    [complex(c.omegaC, -total / 2), complex(c.g)],
    [complex(c.g), complex(c.omegaM, -c.gammaM / 2)],
  ];
}

/**
 * Effective Hamiltonian of the CPA condition (outputs set to zero). The
 * coherent feeding fields act as an effective gain Γ = (κ1+κ2-κint)/2 on the
 * cavity; its eigenvalues are the S-matrix zeros for the matched input.
 * Zhang et al. Eq. (1) in energy-rate form.
 */
export function cpaHamiltonian(c: EpConfig): M2 {
  return [
    [complex(c.omegaC, (c.kappa1 + c.kappa2 - c.kappaInt) / 2), complex(c.g)],
    [complex(c.g), complex(c.omegaM, -c.gammaM / 2)],
  ];
}

/** Eigenvalues of a symmetric 2×2 complex matrix, ordered by real part. */
export function eigen2(m: M2): readonly [Complex, Complex] {
  const mean = scale(add(m[0][0], m[1][1]), 0.5);
  const half = scale(subtract(m[0][0], m[1][1]), 0.5);
  const root = csqrt(add(multiply(half, half), multiply(m[0][1], m[1][0])));
  const a = subtract(mean, root),
    b = add(mean, root);
  return a.re <= b.re ? [a, b] : [b, a];
}

/** Matched CPA input: in phase, |s2+/s1+| = √(κ2/κ1), unit total power. */
export function matchedInput(c: EpConfig, power = 1): C2 {
  const total = c.kappa1 + c.kappa2;
  return [
    complex(Math.sqrt((power * c.kappa1) / total)),
    complex(Math.sqrt((power * c.kappa2) / total)),
  ];
}

export function input(power: number, ratio: number, phase: number): C2 {
  const h = Math.hypot(1, ratio);
  return [
    complex(Math.sqrt(power) / h),
    scale(phasor(phase), (ratio * Math.sqrt(power)) / h),
  ];
}

export type EpSteadyState = Readonly<{
  omega: number;
  cavity: Complex;
  magnon: Complex;
  output: C2;
  inputPower: number;
  outputPower: number;
  /** κint|a|² + γm|b|², computed independently of Pin − Pout. */
  absorbedPower: number;
  cavityLossPower: number;
  magnonLossPower: number;
  absorption: number;
}>;

/** Steady state at drive frequency ω for port amplitudes s+ (√W). */
export function steadyState(c: EpConfig, omega: number, s: C2): EpSteadyState {
  check(c);
  const h = poleHamiltonian(c);
  // i(H - ω) x = F  with F = (√κ1 s1 + √κ2 s2, 0)
  const f = add(
    scale(s[0], Math.sqrt(c.kappa1)),
    scale(s[1], Math.sqrt(c.kappa2)),
  );
  const a11 = multiply(complex(0, 1), subtract(h[0][0], complex(omega)));
  const a22 = multiply(complex(0, 1), subtract(h[1][1], complex(omega)));
  const a12 = complex(0, c.g);
  // [a11 a12; a12 a22] [a; b] = [f; 0]
  const det = subtract(multiply(a11, a22), multiply(a12, a12));
  const cavity = divide(multiply(a22, f), det);
  const magnon = divide(scale(multiply(a12, f), -1), det);
  const output: C2 = [
    subtract(scale(cavity, Math.sqrt(c.kappa1)), s[0]),
    subtract(scale(cavity, Math.sqrt(c.kappa2)), s[1]),
  ];
  const inputPower = modulusSquared(s[0]) + modulusSquared(s[1]);
  const outputPower = modulusSquared(output[0]) + modulusSquared(output[1]);
  const cavityLossPower = c.kappaInt * modulusSquared(cavity);
  const magnonLossPower = c.gammaM * modulusSquared(magnon);
  const absorbedPower = cavityLossPower + magnonLossPower;
  return {
    omega,
    cavity,
    magnon,
    output,
    inputPower,
    outputPower,
    absorbedPower,
    cavityLossPower,
    magnonLossPower,
    absorption: inputPower === 0 ? 0 : absorbedPower / inputPower,
  };
}

function csinhOver(z: Complex, t: number): Complex {
  // sinh(z t)/z, continuous at z → 0 (degenerate eigenvalues / pole EP).
  const zt = scale(z, t);
  if (Math.hypot(zt.re, zt.im) < 1e-6)
    return scale(add(complex(1), scale(multiply(zt, zt), 1 / 6)), t);
  return divide(csinh(zt), z);
}
const cexp = (z: Complex) => scale(phasor(z.im), Math.exp(z.re));
const ccosh = (z: Complex) => scale(add(cexp(z), cexp(scale(z, -1))), 0.5);
const csinh = (z: Complex) => scale(subtract(cexp(z), cexp(scale(z, -1))), 0.5);

/**
 * Driven transient from empty modes when the inputs switch on at t = 0.
 * Rotating frame at ω: dx/dt = A x + F, A = -i(H - ω). Exact solution
 * x(t) = (I - e^{At}) x_ss, with e^{At} = e^{μt}[cosh(δt) I + sinh(δt)/δ (A - μI)].
 */
export function transient(c: EpConfig, omega: number, s: C2, t: number) {
  const ss = steadyState(c, omega, s);
  const h = poleHamiltonian(c);
  const minusI = complex(0, -1);
  const A: M2 = [
    [
      multiply(minusI, subtract(h[0][0], complex(omega))),
      multiply(minusI, h[0][1]),
    ],
    [
      multiply(minusI, h[1][0]),
      multiply(minusI, subtract(h[1][1], complex(omega))),
    ],
  ];
  const mu = scale(add(A[0][0], A[1][1]), 0.5);
  const half = scale(subtract(A[0][0], A[1][1]), 0.5);
  const delta = csqrt(add(multiply(half, half), multiply(A[0][1], A[1][0])));
  const em = cexp(scale(mu, t));
  const ch = ccosh(scale(delta, t)),
    sh = csinhOver(delta, t);
  const E: M2 = [
    [
      multiply(em, add(ch, multiply(sh, subtract(A[0][0], mu)))),
      multiply(em, multiply(sh, A[0][1])),
    ],
    [
      multiply(em, multiply(sh, A[1][0])),
      multiply(em, add(ch, multiply(sh, subtract(A[1][1], mu)))),
    ],
  ];
  const x: C2 = [ss.cavity, ss.magnon];
  const ex: C2 = [
    add(multiply(E[0][0], x[0]), multiply(E[0][1], x[1])),
    add(multiply(E[1][0], x[0]), multiply(E[1][1], x[1])),
  ];
  const cavity = subtract(x[0], ex[0]),
    magnon = subtract(x[1], ex[1]);
  const output: C2 = [
    subtract(scale(cavity, Math.sqrt(c.kappa1)), s[0]),
    subtract(scale(cavity, Math.sqrt(c.kappa2)), s[1]),
  ];
  return {
    t,
    cavity,
    magnon,
    cavityEnergy: modulusSquared(cavity),
    magnonEnergy: modulusSquared(magnon),
    outputPower: modulusSquared(output[0]) + modulusSquared(output[1]),
  };
}

export type EpSummary = Readonly<{
  zeros: readonly [Complex, Complex];
  poles: readonly [Complex, Complex];
  /** Effective gain from the feeding fields, Γ = (κ1+κ2-κint)/2. */
  effectiveGain: number;
  /** PT balance residual Γ − γm/2 (zero when exactly balanced). */
  balanceResidual: number;
  /** Coupling of the CPA exceptional point, (Γ + γm/2)/2. */
  epCoupling: number;
  /** "unbroken": two real-axis CPA frequencies; "broken": none. */
  phase: "unbroken" | "exceptional" | "broken";
}>;

export function summarize(c: EpConfig, tolerance = 1e-9): EpSummary {
  check(c);
  const zeros = eigen2(cpaHamiltonian(c));
  const poles = eigen2(poleHamiltonian(c));
  const effectiveGain = (c.kappa1 + c.kappa2 - c.kappaInt) / 2;
  const epCoupling = (effectiveGain + c.gammaM / 2) / 2;
  const scaleRate = Math.max(epCoupling, c.g, 1e-300);
  const x = (c.g - epCoupling) / scaleRate;
  return {
    zeros,
    poles,
    effectiveGain,
    balanceResidual: effectiveGain - c.gammaM / 2,
    epCoupling,
    phase:
      Math.abs(x) <= tolerance ? "exceptional" : x > 0 ? "unbroken" : "broken",
  };
}

/**
 * Zhang et al. (2017) measured rates (main text and Fig. 1), converted from
 * their amplitude convention to energy rates (×2). The common resonance
 * frequency is ILLUSTRATIVE (10 GHz); only the rates come from the paper.
 */
export const ZHANG_2017: EpConfig = Object.freeze({
  omegaC: 2 * Math.PI * 10e9,
  omegaM: 2 * Math.PI * 10e9,
  kappa1: 2 * Math.PI * 2 * 1.72e6,
  kappa2: 2 * Math.PI * 2 * 1.39e6,
  kappaInt: 2 * Math.PI * 2 * 1.55e6,
  gammaM: 2 * Math.PI * 2 * 1.5e6,
  g: 2 * Math.PI * 2.5e6,
});
