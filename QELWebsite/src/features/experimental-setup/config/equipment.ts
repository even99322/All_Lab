import { Vector3 } from "three";
import type { LocaleText } from "../../../content/schema/content";
import { instruments as I, instrumentWorldPosition } from "./instruments";
import type { ScenePose, VectorTuple } from "./stages";

export type EquipmentKind =
  | "vna"
  | "dc"
  | "quantum-controller"
  | "spectrum-analyzer"
  | "rf-source"
  | "rf-generator"
  | "electromagnet"
  | "computer";
export type EquipmentId =
  | "vna"
  | "dc-source"
  | "code-generator"
  | "quantum-controller"
  | "spectrum-analyzer"
  | "rf-signal-generator-1"
  | "rf-signal-generator-2"
  | "electromagnet";
export const equipmentSizes: Record<EquipmentKind, VectorTuple> = {
  vna: [I.vna.width, I.vna.height, I.vna.depth],
  dc: [I.dc.width, I.dc.height, I.dc.depth],
  "quantum-controller": [4.25, 1.8, 3.3],
  "spectrum-analyzer": [4.25, 2.15, 3.3],
  "rf-source": [3.85, 0.86, 3.3],
  "rf-generator": [4.25, 1.08, 3.3],
  electromagnet: [4.5, 9.1, 3.1],
  computer: [9.15, 6.95, 4.03],
};
export const additionalRack = {
  x: 7.15,
  z: -1.6,
  yaw: -0.2,
  top: 1.2,
  shelves: [-0.95],
  leftExtraShelves: [-2.36, 2.82],
} as const;
export type EquipmentUnit = {
  id: EquipmentId;
  kind: EquipmentKind;
  catalogId: string;
  label: LocaleText;
  position: VectorTuple;
  yaw: number;
};
const tuple = (v: Vector3): VectorTuple => v.toArray() as VectorTuple;
export const equipmentUnits: EquipmentUnit[] = [
  {
    id: "dc-source",
    kind: "dc",
    catalogId: "dc-source",
    label: { "zh-TW": "DC 電源", en: "DC Sources" },
    position: tuple(instrumentWorldPosition(0, I.dc.y, 0)),
    yaw: I.rackRotationY,
  },
  {
    id: "code-generator",
    kind: "computer",
    catalogId: "code-generator",
    label: { "zh-TW": "Code Generator", en: "Code Generator" },
    position: [-10.6, 0.8, 6.0],
    yaw: I.rackRotationY,
  },
  {
    id: "vna",
    kind: "vna",
    catalogId: "vna",
    label: { "zh-TW": "VNA · ZNA", en: "VNA · ZNA" },
    position: tuple(instrumentWorldPosition(0, I.vna.y, 0)),
    yaw: I.rackRotationY,
  },
  {
    id: "rf-signal-generator-1",
    kind: "rf-source",
    catalogId: "rf-signal-generator-1",
    label: { "zh-TW": "RF · SGS100A", en: "RF · SGS100A" },
    position: tuple(
      instrumentWorldPosition(
        0,
        I.floorY + 0.14 + 0.09 + equipmentSizes["rf-source"][1] / 2,
        0,
      ),
    ),
    yaw: I.rackRotationY,
  },
  {
    id: "rf-signal-generator-2",
    kind: "rf-generator",
    catalogId: "rf-signal-generator-2",
    label: { "zh-TW": "RF · EXG", en: "RF · EXG" },
    position: tuple(
      instrumentWorldPosition(
        0,
        additionalRack.leftExtraShelves[0] +
          0.09 +
          equipmentSizes["rf-generator"][1] / 2,
        0,
      ),
    ),
    yaw: I.rackRotationY,
  },
  {
    id: "spectrum-analyzer",
    kind: "spectrum-analyzer",
    catalogId: "spectrum-analyzer",
    label: { "zh-TW": "頻譜分析儀 · EXA", en: "Spectrum · EXA" },
    position: tuple(
      instrumentWorldPosition(
        0,
        additionalRack.leftExtraShelves[1] +
          0.09 +
          equipmentSizes["spectrum-analyzer"][1] / 2,
        0,
      ),
    ),
    yaw: I.rackRotationY,
  },
  {
    id: "quantum-controller",
    kind: "quantum-controller",
    catalogId: "quantum-controller",
    label: { "zh-TW": "量子控制器 · SHFQC", en: "Quantum · SHFQC" },
    position: [
      additionalRack.x,
      additionalRack.shelves[0] +
        0.1 +
        equipmentSizes["quantum-controller"][1] / 2,
      additionalRack.z,
    ],
    yaw: additionalRack.yaw,
  },
  {
    id: "electromagnet",
    kind: "electromagnet",
    catalogId: "electromagnet",
    label: { "zh-TW": "電磁鐵", en: "Electromagnet" },
    position: [0, 1.1, 0],
    yaw: 0,
  },
];
export function equipmentUnit(id: EquipmentId) {
  return equipmentUnits.find((unit) => unit.id === id)!;
}
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (v: number) => v * v * (3 - 2 * v);
/**
 * Pull-out choreography for focusing one unit, from p = 0 (in place) to 1:
 * the unit slides forward out of its rack like a drawer, then the camera
 * follows and the rest of the bench fades away.
 */
