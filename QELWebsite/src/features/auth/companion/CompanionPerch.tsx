import {
  Component,
  Suspense,
  useEffect,
  useLayoutEffect,
  useImperativeHandle,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { playCompanionExit } from "./exit";
import { LockScene } from "./LockScene";
import { selectCompanion, type CompanionId } from "./manager";
import { clamp, placeCompanion } from "./placement";
import {
  resolveCompanionState,
  type CompanionSignals,
  type CompanionState,
} from "./state";
import "./companion.css";

import { artwork } from "./artwork";

class ArtworkBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

function usePlacement(root: RefObject<HTMLDivElement | null>, id: CompanionId) {
  useLayoutEffect(() => {
    const stage = root.current;
    const heading = stage?.querySelector("h1");
    if (!stage || !heading) return;

    const visual = window.visualViewport;
    let frame = 0;

    const measure = () => {
      const box = stage.getBoundingClientRect();
      const width = visual?.width ?? window.innerWidth;
      const height = visual?.height ?? window.innerHeight;
      const placement = placeCompanion(
        id,
        {
          left: box.left,
          top: box.top,
          width: box.width,
          contentTop: heading.getBoundingClientRect().top,
          headroom: Math.max(
            0,
            box.top +
              window.scrollY -
              (document.querySelector(".site-header")?.getBoundingClientRect()
                .height ?? 0) -
              7,
          ),
        },
        {
          left: visual?.offsetLeft ?? 0,
          top: visual?.offsetTop ?? 0,
          width,
          height,
          keyboardOpen:
            window.innerHeight - height > 125 && (visual?.scale ?? 1) < 1.05,
        },
      );
      stage.style.setProperty("--perch-size", `${placement.size}px`);
      stage.style.setProperty("--perch-x", `${placement.x}px`);
      stage.style.setProperty("--perch-y", `${placement.y}px`);
      stage.style.setProperty(
        "--perch-front-limit",
        `${placement.frontLimit}px`,
      );
      stage.setAttribute(
        "data-perch-placement",
        placement.tucked ? "tucked" : "visible",
      );
    };
    const schedule = () => {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(measure);
    };
    const resize =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(schedule);
    resize?.observe(stage);
    resize?.observe(heading);
    measure();
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, { passive: true });
    visual?.addEventListener("resize", schedule);
    visual?.addEventListener("scroll", schedule);
    return () => {
      window.cancelAnimationFrame(frame);
      resize?.disconnect();
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule);
      visual?.removeEventListener("resize", schedule);
      visual?.removeEventListener("scroll", schedule);
    };
  }, [root, id]);
}

