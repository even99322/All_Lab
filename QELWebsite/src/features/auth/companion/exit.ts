/**
 * Success sequence after sign-in. The decorative layer lives on <body>, so it
 * keeps playing while the router already shows the workspace underneath:
 *   1. the companion hops from its perch to the middle of the screen,
 *   2. it opens a curtain over the workspace in its own way
 *      (Qubi: orbit portal, Pola: jelly wave lifts, Spin: twins pull two doors
 *       apart, Enti: unties its ribbon and the gift wrap falls open),
 *   3. it flies into the account icon at the top right and disappears there.
 * Without the Web Animations API (or with reduced motion) a short fade is used.
 */
import "./success.css";

type Part = { el: HTMLElement; frames: Keyframe[]; delay?: number };

const HOP = 420;
const OPEN = 760;
const FLY = 560;

function el(className: string, parent: HTMLElement) {
  const node = document.createElement("div");
  node.className = className;
  parent.append(node);
  return node;
}

let portalRegistered = false;
function registerPortalRadius() {
  if (portalRegistered) return true;
  try {
    CSS.registerProperty({
      name: "--portal-r",
      syntax: "<length>",
      inherits: false,
      initialValue: "0px",
    });
    portalRegistered = true;
  } catch {
    // already registered, or unsupported: fall back to a fade
    portalRegistered = CSS.supports?.("width", "var(--portal-r)") ?? false;
  }
  return portalRegistered;
}

/** Build the curtain for one companion and return its opening animations. */
function curtainFor(id: string, curtain: HTMLElement): Part[] {
  const far = "translate(0,0)";
  switch (id) {
    case "qubi": {
      if (!registerPortalRadius())
        return [{ el: curtain, frames: [{ opacity: 1 }, { opacity: 0 }] }];
      const sheet = el("curtain-sheet curtain-sheet--portal", curtain);
      const ring = el("curtain-portal-ring", curtain);
      return [
        {
          el: sheet,
          frames: [
            { "--portal-r": "0px" } as Keyframe,
            { "--portal-r": "150vmax" } as Keyframe,
          ],
        },
        {
          el: ring,
          frames: [
            { width: "0px", height: "0px", opacity: 1 },
            { width: "300vmax", height: "300vmax", opacity: 0 },
          ],
        },
      ];
    }
    case "pola": {
      const sheet = el("curtain-sheet curtain-sheet--jelly", curtain);
      el("curtain-jelly-wave", sheet);
      return [
        {
          el: sheet,
          frames: [
            { transform: far },
            { transform: "translateY(8%) scaleY(1.04)", offset: 0.18 },
            { transform: "translateY(-112%) scaleY(0.96)" },
          ],
        },
      ];
    }
    case "spin": {
      const left = el("curtain-sheet curtain-door curtain-door--left", curtain);
      const right = el(
        "curtain-sheet curtain-door curtain-door--right",
        curtain,
      );
      return [
        {
          el: left,
          frames: [{ transform: far }, { transform: "translateX(-104%)" }],
        },
        {
          el: right,
          frames: [{ transform: far }, { transform: "translateX(104%)" }],
        },
      ];
    }
    default: {
      // enti: ribbon cross slides away first, then four flaps fold out
      const flaps = ["top", "right", "bottom", "left"].map((side) =>
        el(`curtain-sheet curtain-flap curtain-flap--${side}`, curtain),
      );
      const bandH = el("curtain-ribbon curtain-ribbon--h", curtain);
      const bandV = el("curtain-ribbon curtain-ribbon--v", curtain);
      const out: Record<string, string> = {
        top: "translateY(-102%)",
        right: "translateX(102%)",
        bottom: "translateY(102%)",
        left: "translateX(-102%)",
      };
      return [
        {
          el: bandH,
          frames: [
            { transform: far },
            { transform: "translateX(115%)", opacity: 0 },
          ],
        },
        {
          el: bandV,
          frames: [
            { transform: far },
            { transform: "translateY(-115%)", opacity: 0 },
          ],
        },
        ...flaps.map((flap, i) => ({
          el: flap,
          delay: 220,
          frames: [
            { transform: far },
            { transform: out[["top", "right", "bottom", "left"][i]!]! },
          ],
        })),
      ];
    }
  }
}

function accountTarget(): DOMRect {
  const target = [
    ...document.querySelectorAll<HTMLElement>(
      ".header-controls .account-placeholder",
    ),
  ].find((node) => node.getBoundingClientRect().width > 0);
  if (target) {
    target.classList.add("companion-received");
    window.setTimeout(
      () => target.classList.remove("companion-received"),
      1400,
    );
    return target.getBoundingClientRect();
  }
  return new DOMRect(window.innerWidth - 56, 16, 40, 40);
}

