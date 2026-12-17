import { enabledSoftTabs } from "./znaSofttools";
import {
  initialTraces,
  createTrace,
  traceFormats,
  traceData,
  circularFormat,
  traceValue,
} from "./vnaTraceData";
import type { ZnaTrace, PortDelays } from "./vnaTraceData";
import { vnaReducer, requiredCalStandards } from "./state";
import type { VnaState, VnaAction, VnaConfig } from "./state";
export type ZnaField =
  | "start"
  | "stop"
  | "center"
  | "span"
  | "power"
  | "bandwidth"
  | "averages"
  | "points"
  | "marker"
  | "step"
  | "delay"
  | "phaseOffset"
  | "division"
  | "reference";
export type ZnaUi = {
  power: boolean;
  remote: boolean;
  menu: string;
  field: ZnaField | null;
  entry: string | null;
  step: number;
  info: string;
  port: number | null;
  preset: boolean;
  division: number;
  reference: number;
  limitOn: boolean;
  limit: number;
  memory: VnaState | null;
  channel: number;
  plotZoom: boolean;
  traceVisible: boolean;
  traces: ZnaTrace[];
  activeTrace: number;
  nextTraceId: number;
  portDelays: PortDelays;
  delayEnabled: boolean;
  delayPort: number;
  softTabs: Record<string, string>;
};
export const initialZnaUi: ZnaUi = {
  power: false,
  remote: false,
  menu: "",
  field: null,
  entry: null,
  step: 0.001,
  info: "power",
  port: null,
  preset: false,
  division: 10,
  reference: 0,
  limitOn: false,
  limit: -15,
  memory: null,
  channel: 1,
  plotZoom: false,
  traceVisible: true,
  traces: initialTraces(),
  activeTrace: 1,
  nextTraceId: 3,
  portDelays: { 1: 0, 2: 0, 3: 0, 4: 0 },
  delayEnabled: true,
  delayPort: 1,
  softTabs: {},
};
export type ZnaKey = {
  id: string;
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  disabled?: boolean;
  slot?: string;
};
export const znaKeys: ZnaKey[] = [];
const key = (id: string, label: string, x: number, y: number, w = 42, h = 37) =>
  znaKeys.push({ id, label, x, y, w, h });
