import { lazy, Suspense, useEffect, useMemo, useRef } from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { magnitude } from "../../physics/core/complex.ts";
import { StoryStage, type StoryStep } from "./StoryStage";
import { fitCanvas, readPalette, reducedMotion, withAlpha } from "./canvas";
import { useOnScreen } from "./useOnScreen";
import { TheoryBlock, TopicShell, type TheoryContent } from "./TopicShell";
import {
  CELLS,
  GAP,
  GHZ,
  LAYERS,
  bloch,
  landmarks,
  profile,
  type BandgapParams,
} from "./bandgapModel";

const EngineExperience = lazy(
  () => import("../scientific-lab/EngineExperience"),
);

const PERIOD_S = 1.6;

function BandgapScene({
  params,
  playing,
}: {
  params: BandgapParams;
  playing: boolean;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const { resolvedAppearance } = useTheme();
  const canvas = useRef<HTMLCanvasElement>(null);
  const still = useMemo(() => reducedMotion(), []);
  const onScreen = useOnScreen(canvas);
  const running = playing && onScreen;
  const result = useMemo(() => profile(params), [params]);
  const peak = useMemo(
    () =>
      result.samples.reduce((a, s) => Math.max(a, magnitude(s.field)), 0) || 1,
    [result],
  );
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    const pal = readPalette(el);
    const start = performance.now();
    let raf = 0;
    const draw = (now: number) => {
      const { w, h } = fitCanvas(el, ctx);
      const phase =
        still || !running
          ? 0
          : (Math.max(0, now - start) / 1000 / PERIOD_S) * 2 * Math.PI;
      ctx.fillStyle = pal.bg;
      ctx.fillRect(0, 0, w, h);
      const left = w * 0.08,
        right = w * 0.92,
        L = result.length,
        X = (x: number) => left + ((right - left) * x) / L;
      const axis = h * 0.5,
        amp = h * 0.3,
        stackTop = h * 0.74,
        stackH = h * 0.12;
      // Layers: A (n=1) light, B (n=2) dense.
      let x = 0;
      for (let c = 0; c < CELLS; c++)
        for (const [i, layer] of LAYERS.entries()) {
          ctx.fillStyle = withAlpha(
            i === 0 ? pal.line : pal.accent,
            i === 0 ? 0.25 : 0.55,
          );
          ctx.fillRect(X(x), stackTop, X(x + layer.thicknessM) - X(x), stackH);
          x += layer.thicknessM;
        }
      ctx.fillStyle = pal.muted;
      ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
      ctx.textAlign = "left";
      ctx.fillText(
        zh ? "A：n = 1（50 Ω）" : "A: n = 1 (50 Ω)",
        left,
        stackTop + stackH + 16,
      );
      ctx.textAlign = "right";
      ctx.fillText(
        zh ? "B：n = 2（25 Ω）" : "B: n = 2 (25 Ω)",
        right,
        stackTop + stackH + 16,
      );
      // Envelope ±|E|.
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = withAlpha(pal.text, 0.5);
      ctx.lineWidth = 1;
      for (const sign of [1, -1]) {
        ctx.beginPath();
        result.samples.forEach((s, i) => {
          const y = axis - sign * amp * (magnitude(s.field) / peak);
          if (i) ctx.lineTo(X(s.x), y);
          else ctx.moveTo(X(s.x), y);
        });
        ctx.stroke();
      }
      ctx.setLineDash([]);
      // Instantaneous field Re[E(x) e^{-iωt}].
      const c = Math.cos(phase),
        s = Math.sin(phase);
      ctx.strokeStyle = pal.accent;
      ctx.lineWidth = 2.4;
      ctx.shadowColor = pal.accent;
      ctx.shadowBlur = 8;
      ctx.beginPath();
      result.samples.forEach((p, i) => {
        const re = p.field.re * c + p.field.im * s;
        const y = axis - amp * (re / peak);
        if (i) ctx.lineTo(X(p.x), y);
        else ctx.moveTo(X(p.x), y);
      });
      ctx.stroke();
      ctx.shadowBlur = 0;
      // YIG sphere at its position, glow ∝ local |E|².
      if (result.yigPosition !== null) {
        const near = result.samples.reduce(
          (a, p) =>
            Math.abs(p.x - result.yigPosition!) <
            Math.abs(a.x - result.yigPosition!)
              ? p
              : a,
          result.samples[0]!,
        );
        const g = (magnitude(near.field) / peak) ** 2;
        const cx = X(result.yigPosition),
          cy = stackTop - 14,
          r = 11;
        const halo = ctx.createRadialGradient(
          cx,
          cy,
          2,
          cx,
          cy,
          r * (2 + 3 * g),
        );
        halo.addColorStop(0, withAlpha(pal.warn, 0.4 + 0.6 * g));
        halo.addColorStop(1, withAlpha(pal.warn, 0));
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(cx, cy, r * (2 + 3 * g), 0, Math.PI * 2);
        ctx.fill();
        const sphere = ctx.createRadialGradient(cx - 4, cy - 4, 1, cx, cy, r);
        sphere.addColorStop(0, "#fff6e0");
        sphere.addColorStop(1, pal.warn);
        ctx.fillStyle = sphere;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = pal.text;
        ctx.textAlign = "center";
        ctx.fillText("YIG", cx, cy - r - 6);
      }
      // Port labels with R and T.
      ctx.fillStyle = pal.text;
      ctx.font = "12px ui-monospace, SFMono-Regular, Menlo, monospace";
      ctx.textAlign = "left";
      ctx.fillText(zh ? "入射 →" : "in →", 6, axis - amp - 6);
      ctx.fillText(
        `R ${(result.reflection * 100).toFixed(1)}%`,
        6,
        axis + amp + 14,
      );
      ctx.textAlign = "right";
      ctx.fillText(
        `T ${result.transmission < 1e-3 ? result.transmission.toExponential(1) : (result.transmission * 100).toFixed(1) + "%"}`,
        w - 6,
        axis + amp + 14,
      );
      if (!still && running) raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [result, peak, running, still, zh, resolvedAppearance]);
  return (
    <div className="ep-scene">
      <canvas
        ref={canvas}
        role="img"
        aria-label={
          zh
            ? "週期結構中的電場：實線為瞬時電場，虛線為振幅包絡，下方為 A/B 交替層。"
            : "Field in the periodic stack: solid line is the instantaneous field, dashed is its envelope, with the A/B layers below."
        }
      />
      <BandStrip fGHz={params.fGHz} />
    </div>
  );
}

/** Allowed (clear) and forbidden (shaded) bands of the infinite crystal, 1–9 GHz. */
function BandStrip({ fGHz }: { fGHz: number }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const W = 640,
    H = 46,
    f0 = 1,
    f1 = 9,
    X = (f: number) => 10 + ((W - 20) * (f - f0)) / (f1 - f0);
  const bands = useMemo(() => {
    const out: { a: number; b: number }[] = [];
    let open: number | null = null;
    for (let i = 0; i <= 800; i++) {
      const f = f0 + ((f1 - f0) * i) / 800;
      const gap = bloch(f).classification === "forbidden";
      if (gap && open === null) open = f;
      if (!gap && open !== null) {
        out.push({ a: open, b: f });
        open = null;
      }
    }
    if (open !== null) out.push({ a: open, b: f1 });
    return out;
  }, []);
  return (
    <figure className="topic-band-strip">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={
          zh
            ? "無限週期結構的通帶與能隙，標示目前頻率"
            : "Pass bands and gaps of the infinite crystal with the current frequency"
        }
      >
        <rect
          x={10}
          y={8}
          width={W - 20}
          height={16}
          className="topic-band-pass"
        />
        {bands.map((b) => (
          <rect
            key={b.a}
            x={X(b.a)}
            y={8}
            width={X(b.b) - X(b.a)}
            height={16}
            className="topic-band-gap"
          />
        ))}
        <line
          x1={X(fGHz)}
          x2={X(fGHz)}
          y1={2}
          y2={30}
          className="topic-band-cursor"
        />
        {[1, 3, 5, 7, 9].map((f) => (
          <text key={f} x={X(f)} y={42} textAnchor="middle">
            {f} GHz
          </text>
        ))}
      </svg>
      <figcaption>
        <span className="topic-key topic-key-pass">
          {zh ? "通帶" : "pass band"}
        </span>
        <span className="topic-key topic-key-gap">
          {zh ? "能隙（無限週期）" : "gap (infinite crystal)"}
        </span>
        <span>{zh ? "直線：目前頻率" : "line: current frequency"}</span>
      </figcaption>
    </figure>
  );
}

const THEORY: TheoryContent = {
  sections: [
    {
      heading: ["Layer and cell transfer matrices", "單層與單胞傳輸矩陣"],
      text: [
        "Each layer is a lossless line section of index n and thickness d (normalised impedance z = 1/n). Matrices map the right-hand (V, I) to the left-hand side.",
        "每一層是折射率 n、厚度 d 的無損傳輸線段（歸一化阻抗 z = 1/n）。矩陣把右側的 (V, I) 映到左側。",
      ],
      tex: [
        String.raw`M_j=\begin{pmatrix}\cos\delta_j & -i z_j\sin\delta_j\\ -i\sin\delta_j/z_j & \cos\delta_j\end{pmatrix},\quad \delta_j=\frac{\omega n_j d_j}{v}`,
        String.raw`M_{\rm cell}=M_A M_B`,
      ],
    },
    {
      heading: ["Bloch theorem: pass band or gap", "Bloch 定理：通帶或能隙"],
      tex: [
        String.raw`\cos(Ka)=\tfrac12\,\mathrm{tr}\,M_{\rm cell}`,
        String.raw`\big|\tfrac12\mathrm{tr}\,M_{\rm cell}\big|>1\ \Rightarrow\ K=\tfrac{m\pi}{a}+i\,\mathrm{Im}K,\quad |E|\propto e^{-\mathrm{Im}K\,x}`,
      ],
    },
    {
      heading: ["Quarter-wave stack", "四分之一波長堆疊"],
      tex: [
        String.raw`n_Ad_A=n_Bd_B=\tfrac{\lambda_0}{4}:\quad \omega_0=\frac{\pi v}{2n_Ad_A}`,
        String.raw`\frac{\Delta\omega}{\omega_0}=\frac{4}{\pi}\arcsin\Big|\frac{n_B-n_A}{n_B+n_A}\Big|`,
        String.raw`T(\omega_0)=\frac{4\rho}{(1+\rho)^2},\quad \rho=(n_A/n_B)^{2N}`,
      ],
    },
    {
      heading: ["A YIG inside the gap: bound state", "能隙中的 YIG：束縛態"],
      text: [
        "The YIG magnon is a resonant shunt on the line. A lossless bound state needs the total admittance at the YIG to vanish at a real frequency inside the gap; with a finite stack it leaks through both ends and appears as a transmission peak (quasi-bound state).",
        "YIG 磁振子是線上的共振並聯元件。無損束縛態要求 YIG 處的總導納在能隙內某個實頻率為零；有限長度的結構會從兩端漏出，於是量測上出現一個穿透峰（準束縛態）。",
      ],
      tex: [
        String.raw`Y_{\rm YIG}(\omega)=\frac{i\kappa}{\omega-\omega_m+i\gamma/2}`,
        String.raw`Y_{\rm YIG}(\omega_b)+Y_{\rm left}(\omega_b)+Y_{\rm right}(\omega_b)=0`,
      ],
    },
  ],
  symbols: [
    [
      String.raw`n_j,\ d_j`,
      ["Index and thickness of layer j", "第 j 層折射率與厚度"],
      "–, m",
    ],
    [
      String.raw`z_j=1/n_j`,
      ["Normalised layer impedance", "歸一化層阻抗"],
      "–",
    ],
    [String.raw`v`, ["Reference wave speed", "參考波速"], "m/s"],
    [String.raw`a=d_A+d_B`, ["Lattice period", "晶格週期"], "m"],
    [
      String.raw`K`,
      ["Bloch wavenumber (complex in a gap)", "Bloch 波數（能隙內為複數）"],
      "1/m",
    ],
    [
      String.raw`\kappa,\ \gamma`,
      ["YIG radiative and intrinsic energy rates", "YIG 輻射與內稟能量衰減率"],
      "rad/s",
    ],
    [
      String.raw`\omega_m,\ \omega_b`,
      ["Magnon and bound-state angular frequency", "磁振子與束縛態角頻率"],
      "rad/s",
    ],
  ],
  assumptions: [
    [
      "Lossless scalar 1D line model with 50 Ω / 25 Ω quarter-wave layers at 5 GHz; 8 cells.",
      "無損一維純量傳輸線模型，50 Ω／25 Ω 四分之一波長層，中心 5 GHz，8 個單胞。",
    ],
    [
      "YIG is one Lorentzian point scatterer in the middle of the 5th A layer: κ/2π = 150 MHz, γ/2π = 1 MHz. Teaching values, not QEL hardware.",
      "YIG 為第 5 個 A 層中央的單一勞侖茲點散射器：κ/2π = 150 MHz、γ/2π = 1 MHz。教學數值，不是 QEL 實際裝置。",
    ],
    [
      "Fields are normalised line-voltage analogues for unit incident wave, not calibrated V/m.",
      "場為單位入射波下歸一化的線電壓類比，不是校正過的 V/m。",
    ],
  ],
  misconceptions: [
    [
      "Low transmission of a finite stack alone does not prove an infinite-crystal gap; compare with the Bloch condition.",
      "有限長度結構的低穿透本身不能證明無限週期結構有能隙；要和 Bloch 條件比較。",
    ],
    [
      "Position matters: at the quarter-wave centre every cell boundary is a field node, and a YIG there barely couples (no bound state).",
      "位置很重要：在四分之一波長中心頻率，每個單胞邊界都是電場節點，YIG 放在那裡幾乎不耦合（沒有束縛態）。",
    ],
    [
      "Do not mix three different gaps: this photonic waveguide gap, the spin-wave gap of a magnonic crystal, and the anticrossing splitting of two modes.",
      "不要混用三種「gap」：這裡的光子波導能隙、磁振子晶體的自旋波能隙、以及兩模態反交叉的分裂。",
    ],
    [
      "A bound state in a gap differs from a BIC: here there is no propagating band to radiate into at all.",
      "能隙中的束縛態不同於 BIC：這裡根本沒有可輻射的傳播模；BIC 則位於有傳播模的頻段。",
    ],
  ],
  references: [
    [
      "BG-01",
      "https://doi.org/10.1038/nphys3834",
      [
        "Liu & Houck, Nat. Phys. 13, 48 (2017) — qubit–photon bound state in a photonic bandgap (equation numbers not checked)",
        "Liu 與 Houck，Nat. Phys. 13, 48 (2017)：光子能隙中的 qubit–光子束縛態（式號未核對）",
      ],
    ],
    [
      "BG-02",
      "https://arxiv.org/abs/2609.25744",
      [
        "Intra-bandgap bound-state magnonics in a photonic crystal waveguide, arXiv:2609.25744 (2026 preprint) — YIG bound state, transmission peak from finite length (not peer reviewed)",
        "Intra-bandgap bound-state magnonics，arXiv:2609.25744（2026 預印本）：YIG 束縛態、有限長度造成穿透峰（未經同儕審查）",
      ],
    ],
    [
      "BG-03",
      "https://doi.org/10.1038/s41467-018-06142-z",
      [
        "Mirhosseini et al., Nat. Commun. 9, 3706 (2018) — superconducting metamaterial waveguide, band edge and gap (equation numbers not checked)",
        "Mirhosseini 等，Nat. Commun. 9, 3706 (2018)：超導超材料波導的帶邊與能隙（式號未核對）",
      ],
    ],
    [
      "BG-04",
      "https://doi.org/10.1103/PhysRevX.9.011021",
      [
        "Sundaresan et al., PRX 9, 011021 (2019) — interacting qubit–photon bound states (equation numbers not checked)",
        "Sundaresan 等，PRX 9, 011021 (2019)：交互作用的 qubit–光子束縛態（式號未核對）",
      ],
    ],
  ],
  verified: [
    "Verified by automated tests: agreement with the calculator's transfer-matrix engine, T(ω0) = 4ρ/(1+ρ)², gap edges from the quarter-wave formula, field decay of |μ| = 1/2 per cell at 5 GHz, YIG passivity, an in-gap transmission peak (T → 1 when lossless) with the field localized at the YIG, and no bound state at a cell boundary.",
    "程式測試確認：與計算器的傳輸矩陣引擎一致、T(ω0) = 4ρ/(1+ρ)²、能隙邊界符合四分之一波長公式、5 GHz 時電場每單胞衰減 |μ| = 1/2、YIG 為被動元件、能隙內出現穿透峰（無損時 T → 1）且電場集中在 YIG，以及單胞邊界處沒有束縛態。",
  ],
};

export default function BandgapExperience({
  active,
  advanced,
  onAdvancedChange,
}: {
  active: boolean;
  advanced: boolean;
  onAdvancedChange: (on: boolean) => void;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const marks = useMemo(() => landmarks(), []);
  const steps: StoryStep<BandgapParams>[] = useMemo(
    () => [
      {
        id: "pass",
        params: { fGHz: Number(marks.pass.toFixed(4)), yig: false },
        title: ["Pass band: the wave goes through", "通帶：波直接穿過"],
        body: [
          "Below the gap the periodic stack still supports a propagating Bloch wave. The field fills the whole structure and almost everything is transmitted.",
          "在能隙下方，週期結構仍有可傳播的 Bloch 波。電場填滿整個結構，幾乎全部穿透。",
        ],
        tex: [
          THEORY.sections[1]!.tex![0]!,
          String.raw`\big|\tfrac12\mathrm{tr}\,M_{\rm cell}\big|\le1\ \Rightarrow\ K\in\mathbb R`,
        ],
      },
      {
        id: "gap",
        params: { fGHz: 5, yig: false },
        title: [
          "Inside the gap: decays and reflects",
          "能隙中央：一進去就衰減、全反射",
        ],
        body: [
          "At the gap centre K is complex. The wave entering the stack decays exponentially — here to one half per cell — so the light is reflected and only ~6×10⁻⁵ gets through.",
          "在能隙中央 K 是複數。進入結構的波呈指數衰減，這裡每經過一個單胞剩一半，所以光被反射，只有約 6×10⁻⁵ 穿透。",
        ],
        tex: [
          THEORY.sections[1]!.tex![1]!,
          String.raw`|E|\ \text{per cell}\ \times|\mu|=e^{-\mathrm{Im}K\,a}=\tfrac12`,
        ],
      },
      {
        id: "edge",
        params: { fGHz: 4.1, yig: false },
        title: ["Near the band edge: slower decay", "靠近帶邊：衰減變慢"],
        body: [
          "Closer to the edge Im K shrinks, the field reaches deeper into the stack and more leaks through the far end. Finite length blurs the edge.",
          "越靠近帶邊 Im K 越小，電場深入結構更多，從另一端漏出的也更多。有限長度會讓帶邊變模糊。",
        ],
        tex: [THEORY.sections[2]!.tex![1]!],
      },
      {
        id: "bound",
        params: { fGHz: Number(marks.bound.toFixed(6)), yig: true },
        title: [
          "Add a YIG in the gap: light is trapped",
          "能隙中放入 YIG：光被困住",
        ],
        body: [
          "With a YIG in the middle of the stack, a bound state forms inside the gap: the field piles up around the YIG and decays on both sides. Because the stack is finite it still leaks, so the measurement shows a narrow transmission peak at this frequency.",
          "在結構中央放一顆 YIG，能隙內就形成束縛態：電場堆積在 YIG 周圍，往兩側衰減。因為結構長度有限仍會漏出，量測上就在這個頻率看到一個很窄的穿透峰。",
        ],
        tex: THEORY.sections[3]!.tex!,
        note: [
          "Drive exactly at the bound-state frequency: the peak is only about 2 MHz wide (T ≈ 28 % because the YIG loss γ also absorbs).",
          "要剛好驅動在束縛態頻率：穿透峰寬度只有約 2 MHz（峰值 T 約 28%，因為 YIG 的損耗 γ 也會吸收）。",
        ],
      },
    ],
    [marks],
  );
  const understand = (
    <>
      <StoryStage<BandgapParams>
        heading={["Why can't the light get through?", "為什麼光過不去？"]}
        steps={steps}
        slider={{
          label: ["Frequency", "頻率"],
          unit: "GHz",
          min: 1,
          max: 9,
          step: 0.001,
          get: (p) => p.fGHz,
          set: (p, v) => ({ ...p, fGHz: v }),
        }}
        renderScene={(p, playing) => (
          <BandgapScene params={p} playing={playing} />
        )}
        extraControls={(p, set) => (
          <>
            <button
              type="button"
              aria-pressed={p.yig}
              onClick={() => set({ ...p, yig: !p.yig })}
            >
              {zh ? "放入 YIG" : "Insert YIG"}
            </button>
            {p.yig && (
              <button
                type="button"
                onClick={() =>
                  set({ ...p, fGHz: Number(marks.bound.toFixed(6)) })
                }
              >
                {zh ? "跳到束縛態頻率" : "Go to bound state"}
              </button>
            )}
          </>
        )}
        readouts={(p) => {
          const r = profile(p),
            b = bloch(p.fGHz);
          return [
            [zh ? "頻率" : "frequency", `${p.fGHz.toFixed(4)} GHz`],
            [
              "T",
              r.transmission < 1e-3
                ? r.transmission.toExponential(2)
                : `${(r.transmission * 100).toFixed(2)}%`,
            ],
            ["R", `${(r.reflection * 100).toFixed(2)}%`],
            [
              zh ? "每單胞 |E| 比" : "|E| per cell",
              b.classification === "forbidden"
                ? b.decayPerCell.toFixed(3)
                : "1 (Bloch)",
            ],
          ];
        }}
        status={(p) => {
          const b = bloch(p.fGHz);
          return b.classification === "forbidden"
            ? {
                tone: "broken",
                text: zh
                  ? `能隙內（${(GAP.lower / GHZ).toFixed(2)}–${(GAP.upper / GHZ).toFixed(2)} GHz）`
                  : `inside the gap (${(GAP.lower / GHZ).toFixed(2)}–${(GAP.upper / GHZ).toFixed(2)} GHz)`,
              }
            : {
                tone: "unbroken",
                text: zh
                  ? "通帶：Bloch 波可傳播"
                  : "pass band: Bloch wave propagates",
              };
        }}
        disclaimer={[
          "Every curve is computed: transfer matrices of the 8-cell stack (plus the YIG shunt) give the complex field E(x); the animation draws Re[E(x)e^{−iωt}] and its envelope. Not to scale in time.",
          "每條曲線都是計算結果：8 個單胞（加上 YIG 並聯元件）的傳輸矩陣給出複數電場 E(x)，動畫畫的是 Re[E(x)e^{−iωt}] 與其包絡。時間軸不是實際速度。",
        ]}
      />
      <TheoryBlock content={THEORY} />
    </>
  );
  return (
    <TopicShell
      eyebrow={["Bandgap", "頻帶間隙"]}
      title="Bandgap"
      lead={[
        "A periodic structure forbids some frequencies from propagating. Inside that gap a YIG can trap light into a bound state.",
        "週期結構會讓某些頻率無法傳播。在這個能隙裡，一顆 YIG 可以把光困成束縛態。",
      ]}
      understand={understand}
      calculate={(visible) => (
        <Suspense
          fallback={
            <p role="status">
              {zh ? "載入計算器…" : "Loading the calculator…"}
            </p>
          }
        >
          <EngineExperience
            id="bandgap"
            mode={advanced ? "advanced" : "basic"}
            active={active && visible}
          />
        </Suspense>
      )}
      advanced={advanced}
      onAdvancedChange={onAdvancedChange}
    />
  );
}
