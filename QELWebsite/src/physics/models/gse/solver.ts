import {
  complex as c,
  add,
  multiply as mul,
  conjugate as conj,
  phasor,
  scale,
  modulusSquared as abs2,
  type Complex,
} from "../../core/complex.ts";
import { nonnegative, positive, revision } from "../../core/network.ts";
import { finite, PhysicsInputError } from "../../core/errors.ts";
import { deepFreeze } from "../../core/types.ts";
export type GseConfig = Readonly<{
  omega: number;
  velocityMPerS: number;
  positionsM: readonly [number, number, number];
  weights: readonly [Complex, Complex, Complex];
  referencePlaneM: number;
  kappa0: number;
  gammaInternal: number;
  envelopeBandwidth: number;
  configRevision: number;
}>;
export function solveGse(q: GseConfig) {
  revision(q.configRevision);
  nonnegative(q.omega, "omega");
  positive(q.velocityMPerS, "velocity");
  nonnegative(q.kappa0, "single point total energy decay");
  nonnegative(q.gammaInternal, "intrinsic rate");
  nonnegative(q.envelopeBandwidth, "angular bandwidth");
  finite(q.referencePlaneM, "reference plane");
  if (q.positionsM.length !== 3 || q.weights.length !== 3)
    throw new PhysicsInputError("Exactly three points of ONE oscillator");
  q.positionsM.forEach((x) => finite(x, "position"));
  q.weights.forEach((z) => {
    finite(z.re, "weight");
    finite(z.im, "weight");
  });
  const beta = q.omega / q.velocityMPerS;
  const right = q.weights.map((w, i) =>
    mul(w, phasor(beta * (q.positionsM[i]! - q.referencePlaneM))),
  );
  const left = q.weights.map((w, i) =>
    mul(w, phasor(-beta * (q.positionsM[i]! - q.referencePlaneM))),
  );
  const sum = (z: readonly Complex[]) => z.reduce(add, c(0));
  const FR = sum(right),
    FL = sum(left),
    kappaR = (q.kappa0 / 2) * abs2(FR),
    kappaL = (q.kappa0 / 2) * abs2(FL);
  let kernel = c(0);
  for (let p = 0; p < 3; p++)
    for (let j = 0; j < 3; j++)
      kernel = add(
        kernel,
        mul(
          mul(q.weights[p]!, conj(q.weights[j]!)),
          phasor(beta * Math.abs(q.positionsM[p]! - q.positionsM[j]!)),
        ),
      );
  const selfEnergy = mul(c(0, -q.kappa0 / 2), kernel);
  const tau =
    (Math.max(...q.positionsM) - Math.min(...q.positionsM)) / q.velocityMPerS;
  const rateDelay = tau * (kappaR + kappaL + q.gammaInternal),
    bandwidthDelay = tau * q.envelopeBandwidth;
  const brightBound =
    q.kappa0 * q.weights.reduce((s, z) => s + Math.sqrt(abs2(z)), 0) ** 2;
  const conservativeDelay = tau * (brightBound + q.gammaInternal);
  const warnings = [];
  if (Math.max(rateDelay, bandwidthDelay, conservativeDelay) > 0.1)
    warnings.push({
      code: "MARKOV_DELAY",
      severity: "model" as const,
      message:
        "Delay times rate/bandwidth is not << 1; constant-rate dynamics are unsupported. 0.1 is an engineering warning, not a universal boundary.",
    });
  return deepFreeze({
    modelId: "qel.gse.one-mode-three-points.markov",
    modelVersion: "1.0.0",
    configRevision: q.configRevision,
    phasorsRight: right,
    phasorsLeft: left,
    FR,
    FL,
    kappaR,
    kappaL,
    kappaEffective: kappaR + kappaL,
    intrinsicEnergyRate: q.gammaInternal,
    totalEnergyRate: kappaR + kappaL + q.gammaInternal,
    kernel,
    selfEnergy,
    lambShift: selfEnergy.re,
    kernelConsistencyResidual: kappaR + kappaL + 2 * selfEnergy.im,
    delaySeconds: tau,
    rateDelay,
    bandwidthDelay,
    conservativeDelay,
    markovValidity: warnings.length ? "warning" : "small-delay",
    validationWarnings: warnings,
    scattering: null,
    limitations: [
      "One collective oscillator, not three independent YIG modes",
      "Flat bidirectional Markov reservoir; bare single-point shift already absorbed",
      "Full port-resolved scattering NOT IMPLEMENTED pending literature convention audit",
      "Shift at specified operating frequency, not a self-consistent shifted resonance",
      "Complex local weights can break reciprocal left/right emission; rate is not coherent g",
      "No non-Markov dynamics or many-body Dicke claim",
    ],
    amplitudeDecayRate: scale(c(kappaR + kappaL + q.gammaInternal), 0.5).re,
  });
}

/** Independent frequency scan, rad/s. No renderer calls or hidden downsampling. */
export function scanGse(
  config: GseConfig,
  angularFrequencies: readonly number[],
) {
  if (angularFrequencies.length < 1 || angularFrequencies.length > 2001)
    throw new PhysicsInputError("Scan requires 1..2001 samples");
  return deepFreeze({
    configRevision: config.configRevision,
    frequencyUnit: "rad/s",
    points: angularFrequencies.map((omega) => solveGse({ ...config, omega })),
  });
}
