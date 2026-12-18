import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";

/**
 * Presentation-style paging for the home page: the wheel, arrow / Page keys,
 * a swipe or the side controls move one slide at a time, with an eased glide
 * between slides (the scroll-driven scene animates during the glide).
 *
 * Slides are the tops of the home sections. The tall apparatus section adds
 * one slide per stop of its camera tour, and sections taller than the screen
 * add slides inside them so nothing is skipped. The page footer is the last
 * slide. Normal scrolling still works for scroll bars and assistive tech.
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
const WHEEL_REST_MS = 220;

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
      lockUntil = 0;
    const update = () => {
      const list = stops();
      const i = current(list);
      setState({
        section: list[i]?.section ?? 0,
        atStart: i <= 0 && window.scrollY < 6,
        atEnd: i >= list.length - 1,
      });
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
      const t0 = performance.now();
      const step = (now: number) => {
        const t = Math.min(1, (now - t0) / GLIDE_MS);
        window.scrollTo(0, from + d * easeInOut(t));
        if (t < 1) raf = requestAnimationFrame(step);
        else {
          gliding = false;
          lockUntil = performance.now() + 250;
          update();
        }
      };
      raf = requestAnimationFrame(step);
    };
    const go = (dir: 1 | -1) => {
      const list = stops();
      let i = current(list);
      // between two slides (e.g. after a scroll-bar drag): going up lands on this one
      if (dir < 0 && window.scrollY - list[i]!.y > 6) i += 1;
      const target = list[Math.max(0, Math.min(list.length - 1, i + dir))];
      if (target) glideTo(target.y);
    };
    const goSection = (si: number) => {
      const target = stops().find((s) => s.section === si);
      if (target) glideTo(target.y);
    };
    api.current = { go, goSection };

    // the wheel: one slide per gesture (trackpads send a stream of events)
    let lastWheel = 0;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
      if (editable(e.target)) return;
      e.preventDefault();
      const now = performance.now();
      const fresh = now - lastWheel > WHEEL_REST_MS;
      lastWheel = now;
      if (gliding || now < lockUntil || !fresh || Math.abs(e.deltaY) < 4)
        return;
      go(e.deltaY > 0 ? 1 : -1);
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
      e.preventDefault();
      if (!gliding) go(down ? 1 : -1);
    };
    let touchY: number | null = null;
    const onTouchStart = (e: TouchEvent) => {
      touchY = e.touches.length === 1 ? e.touches[0]!.clientY : null;
    };
    const onTouchMove = (e: TouchEvent) => {
      if (touchY !== null && !editable(e.target)) e.preventDefault();
    };
    const onTouchEnd = (e: TouchEvent) => {
      if (touchY === null) return;
      const dy = touchY - (e.changedTouches[0]?.clientY ?? touchY);
      touchY = null;
      if (Math.abs(dy) > 40 && !gliding) go(dy > 0 ? 1 : -1);
    };
    const onScroll = () => {
      if (!gliding) update();
    };
    window.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("keydown", onKey);
    page.addEventListener("touchstart", onTouchStart, { passive: true });
    page.addEventListener("touchmove", onTouchMove, { passive: false });
    page.addEventListener("touchend", onTouchEnd, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    queueMicrotask(update);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("wheel", onWheel);
      window.removeEventListener("keydown", onKey);
      page.removeEventListener("touchstart", onTouchStart);
      page.removeEventListener("touchmove", onTouchMove);
      page.removeEventListener("touchend", onTouchEnd);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [root]);

  const next = useCallback(() => api.current.go(1), []);
  const prev = useCallback(() => api.current.go(-1), []);
  const goSection = useCallback((i: number) => api.current.goSection(i), []);
  return { ...state, sections: count, next, prev, goSection };
}
