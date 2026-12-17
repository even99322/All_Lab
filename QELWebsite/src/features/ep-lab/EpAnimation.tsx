import { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { PhysicsSlider } from "../physics-lab/controls";
import { Formula } from "./Formula";
import { EP_STEPS } from "./epCopy";
import { useOnScreen } from "../topic-lab/useOnScreen";
import { computeTrace, type EpTrace } from "./epSimulation";

const LOOP_SECONDS = 7;
const HOLD_SECONDS = 1.6;

function reducedMotion() {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

type Palette = {
  bg: string;
  line: string;
  text: string;
  accent: string;
  info: string;
  warn: string;
};
function readPalette(el: HTMLElement): Palette {
  const css = getComputedStyle(el);
  const v = (name: string, fallback: string) =>
    css.getPropertyValue(name).trim() || fallback;
  return {
    bg: v("--color-scene-bg", "#0b1522"),
    line: v("--color-border-strong", "#3a5566"),
    text: v("--color-text-secondary", "#b8c7d0"),
    accent: v("--color-accent", "#62d2c0"),
    info: v("--color-info", "#7fb2ff"),
    warn: v("--color-warning", "#f0b45a"),
  };
}

type Photon = { x: number; dir: 1 | -1; lane: "in" | "out"; side: 0 | 1 };

function sampleAt(trace: EpTrace, seconds: number) {
  const n = trace.time.length;
  // rAF timestamps can precede performance.now() at mount: clamp to [0, 1].
  const f = Math.max(0, Math.min(1, seconds / LOOP_SECONDS)) * (n - 1);
  const i = Math.floor(f),
    j = Math.min(n - 1, i + 1),
    w = f - i;
  const lerp = (arr: Float64Array) => arr[i]! * (1 - w) + arr[j]! * w;
  return {
    index: f,
    cavity: lerp(trace.cavity) / trace.energyScale,
    magnon: lerp(trace.magnon) / trace.energyScale,
    output: lerp(trace.output),
  };
}

function Scene({ trace, playing }: { trace: EpTrace; playing: boolean }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const { resolvedAppearance } = useTheme();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [cursor, setCursor] = useState(1);
  const still = useMemo(() => reducedMotion(), []);
  const onScreen = useOnScreen(canvas);
  const running = playing && onScreen;

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    const palette = readPalette(el);
    const photons: Photon[] = [];
    const start = performance.now();
    const spawnOut: [number, number] = [0, 0];
    let raf = 0,
      last = start,
      spawnIn = 0;

    const draw = (now: number) => {
      const dpr = window.devicePixelRatio || 1;
      const w = el.clientWidth,
        h = el.clientHeight;
      if (
        el.width !== Math.round(w * dpr) ||
        el.height !== Math.round(h * dpr)
      ) {
        el.width = Math.round(w * dpr);
        el.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const cycle = LOOP_SECONDS + HOLD_SECONDS;
      const elapsed =
        still || !running
          ? LOOP_SECONDS
          : (Math.max(0, now - start) / 1000) % cycle;
      const s = sampleAt(trace, elapsed);
      const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
      last = now;

      const mid = h * 0.5,
        left = w * 0.05,
        right = w * 0.95,
        cavL = w * 0.36,
        cavR = w * 0.64,
        cavH = Math.min(h * 0.62, 190);
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = palette.bg;
      ctx.fillRect(0, 0, w, h);

      // Waveguides.
      ctx.strokeStyle = palette.line;
      ctx.lineWidth = 2;
      for (const [x0, x1] of [
        [left, cavL],
        [cavR, right],
      ] as const) {
        ctx.beginPath();
        ctx.moveTo(x0, mid - 12);
        ctx.lineTo(x1, mid - 12);
        ctx.moveTo(x0, mid + 12);
        ctx.lineTo(x1, mid + 12);
        ctx.stroke();
      }

      // Cavity glow ∝ |a|².
      const glow = Math.max(0, Math.min(1, s.cavity));
      const grad = ctx.createLinearGradient(cavL, 0, cavR, 0);
      grad.addColorStop(0, withAlpha(palette.accent, 0.08 + 0.35 * glow));
      grad.addColorStop(0.5, withAlpha(palette.accent, 0.12 + 0.55 * glow));
      grad.addColorStop(1, withAlpha(palette.accent, 0.08 + 0.35 * glow));
      roundRect(ctx, cavL, mid - cavH / 2, cavR - cavL, cavH, 18);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = withAlpha(palette.accent, 0.5 + 0.5 * glow);
      ctx.stroke();

      // YIG sphere glow ∝ |b|².
      const m = Math.max(0, Math.min(1, s.magnon));
      const r = Math.min(cavH * 0.2, 34);
      const cx = (cavL + cavR) / 2;
      const halo = ctx.createRadialGradient(
        cx,
        mid,
        r * 0.2,
        cx,
        mid,
        r * (1.4 + 1.4 * m),
      );
      halo.addColorStop(0, withAlpha(palette.warn, 0.35 + 0.6 * m));
      halo.addColorStop(1, withAlpha(palette.warn, 0));
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, mid, r * (1.4 + 1.4 * m), 0, Math.PI * 2);
      ctx.fill();
      const sphere = ctx.createRadialGradient(
        cx - r * 0.35,
        mid - r * 0.35,
        r * 0.1,
        cx,
        mid,
        r,
      );
      sphere.addColorStop(0, "#fff6e0");
      sphere.addColorStop(1, withAlpha(palette.warn, 0.55 + 0.45 * m));
      ctx.fillStyle = sphere;
      ctx.beginPath();
      ctx.arc(cx, mid, r, 0, Math.PI * 2);
      ctx.fill();

      // Photons: inputs are constant, outputs follow the computed |s⁻|².
      if (!still) {
        spawnIn += dt * 9;
        while (spawnIn > 1) {
          spawnIn -= 1;
          photons.push({ x: left, dir: 1, lane: "in", side: 0 });
          photons.push({ x: right, dir: -1, lane: "in", side: 1 });
        }
        for (const side of [0, 1] as const) {
          spawnOut[side] += dt * 9 * Math.min(1, s.output);
          while (spawnOut[side] > 1) {
            spawnOut[side] -= 1;
            photons.push(
              side === 0
                ? { x: cavL, dir: -1, lane: "out", side }
                : { x: cavR, dir: 1, lane: "out", side },
            );
          }
        }
        const speed = w * 0.16;
        for (const p of photons) p.x += p.dir * speed * dt;
      }
      for (let i = photons.length - 1; i >= 0; i--) {
        const p = photons[i]!;
        const done =
          p.lane === "in"
            ? (p.side === 0 && p.x >= cavL) || (p.side === 1 && p.x <= cavR)
            : p.x <= left || p.x >= right;
        if (done) {
          photons.splice(i, 1);
          continue;
        }
        const y = mid + (p.lane === "in" ? -4 : 4);
        ctx.fillStyle = p.lane === "in" ? palette.accent : palette.info;
        ctx.shadowColor = ctx.fillStyle;
        ctx.shadowBlur = 8;
        ctx.beginPath();
        ctx.arc(p.x, y, 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;
      }

      // Labels and exit meters.
      ctx.fillStyle = palette.text;
      ctx.font = "12px ui-monospace, SFMono-Regular, Menlo, monospace";
      ctx.textAlign = "left";
      ctx.fillText(zh ? "埠 1" : "Port 1", left, mid - cavH / 2 - 4);
      ctx.textAlign = "right";
      ctx.fillText(zh ? "埠 2" : "Port 2", right, mid - cavH / 2 - 4);
      ctx.textAlign = "center";
      ctx.fillText(
        zh ? "腔光子 a" : "cavity photon a",
        cx,
        mid - cavH / 2 + 18,
      );
      ctx.fillText(
        zh ? "YIG 磁振子 b" : "YIG magnon b",
        cx,
        mid + cavH / 2 - 10,
      );
      for (const [x, align] of [
        [left, "left"],
        [right, "right"],
      ] as const) {
        ctx.textAlign = align;
        ctx.fillStyle = withAlpha(
          palette.info,
          0.4 + 0.6 * Math.min(1, s.output),
        );
        ctx.fillText(
          `${zh ? "出射" : "out"} ${(s.output * 50).toFixed(1)}%`,
          x,
          mid + cavH / 2 + 14,
        );
      }
      setCursor(s.index);
      if (!still && running) raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [trace, running, still, zh, resolvedAppearance]);

  return (
    <div className="ep-scene">
      <canvas
        ref={canvas}
        role="img"
        aria-label={
          zh
            ? "兩埠光子進入含 YIG 的腔；亮度依計算的腔與磁振子能量，出射光點依計算的輸出功率。"
            : "Photons enter a cavity holding a YIG sphere from both ports; glow follows the computed cavity and magnon energy, outgoing dots follow the computed output power."
        }
      />
      <Traces trace={trace} cursor={cursor} />
    </div>
  );
}

const W = 640,
  H = 150,
  pad = 34;
function Traces({ trace, cursor }: { trace: EpTrace; cursor: number }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const n = trace.time.length;
  const paths = useMemo(() => {
    const path = (arr: Float64Array, scale: number) =>
      Array.from(arr, (v, i) => {
        const x = pad + ((W - pad - 10) * i) / (n - 1);
        const y = H - 22 - (H - 36) * Math.min(1, v / scale);
        return `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
      }).join("");
    return {
      cavity: path(trace.cavity, trace.energyScale),
      magnon: path(trace.magnon, trace.energyScale),
      output: path(trace.output, 1),
    };
  }, [trace, n]);
  const cx = pad + ((W - pad - 10) * cursor) / (n - 1);
  const us = trace.duration * 1e6;
  return (
    <figure className="ep-traces">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={
          zh
            ? "腔、磁振子能量與輸出功率隨時間變化"
            : "Cavity and magnon energy and output power versus time"
        }
      >
        <line
          x1={pad}
          y1={H - 22}
          x2={W - 10}
          y2={H - 22}
          className="ep-axis"
        />
        <line x1={pad} y1={14} x2={pad} y2={H - 22} className="ep-axis" />
        <text x={pad - 6} y={18} textAnchor="end">
          1
        </text>
        <text x={pad - 6} y={H - 22} textAnchor="end">
          0
        </text>
        <text x={pad} y={H - 6}>
          0
        </text>
        <text x={W - 10} y={H - 6} textAnchor="end">
          {us.toFixed(2)} µs
        </text>
        <path d={paths.cavity} className="ep-trace-cavity" />
        <path d={paths.magnon} className="ep-trace-magnon" />
        <path d={paths.output} className="ep-trace-output" />
        <line x1={cx} y1={14} x2={cx} y2={H - 22} className="ep-cursor" />
      </svg>
      <figcaption>
        <span className="ep-key ep-key-cavity">
          {zh ? "腔能量 |a|²（歸一化）" : "cavity |a|² (normalised)"}
        </span>
        <span className="ep-key ep-key-magnon">
          {zh ? "磁振子能量 |b|²（歸一化）" : "magnon |b|² (normalised)"}
        </span>
        <span className="ep-key ep-key-output">
          {zh ? "總輸出 / 總輸入" : "total output / input"}
        </span>
      </figcaption>
    </figure>
  );
}

export function EpAnimation() {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [step, setStep] = useState(0);
  const [custom, setCustom] = useState<number | null>(null);
  const [playing, setPlaying] = useState(true);
  const gOverEp = custom ?? EP_STEPS[step]!.gOverEp;
  const trace = useMemo(() => computeTrace(gOverEp), [gOverEp]);
  const shown =
    custom === null
      ? EP_STEPS[step]!
      : EP_STEPS[
          trace.phase === "broken"
            ? gOverEp < 0.7
              ? 0
              : 1
            : Math.abs(gOverEp - 1) < 0.03
              ? 2
              : 3
        ]!;
  const pick = (i: number) => {
    setCustom(null);
    setStep((i + EP_STEPS.length) % EP_STEPS.length);
  };
  const phaseLabel = {
    unbroken: zh
      ? "未破缺：兩個實數吸收頻率"
      : "unbroken: two real absorption frequencies",
    exceptional: zh ? "例外點：兩者合併" : "exceptional point: merged",
    broken: zh ? "已破缺：沒有完美吸收" : "broken: no perfect absorption",
  }[trace.phase];
  return (
    <section className="ep-animation" aria-labelledby="ep-animation-title">
      <header className="ep-section-head">
        <p className="ep-eyebrow">{zh ? "看懂原理" : "Understand"}</p>
        <h3 id="ep-animation-title">
          {zh
            ? "光子進去，為什麼出不來？"
            : "Photons go in. Why does nothing come out?"}
        </h3>
      </header>
      <ol className="ep-steps" aria-label={zh ? "動畫步驟" : "Animation steps"}>
        {EP_STEPS.map((s, i) => (
          <li key={s.id}>
            <button
              type="button"
              aria-pressed={custom === null && step === i}
              onClick={() => pick(i)}
            >
              <small>{String(i + 1).padStart(2, "0")}</small>
              <span>{zh ? s.title[1] : s.title[0]}</span>
            </button>
          </li>
        ))}
      </ol>
      <div className="ep-stage">
        <div className="ep-stage-scene">
          <Scene trace={trace} playing={playing} />
        </div>
        <div className="ep-stage-side">
          <div className="ep-stage-visual">
            <div className="ep-controls">
              <button type="button" onClick={() => pick(step - 1)}>
                {zh ? "上一步" : "Previous"}
              </button>
              <button
                type="button"
                aria-pressed={!playing}
                onClick={() => setPlaying((p) => !p)}
              >
                {playing ? (zh ? "暫停" : "Pause") : zh ? "播放" : "Play"}
              </button>
              <button type="button" onClick={() => pick(step + 1)}>
                {zh ? "下一步" : "Next"}
              </button>
            </div>
            <PhysicsSlider
              label={zh ? "耦合 g / (γm/2)" : "Coupling g / (γm/2)"}
              value={Number(gOverEp.toFixed(2))}
              min={0.2}
              max={2.6}
              step={0.01}
              onChange={(v) => setCustom(v)}
            />
            <dl className="ep-readouts">
              <div>
                <dt>g / 2π</dt>
                <dd>{(gOverEp * 1.5).toFixed(2)} MHz</dd>
              </div>
              <div>
                <dt>γm / 2 / 2π</dt>
                <dd>1.50 MHz</dd>
              </div>
              <div>
                <dt>{zh ? "驅動頻率 − ω₀" : "drive − ω₀"}</dt>
                <dd>{trace.driveOffsetMHz.toFixed(2)} MHz</dd>
              </div>
              <div>
                <dt>{zh ? "穩態吸收" : "steady absorption"}</dt>
                <dd>{(trace.steadyAbsorption * 100).toFixed(2)}%</dd>
              </div>
            </dl>
            <p className="ep-phase" data-phase={trace.phase}>
              {phaseLabel}
            </p>
          </div>
          <aside className="ep-stage-text" aria-live="polite">
            <h4>{zh ? shown.title[1] : shown.title[0]}</h4>
            <p>{zh ? shown.body[1] : shown.body[0]}</p>
            <div className="ep-step-formulas">
              {shown.tex.map((tex) => (
                <Formula key={tex} tex={tex} display />
              ))}
            </div>
            {shown.note && (
              <p className="ep-note">{zh ? shown.note[1] : shown.note[0]}</p>
            )}
          </aside>
        </div>
      </div>
      <p className="ep-disclaimer">
        {zh
          ? "動畫數值全部由下方模型計算：輸入在 t = 0 開啟，驅動在最佳吸收頻率；光點數量依計算的輸出功率。示意幾何，非實際尺寸。"
          : "Every animated quantity is computed by the model below: inputs switch on at t = 0 at the best-absorbing frequency; outgoing dots follow the computed output power. Schematic geometry, not to scale."}
      </p>
    </section>
  );
}

function withAlpha(color: string, alpha: number) {
  const a = Number.isFinite(alpha) ? Math.max(0, Math.min(1, alpha)) : 0;
  if (color.startsWith("#")) {
    const hex =
      color.length === 4 ? color.replace(/#(.)(.)(.)/, "#$1$1$2$2$3$3") : color;
    const n = parseInt(hex.slice(1, 7), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }
  const m = color.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const [r, g, b] = m[1]!.split(",").map((s) => s.trim());
    return `rgba(${r},${g},${b},${a})`;
  }
  return color;
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}
