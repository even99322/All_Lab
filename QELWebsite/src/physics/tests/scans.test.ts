// @vitest-environment node
import { it, expect } from "vitest";
import { complex as c } from "../core/complex.ts";
import { scanWaveguide } from "../models/waveguide/solver.ts";
import { scanBandgap } from "../models/bandgap/solver.ts";
import { scanGse } from "../models/gse/solver.ts";
it("frequency scans preserve SI units / revision and selected point fields remain opt-in", () => {
  const b = scanBandgap(
    {
      omega: 1,
      velocityMPerS: 1,
      externalImpedance: 1,
      layers: [
        { index: 1, thicknessM: 0.25 },
        { index: 2, thicknessM: 0.125 },
      ],
      cells: 3,
      configRevision: 6,
    },
    [1, 2, 3],
  );
  expect(b.points).toHaveLength(3);
  expect(
    b.points.every(
      (x) =>
        x.configRevision === 6 &&
        x.interfaces.length === 0 &&
        !x.localFieldsComputed,
    ),
  ).toBe(true);
  const w = scanWaveguide(
    { omega: 1, parts: [], input: [c(1), c(0)], configRevision: 6 },
    [1, 2, 3],
  );
  expect(w.points.every((x) => x.outputPowers[1] === 1)).toBe(true);
  const g = scanGse(
    {
      omega: 1,
      velocityMPerS: 1,
      positionsM: [0, 1, 2],
      weights: [c(1), c(1), c(1)],
      referencePlaneM: 0,
      kappa0: 0.001,
      gammaInternal: 0,
      envelopeBandwidth: 0,
      configRevision: 6,
    },
    [0, Math.PI],
  );
  expect(g.points[0]!.kappaEffective / 0.001).toBeCloseTo(9, 12);
  expect(g.points[1]!.kappaEffective / 0.001).toBeCloseTo(1, 12);
  expect(() =>
    scanWaveguide(
      { omega: 1, parts: [], input: [c(1), c(0)], configRevision: 6 },
      [],
    ),
  ).toThrow();
});
