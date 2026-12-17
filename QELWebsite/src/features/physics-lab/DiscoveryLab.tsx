import { GlassRange } from "../../components/controls/GlassRange";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useCompactPhysics } from "./responsive";
import { useI18n } from "../../i18n/useI18n";
import { Icon } from "../../components/primitives/Icon";
import { useReducedMotion } from "../experimental-setup/support";
import {
  defaultDynamics,
  dynamicsSeries,
  eigenvalues,
  evolve,
  populations,
  type DynamicsConfig,
  type InitialState,
} from "./dynamics";
import { ScientificPlot } from "./ScientificPlot";
import { PhysicsSlider } from "./controls";
import type { Complex } from "./complex";

const visibilitySnapshot = () => !document.hidden;
function subscribeVisibility(update: () => void) {
  document.addEventListener("visibilitychange", update);
  return () => document.removeEventListener("visibilitychange", update);
}
function ModeDiagram({
  a,
  b,
  coupling,
}: {
  a: Complex;
  b: Complex;
  coupling: number;
}) {
  const { t } = useI18n();
  const compact = useCompactPhysics();
  return (
    <svg
      viewBox={compact ? "0 0 320 240" : "0 0 480 240"}
      role="img"
      aria-label={t("physics.modeExplain")}
      className="phy-modes"
    >
      <path
        d={compact ? "M135 120H185" : "M175 120H305"}
        className="phy-coupling-link"
        style={{ strokeWidth: 1 + coupling * 2 }}
      />
      <text x={compact ? 160 : 240} y="99" textAnchor="middle">
        g = {coupling.toFixed(2)}
      </text>
      {[a, b].map((value, index) => {
        const center = compact ? 70 + index * 180 : 110 + index * 260;
        const radius = 57 * Math.hypot(value.re, value.im);
        return (
          <g key={index} className={`phy-mode-${index}`}>
            <circle
              cx={center}
              cy="120"
              r="58"
              className="phy-mode-reference"
            />
            <circle
              cx={center}
              cy="120"
              r={radius}
              className="phy-mode-amplitude"
            />
            <path
              d={`M${center} 120L${center + 57 * value.re} ${120 - 57 * value.im}`}
              className="phy-mode-phasor"
            />
            <circle
              cx={center + 57 * value.re}
              cy={120 - 57 * value.im}
              r="3"
              className="phy-mode-tip"
            />
            <text x={center} y="29" textAnchor="middle">
              {t(index === 0 ? "physics.modalA" : "physics.modalB")}
            </text>
            <text x={center} y="220" textAnchor="middle">
              |{index === 0 ? "a" : "b"}|² ={" "}
              {(value.re ** 2 + value.im ** 2).toFixed(4)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
function EigenPlane({ config }: { config: DynamicsConfig }) {
  const { t } = useI18n();
  const compact = useCompactPhysics();
  const plotWidth = compact ? 250 : 530;
  const right = 55 + plotWidth;
  const values = eigenvalues(config);
  const real =
    Math.max(0.5, Math.abs(values.plus.re), Math.abs(values.minus.re)) * 1.35;
  const low =
      -Math.max(0.5, Math.abs(values.plus.im), Math.abs(values.minus.im)) *
      1.35,
    high = 0.15;
  const x = (value: number) => 55 + ((value + real) / (2 * real)) * plotWidth,
    y = (value: number) => 32 + ((high - value) / (high - low)) * 218;
  return (
    <div className="phy-eigen">
      <svg
        viewBox={compact ? "0 0 360 300" : "0 0 640 300"}
        role="img"
        aria-label={t("physics.eigenPlane")}
      >
        {Array.from({ length: 5 }, (_, i) => (
          <g key={i}>
            <line
              x1={x(-real + (2 * real * i) / 4)}
              y1="32"
              x2={x(-real + (2 * real * i) / 4)}
              y2="250"
            />
            <line
              x1="55"
              y1={32 + (218 * i) / 4}
              x2={right}
              y2={32 + (218 * i) / 4}
            />
            <text x={x(-real + (2 * real * i) / 4)} y="271" textAnchor="middle">
              {(-real + (2 * real * i) / 4).toFixed(2)}
            </text>
            <text x="45" y={32 + (218 * i) / 4 + 4} textAnchor="end">
              {(high - ((high - low) * i) / 4).toFixed(2)}
            </text>
          </g>
        ))}
        <line
          className="phy-eigen-zero"
          x1="55"
          y1={y(0)}
          x2={right}
          y2={y(0)}
        />
        <line className="phy-eigen-zero" x1={x(0)} y1="32" x2={x(0)} y2="250" />
        {[values.plus, values.minus].map((value, index) => (
          <g
            key={index}
            data-eigen={index === 0 ? "plus" : "minus"}
            data-real={value.re}
            data-imag={value.im}
          >
            <circle
              cx={x(value.re)}
              cy={y(value.im)}
              r={index === 0 ? 7 : 4}
              className={`phy-eigen-${index}`}
            />
            <text
              x={x(value.re) + 11}
              y={y(value.im) + (index === 0 ? -10 : 18)}
            >
              λ{index === 0 ? "+" : "−"}
            </text>
          </g>
        ))}
        <text x="55" y="16">
          Im λ / τ⁻¹
        </text>
        <text x={right} y="296" textAnchor="end">
          Re λ / τ⁻¹
        </text>
      </svg>
      <div className="phy-eigen-values">
        {[values.plus, values.minus].map((value, index) => (
          <span key={index}>
            λ{index === 0 ? "+" : "−"} = {value.re.toFixed(4)}{" "}
            {value.im < 0 ? "−" : "+"} {Math.abs(value.im).toFixed(4)}i
          </span>
        ))}
      </div>
      <p>{t("physics.eigenExplain")}</p>
    </div>
  );
}

export function DiscoveryLab({ active }: { active: boolean }) {
  const { t } = useI18n();
  const reduced = useReducedMotion(),
    visible = useSyncExternalStore(
      subscribeVisibility,
      visibilitySnapshot,
      () => false,
    );
  const [parameters, setParameters] = useState(defaultDynamics);
  const [kind, setKind] = useState<"hermitian" | "nonHermitian">("hermitian");
  const [time, setTime] = useState(0),
    [playing, setPlaying] = useState(false),
    [duration, setDuration] = useState(16),
    [showEigen, setShowEigen] = useState(false);
  const timeRef = useRef(0);
  const config = useMemo(
    () => ({
      ...parameters,
      lossA: kind === "hermitian" ? 0 : parameters.lossA,
      lossB: kind === "hermitian" ? 0 : parameters.lossB,
    }),
    [parameters, kind],
  );
  const trajectory = useMemo(
    () => dynamicsSeries(config, duration),
    [config, duration],
  );
  const state = evolve(config, time),
    p = populations(state);
  const curves = useMemo(
    () => [
      {
        id: "a",
        label: "|a|²",
        points: trajectory.map((point) => ({ x: point.x, y: point.a })),
        color: 1,
      },
      {
        id: "b",
        label: "|b|²",
        points: trajectory.map((point) => ({ x: point.x, y: point.b })),
        color: 2,
      },
      {
        id: "norm",
        label: t("physics.modalNorm"),
        points: trajectory.map((point) => ({ x: point.x, y: point.total })),
        color: 4,
        dashed: true,
      },
    ],
    [trajectory, t],
  );
  const seek = (value: number) => {
    timeRef.current = value;
    setTime(value);
  };
  const reset = () => {
    setPlaying(false);
    seek(0);
  };
  const update = (change: Partial<DynamicsConfig>) => {
    reset();
    setParameters((previous) => ({ ...previous, ...change }));
  };
  useEffect(() => {
    if (!playing || !active || !visible || reduced) return;
    const started = performance.now(),
      initial = timeRef.current;
    let frame = 0;
    const advance = (now: number) => {
      const next = Math.min(duration, initial + ((now - started) / 1000) * 1.4);
      timeRef.current = next;
      setTime(next);
      if (next < duration) frame = requestAnimationFrame(advance);
      else setPlaying(false);
    };
    frame = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(frame);
  }, [playing, active, visible, reduced, duration, config]);
  return (
    <section className="phy-module" aria-label={t("physics.dynamicsTitle")}>
      <header className="phy-module-heading">
        <div>
          <span className="phy-kicker">02 / {t("physics.dynamics")}</span>
          <h2>{t("physics.dynamicsTitle")}</h2>
          <p>{t("physics.dynamicsSubtitle")}</p>
        </div>
        <span className="phy-model-badge">{t("physics.modelBadge")}</span>
      </header>
      <div
        className="phy-toggle phy-dynamics-toggle"
        role="group"
        aria-label={t("physics.dynamicsMode")}
      >
        {(["hermitian", "nonHermitian"] as const).map((item) => (
          <button
            key={item}
            aria-pressed={kind === item}
            onClick={() => {
              reset();
              setKind(item);
            }}
          >
            {t(`physics.${item}`)}
          </button>
        ))}
      </div>
      <div className="phy-dynamics-grid">
        <section className="phy-glass phy-modal-system">
          <h3>{t("physics.system")}</h3>
          <ModeDiagram a={state.a} b={state.b} coupling={config.coupling} />
          <div className="phy-norm">
            <span>{t("physics.modalNorm")}</span>
            <output data-modal-norm={p.total}>{p.total.toFixed(6)}</output>
          </div>
          <p className="phy-footnote">{t("physics.modeExplain")}</p>
          <p className="phy-law">
            {t(
              kind === "hermitian"
                ? "physics.hermitianExplain"
                : "physics.nonHermitianExplain",
            )}
          </p>
        </section>
        <section className="phy-glass phy-time">
          <div className="phy-section-heading">
            <h3>{t("physics.timeEvolution")}</h3>
            <output>τ = {time.toFixed(3)}</output>
          </div>
          <ScientificPlot
            title={t("physics.timeEvolution")}
            curves={curves}
            xMin={0}
            xMax={duration}
            yMin={0}
            yMax={1.05}
            cursor={time}
            xLabel={t("physics.normalizedTime")}
            yLabel="|a|², |b|², N"
          />
          <label className="phy-time-slider">
            {t("physics.timeCursor")}
            <GlassRange
              aria-label={t("physics.timeCursor")}

              min={0}
              max={duration}
              step={0.01}
              value={time}
              onChange={(event) => {
                setPlaying(false);
                seek(Number(event.target.value));
              }}
            />
          </label>
          <div className="phy-playback">
            <button
              className="phy-primary"
              disabled={reduced}
              aria-pressed={playing}
              onClick={() => {
                if (timeRef.current >= duration) seek(0);
                setPlaying((value) => !value);
              }}
            >
              <Icon name={playing ? "pause" : "play"} />
              {t(playing ? "physics.pause" : "physics.play")}
            </button>
            <button onClick={reset}>
              <Icon name="reset" />
              {t("physics.reset")}
            </button>
            <button
              onClick={() => {
                setPlaying(false);
                seek(Math.min(duration, timeRef.current + 0.1));
              }}
            >
              {t("physics.step")}
            </button>
          </div>
          {reduced && <p className="phy-footnote">{t("physics.reduced")}</p>}
          <p className="phy-footnote">{t("physics.normExplain")}</p>
        </section>
        <aside className="phy-glass phy-controls">
          <h3>{t("physics.explorer")}</h3>
          <PhysicsSlider
            label={t("physics.coupling")}
            value={parameters.coupling}
            min={0}
            max={2}
            step={0.02}
            unit="τ⁻¹"
            onChange={(coupling) => update({ coupling })}
          />
          <PhysicsSlider
            label={t("physics.detuning")}
            value={parameters.detuning}
            min={-4}
            max={4}
            step={0.05}
            unit="τ⁻¹"
            onChange={(detuning) => update({ detuning })}
          />
          {kind === "nonHermitian" && (
            <>
              <PhysicsSlider
                label={t("physics.lossA")}
                value={parameters.lossA}
                min={0}
                max={2}
                step={0.02}
                unit="τ⁻¹"
                onChange={(lossA) => update({ lossA })}
              />
              <PhysicsSlider
                label={t("physics.lossB")}
                value={parameters.lossB}
                min={0}
                max={2}
                step={0.02}
                unit="τ⁻¹"
                onChange={(lossB) => update({ lossB })}
              />
            </>
          )}
          <label className="phy-select">
            {t("physics.initial")}
            <select
              value={parameters.initial}
              aria-label={t("physics.initial")}
              onChange={(event) =>
                update({ initial: event.target.value as InitialState })
              }
            >
              {(["a", "b", "symmetric", "antisymmetric"] as const).map(
                (item) => (
                  <option key={item} value={item}>
                    {t(
                      item === "a"
                        ? "physics.onlyA"
                        : item === "b"
                          ? "physics.onlyB"
                          : `physics.${item}`,
                    )}
                  </option>
                ),
              )}
            </select>
          </label>
          <details>
            <summary>{t("physics.advanced")}</summary>
            <PhysicsSlider
              label={t("physics.duration")}
              value={duration}
              min={8}
              max={32}
              step={1}
              unit="τ"
              onChange={(value) => {
                reset();
                setDuration(value);
              }}
            />
          </details>
        </aside>
      </div>
      <details
        className="phy-glass phy-model"
        onToggle={(event) => setShowEigen(event.currentTarget.open)}
      >
        <summary>{t("physics.eigen")}</summary>
        {showEigen && <EigenPlane config={config} />}
      </details>
      <details className="phy-glass phy-model">
        <summary>{t("physics.assumptions")}</summary>
        <div className="phy-equation">
          H = [ Δω/2 − iγ₁/2, g ; g, −Δω/2 − iγ₂/2 ]
        </div>
        <p>{t("physics.dynamicsExplain")}</p>
        <p>{t("physics.normExplain")}</p>
        <p>{t("physics.numericalExplain")}</p>
        <div className="phy-equation">dN/dτ = −γ₁|a|² − γ₂|b|² ≤ 0</div>
        <a
          href="https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.expm.html"
          target="_blank"
          rel="noopener noreferrer"
        >
          {t("physics.references")} · Matrix exponential ↗
        </a>
      </details>
    </section>
  );
}
