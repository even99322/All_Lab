// Teaching configuration for the GSE animation: ONE YIG mode touching a
// meandering line at three points spaced d = 30 mm apart along the line.
import { complex } from "../../physics/core/complex.ts";
import { solveGse } from "../../physics/models/gse/solver.ts";

export const GHZ = 2 * Math.PI * 1e9;
export const MHZ = 2 * Math.PI * 1e6;
export const VELOCITY = 1.5e8;
export const SPACING = 30e-3;
export const KAPPA0 = 1 * MHZ;

export type GseParams = Readonly<{ fGHz: number; points: 1 | 3 }>;

export function gse(p: GseParams) {
  const one = complex(1),
    zero = complex(0);
  return solveGse({
    omega: p.fGHz * GHZ,
    velocityMPerS: VELOCITY,
    positionsM: [0, SPACING, 2 * SPACING],
    weights: p.points === 1 ? [one, zero, zero] : [one, one, one],
    referencePlaneM: 0,
    kappa0: KAPPA0,
    gammaInternal: 0.25 * MHZ,
    envelopeBandwidth: 0,
    configRevision: 1,
  });
}

/** Propagation phase between neighbouring contacts, φ = ωd/v (radians). */
export const phaseStep = (fGHz: number) => (fGHz * GHZ * SPACING) / VELOCITY;