export function playCompanionExit(stage: HTMLDivElement) {
  if (
    stage.dataset.companionState === "private" ||
    stage.dataset.perchPlacement !== "visible" ||
    document.hidden
  )
    return;

  const back = stage.querySelector(".companion-layer--back");
  const front = stage.querySelector(".companion-layer--front");
  if (!back || !front) return;

  const box = back.getBoundingClientRect();
  if (!box.width || box.bottom < 0 || box.top > window.innerHeight) return;

  const id = stage.dataset.companion ?? "qubi";
  const exit = document.createElement("div");
  exit.className = "companion-exit";
  exit.dataset.companion = id;
  exit.dataset.companionState = "success";
  exit.setAttribute("aria-hidden", "true");
  Object.assign(exit.style, {
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`,
  });
  exit.append(back.cloneNode(true), front.cloneNode(true));

  const reduce = window.matchMedia?.(
    "(prefers-reduced-motion: reduce)",
  )?.matches;
  const canAnimate = typeof exit.animate === "function" && !reduce;
  if (!canAnimate) {
    // short fade used by the original exit (also the test environment)
    document.body.append(exit);
    const finish = () => {
      window.clearTimeout(timeout);
      exit.remove();
    };
    const timeout = window.setTimeout(finish, 440);
    exit.addEventListener("animationend", (event) => {
      if (event.target === exit) finish();
    });
    return;
  }

  exit.classList.add("companion-exit--show");
  const curtain = document.createElement("div");
  curtain.className = `companion-curtain companion-curtain--${id}`;
  curtain.setAttribute("aria-hidden", "true");
  const parts = curtainFor(id, curtain);
  document.body.append(curtain, exit);
  // never leave the workspace covered (e.g. the tab is hidden mid-way and
  // animations pause): clean up after 6 s whatever happens
  const safety = window.setTimeout(() => {
    curtain.remove();
    exit.remove();
  }, 6000);

  // 1. hop to the centre of the screen
  const dx = window.innerWidth / 2 - (box.left + box.width / 2);
  const dy = window.innerHeight / 2 - (box.top + box.height / 2);
  const hop = exit.animate(
    [
      { transform: "translate(0,0) scale(1)" },
      {
        transform: `translate(${dx * 0.5}px, ${dy * 0.5 - 90}px) scale(1.2)`,
        offset: 0.5,
      },
      { transform: `translate(${dx}px, ${dy}px) scale(1.35)` },
    ],
    { duration: HOP, easing: "cubic-bezier(.3,.7,.3,1)", fill: "forwards" },
  );

  hop.finished
    .then(() => {
      // 2. open the curtain in the companion's own way
      const opening = parts.map(({ el: node, frames, delay = 0 }) =>
        node.animate(frames, {
          duration: OPEN,
          delay,
          easing: "cubic-bezier(.65,0,.35,1)",
          fill: "forwards",
        }),
      );
      exit.animate(
        [
          { transform: `translate(${dx}px, ${dy}px) scale(1.35)` },
          {
            transform: `translate(${dx}px, ${dy - 16}px) scale(1.42) rotate(-4deg)`,
            offset: 0.5,
          },
          { transform: `translate(${dx}px, ${dy}px) scale(1.35)` },
        ],
        { duration: OPEN, fill: "forwards" },
      );
      return Promise.all(opening.map((a) => a.finished));
    })
    .then(() => {
      curtain.remove();
      // 3. fly into the account icon and vanish
      const t = accountTarget();
      const tx = t.left + t.width / 2 - (box.left + box.width / 2);
      const ty = t.top + t.height / 2 - (box.top + box.height / 2);
      const s = Math.max(0.12, (t.width / box.width) * 0.7);
      return exit.animate(
        [
          { transform: `translate(${dx}px, ${dy}px) scale(1.35)`, opacity: 1 },
          {
            transform: `translate(${(dx + tx) / 2}px, ${Math.min(dy, ty) - 60}px) scale(0.8)`,
            opacity: 1,
            offset: 0.55,
          },
          { transform: `translate(${tx}px, ${ty}px) scale(${s})`, opacity: 0 },
        ],
        { duration: FLY, easing: "cubic-bezier(.5,0,.4,1)", fill: "forwards" },
      ).finished;
    })
    .catch(() => undefined)
    .finally(() => {
      window.clearTimeout(safety);
      curtain.remove();
      exit.remove();
    });
}
