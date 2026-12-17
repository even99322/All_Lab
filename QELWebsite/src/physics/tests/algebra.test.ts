// @vitest-environment node
import { it, expect } from "vitest";
import {
  add,
  subtract,
  multiply,
  divide,
  conjugate,
  modulusSquared,
  complex,
  argument,
} from "../core/complex.ts";
import {
  matrixVector,
  matrixMultiply,
  hermitianTranspose,
  singularValues2,
  type Matrix2,
} from "../core/matrix.ts";
import {
  hzToRadPerSecond,
  radPerSecondToHz,
  ghzToRadPerSecond,
  mhzToRadPerSecond,
} from "../core/units.ts";
import { withinTolerance } from "../core/conventions.ts";
import { near, nearComplex } from "./helpers.ts";

it("preserves coherent complex algebra before magnitude", () => {
  const a = complex(1, 2),
    b = complex(3, -4);
  expect(add(a, b)).toEqual(complex(4, -2));
  expect(subtract(a, b)).toEqual(complex(-2, 6));
  expect(multiply(a, b)).toEqual(complex(11, 2));
  nearComplex(divide(a, b), complex(-0.2, 0.4));
  expect(conjugate(a)).toEqual(complex(1, -2));
  near(modulusSquared(a), 5);
  near(modulusSquared(add(a, complex(-1, -2))), 0);
});
it("handles a balanced large complex quotient without overflow", () => {
  nearComplex(divide(complex(1e308, 1e308), complex(1, 1)), complex(1e308, 0));
});
it("rescales before a quotient intermediate overflows", () => {
  nearComplex(
    divide(complex(1.5e308), complex(0.75, 0.75)),
    complex(1e308, -1e308),
  );
});
it("rejects undefined and nonrepresentable arithmetic", () => {
  expect(() => divide(complex(1), complex(0))).toThrow();
  expect(() => complex(Infinity)).toThrow();
  expect(() => modulusSquared(complex(1e308))).toThrow();
});
it("does not fabricate a phase for zero amplitude", () => {
  expect(argument(complex(0))).toBeNull();
  near(argument(complex(0, 1))!, Math.PI / 2);
});
it("computes Hermitian transpose and nonreal matrix products", () => {
  const m: Matrix2 = [
    [complex(1, 1), complex(2, -1)],
    [complex(0, 3), complex(-2)],
  ];
  expect(hermitianTranspose(m)).toEqual([
    [complex(1, -1), complex(0, -3)],
    [complex(2, 1), complex(-2)],
  ]);
  const r = matrixVector(m, [complex(1, -1), complex(0, 2)]);
  nearComplex(r[0]!, complex(4, 4));
  nearComplex(r[1]!, complex(3, -1));
  const gram = matrixMultiply(hermitianTranspose(m), m);
  near(gram[0]![0]!.re, 11);
  near(gram[1]![1]!.re, 9);
  nearComplex(gram[0]![1]!, complex(1, 3));
});
it("validates matrix dimensions", () => {
  expect(() => matrixVector([], [])).toThrow();
  expect(() =>
    matrixMultiply([[complex(1)]], [[complex(1)], [complex(2)]]),
  ).toThrow();
  expect(() => matrixVector([[complex(1)]], [])).toThrow();
  expect(() => hermitianTranspose([[complex(1)], []])).toThrow();
});
it("uses singular values rather than eigenvalues for nonnormal matrices", () => {
  const m: Matrix2 = [
    [complex(1), complex(4)],
    [complex(0), complex(1)],
  ];
  const [small, large] = singularValues2(m);
  near(small, Math.sqrt(5) - 2);
  near(large, Math.sqrt(5) + 2);
  expect(small).toBeLessThan(0.25);
  near(small * large, 1);
});
it("handles zero, rank-one and badly conditioned 2x2 singular values", () => {
  expect(
    singularValues2([
      [complex(0), complex(0)],
      [complex(0), complex(0)],
    ]),
  ).toEqual([0, 0]);
  const rank = singularValues2([
    [complex(1, 1), complex(2, 2)],
    [complex(0), complex(0)],
  ]);
  near(rank[0], 0);
  near(rank[1], Math.sqrt(10));
  const diagonal = singularValues2([
    [complex(1), complex(0)],
    [complex(0), complex(1e-150)],
  ]);
  near(diagonal[0] / 1e-150, 1);
  near(diagonal[1], 1);
});
it("rejects unresolved matrix dynamic range instead of reporting a false null", () => {
  expect(() =>
    singularValues2([
      [complex(1e300), complex(0)],
      [complex(0), complex(1e-300)],
    ]),
  ).toThrow(/dynamic range/);
});
it("converts Hz/MHz/GHz consistently without rate-factor confusion", () => {
  near(hzToRadPerSecond(1), 2 * Math.PI);
  near(radPerSecondToHz(ghzToRadPerSecond(5)), 5e9);
  near(mhzToRadPerSecond(2), hzToRadPerSecond(2e6));
  expect(() => hzToRadPerSecond(Infinity)).toThrow();
  expect(() => hzToRadPerSecond(Number.MAX_VALUE)).toThrow();
});
it("uses both absolute and relative finite error bounds", () => {
  expect(withinTolerance(1e-16, 0)).toBe(true);
  expect(withinTolerance(1e12 + 1e-3, 1e12)).toBe(true);
  expect(withinTolerance(1e-9, 0)).toBe(false);
  expect(withinTolerance(Infinity, Infinity)).toBe(false);
});
