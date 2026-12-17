// @vitest-environment node
import { it, expect } from "vitest";
import { complex, magnitude } from "../core/complex.ts";
import {
  hermitianTranspose,
  matrixMultiply,
  matrixVector,
  vectorPower,
} from "../core/matrix.ts";
import { solveCpa } from "../models/cpa/solver.ts";
import { base, near, nearComplex, random } from "./helpers.ts";

it("satisfies passive full-S and independent loss balance across 2000 seeded configurations", () => {
  const rng = random();
  for (let i = 0; i < 2000; i++) {
    const scale = 10 ** (-280 + 560 * rng()),
      detuning = scale * rng() * 4;
    const r = solveCpa({
      ...base,
      omega0: 0,
      omega: detuning,
      kappaExternal: scale,
      gammaInternal: scale * 10 ** (-8 + 16 * rng()),
      inputAmplitudeRatio: 10 ** (-8 + 16 * rng()),
      relativePhase: rng() * 40 - 20,
      configRevision: i,
    });
    expect(r.absorptionFraction!).toBeGreaterThanOrEqual(-1e-14);
    expect(r.absorptionFraction!).toBeLessThanOrEqual(1 + 1e-14);
    expect(r.singularValues[1]).toBeLessThanOrEqual(1 + 1e-14);
    near(r.normalizedEnergyBalanceResidual!, 0);
    near(r.incidentPower - r.outgoingPower, r.internalDissipationPower);
    expect(r.scatteringMatrix[0][1]).toEqual(r.scatteringMatrix[1][0]);
    const a = [
      complex(rng() - 0.5, rng() - 0.5),
      complex(rng() - 0.5, rng() - 0.5),
    ];
    expect(
      vectorPower(matrixVector(r.scatteringMatrix, a)),
    ).toBeLessThanOrEqual(vectorPower(a) + 1e-14);
  }
});
it("is unitary without intrinsic loss for arbitrary coherent input", () => {
  const rng = random(2187);
  for (let i = 0; i < 300; i++) {
    const r = solveCpa({
      ...base,
      omega: rng() * 20,
      gammaInternal: 0,
      kappaExternal: 10 ** (-10 + 20 * rng()),
      relativePhase: rng() * 6.3,
    });
    const gram = matrixMultiply(
      hermitianTranspose(r.scatteringMatrix),
      r.scatteringMatrix,
    );
    for (let row = 0; row < 2; row++)
      for (let col = 0; col < 2; col++)
        nearComplex(gram[row]![col]!, complex(row === col ? 1 : 0));
    near(r.outgoingPower, r.incidentPower);
  }
});
it("is invariant under a common angular-rate scaling when detuning scales too", () => {
  const reference = solveCpa({
    ...base,
    omega0: 0,
    omega: 0.7,
    kappaExternal: 2,
    gammaInternal: 0.3,
    relativePhase: 1.2,
  });
  for (const s of [1e-280, 1e-100, 1, 1e100, 1e280]) {
    const r = solveCpa({
      ...base,
      omega0: 0,
      omega: 0.7 * s,
      kappaExternal: 2 * s,
      gammaInternal: 0.3 * s,
      relativePhase: 1.2,
    });
    r.scatteringMatrix.forEach((row, i) =>
      row.forEach((z, j) => nearComplex(z, reference.scatteringMatrix[i]![j]!)),
    );
    near(r.absorptionFraction!, reference.absorptionFraction!);
    near(
      magnitude(r.resonatorAmplitude) * Math.sqrt(s),
      magnitude(reference.resonatorAmplitude),
    );
  }
});
it("never clips the signed absorption or residuals", () => {
  const rng = random(97);
  for (let i = 0; i < 100; i++) {
    const r = solveCpa({
      ...base,
      gammaInternal: 0,
      omega: 20 * rng(),
      relativePhase: rng() * 8,
      inputAmplitudeRatio: rng() * 3,
    });
    expect(r.fluxDeficitPower).toBe(r.incidentPower - r.outgoingPower);
    expect(r.absorptionFraction).toBe(1 - r.outgoingPower / r.incidentPower);
    expect(r.absorbedPower).toBe(r.internalDissipationPower);
    expect(r.passivityResidual).toBe(r.singularValues[1] ** 2 - 1);
  }
});
