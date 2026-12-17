// @vitest-environment node
import { describe, it, expect } from "vitest";
import {
  complex as c,
  phasor,
  scale,
  magnitude,
  subtract as sub,
  modulusSquared as abs2,
} from "../core/complex.ts";
import {
  gram,
  cascade,
  cascadeAll,
  IDENTITY,
  THROUGH,
  product,
  solve2,
} from "../core/network.ts";
import {
  solveWaveguide,
  propagation,
  solveStar,
  STAR,
} from "../models/waveguide/solver.ts";
import {
  llgAnalytic,
  llgNumeric,
  kittel,
  cavityEvolution,
  cavityResponse,
  cavityEigenfrequencies,
  type LlgConfig,
  type CavityConfig,
} from "../models/yig/solver.ts";
import {
  solveBandgap,
  layerTransfer,
  transferToScattering,
  sampleBandgapFields,
} from "../models/bandgap/solver.ts";
import { solveGse, type GseConfig } from "../models/gse/solver.ts";
import { solveModel, MODEL_REGISTRY } from "../registry.ts";
import type { Matrix2 } from "../core/matrix.ts";
const near = (a: number, b: number, t = 2e-11) =>
  expect(Math.abs(a - b)).toBeLessThanOrEqual(t * (1 + Math.abs(b)));
const unitary = (s: Matrix2) =>
  gram(s).forEach((r, i) =>
    r.forEach((z, j) => {
      near(z.re, i === j ? 1 : 0);
      near(z.im, 0);
    }),
  );
