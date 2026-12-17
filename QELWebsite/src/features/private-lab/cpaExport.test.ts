import { expect, it } from "vitest";
import { calculateCpa, INITIAL } from "../research-experience/state";
import { parameterScan, scanCsv } from "./cpaExport";
it("phase scan has 401 solver results, correct CPA limits and preserves current revision", () => {
  const state = calculateCpa({ ...INITIAL, revision: 29 });
  const scan = parameterScan(state, "relativePhase");
  expect(scan.points).toHaveLength(401);
  expect(scan.points[0]!.result.absorptionFraction).toBeCloseTo(1, 12);
  expect(scan.points[200]!.result.absorptionFraction).toBeCloseTo(0, 12);
  expect(scan.points[400]!.result.absorptionFraction).toBeCloseTo(1, 12);
  expect(scan.points.every((p) => p.result.configRevision === 29)).toBe(true);
  expect(state.result.config.relativePhase).toBe(0);
});
it.each(["relativePhase", "inputAmplitudeRatio", "gammaInternal"] as const)(
  "exports reproducible %s values with explicit units and revisions",
  (axis) => {
    const state = calculateCpa({ ...INITIAL, revision: 7 });
    const scan = parameterScan(state, axis);
    const rows = scanCsv(scan).split("\r\n");
    expect(rows).toHaveLength(402);
    expect(rows[0]).toContain("parameter_unit");
    const row = rows[1]!.split(",");
    expect(Number(row[2])).toBe(7);
    expect(Number(row[5])).toBe(scan.points[0]!.value);
    expect(Number(row[6])).toBe(scan.points[0]!.result.absorptionFraction);
    expect(Number(row[7]) + Number(row[8]) + Number(row[6])).toBeCloseTo(1, 12);
  },
);
it("frequency CSV retains all 801 SI frequency samples", () => {
  const csv = scanCsv(calculateCpa(INITIAL).scan).split("\r\n");
  expect(csv).toHaveLength(802);
  expect(csv[1]).toContain("omega,rad/s,");
});
