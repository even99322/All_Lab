/** Illustrative scene units, not measured QEL equipment dimensions. */
const waveguideCenterZ = 0;
export const dimensions = {
  table: { width: 8.2, depth: 5.4, height: 0.32, y: -3.32 },
  frame: {
    spacing: 3.35,
    height: 7.1,
    centerY: 0.35,
    railWidth: 1.8,
    depth: 0.28,
    z: 0,
    topY: 3.75,
    openingWidth: 1.62,
    openingBottom: -2.65,
    openingHeight: 3.5,
    openingRadius: 0.23,
    footY: -3.025,
  },
  housing: { width: 2.45, height: 2.13, depth: 1.7, centerY: 2.09 },
  pole: {
    radius: 0.48,
    length: 0.65 * 0.9,
    centerY: 0.8,
    explodedTravel: 0.72,
  },
  actuator: {
    topY: 5.25,
    bottomY: 3.38,
    carriageY: 4.08,
    width: 1.64,
    rodSpacing: 0.56,
  },
  waveguide: {
    z: waveguideCenterZ,
    length: 5.1,
    depth: 1.2,
    substrateThickness: 0.09,
    conductorThickness: 0.012,
    centerWidth: 0.16,
    insulatingGap: 0.055,
    y: 0,
  },
  yig: {
    radius: 0.028,
    positionsX: [0] as const,
    z: waveguideCenterZ,
    clearance: 0.035,
  },
  holder: {
    rodRadius: 0.012,
    rodEndZ: 0.83,
    clampX: 0,
    clampZ: 0.65,
    adapterLength: 0.56,
    grooveRadius: 0.014,
    windowWidth: 0.32,
    windowStartZ: -0.17,
    windowEndZ: 0.35,
    tipZ: -0.235,
    endZ: 2.06,
    throughHoleZ: 1.0,
    armThickness: 0.05,
    armWidth: 0.42,
  },
  positioning: {
    x: 0,
    z: 1.85,
    plates: 2,
    platePitch: 0.24,
    plateThickness: 0.12,
    width: 1.35,
    depth: 1.25,
    tiers: 3,
    tierHeights: [0.22, 1.15, 0.31] as const,
    pedestalWidth: 1.6,
    pedestalDepth: 1.45,
    footThickness: 0.08,
  },
} as const;
export const conductorTop =
  dimensions.waveguide.y +
  dimensions.waveguide.substrateThickness / 2 +
  dimensions.waveguide.conductorThickness;
export const yigCenterY =
  conductorTop + dimensions.yig.radius + dimensions.yig.clearance;
export const groundWidth =
  (dimensions.waveguide.depth -
    dimensions.waveguide.centerWidth -
    2 * dimensions.waveguide.insulatingGap) /
  2;
export const groundOffset =
  dimensions.waveguide.centerWidth / 2 +
  dimensions.waveguide.insulatingGap +
  groundWidth / 2;
/** Side-plate opening lies in the YZ plane, allowing the waveguide to pass along X. */
export const framePlateRotation: [number, number, number] = [0, Math.PI / 2, 0];
export type PartId =
  | "frame"
  | "magnet"
  | "upperPole"
  | "lowerPole"
  | "waveguide"
  | "yig"
  | "holder";
export const partIds: readonly PartId[] = [
  "frame",
  "magnet",
  "upperPole",
  "lowerPole",
  "waveguide",
  "yig",
  "holder",
];
