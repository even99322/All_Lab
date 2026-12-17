// @vitest-environment node
import { describe, it, expect } from "vitest";
import {
  eigenmodes,
  fwDetuning,
  ringdown,
  scatter,
  type BicConfig,
} from "../models/bic/model.ts";
import { complex } from "../core/complex.ts";

const MHz = 2 * Math.PI * 1e6;
const w0 = 2 * Math.PI * 5e9;
const G = 4 * MHz;
const pair = (delta: number, extra: Partial<BicConfig> = {}): BicConfig => ({
  omega1: w0,
  omega2: w0 + delta,
  gamma1: G,
  gamma2: G,
  loss1: 0,
  loss2: 0,
  g: 0,
  ...extra,
});
const near = (a: number, b: number, tol: number) =>
  expect(Math.abs(a - b)).toBeLessThanOrEqual(tol);

describe("BIC: two modes at one point of a waveguide (Friedrich–Wintgen)", () => {
  it("a single mode reflects totally on resonance (t = 1 + r)", () => {
    // Mode 2 switched off (no coupling) and parked far away.
    const c = pair(10 * G, { gamma2: 0 });
    const s = scatter(c, w0);
    near(s.reflection, 1, 1e-12);
    near(s.transmission, 0, 1e-12);
    near(s.t.re, 1 + s.r.re, 1e-15);
  });

  it("conserves energy when lossless and balances absorption with loss", () => {
    for (const d of [-3, -0.4, 0, 0.7, 2.5].map((x) => x * G))
      for (const f of [-6, -1, 0, 0.3, 5].map((x) => x * G)) {
        const lossless = scatter(pair(d, { g: 0.6 * G }), w0 + f);
        near(lossless.reflection + lossless.transmission, 1, 1e-12);
        const lossy = scatter(
          pair(d, { g: 0.6 * G, loss1: 0.2 * G, loss2: 0.05 * G }),
          w0 + f,
        );
        near(
          1 - lossy.reflection - lossy.transmission,
          lossy.absorption,
          1e-12,
        );
      }
  });

  it("has a zero-width mode at the Friedrich–Wintgen condition", () => {
    const base = pair(0, { gamma1: 6 * MHz, gamma2: 2 * MHz, g: 1.5 * MHz });
    const d = fwDetuning(base)!;
    // ω1 − ω2 = d  ⇒  omega2 = omega1 − d
    const c = { ...base, omega2: base.omega1 - d };
    const [narrow, wide] = eigenmodes(c);
    near(narrow!.width, 0, 1e-6 * MHz);
    near(wide!.width, c.gamma1 + c.gamma2, 1e-6 * MHz);
    // Off the condition both modes radiate.
    const off = eigenmodes({ ...c, omega2: c.omega2 + 0.5 * MHz });
    expect(off[0]!.width).toBeGreaterThan(1e-3 * MHz);
  });

  it("makes the antisymmetric combination dark for equal modes (g = 0, Δ = 0)", () => {
    const [dark] = eigenmodes(pair(0));
    near(dark!.width, 0, 1e-9 * MHz);
    near(Math.abs(dark!.vector[0].re + dark!.vector[1].re), 0, 1e-9);
  });

  it("quasi-BIC width grows as Δ² near the BIC", () => {
    const w = (d: number) => eigenmodes(pair(d))[0]!.width;
    const d = 0.05 * G;
    near(w(2 * d) / w(d), 4, 0.01);
  });

  it("quasi-BIC width ≈ Δ²/(Γ1+Γ2) and trapped fraction = Γ2/(Γ1+Γ2)", () => {
    const d = 0.02 * G;
    near(eigenmodes(pair(d))[0]!.width / ((d * d) / (2 * G)), 1, 0.01);
    const c = pair(0, { gamma1: 6 * MHz, gamma2: 2 * MHz });
    const a0 = [complex(1), complex(0)] as const;
    near(ringdown(c, a0, 60 / (8 * MHz), w0).energy, 2 / 8, 1e-6);
  });

  it("the ideal BIC is invisible from the waveguide: only the bright mode shows", () => {
    for (const f of [-5, -1, -0.2, 0.2, 1, 5].map((x) => x * G)) {
      const both = scatter(pair(0), w0 + f);
      // Bright mode alone: one resonance of width Γ1 + Γ2.
      const bright = scatter(pair(0, { gamma1: 2 * G, gamma2: 0 }), w0 + f);
      near(both.reflection, bright.reflection, 1e-12);
    }
  });

  it("traps half the energy forever at the BIC, none off it", () => {
    const a0 = [complex(1), complex(0)] as const;
    const late = 40 / G;
    near(ringdown(pair(0), a0, late, w0).energy, 0.5, 1e-9);
    expect(ringdown(pair(1.5 * G), a0, late, w0).energy).toBeLessThan(0.02);
    // Energy balance: dE/dt = −P_rad when lossless.
    const c = pair(0.4 * G, { g: 0.3 * G });
    const t = 0.3 / G,
      h = 1e-4 / G;
    const dE =
      (ringdown(c, a0, t + h, w0).energy - ringdown(c, a0, t - h, w0).energy) /
      (2 * h);
    near(dE, -ringdown(c, a0, t, w0).radiated, 1e-6 * G);
  });

  it("a BIC is radiation-free, not loss-free: intrinsic loss still drains it", () => {
    const a0 = [complex(1), complex(0)] as const;
    const l = 0.1 * G,
      t = 30 / G;
    const e = ringdown(pair(0, { loss1: l, loss2: l }), a0, t, w0).energy;
    near(e, 0.5 * Math.exp(-l * t), 1e-6);
  });
});
