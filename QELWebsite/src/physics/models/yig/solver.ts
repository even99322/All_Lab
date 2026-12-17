import {
  complex as c,
  add,
  subtract as sub,
  multiply as mul,
  scale,
  phasor,
  conjugate as conj,
  modulusSquared as abs2,
  magnitude,
  type Complex,
} from "../../core/complex.ts";
import {
  type Matrix2,
  type Vector2,
  vectorPower,
  matrixMultiply,
  hermitianTranspose,
} from "../../core/matrix.ts";
import {
  positive,
  nonnegative,
  revision,
  hermitianPsd,
  checkMatrix,
  mat,
  product,
  apply,
  solve2,
  IDENTITY,
} from "../../core/network.ts";
import {
  PhysicsInputError,
  PhysicsNumericalError,
  finite,
  representable,
} from "../../core/errors.ts";
import { deepFreeze } from "../../core/types.ts";
export type Vec3 = readonly [number, number, number];
export type LlgConfig = Readonly<{
  fieldT: Vec3;
  initial: Vec3;
  gammaAbs: number;
  alpha: number;
  MsAM: number;
  configRevision: number;
}>;
const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const dot = (a: Vec3, b: Vec3) => a.reduce((s, x, i) => s + x * b[i]!, 0);
const vs = (a: Vec3, k: number): Vec3 => a.map((x) => x * k) as unknown as Vec3;
const va = (a: Vec3, b: Vec3): Vec3 =>
  a.map((x, i) => x + b[i]!) as unknown as Vec3;
