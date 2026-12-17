// Field profile through a finite lossless 1D stack, optionally with one YIG
// point scatterer (a Lorentzian shunt admittance) placed at a cell boundary.
// Same conventions and layer matrices as solver.ts (time exp(-iωt), transfer
// matrices map right → left, normalised external impedance 1).
//
// YIG shunt, normalised to the external line admittance:
//   Y(ω) = i κ / (ω − ωm + i γ/2)
// In a uniform matched line this gives r = −(iκ/2)/(ω − ωm + i(κ+γ)/2):
// κ is the radiative energy rate into the line (both directions), γ the
// intrinsic magnon loss. Re Y ≥ 0, so the element is passive.
import {
  add,
  complex,
  divide,
  modulusSquared,
  multiply,
  subtract,
  type Complex,
} from "../../core/complex.ts";
import { PhysicsInputError } from "../../core/errors.ts";
import { layerTransfer, type Layer } from "./solver.ts";

export type YigScatterer = Readonly<{
  /** Inserted after this many whole cells (0..cells). */
  afterCell: number;
  /**
   * "boundary": at the cell boundary. "midA": in the middle of the A layer of
   * cell `afterCell`. At the quarter-wave centre every boundary is a field node
   * (one side looks like a short, the other like an open), so a shunt there
   * barely couples; the middle of a layer is an antinode region.
   */
  site?: "boundary" | "midA";
  omegaM: number;
  kappa: number;
  gamma: number;
}>;

export type StackConfig = Readonly<{
  omega: number;
  velocityMPerS: number;
  layers: readonly [Layer, Layer];
  cells: number;
  yig?: YigScatterer | null;
}>;

type V2 = readonly [Complex, Complex];
type M2 = readonly [V2, V2];

const apply = (m: M2, v: V2): V2 => [
  add(multiply(m[0][0], v[0]), multiply(m[0][1], v[1])),
  add(multiply(m[1][0], v[0]), multiply(m[1][1], v[1])),
];

export function yigAdmittance(omega: number, y: YigScatterer): Complex {
  return divide(complex(0, y.kappa), complex(omega - y.omegaM, y.gamma / 2));
}

export type FieldSample = Readonly<{
  x: number;
  /** Normalised voltage-like field for unit incident wave from the left. */
  field: Complex;
  layer: 0 | 1;
}>;

export type StackResult = Readonly<{
  reflection: number;
  transmission: number;
  /** 1 − R − T: power absorbed by the YIG loss γ (zero when lossless). */
  absorption: number;
  length: number;
  yigPosition: number | null;
  samples: readonly FieldSample[];
}>;

/**
 * Solve the driven stack. pointsPerLayer = 0 skips the field samples
 * (for spectra). Work is bounded by cells × pointsPerLayer.
 */
