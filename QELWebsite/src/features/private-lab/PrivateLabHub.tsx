import { lazy, Suspense, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { AdvancedToggle } from "./AdvancedToggle";
const Practice = lazy(() =>
  import("../interactive-lab/InteractiveLabPage").then((module) => ({
    default: module.InteractiveLabPage,
  })),
);
const Parameters = lazy(() => import("../physics-lab/TheoryStudio"));
const scenes = [
  ["parameters", "Parameter Definitions", "參數定義"],
  ["waveguide", "Waveguide", "波導"],
  ["yig", "Inside YIG", "走進 YIG"],
  ["ep", "EP", "例外點"],
  ["bandgap", "Bandgap", "頻帶間隙"],
  ["gse", "GSE", "多點耦合集體模態"],
  ["bic", "BIC", "連續譜中的束縛態"],
] as const;
type Scene = (typeof scenes)[number][0];
const isScene = (value: string | null): value is Scene =>
  scenes.some((s) => s[0] === value);
/**
 * Topic buttons in two labelled rows. Waveguide and Inside YIG share one
 * button ("Waveguide & YIG") with a sub-switch; their scene ids stay valid
 * so old links keep working.
 */
type Button = readonly [Scene, string, string];
const sceneGroups: readonly (readonly [string, string, readonly Button[]])[] = [
  [
    "Getting started",
    "入門",
    [
      ["parameters", "Parameter Definitions", "參數定義"],
      ["waveguide", "Waveguide & YIG", "波導與 YIG"],
    ],
  ],
  [
    "Topics",
    "專題",
    [
      ["ep", "EP", "例外點"],
      ["bic", "BIC", "連續譜中的束縛態"],
      ["bandgap", "Bandgap", "頻帶間隙"],
      ["gse", "GSE", "多點耦合集體模態"],
    ],
  ],
];
const isBasics = (s: Scene) => s === "waveguide" || s === "yig";
const EngineExperience = lazy(
  () => import("../scientific-lab/EngineExperience"),
);
const EpExperience = lazy(() => import("../ep-lab/EpExperience"));
const BandgapExperience = lazy(() => import("../topic-lab/BandgapExperience"));
const GseExperience = lazy(() => import("../topic-lab/GseExperience"));
const BicExperience = lazy(() => import("../topic-lab/BicExperience"));
/** The former CPA tab now lives inside EP; keep old ?scene=cpa links working. */
const LEGACY_SCENES: Readonly<Record<string, Scene>> = { cpa: "ep" };
const resolveScene = (value: string | null): Scene | null =>
  isScene(value)
    ? value
    : value && value in LEGACY_SCENES
      ? LEGACY_SCENES[value]!
      : null;
function TheoryArea({ active }: { active: boolean }) {
  const { locale } = useI18n(),
    zh = locale === "zh-TW";
  const [params, setParams] = useSearchParams();
  const raw = params.get("scene"),
    scene: Scene = resolveScene(raw) ?? "parameters";
  const [mode, setMode] = useState<"basic" | "advanced">("basic");
  const [visited, setVisited] = useState<Scene[]>([scene]);
  const choose = (id: Scene) => {
    setVisited((v) => (v.includes(id) ? v : [...v, id]));
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.set("scene", id);
        next.set("area", "theory");
        return next;
      },
      { replace: true },
    );
  };
  return (
    <div className="private-lab-hub private-lab-theory">
      <div
        className="private-lab-scenes private-lab-scene-groups"
        role="group"
        aria-label={zh ? "理論主題" : "Theory topics"}
      >
        {sceneGroups.map(([groupEn, groupZh, buttons]) => (
          <div className="private-lab-scene-row" key={groupEn}>
            <p className="private-lab-scene-label">{zh ? groupZh : groupEn}</p>
            <div
              className="private-lab-scene-buttons"
              data-count={buttons.length}
            >
              {buttons.map(([id, en, cn]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={
                    id === "waveguide" ? isBasics(scene) : scene === id
                  }
                  onClick={() =>
                    choose(id === "waveguide" && isBasics(scene) ? scene : id)
                  }
                >
                  <span>{zh && id === "parameters" ? cn : en}</span>
                  {zh && <small>{id === "parameters" ? en : cn}</small>}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      {(visited.includes("parameters") || scene === "parameters") && (
        <div hidden={scene !== "parameters"}>
          <Suspense
            fallback={
              <p role="status">
                {zh ? "載入參數定義…" : "Loading parameter definitions…"}
              </p>
            }
          >
            <Parameters active={active && scene === "parameters"} />
          </Suspense>
        </div>
      )}
      {(visited.includes("ep") || scene === "ep") && (
        <div hidden={scene !== "ep"}>
          <Suspense
            fallback={
              <p role="status">
                {zh ? "載入例外點…" : "Loading the exceptional point…"}
              </p>
            }
          >
            <EpExperience
              active={active && scene === "ep"}
              advanced={mode === "advanced"}
              onAdvancedChange={(on) => setMode(on ? "advanced" : "basic")}
            />
          </Suspense>
        </div>
      )}
      {(["bic", "bandgap", "gse"] as const)
        .filter((id) => visited.includes(id) || scene === id)
        .map((id) => {
          const Topic =
            id === "bandgap"
              ? BandgapExperience
              : id === "gse"
                ? GseExperience
                : BicExperience;
          return (
            <div key={id} hidden={scene !== id}>
              <Suspense
                fallback={
                  <p role="status">{zh ? "載入主題…" : "Loading the topic…"}</p>
                }
              >
                <Topic
                  active={active && scene === id}
                  advanced={mode === "advanced"}
                  onAdvancedChange={(on) => setMode(on ? "advanced" : "basic")}
                />
              </Suspense>
            </div>
          );
        })}
      {(["waveguide", "yig"] as const)
        .filter((id) => visited.includes(id) || scene === id)
        .map((id) => (
          <div key={id} hidden={scene !== id}>
            <div
              className="private-lab-subswitch"
              role="group"
              aria-label={zh ? "波導與 YIG" : "Waveguide & YIG"}
            >
              {(
                [
                  [
                    "waveguide",
                    "01",
                    "Waveguide",
                    "波導",
                    "Interference in a line",
                    "波導中的干涉",
                  ],
                  [
                    "yig",
                    "02",
                    "YIG",
                    "YIG",
                    "Magnetization dynamics",
                    "磁化動力學",
                  ],
                ] as const
              ).map(([sub, num, en, cn, enHint, cnHint]) => (
                <button
                  key={sub}
                  type="button"
                  aria-pressed={scene === sub}
                  aria-label={zh ? cn : en}
                  onClick={() => choose(sub)}
                >
                  <small>{num}</small>
                  <span>{zh ? cn : en}</span>
                  <em>{zh ? cnHint : enHint}</em>
                </button>
              ))}
            </div>
            <AdvancedToggle
              on={mode === "advanced"}
              onChange={(on) => setMode(on ? "advanced" : "basic")}
              zh={zh}
            />
            <Suspense
              fallback={
                <p role="status">
                  {zh ? "載入科學場景…" : "Loading the scientific scene…"}
                </p>
              }
            >
              <EngineExperience
                id={id}
                mode={mode}
                active={active && scene === id}
              />
            </Suspense>
          </div>
        ))}
    </div>
  );
}
function renderTheory(active: boolean) {
  return <TheoryArea active={active} />;
}
export default function PrivateLabHub() {
  const { locale } = useI18n();
  const [params, setParams] = useSearchParams();
  const requested = params.get("area");
  const area =
    requested === "theory" || requested === "experiment"
      ? requested
      : resolveScene(params.get("scene"))
        ? "theory"
        : "experiment";
  const chooseArea = (next: "theory" | "experiment") => {
    setParams(
      (previous) => {
        const result = new URLSearchParams(previous);
        result.set("area", next);
        if (result.get("scene") === "practice") result.delete("scene");
        return result;
      },
      { replace: true },
    );
  };
  return (
    <Suspense
      fallback={
        <p role="status">
          {locale === "zh-TW"
            ? "載入互動實驗室…"
            : "Loading the interactive lab…"}
        </p>
      }
    >
      <Practice
        selectedArea={area}
        onAreaChange={chooseArea}
        renderTheory={renderTheory}
      />
    </Suspense>
  );
}