const groups = [
  ["Meas", "Format", "Scale", "Trace Config", "Line", "Marker"],
  ["Pwr Bw Avg", "Sweep", "Cal", "Channel Config", "Mode", "Offset Embed"],
];
groups.forEach((labels, g) =>
  labels.forEach((label, i) =>
    key(
      label,
      label,
      847 + (i % 3) * 47,
      90 + g * 108 + Math.floor(i / 3) * 42,
    ),
  ),
);
["Start", "Stop", "Center", "Span"].forEach((label, i) =>
  key(label, label, 1037 + (i % 2) * 49, 90 + Math.floor(i / 2) * 42),
);
["File Print", "DUT", "Applik", "Display", "Setup", "Preset"].forEach(
  (label, i) =>
    key(label, label, 1016 + (i % 3) * 43, 198 + Math.floor(i / 3) * 42, 39),
);
[
  "7",
  "8",
  "9",
  "4",
  "5",
  "6",
  "1",
  "2",
  "3",
  "0",
  ".",
  "−",
  "ESC",
  "⌫",
  "↵",
].forEach((label, i) =>
  key(label, label, 846 + (i % 3) * 46, 352 + Math.floor(i / 3) * 42),
);
key("Set to Marker", "Set to\nMarker", 1000, 352, 47);
key("Step Size", "Step\nSize", 1000, 394, 47);
key("up", "▲", 1010, 436, 39);
key("down", "▼", 1010, 478, 39);
key("x1", "x1", 976, 478, 24);
key("abc", "abc", 1000, 520, 47);
key("wheel", "", 1070, 440, 69, 191);
key("power", "POWER / Standby", 42, 689, 31, 28);
key("Go to Local", "Go to\nLocal", 698, 94, 93, 39);
key("remote-demo", "Remote", 788, 94, 78, 39);
key("Clear Error", "Clear Error\nMessages", 698, 139, 93, 39);
key("User Menu", "User\nMenu", 788, 139, 78, 39);
key("Update Display", "Update Display", 698, 180, 93, 28);
["On", "Once", "Off"].forEach((label, i) =>
  key(label, label, 698, 220 + i * 44, 93, 38),
);
[1, 3, 2, 4].forEach((n, i) =>
  key(`port-${n}`, `Port ${n}`, 148 + i * 274, 671, 63, 65),
);
[0, 1, 2].forEach((n) =>
  key(`usb-${n}`, `USB ${n + 1}`, 44, 590 + n * 26, 35, 17),
);
export const znaToolbar = [
  ["tb-undo", "Undo"],
  ["tb-redo", "Redo"],
  ["tb-zoom", "Zoom Select"],
  ["tb-reset-zoom", "Reset Zoom"],
  ["tb-maximize", "Maximize Diagram"],
  ["tb-trace", "Add Trace"],
  ["tb-marker", "Add Marker"],
  ["tb-delete", "Delete Trace"],
  ["tb-save", "Save Diagram"],
  ["tb-windows", "Windows Start"],
  ["tb-help", "Help"],
  ["tb-restart", "Restart Sweep"],
  ["tb-edit", "Diagram Editing"],
  ["tb-tools", "Measurement Setup"],
  ["tb-scpi", "SCPI Recorder"],
  ["tb-close", "Close Softtool"],
] as const;
znaToolbar.forEach(([id, label], i) =>
  key(id, label, 119 + i * 31, 72, 25, 23),
);
[
  ["menu-File", "File"],
  ["menu-Trace", "Trace"],
  ["menu-Channel", "Channel"],
  ["menu-Display", "Display"],
  ["menu-Application", "Application"],
  ["menu-System", "System"],
  ["menu-Help", "Help"],
].forEach(([id, label], i) => key(id!, label!, 127 + i * 68, 552, 63, 13));
export const frequencyFields = new Set<ZnaField>([
  "start",
  "stop",
  "center",
  "span",
  "marker",
]);
export const znaFieldUnit = (field: ZnaField) =>
  frequencyFields.has(field)
    ? "GHz"
    : field === "power"
      ? "dBm"
      : field === "bandwidth"
        ? "Hz"
        : field === "delay"
          ? "ns"
          : field === "phaseOffset"
            ? "°"
            : "";
export const activeZnaTrace = (ui: ZnaUi) =>
  ui.traces.find((t) => t.id === ui.activeTrace) ?? ui.traces[0]!;