function llgCheck(q: LlgConfig) {
  revision(q.configRevision);
  positive(q.gammaAbs, "gammaAbs rad/(s T)");
  nonnegative(q.alpha, "alpha");
  positive(q.MsAM, "Ms A/m");
  if (q.fieldT.length !== 3 || q.initial.length !== 3)
    throw new PhysicsInputError("3-vectors required");
  [...q.fieldT, ...q.initial].forEach((x) => finite(x, "vector"));
  if (Math.abs(Math.hypot(...q.initial) - 1) > 1e-12)
    throw new PhysicsInputError("Initial magnetization must be a unit vector");
}
export function llgDerivative(m: Vec3, q: LlgConfig): Vec3 {
  const v = cross(m, q.fieldT);
  return vs(
    va(v, vs(cross(m, v), q.alpha)),
    -q.gammaAbs / (1 + q.alpha * q.alpha),
  );
}
/** Exact static-field Gilbert solution, any field direction; no projection of an integrated state. */
export function llgAnalytic(q: LlgConfig, time: number) {
  llgCheck(q);
  nonnegative(time, "time s");
  const B = representable(Math.hypot(...q.fieldT), "field magnitude");
  let m = q.initial;
  if (B > 0) {
    const axis = vs(q.fieldT, 1 / B),
      u = dot(q.initial, axis),
      trans = va(q.initial, vs(axis, -u)),
      r = Math.hypot(...trans),
      omega = (q.gammaAbs * B) / (1 + q.alpha * q.alpha);
    if (r > 0) {
      const logTan =
        u < 0 ? Math.log1p(-u) - Math.log(r) : Math.log(r) - Math.log1p(u);
      const z = logTan - q.alpha * omega * time;
      const mz = -Math.tanh(z);
      const sinTheta =
        (2 * Math.exp(-Math.abs(z))) / (1 + Math.exp(-2 * Math.abs(z)));
      const theta = omega * time;
      finite(theta, "LLG phase");
      m = va(
        vs(axis, mz),
        vs(
          va(
            vs(trans, Math.cos(theta)),
            vs(cross(axis, trans), Math.sin(theta)),
          ),
          sinTheta / r,
        ),
      );
    }
  }
  return deepFreeze({
    magnetization: [...m] as unknown as Vec3,
    norm: Math.hypot(...m),
    energyDensityJPerM3: -q.MsAM * dot(q.fieldT, m),
    time,
    configRevision: q.configRevision,
  });
}
/** Nonprojected RK4: norm drift remains visible for convergence validation. */
export function llgNumeric(q: LlgConfig, time: number, steps: number) {
  llgCheck(q);
  nonnegative(time, "time");
  if (!Number.isSafeInteger(steps) || steps < 1 || steps > 1000000)
    throw new PhysicsInputError("Steps 1..1000000");
  const h = time / steps;
  if (
    (q.gammaAbs * Math.hypot(...q.fieldT) * h) / (1 + q.alpha * q.alpha) >
    0.2
  )
    throw new PhysicsInputError(
      "LLG step rotation exceeds 0.2 rad; increase steps",
    );
  let m = q.initial;
  for (let j = 0; j < steps; j++) {
    const a = llgDerivative(m, q),
      b = llgDerivative(va(m, vs(a, h / 2)), q),
      d = llgDerivative(va(m, vs(b, h / 2)), q),
      e = llgDerivative(va(m, vs(d, h)), q);
    m = va(m, vs(va(va(a, vs(b, 2)), va(vs(d, 2), e)), h / 6));
  }
  return deepFreeze({
    magnetization: m,
    norm: Math.hypot(...m),
    energyDensityJPerM3: -q.MsAM * dot(q.fieldT, m),
    time,
  });
}
export type KittelConfig = Readonly<{
  B0T: number;
  anisotropyT: number;
  MsAM: number;
  demag: Vec3;
  gammaAbs: number;
  alpha: number;
}>;
export function kittel(q: KittelConfig) {
  nonnegative(q.B0T, "B0 T");
  finite(q.anisotropyT, "anisotropy T");
  positive(q.MsAM, "Ms A/m");
  positive(q.gammaAbs, "gammaAbs");
  nonnegative(q.alpha, "alpha");
  if (q.demag.length !== 3)
    throw new PhysicsInputError("Three demagnetization factors required");
  q.demag.forEach((x) => nonnegative(x, "demag"));
  if (Math.abs(q.demag.reduce((a, b) => a + b, 0) - 1) > 1e-12)
    throw new PhysicsInputError("Demag factors must sum to one");
  const mu0 = 4e-7 * Math.PI;
  const Bx = q.B0T + q.anisotropyT + mu0 * (q.demag[0] - q.demag[2]) * q.MsAM,
    By = q.B0T + q.anisotropyT + mu0 * (q.demag[1] - q.demag[2]) * q.MsAM;
  positive(Bx, "stable Kittel Bx");
  positive(By, "stable Kittel By");
  const omega = representable(
    q.gammaAbs * Math.sqrt(Bx * By),
    "Kittel frequency",
  );
  return deepFreeze({
    omega,
    BxT: Bx,
    ByT: By,
    smallAlphaAmplitudeRate: (q.alpha * q.gammaAbs * (Bx + By)) / 2,
    smallAlphaEnergyRate: q.alpha * q.gammaAbs * (Bx + By),
    limitation:
      "Small-angle saturated ellipsoid, scalar axial anisotropy; damping rates are first-order in alpha, not an exact arbitrary-angle linewidth",
  });
}
export type CavityConfig = Readonly<{
  omegaC: number;
  omegaK: number;
  g: number;
  W: Matrix2;
  intrinsic: Matrix2;
  configRevision: number;
}>;
function cavity(q: CavityConfig) {
  revision(q.configRevision);
  nonnegative(q.omegaC, "omegaC");
  nonnegative(q.omegaK, "omegaK");
  finite(q.g, "g");
  checkMatrix(q.W);
  hermitianPsd(q.intrinsic);
  const ext = mat(matrixMultiply(q.W, hermitianTranspose(q.W)));
  const gamma = mat(
    ext.map((row, i) => row.map((z, j) => add(z, q.intrinsic[i]![j]!))),
  );
  const h0: Matrix2 = [
    [c(q.omegaC), c(q.g)],
    [c(q.g), c(q.omegaK)],
  ];
  const heff = mat(
    h0.map((row, i) =>
      row.map((z, j) => add(z, mul(c(0, -0.5), gamma[i]![j]!))),
    ),
  );
  return { h0, heff, gamma };
}
function sqrt(z: Complex): Complex {
  const r = magnitude(z);
  if (r === 0) return c(0);
  if (z.re >= 0) {
    const a = Math.sqrt((r + z.re) / 2);
    return c(a, z.im / (2 * a));
  }
  const b = Math.sqrt((r - z.re) / 2) * (z.im < 0 ? -1 : 1);
  return c(z.im / (2 * b), b);
}
export function cavityEigenfrequencies(q: CavityConfig) {
  const { heff: h } = cavity(q),
    mean = scale(add(h[0][0], h[1][1]), 0.5),
    d = scale(sub(h[0][0], h[1][1]), 0.5),
    z = sqrt(add(mul(d, d), mul(h[0][1], h[1][0])));
  return deepFreeze({
    eigenfrequencies: [add(mean, z), sub(mean, z)] as const,
    heff: h,
  });
}
/** Scaling / Taylor / squaring in a rotating frame; handles Jordan degeneracy without eigenvector inversion. */
export function cavityEvolution(
  q: CavityConfig,
  initial: Vector2,
  time: number,
) {
  nonnegative(time, "time s");
  initial.forEach((z) => {
    finite(z.re, "initial");
    finite(z.im, "initial");
  });
  const { heff } = cavity(q);
  const carrier = (q.omegaC + q.omegaK) / 2;
  const a = mat(
    heff.map((row, i) =>
      row.map((z, j) => mul(c(0, -time), sub(z, c(i === j ? carrier : 0)))),
    ),
  );
  const norm = Math.max(
    ...a.map((row) => row.reduce((s, z) => s + magnitude(z), 0)),
  );
  const n = Math.max(0, Math.ceil(Math.log2(norm / 0.5)));
  if (n > 80)
    throw new PhysicsNumericalError("Evolution scale outside verified range");
  const x = mat(a.map((row) => row.map((z) => scale(z, 2 ** -n))));
  let e = IDENTITY,
    term = IDENTITY;
  for (let k = 1; k <= 28; k++) {
    term = mat(product(term, x).map((row) => row.map((z) => scale(z, 1 / k))));
    e = mat(e.map((row, i) => row.map((z, j) => add(z, term[i]![j]!))));
  }
  for (let j = 0; j < n; j++) e = product(e, e);
  const phase = phasor(-carrier * time);
  const state = apply(e, initial).map((z) =>
    mul(z, phase),
  ) as unknown as Vector2;
  return deepFreeze({
    state,
    populations: state.map(abs2),
    totalModalNorm: vectorPower(state),
    time,
    configRevision: q.configRevision,
    heff,
    normalization: "excitation/modal norm, not exact energy for detuned modes",
  });
}
export function cavityResponse(q: CavityConfig, omega: number, input: Vector2) {
  nonnegative(omega, "probe omega");
  const { h0, gamma } = cavity(q);
  const d = mat(
    h0.map((row, i) =>
      row.map((z, j) =>
        add(
          mul(c(0, 1), sub(z, c(i === j ? omega : 0))),
          scale(gamma[i]![j]!, 0.5),
        ),
      ),
    ),
  );
  const mode = solve2(d, apply(q.W, input));
  const wh = mat(hermitianTranspose(q.W));
  const outgoing = apply(wh, mode).map((z, i) =>
    sub(input[i]!, z),
  ) as unknown as Vector2;
  const columns = [
    solve2(d, [q.W[0][0], q.W[1][0]]),
    solve2(d, [q.W[0][1], q.W[1][1]]),
  ];
  const a = product(wh, [
    [columns[0]![0], columns[1]![0]],
    [columns[0]![1], columns[1]![1]],
  ]);
  const scatteringMatrix = mat(
    IDENTITY.map((row, i) => row.map((z, j) => sub(z, a[i]![j]!))),
  );
  const im = apply(q.intrinsic, mode);
  const internalLoss = add(
    mul(conj(mode[0]), im[0]),
    mul(conj(mode[1]), im[1]),
  ).re;
  return deepFreeze({
    mode,
    outgoing,
    scatteringMatrix,
    internalLoss,
    fluxDeficit: vectorPower(input) - vectorPower(outgoing),
    configRevision: q.configRevision,
  });
}
