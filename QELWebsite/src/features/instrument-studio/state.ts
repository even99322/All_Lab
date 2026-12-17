export type Instrument = "dc" | "vna" | "quantum";
export const dcCourseTarget = 140.33;
export const dcMaxCurrentStep = 1;
export type DcMode = "current" | "voltage";
export const currentRanges = [1, 10, 100, 200] as const;
export const voltageRanges = [0.01, 0.1, 1, 10, 30] as const;
export type DcState = {
  power: boolean;
  remote: boolean;
  rangeAccident: boolean;
  numLock: boolean;
  entry: string | null;
  screen: "source" | "limit" | "utility" | "setup" | "measure" | "program";
  mode: DcMode;
  range: number;
  level: number;
  target: number;
  limit: number;
  output: boolean;
  note: string;
  step: number;
  history: number[];
};
export const initialDc: DcState = {
  power: false,
  remote: false,
  rangeAccident: false,
  numLock: false,
  entry: null,
  screen: "source",
  mode: "current",
  range: 1,
  level: 0,
  target: 0,
  limit: 1,
  output: false,
  note: "dcReady",
  step: 1,
  history: [0],
};
export const dcMaximum = (state: Pick<DcState, "mode" | "range">) =>
  Math.min(state.range * 1.2, state.mode === "current" ? 200 : 30);
export type DcAction =
  | { type: "remote-demo" }
  | { type: "repeat-key"; value: string; ceiling?: number }
  | { type: "range-accident" }
  | { type: "key"; value: string }
  | { type: "mode"; value: "V" | "mV" | "mA" }
  | { type: "range"; value: number }
  | { type: "level" | "limit" | "step" | "target"; value: number }
  | { type: "output" | "reset" };
export function dcReducer(s: DcState, a: DcAction): DcState {
  if (a.type === "remote-demo")
    return s.power
      ? {
          ...s,
          remote: true,
          entry: null,
          screen: "source",
          note: "remoteDemo",
        }
      : { ...s, note: "powerOff" };
  if (a.type === "repeat-key") {
    const next = dcKey(s, a.value);
    return a.ceiling !== undefined && next.level > a.ceiling ? s : next;
  }
  if (a.type === "range-accident") {
    if (s.remote) return { ...s, note: "remoteLocked" };
    if (
      !s.power ||
      s.remote ||
      !s.output ||
      s.mode !== "current" ||
      s.range !== 200 ||
      Math.abs(s.level - dcCourseTarget) > 0.000001
    )
      return { ...s, note: "accidentPrerequisite" };
    return {
      ...s,
      range: 100,
      level: 0,
      target: 0,
      entry: null,
      screen: "source",
      rangeAccident: true,
      note: "rangeAccident",
      history: [...s.history, 0].slice(-40),
    };
  }
  if (a.type === "key") return dcKey(s, a.value);
  if (!s.power && a.type !== "reset") return { ...s, note: "powerOff" };
  if (s.remote && a.type !== "reset") return { ...s, note: "remoteLocked" };
  if (a.type === "reset")
    return s.output && s.level !== 0
      ? { ...s, note: "rampDown" }
      : { ...initialDc, history: [0] };
  if (a.type === "output") {
    if (s.level !== 0)
      return { ...s, note: s.output ? "rampDown" : "zeroOnFirst" };
    return {
      ...s,
      output: !s.output,
      note: s.output ? "outputOff" : "outputOn",
    };
  }
  if (a.type === "mode") {
    if (s.output) return { ...s, note: "rangeLocked" };
    const mode = a.value === "mA" ? "current" : "voltage";
    return {
      ...s,
      mode,
      range: a.value === "mA" ? 1 : a.value === "mV" ? 0.01 : 1,
      level: 0,
      target: 0,
      limit: mode === "current" ? 30 : 10,
      history: [0],
      step: mode === "current" ? 0.1 : 0.01,
      note: "modeSet",
    };
  }
  if (!("value" in a)) return s;
  if (!Number.isFinite(a.value)) return { ...s, note: "invalidNumber" };
  if (a.type === "range") {
    if (s.output) return { ...s, note: "rangeLocked" };
    const ranges: readonly number[] =
      s.mode === "current" ? currentRanges : voltageRanges;
    if (!ranges.includes(a.value)) return { ...s, note: "invalidNumber" };
    return { ...s, range: a.value, level: 0, target: 0, note: "rangeSet" };
  }
  if (a.type === "target") {
    if (a.value < 0 || a.value > dcMaximum(s)) return { ...s, note: "dcCap" };
    return { ...s, target: a.value, note: "targetSet" };
  }
  if (a.type === "level") {
    if (a.value < 0 || a.value > dcMaximum(s)) return { ...s, note: "dcCap" };
    if (!s.output && a.value !== 0) return { ...s, note: "zeroOnFirst" };
    const resolution = dcDigits(s)[5]!;
    const level =
      Math.round(Math.round(a.value / resolution) * resolution * 1e9) / 1e9;
    if (
      s.mode === "current" &&
      Math.abs(level - s.level) > dcMaxCurrentStep + 1e-9
    )
      return { ...s, note: "dcJumpBlocked" };
    return {
      ...s,
      level,
      history: [...s.history, level].slice(-40),
      note: "levelSet",
    };
  }
  if (a.type === "limit") {
    if (s.output) return { ...s, note: "rangeLocked" };
    if (s.mode === "voltage" && s.range < 1)
      return { ...s, note: "fixedLimit" };
    const max = s.mode === "current" ? 30 : 200;
    if (!Number.isInteger(a.value) || a.value < 1 || a.value > max)
      return { ...s, note: "dcCap" };
    return { ...s, limit: a.value, note: "limitSet" };
  }
  if (a.value < dcDigits(s)[5]! || a.value > dcMaximum(s))
    return { ...s, note: "invalidNumber" };
  if (s.mode === "current" && a.value > dcMaxCurrentStep)
    return { ...s, note: "dcJumpBlocked" };
  return { ...s, step: a.value, note: "stepSet" };
}