export function solveStack(q: StackConfig, pointsPerLayer = 16): StackResult {
  if (!Number.isSafeInteger(q.cells) || q.cells < 1 || q.cells > 400)
    throw new PhysicsInputError("Cells 1..400");
  if (pointsPerLayer < 0 || pointsPerLayer * q.cells > 20000)
    throw new PhysicsInputError("Field sampling exceeds bounded work");
  if (q.yig && (q.yig.afterCell < 0 || q.yig.afterCell > q.cells))
    throw new PhysicsInputError("YIG position outside the stack");
  // Elements left → right.
  type Element =
    { kind: "layer"; layer: Layer; which: 0 | 1 } | { kind: "yig" };
  const elements: Element[] = [];
  const midA = q.yig?.site === "midA";
  if (midA && q.yig!.afterCell >= q.cells)
    throw new PhysicsInputError("midA needs a cell after the YIG position");
  const halfA = { ...q.layers[0], thicknessM: q.layers[0].thicknessM / 2 };
  for (let cell = 0; cell < q.cells; cell++) {
    const here = q.yig && q.yig.afterCell === cell;
    if (here && !midA) elements.push({ kind: "yig" });
    if (here && midA) {
      elements.push({ kind: "layer", layer: halfA, which: 0 });
      elements.push({ kind: "yig" });
      elements.push({ kind: "layer", layer: halfA, which: 0 });
    } else elements.push({ kind: "layer", layer: q.layers[0], which: 0 });
    elements.push({ kind: "layer", layer: q.layers[1], which: 1 });
  }
  if (q.yig && q.yig.afterCell === q.cells) elements.push({ kind: "yig" });
  const length = q.cells * (q.layers[0].thicknessM + q.layers[1].thicknessM);

  // Start at the right end with a unit outgoing wave (V, I) = (1, 1) and walk left.
  let state: V2 = [complex(1), complex(1)];
  let x = length;
  let yigPosition: number | null = null;
  const reversed: FieldSample[] = [];
  for (let e = elements.length - 1; e >= 0; e--) {
    const el = elements[e]!;
    if (el.kind === "yig") {
      const y = yigAdmittance(q.omega, q.yig!);
      // [V; I]_left = [[1, 0], [Y, 1]] [V; I]_right
      state = [state[0], add(multiply(y, state[0]), state[1])];
      yigPosition = x;
      continue;
    }
    const d = el.layer.thicknessM;
    for (let i = 1; i <= pointsPerLayer; i++) {
      const s = (d * i) / pointsPerLayer;
      const m = layerTransfer(
        q.omega,
        { ...el.layer, thicknessM: s },
        q.velocityMPerS,
      ) as unknown as M2;
      reversed.push({ x: x - s, field: apply(m, state)[0], layer: el.which });
    }
    state = apply(
      layerTransfer(q.omega, el.layer, q.velocityMPerS) as unknown as M2,
      state,
    );
    x -= d;
  }
  // Left port: incident a = (V + I)/2, reflected b = (V − I)/2.
  const incident = divide(add(state[0], state[1]), complex(2));
  const reflected = divide(subtract(state[0], state[1]), complex(2));
  const t = divide(complex(1), incident);
  const r = divide(reflected, incident);
  const samples = reversed
    .reverse()
    .map((p) => ({ ...p, field: divide(p.field, incident) }));
  if (pointsPerLayer > 0)
    samples.unshift({ x: 0, field: add(complex(1), r), layer: 0 });
  const reflection = modulusSquared(r),
    transmission = modulusSquared(t);
  return {
    reflection,
    transmission,
    absorption: 1 - reflection - transmission,
    length,
    yigPosition,
    samples,
  };
}

/** Quarter-wave stack centre and gap edges (infinite-crystal formula). */
export function quarterWaveGap(nA: number, nB: number, omegaCenter: number) {
  const half =
    (2 / Math.PI) * Math.asin(Math.abs(nB - nA) / (nB + nA)) * omegaCenter;
  return { lower: omegaCenter - half, upper: omegaCenter + half };
}

/**
 * Locate the in-gap transmission peak created by the YIG (the quasi-bound
 * state of a finite stack): coarse scan of ω ∈ [ωm − 2κ, ωm + 2κ], then a
 * golden-section refinement. Returns the peak angular frequency and T.
 */
export function findBoundState(q: StackConfig, coarse = 801) {
  if (!q.yig) throw new PhysicsInputError("No YIG scatterer");
  const lo = q.yig.omegaM - 2 * q.yig.kappa,
    hi = q.yig.omegaM + 2 * q.yig.kappa;
  const T = (omega: number) => solveStack({ ...q, omega }, 0).transmission;
  let best = lo,
    bestT = -1;
  const step = (hi - lo) / (coarse - 1);
  for (let i = 0; i < coarse; i++) {
    const w = lo + i * step;
    if (w === q.yig.omegaM) continue;
    const t = T(w);
    if (t > bestT) {
      bestT = t;
      best = w;
    }
  }
  let a = best - step,
    b = best + step;
  const g = (Math.sqrt(5) - 1) / 2;
  let c = b - g * (b - a),
    d = a + g * (b - a);
  let tc = T(c),
    td = T(d);
  for (let i = 0; i < 80; i++) {
    if (tc > td) {
      b = d;
      d = c;
      td = tc;
      c = b - g * (b - a);
      tc = T(c);
    } else {
      a = c;
      c = d;
      tc = td;
      d = a + g * (b - a);
      td = T(d);
    }
  }
  const omega = (a + b) / 2;
  return { omega, transmission: T(omega) };
}
