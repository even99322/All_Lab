import { useId, useState } from "react";
import { useCompactPhysics } from "./responsive";
import { useTheme } from "../../theme/useTheme";
import { traceColor } from "../interactive-lab/traceData";
import { formatTick } from "./plotFormat";
import "./physics.css";
export type Point = { x: number; y: number };
export type Curve = {
  id: string;
  label: string;
  points: Point[];
  color: number;
  dashed?: boolean;
};
type Props = {
  title: string;
  curves: Curve[];
  xMin: number;
  xMax: number;
  yMin: number;
  yMax: number;
  xLabel: string;
  yLabel: string;
  cursor?: number;
  onInspect?: (x: number) => void;
  formatX?: (value: number) => string;
};
export function ScientificPlot({
  title,
  curves,
  xMin,
  xMax,
  yMin,
  yMax,
  xLabel,
  yLabel,
  cursor,
  onInspect,
  formatX = (value) => value.toFixed(2),
}: Props) {
  const id = useId().replaceAll(":", "");
  const { resolvedAppearance } = useTheme();
  const [hover, setHover] = useState<number | null>(null);
  const compact = useCompactPhysics();
  const width = compact ? 360 : 728;
  const ticks = compact ? 4 : 6;
  const left = compact ? 42 : 58,
    top = 26,
    w = width - left - 28,
    h = 280,
    height = 365;
  const x = (v: number) => left + ((v - xMin) / (xMax - xMin)) * w,
    y = (v: number) => top + ((yMax - v) / (yMax - yMin)) * h;
  const at = hover ?? cursor;
  const first = curves[0]?.points;
  const nearest =
    at === undefined || !first?.length
      ? undefined
      : first.reduce(
          (a, p) => (Math.abs(p.x - at) < Math.abs(a.x - at) ? p : a),
          first[0]!,
        );
  const inspect = (event: React.PointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const value = Math.max(
      xMin,
      Math.min(
        xMax,
        xMin +
          ((((event.clientX - rect.left) / rect.width) * width - left) / w) *
            (xMax - xMin),
      ),
    );
    setHover(value);
    onInspect?.(value);
  };
  return (
    <div className="phy-chart" data-chart={title}>
      <div className="phy-chart-legend">
        {curves.map((curve) => (
          <span key={curve.id}>
            <i
              style={{
                background: traceColor(
                  curve.color,
                  resolvedAppearance === "light",
                ),
              }}
            />
            {curve.label}
          </span>
        ))}
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={title}
        onPointerMove={inspect}
        onPointerDown={inspect}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <clipPath id={id}>
            <rect x={left} y={top} width={w} height={h} />
          </clipPath>
        </defs>
        {Array.from({ length: ticks }, (_, i) => (
          <g key={i}>
            <line
              x1={left}
              y1={top + (h * i) / (ticks - 1)}
              x2={left + w}
              y2={top + (h * i) / (ticks - 1)}
            />
            <text
              x={left - 12}
              y={top + (h * i) / (ticks - 1) + 4}
              textAnchor="end"
            >
              {formatTick(
                yMax - ((yMax - yMin) * i) / (ticks - 1),
                (yMax - yMin) / (ticks - 1),
              )}
            </text>
            <line
              x1={left + (w * i) / (ticks - 1)}
              y1={top}
              x2={left + (w * i) / (ticks - 1)}
              y2={top + h}
            />
            <text
              x={left + (w * i) / (ticks - 1)}
              y={top + h + 26}
              textAnchor="middle"
            >
              {formatX(xMin + ((xMax - xMin) * i) / (ticks - 1))}
            </text>
          </g>
        ))}
        <g clipPath={`url(#${id})`}>
          {curves.map((curve) => (
            <path
              key={curve.id}
              data-curve={curve.id}
              d={curve.points
                .map(
                  (p, i) =>
                    `${i ? "L" : "M"}${x(p.x).toFixed(3)} ${y(p.y).toFixed(3)}`,
                )
                .join(" ")}
              style={{
                stroke: traceColor(curve.color, resolvedAppearance === "light"),
                strokeDasharray: curve.dashed ? "6 4" : undefined,
              }}
            />
          ))}
          {cursor !== undefined && (
            <line
              className="phy-cursor"
              x1={x(cursor)}
              y1={top}
              x2={x(cursor)}
              y2={top + h}
            />
          )}
          {hover !== null && (
            <line
              className="phy-hover"
              x1={x(hover)}
              y1={top}
              x2={x(hover)}
              y2={top + h}
            />
          )}
        </g>
        <text x={left} y={15}>
          {yLabel}
        </text>
        <text x={left + w} y={height - 12} textAnchor="end">
          {xLabel}
        </text>
      </svg>
      <div className="phy-inspect" aria-live="off">
        {nearest ? (
          <>
            <span>
              {formatX(nearest.x)} {xLabel.split("/").at(-1)?.trim()}
            </span>
            {curves.map((curve) => {
              const p = curve.points.reduce(
                (best, p) =>
                  Math.abs(p.x - nearest.x) < Math.abs(best.x - nearest.x)
                    ? p
                    : best,
                curve.points[0]!,
              );
              return (
                <span
                  key={curve.id}
                  style={{
                    color: traceColor(
                      curve.color,
                      resolvedAppearance === "light",
                    ),
                  }}
                >
                  {curve.label} {p.y.toFixed(3)}
                </span>
              );
            })}
          </>
        ) : (
          <span>—</span>
        )}
      </div>
    </div>
  );
}
