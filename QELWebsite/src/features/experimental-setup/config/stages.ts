import type { EquipmentId } from "./equipment";
import { yigCenterY } from "./dimensions";

export type VectorTuple = [number, number, number];
export type ScenePose = {
  camera: VectorTuple;
  target: VectorTuple;
  fov: number;
  externalOpacity: number;
  housingOpacity: number;
  poleOpacity: number;
  explode: number;
  effects: number;
  focusX: number;
};
export const stages = [
  { id: "overview", progress: 0, icon: "equipment" },
  { id: "magnet", progress: 0.18, icon: "equipment" },
  { id: "assembly", progress: 0.37, icon: "grid" },
  { id: "exploded", progress: 0.56, icon: "settings" },
  { id: "yig", progress: 0.78, icon: "research" },
  { id: "coupling", progress: 1, icon: "spark" },
  { id: "instruments", progress: 1.24, icon: "equipment" },
] as const;
export type StageId = (typeof stages)[number]["id"];
const poses: readonly ScenePose[] = [
  {
    camera: [14, 7.3, 33],
    target: [-1.2, 0.75, -0.3],
    fov: 40,
    externalOpacity: 1,
    housingOpacity: 1,
    poleOpacity: 1,
    explode: 0,
    effects: 0,
    focusX: 0.58,
  },
  {
    camera: [2.3, 1.15, 7.2],
    target: [0, 0.15, 0],
    fov: 32,
    externalOpacity: 0.16,
    housingOpacity: 1,
    poleOpacity: 1,
    explode: 0,
    effects: 0,
    focusX: 0.62,
  },
  {
    camera: [3.05, 1.7, 8.6],
    target: [0, 0.07, 0],
    fov: 33,
    externalOpacity: 0.035,
    housingOpacity: 0.1,
    poleOpacity: 1,
    explode: 0,
    effects: 0,
    focusX: 0.55,
  },
  {
    camera: [2.8, 3.05, 6.2],
    target: [0, 0.04, 0],
    fov: 36,
    externalOpacity: 0.025,
    housingOpacity: 0.06,
    poleOpacity: 1,
    explode: 1,
    effects: 0,
    focusX: 0.58,
  },
  {
    camera: [0.11, yigCenterY + 0.08, 0.21],
    target: [0.006, yigCenterY, 0],
    fov: 28,
    externalOpacity: 0,
    housingOpacity: 0,
    poleOpacity: 0,
    explode: 0.9,
    effects: 0,
    focusX: 0.6,
  },
  {
    camera: [0, 1.1, 3.15],
    target: [-0.68, 0.44, 0],
    fov: 36,
    externalOpacity: 0,
    housingOpacity: 0,
    poleOpacity: 0,
    explode: 0.9,
    effects: 1,
    focusX: 0.53,
  },
  {
    camera: [14, 7.3, 33],
    target: [-1.2, 0.75, -0.3],
    fov: 40,
    externalOpacity: 1,
    housingOpacity: 1,
    poleOpacity: 1,
    explode: 0,
    effects: 0,
    focusX: 0.58,
  },
];
export const storyEnd = stages.at(-1)!.progress;
const clampProgress = (v: number) =>
  Math.max(0, Math.min(storyEnd, Number.isFinite(v) ? v : 0));
const clamp01 = (value: number) =>
  Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
const mix = (a: number, b: number, amount: number) => a + (b - a) * amount;
/** Deterministic, reversible pose interpolation; positions do not depend on elapsed time. */
export function samplePose(progress: number): ScenePose {
  const value = clampProgress(progress);
  let segment = 0;
  while (segment < stages.length - 2 && value > stages[segment + 1]!.progress)
    segment++;
  const start = stages[segment]!.progress;
  const end = stages[segment + 1]!.progress;
  const raw = clamp01((value - start) / (end - start));
  // Keep exact endpoints; logarithmic interpolation otherwise adds rounding drift.
  if (raw === 0)
    return {
      ...poses[segment]!,
      camera: [...poses[segment]!.camera],
      target: [...poses[segment]!.target],
    };
  if (raw === 1)
    return {
      ...poses[segment + 1]!,
      camera: [...poses[segment + 1]!.camera],
      target: [...poses[segment + 1]!.target],
    };
  const blend = raw * raw * (3 - 2 * raw);
  const a = poses[segment]!;
  const b = poses[segment + 1]!;
  const vector = (key: "camera" | "target"): VectorTuple => [
    mix(a[key][0], b[key][0], blend),
    mix(a[key][1], b[key][1], blend),
    mix(a[key][2], b[key][2], blend),
  ];
  const target = vector("target");
  // Interpolate the viewing direction on an arc and distance logarithmically.
  // A continuous dolly-in feels natural even across very different scene scales.
  const offsetA = a.camera.map((value, i) => value - a.target[i]!);
  const offsetB = b.camera.map((value, i) => value - b.target[i]!);
  const distanceA = Math.hypot(...offsetA),
    distanceB = Math.hypot(...offsetB);
  const direction = offsetA.map((value, i) =>
    mix(value / distanceA, offsetB[i]! / distanceB, blend),
  );
  const norm = Math.hypot(...direction);
  const distance = Math.exp(
    mix(Math.log(distanceA), Math.log(distanceB), blend),
  );
  const camera = target.map(
    (value, i) => value + (direction[i]! / norm) * distance,
  ) as VectorTuple;
  return {
    camera,
    target,
    fov: mix(a.fov, b.fov, blend),
    externalOpacity: mix(a.externalOpacity, b.externalOpacity, blend),
    housingOpacity: mix(a.housingOpacity, b.housingOpacity, blend),
    poleOpacity: mix(a.poleOpacity, b.poleOpacity, blend),
    explode: mix(a.explode, b.explode, blend),
    effects: mix(a.effects, b.effects, blend),
    focusX: mix(a.focusX, b.focusX, blend),
  };
}
export function nearestStage(progress: number): number {
  const value = clampProgress(progress);
  let nearest = 0;
  for (let i = 1; i < stages.length; i++) {
    if (
      Math.abs(stages[i]!.progress - value) <
      Math.abs(stages[nearest]!.progress - value)
    )
      nearest = i;
  }
  return nearest;
}
export type SceneRuntime = {
  progress: number;
  time: number;
  playing: boolean;
  exploring: boolean;
  reducedMotion: boolean;
  focusedEquipment: EquipmentId | null;
  inspectionTime: number;
  /** 0 = in the rack, 1 = pulled out and isolated; animates both ways. */
  focusPull: number;
  /** The unit being pulled out or slid back (outlives focusedEquipment). */
  pullId: EquipmentId | null;
  invalidate: () => void;
  annotations: Map<string, HTMLElement>;
};
export function createRuntime(): SceneRuntime {
  return {
    progress: 0,
    time: 0,
    playing: true,
    exploring: false,
    reducedMotion: false,
    focusedEquipment: null,
    inspectionTime: 0,
    focusPull: 0,
    pullId: null,
    invalidate: () => undefined,
    annotations: new Map(),
  };
}
