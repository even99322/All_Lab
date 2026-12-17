// Reuse the existing framework-free algebra; add checked numerical boundaries.
import * as legacy from "../../features/physics-lab/complex.ts";
import { PhysicsNumericalError, representable } from "./errors.ts";

export type Complex = Readonly<legacy.Complex>;
export const complex = (re: number, im = 0): Complex =>
  legacy.c(
    representable(re === 0 ? 0 : re, "real component"),
    representable(im === 0 ? 0 : im, "imaginary component"),
  );
export const add = (a: Complex, b: Complex): Complex => {
  const z = legacy.add(a, b);
  return complex(z.re, z.im);
};
export const subtract = (a: Complex, b: Complex): Complex => {
  const z = legacy.sub(a, b);
  return complex(z.re, z.im);
};
export const multiply = (a: Complex, b: Complex): Complex => {
  const z = legacy.mul(a, b);
  return complex(z.re, z.im);
};
export const scale = (a: Complex, factor: number): Complex => {
  const z = legacy.scale(a, factor);
  return complex(z.re, z.im);
};
export const conjugate = (z: Complex): Complex => {
  const value = legacy.conj(z);
  return complex(value.re, value.im);
};
export const magnitude = (z: Complex): number => Math.hypot(z.re, z.im);
export const modulusSquared = (z: Complex): number =>
  representable(legacy.abs2(z), "squared magnitude");
export const phasor = (angle: number): Complex => {
  const z = legacy.phase(angle);
  return complex(z.re, z.im);
};
export const argument = (z: Complex): number | null =>
  z.re === 0 && z.im === 0 ? null : Math.atan2(z.im, z.re);

export function divide(a: Complex, b: Complex): Complex {
  const s = Math.max(Math.abs(b.re), Math.abs(b.im));
  if (!Number.isFinite(s) || s === 0)
    throw new PhysicsNumericalError("Undefined complex division");
  const br = b.re / s,
    bi = b.im / s,
    n = br * br + bi * bi;
  // Weight before addition: (1e308+i1e308)/(1+i) must not overflow.
  const ar = a.re / s,
    ai = a.im / s;
  if (Number.isFinite(ar) && Number.isFinite(ai))
    return complex(
      ar * (br / n) + ai * (bi / n),
      ai * (br / n) - ar * (bi / n),
    );
  // A/s may overflow even though each final component is representable.
  return complex(
    (a.re * (br / n)) / s + (a.im * (bi / n)) / s,
    (a.im * (br / n)) / s - (a.re * (bi / n)) / s,
  );
}
