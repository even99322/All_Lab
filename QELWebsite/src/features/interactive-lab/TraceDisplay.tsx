import { GlassRange } from "../../components/controls/GlassRange";
import {
  useCallback,
  useMemo,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import {
  clamp,
  snapshot,
  type LabSettings,
  type SavedTrace,
  type TracePoint,
} from "./model";
import { TracePlot } from "./TracePlot";
import { LabViewport } from "./LabViewport";
import {
  autoScales,
  defaultScales,
  displayPoints,
  formats,
  traceColor,
  type TraceConfig,
  type TraceFormat,
} from "./traceData";

const MAX_TRACES = 8;
const initialTrace = (): TraceConfig => ({
  id: 1,
  format: "db",
  source: "live",
  visible: true,
});
type Props = {
  settings: LabSettings;
  points: TracePoint[];
  marker: number;
  progress: number;
  onMarker: (frequency: number) => void;
  actions: ReactNode;
};
export function TraceDisplay({
  settings,
  points,
  marker,
  progress,
  onMarker,
  actions,
}: Props) {
  const { t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const colorFor = (id: number) =>
    traceColor(id, resolvedAppearance === "light");
  const [state, setState] = useState(() => ({
    traces: [initialTrace()],
    activeId: 1,
    nextId: 2,
    memories: [] as SavedTrace[],
    scales: defaultScales(),
  }));
  const [enlarged, setEnlarged] = useState(false);
  const closeExpanded = useCallback(() => setEnlarged(false), []);
  const active = state.traces.find((trace) => trace.id === state.activeId);
  const series = useMemo(
    () =>
      state.traces.map((trace) => ({
        ...trace,
        points: displayPoints(
          trace.source === "live"
            ? points
            : (state.memories.find((m) => m.id === trace.source)?.points ?? []),
          trace.format,
        ),
      })),
    [state.traces, state.memories, points],
  );
  const activeSeries = series.find((trace) => trace.id === state.activeId);
  const markerPoint = activeSeries?.visible
    ? activeSeries.points
        .filter(
          (p) => p.frequency >= settings.start && p.frequency <= settings.stop,
        )
        .reduce<(typeof activeSeries.points)[number] | undefined>(
          (nearest, p) =>
            !nearest ||
            Math.abs(p.frequency - marker) <
              Math.abs(nearest.frequency - marker)
              ? p
              : nearest,
          undefined,
        )
    : undefined;
  const update = (change: Partial<TraceConfig>) =>
    setState((previous) => ({
      ...previous,
      traces: previous.traces.map((trace) =>
        trace.id === previous.activeId ? { ...trace, ...change } : trace,
      ),
    }));
  const add = () =>
    setState((previous) => {
      if (previous.traces.length >= MAX_TRACES) return previous;
      return {
        ...previous,
        traces: [
          ...previous.traces,
          {
            id: previous.nextId,
            format: formats[previous.traces.length % formats.length]!,
            source: "live",
            visible: true,
          },
        ],
        activeId: previous.nextId,
        nextId: previous.nextId + 1,
      };
    });
  const remove = () =>
    setState((previous) => {
      const traces = previous.traces.filter(
        (trace) => trace.id !== previous.activeId,
      );
      return { ...previous, traces, activeId: traces.at(-1)?.id ?? 0 };
    });
  const save = () =>
    setState((previous) => {
      const source: "A" | "B" = previous.memories.length === 0 ? "A" : "B";
      const memory: SavedTrace = {
        id: source,
        settings: snapshot(settings),
        points: points.map((p) => ({ ...p })),
      };
      const traces: TraceConfig[] = [
        ...previous.traces,
        {
          id: previous.nextId,
          format:
            previous.traces.find((trace) => trace.id === previous.activeId)
              ?.format ?? "db",
          source,
          visible: true,
        },
      ];
      return {
        ...previous,
        memories: [...previous.memories.filter((m) => m.id !== source), memory],
        traces,
        activeId: previous.nextId,
        nextId: previous.nextId + 1,
      };
    });
  const clear = () =>
    setState((previous) => {
      const live = previous.traces.filter((trace) => trace.source === "live");
      const traces = live.length
        ? live
        : [{ ...initialTrace(), id: previous.nextId }];
      return {
        ...previous,
        memories: [],
        traces,
        activeId: traces[0]!.id,
        nextId: live.length ? previous.nextId : previous.nextId + 1,
      };
    });
  const content = (
    <>
      <TracePlot
        fit
        series={series}
        scales={state.scales}
        activeId={state.activeId}
        start={settings.start}
        stop={settings.stop}
        marker={marker}
        onMarker={onMarker}
        progress={progress}
      />
      <div className="il-scale-key" aria-label={t("lab.traceScales")}>
        {[
          ...new Set(
            series
              .filter((trace) => trace.visible)
              .map((trace) => trace.format),
          ),
        ].map((format: TraceFormat) => (
          <span
            key={format}
            style={{
              color: colorFor(
                series.find(
                  (trace) => trace.visible && trace.format === format,
                )!.id,
              ),
            }}
          >
            {t(`lab.${format}`)} ·{" "}
            {format === "polar"
              ? `Re / Im ±${state.scales.polar.max.toFixed(3)}`
              : `${state.scales[format].min.toFixed(1)} → ${state.scales[format].max.toFixed(1)} ${format === "db" ? "dB" : "°"}`}
          </span>
        ))}
      </div>
      <div className="il-marker-control">
        <label htmlFor="lab-marker">
          <span>M1 · {active ? `Trc${active.id}` : "—"}</span>
          <output>
            {markerPoint
              ? `${markerPoint.frequency.toFixed(6)} GHz · ${active?.format === "polar" ? `Re ${markerPoint.re.toFixed(4)} · Im ${markerPoint.im.toFixed(4)}` : `${markerPoint.value.toFixed(2)} ${active?.format === "db" ? "dB" : "°"}`}`
              : "—"}
          </output>
        </label>
        <GlassRange
          id="lab-marker"
          aria-label={t("lab.marker")}

          min={settings.start}
          max={settings.stop}
          step={(settings.stop - settings.start) / (settings.points - 1)}
          value={clamp(marker, settings.start, settings.stop)}
          onChange={(event) => onMarker(Number(event.target.value))}
        />
      </div>
      <div className="il-response__actions">
        <button
          className="il-primary"
          onClick={() =>
            setState((previous) => ({
              ...previous,
              scales: autoScales(
                series,
                settings.start,
                settings.stop,
                previous.scales,
              ),
            }))
          }
        >
          <Icon name="reset" />
          Auto Scale
        </button>
        {actions}
        <button
          onClick={save}
          disabled={progress < 1 || state.traces.length >= MAX_TRACES}
        >
          <Icon name="folder" />
          {t("lab.save")}
        </button>
        {state.memories.length > 0 && (
          <button
            className="il-icon-button"
            aria-label={t("lab.clear")}
            onClick={clear}
          >
            <Icon name="close" />
          </button>
        )}
      </div>
      <details className="il-trace-settings">
        <summary>
          {t("lab.traceSettings")} · {state.traces.length} Trace{" "}
          <Icon name="arrow" />
        </summary>
        <div className="il-trace-settings__scroll">
          {" "}
          <div className="il-overlay-tools">
            <div
              className="il-trace-tabs"
              role="group"
              aria-label={t("lab.selectTrace")}
            >
              {state.traces.map((trace) => (
                <button
                  key={trace.id}
                  aria-pressed={trace.id === state.activeId}
                  aria-label={`Trc${trace.id}`}
                  onClick={() =>
                    setState((previous) => ({
                      ...previous,
                      activeId: trace.id,
                    }))
                  }
                  style={
                    { "--trace-color": colorFor(trace.id) } as CSSProperties
                  }
                >
                  <i className={trace.visible ? "" : "il-trace-dot--hidden"} />
                  <strong>Trc{trace.id}</strong>
                  <span>{t(`lab.${trace.format}`)}</span>
                  {trace.source !== "live" && <small>{trace.source}</small>}
                </button>
              ))}
            </div>
            <div className="il-trace-commands">
              <button
                onClick={add}
                disabled={state.traces.length >= MAX_TRACES}
                aria-label={t("lab.addTrace")}
              >
                ＋ Trace
              </button>
              <button
                onClick={remove}
                disabled={!active}
                aria-label={t("lab.removeTrace")}
              >
                − Trace
              </button>
            </div>
            <div className="il-trace-editor">
              <div
                className="il-segment"
                role="group"
                aria-label={t("lab.traceFormat")}
              >
                {formats.map((format) => (
                  <button
                    key={format}
                    disabled={!active}
                    aria-pressed={active?.format === format}
                    onClick={() => update({ format })}
                  >
                    {t(`lab.${format}`)}
                  </button>
                ))}
              </div>
              <label className="il-trace-source">
                <span>{t("lab.traceSource")}</span>
                <select
                  aria-label={t("lab.traceSource")}
                  disabled={!active}
                  value={active?.source ?? "live"}
                  onChange={(event) =>
                    update({
                      source: event.target.value as TraceConfig["source"],
                    })
                  }
                >
                  <option value="live">S21 · {t("lab.currentTrace")}</option>
                  {state.memories.map((memory) => (
                    <option key={memory.id} value={memory.id}>
                      {t("lab.reference")} {memory.id}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={!active}
                aria-pressed={active?.visible ?? false}
                onClick={() => update({ visible: !active?.visible })}
              >
                <Icon name="eye" />
                {t(active?.visible ? "lab.hideTrace" : "lab.showTrace")}
              </button>
            </div>
          </div>
        </div>
      </details>
    </>
  );
  return (
    <>
      <div className="il-view-toggle">
        <button type="button" onClick={() => setEnlarged(true)}>
          <Icon name="maximize" />
          {t("lab.expandResponse")}
        </button>
      </div>
      {enlarged ? (
        <LabViewport title="VNA / S21" kind="response" onClose={closeExpanded}>
          {content}
        </LabViewport>
      ) : (
        content
      )}
    </>
  );
}
