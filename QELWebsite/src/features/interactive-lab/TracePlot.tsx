import {
  useEffect,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import {
  plotBox,
  compactPlotBox,
  polarCoordinates,
  traceColor,
  type DisplayPoint,
  type Scales,
  type Series,
} from "./traceData";

const compactSnapshot = () =>
  typeof window.matchMedia === "function" &&
  window.matchMedia("(max-width: 600px)").matches;
function subscribeCompact(change: () => void) {
  if (typeof window.matchMedia !== "function") return () => {};
  const query = window.matchMedia("(max-width: 600px)");
  query.addEventListener("change", change);
  return () => query.removeEventListener("change", change);
}

type Props = {
  fit?: boolean;
  series: Series[];
  scales: Scales;
  activeId: number;
  start: number;
  stop: number;
  marker: number;
  progress: number;
  onMarker: (frequency: number) => void;
};
export function TracePlot({
  fit = false,
  series,
  scales,
  activeId,
  start,
  stop,
  marker,
  progress,
  onMarker,
}: Props) {
  const { t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const colorFor = (id: number) =>
    traceColor(id, resolvedAppearance === "light");
  const clipId = useId().replaceAll(":", "");
  const compact = useSyncExternalStore(
    subscribeCompact,
    compactSnapshot,
    () => false,
  );
  const svgRef = useRef<SVGSVGElement>(null);
  const [viewport, setViewport] = useState({ width: 600, height: 260 });
  useEffect(() => {
    if (!fit || !svgRef.current || typeof ResizeObserver === "undefined")
      return;
    const observer = new ResizeObserver(([entry]) => {
      if (
        !entry ||
        entry.contentRect.width <= 0 ||
        entry.contentRect.height <= 0
      )
        return;
      setViewport({
        width: entry.contentRect.width,
        height: entry.contentRect.height,
      });
    });
    observer.observe(svgRef.current);
    return () => observer.disconnect();
  }, [fit]);
  const visibleFormats = new Set(
    series
      .filter((s) => s.visible && s.format !== "polar")
      .map((s) => s.format),
  ).size;
  const narrow = fit && viewport.width < 420;
  const right =
    !narrow && visibleFormats > 1 ? (visibleFormats - 1) * 65 + 12 : 18;
  const box = fit
    ? {
        width: viewport.width,
        height: viewport.height,
        left: 44,
        top: 26,
        plotWidth: Math.max(30, viewport.width - 44 - right),
        plotHeight: Math.max(25, viewport.height - 50),
      }
    : compact
      ? compactPlotBox
      : plotBox;
  const { width, height, left, top, plotWidth, plotHeight } = box;
  const visible = series.filter((s) => s.visible);
  const active = visible.find((s) => s.id === activeId) ?? visible[0];
  const cartesianFormats = [
    ...new Set(
      visible.filter((s) => s.format !== "polar").map((s) => s.format),
    ),
  ].sort(
    (a, b) =>
      ["db", "phase", "unwrap"].indexOf(a) -
      ["db", "phase", "unwrap"].indexOf(b),
  );
  const hasPolar = visible.some((s) => s.format === "polar");
  const polarRadius = scales.polar.max;
  const polarBox = {
    ...box,
    plotHeight: Math.min(box.plotHeight, box.plotWidth),
    top:
      box.top + (box.plotHeight - Math.min(box.plotHeight, box.plotWidth)) / 2,
  };
  const origin = polarCoordinates(0, 0, polarRadius, polarBox);
  const axisFormats = narrow
    ? [
        active?.format === "polar"
          ? cartesianFormats[0]
          : (active?.format ?? cartesianFormats[0]),
      ].filter((f) => f !== undefined)
    : cartesianFormats;
  const x = (f: number) => left + ((f - start) / (stop - start)) * plotWidth;
  const coordinate = (point: DisplayPoint, trace: Series) =>
    trace.format === "polar"
      ? polarCoordinates(point.re, point.im, polarRadius, polarBox)
      : {
          x: x(point.frequency),
          y:
            top +
            ((scales[trace.format].max - point.value) /
              (scales[trace.format].max - scales[trace.format].min)) *
              plotHeight,
        };
  const inWindow = (point: DisplayPoint) =>
    point.frequency >= start && point.frequency <= stop;
  const path = (trace: Series) => {
    let previous: DisplayPoint | null = null;
    return trace.points
      .filter(inWindow)
      .map((point) => {
        if (
          !Number.isFinite(point.value) ||
          !Number.isFinite(point.re) ||
          !Number.isFinite(point.im)
        ) {
          previous = null;
          return "";
        }
        const position = coordinate(point, trace);
        const command =
          !previous ||
          (trace.format === "phase" &&
            Math.abs(point.phase - previous.phase) > 180)
            ? "M"
            : "L";
        previous = point;
        return `${command}${position.x.toFixed(2)} ${position.y.toFixed(2)}`;
      })
      .join(" ");
  };
  const markerPoint = active?.points
    .filter(inWindow)
    .reduce<DisplayPoint | undefined>(
      (nearest, point) =>
        !nearest ||
        Math.abs(point.frequency - marker) <
          Math.abs(nearest.frequency - marker)
          ? point
          : nearest,
      undefined,
    );
  const markerPosition =
    markerPoint && active ? coordinate(markerPoint, active) : null;
  return (
    <div
      className={`il-plot il-plot--overlay${fit ? " il-plot--fitted" : ""}${compact ? " il-plot--compact" : ""}`}
      data-trace-count={series.length}
      data-visible-trace-count={visible.length}
      data-format-count={new Set(visible.map((s) => s.format)).size}
      data-range-db={`${scales.db.min},${scales.db.max}`}
      data-range-unwrap={`${scales.unwrap.min},${scales.unwrap.max}`}
      data-polar-origin-x={origin.x}
      data-polar-origin-y={origin.y}
      data-polar-radius={polarRadius}
    >
      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`S21 · ${t("lab.overlay")}`}
        onPointerDown={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          const sx = ((event.clientX - rect.left) / rect.width) * width,
            sy = ((event.clientY - rect.top) / rect.height) * height;
          if (active?.format === "polar") {
            const nearest = active.points
              .filter(inWindow)
              .reduce<DisplayPoint | undefined>((best, p) => {
                const q = coordinate(p, active),
                  b = best ? coordinate(best, active) : null;
                return !b ||
                  Math.hypot(q.x - sx, q.y - sy) <
                    Math.hypot(b.x - sx, b.y - sy)
                  ? p
                  : best;
              }, undefined);
            if (nearest) onMarker(nearest.frequency);
          } else
            onMarker(
              start +
                Math.max(0, Math.min(1, (sx - left) / plotWidth)) *
                  (stop - start),
            );
        }}
      >
        <defs>
          <clipPath id={clipId}>
            <rect x={left} y={top} width={plotWidth} height={plotHeight} />
          </clipPath>
        </defs>
        {cartesianFormats.length > 0 &&
          Array.from({ length: 6 }, (_, i) => (
            <g key={`grid-${i}`}>
              <line
                x1={left}
                y1={top + (i * plotHeight) / 5}
                x2={left + plotWidth}
                y2={top + (i * plotHeight) / 5}
              />
              <line
                x1={left + (i * plotWidth) / 5}
                y1={top}
                x2={left + (i * plotWidth) / 5}
                y2={top + plotHeight}
              />
              {cartesianFormats.length > 0 &&
                (!fit || box.plotWidth > 260 || i === 0 || i === 5) && (
                  <text
                    x={left + (i * plotWidth) / 5}
                    y={top + plotHeight + 25}
                    textAnchor="middle"
                  >
                    {(start + (i * (stop - start)) / 5).toFixed(4)}
                  </text>
                )}
            </g>
          ))}
        {axisFormats.map((format, axis) => {
          const scale = scales[format],
            color = colorFor(visible.find((s) => s.format === format)!.id);
          const axisX =
            axis === 0 ? left - 12 : left + plotWidth + 20 + (axis - 1) * 76;
          return (
            <g
              key={format}
              className="il-format-axis"
              data-axis-format={format}
            >
              <text
                x={axisX}
                y={22}
                textAnchor={axis === 0 ? "end" : "start"}
                style={{ fill: color }}
              >
                {format === "db"
                  ? "dB"
                  : format === "phase"
                    ? "Phase / °"
                    : "Unwrap / °"}
              </text>
              {Array.from({ length: 6 }, (_, i) => (
                <text
                  key={i}
                  x={axisX}
                  y={top + (i * plotHeight) / 5 + 4}
                  textAnchor={axis === 0 ? "end" : "start"}
                  style={{ fill: color }}
                >
                  {(scale.max - (i * (scale.max - scale.min)) / 5).toFixed(
                    Math.abs(scale.max - scale.min) < 10 ? 1 : 0,
                  )}
                </text>
              ))}
            </g>
          );
        })}
        {hasPolar && (
          <g className="il-polar-grid" data-polar-grid="true">
            {[0.25, 0.5, 0.75, 1].map((r) => (
              <circle
                key={r}
                cx={origin.x}
                cy={origin.y}
                r={(polarBox.plotHeight / 2) * r}
              />
            ))}
            <line
              x1={origin.x - polarBox.plotHeight / 2}
              y1={origin.y}
              x2={origin.x + polarBox.plotHeight / 2}
              y2={origin.y}
            />
            <line
              x1={origin.x}
              y1={origin.y - polarBox.plotHeight / 2}
              x2={origin.x}
              y2={origin.y + polarBox.plotHeight / 2}
            />
            <circle
              cx={origin.x}
              cy={origin.y}
              r="2"
              className="il-polar-zero"
            />
            <text x={origin.x + 6} y={origin.y + 14}>
              (0, 0)
            </text>
            <text x={origin.x + polarBox.plotHeight / 2 + 6} y={origin.y - 5}>
              Re
            </text>
            <text x={origin.x + 5} y={origin.y - polarBox.plotHeight / 2 + 12}>
              Im
            </text>
            <text
              x={origin.x + polarBox.plotHeight / 2 - 4}
              y={origin.y + 16}
              textAnchor="end"
            >
              {polarRadius.toFixed(3)}
            </text>
            <text x={origin.x - polarBox.plotHeight / 2 + 4} y={origin.y + 16}>
              −{polarRadius.toFixed(3)}
            </text>
          </g>
        )}
        <g clipPath={`url(#${clipId})`}>
          {visible.map((trace) => {
            const sweep =
              trace.source === "live" && progress < 1
                ? {
                    ...trace,
                    points: trace.points.filter(
                      (p) => p.frequency <= start + (stop - start) * progress,
                    ),
                  }
                : trace;
            return (
              <path
                key={trace.id}
                d={path(sweep)}
                className={`il-trace${trace.source !== "live" ? " il-trace--memory" : ""}`}
                style={{ stroke: colorFor(trace.id) }}
                data-series-id={trace.id}
                data-series-format={trace.format}
                data-series-source={trace.source}
              />
            );
          })}
          {markerPosition && active && (
            <g className="il-marker" style={{ color: colorFor(active.id) }}>
              {active.format !== "polar" && (
                <line
                  x1={markerPosition.x}
                  y1={top}
                  x2={markerPosition.x}
                  y2={top + plotHeight}
                />
              )}
              <circle
                cx={markerPosition.x}
                cy={markerPosition.y}
                r="4"
                style={{ stroke: colorFor(active.id) }}
              />
            </g>
          )}
        </g>
        {!visible.length && (
          <text x={origin.x} y={origin.y} textAnchor="middle">
            {t("lab.noVisibleTraces")}
          </text>
        )}
      </svg>
      <div className="il-plot__footer">
        <span>{hasPolar ? "Polar · Re / Im · (0, 0)" : "S21"}</span>
        <span>
          {cartesianFormats.length ? "Frequency / GHz" : "Complex plane"}
        </span>
      </div>
    </div>
  );
}