export function dcDigits(s: Pick<DcState, "mode" | "range">) {
  const displayRange =
    s.mode === "voltage" && s.range < 1 ? s.range * 1000 : s.range;
  const places = Math.max(0, Math.floor(Math.log10(displayRange)));
  return Array.from(
    { length: 6 },
    (_, i) =>
      Number(`1e${places - i}`) / // exact powers of ten (Math.pow(10, -4) is not exact)
      (s.mode === "voltage" && s.range < 1 ? 1000 : 1),
  );
}
export function dcReadout(s: DcState) {
  const unit = s.mode === "current" ? "mA" : s.range < 1 ? "mV" : "V";
  const scale = unit === "mV" ? 1000 : 1;
  const decimals = Math.round(-Math.log10(dcDigits(s)[5]! * scale));
  return { unit, value: (s.level * scale).toFixed(decimals).padStart(7, "0") };
}
function dcKey(s: DcState, key: string): DcState {
  if (key === "power") {
    if (s.output && s.level !== 0) return { ...s, note: "rampDown" };
    return {
      ...s,
      power: !s.power,
      remote: false,
      output: false,
      numLock: false,
      entry: null,
      screen: "source",
      note: s.power ? "powerOff" : "dcReady",
    };
  }
  if (!s.power) return { ...s, note: "powerOff" };
  if (key === "esc")
    return {
      ...s,
      remote: false,
      entry: null,
      screen: "source",
      note: s.remote ? "returnedLocal" : "escCleared",
    };
  if (s.remote) return { ...s, note: "remoteLocked" };
  if (key === "output") return dcReducer(s, { type: "output" });
  if (key === "numlock")
    return {
      ...s,
      numLock: !s.numLock,
      entry: null,
      note: s.numLock ? "digitMode" : "keypadMode",
    };
  if (["V", "mV", "mA"].includes(key))
    return {
      ...dcReducer(s, { type: "mode", value: key as "V" | "mV" | "mA" }),
      entry: null,
      screen: "source",
    };
  if (key.startsWith("range")) {
    const ranges: readonly number[] =
      s.mode === "current" ? currentRanges : voltageRanges;
    const i = ranges.indexOf(s.range),
      next = i + (key === "range-up" ? 1 : -1);
    return dcReducer(s, {
      type: "range",
      value: ranges[Math.max(0, Math.min(ranges.length - 1, next))]!,
    });
  }
  if (key === "limit") {
    if (s.output) return { ...s, note: "rangeLocked" };
    if (s.mode === "voltage" && s.range < 1)
      return { ...s, note: "fixedLimit" };
    return { ...s, screen: "limit", entry: null, note: "limitEdit" };
  }
  if (["utility", "setup", "measure", "program"].includes(key))
    return {
      ...s,
      screen: key as DcState["screen"],
      entry: null,
      note: "panelMenu",
    };
  if (["hold", "run", "step"].includes(key))
    return { ...s, screen: "program", note: "programScope" };
  if (key === "sign")
    return s.entry === null
      ? { ...s, note: "signScope" }
      : {
          ...s,
          entry: s.entry.startsWith("-") ? s.entry.slice(1) : "-" + s.entry,
        };
  if (key === "enter") {
    if (s.entry === null || s.entry === "" || s.entry === "-")
      return { ...s, note: "invalidNumber" };
    const value =
      Number(s.entry) /
      (s.screen === "source" && s.mode === "voltage" && s.range < 1 ? 1000 : 1);
    const result = dcReducer(s, {
      type: s.screen === "limit" ? "limit" : "target",
      value,
    });
    return result.note === "targetSet" || result.note === "limitSet"
      ? { ...result, entry: null, screen: "source" }
      : result;
  }
  const match = /^(up|down)-([0-5])$/.exec(key);
  if (!match) return s;
  const i = Number(match[2]),
    up = match[1] === "up";
  if (s.numLock) {
    const character = (
      up ? ["1", "2", "3", "4", "5", "BS"] : ["6", "7", "8", "9", "0", "."]
    )[i]!;
    const text = s.entry ?? "";
    if (character === "BS")
      return { ...s, entry: text.slice(0, -1), note: "keypadMode" };
    if (text.length >= 10 || (character === "." && text.includes(".")))
      return s;
    return { ...s, entry: text + character, note: "keypadMode" };
  }
  if (s.screen === "limit") {
    const change = i < 3 ? Math.pow(10, 2 - i) : 1;
    return {
      ...s,
      entry: String(
        Math.max(0, Number(s.entry ?? s.limit) + (up ? change : -change)),
      ),
      note: "limitEdit",
    };
  }
  if (s.screen !== "source") return { ...s, note: "panelMenu" };
  const value =
    Math.round((s.level + (up ? 1 : -1) * dcDigits(s)[i]!) * 1e9) / 1e9;
  return dcReducer(s, { type: "level", value: Math.max(0, value) });
}

