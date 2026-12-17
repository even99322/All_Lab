import { describe, it, expect } from "vitest";
import { buildSnapshot, fourPortState, snapshotCsv, TAU } from "./snapshot";
import { initial, presetNames, presetParameters } from "./config";
import { solveWaveguide } from "../../physics/models/waveguide/solver";
import { modulusSquared } from "../../physics/core/complex";
describe("renderer-independent scene snapshots", () => {
  it.each(["waveguide", "yig", "bandgap", "gse"] as const)(
    "%s presets have consistent frozen finite data and model revisions",
    (id) => {
      presetNames[id].forEach((_, i) => {
        const s = buildSnapshot(id, presetParameters(id, i), 31);
        expect(Object.isFrozen(s)).toBe(true);
        expect(s.configRevision).toBe(31);
        expect(s.plots.length).toBeGreaterThan(0);
        s.plots.forEach((p) =>
          p.curves.forEach((c) => {
            expect(c.points.length).toBeGreaterThanOrEqual(
              p.id === "eigenvalues"
                ? 1
                : p.id === "phasors"
                  ? 2
                  : p.id === "envelope"
                    ? id === "bandgap"
                      ? 14 * s.parameters.cells!
                      : 65
                    : 401,
            );
            expect(
              c.points.every(
                (x) => Number.isFinite(x.x) && Number.isFinite(x.y),
              ),
            ).toBe(true);
          }),
        );
        s.fields.forEach((f) => {
          expect(f.amplitudes).toHaveLength(f.positions.length);
          expect(f.positions.flat().every(Number.isFinite)).toBe(true);
        });
        if (s.balanceResidual !== null)
          expect(Math.abs(s.balanceResidual)).toBeLessThan(1e-10);
        expect(snapshotCsv(s)).toContain(`"${s.modelId}"`);
      });
    },
  );
  it("through phase and local travelling wave use actual physical length and velocity", () => {
    const p = presetParameters("waveguide", 0),
      s = buildSnapshot("waveguide", p, 2),
      phase =
        (TAU * p.frequency! * 1e9 * p.length! * 1e-3) / (p.velocity! * 1e6);
    expect(s.complex.S21!.re).toBeCloseTo(Math.cos(phase), 12);
    expect(s.complex.S21!.im).toBeCloseTo(Math.sin(phase), 12);
    expect(s.fields[0]!.amplitudes.at(-1)!.im).toBeCloseTo(Math.sin(phase), 12);
  });
  it.each([0, 1, 2, 3])(
    "all four shifted star ports conserve power for input %s",
    (j) => {
      const s = fourPortState(TAU * 5.17e9, 0.121, 1.5e8, j);
      expect(s.outputPowers).toEqual([0.25, 0.25, 0.25, 0.25]);
      const phase = (TAU * 5.17e9 * 0.121) / 1.5e8;
      expect(s.scatteringMatrix[j]![j]!.im).toBeCloseTo(
        -0.5 * Math.sin(phase),
        12,
      );
      s.scatteringMatrix.forEach((row, i) =>
        row.forEach((z, k) => expect(z).toEqual(s.scatteringMatrix[k]![i])),
      );
    },
  );
  it("terminated network counts one external port and a separate termination bath", () => {
    for (const rho of [0, 0.25, 1]) {
      const s = buildSnapshot(
          "waveguide",
          { ...initial.waveguide, preset: 3, rho },
          9,
        ),
        q = s.raw as ReturnType<typeof solveWaveguide>;
      expect(q.remainingPorts).toBe(1);
      expect(q.outputPowers).toHaveLength(1);
      expect(
        q.incidentPower -
          q.outputPowers[0]! -
          q.terminationPower -
          q.absorbedPower,
      ).toBeCloseTo(0, 12);
      expect(modulusSquared(q.effectiveReflection!)).toBeCloseTo(
        q.outputPowers[0]!,
        12,
      );
    }
  });
  it("rendered standing-wave sample agrees with boundary forward/backward complex sum", () => {
    const s = buildSnapshot("waveguide", initial.waveguide, 7),
      q = s.raw as ReturnType<typeof solveWaveguide>;
    s.fields
      .filter((f) => f.id.startsWith("segment"))
      .forEach((f, j) => {
        const a = q.interfaces[j * 2]!;
        expect(f.amplitudes[0]!.re).toBeCloseTo(
          a.forward.re + a.backward.re,
          12,
        );
        expect(f.amplitudes[0]!.im).toBeCloseTo(
          a.forward.im + a.backward.im,
          12,
        );
      });
  });
  it("quarter-wave gap and uniform-stack limits are correct", () => {
    const s = buildSnapshot("bandgap", initial.bandgap, 4);
    expect(s.metrics.find((x) => x.label[0] === "Trace /2")!.value).toBeCloseTo(
      -1.25,
      12,
    );
    expect(s.metrics.find((x) => x.label[0] === "Im(K)a")!.value).toBeCloseTo(
      Math.log(2),
      12,
    );
    const u = buildSnapshot("bandgap", presetParameters("bandgap", 1), 5);
    expect(
      u.plots
        .find((x) => x.id === "bloch")!
        .curves[2]!.points.every((p) => p.y === 0),
    ).toBe(true);
  });
  it("incident amplitude scales fields and power, leaving R/T unchanged", () => {
    const s = buildSnapshot("bandgap", initial.bandgap, 1),
      t = buildSnapshot("bandgap", { ...initial.bandgap, amplitude: 2 }, 2);
    expect(t.inputPower).toBe(4);
    expect(t.outputPower).toBeCloseTo(4 * s.outputPower!, 12);
    expect(t.fields[0]!.amplitudes[10]!.re).toBeCloseTo(
      2 * s.fields[0]!.amplitudes[10]!.re,
      12,
    );
    expect(t.metrics[0]!.value).toBe(s.metrics[0]!.value);
  });
  it.each([
    [30, 9],
    [10, 0],
    [20, 0],
    [15, 1],
  ] as const)("GSE spacing %smm gives m=3 factor %s", (spacing, n) => {
    const s = buildSnapshot("gse", { ...initial.gse, spacing }, 11);
    expect(s.metrics[0]!.value).toBeCloseTo(n, 12);
    expect(s.bodies.filter((x) => x.kind === "sphere")).toHaveLength(1);
    expect(
      s.metrics.find((x) => x.label[0] === "Intrinsic energy rate /2π")!.value,
    ).toBe(0.25);
  });
  it("zero κ0 leaves intrinsic loss and an undefined κeff/κ0, never a fake scattering plot", () => {
    const s = buildSnapshot("gse", { ...initial.gse, kappa: 0 }, 3);
    expect(s.metrics[1]!.value).toBeNull();
    expect(s.warnings[0]![0]).toContain("unavailable");
    expect(s.plots.every((x) => !x.title[0].includes("transmission"))).toBe(
      true,
    );
  });
  it("equal-weight Lamb shift matches independent pairwise sine identity", () => {
    for (let k = 0; k < 13; k++) {
      const d = k * 2.5,
        s = buildSnapshot("gse", { ...initial.gse, spacing: d }, k),
        phi = (TAU * 5e9 * d * 1e-3) / 1.5e8;
      expect(s.complex["Self-energy (rad/s)"]!.re / (TAU * 1e6)).toBeCloseTo(
        2 * Math.sin(phi) + Math.sin(2 * phi),
        11,
      );
    }
  });
  it("LLG trajectory preserves length, direction and dissipates Zeeman energy", () => {
    const s = buildSnapshot("yig", initial.yig, 1);
    expect(s.timeline[1]!.magnetization![1]).toBeGreaterThan(0);
    s.timeline.forEach((x, i) => {
      expect(x.norm).toBeCloseTo(1, 12);
      if (i)
        expect(x.energy!).toBeLessThanOrEqual(
          s.timeline[i - 1]!.energy! + 1e-9,
        );
    });
  });
  it("all rendered closed-cavity samples equal analytic cos²(gt) / sin²(gt)", () => {
    const s = buildSnapshot("yig", presetParameters("yig", 3), 4);
    s.timeline.forEach((x) => {
      const g = TAU * 20e6;
      expect(x.populations![0]).toBeCloseTo(Math.cos(g * x.time) ** 2, 10);
      expect(x.populations![1]).toBeCloseTo(Math.sin(g * x.time) ** 2, 10);
      expect(x.norm).toBeCloseTo(1, 10);
    });
  });
  it("passive coupled-mode norm is monotone and eigenvalues decay", () => {
    const s = buildSnapshot("yig", presetParameters("yig", 4), 8);
    s.timeline.forEach((x, i) => {
      expect(x.norm).toBeLessThanOrEqual(1 + 1e-12);
      if (i)
        expect(x.norm).toBeLessThanOrEqual(s.timeline[i - 1]!.norm + 1e-12);
    });
    expect(s.complex["λ+ (GHz)"]!.im).toBeLessThan(0);
  });
  it.each(["waveguide", "yig", "bandgap", "gse"] as const)(
    "%s invalid parameters never produce a successful zero-looking snapshot",
    (id) => {
      expect(() =>
        buildSnapshot(id, { ...initial[id], preset: 99 }, 0),
      ).toThrow();
      expect(() => buildSnapshot(id, initial[id], -1)).toThrow();
      expect(() =>
        buildSnapshot(
          id,
          { ...initial[id], [id === "yig" ? "field" : "frequency"]: Infinity },
          0,
        ),
      ).toThrow();
    },
  );
  it("driven modal fractions, phases and response all follow the exact selected probe", () => {
    const a = buildSnapshot("yig", presetParameters("yig", 4), 13),
      b = buildSnapshot(
        "yig",
        { ...presetParameters("yig", 4), probeFrequency: 5.12 },
        14,
      );
    expect(a.drivenFrame!.populations!.reduce((x, y) => x + y, 0)).toBeCloseTo(
      1,
      13,
    );
    expect(a.drivenFrame!.populations![0]).not.toBeCloseTo(
      b.drivenFrame!.populations![0]!,
      3,
    );
    const za = a.complex["Driven cavity amplitude (√J)"]!,
      zm = a.complex["Driven magnon amplitude (√J)"]!;
    expect(a.drivenFrame!.populations![0]).toBeCloseTo(
      modulusSquared(za) / (modulusSquared(za) + modulusSquared(zm)),
      13,
    );
    expect(a.plots[0]!.id).toBe("response");
    expect(a.inputParameters).not.toBeNull();
    expect(a.physicsConvention).toBeDefined();
  });
  it("continuous finite-stack field joins actual external reflection / transmission", () => {
    const s = buildSnapshot("bandgap", initial.bandgap, 1),
      local = s.fields[0]!;
    const r = s.complex.S11!,
      t = s.complex.S21!;
    expect(local.amplitudes[0]!.re).toBeCloseTo(1 + r.re, 11);
    expect(local.amplitudes[0]!.im).toBeCloseTo(r.im, 11);
    expect(local.amplitudes.at(-1)!.re).toBeCloseTo(t.re, 11);
    expect(local.amplitudes.at(-1)!.im).toBeCloseTo(t.im, 11);
  });
  it("Markov delay violation is explicitly visible without fabricating GSE scattering", () => {
    const s = buildSnapshot(
      "gse",
      { ...initial.gse, kappa: 25, spacing: 100, velocity: 50 },
      7,
    );
    expect(s.warnings.some((x) => x[0].includes("MARKOV_DELAY"))).toBe(true);
    expect(s.complex.FR).toBeDefined();
    expect(s.raw).toHaveProperty("scattering", null);
  });
  it("spatial grids resolve phase at the extreme guide and layer settings", () => {
    const wg = buildSnapshot(
      "waveguide",
      {
        ...presetParameters("waveguide", 0),
        length: 300,
        velocity: 50,
        frequency: 5.4,
      },
      8,
    );
    const f = wg.fields[0]!,
      phase = (TAU * 5.4e9 * 0.3) / 50e6;
    expect(phase / (f.positions.length - 1)).toBeLessThanOrEqual(TAU / 16);
    const bg = buildSnapshot(
      "bandgap",
      {
        ...initial.bandgap,
        frequency: 8.5,
        period: 30,
        ratio: 0.9,
        zA: 20,
        velocity: 50,
      },
      9,
    );
    expect(bg.fields[0]!.positions.length).toBeGreaterThan(1000);
    expect(bg.balanceResidual).toBeCloseTo(0, 10);
  });
  it("long-time trajectories adapt density and playback, and reject temporal aliasing instead of inventing a path", () => {
    const s = buildSnapshot(
      "yig",
      { ...initial.yig, preset: 0, field: 100, gamma: 20, duration: 60 },
      8,
    );
    expect(s.timeline.length).toBeGreaterThan(801);
    expect(s.playbackDurationSeconds).toBeGreaterThan(10);
    const dt = s.timeline[1]!.time - s.timeline[0]!.time;
    expect(TAU * 20e9 * 0.1 * dt).toBeLessThanOrEqual(TAU / 16 + 1e-12);
    expect(() =>
      buildSnapshot(
        "yig",
        { ...initial.yig, preset: 0, field: 400, gamma: 35, duration: 200 },
        9,
      ),
    ).toThrow(/256/);
  });
  it("CSV has all genuine points and explicit model, revision and units", () => {
    const s = buildSnapshot("gse", initial.gse, 123),
      csv = snapshotCsv(s);
    expect(csv.split("\r\n")).toHaveLength(811);
    expect(csv).toContain('"123"');
    expect(csv).toContain('"Phase φ / °"');
    expect(csv).not.toContain("undefined");
  });
});
