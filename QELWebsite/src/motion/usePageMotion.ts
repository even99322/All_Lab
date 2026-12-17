import { useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP);

/** Scoped editorial entrance and scroll reveals; content remains visible without motion. */
export function usePageMotion(pageKey: string) {
  const ref = useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const root = ref.current;
      if (!root || typeof window.matchMedia !== "function") return;

      gsap.registerPlugin(ScrollTrigger);
      const media = gsap.matchMedia();
      media.add(
        "(prefers-reduced-motion: no-preference)",
        () => {
          const heroCopy = gsap.utils.toArray<HTMLElement>(
            ".editorial-hero__copy > [data-reveal], .v02b-hero__copy > [data-reveal]",
            root,
          );
          const heroMedia = root.querySelector<HTMLElement>(
            ".editorial-hero__media, .v02b-hero__media",
          );

          if (heroCopy.length || heroMedia) {
            const intro = gsap.timeline({ defaults: { ease: "power2.out" } });
            if (heroCopy.length) {
              intro.from(heroCopy, {
                autoAlpha: 0,
                y: 16,
                duration: 0.62,
                stagger: 0.09,
                clearProps: "opacity,visibility,transform",
              });
            }
            if (heroMedia) {
              intro.from(
                heroMedia,
                {
                  autoAlpha: 0,
                  scale: 0.985,
                  duration: 0.86,
                  clearProps: "opacity,visibility,transform",
                },
                0.16,
              );
            }
          }

          const scrollItems = gsap.utils
            .toArray<HTMLElement>("[data-reveal]", root)
            .filter((item) => !item.closest(".editorial-hero, .v02b-hero"));
          const revealContext = gsap.context(() => {}, root);
          scrollItems.forEach((item, index) => {
            const reveal = revealContext.add(`reveal${index}`, () =>
              gsap.fromTo(
                item,
                { autoAlpha: 0, y: 20 },
                {
                  autoAlpha: 1,
                  y: 0,
                  duration: 0.64,
                  ease: "power2.out",
                  clearProps: "opacity,visibility,transform",
                },
              ),
            );
            ScrollTrigger.create({
              trigger: item,
              start: "top 88%",
              once: true,
              onEnter: () => reveal(),
            });
          });

          return () => revealContext.revert();
        },
        ref,
      );

      return () => media.revert();
    },
    { scope: ref, dependencies: [pageKey], revertOnUpdate: true },
  );

  return ref;
}
