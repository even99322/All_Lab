import { deepFreeze } from "../../core/types.ts";
import { PhysicsInputError, finite } from "../../core/errors.ts";
import { solveCpa } from "./solver.ts";
import type { CpaConfig } from "./model.ts";

export type CpaScanParameter =
  "omega" | "relativePhase" | "inputAmplitudeRatio" | "gammaInternal";
export const MAX_SCAN_SAMPLES = 20001;

export function scanCpa(
  config: CpaConfig,
  parameter: CpaScanParameter,
  values: readonly number[],
) {
  if (
    ![
      "omega",
      "relativePhase",
      "inputAmplitudeRatio",
      "gammaInternal",
    ].includes(parameter)
  )
    throw new PhysicsInputError("Unsupported CPA scan parameter");
  if (values.length === 0 || values.length > MAX_SCAN_SAMPLES)
    throw new PhysicsInputError(`Scan requires 1..${MAX_SCAN_SAMPLES} samples`);
  const points = values.map((value, index) => ({
    index,
    value,
    result: solveCpa({ ...config, [parameter]: value }),
  }));
  return deepFreeze({
    modelId: points[0]!.result.modelId,
    modelRevision: points[0]!.result.modelRevision,
    configRevision: config.configRevision,
    parameter,
    points,
  });
}

export function linearSamples(
  start: number,
  stop: number,
  count: number,
): readonly number[] {
  finite(start, "scan start");
  finite(stop, "scan stop");
  if (!Number.isSafeInteger(count) || count < 2 || count > MAX_SCAN_SAMPLES)
    throw new PhysicsInputError("Invalid linear sample count");
  // Convex interpolation avoids overflow in stop-start.
  return Object.freeze(
    Array.from({ length: count }, (_, i) =>
      i === 0
        ? start
        : i === count - 1
          ? stop
          : start * (1 - i / (count - 1)) + stop * (i / (count - 1)),
    ),
  );
}