export function znaFieldValue(s: VnaState, ui: ZnaUi, field: ZnaField): number {
  if (field === "delay") return ui.portDelays[ui.delayPort] ?? 0;
  if (field === "phaseOffset") return activeZnaTrace(ui).phaseOffset;
  if (field === "center") return (s.start + s.stop) / 2;
  if (field === "span") return s.stop - s.start;
  if (field === "step") return ui.step;
  if (field === "division" || field === "reference")
    return activeZnaTrace(ui)[field];
  return s[field];
}
export function znaMenuItems(
  ui: ZnaUi,
  s: VnaState,
): { id: string; label: string }[] {
  const items: Record<string, string[]> = {
    Meas: ["S11", "S21", "S12", "S22"],
    Format: traceFormats.map((f) => f.label),
    Scale: circularFormat(activeZnaTrace(ui).format)
      ? ["Auto Scale"]
      : activeZnaTrace(ui).format === "log"
        ? [
            "Auto Scale",
            "Scale/Div 5 dB",
            "Scale/Div 10 dB",
            "Reference 0 dB",
            "Reference -10 dB",
          ]
        : activeZnaTrace(ui).format === "phase"
          ? [
              "Auto Scale",
              "Scale/Div 45 °",
              "Scale/Div 90 °",
              "Reference 135 °",
              "Reference 0 °",
            ]
          : activeZnaTrace(ui).format === "unwrap"
            ? [
                "Auto Scale",
                "Scale/Div 180 °",
                "Scale/Div 360 °",
                "Reference 0 °",
              ]
            : [
                "Auto Scale",
                "Scale/Div 0.5 ns",
                "Scale/Div 1 ns",
                "Reference 0 ns",
                "Reference 2 ns",
              ],
    "Trace Config": [
      "Add Trace",
      "Delete Trace",
      "Show / Hide",
      "Data → Memory",
      "Clear Memory",
      ...ui.traces.map((t) => "Select " + t.name),
    ],
    Line: ["Limit Check ON", "Limit Check OFF", "Limit -15 dB", "Limit -25 dB"],
    Marker: ["Marker Frequency", "Min Search"],
    "Pwr Bw Avg": [
      "Source Power",
      "IF Bandwidth",
      "Averages",
      s.rf ? "RF Off All Channels" : "Enable RF (demo)",
    ],
    Stimulus: ["Start", "Stop", "Center", "Span"],
    Sweep: ["Points", "Continuous", "Single", "Hold"],
    Cal: [
      "Calibration Setup",
      "Measure Next",
      "Apply Calibration",
      s.calibration.correction ? "Correction OFF" : "Correction ON",
      "Clear Calibration",
    ],
    "Channel Config": ["Channel 1", "Channel 2", "Channel Manager"],
    Mode: ["S-parameter", "Frequency Conversion", "Spectrum (option)"],
    "Offset Embed": ["Electrical Delay", "De-embedding"],
    "Electrical Delay": [
      "Port Delay",
      "Phase Offset",
      "Auto Length",
      ui.delayEnabled ? "Compensation OFF" : "Compensation ON",
      "Phase Delay Plot",
      "Group Delay Plot",
    ],
    "File Print": ["Export demo CSV"],
    DUT: ["Two-port DUT"],
    Applik: ["Applications"],
    Display: ["Dual Window"],
    Setup: ["Instrument information"],
    Preset: ["Confirm Preset", "Cancel"],
    "User Menu": ["User menu information"],
  };
  return (items[ui.menu] ?? []).map((id) => ({
    id,
    label: id === "Port Delay" ? "Electrical Delay (ns)" : id,
  }));
}
const menus = [
  "Stimulus",
  "Meas",
  "Format",
  "Scale",
  "Trace Config",
  "Line",
  "Marker",
  "Pwr Bw Avg",
  "Sweep",
  "Cal",
  "Channel Config",
  "Mode",
  "Offset Embed",
  "File Print",
  "DUT",
  "Applik",
  "Display",
  "Setup",
  "Preset",
  "User Menu",
  "Electrical Delay",
];
const fields: Record<string, ZnaField> = {
  Start: "start",
  Stop: "stop",
  Center: "center",
  Span: "span",
  "Source Power": "power",
  "IF Bandwidth": "bandwidth",
  Averages: "averages",
  Points: "points",
  "Marker Frequency": "marker",
  "Step Size": "step",
  "Port Delay": "delay",
  "Phase Offset": "phaseOffset",
  "Scale Division": "division",
  "Reference Value": "reference",
};
export function operateZna(
  ui: ZnaUi,
  s: VnaState,
  id: string,
): { ui: ZnaUi; actions: VnaAction[] } {
  if (["Enter", "ENTER", "NumpadEnter"].includes(id)) id = "↵";
  const actions: VnaAction[] = [];
  const next = { ...ui, info: "" };
  const changeTrace = (change: Partial<ZnaTrace>) => {
    next.traces = next.traces.map((t) =>
      t.id === next.activeTrace ? { ...t, ...change } : t,
    );
  };
  const act = (a: VnaAction) => actions.push(a);
  if (id === "power") {
    if (ui.power) {
      act({ type: "hold" });
      if (s.rf) act({ type: "rf" });
    }
    return {
      ui: {
        ...ui,
        menu: "",
        field: null,
        entry: null,
        remote: false,
        power: !ui.power,
        info: ui.power ? "standby" : "ready",
      },
      actions,
    };
  }
  if (!ui.power) return { ui: { ...ui, info: "powerFirst" }, actions };
  if (id === "remote-demo")
    return {
      ui: {
        ...ui,
        remote: true,
        menu: "",
        field: null,
        entry: null,
        info: "remote",
      },
      actions,
    };
  if (id === "Go to Local")
    return { ui: { ...ui, remote: false, info: "local" }, actions };
  if (ui.remote) return { ui: { ...ui, info: "remoteLocked" }, actions };
  if (id.startsWith("tab:")) {
    const [, menu, tab] = id.split(":");
    return enabledSoftTabs[menu!]?.includes(tab!)
      ? {
          ui: {
            ...next,
            softTabs: { ...ui.softTabs, [menu!]: tab! },
            field: null,
            entry: null,
          },
          actions,
        }
      : { ui, actions };
  }
  if (id === "Average Toggle") {
    act({
      type: "setting",
      key: "averageEnabled",
      value: s.averageEnabled === false,
    });
    return { ui: next, actions };
  }
  if (id === "Average Reset") {
    act({ type: "resetAverage" });
    return { ui: next, actions };
  }
  if (id.startsWith("bw:")) {
    act({ type: "setting", key: "bandwidth", value: Number(id.slice(3)) });
    return { ui: next, actions };
  }
  if (id === "Next Delay Port")
    return { ui: { ...next, delayPort: (ui.delayPort % 4) + 1 }, actions };
  if (id === "Auto Scale Diagram") {
    let current = ui;
    for (const trace of ui.traces.filter((t) => t.visible))
      current = operateZna(
        { ...current, activeTrace: trace.id },
        s,
        "Auto Scale",
      ).ui;
    const active = current.traces.find((t) => t.id === ui.activeTrace)!;
    return {
      ui: {
        ...current,
        activeTrace: ui.activeTrace,
        division: active.division,
        reference: active.reference,
      },
      actions,
    };
  }
  if (id === "tb-zoom")
    return { ui: { ...next, plotZoom: true, info: "zoom" }, actions };
  if (id === "tb-reset-zoom")
    return { ui: { ...next, plotZoom: false, info: "resetZoom" }, actions };
  const direct = id.match(/^trace-(param|format)-(\d+):(.+)$/);
  if (direct) {
    const trace = ui.traces.find((t) => t.id === Number(direct[2]));
    if (!trace) return { ui, actions };
    const value = direct[3]!;
    if (direct[1] === "param" && ["S11", "S21", "S12", "S22"].includes(value)) {
      next.traces = ui.traces.map((t) =>
        t.id === trace.id
          ? { ...t, parameter: value as VnaConfig["parameter"] }
          : t,
      );
      if (trace.id === ui.activeTrace)
        act({ type: "setting", key: "parameter", value });
    } else if (
      direct[1] === "format" &&
      traceFormats.some((f) => f.id === value)
    ) {
      const defaults = createTrace(
        trace.id,
        trace.parameter,
        value as ZnaTrace["format"],
      );
      next.traces = ui.traces.map((t) =>
        t.id === trace.id
          ? {
              ...t,
              format: defaults.format,
              division: defaults.division,
              reference: defaults.reference,
            }
          : t,
      );
      if (trace.id === ui.activeTrace) {
        next.division = defaults.division;
        next.reference = defaults.reference;
        act({ type: "setting", key: "format", value });
      }
    }
    return { ui: next, actions };
  }
  if (id === "Add Trace" || id === "tb-trace") {
    if (ui.traces.length >= 8)
      return { ui: { ...ui, info: "traceCap" }, actions };
    const base = activeZnaTrace(ui);
    const trace = {
      ...createTrace(ui.nextTraceId, base.parameter, base.format),
      division: base.division,
      reference: base.reference,
      phaseOffset: base.phaseOffset,
    };
    return {
      ui: {
        ...next,
        traces: [...ui.traces, trace],
        activeTrace: trace.id,
        nextTraceId: trace.id + 1,
        menu: "Trace Config",
        field: null,
        entry: null,
        info: "traceAdded",
      },
      actions,
    };
  }
  if (
    id === "Delete Trace" ||
    id === "tb-delete" ||
    id.startsWith("delete-trace-")
  ) {
    if (ui.traces.length === 1)
      return { ui: { ...ui, info: "lastTrace" }, actions };
    const remove = id.startsWith("delete-trace-")
      ? Number(id.slice(13))
      : ui.activeTrace;
    const traces = ui.traces.filter((t) => t.id !== remove),
      active = traces.find((t) => t.id === ui.activeTrace) ?? traces[0]!;
    act({ type: "setting", key: "parameter", value: active.parameter });
    act({ type: "setting", key: "format", value: active.format });
    return {
      ui: {
        ...next,
        traces,
        activeTrace: active.id,
        division: active.division,
        reference: active.reference,
        info: "traceDeleted",
      },
      actions,
    };
  }
  if (id === "Show / Hide") {
    changeTrace({ visible: !activeZnaTrace(ui).visible });
    return { ui: next, actions };
  }
  if (id.startsWith("Select Trc") || id.startsWith("trace-select-")) {
    const trace = ui.traces.find(
      (t) => t.id === Number(id.replace(/^(Select Trc|trace-select-)/, "")),
    );
    if (!trace) return { ui, actions };
    act({ type: "setting", key: "parameter", value: trace.parameter });
    act({ type: "setting", key: "format", value: trace.format });
    return {
      ui: {
        ...next,
        activeTrace: trace.id,
        division: trace.division,
        reference: trace.reference,
        field: null,
        entry: null,
        info: "traceSelected",
      },
      actions,
    };
  }
  if (id.startsWith("trace-toggle-")) {
    const trace = ui.traces.find((t) => t.id === Number(id.slice(13)));
    return {
      ui: {
        ...next,
        traces: ui.traces.map((t) =>
          t.id === trace?.id ? { ...t, visible: !t.visible } : t,
        ),
      },
      actions,
    };
  }
  if (id.startsWith("delay-port-"))
    return {
      ui: {
        ...next,
        delayPort: Number(id.slice(11)),
        field: null,
        entry: null,
      },
      actions,
    };
  if (id === "Compensation ON" || id === "Compensation OFF")
    return { ui: { ...next, delayEnabled: id.endsWith("ON") }, actions };
  if (id === "Auto Length") {
    const trace = activeZnaTrace(ui),
      data = traceData(trace, s, ui.portDelays, true);
    if (data[0]?.aliased)
      return { ui: { ...ui, info: "delaySampling" }, actions };
    const first = data[0]!,
      last = data.at(-1)!;
    const residual =
      -(last.unwrapped - first.unwrapped) / (360 * (last.f - first.f));
    const port = Number(trace.parameter[1]);
    const factor = trace.parameter[1] === trace.parameter[2] ? 2 : 1;
    const delay = (ui.portDelays[port] ?? 0) + residual / factor;
    if (!Number.isFinite(delay) || Math.abs(delay) > 20)
      return { ui: { ...ui, info: "delayBounds" }, actions };
    return {
      ui: {
        ...next,
        portDelays: { ...ui.portDelays, [port]: delay },
        delayPort: port,
        delayEnabled: true,
        info: "autoLength",
      },
      actions,
    };
  }
  if (id === "Phase Delay Plot" || id === "Group Delay Plot")
    return operateZna(
      ui,
      s,
      id === "Phase Delay Plot" ? "Phase Delay" : "Group Delay",
    );
  if (id === "Calibration Setup")
    return { ui: { ...next, menu: "Cal", info: "calSetup" }, actions };
  if (id === "Measure Next") {
    const value = requiredCalStandards(s).find((v) => !s.standards.includes(v));
    if (value) act({ type: "cal", value });
    return { ui: next, actions };
  }
  if (id === "Correction ON" || id === "Correction OFF") {
    act({ type: "correction", value: id.endsWith("ON") });
    return { ui: next, actions };
  }
  if (id.startsWith("cal-standard:")) {
    act({ type: "cal", value: id.slice(13) });
    return { ui: next, actions };
  }
  if (id === "tb-restart") {
    act({ type: "single" });
    return { ui: { ...next, traceVisible: true }, actions };
  }
  const shortcut: Record<string, string> = {
    "tb-marker": "Marker",
    "tb-tools": "Mode",
    "tb-edit": "Display",
    "tb-close": "ESC",
    "menu-File": "File Print",
    "menu-Trace": "Meas",
    "menu-Channel": "Pwr Bw Avg",
    "menu-Display": "Display",
    "menu-Application": "Applik",
    "menu-System": "Setup",
  };
  if (id in shortcut) return operateZna(ui, s, shortcut[id]!);
  if (id === "ESC")
    return {
      ui: {
        ...ui,
        menu: "",
        field: null,
        entry: null,
        preset: false,
        info: "escape",
      },
      actions,
    };
  if (id === "Clear Error") return { ui: { ...ui, info: "clear" }, actions };
  if (menus.includes(id))
    return {
      ui: {
        ...next,
        menu: id,
        field: null,
        entry: null,
        preset: id === "Preset",
        port: null,
      },
      actions,
    };
  if (id in fields)
    return {
      ui: {
        ...next,
        field: fields[id]!,
        menu: ["Start", "Stop", "Center", "Span"].includes(id)
          ? "Stimulus"
          : ui.menu,
        entry: null,
        info: "edit",
      },
      actions,
    };
  if (/^port-/.test(id))
    return {
      ui: { ...next, port: Number(id.slice(5)), info: "port" },
      actions,
    };
  if (/^usb-/.test(id)) return { ui: { ...next, info: "usb" }, actions };
  if (id === "Confirm Preset") {
    act({ type: "reset" });
    return {
      ui: {
        ...initialZnaUi,
        traces: initialTraces(),
        portDelays: { 1: 0, 2: 0, 3: 0, 4: 0 },
        power: true,
        info: "preset",
      },
      actions,
    };
  }
  if (id === "Cancel")
    return { ui: { ...next, preset: false, menu: "" }, actions };
  if (["S11", "S21", "S12", "S22"].includes(id)) {
    next.traceVisible = true;
    changeTrace({ parameter: id as VnaConfig["parameter"], visible: true });
    act({ type: "setting", key: "parameter", value: id });
  } else if (traceFormats.some((f) => f.label === id) || id === "Log Mag") {
    const format = traceFormats.find((f) => f.label === id)?.id ?? "log";
    const defaults = createTrace(
      ui.activeTrace,
      activeZnaTrace(ui).parameter,
      format,
    );
    changeTrace({
      format,
      division: defaults.division,
      reference: defaults.reference,
    });
    next.division = defaults.division;
    next.reference = defaults.reference;
    act({ type: "setting", key: "format", value: format });
  } else if (id === "Enable RF (demo)" || id === "RF Off All Channels")
    act({ type: "rf" });
  else if (id === "Single" || id === "Once") act({ type: "single" });
  else if (id === "Continuous" || id === "On") act({ type: "continuous" });
  else if (id === "Hold" || id === "Off") act({ type: "hold" });
  else if (id === "Clear Calibration") act({ type: "clearCal" });
  else if (id === "Apply TOSM (demo)" || id === "Apply Calibration")
    act({ type: "applyCal" });
  else if (requiredCalStandards(s).includes(id))
    act({ type: "cal", value: id });
  else if (id === "Auto Scale") {
    const trace = activeZnaTrace(ui);
    if (!circularFormat(trace.format)) {
      const values = traceData(trace, s, ui.portDelays, ui.delayEnabled).map(
        (p) => traceValue(p, trace.format),
      );
      const hi = Math.max(...values),
        lo = Math.min(...values);
      const division = Number(
        Math.max(
          (hi - lo) / 6,
          trace.format.endsWith("delay") ||
            ["real", "imag"].includes(trace.format)
            ? 0.001
            : 1,
        ).toPrecision(3),
      );
      next.division = division;
      next.reference = Math.ceil(hi / division) * division - division;
    }
    changeTrace({ division: next.division, reference: next.reference });
    next.info = "scale";
  } else if (id.startsWith("Scale/Div")) {
    next.division = Number(id.split(" ")[1]);
    changeTrace({ division: next.division, reference: next.reference });
    next.info = "scale";
  } else if (id.startsWith("Reference")) {
    next.reference = Number(id.split(" ")[1]);
    changeTrace({ division: next.division, reference: next.reference });
    next.info = "scale";
  } else if (id === "Limit Check ON" || id === "Limit Check OFF")
    next.limitOn = id.endsWith("ON");
  else if (id.startsWith("Limit -")) next.limit = id.includes("25") ? -25 : -15;
  else if (id === "Data → Memory") {
    if (s.capture) {
      next.memory = { ...s, capture: { ...s.capture } };
      changeTrace({
        memory: {
          config: { ...s.capture },
          count: s.count,
          parameter: activeZnaTrace(ui).parameter,
          phaseOffset: activeZnaTrace(ui).phaseOffset,
          portDelays: { ...ui.portDelays },
          delayEnabled: ui.delayEnabled,
        },
      });
      next.info = "memory";
    } else next.info = "acquireFirst";
  } else if (id === "Clear Memory") {
    next.memory = null;
    changeTrace({ memory: null });
  } else if (id === "Channel 1" || id === "Channel 2") {
    next.channel = 1;
    next.info = id;
  } else if (id === "Min Search") {
    const data = traceData(
      activeZnaTrace(ui),
      s,
      ui.portDelays,
      ui.delayEnabled,
    );
    const best = data.reduce(
      (best, p) => (p.db < best.db ? p : best),
      data[0]!,
    );
    act({ type: "marker", value: Math.max(s.start, Math.min(s.stop, best.f)) });
  } else if (id === "Set to Marker") {
    if (ui.field && frequencyFields.has(ui.field))
      next.entry = String(s.marker);
    else next.info = "markerUnavailable";
  } else if (id === "abc") {
    next.info = "abc";
    next.menu = "File Print";
    next.field = null;
    next.entry = null;
  } else if (/^[0-9.]$/.test(id) || id === "−" || id === "⌫") {
    if (!ui.field) next.info = "selectField";
    else {
      let entry = ui.entry ?? "";
      if (id === "⌫") entry = entry.slice(0, -1);
      else if (id === "−")
        entry = entry.startsWith("-") ? entry.slice(1) : "-" + entry;
      else if (id !== "." || !entry.includes(".")) entry += id;
      next.entry = entry.slice(0, 18);
    }
  } else if (
    [
      "↵",
      "x1",
      "up",
      "down",
      "wheel-up",
      "wheel-down",
      "GHz",
      "MHz",
      "kHz",
      "Hz",
    ].includes(id)
  ) {
    if (!ui.field) next.info = "selectField";
    else {
      const field = ui.field;
      let value =
        ui.entry === null
          ? znaFieldValue(s, ui, field)
          : Number(ui.entry.normalize("NFKC").replaceAll("−", "-").trim());
      if (ui.entry !== null && (!ui.entry.trim() || ui.entry === "-"))
        value = NaN;
      if (id === "x1" && frequencyFields.has(field)) value /= 1e9;
      if (frequencyFields.has(field) && ["MHz", "kHz", "Hz"].includes(id))
        value /= id === "MHz" ? 1e3 : id === "kHz" ? 1e6 : 1e9;
      if (["up", "down", "wheel-up", "wheel-down"].includes(id)) {
        value =
          znaFieldValue(s, ui, field) +
          (id.includes("down") ? -1 : 1) * ui.step;
        value = Number(value.toFixed(10));
      }
      const seq: VnaAction[] = [];
      if (field === "division" || field === "reference") {
        if (
          !Number.isFinite(value) ||
          Math.abs(value) > 1e6 ||
          (field === "division" && value <= 0)
        )
          next.info = "invalid";
        else {
          next[field] = value;
          changeTrace({ [field]: value });
          next.entry = null;
        }
      } else if (field === "delay" || field === "phaseOffset") {
        if (
          !Number.isFinite(value) ||
          Math.abs(value) > (field === "delay" ? 20 : 360)
        )
          next.info = "delayBounds";
        else {
          if (field === "delay")
            next.portDelays = { ...ui.portDelays, [ui.delayPort]: value };
          else changeTrace({ phaseOffset: value });
          next.entry = null;
          next.info = "delayApplied";
        }
      } else if (field === "step") {
        if (Number.isFinite(value) && value > 0) next.step = value;
        else next.info = "invalid";
      } else if (field === "marker") seq.push({ type: "marker", value });
      else if (field === "center" || field === "span") {
        const center = field === "center" ? value : (s.start + s.stop) / 2;
        const span = field === "span" ? value : s.stop - s.start;
        const start = center - span / 2,
          stop = center + span / 2;
        if (!Number.isFinite(value) || start < 4 || stop > 8 || span <= 0)
          next.info = "invalid";
        else if (start < s.start) {
          seq.push(
            { type: "setting", key: "start", value: start },
            { type: "setting", key: "stop", value: stop },
          );
        } else
          seq.push(
            { type: "setting", key: "stop", value: stop },
            { type: "setting", key: "start", value: start },
          );
      } else
        seq.push({ type: "setting", key: field as keyof VnaConfig, value });
      let result = s;
      for (const a of seq) result = vnaReducer(result, a);
      if (["invalidNumber", "vnaBounds"].includes(result.note) && seq.length)
        next.info = "invalid";
      else {
        actions.push(...seq);
        if (!["invalid", "delayBounds"].includes(next.info)) {
          next.entry = null;
          next.info = "applied";
        }
      }
    }
  } else if (id === "Update Display") next.info = "display";
  else next.info = id;
  return { ui: next, actions };
}
