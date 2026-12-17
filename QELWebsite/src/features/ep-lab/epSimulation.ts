// Framework-free bridge between the EP solver and the animation/plots.
import {
  matchedInput,
  steadyState,
  summarize,
  transient,
  type EpConfig,
} from "../../physics/models/ep/model.ts";

export const MHZ = 2 * Math.PI * 1e6;
export const OMEGA0 = 2 * Math.PI * 5e9;

/** Exactly PT-balanced teaching configuration: Γ = γm/2 = 1.5 MHz·2π. */
export function teachingConfig(gOverEp: number): EpConfig {
  const gammaM = 3 * MHZ;
  return {
    omegaC: OMEGA0,
    omegaM: OMEGA0,
    kappa1: 2 * MHZ,
    kappa2: 2 * MHZ,
    kappaInt: 1 * MHZ,
    gammaM,
    g: gOverEp * (gammaM / 2),
  };
}

export type EpTrace = Readonly<{
  config: EpConfig;
  driveOffsetMHz: number;
  phase: "unbroken" | "exceptional" | "broken";
  duration: number;
  time: Float64Array;
  cavity: Float64Array;
  magnon: Float64Array;
  output: Float64Array;
  steadyOutput: number;
  steadyAbsorption: number;
  energyScale: number;
}>;

/**
 * Inputs switch on at t = 0 at the best-absorbing drive frequency
 * (the upper CPA zero when it is on the real axis, ω0 otherwise).
 */
export function computeTrace(gOverEp: number, samples = 480): EpTrace {
  const config = teachingConfig(gOverEp);
  const summary = summarize(config, 1e-6);
  const omega = summary.phase === "unbroken" ? summary.zeros[1].re : OMEGA0;
  const input = matchedInput(config);
  const duration = 14 / config.gammaM;
  const time = new Float64Array(samples),
    cavity = new Float64Array(samples),
    magnon = new Float64Array(samples),
    output = new Float64Array(samples);
  let energyScale = 0;
  for (let i = 0; i < samples; i++) {
    const t = (duration * i) / (samples - 1);
    const x = transient(config, omega, input, t);
    time[i] = t;
    cavity[i] = x.cavityEnergy;
    magnon[i] = x.magnonEnergy;
    output[i] = x.outputPower;
    energyScale = Math.max(energyScale, x.cavityEnergy, x.magnonEnergy);
  }
  const ss = steadyState(config, omega, input);
  return {
    config,
    driveOffsetMHz: (omega - OMEGA0) / MHZ,
    phase: summary.phase,
    duration,
    time,
    cavity,
    magnon,
    output,
    steadyOutput: ss.outputPower,
    steadyAbsorption: ss.absorption,
    energyScale: energyScale || 1,
  };
}

/** Matched-input absorption spectrum A(Δ) for a configuration. */
export function absorptionSpectrum(
  config: EpConfig,
  spanMHz: number,
  points = 401,
) {
  const input = matchedInput(config);
  return Array.from({ length: points }, (_, i) => {
    const d = -spanMHz + (2 * spanMHz * i) / (points - 1);
    return {
      x: d,
      y: steadyState(config, OMEGA0 + d * MHZ, input).absorption,
    };
  });
}
