import {
  complex as c,
  add,
  subtract as sub,
  multiply as mul,
  divide as div,
  scale,
  phasor,
  magnitude,
  modulusSquared as abs2,
} from "../../core/complex.ts";
import { type Matrix2 } from "../../core/matrix.ts";
import {
  nonnegative,
  positive,
  revision,
  product,
  cascade,
  THROUGH,
  interfaceWaves,
} from "../../core/network.ts";
import { PhysicsInputError } from "../../core/errors.ts";
import { deepFreeze } from "../../core/types.ts";
export type Layer = Readonly<{ index: number; thicknessM: number }>;
export type BandgapConfig = Readonly<{
  omega: number;
  velocityMPerS: number;
  layers: readonly [Layer, Layer];
  cells: number;
  externalImpedance: number;
  configRevision: number;
  includeLocalFields?: boolean;
}>;
export function layerTransfer(
  omega: number,
  layer: Layer,
  velocity: number,
): Matrix2 {
  nonnegative(omega, "omega");
  positive(layer.index, "refractive index");
  positive(layer.thicknessM, "thickness m");
  positive(velocity, "vacuum velocity");
  const angle = (omega * layer.index * layer.thicknessM) / velocity,
    z = 1 / layer.index,
    s = Math.sin(angle),
    a = c(Math.cos(angle));
  return [
    [a, c(0, -z * s)],
    [c(0, -s / z), a],
  ];
}
export function transferToScattering(m: Matrix2, z: number): Matrix2 {
  positive(z, "external impedance");
  const [[a, b], [cc, d]] = m;
  const den = add(add(a, scale(b, 1 / z)), add(scale(cc, z), d));
  const t = div(c(2), den);
  return [
    [div(sub(add(a, scale(b, 1 / z)), add(scale(cc, z), d)), den), t],
    [t, div(add(sub(scale(b, 1 / z), a), sub(d, scale(cc, z))), den)],
  ];
}
export function solveBandgap(q: BandgapConfig) {
  revision(q.configRevision);
  positive(q.externalImpedance, "external impedance");
  if (!Number.isSafeInteger(q.cells) || q.cells < 1 || q.cells > 10000)
    throw new PhysicsInputError("Cells 1..10000");
  if (q.layers.length !== 2)
    throw new PhysicsInputError("Two layers per cell required");
  const layers = q.layers.map((p) =>
    layerTransfer(q.omega, p, q.velocityMPerS),
  );
  const cell = product(layers[0]!, layers[1]!);
  const x = (cell[0][0].re + cell[1][1].re) / 2;
  const period = q.layers[0].thicknessM + q.layers[1].thicknessM;
  let lambda;
  if (Math.abs(x) <= 1) {
    const angle = Math.acos(x);
    lambda = c(Math.cos(angle), Math.sin(angle));
  } else {
    const big = x + Math.sign(x) * Math.sqrt(x * x - 1);
    lambda = c(1 / big);
  }
  // M maps right to left. Its decaying-right physical Bloch factor is 1/lambdaM.
  // Select the folded principal phase in allowed bands / decaying branch in gaps.
  // This is not a claim of positive group velocity in every allowed band.
  const mu = lambda;
  const transferEigenvalue = div(c(1), mu);
  const K = c(
    Math.abs(x) <= 1 ? Math.acos(x) / period : (x < 0 ? Math.PI : 0) / period,
    -Math.log(magnitude(mu)) / period,
  );
  const v1 = [cell[0][1], sub(transferEigenvalue, cell[0][0])] as const,
    v2 = [sub(transferEigenvalue, cell[1][1]), cell[1][0]] as const;
  const norm1 = Math.hypot(...v1.map(magnitude)),
    norm2 = Math.hypot(...v2.map(magnitude));
  let eigenvector = norm1 >= norm2 ? v1 : v2;
  const norm = Math.max(norm1, norm2);
  if (norm === 0) eigenvector = [c(1), c(0)];
  else
    eigenvector = eigenvector.map((z) =>
      scale(z, 1 / norm),
    ) as unknown as typeof v1;
  const residual = Math.hypot(
    ...cell.map((row, i) =>
      magnitude(
        sub(
          add(mul(row[0], eigenvector[0]), mul(row[1], eigenvector[1])),
          mul(transferEigenvalue, eigenvector[i]!),
        ),
      ),
    ),
  );
  const parts = Array.from({ length: q.cells }, () =>
    layers.map((p) => transferToScattering(p, q.externalImpedance)),
  ).flat();
  let s = THROUGH;
  for (const p of parts) s = cascade(s, p);
  const interfaces = (
    q.includeLocalFields === false ? [] : interfaceWaves(parts, [c(1), c(0)])
  ).map((wave, i) => {
    if (!wave) return null;
    const layer = q.layers[i % 2]!,
      rootZ = Math.sqrt(q.externalImpedance);
    const electric = scale(add(wave.forward, wave.backward), rootZ),
      magnetic = scale(sub(wave.forward, wave.backward), 1 / rootZ);
    return { ...wave, electric, magnetic, materialIndex: layer.index };
  });
  return deepFreeze({
    modelId: "qel.bandgap.lossless-1d",
    modelVersion: "1.0.0",
    configRevision: q.configRevision,
    cellTransfer: cell,
    traceHalf: x,
    blochMultiplier: mu,
    transferEigenvalue,
    blochWaveNumber: K,
    eigenvector,
    blochResidual: residual,
    classification:
      Math.abs(Math.abs(x) - 1) < 64 * Number.EPSILON
        ? "edge"
        : Math.abs(x) > 1
          ? "forbidden"
          : "allowed",
    atBandEdge: Math.abs(Math.abs(x) - 1) < 64 * Number.EPSILON,
    scatteringMatrix: s,
    reflection: abs2(s[0][0]),
    transmission: abs2(s[1][0]),
    absorption: 1 - abs2(s[0][0]) - abs2(s[1][0]),
    interfaces,
    localFieldsComputed: q.includeLocalFields !== false,
    limitations: [
      "Lossless scalar 1D TL / photonic model, not QEL magnonic band structure",
      "Bloch multiplier exp(+iKa); M maps right to left and has reciprocal eigenvalue",
      "Interface fields are normalized TL voltage/current analogues, not calibrated V/m",
      "Stopband of finite N alone is not proof of an infinite Bloch gap",
    ],
  });
}

