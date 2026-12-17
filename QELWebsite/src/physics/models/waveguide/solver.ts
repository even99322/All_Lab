import {
  complex as c,
  add,
  subtract as sub,
  multiply as mul,
  divide as div,
  phasor,
  modulusSquared as abs2,
  type Complex,
} from "../../core/complex.ts";
import {
  matrixVector,
  vectorPower,
  type Matrix2,
  type Vector2,
} from "../../core/matrix.ts";
import {
  THROUGH,
  cascadeAll,
  interfaceWaves,
  nonnegative,
  positive,
  revision,
  ONE,
} from "../../core/network.ts";
import { finite, PhysicsInputError } from "../../core/errors.ts";
import { deepFreeze } from "../../core/types.ts";
import { solveCpa } from "../cpa/solver.ts";
export type WaveguidePart = Readonly<
  | { kind: "propagation"; lengthM: number; velocityMPerS: number }
  | {
      kind: "resonator";
      omega0: number;
      kappaExternal: number;
      gammaInternal: number;
    }
>;
export type WaveguideConfig = Readonly<{
  configRevision: number;
  omega: number;
  parts: readonly WaveguidePart[];
  input: Vector2;
  termination?: Complex;
}>;
export function propagation(
  omega: number,
  length: number,
  velocity: number,
): Matrix2 {
  nonnegative(omega, "omega");
  nonnegative(length, "length");
  positive(velocity, "velocity");
  const z = phasor((omega * length) / velocity);
  return [
    [c(0), z],
    [z, c(0)],
  ];
}
export const STAR = deepFreeze(
  Array.from({ length: 4 }, (_, i) =>
    Array.from({ length: 4 }, (_, j) => c(0.5 - (i === j ? 1 : 0))),
  ),
);
export function solveStar(input: readonly Complex[]) {
  if (input.length !== 4)
    throw new PhysicsInputError("Star needs all four input ports");
  const outgoing = matrixVector(STAR, input);
  return deepFreeze({
    scatteringMatrix: STAR,
    incidentAmplitudes: input.map((z) => ({ ...z })),
    outgoingAmplitudes: outgoing,
    incidentPower: vectorPower(input),
    outputPowers: outgoing.map(abs2),
    absorbedPower: vectorPower(input) - vectorPower(outgoing),
  });
}
export function solveWaveguide(config: WaveguideConfig) {
  revision(config.configRevision);
  nonnegative(config.omega, "omega");
  if (!Array.isArray(config.parts) || config.parts.length > 10000)
    throw new PhysicsInputError("At most 10000 parts");
  if (config.input.length !== 2)
    throw new PhysicsInputError("Two input ports required");
  config.input.forEach((z) => {
    finite(z.re, "input");
    finite(z.im, "input");
  });
  const parts = config.parts.map((p) =>
    p.kind === "propagation"
      ? propagation(config.omega, p.lengthM, p.velocityMPerS)
      : p.kind === "resonator"
        ? solveCpa({
            frequencyUnit: "rad/s",
            omega: config.omega,
            omega0: p.omega0,
            kappaExternal: p.kappaExternal,
            gammaInternal: p.gammaInternal,
            inputAmplitudeRatio: 0,
            relativePhase: 0,
            configRevision: config.configRevision,
          }).scatteringMatrix
        : (() => {
            throw new PhysicsInputError("Unknown waveguide part");
          })(),
  );
  const s = cascadeAll(parts);
  let input: Vector2 = config.input.map((z) => ({
      ...z,
    })) as unknown as Vector2,
    remainingPorts = 2,
    terminationPower = 0,
    effective: Complex | null = null;
  if (config.termination) {
    const rho = config.termination;
    finite(rho.re, "termination");
    finite(rho.im, "termination");
    if (abs2(rho) > 1)
      throw new PhysicsInputError("Passive termination requires |rho|<=1");
    if (abs2(input[1]) !== 0)
      throw new PhysicsInputError(
        "Terminated right port cannot be externally driven",
      );
    const d = sub(ONE, mul(s[1][1], rho));
    const bRight = div(mul(s[1][0], input[0]), d);
    input = [input[0], mul(rho, bRight)];
    terminationPower = (1 - abs2(rho)) * abs2(bRight);
    effective = add(s[0][0], div(mul(mul(s[0][1], rho), s[1][0]), d));
    remainingPorts = 1;
  }
  const outgoing = matrixVector(s, input) as unknown as Vector2;
  const incidentPower =
    remainingPorts === 1 ? abs2(input[0]) : vectorPower(input);
  const outputPowers =
    remainingPorts === 1 ? [abs2(outgoing[0])] : outgoing.map(abs2);
  const absorbedPower =
    incidentPower - outputPowers.reduce((a, b) => a + b, 0) - terminationPower;
  return deepFreeze({
    modelId: "qel.waveguide.network",
    modelVersion: "1.0.0",
    configRevision: config.configRevision,
    scatteringMatrix: s,
    effectiveReflection: effective,
    incidentAmplitudes: input,
    outgoingAmplitudes: outgoing,
    incidentPower,
    outputPowers,
    absorbedPower,
    terminationPower,
    remainingPorts,
    interfaces: interfaceWaves(parts, input),
    referencePlane:
      "Part boundaries; termination rho at right boundary; real common power impedance",
    limitations: [
      "Scalar nondispersive TEM network; not TE10 or calibrated QEL geometry",
      "Closed isolated internal states can be nonunique; null interface waves disclose this",
    ],
    transparentBackground: THROUGH,
  });
}

/** Independent frequency scan, rad/s. No renderer calls or hidden downsampling. */
export function scanWaveguide(
  config: WaveguideConfig,
  angularFrequencies: readonly number[],
) {
  if (angularFrequencies.length < 1 || angularFrequencies.length > 2001)
    throw new PhysicsInputError("Scan requires 1..2001 samples");
  return deepFreeze({
    configRevision: config.configRevision,
    frequencyUnit: "rad/s",
    points: angularFrequencies.map((omega) =>
      solveWaveguide({ ...config, omega }),
    ),
  });
}

export type WaveguideRequest =
  | WaveguideConfig
  | Readonly<{
      topology: "star";
      input: readonly [Complex, Complex, Complex, Complex];
      omega: number;
      configRevision: number;
    }>;
export function solveWaveguideNetwork(q: WaveguideRequest) {
  if ("topology" in q && q.topology === "star") {
    revision(q.configRevision);
    nonnegative(q.omega, "omega");
    return deepFreeze({
      ...solveStar(q.input),
      modelId: "qel.waveguide.ideal-four-port-star",
      configRevision: q.configRevision,
      limitations: [
        "Ideal electrically small four-port equal-impedance Kirchhoff star; not QEL cross cavity",
      ],
    });
  }
  return solveWaveguide(q as WaveguideConfig);
}