export type VnaConfig = {
  start: number;
  stop: number;
  points: number;
  bandwidth: number;
  power: number;
  parameter: "S11" | "S21" | "S12" | "S22";
  format: import("./vnaTraceData").VnaFormat;
  averages: number;
  /** Omitted in legacy captures means ON. Factor remains stored while OFF. */
  averageEnabled?: boolean;
};
export type VnaState = VnaConfig & {
  rf: boolean;
  continuous: boolean;
  capture: VnaConfig | null;
  count: number;
  marker: number;
  standards: string[];
  calibrated: boolean;
  calibration: {
    method: "tosm" | "osm" | "trl";
    ports: number[];
    correction: boolean;
    connector: string;
  };
  note: string;
};
export const standards = [
  "P1 Open",
  "P1 Short",
  "P1 Match",
  "P2 Open",
  "P2 Short",
  "P2 Match",
  "Through",
] as const;
export const initialVna: VnaState = {
  start: 5,
  stop: 7,
  points: 201,
  bandwidth: 1000,
  power: -20,
  parameter: "S21",
  format: "log",
  averages: 1,
  averageEnabled: true,
  rf: false,
  continuous: false,
  capture: null,
  count: 0,
  marker: 6,
  standards: [],
  calibrated: false,
  calibration: {
    method: "tosm",
    ports: [1, 2],
    correction: false,
    connector: "Virtual (unspecified)",
  },
  note: "vnaReady",
};
export type VnaAction =
  | {
      type: "calSetup";
      method: "tosm" | "osm" | "trl";
      ports: number[];
      connector?: string;
    }
  | { type: "correction"; value: boolean }
  | { type: "restore"; state: VnaState }
  | { type: "setting"; key: keyof VnaConfig; value: number | string | boolean }
  | { type: "marker"; value: number }
  | { type: "cal"; value: string }
  | {
      type:
        | "rf"
        | "single"
        | "continuous"
        | "tick"
        | "hold"
        | "applyCal"
        | "clearCal"
        | "reset"
        | "resetAverage";
    };
