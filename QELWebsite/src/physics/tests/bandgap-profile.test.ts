// @vitest-environment node
import { describe, it, expect } from "vitest";
import { magnitude } from "../core/complex.ts";
import { solveBandgap } from "../models/bandgap/solver.ts";
import {
  findBoundState,
  quarterWaveGap,
  solveStack,
  yigAdmittance,
  type StackConfig,
} from "../models/bandgap/profile.ts";

const GHz = 2 * Math.PI * 1e9;
const MHz = 2 * Math.PI * 1e6;
const v = 1.5e8;
// Quarter-wave at 5 GHz: nA = 1 (50 Ω), nB = 2 (25 Ω) in a 50 Ω line.
const layers = [
  { index: 1, thicknessM: 7.5e-3 },
  { index: 2, thicknessM: 3.75e-3 },
] as const;
const stack = (f: number, extra: Partial<StackConfig> = {}): StackConfig => ({
  omega: f * GHz,
  velocityMPerS: v,
  layers,
  cells: 8,
  ...extra,
});
const yig = {
  afterCell: 4,
  site: "midA" as const,
  omegaM: 5 * GHz,
  kappa: 150 * MHz,
  gamma: 1 * MHz,
};

describe("Bandgap field profile (stack + optional YIG point scatterer)", () => {
  it("reproduces the existing transfer-matrix engine without a YIG", () => {
    for (const f of [1.3, 2.5, 3.9, 4.6, 5, 6.2, 8.1]) {
      const mine = solveStack(stack(f), 0);
      const engine = solveBandgap({
        omega: f * GHz,
        velocityMPerS: v,
        layers,
        cells: 8,
        externalImpedance: 1,
        configRevision: 1,
        includeLocalFields: false,
      });
      expect(Math.abs(mine.transmission - engine.transmission)).toBeLessThan(
        1e-12,
      );
      expect(Math.abs(mine.reflection - engine.reflection)).toBeLessThan(1e-12);
      expect(Math.abs(mine.absorption)).toBeLessThan(1e-12);
    }
  });

  it("gives T = 4ρ/(1+ρ)² at the quarter-wave centre, ρ = (1/2)^16", () => {
    const rho = 0.5 ** 16;
    const r = solveStack(stack(5), 0);
    expect(Math.abs(r.transmission - (4 * rho) / (1 + rho) ** 2)).toBeLessThan(
      1e-15,
    );
  });

  it("matches the infinite-crystal gap edges of the quarter-wave stack", () => {
    const { lower, upper } = quarterWaveGap(1, 2, 5 * GHz);
    const classify = (f: number) =>
      solveBandgap({
        omega: f,
        velocityMPerS: v,
        layers,
        cells: 1,
        externalImpedance: 1,
        configRevision: 1,
        includeLocalFields: false,
      }).classification;
    expect(classify(lower * 0.995)).toBe("allowed");
    expect(classify(lower * 1.005)).toBe("forbidden");
    expect(classify(upper * 0.995)).toBe("forbidden");
    expect(classify(upper * 1.005)).toBe("allowed");
  });

  it("decays inside the gap at the Bloch rate |μ| per cell", () => {
    const r = solveStack(stack(5), 16);
    const mu = magnitude(
      solveBandgap({
        omega: 5 * GHz,
        velocityMPerS: v,
        layers,
        cells: 1,
        externalImpedance: 1,
        configRevision: 1,
        includeLocalFields: false,
      }).blochMultiplier,
    );
    const at = (cell: number) => magnitude(r.samples[cell * 32]!.field); // cell boundaries
    // Deep in a strong gap the field ratio per cell equals |μ| (here 1/2).
    expect(Math.abs(at(2) / at(1) - mu)).toBeLessThan(0.01);
    expect(Math.abs(at(3) / at(2) - mu)).toBeLessThan(0.01);
  });

  it("is passive: the YIG shunt only absorbs", () => {
    for (const d of [-40, -5, 0, 3, 60]) {
      const y = yigAdmittance(5 * GHz + d * MHz, yig);
      expect(y.re).toBeGreaterThanOrEqual(0);
      const r = solveStack(stack(5 + d / 1000, { yig }), 0);
      expect(r.absorption).toBeGreaterThanOrEqual(-1e-12);
      expect(r.reflection + r.transmission).toBeLessThanOrEqual(1 + 1e-12);
    }
  });

  it("creates a localized (quasi-)bound state inside the gap: a transmission peak", () => {
    const peak = findBoundState(stack(5, { yig }));
    const f = peak.omega / GHz;
    const { lower, upper } = quarterWaveGap(1, 2, 5 * GHz);
    expect(peak.omega).toBeGreaterThan(lower);
    expect(peak.omega).toBeLessThan(upper);
    const bare = solveStack(stack(f), 0).transmission;
    expect(peak.transmission).toBeGreaterThan(1000 * bare);
    // Lossless limit: resonant tunnelling through the bound state approaches T = 1.
    const lossless = findBoundState(
      stack(5, { yig: { ...yig, gamma: 1e-4 * MHz } }),
    );
    expect(lossless.transmission).toBeGreaterThan(0.99);
    // The field is concentrated around the YIG, far above both stack ends.
    const r = solveStack(stack(f, { yig }), 16);
    const top = r.samples.reduce((a, s) => Math.max(a, magnitude(s.field)), 0);
    const near = r.samples
      .filter((s) => Math.abs(s.x - r.yigPosition!) < 8e-3)
      .reduce((a, s) => Math.max(a, magnitude(s.field)), 0);
    expect(near).toBe(top);
    expect(top).toBeGreaterThan(5 * magnitude(r.samples.at(-1)!.field));
  });

  it("puts no bound state at a cell boundary of the quarter-wave stack (field node)", () => {
    const peak = findBoundState(
      stack(5, { yig: { ...yig, site: "boundary" } }),
    );
    expect(peak.transmission).toBeLessThan(1e-3);
  });
});