export function pullStages(p: number) {
  const s = clamp01(p / 0.55);
  return {
    slide: 1 - (1 - s) ** 3,
    camera: smooth(clamp01((p - 0.3) / 0.7)),
    fade: smooth(clamp01((p - 0.45) / 0.45)),
  };
}
/** Where a unit sits once fully pulled out, relative to its rack position. */
export function equipmentPullOffset(id: EquipmentId): VectorTuple {
  const unit = equipmentUnit(id);
  if (unit.kind === "computer") return [0, 0, 0];
  // the magnet cannot slide out of a rack: it lifts off the table instead
  if (unit.kind === "electromagnet") return [0, 0.7, 0];
  const depth = equipmentSizes[unit.kind][2] * 1.15;
  return [Math.sin(unit.yaw) * depth, 0.14, Math.cos(unit.yaw) * depth];
}
/** Full rotation clearance; camera fits the bounding sphere at any device angle. */
export function equipmentFocusPose(id: EquipmentId, aspect: number): ScenePose {
  const unit = equipmentUnit(id),
    size = equipmentSizes[unit.kind];
  const radius = Math.hypot(...size) / 2;
  const distance =
    (radius / Math.sin((34 * Math.PI) / 360)) *
    1.12 *
    Math.max(1, 1 / Math.max(0.35, aspect));
  const side = 0.28,
    vertical = 0.24,
    norm = Math.hypot(1, side, vertical);
  const x =
    ((Math.sin(unit.yaw) + side * Math.cos(unit.yaw)) * distance) / norm;
  const z =
    ((Math.cos(unit.yaw) - side * Math.sin(unit.yaw)) * distance) / norm;
  return {
    target: [...unit.position],
    camera: [
      unit.position[0] + x,
      unit.position[1] + (distance * vertical) / norm,
      unit.position[2] + z,
    ],
    fov: 34,
    externalOpacity: 1,
    housingOpacity: 1,
    poleOpacity: 1,
    explode: 0,
    effects: 0,
    focusX: 0.5,
  };
}
export const equipmentInfo: Record<
  EquipmentKind,
  { model: string; intro: LocaleText; uses: LocaleText[]; source?: string }
