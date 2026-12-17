import { describe, it, expect } from "vitest";
import { backEmf } from "./backEmf";
describe("Conditional self-induction calculation", () => {
  it("converts mH, mA and ms consistently: 100 mH, 100 mA, 0.1 ms gives 100 V and 0.5 mJ", () => {
    expect(
      backEmf({ inductanceMh: 100, initialCurrentMa: 100, fallTimeMs: 0.1 }),
    ).toEqual({ voltageV: 100, energyMj: 0.5 });
  });
  it("uses actual change time instead of the 30 V source setting or UI repeat interval", () => {
    const voltage = (fallTimeMs: number) =>
      backEmf({ inductanceMh: 100, initialCurrentMa: 100, fallTimeMs })!
        .voltageV;
    expect([1000, 10, 1, 0.1, 0.01].map(voltage)).toEqual([
      0.01, 1, 10, 100, 1000,
    ]);
  });
  it("scales voltage linearly and magnetic energy quadratically with current", () => {
    const actualCourse = backEmf({
      inductanceMh: 100,
      initialCurrentMa: 140.33,
      fallTimeMs: 0.1,
    })!;
    expect(actualCourse.voltageV).toBeCloseTo(140.33, 8);
    expect(actualCourse.energyMj).toBeCloseTo(0.984625445, 8);
  });
  it("keeps stored energy independent of the selected fall time", () => {
    expect(
      backEmf({ inductanceMh: 100, initialCurrentMa: 100, fallTimeMs: 0.01 })!
        .energyMj,
    ).toBe(0.5);
  });
  it.each([0, -1, NaN, Infinity])(
    "does not turn invalid fall time %s into a finite voltage",
    (fallTimeMs) => {
      expect(
        backEmf({ inductanceMh: 100, initialCurrentMa: 100, fallTimeMs }),
      ).toBeNull();
    },
  );
  it("rejects invalid inductance/current and handles a zero current change", () => {
    expect(
      backEmf({ inductanceMh: -100, initialCurrentMa: 100, fallTimeMs: 1 }),
    ).toBeNull();
    expect(
      backEmf({ inductanceMh: 100, initialCurrentMa: -1, fallTimeMs: 1 }),
    ).toBeNull();
    expect(
      backEmf({ inductanceMh: 100, initialCurrentMa: 0, fallTimeMs: 1 }),
    ).toEqual({ voltageV: 0, energyMj: 0 });
  });
});
