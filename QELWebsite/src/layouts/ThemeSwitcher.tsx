import { useEffect, useRef } from "react";
import type { CSSProperties } from "react";
import { useGSAP } from "@gsap/react";
import { gsap } from "gsap";
import { useI18n } from "../i18n/useI18n";
import type { TranslationKey } from "../i18n/resources";
import { useTheme } from "../theme/useTheme";

gsap.registerPlugin(useGSAP);

type ThemeMode = "light" | "dark" | "system";

const cycleOrder: ThemeMode[] = ["dark", "system", "light"];
const themeOptions: Record<ThemeMode, { icon: string; label: TranslationKey }> =
  {
    light: { icon: "/theme-icons/light.svg", label: "common.appearanceLight" },
    dark: { icon: "/theme-icons/dark.svg", label: "common.appearanceDark" },
    system: {
      icon: "/theme-icons/system.svg",
      label: "common.appearanceSystem",
    },
  };

function nextMode(mode: ThemeMode): ThemeMode {
  const index = cycleOrder.indexOf(mode);
  return cycleOrder[(index + 1) % cycleOrder.length]!;
}

function supportsRadialMask() {
  if (typeof CSS === "undefined" || typeof CSS.supports !== "function")
    return false;
  const value = "radial-gradient(circle, transparent 0 1px, #000 2px)";
  return (
    CSS.supports("mask-image", value) ||
    CSS.supports("-webkit-mask-image", value)
  );
}

function prefersReducedMotion() {
  try {
    return (
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false
    );
  } catch {
    return false;
  }
}

function makeTransitionLayer(
  className: string,
  x: number,
  y: number,
  theme?: "light" | "dark",
) {
  const layer = document.createElement("div");
  layer.className = className;
  layer.setAttribute("aria-hidden", "true");
  layer.inert = true;
  layer.style.setProperty("--theme-reveal-x", `${x}px`);
  layer.style.setProperty("--theme-reveal-y", `${y}px`);
  layer.style.setProperty("--theme-reveal-radius", "0px");
  if (theme) layer.dataset.theme = theme;
  return layer;
}

export function ThemeSwitcher() {
  const scopeRef = useRef<HTMLDivElement>(null);
  const activeLayersRef = useRef<HTMLDivElement[]>([]);
  const chooseModeRef = useRef<
    ((mode: ThemeMode, trigger: HTMLButtonElement) => void) | null
  >(null);
  const { mode, resolvedAppearance, setMode } = useTheme();
  const { t } = useI18n();
  const modeRef = useRef(mode);
  const appearanceRef = useRef(resolvedAppearance);

  useEffect(() => {
    modeRef.current = mode;
    appearanceRef.current = resolvedAppearance;
  }, [mode, resolvedAppearance]);

  useGSAP(
    (_, contextSafe) => {
      const changeMode = (nextMode: ThemeMode, trigger: HTMLButtonElement) => {
        if (nextMode === modeRef.current) return;

        gsap.killTweensOf(activeLayersRef.current);
        activeLayersRef.current.forEach((layer) => layer.remove());
        activeLayersRef.current = [];

        const root = document.getElementById("root");
        if (!root || prefersReducedMotion() || !supportsRadialMask()) {
          setMode(nextMode);
          return;
        }

        const bounds = trigger.getBoundingClientRect();
        const x = bounds.left + bounds.width / 2;
        const y = bounds.top + bounds.height / 2;
        const width = window.innerWidth;
        const height = window.innerHeight;
        const farthestX = Math.max(x, width - x);
        const farthestY = Math.max(y, height - y);
        const farthestCorner = Math.hypot(farthestX, farthestY);

        const snapshot = makeTransitionLayer(
          "theme-transition__snapshot",
          x,
          y,
          appearanceRef.current,
        );
        const capturedRoot = root.cloneNode(true) as HTMLElement;
        capturedRoot.removeAttribute("id");
        capturedRoot.style.width = "100%";
        capturedRoot.style.minHeight = "100%";
        // A real scroll container preserves sticky descendants at the current
        // viewport position; translating a clone sends a pinned story offscreen.
        root.querySelectorAll("canvas").forEach((source, index) => {
          const target = capturedRoot.querySelectorAll("canvas")[index];
          if (target)
            source.dispatchEvent(
              new CustomEvent("qel:capture-canvas", { detail: target }),
            );
        });
        snapshot.append(capturedRoot);

        const battle =
          nextMode === "system"
            ? makeTransitionLayer("theme-transition__battle", x, y)
            : null;
        if (battle) document.body.append(battle);
        document.body.append(snapshot);
        snapshot.scrollTop = window.scrollY;
        activeLayersRef.current = battle ? [battle, snapshot] : [snapshot];

        setMode(nextMode);

        const layers = activeLayersRef.current;
        const timeline = gsap.timeline({
          defaults: { ease: "power3.inOut" },
          onComplete: () => {
            layers.forEach((layer) => layer.remove());
            activeLayersRef.current = [];
          },
        });
        timeline.to(
          layers,
          { "--theme-reveal-radius": `${farthestCorner}px`, duration: 0.9 },
          0,
        );

        if (battle) {
          gsap.set(battle, { opacity: 0.58, backgroundPosition: "100% 50%" });
          timeline
            .to(
              battle,
              {
                backgroundPosition: "0% 50%",
                duration: 0.9,
                ease: "power1.inOut",
              },
              0,
            )
            .to(
              battle,
              { opacity: 0, duration: 0.28, ease: "power2.out" },
              0.58,
            );
        }
      };
      chooseModeRef.current = contextSafe?.(changeMode) ?? changeMode;

      return () => {
        gsap.killTweensOf(activeLayersRef.current);
        activeLayersRef.current.forEach((layer) => layer.remove());
        activeLayersRef.current = [];
        chooseModeRef.current = null;
      };
    },
    { scope: scopeRef },
  );

  return (
    <div
      aria-label={t("common.appearanceLabel")}
      className="theme-switcher"
      ref={scopeRef}
      role="group"
    >
      <button
        aria-label={`${t("common.appearanceLabel")}: ${t(themeOptions[mode].label)}. ${t("common.appearanceCycleHint")}`}
        className="theme-switcher__button"
        data-theme-mode={mode}
        onClick={(event) =>
          chooseModeRef.current?.(
            nextMode(modeRef.current),
            event.currentTarget,
          )
        }
        title={`${t("common.appearanceLabel")}: ${t(themeOptions[mode].label)}`}
        type="button"
      >
        <span
          aria-hidden="true"
          className="theme-switcher__icon"
          style={
            {
              "--theme-icon-url": `url("${themeOptions[mode].icon}")`,
            } as CSSProperties
          }
        />
      </button>
    </div>
  );
}
