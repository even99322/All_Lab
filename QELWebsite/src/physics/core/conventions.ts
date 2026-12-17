export const CONVENTIONS = Object.freeze({
  time: "exp(-i*omega*t)",
  propagation: "exp(+i*k*x)",
  angularFrequency: "rad/s",
  decayRates: "energy rad/s; amplitude decay uses half the total rate",
  phase: "rad",
  portAmplitude: "sqrt(W)",
  resonatorAmplitude: "sqrt(J)",
  power: "W",
});

// Float64 error policy, not fictitious loss or a clipping floor.
export const FLOAT_TOLERANCE = Object.freeze({
  absolute: 32 * Number.EPSILON,
  relative: 64 * Number.EPSILON,
});
export const withinTolerance = (actual: number, expected: number) =>
  Number.isFinite(actual) &&
  Number.isFinite(expected) &&
  Math.abs(actual - expected) <=
    FLOAT_TOLERANCE.absolute +
      FLOAT_TOLERANCE.relative * Math.max(Math.abs(actual), Math.abs(expected));
