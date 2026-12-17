import type { RefObject } from "react";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP);

/** Pointer motion touches only the outer tilt/image/glare layers, never the flip. */
export function useMemberCardMotion(
  rootRef: RefObject<HTMLElement | null>,
  enabled = true,
) {
  useGSAP(
    (_, contextSafe) => {
      const root = rootRef.current;
      if (
        !enabled ||
        !root ||
        !contextSafe ||
        typeof window.matchMedia !== "function"
      )
        return;
      const media = gsap.matchMedia();
      media.add(
        "(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)",
        () => {
          const tilt = root.querySelector<HTMLElement>(".member-card__tilt")!;
          const image = root.querySelector<HTMLElement>(
            ".member-card__portrait-image",
          )!;
          const glare = root.querySelectorAll<HTMLElement>(
            ".member-card__sweep",
          );
          let rect: DOMRect | null = null;
          let active = false;
          let frame = 0;
          let clientX = 0,
            clientY = 0;
          let setters: ReturnType<typeof gsap.quickTo>[] | null = null;
          const initialize = contextSafe(() => {
            if (!setters)
              setters = [
                gsap.quickTo(tilt, "rotationX", {
                  duration: 0.2,
                  ease: "power2.out",
                }),
                gsap.quickTo(tilt, "rotationY", {
                  duration: 0.2,
                  ease: "power2.out",
                }),
                gsap.quickTo(image, "x", { duration: 0.2, ease: "power2.out" }),
                gsap.quickTo(image, "y", { duration: 0.2, ease: "power2.out" }),
                gsap.quickTo(glare, "xPercent", {
                  duration: 0.18,
                  ease: "power2.out",
                }),
                gsap.quickTo(glare, "yPercent", {
                  duration: 0.18,
                  ease: "power2.out",
                }),
              ];
          });
          const refreshRect = () => {
            if (active) rect = root.getBoundingClientRect();
          };
          const paint = () => {
            frame = 0;
            if (!active || !rect || !setters) return;
            const x = Math.max(
              -1,
              Math.min(1, ((clientX - rect.left) / rect.width) * 2 - 1),
            );
            const y = Math.max(
              -1,
              Math.min(1, ((clientY - rect.top) / rect.height) * 2 - 1),
            );
            setters[0]!(-y * 5);
            setters[1]!(x * 6);
            setters[2]!(x * 4);
            setters[3]!(y * 4);
            setters[4]!(x * 24);
            setters[5]!(y * 18);
          };
          const enter = (event: PointerEvent) => {
            if (
              event.pointerType !== "mouse" ||
              root.dataset.entering === "true"
            )
              return;
            initialize();
            active = true;
            rect = root.getBoundingClientRect();
            root.dataset.hovered = "true";
            window.addEventListener("scroll", refreshRect, { passive: true });
            window.addEventListener("resize", refreshRect, { passive: true });
          };
          const move = (event: PointerEvent) => {
            if (event.pointerType !== "mouse") return;
            if (!active) enter(event);
            if (!active) return;
            clientX = event.clientX;
            clientY = event.clientY;
            if (!frame) frame = requestAnimationFrame(paint);
          };
          const leave = () => {
            active = false;
            delete root.dataset.hovered;
            cancelAnimationFrame(frame);
            frame = 0;
            setters?.forEach((set) => set(0));
            window.removeEventListener("scroll", refreshRect);
            window.removeEventListener("resize", refreshRect);
          };
          root.addEventListener("pointerenter", enter);
          root.addEventListener("pointermove", move);
          root.addEventListener("pointerleave", leave);
          root.addEventListener("pointercancel", leave);
          return () => {
            leave();
            root.removeEventListener("pointerenter", enter);
            root.removeEventListener("pointermove", move);
            root.removeEventListener("pointerleave", leave);
            root.removeEventListener("pointercancel", leave);
            gsap.killTweensOf([tilt, image, ...glare]);
            gsap.set([tilt, image, ...glare], { clearProps: "transform" });
          };
        },
      );
      return () => media.revert();
    },
    { scope: rootRef, dependencies: [enabled], revertOnUpdate: true },
  );
}
