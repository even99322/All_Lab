import type { Complex } from "../../core/complex.ts";
import type { Matrix2, Vector2 } from "../../core/matrix.ts";
import type { PhysicsResultBase } from "../../core/types.ts";

export const CPA_MODEL_ID = "qel.cpa.symmetric-through.single-mode";
export const CPA_MODEL_REVISION = "1.0.0";
export type CpaConfig = Readonly<{
  frequencyUnit: "rad/s";
  omega0: number;
  omega: number;
  kappaExternal: number;
  gammaInternal: number;
  inputAmplitudeRatio: number;
  relativePhase: number;
  inputPower?: number;
  configRevision: number;
}>;
export type ValidatedCpaConfig = CpaConfig & Readonly<{ inputPower: number }>;
export type CpaResult = PhysicsResultBase &
  Readonly<{
    config: ValidatedCpaConfig;
    detuning: number;
    scatteringMatrix: Matrix2;
    incidentAmplitudes: Vector2;
    outgoingAmplitudes: Vector2;
    incidentPower: number;
    outgoingPower: number;
    absorbedPower: number;
    fluxDeficitPower: number;
    absorptionFraction: number | null;
    resonatorAmplitude: Complex;
    internalDissipationPower: number;
    port1OutputPower: number;
    port2OutputPower: number;
    passivityResidual: number;
    drivenPassivityResidual: number | null;
    energyBalanceResidual: number;
    normalizedEnergyBalanceResidual: number | null;
    cpaResidual: number | null;
    cpaConditions: Readonly<{
      normalizedDetuning: number;
      normalizedLossMismatch: number;
      oddInputFraction: number | null;
      minimumOutputAmplitude: number;
    }>;
    singularValues: readonly [number, number];
    eigenchannels: Readonly<{
      even: Readonly<{ eigenvalue: Complex; vector: Vector2 }>;
      odd: Readonly<{ eigenvalue: Complex; vector: Vector2 }>;
    }>;
  }>;
