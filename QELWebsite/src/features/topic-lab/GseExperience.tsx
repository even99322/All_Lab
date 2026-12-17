import { lazy, Suspense, useEffect, useMemo, useRef } from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { StoryStage, type StoryStep } from "./StoryStage";
import { fitCanvas, readPalette, reducedMotion, withAlpha } from "./canvas";
import { useOnScreen } from "./useOnScreen";
import { TheoryBlock, TopicShell, type TheoryContent } from "./TopicShell";
import { KAPPA0, MHZ, gse, phaseStep, type GseParams } from "./gseModel";

const EngineExperience = lazy(
  () => import("../scientific-lab/EngineExperience"),
);
const PERIOD_S = 1.4;

/**
 * Planar line geometry in CSS px (after EP-06, Fig. 1D): the line never
 * crosses itself. Three mitered corners C1, C2, C3 converge around the one
 * YIG at M; a left loop joins C1 → C2 and a right loop joins C2 → C3, so the
 * corners are spaced by the same path length L along the line. One contact =
 * a single corner under M.
 */
function meander(w: number, h: number, points: 1 | 3) {
  const cx = w * 0.5,
    cy = h * 0.3,
    a = Math.min(w * 0.17, h * 0.2),
    r0 = 0.22 * a,
    top = h * 0.07;
  const start: [number, number] = [cx - 2.2 * a, top],
    end: [number, number] = [cx + 2.2 * a, top];
  if (points === 1) {
    const c: [number, number] = [cx, cy + r0];
    return { pts: [start, c, end], contactIndex: [1], cx, cy, a, corners: [c] };
  }
  const c1: [number, number] = [cx - r0, cy],
    c2: [number, number] = [cx, cy + r0],
    c3: [number, number] = [cx + r0, cy];
  const pts: [number, number][] = [
    start,
    c1, // corner 1
    [cx - 2 * a, cy + 1.1 * a],
    [cx - 1.1 * a, cy + 2.1 * a],
    c2, // corner 2 (after the left loop)
    [cx + 1.1 * a, cy + 2.1 * a],
    [cx + 2 * a, cy + 1.1 * a],
    c3, // corner 3 (after the right loop)
    end,
  ];
  return { pts, contactIndex: [1, 4, 7], cx, cy, a, corners: [c1, c2, c3] };
}

/** Arclength along the polyline (px) of each point, sampled every ~3 px. */
function sample(pts: [number, number][]) {
  const out: { x: number; y: number; s: number }[] = [];
  let s = 0;
  for (let i = 0; i < pts.length - 1; i++) {
    const [ax, ay] = pts[i]!,
      [bx, by] = pts[i + 1]!;
    const len = Math.hypot(bx - ax, by - ay),
      n = Math.max(1, Math.round(len / 3));
    for (let k = 0; k < n; k++)
      out.push({
        x: ax + ((bx - ax) * k) / n,
        y: ay + ((by - ay) * k) / n,
        s: s + (len * k) / n,
      });
    s += len;
  }
  return out;
}

