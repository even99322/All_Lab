export type BackEmfInput = {
  inductanceMh: number;
  initialCurrentMa: number;
  fallTimeMs: number;
};
/** Constant-inductance, linear-current-fall model. This is an average magnitude, not a measured peak. */
export function backEmf({
  inductanceMh,
  initialCurrentMa,
  fallTimeMs,
}: BackEmfInput) {
  if (
    ![inductanceMh, initialCurrentMa, fallTimeMs].every(Number.isFinite) ||
    inductanceMh <= 0 ||
    initialCurrentMa < 0 ||
    fallTimeMs <= 0
  )
    return null;
  const voltageV = (inductanceMh * initialCurrentMa) / (1000 * fallTimeMs);
  const energyMj =
    (0.5 * inductanceMh * initialCurrentMa * initialCurrentMa) / 1e6;
  return Number.isFinite(voltageV) && Number.isFinite(energyMj)
    ? { voltageV, energyMj }
    : null;
}
export function emfNumber(value: number) {
  if (value === 0) return "0";
  if (value >= 1e6 || value < 0.00001) return value.toExponential(2);
  return Number(value.toPrecision(4)).toLocaleString("en-US", {
    maximumFractionDigits: 8,
  });
}
