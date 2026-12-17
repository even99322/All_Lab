// @vitest-environment node
import { describe, it, expect } from "vitest";
import { complex, magnitude, scale } from "../core/complex.ts";
import { matrixVector, vectorPower } from "../core/matrix.ts";
import { solveCpa } from "../models/cpa/solver.ts";
import { scanCpa, linearSamples } from "../models/cpa/observables.ts";
import { base, near, nearComplex } from "./helpers.ts";

describe("passive symmetric through CPA", () => {
  it("annihilates both outputs at matched same-phase drive", () => {
    const r = solveCpa(base);
    near(r.absorptionFraction!, 1);
    near(r.absorbedPower, 1);
    near(r.cpaResidual!, 0);
    r.outgoingAmplitudes.forEach((z) => near(magnitude(z), 0));
    near(r.singularValues[0], 0);
    near(r.singularValues[1], 1);
    near(r.resonatorAmplitude.re, 1 / Math.sqrt(2));
  });
  it("has no absorption for the antisymmetric channel", () => {
    const r = solveCpa({ ...base, relativePhase: Math.PI });
    near(r.outgoingPower, 1);
    near(r.absorptionFraction!, 0);
    near(r.internalDissipationPower, 0);
  });
  it("limits single-sided absorption to one half in this model", () => {
    const r = solveCpa({ ...base, inputAmplitudeRatio: 0 });
    near(r.absorptionFraction!, 0.5);
    near(r.port1OutputPower, 0.25);
    near(r.port2OutputPower, 0.25);
  });
  it("follows the complete analytic phase sweep", () => {
    for (const point of scanCpa(
      base,
      "relativePhase",
      linearSamples(-2 * Math.PI, 2 * Math.PI, 401),
    ).points)
      near(point.result.absorptionFraction!, Math.cos(point.value / 2) ** 2);
  });
  it("matches the independent amplitude-mismatch absorption law", () => {
    for (const q of [0, 0.01, 0.2, 1, 2, 100, 1e150]) {
      const r = solveCpa({ ...base, inputAmplitudeRatio: q });
      near(r.absorptionFraction!, 0.5 + q / (1 + q * q));
    }
  });
  it("matches the detuned bright-channel Lorentzian", () => {
    for (const delta of [0, 0.01, 0.5, 2, 10, 100]) {
      const r = solveCpa({ ...base, omega: base.omega0 + delta });
      near(r.absorptionFraction!, 4 / (4 + delta * delta));
    }
  });
  it("matches loss mismatch, not monotonic loss increases", () => {
    for (const g of [0, 0.01, 0.2, 2, 20, 2000]) {
      const r = solveCpa({ ...base, gammaInternal: g });
      near(r.absorptionFraction!, (8 * g) / (2 + g) ** 2);
    }
  });
  it("gets the complex detuning sign and reference-plane phase right", () => {
    const r = solveCpa({ ...base, omega: 12 });
    nearComplex(r.scatteringMatrix[0][0], complex(-0.25, -0.25));
    nearComplex(r.scatteringMatrix[1][0], complex(0.75, -0.25));
  });
  it("returns genuine even/odd eigenvectors and eigenvalues", () => {
    const r = solveCpa({ ...base, omega: 11, gammaInternal: 0.7 });
    for (const channel of Object.values(r.eigenchannels)) {
      const out = matrixVector(r.scatteringMatrix, channel.vector);
      out.forEach((z, i) => {
        const v = channel.vector[i]!;
        nearComplex(
          z,
          complex(
            channel.eigenvalue.re * v.re - channel.eigenvalue.im * v.im,
            channel.eigenvalue.re * v.im + channel.eigenvalue.im * v.re,
          ),
        );
      });
      near(vectorPower(channel.vector), 1);
    }
  });
  it("scales amplitudes with sqrt power and leaves S unchanged", () => {
    const a = solveCpa({ ...base, relativePhase: 0.4 }),
      b = solveCpa({ ...base, relativePhase: 0.4, inputPower: 9 });
    expect(a.scatteringMatrix).toEqual(b.scatteringMatrix);
    near(b.incidentPower, 9 * a.incidentPower);
    near(b.absorbedPower, 9 * a.absorbedPower);
    nearComplex(b.resonatorAmplitude, scale(a.resonatorAmplitude, 3));
  });
  it("identifies transparent reflectionlessness without a CPA zero", () => {
    const r = solveCpa({ ...base, kappaExternal: 0 });
    nearComplex(r.scatteringMatrix[0][0], complex(0));
    expect(r.singularValues).toEqual([1, 1]);
    near(r.cpaResidual!, 1);
    near(r.absorptionFraction!, 0);
  });
  it("computes four scan types as immutable transactions", () => {
    for (const parameter of [
      "omega",
      "relativePhase",
      "inputAmplitudeRatio",
      "gammaInternal",
    ] as const) {
      const scan = scanCpa(base, parameter, [0, 0.5, 1, 2]);
      expect(scan.points).toHaveLength(4);
      for (const point of scan.points) {
        expect(point.result).toEqual(
          solveCpa({ ...base, [parameter]: point.value }),
        );
        expect(point.result.configRevision).toBe(base.configRevision);
      }
      expect(Object.isFrozen(scan.points)).toBe(true);
    }
  });
});
