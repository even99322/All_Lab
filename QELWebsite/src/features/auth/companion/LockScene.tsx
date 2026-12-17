import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useI18n } from "../../../i18n/useI18n";
import { artwork } from "./artwork";
import type { CompanionId } from "./manager";
import { sampleCurve, strip, type Pt } from "./ribbon";
import "./lock.css";

/**
 * Cool-down scene: the companion itself climbs down and holds the form.
 * Three beats — bind (CSS entrance), guard (progress 0→1 loosens the hold),
 * release (parent keeps it mounted briefly with `releasing`).
 * Only the inputs and the sign-in button are covered; text stays readable.
 * Decorative: the real countdown is announced by the form's status line.
 */
interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}
interface Geometry {
  w: number;
  h: number;
  fields: Box;
  /** each field on its own (account, password) */
  each: Box[];
  button: Box;
}

function measure(root: HTMLElement): Geometry | null {
  const base = root.getBoundingClientRect();
  const rel = (r: DOMRect): Box => ({
    x: r.left - base.left,
    y: r.top - base.top,
    w: r.width,
    h: r.height,
  });
  const fields = [...root.querySelectorAll("[data-lock-field]")].map((el) =>
    rel(el.getBoundingClientRect()),
  );
  const button = root.querySelector("[data-lock-button]");
  if (!fields.length || !button) return null;
  const x = Math.min(...fields.map((f) => f.x));
  const y = Math.min(...fields.map((f) => f.y));
  const r = Math.max(...fields.map((f) => f.x + f.w));
  const b = Math.max(...fields.map((f) => f.y + f.h));
  return {
    w: base.width,
    h: base.height,
    fields: { x, y, w: r - x, h: b - y },
    each: fields,
    button: rel(button.getBoundingClientRect()),
  };
}

function useGeometry() {
  const host = useRef<HTMLDivElement>(null);
  const [geo, setGeo] = useState<Geometry | null>(null);
  useLayoutEffect(() => {
    const root = host.current?.parentElement;
    if (!root) return;
    const update = () => setGeo(measure(root));
    update();
    const observer =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    observer?.observe(root);
    window.addEventListener("resize", update);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", update);
    };
  }, []);
  return { host, geo };
}

/** A companion artwork placed inside the scene (both layers stacked). */
function Actor({
  Art,
  x,
  y,
  size,
  className,
}: {
  Art: (typeof artwork)[CompanionId];
  x: number;
  y: number;
  size: number;
  className?: string;
}) {
  return (
    <g className={`lock-actor ${className ?? ""}`}>
      <svg
        x={x}
        y={y}
        width={size}
        height={size}
        viewBox="0 0 200 200"
        overflow="visible"
      >
        <Art layer="back" />
        <Art layer="front" />
      </svg>
    </g>
  );
}

/** Qubi hugs the sign-in button; its orbit runs once round the form = progress. */
function QubiScene({ g, p }: { g: Geometry; p: number }) {
  const pad = 8;
  const x = g.fields.x - pad;
  const y = g.fields.y - pad;
  const w = g.fields.w + pad * 2;
  const h = g.button.y + g.button.h - g.fields.y + pad * 2;
  const loop = `M${x + 14} ${y}H${x + w - 14}Q${x + w} ${y} ${x + w} ${y + 14}V${y + h - 14}Q${x + w} ${y + h} ${x + w - 14} ${y + h}H${x + 14}Q${x} ${y + h} ${x} ${y + h - 14}V${y + 14}Q${x} ${y} ${x + 14} ${y}Z`;
  const size = Math.min(110, g.button.w * 0.42);
  return (
    <>
      <path d={loop} className="lock-qubi-track" pathLength={100} />
      <path
        d={loop}
        className="lock-qubi-orbit"
        pathLength={100}
        strokeDasharray={`${(1 - p) * 100} 100`}
      />
      <Actor
        Art={artwork.qubi}
        className="lock-qubi-actor"
        x={g.button.x + g.button.w / 2 - size / 2}
        y={g.button.y + g.button.h * 0.62 - size * 0.8}
        size={size}
      />
    </>
  );
}