const llg: LlgConfig = {
  fieldT: [0, 0, 0.1],
  initial: [0.6, 0, 0.8],
  gammaAbs: 20,
  alpha: 0.1,
  MsAM: 140000,
  configRevision: 1,
};
const zero: Matrix2 = [
  [c(0), c(0)],
  [c(0), c(0)],
];
const cavity: CavityConfig = {
  omegaC: 20,
  omegaK: 20,
  g: 2,
  W: zero,
  intrinsic: zero,
  configRevision: 1,
};
const bg = {
  omega: 2 * Math.PI,
  velocityMPerS: 1,
  layers: [
    { index: 1, thicknessM: 0.25 },
    { index: 2, thicknessM: 0.125 },
  ] as const,
  cells: 8,
  externalImpedance: 1,
  configRevision: 1,
};
const gse: GseConfig = {
  omega: 0,
  velocityMPerS: 1,
  positionsM: [0, 1, 2],
  weights: [c(1), c(1), c(1)],
  referencePlaneM: 0,
  kappa0: 0.001,
  gammaInternal: 0,
  envelopeBandwidth: 0,
  configRevision: 1,
};
describe("waveguide independent physical properties", () => {
  it("through has exact complex phase and reference-plane roundtrip", () => {
    const s = propagation(3, 0.2, 2);
    near(s[1][0].re, Math.cos(0.3));
    near(s[1][0].im, Math.sin(0.3));
    unitary(s);
    for (const rho of [c(1), c(-1)]) {
      const r = solveWaveguide({
        omega: 3,
        configRevision: 1,
        parts: [{ kind: "propagation", lengthM: 0.2, velocityMPerS: 2 }],
        input: [c(1), c(0)],
        termination: rho,
      });
      near(r.effectiveReflection!.re, rho.re * Math.cos(0.6));
      near(r.outputPowers[0]!, 1);
      near(r.absorbedPower, 0);
    }
  });
  it("star counts all four ports; missing ports are not absorption", () => {
    const r = solveStar([c(1), c(0), c(0), c(0)]);
    expect(r.outputPowers).toEqual([0.25, 0.25, 0.25, 0.25]);
    near(r.absorbedPower, 0);
    STAR.forEach((row, i) =>
      row.forEach((z, j) => near(z.re, STAR[j]![i]!.re)),
    );
  });
  it("star arbitrary coherent input is unitary", () => {
    for (let k = 0; k < 30; k++) {
      const r = solveStar(
        Array.from({ length: 4 }, (_, i) =>
          scale(phasor(k + i * 0.7), i + 0.3),
        ),
      );
      near(
        r.outputPowers.reduce((a, b) => a + b),
        r.incidentPower,
      );
    }
  });
  it("cascade identity, isolated mirrors and invalid singular feedback", () => {
    expect(cascade(THROUGH, IDENTITY)).toEqual(IDENTITY);
    expect(cascade(IDENTITY, IDENTITY)).toEqual(IDENTITY);
    expect(() =>
      cascade(
        [
          [c(1), c(1)],
          [c(1), c(1)],
        ],
        IDENTITY,
      ),
    ).toThrow(/Singular/);
  });
  it("explicitly discloses nonunique internal waves of two perfect mirrors", () => {
    const r = solveWaveguide({
      omega: 1,
      configRevision: 1,
      input: [c(1), c(0)],
      parts: [
        { kind: "resonator", omega0: 1, kappaExternal: 1, gammaInternal: 0 },
        { kind: "resonator", omega0: 1, kappaExternal: 1, gammaInternal: 0 },
      ],
    });
    expect(r.interfaces[1]).toBeNull();
    near(r.outputPowers[0]!, 1);
  });
  it("lossy termination separate power account", () => {
    const r = solveWaveguide({
      omega: 1,
      configRevision: 1,
      input: [c(1), c(0)],
      parts: [],
      termination: c(0.5),
    });
    near(r.terminationPower, 0.75);
    near(r.absorbedPower, 0);
  });
  it.each(Array.from({ length: 24 }, (_, i) => i))(
    "passivity / reciprocity / local net flux sample %i",
    (i) => {
      const loss = i % 3 === 0 ? 0 : 0.1;
      const parts = [
        {
          kind: "resonator" as const,
          omega0: 3,
          kappaExternal: 0.7,
          gammaInternal: loss,
        },
        { kind: "propagation" as const, lengthM: i * 0.13, velocityMPerS: 2 },
        {
          kind: "resonator" as const,
          omega0: 2.8,
          kappaExternal: 0.4,
          gammaInternal: loss,
        },
      ];
      const r = solveWaveguide({
        omega: 2 + i * 0.09,
        configRevision: 2,
        parts,
        input: [c(1), scale(phasor(i), 0.3)],
      });
      expect(r.absorbedPower).toBeGreaterThanOrEqual(-2e-14);
      near(
        magnitude(sub(r.scatteringMatrix[0][1], r.scatteringMatrix[1][0])),
        0,
      );
      if (loss === 0) {
        unitary(r.scatteringMatrix);
        r.interfaces.forEach((w) => {
          if (w) near(w.netPower, r.interfaces[0]!.netPower);
        });
      }
    },
  );
  it("near mirror resonance and multi-centre cascade stay finite", () => {
    for (const delta of [1e-3, 1e-5, 1e-7]) {
      const r = solveWaveguide({
        omega: 1 + delta,
        configRevision: 1,
        input: [c(1), c(0)],
        parts: [
          { kind: "resonator", omega0: 1, kappaExternal: 1, gammaInternal: 0 },
          { kind: "propagation", lengthM: 0.31, velocityMPerS: 1 },
          { kind: "resonator", omega0: 1, kappaExternal: 1, gammaInternal: 0 },
        ],
      });
      unitary(r.scatteringMatrix);
    }
  });
  it("rejects invalid physical parameters", () => {
    expect(() => propagation(1, 1, 0)).toThrow();
    expect(() => solveStar([c(1)])).toThrow();
    expect(() =>
      solveWaveguide({
        omega: 1,
        configRevision: 1,
        input: [c(1), c(0)],
        parts: [],
        termination: c(2),
      }),
    ).toThrow();
  });
});
describe("YIG models", () => {
  it("LLG turns +x toward +y for +Bz; energy decreases, length does not", () => {
    const a = llgAnalytic(llg, 0),
      b = llgAnalytic(llg, 0.01);
    expect(b.magnetization[1]).toBeGreaterThan(0);
    expect(b.energyDensityJPerM3).toBeLessThan(a.energyDensityJPerM3);
    for (let i = 0; i < 50; i++) near(llgAnalytic(llg, i * 0.2).norm, 1);
  });
  it("nonprojected RK4 converges at fourth order against exact solution", () => {
    const truth = llgAnalytic(llg, 4);
    const errors = [40, 80, 160].map((n) =>
      Math.hypot(
        ...llgNumeric(llg, 4, n).magnetization.map(
          (x, i) => x - truth.magnetization[i]!,
        ),
      ),
    );
    expect(errors[0]! / errors[1]!).toBeGreaterThan(14);
    expect(errors[1]! / errors[2]!).toBeGreaterThan(14);
  });
  it("arbitrary field axis, zero field, antiparallel equilibrium", () => {
    const q = { ...llg, fieldT: [0.04, 0.03, 0.02] as const };
    const a = llgAnalytic(q, 2),
      b = llgNumeric(q, 2, 1000);
    near(
      Math.hypot(...a.magnetization.map((x, i) => x - b.magnetization[i]!)),
      0,
      1e-10,
    );
    expect(
      llgAnalytic({ ...llg, fieldT: [0, 0, 0] }, 100).magnetization,
    ).toEqual(llg.initial);
    expect(
      llgAnalytic({ ...llg, initial: [0, 0, -1] }, 100).magnetization,
    ).toEqual([0, 0, -1]);
  });
  it("Kittel sphere is linear and differs from thin film", () => {
    const q = {
      B0T: 0.1,
      anisotropyT: 0,
      MsAM: 140000,
      gammaAbs: 2 * Math.PI * 28e9,
      alpha: 0.001,
    };
    const sphere = kittel({ ...q, demag: [1 / 3, 1 / 3, 1 / 3] }),
      film = kittel({ ...q, demag: [0, 1, 0] });
    near(sphere.omega, q.gammaAbs * 0.1);
    near(
      film.omega,
      q.gammaAbs * Math.sqrt(0.1 * (0.1 + 4e-7 * Math.PI * q.MsAM)),
    );
    expect(film.omega).toBeGreaterThan(sphere.omega);
  });
  it.each(Array.from({ length: 21 }, (_, i) => i / 10))(
    "closed resonant exchange analytical t=%s",
    (t) => {
      const s = cavityEvolution(cavity, [c(1), c(0)], t);
      near(s.populations[0]!, Math.cos(2 * t) ** 2);
      near(s.populations[1]!, Math.sin(2 * t) ** 2);
      near(s.totalModalNorm, 1);
    },
  );
  it("complex W and correlated PSD loss conserve full port flux", () => {
    const q = {
      ...cavity,
      W: [
        [c(0.5), c(0, 0.2)],
        [c(0.1, 0.1), c(0.4)],
      ] as Matrix2,
      intrinsic: [
        [c(0.3), c(0.05, 0.02)],
        [c(0.05, -0.02), c(0.2)],
      ] as Matrix2,
    };
    for (let j = 0; j < 30; j++) {
      const r = cavityResponse(q, 18 + j * 0.15, [c(1), scale(phasor(j), 0.7)]);
      near(r.fluxDeficit, r.internalLoss);
      expect(r.internalLoss).toBeGreaterThanOrEqual(0);
      const eig = cavityEigenfrequencies(q);
      eig.eigenfrequencies.forEach((z) =>
        expect(z.im).toBeLessThanOrEqual(1e-14),
      );
    }
  });
  it("lossless driven two-mode system has unitary full scattering", () => {
    const q = {
      ...cavity,
      W: [
        [c(0.5), c(0.2)],
        [c(0.1), c(0.4)],
      ] as Matrix2,
    };
    for (const omega of [18, 19, 20, 21, 22])
      unitary(cavityResponse(q, omega, [c(1), c(0)]).scatteringMatrix);
  });
  it("dissipative state norm never grows; g=0 independent decay", () => {
    const q = {
      ...cavity,
      g: 0,
      intrinsic: [
        [c(0.4), c(0)],
        [c(0), c(0.8)],
      ] as Matrix2,
    };
    for (let j = 0; j < 20; j++) {
      const t = j * 0.25,
        r = cavityEvolution(q, [c(1), c(0)], t);
      near(r.populations[0]!, Math.exp(-0.4 * t));
      near(r.populations[1]!, 0);
    }
  });
  it("time propagator semigroup and eigenmode evolution including defective Jordan limit", () => {
    const q = {
      ...cavity,
      g: 0.1,
      intrinsic: [
        [c(0.8), c(0)],
        [c(0), c(0.4)],
      ] as Matrix2,
    };
    const a = cavityEvolution(q, [c(0.6), c(0, 0.8)], 0.7),
      b = cavityEvolution(q, a.state, 0.9),
      d = cavityEvolution(q, [c(0.6), c(0, 0.8)], 1.6);
    b.state.forEach((z, i) => near(magnitude(sub(z, d.state[i]!)), 0));
    const e = cavityEigenfrequencies(q);
    near(magnitude(sub(e.eigenfrequencies[0], e.eigenfrequencies[1])), 0, 1e-8);
  });
  it("rejects negative loss, unstable Kittel branch and unsafe integrator step", () => {
    expect(() =>
      kittel({
        B0T: 0.01,
        anisotropyT: 0,
        MsAM: 140000,
        demag: [0, 0, 1],
        gammaAbs: 2,
        alpha: 0,
      }),
    ).toThrow();
    expect(() => llgNumeric(llg, 100, 2)).toThrow();
    expect(() =>
      cavityEvolution(
        {
          ...cavity,
          intrinsic: [
            [c(1), c(2)],
            [c(2), c(1)],
          ],
        },
        [c(1), c(0)],
        1,
      ),
    ).toThrow();
  });
});
describe("Bandgap dispersion and finite scattering", () => {
  it("quarter-wave analytical gap and Bloch eigenpair", () => {
    const r = solveBandgap(bg);
    near(r.traceHalf, -1.25);
    near(r.blochWaveNumber.im * 0.375, Math.log(2));
    near(r.blochResidual, 0);
    near(abs2(r.blochMultiplier), 0.25);
    expect(r.classification).toBe("forbidden");
  });
  it.each(Array.from({ length: 24 }, (_, i) => i))(
    "transfer product independent small-N oracle %i",
    (i) => {
      const q = { ...bg, omega: 0.2 + i * 0.6, cells: 1 + (i % 8) };
      const r = solveBandgap(q);
      let m = IDENTITY;
      for (let j = 0; j < q.cells; j++)
        for (const l of q.layers) m = product(m, layerTransfer(q.omega, l, 1));
      const s = transferToScattering(m, 1);
      s.forEach((row, j) =>
        row.forEach((z, k) =>
          near(magnitude(sub(z, r.scatteringMatrix[j]![k]!)), 0),
        ),
      );
      near(r.reflection + r.transmission, 1);
      near(r.blochResidual, 0, 1e-9);
      unitary(r.scatteringMatrix);
      r.interfaces.forEach((w) => {
        if (w) near(w.netPower, r.transmission);
      });
    },
  );
  it("uniform cell produces no artificial forbidden interval", () => {
    for (let i = 0; i < 50; i++) {
      const r = solveBandgap({
        ...bg,
        omega: i * 0.17,
        layers: [
          { index: 1, thicknessM: 0.25 },
          { index: 1, thicknessM: 0.125 },
        ],
      });
      expect(Math.abs(r.traceHalf)).toBeLessThanOrEqual(1 + 2e-15);
      near(r.reflection, 0);
      near(r.transmission, 1);
    }
  });
  it("large N remains stable without transfer-product overflow", () => {
    const r = solveBandgap({ ...bg, cells: 4096 });
    expect(Number.isFinite(r.transmission)).toBe(true);
    near(r.reflection, 1);
    near(r.reflection + r.transmission, 1);
    expect(r.interfaces.length).toBe(8193);
  });
  it("zero frequency and band edge residual, near-degenerate uniform structure", () => {
    for (const omega of [0, 1e-9, Math.PI * 2, Math.PI * 4]) {
      const r = solveBandgap({
        ...bg,
        omega,
        layers: [
          { index: 1, thicknessM: 0.25 },
          { index: 1, thicknessM: 0.25 },
        ],
      });
      near(r.blochResidual, 0, 1e-8);
      near(r.reflection + r.transmission, 1);
    }
  });
  it("invalid index, N and loss model are rejected", () => {
    expect(() => solveBandgap({ ...bg, cells: 0 })).toThrow();
    expect(() =>
      solveBandgap({
        ...bg,
        layers: [{ index: -1, thicknessM: 1 }, bg.layers[1]],
      }),
    ).toThrow();
  });
});
describe("GSE one oscillator / three coupling points", () => {
  it.each([
    [0, 9],
    [(2 * Math.PI) / 3, 0],
    [(4 * Math.PI) / 3, 0],
    [Math.PI, 1],
  ])("analytic phase %s gives rate ratio %s", (omega, rate) => {
    const r = solveGse({ ...gse, omega });
    near(r.kappaEffective / gse.kappa0, rate);
    near(r.lambShift / gse.kappa0, 2 * Math.sin(omega) + Math.sin(2 * omega));
    near(r.kernelConsistencyResidual, 0);
    expect(r.scattering).toBeNull();
  });
  it.each(Array.from({ length: 30 }, (_, i) => i))(
    "weighted kernel and directional rates sample %i",
    (i) => {
      const r = solveGse({
        ...gse,
        omega: i * 0.27,
        weights: [c(0.7), phasor(i * 0.31), c(1, 0.2)],
      });
      near(r.kappaEffective, -2 * r.selfEnergy.im);
      expect(r.kappaR).toBeGreaterThanOrEqual(0);
      expect(r.kappaL).toBeGreaterThanOrEqual(0);
      const shifted = solveGse({
        ...gse,
        omega: i * 0.27,
        weights: [c(0.7), phasor(i * 0.31), c(1, 0.2)],
        referencePlaneM: 20,
      });
      near(r.kappaEffective, shifted.kappaEffective);
    },
  );
  it("weights and phase errors lift ideal darkness; intrinsic loss remains", () => {
    const dark = solveGse({
      ...gse,
      omega: (2 * Math.PI) / 3,
      gammaInternal: 0.2,
    });
    near(dark.totalEnergyRate, 0.2);
    const bad = solveGse({
      ...gse,
      omega: (2 * Math.PI) / 3,
      weights: [c(1), c(1), c(1.1)],
    });
    expect(bad.kappaEffective).toBeGreaterThan(0);
  });
  it("conservative Markov guard detects long delay even at dark rate", () => {
    const r = solveGse({ ...gse, kappa0: 2, omega: (2 * Math.PI) / 3 });
    expect(r.markovValidity).toBe("warning");
    expect(r.validationWarnings[0]!.code).toBe("MARKOV_DELAY");
  });
  it("zero rate and coincident points, invalid parameters", () => {
    near(solveGse({ ...gse, kappa0: 0 }).kappaEffective, 0);
    near(
      solveGse({ ...gse, omega: 5, positionsM: [2, 2, 2] }).kappaEffective /
        gse.kappa0,
      9,
    );
    expect(() => solveGse({ ...gse, velocityMPerS: 0 })).toThrow();
    expect(() => solveGse({ ...gse, kappa0: -1 })).toThrow();
  });
});
describe("shared contract and algebra", () => {
  it("registry preserves CPA old observables and freezes copied input", () => {
    const input = {
      frequencyUnit: "rad/s" as const,
      omega: 1,
      omega0: 1,
      kappaExternal: 1,
      gammaInternal: 1,
      inputAmplitudeRatio: 1,
      relativePhase: 0,
      configRevision: 3,
    };
    const r = solveModel("cpa", input);
    expect(r.observables.absorbedPower).toBeCloseTo(1);
    expect(Object.keys(MODEL_REGISTRY)).toHaveLength(5);
    expect(r.physicsConvention.time).toBe("exp(-i*omega*t)");
    expect(Object.isFrozen(input)).toBe(false);
    expect(Object.isFrozen(r.inputParameters)).toBe(true);
  });
  it("row pivot solver handles zero first diagonal", () => {
    const x = solve2(
      [
        [c(0), c(2)],
        [c(1), c(3)],
      ],
      [c(4), c(7)],
    );
    near(x[0].re, 1);
    near(x[1].re, 2);
  });
  it("cascade associativity complex phase independent grouping", () => {
    const a = propagation(3, 0.2, 2),
      b = propagation(4, 0.3, 2),
      d = propagation(5, 0.7, 3);
    const x = cascade(cascade(a, b), d),
      y = cascadeAll([a, cascade(b, d)]);
    x.forEach((r, i) =>
      r.forEach((z, j) => near(magnitude(sub(z, y[i]![j]!)), 0)),
    );
  });
});

