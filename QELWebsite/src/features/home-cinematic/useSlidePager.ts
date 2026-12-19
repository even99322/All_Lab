import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";

/**
 * Presentation-style paging for the home page: the wheel, arrow / Page keys,
 * or the side controls move one slide at a time, with an eased glide between
 * slides (the scroll-driven scene animates during the glide). On touch screens
 * slides are native scroll-snap points (one slide per swipe).
 *
 * Slides are the tops of the home sections. The tall apparatus section adds
 * one slide per stop of its camera tour, and sections taller than the screen
 * add slides inside them so nothing is skipped. The page footer is the last
 * slide. When there is no slide to go to, the page scrolls normally, so the
 * wheel or a swipe can never be swallowed.
 */
export type SlidePager = {
  /** index of the home section the current slide belongs to */
  section: number;
  sections: number;
  atStart: boolean;
  atEnd: boolean;
  next: () => void;
  prev: () => void;
  goSection: (i: number) => void;
};

// apparatus tour: ring closed, opened (whole view), then each tour stop
const REVEAL_STOPS = [0, 0.45, 0.56, 0.67, 0.78, 0.89, 1];
const GLIDE_MS = 900;
const WHEEL_REST_MS = 200;
/** wheel distance (px) that turns one slide */
const WHEEL_STEP = 24;

type Stop = { y: number; section: number };
const easeInOut = (t: number) =>
  t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

function editable(el: EventTarget | null) {
  return (
    el instanceof HTMLElement &&
    (el.isContentEditable ||
      /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) ||
      !!el.closest("[role='dialog'], [role='menu'], [role='listbox']"))
  );
}

