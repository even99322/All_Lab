import { initialVna, vnaReducer } from "./state";
import type { VnaConfig, VnaState } from "./state";
import { createTrace, traceFormats } from "./vnaTraceData";
import type { ZnaTrace, PortDelays } from "./vnaTraceData";
import type { ZnaUi } from "./znaControls";
export const recallMaxBytes = 256 * 1024;
export type RecallSettings = {
  kind: "qel-zna-trainer";
  version: 1;
  config: VnaConfig;
  traces: Omit<ZnaTrace, "memory">[];
  activeTrace: number;
  portDelays: PortDelays;
  delayEnabled: boolean;
  delayPort: number;
};
export function encodeRecall(ui: ZnaUi, s: VnaState): string {
  const config: VnaConfig = {
    start: s.start,
    stop: s.stop,
    points: s.points,
    bandwidth: s.bandwidth,
    power: s.power,
    averages: s.averages,
    averageEnabled: s.averageEnabled ?? true,
    parameter: s.parameter,
    format: s.format,
  };
  return JSON.stringify(
    {
      kind: "qel-zna-trainer",
      version: 1,
      config,
      traces: ui.traces.map(
        ({
          id,
          name,
          parameter,
          format,
          color,
          visible,
          division,
          reference,
          phaseOffset,
        }) => ({
          id,
          name,
          parameter,
          format,
          color,
          visible,
          division,
          reference,
          phaseOffset,
        }),
      ),
      activeTrace: ui.activeTrace,
      portDelays: ui.portDelays,
      delayEnabled: ui.delayEnabled,
      delayPort: ui.delayPort,
    } satisfies RecallSettings,
    null,
    2,
  );
}
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid settings");
  return value as Record<string, unknown>;
}
const finite = (v: unknown, min: number, max: number): v is number =>
  typeof v === "number" && Number.isFinite(v) && v >= min && v <= max;
export function decodeRecall(text: string): RecallSettings {
  if (new TextEncoder().encode(text).length > recallMaxBytes)
    throw new Error("File too large");
  const raw = object(JSON.parse(text));
  if (raw.kind !== "qel-zna-trainer" || raw.version !== 1)
    throw new Error("Unsupported trainer file");
  const c = object(raw.config);
  const config: VnaConfig = {
    start: c.start as number,
    stop: c.stop as number,
    points: c.points as number,
    bandwidth: c.bandwidth as number,
    power: c.power as number,
    averages: c.averages as number,
    averageEnabled: c.averageEnabled as boolean,
    parameter: c.parameter as VnaConfig["parameter"],
    format: c.format as VnaConfig["format"],
  };
  if (
    ![
      config.start,
      config.stop,
      config.points,
      config.bandwidth,
      config.power,
      config.averages,
    ].every(Number.isFinite) ||
    typeof config.averageEnabled !== "boolean"
  )
    throw new Error("Invalid sweep");
  // Validate the complete candidate atomically, including its frequency window.
  if (
    vnaReducer(
      { ...initialVna, ...config },
      { type: "setting", key: "points", value: config.points },
    ).note === "vnaBounds"
  )
    throw new Error("Invalid sweep");
  if (
    !Array.isArray(raw.traces) ||
    raw.traces.length < 1 ||
    raw.traces.length > 8
  )
    throw new Error("Invalid traces");
  const traces = raw.traces.map((v) => {
    const t = object(v);
    if (
      !finite(t.id, 1, 1000000) ||
      !Number.isInteger(t.id) ||
      typeof t.name !== "string" ||
      !/^Trc[0-9]+$/.test(t.name) ||
      t.name !== `Trc${t.id}` ||
      typeof t.color !== "string" ||
      !/^#[0-9a-f]{6}$/i.test(t.color) ||
      typeof t.visible !== "boolean" ||
      !["S11", "S21", "S12", "S22"].includes(String(t.parameter)) ||
      !traceFormats.some((f) => f.id === t.format) ||
      !finite(t.division, 1e-9, 1e6) ||
      !finite(t.reference, -1e6, 1e6) ||
      !finite(t.phaseOffset, -360, 360)
    )
      throw new Error("Invalid trace");
    return {
      ...createTrace(
        t.id,
        t.parameter as ZnaTrace["parameter"],
        t.format as ZnaTrace["format"],
      ),
      name: t.name,
      color: t.color,
      visible: t.visible,
      division: t.division,
      reference: t.reference,
      phaseOffset: t.phaseOffset,
    };
  });
  if (
    new Set(traces.map((t) => t.id)).size !== traces.length ||
    !traces.some((t) => t.id === raw.activeTrace)
  )
    throw new Error("Invalid active trace");
  const delays = object(raw.portDelays),
    portDelays: PortDelays = {};
  for (const port of [1, 2, 3, 4]) {
    if (!finite(delays[port], -20, 20)) throw new Error("Invalid delay");
    portDelays[port] = delays[port] as number;
  }
  if (
    typeof raw.delayEnabled !== "boolean" ||
    ![1, 2, 3, 4].includes(raw.delayPort as number)
  )
    throw new Error("Invalid compensation");
  return {
    kind: "qel-zna-trainer",
    version: 1,
    config,
    traces,
    activeTrace: raw.activeTrace as number,
    portDelays,
    delayEnabled: raw.delayEnabled,
    delayPort: raw.delayPort as number,
  };
}
export function applyRecall(
  settings: RecallSettings,
  ui: ZnaUi,
): { ui: ZnaUi; state: VnaState } {
  const active = settings.traces.find((t) => t.id === settings.activeTrace)!;
  return {
    state: {
      ...initialVna,
      ...settings.config,
      parameter: active.parameter,
      format: active.format,
      marker: (settings.config.start + settings.config.stop) / 2,
      rf: false,
      continuous: false,
      capture: null,
      count: 0,
      standards: [],
      calibration: {
        ...initialVna.calibration,
        ports: [...initialVna.calibration.ports],
      },
    },
    ui: {
      ...ui,
      traces: settings.traces.map((t) => ({ ...t, memory: null })),
      activeTrace: active.id,
      nextTraceId: Math.max(...settings.traces.map((t) => t.id)) + 1,
      division: active.division,
      reference: active.reference,
      portDelays: { ...settings.portDelays },
      delayEnabled: settings.delayEnabled,
      delayPort: settings.delayPort,
      field: null,
      entry: null,
      memory: null,
      info: "recalled",
    },
  };
}
