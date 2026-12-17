export type SceneId = "waveguide" | "yig" | "bandgap" | "gse";
export type Parameters = Readonly<Record<string, number>>;
export type Copy = readonly [string, string];
export type Parameter = {
  key: string;
  label: Copy;
  unit: string;
  min: number;
  max: number;
  step: number;
  advanced?: boolean;
  options?: readonly Copy[];
  definition: Copy;
};
const control = (
  key: string,
  label: Copy,
  unit: string,
  min: number,
  max: number,
  step: number,
  definition: Copy,
  advanced = false,
): Parameter => ({ key, label, unit, min, max, step, definition, advanced });
export const titles: Record<SceneId, Copy> = {
  waveguide: ["Waveguide Universe", "波導中的干涉"],
  yig: ["Inside YIG", "走進磁化動力學"],
  bandgap: ["Bandgap", "週期結構與頻帶"],
  gse: ["Giant Spin Ensemble", "一個模態，三處耦合"],
};
export const initial: Record<SceneId, Parameters> = {
  waveguide: {
    preset: 2,
    frequency: 5,
    length: 120,
    velocity: 150,
    omega1: 4.98,
    omega2: 5.04,
    coupling: 40,
    coupling2: 30,
    loss: 3,
    loss2: 3,
    rho: 1,
    rhoPhase: 180,
    inputPort: 0,
  },
  yig: {
    preset: 1,
    field: 180,
    alpha: 0.025,
    angle: 30,
    gamma: 28,
    ms: 140,
    anisotropy: 0,
    shape: 0,
    coupling: 20,
    loss: 0,
    external: 0,
    cavityFrequency: 5.04,
    probeFrequency: 5.04,
    duration: 2,
  },
  bandgap: {
    preset: 0,
    frequency: 5,
    period: 11.25,
    ratio: 2 / 3,
    zA: 50,
    zB: 25,
    cells: 8,
    amplitude: 1,
    velocity: 150,
  },
  gse: {
    preset: 0,
    frequency: 5,
    spacing: 30,
    velocity: 150,
    kappa: 1,
    loss: 0.25,
    weight: 1,
    weightPhase: 0,
    bandwidth: 5,
  },
};
export const presetNames: Record<SceneId, readonly Copy[]> = {
  waveguide: [
    ["Free propagation", "自由傳播"],
    ["Single scatterer", "單一散射中心"],
    ["Two scatterers", "雙散射中心"],
    ["Reflective termination", "反射終端"],
    ["Ideal four-port junction", "理想四埠接點"],
  ],
  yig: [
    ["Free spin precession", "自由磁化進動"],
    ["Damped precession", "阻尼進動"],
    ["Kittel resonance", "Kittel 共振"],
    ["Coherent photon–magnon exchange", "相干光子—磁振子交換"],
    ["Coupled-mode spectrum", "耦合模態頻譜"],
  ],
  bandgap: [
    ["Quarter-wave stack", "四分之一波長結構"],
    ["Uniform medium", "均勻介質"],
    ["Allowed band", "允許頻帶"],
    ["Longer periodic stack", "較長週期結構"],
  ],
  gse: [
    ["Constructive · 2π", "建設性干涉 · 2π"],
    ["Destructive · 2π/3", "破壞性干涉 · 2π/3"],
    ["Destructive · 4π/3", "破壞性干涉 · 4π/3"],
    ["Phase π", "相位 π"],
    ["Unequal weights", "不等權重"],
  ],
};
export function presetParameters(id: SceneId, index: number): Parameters {
  const p = { ...initial[id], preset: index };
  if (id === "yig")
    return {
      ...p,
      alpha: index === 0 || index === 3 ? 0 : index === 4 ? 0.0005 : 0.025,
      external: index === 4 ? 2 : 0,
      loss: index === 4 ? 0.5 : 0,
      duration: index >= 3 ? 100 : 2,
    };
  if (id === "bandgap")
    return {
      ...p,
      ...(index === 1
        ? { zB: 50 }
        : index === 2
          ? { frequency: 3 }
          : index === 3
            ? { cells: 16 }
            : {}),
    };
  if (id === "gse")
    return {
      ...p,
      spacing: [30, 10, 20, 15, 10][index]!,
      weight: index === 4 ? 0.55 : 1,
    };
  return { ...p, inputPort: 0 };
}
export function parameters(id: SceneId, p: Parameters): Parameter[] {
  const freq = control(
    "frequency",
    ["Frequency", "頻率"],
    "GHz",
    id === "gse" ? 2 : id === "bandgap" ? 1.5 : 4.6,
    id === "gse" ? 8 : id === "bandgap" ? 8.5 : 5.4,
    0.001,
    [
      "Carrier frequency; the solver uses angular frequency in rad/s.",
      "載波頻率；求解器內使用 rad/s 角頻率。",
    ],
  );
  if (id === "waveguide")
    return [
      freq,
      control("length", ["Propagation length", "傳播長度"], "mm", 10, 300, 1, [
        "Total length between the two external reference planes.",
        "兩個外部參考平面間的總長度。",
      ]),
      control(
        "coupling",
        ["External coupling 1 / 2π", "外部耦合率 1 / 2π"],
        "MHz",
        0,
        100,
        0.5,
        [
          "Total bidirectional energy decay rate of scatterer 1.",
          "第一散射中心的雙向總能量衰減率。",
        ],
      ),
      {
        ...control(
          "inputPort",
          ["Input port", "入射埠"],
          "",
          0,
          p.preset === 4 ? 3 : 1,
          1,
          [
            "Other external inputs are zero; terminated configurations accept only Port 1.",
            "其餘外部入射為零；終端配置僅接受 Port 1。",
          ],
          true,
        ),
        options:
          p.preset === 4
            ? [
                ["Port 1", "埠 1"],
                ["Port 2", "埠 2"],
                ["Port 3", "埠 3"],
                ["Port 4", "埠 4"],
              ]
            : p.preset === 3
              ? [["Port 1", "埠 1"]]
              : [
                  ["Port 1", "埠 1"],
                  ["Port 2", "埠 2"],
                ],
      },
      control(
        "velocity",
        ["Phase velocity", "相速度"],
        "10⁶ m/s",
        50,
        300,
        1,
        [
          "Nondispersive scalar TEM approximation, not a TE10 cutoff model.",
          "無色散純量 TEM 近似，不含 TE10 截止。",
        ],
        true,
      ),
      control(
        "omega1",
        ["Resonance 1", "共振頻率 1"],
        "GHz",
        4.6,
        5.4,
        0.001,
        [
          "First resonator; separate from the probe.",
          "第一共振器，與探測頻率分開。",
        ],
        true,
      ),
      control(
        "omega2",
        ["Resonance 2", "共振頻率 2"],
        "GHz",
        4.6,
        5.4,
        0.001,
        ["Second resonator.", "第二共振器。"],
        true,
      ),
      control(
        "coupling2",
        ["External coupling 2 / 2π", "外部耦合率 2 / 2π"],
        "MHz",
        0,
        100,
        0.5,
        [
          "Second scatterer total energy decay.",
          "第二散射中心的總能量衰減率。",
        ],
        true,
      ),
      control(
        "loss",
        ["Intrinsic loss 1 / 2π", "內部損耗率 1 / 2π"],
        "MHz",
        0,
        30,
        0.1,
        [
          "Material energy loss; not missing side-port power.",
          "材料能量耗散，不是未顯示側埠的功率。",
        ],
        true,
      ),
      control(
        "loss2",
        ["Intrinsic loss 2 / 2π", "內部損耗率 2 / 2π"],
        "MHz",
        0,
        30,
        0.1,
        ["Second scatterer material loss.", "第二散射中心材料耗散。"],
        true,
      ),
      control(
        "rho",
        ["Termination |ρ|", "終端 |ρ|"],
        "",
        0,
        1,
        0.01,
        [
          "Only used in Reflective termination. Missing power is separately accounted at the termination.",
          "僅用於反射終端；終端損耗另行列帳。",
        ],
        true,
      ),
      control(
        "rhoPhase",
        ["Termination phase", "終端反射相位"],
        "°",
        -180,
        180,
        1,
        [
          "Voltage waves at the right plane: open +1 (0°), short −1 (180°).",
          "右參考平面的電壓波：開路 +1（0°）、短路 −1（180°）。",
        ],
        true,
      ),
    ];
  if (id === "yig")
    return [
      control("field", ["Magnetic field B₀", "磁通密度 B₀"], "mT", 10, 400, 1, [
        "LLG uses a uniform static effective field along +Z.",
        "LLG 使用沿 +Z 的均勻靜態有效磁通密度。",
      ]),
      control(
        "alpha",
        ["Gilbert damping α", "Gilbert 阻尼 α"],
        "",
        0,
        0.08,
        0.0005,
        [
          "Dimensionless; free-precession preset sets α=0. Real YIG has α ≈ 3×10⁻⁵–10⁻⁴; the damped preset uses 0.025, enlarged so the decay is visible.",
          "無因次；自由進動預設設為 α=0。實際 YIG 的 α 約 3×10⁻⁵～10⁻⁴；阻尼進動預設用 0.025，是為了讓衰減看得見而放大。",
        ],
      ),
      control(
        "angle",
        ["Initial magnetization angle", "初始磁化角"],
        "°",
        0,
        170,
        1,
        [
          "Actual macrospin initial angle for LLG; not inferred from modal populations.",
          "LLG 巨自旋的初始角，非由模態佔據數推算。",
        ],
      ),
      control(
        "coupling",
        ["Coherent coupling g / 2π", "相干耦合 g / 2π"],
        "MHz",
        0,
        60,
        0.5,
        [
          "Applies to the separate passive cavity–magnon model.",
          "適用於獨立的被動腔體—磁振子模型。",
        ],
      ),
      control(
        "gamma",
        ["Gyromagnetic ratio |γ| / 2π", "旋磁比 |γ| / 2π"],
        "GHz/T",
        20,
        35,
        0.1,
        [
          "Positive magnitude; m initially +X turns toward +Y for +Bz.",
          "正值大小；+Bz 下，初始 +X 磁化轉向 +Y。",
        ],
        true,
      ),
      control(
        "ms",
        ["Saturation magnetization Mₛ", "飽和磁化 Mₛ"],
        "kA/m",
        50,
        250,
        1,
        [
          "Used in Zeeman energy density and ellipsoid Kittel relation.",
          "用於 Zeeman 能量密度與橢球 Kittel 關係。",
        ],
        true,
      ),
      control(
        "anisotropy",
        ["Axial anisotropy Bₐ", "軸向異向性 Bₐ"],
        "mT",
        0,
        30,
        0.5,
        [
          "Kittel-only scalar axial correction; not a full anisotropic LLG field.",
          "Kittel 的純量軸向修正，非完整異向性 LLG 場。",
        ],
        true,
      ),
      {
        ...control(
          "shape",
          ["Kittel demagnetization model", "Kittel 退磁模型"],
          "",
          0,
          1,
          1,
          [
            "Sphere N=(1/3,1/3,1/3); in-plane film N=(0,1,0). Applies only to Kittel.",
            "球體 N=(1/3,1/3,1/3)；面內薄膜 N=(0,1,0)，僅用於 Kittel。",
          ],
          true,
        ),
        options: [
          ["Sphere", "球體"],
          ["In-plane film", "面內薄膜"],
        ],
      },
      control(
        "loss",
        ["Cavity intrinsic loss / 2π", "腔體內耗率 / 2π"],
        "MHz",
        0,
        20,
        0.1,
        [
          "Magnon energy loss is separately 2αωK at small α.",
          "磁振子能量耗散另採小 α 的 2αωK。",
        ],
        true,
      ),
      control(
        "external",
        ["External energy decay / 2π", "外部能量衰減率 / 2π"],
        "MHz",
        0,
        20,
        0.1,
        [
          "Each mode couples to its own port; zero isolates the driven response.",
          "每個模態接一埠；設零會隔離外部驅動。",
        ],
        true,
      ),
      control(
        "cavityFrequency",
        ["Cavity frequency", "腔體頻率"],
        "GHz",
        0.2,
        14,
        0.001,
        ["Independent microwave effective mode.", "獨立的微波有效模態。"],
        true,
      ),
      control(
        "probeFrequency",
        ["Probe frequency", "探測頻率"],
        "GHz",
        0.2,
        14,
        0.001,
        [
          "Frequency-domain cursor in the coupled-mode response.",
          "耦合模態頻域響應的游標。",
        ],
        true,
      ),
      control(
        "duration",
        ["Physical time window", "物理時間視窗"],
        "ns",
        0.2,
        200,
        0.2,
        [
          "Playback only slows this exact solved trajectory; it changes no physical rates.",
          "播放僅放慢這段精確解軌跡，不改物理衰減率。",
        ],
        true,
      ),
    ];
  if (id === "bandgap")
    return [
      freq,
      control("cells", ["Number of cells", "單位胞數"], "", 1, 24, 1, [
        "Finite scattering cascade; infinite Bloch classification is calculated independently.",
        "有限散射串接；無限 Bloch 分類另外計算。",
      ]),
      control("zB", ["Material B impedance", "材料 B 阻抗"], "Ω", 20, 100, 1, [
        "Lossless dielectric/TL constraint: n=50 Ω/Z, not independent magnetic permeability.",
        "無損介電／傳輸線約束 n=50 Ω/Z，並非獨立磁導率。",
      ]),
      control(
        "period",
        ["Unit-cell length", "單位胞長度"],
        "mm",
        2,
        30,
        0.05,
        ["Physical dA+dB.", "物理厚度 dA+dB。"],
        true,
      ),
      control(
        "ratio",
        ["Layer A thickness fraction", "材料 A 厚度比例"],
        "",
        0.1,
        0.9,
        0.01,
        [
          "dA/a, with positive thickness in both layers.",
          "dA/a，兩層厚度皆為正。",
        ],
        true,
      ),
      control(
        "zA",
        ["Material A impedance", "材料 A 阻抗"],
        "Ω",
        20,
        100,
        1,
        [
          "External reference impedance is50 Ω; nA=50/Zₐ.",
          "外部參考阻抗為 50 Ω；nA=50/Zₐ。",
        ],
        true,
      ),
      control(
        "amplitude",
        ["Incident amplitude", "入射振幅"],
        "√W",
        0,
        2,
        0.05,
        [
          "Power is amplitude squared; normalized R/T remain coefficients at zero drive.",
          "功率為振幅平方；零驅動仍可定義 R/T 係數。",
        ],
        true,
      ),
      control(
        "velocity",
        ["Reference phase velocity", "參考相速度"],
        "10⁶ m/s",
        50,
        300,
        1,
        [
          "Reference velocity divided by n in each layer.",
          "各層相速度為參考速度除以 n。",
        ],
        true,
      ),
    ];
  return [
    freq,
    control(
      "spacing",
      ["Coupling-point spacing", "耦合點間距"],
      "mm",
      0,
      100,
      0.05,
      [
        "Three positions (0,d,2d) of ONE oscillator. Phase follows φ=ωd/v.",
        "同一振盪模態的三個位置 (0,d,2d)，相位遵循 φ=ωd/v。",
      ],
    ),
    control(
      "kappa",
      ["Single-point rate κ₀ / 2π", "單點輻射率 κ₀ / 2π"],
      "MHz",
      0,
      25,
      0.05,
      [
        "Total two-direction energy decay per point; each direction receives half.",
        "每一點的雙向總能量衰減率，兩方向各佔一半。",
      ],
    ),
    control(
      "loss",
      ["Intrinsic loss γᵢ / 2π", "內部損耗 γᵢ / 2π"],
      "MHz",
      0,
      10,
      0.05,
      [
        "Persists even when radiative interference cancels.",
        "即使輻射干涉抵消，內部耗散仍存在。",
      ],
      true,
    ),
    control(
      "velocity",
      ["Phase velocity", "相速度"],
      "10⁶ m/s",
      50,
      300,
      1,
      ["Flat bidirectional reservoir approximation.", "平坦雙向儲庫近似。"],
      true,
    ),
    control(
      "weight",
      ["Middle-point amplitude weight", "中間耦合點振幅權重"],
      "",
      0,
      2,
      0.01,
      [
        "Weights (1,w,1), not three independent modes.",
        "權重 (1,w,1)，不是三個獨立模態。",
      ],
      true,
    ),
    control(
      "weightPhase",
      ["Middle-point coupling phase", "中間耦合點局域相位"],
      "°",
      -180,
      180,
      1,
      [
        "Complex local coupling may give different directional rates.",
        "複數局域耦合可能造成左右輻射率不同。",
      ],
      true,
    ),
    control(
      "bandwidth",
      ["Envelope bandwidth / 2π", "包絡頻寬 / 2π"],
      "MHz",
      0,
      100,
      1,
      [
        "Delay × bandwidth must be much smaller than1 for this Markov approximation.",
        "此 Markov 近似要求延遲 × 頻寬遠小於 1。",
      ],
      true,
    ),
  ];
}
