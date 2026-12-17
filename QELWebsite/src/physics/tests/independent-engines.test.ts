// @vitest-environment node
import { it, expect } from "vitest";
import { solveWaveguide } from "../models/waveguide/solver.ts";
import fixture from "./fixtures/four-engines-oracle.json";
import { complex as c, magnitude, subtract as sub } from "../core/complex.ts";
import { solveBandgap } from "../models/bandgap/solver.ts";
import { llgAnalytic, cavityEvolution } from "../models/yig/solver.ts";
import { solveGse } from "../models/gse/solver.ts";
import type { Matrix2 } from "../core/matrix.ts";
const near = (x: number, y: number) =>
  expect(Math.abs(x - y)).toBeLessThan(3e-11);
for (const [i, f] of fixture.bandgap.entries())
  it(`Python global transfer / scattering ${i}`, () => {
    const r = solveBandgap({
      omega: f.omega,
      velocityMPerS: 1,
      layers: [
        { index: 1, thicknessM: 0.25 },
        { index: 2, thicknessM: 0.125 },
      ],
      cells: f.cells,
      externalImpedance: 1,
      configRevision: 1,
    });
    near(magnitude(sub(r.scatteringMatrix[0][0], f.r)), 0);
    near(magnitude(sub(r.scatteringMatrix[1][0], f.t)), 0);
  });
for (const [i, f] of fixture.llg.entries())
  it(`Python nonprojected RK4 / exact LLG ${i}`, () => {
    const r = llgAnalytic(
      {
        fieldT: [0, 0, 0.1],
        initial: [0.6, 0, 0.8],
        gammaAbs: 20,
        alpha: f.alpha,
        MsAM: 140000,
        configRevision: 1,
      },
      f.time,
    );
    r.magnetization.forEach((x, i) => near(x, f.m[i]!));
  });
for (const [i, f] of fixture.cavity.entries())
  it(`Python RK4 / 2x2 exponential ${i}`, () => {
    const zero: Matrix2 = [
      [c(0), c(0)],
      [c(0), c(0)],
    ];
    const r = cavityEvolution(
      {
        omegaC: 20 + f.delta / 2,
        omegaK: 20 - f.delta / 2,
        g: f.g,
        W: zero,
        intrinsic: [
          [c(f.lossA), c(0)],
          [c(0), c(f.lossB)],
        ],
        configRevision: 1,
      },
      [c(1), c(0)],
      f.time,
    );
    r.state.forEach((z, i) => near(magnitude(sub(z, f.state[i]!)), 0));
  });
for (const [i, f] of fixture.gse.entries())
  it(`Python pairwise trig / complex kernel ${i}`, () => {
    const r = solveGse({
      omega: f.phase,
      velocityMPerS: 1,
      positionsM: [0, 1, 2],
      weights: [c(0.8), c(1.1), c(0.6)],
      referencePlaneM: 0,
      kappa0: 0.001,
      gammaInternal: 0,
      envelopeBandwidth: 0,
      configRevision: 1,
    });
    near(r.kappaEffective / 0.001, f.rateRatio);
    near(r.lambShift / 0.001, f.shiftRatio);
  });

for (const [i, f] of fixture.waveguide.entries())
  it(`Python travelling-transfer / three-centre waveguide ${i}`, () => {
    const r = solveWaveguide({
      configRevision: 1,
      omega: f.omega,
      input: [c(1), c(0)],
      parts: [
        {
          kind: "resonator",
          omega0: 2,
          kappaExternal: 0.7,
          gammaInternal: 0.1,
        },
        { kind: "propagation", lengthM: 0.2, velocityMPerS: 1 },
        {
          kind: "resonator",
          omega0: 2.7,
          kappaExternal: 0.4,
          gammaInternal: 0.2,
        },
        { kind: "propagation", lengthM: 0.35, velocityMPerS: 1 },
        {
          kind: "resonator",
          omega0: 3.1,
          kappaExternal: 0.5,
          gammaInternal: 0,
        },
      ],
    });
    near(magnitude(sub(r.scatteringMatrix[0][0], f.r)), 0);
    near(magnitude(sub(r.scatteringMatrix[1][0], f.t)), 0);
    near(magnitude(sub(r.scatteringMatrix[1][1], f.rRight)), 0);
  });
