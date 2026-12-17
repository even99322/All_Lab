import { useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP);

/** A reversible hero fade over native scroll; profile content stays readable. */
export function useProfessorHeroMotion() {
  const ref = useRef<HTMLElement>(null);
  useGSAP(
    () => {
      const root = ref.current;
      if (!root || typeof window.matchMedia !== "function") return;
      const hero = root.querySelector<HTMLElement>(".professor-hero");
      if (!hero) return;
      gsap.registerPlugin(ScrollTrigger);
      const media = gsap.matchMedia();
      media.add("(prefers-reduced-motion: no-preference)", () => {
        const headerHeight = () =>
          document.querySelector(".site-header")?.getBoundingClientRect()
            .height ?? 0;
        gsap.fromTo(
          hero.querySelectorAll("[data-hero-fade]"),
          { opacity: 1, y: 0 },
          {
            opacity: 0,
            y: -16,
            ease: "none",
            scrollTrigger: {
              trigger: hero,
              start: () => `top top+=${headerHeight()}`,
              end: () => `bottom top+=${headerHeight() + 24}`,
              scrub: true,
              invalidateOnRefresh: true,
            },
          },
        );
      });
      return () => media.revert();
    },
    { scope: ref },
  );
  return ref;
}
