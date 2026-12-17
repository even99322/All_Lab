import { useMemo, useState } from "react";
import { useCompactPhysics } from "./responsive";
import { useI18n } from "../../i18n/useI18n";
import {
  amplitudeDb,
  defaultDip,
  powerBalance,
  propagationPhase,
  scattering,
  transmissionSpectrum,
  type DipConfig,
  type Scatterer,
} from "./transmission";
import { PhysicsSlider } from "./controls";
import { ScientificPlot } from "./ScientificPlot";

export function TransmissionDip() {
  const { t } = useI18n();
  const compact = useCompactPhysics();
  const [config, setConfig] = useState(defaultDip);
  const [reference, setReference] = useState<DipConfig | null>(null);
  const [inspected, setInspected] = useState(0);
  const spectrum = useMemo(() => transmissionSpectrum(config), [config]);
  const old = useMemo(
    () => (reference ? transmissionSpectrum(reference) : null),
    [reference],
  );
  const result = scattering(inspected, config),
    balance = powerBalance(result);
  const update = (change: Partial<DipConfig>) =>
    setConfig((previous) => ({ ...previous, ...change }));
  const center = (which: "first" | "second", change: Partial<Scatterer>) =>
    setConfig((previous) => ({
      ...previous,
      [which]: { ...previous[which], ...change },
    }));
  const phase =
    ((((propagationPhase(0, config) * 180) / Math.PI) % 360) + 360) % 360;
  return (
    <section className="phy-module" aria-label={t("physics.dipTitle")}>
      <header className="phy-module-heading">
        <div>
          <span className="phy-kicker">01 / {t("physics.stationary")}</span>
          <h2>{t("physics.dipTitle")}</h2>
          <p>{t("physics.dipSubtitle")}</p>
        </div>
        <span className="phy-model-badge">{t("physics.modelBadge")}</span>
      </header>
      <div className="phy-system phy-glass">
        <div className="phy-section-heading">
          <h3>{t("physics.system")}</h3>
          <div
            className="phy-toggle"
            role="group"
            aria-label={t("physics.dipTitle")}
          >
            {(["single", "double"] as const).map((mode) => (
              <button
                key={mode}
                aria-pressed={config.mode === mode}
                onClick={() => update({ mode })}
              >
                {t(`physics.${mode}`)}
              </button>
            ))}
          </div>
        </div>
        <svg
          viewBox={compact ? "0 0 320 210" : "0 0 900 210"}
          role="img"
          aria-label={t("physics.dipDiagram")}
          className="phy-waveguide"
        >
          <path
            d={compact ? "M20 83H300M20 103H300" : "M72 83H828M72 103H828"}
            className="phy-guide-edge"
          />
          <path
            d={compact ? "M20 93H300" : "M72 93H828"}
            className="phy-guide-core"
          />
          <text x={compact ? 10 : 40} y="53">
            Port 1
          </text>
          <text x={compact ? 250 : 800} y="53">
            Port 2
          </text>
          <path
            d={
              compact
                ? "m40 65 12 8-12 8m225-16 12 8-12 8"
                : "m160 65 12 8-12 8m545-16 12 8-12 8"
            }
            className="phy-direction"
          />
          {[0, ...(config.mode === "double" ? [1] : [])].map((index) => {
            const x =
              config.mode === "single"
                ? compact
                  ? 160
                  : 450
                : (compact ? 100 : 280) +
                  (index === 0
                    ? 0
                    : config.distanceMm * (compact ? 1.25 : 3.6));
            const cy = config.mode === "single" ? 93 : index === 0 ? 43 : 153;
            return (
              <g
                key={index}
                data-scatterer={index}
                data-position={index === 0 ? 0 : config.distanceMm}
              >
                <path d={`M${x} ${cy}V93`} className="phy-guide-edge" />
                <circle
                  cx={x}
                  cy={cy}
                  r="22"
                  className={`phy-yig phy-yig-${index}`}
                />
                <circle cx={x} cy={cy} r="31" className="phy-yig-outline" />
                <text x={x + 39} y={cy + 5} textAnchor="middle">
                  YIG {index + 1}
                </text>
                <text
                  x={x}
                  y={config.mode === "single" ? 156 : index === 0 ? 12 : 203}
                  textAnchor="middle"
                >
                  X{index + 1} {index === 0 ? "= 0" : "= L"}
                </text>
              </g>
            );
          })}
        </svg>
        <div className="phy-system-meta">
          <span>f₀ = {config.carrierGHz.toFixed(3)} GHz</span>
          {config.mode === "double" && (
            <>
              <span>L = {config.distanceMm.toFixed(1)} mm</span>
              <span>φ(f₀) = {phase.toFixed(1)}°</span>
            </>
          )}
        </div>
      </div>
      <div className="phy-experiment-grid">
        <section className="phy-glass phy-spectrum">
          <div className="phy-section-heading">
            <div>
              <span className="phy-kicker">
                S₂₁ · {t("physics.spectrumSource")}
              </span>
              <h3>{t("physics.spectrum")}</h3>
            </div>
            <button
              onClick={() =>
                setReference({
                  ...config,
                  first: { ...config.first },
                  second: { ...config.second },
                })
              }
            >
              {t("physics.saveReference")}
            </button>
            {reference && (
              <button onClick={() => setReference(null)}>
                {t("physics.clearReference")}
              </button>
            )}
          </div>
          <ScientificPlot
            title={t("physics.spectrum")}
            curves={[
              {
                id: "transmission",
                label: t("physics.current"),
                points: spectrum,
                color: 1,
              },
              ...(old
                ? [
                    {
                      id: "reference",
                      label: t("physics.reference"),
                      points: old,
                      color: 2,
                      dashed: true,
                    },
                  ]
                : []),
            ]}
            xMin={config.carrierGHz - config.spanMHz / 2000}
            xMax={config.carrierGHz + config.spanMHz / 2000}
            yMin={-60}
            yMax={0}
            xLabel={t("physics.frequency")}
            yLabel={t("physics.amplitude")}
            formatX={(value) => value.toFixed(4)}
            onInspect={(frequency) =>
              setInspected((frequency - config.carrierGHz) * 1000)
            }
          />
          <div className="phy-power" aria-label={t("physics.powerExplain")}>
            <span>
              {t("physics.transmitted")}
              <strong>{balance.transmitted.toFixed(4)}</strong>
            </span>
            <span>
              {t("physics.reflected")}
              <strong>{balance.reflected.toFixed(4)}</strong>
            </span>
            <span>
              {t("physics.absorbed")}
              <strong>{Math.max(0, balance.absorbed).toFixed(4)}</strong>
            </span>
          </div>
          <p className="phy-footnote">
            {t("physics.floor")} · {t("physics.hover")}
          </p>
          <output className="phy-scalar-readout">
            {(config.carrierGHz + inspected / 1000).toFixed(5)} GHz ·{" "}
            {amplitudeDb(result.t).toFixed(2)} dB
          </output>
        </section>
        <aside className="phy-glass phy-controls">
          <h3>{t("physics.controls")}</h3>
          {(
            ["first", ...(config.mode === "double" ? ["second"] : [])] as (
              "first" | "second"
            )[]
          ).map((which, index) => (
            <fieldset key={which}>
              <legend>YIG {index + 1}</legend>
              <PhysicsSlider
                label={`YIG ${index + 1} · ${t("physics.resonance")}`}
                value={config[which].resonance}
                min={-12}
                max={12}
                step={0.1}
                unit="MHz"
                onChange={(resonance) => center(which, { resonance })}
              />
              <PhysicsSlider
                label={`YIG ${index + 1} · κₑ/2π`}
                value={config[which].coupling}
                min={0}
                max={12}
                step={0.1}
                unit="MHz"
                onChange={(coupling) => center(which, { coupling })}
              />
            </fieldset>
          ))}
          {config.mode === "double" && (
            <PhysicsSlider
              label={t("physics.distance")}
              value={config.distanceMm}
              min={0}
              max={120}
              step={0.1}
              unit="mm"
              onChange={(distanceMm) => update({ distanceMm })}
            />
          )}
          <details>
            <summary>{t("physics.advanced")}</summary>
            {(
              ["first", ...(config.mode === "double" ? ["second"] : [])] as (
                "first" | "second"
              )[]
            ).map((which, index) => (
              <PhysicsSlider
                key={which}
                label={`YIG ${index + 1} · γᵢ/2π`}
                value={config[which].loss}
                min={0}
                max={8}
                step={0.05}
                unit="MHz"
                onChange={(loss) => center(which, { loss })}
              />
            ))}
            <PhysicsSlider
              label={t("physics.span")}
              value={config.spanMHz}
              min={30}
              max={80}
              step={1}
              unit="MHz"
              onChange={(spanMHz) => update({ spanMHz })}
            />
            {config.mode === "double" && (
              <PhysicsSlider
                label={t("physics.velocity")}
                value={config.velocity / 1e8}
                min={1}
                max={3}
                step={0.05}
                unit="×10⁸ m/s"
                onChange={(value) => update({ velocity: value * 1e8 })}
              />
            )}
          </details>
        </aside>
      </div>
      <details className="phy-model phy-glass">
        <summary>{t("physics.assumptions")}</summary>
        <p>{t("physics.dipExplain")}</p>
        <p>{t("physics.rateExplain")}</p>
        <div className="phy-equation">{t("physics.singleEquation")}</div>
        <div className="phy-equation">{t("physics.doubleEquation")}</div>
        <p>{t("physics.phaseExplain")}</p>
        <p>{t("physics.samplingExplain")}</p>
        <p>{t("physics.dbExplain")}</p>
        <p>{t("physics.powerExplain")}</p>
        <a
          href="https://doi.org/10.1364/JOSAA.20.000569"
          target="_blank"
          rel="noopener noreferrer"
        >
          {t("physics.references")} · Temporal coupled-mode theory ↗
        </a>
      </details>
    </section>
  );
}
