/**
 * Label a grid line with its true value. Enough decimals to separate adjacent
 * lines (one more than the step needs), trailing zeros trimmed; never rounds a
 * line at 0.86 to "0.8" or 3.4 to "3".
 */
export function formatTick(value: number, step: number) {
  const size = Math.abs(step);
  const decimals =
    size > 0 && Number.isFinite(size)
      ? Math.min(4, Math.max(0, Math.ceil(-Math.log10(size)) + 1))
      : 2;
  const text = value.toFixed(decimals);
  const trimmed = text.includes(".") ? text.replace(/\.?0+$/, "") : text;
  return trimmed === "-0" ? "0" : trimmed;
}
