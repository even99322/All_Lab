import { GlassRange } from "../../components/controls/GlassRange";
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { ScaleNotice } from "../../components/feedback/ScaleNotice";
import { routePaths } from "../../routes/routeDefinitions";
import { canUseWebGL, useReducedMotion } from "../experimental-setup/support";
import { LabScene, type LabView } from "./LabScene";
import { TraceDisplay } from "./TraceDisplay";
import { DcConsole, Gs200Face } from "./DcConsole";
import { operatePair, type SourceAction } from "./model";
import {
  advanceBias,
  calculateTrace,
  clamp,
  initialSettings,
  magnetCurrent,
  MAX_CURRENT_MA,
  modeFrequency,
  relativeCoupling,
  snapshot,
  validateSweep,
  type Axis,
  type BiasChannel,
  type LabSettings,
  type PowerAction,
} from "./model";
import "./interactive-lab.css";

const TheoryStudio = lazy(() => import("../physics-lab/TheoryStudio"));

function CurrentSource({
  channel,
  index,
  update,
  focus,
}: {
  channel: BiasChannel;
  index: number;
  update: (index: number, action: PowerAction) => void;
  focus: (index: number) => void;
}) {
  const { t } = useI18n();
  const toggle = (action: PowerAction) => update(index, action);
  return (
    <article
      className="il-source"
      data-dc={index + 1}
      data-output={channel.output}
    >
      <div className="il-source__name">
        <span>DC {index + 1}</span>
        <span>{t(index % 2 === 0 ? "lab.upperDc" : "lab.lowerDc")}</span>
      </div>
      <button
        className="il-source-face-button"
        aria-label={`DC ${index + 1} ${t("lab.openConsole")}`}
        onClick={() => focus(index)}
      >
        <Gs200Face source={channel} index={index} />
      </button>
      <div className="il-source__screen">
        <span>
          {t(channel.mode === "current" ? "lab.current" : "lab.voltageValue")}
        </span>
        <output aria-label={`DC ${index + 1} ${t("lab.current")}`}>
          {channel.level.toFixed(3)}
          <small>{channel.mode === "current" ? "mA" : "V"}</small>
        </output>
        <div>
          <span>{channel.remote ? "REMOTE" : "LOCAL"}</span>
          <span>
            LIMIT {channel.limit} {channel.mode === "current" ? "V" : "mA"}
          </span>
        </div>
      </div>
      <div className="il-source__switches">
        <button
          aria-label={`DC ${index + 1} Power`}
          aria-pressed={channel.power}
          onClick={() => toggle("power")}
        >
          {t("lab.power")} <i />
        </button>
        <button
          aria-label={`DC ${index + 1} Output`}
          aria-pressed={channel.output}
          onClick={() => toggle("output")}
        >
          {t("lab.output")} <i />
        </button>
      </div>
    </article>
  );
}

