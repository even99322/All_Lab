import {
  add,
  complex,
  conjugate,
  divide,
  magnitude,
  modulusSquared,
  multiply,
  scale,
  subtract,
  type Complex,
} from "./complex.ts";
import {
  PhysicsInputError,
  PhysicsNumericalError,
  representable,
} from "./errors.ts";

export type ComplexMatrix = readonly (readonly Complex[])[];
export type Vector2 = readonly [Complex, Complex];
export type Matrix2 = readonly [Vector2, Vector2];

function dimensions(a: ComplexMatrix): readonly [number, number] {
  const columns = a[0]?.length;
  if (!columns || a.some((row) => row.length !== columns))
    throw new PhysicsInputError("Expected a nonempty rectangular matrix");
  for (const row of a)
    for (const z of row) {
      representable(z.re, "matrix real component");
      representable(z.im, "matrix imaginary component");
    }
  return [a.length, columns];
}
export function matrixVector(
  a: ComplexMatrix,
  v: readonly Complex[],
): Complex[] {
  const [, columns] = dimensions(a);
  if (v.length !== columns)
    throw new PhysicsInputError("Matrix/vector dimensions differ");
  return a.map((row) =>
    row.reduce((sum, z, j) => add(sum, multiply(z, v[j]!)), complex(0)),
  );
}
export function hermitianTranspose(a: ComplexMatrix): Complex[][] {
  const [rows, columns] = dimensions(a);
  return Array.from({ length: columns }, (_, j) =>
    Array.from({ length: rows }, (_, i) => conjugate(a[i]![j]!)),
  );
}
export function matrixMultiply(
  a: ComplexMatrix,
  b: ComplexMatrix,
): Complex[][] {
  const [, ca] = dimensions(a),
    [rb, cb] = dimensions(b);
  if (ca !== rb) throw new PhysicsInputError("Matrix dimensions differ");
  return a.map((row) =>
    Array.from({ length: cb }, (_, j) =>
      row.reduce((sum, z, k) => add(sum, multiply(z, b[k]![j]!)), complex(0)),
    ),
  );
}
export const determinant2 = (m: Matrix2) =>
  subtract(multiply(m[0][0], m[1][1]), multiply(m[0][1], m[1][0]));
export const vectorPower = (v: readonly Complex[]) =>
  representable(
    v.reduce((sum, z) => sum + modulusSquared(z), 0),
    "vector power",
  );

/** General 2x2 SVD magnitudes, not |eigenvalues| (also valid for nonnormal S).
 * Scale before S†S; obtain small σ from |det S|/σmax to avoid subtractive loss. */
export function singularValues2(m: Matrix2): readonly [number, number] {
  const shape = dimensions(m);
  if (shape[0] !== 2 || shape[1] !== 2)
    throw new PhysicsInputError("SVD expects a 2x2 matrix");
  const max = Math.max(
    ...m.flat().flatMap((z) => [Math.abs(z.re), Math.abs(z.im)]),
  );
  if (max === 0) return [0, 0];
  // Division (rather than reciprocal) also handles subnormal max.
  const n = m.map((row) =>
    row.map((z) => divide(z, complex(max))),
  ) as unknown as Matrix2;
  if (
    m.some((row, i) =>
      row.some(
        (z, j) =>
          (z.re !== 0 && n[i]![j]!.re === 0) ||
          (z.im !== 0 && n[i]![j]!.im === 0),
      ),
    )
  )
    throw new PhysicsNumericalError(
      "Matrix dynamic range exceeds normalized Float64 range",
    );
  const aa = modulusSquared(n[0][0]) + modulusSquared(n[1][0]);
  const bb = modulusSquared(n[0][1]) + modulusSquared(n[1][1]);
  const ab = add(
    multiply(conjugate(n[0][0]), n[0][1]),
    multiply(conjugate(n[1][0]), n[1][1]),
  );
  const largest = Math.sqrt(
    (aa + bb + Math.hypot(aa - bb, 2 * magnitude(ab))) / 2,
  );
  return [
    representable(
      max * (magnitude(determinant2(n)) / largest),
      "small singular value",
    ),
    representable(max * largest, "large singular value"),
  ];
}

export function scaledMatrix(m: Matrix2, factor: number): Matrix2 {
  return [
    [scale(m[0][0], factor), scale(m[0][1], factor)],
    [scale(m[1][0], factor), scale(m[1][1], factor)],
  ];
}
