import { CONVENTIONS } from "./core/conventions.ts";
import { deepFreeze } from "./core/types.ts";
import { solveCpa } from "./models/cpa/solver.ts";
import type { CpaConfig } from "./models/cpa/model.ts";
import {
  solveWaveguideNetwork,
  type WaveguideRequest,
} from "./models/waveguide/solver.ts";
import { solveYig, type YigRequest } from "./models/yig/model.ts";
import { solveBandgap, type BandgapConfig } from "./models/bandgap/solver.ts";
import { solveGse, type GseConfig } from "./models/gse/solver.ts";
export type ModelInputs = {
  cpa: CpaConfig;
  waveguide: WaveguideRequest;
  yig: YigRequest;
  bandgap: BandgapConfig;
  gse: GseConfig;
};
const solvers = {
  cpa: solveCpa,
  waveguide: solveWaveguideNetwork,
  yig: solveYig,
  bandgap: solveBandgap,
  gse: solveGse,
};
const definitions = {
  cpa: {
    id: "qel.cpa.symmetric-through.single-mode",
    units: {
      omega: "rad/s",
      omega0: "rad/s",
      kappaExternal: "rad/s energy",
      gammaInternal: "rad/s energy",
      relativePhase: "rad",
    },
    limits: [
      "Single-mode symmetric through-background TCMT; not calibrated QEL geometry",
    ],
  },
  waveguide: {
    id: "qel.waveguide.network",
    units: { omega: "rad/s", lengthM: "m", velocityMPerS: "m/s" },
    limits: [
      "Complete 2-port scalar nondispersive TEM network; 4-port star via solveStar",
      "Open/short rho at the right reference plane only",
    ],
  },
  yig: {
    id: "qel.yig",
    units: {
      fieldT: "T",
      MsAM: "A/m",
      gammaAbs: "rad/(s T)",
      alpha: "dimensionless",
      time: "s",
      omegaC: "rad/s",
      omegaK: "rad/s",
      g: "rad/s",
      W: "sqrt(rad/s)",
      intrinsic: "rad/s energy",
    },
    limits: [
      "LLG, Kittel and passive cavity submodels have separate model IDs and assumptions",
      "Normalized magnetization, not an atomic trajectory",
    ],
  },
  bandgap: {
    id: "qel.bandgap.lossless-1d",
    units: { omega: "rad/s", thicknessM: "m", velocityMPerS: "m/s" },
    limits: ["1D lossless scalar TL/photonic, not a magnonic band structure"],
  },
  gse: {
    id: "qel.gse.one-mode-three-points.markov",
    units: {
      omega: "rad/s",
      kappa0: "rad/s energy",
      gammaInternal: "rad/s energy",
      positionsM: "m",
    },
    limits: [
      "One oscillator with three spatial couplings; Markov kernel only",
      "Full port scattering unavailable; no delayed time evolution",
    ],
  },
} as const;
export const MODEL_REGISTRY = deepFreeze(definitions);
/** Stable dispatch envelope. Older CPA result and APIs remain byte-for-byte compatible. */
export function solveModel<K extends keyof ModelInputs>(
  key: K,
  input: ModelInputs[K],
) {
  const solver = solvers[key] as unknown as (
    q: ModelInputs[K],
  ) => ReturnType<(typeof solvers)[K]>;
  const observables = solver(input);
  const def = definitions[key];
  const warnings =
    "validationWarnings" in observables ? observables.validationWarnings : [];
  return deepFreeze({
    modelId: "modelId" in observables ? observables.modelId : def.id,
    modelVersion: "1.0.0",
    configRevision: input.configRevision,
    physicsConvention: CONVENTIONS,
    inputParameters: structuredClone(input),
    parameterUnits: def.units,
    solverStatus: key === "gse" ? ("partial" as const) : ("solved" as const),
    observables,
    validationWarnings: warnings,
    modelLimitations: [
      ...def.limits,
      ...("limitations" in observables ? observables.limitations : []),
    ],
    visualizationMetadata: {
      schematic: true,
      calibratedGeometry: false,
      rendererIndependent: true,
    },
  });
}
