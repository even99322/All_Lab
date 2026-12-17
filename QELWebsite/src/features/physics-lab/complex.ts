export type Complex = { re: number; im: number };
export const c = (re: number, im = 0): Complex => ({ re, im });
export const add = (a: Complex, b: Complex) => c(a.re + b.re, a.im + b.im);
export const sub = (a: Complex, b: Complex) => c(a.re - b.re, a.im - b.im);
export const scale = (a: Complex, s: number) => c(a.re * s, a.im * s);
export const mul = (a: Complex, b: Complex) =>
  c(a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re);
export const conj = (a: Complex) => c(a.re, -a.im);
export const abs2 = (a: Complex) => a.re * a.re + a.im * a.im;
export function div(a: Complex, b: Complex): Complex {
  const s = Math.max(Math.abs(b.re), Math.abs(b.im));
  if (s === 0) throw new RangeError("Undefined complex division");
  const br = b.re / s,
    bi = b.im / s,
    n = br * br + bi * bi;
  return c(
    ((a.re / s) * br + (a.im / s) * bi) / n,
    ((a.im / s) * br - (a.re / s) * bi) / n,
  );
}
export const phase = (v: number) => c(Math.cos(v), Math.sin(v));
export const expMinusI = (z: Complex, t: number) =>
  scale(phase(-z.re * t), Math.exp(z.im * t));
export function sqrt(z: Complex): Complex {
  if (z.re === 0 && z.im === 0) return c(0);
  const radius = Math.hypot(z.re, z.im);
  if (z.re >= 0) {
    const re = Math.sqrt((radius + z.re) / 2);
    return c(re, z.im / (2 * re));
  }
  const im = (z.im < 0 ? -1 : 1) * Math.sqrt((radius - z.re) / 2);
  return c(z.im / (2 * im), im);
}
export function nonnegative(...values: number[]) {
  if (values.some((v) => !Number.isFinite(v) || v < 0))
    throw new RangeError("Expected finite nonnegative parameters");
}
