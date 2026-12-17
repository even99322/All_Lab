import type { ScenePose } from "./stages";
/** Shift the view frustum, keeping the real model and orbit target unaltered. */
export function framing(
  pose: ScenePose,
  width: number,
  height: number,
  exploring: boolean,
) {
  const portrait = width < 700 || height > width;
  const x = exploring || portrait ? 0.5 : pose.focusX;
  const y = exploring ? 0.5 : portrait && pose.effects < 0.5 ? 0.54 : 0.49;
  return { x, y, offsetX: width * (0.5 - x), offsetY: height * (0.5 - y) };
}

/** How visible the opening title copy is (matches its scroll fade-out). */
export function openingCopyVisibility(progress: number) {
  const fade = (progress - 0.045) / 0.075;
  return Number.isFinite(fade) ? 1 - Math.max(0, Math.min(1, fade)) : 1;
}

/**
 * Fit the projected opening overview into the screen area right of the title.
 * Inputs are screen fractions (0 = left edge, 1 = right edge). Returns a
 * uniform screen scale (<= 1, applied by moving the camera back) and a
 * horizontal frame shift. The model and its pose stay unchanged.
 */
export function openingFit(
  minX: number,
  maxX: number,
  focusX: number,
  reserve: number,
  right = 0.93,
  margin = 0.03,
) {
  const none = { scale: 1, shift: 0 };
  if (![minX, maxX, focusX, reserve].every(Number.isFinite)) return none;
  const left = reserve + margin;
  if (reserve <= 0 || minX >= left || maxX <= minX) return none;
  const available = right - left;
  if (available < 0.3) return none;
  const scale = Math.max(0.6, Math.min(1, available / (maxX - minX)));
  const scaledMin = focusX + (minX - focusX) * scale;
  const scaledMax = focusX + (maxX - focusX) * scale;
  const shift = Math.max(
    left - scaledMin,
    (left + right) / 2 - (scaledMin + scaledMax) / 2,
  );
  return { scale, shift: Math.max(0, shift) };
}
