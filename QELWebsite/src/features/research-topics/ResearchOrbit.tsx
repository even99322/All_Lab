import { useEffect, useRef } from "react";
import type { ResearchTopic } from "./content";
import { researchIndexIntros } from "./indexPresentation";

type Locale = "en" | "zh-TW";

const RX = 270,
  RY = 92;
/** Where the chosen topic is brought to: front, right of the sphere, next to the fixed card. */
const FRONT = 0.45;
const STEP = (Math.PI * 2) / 6;

/** Shortest signed angle from a to b. */
function towards(a: number, b: number) {
  return Math.atan2(Math.sin(b - a), Math.cos(b - a));
}

/**
 * Decorative orbit: six research topics circle one YIG sphere. The chips beside it are the
 * accessible controls; this drawing mirrors them (hover/tap a node = hover/tap its chip).
 */
export function ResearchOrbit({
  topics,
  locale,
  active,
  onActive,
  onOpen,
  onPointerKind,
}: {
  topics: readonly ResearchTopic[];
  locale: Locale;
  active: number | null;
  onActive: (index: number | null) => void;
  onOpen: (topic: ResearchTopic) => void;
  onPointerKind: (kind: string) => void;
}) {
  const zh = locale === "zh-TW";
  const root = useRef<HTMLDivElement>(null);
  const back = useRef<(SVGGElement | null)[]>([]);
  const front = useRef<(SVGGElement | null)[]>([]);
  const arrow = useRef<SVGPathElement>(null);
  const head = useRef<SVGPathElement>(null);
  const activeRef = useRef(active);
  useEffect(() => {
    activeRef.current = active;
  }, [active]);
  /** Pointer is over the drawing: the orbit holds still so nodes stay under the cursor. */
  const hovering = useRef(false);
  /** Topic chosen on the orbit itself: it is enlarged where it is, not moved away. */
  const pickedHere = useRef<number | null>(null);
  const intent = useRef(0);
  useEffect(() => () => window.clearTimeout(intent.current), []);

  useEffect(() => {
    const host = root.current;
    if (!host || typeof window.matchMedia !== "function") return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let phase = 0,
      frame = 0,
      last = 0,
      visible = true;
    const place = (now: number) => {
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
      last = now;
      const chosen = activeRef.current;
      if (chosen !== null && pickedHere.current !== chosen) {
        // chosen from a chip: bring it calmly to the front, next to the card
        const delta = towards(phase, FRONT - chosen * STEP);
        phase = reduced.matches
          ? phase + delta
          : phase + delta * Math.min(1, dt * 2.5);
      } else if (chosen === null && !hovering.current && !reduced.matches)
        phase += dt * 0.12;
      topics.forEach((_, i) => {
        const a = phase + i * STEP,
          depth = Math.sin(a),
          x = Math.cos(a) * RX,
          y = depth * RY;
        const lift = chosen === i ? 1.45 : chosen === null ? 1 : 0.85;
        const scale = (0.82 + (0.22 * (depth + 1)) / 2) * lift;
        const opacity =
          chosen === null
            ? 0.45 + (0.55 * (depth + 1)) / 2
            : chosen === i
              ? 1
              : 0.28;
        for (const [list, show] of [
          [back.current, depth < 0],
          [front.current, depth >= 0],
        ] as const) {
          const node = list[i];
          if (!node) continue;
          node.setAttribute(
            "transform",
            `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${scale.toFixed(3)})`,
          );
          node.style.opacity = opacity.toFixed(2);
          node.style.display = show ? "" : "none";
        }
      });
      // one magnetisation vector precessing on a cone about the bias field (uniform Kittel mode)
      const t = reduced.matches ? 0.6 : now / 1000,
        tipX = Math.cos(t * 2) * 26,
        tipY = -44 + Math.sin(t * 2) * 8;
      const len = Math.hypot(tipX, tipY - 26),
        ux = tipX / len,
        uy = (tipY - 26) / len;
      const hx = tipX - ux * 10,
        hy = tipY - uy * 10;
      arrow.current?.setAttribute(
        "d",
        `M0 26 L${tipX.toFixed(1)} ${tipY.toFixed(1)}`,
      );
      head.current?.setAttribute(
        "d",
        `M${(hx - uy * 6).toFixed(1)} ${(hy + ux * 6).toFixed(1)} L${tipX.toFixed(1)} ${tipY.toFixed(1)} L${(hx + uy * 6).toFixed(1)} ${(hy - ux * 6).toFixed(1)}`,
      );
    };
    const loop = (now: number) => {
      frame = 0;
      place(now);
      if (visible && !document.hidden && !reduced.matches)
        frame = requestAnimationFrame(loop);
    };
    const kick = () => {
      if (!frame) frame = requestAnimationFrame(loop);
    };
    const io =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver(([entry]) => {
            visible = entry?.isIntersecting ?? true;
            last = 0;
            if (visible) kick();
          });
    io?.observe(host);
    const onVisibility = () => {
      last = 0;
      kick();
    };
    document.addEventListener("visibilitychange", onVisibility);
    host.addEventListener("qel-orbit-update", kick);
    place(performance.now());
    kick();
    return () => {
      cancelAnimationFrame(frame);
      io?.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      host.removeEventListener("qel-orbit-update", kick);
    };
  }, [topics]);

  // with reduced motion there is no running loop: redraw once when the choice changes
  useEffect(() => {
    if (active === null) pickedHere.current = null;
    root.current?.dispatchEvent(new Event("qel-orbit-update"));
  }, [active]);

  const topic = active === null ? null : topics[active];
  const node = (i: number, layer: "back" | "front") => {
    const t = topics[i]!;
    return (
      <g
        key={`${layer}-${t.id}`}
        ref={(el) => {
          (layer === "back" ? back : front).current[i] = el;
        }}
        className={"research-orbit__node" + (active === i ? " is-active" : "")}
        onPointerEnter={(e) => {
          onPointerKind(e.pointerType);
          if (e.pointerType !== "mouse") return;
          // a short hover intent, so sweeping across the orbit does not flip the card
          window.clearTimeout(intent.current);
          intent.current = window.setTimeout(() => {
            pickedHere.current = i;
            onActive(i);
          }, 120);
        }}
        onPointerLeave={(e) => {
          if (e.pointerType !== "mouse") return;
          window.clearTimeout(intent.current);
          onActive(null);
        }}
        onPointerDown={(e) => onPointerKind(e.pointerType)}
        onClick={() => {
          window.clearTimeout(intent.current);
          pickedHere.current = i;
          onOpen(t);
        }}
      >
        <circle className="research-orbit__hit" r="34" />
        <circle className="research-orbit__dot" r="7" />
        <text className="research-orbit__name" textAnchor="middle" y="-17">
          {t[locale].name}
        </text>
        <text className="research-orbit__alt" textAnchor="middle" y="26">
          {zh ? t.en.name : t["zh-TW"].name}
        </text>
      </g>
    );
  };

  return (
    <div
      className="research-orbit"
      ref={root}
      onPointerEnter={(e) => {
        if (e.pointerType === "mouse") hovering.current = true;
      }}
      onPointerLeave={(e) => {
        if (e.pointerType !== "mouse") return;
        hovering.current = false;
      }}
    >
      <svg
        viewBox="-330 -200 660 420"
        className="research-orbit__svg"
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <radialGradient id="research-orbit-yig" cx="38%" cy="32%" r="75%">
            <stop offset="0" stopColor="#3b5266" />
            <stop offset=".55" stopColor="#16222e" />
            <stop offset="1" stopColor="#070c12" />
          </radialGradient>
          <radialGradient id="research-orbit-halo" r="50%">
            <stop offset="0" className="research-orbit__halo-in" />
            <stop offset="1" className="research-orbit__halo-out" />
          </radialGradient>
        </defs>
        <circle r="210" fill="url(#research-orbit-halo)" />
        <ellipse
          rx={RX}
          ry={RY}
          className="research-orbit__ring"
          fill="none"
          strokeDasharray="2 6"
        />
        <g>{topics.map((_, i) => node(i, "back"))}</g>
        <circle
          r="86"
          fill="url(#research-orbit-yig)"
          className="research-orbit__sphere"
        />
        <ellipse
          cy="-44"
          rx="26"
          ry="8"
          fill="none"
          className="research-orbit__cone"
          strokeDasharray="2 4"
        />
        <line
          x1="0"
          y1="40"
          x2="0"
          y2="-62"
          className="research-orbit__axis"
          strokeDasharray="3 4"
        />
        <g className="research-orbit__moment" fill="none" strokeLinecap="round">
          <path ref={arrow} />
          <path ref={head} />
        </g>
        <ellipse
          cx="-26"
          cy="-34"
          rx="22"
          ry="12"
          fill="#ffffff"
          opacity=".1"
          transform="rotate(-30 -26 -34)"
        />
        <text className="research-orbit__label" textAnchor="middle" y="72">
          YIG
        </text>
        <g>{topics.map((_, i) => node(i, "front"))}</g>
      </svg>
      <div
        className={"research-orbit__card" + (topic ? " is-open" : "")}
        aria-live="polite"
        onPointerEnter={(e) => {
          if (e.pointerType === "mouse" && active !== null) onActive(active);
        }}
        onPointerLeave={(e) => {
          if (e.pointerType === "mouse") onActive(null);
        }}
      >
        {topic && active !== null && (
          <>
            <span className="research-orbit__card-index">
              {String(active + 1).padStart(2, "0")}
            </span>
            <h2 className="research-orbit__card-title">
              {topic[locale].name}
              <small>{zh ? topic.en.name : topic["zh-TW"].name}</small>
            </h2>
            <p>{researchIndexIntros[topic.id][locale]}</p>
            <p className="research-orbit__card-formula">{topic.formula}</p>
            <button type="button" onClick={() => onOpen(topic)}>
              {zh
                ? `開啟概念筆記：${topic[locale].name}`
                : `Open concept notes: ${topic[locale].name}`}
              <span aria-hidden="true"> →</span>
            </button>
          </>
        )}
      </div>
    </div>
  );
}