export function useSlidePager(root: RefObject<HTMLElement | null>): SlidePager {
  const [state, setState] = useState({
    section: 0,
    atStart: true,
    atEnd: false,
  });
  const [count, setCount] = useState(0);
  const api = useRef<{
    go: (dir: 1 | -1) => void;
    goSection: (i: number) => void;
  }>({ go: () => {}, goSection: () => {} });

  useEffect(() => {
    const page = root.current;
    if (!page) return;
    const reduced =
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const sections = Array.from(
      page.querySelectorAll<HTMLElement>("[data-home-shape]"),
    );
    queueMicrotask(() => setCount(sections.length));
    if (!sections.length) return;

    const maxY = () =>
      Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
    const stops = (): Stop[] => {
      const vh = window.innerHeight;
      const out: Stop[] = [];
      sections.forEach((s, si) => {
        const top = s.getBoundingClientRect().top + window.scrollY;
        const h = s.offsetHeight;
        if (s.classList.contains("home-reveal")) {
          for (const p of REVEAL_STOPS)
            out.push({ y: top + p * Math.max(0, h - vh), section: si });
          return;
        }
        out.push({ y: top, section: si });
        // clearly taller than the screen (phones): step through it
        if (h > vh * 1.25) {
          for (let y = top + vh * 0.85; y < top + h - vh * 1.02; y += vh * 0.85)
            out.push({ y, section: si });
          out.push({ y: top + h - vh, section: si });
        }
      });
      out.push({ y: maxY(), section: sections.length - 1 }); // footer
      const clean: Stop[] = [];
      for (const s of out.map((s) => ({
        ...s,
        y: Math.min(maxY(), Math.round(s.y)),
      })))
        if (!clean.length || s.y - clean[clean.length - 1]!.y > 4)
          clean.push(s);
      return clean;
    };
    const current = (list: Stop[]) => {
      const y = window.scrollY;
      let i = 0;
      for (let k = 0; k < list.length; k++) if (list[k]!.y <= y + 6) i = k;
      return i;
    };

    let raf = 0,
      gliding = false,
      glideStart = 0,
      lockUntil = 0;
    const html = document.documentElement;
    // Phones and tablets page with native scroll snapping (one slide per swipe);
    // the page then always scrolls even if anything here goes wrong.
    const snap =
      !reduced &&
      (window.matchMedia?.("(pointer: coarse)").matches ?? false) &&
      typeof CSS !== "undefined" &&
      CSS.supports?.("scroll-snap-stop", "always");
    const update = () => {
      const list = stops();
      const i = current(list);
      setState({
        section: list[i]?.section ?? 0,
        atStart: i <= 0 && window.scrollY < 6,
        atEnd: i >= list.length - 1,
      });
    };
    const finish = () => {
      gliding = false;
      if (snap) html.style.scrollSnapType = "y mandatory";
      lockUntil = performance.now() + 250;
      update();
    };
    const glideTo = (y: number) => {
      cancelAnimationFrame(raf);
      const from = window.scrollY,
        d = y - from;
      if (Math.abs(d) < 2) return;
      if (reduced) {
        window.scrollTo(0, y);
        update();
        return;
      }
      gliding = true;
      glideStart = performance.now();
      if (snap) html.style.scrollSnapType = "none";
      const t0 = performance.now();
      const step = (now: number) => {
        const t = Math.min(1, (now - t0) / GLIDE_MS);
        window.scrollTo(0, from + d * easeInOut(t));
        if (t < 1) raf = requestAnimationFrame(step);
        else finish();
      };
      raf = requestAnimationFrame(step);
    };
    /** The slide one step away, or null when there is none (let the browser scroll). */
    const targetOf = (dir: 1 | -1) => {
      const list = stops();
      let i = current(list);
      // between two slides (e.g. after a scroll-bar drag): going up lands on this one
      if (dir < 0 && window.scrollY - list[i]!.y > 6) i += 1;
      const target = list[i + dir];
      return target && Math.abs(target.y - window.scrollY) >= 2 ? target : null;
    };
    const busy = () => {
      // never stay stuck if a glide was interrupted
      if (gliding && performance.now() - glideStart > GLIDE_MS * 2) {
        cancelAnimationFrame(raf);
        finish();
      }
      return gliding || performance.now() < lockUntil;
    };
    const go = (dir: 1 | -1) => {
      const target = targetOf(dir);
      if (target) glideTo(target.y);
    };
    const goSection = (si: number) => {
      const target = stops().find((s) => s.section === si);
      if (target) glideTo(target.y);
    };
    api.current = { go, goSection };

    // Snap points at each slide (phones). Zero-size markers inside the page.
    const markers: HTMLElement[] = [];
    const placeMarkers = () => {
      if (!snap) return;
      const top = page.getBoundingClientRect().top + window.scrollY;
      // a swipe moves about one screen: no gap between snap points much beyond that
      const gap = window.innerHeight * 1.15;
      const list: Stop[] = [];
      for (const s of stops()) {
        const prev = list[list.length - 1];
        if (prev && s.y - prev.y > gap) {
          const n = Math.ceil((s.y - prev.y) / gap);
          for (let k = 1; k < n; k++)
            list.push({
              y: prev.y + ((s.y - prev.y) * k) / n,
              section: s.section,
            });
        }
        list.push(s);
      }
      while (markers.length > list.length) markers.pop()!.remove();
      list.forEach((s, k) => {
        let m = markers[k];
        if (!m) {
          m = document.createElement("div");
          m.className = "home-snap";
          m.setAttribute("aria-hidden", "true");
          page.appendChild(m);
          markers.push(m);
        }
        m.style.top = `${s.y - top}px`;
      });
    };
    if (snap) {
      placeMarkers();
      html.style.scrollSnapType = "y mandatory";
    }
    const resized =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            placeMarkers();
            update();
          });
    resized?.observe(page);

    // The wheel: one slide per gesture. A gesture is a stream of events with
    // short gaps (trackpads, Firefox's line steps); its deltas add up until they
    // are enough for one slide.
    let lastWheel = 0,
      sum = 0,
      fired = false;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
      if (editable(e.target) || !e.deltaY) return;
      const now = performance.now();
      if (now - lastWheel > WHEEL_REST_MS) {
        sum = 0;
        fired = false;
      }
      lastWheel = now;
      const dir = e.deltaY > 0 ? 1 : -1;
      if (!gliding && !targetOf(dir)) return; // nothing to page to: scroll normally
      e.preventDefault();
      if (fired || busy()) return;
      const unit =
        e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? window.innerHeight : 1;
      sum += e.deltaY * unit;
      if (Math.abs(sum) < WHEEL_STEP) return;
      fired = true;
      go(sum > 0 ? 1 : -1);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || editable(e.target)) return;
      const down =
        ["ArrowDown", "PageDown"].includes(e.key) ||
        (e.key === " " && !e.shiftKey);
      const up =
        ["ArrowUp", "PageUp"].includes(e.key) || (e.key === " " && e.shiftKey);
      if (!down && !up) return;
      // keep Space for buttons and links
      if (
        e.key === " " &&
        e.target instanceof HTMLElement &&
        e.target.closest("a, button")
      )
        return;
      if (!gliding && !targetOf(down ? 1 : -1)) return;
      e.preventDefault();
      if (!busy()) go(down ? 1 : -1);
    };
    const onScroll = () => {
      if (!gliding) update();
    };
    window.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    queueMicrotask(update);
    return () => {
      cancelAnimationFrame(raf);
      resized?.disconnect();
      markers.forEach((m) => m.remove());
      if (snap) html.style.scrollSnapType = "";
      window.removeEventListener("wheel", onWheel);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [root]);

  const next = useCallback(() => api.current.go(1), []);
  const prev = useCallback(() => api.current.go(-1), []);
  const goSection = useCallback((i: number) => api.current.goSection(i), []);
  return { ...state, sections: count, next, prev, goSection };
}
