import { describe, expect, it } from "vitest";
import { abs2, add, c, div, mul, phase, sub } from "./complex";
import {
  amplitudeDb,
  centerScattering,
  defaultDip,
  scattering,
  scatteringGram,
  propagationPhase,
  transmissionSpectrum,
} from "./transmission";
import {
  defaultDynamics,
  dynamicsSeries,
  eigenvalues,
  evolve,
  initialVector,
  populations,
  type DynamicsConfig,
} from "./dynamics";
import reference from "./expm-reference.json";
describe("passive reciprocal waveguide scattering", () => {
  it("returns background transmission without coupled centers and away from resonance", () => {
    const config = defaultDip();
    config.mode = "double";
    config.first.coupling = 0;
    config.second.coupling = 0;
    expect(abs2(scattering(0, config).t)).toBeCloseTo(1, 13);
    expect(abs2(scattering(0, config).rLeft)).toBe(0);
    const normal = defaultDip();
    normal.mode = "double";
    expect(abs2(scattering(1e6, normal).t)).toBeCloseTo(1, 9);
  });
  it("uses amplitude dB with an explicit drawing floor and the specified linewidth convention", () => {
    expect(amplitudeDb(c(0.1))).toBeCloseTo(-20, 12);
    expect(amplitudeDb(c(0))).toBe(-60);
    const center = { resonance: 0, coupling: 4, loss: 1 };
    expect(centerScattering(0, center).t.re).toBeCloseTo(1 / 5, 13);
    expect(centerScattering(0, { ...center, loss: 2 }).t.re).toBeCloseTo(
      1 / 3,
      13,
    );
    expect(centerScattering(0, { ...center, loss: 0 }).t).toEqual(c(0));
    expect(
      transmissionSpectrum(defaultDip()).every(
        (p) => Number.isFinite(p.y) && p.y >= -60,
      ),
    ).toBe(true);
  });
  it("is unitary with zero internal loss, including exact resonant removable singularities", () => {
    for (const distanceMm of [0, 9, 24, 35.92814371257485, 100])
      for (const resonance of [0, 3])
        for (const frequency of [-10, -0.001, 0, 1e-9, 3, 8]) {
          const config = {
            ...defaultDip(),
            mode: "double" as const,
            distanceMm,
            first: { resonance: 0, coupling: 4, loss: 0 },
            second: { resonance, coupling: 3, loss: 0 },
          };
          const gram = scatteringGram(scattering(frequency, config));
          expect(gram.left).toBeCloseTo(1, 9);
          expect(gram.right).toBeCloseTo(1, 9);
          expect(Math.hypot(gram.cross.re, gram.cross.im)).toBeLessThan(1e-9);
        }
  });
  it("is contractive for arbitrary coherent two-sided input when passive losses are present", () => {
    for (let i = 0; i < 180; i++) {
      const config = {
        ...defaultDip(),
        mode: "double" as const,
        distanceMm: i * 0.73,
        first: {
          resonance: -2,
          coupling: (i % 13) + 0.01,
          loss: (i % 5) * 0.2,
        },
        second: {
          resonance: (i % 11) - 5,
          coupling: (i % 7) + 0.02,
          loss: (i % 3) * 0.3,
        },
      };
      const response = scattering((i % 31) - 15, config),
        gram = scatteringGram(response);
      const largest =
        (gram.left +
          gram.right +
          Math.sqrt((gram.left - gram.right) ** 2 + 4 * abs2(gram.cross))) /
        2;
      expect(largest).toBeLessThanOrEqual(1 + 2e-12);
      const a = c(Math.cos(i), Math.sin(i)),
        b = c(Math.sin(0.7 * i), Math.cos(0.3 * i));
      const outA = add(mul(response.rLeft, a), mul(response.t, b)),
        outB = add(mul(response.t, a), mul(response.rRight, b));
      expect(abs2(outA) + abs2(outB)).toBeLessThanOrEqual(
        abs2(a) + abs2(b) + 1e-11,
      );
    }
  });
  it("matches direct multiple reflections away from singular points and responds to spacing", () => {
    const config = { ...defaultDip(), mode: "double" as const };
    for (const frequency of [-12, -0.2, 0, 1.2, 3, 9]) {
      const one = centerScattering(frequency, config.first),
        two = centerScattering(frequency, config.second);
      const z = phase(propagationPhase(frequency, config));
      const denominator = sub(c(1), mul(mul(one.r, two.r), mul(z, z)));
      const direct = div(mul(mul(one.t, two.t), z), denominator);
      expect(abs2(sub(scattering(frequency, config).t, direct))).toBeLessThan(
        1e-26,
      );
    }
    const first = scattering(1.2, config);
    const changed = scattering(1.2, { ...config, distanceMm: 8 });
    expect(abs2(sub(first.t, changed.t))).toBeGreaterThan(1e-4);
    expect(() =>
      centerScattering(0, { resonance: 0, coupling: -1, loss: 0 }),
    ).toThrow();
    const s = defaultDip();
    s.mode = "double";
    s.first = { resonance: 0, coupling: 4, loss: 0 };
    s.second = { resonance: 0, coupling: 4, loss: 0 };
    s.distanceMm = 0;
    expect(scattering(0, s)).toEqual({ t: c(0), rLeft: c(-1), rRight: c(-1) });
  });
});
describe("exact passive two-mode dynamics", () => {
  it("conserves norm in Hermitian dynamics and matches resonant analytic exchange", () => {
    const config = { ...defaultDynamics(), lossA: 0, lossB: 0 };
    for (let t = 0; t <= 30; t += 0.067) {
      const p = populations(evolve(config, t));
      expect(p.total).toBeCloseTo(1, 12);
      expect(p.a).toBeCloseTo(Math.cos(config.coupling * t) ** 2, 12);
      expect(p.b).toBeCloseTo(Math.sin(config.coupling * t) ** 2, 12);
    }
  });
  it("never increases total norm for passive loss and obeys its analytic derivative", () => {
    for (const detuning of [-3, 0, 2])
      for (const lossA of [0, 0.1, 2]) {
        const config = { ...defaultDynamics(), detuning, lossA, lossB: 0.7 };
        let before = 1;
        for (const point of dynamicsSeries(config, 16, 301)) {
          expect(point.total).toBeLessThanOrEqual(before + 2e-13);
          before = point.total;
        }
        const time = 2,
          delta = 1e-5,
          p = populations(evolve(config, time));
        const derivative =
          (populations(evolve(config, time + delta)).total -
            populations(evolve(config, time - delta)).total) /
          (2 * delta);
        expect(derivative).toBeCloseTo(-lossA * p.a - 0.7 * p.b, 8);
      }
  });
  it("reduces to independent exponential evolution with zero coupling", () => {
    const config = {
      ...defaultDynamics(),
      coupling: 0,
      detuning: 1.2,
      initial: "symmetric" as const,
    };
    const p = populations(evolve(config, 3));
    expect(p.a).toBeCloseTo(0.5 * Math.exp(-config.lossA * 3), 13);
    expect(p.b).toBeCloseTo(0.5 * Math.exp(-config.lossB * 3), 13);
  });
  it("agrees with independent SciPy expm fixtures, including a repeated eigenvalue", () => {
    for (const item of reference.cases) {
      const actual = evolve(item.config as DynamicsConfig, item.time);
      expect(actual.a.re).toBeCloseTo(item.a.re, 11);
      expect(actual.a.im).toBeCloseTo(item.a.im, 11);
      expect(actual.b.re).toBeCloseTo(item.b.re, 11);
      expect(actual.b.im).toBeCloseTo(item.b.im, 11);
    }
  });
  it("is independent of sample/playback steps and satisfies propagator composition", () => {
    const config = defaultDynamics(),
      one = evolve(config, 3.7),
      split = evolve(config, 2.5, evolve(config, 1.2));
    expect(abs2(sub(one.a, split.a)) + abs2(sub(one.b, split.b))).toBeLessThan(
      1e-26,
    );
    const dense = dynamicsSeries(config, 16, 1601),
      sparse = dynamicsSeries(config, 16, 641);
    expect(dense[800]!.total).toBe(sparse[320]!.total);
  });
  it("eigenfrequencies match their eigenmode time evolution and are never amplifying", () => {
    const config = { ...defaultDynamics(), detuning: 1.1 };
    const lambda = eigenvalues(config).plus;
    expect(lambda.im).toBeLessThanOrEqual(0);
    expect(eigenvalues(config).minus.im).toBeLessThanOrEqual(0);
    const vector = {
      a: c(config.coupling),
      b: sub(lambda, c(config.detuning / 2, -config.lossA / 2)),
    };
    const before = populations(vector).total,
      after = populations(evolve(config, 4, vector)).total;
    expect(after / before).toBeCloseTo(Math.exp(2 * lambda.im * 4), 12);
    expect(initialVector("symmetric").a.re).toBe(Math.SQRT1_2);
    expect(() => evolve({ ...config, lossA: -1 }, 1)).toThrow();
  });
});
