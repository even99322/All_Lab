import { describe, it, expect } from "vitest";
import { openingCopyVisibility, openingFit } from "./framing";

describe("opening title clearance", () => {
  it("follows the title's scroll fade and is gone at every later stage", () => {
    expect(openingCopyVisibility(0)).toBe(1);
    expect(openingCopyVisibility(0.045)).toBe(1);
    expect(openingCopyVisibility(0.0825)).toBeCloseTo(0.5, 10);
    expect(openingCopyVisibility(0.12)).toBe(0);
    for (const progress of [0.18, 0.37, 0.56, 0.78, 1, 1.24])
      expect(openingCopyVisibility(progress)).toBe(0);
    expect(openingCopyVisibility(NaN)).toBe(1);
  });

  it("leaves a model that already clears the title untouched", () => {
    expect(openingFit(0.45, 0.9, 0.58, 0.4)).toEqual({ scale: 1, shift: 0 });
    expect(openingFit(0.1, 0.9, 0.58, 0)).toEqual({ scale: 1, shift: 0 });
  });

  it("moves and, when needed, shrinks the overview into the free area", () => {
    for (const [minX, maxX, reserve] of [
      [0.12, 0.84, 0.42],
      [0.2, 0.86, 0.36],
      [0.3, 0.6, 0.4],
    ] as const) {
      const fit = openingFit(minX, maxX, 0.58, reserve);
      const left = 0.58 + (minX - 0.58) * fit.scale + fit.shift;
      const right = 0.58 + (maxX - 0.58) * fit.scale + fit.shift;
      expect(fit.scale).toBeLessThanOrEqual(1);
      expect(left).toBeGreaterThanOrEqual(reserve + 0.03 - 1e-9);
      expect(right).toBeLessThanOrEqual(0.93 + 1e-9);
    }
  });

  it("never shrinks below the readable limit or acts on invalid input", () => {
    expect(openingFit(-1, 2, 0.5, 0.4).scale).toBe(0.6);
    expect(openingFit(0.1, 0.9, 0.5, 0.7)).toEqual({ scale: 1, shift: 0 });
    expect(openingFit(NaN, 0.9, 0.5, 0.4)).toEqual({ scale: 1, shift: 0 });
  });
});