function useGaze(
  root: RefObject<HTMLDivElement | null>,
  state: CompanionState,
) {
  useEffect(() => {
    const stage = root.current;
    if (!stage) return;
    const finePointer = window.matchMedia?.(
      "(hover: hover) and (pointer: fine)",
    );
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    let frame = 0;
    let pointer: { x: number; y: number } | null = null;

    const aim = (x = 0, y = 0) => {
      stage.style.setProperty("--perch-gaze-x", `${x * 5}px`);
      stage.style.setProperty("--perch-gaze-y", `${y * 4}px`);
      stage.style.setProperty("--perch-turn", `${x * 5}deg`);
    };
    const reset = () => {
      window.cancelAnimationFrame(frame);
      pointer = null;
      aim();
    };
    const lookAt = (x: number, y: number) => {
      const art = stage
        .querySelector(".companion-layer--back")
        ?.getBoundingClientRect();
      if (!art || !art.width) return;
      aim(
        clamp((x - art.left - art.width / 2) / 245, -1, 1),
        clamp((y - art.top - art.height / 2) / 200, -1, 1),
      );
    };
    const onVisibility = () => {
      stage.setAttribute(
        "data-perch-paused",
        document.hidden ? "true" : "false",
      );
      if (document.hidden) reset();
    };
    onVisibility();
    document.addEventListener("visibilitychange", onVisibility);
    if (state === "account") {
      const label = stage
        .querySelector("[data-companion-account]")
        ?.getBoundingClientRect();
      if (label && !reduce?.matches)
        lookAt(label.right - label.width * 0.35, label.top);
    } else if (state === "password") {
      aim(0, reduce?.matches ? 0 : 0.25);
    } else {
      aim();
    }

    const onPointer = (event: PointerEvent) => {
      if (
        !finePointer?.matches ||
        reduce?.matches ||
        event.pointerType !== "mouse" ||
        document.hidden
      )
        return;
      pointer = { x: event.clientX, y: event.clientY };
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(() => {
        if (pointer) lookAt(pointer.x, pointer.y);
      });
    };
    const withPointer =
      state === "idle" || state === "entering" || state === "failure";
    if (withPointer) {
      window.addEventListener("pointermove", onPointer, { passive: true });
      document.documentElement.addEventListener("pointerleave", reset);
      window.addEventListener("blur", reset);
    }

    // Phones/tablets have no hover: look at where the user touches, and
    // otherwise glance around on its own every few seconds.
    let wander = 0;
    let lastTouch = 0;
    const onTouch = (event: PointerEvent) => {
      if (event.pointerType === "mouse" || reduce?.matches) return;
      lastTouch = Date.now();
      lookAt(event.clientX, event.clientY);
    };
    const glance = () => {
      if (!document.hidden && Date.now() - lastTouch > 2500) {
        if (Math.random() < 0.3) aim();
        else aim(Math.random() * 1.8 - 0.9, Math.random() * 1.1 - 0.5);
      }
      wander = window.setTimeout(glance, 2200 + Math.random() * 2600);
    };
    const touchMode = withPointer && !finePointer?.matches && !reduce?.matches;
    if (touchMode) {
      window.addEventListener("pointerdown", onTouch, { passive: true });
      window.addEventListener("pointermove", onTouch, { passive: true });
      wander = window.setTimeout(glance, 1800);
    }
    return () => {
      window.clearTimeout(wander);
      window.removeEventListener("pointerdown", onTouch);
      window.removeEventListener("pointermove", onTouch);
      window.cancelAnimationFrame(frame);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pointermove", onPointer);
      document.documentElement.removeEventListener("pointerleave", reset);
      window.removeEventListener("blur", reset);
    };
  }, [root, state]);
}

export function CompanionPerch({
  children,
  signals,
  preferred,
  exitRef,
  lock,
}: {
  children: ReactNode;
  signals: CompanionSignals;
  preferred?: CompanionId;
  exitRef?: RefObject<(() => void) | null>;
  /** cool-down progress (0→1) and the countdown shown in the speech bubble */
  lock?: { progress: number; countdown: string };
}) {
  const [id] = useState(() => selectCompanion({ preferred }));
  const [entered, setEntered] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const pose = resolveCompanionState(signals, entered);
  // keep the scene briefly after the cool-down ends so it can untie
  const inLockScene = pose === "locked";
  const [retainScene, setRetainScene] = useState(inLockScene);
  if (inLockScene && !retainScene) setRetainScene(true);
  const releasing = retainScene && !inLockScene;
  useEffect(() => {
    if (!releasing) return;
    const done = window.setTimeout(() => setRetainScene(false), 600);
    return () => window.clearTimeout(done);
  }, [releasing]);
  const Art = artwork[id];
  usePlacement(root, id);
  useImperativeHandle(
    exitRef,
    () => () => {
      if (root.current) playCompanionExit(root.current);
    },
    [],
  );
  useGaze(root, pose);

  useEffect(() => {
    const finish = window.setTimeout(() => setEntered(true), 650);
    return () => window.clearTimeout(finish);
  }, []);

  return (
    <div
      className="login-perch"
      ref={root}
      data-companion={id}
      data-companion-state={pose}
    >
      <ArtworkBoundary>
        <Suspense fallback={null}>
          <div
            className="companion-layer companion-layer--back"
            aria-hidden="true"
          >
            <div className="companion-arrival">
              <Art layer="back" />
            </div>
          </div>
          <div
            className="companion-layer companion-layer--front"
            aria-hidden="true"
          >
            <div className="companion-arrival">
              <Art layer="front" />
            </div>
          </div>
        </Suspense>
      </ArtworkBoundary>
      {children}
      {retainScene && pose !== "private" && (
        <ArtworkBoundary>
          <Suspense fallback={null}>
            <LockScene
              id={id}
              progress={pose === "locked" ? (lock?.progress ?? 0) : 1}
              countdown={lock?.countdown ?? ""}
              releasing={releasing}
            />
          </Suspense>
        </ArtworkBoundary>
      )}
    </div>
  );
}
