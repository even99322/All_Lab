import { solveCpa } from "../../physics/models/cpa/solver.ts";
import {
  scanCpa,
  linearSamples,
} from "../../physics/models/cpa/observables.ts";
import { cpaVisualization } from "../../physics/adapters/visualization.ts";
import {
  mhzToRadPerSecond,
  ghzToRadPerSecond,
} from "../../physics/core/units.ts";
export type CpaControls = Readonly<{
  detuning: number;
  phase: number;
  ratio: number;
  coupling: number;
  loss: number;
  revision: number;
}>;
export const INITIAL: CpaControls = {
  detuning: 0,
  phase: 0,
  ratio: 1,
  coupling: 2,
  loss: 2,
  revision: 0,
};
export const PRESETS = {
  ideal: INITIAL,
  opposite: { ...INITIAL, phase: 180 },
  single: { ...INITIAL, ratio: 0 },
  detuned: { ...INITIAL, detuning: 3 },
  loss: { ...INITIAL, loss: 0.5 },
  amplitude: { ...INITIAL, ratio: 0.35 },
} as const;
export type Preset = keyof typeof PRESETS;
export function calculateCpa(p: CpaControls) {
  const config = {
    frequencyUnit: "rad/s" as const,
    omega0: ghzToRadPerSecond(5),
    omega: ghzToRadPerSecond(5) + mhzToRadPerSecond(p.detuning),
    kappaExternal: mhzToRadPerSecond(p.coupling),
    gammaInternal: mhzToRadPerSecond(p.loss),
    relativePhase: ((p.phase % 360) * Math.PI) / 180,
    inputAmplitudeRatio: p.ratio,
    configRevision: p.revision,
  };
  const result = solveCpa(config);
  const span = Math.max(
    8,
    4 * (p.coupling + p.loss),
    Math.abs(p.detuning) * 1.2,
  );
  const values = linearSamples(-span, span, 801);
  const scan = scanCpa(
    config,
    "omega",
    values.map((x) => config.omega0 + mhzToRadPerSecond(x)),
  );
  const minRate = p.coupling + p.loss;
  return {
    result,
    visualization: cpaVisualization(result, result, {
      amplitudeDisplayGain: 1,
      displayAngularVelocityRadPerSecond: 1.2,
    }),
    scan,
    detunings: values,
    span,
    underResolved: minRate > 0 && (2 * span) / 800 > minRate / 10,
  };
}
