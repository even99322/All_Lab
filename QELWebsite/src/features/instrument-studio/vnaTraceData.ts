import { vnaResponse } from "./state";
import type { VnaConfig, VnaState } from "./state";
export type VnaFormat =
  | "log"
  | "phase"
  | "unwrap"
  | "smith"
  | "polar"
  | "real"
  | "imag"
  | "phase-delay"
  | "group-delay";
export const traceFormats: { id: VnaFormat; label: string; unit: string }[] = [
  { id: "log", label: "dB Mag", unit: "dB" },
  { id: "phase", label: "Phase", unit: "°" },
  { id: "unwrap", label: "Unwrap Phase", unit: "°" },
  { id: "smith", label: "Smith", unit: "Γ" },
  { id: "polar", label: "Polar", unit: "linear" },
  { id: "real", label: "Real", unit: "linear" },
  { id: "imag", label: "Imag", unit: "linear" },
  { id: "phase-delay", label: "Phase Delay", unit: "ns" },
  { id: "group-delay", label: "Group Delay", unit: "ns" },
];
export const traceColors = [
  "#a3e985",
  "#69d4ed",
  "#efc569",
  "#b5a1f4",
  "#f692ba",
  "#ffae78",
  "#8caaff",
  "#e1eee9",
];
export type PortDelays = Record<number, number>;
export type TraceMemory = {
  config: VnaConfig;
  count: number;
  parameter: VnaConfig["parameter"];
  phaseOffset: number;
  portDelays: PortDelays;
  delayEnabled: boolean;
};
export type ZnaTrace = {
  id: number;
  name: string;
  parameter: VnaConfig["parameter"];
  format: VnaFormat;
  color: string;
  visible: boolean;
  division: number;
  reference: number;
  phaseOffset: number;
  memory: TraceMemory | null;
};
export const createTrace = (
  id: number,
  parameter: VnaConfig["parameter"] = "S21",
  format: VnaFormat = "log",
): ZnaTrace => ({
  id,
  name: `Trc${id}`,
  parameter,
  format,
  color: traceColors[(id - 1) % traceColors.length]!,
  visible: true,
  division:
    format === "phase"
      ? 45
      : format === "unwrap"
        ? 180
        : format === "group-delay"
          ? 1
          : format === "phase-delay"
            ? 0.5
            : format === "real" || format === "imag"
              ? 0.25
              : 10,
  reference:
    format === "phase"
      ? 135
      : format === "group-delay"
        ? 4
        : format === "phase-delay"
          ? 2
          : format === "real" || format === "imag"
            ? 0.75
            : 0,
  phaseOffset: 0,
  memory: null,
});
export const initialTraces = () => [
  createTrace(1, "S21"),
  createTrace(2, "S11"),
];
export const wrapDegrees = (v: number) =>
  ((((v + 180) % 360) + 360) % 360) - 180;
export function unwrapDegrees(values: readonly number[]): number[] {
  if (!values.length) return [];
  const out = [values[0]!];
  for (let i = 1; i < values.length; i++)
    out.push(out[i - 1]! + wrapDegrees(values[i]! - values[i - 1]!));
  return out;
}
export function derivativeDelay(
  frequencies: readonly number[],
  phases: readonly number[],
): number[] {
  return phases.map((_, i) => {
    const a = Math.max(0, i - 1),
      b = Math.min(phases.length - 1, i + 1);
    const df = frequencies[b]! - frequencies[a]!;
    return df > 0 ? -(phases[b]! - phases[a]!) / (360 * df) : 0;
  });
}
export function pathDelay(parameter: string, delays: PortDelays): number {
  const receive = Number(parameter[1]),
    source = Number(parameter[2]);
  return (delays[receive] ?? 0) + (delays[source] ?? 0);
}
export type TraceSample = {
  f: number;
  db: number;
  phase: number;
  unwrapped: number;
  re: number;
  im: number;
  phaseDelay: number;
  groupDelay: number;
  aliased: boolean;
};
export function traceSamples(
  trace: ZnaTrace,
  config: VnaConfig,
  count: number,
  portDelays: PortDelays,
  delayEnabled = true,
): TraceSample[] {
  const f = Array.from(
    { length: config.points },
    (_, i) =>
      config.start + (i / (config.points - 1)) * (config.stop - config.start),
  );
  // Explicit synthetic cable parameters; these are not measured lab delays.
  const fixture = pathDelay(trace.parameter, {
    1: 0.65,
    2: 0.45,
    3: 0.5,
    4: 0.5,
  });
  const correction = delayEnabled ? pathDelay(trace.parameter, portDelays) : 0;
  const raw = f.map((f) => {
    const r = vnaResponse(f, { ...config, parameter: trace.parameter }, count);
    const angle =
      r.phase - 360 * f * (fixture - correction) + trace.phaseOffset;
    const radians = (angle * Math.PI) / 180;
    const magnitude = 10 ** (r.db / 20);
    return {
      f,
      db: r.db,
      phase: wrapDegrees(angle),
      analyticalPhase: angle,
      re: magnitude * Math.cos(radians),
      im: magnitude * Math.sin(radians),
    };
  });
  const aliased = raw.some(
    (p, i) =>
      i > 0 && Math.abs(p.analyticalPhase - raw[i - 1]!.analyticalPhase) > 180,
  );
  const unwrapped = unwrapDegrees(raw.map((r) => r.phase));
  const group = derivativeDelay(f, unwrapped);
  return raw.map((r, i) => ({
    ...r,
    unwrapped: unwrapped[i]!,
    groupDelay: group[i]!,
    aliased,
    phaseDelay: -unwrapped[i]! / (360 * r.f),
  }));
}
export const traceValue = (p: TraceSample, format: VnaFormat) =>
  format === "log"
    ? p.db
    : format === "phase"
      ? p.phase
      : format === "unwrap"
        ? p.unwrapped
        : format === "real"
          ? p.re
          : format === "imag"
            ? p.im
            : format === "phase-delay"
              ? p.phaseDelay
              : format === "group-delay"
                ? p.groupDelay
                : Math.hypot(p.re, p.im);
export const circularFormat = (format: VnaFormat) =>
  format === "smith" || format === "polar";
export const formatLabel = (format: VnaFormat) =>
  traceFormats.find((f) => f.id === format)?.label ?? format;
export function traceData(
  trace: ZnaTrace,
  s: VnaState,
  delays: PortDelays,
  enabled: boolean,
  memory = false,
) {
  const m = memory ? trace.memory : null;
  return traceSamples(
    m
      ? { ...trace, parameter: m.parameter, phaseOffset: m.phaseOffset }
      : trace,
    m?.config ?? s.capture ?? s,
    m?.count ?? s.count,
    m?.portDelays ?? delays,
    m?.delayEnabled ?? enabled,
  );
}
export function markerSample(
  trace: ZnaTrace,
  s: VnaState,
  delays: PortDelays,
  enabled: boolean,
) {
  const values = traceData(trace, s, delays, enabled);
  return values.reduce(
    (best, p) =>
      Math.abs(p.f - s.marker) < Math.abs(best.f - s.marker) ? p : best,
    values[0]!,
  );
}