export function InteractiveLabPage({
  renderTheory,
  selectedArea,
  onAreaChange,
}: {
  renderTheory?: (active: boolean) => ReactNode;
  selectedArea?: "theory" | "experiment";
  onAreaChange?: (area: "theory" | "experiment") => void;
} = {}) {
  const { t } = useI18n();
  const [settings, setSettings] = useState<LabSettings>(initialSettings);
  const [theoryVisited, setTheoryVisited] = useState(selectedArea === "theory");
  const [localArea, setLocalArea] = useState<"theory" | "experiment">(
    "experiment",
  );
  const area = selectedArea ?? localArea;
  const setArea = (next: "theory" | "experiment") => {
    setLocalArea(next);
    onAreaChange?.(next);
  };
  const [control, setControl] = useState<
    "apparatus" | "dc" | "position" | "sweep"
  >("apparatus");
  const controlScroll = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState(0);
  const [selectedDc, setSelectedDc] = useState(0);
  const [view, setView] = useState<LabView>("overview");
  const [resetKey, setResetKey] = useState(0);
  const [failed, setFailed] = useState(false);
  const [diagram, setDiagram] = useState(false);
  const [waveMotion, setWaveMotion] = useState(true);
  const [live, setLive] = useState(true);
  const [held, setHeld] = useState<LabSettings | null>(null);
  const [marker, setMarker] = useState(5.0125);
  const [progress, setProgress] = useState(1);
  const [draftStart, setDraftStart] = useState("5.0025"),
    [draftStop, setDraftStop] = useState("5.0225");
  const [sweepError, setSweepError] = useState(false);
  const [active, setActive] = useState(true);
  const [visible, setVisible] = useState(true);
  const sceneRef = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const reduced = useReducedMotion();
  const webgl = useMemo(() => canUseWebGL(), []);
  const onFailure = useCallback(() => setFailed(true), []);
  const effective = live || !held ? settings : held;
  const points = useMemo(() => calculateTrace(effective), [effective]);
  const minimum = points.reduce(
    (lowest, point) => (point.db < lowest.db ? point : lowest),
    points[0]!,
  );
  const ramping = settings.channels.some(
    (channel) =>
      channel.power &&
      channel.output &&
      Math.abs(channel.level - channel.target) > 1e-9,
  );
  const modes = [modeFrequency(settings, 0), modeFrequency(settings, 1)];
  const outOfWindow = modes.every(
    (frequency) => frequency < settings.start || frequency > settings.stop,
  );
  const noBias = settings.channels.every((channel) => !channel.output);

  useEffect(() => {
    const change = () => setActive(!document.hidden);
    document.addEventListener("visibilitychange", change);
    return () => document.removeEventListener("visibilitychange", change);
  }, []);
  useEffect(() => {
    if (!sceneRef.current || typeof IntersectionObserver === "undefined")
      return;
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(entry?.isIntersecting ?? false),
      { rootMargin: "80px" },
    );
    observer.observe(sceneRef.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!ramping || !active || area !== "experiment") return;
    const interval = setInterval(() => setSettings(advanceBias), 40);
    return () => clearInterval(interval);
  }, [ramping, active, area]);
  useEffect(
    () => () => {
      if (timer.current) clearInterval(timer.current);
    },
    [],
  );

  const updateChannel = (index: number, action: PowerAction) =>
    setSettings((previous) =>
      operatePair(previous, index, { type: "key", value: action }),
    );
  const updatePosition = (axis: Axis, value: number) =>
    setSettings((previous) => ({
      ...previous,
      positions: previous.positions.map((position, index) =>
        index === selected ? { ...position, [axis]: value } : position,
      ) as LabSettings["positions"],
    }));
  const scan = () => {
    if (timer.current) clearInterval(timer.current);
    const captured = snapshot(settings);
    setLive(false);
    setHeld(captured);
    if (reduced) {
      setProgress(1);
      return;
    }
    setProgress(0);
    const duration =
      500 + Math.min(2300, (captured.points / captured.ifBandwidth) * 800);
    const started = performance.now();
    timer.current = setInterval(() => {
      const fraction = Math.min(1, (performance.now() - started) / duration);
      setProgress(fraction);
      if (fraction === 1 && timer.current) {
        clearInterval(timer.current);
        timer.current = null;
      }
    }, 40);
  };
  const resume = () => {
    if (timer.current) {
      clearInterval(timer.current);
      timer.current = null;
    }
    setProgress(1);
    setLive(true);
  };
  const applySweep = () => {
    const start = Number(draftStart),
      stop = Number(draftStop);
    if (
      !draftStart.trim() ||
      !draftStop.trim() ||
      !validateSweep(start, stop)
    ) {
      setSweepError(true);
      return;
    }
    setSweepError(false);
    setMarker((start + stop) / 2);
    setSettings((previous) => ({ ...previous, start, stop }));
  };
  const centerModes = () => {
    const start = clamp(Math.min(...modes) - 0.01, 0.01, 29.98);
    const stop = clamp(Math.max(...modes) + 0.01, start + 0.001, 30);
    setSettings((previous) => ({ ...previous, start, stop }));
    setDraftStart(start.toFixed(6));
    setDraftStop(stop.toFixed(6));
    setMarker((start + stop) / 2);
    setSweepError(false);
  };
  const animate =
    waveMotion && active && visible && !reduced && area === "experiment";
  return (
    <main className="page-main directory-page il-page">
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("workspace.page.interactiveLab.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <div
        className="il-area-switch il-glass"
        role="tablist"
        aria-label={t("lab.areas")}
      >
        {(["theory", "experiment"] as const).map((item, index) => (
          <button
            key={item}
            id={`lab-area-${item}`}
            role="tab"
            aria-selected={area === item}
            aria-controls={`lab-panel-${item}`}
            tabIndex={area === item ? 0 : -1}
            onClick={() => {
              if (item === "theory") setTheoryVisited(true);
              setArea(item);
            }}
            onKeyDown={(event) => {
              if (
                !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)
              )
                return;
              event.preventDefault();
              const next =
                event.key === "Home"
                  ? "theory"
                  : event.key === "End"
                    ? "experiment"
                    : item === "theory"
                      ? "experiment"
                      : "theory";
              if (next === "theory") setTheoryVisited(true);
              setArea(next);
              document.getElementById(`lab-area-${next}`)?.focus();
            }}
          >
            <span>{t(`lab.${item}`)}</span>
            <small>0{index + 1}</small>
          </button>
        ))}
      </div>
      <section
        id="lab-panel-theory"
        className="il-area-panel"
        role="tabpanel"
        aria-labelledby="lab-area-theory"
        hidden={area !== "theory"}
      >
        <header className="il-hero">
          <div>
            <p className="eyebrow">QEL / PHYSICS</p>
            <h1>{t("workspace.page.interactiveLab.title")}</h1>
            <h2>{t("lab.theory")}</h2>
          </div>
        </header>
        {(theoryVisited || area === "theory") &&
          (renderTheory ? (
            renderTheory(area === "theory")
          ) : (
            <Suspense
              fallback={<p role="status">{t("physics.physicsLoading")}</p>}
            >
              <TheoryStudio active={area === "theory"} />
            </Suspense>
          ))}
      </section>
      <section
        id="lab-panel-experiment"
        className="il-area-panel"
        role="tabpanel"
        aria-labelledby="lab-area-experiment"
        hidden={area !== "experiment"}
      >
        <header className="il-hero">
          <div>
            <p className="eyebrow">{t("lab.eyebrow")}</p>
            <h1>{t("workspace.page.interactiveLab.title")}</h1>
            <h2>{t("lab.headline")}</h2>
            <p>{t("lab.intro")}</p>
            <p className="il-frequency-reference">
              {t("lab.experimentFrequency")}
            </p>
          </div>
          <div className="il-hero__stamp">
            <span className="il-status">
              <i /> LOCAL SIMULATION
            </span>
            <span>{t("lab.simulation")}</span>
            <small>02 YIG · 02 MAGNETS · 04 DC</small>
          </div>
        </header>
        <div className="il-workbench il-workbench--focus">
          <div className="il-control-column">
            <div
              className="il-control-tabs"
              role="tablist"
              aria-label={t("lab.controlSections")}
            >
              {(["apparatus", "dc", "position", "sweep"] as const).map(
                (id, index, all) => (
                  <button
                    key={id}
                    id={`lab-control-${id}`}
                    type="button"
                    role="tab"
                    aria-selected={control === id}
                    aria-controls={`lab-controls-${id}`}
                    tabIndex={control === id ? 0 : -1}
                    onClick={() => {
                      setControl(id);
                      controlScroll.current?.scrollTo?.({ top: 0 });
                    }}
                    onKeyDown={(event) => {
                      const next =
                        event.key === "ArrowRight"
                          ? (index + 1) % all.length
                          : event.key === "ArrowLeft"
                            ? (index + all.length - 1) % all.length
                            : event.key === "Home"
                              ? 0
                              : event.key === "End"
                                ? all.length - 1
                                : null;
                      if (next === null) return;
                      event.preventDefault();
                      setControl(all[next]!);
                      controlScroll.current?.scrollTo?.({ top: 0 });
                      document
                        .getElementById(`lab-control-${all[next]}`)
                        ?.focus();
                    }}
                  >
                    {t(
                      `lab.control${id === "apparatus" ? "Apparatus" : id === "dc" ? "Dc" : id === "position" ? "Position" : "Sweep"}`,
                    )}
                  </button>
                ),
              )}
            </div>
            <div
              className="il-controls"
              ref={controlScroll}
              role="region"
              aria-label={t("lab.controlsRegion")}
              tabIndex={0}
            >
              <div
                className="il-control-panel"
                id="lab-controls-apparatus"
                role="tabpanel"
                aria-labelledby="lab-control-apparatus"
                hidden={control !== "apparatus"}
              >
                <section
                  className="il-glass il-apparatus"
                  aria-label={t("lab.stageTitle")}
                >
                  <div className="il-panel-heading">
                    <div>
                      <span className="il-kicker">01 / APPARATUS</span>
                      <h2>{t("lab.stageTitle")}</h2>
                    </div>
                    <button
                      className="il-icon-button"
                      aria-label={t("lab.resetView")}
                      onClick={() => {
                        setView("overview");
                        setDiagram(false);
                        setResetKey((value) => value + 1);
                      }}
                    >
                      <Icon name="rotate" />
                    </button>
                  </div>
                  <div className="il-stage" ref={sceneRef}>
                    <LabScene
                      settings={settings}
                      selected={selected}
                      onSelect={setSelected}
                      view={view}
                      resetKey={resetKey}
                      animate={animate}
                      visible={visible && active && area === "experiment"}
                      onFailure={onFailure}
                      fallback={diagram || failed || !webgl}
                    />
                    <div className="il-stage__ends">
                      <span>← {t("lab.input")}</span>
                      <span>{t("lab.mirror")} ↶</span>
                    </div>
                    <div className="il-stage__stamp">{t("lab.fourDc")}</div>
                    <ScaleNotice className="il-stage__scale" />
                  </div>
                  <div className="il-scene-tools">
                    <div
                      className="il-segment"
                      role="group"
                      aria-label={t("lab.selected")}
                    >
                      {[0, 1].map((index) => (
                        <button
                          key={index}
                          aria-pressed={selected === index}
                          className={`il-yig-${index + 1}`}
                          onClick={() => setSelected(index)}
                        >
                          {t(index === 0 ? "lab.yig1" : "lab.yig2")}
                        </button>
                      ))}
                    </div>
                    <button
                      className="il-icon-button"
                      disabled={reduced}
                      aria-label={t(
                        waveMotion ? "lab.motionOn" : "lab.motionOff",
                      )}
                      aria-pressed={!waveMotion}
                      onClick={() => setWaveMotion((value) => !value)}
                    >
                      <Icon name={waveMotion ? "pause" : "play"} />
                    </button>
                  </div>
                  <div className="il-view-tools">
                    {(["overview", "top", "macro"] as const).map((item) => (
                      <button
                        key={item}
                        aria-pressed={view === item && !diagram}
                        onClick={() => {
                          setView(item);
                          setDiagram(false);
                        }}
                      >
                        {t(`lab.${item}`)}
                      </button>
                    ))}
                    <button
                      aria-pressed={diagram}
                      onClick={() => setDiagram((value) => !value)}
                    >
                      {t(diagram ? "lab.model" : "lab.diagram")}
                    </button>
                  </div>
                </section>
              </div>
              <div
                className="il-control-panel"
                id="lab-controls-dc"
                role="tabpanel"
                aria-labelledby="lab-control-dc"
                hidden={control !== "dc"}
              >
                <DcConsole
                  active={area === "experiment" && control === "dc"}
                  index={selectedDc}
                  source={settings.channels[selectedDc]!}
                  select={(index) => {
                    setSelectedDc(index);
                    setSelected(Math.floor(index / 2));
                  }}
                  act={(action: SourceAction, software = false) =>
                    setSettings((previous) =>
                      operatePair(previous, selectedDc, action, software),
                    )
                  }
                />
                <details className="il-bias-overview">
                  <summary>{t("lab.biasOverview")}</summary>{" "}
                  <section className="il-bias" aria-label={t("lab.biasTitle")}>
                    <div className="il-panel-heading">
                      <div>
                        <span className="il-kicker">02 / {t("lab.bias")}</span>
                        <h2>{t("lab.biasTitle")}</h2>
                      </div>
                      <span className="il-small-chip">4 × DC</span>
                    </div>
                    <div className="il-bank-choice">
                      <button
                        onClick={() => {
                          setSelected(0);
                          setSelectedDc(0);
                        }}
                      >
                        {t("lab.tune1")}
                      </button>
                      <button
                        onClick={() => {
                          setSelected(1);
                          setSelectedDc(2);
                        }}
                      >
                        {t("lab.tune2")}
                      </button>
                    </div>
                    {[0, 1].map((index) => {
                      const field =
                        ((magnetCurrent(settings, index) ?? 0) /
                          MAX_CURRENT_MA) *
                        100;
                      return (
                        <div
                          key={index}
                          className={`il-bank il-yig-${index + 1}`}
                        >
                          <div className="il-bank__heading">
                            <button
                              onClick={() => setSelected(index)}
                              aria-pressed={selected === index}
                            >
                              YIG {index + 1}
                            </button>
                            <span>{t("lab.linked")}</span>
                          </div>
                          <div className="il-source-pair">
                            {[0, 1].map((pole) => (
                              <CurrentSource
                                key={pole}
                                index={index * 2 + pole}
                                channel={settings.channels[index * 2 + pole]!}
                                update={updateChannel}
                                focus={(number) => {
                                  setSelectedDc(Math.floor(number / 2) * 2);
                                  setSelected(Math.floor(number / 2));
                                  document
                                    .getElementById("lab-dc-console")
                                    ?.scrollIntoView({
                                      behavior: reduced ? "auto" : "smooth",
                                      block: "center",
                                    });
                                }}
                              />
                            ))}
                          </div>
                          <div className="il-field-readout">
                            <span>{t("lab.relativeField")}</span>
                            <div
                              className="il-meter"
                              role="meter"
                              aria-label={`YIG ${index + 1} ${t("lab.relativeField")}`}
                              aria-valuemin={0}
                              aria-valuemax={100}
                              aria-valuenow={field}
                            >
                              <i style={{ width: `${field}%` }} />
                            </div>
                            <output>
                              {magnetCurrent(settings, index) === null
                                ? "—"
                                : `${field.toFixed(1)}%`}
                            </output>
                          </div>
                        </div>
                      );
                    })}
                  </section>
                </details>{" "}
              </div>
              <div
                className="il-control-panel"
                id="lab-controls-position"
                role="tabpanel"
                aria-labelledby="lab-control-position"
                hidden={control !== "position"}
              >
                <section
                  className="il-glass il-position"
                  aria-label={t("lab.positionTitle")}
                >
                  <div className="il-panel-heading">
                    <div>
                      <span className="il-kicker">
                        04 / {t("lab.position")}
                      </span>
                      <h2>{t("lab.positionTitle")}</h2>
                    </div>
                    <div
                      className="il-segment"
                      role="group"
                      aria-label={t("lab.selected")}
                    >
                      {[0, 1].map((index) => (
                        <button
                          key={index}
                          aria-label={t(index === 0 ? "lab.yig1" : "lab.yig2")}
                          aria-pressed={selected === index}
                          onClick={() => setSelected(index)}
                        >
                          YIG {index + 1}
                        </button>
                      ))}
                    </div>
                  </div>
                  {(["x", "y", "z"] as const).map((axis) => (
                    <label
                      key={axis}
                      className="il-axis"
                      htmlFor={`lab-${axis}`}
                    >
                      <span>
                        {t(`lab.${axis}`)}
                        <output>{settings.positions[selected]![axis]}%</output>
                      </span>
                      <GlassRange
                        id={`lab-${axis}`}
                        aria-label={`YIG ${selected + 1} ${t(`lab.${axis}`)}`}

                        min={axis === "z" ? 0 : -100}
                        max={100}
                        step={1}
                        value={settings.positions[selected]![axis]}
                        onChange={(event) =>
                          updatePosition(axis, Number(event.target.value))
                        }
                      />
                    </label>
                  ))}
                  <div className="il-coupling">
                    <span>{t("lab.coupling")}</span>
                    <strong>
                      {(
                        relativeCoupling(settings.positions[selected]!) * 100
                      ).toFixed(1)}
                      %
                    </strong>
                    <button
                      className="il-icon-button"
                      aria-label={t("lab.recenter")}
                      onClick={() =>
                        setSettings((previous) => ({
                          ...previous,
                          positions: previous.positions.map(
                            (position, index) =>
                              index === selected
                                ? { x: 0, y: 0, z: 20 }
                                : position,
                          ) as LabSettings["positions"],
                        }))
                      }
                    >
                      <Icon name="reset" />
                    </button>
                  </div>
                  <p className="il-hint">{t("lab.positionHint")}</p>
                </section>
              </div>
              <div
                className="il-control-panel"
                id="lab-controls-sweep"
                role="tabpanel"
                aria-labelledby="lab-control-sweep"
                hidden={control !== "sweep"}
              >
                <section
                  className="il-glass il-frequency"
                  aria-label={t("lab.frequencyTitle")}
                >
                  <div className="il-panel-heading">
                    <div>
                      <span className="il-kicker">05 / VNA</span>
                      <h2>{t("lab.frequencyTitle")}</h2>
                    </div>
                    <span className="il-small-chip">S21</span>
                  </div>
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      applySweep();
                    }}
                  >
                    <div className="il-frequency-fields">
                      <label>
                        {t("lab.start")} / GHz
                        <input
                          type="number"
                          min="0.01"
                          max="30"
                          step="0.000001"
                          value={draftStart}
                          onChange={(event) =>
                            setDraftStart(event.target.value)
                          }
                        />
                      </label>
                      <label>
                        {t("lab.stop")} / GHz
                        <input
                          type="number"
                          min="0.01"
                          max="30"
                          step="0.000001"
                          value={draftStop}
                          onChange={(event) => setDraftStop(event.target.value)}
                        />
                      </label>
                    </div>
                    <div className="il-frequency-fields">
                      <label>
                        {t("lab.points")}
                        <select
                          value={settings.points}
                          onChange={(event) =>
                            setSettings((previous) => ({
                              ...previous,
                              points: Number(event.target.value),
                            }))
                          }
                        >
                          {[101, 401, 1001].map((count) => (
                            <option key={count}>{count}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        {t("lab.bandwidth")}
                        <select
                          value={settings.ifBandwidth}
                          onChange={(event) =>
                            setSettings((previous) => ({
                              ...previous,
                              ifBandwidth: Number(event.target.value),
                            }))
                          }
                        >
                          <option value={100}>100 Hz</option>
                          <option value={1000}>1 kHz</option>
                          <option value={10000}>10 kHz</option>
                        </select>
                      </label>
                    </div>
                    <div className="il-frequency-actions">
                      <button type="submit">{t("lab.setWindow")}</button>
                      <button type="button" onClick={centerModes}>
                        <Icon name="search" />
                        {t("lab.centerModes")}
                      </button>
                    </div>
                    {sweepError && (
                      <p className="il-error" role="alert">
                        {t("lab.sweepInvalid")}
                      </p>
                    )}
                  </form>
                </section>
              </div>
            </div>
          </div>
          <section
            className="il-glass il-response"
            aria-label={t("lab.responseTitle")}
          >
            <div className="il-panel-heading">
              <div>
                <span className="il-kicker">VNA / S21</span>
                <h2>{t("lab.monitorTitle")}</h2>
              </div>
              <span className="il-status">
                <i className={!live ? "il-status--held" : ""} />
                {t(
                  progress < 1
                    ? "lab.scanning"
                    : live
                      ? "lab.preview"
                      : "lab.held",
                )}
              </span>
            </div>
            <TraceDisplay
              settings={effective}
              points={points}
              marker={marker}
              progress={progress}
              onMarker={setMarker}
              actions={
                <>
                  <button
                    className="il-primary"
                    onClick={scan}
                    disabled={progress < 1}
                  >
                    <Icon name="play" />
                    {t("lab.single")}
                  </button>
                  <button
                    aria-pressed={live}
                    onClick={() =>
                      live
                        ? (setHeld(snapshot(settings)), setLive(false))
                        : resume()
                    }
                  >
                    {t(live ? "lab.livePaused" : "lab.live")}
                  </button>
                </>
              }
            />
            <div className="il-response__meta">
              <span>
                {t("lab.minimum")} <strong>{minimum?.db.toFixed(2)} dB</strong>
              </span>
              <span>
                {t("lab.resolution")}{" "}
                <strong>
                  {(
                    ((effective.stop - effective.start) * 1e6) /
                    (effective.points - 1)
                  ).toFixed(1)}{" "}
                  kHz
                </strong>
              </span>
            </div>
            <p className="il-hint" role="status">
              {settings.channels.some(
                (source) => source.output && source.mode === "voltage",
              )
                ? t("lab.voltageNoField")
                : noBias
                  ? t("lab.noBias")
                  : outOfWindow
                    ? t("lab.outOfWindow")
                    : ""}
            </p>
          </section>
        </div>
        <details className="il-about">
          <summary>
            {t("lab.about")}
            <Icon name="arrow" />
          </summary>
          <div>
            <p>{t("lab.aboutBody")}</p>
            <p>{t("lab.modelNote")}</p>
            <nav aria-label={t("lab.about")}>
              <a
                href="https://www.nature.com/articles/s41567-024-02667-x"
                target="_blank"
                rel="noopener noreferrer"
              >
                {t("lab.paper")} ↗
              </a>
              <a
                href="https://media.springernature.com/original/springer-static/esm/art%3A10.1038%2Fs41567-024-02667-x/MediaObjects/41567_2024_2667_MOESM1_ESM.pdf"
                target="_blank"
                rel="noopener noreferrer"
              >
                {t("lab.supplement")} ↗
              </a>
              <Link to={routePaths.workspaceEquipment}>
                {t("lab.equipment")} →
              </Link>
              <Link to={routePaths.experimentalSetup}>
                {t("lab.apparatus")} →
              </Link>
            </nav>
          </div>
        </details>
      </section>
    </main>
  );
}
