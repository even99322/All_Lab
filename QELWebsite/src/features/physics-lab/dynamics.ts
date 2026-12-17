import {
  abs2,
  add,
  c,
  div,
  expMinusI,
  mul,
  nonnegative,
  scale,
  sqrt,
  sub,
  type Complex,
} from "./complex";
export type InitialState = "a" | "b" | "symmetric" | "antisymmetric";
export type DynamicsConfig = {
  detuning: number;
  coupling: number;
  lossA: number;
  lossB: number;
  initial: InitialState;
};
export type StateVector = { a: Complex; b: Complex };
export const defaultDynamics = (): DynamicsConfig => ({
  detuning: 0,
  coupling: 0.6,
  lossA: 0.08,
  lossB: 0.32,
  initial: "a",
});
export function initialVector(initial: InitialState): StateVector {
  return initial === "a"
    ? { a: c(1), b: c(0) }
    : initial === "b"
      ? { a: c(0), b: c(1) }
      : {
          a: c(Math.SQRT1_2),
          b: c(initial === "antisymmetric" ? -Math.SQRT1_2 : Math.SQRT1_2),
        };
}
function terms(config: DynamicsConfig) {
  nonnegative(config.coupling, config.lossA, config.lossB);
  if (!Number.isFinite(config.detuning))
    throw new RangeError("Invalid detuning");
  const mean = c(0, -(config.lossA + config.lossB) / 4),
    d = c(config.detuning / 2, -(config.lossA - config.lossB) / 4),
    q = sqrt(add(mul(d, d), c(config.coupling ** 2)));
  return { mean, d, q };
}
export function eigenvalues(config: DynamicsConfig) {
  const { mean, q } = terms(config);
  return { plus: add(mean, q), minus: sub(mean, q) };
}
/** Exact constant-coefficient 2×2 matrix exponential. Absolute time, no Euler
 * integration. The small-discriminant series also covers defective matrices. */
export function evolve(
  config: DynamicsConfig,
  time: number,
  initial = initialVector(config.initial),
): StateVector {
  nonnegative(time);
  const { mean, d, q } = terms(config),
    u = scale(q, time),
    u2 = mul(u, u);
  let alpha: Complex, beta: Complex;
  if (Math.hypot(u.re, u.im) < 1e-3) {
    const u4 = mul(u2, u2),
      u6 = mul(u4, u2);
    const cosine = add(
      sub(c(1), scale(u2, 0.5)),
      sub(scale(u4, 1 / 24), scale(u6, 1 / 720)),
    );
    const sinc = add(
      sub(c(1), scale(u2, 1 / 6)),
      sub(scale(u4, 1 / 120), scale(u6, 1 / 5040)),
    );
    const common = expMinusI(mean, time);
    alpha = mul(common, cosine);
    beta = mul(mul(c(0, -time), common), sinc);
  } else {
    const plus = expMinusI(add(mean, q), time),
      minus = expMinusI(sub(mean, q), time);
    alpha = scale(add(plus, minus), 0.5);
    beta = div(sub(plus, minus), scale(q, 2));
  }
  const ba = add(mul(d, initial.a), scale(initial.b, config.coupling));
  const bb = sub(scale(initial.a, config.coupling), mul(d, initial.b));
  return {
    a: add(mul(alpha, initial.a), mul(beta, ba)),
    b: add(mul(alpha, initial.b), mul(beta, bb)),
  };
}
export function populations(state: StateVector) {
  const a = abs2(state.a),
    b = abs2(state.b);
  return { a, b, total: a + b };
}
export function dynamicsSeries(
  config: DynamicsConfig,
  duration = 16,
  count = 641,
) {
  nonnegative(duration);
  if (!Number.isInteger(count) || count < 2 || count > 4001)
    throw new RangeError("Invalid time sampling");
  return Array.from({ length: count }, (_, index) => {
    const x = (duration * index) / (count - 1);
    return { x, ...populations(evolve(config, x)) };
  });
}