it("YIG registry dispatch keeps submodel identity and SI definitions explicit", () => {
  const a = solveModel("yig", { ...llg, kind: "llg", time: 1, steps: 100 });
  expect(a.modelId).toBe("qel.yig.static-field.llg");
  const b = solveModel("yig", {
    ...cavity,
    kind: "cavity",
    time: 1,
    initial: [c(1), c(0)],
  });
  expect(b.modelId).toBe("qel.yig.cavity-magnon.passive");
});

it("cross-scene registry explicitly supports four-port star and partial GSE capability", () => {
  const r = solveModel("waveguide", {
    topology: "star",
    input: [c(1), c(0), c(0), c(0)],
    omega: 2,
    configRevision: 1,
  });
  expect(r.modelId).toBe("qel.waveguide.ideal-four-port-star");
  expect(solveModel("gse", gse).solverStatus).toBe("partial");
});
let seed = 763019;
function random() {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
}
it.each(Array.from({ length: 30 }, (_, i) => i))(
  "seeded randomized passive network / cavity / Bloch / GSE property %i",
  () => {
    const w = 1 + random() * 5;
    const r = solveWaveguide({
      configRevision: 1,
      omega: w,
      input: [
        scale(phasor(random() * 6), random()),
        scale(phasor(random() * 6), random()),
      ],
      parts: [
        {
          kind: "resonator",
          omega0: 1 + random() * 5,
          kappaExternal: random() + 0.01,
          gammaInternal: random(),
        },
        {
          kind: "propagation",
          lengthM: random() * 3,
          velocityMPerS: random() + 1,
        },
        {
          kind: "resonator",
          omega0: 1 + random() * 5,
          kappaExternal: random() + 0.01,
          gammaInternal: random(),
        },
      ],
    });
    expect(r.absorbedPower).toBeGreaterThanOrEqual(-1e-12);
    const z = () => c(random() - 0.5, random() - 0.5);
    const W: Matrix2 = [
        [z(), z()],
        [z(), z()],
      ],
      intrinsic = gram([
        [z(), z()],
        [z(), z()],
      ]);
    const q = {
      ...cavity,
      g: random(),
      omegaK: 19 + random() * 2,
      W,
      intrinsic,
    };
    const d = cavityResponse(q, 19 + random() * 2, [
      c(1),
      phasor(random() * 6),
    ]);
    near(d.fluxDeficit, d.internalLoss);
    let previous = 1;
    for (let t = 0; t < 3; t += 0.3) {
      const n = cavityEvolution(q, [c(1), c(0)], t).totalModalNorm;
      expect(n).toBeLessThanOrEqual(previous + 1e-12);
      previous = n;
    }
    const b = solveBandgap({
      ...bg,
      omega: w,
      cells: 1 + Math.floor(random() * 12),
      layers: [
        { index: 1 + random() * 2, thicknessM: 0.1 + random() * 0.2 },
        { index: 1 + random() * 2, thicknessM: 0.1 + random() * 0.2 },
      ],
    });
    near(b.reflection + b.transmission, 1);
    near(b.blochResidual, 0, 1e-9);
    const f = solveGse({
      ...gse,
      omega: w,
      positionsM: [random(), 1 + random(), 2 + random()],
      weights: [z(), z(), z()],
    });
    near(f.kappaEffective, -2 * f.selfEnergy.im);
  },
);

