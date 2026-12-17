// Teaching configuration for the Bandgap animation (same stack as the
// calculator's "Quarter-wave stack" preset: 50 Ω / 25 Ω, 8 cells, 5 GHz).
import {
  findBoundState,
  quarterWaveGap,
  solveStack,
  type StackConfig,
} from "../../physics/models/bandgap/profile.ts";
import { solveBandgap } from "../../physics/models/bandgap/solver.ts";
import { magnitude } from "../../physics/core/complex.ts";

export const GHZ = 2 * Math.PI * 1e9;
export const MHZ = 2 * Math.PI * 1e6;
export const VELOCITY = 1.5e8;
export const LAYERS = [
  { index: 1, thicknessM: 7.5e-3 },
  { index: 2, thicknessM: 3.75e-3 },
] as const;
export const CELLS = 8;
export const YIG = {
  afterCell: 4,
  site: "midA" as const,
  omegaM: 5 * GHZ,
  kappa: 150 * MHZ,
  gamma: 1 * MHZ,
};
export const GAP = quarterWaveGap(1, 2, 5 * GHZ);

export type BandgapParams = Readonly<{ fGHz: number; yig: boolean }>;

export const config = (p: BandgapParams): StackConfig => ({
  omega: p.fGHz * GHZ,
  velocityMPerS: VELOCITY,
  layers: LAYERS,
  cells: CELLS,
  yig: p.yig ? YIG : null,
});

export function profile(p: BandgapParams) {
  return solveStack(config(p), 24);
}

/** Bloch classification and decay per cell of the infinite crystal. */
export function bloch(fGHz: number) {
  const r = solveBandgap({
    omega: fGHz * GHZ,
    velocityMPerS: VELOCITY,
    layers: LAYERS,
    cells: 1,
    externalImpedance: 1,
    configRevision: 1,
    includeLocalFields: false,
  });
  return {
    classification: r.classification,
    decayPerCell: magnitude(r.blochMultiplier),
    imKa: r.blochWaveNumber.im * (LAYERS[0].thicknessM + LAYERS[1].thicknessM),
  };
}

let cached: { pass: number; bound: number } | null = null;
/** Passband frequency with the highest T in 2–3.5 GHz, and the YIG bound state. */
export function landmarks() {
  if (cached) return cached;
  let pass = 2,
    best = -1;
  for (let i = 0; i <= 600; i++) {
    const f = 2 + (1.5 * i) / 600;
    const t = solveStack(config({ fGHz: f, yig: false }), 0).transmission;
    if (t > best) {
      best = t;
      pass = f;
    }
  }
  const bound = findBoundState(config({ fGHz: 5, yig: true })).omega / GHZ;
  cached = { pass, bound };
  return cached;
}
