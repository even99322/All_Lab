import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { Link } from "react-router-dom";
import { useGSAP } from "@gsap/react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Dialog } from "../../components/feedback/Dialog";
import { Icon } from "../../components/primitives/Icon";
import { useTheme } from "../../theme/useTheme";
import { setupPreview } from "./config/previews";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { canUseWebGL, useReducedMotion } from "./support";
import { createRuntime, nearestStage, stages, storyEnd } from "./config/stages";
import {
  PhotonMagnonDiagram,
  magnonicsReference,
} from "../../components/science/PhotonMagnonDiagram";
import { partCopy, stageCopy, thesisUrl } from "./config/copy";
import type { PartId } from "./config/dimensions";
import { SceneBoundary } from "./SceneBoundary";
import { InstrumentDetail } from "./InstrumentDetail";
import { equipmentUnits, type EquipmentId } from "./config/equipment";
import { InstrumentsCatalog } from "./InstrumentsCatalog";
import "./experimental-setup.css";

gsap.registerPlugin(useGSAP);
const Scene = lazy(() =>
  import("./ExperimentalScene").then((module) => ({
    default: module.ExperimentalScene,
  })),
);
const partStages: Record<PartId, number> = {
  frame: 0,
  magnet: 1,
  upperPole: 2,
  lowerPole: 2,
  waveguide: 2,
  yig: 4,
  holder: 2,
};
const featureParts: PartId[] = [
  "frame",
  "magnet",
  "waveguide",
  "holder",
  "yig",
];
const chapterShort = {
  overview: "setup.overviewShort",
  magnet: "setup.magnetShort",
  assembly: "setup.assemblyShort",
  exploded: "setup.explodedShort",
  yig: "setup.yigShort",
  coupling: "setup.couplingShort",
  instruments: "setup.instrumentsShort",
} as const;
const quantumLabels = [
  { id: "quantumPhoton", label: "setup.photonMode", symbol: "a", detail: true },
  { id: "quantumMagnon", label: "setup.magnonMode", symbol: "m", detail: true },
  { id: "quantumJ", label: "setup.coherent", symbol: "J", detail: true },
  {
    id: "quantumGamma",
    label: "setup.dissipative",
    symbol: "Γ = √κγ",
    detail: true,
  },
  { id: "quantumBeta", label: "setup.photonLoss", symbol: "β", detail: false },
  { id: "quantumAlpha", label: "setup.magnonLoss", symbol: "α", detail: false },
  {
    id: "quantumKappa",
    label: "setup.photonRadiation",
    symbol: "κ",
    detail: false,
  },
  {
    id: "quantumRadiation",
    label: "setup.magnonRadiation",
    symbol: "γ",
    detail: false,
  },
  { id: "quantumWave", label: "setup.travelingWave", symbol: "", detail: true },
] as const;

