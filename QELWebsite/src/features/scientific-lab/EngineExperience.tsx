import {
  lazy,
  Suspense,
  memo,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";

import { canUseWebGL, useReducedMotion } from "../experimental-setup/support";
import { ScientificPlot } from "../physics-lab/ScientificPlot";
import {
  initial,
  titles,
  presetNames,
  presetParameters,
  parameters,
  type SceneId,
  type Parameter,
  type Parameters,
} from "./config";
import { buildSnapshot, snapshotCsv, type Plot } from "./snapshot";
import { advancePlayback } from "./playback";
import { TheoryReferencePanel } from "./TheoryReferencePanel";
import "../physics-lab/physics.css";
import "./scientific-lab.css";
const Scene = lazy(() => import("./PhysicsScene"));
const number = (v: number | null) =>
  v === null
    ? "—"
    : v === 0
      ? "0"
      : Math.abs(v) < 0.001 || Math.abs(v) > 1e5
        ? v.toExponential(3)
        : v.toFixed(4).replace(/\.?0+$/, "");
export function PhysicsParameterPanel({
  spec,
  value,
  zh,
  onChange,
}: {
  spec: Parameter;
  value: number;
  zh: boolean;
  onChange: (x: number) => void;
}) {
  const id = useId(),
    [invalid, setInvalid] = useState(false),
    label = spec.label[zh ? 1 : 0];
  return (
    <div className="sl-control">
      <label htmlFor={id}>
        {label}
        <span>{spec.unit}</span>
      </label>
      {spec.options ? (
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
        >
          {spec.options.map((x, i) => (
            <option key={i} value={i}>
              {x[zh ? 1 : 0]}
            </option>
          ))}
        </select>
      ) : (
        <>
          <div className="sl-control-input">
            <input
              id={id}
              aria-invalid={invalid}
              aria-describedby={id + "-help"}
              type="number"
              value={value}
              min={spec.min}
              max={spec.max}
              step={spec.step}
              onChange={(e) => {
                const x = e.target.valueAsNumber;
                if (Number.isFinite(x) && x >= spec.min && x <= spec.max) {
                  setInvalid(false);
                  onChange(x);
                } else setInvalid(true);
              }}
            />
            <output>{spec.unit}</output>
          </div>
          <input
            aria-label={`${label} slider`}
            type="range"
            min={spec.min}
            max={spec.max}
            step={spec.step}
            value={value}
            onChange={(e) => {
              setInvalid(false);
              onChange(Number(e.target.value));
            }}
          />
        </>
      )}
      <small id={id + "-help"}>
        {spec.definition[zh ? 1 : 0]}
        {invalid && (
          <strong role="alert">
            {" "}
            {spec.min} ≤ value ≤ {spec.max}
          </strong>
        )}
      </small>
    </div>
  );
}
export const ScientificChartPanel = memo(function ScientificChartPanel({
  plot,
  zh,
  revision,
  cursor,
}: {
  plot: Plot;
  zh: boolean;
  revision: number;
  cursor?: number;
}) {
  if (plot.id === "phasors" || plot.id === "eigenvalues") {
    const bound = plot.xMax,
      ticks = [-1, -0.5, 0, 0.5, 1],
      scale = 190 / bound;
    return (
      <section className="sl-chart sl-phasor-chart" data-revision={revision}>
        <h3>{plot.title[zh ? 1 : 0]}</h3>
        <svg
          role="img"
          aria-label={plot.title[zh ? 1 : 0]}
          viewBox="0 0 460 460"
        >
          <line
            x1="30"
            y1="230"
            x2="430"
            y2="230"
            stroke="currentColor"
            opacity=".3"
          />
          <line
            x1="230"
            y1="30"
            x2="230"
            y2="430"
            stroke="currentColor"
            opacity=".3"
          />
          {ticks.map((v) => (
            <g key={v}>
              <text
                x={230 + v * 190}
                y="251"
                textAnchor="middle"
                fill="currentColor"
                fontSize="12"
              >
                {number(v * bound)}
              </text>
              {v !== 0 && (
                <text
                  x="213"
                  y={234 - v * 190}
                  textAnchor="end"
                  fill="currentColor"
                  fontSize="12"
                >
                  {number(v * bound)}
                </text>
              )}
            </g>
          ))}
          <text x="418" y="216" fill="currentColor" fontSize="13">
            Re
          </text>
          <text x="244" y="38" fill="currentColor" fontSize="13">
            Im
          </text>
          {plot.curves.map((c, i) => (
            <g key={c.id}>
              <polyline
                data-phasor={c.id}
                points={c.points
                  .map((p) => `${230 + p.x * scale},${230 - p.y * scale}`)
                  .join(" ")}
                fill="none"
                stroke={["#4f9f90", "#b07742", "#8d81bd", "#5c9dab"][i]}
                strokeWidth={i === 3 ? 2 : 3}
                strokeDasharray={i === 3 ? "5 5" : undefined}
              />
              <circle
                cx={230 + c.points.at(-1)!.x * scale}
                cy={230 - c.points.at(-1)!.y * scale}
                r={plot.id === "eigenvalues" ? 5 : 3}
                fill={["#4f9f90", "#b07742", "#8d81bd", "#5c9dab"][i]}
              />
            </g>
          ))}
        </svg>
        <p>{plot.curves.map((c) => c.label).join(" · ")}</p>
        <p>
          {plot.xLabel} · {plot.yLabel}
        </p>
      </section>
    );
  }
  const ys = plot.curves.flatMap((c) => c.points.map((p) => p.y)),
    lo = Math.min(0, ...ys),
    hi = Math.max(1, ...ys),
    pad = (hi - lo) * 0.06;
  return (
    <section className="sl-chart" data-revision={revision}>
      <h3>{plot.title[zh ? 1 : 0]}</h3>
      <ScientificPlot
        title={plot.title[zh ? 1 : 0]}
        curves={plot.curves}
        xMin={plot.xMin}
        xMax={plot.xMax}
        yMin={lo - pad}
        yMax={hi + pad}
        xLabel={plot.xLabel}
        yLabel={plot.yLabel}
        cursor={cursor ?? plot.cursor}
      />
    </section>
  );
});
function usePlayback(
  enabled: boolean,
  playing: boolean,
  speed: number,
  onEnd: () => void,
  duration = 10,
) {
  const [time, setTime] = useState(0),
    clock = useRef(0);
  const seek = useCallback((x: number) => {
    clock.current = x;
    setTime(x);
  }, []);
  useEffect(() => {
    if (!enabled || !playing) return;
    let frame = 0,
      last = 0,
      reported = 0;
    const tick = (now: number) => {
      if (last)
        clock.current = advancePlayback(
          clock.current,
          now - last,
          speed,
          duration,
        );
      last = now;
      if (now - reported > 32) {
        setTime(clock.current);
        reported = now;
      }
      if (clock.current >= 1) {
        setTime(1);
        onEnd();
      } else frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [enabled, playing, speed, onEnd, duration]);
  return { time, seek };
}
function relevant(id: SceneId, p: Parameters, spec: Parameter) {
  if (id === "yig") {
    if (p.preset === 2 && ["angle", "duration"].includes(spec.key))
      return false;
    if (
      p.preset! < 3 &&
      [
        "coupling",
        "loss",
        "external",
        "cavityFrequency",
        "probeFrequency",
      ].includes(spec.key)
    )
      return false;
    if (p.preset! >= 3 && ["angle"].includes(spec.key)) return false;
    if (p.preset === 0 && spec.key === "alpha") return false;
    if (
      p.preset !== 2 &&
      p.preset! < 3 &&
      ["shape", "anisotropy"].includes(spec.key)
    )
      return false;
  }
  if (id === "waveguide") {
    if (
      p.preset === 0 &&
      ["coupling", "coupling2", "loss", "loss2", "omega1", "omega2"].includes(
        spec.key,
      )
    )
      return false;
    if (p.preset === 1 && ["coupling2", "loss2", "omega2"].includes(spec.key))
      return false;
    if (p.preset !== 3 && ["rho", "rhoPhase"].includes(spec.key)) return false;
    if (
      p.preset === 4 &&
      ["coupling", "coupling2", "loss", "loss2", "omega1", "omega2"].includes(
        spec.key,
      )
    )
      return false;
  }
  return true;
}
export default function EngineExperience({
  id,
  mode = "basic",
  active = true,
}: {
  id: SceneId;
  mode?: "basic" | "advanced";
  active?: boolean;
}) {
  const { locale } = useI18n(),
    { resolvedAppearance } = useTheme(),
    reduced = useReducedMotion(),
    zh = locale === "zh-TW",
    light = resolvedAppearance === "light";
  const root = useRef<HTMLElement>(null),
    stage = useRef<HTMLDivElement>(null);
  const [transaction, setTransaction] = useState(() => ({
      parameters: initial[id],
      snapshot: buildSnapshot(id, initial[id], 0),
    })),
    [error, setError] = useState(""),
    [playing, setPlaying] = useState(true),
    [speed, setSpeed] = useState(1),
    [cameraRevision, setCameraRevision] = useState(0),
    [section, setSection] = useState(false),
    [failed, setFailed] = useState(false),
    [canvasKey, setCanvasKey] = useState(0),
    [visible, setVisible] = useState(false),
    [selectedPlot, setSelectedPlot] = useState(0);
  const webgl = useMemo(() => canUseWebGL(), []),
    { snapshot, parameters: p } = transaction,
    stop = useCallback(() => setPlaying(false), []),
    playback = usePlayback(
      active &&
        visible &&
        !reduced &&
        id === "yig" &&
        snapshot.timeline.length > 1 &&
        p.preset !== 4,
      playing,
      speed,
      stop,
      snapshot.playbackDurationSeconds,
    );
  const canAnimate = !reduced && !(id === "yig" && p.preset === 2);
  const onFailure = useCallback(() => setFailed(true), []);
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    let intersects = true;
    const update = () => setVisible(intersects && !document.hidden);
    const observer =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver(
            (entries) => {
              intersects = entries[0]?.isIntersecting ?? false;
              update();
            },
            { rootMargin: "150px" },
          );
    observer?.observe(stage.current ?? el);
    document.addEventListener("visibilitychange", update);
    update();
    return () => {
      observer?.disconnect();
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  const commit = (next: Parameters) => {
    try {
      const s = buildSnapshot(id, next, snapshot.configRevision + 1);
      setTransaction({ parameters: next, snapshot: s });
      setError("");
      setSelectedPlot(0);
      playback.seek(0);
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setError(
        zh && message.includes("256")
          ? "時間視窗超過可可靠取樣的 256 個振盪週期；請先在進階參數縮短物理時間視窗，再增加磁場或失諧。未接受會產生混疊的軌跡。"
          : message,
      );
    }
  };
  const frame =
    id === "yig" && p.preset === 4
      ? snapshot.drivenFrame
      : snapshot.timeline.length
        ? snapshot.timeline[
            Math.min(
              snapshot.timeline.length - 1,
              Math.floor(playback.time * (snapshot.timeline.length - 1)),
            )
          ]
        : undefined;
  const specs = parameters(id, p).filter(
    (x) => relevant(id, p, x) && (!x.advanced || mode === "advanced"),
  );
  const currentPlot =
    snapshot.plots[Math.min(selectedPlot, snapshot.plots.length - 1)]!;
  const download = () => {
    const url = URL.createObjectURL(
      new Blob([snapshotCsv(snapshot)], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = `qel-${id}-r${snapshot.configRevision}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const fallback = (
    <div className="sl-fallback" role="status">
      <h3>{zh ? "物理計算仍可使用。" : "The physics stays available."}</h3>
      <p>
        {zh
          ? "WebGL 無法使用或圖形環境已中斷；參數、圖表、計算值與理論內容仍在下方。"
          : "WebGL is unavailable or the graphics context was interrupted. Controls, plots, calculated values and theory remain available below."}
      </p>
      {failed && (
        <button
          type="button"
          onClick={() => {
            setFailed(false);
            setCanvasKey((k) => k + 1);
          }}
        >
          {zh ? "重新載入 3D" : "Reload 3D"}
        </button>
      )}
    </div>
  );
  return (
    <section
      ref={root}
      className="sl-experience"
      data-scene={id}
      data-model={snapshot.modelId}
      data-revision={snapshot.configRevision}
      data-mode={mode}
      data-time-seconds={frame?.time ?? 0}
    >
      <header className="sl-heading">
        <div>
          <span className="sl-overline">QEL / PHYSICS EXPLORER</span>
          <h2>{titles[id][zh ? 1 : 0]}</h2>
          <p>
            {zh
              ? "旋轉場景、改變參數，讓模型說明發生了什麼。"
              : "Rotate the scene. Change a parameter. Let the model explain what happens."}
          </p>
        </div>
        <span className="sl-model-badge">
          {zh ? "理想化科學教學模型" : "Idealized teaching model"}
        </span>
      </header>
      <div className="sl-workbench">
        <div className="sl-stage-column">
          <div
            ref={stage}
            className="sl-stage"
            data-revision={snapshot.configRevision}
          >
            {webgl && !failed && active ? (
              <Suspense fallback={fallback}>
                <Scene
                  key={canvasKey}
                  snapshot={snapshot}
                  frame={frame}
                  light={light}
                  playing={playing && canAnimate && visible}
                  active={active && visible}
                  cameraRevision={cameraRevision}
                  section={section}
                  phaseOffset={0}
                  onFailure={onFailure}
                  fallback={fallback}
                />
              </Suspense>
            ) : (
              fallback
            )}
            <div className="sl-stage-top">
              <span>
                {zh
                  ? "拖曳旋轉 · 滾動／雙指縮放"
                  : "Drag to orbit · Scroll / pinch to zoom"}
              </span>
            </div>
            <div className="sl-stage-actions">
              <button
                type="button"
                onClick={() => setCameraRevision((x) => x + 1)}
              >
                {zh ? "重設相機" : "Reset camera"}
              </button>
              {id === "bandgap" && (
                <button
                  type="button"
                  aria-pressed={section}
                  onClick={() => setSection((x) => !x)}
                >
                  {zh ? "剖面視角" : "Section view"}
                </button>
              )}
              <button
                type="button"
                aria-pressed={playing && canAnimate}
                disabled={!canAnimate}
                onClick={() => {
                  if (playback.time === 1) playback.seek(0);
                  setPlaying((x) => !x);
                }}
              >
                {playing && canAnimate
                  ? zh
                    ? "暫停"
                    : "Pause"
                  : zh
                    ? "播放"
                    : "Play"}
              </button>
            </div>
          </div>
          <div className="sl-legend">
            <span>
              <i />
              {id === "gse"
                ? zh
                  ? "局域耦合相位／相量"
                  : "Local coupling phase / phasors"
                : id === "yig"
                  ? zh
                    ? "磁化方向／模態佔據數"
                    : "Magnetization direction / modal populations"
                  : zh
                    ? "複數一維場示意"
                    : "Complex1D field representation"}
            </span>
            {(id === "waveguide" || id === "bandgap") && (
              <span>
                {zh
                  ? "青綠：向前／入射 · 琥珀：向後／輸出 · 中央線：總場"
                  : "Teal: forward / incident · Amber: backward / outgoing · Center: total field"}
              </span>
            )}
            <small>
              {id === "yig"
                ? zh
                  ? "方向長度與數值同源；時間放慢。"
                  : "Vectors share the solved trajectory; time is slowed."
                : (zh ? "場高顯示增益" : "Field-height display gain") +
                  ` ×${number(snapshot.displayGain)}`}
            </small>
          </div>
          {id === "yig" && p.preset !== 4 && snapshot.timeline.length > 1 && (
            <div className="sl-timeline">
              <label>
                {zh ? "物理時間" : "Physical time"}{" "}
                <output>{number((frame?.time ?? 0) * 1e9)} ns</output>
                <input
                  type="range"
                  aria-label={zh ? "物理時間 slider" : "Physical time slider"}
                  min={0}
                  max={snapshot.timeWindow * 1e9}
                  step={
                    (snapshot.timeWindow * 1e9) / (snapshot.timeline.length - 1)
                  }
                  value={(frame?.time ?? 0) * 1e9}
                  onChange={(e) => {
                    setPlaying(false);
                    playback.seek(
                      Number(e.target.value) / (snapshot.timeWindow * 1e9),
                    );
                  }}
                />
              </label>
              <label>
                {zh ? "顯示播放速度" : "Display playback speed"}
                <select
                  value={speed}
                  onChange={(e) => setSpeed(Number(e.target.value))}
                >
                  {[0.25, 0.5, 1, 2, 4].map((x) => (
                    <option key={x} value={x}>
                      {x}×
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                onClick={() => {
                  playback.seek(0);
                  setPlaying(false);
                }}
              >
                {zh ? "重設時間" : "Reset time"}
              </button>
              <output data-time-state={id}>
                {frame?.magnetization
                  ? `m = (${frame.magnetization.map(number).join(", ")}), |m| = ${number(frame.norm)}`
                  : `|a|² = ${number(frame?.populations?.[0] ?? null)}, |m|² = ${number(frame?.populations?.[1] ?? null)}, norm = ${number(frame?.norm ?? null)}`}
              </output>
            </div>
          )}
          {reduced && (
            <p className="sl-caption">
              {zh
                ? "已依減少動態效果偏好停止自動播放；仍可用時間滑杆探索計算結果。"
                : "Reduced Motion stops automatic playback; the time slider still explores calculated states."}
            </p>
          )}
          <div className="sl-metrics" data-revision={snapshot.configRevision}>
            {snapshot.metrics
              .slice(0, mode === "basic" ? 4 : undefined)
              .map((m, i) => (
                <div key={i}>
                  <dt>{m.label[zh ? 1 : 0]}</dt>
                  <dd>
                    {number(m.value)} <small>{m.unit}</small>
                  </dd>
                </div>
              ))}
          </div>
        </div>
        <aside className="sl-parameters">
          <div className="sl-control-head">
            <h3>{zh ? "探索參數" : "Explore parameters"}</h3>
            <button type="button" onClick={() => commit(initial[id])}>
              {zh ? "重設參數" : "Reset parameters"}
            </button>
          </div>
          <label className="sl-preset">
            {zh ? "教學情境" : "Teaching preset"}
            <select
              aria-label={zh ? "教學情境" : "Teaching preset"}
              value={p.preset}
              onChange={(e) =>
                commit(presetParameters(id, Number(e.target.value)))
              }
            >
              {presetNames[id].map((x, i) => (
                <option key={i} value={i}>
                  {x[zh ? 1 : 0]}
                </option>
              ))}
            </select>
          </label>
          {error && (
            <p role="alert">
              {zh ? "保留上一個有效狀態：" : "Previous valid state retained: "}
              {error}
            </p>
          )}
          {specs.map((spec) => (
            <PhysicsParameterPanel
              key={spec.key}
              spec={spec}
              value={p[spec.key]!}
              zh={zh}
              onChange={(x) => commit({ ...p, [spec.key]: x })}
            />
          ))}
          {id === "gse" && (
            <PhysicsParameterPanel
              zh={zh}
              spec={{
                key: "phase",
                label: ["Propagation phase φ", "傳播相位 φ"],
                unit: "°",
                min: 0,
                max: (360 * p.frequency! * 1e9 * 0.1) / (p.velocity! * 1e6),
                step: 0.5,
                definition: [
                  "Linked to the physical spacing by d=φv/ω; frequency edits also change phase.",
                  "依 d=φv/ω 連動實際間距；改頻率也會改相位。",
                ],
              }}
              value={
                (360 * p.frequency! * 1e9 * p.spacing! * 1e-3) /
                (p.velocity! * 1e6)
              }
              onChange={(phase) =>
                commit({
                  ...p,
                  spacing:
                    (((phase / 360) * p.velocity! * 1e6) /
                      (p.frequency! * 1e9)) *
                    1000,
                })
              }
            />
          )}
          {mode === "basic" && (
            <p className="sl-caption">
              {zh
                ? "進階模式提供完整參數、複數值、其他圖表及 CSV。"
                : "Advanced mode adds full parameters, complex values, additional plots and CSV."}
            </p>
          )}
        </aside>
      </div>
      {snapshot.warnings.length > 0 && (
        <aside
          className="sl-warnings"
          role="note"
          aria-label={zh ? "模型適用性提醒" : "Model applicability warnings"}
        >
          {snapshot.warnings.map((w, i) => (
            <p key={i}>{w[zh ? 1 : 0]}</p>
          ))}
        </aside>
      )}
      <section
        className="sl-chart-panel"
        data-model={snapshot.modelId}
        data-revision={snapshot.configRevision}
      >
        <div className="sl-chart-toolbar">
          <h3>{zh ? "由模型計算的結果" : "Calculated from the model"}</h3>
          {mode === "advanced" && (
            <>
              <select
                aria-label={zh ? "科學圖表" : "Scientific plot"}
                value={selectedPlot}
                onChange={(e) => setSelectedPlot(Number(e.target.value))}
              >
                {snapshot.plots.map((p, i) => (
                  <option key={p.id} value={i}>
                    {p.title[zh ? 1 : 0]}
                  </option>
                ))}
              </select>
              <button type="button" onClick={download}>
                {zh ? "匯出 CSV" : "Export CSV"}
              </button>
            </>
          )}
        </div>
        <ScientificChartPanel
          plot={currentPlot}
          zh={zh}
          revision={snapshot.configRevision}
          cursor={
            currentPlot.xLabel === "Time / ns"
              ? (frame?.time ?? 0) * 1e9
              : undefined
          }
        />
      </section>
      {mode === "advanced" && (
        <section className="sl-complex" data-revision={snapshot.configRevision}>
          <h3>{zh ? "複數觀察量" : "Complex observables"}</h3>
          <div className="sl-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>{zh ? "物理量" : "Observable"}</th>
                  <th>Re</th>
                  <th>Im</th>
                  <th>|z|</th>
                  <th>arg(z) / °</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(snapshot.complex).map(([k, z]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>{number(z.re)}</td>
                    <td>{number(z.im)}</td>
                    <td>{number(Math.hypot(z.re, z.im))}</td>
                    <td>
                      {number(
                        z.re === 0 && z.im === 0
                          ? null
                          : (Math.atan2(z.im, z.re) * 180) / Math.PI,
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            {zh
              ? "零複數的相位不定義；所有圖表與讀值共用同一個模型版本。"
              : "The phase of zero is undefined; every plot and readout shares one model revision."}
          </p>
          <details>
            <summary>
              {zh
                ? "目前 SI 輸入參數與版本"
                : "Current input parameters & revision"}
            </summary>
            <pre>
              {JSON.stringify(
                {
                  modelId: snapshot.modelId,
                  modelVersion: snapshot.modelVersion,
                  configRevision: snapshot.configRevision,
                  displayParameters: p,
                  solverInputs: snapshot.inputParameters,
                  parameterUnits: snapshot.parameterUnits,
                  physicsConvention: snapshot.physicsConvention,
                  visualizationMetadata: snapshot.visualizationMetadata,
                },
                null,
                2,
              )}
            </pre>
          </details>
        </section>
      )}
      <TheoryReferencePanel snapshot={snapshot} zh={zh} />
    </section>
  );
}