/** Pola melts over the inputs; the jelly slowly draws back up as time passes. */
function PolaScene({ g, p }: { g: Geometry; p: number }) {
  const x = g.fields.x - 6;
  const top = g.fields.y - 10;
  const w = g.fields.w + 12;
  const full = g.button.y + g.button.h + 8 - top;
  const h = Math.max(36, full * (1 - 0.8 * p));
  const drips = 6;
  let edge = "";
  for (let i = drips; i >= 1; i--) {
    const x1 = x + (w * i) / drips;
    const x0 = x + (w * (i - 1)) / drips;
    const dip = i % 2 ? 16 : 7;
    edge += `C${x1 - 4} ${top + h + dip} ${x0 + 4} ${top + h + dip} ${x0} ${top + h}`;
  }
  const jelly = `M${x} ${top + 18}Q${x} ${top} ${x + 18} ${top}H${x + w - 18}Q${x + w} ${top} ${x + w} ${top + 18}V${top + h}${edge}Z`;
  const size = Math.min(104, w * 0.36);
  return (
    <>
      <path d={jelly} className="lock-pola-jelly" />
      <path
        className="lock-pola-wave"
        d={`M${x + 8} ${top + h * 0.45}${Array.from({ length: 8 }, (_, i) => `q${w / 16} ${i % 2 ? 9 : -9} ${w / 8} 0`).join("")}`}
      />
      <Actor
        Art={artwork.pola}
        className="lock-pola-actor"
        x={x + w - size * 0.82}
        y={top - size * 0.62}
        size={size}
      />
    </>
  );
}

/** One spin twin, drawn small so each can sit on its own field. */
function Twin({
  cx,
  cy,
  r,
  tint,
  eye,
  up,
  sleepy,
}: {
  cx: number;
  cy: number;
  r: number;
  tint: string;
  eye: string;
  up: boolean;
  sleepy: boolean;
}) {
  return (
    <g transform={`translate(${cx} ${cy})`}>
      <g className="lock-twin">
        <ellipse
          cx="0"
          cy={-r - 10}
          rx={r * 0.62}
          ry={r * 0.17}
          className="lock-twin-halo"
          stroke={eye}
        />
        <path
          d={
            up
              ? `M0 ${-r + 2}v${-r * 0.75}m-5 6 5-6 5 6`
              : `M0 ${-r * 1.8}v${r * 0.75}m-5-6 5 6 5-6`
          }
          stroke={eye}
          strokeWidth="3.4"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
        <circle r={r} fill={tint} stroke="#fff" strokeOpacity=".7" />
        <rect
          x={-r * 0.74}
          y={-r * 0.36}
          width={r * 1.48}
          height={r * 0.9}
          rx={r * 0.45}
          fill="#0b1224"
        />
        {sleepy ? (
          <path
            d={`M${-r * 0.42} ${r * 0.08}q${r * 0.14} ${r * 0.12} ${r * 0.28} 0M${r * 0.14} ${r * 0.08}q${r * 0.14} ${r * 0.12} ${r * 0.28} 0`}
            stroke={eye}
            strokeWidth="2"
            strokeLinecap="round"
            fill="none"
          />
        ) : (
          <g fill={eye}>
            <rect
              x={-r * 0.38}
              y={-r * 0.14}
              width={r * 0.2}
              height={r * 0.4}
              rx={r * 0.1}
            />
            <rect
              x={r * 0.18}
              y={-r * 0.14}
              width={r * 0.2}
              height={r * 0.4}
              rx={r * 0.1}
            />
          </g>
        )}
        {sleepy && (
          <text x={r * 0.9} y={-r * 0.9} className="lock-twin-z" fill={eye}>
            z
          </text>
        )}
      </g>
    </g>
  );
}

/** Spin sits on the fields — blue on account, pink on password — chained over the button. */
function SpinScene({ g, p }: { g: Geometry; p: number }) {
  const r = Math.min(24, g.fields.h * 0.22);
  const right = g.fields.x + g.fields.w - r - 10;
  const blue = { x: right, y: g.fields.y + g.fields.h * 0.28 };
  const pink = { x: right - r * 2.6, y: g.fields.y + g.fields.h * 0.78 };
  const bx = g.button.x + g.button.w / 2;
  const by = g.button.y + g.button.h / 2;
  const sleepy = p > 0.75;
  return (
    <>
      <path
        className="lock-spin-chain"
        d={`M${blue.x} ${blue.y}Q${g.button.x + g.button.w + 10} ${by} ${bx} ${by}Q${g.button.x - 10} ${by} ${pink.x} ${pink.y}`}
      />
      <g transform={`translate(${bx} ${by})`}>
        <circle r="13" className="lock-spin-knot" />
        <path d="M-5-2v-3a5 5 0 0 1 10 0v3" className="lock-spin-shackle" />
        <rect
          x="-7"
          y="-2"
          width="14"
          height="10"
          rx="2.5"
          className="lock-spin-body"
        />
      </g>
      <Twin
        cx={blue.x}
        cy={blue.y}
        r={r}
        tint="#dceaff"
        eye="#8fe9ff"
        up
        sleepy={sleepy}
      />
      <Twin
        cx={pink.x}
        cy={pink.y}
        r={r}
        tint="#ffe1ef"
        eye="#ffb3d6"
        up={false}
        sleepy={sleepy}
      />
    </>
  );
}