/** Independent frequency scan, rad/s. No renderer calls or hidden downsampling. */
export function scanBandgap(
  config: BandgapConfig,
  angularFrequencies: readonly number[],
) {
  if (angularFrequencies.length < 1 || angularFrequencies.length > 2001)
    throw new PhysicsInputError("Scan requires 1..2001 samples");
  return deepFreeze({
    configRevision: config.configRevision,
    frequencyUnit: "rad/s",
    points: angularFrequencies.map((omega) =>
      solveBandgap({ ...config, omega, includeLocalFields: false }),
    ),
  });
}

/** Continuous layer envelopes reconstructed from stable interface amplitudes, not a large transfer product. */
export function sampleBandgapFields(q: BandgapConfig, pointsPerLayer = 8) {
  if (
    !Number.isSafeInteger(pointsPerLayer) ||
    pointsPerLayer < 2 ||
    2 * q.cells * pointsPerLayer > 200000
  )
    throw new PhysicsInputError("Local field sampling exceeds bounded work");
  const result = solveBandgap({ ...q, includeLocalFields: true });
  let offset = 0;
  const samples = [];
  for (let i = 0; i < q.cells * 2; i++) {
    const layer = q.layers[i % 2]!,
      boundary = result.interfaces[i]!;
    if (!boundary) throw new PhysicsInputError("Undefined local interface");
    const z = 1 / layer.index,
      root = Math.sqrt(z);
    const forward = scale(
        add(scale(boundary.electric, 1 / root), scale(boundary.magnetic, root)),
        0.5,
      ),
      backward = scale(
        sub(scale(boundary.electric, 1 / root), scale(boundary.magnetic, root)),
        0.5,
      );
    for (let j = 0; j < pointsPerLayer; j++) {
      const distance = (layer.thicknessM * j) / (pointsPerLayer - 1),
        phase = (q.omega * layer.index * distance) / q.velocityMPerS;
      const f = mul(forward, phasor(phase)),
        b = mul(backward, phasor(-phase));
      samples.push({
        positionM: offset + distance,
        layer: i,
        electric: scale(add(f, b), root),
        magnetic: scale(sub(f, b), 1 / root),
        forward: f,
        backward: b,
        netPower: abs2(f) - abs2(b),
      });
    }
    offset += layer.thicknessM;
  }
  return deepFreeze({
    configRevision: q.configRevision,
    samples,
    normalization: "Normalized TL fields, not calibrated V/m or group velocity",
  });
}
