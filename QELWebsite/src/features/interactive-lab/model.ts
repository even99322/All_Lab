/** Local teaching model. No hardware, measured field calibration, or EP certification. */
export type Axis = "x" | "y" | "z";
export type Position = Record<Axis, number>;
import {
  initialDc,
  dcReducer,
  dcMaximum,
  dcDigits,
  type DcState,
  type DcAction,
} from "../instrument-studio/state";
export type BiasChannel = DcState & { currentCeiling: number };
export type LabSettings = {
  channels: [BiasChannel, BiasChannel, BiasChannel, BiasChannel];
  positions: [Position, Position];
  start: number;
  stop: number;
  points: number;
  ifBandwidth: number;
};
export type TracePoint = { frequency: number; db: number; phase: number };
export type SavedTrace = {
  id: "A" | "B";
  settings: LabSettings;
  points: TracePoint[];
};
export const MAX_CURRENT_MA = 200;
export const VOLTAGE_COMPLIANCE_V = 30;
export const REFERENCE_FREQUENCY_GHZ = 5.0125;
export const MIRROR_X = 5.55;
export const MAGNET_X = [3.35, -3.35] as const;

export function initialSettings(): LabSettings {
  return {
    channels: Array.from({ length: 4 }, () => ({
      ...initialDc,
      currentCeiling: 200,
      history: [0],
    })) as LabSettings["channels"],
    positions: [
      { x: 0, y: 0, z: 20 },
      { x: 0, y: 0, z: 20 },
    ],
    start: 5.0025,
    stop: 5.0225,
    points: 1001,
    ifBandwidth: 10000,
  };
}
export function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, Number.isFinite(value) ? value : min));
}
export function positionCoordinates(index: number, position: Position) {
  return {
    x: MAGNET_X[index]! + clamp(position.x, -100, 100) * 0.003,
    y: clamp(position.z, 0, 100) * 0.0018,
    z: clamp(position.y, -100, 100) * 0.0018,
  };
}
/** Uncalibrated local overlap approximation; value is relative, not a fitted rate. */
export function relativeCoupling(position: Position) {
  const height = clamp(position.z, 0, 100) / 100;
  const transverse = clamp(position.y, -100, 100) / 65;
  return Math.exp(-1.9 * height - transverse ** 2);
}
/** Illustrative current-frequency relation; it is not a laboratory calibration. */
export function magnetCurrent(
  settings: LabSettings,
  index: number,
): number | null {
  const pair = settings.channels.slice(index * 2, index * 2 + 2);
  // Voltage-source current cannot be inferred without a coil/load model.
  if (pair.some((source) => source.output && source.mode === "voltage"))
    return null;
  return (
    pair.reduce(
      (total, source) =>
        total + (source.power && source.output ? source.level : 0),
      0,
    ) / 2
  );
}
export function modeFrequency(settings: LabSettings, index: number) {
  const anchors = [146, 166.3];
  const own =
    (magnetCurrent(settings, index) ?? anchors[index]!) - anchors[index]!;
  const otherIndex = 1 - index;
  const other =
    (magnetCurrent(settings, otherIndex) ?? anchors[otherIndex]!) -
    anchors[otherIndex]!;
  // User-described opposing cross-bias trend, explicitly uncalibrated teaching coefficients.
  return (index === 0 ? 5.0085 : 5.0165) + own * 0.006 - other * 0.002;
}
export type SourceAction = DcAction | { type: "ceiling"; value: number };
/** Each electromagnet's two sources are operated as one linked pair. */
export function operatePair(
  settings: LabSettings,
  index: number,
  action: SourceAction,
  software = false,
): LabSettings {
  const start = Math.floor(index / 2) * 2;
  return {
    ...settings,
    channels: settings.channels.map((source, channel) =>
      channel === start || channel === start + 1
        ? operateSource(source, action, software)
        : source,
    ) as LabSettings["channels"],
  };
}
export function operateSource(
  source: BiasChannel,
  action: SourceAction,
  software = false,
): BiasChannel {
  if (action.type === "ceiling") {
    if (!source.power) return { ...source, note: "powerOff" };
    if (source.output) return { ...source, note: "rangeLocked" };
    if (
      !Number.isInteger(action.value) ||
      action.value < 1 ||
      action.value > 200
    )
      return { ...source, note: "dcCap" };
    return { ...source, currentCeiling: action.value, note: "limitSet" };
  }
  if (action.type === "target") {
    const resolution = dcDigits(source)[5]!;
    action = {
      ...action,
      value: Math.round(action.value / resolution) * resolution,
    };
  }
  const local = software ? { ...source, remote: false } : source;
  let next = dcReducer(local, action);
  if (software) next = { ...next, remote: source.remote };
  if (next.note === "targetSet") {
    const resolution = dcDigits(next)[5]!;
    next = {
      ...next,
      target: Math.round(next.target / resolution) * resolution,
    };
  }
  if (
    next.mode === "current" &&
    (next.level > source.currentCeiling || next.target > source.currentCeiling)
  )
    return { ...source, note: "dcCap" };
  if (next.mode === "voltage" && next.limit > source.currentCeiling)
    next = { ...next, limit: source.currentCeiling };
  // Manual digit operations supersede an unfinished automatic target.
  if (
    (action.type === "level" ||
      ((action.type === "key" || action.type === "repeat-key") &&
        /^(up|down)-/.test(action.value) &&
        !source.numLock &&
        source.screen === "source")) &&
    next.note === "levelSet"
  )
    next = { ...next, target: next.level };
  if (
    action.type === "key" &&
    (action.value === "esc" ||
      ((action.value === "power" || action.value === "output") && !next.output))
  )
    next = { ...next, target: next.level };
  return { ...next, currentCeiling: source.currentCeiling };
}
/** Bounded teaching ticks: <=1 mA in current mode; <=0.1 V in voltage mode. */
export function advanceBias(settings: LabSettings): LabSettings {
  let changed = false;
  const channels = settings.channels.map((source) => {
    if (!source.power || !source.output) return source;
    const cap = Math.min(
      dcMaximum(source),
      source.mode === "current" ? source.currentCeiling : 30,
    );
    const target = clamp(source.target, 0, cap);
    const delta = target - source.level;
    if (Math.abs(delta) < 1e-9) return source;
    const step = source.mode === "current" ? 1 : 0.1;
    const next = operateSource(
      { ...source, target },
      { type: "level", value: source.level + clamp(delta, -step, step) },
      true,
    );
    changed ||= next.level !== source.level;
    return { ...next, target };
  }) as LabSettings["channels"];
  return changed ? { ...settings, channels } : settings;
}
export type PowerAction = "power" | "output";
export function toggleBias(source: BiasChannel, action: PowerAction) {
  const next = operateSource(source, { type: "key", value: action });
  return {
    channel: next,
    blocked:
      next.note === "rampDown"
        ? ("zeroFirst" as const)
        : next.note === "powerOff" && action === "output"
          ? ("powerFirst" as const)
          : null,
  };
}
export function validateSweep(start: number, stop: number) {
  return (
    Number.isFinite(start) &&
    Number.isFinite(stop) &&
    start >= 0.01 &&
    stop <= 26.5 &&
    start < stop
  );
}
type Complex = { re: number; im: number };
const c = (re: number, im = 0): Complex => ({ re, im });
const add = (a: Complex, b: Complex): Complex => c(a.re + b.re, a.im + b.im);
const sub = (a: Complex, b: Complex): Complex => c(a.re - b.re, a.im - b.im);
const mul = (a: Complex, b: Complex): Complex =>
  c(a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re);
