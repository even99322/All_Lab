import { argument } from "../core/complex.ts";
import { CONVENTIONS } from "../core/conventions.ts";
import { finite, PhysicsInputError } from "../core/errors.ts";
import {
  deepFreeze,
  matchesRevision,
  type ModelIdentity,
} from "../core/types.ts";
import type { CpaResult } from "../models/cpa/model.ts";

export type VisualizationScale = Readonly<{
  amplitudeDisplayGain: number;
  displayAngularVelocityRadPerSecond: number;
}>;

/** Data only. No renderer, animation, mutable clock or physical-result writes. */
export function cpaVisualization(
  result: CpaResult,
  expected: ModelIdentity,
  scale: VisualizationScale = {
    amplitudeDisplayGain: 1,
    displayAngularVelocityRadPerSecond: 1,
  },
) {
  if (result.validationStatus !== "valid" || !matchesRevision(result, expected))
    throw new PhysicsInputError("Stale or mismatched physics snapshot");
  finite(scale.amplitudeDisplayGain, "display gain");
  finite(scale.displayAngularVelocityRadPerSecond, "display angular velocity");
  if (
    scale.amplitudeDisplayGain <= 0 ||
    scale.displayAngularVelocityRadPerSecond < 0
  )
    throw new PhysicsInputError("Invalid visualization scale");
  return deepFreeze({
    modelId: result.modelId,
    modelRevision: result.modelRevision,
    configRevision: result.configRevision,
    physics: result,
    waves: {
      incident: result.incidentAmplitudes,
      outgoing: result.outgoingAmplitudes,
      incidentPhases: result.incidentAmplitudes.map(argument),
      outgoingPhases: result.outgoingAmplitudes.map(argument),
      relativePhase: result.config.relativePhase,
    },
    resonatorAmplitude: result.resonatorAmplitude,
    absorbedPower: result.absorbedPower,
    timeBasis: {
      convention: CONVENTIONS.time,
      kind: "monochromatic-steady-state" as const,
      referenceTimeSeconds: 0,
      carrierAngularFrequency: result.config.omega,
      transientDynamicsSolved: false,
    },
    portReferencePlanes: [
      { port: 1, label: "Port 1 / left", positionMetres: null },
      { port: 2, label: "Port 2 / right", positionMetres: null },
    ],
    portOutputLabels: ["Port 1 Output", "Port 2 Output"],
    units: CONVENTIONS,
    visualizationOnly: {
      ...scale,
      geometryScale: "illustrative; no calibrated dimensions",
      fieldCalibration: "normalized port waves; not local V/m or A/m",
      timeMapping:
        "Display phase speed is illustrative; not GHz real-time dynamics",
    },
    theory: {
      modelId: result.modelId,
      modelRevision: result.modelRevision,
      configRevision: result.configRevision,
      sourceIds: ["Phase1-S01", "Phase1-S06", "Phase1-S04"],
      scope:
        "Linear passive reciprocal symmetric single-mode through-background CPA; not a calibrated QEL device",
    },
    scientificWarnings: result.validationWarnings,
  });
}