it.each([1, 1e-8, 1e-100, 1e100])(
  "PSD validation is independent of arbitrary rate units at scale %s",
  (rate) => {
    expect(() =>
      cavityEvolution(
        {
          ...cavity,
          intrinsic: [
            [c(-Number.MIN_VALUE), c(0)],
            [c(0), c(1e308)],
          ],
        },
        [c(1), c(0)],
        0,
      ),
    ).toThrow(/semidefinite/);
    expect(() =>
      cavityEvolution(
        {
          ...cavity,
          intrinsic: [
            [c(0), c(rate)],
            [c(rate), c(0)],
          ],
        },
        [c(1), c(0)],
        0,
      ),
    ).toThrow(/semidefinite/);
    expect(() =>
      cavityEvolution(
        {
          ...cavity,
          intrinsic: [
            [c(rate), c(rate)],
            [c(rate), c(rate)],
          ],
        },
        [c(1), c(0)],
        0,
      ),
    ).not.toThrow();
  },
);

it("complex eigenmodes follow exp(-i lambda t), independently of the exponential solver", () => {
  const q = {
    ...cavity,
    g: 0.7,
    intrinsic: [
      [c(0.3), c(0)],
      [c(0), c(0.6)],
    ] as Matrix2,
  };
  const { heff, eigenfrequencies } = cavityEigenfrequencies(q);
  for (const lambda of eigenfrequencies) {
    const raw = [heff[0][1], sub(lambda, heff[0][0])] as const;
    const norm = Math.hypot(...raw.map(magnitude));
    const initial = raw.map((z) => scale(z, 1 / norm)) as unknown as readonly [
      ReturnType<typeof c>,
      ReturnType<typeof c>,
    ];
    const actual = cavityEvolution(q, initial, 1.6);
    const factor = scale(phasor(-lambda.re * 1.6), Math.exp(lambda.im * 1.6));
    initial.forEach((z, i) => {
      const expected = {
        re: z.re * factor.re - z.im * factor.im,
        im: z.re * factor.im + z.im * factor.re,
      };
      near(magnitude(sub(actual.state[i]!, expected)), 0);
    });
  }
});

it("continuous bandgap local envelopes preserve flux and field continuity", () => {
  const r = solveBandgap(bg),
    fields = sampleBandgapFields(bg, 5);
  fields.samples.forEach((s) => near(s.netPower, r.transmission));
  for (let i = 4; i < fields.samples.length - 1; i += 5) {
    near(
      magnitude(
        sub(fields.samples[i]!.electric, fields.samples[i + 1]!.electric),
      ),
      0,
    );
    near(
      magnitude(
        sub(fields.samples[i]!.magnetic, fields.samples[i + 1]!.magnetic),
      ),
      0,
    );
  }
});
