import { expect } from "vitest";
import type { Complex } from "../core/complex.ts";
import type { CpaConfig } from "../models/cpa/model.ts";

export const base: CpaConfig = {
  frequencyUnit: "rad/s",
  omega0: 10,
  omega: 10,
  kappaExternal: 2,
  gammaInternal: 2,
  inputAmplitudeRatio: 1,
  relativePhase: 0,
  inputPower: 1,
  configRevision: 1,
};
export function near(
  actual: number,
  expected: number,
  absolute = 32 * Number.EPSILON,
  relative = 128 * Number.EPSILON,
) {
  expect(Number.isFinite(actual)).toBe(true);
  expect(Math.abs(actual - expected)).toBeLessThanOrEqual(
    absolute + relative * Math.max(Math.abs(actual), Math.abs(expected)),
  );
}
export function nearComplex(actual: Complex, expected: Complex) {
  near(actual.re, expected.re);
  near(actual.im, expected.im);
}
export function random(seed = 20261019) {
  let n = seed >>> 0;
  return () => {
    n = (Math.imul(n, 1664525) + 1013904223) >>> 0;
    return n / 2 ** 32;
  };
}