function GseScene({
  params,
  playing,
}: {
  params: GseParams;
  playing: boolean;
}) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const { resolvedAppearance } = useTheme();
  const canvas = useRef<HTMLCanvasElement>(null);
  const still = useMemo(() => reducedMotion(), []);
  const onScreen = useOnScreen(canvas);
  const running = playing && onScreen;
  const r = useMemo(() => gse(params), [params]);
  const phi = phaseStep(params.fGHz);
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
      const wt =
        still || !running
          ? 0
          : (Math.max(0, now - start) / 1000 / PERIOD_S) * 2 * Math.PI;
      ctx.fillStyle = pal.bg;
      ctx.fillRect(0, 0, w, h);
      // Board.
      ctx.fillStyle = withAlpha(pal.accent, 0.08);
      ctx.strokeStyle = withAlpha(pal.accent, 0.35);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.roundRect(w * 0.03, h * 0.04, w * 0.94, h * 0.92, 14);
      ctx.fill();
      ctx.stroke();
      const g = meander(w, h, params.points);
      const path = sample(g.pts);
      let acc = 0;
      const cum = g.pts.map((pt, i) => {
        if (i)
          acc += Math.hypot(pt[0] - g.pts[i - 1]![0], pt[1] - g.pts[i - 1]![1]);
        return acc;
      });
      const contactS = g.contactIndex.map((i) => cum[i]!);
      const s0 = contactS[0]!;
      // One loop between neighbouring corners = L (phase φ).
      const loopPx =
        contactS.length > 1 ? contactS[1]! - contactS[0]! : 8 * g.a;
      // Microstrip trace.
      ctx.strokeStyle = withAlpha(pal.warn, 0.5);
      ctx.lineWidth = 7;
      ctx.lineJoin = "round";
      ctx.beginPath();
      g.pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.stroke();
      // Travelling wave: brightness ∝ cos(β x − ωt), x in units of d.
      for (const p of path) {
        const theta = ((p.s - s0) / loopPx) * phi - wt;
        const v = (1 + Math.cos(theta)) / 2;
        ctx.fillStyle = withAlpha(pal.accent, 0.12 + 0.88 * v * v);
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.3, 0, Math.PI * 2);
        ctx.fill();
      }
      const narrow = w < 460;
      ctx.font = `${narrow ? 10 : 11}px ui-monospace, SFMono-Regular, Menlo, monospace`;
      if (params.points === 3) {
        ctx.fillStyle = pal.muted;
        ctx.textAlign = "center";
        ctx.fillText(
          narrow ? "L" : zh ? "左環 L = 30 mm" : "left loop L = 30 mm",
          g.cx - 1.05 * g.a,
          g.cy + 1.2 * g.a,
        );
        ctx.fillText(
          narrow ? "L" : zh ? "右環 L = 30 mm" : "right loop L = 30 mm",
          g.cx + 1.05 * g.a,
          g.cy + 1.2 * g.a,
        );
      }
      // Small YIG at the crossing M; glow ∝ κ_eff/(9κ0).
      const glow = Math.min(1, r.kappaEffective / (9 * KAPPA0));
      const R = 0.52 * g.a;
      // A dark (light-theme) warning colour reads much heavier as a glow.
      const haloScale = resolvedAppearance === "light" ? 0.55 : 1;
      const halo = ctx.createRadialGradient(
        g.cx,
        g.cy,
        R * 0.4,
        g.cx,
        g.cy,
        R * (1.3 + 1.5 * glow),
      );
      halo.addColorStop(
        0,
        withAlpha(pal.warn, (0.15 + 0.5 * glow) * haloScale),
      );
      halo.addColorStop(1, withAlpha(pal.warn, 0));
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(g.cx, g.cy, R * (1.3 + 1.5 * glow), 0, Math.PI * 2);
      ctx.fill();
      const sphere = ctx.createRadialGradient(
        g.cx - R * 0.35,
        g.cy - R * 0.35,
        R * 0.1,
        g.cx,
        g.cy,
        R,
      );
      sphere.addColorStop(0, withAlpha("#fff6e0", 0.55));
      sphere.addColorStop(1, withAlpha(pal.warn, 0.25 + 0.35 * glow));
      ctx.fillStyle = sphere;
      ctx.beginPath();
      ctx.arc(g.cx, g.cy, R, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = pal.text;
      ctx.textAlign = "left";
      ctx.fillText(
        narrow ? "M" : zh ? "M：一顆 YIG" : "M: one YIG",
        g.cx + R + 4,
        g.cy - R - 4,
      );
      // The coupling corners under the sphere, numbered along the line.
      g.corners.forEach(([x, y], i) => {
        ctx.strokeStyle = pal.text;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.stroke();
        if (g.corners.length > 1) {
          ctx.fillStyle = pal.text;
          ctx.textAlign = "center";
          const dx = x - g.cx,
            dy = y - g.cy,
            n = Math.hypot(dx, dy) || 1;
          ctx.fillText(String(i + 1), x + (dx / n) * 14, y + (dy / n) * 14 + 4);
        }
      });
      // Phase at each corner: e^{i(β x_p − ωt)}, x_p = 0, L, 2L.
      const dials = params.points;
      for (let i = 0; i < dials; i++) {
        const x = w * 0.09 + i * (narrow ? 36 : 46),
          y = h * 0.86,
          ang = i * phi - wt;
        ctx.strokeStyle = withAlpha(pal.text, 0.6);
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(x, y, 14, 0, Math.PI * 2);
        ctx.stroke();
        ctx.strokeStyle = pal.accent;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(x + 13 * Math.cos(ang), y - 13 * Math.sin(ang));
        ctx.stroke();
        ctx.fillStyle = pal.muted;
        ctx.textAlign = "center";
        ctx.fillText(
          narrow ? `${i + 1}` : zh ? `轉角 ${i + 1}` : `corner ${i + 1}`,
          x,
          y - 20,
        );
      }
      ctx.fillStyle = pal.text;
      ctx.textAlign = "left";
      ctx.fillText(zh ? "輸入 ↘" : "in ↘", g.pts[0]![0] - 4, g.pts[0]![1] - 6);
      ctx.textAlign = "right";
      ctx.fillText(
        zh ? "↗ 輸出" : "↗ out",
        g.pts.at(-1)![0] + 4,
        g.pts.at(-1)![1] - 6,
      );
      if (!still && running) raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [r, phi, params.points, running, still, zh, resolvedAppearance]);
  return (
    <div className="ep-scene">
      <div className="topic-gse-scene">
        <canvas
          ref={canvas}
          role="img"
          aria-label={
            zh
              ? "電路板上的微帶線在同一顆 YIG 下方形成三個轉角，彼此由左右兩個環相連；亮點為傳播的微波，YIG 亮度代表計算的耦合強度。"
              : "A microstrip forms three corners under one YIG, joined by a left and a right loop; moving dots are the microwave, the YIG glow is the computed coupling."
          }
        />
        <Phasors params={params} />
      </div>
    </div>
  );
}