/**
 * Enti curls up asleep on the sign-in button and entangles the account and
 * password fields with two of its ribbons. The ribbons loosen as time passes
 * and Enti wakes up just before the cool-down ends.
 */
function EntiScene({ g, p }: { g: Geometry; p: number }) {
  const size = Math.min(130, Math.max(84, g.button.w * 0.36));
  const ax = g.button.x + g.button.w / 2;
  const ay = g.button.y + g.button.h * 0.55;
  const loose = 1 - 0.6 * p;
  const sway = 4 + 18 * p;
  const wide = Math.max(12, (g.each[0]?.h ?? 40) * 0.32);
  const band = (pts: Pt[], w = wide) =>
    strip(
      sampleCurve(pts, 24),
      (t) => 2.5 + (w - 2.5) * Math.sin(Math.PI * t) ** 0.8,
    );
  const ribbons = g.each.flatMap((f, i) => {
    const side = i % 2 ? -1 : 1;
    const cx = f.x + f.w / 2;
    const cy = f.y + f.h * 0.62;
    // a ribbon wraps the field diagonally twice, crossing at its centre…
    const wrapA = band([
      [f.x - 4, cy - f.h * 0.3],
      [f.x + f.w * 0.3, cy + sway * 0.4],
      [f.x + f.w * 0.7, cy - sway * 0.4],
      [f.x + f.w + 4, cy + f.h * 0.3],
    ]);
    const wrapB = band([
      [f.x - 4, cy + f.h * 0.3],
      [f.x + f.w * 0.3, cy - sway * 0.4],
      [f.x + f.w * 0.7, cy + sway * 0.4],
      [f.x + f.w + 4, cy - f.h * 0.3],
    ]);
    // …and is fed from Enti on the button
    const lead = band(
      [
        [ax + side * 10, ay - size * 0.3],
        [ax + side * (g.fields.w * 0.32), ay - size * 0.4 + sway],
        [cx + side * (f.w * 0.3), cy + f.h * 0.5],
        [cx + side * (f.w * 0.42), cy + f.h * 0.12],
      ],
      wide * 0.8,
    );
    return [lead, wrapA, wrapB];
  });
  const awake = p > 0.9;
  return (
    <g className="lock-enti">
      <g style={{ opacity: loose }}>
        {ribbons.map((seg) => (
          <g key={seg.spine}>
            <path d={seg.shape} className="lock-enti-band" />
            <path d={seg.spine} className="lock-enti-shine" />
          </g>
        ))}
      </g>
      <g className={awake ? "lock-enti-awake" : "lock-enti-asleep"}>
        <Actor
          Art={artwork.enti}
          className="lock-enti-actor"
          x={ax - size / 2}
          y={ay - size * 0.78}
          size={size}
        />
      </g>
      {!awake && (
        <text className="lock-enti-z" x={ax + size * 0.36} y={ay - size * 0.72}>
          z
          <tspan dx="2" dy="-6">
            z
          </tspan>
        </text>
      )}
    </g>
  );
}

const scenes: Record<
  CompanionId,
  (props: { g: Geometry; p: number }) => ReactNode
> = {
  qubi: QubiScene,
  pola: PolaScene,
  spin: SpinScene,
  enti: EntiScene,
};

export function LockScene({
  id,
  progress,
  countdown,
  releasing = false,
}: {
  id: CompanionId;
  progress: number;
  countdown: string;
  releasing?: boolean;
}) {
  const { locale } = useI18n();
  const { host, geo } = useGeometry();
  const Scene = scenes[id];
  const p = Math.min(1, Math.max(0, progress));
  const bubble = geo && {
    left:
      id === "enti"
        ? geo.button.x + geo.button.w / 2 + 40
        : geo.fields.x + geo.fields.w - 182,
    top:
      id === "qubi"
        ? geo.button.y - 96
        : id === "spin"
          ? geo.fields.y - 46
          : id === "pola"
            ? geo.fields.y - 58
            : geo.button.y - 74,
  };
  return (
    <div
      ref={host}
      className="lock-scene"
      data-lock-scene={id}
      data-releasing={releasing || undefined}
      aria-hidden="true"
    >
      {geo && (
        <>
          <svg
            className="lock-scene__art"
            width={geo.w}
            height={geo.h}
            viewBox={`0 0 ${geo.w} ${geo.h}`}
            overflow="visible"
          >
            <Scene g={geo} p={p} />
          </svg>
          {bubble && (
            <p
              className="lock-bubble"
              style={{ left: Math.max(8, bubble.left), top: bubble.top }}
            >
              <span>
                {locale === "zh-TW" ? "冷靜一下～" : "Take a breather~"}
              </span>
              <time>{countdown}</time>
            </p>
          )}
        </>
      )}
    </div>
  );
}
