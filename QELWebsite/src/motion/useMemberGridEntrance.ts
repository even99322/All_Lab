import type { RefObject } from "react";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP);

/** One observer batches only visible cards; no perpetual animation per card. */
export function useMemberGridEntrance(rootRef: RefObject<HTMLElement | null>) {
  useGSAP(
    (_, contextSafe) => {
      const root = rootRef.current;
      if (
        !root ||
        !contextSafe ||
        typeof IntersectionObserver === "undefined" ||
        typeof window.matchMedia !== "function"
      )
        return;
      const media = gsap.matchMedia();
      media.add("(prefers-reduced-motion: no-preference)", () => {
        const cards = Array.from(
          root.querySelectorAll<HTMLElement>(".member-flip-card"),
        );
        const running = new Set<gsap.core.Tween>();
        let active = true;
        gsap.set(cards, { autoAlpha: 0, y: 18, force3D: false });
        const reveal = contextSafe((elements: HTMLElement[]) => {
          if (!active) return;
          elements.forEach((card) => {
            card.dataset.entering = "true";
          });
          const tween = gsap.to(elements, {
            autoAlpha: 1,
            y: 0,
            duration: 0.5,
            stagger: 0.07,
            ease: "power2.out",
            clearProps: "opacity,visibility,transform",
            onComplete: () => {
              elements.forEach((card) => {
                delete card.dataset.entering;
              });
              running.delete(tween);
            },
          });
          running.add(tween);
        });
        const observer = new IntersectionObserver(
          (entries) => {
            const visible = entries
              .filter((entry) => entry.isIntersecting)
              .map((entry) => entry.target as HTMLElement);
            if (!visible.length) return;
            visible.forEach((card) => observer.unobserve(card));
            reveal(visible);
          },
          { threshold: 0.08 },
        );
        cards.forEach((card) => observer.observe(card));
        return () => {
          active = false;
          observer.disconnect();
          running.forEach((tween) => tween.kill());
          cards.forEach((card) => {
            delete card.dataset.entering;
          });
        };
      });
      return () => media.revert();
    },
    { scope: rootRef },
  );
}