/** Head-to-tail sum of e^{iβx_p}: the bright amplitude F_R. */
function Phasors({ params }: { params: GseParams }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const phi = phaseStep(params.fGHz);
  const n = params.points;
  const S = 150,
    c = S / 2,
    unit = S / 7.5;
  const arms: { x0: number; y0: number; x1: number; y1: number }[] = [];
  let x = c - unit * 1.5,
    y = c;
  for (let i = 0; i < n; i++) {
    const nx = x + unit * Math.cos(i * phi),
      ny = y - unit * Math.sin(i * phi);
    arms.push({ x0: x, y0: y, x1: nx, y1: ny });
    x = nx;
    y = ny;
  }
  const start = arms[0]!;
  const F2 = gse(params).kappaEffective / KAPPA0;
  return (
    <figure className="topic-phasor">
      <svg
        viewBox={`0 0 ${S} ${S + 26}`}
        role="img"
        aria-label={
          zh
            ? "三個耦合點相量的首尾相加"
            : "Head-to-tail sum of the contact phasors"
        }
      >
        <line x1={6} y1={c} x2={S - 6} y2={c} className="axis" />
        <line x1={c} y1={6} x2={c} y2={S - 6} className="axis" />
        {arms.map((a, i) => (
          <line
            key={i}
            x1={a.x0}
            y1={a.y0}
            x2={a.x1}
            y2={a.y1}
            className="arm"
          />
        ))}
        <line x1={start.x0} y1={start.y0} x2={x} y2={y} className="sum" />
        <text x={6} y={S + 18}>
          κ/κ₀ = |F|² = {F2.toFixed(2)}
        </text>
      </svg>
      <figcaption>
        <span>
          {zh ? "青：各耦合點 e^{iβx_p}" : "teal: each contact e^{iβx_p}"}
        </span>
        <span>{zh ? "黃：總和 F" : "yellow: sum F"}</span>
      </figcaption>
    </figure>
  );
}

