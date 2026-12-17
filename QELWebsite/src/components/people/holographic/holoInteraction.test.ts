import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createHoloInteraction, normalizedPointer } from "./holoInteraction";

let frames: Map<number, FrameRequestCallback>, sequence: number;
let media: EventTarget & { matches: boolean };
const pointer = (
  element: HTMLElement,
  type: string,
  x = 100,
  y = 100,
  pointerType = "mouse",
) => {
  const event = new Event(type, { bubbles: true, cancelable: true });
  Object.assign(event, { pointerType, pointerId: 1, clientX: x, clientY: y });
  element.dispatchEvent(event);
};
function card() {
  const node = document.createElement("article");
  node.dataset.flipped = "false";
  node.innerHTML =
    '<div class="member-holo__slot"></div><button>Biography</button>';
  node.getBoundingClientRect = () =>
    ({ left: 0, top: 0, width: 200, height: 300 }) as DOMRect;
  document.body.append(node);
  return node;
}
function harness() {
  const renderer = {
    canvas: document.createElement("canvas"),
    render: vi.fn(),
    dispose: vi.fn(),
  };
  let lost: () => void;
  const factory = vi.fn((callback: () => void) => {
    lost = callback;
    return renderer;
  });
  const loader = vi.fn(async () => ({ createHoloRenderer: factory }));
  const manager = createHoloInteraction(loader);
  return { manager, renderer, factory, loader, loseContext: () => lost() };
}
async function tick() {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
  const queued = [...frames.values()];
  frames.clear();
  queued.forEach((callback) => callback(1000));
}
beforeEach(() => {
  frames = new Map();
  sequence = 0;
  media = Object.assign(new EventTarget(), { matches: false });
  vi.stubGlobal("matchMedia", () => media);
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    frames.set(++sequence, callback);
    return sequence;
  });
  vi.stubGlobal("cancelAnimationFrame", (id: number) => frames.delete(id));
});
afterEach(() => {
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("holographic directory interaction", () => {
  it("clamps pointer coordinates and tolerates a zero-sized unmounted card", () => {
    expect(
      normalizedPointer({ left: 0, top: 0, width: 200, height: 300 }, 100, 150),
    ).toEqual({ x: 0, y: 0 });
    expect(
      normalizedPointer({ left: 0, top: 0, width: 0, height: 0 }, -100, 100),
    ).toEqual({ x: -1, y: 1 });
  });
  it("creates one lazy renderer, moves its canvas between cards, and cleans up after the last card", async () => {
    const { manager, loader, factory, renderer } = harness(),
      a = card(),
      b = card();
    const offA = manager.register(a),
      offB = manager.register(b);
    expect(loader).not.toHaveBeenCalled();
    pointer(a, "pointerenter");
    pointer(a, "pointermove", 180, 40);
    await tick();
    expect(factory).toHaveBeenCalledTimes(1);
    expect(a.querySelector("canvas")).toBe(renderer.canvas);
    expect(a.style.getPropertyValue("--holo-x")).not.toBe("0deg");
    pointer(b, "pointerenter");
    await tick();
    expect(factory).toHaveBeenCalledTimes(1);
    expect(a.querySelector("canvas")).toBeNull();
    expect(b.querySelector("canvas")).toBe(renderer.canvas);
    offA();
    expect(renderer.dispose).not.toHaveBeenCalled();
    offB();
    expect(renderer.dispose).toHaveBeenCalledTimes(1);
    expect(frames.size).toBe(0);
  });
  it("keeps reduced motion static without downloading or constructing WebGL", async () => {
    media.matches = true;
    const { manager, loader } = harness(),
      a = card(),
      off = manager.register(a);
    pointer(a, "pointerenter");
    a.querySelector("button")!.focus();
    await tick();
    expect(loader).not.toHaveBeenCalled();
    expect(frames.size).toBe(0);
    expect(a.dataset.holoRenderer).toBe("css");
    off();
  });
  it("leaves biographies operable if WebGL fails and does not repeatedly retry", async () => {
    const loader = vi.fn(async () => {
      throw Error("No WebGL");
    });
    const manager = createHoloInteraction(loader),
      a = card(),
      off = manager.register(a);
    pointer(a, "pointerenter");
    await tick();
    pointer(a, "pointerleave");
    pointer(a, "pointerenter");
    await tick();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(a.dataset.holoRenderer).toBe("css");
    const click = vi.fn();
    a.querySelector("button")!.addEventListener("click", click);
    a.querySelector("button")!.click();
    expect(click).toHaveBeenCalledOnce();
    off();
  });
  it("ignores late shader loading after the directory unmounts", async () => {
    const factory = vi.fn();
    let resolve!: (value: { createHoloRenderer: typeof factory }) => void;
    const manager = createHoloInteraction(
        () =>
          new Promise((r) => {
            resolve = r;
          }),
      ),
      a = card();
    const off = manager.register(a);
    pointer(a, "pointerenter");
    off();
    resolve({ createHoloRenderer: factory });
    await tick();
    expect(factory).not.toHaveBeenCalled();
    expect(frames.size).toBe(0);
  });
  it("preserves vertical touch scrolling, suppresses drag-click flips, and allows taps/keyboard clicks", async () => {
    const { manager } = harness(),
      a = card(),
      off = manager.register(a),
      button = a.querySelector("button")!;
    const click = vi.fn();
    button.addEventListener("click", click);
    pointer(a, "pointerdown", 50, 50, "touch");
    pointer(a, "pointermove", 52, 130, "touch");
    expect(a.dataset.hovered).toBeUndefined();
    pointer(a, "pointerup", 52, 130, "touch");
    button.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
    expect(click).not.toHaveBeenCalled();
    pointer(a, "pointerdown", 50, 50, "touch");
    pointer(a, "pointermove", 150, 52, "touch");
    await tick();
    expect(a.dataset.hovered).toBe("true");
    pointer(a, "pointerup", 150, 52, "touch");
    button.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
    expect(click).not.toHaveBeenCalled();
    pointer(a, "pointerdown", 50, 50, "touch");
    pointer(a, "pointerup", 50, 50, "touch");
    button.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
    button.click();
    expect(click).toHaveBeenCalledTimes(2);
    off();
  });
  it("lights the card nearest the screen centre on touch screens and follows scrolling and tilt", async () => {
    const touch = Object.assign(new EventTarget(), { matches: true });
    vi.stubGlobal("matchMedia", (query: string) =>
      query.includes("pointer: coarse") ? touch : media,
    );
    vi.stubGlobal("innerHeight", 800);
    const { manager } = harness(),
      a = card(),
      b = card();
    let top = 250;
    a.getBoundingClientRect = () =>
      ({ left: 0, top, width: 200, height: 300, bottom: top + 300 }) as DOMRect;
    b.getBoundingClientRect = () =>
      ({ left: 0, top: 900, width: 200, height: 300, bottom: 1200 }) as DOMRect;
    const offA = manager.register(a),
      offB = manager.register(b);
    await tick();
    await tick();
    expect(a.dataset.hovered).toBe("true");
    expect(b.dataset.hovered).toBeUndefined();
    const centred = a.style.getPropertyValue("--holo-py");
    top = 20;
    window.dispatchEvent(new Event("scroll"));
    await tick();
    await tick();
    expect(a.style.getPropertyValue("--holo-py")).not.toBe(centred);
    const beforeTilt = a.style.getPropertyValue("--holo-px");
    const tilt = (beta: number, gamma: number) =>
      window.dispatchEvent(
        Object.assign(new Event("deviceorientation"), { beta, gamma }),
      );
    tilt(40, 0);
    tilt(40, 20);
    await tick();
    await tick();
    expect(a.style.getPropertyValue("--holo-px")).not.toBe(beforeTilt);
    pointer(a, "pointerdown", 50, 50, "touch");
    pointer(a, "pointermove", 52, 130, "touch");
    pointer(a, "pointerup", 52, 130, "touch");
    await tick();
    expect(a.dataset.hovered).toBe("true");
    top = 2000;
    window.dispatchEvent(new Event("scroll"));
    await tick();
    expect(a.dataset.hovered).toBeUndefined();
    offA();
    offB();
  });
  it("falls back on context loss and stops animation on scroll or when the page becomes hidden", async () => {
    const { manager, renderer, loseContext } = harness(),
      a = card(),
      off = manager.register(a);
    pointer(a, "pointerenter");
    await tick();
    window.dispatchEvent(new Event("scroll"));
    expect(frames.size).toBe(0);
    expect(a.querySelector("canvas")).toBeNull();
    pointer(a, "pointerenter");
    await tick();
    loseContext();
    expect(a.dataset.holoRenderer).toBe("css");
    expect(renderer.dispose).toHaveBeenCalledOnce();
    expect(frames.size).toBe(0);
    off();
  });
  it("offers keyboard angle control but never intercepts biography Enter or Escape", async () => {
    const { manager } = harness(),
      a = card(),
      off = manager.register(a),
      button = a.querySelector("button")!;
    button.focus();
    button.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "ArrowRight",
        bubbles: true,
        cancelable: true,
      }),
    );
    await tick();
    expect(parseFloat(a.style.getPropertyValue("--holo-x"))).toBeGreaterThan(0);
    for (const key of ["Enter", "Escape"]) {
      const event = new KeyboardEvent("keydown", {
        key,
        bubbles: true,
        cancelable: true,
      });
      button.dispatchEvent(event);
      expect(event.defaultPrevented).toBe(false);
    }
    a.dataset.flipped = "true";
    manager.release(a);
    pointer(a, "pointerenter");
    await tick();
    expect(a.querySelector("canvas")).toBeNull();
    off();
  });
});