const scale = (a: Complex, factor: number): Complex =>
  c(a.re * factor, a.im * factor);
const exp = (phase: number): Complex => c(Math.cos(phase), Math.sin(phase));
const div = (a: Complex, b: Complex): Complex => {
  const norm = b.re ** 2 + b.im ** 2;
  return norm < 1e-25
    ? c(0)
    : c((a.re * b.re + a.im * b.im) / norm, (a.im * b.re - a.re * b.im) / norm);
};
type Matrix = { a: Complex; b: Complex; d: Complex };
const determinant = (f: number, matrix: Matrix) =>
  sub(mul(sub(c(f), matrix.a), sub(c(f), matrix.d)), mul(matrix.b, matrix.b));

/** S58/S60 of Rao et al. supplementary information, expressed in ordinary GHz.
 * Positive r follows the paper's magnetic-field mirror convention. At an ideal
 * electrical open, voltage reflects in phase and microwave current/field reverses.
 * Gamma=sqrt(k1*k2); pole and reflection-zero matrices are kept distinct.
 * Position overlap, propagation scale and current mapping are teaching choices.
 */
export function reflectionAt(
  settings: LabSettings,
  frequency: number,
): Complex {
  // Paper order is input-side mode then mirror-side mode; lab numbering is reversed.
  const one = settings.positions[1],
    two = settings.positions[0];
  const k1 =
    (magnetCurrent(settings, 1) ?? 0) > 0 ? 0.001 * relativeCoupling(one) : 0;
  const k2 =
    (magnetCurrent(settings, 0) ?? 0) > 0 ? 0.001 * relativeCoupling(two) : 0;
  const gamma = Math.sqrt(k1 * k2);
  const x1 = positionCoordinates(1, one).x;
  const x2 = positionCoordinates(0, two).x;
  const theta1 =
    (((Math.PI * (x2 - x1)) / 6.7) * frequency) / REFERENCE_FREQUENCY_GHZ;
  const theta2 =
    (((Math.PI * 0.42 * (MIRROR_X - x2)) / 2.2) * frequency) /
    REFERENCE_FREQUENCY_GHZ;
  const r = 0.94;
  const phase1 = 2 * (theta1 + theta2),
    phase2 = 2 * theta2;
  const w1 = c(modeFrequency(settings, 1), -0.00075),
    w2 = c(modeFrequency(settings, 0), -0.00095);
  const res: Matrix = {
    a: add(w1, mul(c(0, -k1), sub(c(1), scale(exp(phase1), r)))),
    d: add(w2, mul(c(0, -k2), sub(c(1), scale(exp(phase2), r)))),
    b: mul(mul(c(0, -gamma), exp(theta1)), sub(c(1), scale(exp(phase2), r))),
  };
  const zero: Matrix = {
    a: add(w1, mul(c(0, k1), sub(c(1), scale(exp(-phase1), 1 / r)))),
    d: add(w2, mul(c(0, k2), sub(c(1), scale(exp(-phase2), 1 / r)))),
    b: mul(
      mul(c(0, gamma), exp(-theta1)),
      sub(c(1), scale(exp(-phase2), 1 / r)),
    ),
  };
  return mul(
    scale(exp(phase1), r),
    div(determinant(frequency, zero), determinant(frequency, res)),
  );
}
export function calculateTrace(settings: LabSettings): TracePoint[] {
  if (!validateSweep(settings.start, settings.stop)) return [];
  const count = Math.round(clamp(settings.points, 101, 1001));
  return Array.from({ length: count }, (_, index) => {
    const frequency =
      settings.start + ((settings.stop - settings.start) * index) / (count - 1);
    const value = reflectionAt(settings, frequency);
    // Fixed deterministic noise makes comparisons reproducible; bandwidth tradeoff is illustrative.
    const noise =
      0.0008 *
      Math.sqrt(clamp(settings.ifBandwidth, 100, 10000) / 100) *
      (0.65 * Math.sin(index * 1.93) + 0.35 * Math.sin(index * 0.67));
    const magnitude = clamp(Math.hypot(value.re, value.im) + noise, 0.0001, 1);
    return {
      frequency,
      db: Math.max(-80, 20 * Math.log10(magnitude)),
      phase: (Math.atan2(value.im, value.re) * 180) / Math.PI,
    };
  });
}
export function snapshot(settings: LabSettings): LabSettings {
  return {
    ...settings,
    channels: settings.channels.map((channel) => ({
      ...channel,
      history: [...channel.history],
    })) as LabSettings["channels"],
    positions: settings.positions.map((position) => ({
      ...position,
    })) as LabSettings["positions"],
  };
}
