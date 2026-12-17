import type { RefObject } from "react";
import { useGSAP } from "@gsap/react";
import { gsap } from "gsap";

gsap.registerPlugin(useGSAP);

/** One observer handles entrance and visibility; breathing pauses outside view. */
export function useAlumniWallMotion(
  rootRef: RefObject<HTMLDivElement | null>,
  rosterKey: string,
) {
  useGSAP(
    () => {
      const root = rootRef.current;
      if (
        !root ||
        typeof IntersectionObserver === "undefined" ||
        typeof window.matchMedia !== "function"
      )
        return;
      const media = gsap.matchMedia();
      media.add(
        {
          motion: "(prefers-reduced-motion: no-preference)",
          reduced: "(prefers-reduced-motion: reduce)",
        },
        (context) => {
          const badges = Array.from(
            root.querySelectorAll<HTMLElement>(".alumni-badge"),
          );
          const shown = new WeakSet<HTMLElement>();
          const animation = gsap.context(() => {}, root);
          let active = true;
          const visibility = () => {
            root.dataset.pageVisible = String(
              document.visibilityState !== "hidden",
            );
          };
          visibility();
          document.addEventListener("visibilitychange", visibility);
          if (context.conditions?.motion)
            gsap.set(badges, { autoAlpha: 0, y: 12, force3D: false });
          else gsap.set(badges, { clearProps: "opacity,visibility,transform" });
          const reveal = animation.add("reveal", (items: HTMLElement[]) => {
            items.forEach((item) => {
              item.dataset.entering = "true";
            });
            gsap.to(items, {
              autoAlpha: 1,
              y: 0,
              duration: 0.5,
              stagger: { amount: 0.24 },
              ease: "power2.out",
              clearProps: "opacity,visibility,transform",
              onComplete: () => {
                items.forEach((item) => {
                  delete item.dataset.entering;
                });
              },
            });
          });
          const observer = new IntersectionObserver(
            (entries) => {
              if (!active) return;
              const incoming: HTMLElement[] = [];
              entries.forEach((entry) => {
                const badge = entry.target as HTMLElement;
                badge.dataset.inView = String(entry.isIntersecting);
                if (entry.isIntersecting && !shown.has(badge)) {
                  shown.add(badge);
                  if (context.conditions?.motion) incoming.push(badge);
                }
              });
              if (incoming.length) reveal(incoming);
            },
            { threshold: 0.08 },
          );
          badges.forEach((badge) => observer.observe(badge));
          return () => {
            active = false;
            observer.disconnect();
            document.removeEventListener("visibilitychange", visibility);
            animation.revert();
            badges.forEach((badge) => {
              delete badge.dataset.inView;
              delete badge.dataset.entering;
            });
            delete root.dataset.pageVisible;
          };
        },
      );
      return () => media.revert();
    },
    { scope: rootRef, dependencies: [rosterKey], revertOnUpdate: true },
  );
}
