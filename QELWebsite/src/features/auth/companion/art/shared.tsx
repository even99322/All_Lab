import type { ReactNode } from "react";

export interface ArtworkProps {
  layer: "back" | "front";
}

export function Artwork({ children }: { children: ReactNode }) {
  return (
    <svg
      className="companion-art"
      viewBox="0 0 200 200"
      xmlns="http://www.w3.org/2000/svg"
      focusable="false"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

/** Soft bloom used for glowing eyes, orbs and rings (Oryvelqa sheet). */
export function Glow({ id, blur = 2.4 }: { id: string; blur?: number }) {
  return (
    <filter id={id} x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation={blur} result="b" />
      <feMerge>
        <feMergeNode in="b" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  );
}

/**
 * Face set shared by every companion. CSS picks one of: open eyes (default,
 * follows the pointer), closed (waiting), happy arcs (success) and wide
 * worried eyes (failure). Peeking keeps the open eyes.
 */
export function Eyes({
  color = "#dcf6ff",
  core = "#ffffff",
  x = 99,
  y = 108,
  span = 34,
  size = 1,
  mouth = "smile",
  glow,
  expression = "open",
}: {
  color?: string;
  core?: string;
  x?: number;
  y?: number;
  span?: number;
  size?: number;
  mouth?: "smile" | "cat" | "none";
  glow?: string;
  expression?: "open" | "smiling" | "calm";
}) {
  const rx = 5 * size;
  const ry = 6.6 * size;
  const h = span / 2;
  return (
    <g
      transform={`translate(${x} ${y})`}
      fill={color}
      stroke={color}
      filter={glow ? `url(#${glow})` : undefined}
    >
      <g className="companion-gaze">
        <g className="companion-eyes">
          {[-h, h].map((cx) => (
            <g key={cx} stroke="none">
              {expression === "open" ? (
                <ellipse cx={cx} cy="0" rx={rx * 0.8} ry={ry} fill={core} />
              ) : (
                <path
                  className="companion-rest-eye"
                  fill="none"
                  stroke={color}
                  strokeLinecap="round"
                  strokeWidth={expression === "calm" ? 2.5 : rx * 0.75}
                  d={
                    expression === "calm"
                      ? `M${cx - rx} 1h${rx * 2}`
                      : `M${cx - rx * 1.22} 4q${rx} ${-ry * 2} ${rx * 2.44} -1`
                  }
                />
              )}
              {expression !== "open" && (
                <ellipse
                  className="companion-alert-eye"
                  cx={cx}
                  cy="0"
                  rx={rx * 0.75}
                  ry={ry}
                />
              )}
            </g>
          ))}
        </g>
      </g>
      <g
        className="companion-closed"
        fill="none"
        strokeWidth={2.2 * Math.max(1, size * 0.9)}
        strokeLinecap="round"
      >
        <path
          d={`M${-h - rx} 0q${rx} ${rx * 0.7} ${rx * 2} 0M${h - rx} 0q${rx} ${rx * 0.7} ${rx * 2} 0`}
        />
      </g>
      <g
        className="companion-happy"
        fill="none"
        strokeWidth={2.6 * Math.max(1, size * 0.95)}
        strokeLinecap="round"
      >
        <path
          d={`M${-h - rx * 1.1} 2q${rx * 1.1} ${-rx * 1.7} ${rx * 2.2} 0M${h - rx * 1.1} 2q${rx * 1.1} ${-rx * 1.7} ${rx * 2.2} 0`}
        />
      </g>
      <g className="companion-worried" stroke="none">
        <ellipse cx={-h} cy="1" rx={rx * 0.78} ry={ry * 0.78} />
        <ellipse cx={h} cy="1" rx={rx * 0.78} ry={ry * 0.78} />
        <path
          d={`M${-h - 6} ${-ry - 1}l10 -3.4M${h + 6} ${-ry - 1}l-10 -3.4`}
          stroke={color}
          strokeWidth="1.8"
          strokeLinecap="round"
          fill="none"
        />
      </g>
      {mouth === "smile" && (
        <path
          className="companion-mouth"
          d={`M-5 ${ry + 4}q5 4.4 10 0`}
          fill="none"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      )}
      {mouth === "cat" && (
        <path
          className="companion-mouth"
          d={`M-6 ${ry + 3.5}q3 3.4 6 0q3 3.4 6 0`}
          fill="none"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </g>
  );
}

export function Star({
  x,
  y,
  color,
  r = 8,
}: {
  x: number;
  y: number;
  color: string;
  r?: number;
}) {
  return (
    <path
      d="M0-8Q1.4-1.4 8 0Q1.4 1.4 0 8Q-1.4 1.4-8 0Q-1.4-1.4 0-8Z"
      transform={`translate(${x} ${y}) scale(${r / 8})`}
      fill={color}
    />
  );
}

/** Small state marks drawn beside the head: focus lines, "?" and sparkles. */
export function Marks({
  x,
  y,
  color,
  accent,
}: {
  x: number;
  y: number;
  color: string;
  accent: string;
}) {
  return (
    <g transform={`translate(${x} ${y})`} strokeLinecap="round">
      <g className="companion-mark mark-focus" stroke={color} strokeWidth="2.6">
        <path d="M0 4l5-9M9 9l8-7M12 19l9-2" fill="none" />
      </g>
      <g className="companion-mark mark-question" fill="none" stroke={color}>
        <path d="M2-6c0-7 6-10 11-9s8 6 6 10c-2 4-8 5-8 11" strokeWidth="3.4" />
        <circle cx="11" cy="15" r="2.2" fill={color} stroke="none" />
      </g>
      <g className="companion-mark mark-joy">
        <Star x={4} y={-2} r={6.5} color={accent} />
        <Star x={17} y={12} r={4} color={color} />
        <circle cx="-6" cy="12" r="1.8" fill={accent} />
      </g>
    </g>
  );
}