const THEORY: TheoryContent = {
  sections: [
    {
      heading: ["One mode, several coupling points", "一個模態、多個耦合點"],
      text: [
        "A single YIG mode couples to the line at positions x_p with complex weights c_p. Waves emitted at each point add with their propagation phase βx_p.",
        "同一個 YIG 模態在位置 x_p 以複數權重 c_p 與傳輸線耦合。各點發出的波帶著傳播相位 βx_p 相加。",
      ],
      tex: [
        String.raw`F_R=\sum_p c_p\,e^{+i\beta x_p},\qquad \beta=\omega/v`,
        String.raw`F_L=\sum_p c_p\,e^{-i\beta x_p}`,
        String.raw`\kappa_R=\tfrac{\kappa_0}{2}|F_R|^2,\qquad \kappa_L=\tfrac{\kappa_0}{2}|F_L|^2,\qquad \kappa_{\rm eff}=\kappa_R+\kappa_L`,
      ],
    },
    {
      heading: ["Three equal points, spacing L", "三個等權重點、間距 L"],
      tex: [
        String.raw`\varphi=\beta L:\qquad \frac{\kappa_{\rm eff}}{\kappa_0}=(1+2\cos\varphi)^2`,
        String.raw`\text{EP-06 Eq. (1): }\ \kappa_G=\kappa\,(3+4\cos\varphi_G+2\cos2\varphi_G),\ \ \varphi_G=\omega L/v`,
        String.raw`\varphi=2\pi\Rightarrow 9,\qquad \varphi=\tfrac{2\pi}{3}\Rightarrow 0,\qquad \varphi=\pi\Rightarrow 1`,
      ],
    },
    {
      heading: ["Frequency-dependent Lamb shift", "頻率相依的 Lamb shift"],
      tex: [
        String.raw`\Sigma=-\frac{i\kappa_0}{2}\sum_{p,q}c_p c_q^{*}\,e^{i\beta|x_p-x_q|},\qquad \Delta_{\rm LS}=\mathrm{Re}\,\Sigma`,
        String.raw`N=3,\ c_p=1:\ \ \Delta_{\rm LS}=\kappa_0\,(2\sin\varphi+\sin2\varphi)`,
        String.raw`\kappa_{\rm eff}=-2\,\mathrm{Im}\,\Sigma`,
      ],
    },
    {
      heading: [
        "When the simple (Markov) picture holds",
        "簡單（馬可夫）圖像何時成立",
      ],
      tex: [
        String.raw`\tau=\frac{x_{\max}-x_{\min}}{v},\qquad \tau\,\kappa_{\rm eff}\ll1`,
      ],
    },
  ],
  symbols: [
    [
      String.raw`x_p,\ c_p`,
      ["Contact position and complex weight", "耦合點位置與複數權重"],
      "m, –",
    ],
    [String.raw`\beta`, ["Propagation constant ω/v", "傳播常數 ω/v"], "rad/m"],
    [
      String.raw`\varphi=\beta L`,
      ["Phase between neighbouring contacts", "相鄰耦合點的相位差"],
      "rad",
    ],
    [
      String.raw`\kappa_0`,
      ["Two-direction energy decay of one point", "單一耦合點的雙向能量衰減率"],
      "rad/s",
    ],
    [
      String.raw`\kappa_R,\ \kappa_L`,
      ["Decay into right- / left-going waves", "往右／往左的衰減率"],
      "rad/s",
    ],
    [
      String.raw`\Delta_{\rm LS}`,
      [
        "Lamb (frequency) shift at the drive frequency",
        "驅動頻率處的 Lamb 頻移",
      ],
      "rad/s",
    ],
  ],
  assumptions: [
    [
      "ONE collective YIG mode with three equal, real weights; flat bidirectional Markov line; v = 1.5×10⁸ m/s, L = 30 mm, κ0/2π = 1 MHz.",
      "單一 YIG 集體模態，三個相等的實數權重；平坦雙向馬可夫傳輸線；v = 1.5×10⁸ m/s、L = 30 mm、κ0/2π = 1 MHz。",
    ],
    [
      "Geometry after EP-06 (Fig. 1D): one YIG sits over three mitered corners of a planar microstrip; neighbouring corners are L = 30 mm apart ALONG the line (a loop between them), larger than the wavelength in the dipole sense. Drawing is schematic.",
      "幾何依 EP-06（圖 1D）：一顆 YIG 位於平面微帶線的三個轉角（mitered corners）上方；相鄰轉角沿線相距 L = 30 mm（中間繞一個環），不能用單點偶極近似。圖為示意。",
    ],
    [
      "Rates and shifts are evaluated at the drive frequency, not a self-consistent shifted resonance; no port-resolved scattering spectrum.",
      "衰減率與頻移在驅動頻率計算，不是自洽的頻移共振；沒有逐埠的散射頻譜。",
    ],
  ],
  misconceptions: [
    [
      "Destructive interference removes emission into the line, not the YIG's own loss γ.",
      "相消干涉消除的是往傳輸線的輻射，不是 YIG 本身的損耗 γ。",
    ],
    [
      "Several contacts do not make the device one-way: with real equal weights κR = κL. Non-reciprocity needs chiral (complex) coupling plus loss (GSE-02).",
      "多點耦合不會自動變成單向：實數等權重時 κR = κL。非互易需要手性（複數）耦合加上損耗（GSE-02）。",
    ],
    [
      "Decoherence-free interaction between two giant atoms needs the braided arrangement; nested or separate ones do not give it (GSE-04).",
      "兩個巨型原子之間的無退相干交互作用需要編織（braided）配置；巢狀或分開都不行（GSE-04）。",
    ],
    [
      "If the delay τ times the rate is not small, this Markov formula fails and a non-Markov model is needed.",
      "若延遲 τ 乘上衰減率不夠小，這個馬可夫公式就不適用，需要非馬可夫模型。",
    ],
  ],
  references: [
    [
      "EP-06",
      "https://doi.org/10.1126/sciadv.aea6000",
      [
        "Wang, Peng, Wang & You, Sci. Adv. 12, eaea6000 (2026), Eq. (1), Fig. 1C–D — one YIG coupled at three equidistant mitered corners; κ_G = κ(3 + 4cos φ_G + 2cos 2φ_G)",
        "Wang、Peng、Wang、You，Sci. Adv. 12, eaea6000 (2026)，式 (1)、圖 1C–D：一顆 YIG 在三個等距轉角耦合；κ_G = κ(3 + 4cos φ_G + 2cos 2φ_G)",
      ],
    ],
    [
      "GSE-01",
      "https://doi.org/10.1038/s41467-022-35174-9",
      [
        "Wang et al., Nat. Commun. 13, 7580 (2022) — giant spin ensembles: one YIG coupled at two points to a meander line (equation numbers not checked)",
        "Wang 等，Nat. Commun. 13, 7580 (2022)：巨型自旋系綜，一顆 YIG 在兩點耦合到蜿蜒線（式號未核對）",
      ],
    ],
    [
      "GSE-02",
      "https://doi.org/10.1103/PhysRevA.108.063715",
      [
        "Wang, Qiu, Huang & Xiong, PRA 108, 063715 (2023) — nonreciprocity needs chiral coupling plus dissipation (equation numbers not checked)",
        "Wang、Qiu、Huang、Xiong，PRA 108, 063715 (2023)：非互易需要手性耦合加耗散（式號未核對）",
      ],
    ],
    [
      "GSE-03",
      "https://doi.org/10.1103/PhysRevA.90.013837",
      [
        "Kockum, Delsing & Johansson, PRA 90, 013837 (2014) — frequency-dependent relaxation and Lamb shift (equation numbers not checked)",
        "Kockum、Delsing、Johansson，PRA 90, 013837 (2014)：頻率相依的弛豫與 Lamb shift（式號未核對）",
      ],
    ],
    [
      "GSE-04",
      "https://doi.org/10.1103/PhysRevLett.120.140404",
      [
        "Kockum, Johansson & Nori, PRL 120, 140404 (2018) — decoherence-free interaction of braided giant atoms (equation numbers not checked)",
        "Kockum、Johansson、Nori，PRL 120, 140404 (2018)：編織巨型原子的無退相干交互作用（式號未核對）",
      ],
    ],
  ],
  verified: [
    "Verified by automated tests against the calculator's GSE engine: κ_eff/κ0 = (1+2cos φ)², the ×9 / 0 / ×1 landmarks, Δ_LS = κ0(2 sin φ + sin 2φ), and κR = κL for real equal weights.",
    "程式測試以計算器的 GSE 引擎確認：κ_eff/κ0 = (1+2cos φ)²、×9／0／×1 三個參考點、Δ_LS = κ0(2 sin φ + sin 2φ)，以及實數等權重時 κR = κL。",
  ],
};

