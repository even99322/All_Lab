import { traceFormats, formatLabel } from "./vnaTraceData";
import type { ZnaUi } from "./znaControls";
export function ZnaTraceControls({
  ui,
  zh,
  onPress,
  cue,
}: {
  cue?: string | null;
  ui: ZnaUi;
  zh: boolean;
  onPress: (id: string) => void;
}) {
  const locked = !ui.power || ui.remote;
  return (
    <section
      className="zna-trace-manager"
      aria-label={zh ? "Trace 疊圖管理" : "Trace overlay manager"}
    >
      <div className="zna-trace-manager__heading">
        <div>
          <span className="studio-kicker">TRACES / OVERLAY</span>
          <p>
            {zh
              ? "選取一條 Trace，再設定它的參數與格式。"
              : "Select a trace to edit its parameter and format."}
          </p>
        </div>
        <button
          data-vna-cue={cue === "Add Trace" || undefined}
          onClick={() => onPress("Add Trace")}
          disabled={locked || ui.traces.length >= 8}
        >
          ＋ Add Trace
        </button>
      </div>
      <div className="zna-trace-rows" data-testid="zna-trace-list">
        {ui.traces.map((t) => (
          <div
            key={t.id}
            className={
              "zna-trace-row" + (t.id === ui.activeTrace ? " is-active" : "")
            }
            data-trace-id={t.id}
            data-trace-format={t.format}
            data-trace-visible={String(t.visible)}
          >
            <button
              className="zna-trace-select"
              aria-pressed={t.id === ui.activeTrace}
              disabled={locked}
              onClick={() => onPress(`trace-select-${t.id}`)}
            >
              <i style={{ background: t.color }} />
              {t.name}
            </button>
            <label className="zna-trace-visibility">
              <input
                type="checkbox"
                checked={t.visible}
                disabled={locked}
                onChange={() => onPress(`trace-toggle-${t.id}`)}
                aria-label={t.name + (zh ? " 顯示" : " visible")}
              />
              {zh ? "顯示" : "Show"}
            </label>
            <select
              value={t.parameter}
              disabled={locked}
              aria-label={t.name + " S parameter"}
              onChange={(e) => onPress(`trace-param-${t.id}:${e.target.value}`)}
            >
              {["S11", "S21", "S12", "S22"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <select
              value={t.format}
              disabled={locked}
              aria-label={t.name + " Format"}
              onChange={(e) =>
                onPress(`trace-format-${t.id}:${e.target.value}`)
              }
            >
              {traceFormats.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.label}
                </option>
              ))}
            </select>
            <span className="zna-trace-unit">
              {traceFormats.find((f) => f.id === t.format)?.unit}
              {t.memory ? " · M" : ""}
            </span>
            <button
              disabled={locked || ui.traces.length === 1}
              onClick={() => onPress(`delete-trace-${t.id}`)}
              aria-label={"Delete " + t.name}
            >
              ×
            </button>
          </div>
        ))}
      </div>
      <small>
        {zh
          ? "最多 8 條；各自保留格式、刻度與記憶軌跡。不同單位各用自己的刻度；直角座標和複數格式同時存在時分為兩個圖窗。"
          : "Up to 8 traces with independent format, scale and memory. Each unit uses its own scale; Cartesian and complex formats use separate panes when mixed."}
      </small>
      <div className="zna-trace-legend">
        {ui.traces
          .filter((t) => t.visible)
          .map((t) => (
            <span key={t.id} style={{ color: t.color }}>
              {t.name} · {t.parameter} · {formatLabel(t.format)}
            </span>
          ))}
      </div>
    </section>
  );
}
