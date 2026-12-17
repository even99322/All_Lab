import {
  add,
  complex,
  divide,
  modulusSquared,
  phasor,
  scale,
  subtract,
} from "../../core/complex.ts";
import { withinTolerance } from "../../core/conventions.ts";
import { PhysicsNumericalError } from "../../core/errors.ts";
import {
  matrixVector,
  singularValues2,
  vectorPower,
  type Matrix2,
  type Vector2,
} from "../../core/matrix.ts";
import { deepFreeze } from "../../core/types.ts";
import {
  CPA_MODEL_ID,
  CPA_MODEL_REVISION,
  type CpaConfig,
  type CpaResult,
} from "./model.ts";
import { configurationWarnings, validateCpaConfig } from "./validation.ts";

export function solveCpa(input: CpaConfig): CpaResult {
  const config = validateCpaConfig(input),
    warnings = configurationWarnings(config);
  const {
    omega,
    omega0,
    kappaExternal: k,
    gammaInternal: g,
    inputAmplitudeRatio: q,
    inputPower: p,
  } = config;
  const detuning = omega - omega0,
    rateScale = Math.max(k, g, Math.abs(detuning));
  const h = Math.hypot(1, q),
    rootP = Math.sqrt(p);
  const a: Vector2 = [
    complex(rootP / h),
    scale(phasor(config.relativePhase), (q / h) * rootP),
  ];
  const incidentPower = vectorPower(a);
  if (p > 0 && incidentPower === 0)
    throw new PhysicsNumericalError(
      "Nonzero input power is below representable split-port power",
    );
  let r = complex(0),
    t = complex(1),
    even = complex(1),
    x = complex(0);
  if (k > 0) {
    const kn = k / rateScale,
      gn = g / rateScale,
      dn = detuning / rateScale;
    if (
      (k > 0 && (kn === 0 || kn / 2 === 0)) ||
      (g > 0 && (gn === 0 || gn / 2 === 0)) ||
      (detuning !== 0 && dn === 0)
    )
      warnings.push({
        code: "SCALED_UNDERFLOW",
        severity: "numerical",
        message:
          "A scaled contribution is below Float64 range; no artificial loss or clipping was applied.",
      });
    const denominator = complex((kn + gn) / 2, -dn);
    r = divide(complex(-kn / 2), denominator);
    // Equivalent to 1+r, without cancellation of nearly zero transmission.
    t = divide(complex(gn / 2, -dn), denominator);
    even = divide(complex((gn - kn) / 2, -dn), denominator);
    x = scale(
      divide(add(a[0], a[1]), denominator),
      (Math.sqrt(k) / rateScale) * Math.SQRT1_2,
    );
  }
  const s: Matrix2 = [
    [r, t],
    [t, r],
  ];
  const outgoing = matrixVector(s, a) as unknown as Vector2;
  const port1OutputPower = modulusSquared(outgoing[0]),
    port2OutputPower = modulusSquared(outgoing[1]);
  const outgoingPower = vectorPower(outgoing),
    fluxDeficitPower = incidentPower - outgoingPower;
  // Compute the independent material-loss channel BEFORE squaring x.
  // sqrt(g)*x stays representable even when |x|² alone would overflow.
  const internalDissipationPower = modulusSquared(scale(x, Math.sqrt(g)));
  // γ|x|² is an independent, well-conditioned absorbed power. Pin-Pout
  // loses significant digits for weak loss; expose that raw deficit separately.
  const absorbedPower = internalDissipationPower;
  const energyBalanceResidual = fluxDeficitPower - absorbedPower;
  const normalizedEnergyBalanceResidual =
    incidentPower === 0 ? null : energyBalanceResidual / incidentPower;
  const singularValues = singularValues2(s),
    passivityResidual = singularValues[1] ** 2 - 1;
  const outputRatio =
    incidentPower === 0 ? null : outgoingPower / incidentPower;
  const absorptionFraction = outputRatio === null ? null : 1 - outputRatio;
  if (
    !withinTolerance(singularValues[1] ** 2, 1) ||
    (outputRatio !== null &&
      outputRatio > 1 &&
      !withinTolerance(outputRatio, 1)) ||
    (normalizedEnergyBalanceResidual !== null &&
      !withinTolerance(normalizedEnergyBalanceResidual, 0))
  )
    throw new PhysicsNumericalError(
      "CPA passivity or independent energy-balance validation failed",
    );
  if (
    absorptionFraction !== null &&
    (absorptionFraction < 0 || absorptionFraction > 1)
  )
    warnings.push({
      code: "ABSORPTION_ROUNDOFF",
      severity: "numerical",
      message:
        "Raw absorption is outside [0,1] within the declared Float64 tolerance; it was not clipped.",
    });
  const oddInput = scale(subtract(a[0], a[1]), Math.SQRT1_2);
  const result: CpaResult = {
    modelId: CPA_MODEL_ID,
    modelRevision: CPA_MODEL_REVISION,
    configRevision: config.configRevision,
    validationStatus: "valid",
    config,
    detuning,
    scatteringMatrix: s,
    incidentAmplitudes: a,
    outgoingAmplitudes: outgoing,
    incidentPower,
    outgoingPower,
    absorbedPower,
    fluxDeficitPower,
    absorptionFraction,
    resonatorAmplitude: x,
    internalDissipationPower,
    port1OutputPower,
    port2OutputPower,
    passivityResidual,
    drivenPassivityResidual: outputRatio === null ? null : outputRatio - 1,
    energyBalanceResidual,
    normalizedEnergyBalanceResidual,
    cpaResidual: outputRatio === null ? null : Math.sqrt(outputRatio),
    cpaConditions: {
      normalizedDetuning: rateScale === 0 ? 0 : detuning / rateScale,
      normalizedLossMismatch:
        rateScale === 0 ? 0 : g / rateScale - k / rateScale,
      oddInputFraction:
        incidentPower === 0 ? null : modulusSquared(oddInput) / incidentPower,
      minimumOutputAmplitude: singularValues[0],
    },
    singularValues,
    eigenchannels: {
      even: {
        eigenvalue: even,
        vector: [complex(Math.SQRT1_2), complex(Math.SQRT1_2)],
      },
      odd: {
        eigenvalue: complex(-1),
        vector: [complex(Math.SQRT1_2), complex(-Math.SQRT1_2)],
      },
    },
    validationWarnings: warnings,
  };
  // Independent output identity from the driven mode and through background.
  if (k > 0 && incidentPower > 0) {
    const emitted = scale(x, Math.sqrt(k) * Math.SQRT1_2);
    const boundary = [subtract(a[1], emitted), subtract(a[0], emitted)];
    const error = Math.sqrt(
      vectorPower(boundary.map((z, i) => subtract(z, outgoing[i]!))) /
        incidentPower,
    );
    if (!withinTolerance(error, 0))
      throw new PhysicsNumericalError("CPA output boundary validation failed");
  }
  return deepFreeze(result);
}
