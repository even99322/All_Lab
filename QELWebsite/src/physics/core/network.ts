import {
  complex as c,
  add,
  subtract as sub,
  multiply as mul,
  divide as div,
  magnitude,
  modulusSquared as abs2,
  type Complex,
} from "./complex.ts";
import {
  matrixMultiply,
  matrixVector,
  hermitianTranspose,
  type Matrix2,
  type Vector2,
} from "./matrix.ts";
import { finite, PhysicsInputError, PhysicsNumericalError } from "./errors.ts";
export const ZERO = c(0),
  ONE = c(1);
export const THROUGH: Matrix2 = [
  [ZERO, ONE],
  [ONE, ZERO],
];
export const IDENTITY: Matrix2 = [
  [ONE, ZERO],
  [ZERO, ONE],
];
export function nonnegative(x: number, name: string) {
  finite(x, name);
  if (x < 0) throw new PhysicsInputError(`${name} must be nonnegative`);
  return x;
}
export function positive(x: number, name: string) {
  nonnegative(x, name);
  if (x === 0) throw new PhysicsInputError(`${name} must be positive`);
  return x;
}
export function revision(x: number) {
  if (!Number.isSafeInteger(x) || x < 0)
    throw new PhysicsInputError("Invalid configRevision");
}
export function checkMatrix(m: Matrix2) {
  if (m?.length !== 2 || m.some((row) => row?.length !== 2))
    throw new PhysicsInputError("Expected 2x2 matrix");
  for (const z of m.flat()) {
    finite(z?.re, "matrix real");
    finite(z?.im, "matrix imag");
  }
}
export function mat(a: readonly (readonly Complex[])[]): Matrix2 {
  return a as Matrix2;
}
export const product = (a: Matrix2, b: Matrix2) => mat(matrixMultiply(a, b));
/** Redheffer cascade A then B; all external waves use the same real impedance. */
export function cascade(a: Matrix2, b: Matrix2): Matrix2 {
  const d = sub(ONE, mul(a[1][1], b[0][0]));
  if (magnitude(d) === 0) {
    if ([a[0][1], a[1][0], b[0][1], b[1][0]].every((z) => magnitude(z) === 0))
      return [
        [a[0][0], ZERO],
        [ZERO, b[1][1]],
      ];
    throw new PhysicsNumericalError(
      "Singular feedback: no unique driven solution",
    );
  }
  return [
    [
      add(a[0][0], div(mul(mul(a[0][1], b[0][0]), a[1][0]), d)),
      div(mul(a[0][1], b[0][1]), d),
    ],
    [
      div(mul(b[1][0], a[1][0]), d),
      add(b[1][1], div(mul(mul(b[1][0], a[1][1]), b[0][1]), d)),
    ],
  ];
}
export function cascadeAll(parts: readonly Matrix2[]) {
  return parts.reduce(cascade, THROUGH);
}
/** Interface travelling waves. Null means an isolated nonunique closed cavity, never epsilon loss. */
export function interfaceWaves(parts: readonly Matrix2[], input: Vector2) {
  const prefix: Matrix2[] = [THROUGH],
    suffix: Matrix2[] = Array(parts.length + 1);
  suffix[parts.length] = THROUGH;
  for (const p of parts) prefix.push(cascade(prefix.at(-1)!, p));
  for (let i = parts.length - 1; i >= 0; i--)
    suffix[i] = cascade(parts[i]!, suffix[i + 1]!);
  return prefix.map((p, i) => {
    const s = suffix[i]!,
      d = sub(ONE, mul(p[1][1], s[0][0]));
    if (magnitude(d) === 0) return null;
    const forward = div(
      add(mul(p[1][0], input[0]), mul(mul(p[1][1], s[0][1]), input[1])),
      d,
    );
    const backward = add(mul(s[0][0], forward), mul(s[0][1], input[1]));
    return { forward, backward, netPower: abs2(forward) - abs2(backward) };
  });
}
export function solve2(a: Matrix2, b: Vector2): Vector2 {
  checkMatrix(a);
  b.forEach((z) => {
    finite(z.re, "rhs");
    finite(z.im, "rhs");
  });
  let [r0, r1] = a.map((r) => [...r]) as [Complex[], Complex[]];
  let [b0, b1] = b;
  if (magnitude(r1[0]!) > magnitude(r0[0]!)) {
    [r0, r1] = [r1, r0];
    [b0, b1] = [b1, b0];
  }
  const factor = div(r1[0]!, r0[0]!);
  const pivot = sub(r1[1]!, mul(factor, r0[1]!));
  const x1 = div(sub(b1, mul(factor, b0)), pivot);
  return [div(sub(b0, mul(r0[1]!, x1)), r0[0]!), x1];
}
export function hermitianPsd(m: Matrix2) {
  checkMatrix(m);
  if (m[0][0].re < 0 || m[1][1].re < 0)
    throw new PhysicsInputError(
      "Dissipation must be Hermitian positive semidefinite",
    );
  const norm = Math.max(...m.flat().map(magnitude));
  if (norm === 0) return;
  const n = m.map((row) =>
    row.map((z) => div(z, c(norm))),
  ) as unknown as Matrix2;
  const tol = 64 * Number.EPSILON;
  // Relative, dimensionless tests; a zero diagonal requires an exactly zero offdiagonal.
  const bound = Math.sqrt(n[0][0].re) * Math.sqrt(n[1][1].re);
  if (
    Math.abs(n[0][0].im) > tol ||
    Math.abs(n[1][1].im) > tol ||
    n[0][0].re < 0 ||
    n[1][1].re < 0 ||
    magnitude(sub(n[0][1], c(n[1][0].re, -n[1][0].im))) > tol ||
    magnitude(n[0][1]) > bound * (1 + tol)
  )
    throw new PhysicsInputError(
      "Dissipation must be Hermitian positive semidefinite",
    );
}
export const gram = (m: Matrix2) =>
  mat(matrixMultiply(hermitianTranspose(m), m));
export const apply = (m: Matrix2, v: Vector2) =>
  matrixVector(m, v) as unknown as Vector2;