export default function GseExperience({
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
  const steps: StoryStep<GseParams>[] = [
    {
      id: "single",
      params: { fGHz: 5, points: 1 },
      title: [
        "One contact: an ordinary small emitter",
        "一個耦合點：普通的小發射體",
      ],
      body: [
        "The microwave travels along the line and meets the YIG once. The YIG exchanges energy with the line at the single-point rate κ0.",
        "微波沿著線前進，只碰到 YIG 一次。YIG 以單點的速率 κ0 與傳輸線交換能量。",
      ],
      tex: [String.raw`\kappa_{\rm eff}=\kappa_0`],
    },
    {
      id: "in-phase",
      params: { fGHz: 5, points: 3 },
      title: ["Three contacts in phase: 9× stronger", "三點同相：耦合強 9 倍"],
      body: [
        "Under the YIG the line has three corners, joined by two loops so that neighbouring corners are L = 30 mm apart along the line. At 5 GHz the 30 mm spacing is exactly one wavelength (φ = 2π), so the three contributions add up: amplitude ×3, rate ×9.",
        "傳輸線在 YIG 下方有三個轉角，由兩個環相連，相鄰轉角沿線相距 L = 30 mm。在 5 GHz，30 mm 間距剛好一個波長（φ = 2π），三份貢獻同相相加：振幅 ×3，速率 ×9。",
      ],
      tex: THEORY.sections[0]!.tex!.slice(0, 1).concat([
        String.raw`\varphi=2\pi:\ \ \kappa_{\rm eff}=(1+2)^2\kappa_0=9\kappa_0`,
      ]),
    },
    {
      id: "cancel",
      params: { fGHz: 5 / 3, points: 3 },
      title: [
        "φ = 120°: they cancel, the YIG goes dark",
        "φ = 120°：互相抵消，YIG 變暗",
      ],
      body: [
        "At 1.67 GHz the phase step is 120°. The three phasors close into a triangle, F = 0: the YIG stops radiating into the line and the microwave passes as if the YIG were absent. Its own loss γ remains.",
        "在 1.67 GHz，相鄰點相差 120°。三個相量首尾相接圍成三角形，F = 0：YIG 不再往線上輻射，微波像 YIG 不存在一樣通過。YIG 本身的損耗 γ 仍在。",
      ],
      tex: [
        String.raw`1+e^{i2\pi/3}+e^{i4\pi/3}=0\ \Rightarrow\ \kappa_{\rm eff}=0`,
      ],
    },
    {
      id: "half",
      params: { fGHz: 2.5, points: 3 },
      title: ["φ = 180°: back to one contact", "φ = 180°：等於只剩一個點"],
      body: [
        "At 2.5 GHz neighbours are out of phase: two of the three contributions cancel and the rate equals a single point. Sweep the frequency to see the coupling change — this is the frequency-dependent coupling of a giant spin ensemble.",
        "在 2.5 GHz 相鄰點反相：三份中有兩份抵消，速率等於單一耦合點。拉動頻率就能看到耦合跟著變化，這就是巨型自旋系綜的頻率相依耦合。",
      ],
      tex: [THEORY.sections[1]!.tex![0]!, THEORY.sections[2]!.tex![1]!],
    },
  ];
  const understand = (
    <>
      <StoryStage<GseParams>
        heading={["One YIG, three touches", "一顆 YIG，碰三次"]}
        steps={steps}
        slider={{
          label: ["Frequency", "頻率"],
          unit: "GHz",
          min: 0.5,
          max: 6,
          step: 0.001,
          get: (p) => p.fGHz,
          set: (p, v) => ({ ...p, fGHz: v }),
        }}
        renderScene={(p, playing) => <GseScene params={p} playing={playing} />}
        extraControls={(p, set) => (
          <button
            type="button"
            aria-pressed={p.points === 3}
            onClick={() => set({ ...p, points: p.points === 3 ? 1 : 3 })}
          >
            {zh ? "三個耦合點" : "Three contacts"}
          </button>
        )}
        readouts={(p) => {
          const r = gse(p);
          const phi = (phaseStep(p.fGHz) * 180) / Math.PI;
          return [
            [
              zh ? "相鄰相位 φ" : "phase step φ",
              `${(((phi % 360) + 360) % 360).toFixed(1)}°`,
            ],
            ["κ_eff / κ₀", (r.kappaEffective / KAPPA0).toFixed(3)],
            ["κR = κL", `${(r.kappaR / MHZ).toFixed(3)} MHz`],
            [
              "Δ_LS / 2π",
              `${(Math.abs(r.lambShift / MHZ) < 5e-4 ? 0 : r.lambShift / MHZ).toFixed(3)} MHz`,
            ],
          ];
        }}
        status={(p) => {
          const k = gse(p).kappaEffective / KAPPA0;
          return k < 0.05
            ? {
                tone: "broken",
                text: zh
                  ? "相消：YIG 幾乎不往線上輻射"
                  : "destructive: the YIG barely radiates into the line",
              }
            : k > 4
              ? {
                  tone: "unbroken",
                  text: zh
                    ? "相長：耦合遠大於單點"
                    : "constructive: far stronger than one point",
                }
              : {
                  tone: "exceptional",
                  text: zh ? "部分干涉" : "partial interference",
                };
        }}
        disclaimer={[
          "The wave, phasors and YIG glow are computed from the GSE engine (one mode, three points, Markov). The drawing is schematic and time is slowed down.",
          "波、相量與 YIG 亮度都由 GSE 引擎計算（單一模態、三點、馬可夫）。圖為示意，時間放慢。",
        ]}
      />
      <TheoryBlock content={THEORY} />
    </>
  );
  return (
    <TopicShell
      eyebrow={["Giant spin ensemble", "巨型自旋系綜"]}
      title="GSE"
      lead={[
        "One YIG touches the same line at several points. The waves from each point interfere, so the coupling depends on frequency.",
        "一顆 YIG 在同一條線上的多個點耦合。各點發出的波互相干涉，因此耦合強度隨頻率改變。",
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
            id="gse"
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
