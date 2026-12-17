// @vitest-environment node
import { describe, it, expect } from "vitest";
import { KAPPA0, gse, phaseStep } from "../../features/topic-lab/gseModel.ts";

describe("GSE teaching formulas match the engine", () => {
  it("κ_eff/κ0 = (1 + 2 cos φ)² for three equal points", () => {
    for (const f of [0.5, 1, 5 / 3, 2.5, 3.3, 5, 5.9]) {
      const phi = phaseStep(f);
      const r = gse({ fGHz: f, points: 3 });
      expect(
        Math.abs(r.kappaEffective / KAPPA0 - (1 + 2 * Math.cos(phi)) ** 2),
      ).toBeLessThan(1e-9);
    }
  });
  it("hits the teaching landmarks: ×9 at φ = 2π, 0 at 120°, ×1 at 180°", () => {
    expect(Math.abs(phaseStep(5) - 2 * Math.PI)).toBeLessThan(1e-12);
    expect(gse({ fGHz: 5, points: 3 }).kappaEffective / KAPPA0).toBeCloseTo(
      9,
      9,
    );
    expect(gse({ fGHz: 5 / 3, points: 3 }).kappaEffective / KAPPA0).toBeCloseTo(
      0,
      9,
    );
    expect(gse({ fGHz: 2.5, points: 3 }).kappaEffective / KAPPA0).toBeCloseTo(
      1,
      9,
    );
    expect(gse({ fGHz: 5, points: 1 }).kappaEffective / KAPPA0).toBeCloseTo(
      1,
      12,
    );
  });
  it("Lamb shift Δ = κ0 (2 sin φ + sin 2φ) for three equal points", () => {
    for (const f of [0.7, 1.4, 2.2, 3.1, 4.4]) {
      const phi = phaseStep(f);
      const r = gse({ fGHz: f, points: 3 });
      expect(
        Math.abs(
          r.lambShift / KAPPA0 - (2 * Math.sin(phi) + Math.sin(2 * phi)),
        ),
      ).toBeLessThan(1e-9);
    }
  });
  it("emits equally left and right for real equal weights (no automatic nonreciprocity)", () => {
    for (const f of [0.9, 2.2, 4.1]) {
      const r = gse({ fGHz: f, points: 3 });
      expect(Math.abs(r.kappaR - r.kappaL)).toBeLessThan(1e-9 * KAPPA0);
    }
  });
  it("equals the EP-06 Eq. (1) form κ_G = κ(3 + 4cos φ + 2cos 2φ)", () => {
    for (const f of [0.6, 1.2, 2.5, 3.7, 5, 5.8]) {
      const phi = phaseStep(f);
      const r = gse({ fGHz: f, points: 3 });
      expect(
        Math.abs(
          r.kappaEffective / KAPPA0 -
            (3 + 4 * Math.cos(phi) + 2 * Math.cos(2 * phi)),
        ),
      ).toBeLessThan(1e-9);
    }
  });
});
