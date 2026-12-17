import { unwrapDegrees } from "../instrument-studio/vnaTraceData";
import type { TracePoint } from "./model";

export const formats = ["db", "phase", "unwrap", "polar"] as const;
export type TraceFormat = (typeof formats)[number];
export type TraceConfig = {
  id: number;
  format: TraceFormat;
  source: "live" | "A" | "B";
  visible: boolean;
};
export type Scale = { min: number; max: number };
export type Scales = Record<TraceFormat, Scale>;
export type DisplayPoint = TracePoint & {
  value: number;
  re: number;
  im: number;
};
export type Series = TraceConfig & { points: DisplayPoint[] };
export const colors = [
  "#6bd3c5",
  "#59ade4",
  "#bd94eb",
  "#e8b05c",
  "#df85a7",
  "#8ebd67",
  "#cc9861",
  "#819fe8",
];
const lightColors = [
  "#08796d",
  "#236cb5",
  "#7950b3",
  "#97671a",
  "#af466d",
  "#577e31",
  "#9a612d",
  "#4a63a7",
];
export const traceColor = (id: number, light = false) =>
  (light ? lightColors : colors)[(id - 1) % colors.length]!;
export const defaultScales = (): Scales => ({
  db: { min: -45, max: 2 },
  phase: { min: -180, max: 180 },
  unwrap: { min: -360, max: 360 },
  polar: { min: -1, max: 1 },
});
export function displayPoints(
  points: TracePoint[],
  format: TraceFormat,
): DisplayPoint[] {
  const unwrapped =
    format === "unwrap" ? unwrapDegrees(points.map((p) => p.phase)) : [];
  return points.map((point, index) => {
    const radius = Math.pow(10, point.db / 20),
      angle = (point.phase * Math.PI) / 180;
    return {
      ...point,
      re: radius * Math.cos(angle),
      im: radius * Math.sin(angle),
      value:
        format === "db"
          ? point.db
          : format === "unwrap"
            ? unwrapped[index]!
            : point.phase,
    };
  });
}
export function autoScales(
  series: Series[],
  start: number,
  stop: number,
  previous = defaultScales(),
): Scales {
  const result = { ...previous };
  for (const format of formats) {
    const points = series
      .filter((s) => s.visible && s.format === format)
      .flatMap((s) => s.points)
      .filter(
        (p) =>
          p.frequency >= start &&
          p.frequency <= stop &&
          Number.isFinite(p.value) &&
          Number.isFinite(p.re) &&
          Number.isFinite(p.im),
      );
    if (!points.length) continue;
    if (format === "polar") {
      const maximum = Math.max(...points.map((p) => Math.hypot(p.re, p.im)));
      const radius = maximum > 0 ? maximum * 1.1 : 1;
      result.polar = { min: -radius, max: radius };
    } else {
      const min = Math.min(...points.map((p) => p.value)),
        max = Math.max(...points.map((p) => p.value));
      const padding = Math.max(max - min, Math.abs(max) * 0.02, 1) * 0.08;
      result[format] = { min: min - padding, max: max + padding };
    }
  }
  return result;
}
export const plotBox = {
  width: 900,
  height: 420,
  left: 64,
  top: 42,
  plotWidth: 664,
  plotHeight: 320,
};
export const compactPlotBox = {
  ...plotBox,
  width: 640,
  height: 430,
  left: 60,
  plotWidth: 420,
};
/** Equal pixel scale on both complex axes, independent of frequency/dB axes. */
export function polarCoordinates(
  re: number,
  im: number,
  radius: number,
  box = plotBox,
) {
  const { left, top, plotWidth, plotHeight } = box;
  const pixelRadius = Math.min(plotWidth, plotHeight) / 2;
  return {
    x: left + plotWidth / 2 + (re / radius) * pixelRadius,
    y: top + plotHeight / 2 - (im / radius) * pixelRadius,
  };
}
