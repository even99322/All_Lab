import { describe, it, expect } from "vitest";
import {
  unwrapDegrees,
  wrapDegrees,
  derivativeDelay,
  createTrace,
  traceSamples,
  traceData,
  pathDelay,
} from "./vnaTraceData";
import { initialVna, vnaReducer, requiredCalStandards } from "./state";
import { initialZnaUi, operateZna, activeZnaTrace } from "./znaControls";
import type { ZnaUi } from "./znaControls";
import type { VnaState } from "./state";
const delays = { 1: 0, 2: 0, 3: 0, 4: 0 };
function operate(
  ids: string[],
  ui: ZnaUi = { ...initialZnaUi, power: true },
  s: VnaState = { ...initialVna },
) {
  for (const id of ids) {
    const r = operateZna(ui, s, id);
    ui = r.ui;
    for (const a of r.actions) s = vnaReducer(s, a);
  }
  return { ui, s };
}
describe("complex trace and delay mathematics", () => {
  it("unwraps ±180 crossings without deleting physical phase rotation", () => {
    expect(unwrapDegrees([170, -170, -150, -130])).toEqual([
      170, 190, 210, 230,
    ]);
    expect(unwrapDegrees([-170, 170, 150])).toEqual([-170, -190, -210]);
    expect(wrapDegrees(540)).toBe(-180);
  });
  it("uses GHz and ns consistently for a known linear phase", () => {
    const f = [5, 5.1, 5.2, 5.3],
      phase = f.map((f) => -360 * f * 1.25);
    for (const delay of derivativeDelay(f, phase))
      expect(delay).toBeCloseTo(1.25, 10);
  });
  it("adds transmission port delays and doubles reflection port delay", () => {
    expect(pathDelay("S21", { 1: 0.2, 2: 0.3 })).toBe(0.5);
    expect(pathDelay("S11", { 1: 0.2, 2: 0.3 })).toBe(0.4);
    expect(pathDelay("S22", { 1: 0.2, 2: 0.3 })).toBe(0.6);
  });
  it("all formats come from the same complex magnitude/phase", () => {
    for (const parameter of ["S11", "S21", "S12", "S22"] as const) {
      const data = traceSamples(
        createTrace(1, parameter),
        initialVna,
        0,
        delays,
      );
      for (const p of data) {
        expect(20 * Math.log10(Math.hypot(p.re, p.im))).toBeCloseTo(p.db, 10);
        expect(
          wrapDegrees((Math.atan2(p.im, p.re) * 180) / Math.PI - p.phase),
        ).toBeCloseTo(0, 9);
        expect(p.phaseDelay).toBeCloseTo(-p.unwrapped / (360 * p.f), 10);
      }
    }
  });
  it("shows multiple phase wraps and a continuous unwrapped trace", () => {
    const data = traceSamples(createTrace(1), initialVna, 0, delays);
    expect(
      data.some(
        (p, i) => i > 0 && Math.abs(p.phase - data[i - 1]!.phase) > 300,
      ),
    ).toBe(true);
    expect(
      data.every(
        (p, i) =>
          i === 0 || Math.abs(p.unwrapped - data[i - 1]!.unwrapped) < 180,
      ),
    ).toBe(true);
    expect(
      Math.abs(data.at(-1)!.unwrapped - data[0]!.unwrapped),
    ).toBeGreaterThan(360);
  });
  it("applies positive electrical delay with the correct reflection factor", () => {
    for (const parameter of ["S11", "S21"] as const) {
      const t = createTrace(1, parameter),
        base = traceSamples(t, initialVna, 0, delays),
        after = traceSamples(t, initialVna, 0, { ...delays, 1: 0.01 });
      for (let i = 0; i < base.length; i++)
        expect(wrapDegrees(after[i]!.phase - base[i]!.phase)).toBeCloseTo(
          360 * base[i]!.f * 0.01 * (parameter === "S11" ? 2 : 1),
          8,
        );
    }
  });
  it("constant phase offset changes phase but preserves group delay", () => {
    const t = createTrace(1),
      base = traceSamples(t, initialVna, 0, delays),
      after = traceSamples({ ...t, phaseOffset: 20 }, initialVna, 0, delays);
    for (let i = 0; i < base.length; i++)
      expect(after[i]!.groupDelay).toBeCloseTo(base[i]!.groupDelay, 8);
  });
  it("flags phase sample ambiguity and resolves it with denser points", () => {
    const t = createTrace(1, "S11"),
      c = { ...initialVna, start: 4, stop: 8 };
    expect(traceSamples(t, c, 0, { ...delays, 1: 20 })[0]!.aliased).toBe(true);
    expect(
      traceSamples(t, { ...c, points: 1601 }, 0, { ...delays, 1: 20 })[0]!
        .aliased,
    ).toBe(false);
  });
});
describe("independent multi-trace operations", () => {
  it("changes only the selected trace's parameter, format and phase offset", () => {
    const r = operate([
      "trace-select-2",
      "S22",
      "Unwrap Phase",
      "Phase Offset",
      "2",
      "0",
      "↵",
    ]);
    expect(r.ui.traces[0]).toMatchObject({
      parameter: "S21",
      format: "log",
      phaseOffset: 0,
    });
    expect(r.ui.traces[1]).toMatchObject({
      parameter: "S22",
      format: "unwrap",
      phaseOffset: 20,
    });
  });
  it("edits an inactive row without switching the active trace", () => {
    const r = operate(["trace-format-2:polar", "trace-param-2:S22"]);
    expect(r.ui.activeTrace).toBe(1);
    expect(r.s.format).toBe("log");
    expect(r.ui.traces[1]).toMatchObject({ format: "polar", parameter: "S22" });
  });
  it("uses stable IDs after deletion and limits the overlay to eight", () => {
    const r = operate(["Add Trace", "Delete Trace", "Add Trace"]);
    expect(r.ui.traces.map((t) => t.id)).toEqual([1, 2, 4]);
    const full = operate(Array(12).fill("Add Trace"));
    expect(full.ui.traces).toHaveLength(8);
    expect(full.ui.info).toBe("traceCap");
  });
  it("can hide traces but retains the final trace instead of an empty state", () => {
    const r = operate(["trace-toggle-2", "Delete Trace", "Delete Trace"]);
    expect(r.ui.traces).toHaveLength(1);
    expect(r.ui.traces[0]?.visible).toBe(false);
    expect(r.ui.info).toBe("lastTrace");
  });
  it("keeps a per-trace memory snapshot through future definition/correction changes", () => {
    const r = operate(["Enable RF (demo)", "Single", "Data → Memory"]);
    const memory = traceData(
      activeZnaTrace(r.ui),
      r.s,
      r.ui.portDelays,
      r.ui.delayEnabled,
      true,
    );
    const changed = operate(
      ["S11", "Port Delay", "1", "↵", "Single"],
      r.ui,
      r.s,
    );
    expect(
      traceData(
        activeZnaTrace(changed.ui),
        changed.s,
        changed.ui.portDelays,
        changed.ui.delayEnabled,
        true,
      ),
    ).toEqual(memory);
    expect(changed.ui.traces[1]!.memory).toBeNull();
  });
  it("rejects nonfinite or excessive delay without changing correction", () => {
    const r = operate(["Port Delay", "9", "9", "↵"]);
    expect(r.ui.portDelays).toEqual(delays);
    expect(r.ui.info).toBe("delayBounds");
  });
});
describe("calibration setup and virtual standards", () => {
  it("requires only the chosen OSM port's three standards", () => {
    let s = vnaReducer(initialVna, {
      type: "calSetup",
      method: "osm",
      ports: [3],
    });
    expect(requiredCalStandards(s)).toEqual([
      "P3 Open",
      "P3 Short",
      "P3 Match",
    ]);
    s = vnaReducer(s, { type: "rf" });
    s = vnaReducer(s, { type: "cal", value: "P1 Open" });
    expect(s.standards).toEqual([]);
    for (const value of requiredCalStandards(s))
      s = vnaReducer(s, { type: "cal", value });
    expect(vnaReducer(s, { type: "applyCal" }).calibrated).toBe(true);
  });
  it("TRL needs Through, both Reflects and Line", () => {
    const s = vnaReducer(initialVna, {
      type: "calSetup",
      method: "trl",
      ports: [1, 4],
    });
    expect(requiredCalStandards(s)).toEqual([
      "Through",
      "P1 Reflect",
      "P4 Reflect",
      "Line",
    ]);
    expect(vnaReducer(s, { type: "applyCal" }).calibrated).toBe(false);
  });
  it("four-port TOSM covers twelve one-port standards and six through pairs", () => {
    const s = vnaReducer(initialVna, {
      type: "calSetup",
      method: "tosm",
      ports: [1, 2, 3, 4],
    });
    expect(requiredCalStandards(s)).toHaveLength(18);
    expect(new Set(requiredCalStandards(s)).size).toBe(18);
  });
  it("rejects invalid port/type combinations", () => {
    for (const action of [
      { method: "trl" as const, ports: [1] },
      { method: "osm" as const, ports: [1, 2] },
      { method: "tosm" as const, ports: [1, 5] },
    ])
      expect(
        vnaReducer(initialVna, { type: "calSetup", ...action }).calibration,
      ).toEqual(initialVna.calibration);
  });
  it("cannot enable correction before completion and invalidates it after sweep changes", () => {
    expect(
      vnaReducer(initialVna, { type: "correction", value: true }).calibration
        .correction,
    ).toBe(false);
    let s = vnaReducer(initialVna, { type: "rf" });
    for (const value of requiredCalStandards(s))
      s = vnaReducer(s, { type: "cal", value });
    s = vnaReducer(s, { type: "applyCal" });
    expect(s.calibration.correction).toBe(true);
    s = vnaReducer(s, { type: "setting", key: "points", value: 401 });
    expect(s).toMatchObject({
      calibrated: false,
      standards: [],
      calibration: { correction: false },
    });
  });
});