const config = (s: VnaState): VnaConfig => ({
  start: s.start,
  stop: s.stop,
  points: s.points,
  bandwidth: s.bandwidth,
  power: s.power,
  parameter: s.parameter,
  format: s.format,
  averages: s.averages,
  averageEnabled: s.averageEnabled ?? true,
});
export function requiredCalStandards(s: VnaState): string[] {
  const ports = s.calibration.ports;
  if (s.calibration.method === "trl")
    return ["Through", ...ports.map((p) => `P${p} Reflect`), "Line"];
  const result = ports.flatMap((p) =>
    ["Open", "Short", "Match"].map((standard) => `P${p} ${standard}`),
  );
  if (s.calibration.method === "tosm")
    for (let i = 0; i < ports.length; i++)
      for (let j = i + 1; j < ports.length; j++)
        result.push(
          ports[i] === 1 && ports[j] === 2
            ? "Through"
            : `Through P${ports[i]}–P${ports[j]}`,
        );
  return result;
}
export function vnaReducer(s: VnaState, a: VnaAction): VnaState {
  if (a.type === "resetAverage")
    return { ...s, count: 0, capture: null, note: "vnaSetting" };
  if (a.type === "restore")
    return { ...a.state, standards: [...a.state.standards] };
  if (a.type === "reset")
    return {
      ...initialVna,
      standards: [],
      calibration: {
        method: "tosm",
        ports: [1, 2],
        correction: false,
        connector: "Virtual (unspecified)",
      },
    };
  if (a.type === "calSetup") {
    const ports = [...new Set(a.ports)].sort((a, b) => a - b);
    if (
      !["tosm", "osm", "trl"].includes(a.method) ||
      !ports.length ||
      ports.some((p) => ![1, 2, 3, 4].includes(p)) ||
      (a.method === "osm" && ports.length !== 1) ||
      (a.method !== "osm" && ports.length < 2) ||
      (a.method === "trl" && ports.length !== 2)
    )
      return { ...s, note: "vnaBounds" };
    return {
      ...s,
      calibration: {
        method: a.method,
        ports,
        correction: false,
        connector: a.connector ?? s.calibration.connector,
      },
      standards: [],
      calibrated: false,
      note: "calReset",
    };
  }
  if (a.type === "correction")
    return {
      ...s,
      calibration: { ...s.calibration, correction: a.value && s.calibrated },
      note: s.calibrated ? "calDemo" : "calIncomplete",
    };
  if (a.type === "rf")
    return {
      ...s,
      rf: !s.rf,
      continuous: s.rf ? false : s.continuous,
      note: s.rf ? "rfOff" : "rfOn",
    };
  if (a.type === "hold") return { ...s, continuous: false, note: "holdRf" };
  if (a.type === "single" || a.type === "continuous" || a.type === "tick") {
    if (!s.rf) return { ...s, note: "rfFirst" };
    if (a.type === "tick" && !s.continuous) return s;
    return {
      ...s,
      capture: config(s),
      count: s.count + 1,
      continuous: a.type !== "single",
      note: "sweepDone",
    };
  }
  if (a.type === "marker")
    return Number.isFinite(a.value) && a.value >= s.start && a.value <= s.stop
      ? { ...s, marker: a.value, note: "markerSet" }
      : { ...s, note: "vnaBounds" };
  if (a.type === "clearCal")
    return {
      ...s,
      calibrated: false,
      standards: [],
      calibration: { ...s.calibration, correction: false },
      note: "calReset",
    };
  if (a.type === "cal") {
    if (!s.rf) return { ...s, note: "rfFirst" };
    if (!requiredCalStandards(s).includes(a.value)) return s;
    return {
      ...s,
      standards: [...new Set([...s.standards, a.value])],
      calibrated: false,
      calibration: { ...s.calibration, correction: false },
      note: "standardDone",
    };
  }
  if (a.type === "applyCal")
    return requiredCalStandards(s).every((standard) =>
      s.standards.includes(standard),
    )
      ? {
          ...s,
          calibrated: true,
          calibration: { ...s.calibration, correction: true },
          note: "calDemo",
        }
      : { ...s, note: "calIncomplete" };
  if (a.type !== "setting") return s;
  if (typeof a.value === "number" && !Number.isFinite(a.value))
    return { ...s, note: "invalidNumber" };
  const next = { ...s, [a.key]: a.value } as VnaState;
  if (
    next.start < 4 ||
    next.stop > 8 ||
    next.start >= next.stop ||
    ![201, 401, 801, 1601].includes(next.points) ||
    ![100, 1000, 10000, 100000].includes(next.bandwidth) ||
    next.power < -40 ||
    next.power > 0 ||
    !Number.isInteger(next.averages) ||
    next.averages < 1 ||
    next.averages > 16 ||
    !["S11", "S21", "S12", "S22"].includes(next.parameter) ||
    ![
      "log",
      "phase",
      "unwrap",
      "smith",
      "polar",
      "real",
      "imag",
      "phase-delay",
      "group-delay",
    ].includes(next.format) ||
    (next.averageEnabled !== undefined &&
      typeof next.averageEnabled !== "boolean")
  )
    return { ...s, note: "vnaBounds" };
  const changesCal = ["start", "stop", "points"].includes(a.key);
  return {
    ...next,
    marker: Math.max(next.start, Math.min(next.stop, next.marker)),
    calibrated: changesCal ? false : s.calibrated,
    standards: changesCal ? [] : s.standards,
    calibration: changesCal
      ? { ...s.calibration, correction: false }
      : s.calibration,
    note: changesCal && s.calibrated ? "calChanged" : "vnaSetting",
  };
}
export function vnaResponse(f: number, c: VnaConfig, seed = 0) {
  const offset = (f - 6.13) / 0.07;
  const phase = (-Math.atan(offset) * 180) / Math.PI;
  const noise =
    (Math.sin(f * 127 + seed) * Math.min(1, Math.sqrt(c.bandwidth / 10000))) /
    Math.sqrt(c.averageEnabled === false ? 1 : c.averages);
  const transmission = c.parameter === "S21" || c.parameter === "S12";
  const db =
    (transmission
      ? -3 - 24 / (1 + offset * offset)
      : -20 + 17 / (1 + offset * offset)) + noise;
  return {
    db,
    phase: phase + noise,
    re: (0.75 * offset * offset) / (1 + offset * offset),
    im: (-0.75 * offset) / (1 + offset * offset),
  };
}
export type QuantumState = {
  session: boolean;
  channel: "sg" | "qa";
  center: number;
  offset: number;
  range: number;
  inputRange: number;
  output: boolean;
  input: boolean;
  waveform: "gaussian" | "square" | "sine";
  samples: number;
  amplitude: number;
  rate: number;
  trigger: "immediate" | "external";
  uploaded: boolean;
  running: boolean;
  waiting: boolean;
  mode: "spectroscopy" | "readout";
  integration: number;
  length: number;
  averages: number;
  averaging: "cyclic" | "sequential";
  acquiring: boolean;
  results: number;
  note: string;
};
export const initialQuantum: QuantumState = {
  session: false,
  channel: "sg",
  center: 6,
  offset: 50,
  range: -20,
  inputRange: -20,
  output: false,
  input: false,
  waveform: "gaussian",
  samples: 256,
  amplitude: 0.5,
  rate: 2,
  trigger: "immediate",
  uploaded: false,
  running: false,
  waiting: false,
  mode: "spectroscopy",
  integration: 1000,
  length: 16,
  averages: 16,
  averaging: "cyclic",
  acquiring: false,
  results: 0,
  note: "quantumReady",
};
export type QuantumAction =
  | { type: "setting"; key: keyof QuantumState; value: number | string }
  | {
      type:
        | "session"
        | "output"
        | "input"
        | "upload"
        | "run"
        | "stop"
        | "trigger"
        | "acquire"
        | "finish"
        | "reset";
    };
