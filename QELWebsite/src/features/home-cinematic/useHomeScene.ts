import { useEffect, type RefObject } from "react";
import type { ParticleField } from "./particleField";
import { tourStops } from "./homeCopy";

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = (t: number) => t * t * (3 - 2 * t);
const APPARATUS_RATIO = 1440 / 824;

/**
 * Drives the cinematic home page from one animation loop:
 * particle stages per section, the reveal (ring opens onto the apparatus,
 * then a camera tour over it), giant outline words, hover previews, the
 * magnetic call-to-action and text reveals.
 *
 * Without motion (reduced motion) everything is laid out statically and the
 * particles are drawn once per scroll. Without WebGL the page still works,
 * only the particles are missing.
 */
export function useHomeScene(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const page = root.current;
    if (!page) return;
    const reduced =
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const fine = window.matchMedia?.("(pointer: fine)").matches ?? false;
    const q = <T extends Element>(sel: string) => page.querySelector<T>(sel);
    const sections = Array.from(
      page.querySelectorAll<HTMLElement>("[data-home-shape]"),
    );
    const reveal = q<HTMLElement>(".home-reveal");
    const win = q<HTMLElement>(".home-reveal__window");
    const frame = q<HTMLElement>(".home-reveal__frame");
    const title = q<HTMLElement>(".home-reveal__title");
    const hint = q<HTMLElement>(".home-reveal__hint");
    const calls = Array.from(page.querySelectorAll<HTMLElement>("[data-stop]"));
    const giants = Array.from(
      page.querySelectorAll<HTMLElement>(".home-giant"),
    );
    const cta = q<HTMLElement>(".home-cta__button");
    const canvas = q<HTMLCanvasElement>(".home-particles");

    // text reveals
    let io: IntersectionObserver | null = null;
    const revealItems = page.querySelectorAll<HTMLElement>(
      ".home-in, .home-mask",
    );
    if (reduced || typeof IntersectionObserver === "undefined") {
      revealItems.forEach((el) => el.classList.add("is-in"));
    } else {
      page.classList.add("is-animated");
      io = new IntersectionObserver(
        (entries) =>
          entries.forEach((e) => {
            if (e.isIntersecting) e.target.classList.add("is-in");
          }),
        { threshold: 0.2 },
      );
      revealItems.forEach((el) => io?.observe(el));
    }
    // Switching language re-creates the title lines; reveal the new ones too,
    // otherwise they stay hidden below their masks.
    const revealSelector = ".home-in, .home-mask";
    const revealAdded =
      typeof MutationObserver === "undefined"
        ? null
        : new MutationObserver((records) =>
            records.forEach((record) =>
              record.addedNodes.forEach((node) => {
                if (!(node instanceof HTMLElement)) return;
                const added = [
                  ...(node.matches(revealSelector) ? [node] : []),
                  ...node.querySelectorAll<HTMLElement>(revealSelector),
                ];
                added.forEach((el) =>
                  io ? io.observe(el) : el.classList.add("is-in"),
                );
              }),
            ),
          );
    revealAdded?.observe(page, { childList: true, subtree: true });

    // three.js is loaded only on the home page, after first paint
    let field: ParticleField | null = null;
    let disposed = false;
    const resize = () =>
      field?.resize(
        window.innerWidth,
        window.innerHeight,
        window.devicePixelRatio || 1,
      );
    const isLight = () => document.documentElement.dataset.theme === "light";
    const themeWatch =
      typeof MutationObserver === "undefined"
        ? null
        : new MutationObserver(() => {
            field?.setLight(isLight());
            if (reduced) onScrollStatic();
          });
    themeWatch?.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    if (canvas && "WebGLRenderingContext" in window) {
      void import("./particleField")
        .then(({ canUseWebGL, ParticleField }) => {
          if (disposed) return;
          if (!canUseWebGL()) throw new Error("no webgl");
          field = new ParticleField(
            canvas,
            window.innerWidth < 700 ? 2400 : 6000,
          );
          resize();
          field.setLight(isLight());
          if (reduced) onScrollStatic();
        })
        .catch(() => page.classList.add("no-particles"));
    } else {
      page.classList.add("no-particles");
    }
    window.addEventListener("resize", resize);

    // pointer
    let tx = window.innerWidth / 2,
      ty = window.innerHeight / 2,
      cx = tx,
      cy = ty;
    let pointer: { x: number; y: number } | null = null;
    const toWorld = (px: number, py: number) => {
      const u = field?.unit ?? 0.01;
      return {
        x: (px - window.innerWidth / 2) * u,
        y: -(py - window.innerHeight / 2) * u,
      };
    };
    const onMove = (e: PointerEvent) => {
      tx = e.clientX;
      ty = e.clientY;
      pointer = toWorld(e.clientX, e.clientY);
      if (cta && !reduced && fine) {
        const r = cta.getBoundingClientRect();
        const dx = e.clientX - (r.left + r.width / 2),
          dy = e.clientY - (r.top + r.height / 2);
        cta.style.transform =
          Math.hypot(dx, dy) < 150
            ? `translate(${dx * 0.3}px, ${dy * 0.3}px)`
            : "";
      }
    };
    const onLeave = () => {
      pointer = null;
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("pointerdown", onMove, { passive: true });
    document.documentElement.addEventListener("pointerleave", onLeave);

    const stageNow = () => {
      if (!sections.length) return 0;
      const mid = window.scrollY + window.innerHeight * 0.2;
      let i = 0;
      while (i < sections.length - 1 && sections[i + 1]!.offsetTop <= mid) i++;
      const s = sections[i]!;
      const f = (mid - s.offsetTop) / Math.max(1, s.offsetHeight);
      const span = s === reveal ? 0.1 : 0.3;
      // each section names its particle shape, so removing a section
      // never shifts the shapes of the ones after it
      const shape = (el: HTMLElement) => Number(el.dataset.homeShape ?? 0);
      const next = sections[i + 1];
      const mix = next ? smooth(clamp((f - (1 - span)) / span)) : 0;
      return shape(s) + (next ? (shape(next) - shape(s)) * mix : 0);
    };

    let raf = 0,
      sm = stageNow();
    const t0 = performance.now();
    const draw = (now: number, ease: number) => {
      const t = reduced ? 0 : (now - t0) / 1000;
      const vw = window.innerWidth,
        vh = window.innerHeight;
      cx += (tx - cx) * 0.18;
      cy += (ty - cy) * 0.18;
      if (!reduced)
        giants.forEach((g) => {
          const r = g.parentElement?.getBoundingClientRect();
          if (r) g.style.transform = `translateX(${(r.top / vh) * -18}vw)`;
        });

      // reveal: ring opens, then the camera tour
      let ring = { x: 0, y: 0, r: 2 };
      let open = 1;
      if (reveal && win && frame) {
        const rr = reveal.getBoundingClientRect();
        const p = reduced ? 0.5 : clamp(-rr.top / Math.max(1, rr.height - vh));
        const wr = win.getBoundingClientRect();
        const minR = Math.min(wr.width, wr.height) * 0.17,
          maxR = Math.hypot(wr.width, wr.height) / 2 + 60;
        open = reduced ? 1 : smooth(clamp((p - 0.06) / 0.36));
        const rPx = minR + (maxR - minR) * open;
        win.style.setProperty("--home-r", `${rPx}px`);
        const c = toWorld(wr.left + wr.width / 2, wr.top + wr.height / 2);
        ring = { x: c.x, y: c.y, r: rPx * (field?.unit ?? 0.01) };
        if (title) {
          title.style.transform = `translate(-50%, -50%) scale(${1 + open ** 2 * 7})`;
          title.style.opacity = String(1 - smooth(clamp((open - 0.45) / 0.4)));
        }
        if (hint) hint.style.opacity = String(1 - smooth(clamp(p / 0.12)));
        const qv = clamp((p - 0.45) / 0.55) * (tourStops.length - 1);
        const qi = Math.min(tourStops.length - 2, Math.floor(qv));
        const qk = smooth(clamp((qv - qi - 0.25) / 0.5));
        const a = tourStops[qi]!,
          b = tourStops[qi + 1]!;
        const fx = a.fx + (b.fx - a.fx) * qk,
          fy = a.fy + (b.fy - a.fy) * qk,
          sc = a.s + (b.s - a.s) * qk;
        const W =
          vw < 700
            ? wr.height * APPARATUS_RATIO * 1.05
            : Math.max(wr.width, wr.height * APPARATUS_RATIO);
        const H = W / APPARATUS_RATIO;
        const zoom = vw < 700 ? Math.max(0.45, sc * 0.5) : sc;
        frame.style.width = `${W}px`;
        frame.style.height = `${H}px`;
        frame.style.transform = `translate(${wr.width / 2 - fx * W * zoom}px, ${wr.height / 2 - fy * H * zoom}px) scale(${zoom})`;
        const touring = p > 0.45;
        reveal.classList.toggle("is-touring", touring);
        const active = touring ? tourStops[Math.round(qv)]?.id : "";
        calls.forEach((el) => {
          el.classList.toggle("is-on", el.dataset.stop === active);
          el.style.setProperty("--home-z", String(1 / zoom));
        });
      }

      if (field) {
        sm += (stageNow() - sm) * (reduced ? 1 : 0.1);
        const idx = Math.floor(sm),
          k = sm - idx;
        let orbit = { x: 0, y: 0, r: 1.2 };
        if (cta) {
          const r = cta.getBoundingClientRect();
          const c = toWorld(r.left + r.width / 2, r.top + r.height / 2);
          orbit = {
            x: c.x,
            y: c.y,
            r: Math.max(r.width, 120) * 0.62 * field.unit,
          };
        }
        const ringFade = 1 - 0.7 * smooth(clamp((open - 0.6) / 0.4));
        let fade =
          idx === 3
            ? ringFade + (0.55 - ringFade) * k
            : idx === 4
              ? 0.55 + 0.45 * k
              : 1;
        // fade out as the page ends so the footer stays clean
        fade *= clamp(
          (page.getBoundingClientRect().bottom - vh * 0.55) / (vh * 0.45),
        );
        field.frame(
          {
            stage: sm,
            time: t,
            ring,
            orbit,
            pointer: reduced ? null : pointer,
            tilt: { x: cx / vw - 0.5, y: cy / vh - 0.5 },
            fade,
          },
          ease,
        );
      }
    };
    const loop = (now: number) => {
      draw(now, 0.1);
      raf = requestAnimationFrame(loop);
    };
    const onScrollStatic = () => draw(performance.now(), 1);
    if (reduced) {
      onScrollStatic();
      window.addEventListener("scroll", onScrollStatic, { passive: true });
      window.addEventListener("resize", onScrollStatic);
    } else {
      raf = requestAnimationFrame(loop);
    }

    return () => {
      cancelAnimationFrame(raf);
      io?.disconnect();
      revealAdded?.disconnect();
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerdown", onMove);
      document.documentElement.removeEventListener("pointerleave", onLeave);
      window.removeEventListener("scroll", onScrollStatic);
      window.removeEventListener("resize", onScrollStatic);
      page.classList.remove("is-animated", "no-particles");
      disposed = true;
      themeWatch?.disconnect();
      field?.dispose();
    };
  }, [root]);
}
