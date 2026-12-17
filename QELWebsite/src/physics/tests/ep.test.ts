// @vitest-environment node
import { describe, it, expect } from "vitest";
import { magnitude } from "../core/complex.ts";
import {
  ZHANG_2017,
  eigen2,
  input,
  matchedInput,
  poleHamiltonian,
  steadyState,
  summarize,
  transient,
  type EpConfig,
} from "../models/ep/model.ts";

const MHz = 2 * Math.PI * 1e6;
const w0 = 2 * Math.PI * 5e9;
/** Exactly PT-balanced: κ1+κ2−κint = γm, ωc = ωm. */
const balanced = (g: number): EpConfig => ({
  omegaC: w0,
  omegaM: w0,
  kappa1: 2 * MHz,
  kappa2: 2 * MHz,
  kappaInt: 1 * MHz,
  gammaM: 3 * MHz,
  g,
});
const rel = (a: number, b: number, tol = 1e-9) =>
  expect(Math.abs(a - b)).toBeLessThanOrEqual(tol * Math.max(1, Math.abs(b)));
const outAt = (c: EpConfig, omega: number) =>
  steadyState(c, omega, matchedInput(c)).outputPower;

describe("EP: two-port cavity–magnon CPA model", () => {
  it("balances Pin − Pout against independent κint|a|² + γm|b|²", () => {
    for (const g of [0, 0.7, 1.5, 4].map((v) => v * MHz))
      for (const d of [-9, -1.2, 0, 0.4, 6].map((v) => v * MHz))
        for (const [q, phi] of [
          [1, 0],
          [0.3, 1.1],
          [2, Math.PI],
        ] as const) {
          const c = { ...balanced(g), omegaM: w0 + 0.8 * MHz };
          const r = steadyState(c, w0 + d, input(1, q, phi));
          rel(r.inputPower - r.outputPower, r.absorbedPower, 1e-12);
          expect(r.absorption).toBeLessThanOrEqual(1 + 1e-12);
        }
  });

  it("reduces at g = 0 to the analytic single-mode two-port cavity", () => {
    const c = { ...balanced(0), kappaInt: 2.5 * MHz };
    const ks = c.kappa1 + c.kappa2,
      K = ks + c.kappaInt;
    rel(outAt(c, w0), ((ks - c.kappaInt) / K) ** 2, 1e-12);
    // Critical coupling κint = κ1+κ2 gives perfect absorption without a magnon.
    rel(outAt({ ...c, kappaInt: ks }, w0), 0, 1e-12);
  });

  it("places CPA zeros at ω0 ± √(g² − (γm/2)²) when PT-balanced", () => {
    for (const g of [1.6, 2, 3, 5].map((v) => v * MHz)) {
      const c = balanced(g);
      const split = Math.sqrt(g * g - (c.gammaM / 2) ** 2);
      const s = summarize(c);
      expect(s.phase).toBe("unbroken");
      rel(s.zeros[0].re, w0 - split, 1e-12);
      rel(s.zeros[1].re, w0 + split, 1e-12);
      expect(Math.abs(s.zeros[0].im)).toBeLessThan(1e-3);
      // Both real-axis zeros are perfect absorbers for the matched input.
      expect(outAt(c, w0 - split)).toBeLessThan(1e-20);
      expect(outAt(c, w0 + split)).toBeLessThan(1e-20);
    }
  });

  it("has its CPA exceptional point at g = γm/2 (energy-rate convention)", () => {
    const c = balanced(1.5 * MHz);
    const s = summarize(c);
    expect(s.phase).toBe("exceptional");
    rel(s.epCoupling, c.gammaM / 2, 1e-12);
    // Eigenvalues of the CPA Hamiltonian coalesce at ω0.
    expect(
      magnitude({
        re: s.zeros[1].re - s.zeros[0].re,
        im: s.zeros[1].im - s.zeros[0].im,
      }),
    ).toBeLessThan(1e-3);
    expect(outAt(c, w0)).toBeLessThan(1e-20);
  });

  it("flattens the absorption line at the EP: quartic, not quadratic", () => {
    const ep = balanced(1.5 * MHz);
    const d = 0.02 * MHz;
    // Pout ∝ δ⁴ at the CPA-EP ⇒ doubling δ multiplies the output by 16.
    rel(outAt(ep, w0 + 2 * d) / outAt(ep, w0 + d), 16, 2e-3);
    // An ordinary (non-degenerate) CPA zero is quadratic ⇒ factor 4.
    const c = balanced(3 * MHz);
    const z = w0 + Math.sqrt((3 * MHz) ** 2 - (1.5 * MHz) ** 2);
    rel(outAt(c, z + 2 * d) / outAt(c, z + d), 4, 2e-2);
  });

  it("loses perfect absorption in the broken phase g < γm/2", () => {
    const c = balanced(0.8 * MHz);
    expect(summarize(c).phase).toBe("broken");
    let best = 0;
    for (let i = -400; i <= 400; i++)
      best = Math.max(
        best,
        steadyState(c, w0 + i * 0.01 * MHz, matchedInput(c)).absorption,
      );
    expect(best).toBeLessThan(0.99);
  });

  it("distinguishes the CPA (zero) EP from the passive pole EP", () => {
    const c = balanced(1.5 * MHz);
    const poles = eigen2(poleHamiltonian(c));
    // At the zero-EP the passive poles are NOT degenerate.
    expect(
      Math.abs(poles[1].im - poles[0].im) + Math.abs(poles[1].re - poles[0].re),
    ).toBeGreaterThan(0.5 * MHz);
    // Pole EP coupling |K/2 − γm/2| / 2 differs from the zero-EP coupling.
    const K = c.kappa1 + c.kappa2 + c.kappaInt;
    const gPole = Math.abs(K / 2 - c.gammaM / 2) / 2;
    expect(Math.abs(gPole - summarize(c).epCoupling)).toBeGreaterThan(
      0.1 * MHz,
    );
  });

  it("starts empty, reflects everything at t = 0 and relaxes to steady state", () => {
    const c = balanced(2.5 * MHz);
    const s = matchedInput(c);
    const t0 = transient(c, w0, s, 0);
    rel(t0.cavityEnergy, 0, 1e-12);
    rel(t0.outputPower, 1, 1e-12);
    const late = transient(c, w0, s, 40e-6);
    const ss = steadyState(c, w0, s);
    rel(late.cavityEnergy, modulus(ss.cavity), 1e-6);
    rel(late.outputPower, ss.outputPower, 1e-6);
    // The exact solution stays finite exactly at the passive-pole degeneracy.
    const K = c.kappa1 + c.kappa2 + c.kappaInt;
    const t = transient(
      { ...c, g: Math.abs(K / 2 - c.gammaM / 2) / 2 },
      w0,
      s,
      1e-6,
    );
    expect(Number.isFinite(t.cavityEnergy)).toBe(true);
  });

  it("reproduces the EP-01 measured rates: EP near g/2π ≈ 1.5 MHz", () => {
    const s = summarize(ZHANG_2017);
    // Paper: γm/2π = 1.5 MHz (amplitude) ⇒ EP at gm = γm. Their port/loss
    // rates are only approximately balanced, so the transition is ≈1.53 MHz.
    expect(Math.abs(s.epCoupling / MHz - 1.5)).toBeLessThan(0.05);
    expect(s.phase).toBe("unbroken");
    const zero = s.zeros[1].re;
    expect(
      steadyState(ZHANG_2017, zero, matchedInput(ZHANG_2017)).absorption,
    ).toBeGreaterThan(0.999);
  });
});

function modulus(z: { re: number; im: number }) {
  return z.re * z.re + z.im * z.im;
}
