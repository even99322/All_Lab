/** Pure SI-unit adapter. No DOM, React, Three or display clock participates in solving. */
import {
  complex as c,
  add,
  multiply as mul,
  scale,
  phasor,
  modulusSquared as abs2,
  magnitude,
  type Complex,
} from "../../physics/core/complex";
import {
  solveWaveguide,
  solveStar,
  type WaveguidePart,
  type WaveguideConfig,
} from "../../physics/models/waveguide/solver";
import {
  solveBandgap,
  sampleBandgapFields,
  type BandgapConfig,
} from "../../physics/models/bandgap/solver";
import { solveGse, type GseConfig } from "../../physics/models/gse/solver";
import {
  llgAnalytic,
  kittel,
  cavityEvolution,
  cavityResponse,
  cavityEigenfrequencies,
  type CavityConfig,
} from "../../physics/models/yig/solver";
import { CONVENTIONS } from "../../physics/core/conventions";
import { MODEL_REGISTRY } from "../../physics/registry";
import { deepFreeze } from "../../physics/core/types";
import type { Vector2 } from "../../physics/core/matrix";
import {
  parameters,
  presetNames,
  type SceneId,
  type Parameters,
  type Copy,
} from "./config";
export const TAU = 2 * Math.PI;
const GHz = (x: number) => TAU * x * 1e9,
  MHz = (x: number) => TAU * x * 1e6;
export type Vec3 = readonly [number, number, number];
export type FieldPath = {
  id: string;
  role: "field" | "incident" | "outgoing" | "phasor";
  positions: Vec3[];
  amplitudes: Complex[];
};
export type Body = {
  kind:
    | "guide"
    | "scatterer"
    | "termination"
    | "layer"
    | "sphere"
    | "cavity"
    | "coupling";
  position: Vec3;
  size: Vec3;
  rotationY?: number;
  material?: number;
};
export type Label = { position: Vec3; text: string };
export type Plot = {
  id: string;
  title: Copy;
  xLabel: string;
  yLabel: string;
  xMin: number;
  xMax: number;
  curves: {
    id: string;
    label: string;
    points: { x: number; y: number }[];
    color: number;
  }[];
  cursor?: number;
};
export type Frame = {
  time: number;
  magnetization?: Vec3;
  populations?: readonly number[];
  norm: number;
  energy?: number;
};
export type Metric = { label: Copy; value: number | null; unit: string };
export type Snapshot = {
  modelId: string;
  modelVersion: string;
  configRevision: number;
  sceneId: SceneId;
  parameters: Parameters;
  physicsConvention: typeof CONVENTIONS;
  inputParameters: unknown;
  parameterUnits: Readonly<Record<string, string>>;
  solverStatus: "solved";
  visualizationMetadata: {
    timeRescaled: boolean;
    schematicGeometry: boolean;
    fieldGain: number;
  };
  raw: unknown;
  fields: FieldPath[];
  bodies: Body[];
  labels: Label[];
  plots: Plot[];
  timeline: Frame[];
  drivenFrame?: Frame;
  metrics: Metric[];
  complex: Record<string, Complex>;
  warnings: Copy[];
  displayGain: number;
  phaseRate: number;
  timeWindow: number;
  playbackDurationSeconds: number;
  bounds: number;
  inputPower: number | null;
  outputPower: number | null;
  balanceResidual: number | null;
  assumptions: Copy[];
};
const lin = (a: number, b: number, n = 401) =>
  Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1));
