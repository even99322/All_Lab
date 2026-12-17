import { useRef, useId } from "react";
import { activeZnaTrace } from "./znaControls";
import type { ZnaUi, ZnaField } from "./znaControls";
import { traceData, pathDelay, markerSample } from "./vnaTraceData";
import type { VnaState } from "./state";
export function ZnaDelayPanel({
  ui,
  state: s,
  zh,
  onPress,
  onField,
  cue,
}: {
  cue?: string | null;
  ui: ZnaUi;
  state: VnaState;
  zh: boolean;
  onPress: (id: string) => void;
  onField: (field: ZnaField, value: number) => void;
}) {
  const delay = useRef<HTMLInputElement>(null),
    offset = useRef<HTMLInputElement>(null);
  const trace = activeZnaTrace(ui),
    disabled = !ui.power || ui.remote;
  const before = traceData(
      { ...trace, phaseOffset: 0 },
      s,
      ui.portDelays,
      false,
    ),
    after = traceData(trace, s, ui.portDelays, ui.delayEnabled);
  const lo =
      Math.min(
        ...before.map((p) => p.unwrapped),
        ...after.map((p) => p.unwrapped),
      ) - 30,
    hi =
      Math.max(
        ...before.map((p) => p.unwrapped),
        ...after.map((p) => p.unwrapped),
      ) + 30;
  const path = (data: typeof before) =>
    data
      .map(
        (p, i) =>
          (i ? "L" : "M") +
          (45 + (i / (data.length - 1)) * 505) +
          "," +
          (180 - ((p.unwrapped - lo) / (hi - lo)) * 155),
      )
      .join(" ");
  const clip = useId();
  const m = markerSample(trace, s, ui.portDelays, ui.delayEnabled);
  const reflection = trace.parameter[1] === trace.parameter[2];
  return (
    <section
      className="zna-delay-page"
      aria-label={
        zh ? "Electrical Delay 補償頁面" : "Electrical Delay workspace"
      }
    >
      <header>
        <span className="studio-kicker">OFFSET / ELECTRICAL DELAY</span>
        <h4>{zh ? "電氣延遲補償" : "Electrical delay compensation"}</h4>
        <p>
          {zh
            ? "設定各埠的單程 Delay；傳輸相加、反射加倍。補償會即時旋轉複數資料，可在下方比較補償前後相位，並觀察 Smith／Polar 的變化。"
            : "Set one-way delay per port: transmission adds the two ports; reflection doubles the same port. Compare phase before and after compensation below, and observe changes in Smith / Polar."}
        </p>
      </header>
      <div className="zna-delay-fields">
        <label>
          {zh ? "補償埠" : "Compensated port"}
          <select
            value={ui.delayPort}
            disabled={disabled}
            aria-label="Delay port"
            onChange={(e) => onPress(`delay-port-${e.target.value}`)}
          >
            {[1, 2, 3, 4].map((p) => (
              <option key={p} value={p}>
                Port {p}
              </option>
            ))}
          </select>
        </label>
        <form
          key={
            "port-delay:" +
            ui.delayPort +
            ":" +
            (ui.portDelays[ui.delayPort] ?? 0)
          }
          onSubmit={(e) => {
            e.preventDefault();
            onField(
              "delay",
              delay.current?.value.trim() ? Number(delay.current.value) : NaN,
            );
          }}
        >
          <label>
            Electrical Delay <small>ns</small>
            <input
              ref={delay}
              defaultValue={ui.portDelays[ui.delayPort] ?? 0}
              inputMode="decimal"
              type="number"
              step="any"
              disabled={disabled}
              aria-label="Electrical Delay ns"
            />
          </label>
          <button disabled={disabled}>Apply ↵</button>
        </form>
        <form
          key={"trace-phase:" + trace.id + ":" + trace.phaseOffset}
          onSubmit={(e) => {
            e.preventDefault();
            onField(
              "phaseOffset",
              offset.current?.value.trim() ? Number(offset.current.value) : NaN,
            );
          }}
        >
          <label>
            {trace.name} Phase Offset <small>°</small>
            <input
              ref={offset}
              defaultValue={trace.phaseOffset}
              inputMode="decimal"
              type="number"
              step="any"
              disabled={disabled}
              aria-label="Phase Offset degrees"
            />
          </label>
          <button disabled={disabled}>Apply ↵</button>
        </form>
      </div>
      <div className="zna-delay-actions">
        <label data-vna-cue={cue === "Compensation ON" || undefined}>
          <input
            type="checkbox"
            checked={ui.delayEnabled}
            disabled={disabled}
            onChange={(e) =>
              onPress(e.target.checked ? "Compensation ON" : "Compensation OFF")
            }
          />
          {zh ? "啟用延遲補償" : "Enable delay compensation"}
        </label>
        <button disabled={disabled} onClick={() => onPress("Auto Length")}>
          Auto Length · {zh ? "示範估算" : "demo estimate"}
        </button>
        <button disabled={disabled} onClick={() => onPress("Phase Delay Plot")}>
          Phase Delay Plot
        </button>
        <button disabled={disabled} onClick={() => onPress("Group Delay Plot")}>
          Group Delay Plot
        </button>
      </div>
      <div className="zna-delay-port-values">
        {[1, 2, 3, 4].map((p) => (
          <span key={p}>
            P{p} <b>{(ui.portDelays[p] ?? 0).toFixed(4)} ns</b>
          </span>
        ))}
      </div>
      <div className="zna-delay-effective">
        {trace.name} / {trace.parameter} ·{" "}
        {zh ? "有效補償" : "Effective compensation"}{" "}
        <strong data-testid="zna-effective-delay">
          {(ui.delayEnabled
            ? pathDelay(trace.parameter, ui.portDelays)
            : 0
          ).toFixed(4)}{" "}
          ns
        </strong>{" "}
        <small>
          {reflection
            ? "2 × Port " + trace.parameter[1]
            : "Port " + trace.parameter[1] + " + Port " + trace.parameter[2]}
        </small>
      </div>
      <div className="zna-delay-plot">
        <svg
          viewBox="0 0 600 210"
          role="img"
          aria-label={
            zh
              ? "補償前後的連續相位曲線"
              : "Unwrapped phase before and after compensation"
          }
        >
          <defs>
            <clipPath id={clip}>
              <rect x="45" y="20" width="510" height="165" />
            </clipPath>
          </defs>
          {[0, 1, 2, 3, 4].map((i) => (
            <g key={i}>
              <line x1="45" x2="550" y1={25 + i * 38.75} y2={25 + i * 38.75} />
              <text x="38" y={29 + i * 38.75} textAnchor="end">
                {Math.round(hi - (i * (hi - lo)) / 4)}°
              </text>
            </g>
          ))}
          <g clipPath={"url(#" + clip + ")"}>
            <path className="is-before" d={path(before)} />
            <path
              className="is-after"
              d={path(after)}
              style={{ stroke: trace.color }}
            />
          </g>
          <text x="45" y="205">
            {before[0]!.f.toFixed(3)} GHz
          </text>
          <text x="550" y="205" textAnchor="end">
            {before.at(-1)!.f.toFixed(3)} GHz
          </text>
        </svg>
        <div>
          <span>{zh ? "灰色：未補償" : "Gray: uncompensated"}</span>
          <span style={{ color: trace.color }}>
            {zh ? "彩色：目前補償" : "Color: current compensation"}
          </span>
        </div>
      </div>
      {(before[0]?.aliased || after[0]?.aliased) && (
        <p className="zna-delay-sampling" role="status">
          {zh
            ? "目前相位取樣有轉數歧義；增加 Points 後再使用 Unwrap／Auto Length。"
            : "Phase sampling has cycle ambiguity; increase Points before using Unwrap / Auto Length."}
        </p>
      )}
      <div className="zna-delay-metrics">
        <span>M1 {s.marker.toFixed(4)} GHz</span>
        <span>
          Phase Delay <b>{m.phaseDelay.toFixed(4)} ns</b>
        </span>
        <span>
          Group Delay <b>{m.groupDelay.toFixed(4)} ns</b>
        </span>
      </div>
      <small>
        {zh
          ? "正值補償增加相位 +360° × f(GHz) × 有效 Delay(ns)，電氣延遲不改變 dB Mag。Phase Delay = −φ/(2πf)，依相位參考與 unwrap 分支而變；Group Delay = −(1/2π)dφ/df。此示範假設 P1=0.65 ns、P2=0.45 ns 的纜線延遲，非實機測得。Auto Length 依目前完整窗口的相位斜率估算，可能包含 DUT 本身的相位變化。"
          : "Positive compensation adds +360° × f(GHz) × effective delay(ns), without changing dB Mag. Phase Delay = −φ/(2πf) depends on the phase reference and unwrap branch; Group Delay = −(1/2π)dφ/df. This demonstration assumes cable delays P1=0.65 ns and P2=0.45 ns, not measured values. Auto Length estimates from the full window and can include DUT phase variation."}
      </small>
      <a
        href="https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1178_6462_01/ZNA_UserManual_en_41.pdf#page=875"
        target="_blank"
        rel="noopener noreferrer"
      >
        {zh ? "官方手冊 · Offset / Delay" : "Manual · Offset / Delay"} ↗
      </a>
    </section>
  );
}
