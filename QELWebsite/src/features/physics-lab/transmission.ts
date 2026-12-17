import {
  abs2,
  add,
  c,
  div,
  mul,
  nonnegative,
  phase,
  scale,
  type Complex,
} from "./complex";

/** Frequency offsets and displayed linewidths are in MHz. Rates in the equations
 * are 2π times these values (µs⁻¹); time convention exp(-iωt). */
export type Scatterer = { resonance: number; coupling: number; loss: number };
export type DipConfig = {
  mode: "single" | "double";
  first: Scatterer;
  second: Scatterer;
  distanceMm: number;
  velocity: number;
  carrierGHz: number;
  spanMHz: number;
};
export type Scattering = { t: Complex; rLeft: Complex; rRight: Complex };
export const defaultDip = (): DipConfig => ({
  mode: "single",
  first: { resonance: 0, coupling: 4, loss: 0.3 },
  second: { resonance: 3, coupling: 3, loss: 0.3 },
  distanceMm: 24,
  velocity: 1.8e8,
  carrierGHz: 5.01,
  spanMHz: 40,
});
export const DB_FLOOR = -60;
export const amplitudeDb = (z: Complex) =>
  Math.max(
    DB_FLOOR,
    20 * Math.log10(Math.max(Math.hypot(z.re, z.im), 10 ** (DB_FLOOR / 20))),
  );
export function centerScattering(
  frequency: number,
  center: Scatterer,
): { t: Complex; r: Complex } {
  nonnegative(center.coupling, center.loss);
  if (!Number.isFinite(frequency) || !Number.isFinite(center.resonance))
    throw new RangeError("Invalid frequency");
  if (center.coupling === 0) return { t: c(1), r: c(0) };
  const denominator = c(
    (center.coupling + center.loss) / 2,
    -(frequency - center.resonance),
  );
  // The common 2π conversion cancels in these amplitude ratios.
  return {
    t: div(c(center.loss / 2, -(frequency - center.resonance)), denominator),
    r: div(c(-center.coupling / 2), denominator),
  };
}
export function propagationPhase(frequency: number, config: DipConfig) {
  nonnegative(config.distanceMm);
  if (
    !Number.isFinite(config.velocity) ||
    config.velocity <= 0 ||
    config.carrierGHz <= 0
  )
    throw new RangeError("Invalid propagation parameters");
  return (
    (2 *
      Math.PI *
      (config.carrierGHz * 1e9 + frequency * 1e6) *
      (config.distanceMm / 1000)) /
    config.velocity
  );
}
export function scattering(frequency: number, config: DipConfig): Scattering {
  const one = centerScattering(frequency, config.first);
  if (config.mode === "single")
    return { t: one.t, rLeft: one.r, rRight: one.r };
  const two = centerScattering(frequency, config.second),
    z = phase(propagationPhase(frequency, config)),
    z2 = mul(z, z);
  // The exact zero-transmission limit removes a removable 0/0 at two resonant,
  // lossless reflectors. No artificial loss or epsilon is inserted.
  const perfectOne = abs2(one.t) === 0,
    perfectTwo = abs2(two.t) === 0;
  if (perfectOne && perfectTwo) return { t: c(0), rLeft: c(-1), rRight: c(-1) };
  if (config.first.coupling === 0)
    return { t: mul(two.t, z), rLeft: mul(two.r, z2), rRight: two.r };
  if (config.second.coupling === 0)
    return { t: mul(one.t, z), rLeft: one.r, rRight: mul(one.r, z2) };
  const k1 = config.first.coupling / 2,
    k2 = config.second.coupling / 2,
    a1 = config.first.loss / 2,
    a2 = config.second.loss / 2;
  const d1 = frequency - config.first.resonance,
    d2 = frequency - config.second.resonance;
  const phi = propagationPhase(frequency, config),
    sin2 = Math.sin(2 * phi),
    oneMinusCos = 2 * Math.sin(phi) ** 2;
  // Algebraic cancellation of D1 D2 - K1 K2 exp(2iφ), using 1-cos(2φ)=2sin²φ.
  // This retains narrow-cavity denominators that 1-r1*r2*exp(2iφ) can round to zero.
  const denominator = c(
    k1 * a2 + k2 * a1 + a1 * a2 - d1 * d2 + k1 * k2 * oneMinusCos,
    -((k1 + a1) * d2 + (k2 + a2) * d1) - k1 * k2 * sin2,
  );
  const common = c(k1 * a2 + k2 * a1, -(k1 * d2 + k2 * d1)),
    z2minusOne = c(-oneMinusCos, sin2);
  return {
    t: div(mul(mul(c(a1, -d1), c(a2, -d2)), z), denominator),
    rLeft: perfectOne
      ? c(-1)
      : scale(
          div(
            add(common, mul(scale(c(a1 - k1, -d1), k2), z2minusOne)),
            denominator,
          ),
          -1,
        ),
    rRight: perfectTwo
      ? c(-1)
      : scale(
          div(
            add(common, mul(scale(c(a2 - k2, -d2), k1), z2minusOne)),
            denominator,
          ),
          -1,
        ),
  };
}
export function powerBalance(s: Scattering) {
  return {
    transmitted: abs2(s.t),
    reflected: abs2(s.rLeft),
    absorbed: 1 - abs2(s.t) - abs2(s.rLeft),
  };
}
export function transmissionSpectrum(config: DipConfig, count = 801) {
  nonnegative(config.spanMHz);
  if (!config.spanMHz || !Number.isInteger(count) || count < 2 || count > 4001)
    throw new RangeError("Invalid spectrum sampling");
  // Include exact resonance positions so a zero-width transmission zero is not
  // silently skipped when it falls between uniform samples. Other narrow
  // interference features remain subject to the documented sampling limit.
  const offsets = new Set(
    Array.from(
      { length: count },
      (_, index) =>
        -config.spanMHz / 2 + (config.spanMHz * index) / (count - 1),
    ),
  );
  for (const center of [
    config.first,
    ...(config.mode === "double" ? [config.second] : []),
  ]) {
    if (Math.abs(center.resonance) <= config.spanMHz / 2)
      offsets.add(center.resonance);
  }
  return [...offsets]
    .sort((a, b) => a - b)
    .map((frequency) => ({
      x: config.carrierGHz + frequency / 1000,
      y: amplitudeDb(scattering(frequency, config).t),
    }));
}
/** Full S†S, including coherent two-sided input, for validation. */
export function scatteringGram(s: Scattering) {
  const conjugate = (z: Complex) => c(z.re, -z.im);
  return {
    left: abs2(s.rLeft) + abs2(s.t),
    right: abs2(s.rRight) + abs2(s.t),
    cross: add(mul(conjugate(s.rLeft), s.t), mul(conjugate(s.t), s.rRight)),
  };
}