const metric = (
  en: string,
  zh: string,
  value: number | null,
  unit = "",
): Metric => ({ label: [en, zh], value, unit });
const curve = (
  id: string,
  label: string,
  points: { x: number; y: number }[],
  color: number,
) => ({ id, label, points, color });
const zero = c(0);
export function validateParameters(
  id: SceneId,
  p: Parameters,
  revision: number,
) {
  if (!Number.isSafeInteger(revision) || revision < 0)
    throw Error("Invalid configuration revision");
  if (
    !Number.isSafeInteger(p.preset) ||
    p.preset! < 0 ||
    p.preset! >= presetNames[id].length
  )
    throw Error("Invalid preset");
  for (const spec of parameters(id, p)) {
    const x = p[spec.key];
    if (
      !Number.isFinite(x) ||
      x! < spec.min ||
      x! > spec.max ||
      (spec.options && !Number.isSafeInteger(x))
    )
      throw Error(`Invalid ${spec.key}: ${spec.min} ≤ value ≤ ${spec.max}`);
  }
  if (id === "bandgap" && !Number.isSafeInteger(p.cells))
    throw Error("Cell count must be an integer");
  if (id === "waveguide" && p.preset === 3 && p.inputPort !== 0)
    throw Error("The terminated right port cannot be externally driven");
}
function base(id: SceneId, p: Parameters, r: number): Snapshot {
  return {
    sceneId: id,
    modelId: "",
    modelVersion: "1.0.0",
    configRevision: r,
    parameters: { ...p },
    physicsConvention: CONVENTIONS,
    inputParameters: null,
    parameterUnits: MODEL_REGISTRY[id].units,
    solverStatus: "solved",
    visualizationMetadata: {
      timeRescaled: true,
      schematicGeometry: true,
      fieldGain: 1,
    },
    raw: null,
    fields: [],
    bodies: [],
    labels: [],
    plots: [],
    timeline: [],
    metrics: [],
    complex: {},
    warnings: [],
    displayGain: 1,
    phaseRate: (TAU * (p.frequency ?? 5)) / 5,
    timeWindow: 0,
    playbackDurationSeconds: 10,
    bounds: 7,
    inputPower: null,
    outputPower: null,
    balanceResidual: null,
    assumptions: [],
  };
}
function finish(s: Snapshot): Snapshot {
  const max = Math.max(
    1,
    ...s.fields.flatMap((f) => f.amplitudes.map(magnitude)),
  );
  s.displayGain = 0.72 / max;
  s.visualizationMetadata.fieldGain = s.displayGain;
  if (s.balanceResidual !== null && Math.abs(s.balanceResidual) > 1e-8)
    s.warnings.push([
      "Power-balance residual exceeds1e-8; do not interpret this state as verified.",
      "功率平衡殘差超過 1e-8；此狀態不可視為已驗證。",
    ]);
  return deepFreeze(s);
}
export function fourPortState(
  omega: number,
  length: number,
  velocity: number,
  inputPort: number,
) {
  const phase = phasor((omega * length) / 2 / velocity),
    input = [zero, zero, zero, zero];
  input[inputPort] = c(1);
  const junction = solveStar(input.map((z) => mul(z, phase))),
    outgoing = junction.outgoingAmplitudes.map((z) => mul(z, phase));
  return {
    ...junction,
    incidentAmplitudes: input,
    outgoingAmplitudes: outgoing,
    junctionIncident: input.map((z) => mul(z, phase)),
    junctionOutgoing: junction.outgoingAmplitudes,
    scatteringMatrix: junction.scatteringMatrix.map((row) =>
      row.map((z) => mul(mul(phase, z), phase)),
    ),
  };
}
function waveguide(p: Parameters, r: number): Snapshot {
  const s = base("waveguide", p, r),
    L = p.length! * 1e-3,
    v = p.velocity! * 1e6,
    omega = GHz(p.frequency!),
    j = p.inputPort!;
  const guide = (cross = false) => {
    s.bodies.push({
      kind: "guide",
      position: [0, -0.28, 0],
      size: [11, 0.22, 1.45],
    });
    if (cross)
      s.bodies.push({
        kind: "guide",
        position: [0, -0.28, 0],
        size: [11, 0.22, 1.45],
        rotationY: Math.PI / 2,
      });
  };
  if (p.preset === 4) {
    const q = fourPortState(omega, L, v, j);
    s.raw = q;
    s.inputParameters = {
      omega,
      lengthM: L,
      velocityMPerS: v,
      inputPort: j,
      referencePlane: "external arm ends; equal arm length L/2",
    };
    s.modelId = "qel.waveguide.ideal-four-port-star";
    guide(true);
    const dirs: Vec3[] = [
      [-1, 0, 0],
      [1, 0, 0],
      [0, 0, -1],
      [0, 0, 1],
    ];
    dirs.forEach((d, i) => {
      const distances = lin(
        0,
        L / 2,
        Math.max(65, Math.ceil(((omega * L) / 2 / v / TAU) * 16) + 1),
      );
      s.fields.push({
        id: `arm${i}`,
        role: "field",
        positions: distances.map((x) => [
          ((d[0] * x) / L) * 11,
          0.4,
          ((d[2] * x) / L) * 11,
        ]),
        amplitudes: distances.map((x) =>
          add(
            mul(q.junctionOutgoing[i]!, phasor((omega * x) / v)),
            mul(q.junctionIncident[i]!, phasor((-omega * x) / v)),
          ),
        ),
      });
      s.labels.push({
        text: `Port ${i + 1}`,
        position: [d[0] * 5.6, 0.8, d[2] * 5.6],
      });
    });
    s.inputPower = 1;
    s.outputPower = q.outputPowers.reduce((a, b) => a + b, 0);
    s.balanceResidual = q.absorbedPower;
    s.metrics = q.outputPowers.map((x, i) =>
      metric(`Port ${i + 1} output`, `埠 ${i + 1} 輸出`, x, "W"),
    );
    s.metrics.push(
      metric("All-port output", "全埠總輸出", s.outputPower, "W"),
      metric("Absorption", "吸收", q.absorbedPower, "W"),
    );
    q.scatteringMatrix.forEach((row, i) =>
      row.forEach((z, k) => (s.complex[`S${i + 1}${k + 1}`] = z)),
    );
    const f = lin(4.6, 5.4);
    s.plots = [
      {
        id: "ports",
        title: ["Complete four-port power", "完整四埠功率"],
        xLabel: "Frequency / GHz",
        yLabel: "Output power / W",
        xMin: 4.6,
        xMax: 5.4,
        cursor: p.frequency,
        curves: dirs.map((_, i) =>
          curve(
            `p${i + 1}`,
            `Port ${i + 1}`,
            f.map((x) => ({
              x,
              y: fourPortState(GHz(x), L, v, j).outputPowers[i]!,
            })),
            i + 1,
          ),
        ),
      },
    ];
    s.assumptions.push([
      "Sij=1/2−δij at the ideal junction. Equal arms shift reference planes by exp(ikL/2) on each side of S. All4 outputs are counted.",
      "理想接點 Sij=1/2−δij；等長臂以 exp(ikL/2) 移動各埠參考平面，完整計入 4 個輸出。",
    ]);
    return finish(s);
  }
  const count = p.preset === 0 ? 0 : p.preset === 1 ? 1 : 2,
    parts: WaveguidePart[] = [],
    centers: number[] = [];
  for (let i = 0; i <= count; i++) {
    parts.push({
      kind: "propagation",
      lengthM: L / (count + 1),
      velocityMPerS: v,
    });
    if (i < count) {
      centers.push(((i + 1) * L) / (count + 1));
      parts.push({
        kind: "resonator",
        omega0: GHz(i === 0 ? p.omega1! : p.omega2!),
        kappaExternal: MHz(i === 0 ? p.coupling! : p.coupling2!),
        gammaInternal: MHz(i === 0 ? p.loss! : p.loss2!),
      });
    }
  }
  const config: WaveguideConfig = {
      omega,
      parts,
      configRevision: r,
      input: j === 0 ? [c(1), zero] : [zero, c(1)],
      ...(p.preset === 3
        ? { termination: scale(phasor((p.rhoPhase! * Math.PI) / 180), p.rho!) }
        : {}),
    },
    q = solveWaveguide(config);
  s.raw = q;
  s.inputParameters = config;
  s.modelId = q.modelId;
  guide();
  centers.forEach((x) =>
    s.bodies.push({
      kind: "scatterer",
      position: [-5.5 + (11 * x) / L, 0.65, 0],
      size: [0.45, 0.45, 0.45],
    }),
  );
  let offset = 0;
  const envelope: { x: number; y: number }[] = [];
  parts.forEach((part, i) => {
    if (part.kind !== "propagation") return;
    const boundary = q.interfaces[i];
    if (!boundary) {
      s.warnings.push([
        "Internal field is nonunique in an isolated dark cavity.",
        "隔離暗腔的內部場不唯一。",
      ]);
      offset += part.lengthM;
      return;
    }
    const x = lin(
        0,
        part.lengthM,
        Math.max(65, Math.ceil(((omega * part.lengthM) / v / TAU) * 16) + 1),
      ),
      pos = x.map((x) => [-5.5 + (11 * (offset + x)) / L, 0.42, 0] as Vec3),
      amps = x.map((x) =>
        add(
          mul(boundary.forward, phasor((omega * x) / v)),
          mul(boundary.backward, phasor((-omega * x) / v)),
        ),
      );
    s.fields.push({
      id: `segment${i}`,
      role: "field",
      positions: pos,
      amplitudes: amps,
    });
    s.fields.push(
      {
        id: `forward${i}`,
        role: "incident",
        positions: pos.map((v) => [v[0], 0.25, -0.42]),
        amplitudes: x.map((x) =>
          mul(boundary.forward, phasor((omega * x) / v)),
        ),
      },
      {
        id: `backward${i}`,
        role: "outgoing",
        positions: pos.map((v) => [v[0], 0.25, 0.42]),
        amplitudes: x.map((x) =>
          mul(boundary.backward, phasor((-omega * x) / v)),
        ),
      },
    );
    s.complex[`Forward at x=${(offset * 1000).toFixed(2)}mm`] =
      boundary.forward;
    s.complex[`Backward at x=${(offset * 1000).toFixed(2)}mm`] =
      boundary.backward;
    amps.forEach((z, k) =>
      envelope.push({ x: (offset + x[k]!) * 1e3, y: magnitude(z) }),
    );
    offset += part.lengthM;
  });
  s.labels = [
    { text: "Port 1 · x=0", position: [-5.2, 1.3, 0] },
    {
      text: p.preset === 3 ? "ρ · right plane" : `Port 2 · x=${p.length}mm`,
      position: [5.1, 1.3, 0],
    },
  ];
  if (p.preset === 3)
    s.bodies.push({
      kind: "termination",
      position: [5.6, 0.1, 0],
      size: [0.2, 1.1, 1.8],
    });
  const output = q.outputPowers.reduce((a, b) => a + b, 0);
  s.inputPower = q.incidentPower;
  s.outputPower = output;
  s.balanceResidual =
    q.incidentPower - output - q.absorbedPower - q.terminationPower;
  s.metrics = [
    metric("Input", "入射", q.incidentPower, "W"),
    ...q.outputPowers.map((x, i) =>
      metric(`Port ${i + 1} output`, `埠 ${i + 1} 輸出`, x, "W"),
    ),
    metric("Material loss", "材料耗散", q.absorbedPower, "W"),
    metric("Termination loss", "終端損耗", q.terminationPower, "W"),
    metric("Balance residual", "平衡殘差", s.balanceResidual, "W"),
  ];
  q.scatteringMatrix.forEach((row, i) =>
    row.forEach((z, k) => (s.complex[`S${i + 1}${k + 1}`] = z)),
  );
  if (q.effectiveReflection)
    s.complex["Effective S11 (terminated)"] = q.effectiveReflection;
  const fs = lin(4.6, 5.4),
    scan = fs.map((f) => solveWaveguide({ ...config, omega: GHz(f) }));
  s.plots = [
    {
      id: "powers",
      title: ["Port-resolved spectrum", "各埠功率頻譜"],
      xLabel: "Frequency / GHz",
      yLabel: "Power / W",
      xMin: 4.6,
      xMax: 5.4,
      cursor: p.frequency,
      curves: [
        ...q.outputPowers.map((_, i) =>
          curve(
            `port${i + 1}`,
            `Port ${i + 1} output`,
            scan.map((z, k) => ({ x: fs[k]!, y: z.outputPowers[i]! })),
            i + 1,
          ),
        ),
        curve(
          "material",
          "Material loss",
          scan.map((z, k) => ({ x: fs[k]!, y: z.absorbedPower })),
          3,
        ),
        ...(p.preset === 3
          ? [
              curve(
                "termination",
                "Termination loss",
                scan.map((z, k) => ({ x: fs[k]!, y: z.terminationPower })),
                4,
              ),
            ]
          : []),
      ],
    },
    {
      id: "envelope",
      title: ["Standing-wave envelope", "駐波包絡"],
      xLabel: "Position / mm",
      yLabel: "|F+B| / √W",
      xMin: 0,
      xMax: p.length!,
      curves: [curve("envelope", "|F+B|", envelope, 1)],
    },
  ];
  if (
    p.preset !== 0 &&
    (p.loss! < 1 ||
      p.loss2! < 1 ||
      p.coupling! + p.loss! < 20 ||
      p.coupling2! + p.loss2! < 20)
  )
    s.warnings.push([
      "The401-point frequency grid is2MHz apart; narrow / subradiant features may be under-resolved. The selected-point solution is independent of this grid.",
      "401 點頻率網格間距為 2MHz；窄線寬／次輻射特徵可能取樣不足，當前單點解不依賴該網格。",
    ]);
  s.assumptions.push(
    [
      "Scalar lossless TEM segments and passive point scatterers. Field lines are 1D schematic complex amplitudes, not a Maxwell3D field.",
      "無損純量 TEM 波段與被動點散射中心；場線為一維複數振幅示意，非 Maxwell 三維場。",
    ],
    [
      "For a termination, the2×2 matrix belongs to the unterminated network; the actual remaining port uses Effective S11.",
      "終端配置的 2×2 矩陣屬於未封端網路；實際單一開放埠使用 Effective S11。",
    ],
  );
  return finish(s);
}
function bandgap(p: Parameters, r: number): Snapshot {
  const s = base("bandgap", p, r),
    a = p.period! * 1e-3,
    Z0 = 50,
    amplitude = p.amplitude!,
    config: BandgapConfig = {
      omega: GHz(p.frequency!),
      velocityMPerS: p.velocity! * 1e6,
      layers: [
        { index: Z0 / p.zA!, thicknessM: a * p.ratio! },
        { index: Z0 / p.zB!, thicknessM: a * (1 - p.ratio!) },
      ],
      cells: p.cells!,
      externalImpedance: 1,
      configRevision: r,
    };
  const q = solveBandgap(config),
    field = sampleBandgapFields(
      config,
      Math.max(
        7,
        Math.ceil(
          (Math.max(
            ...config.layers.map(
              (layer) =>
                (config.omega * layer.index * layer.thicknessM) /
                config.velocityMPerS,
            ),
          ) /
            TAU) *
            16,
        ) + 1,
      ),
    ),
    L = a * p.cells!;
  s.raw = q;
  s.inputParameters = config;
  s.modelId = q.modelId;
  for (let i = 0; i < p.cells! * 2; i++) {
    const f = i % 2 === 0 ? p.ratio! : 1 - p.ratio!,
      start = (Math.floor(i / 2) + (i % 2 ? p.ratio! : 0)) * a;
    s.bodies.push({
      kind: "layer",
      position: [-5.5 + (11 * (start + (a * f) / 2)) / L, -0.2, 0],
      size: [(11 * a * f) / L, 0.65, 1.7],
      material: i % 2,
    });
  }
  s.fields = [
    {
      id: "layer-field",
      role: "field",
      positions: field.samples.map((x) => [
        -5.5 + (11 * x.positionM) / L,
        0.7,
        0,
      ]),
      amplitudes: field.samples.map((x) => scale(x.electric, amplitude)),
    },
  ];
  const leftXs = lin(-0.9, 0, 33),
    rightXs = lin(0, 0.9, 33),
    beta = config.omega / config.velocityMPerS;
  s.fields.push(
    {
      id: "incident-reflected",
      role: "incident",
      positions: leftXs.map((x) => [-5.5 + x, 0.7, 0]),
      amplitudes: leftXs.map((x) =>
        scale(
          add(
            phasor((beta * x * L) / 11),
            mul(q.scatteringMatrix[0][0], phasor((-beta * x * L) / 11)),
          ),
          amplitude,
        ),
      ),
    },
    {
      id: "transmitted",
      role: "outgoing",
      positions: rightXs.map((x) => [5.5 + x, 0.7, 0]),
      amplitudes: rightXs.map((x) =>
        scale(
          mul(q.scatteringMatrix[1][0], phasor((beta * x * L) / 11)),
          amplitude,
        ),
      ),
    },
  );
  s.labels = [
    { text: "A / B · 1D periodic TL", position: [0, 1.8, 0] },
    { text: "Port 1", position: [-5.5, 1.2, 0] },
    { text: "Port 2", position: [5.5, 1.2, 0] },
  ];
  s.complex = {
    "Bloch K (rad/m)": q.blochWaveNumber,
    "Bloch multiplier": q.blochMultiplier,
    S11: q.scatteringMatrix[0][0],
    S21: q.scatteringMatrix[1][0],
  };
  s.inputPower = amplitude ** 2;
  s.outputPower = amplitude ** 2 * (q.reflection + q.transmission);
  s.balanceResidual = amplitude ** 2 * q.absorption;
  s.metrics = [
    metric("Reflection R", "反射率 R", q.reflection),
    metric("Transmission T", "透射率 T", q.transmission),
    metric("R + T", "R + T", q.reflection + q.transmission),
    metric("Im(K)a", "Im(K)a", q.blochWaveNumber.im * a),
    metric("Trace /2", "跡 /2", q.traceHalf),
    metric("Input power", "入射功率", s.inputPower, "W"),
    metric(
      "Infinite Bloch gap (1=yes)",
      "無限 Bloch 禁帶（1=是）",
      q.classification === "forbidden" ? 1 : 0,
    ),
    metric("Bloch residual", "Bloch 殘差", q.blochResidual),
  ];
  const fs = lin(1.5, 8.5),
    scan = fs.map((f) =>
      solveBandgap({ ...config, omega: GHz(f), includeLocalFields: false }),
    );
  s.plots = [
    {
      id: "finite",
      title: [
        "Finite N · reflection / transmission",
        "有限 N 結構 · 反射／透射",
      ],
      xLabel: "Frequency / GHz",
      yLabel: "Power fraction",
      xMin: 1.5,
      xMax: 8.5,
      cursor: p.frequency,
      curves: [
        curve(
          "R",
          "R",
          scan.map((x, i) => ({ x: fs[i]!, y: x.reflection })),
          2,
        ),
        curve(
          "T",
          "T",
          scan.map((x, i) => ({ x: fs[i]!, y: x.transmission })),
          1,
        ),
      ],
    },
    {
      id: "bloch",
      title: [
        "Infinite periodic structure · Bloch criterion",
        "無限週期結構 · Bloch 判據",
      ],
      xLabel: "Frequency / GHz",
      yLabel: "Re(Ka)/π, Im(Ka)/π, gap indicator",
      xMin: 1.5,
      xMax: 8.5,
      cursor: p.frequency,
      curves: [
        curve(
          "reK",
          "Re(Ka)/π",
          scan.map((x, i) => ({
            x: fs[i]!,
            y: (x.blochWaveNumber.re * a) / Math.PI,
          })),
          1,
        ),
        curve(
          "imK",
          "Im(Ka)/π",
          scan.map((x, i) => ({
            x: fs[i]!,
            y: (x.blochWaveNumber.im * a) / Math.PI,
          })),
          2,
        ),
        curve(
          "gap",
          "Forbidden interval (1=yes)",
          scan.map((x, i) => ({
            x: fs[i]!,
            y: x.classification === "forbidden" ? 1 : 0,
          })),
          3,
        ),
      ],
    },
    {
      id: "envelope",
      title: ["Finite-stack local field envelope", "有限結構局域場包絡"],
      xLabel: "Position / mm",
      yLabel: "Normalized TL |E|",
      xMin: 0,
      xMax: L * 1000,
      curves: [
        curve(
          "field",
          "|E|",
          field.samples.map((x) => ({
            x: x.positionM * 1000,
            y: magnitude(x.electric) * amplitude,
          })),
          1,
        ),
      ],
    },
  ];
  s.assumptions.push(
    [
      "Lossless scalar1D dielectric/TL stack, n=50Ω/Z and reference impedance50Ω. R+T=1; low T is not absorption. No full3D magnonic band calculation.",
      "無損純量一維介電／傳輸線，n=50Ω/Z、參考阻抗 50Ω；R+T=1，低透射不等於吸收，非三維磁振子能帶計算。",
    ],
    [
      "The finite spectrum uses401 points (17.5MHz spacing); narrow finite-stack resonances may be under-resolved. The Bloch trace test concerns an infinite periodic medium; finite-N transmission is a separate scattering calculation. K is a folded branch, not a group velocity.",
      "有限頻譜使用 401 點（17.5MHz 間距），窄共振可能取樣不足。Bloch 跡判據描述無限週期介質；有限 N 透射由獨立散射串接求得。K 為折疊分支，不是群速度。",
    ],
  );
  return finish(s);
}
function gse(p: Parameters, r: number): Snapshot {
  const s = base("gse", p, r),
    d = p.spacing! * 1e-3,
    config: GseConfig = {
      omega: GHz(p.frequency!),
      velocityMPerS: p.velocity! * 1e6,
      positionsM: [0, d, 2 * d],
      referencePlaneM: 0,
      weights: [
        c(1),
        scale(phasor((p.weightPhase! * Math.PI) / 180), p.weight!),
        c(1),
      ],
      kappa0: MHz(p.kappa!),
      gammaInternal: MHz(p.loss!),
      envelopeBandwidth: MHz(p.bandwidth!),
      configRevision: r,
    },
    q = solveGse(config),
    gain = (abs2(q.FR) + abs2(q.FL)) / 2;
  s.raw = q;
  s.inputParameters = config;
  s.modelId = q.modelId;
  s.phaseRate = (TAU * p.frequency!) / 5;
  s.bodies = [
    { kind: "guide", position: [0, -0.3, 0], size: [11, 0.22, 1.5] },
    { kind: "sphere", position: [0, 2.4, 0], size: [4.1, 0.65, 0.65] },
  ];
  const x = [-3.5, 0, 3.5];
  x.forEach((a, i) => {
    s.bodies.push({
      kind: "coupling",
      position: [d === 0 ? 0 : a, 1.1, 0],
      size: [0.12, 2.2, 0.12],
    });
    s.labels.push({
      text: `x${i + 1}=${(i * d * 1000).toFixed(1)}mm`,
      position: [d === 0 ? 0 : a, -0.8, 0],
    });
  });
  s.labels.push({ text: "ONE collective mode", position: [0, 3.5, 0] });
  let sum = c(0);
  q.phasorsRight.forEach((z, i) => {
    const start = sum;
    sum = add(sum, z);
    s.fields.push({
      id: `phasor${i}`,
      role: "phasor",
      positions: [
        [start.re - 1.5, 0.6 + start.im, 2.3],
        [sum.re - 1.5, 0.6 + sum.im, 2.3],
      ],
      amplitudes: [zero, zero],
    });
    s.labels.push({
      text: `c${i + 1}`,
      position: [
        (start.re + sum.re) / 2 - 1.5,
        1.0 + (start.im + sum.im) / 2,
        2.3,
      ],
    });
    const xs = lin(-0.35, 0.35, 41);
    s.fields.push({
      id: `localphase${i}`,
      role: "incident",
      positions: xs.map((t) => [x[i]! + t, 0.3, -0.3]),
      amplitudes: xs.map(() => z),
    });
  });
  s.fields.push({
    id: "phasor-sum",
    role: "phasor",
    positions: [
      [-1.5, 0.6, 2.3],
      [sum.re - 1.5, 0.6 + sum.im, 2.3],
    ],
    amplitudes: [zero, zero],
  });
  s.complex = {
    FR: q.FR,
    FL: q.FL,
    Kernel: q.kernel,
    "Self-energy (rad/s)": q.selfEnergy,
  };
  q.phasorsRight.forEach((z, i) => (s.complex[`Right phasor ${i + 1}`] = z));
  q.phasorsLeft.forEach((z, i) => (s.complex[`Left phasor ${i + 1}`] = z));
  s.metrics = [
    metric("Geometric interference factor", "幾何干涉因子", gain),
    metric(
      "κeff / κ₀",
      "κeff / κ₀",
      p.kappa === 0 ? null : q.kappaEffective / config.kappa0,
    ),
    metric("κR / 2π", "κR / 2π", q.kappaR / TAU / 1e6, "MHz"),
    metric("κL / 2π", "κL / 2π", q.kappaL / TAU / 1e6, "MHz"),
    metric("κeff / 2π", "κeff / 2π", q.kappaEffective / TAU / 1e6, "MHz"),
    metric("Lamb shift / 2π", "Lamb 位移 / 2π", q.lambShift / TAU / 1e6, "MHz"),
    metric("Intrinsic energy rate /2π", "內耗能量率 /2π", p.loss!, "MHz"),
    metric(
      "Phase φ",
      "傳播相位 φ",
      (((config.omega * d) / config.velocityMPerS) * 180) / Math.PI,
      "°",
    ),
    metric(
      "Conservative delay × rate",
      "保守延遲 × 衰減率",
      q.conservativeDelay,
    ),
  ];
  const phases = lin(0, 360),
    scan = phases.map((phi) => {
      const spacing =
        ((phi / 360) * config.velocityMPerS) / (p.frequency! * 1e9);
      return solveGse({ ...config, positionsM: [0, spacing, 2 * spacing] });
    });
  s.plots = [
    {
      id: "phase",
      title: ["Three-point interference · phase scan", "三點干涉 · 相位掃描"],
      xLabel: "Phase φ / °",
      yLabel: "Geometric factor (|FR|²+|FL|²)/2",
      xMin: 0,
      xMax: 360,
      cursor:
        ((((((config.omega * d) / config.velocityMPerS) * 180) / Math.PI) %
          360) +
          360) %
        360,
      curves: [
        curve(
          "enhancement",
          "Geometric interference factor",
          scan.map((z, i) => ({
            x: phases[i]!,
            y: (abs2(z.FR) + abs2(z.FL)) / 2,
          })),
          1,
        ),
      ],
    },
    {
      id: "shift",
      title: ["Markov kernel · Lamb shift", "Markov 核 · Lamb 位移"],
      xLabel: "Phase φ / °",
      yLabel: "Lamb shift / 2π MHz",
      xMin: 0,
      xMax: 360,
      curves: [
        curve(
          "shift",
          "ΔLS /2π",
          scan.map((z, i) => ({ x: phases[i]!, y: z.lambShift / TAU / 1e6 })),
          2,
        ),
      ],
    },
  ];
  let prefix = c(0);
  const phasorCurves = q.phasorsRight.map((z, i) => {
    const previous = prefix;
    prefix = add(prefix, z);
    return curve(
      `phasor${i + 1}`,
      `c${i + 1} exp(ikx${i + 1})`,
      [
        { x: previous.re, y: previous.im },
        { x: prefix.re, y: prefix.im },
      ],
      i + 1,
    );
  });
  phasorCurves.push(
    curve(
      "sum",
      "F_R",
      [
        { x: 0, y: 0 },
        { x: q.FR.re, y: q.FR.im },
      ],
      4,
    ),
  );
  s.plots.push({
    id: "phasors",
    title: ["Complex phasors · head-to-tail sum", "複數相量 · 首尾相加"],
    xLabel: "Real",
    yLabel: "Imaginary",
    xMin: -4.5,
    xMax: 4.5,
    curves: phasorCurves,
  });
  s.warnings.push([
    "Full port-resolved GSE scattering is unavailable. These plots show the verified ideal kernel, not a transmission spectrum.",
    "尚無可驗證的完整 GSE 埠散射係數；圖表為已驗證理想核，不是透射頻譜。",
  ]);
  if (q.markovValidity === "warning")
    s.warnings.push([
      "MARKOV_DELAY: delay × rate/bandwidth is not ≪1. No delayed time dynamics are represented.",
      "MARKOV_DELAY：延遲 × 衰減率／頻寬非遠小於 1；此圖不代表延遲時間動力學。",
    ]);
  s.assumptions.push(
    [
      "Schematic geometry is reframed to fit; point labels carry the physical distances. ONE oscillator, three spatial points. Each local complex amplitude is added before computing power. No many-body Dicke claim.",
      "幾何重新取景以適應視窗，耦合點標籤標示物理距離。一個振盪模態、三個空間耦合位置；先相加複數振幅再算功率，不宣稱多體 Dicke 超輻射。",
    ],
    [
      "Equal real weights give (1+2cosφ)². A radiative dark point does not remove intrinsic loss. Shift is evaluated at the operating frequency, not a self-consistent shifted pole.",
      "實等權時得到 (1+2cosφ)²；輻射暗點不會消除內耗。位移在操作頻率求得，非自洽位移極點。",
    ],
  );
  return finish(s);
}
function yig(p: Parameters, r: number): Snapshot {
  const s = base("yig", p, r),
    gamma = GHz(p.gamma!),
    B = p.field! * 1e-3,
    alpha = p.preset === 0 ? 0 : p.alpha!,
    angle = (p.angle! * Math.PI) / 180,
    T = p.duration! * 1e-9;
  const K = kittel({
    B0T: B,
    anisotropyT: p.anisotropy! * 1e-3,
    MsAM: p.ms! * 1000,
    demag: p.shape === 0 ? [1 / 3, 1 / 3, 1 / 3] : [0, 1, 0],
    gammaAbs: gamma,
    alpha,
  });
  s.timeWindow = T;
  s.phaseRate = 0;
  s.bodies = [
    {
      kind: "sphere",
      position: [-1.4, 1, 0],
      size: p.preset! >= 2 && p.shape === 1 ? [1.5, 1.5, 0.15] : [1, 1, 1],
    },
  ];
  s.labels = [
    { text: "B₀ · +Z", position: [-3.2, 2.75, 0] },
    { text: "+X", position: [0.4, 0.9, 0] },
    { text: "+Y", position: [-1.4, 0.9, -1.8] },
  ];
  const cycles =
    p.preset === 2
      ? 0
      : (p.preset! < 2
          ? (gamma * B) / (1 + alpha * alpha) / TAU
          : Math.hypot(
              GHz(p.cavityFrequency!) - K.omega,
              2 * MHz(p.coupling!),
            ) / TAU) * T;
  const intervals = Math.max(800, Math.ceil(cycles * 16));
  if (intervals > 4096)
    throw Error(
      "Time window would exceed256 resolved oscillation cycles. Shorten Physical time window before increasing field / detuning. No aliased trajectory was accepted.",
    );
  s.playbackDurationSeconds = Math.max(10, cycles / 2);
  const times = lin(0, T, intervals + 1);
  if (p.preset! < 3) {
    const config = {
        fieldT: [0, 0, B] as Vec3,
        initial: [Math.sin(angle), 0, Math.cos(angle)] as Vec3,
        gammaAbs: gamma,
        alpha,
        MsAM: p.ms! * 1000,
        configRevision: r,
      },
      states = times.map((t) => llgAnalytic(config, t));
    s.raw = { config, kittel: K, initial: states[0] };
    s.inputParameters = {
      llg: config,
      kittel: {
        B0T: B,
        anisotropyT: p.anisotropy! * 1e-3,
        MsAM: p.ms! * 1000,
        demag: p.shape === 0 ? [1 / 3, 1 / 3, 1 / 3] : [0, 1, 0],
        gammaAbs: gamma,
        alpha,
      },
      timeWindowSeconds: T,
    };
    s.modelId =
      p.preset === 2 ? "qel.yig.ellipsoid.kittel" : "qel.yig.static-field.llg";
    s.timeline =
      p.preset === 2
        ? [{ time: 0, magnetization: [0, 0, 1], norm: 1 }]
        : states.map((x) => ({
            time: x.time,
            magnetization: x.magnetization,
            norm: x.norm,
            energy: x.energyDensityJPerM3,
          }));
    s.complex["Initial transverse mX+i mY"] = c(
      config.initial[0],
      config.initial[1],
    );
    s.complex["Small-α uncoupled Kittel pole (rad/s)"] = c(
      K.omega,
      -K.smallAlphaAmplitudeRate,
    );
    s.metrics = [
      metric("Kittel frequency", "Kittel 頻率", K.omega / TAU / 1e9, "GHz"),
      metric("Initial |m|", "初始 |m|", 1),
      metric("LLG α used", "LLG 使用 α", alpha),
      metric("Gyromagnetic ratio /2π", "旋磁比 /2π", p.gamma!, "GHz/T"),
    ];
    const bs = lin(0.01, 0.4);
    s.plots =
      p.preset === 2
        ? [
            {
              id: "kittel",
              title: [
                "Sphere versus in-plane film · Kittel",
                "球體與面內薄膜 · Kittel",
              ],
              xLabel: "B₀ / T",
              yLabel: "Frequency / GHz",
              xMin: 0.01,
              xMax: 0.4,
              cursor: B,
              curves: [0, 1].map((shape, i) =>
                curve(
                  `shape${shape}`,
                  shape === 0 ? "Sphere" : "In-plane film",
                  bs.map((b) => ({
                    x: b,
                    y:
                      kittel({
                        B0T: b,
                        anisotropyT: p.anisotropy! * 1e-3,
                        MsAM: p.ms! * 1000,
                        demag: shape === 0 ? [1 / 3, 1 / 3, 1 / 3] : [0, 1, 0],
                        gammaAbs: gamma,
                        alpha,
                      }).omega /
                      TAU /
                      1e9,
                  })),
                  i + 1,
                ),
              ),
            },
          ]
        : [
            {
              id: "magnetization",
              title: ["Solved macrospin trajectory", "巨自旋解軌跡"],
              xLabel: "Time / ns",
              yLabel: "Normalized magnetization",
              xMin: 0,
              xMax: p.duration!,
              curves: [0, 1, 2].map((axis, i) =>
                curve(
                  `m${axis}`,
                  ["mX", "mY", "mZ"][axis]!,
                  states.map((x, k) => ({
                    x: times[k]! * 1e9,
                    y: x.magnetization[axis]!,
                  })),
                  i + 1,
                ),
              ),
            },
            {
              id: "energy",
              title: ["Zeeman energy density", "Zeeman 能量密度"],
              xLabel: "Time / ns",
              yLabel: "Energy density / J m⁻³",
              xMin: 0,
              xMax: p.duration!,
              curves: [
                curve(
                  "energy",
                  "−Mₛ B·m",
                  states.map((x, i) => ({
                    x: times[i]! * 1e9,
                    y: x.energyDensityJPerM3,
                  })),
                  2,
                ),
              ],
            },
          ];
    if (p.preset === 2)
      s.assumptions.push([
        "Kittel mode uses a static equilibrium illustration. No anisotropic finite-angle LLG trajectory is inferred from the small-angle formula.",
        "Kittel 模式顯示靜態平衡示意，不從小角度公式推造異向性有限角 LLG 軌跡。",
      ]);
  } else {
    const ext = MHz(p.external!),
      config: CavityConfig = {
        omegaC: GHz(p.cavityFrequency!),
        omegaK: K.omega,
        g: MHz(p.coupling!),
        W: [
          [c(Math.sqrt(ext)), zero],
          [zero, c(Math.sqrt(ext))],
        ],
        intrinsic: [
          [c(MHz(p.loss!)), zero],
          [zero, c(K.smallAlphaEnergyRate)],
        ],
        configRevision: r,
      },
      eigen = cavityEigenfrequencies(config),
      states = times.map((t) => cavityEvolution(config, [c(1), zero], t));
    s.raw = { config, kittel: K, eigen };
    s.inputParameters = {
      cavity: config,
      initialState: [c(1), zero],
      timeWindowSeconds: T,
      probeOmega: GHz(p.probeFrequency!),
    };
    s.modelId = "qel.yig.cavity-magnon.passive";
    s.bodies.push({
      kind: "cavity",
      position: [2.3, 1, 0],
      size: [1.6, 1.8, 2.2],
    });
    s.labels.push(
      { text: "Microwave mode a", position: [2.3, 2.5, 0] },
      { text: "Magnon mode m", position: [-1.4, -0.5, 0] },
    );
    s.timeline = states.map((x) => ({
      time: x.time,
      populations: x.populations,
      norm: x.totalModalNorm,
    }));
    s.complex = {
      "λ+ (GHz)": scale(eigen.eigenfrequencies[0], 1 / TAU / 1e9),
      "λ− (GHz)": scale(eigen.eigenfrequencies[1], 1 / TAU / 1e9),
    };
    s.metrics = [
      metric("Kittel frequency", "Kittel 頻率", K.omega / TAU / 1e9, "GHz"),
      metric("Coherent g /2π", "相干 g /2π", p.coupling!, "MHz"),
      metric(
        "Magnon energy loss /2π",
        "磁振子能量損耗 /2π",
        K.smallAlphaEnergyRate / TAU / 1e6,
        "MHz",
      ),
      metric("Initial modal norm", "初始模態範數", 1),
    ];
    s.plots = [
      {
        id: "populations",
        title: ["Coherent exchange & modal norm", "相干交換與模態範數"],
        xLabel: "Time / ns",
        yLabel: "Modal population / norm",
        xMin: 0,
        xMax: p.duration!,
        curves: [
          curve(
            "a",
            "|a|²",
            states.map((z, i) => ({
              x: times[i]! * 1e9,
              y: z.populations[0]!,
            })),
            1,
          ),
          curve(
            "m",
            "|m|²",
            states.map((z, i) => ({
              x: times[i]! * 1e9,
              y: z.populations[1]!,
            })),
            2,
          ),
          curve(
            "norm",
            "Total modal norm",
            states.map((z, i) => ({ x: times[i]! * 1e9, y: z.totalModalNorm })),
            3,
          ),
        ],
      },
    ];
    const carrier = (config.omegaC + config.omegaK) / 2;
    const eigenPoints = eigen.eigenfrequencies.map((z) => ({
      x: (z.re - carrier) / TAU / 1e6,
      y: z.im / TAU / 1e6,
    }));
    const eigenBound =
      Math.max(
        1,
        ...eigenPoints.flatMap((x) => [Math.abs(x.x), Math.abs(x.y)]),
      ) * 1.25;
    s.plots.push({
      id: "eigenvalues",
      title: [
        "Complex eigenfrequencies · rotating frame",
        "複數本徵頻率 · 旋轉座標",
      ],
      xLabel: "Re(λ−ωcarrier)/2π MHz",
      yLabel: "Im(λ)/2π MHz",
      xMin: -eigenBound,
      xMax: eigenBound,
      curves: eigenPoints.map((x, i) =>
        curve(`eigen${i}`, i === 0 ? "λ+" : "λ−", [x], i + 1),
      ),
    });
    if (ext > 0) {
      const center = (config.omegaC + config.omegaK) / 2,
        half = Math.max(
          GHz(0.15),
          Math.abs(config.omegaC - config.omegaK) * 0.7,
        ),
        fs = [
          ...new Set([
            ...lin(
              Math.min(center - half, GHz(p.probeFrequency!)),
              Math.max(center + half, GHz(p.probeFrequency!)),
            ),
            ...eigen.eigenfrequencies.flatMap((z) =>
              lin(
                z.re - 8 * Math.max(-z.im, MHz(0.01)),
                z.re + 8 * Math.max(-z.im, MHz(0.01)),
                201,
              ),
            ),
            GHz(p.probeFrequency!),
          ]),
        ]
          .filter((x) => x > 0)
          .sort((a, b) => a - b),
        responses = fs.map((omega) =>
          cavityResponse(config, omega, [c(1), zero] as Vector2),
        );
      s.plots.push({
        id: "response",
        title: ["Driven coupled-mode response", "驅動耦合模態響應"],
        xLabel: "Frequency / GHz",
        yLabel: "Port power fraction",
        xMin: fs[0]! / TAU / 1e9,
        xMax: fs.at(-1)! / TAU / 1e9,
        cursor: p.probeFrequency,
        curves: [
          curve(
            "out1",
            "Port 1 output",
            responses.map((z, i) => ({
              x: fs[i]! / TAU / 1e9,
              y: abs2(z.outgoing[0]),
            })),
            1,
          ),
          curve(
            "out2",
            "Port 2 output",
            responses.map((z, i) => ({
              x: fs[i]! / TAU / 1e9,
              y: abs2(z.outgoing[1]),
            })),
            2,
          ),
          curve(
            "loss",
            "Intrinsic dissipation",
            responses.map((z, i) => ({
              x: fs[i]! / TAU / 1e9,
              y: z.internalLoss,
            })),
            3,
          ),
        ],
      });
      const response = cavityResponse(config, GHz(p.probeFrequency!), [
        c(1),
        zero,
      ]);
      s.complex["Driven cavity amplitude (√J)"] = response.mode[0];
      s.complex["Driven magnon amplitude (√J)"] = response.mode[1];
      s.inputPower = 1;
      s.outputPower = abs2(response.outgoing[0]) + abs2(response.outgoing[1]);
      s.balanceResidual = response.fluxDeficit - response.internalLoss;
      if (p.preset === 4) {
        const populations = response.mode.map(abs2),
          total = populations[0]! + populations[1]!;
        if (total > 0) {
          s.drivenFrame = {
            time: 0,
            populations: populations.map((x) => x / total),
            norm: 1,
          };
          const norm = Math.sqrt(total);
          s.phaseRate = (TAU * p.probeFrequency!) / 5;
          response.mode.forEach((z, i) => {
            s.fields.push({
              id: `modal-phase${i}`,
              role: i === 0 ? "incident" : "outgoing",
              positions: lin(-0.5, 0.5, 33).map((x) => [
                (i === 0 ? 2.3 : -1.4) + x,
                1,
                1,
              ]),
              amplitudes: Array.from({ length: 33 }, () => scale(z, 1 / norm)),
            });
          });
        }
        s.metrics = [
          metric(
            "Driven cavity fraction",
            "驅動腔體比例",
            total > 0 ? populations[0]! / total : null,
          ),
          metric(
            "Driven magnon fraction",
            "驅動磁振子比例",
            total > 0 ? populations[1]! / total : null,
          ),
          metric("Input power", "入射功率", 1, "W"),
          metric(
            "Intrinsic dissipation",
            "內部耗散",
            response.internalLoss,
            "W",
          ),
          ...s.metrics,
          metric("Cavity modal norm", "腔體模態範數", populations[0]!, "J"),
          metric("Magnon modal norm", "磁振子模態範數", populations[1]!, "J"),
        ];
        const responseIndex = s.plots.findIndex((x) => x.id === "response");
        s.plots.unshift(...s.plots.splice(responseIndex, 1));
        s.assumptions.push([
          "In Coupled-mode spectrum, bars and phase indicators use driven modal fractions normalized by |a|²+|m|²; the actual J-normalized mode values are reported separately. The time plot is an independent free-decay initial condition (1,0) under the same H/W, not driven dynamics.",
          "耦合模態頻譜中的柱高與相位指示以 |a|²+|m|² 正規化；實際 J 正規化模態值另列。時間圖為同一 H/W 下初態 (1,0) 的獨立自由衰減，不是驅動動態。",
        ]);
      }
    } else
      s.warnings.push([
        "External coupling is zero: no driven spectrum is fabricated for the isolated modes.",
        "外部耦合為零：不為隔離模態偽造驅動頻譜。",
      ]);
    s.assumptions.push([
      "Two-mode populations are excitation/modal norm, not a measured magnetization cone angle or exact detuned-system energy. Magnon damping2αωK is first order in small α.",
      "兩模態佔據數為激發數／模態範數，非實測磁化錐角或失諧系統的精確能量。磁振子阻尼 2αωK 為小 α 一階近似。",
    ]);
  }
  s.assumptions.push(
    [
      "Physical +Z is drawn vertically, +Y points into the scene. Positive γabs gives +X→+Y precession. The displayed clock is slowed, and LLG vector length remains1.",
      "物理 +Z 畫為垂直，+Y 朝場景內；正 γabs 給出 +X→+Y 進動。顯示時間放慢，LLG 向量長度維持 1。",
    ],
    [
      "Uniform static-field macrospin and small-angle saturated Kittel models are distinct from the separate linear cavity–magnon model. No spatial spin-wave / full Maxwell solution or QEL calibration.",
      "均勻靜態場巨自旋與小角度飽和 Kittel 模型，分別不同於線性腔體—磁振子模型；不含空間自旋波、完整 Maxwell 解或 QEL 校正。",
    ],
  );
  return finish(s);
}

export function buildSnapshot(
  id: SceneId,
  p: Parameters,
  revision: number,
): Snapshot {
  validateParameters(id, p, revision);
  switch (id) {
    case "waveguide":
      return waveguide(p, revision);
    case "bandgap":
      return bandgap(p, revision);
    case "gse":
      return gse(p, revision);
    case "yig":
      return yig(p, revision);
  }
}
export function snapshotCsv(s: Snapshot) {
  return [
    "model_id,model_version,config_revision,plot,curve,x_unit,y_unit,x,y",
    ...s.plots.flatMap((p) =>
      p.curves.flatMap((c) =>
        c.points.map((x) =>
          [
            s.modelId,
            s.modelVersion,
            s.configRevision,
            p.id,
            c.id,
            p.xLabel,
            p.yLabel,
            x.x,
            x.y,
          ]
            .map((v) => `"${String(v).replaceAll('"', '""')}"`)
            .join(","),
        ),
      ),
    ),
  ].join("\r\n");
}
