// @vitest-environment node
import { it, expect } from "vitest";
import { solveCpa } from "../models/cpa/solver.ts";
import { cpaVisualization } from "../adapters/visualization.ts";
import { matchesRevision } from "../core/types.ts";
import { base } from "./helpers.ts";

it("returns deterministic results without shared mutable state", () => {
  expect(solveCpa(base)).toEqual(solveCpa({ ...base }));
  const a = solveCpa(base),
    b = solveCpa({ ...base, omega: 11, configRevision: 2 });
  expect(a.config.omega).toBe(10);
  expect(a.configRevision).toBe(1);
  expect(b.configRevision).toBe(2);
  expect(matchesRevision(a, b)).toBe(false);
});
it("copies caller configuration before freezing snapshot", () => {
  const config = { ...base };
  const r = solveCpa(config);
  config.omega = 17;
  expect(r.config.omega).toBe(10);
  expect(Object.isFrozen(config)).toBe(false);
  expect(Object.isFrozen(r.scatteringMatrix[0][0])).toBe(true);
  expect(() => Object.assign(r.incidentAmplitudes[0], { re: 999 })).toThrow();
});
it("uses one revision for chart, waves, absorption and theory", () => {
  const r = solveCpa(base),
    v = cpaVisualization(r, r);
  expect(v.physics).toBe(r);
  expect(v.waves.outgoing).toBe(r.outgoingAmplitudes);
  expect(v.theory.configRevision).toBe(r.configRevision);
  expect(v.theory.modelRevision).toBe(r.modelRevision);
  expect(v.resonatorAmplitude).toBe(r.resonatorAmplitude);
  expect(v.portOutputLabels).toEqual(["Port 1 Output", "Port 2 Output"]);
});
it("rejects stale configuration and model revisions", () => {
  const r = solveCpa(base);
  for (const patch of [
    { configRevision: 9 },
    { modelId: "different" },
    { modelRevision: "2.0.0" },
  ])
    expect(() => cpaVisualization(r, { ...r, ...patch })).toThrow(/Stale/);
});
it("keeps illustrative speed/gain out of physical values", () => {
  const r = solveCpa(base),
    before = JSON.stringify(r);
  const a = cpaVisualization(r, r),
    b = cpaVisualization(r, r, {
      amplitudeDisplayGain: 100,
      displayAngularVelocityRadPerSecond: 0,
    });
  expect(a.physics).toBe(b.physics);
  expect(JSON.stringify(r)).toBe(before);
  expect(b.timeBasis.transientDynamicsSolved).toBe(false);
  expect(b.portReferencePlanes.every((p) => p.positionMetres === null)).toBe(
    true,
  );
  expect(b.visualizationOnly.timeMapping).toContain("illustrative");
  expect(Object.isFrozen(b.visualizationOnly)).toBe(true);
});
it("gives no defined phase to the zero CPA outputs", () => {
  const r = solveCpa(base);
  expect(cpaVisualization(r, r).waves.outgoingPhases).toEqual([null, null]);
});
it("validates display metadata without solving another model", () => {
  const r = solveCpa(base);
  expect(() =>
    cpaVisualization(r, r, {
      amplitudeDisplayGain: 0,
      displayAngularVelocityRadPerSecond: 1,
    }),
  ).toThrow();
  expect(() =>
    cpaVisualization(r, r, {
      amplitudeDisplayGain: 1,
      displayAngularVelocityRadPerSecond: Infinity,
    }),
  ).toThrow();
});