> = {
  computer: {
    model: "Code Generator",
    intro: { "zh-TW": "Code Generator", en: "Code Generator" },
    uses: [],
  },
  vna: {
    model: "Rohde & Schwarz · ZNA",
    intro: {
      "zh-TW": "以已知微波訊號測量元件的反射與傳輸，同時讀取振幅和相位。",
      en: "Measures a device’s reflection and transmission using a known microwave signal, resolving both amplitude and phase.",
    },
    uses: [
      {
        "zh-TW": "量測 S 參數與頻率響應。",
        en: "Measure S-parameters and frequency response.",
      },
      {
        "zh-TW": "觀察波導與 YIG 系統的共振及傳輸變化。",
        en: "Observe resonance and transmission changes in the waveguide–YIG system.",
      },
    ],
    source:
      "https://www.rohde-schwarz.com/us/products/test-and-measurement/vnas/rs-zna-vector-network-analyzers_63493-551810.html",
  },
  dc: {
    model: "YOKOGAWA · GS200",
    intro: {
      "zh-TW": "提供穩定、低雜訊的直流電壓或電流，作為實驗的可調偏置來源。",
      en: "Provides stable, low-noise DC voltage or current as an adjustable bias source.",
    },
    uses: [
      {
        "zh-TW": "此架設中，上下線圈各由一台 DC 電源供應。",
        en: "In this setup, the upper and lower coils each have their own DC supply.",
      },
      {
        "zh-TW": "改變供應電流，調整電磁鐵的偏置磁場。",
        en: "Adjust the electromagnet’s bias field through its supply current.",
      },
    ],
    source:
      "https://tmi.yokogawa.com/tw/solutions/products/generators-sources/source-measure-units/gs200/",
  },
  "quantum-controller": {
    model: "Zurich Instruments · SHFQC",
    intro: {
      "zh-TW":
        "將微波訊號產生與量子分析整合在同一台儀器中，用於量子位元的控制與讀出。",
      en: "Combines microwave signal generation and quantum analysis in one instrument for qubit control and readout.",
    },
    uses: [
      {
        "zh-TW": "產生可編程的控制脈衝與讀出訊號。",
        en: "Generate programmable control pulses and readout signals.",
      },
      {
        "zh-TW": "同步訊號時序，分析量子位元的讀出結果。",
        en: "Synchronize signal timing and analyze qubit readout results.",
      },
    ],
    source: "https://www.zhinst.com/en/products/shfqc-qubit-controller/",
  },
  "spectrum-analyzer": {
    model: "Keysight · EXA",
    intro: {
      "zh-TW": "將輸入訊號分解為頻率成分，顯示各頻率的訊號強度。",
      en: "Resolves an input signal into frequency components and displays their signal levels.",
    },
    uses: [
      {
        "zh-TW": "檢查頻譜、諧波與非預期訊號。",
        en: "Inspect spectra, harmonics and unwanted signals.",
      },
      {
        "zh-TW": "觀察雜訊底及訊號品質。",
        en: "Examine the noise floor and signal quality.",
      },
    ],
    source:
      "https://www.keysight.com/us/en/product/N9010B/exa-signal-analyzer-multi-touch-10-hz-44-ghz.html",
  },
  "rf-source": {
    model: "Rohde & Schwarz · SGS100A",
    intro: {
      "zh-TW": "小型微波訊號源，可提供指定頻率與功率的連續波訊號。",
      en: "A compact microwave source that provides continuous-wave signals at a selected frequency and power.",
    },
    uses: [
      {
        "zh-TW": "作為微波激發源或本地振盪器。",
        en: "Serve as a microwave excitation source or local oscillator.",
      },
      {
        "zh-TW": "提供穩定的參考訊號，用於元件測試。",
        en: "Provide a stable reference signal for device testing.",
      },
    ],
    source:
      "https://www.rohde-schwarz.com/products/test-and-measurement/analog-signal-generators/rs-sgs100a-sgma-rf-source_63493-9030.html",
  },
  "rf-generator": {
    model: "Keysight · EXG",
    intro: {
      "zh-TW":
        "可調整頻率與輸出功率的 RF／微波訊號產生器，用於提供可控的測試訊號。",
      en: "An RF/microwave generator with adjustable frequency and output power for controlled test signals.",
    },
    uses: [
      {
        "zh-TW": "提供連續波激發及頻率掃描的測試訊號。",
        en: "Supply CW excitation and frequency-sweep test signals.",
      },
      {
        "zh-TW": "測試元件在不同頻率與功率下的響應。",
        en: "Test device responses at different frequencies and powers.",
      },
    ],
    source:
      "https://www.keysight.com/us/en/product/N5173B/exg-x-series-microwave-analog-signal-generator-9-khz-40-ghz.html",
  },
  electromagnet: {
    model: "QEL · Electromagnet",
    intro: {
      "zh-TW":
        "相向磁極在中央間隙提供偏置磁場，讓 YIG 位於可調整的磁場環境中。",
      en: "Opposing pole pieces provide a bias field across the central gap, placing the YIG in an adjustable magnetic environment.",
    },
    uses: [
      {
        "zh-TW": "以磁場調整 YIG 的磁振子共振條件。",
        en: "Tune the YIG magnon resonance through magnetic bias.",
      },
      {
        "zh-TW": "與微波量測一起觀察磁場改變時的系統響應。",
        en: "Combine magnetic bias with microwave measurements to observe the system response.",
      },
    ],
  },
};