export function quantumReducer(
  s: QuantumState,
  a: QuantumAction,
): QuantumState {
  if (a.type === "reset") return { ...initialQuantum };
  if (a.type === "session")
    return {
      ...s,
      session: !s.session,
      output: false,
      input: false,
      running: false,
      waiting: false,
      acquiring: false,
      uploaded: false,
      note: s.session ? "sessionClosed" : "sessionReady",
    };
  if (!s.session) return { ...s, note: "sessionFirst" };
  if (a.type === "stop")
    return {
      ...s,
      running: false,
      waiting: false,
      acquiring: false,
      note: "quantumStopped",
    };
  if (a.type === "output")
    return {
      ...s,
      output: !s.output,
      running: s.output ? false : s.running,
      waiting: s.output ? false : s.waiting,
      acquiring: s.output ? false : s.acquiring,
      note: s.output ? "rfOff" : "rfOn",
    };
  if (a.type === "input")
    return { ...s, input: !s.input, acquiring: false, note: "inputSet" };
  if (a.type === "upload")
    return {
      ...s,
      uploaded: true,
      running: false,
      waiting: false,
      note: "uploaded",
    };
  if (a.type === "run") {
    if (!s.output || !s.uploaded) return { ...s, note: "uploadFirst" };
    return {
      ...s,
      running: s.trigger === "immediate",
      waiting: s.trigger === "external",
      note: s.trigger === "external" ? "waitingTrigger" : "waveRunning",
    };
  }
  if (a.type === "trigger")
    return s.waiting
      ? { ...s, running: true, waiting: false, note: "waveRunning" }
      : { ...s, note: "notWaiting" };
  if (a.type === "acquire") {
    if (
      s.channel !== "qa" ||
      !s.output ||
      !s.input ||
      (s.mode === "readout" && !s.uploaded)
    )
      return { ...s, note: "qaPrerequisite" };
    return { ...s, acquiring: true, note: "acquiring" };
  }
  if (a.type === "finish")
    return s.acquiring
      ? { ...s, acquiring: false, results: s.results + 1, note: "resultsDemo" }
      : s;
  if (s.acquiring || s.running || s.waiting) return { ...s, note: "stopFirst" };
  if (a.type !== "setting") return s;
  if (typeof a.value === "number" && !Number.isFinite(a.value))
    return { ...s, note: "invalidNumber" };
  const next = { ...s, [a.key]: a.value } as QuantumState;
  if (a.key === "channel" && !["sg", "qa"].includes(String(a.value)))
    return { ...s, note: "quantumBounds" };
  if (a.key === "channel")
    return {
      ...s,
      channel: a.value as "sg" | "qa",
      rate: a.value === "qa" ? 2 : s.rate,
      output: false,
      input: false,
      uploaded: false,
      results: 0,
      note: "channelSet",
    };
  if (
    !["gaussian", "square", "sine"].includes(next.waveform) ||
    !["immediate", "external"].includes(next.trigger) ||
    !["spectroscopy", "readout"].includes(next.mode) ||
    !["cyclic", "sequential"].includes(next.averaging) ||
    next.center < (next.channel === "sg" ? 0.6 : 1) ||
    next.center > 8 ||
    Math.abs(next.center * 5 - Math.round(next.center * 5)) > 1e-8 ||
    next.offset < -500 ||
    next.offset > 500 ||
    next.range < -30 ||
    next.range > 10 ||
    next.range % 5 !== 0 ||
    next.inputRange < -50 ||
    next.inputRange > 10 ||
    next.inputRange % 5 !== 0 ||
    next.amplitude < 0 ||
    next.amplitude > 1 ||
    ![2, 1, 0.5].includes(next.rate) ||
    !Number.isInteger(next.samples) ||
    next.samples < 32 ||
    next.samples > 4096 ||
    next.samples % 16 !== 0 ||
    !Number.isInteger(next.integration) ||
    next.integration < 16 ||
    next.integration > 2000 ||
    next.integration % 4 !== 0 ||
    !Number.isInteger(next.length) ||
    next.length < 1 ||
    next.length > 256 ||
    !Number.isInteger(next.averages) ||
    next.averages < 1 ||
    next.averages > 256
  )
    return { ...s, note: "quantumBounds" };
  return { ...next, uploaded: false, note: "quantumSetting" };
}
export function waveformValues(s: QuantumState) {
  return Array.from({ length: 160 }, (_, i) => {
    const x = i / 159;
    return (
      s.amplitude *
      (s.waveform === "gaussian"
        ? Math.exp(-Math.pow((x - 0.5) / 0.15, 2))
        : s.waveform === "square"
          ? x > 0.15 && x < 0.85
            ? 1
            : 0
          : Math.sin(x * 6 * Math.PI))
    );
  });
}
