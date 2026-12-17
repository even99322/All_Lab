import { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { complex } from "../../physics/core/complex.ts";
import {
  eigenmodes,
  fwDetuning,
  ringdown,
  scatter,
  type BicConfig,
} from "../../physics/models/bic/model.ts";
import { PhysicsSlider } from "../physics-lab/controls";
import { ScientificPlot, type Curve } from "../physics-lab/ScientificPlot";
import { StoryStage, type StoryStep } from "./StoryStage";
import { fitCanvas, readPalette, reducedMotion, withAlpha } from "./canvas";
import { useOnScreen } from "./useOnScreen";
import { TheoryBlock, TopicShell, type TheoryContent } from "./TopicShell";

const MHZ = 2 * Math.PI * 1e6;
const W0 = 2 * Math.PI * 5e9;
const G = 4 * MHZ;
const LOOP_S = 7;
const HOLD_S = 1.6;

type BicParams = Readonly<{ deltaOverG: number; modes: 1 | 2 }>;

const teaching = (p: BicParams): BicConfig => ({
  omega1: W0,
  omega2: W0 + (p.modes === 1 ? 40 * G : p.deltaOverG * G),
  gamma1: G,
  gamma2: p.modes === 1 ? 0 : G,
  loss1: 0,
  loss2: 0,
  g: 0,
});

function trace(p: BicParams, samples = 360) {
  const c = teaching(p);
  const duration = 8 / G;
  const a0 = [complex(1), complex(0)] as const;
  const e1 = new Float64Array(samples),
    e2 = new Float64Array(samples),
    rad = new Float64Array(samples);
  let radMax = 0;
  for (let i = 0; i < samples; i++) {
    const r = ringdown(c, a0, (duration * i) / (samples - 1), W0);
    e1[i] = r.energy1;
    e2[i] = p.modes === 1 ? 0 : r.energy2;
    rad[i] = r.radiated;
    radMax = Math.max(radMax, r.radiated);
  }
  return { duration, e1, e2, rad, radMax: radMax || 1 };
}

function BicScene({
  params,
  playing,
}: {
  params: BicParams;
  playing: boolean;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const { resolvedAppearance } = useTheme();
  const canvas = useRef<HTMLCanvasElement>(null);
  const still = useMemo(() => reducedMotion(), []);
  const onScreen = useOnScreen(canvas);
  const running = playing && onScreen;
  const data = useMemo(() => trace(params), [params]);
  const [cursor, setCursor] = useState(1);
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    const pal = readPalette(el);
    const start = performance.now();
    const dots: { x: number; dir: 1 | -1 }[] = [];
    let raf = 0,
      last = start,
      spawn = 0;
    const n = data.e1.length;
    const draw = (now: number) => {
      const { w, h } = fitCanvas(el, ctx);
      const sec =
        still || !running
          ? LOOP_S
          : (Math.max(0, now - start) / 1000) % (LOOP_S + HOLD_S);
      const f = Math.max(0, Math.min(1, sec / LOOP_S)) * (n - 1);
      const i = Math.floor(f),
        j = Math.min(n - 1, i + 1),
        wgt = f - i;
      const at = (arr: Float64Array) => arr[i]! * (1 - wgt) + arr[j]! * wgt;
      const e1 = at(data.e1),
        e2 = at(data.e2),
        rad = at(data.rad) / data.radMax;
      const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
      last = now;
      ctx.fillStyle = pal.bg;
      ctx.fillRect(0, 0, w, h);
      const mid = h * 0.62,
        cx = w * 0.5,
        left = w * 0.04,
        right = w * 0.96;
      // Waveguide: an open continuum in both directions.
      ctx.strokeStyle = pal.line;
      ctx.lineWidth = 2;
      for (const y of [mid - 9, mid + 9]) {
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(right, y);
        ctx.stroke();
      }
      ctx.fillStyle = pal.muted;
      ctx.font = `${w < 460 ? 10 : 11}px ui-monospace, SFMono-Regular, Menlo, monospace`;
      ctx.textAlign = "left";
      ctx.fillText(
        zh ? "← 開放的波導（連續譜）→" : "← open waveguide (continuum) →",
        left,
        mid + 30,
      );
      // Emitted photons, leaving both ways at a rate ∝ radiated power.
      if (!still && running) {
        spawn += dt * 14 * rad;
        while (spawn > 1) {
          spawn -= 1;
          dots.push({ x: cx, dir: -1 }, { x: cx, dir: 1 });
        }
        for (const d of dots) d.x += d.dir * w * 0.22 * dt;
      }
      for (let k = dots.length - 1; k >= 0; k--) {
        const d = dots[k]!;
        if (d.x < left || d.x > right) {
          dots.splice(k, 1);
          continue;
        }
        ctx.fillStyle = pal.info;
        ctx.shadowColor = pal.info;
        ctx.shadowBlur = 6;
        ctx.beginPath();
        ctx.arc(d.x, mid, 3, 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;
      }
      // Two modes touching the same point of the line.
      const R = Math.min(h * 0.13, 26);
      const spheres =
        params.modes === 1
          ? [{ x: cx, e: e1, label: zh ? "模態 1" : "mode 1" }]
          : [
              { x: cx - R * 1.15, e: e1, label: zh ? "模態 1" : "mode 1" },
              { x: cx + R * 1.15, e: e2, label: zh ? "模態 2" : "mode 2" },
            ];
      const lightTheme = resolvedAppearance === "light" ? 0.6 : 1;
      for (const s of spheres) {
        const y = mid - 9 - R - 2;
        const g = Math.max(0, Math.min(1, s.e));
        const halo = ctx.createRadialGradient(
          s.x,
          y,
          R * 0.3,
          s.x,
          y,
          R * (1.3 + 1.2 * g),
        );
        halo.addColorStop(0, withAlpha(pal.warn, (0.1 + 0.6 * g) * lightTheme));
        halo.addColorStop(1, withAlpha(pal.warn, 0));
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(s.x, y, R * (1.3 + 1.2 * g), 0, Math.PI * 2);
        ctx.fill();
        const sp = ctx.createRadialGradient(
          s.x - R * 0.35,
          y - R * 0.35,
          R * 0.1,
          s.x,
          y,
          R,
        );
        sp.addColorStop(0, withAlpha("#fff6e0", 0.35 + 0.6 * g));
        sp.addColorStop(1, withAlpha(pal.warn, 0.2 + 0.7 * g));
        ctx.fillStyle = sp;
        ctx.beginPath();
        ctx.arc(s.x, y, R, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = pal.text;
        ctx.textAlign = "center";
        ctx.fillText(s.label, s.x, y - R - 6);
      }
      ctx.strokeStyle = withAlpha(pal.text, 0.5);
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(cx, mid - 9);
      ctx.lineTo(cx, mid + 9);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = pal.text;
      ctx.textAlign = "right";
      ctx.fillText(
        `${zh ? "剩餘能量" : "energy left"} ${((e1 + e2) * 100).toFixed(1)}%`,
        right,
        h * 0.12,
      );
      setCursor(f);
      if (!still && running) raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [data, running, still, zh, resolvedAppearance, params.modes]);
  return (
    <div className="ep-scene">
      <canvas
        ref={canvas}
        role="img"
        aria-label={
          zh
            ? "兩個模態在波導同一點耦合；亮度為各模態能量，藍點為往兩側漏出的光，數值由模型計算。"
            : "Two modes coupled at one point of a waveguide; glow is each mode's energy, blue dots are light leaking both ways, all computed by the model."
        }
      />
      <EnergyTrace data={data} cursor={cursor} two={params.modes === 2} />
    </div>
  );
}

const TW = 640,
  TH = 140,
  TP = 34;
function EnergyTrace({
  data,
  cursor,
  two,
}: {
  data: ReturnType<typeof trace>;
  cursor: number;
  two: boolean;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const n = data.e1.length;
  const paths = useMemo(() => {
    const p = (vals: (i: number) => number) =>
      Array.from({ length: n }, (_, i) => {
        const x = TP + ((TW - TP - 10) * i) / (n - 1);
        const y = TH - 22 - (TH - 36) * Math.min(1, vals(i));
        return `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
      }).join("");
    return {
      total: p((i) => data.e1[i]! + data.e2[i]!),
      rad: p((i) => data.rad[i]! / data.radMax),
    };
  }, [data, n]);
  const half = TH - 22 - (TH - 36) * 0.5;
  const cx = TP + ((TW - TP - 10) * cursor) / (n - 1);
  return (
    <figure className="ep-traces">
      <svg
        viewBox={`0 0 ${TW} ${TH}`}
        role="img"
        aria-label={
          zh
            ? "總能量與輻射功率隨時間變化"
            : "Total energy and radiated power versus time"
        }
      >
        <line
          x1={TP}
          y1={TH - 22}
          x2={TW - 10}
          y2={TH - 22}
          className="ep-axis"
        />
        <line x1={TP} y1={14} x2={TP} y2={TH - 22} className="ep-axis" />
        {two && (
          <line
            x1={TP}
            y1={half}
            x2={TW - 10}
            y2={half}
            className="ep-cursor"
          />
        )}
        <text x={TP - 6} y={18} textAnchor="end">
          1
        </text>
        {two && (
          <text x={TP - 6} y={half + 4} textAnchor="end">
            ½
          </text>
        )}
        <text x={TP - 6} y={TH - 22} textAnchor="end">
          0
        </text>
        <text x={TW - 10} y={TH - 6} textAnchor="end">
          {(data.duration * 1e6).toFixed(2)} µs
        </text>
        <path d={paths.total} className="ep-trace-cavity" />
        <path d={paths.rad} className="ep-trace-output" />
        <line x1={cx} y1={14} x2={cx} y2={TH - 22} className="ep-cursor" />
      </svg>
      <figcaption>
        <span className="ep-key ep-key-cavity">
          {zh ? "模態總能量" : "total mode energy"}
        </span>
        <span className="ep-key ep-key-output">
          {zh
            ? "往波導的輻射（歸一化）"
            : "radiation into the guide (normalised)"}
        </span>
      </figcaption>
    </figure>
  );
}

function BicCalculator({ advanced }: { advanced: boolean }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [p, setP] = useState({ delta: 0.8, g1: 4, g2: 4, g: 0, loss: 0 });
  const set = (k: keyof typeof p) => (v: number) =>
    setP((o) => ({ ...o, [k]: v }));
  const c: BicConfig = useMemo(
    () => ({
      omega1: W0,
      omega2: W0 + p.delta * MHZ,
      gamma1: p.g1 * MHZ,
      gamma2: p.g2 * MHZ,
      loss1: p.loss * MHZ,
      loss2: p.loss * MHZ,
      g: p.g * MHZ,
    }),
    [p],
  );
  const span = 20;
  const spectra = useMemo(() => {
    const T: { x: number; y: number }[] = [],
      R: { x: number; y: number }[] = [];
    for (let i = 0; i <= 600; i++) {
      // Half-step offset keeps samples off an exact lossless BIC pole.
      const f = -span + (2 * span * (i + 0.5)) / 601;
      const s = scatter(c, W0 + f * MHZ);
      T.push({ x: f, y: s.transmission });
      R.push({ x: f, y: s.reflection });
    }
    return { T, R };
  }, [c]);
  const widths = useMemo(() => {
    const a: { x: number; y: number }[] = [],
      b: { x: number; y: number }[] = [];
    for (let i = 0; i <= 300; i++) {
      const d = -10 + (20 * i) / 300;
      const m = eigenmodes({ ...c, omega2: W0 + d * MHZ });
      a.push({ x: d, y: m[0]!.width / MHZ });
      b.push({ x: d, y: m[1]!.width / MHZ });
    }
    return { a, b };
  }, [c]);
  const modes = eigenmodes(c);
  const fw = fwDetuning(c);
  const yMax = Math.max(1, Math.ceil((p.g1 + p.g2 + 2 * p.loss) / 2) * 2);
  const specCurves: Curve[] = [
    { id: "T", label: "|t|²", points: spectra.T, color: 1 },
    { id: "R", label: "|r|²", points: spectra.R, color: 2 },
  ];
  const widthCurves: Curve[] = [
    {
      id: "n",
      label: zh ? "窄模態寬度" : "narrow mode width",
      points: widths.a,
      color: 4,
    },
    {
      id: "w",
      label: zh ? "寬模態寬度" : "wide mode width",
      points: widths.b,
      color: 2,
    },
  ];
  return (
    <section className="ep-measure" aria-labelledby="bic-calc-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">{zh ? "動手計算" : "Calculate"}</p>
        <h3 id="bic-calc-title">
          {zh
            ? "波導穿透頻譜與兩個模態的線寬"
            : "Waveguide spectrum and the two linewidths"}
        </h3>
        <p>
          {zh
            ? "從左邊送入微波，看穿透與反射；再看兩個本徵模態的線寬隨失諧變化，其中一條在 BIC 條件降到零。"
            : "Send microwaves in from the left and watch transmission and reflection; then follow the two eigenmode linewidths versus detuning — one drops to zero at the BIC condition."}
        </p>
      </header>
      <div className="ep-measure-grid">
        <div className="ep-plots">
          <ScientificPlot
            title={zh ? "穿透與反射" : "Transmission and reflection"}
            curves={specCurves}
            xMin={-span}
            xMax={span}
            yMin={0}
            yMax={1}
            xLabel={
              zh ? "頻率 − ω₁ / MHz（/2π）" : "Frequency − ω₁ / MHz (/2π)"
            }
            yLabel={zh ? "功率比例" : "Power fraction"}
          />
          <ScientificPlot
            title={zh ? "線寬隨失諧" : "Linewidths versus detuning"}
            curves={widthCurves}
            xMin={-10}
            xMax={10}
            yMin={0}
            yMax={yMax}
            xLabel={
              zh ? "失諧 (ω₂ − ω₁)/2π / MHz" : "Detuning (ω₂ − ω₁)/2π / MHz"
            }
            yLabel="MHz"
            cursor={p.delta}
            formatX={(v) => v.toFixed(0)}
          />
          <p className="ep-plot-note">
            {zh
              ? "線寬 = −2 Im λ（λ 為 H 的本徵值，/2π）。窄的那條在 BIC 條件歸零；附近寬度 ∝ Δ²。"
              : "Linewidth = −2 Im λ (eigenvalues of H, /2π). The narrow one vanishes at the BIC condition; nearby it grows as Δ²."}
          </p>
        </div>
        <div className="ep-panel">
          <PhysicsSlider
            label={zh ? "失諧 (ω₂ − ω₁)/2π" : "Detuning (ω₂ − ω₁)/2π"}
            unit="MHz"
            value={p.delta}
            min={-10}
            max={10}
            step={0.01}
            onChange={set("delta")}
          />
          <PhysicsSlider
            label="Γ₁/2π"
            unit="MHz"
            value={p.g1}
            min={0.2}
            max={10}
            step={0.01}
            onChange={set("g1")}
          />
          <PhysicsSlider
            label="Γ₂/2π"
            unit="MHz"
            value={p.g2}
            min={0.2}
            max={10}
            step={0.01}
            onChange={set("g2")}
          />
          <PhysicsSlider
            label={
              zh ? "內稟損耗 l/2π（兩模態）" : "Intrinsic loss l/2π (both)"
            }
            unit="MHz"
            value={p.loss}
            min={0}
            max={2}
            step={0.01}
            onChange={set("loss")}
          />
          {advanced && (
            <PhysicsSlider
              label={zh ? "直接耦合 g/2π" : "Direct coupling g/2π"}
              unit="MHz"
              value={p.g}
              min={-5}
              max={5}
              step={0.01}
              onChange={set("g")}
            />
          )}
          <dl className="ep-readouts">
            <div>
              <dt>{zh ? "窄模態線寬/2π" : "narrow width/2π"}</dt>
              <dd>{(modes[0]!.width / MHZ).toFixed(4)} MHz</dd>
            </div>
            <div>
              <dt>{zh ? "BIC 條件 (ω₂ − ω₁)/2π" : "BIC at (ω₂ − ω₁)/2π"}</dt>
              <dd>{fw === null ? "—" : `${(-fw / MHZ).toFixed(3)} MHz`}</dd>
            </div>
          </dl>
          {advanced && (
            <table className="ep-table">
              <caption>
                {zh
                  ? "本徵值（相對 ω₁，MHz）"
                  : "Eigenvalues (relative to ω₁, MHz)"}
              </caption>
              <tbody>
                {modes.map((m, i) => (
                  <tr key={i}>
                    <th>λ{i + 1}</th>
                    <td>{((m.value.re - W0) / MHZ).toFixed(3)}</td>
                    <td>{(m.value.im / MHZ).toFixed(4)} i</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </section>
  );
}

const THEORY: TheoryContent = {
  sections: [
    {
      heading: ["Two modes, one open channel", "兩個模態、同一個開放通道"],
      text: [
        "Both modes touch the waveguide at the same point, so they leak into the SAME continuum. The leakage appears as a non-Hermitian coupling between them.",
        "兩個模態在波導的同一點耦合，所以漏進同一個連續譜。這個共同的漏損會變成兩模態之間的非厄米耦合。",
      ],
      tex: [
        String.raw`H=\begin{pmatrix}\omega_1 & g\\ g & \omega_2\end{pmatrix}-\frac{i}{2}\begin{pmatrix}\Gamma_1+l_1 & \sqrt{\Gamma_1\Gamma_2}\\ \sqrt{\Gamma_1\Gamma_2} & \Gamma_2+l_2\end{pmatrix}`,
      ],
    },
    {
      heading: ["What the waveguide sees", "波導看到的散射"],
      tex: [
        String.raw`k=\big(\sqrt{\Gamma_1/2},\ \sqrt{\Gamma_2/2}\big),\qquad r=i\,k^{\mathsf T}(H-\omega)^{-1}k,\qquad t=1+r`,
        String.raw`1-|r|^2-|t|^2=\sum_j l_j|a_j|^2`,
      ],
    },
    {
      heading: [
        "Friedrich–Wintgen condition and the dark state",
        "Friedrich–Wintgen 條件與暗態",
      ],
      tex: [
        String.raw`g\,(\Gamma_1-\Gamma_2)=\sqrt{\Gamma_1\Gamma_2}\,(\omega_1-\omega_2)\ \Rightarrow\ \mathrm{Im}\,\lambda_{\rm BIC}=0`,
        String.raw`g=0,\ \omega_1=\omega_2:\qquad |d\rangle\propto\big(\sqrt{\Gamma_2},\,-\sqrt{\Gamma_1}\big),\quad k^{\mathsf T}|d\rangle=0`,
      ],
    },
    {
      heading: [
        "Near the BIC and the trapped energy",
        "BIC 附近與被困住的能量",
      ],
      tex: [
        String.raw`\Gamma_{\rm quasi}\approx\frac{(\omega_2-\omega_1)^2}{\Gamma_1+\Gamma_2}\quad(\Gamma_1=\Gamma_2,\ g=0)`,
        String.raw`a(0)=(1,0):\qquad E(t\to\infty)=|\langle d|a(0)\rangle|^2=\frac{\Gamma_2}{\Gamma_1+\Gamma_2}`,
        String.raw`\frac{dE}{dt}=-2|k^{\mathsf T}a|^2-\sum_j l_j|a_j|^2`,
      ],
    },
  ],
  symbols: [
    [
      String.raw`a_1,\ a_2`,
      ["Mode amplitudes (e.g. two YIG modes)", "模態振幅（例如兩個 YIG 模態）"],
      "√J",
    ],
    [
      String.raw`\omega_1,\ \omega_2`,
      ["Mode angular frequencies", "模態角頻率"],
      "rad/s",
    ],
    [
      String.raw`\Gamma_1,\ \Gamma_2`,
      [
        "Radiative energy rates into the guide (both ways)",
        "往波導的輻射能量衰減率（兩方向合計）",
      ],
      "rad/s",
    ],
    [
      String.raw`l_1,\ l_2`,
      ["Intrinsic (material) energy loss", "內稟（材料）能量損耗"],
      "rad/s",
    ],
    [
      String.raw`g`,
      ["Direct coupling between the modes", "兩模態直接耦合"],
      "rad/s",
    ],
    [
      String.raw`r,\ t`,
      ["Reflection and transmission amplitudes", "反射與穿透振幅"],
      "–",
    ],
  ],
  assumptions: [
    [
      "Two single modes at ONE point of a single-mode waveguide; linear, Markovian, rotating-wave; time exp(−iωt), energy rates.",
      "兩個單一模態在單模波導的同一點；線性、馬可夫、旋轉波近似；時間 exp(−iωt)、能量衰減率。",
    ],
    [
      "Animation: Γ1 = Γ2 = 2π × 4 MHz, g = 0, lossless; mode 1 is excited locally at t = 0 (an ideal BIC cannot be excited from the guide).",
      "動畫：Γ1 = Γ2 = 2π × 4 MHz、g = 0、無損；t = 0 時只局部激發模態 1（理想 BIC 無法從波導激發）。",
    ],
    [
      "Teaching model of the Friedrich–Wintgen mechanism, not a calibrated QEL device or the reflection-based geometry of BIC-02.",
      "Friedrich–Wintgen 機制的教學模型，不是 QEL 實際裝置，也不是 BIC-02 的反射式幾何。",
    ],
  ],
  misconceptions: [
    [
      "A BIC sits inside a band of propagating waves; that is what makes it different from a bound state in a bandgap.",
      "BIC 位於有傳播波的頻段裡，這正是它和能隙中束縛態的不同。",
    ],
    [
      "An ideal BIC is invisible in transmission — it does not couple to the guide. What you measure is a quasi-BIC whose width shrinks as Δ².",
      "理想 BIC 在穿透頻譜上看不到，因為它不和波導耦合。實際量到的是準 BIC，寬度隨 Δ² 縮小。",
    ],
    [
      "Zero radiative width is not zero loss: intrinsic damping still drains the trapped energy.",
      "輻射寬度為零不等於沒有損耗：內稟阻尼仍會讓被困住的能量衰減。",
    ],
    [
      "A single narrow dip, high Q or a reflection zero does not prove a BIC; perturb the detuning and check that the width returns as Δ².",
      "單一窄凹陷、高 Q 或反射零點都不能證明是 BIC；要改變失諧，確認寬度以 Δ² 恢復。",
    ],
  ],
  references: [
    [
      "BIC-01",
      "https://doi.org/10.1103/PhysRevA.32.3231",
      [
        "Friedrich & Wintgen, PRA 32, 3231 (1985) — interfering resonances and bound states in the continuum (equation numbers not checked)",
        "Friedrich 與 Wintgen，PRA 32, 3231 (1985)：干涉共振與連續譜中的束縛態（式號未核對）",
      ],
    ],
    [
      "BIC-02",
      "https://doi.org/10.1038/s44306-026-00133-3",
      [
        "npj Spintronics (2026) — BIC and near-EP in a reflection-based cavity-magnonic system (equation numbers not checked)",
        "npj Spintronics (2026)：反射式腔磁振子系統中的 BIC 與 near-EP（式號未核對）",
      ],
    ],
    [
      "BIC-03",
      "https://doi.org/10.1103/PhysRevLett.122.073601",
      [
        "Calajó et al., PRL 122, 073601 (2019) — exciting a BIC through multiphoton scattering and delayed feedback (equation numbers not checked)",
        "Calajó 等，PRL 122, 073601 (2019)：以多光子散射與延遲回饋激發 BIC（式號未核對）",
      ],
    ],
    [
      "BIC-04",
      "https://doi.org/10.1103/PhysRevB.106.075304",
      [
        "Bulgakov, Pilipchuk & Sadreev, PRB 106, 075304 (2022) — BICs in a metallic waveguide with dielectric cavities (equation numbers not checked)",
        "Bulgakov、Pilipchuk、Sadreev，PRB 106, 075304 (2022)：金屬波導中介電腔的 BIC（式號未核對）",
      ],
    ],
  ],
  verified: [
    "Verified by automated tests: total reflection of one mode, energy and absorption balance, a zero-width mode exactly at the Friedrich–Wintgen condition, the dark state, quasi-BIC width ≈ Δ²/(Γ1+Γ2), invisibility of the ideal BIC in reflection, trapped energy Γ2/(Γ1+Γ2) (½ here), and decay of a BIC by intrinsic loss only.",
    "程式測試確認：單一模態全反射、能量與吸收守恆、Friedrich–Wintgen 條件下恰有零寬度模態、暗態、準 BIC 寬度 ≈ Δ²/(Γ1+Γ2)、理想 BIC 在反射譜上看不到、被困能量 Γ2/(Γ1+Γ2)（這裡為 ½），以及 BIC 只會被內稟損耗消耗。",
  ],
};

export default function BicExperience({
  advanced,
  onAdvancedChange,
}: {
  active: boolean;
  advanced: boolean;
  onAdvancedChange: (on: boolean) => void;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const steps: StoryStep<BicParams>[] = [
    {
      id: "one",
      params: { deltaOverG: 0, modes: 1 },
      title: ["One mode: the light leaks away", "單一模態：光會漏走"],
      body: [
        "A mode touching an open waveguide radiates both ways. Its energy decays exponentially at the rate Γ1.",
        "接在開放波導上的模態會往兩邊輻射，能量以速率 Γ1 指數衰減。",
      ],
      tex: [String.raw`E(t)=e^{-\Gamma_1 t}`],
    },
    {
      id: "far",
      params: { deltaOverG: 2, modes: 2 },
      title: ["Two modes, far apart in frequency", "兩個模態、頻率差很大"],
      body: [
        "A second mode at the same point but at a different frequency. Energy swaps between them while both keep leaking; almost everything escapes.",
        "在同一點加入頻率不同的第二個模態。能量在兩者間交換，同時都在漏，幾乎全部漏光。",
      ],
      tex: [THEORY.sections[0]!.tex![0]!],
    },
    {
      id: "close",
      params: { deltaOverG: 0.3, modes: 2 },
      title: [
        "Frequencies close: one combination barely leaks",
        "頻率接近：一個組合幾乎不漏",
      ],
      body: [
        "Because both leak into the same channel, their emitted waves interfere. One combination radiates strongly, the other almost cancels: a quasi-BIC with a long tail.",
        "因為兩者漏進同一個通道，發出的波互相干涉：一個組合強烈輻射，另一個幾乎抵消，形成拖很長尾巴的準 BIC。",
      ],
      tex: [THEORY.sections[3]!.tex![0]!],
    },
    {
      id: "bic",
      params: { deltaOverG: 0, modes: 2 },
      title: [
        "Equal frequencies: a BIC — half the light stays",
        "頻率相同：BIC，一半的光永遠留下",
      ],
      body: [
        "At the Friedrich–Wintgen condition the dark combination does not couple to the waveguide at all. Even though the guide is open, half of the energy is trapped forever. This is how light gets trapped in a continuum.",
        "達到 Friedrich–Wintgen 條件時，暗的組合完全不和波導耦合。波導明明是開放的，仍有一半能量永遠留下來。這就是光被困在連續譜裡。",
      ],
      tex: [THEORY.sections[2]!.tex![1]!, THEORY.sections[3]!.tex![1]!],
      note: [
        "Mode 1 was excited locally at t = 0. From the waveguide you could not reach this state.",
        "t = 0 時是局部激發模態 1；從波導送光進來無法到達這個狀態。",
      ],
    },
  ];
  const understand = (
    <>
      <StoryStage<BicParams>
        heading={[
          "How can light stay in an open waveguide?",
          "開放的波導，光怎麼會留下來？",
        ]}
        steps={steps}
        slider={{
          label: ["Detuning (ω₂ − ω₁)/Γ", "失諧 (ω₂ − ω₁)/Γ"],
          min: -2,
          max: 2,
          step: 0.01,
          get: (p) => p.deltaOverG,
          set: (p, v) => ({ ...p, deltaOverG: v, modes: 2 }),
        }}
        renderScene={(p, playing) => <BicScene params={p} playing={playing} />}
        readouts={(p) => {
          const m = eigenmodes(teaching(p));
          const late = ringdown(
            teaching(p),
            [complex(1), complex(0)],
            8 / G,
            W0,
          );
          return [
            [
              zh ? "失諧/2π" : "detuning/2π",
              `${(p.modes === 1 ? 0 : p.deltaOverG * 4).toFixed(2)} MHz`,
            ],
            [
              zh ? "窄模態線寬/2π" : "narrow width/2π",
              `${(m[0]!.width / MHZ).toFixed(4)} MHz`,
            ],
            [
              zh ? "8/Γ 後剩餘能量" : "energy after 8/Γ",
              `${(late.energy * 100).toFixed(1)}%`,
            ],
          ];
        }}
        status={(p) => {
          const w = eigenmodes(teaching(p))[0]!.width / G;
          return p.modes === 1
            ? {
                tone: "broken",
                text: zh ? "單一模態：全部漏光" : "one mode: everything leaks",
              }
            : w < 1e-6
              ? {
                  tone: "unbroken",
                  text: zh
                    ? "BIC：暗態不輻射"
                    : "BIC: the dark state does not radiate",
                }
              : w < 0.1
                ? {
                    tone: "exceptional",
                    text: zh
                      ? "準 BIC：輻射很慢"
                      : "quasi-BIC: radiates slowly",
                  }
                : {
                    tone: "broken",
                    text: zh ? "兩個模態都在漏" : "both modes leak",
                  };
        }}
        disclaimer={[
          "Glow, leaking dots and the energy curve are computed from the exact ring-down of the two-mode model; time is slowed down.",
          "亮度、漏出的光點與能量曲線都由兩模態模型的精確衰減解計算；時間放慢。",
        ]}
      />
      <TheoryBlock content={THEORY} />
    </>
  );
  return (
    <TopicShell
      eyebrow={["Bound state in the continuum", "連續譜中的束縛態"]}
      title="BIC"
      lead={[
        "Two modes leaking into the same waveguide can interfere so that one of them stops leaking: light trapped even though the way out is open.",
        "兩個模態漏進同一條波導時會互相干涉，使其中一個完全不漏：出口明明開著，光卻被困住。",
      ]}
      understand={understand}
      calculate={() => <BicCalculator advanced={advanced} />}
      advanced={advanced}
      onAdvancedChange={onAdvancedChange}
    />
  );
}