export function ExperimentalSetupPage() {
  const { t, locale } = useI18n();
  const { resolvedAppearance } = useTheme();
  const reducedMotion = useReducedMotion();
  const root = useRef<HTMLDivElement>(null);
  const story = useRef<HTMLElement>(null);
  const sceneElement = useRef<HTMLDivElement>(null);
  const progressElement = useRef<HTMLDivElement>(null);
  const scrollController = useRef<ScrollTrigger | null>(null);
  const runtime = useRef(createRuntime());
  const stageRef = useRef(0);
  const [stage, setStage] = useState(0);
  const [focusedEquipment, setFocusedEquipment] = useState<EquipmentId | null>(
    null,
  );
  const lastEquipmentTrigger = useRef<HTMLElement | null>(null);
  const equipmentOverviewStop = useRef(0);
  const closeEquipment = useCallback(() => {
    setFocusedEquipment(null);
    const controller = scrollController.current;
    if (controller)
      window.scrollTo({
        top:
          controller.start +
          ((controller.end - controller.start) *
            stages[equipmentOverviewStop.current]!.progress) /
            storyEnd,
        behavior: "auto",
      });
    const trigger = lastEquipmentTrigger.current;
    window.setTimeout(() => {
      if (trigger?.isConnected) trigger.focus({ preventScroll: true });
    }, 300);
  }, []);
  const focusEquipment = (id: EquipmentId) => {
    if (!focusedEquipment) {
      equipmentOverviewStop.current = stage === 0 ? 0 : 6;
      lastEquipmentTrigger.current =
        document.activeElement instanceof HTMLElement
          ? document.activeElement
          : null;
    }
    setExploring(false);
    setPlaying(true);
    setFocusedEquipment(id);
  };
  const [selected, setSelected] = useState<PartId>("waveguide");
  const [labels, setLabels] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const closeInspector = useCallback(
    () => setInspectorOpen(false),
    [setInspectorOpen],
  );
  const [playing, setPlaying] = useState(true);
  const [exploring, setExploring] = useState(false);
  const [active, setActive] = useState(true);
  const [mobile, setMobile] = useState(
    () => typeof window !== "undefined" && window.innerWidth < 700,
  );
  const [available] = useState(canUseWebGL);
  const [failed, setFailed] = useState(false);
  const [ready, setReady] = useState(false);
  const [retry, setRetry] = useState(0);
  const onReady = useCallback(() => setReady(true), []);
  const onFailure = useCallback(() => setFailed(true), []);
  const is3D = available && !failed;

  useEffect(() => {
    runtime.current.focusedEquipment = focusedEquipment;
    runtime.current.inspectionTime = 0;
    runtime.current.invalidate();
    if (!focusedEquipment) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeEquipment();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [focusedEquipment, closeEquipment]);
  useEffect(() => {
    runtime.current.playing = playing;
    runtime.current.exploring = exploring;
    runtime.current.reducedMotion = reducedMotion;
    runtime.current.invalidate();
  }, [playing, exploring, reducedMotion]);
  useEffect(() => {
    const update = () => {
      const header =
        document.querySelector(".site-header")?.getBoundingClientRect()
          .height ?? 76;
      root.current?.style.setProperty("--setup-header-offset", header + "px");
      setMobile(window.innerWidth < 700);
      if (typeof window.matchMedia === "function") ScrollTrigger.refresh();
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);
  useEffect(() => {
    const element = sceneElement.current;
    if (!element || typeof IntersectionObserver === "undefined") return;
    let inView = true;
    const update = () => setActive(inView && !document.hidden);
    const observer = new IntersectionObserver(
      (entries) => {
        inView = entries[0]?.isIntersecting ?? false;
        update();
      },
      { threshold: 0.02 },
    );
    observer.observe(element);
    document.addEventListener("visibilitychange", update);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  useGSAP(
    () => {
      if (!story.current || typeof window.matchMedia !== "function") return;
      gsap.registerPlugin(ScrollTrigger);
      const driver = runtime.current;
      const timeline = gsap.timeline({
        scrollTrigger: {
          trigger: story.current,
          start: () =>
            "top " +
            (document.querySelector(".site-header")?.getBoundingClientRect()
              .height ?? 76) +
            "px",
          end: "bottom bottom",
          scrub: reducedMotion ? true : 0.65,
          invalidateOnRefresh: true,
        },
      });
      timeline.fromTo(
        driver,
        { progress: 0 },
        {
          progress: storyEnd,
          immediateRender: false,
          duration: storyEnd,
          ease: "none",
          onUpdate: () => {
            const index = nearestStage(driver.progress);
            if (index !== stageRef.current) {
              stageRef.current = index;
              setStage(index);
            }
            const percent = Math.round((driver.progress / storyEnd) * 100);
            progressElement.current?.setAttribute(
              "aria-valuenow",
              String(percent),
            );
            root.current?.style.setProperty("--setup-progress", percent + "%");
            driver.invalidate();
          },
        },
      );
      if (!reducedMotion)
        timeline.fromTo(
          ".setup-copy",
          { opacity: 1, y: 0 },
          {
            opacity: 0,
            y: -22,
            duration: 0.075,
            immediateRender: false,
            ease: "power1.out",
          },
          0.045,
        );
      scrollController.current = timeline.scrollTrigger ?? null;
      return () => {
        scrollController.current = null;
      };
    },
    { scope: root, dependencies: [reducedMotion], revertOnUpdate: true },
  );

  const goToStage = useCallback(
    (index: number) => {
      const target = Math.max(0, Math.min(stages.length - 1, index));
      const controller = scrollController.current;
      if (controller) {
        window.scrollTo({
          top:
            controller.start +
            ((controller.end - controller.start) * stages[target]!.progress) /
              storyEnd,
          behavior: reducedMotion ? "auto" : "smooth",
        });
      } else {
        stageRef.current = target;
        setStage(target);
        runtime.current.progress = stages[target]!.progress;
        runtime.current.invalidate();
      }
    },
    [reducedMotion],
  );
  const selectPart = (part: PartId) => {
    setSelected(part);
    setInspectorOpen(true);
  };
  const reset = () => {
    setFocusedEquipment(null);
    setExploring(false);
    setPlaying(true);
    goToStage(0);
  };
  const stageInfo = stages[stage]!;
  const copy = stageCopy[stageInfo.id];
  const fallback = (
    <div className="setup-fallback" role="status">
      {stage === 5 && !focusedEquipment ? (
        <PhotonMagnonDiagram locale={locale} />
      ) : (
        <img
          src={
            focusedEquipment === "code-generator"
              ? "/people/code-generator-1.png"
              : focusedEquipment
                ? setupPreview(
                    "instrument-" +
                      equipmentUnits.find(
                        (unit) => unit.id === focusedEquipment,
                      )!.kind,
                    resolvedAppearance,
                  )
                : setupPreview(stageInfo.id, resolvedAppearance)
          }
          alt={t("setup.renderAlt")}
          onError={(event) => {
            event.currentTarget.hidden = true;
          }}
        />
      )}
      <div>
        <Icon name="monitor" />
        <p>{t(failed ? "setup.lost" : "setup.unavailable")}</p>
        {failed && (
          <button
            type="button"
            className="ui-button"
            onClick={() => {
              setFailed(false);
              setReady(false);
              setRetry((value) => value + 1);
            }}
          >
            {t("setup.retry")}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <main
      className="setup-experience"
      ref={root}
      data-stage={stageInfo.id}
      data-inspecting={!!focusedEquipment}
    >
      <section
        className="setup-story"
        ref={story}
        aria-label={t("setup.title")}
      >
        <div className="setup-pin">
          <div className="setup-routebar">
            <Breadcrumb
              items={[
                {
                  label: t("public.page.research.title"),
                  href: routePaths.research,
                },
                { label: t("setup.title") },
              ]}
              label={t("navigation.breadcrumbLabel")}
              renderLink={(href, children) => <Link to={href}>{children}</Link>}
            />
            <span className="setup-prototype">
              <span className="preview-dot" />
              {t("setup.prototype")}
            </span>
          </div>
          <div
            className={
              "setup-layout" +
              (focusedEquipment ? " is-instrument-focus" : "") +
              (focusedEquipment === "code-generator"
                ? " is-code-generator-focus"
                : "")
            }
            data-instrument-focus={focusedEquipment ?? ""}
          >
            <div
              className={"setup-scene" + (exploring ? " is-exploring" : "")}
              ref={sceneElement}
              data-stage={stageInfo.id}
              aria-label={t("setup.renderAlt")}
            >
              {is3D ? (
                <SceneBoundary
                  key={retry}
                  fallback={fallback}
                  onFailure={onFailure}
                >
                  <Suspense
                    fallback={
                      <p className="setup-loading" role="status">
                        {t("setup.loading")}
                      </p>
                    }
                  >
                    <Scene
                      runtime={runtime}
                      focusedEquipment={focusedEquipment}
                      active={active}
                      reducedMotion={reducedMotion}
                      exploring={exploring}
                      playing={
                        playing &&
                        ((stage >= 1 && stage <= 5) ||
                          (!!focusedEquipment &&
                            focusedEquipment !== "code-generator"))
                      }
                      mobile={mobile}
                      onSelect={selectPart}
                      onReady={onReady}
                      onFailure={onFailure}
                    />
                  </Suspense>
                </SceneBoundary>
              ) : (
                fallback
              )}
              {is3D && !ready && (
                <p className="setup-loading" role="status">
                  {t("setup.loading")}
                </p>
              )}
              <div
                className="setup-annotations"
                aria-label={t("setup.annotationGroup")}
                hidden={!is3D || !!focusedEquipment}
              >
                {(["magnet", "waveguide", "yig", "holder"] as PartId[]).map(
                  (part) => {
                    const visible =
                      part === "magnet"
                        ? stage > 0 && stage < 4
                        : part === "upperPole" || part === "lowerPole"
                          ? stage > 0 && stage < 4
                          : part === "waveguide"
                            ? stage < 4
                            : part === "holder"
                              ? stage < 4
                              : stage >= 2 && stage !== 5;
                    return (
                      <button
                        key={part}
                        type="button"
                        className="setup-label"
                        data-part={part}
                        hidden={
                          !visible ||
                          (!labels && !(part === "yig" && stage === 5))
                        }
                        aria-pressed={selected === part}
                        aria-label={
                          part === "yig" && stage === 5
                            ? t("setup.magnonMode") + " m̂, m̂†"
                            : t(partCopy[part].title)
                        }
                        onClick={() => selectPart(part)}
                        ref={(element) => {
                          if (element)
                            runtime.current.annotations.set(part, element);
                          else runtime.current.annotations.delete(part);
                        }}
                      >
                        <span className="setup-label__dot" />
                        {stage === 3 &&
                          (part === "upperPole" || part === "lowerPole") && (
                            <span aria-hidden="true">
                              {part === "upperPole" ? "↑" : "↓"}
                            </span>
                          )}
                        {part === "yig" && stage === 5 ? (
                          <>
                            <span className="setup-mode-name">
                              {t("setup.magnonMode")}
                            </span>
                            <span className="setup-mode-symbol">m̂, m̂†</span>
                          </>
                        ) : (
                          t(partCopy[part].title)
                        )}
                      </button>
                    );
                  },
                )}
                {!focusedEquipment &&
                  stage === 5 &&
                  quantumLabels.map(({ id, label, symbol, detail }) => (
                    <span
                      key={id}
                      className={
                        "setup-label setup-quantum-label" +
                        (detail ? "" : " setup-quantum-label--symbol")
                      }
                      data-quantum-label={id}
                      aria-label={t(label)}
                      title={t(label)}
                      ref={(element) => {
                        if (element)
                          runtime.current.annotations.set(id, element);
                        else runtime.current.annotations.delete(id);
                      }}
                    >
                      <span>{symbol || t(label)}</span>
                      {detail && symbol && <small>{t(label)}</small>}
                    </span>
                  ))}
              </div>
              <nav
                className="setup-equipment-labels"
                aria-label={
                  locale === "zh-TW" ? "儀器標籤" : "Instrument labels"
                }
                hidden={
                  !!focusedEquipment || !(stage === 0 || stage === 6) || !is3D
                }
              >
                {equipmentUnits.map((unit) => (
                  <button
                    type="button"
                    key={unit.id}
                    className="setup-equipment-label"
                    data-instrument-label={unit.id}
                    aria-label={unit.label[locale]}
                    onClick={() => focusEquipment(unit.id)}
                    ref={(element) => {
                      if (element)
                        runtime.current.annotations.set(
                          "equipment-" + unit.id,
                          element,
                        );
                      else
                        runtime.current.annotations.delete(
                          "equipment-" + unit.id,
                        );
                    }}
                  >
                    <span aria-hidden="true" /> {unit.label[locale]}
                    <svg
                      className="setup-equipment-leader"
                      aria-hidden="true"
                      width="1"
                      height="1"
                    >
                      <line x1="0" y1="0" x2="0" y2="12" />
                      <circle cx="0" cy="12" r="2" />
                    </svg>
                  </button>
                ))}
              </nav>
              <div
                className="setup-controls liquid-glass"
                role="group"
                aria-label={t("setup.controls")}
              >
                <button
                  type="button"
                  title={t("setup.reset")}
                  aria-label={t("setup.reset")}
                  onClick={reset}
                >
                  <Icon name="reset" />
                </button>
                <button
                  type="button"
                  aria-pressed={labels}
                  aria-label={t("setup.labels")}
                  title={t("setup.labels")}
                  onClick={() => setLabels((value) => !value)}
                >
                  <Icon name="eye" />
                  <span>{t("setup.labels")}</span>
                </button>
                <button
                  type="button"
                  disabled={!is3D || reducedMotion}
                  aria-label={t(playing ? "setup.pause" : "setup.resume")}
                  title={t(playing ? "setup.pause" : "setup.resume")}
                  onClick={() => setPlaying((value) => !value)}
                >
                  <Icon name={playing ? "pause" : "play"} />
                </button>
                <button
                  type="button"
                  disabled={!is3D}
                  aria-pressed={exploring}
                  aria-label={t(
                    exploring ? "setup.followScroll" : "setup.explore",
                  )}
                  title={t(exploring ? "setup.followScroll" : "setup.explore")}
                  onClick={() => setExploring((value) => !value)}
                >
                  <Icon name="rotate" />
                  <span>
                    {t(exploring ? "setup.followScroll" : "setup.explore")}
                  </span>
                </button>
                <button
                  type="button"
                  aria-label={t("setup.inspect")}
                  title={t("setup.inspect")}
                  aria-expanded={inspectorOpen}
                  onClick={() => setInspectorOpen(true)}
                  className="setup-inspect-trigger"
                >
                  <Icon name="book" />
                </button>
              </div>
              {exploring && (
                <p className="setup-mode-note">{t("setup.exploreHint")}</p>
              )}
              {stage === 3 && (
                <p className="setup-scientific-note">
                  {t("setup.explodedNote")}
                </p>
              )}
              {!focusedEquipment && stage === 5 && (
                <p className="setup-scientific-note">{t("setup.schematic")}</p>
              )}
            </div>

            <div className="setup-copy">
              <p className="eyebrow">{t("setup.kicker")}</p>
              <h1>{t("setup.title")}</h1>
              <p className="setup-hero-lead">{t("setup.heroLead")}</p>
              <div className="setup-gesture">
                <span className="setup-scroll-icon" aria-hidden="true" />
                <span>
                  {t(reducedMotion ? "setup.motionNote" : "setup.scroll")}
                </span>
              </div>
            </div>
            <nav className="setup-rail" aria-label={t("setup.stageNavigation")}>
              <h2>{t("setup.stageNavigation")}</h2>
              <div
                className="setup-progress"
                role="progressbar"
                ref={progressElement}
                aria-label={t("setup.stageNavigation")}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(
                  (stageInfo.progress / storyEnd) * 100,
                )}
              >
                <span />
              </div>
              <ol>
                {stages.map((item, index) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      data-stage-index={index}
                      aria-label={`${index + 1}. ${t(stageCopy[item.id].title)}`}
                      title={t(stageCopy[item.id].title)}
                      aria-current={index === stage ? "step" : undefined}
                      onClick={() => goToStage(index)}
                    >
                      <span>
                        <span className="setup-rail__number">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <strong>{t(stageCopy[item.id].title)}</strong>
                      </span>
                    </button>
                  </li>
                ))}
              </ol>
            </nav>
            {focusedEquipment && (
              <InstrumentDetail
                key={focusedEquipment}
                id={focusedEquipment}
                playing={playing}
                animated={is3D && !reducedMotion}
                onClose={closeEquipment}
                onSelect={focusEquipment}
                onPlaying={() => setPlaying((value) => !value)}
              />
            )}
            <div className="setup-caption">
              <span className="setup-caption__number" aria-hidden="true">
                {String(stage + 1).padStart(2, "0")}
              </span>
              <div aria-live="polite" aria-atomic="true">
                <h2>{t(copy.title)}</h2>
                <p className="setup-chapter-summary">
                  {t(chapterShort[stageInfo.id])}
                </p>
                <details className="setup-chapter-detail">
                  <summary>{t("setup.readScene")}</summary>
                  <p>{t(copy.body)}</p>
                </details>
              </div>
              <div className="setup-step-controls">
                <button
                  aria-label={t("setup.previous")}
                  type="button"
                  disabled={stage === 0}
                  onClick={() => goToStage(stage - 1)}
                >
                  <Icon name="arrow" className="setup-arrow-back" />
                </button>
                <span>
                  {stage + 1} / {stages.length}
                </span>
                <button
                  aria-label={t("setup.next")}
                  type="button"
                  disabled={stage === stages.length - 1}
                  onClick={() => goToStage(stage + 1)}
                >
                  <Icon name="arrow" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>
      <InstrumentsCatalog
        onSelect={(id) => {
          goToStage(6);
          focusEquipment(id);
        }}
      />
      <section
        className="setup-principle page-main"
        aria-labelledby="setup-principle-title"
      >
        <div>
          <h2 id="setup-principle-title">{t("setup.principleTitle")}</h2>
          <p>{t("setup.principleBody")}</p>
          <p
            className="setup-principle-equation"
            role="math"
            aria-label={t("setup.modelEquation")}
          >
            H/ħ = ω̃c a†a + ω̃m m†m + (J − iΓ)(a†m + m†a)
          </p>
          <p>{t("setup.rateConvention")}</p>
          <a
            className="editorial-text-link"
            href={magnonicsReference}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t("setup.principleReference")} <Icon name="arrow" />
          </a>
        </div>
        <figure>
          <PhotonMagnonDiagram locale={locale} />
          <figcaption>{t("setup.principleLimit")}</figcaption>
        </figure>
      </section>
      <section
        className="setup-finale page-main"
        aria-labelledby="setup-quantum-title"
      >
        <div>
          <p className="eyebrow">{t("setup.conclusionKicker")}</p>
          <h2 id="setup-quantum-title">{t("setup.conclusionTitle")}</h2>
          <p className="lead">{t("setup.conclusionBody")}</p>
          <p className="setup-finale__note">{t("setup.conclusionNote")}</p>
        </div>
        <aside className="setup-reading">
          <Icon name="book" />
          <p className="eyebrow">{t("setup.thesisLabel")}</p>
          <h3>{t("setup.thesisTitle")}</h3>
          <p>{t("setup.thesisMeta")}</p>
          <a
            className="editorial-text-link"
            href={thesisUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t("setup.thesisAction")} <Icon name="arrow" />
          </a>
          <p className="setup-finale__note">{t("setup.thesisNote")}</p>
        </aside>
      </section>
      <Dialog
        open={inspectorOpen}
        onClose={closeInspector}
        title={t("setup.selected")}
        closeLabel={t("setup.closeDetails")}
      >
        <div className="setup-inspector-content">
          <p className="eyebrow">QEL / {t("setup.prototype")}</p>
          <h3>{t(partCopy[selected].title)}</h3>
          <p>{t(partCopy[selected].body)}</p>
          <div
            className="setup-inspector-parts"
            role="region"
            aria-label={t("setup.partNavigation")}
          >
            {featureParts.map((part) => (
              <button
                type="button"
                key={part}
                aria-pressed={part === selected}
                onClick={() => {
                  selectPart(part);
                  goToStage(partStages[part]);
                }}
              >
                {t(partCopy[part].title)}
              </button>
            ))}
          </div>
        </div>
      </Dialog>
    </main>
  );
}
