import { finite, PhysicsInputError } from "../../core/errors.ts";
import type { ScientificWarning } from "../../core/types.ts";
import type { CpaConfig, ValidatedCpaConfig } from "./model.ts";

export function validateCpaConfig(config: CpaConfig): ValidatedCpaConfig {
  if (config === null || typeof config !== "object")
    throw new PhysicsInputError("Expected CPA configuration object");
  if (config.frequencyUnit !== "rad/s")
    throw new PhysicsInputError("frequencyUnit must be rad/s");
  const inputPower = config.inputPower === undefined ? 1 : config.inputPower;
  for (const [name, value] of Object.entries({
    omega0: config.omega0,
    omega: config.omega,
    kappaExternal: config.kappaExternal,
    gammaInternal: config.gammaInternal,
    inputAmplitudeRatio: config.inputAmplitudeRatio,
    inputPower,
  })) {
    finite(value, name);
    if (value < 0) throw new PhysicsInputError(`${name} must be nonnegative`);
  }
  finite(config.relativePhase, "relativePhase");
  if (!Number.isSafeInteger(config.configRevision) || config.configRevision < 0)
    throw new PhysicsInputError(
      "configRevision must be a nonnegative safe integer",
    );
  // Explicit copy: future callers cannot mutate the config used by a result.
  return {
    frequencyUnit: "rad/s",
    omega0: config.omega0,
    omega: config.omega,
    kappaExternal: config.kappaExternal,
    gammaInternal: config.gammaInternal,
    inputAmplitudeRatio: config.inputAmplitudeRatio,
    relativePhase: config.relativePhase,
    inputPower,
    configRevision: config.configRevision,
  };
}
export function configurationWarnings(
  c: ValidatedCpaConfig,
): ScientificWarning[] {
  const warnings: ScientificWarning[] = [];
  const add = (
    code: string,
    severity: ScientificWarning["severity"],
    message: string,
  ) => warnings.push({ code, severity, message });
  if (c.kappaExternal === 0 && c.gammaInternal === 0 && c.omega === c.omega0)
    add(
      "UNDRIVEN_ISOLATED_MODE",
      "information",
      "Zero linewidth at resonance: transparent S; x=0 selects the initially unexcited branch. Free internal amplitude is not uniquely determined.",
    );
  if (c.inputPower === 0)
    add(
      "ZERO_INPUT",
      "information",
      "Absorption fraction and driven null residual are undefined for zero input.",
    );
  const width = c.kappaExternal / 2 + c.gammaInternal / 2;
  if (width > 0 && width <= Number.EPSILON * Math.max(c.omega, c.omega0))
    add(
      "FREQUENCY_RESOLUTION",
      "numerical",
      "Linewidth is at or below carrier Float64 spacing; rounded frequencies cannot encode arbitrary small detuning.",
    );
  if (
    c.omega0 === 0 ||
    width / c.omega0 > 0.05 ||
    Math.abs(c.omega - c.omega0) / c.omega0 > 0.05
  )
    add(
      "NARROWBAND_ASSUMPTION",
      "model",
      "This algebraic result is not evidence of physical validity outside the narrowband single-mode approximation.",
    );
  if (Math.abs(c.relativePhase) > 1e12)
    add(
      "LARGE_PHASE",
      "numerical",
      "Very large phase has limited input precision; use a physically reduced phase at the reference plane.",
    );
  if (
    [c.kappaExternal, c.gammaInternal, c.inputPower].some(
      (v) => v > 0 && v < 2.2250738585072014e-308,
    )
  )
    add(
      "SUBNORMAL_PARAMETERS",
      "numerical",
      "Subnormal parameters have reduced relative precision.",
    );
  return warnings;
}
