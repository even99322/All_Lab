// @vitest-environment node
import { it, expect } from "vitest";
import oracle from "./fixtures/cpa-oracle.json";
import { solveCpa } from "../models/cpa/solver.ts";
import type { CpaConfig } from "../models/cpa/model.ts";
import { near, nearComplex } from "./helpers.ts";

it.each(oracle.cases)(
  "matches 160-digit real-equation Python oracle: $id",
  ({ input, expected }) => {
    const r = solveCpa(input as CpaConfig);
    expected.scatteringMatrix.forEach((row, i) =>
      row.forEach((z, j) => nearComplex(r.scatteringMatrix[i]![j]!, z)),
    );
    expected.incidentAmplitudes.forEach((z, i) =>
      nearComplex(r.incidentAmplitudes[i]!, z),
    );
    expected.outgoingAmplitudes.forEach((z, i) =>
      nearComplex(r.outgoingAmplitudes[i]!, z),
    );
    const modalScale =
      Math.hypot(
        expected.resonatorAmplitude.re,
        expected.resonatorAmplitude.im,
      ) || 1;
    near(
      r.resonatorAmplitude.re / modalScale,
      expected.resonatorAmplitude.re / modalScale,
    );
    near(
      r.resonatorAmplitude.im / modalScale,
      expected.resonatorAmplitude.im / modalScale,
    );
    for (const name of [
      "incidentPower",
      "outgoingPower",
      "absorbedPower",
      "internalDissipationPower",
    ] as const)
      near(r[name], expected[name]);
    expected.singularValues.forEach((v, i) => near(r.singularValues[i]!, v));
    for (const name of ["absorptionFraction", "cpaResidual"] as const) {
      if (expected[name] === null) expect(r[name]).toBeNull();
      else near(r[name]!, expected[name]!);
    }
    near(r.detuning, expected.detuning);
  },
);
