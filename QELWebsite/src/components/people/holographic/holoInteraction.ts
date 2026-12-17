export interface HoloRenderer {
  canvas: HTMLCanvasElement;
  render(
    x: number,
    y: number,
    time: number,
    width: number,
    height: number,
  ): void;
  dispose(): void;
}
type Loader = () => Promise<{
  createHoloRenderer(onLost: () => void): HoloRenderer;
}>;
export function normalizedPointer(
  rect: Pick<DOMRect, "left" | "top" | "width" | "height">,
  x: number,
  y: number,
) {
  const clamp = (n: number) => Math.max(-1, Math.min(1, n));
  return {
    x: clamp(((x - rect.left) / Math.max(1, rect.width)) * 2 - 1),
    y: clamp(((y - rect.top) / Math.max(1, rect.height)) * 2 - 1),
  };
}

/** A directory shares one lazy WebGL context; no offscreen card animation loops. */
export function createHoloInteraction(
  loader: Loader = () => import("./holoRenderer"),
) {
  const cards = new Set<HTMLElement>();
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  /** Touch screens have no hover: the sheen follows scrolling and device tilt. */
  const touch = window.matchMedia("(hover: none) and (pointer: coarse)");
  let active: HTMLElement | null = null,
    renderer: HoloRenderer | null = null;
  let loading: Promise<void> | null = null,
    generation = 0,
    unavailable = false;
  let frame = 0,
    targetX = 0,
    targetY = 0,
    x = 0,
    y = 0;
  let rect: DOMRect | null = null,
    width = 1,
    height = 1,
    moving = false;
  const reset = (card: HTMLElement) => {
    delete card.dataset.hovered;
    card.dataset.holoRenderer = "css";
    for (const key of ["--holo-x", "--holo-y", "--holo-px", "--holo-py"])
      card.style.removeProperty(key);
  };
  function release(card?: HTMLElement) {
    if (card && active !== card) return;
    if (active) reset(active);
    active = null;
    moving = false;
    rect = null;
    cancelAnimationFrame(frame);
    frame = 0;
    renderer?.canvas.remove();
  }
  const measure = () => {
    if (!active) return;
    rect = active.getBoundingClientRect();
    const slot = active.querySelector<HTMLElement>(".member-holo__slot");
    width = Math.max(1, slot?.clientWidth ?? 1);
    height = Math.max(1, slot?.clientHeight ?? 1);
  };
  function paint(time: number) {
    frame = 0;
    if (!active || reduced.matches || document.hidden) return;
    x += (targetX - x) * 0.18;
    y += (targetY - y) * 0.18;
    active.style.setProperty("--holo-x", `${x * 9}deg`);
    active.style.setProperty("--holo-y", `${-y * 7}deg`);
    active.style.setProperty("--holo-px", `${50 + x * 35}%`);
    active.style.setProperty("--holo-py", `${50 + y * 35}%`);
    if (renderer) {
      const slot = active.querySelector(".member-holo__slot");
      if (slot && renderer.canvas.parentElement !== slot)
        slot.appendChild(renderer.canvas);
      active.dataset.holoRenderer = "webgl";
      renderer.render(x, y, time / 1000, width, height);
    }
    if (moving || Math.abs(x - targetX) + Math.abs(y - targetY) > 0.002)
      frame = requestAnimationFrame(paint);
  }
  const queue = () => {
    if (!frame && active && !reduced.matches)
      frame = requestAnimationFrame(paint);
  };
  async function initialize() {
    if (renderer || loading || unavailable || reduced.matches) return;
    const revision = generation;
    loading = loader()
      .then((module) => {
        if (revision !== generation || !cards.size || reduced.matches) return;
        renderer = module.createHoloRenderer(() => {
          unavailable = true;
          release();
          renderer?.dispose();
          renderer = null;
        });
        queue();
      })
      .catch(() => {
        unavailable = true;
      })
      .finally(() => {
        loading = null;
      });
    await loading;
  }
  function activate(card: HTMLElement, animate: boolean) {
    if (
      reduced.matches ||
      card.dataset.flipped === "true" ||
      card.dataset.entering === "true" ||
      document.hidden
    )
      return;
    if (active !== card) {
      release();
      active = card;
      targetX = x = 0;
      targetY = y = 0;
      measure();
    }
    card.dataset.hovered = "true";
    moving = animate;
    void initialize();
    queue();
  }
  const visibility = () => {
    if (document.hidden) release();
  };
  const mediaChange = () => {
    release();
    if (reduced.matches) {
      generation++;
      renderer?.dispose();
      renderer = null;
    }
  };
  let ambientFrame = 0,
    baseBeta: number | null = null,
    baseGamma = 0,
    tiltX = 0,
    tiltY = 0;
  const clamp = (n: number) => Math.max(-1, Math.min(1, n));
  /** Light the card nearest the viewport centre; its position sets the angle. */
  function ambient() {
    ambientFrame = 0;
    if (!touch.matches || reduced.matches || document.hidden) return;
    const view = window.innerHeight || 1;
    let best: HTMLElement | null = null,
      bestOffset = 0,
      bestDistance = Infinity;
    for (const card of cards) {
      if (card.dataset.flipped === "true" || card.dataset.entering === "true")
        continue;
      const box = card.getBoundingClientRect();
      const visible = Math.min(box.bottom, view) - Math.max(box.top, 0);
      if (box.height <= 0 || visible < box.height * 0.4) continue;
      const offset = (box.top + box.height / 2 - view / 2) / (view / 2);
      if (Math.abs(offset) < bestDistance) {
        best = card;
        bestOffset = offset;
        bestDistance = Math.abs(offset);
      }
    }
    if (!best) return release();
    activate(best, false);
    targetY = clamp(bestOffset * 0.9 + tiltY);
    targetX = clamp(-bestOffset * 0.55 + tiltX);
    queue();
  }
  const scheduleAmbient = () => {
    if (!ambientFrame) ambientFrame = requestAnimationFrame(ambient);
  };
  const orientation = (e: DeviceOrientationEvent) => {
    if (e.beta == null || e.gamma == null) return;
    if (baseBeta == null) {
      baseBeta = e.beta;
      baseGamma = e.gamma;
    }
    tiltX = clamp((e.gamma - baseGamma) / 25) * 0.6;
    tiltY = clamp((e.beta - baseBeta) / 25) * 0.6;
    scheduleAmbient();
  };
  const scroll = () => (touch.matches ? scheduleAmbient() : release());
  let observing = false;
  function observe() {
    if (observing) return;
    observing = true;
    reduced.addEventListener("change", mediaChange);
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("scroll", scroll, { passive: true, capture: true });
    window.addEventListener("resize", measure, { passive: true });
    window.addEventListener("deviceorientation", orientation, {
      passive: true,
    });
    if (touch.matches) scheduleAmbient();
  }
  function dispose() {
    release();
    generation++;
    renderer?.dispose();
    renderer = null;
    loading = null;
    if (!observing) return;
    observing = false;
    reduced.removeEventListener("change", mediaChange);
    document.removeEventListener("visibilitychange", visibility);
    window.removeEventListener("scroll", scroll, true);
    window.removeEventListener("resize", measure);
    window.removeEventListener("deviceorientation", orientation);
    cancelAnimationFrame(ambientFrame);
    ambientFrame = 0;
  }
  function register(card: HTMLElement) {
    cards.add(card);
    observe();
    if (touch.matches) scheduleAmbient();
    card.dataset.holoRenderer = "css";
    let start: { x: number; y: number; id: number } | null = null;
    let gesture: "pending" | "horizontal" | "vertical" = "pending";
    let suppressClick = false,
      timer = 0;
    const enter = (e: PointerEvent) => {
      if (e.pointerType === "mouse") activate(card, true);
    };
    const down = (e: PointerEvent) => {
      if (card.dataset.flipped === "true" || e.pointerType === "mouse") return;
      start = { x: e.clientX, y: e.clientY, id: e.pointerId };
      gesture = "pending";
      suppressClick = false;
      clearTimeout(timer);
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType !== "mouse") {
        if (!start) return;
        const dx = e.clientX - start.x,
          dy = e.clientY - start.y;
        if (gesture === "pending" && Math.hypot(dx, dy) > 8)
          gesture =
            Math.abs(dx) > Math.abs(dy) * 1.2 ? "horizontal" : "vertical";
        if (gesture === "vertical") {
          suppressClick = true;
          if (touch.matches) scheduleAmbient();
          else release(card);
          return;
        }
        if (gesture !== "horizontal") return;
        suppressClick = true;
        activate(card, true);
        if (!card.hasPointerCapture?.(e.pointerId))
          card.setPointerCapture?.(e.pointerId);
      } else activate(card, true);
      if (active !== card || !rect) return;
      const point = normalizedPointer(rect, e.clientX, e.clientY);
      targetX = point.x;
      targetY = point.y;
      queue();
    };
    const settle = () => {
      if (touch.matches) scheduleAmbient();
      else release(card);
    };
    const leave = () => {
      start = null;
      settle();
    };
    const up = () => {
      start = null;
      settle();
      timer = window.setTimeout(() => {
        suppressClick = false;
      }, 350);
    };
    const click = (e: MouseEvent) => {
      if (suppressClick && e.detail !== 0) {
        e.preventDefault();
        e.stopImmediatePropagation();
        suppressClick = false;
      }
    };
    const focus = () => activate(card, false);
    const blur = (e: FocusEvent) => {
      if (!card.contains(e.relatedTarget as Node)) release(card);
    };
    const key = (e: KeyboardEvent) => {
      if (card.dataset.flipped === "true" || reduced.matches) return;
      const delta = (
        {
          ArrowLeft: [-0.25, 0],
          ArrowRight: [0.25, 0],
          ArrowUp: [0, -0.25],
          ArrowDown: [0, 0.25],
        } as Record<string, readonly [number, number]>
      )[e.key];
      if (!delta) return;
      e.preventDefault();
      activate(card, false);
      targetX = Math.max(-1, Math.min(1, targetX + delta[0]));
      targetY = Math.max(-1, Math.min(1, targetY + delta[1]));
      queue();
    };
    card.addEventListener("pointerenter", enter);
    card.addEventListener("pointerdown", down);
    card.addEventListener("pointermove", move);
    card.addEventListener("pointerleave", leave);
    card.addEventListener("pointercancel", leave);
    card.addEventListener("pointerup", up);
    card.addEventListener("click", click, true);
    card.addEventListener("focusin", focus);
    card.addEventListener("focusout", blur);
    card.addEventListener("keydown", key);
    return () => {
      clearTimeout(timer);
      release(card);
      reset(card);
      cards.delete(card);
      card.removeEventListener("pointerenter", enter);
      card.removeEventListener("pointerdown", down);
      card.removeEventListener("pointermove", move);
      card.removeEventListener("pointerleave", leave);
      card.removeEventListener("pointercancel", leave);
      card.removeEventListener("pointerup", up);
      card.removeEventListener("click", click, true);
      card.removeEventListener("focusin", focus);
      card.removeEventListener("focusout", blur);
      card.removeEventListener("keydown", key);
      if (!cards.size) dispose();
    };
  }
  /** Re-pick the lit card on touch screens, e.g. after a card flips back. */
  const refresh = () => {
    if (touch.matches) scheduleAmbient();
  };
  return { register, release, refresh, dispose };
}
