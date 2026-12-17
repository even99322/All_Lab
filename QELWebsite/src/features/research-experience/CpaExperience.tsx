import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useI18n } from "../../i18n/useI18n";
import { useTheme } from "../../theme/useTheme";
import { canUseWebGL, useReducedMotion } from "../experimental-setup/support";
import { ScientificPlot, type Curve } from "../physics-lab/ScientificPlot";
import {
  calculateCpa,
  INITIAL,
  PRESETS,
  type CpaControls,
  type Preset,
} from "./state";
import { magnitude } from "../../physics/core/complex";
import "../physics-lab/physics.css";
import "./cpa.css";
import { CpaAdvancedPanel } from "../private-lab/CpaAdvancedPanel";
const Scene = lazy(() => import("./CpaScene"));
const warningZh: Record<string, string> = {
  UNDRIVEN_ISOLATED_MODE:
    "共振處總線寬為零：背景透明，x＝0 選取未激發分支；自由內部振幅並不唯一。",
  ZERO_INPUT: "零入射功率下，吸收比例與入射零空間殘差不適用。",
  FREQUENCY_RESOLUTION: "線寬低於載波的浮點解析度，無法表示任意微小失諧。",
  NARROWBAND_ASSUMPTION: "超出窄頻單模近似時，代數結果不代表物理模型仍適用。",
  LARGE_PHASE: "過大的相位有輸入精度限制，應先依參考平面約化相位。",
  SUBNORMAL_PARAMETERS: "次正規浮點參數的相對精度較低。",
  SCALED_UNDERFLOW: "尺度正規化發生浮點下溢，極小量的相對精度受限。",
  ABSORPTION_ROUNDOFF: "吸收率有浮點消去誤差；保留原值與能量殘差，不截斷修飾。",
};
const names = {
  ideal: ["Ideal CPA", "理想 CPA"],
  opposite: ["Out-of-phase", "反相入射"],
  single: ["Single-sided", "單側入射"],
  detuned: ["Off-resonance", "偏離共振"],
  loss: ["Loss mismatch", "損耗失配"],
  amplitude: ["Amplitude mismatch", "振幅失配"],
} as const;
function Control({
  label,
  value,
  unit,
  min,
  max,
  step,
  definition,
  onChange,
}: {
  label: string;
  value: number;
  unit: string;
  min: number;
  max: number;
  step: number;
  definition: string;
  onChange: (x: number) => void;
}) {
  const [invalid, setInvalid] = useState(false);
  const id = label.replaceAll(/[^a-zA-Z]/g, "");
  return (
    <div className="cpa-control">
      <div>
        <label htmlFor={id}>{label}</label>
        <span>
          <input
            id={id}
            type="number"
            aria-invalid={invalid}
            aria-describedby={id + "-help"}
            min={min}
            max={max}
            step={step}
            value={value}
            onChange={(e) => {
              const x = e.currentTarget.valueAsNumber;
              if (Number.isFinite(x) && x >= min && x <= max) {
                setInvalid(false);
                onChange(x);
              } else setInvalid(true);
            }}
          />
          {unit}
        </span>
      </div>
      <input
        aria-label={label + " slider"}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => {
          setInvalid(false);
          onChange(Number(e.target.value));
        }}
      />
      <small id={id + "-help"}>
        {definition}
        {invalid && (
          <strong role="alert">
            {" "}
            {min} ≤ value ≤ {max}
          </strong>
        )}
      </small>
    </div>
  );
}
export function CpaExperience({
  mode = "basic",
  enabled = true,
}: {
  mode?: "basic" | "advanced";
  enabled?: boolean;
}) {
  const { locale } = useI18n(),
    { resolvedAppearance } = useTheme();
  const zh = locale === "zh-TW",
    light = resolvedAppearance === "light";
  const text = (en: string, cn: string) => (zh ? cn : en);
  const reduced = useReducedMotion();
  const [controls, setControls] = useState<CpaControls>(INITIAL),
    [playing, setPlaying] = useState(true),
    [cameraRevision, setCameraRevision] = useState(0),
    [failed, setFailed] = useState(false),
    [canvasKey, setCanvasKey] = useState(0),
    [view, setView] = useState<"absorption" | "outputs">("absorption"),
    [active, setActive] = useState(true);
  const onSceneFailure = useCallback(() => setFailed(true), []);
  const section = useRef<HTMLElement>(null);
  const webgl = useMemo(() => canUseWebGL(), []);
  const state = useMemo(() => calculateCpa(controls), [controls]);
  const { result, scan, span } = state;
  useEffect(() => {
    const element = section.current;
    if (!element) return;
    const loss = () => setFailed(true);
    element.addEventListener("qel-context-lost", loss);
    let intersects = true;
    const update = () => setActive(intersects && !document.hidden);
    const observer =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              intersects = entries[0]?.isIntersecting ?? false;
              update();
            },
            { rootMargin: "100px" },
          )
        : null;
    observer?.observe(element.querySelector(".cpa-stage") ?? element);
    document.addEventListener("visibilitychange", update);
    return () => {
      observer?.disconnect();
      element.removeEventListener("qel-context-lost", loss);
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  const update = (key: keyof Omit<CpaControls, "revision">, value: number) =>
    setControls((p) => ({ ...p, [key]: value, revision: p.revision + 1 }));
  const preset = (key: Preset) =>
    setControls((p) => ({ ...PRESETS[key], revision: p.revision + 1 }));
  const curves: Curve[] = useMemo(
    () =>
      view === "absorption"
        ? [
            {
              id: "absorption",
              label: zh ? "吸收率 A" : "Absorption A",
              color: 1,
              points: scan.points.map((p, i) => ({
                x: state.detunings[i]!,
                y: p.result.absorptionFraction ?? 0,
              })),
            },
          ]
        : [
            {
              id: "port1",
              label: "Port 1 Output",
              color: 1,
              points: scan.points.map((p, i) => ({
                x: state.detunings[i]!,
                y: p.result.port1OutputPower,
              })),
            },
            {
              id: "port2",
              label: "Port 2 Output",
              color: 2,
              dashed: true,
              points: scan.points.map((p, i) => ({
                x: state.detunings[i]!,
                y: p.result.port2OutputPower,
              })),
            },
            {
              id: "total",
              label: zh ? "總輸出" : "Total output",
              color: 3,
              points: scan.points.map((p, i) => ({
                x: state.detunings[i]!,
                y: p.result.outgoingPower,
              })),
            },
          ],
    [scan, state.detunings, view, zh],
  );
  const fallback = (
    <div className="cpa-fallback" role="status">
      <p>Port 1 ⇄ ◉ ⇄ Port 2</p>
      <h3>{text("The physics stays available.", "物理計算仍可使用。")}</h3>
      <p>
        {text(
          "WebGL is unavailable. Controls, spectra and the complete calculated state remain below.",
          "WebGL 無法使用。控制、頻譜與完整計算結果仍在下方。",
        )}
      </p>
      {failed && (
        <button
          type="button"
          onClick={() => {
            setFailed(false);
            setCanvasKey((k) => k + 1);
          }}
        >
          {text("Retry 3D", "重試 3D")}
        </button>
      )}
    </div>
  );
  return (
    <section
      className={`cpa-experience cpa-mode-${mode}`}
      id="cpa-experience"
      data-model={result.modelId}
      data-revision={result.configRevision}
      ref={section}
      aria-labelledby="cpa-title"
    >
      <header className="cpa-heading">
        <p className="eyebrow">RESEARCH EXPERIENCE</p>
        <h2 id="cpa-title">{text("When waves agree.", "當波動同相。")}</h2>
        <div>
          <p>
            {text("Coherent Perfect Absorption", "相干完美吸收")}{" "}
            <span>— CPA</span>
          </p>
          <p>
            {text(
              "Two inputs. One resonator. Explore how phase, resonance and loss control the outputs.",
              "兩束入射、一個共振模態。探索相位、共振與損耗如何改變輸出。",
            )}
          </p>
        </div>
      </header>
      <div className="cpa-workbench">
        <div className="cpa-observation">
          <div className="cpa-stage" data-revision={result.configRevision}>
            <div className="cpa-stage-label">
              <span>
                {text("CONCEPTUAL EFFECTIVE RESONATOR", "概念化有效共振器")}
              </span>
              <a href="#cpa-theory">
                {text("Model & references ↗", "模型與文獻 ↗")}
              </a>
            </div>
            <div
              className="cpa-canvas"
              data-ui="scientific-3d"
              role="group"
              aria-label={text(
                "Drag to rotate; pinch or scroll to zoom",
                "拖曳旋轉；雙指或滾輪縮放",
              )}
            >
              {webgl && !failed ? (
                <Suspense
                  fallback={
                    <div className="cpa-fallback" role="status">
                      {text("Preparing 3D…", "準備 3D…")}
                    </div>
                  }
                >
                  <Scene
                    key={canvasKey}
                    result={state.visualization.physics}
                    light={light}
                    playing={playing && !reduced}
                    active={active && enabled}
                    cameraRevision={cameraRevision}
                    onFailure={onSceneFailure}
                    fallback={fallback}
                  />
                </Suspense>
              ) : (
                fallback
              )}
            </div>
            <div className="cpa-port-legend">
              <span>Port 1 · {text("left reference plane", "左參考平面")}</span>
              <span>
                Port 2 · {text("right reference plane", "右參考平面")}
              </span>
            </div>
            <div className="cpa-stage-actions">
              <button
                type="button"
                disabled={reduced}
                onClick={() => setPlaying((v) => !v)}
              >
                {reduced
                  ? text("Reduced motion", "減少動態")
                  : playing
                    ? text("Pause waves", "暫停波動")
                    : text("Play waves", "播放波動")}
              </button>
              <button
                type="button"
                onClick={() => setCameraRevision((v) => v + 1)}
              >
                {text("Reset camera", "重設相機")}
              </button>
              <span>
                {text(
                  "Drag to orbit · scroll / pinch to zoom",
                  "拖曳旋轉 · 滾輪／雙指縮放",
                )}
              </span>
            </div>
            <p className="cpa-schematic-note">
              {text(
                "Schematic port waves; display wavelength and time are rescaled. The sphere is an effective mode, not calibrated QEL hardware or a Maxwell field solution.",
                "埠波示意：顯示波長與時間經縮放。球體代表有效模態，非已校正 QEL 裝置，亦非 Maxwell 全場解。",
              )}
            </p>
          </div>
          <div className="cpa-spectrum" data-revision={result.configRevision}>
            <div className="cpa-chart-heading">
              <h3>
                {text("One solution. Every output.", "同一份解，每個輸出。")}
              </h3>
              <div role="group" aria-label={text("Spectrum view", "頻譜顯示")}>
                <button
                  type="button"
                  aria-pressed={view === "absorption"}
                  onClick={() => setView("absorption")}
                >
                  {text("Absorption", "吸收")}
                </button>
                <button
                  type="button"
                  aria-pressed={view === "outputs"}
                  onClick={() => setView("outputs")}
                >
                  {text("Port outputs", "埠輸出")}
                </button>
              </div>
            </div>
            <ScientificPlot
              title={text("CPA frequency spectrum", "CPA 頻率響應")}
              curves={curves}
              xMin={-span}
              xMax={span}
              yMin={0}
              yMax={1.04}
              xLabel={text("Detuning / MHz", "失諧 / MHz")}
              yLabel={text("Normalized power / Pin", "歸一化功率 / Pin")}
              cursor={controls.detuning}
            />
            <p className="cpa-small">
              801{" "}
              {text(
                "solver samples; cursor = operating frequency. Two-sided outputs are not single-sided R/T.",
                "個求解點；游標為工作頻率。雙向輸出不等於單側 R／T。",
              )}
              {state.underResolved && (
                <strong role="status">
                  {" "}
                  {text(
                    "Linewidth is narrower than sampling resolution; the probe uses an exact point solve.",
                    "線寬低於取樣解析度；當前探針採精確單點求解。",
                  )}
                </strong>
              )}
            </p>
          </div>
        </div>
        <aside
          className="cpa-panel"
          aria-label={text("CPA parameters", "CPA 參數")}
        >
          <div className="cpa-live" data-revision={result.configRevision}>
            <p>
              {text("CURRENT CALCULATED STATE", "當前計算狀態")}{" "}
              <small>r{result.configRevision}</small>
            </p>
            <div>
              <strong data-cpa-absorption>
                {((result.absorptionFraction ?? 0) * 100).toFixed(2)}
                <small>%</small>
              </strong>
              <span>{text("Absorption", "吸收率")}</span>
            </div>
            <dl>
              <div>
                <dt>{text("Port 1 output", "埠 1 輸出")}</dt>
                <dd data-cpa-port1>{result.port1OutputPower.toFixed(5)}</dd>
              </div>
              <div>
                <dt>{text("Port 2 output", "埠 2 輸出")}</dt>
                <dd data-cpa-port2>{result.port2OutputPower.toFixed(5)}</dd>
              </div>
              <div>
                <dt>{text("Total output", "總輸出")}</dt>
                <dd>{result.outgoingPower.toFixed(5)}</dd>
              </div>
            </dl>
          </div>
          <div className="cpa-presets">
            <label htmlFor="cpa-preset">
              {text("Start from a condition", "從一個情境開始")}
            </label>
            <select
              id="cpa-preset"
              value=""
              onChange={(e) => preset(e.target.value as Preset)}
            >
              <option value="" disabled>
                {text("Choose a preset…", "選擇預設情境…")}
              </option>
              {(Object.keys(PRESETS) as Preset[]).map((k) => (
                <option key={k} value={k}>
                  {names[k][zh ? 1 : 0]}
                </option>
              ))}
            </select>
          </div>
          <Control
            label={text("Frequency detuning", "Frequency detuning / 頻率失諧")}
            value={controls.detuning}
            unit="MHz"
            min={-12}
            max={12}
            step={0.05}
            definition={text(
              "Δf = f − f₀; f₀ = 5 GHz (illustrative).",
              "Δf = f − f₀；f₀ = 5 GHz（示例）。",
            )}
            onChange={(v) => update("detuning", v)}
          />
          <Control
            label={text("Relative phase", "Relative phase / 相對相位")}
            value={controls.phase}
            unit="°"
            min={0}
            max={360}
            step={1}
            definition={text(
              "Phase of right input relative to left, at the reference planes.",
              "右側相對於左側入射的參考平面相位。",
            )}
            onChange={(v) => update("phase", v)}
          />
          <Control
            label={text(
              "Input amplitude ratio",
              "Input amplitude ratio / 振幅比",
            )}
            value={controls.ratio}
            unit="q"
            min={0}
            max={2}
            step={0.01}
            definition={text(
              "q = |a₂/a₁|. Total incident power stays normalized to 1.",
              "q = |a₂/a₁|；總入射功率維持歸一化為 1。",
            )}
            onChange={(v) => update("ratio", v)}
          />
          <Control
            label={text("External coupling", "External coupling / 外部耦合")}
            value={controls.coupling}
            unit="MHz"
            min={0}
            max={6}
            step={0.05}
            definition={text(
              "κe/2π: total external energy-decay rate, split equally into both ports.",
              "κe/2π：總外部能量衰減率，平均分配兩埠。",
            )}
            onChange={(v) => update("coupling", v)}
          />
          <Control
            label={text("Internal loss", "Internal loss / 內部損耗")}
            value={controls.loss}
            unit="MHz"
            min={0}
            max={6}
            step={0.05}
            definition={text(
              "γi/2π: internal energy-decay rate. Amplitude decays at half the total rate.",
              "γi/2π：內部能量衰減率。振幅率為總能量率的一半。",
            )}
            onChange={(v) => update("loss", v)}
          />
          <button
            className="cpa-reset"
            type="button"
            onClick={() => preset("ideal")}
          >
            {text("Reset parameters", "重設參數")}
          </button>
          <p className="cpa-small">
            {text(
              "Input power = 1 normalization unit. The surface ring marks calculated dissipation; it is not photon storage or temperature.",
              "入射功率＝1 歸一化單位。圓環標示計算耗散，不代表光子儲存或溫度。",
            )}
          </p>
        </aside>
      </div>
      {mode === "advanced" && <CpaAdvancedPanel state={state} />}
      <section
        className="cpa-theory"
        id="cpa-theory"
        aria-labelledby="cpa-theory-title"
        data-revision={result.configRevision}
      >
        <header>
          <p className="eyebrow">THEORY & REFERENCES</p>
          <h3 id="cpa-theory-title">
            {text("The model behind the scene.", "場景背後的模型。")}
          </h3>
        </header>
        <div className="cpa-theory-grid">
          <div>
            <h4>
              {text(
                "Physical model & governing equations",
                "物理模型與控制方程",
              )}
            </h4>
            <p>
              {text(
                "A linear, passive, reciprocal, symmetric single-mode two-port waveguide with a through background.",
                "線性、被動、互易、對稱的單模雙埠波導，採直通背景。",
              )}
            </p>
            <div
              className="cpa-equations"
              aria-label={text("CPA model equations", "CPA 模型方程")}
            >
              <code>Δ = ω − ω₀; D = (κe + γi)/2 − iΔ</code>
              <code>r = −κe/(2D); t = 1 + r</code>
              <code>S = [[r, t], [t, r]]; b = S a</code>
              <code>a = [1, q exp(iθ)] / √(1 + q²)</code>
              <code>x = √(κe/2) (a₁ + a₂) / D</code>
              <code>Pabs = γi |x|²; A = 1 − b†b / a†a</code>
            </div>
            <p>
              {text(
                "At Δ = 0, γi = κe, q = 1 and θ = 0, the incident eigenchannel satisfies S a = 0.",
                "當 Δ＝0、γi＝κe、q＝1、θ＝0，入射本徵通道滿足 S a＝0。",
              )}
            </p>
          </div>
          <div>
            <h4>{text("Definitions & current solution", "定義與當前解")}</h4>
            <p>
              {text(
                "Time exp(−iωt), forward propagation exp(+ikx). The core uses rad/s; MHz controls are converted once. κe and γi are energy rates.",
                "時間 exp(−iωt)，正向傳播 exp(+ikx)。核心使用 rad/s；MHz 控制只在邊界轉換一次。κe、γi 為能量率。",
              )}
            </p>
            <dl className="cpa-state-table">
              <div>
                <dt>f / GHz</dt>
                <dd>{(result.config.omega / 2 / Math.PI / 1e9).toFixed(6)}</dd>
              </div>
              <div>
                <dt>‖Sa‖ / ‖a‖</dt>
                <dd>{result.cpaResidual?.toExponential(3)}</dd>
              </div>
              <div>
                <dt>|x| / √J</dt>
                <dd>{magnitude(result.resonatorAmplitude).toExponential(4)}</dd>
              </div>
              <div>
                <dt>Pin − Pout − γi|x|²</dt>
                <dd>{result.energyBalanceResidual.toExponential(3)}</dd>
              </div>
              <div>
                <dt>{text("Model / revision", "模型／版本")}</dt>
                <dd>1.0.0 / r{result.configRevision}</dd>
              </div>
            </dl>
          </div>
          <div>
            <h4>{text("Assumptions & limitations", "假設與限制")}</h4>
            <p>
              {text(
                "Narrowband Markov, steady monochromatic excitation; no nonlinear saturation, thermal response, transients or calibrated mode shape. The single-sided 50% limit applies only to this model. Reflectionless states are not automatically CPA.",
                "窄頻 Markov、單色穩態激發；不含非線性飽和、熱效應、暫態或校正模態形狀。單側吸收 50% 上限僅適用本模型。無反射態不自動等於 CPA。",
              )}
            </p>
            {result.validationWarnings.map((w) => (
              <p key={w.code} role="status">
                {w.code}: {zh ? (warningZh[w.code] ?? w.message) : w.message}
              </p>
            ))}
            <h4>{text("Scientific references", "科學文獻")}</h4>
            <ol>
              <li>
                <a
                  href="https://doi.org/10.1103/PhysRevLett.105.053901"
                  target="_blank"
                  rel="noreferrer"
                >
                  Chong et al. (2010), Coherent Perfect Absorbers: Time-Reversed
                  Lasers.
                </a>
              </li>
              <li>
                <a
                  href="https://doi.org/10.1364/JOSAA.20.000569"
                  target="_blank"
                  rel="noreferrer"
                >
                  Fan, Suh & Joannopoulos (2003), Temporal coupled-mode theory
                  for the Fano resonance.
                </a>
              </li>
              <li>
                <a
                  href="https://arxiv.org/abs/1909.04017"
                  target="_blank"
                  rel="noreferrer"
                >
                  Sweeney, Hsu & Stone, Theory of reflectionless scattering
                  modes.
                </a>
              </li>
            </ol>
          </div>
        </div>
      </section>
    </section>
  );
}
