import { useEffect, useRef, useState } from "react";
export const EFFECT_COUNT = 10;
/** Ten equal-width bins. No dates, storage, exclusion of repeats or render-time draw. */
export function chooseEffect(random: () => number = Math.random): number {
  const value = random();
  if (!Number.isFinite(value) || value < 0 || value >= 1)
    throw new RangeError("Random must be in [0, 1).");
  return Math.floor(value * EFFECT_COUNT);
}
/** Owned by NewsPage, not the conditionally mounted illustration. SSR starts null. */
export function useQuantumSelection(eligible: boolean, choose = chooseEffect) {
  const chosen = useRef<number | null>(null);
  const [index, setIndex] = useState<number | null>(null);
  useEffect(() => {
    if (eligible && chosen.current === null) {
      chosen.current = choose();
      setIndex(chosen.current);
    }
  }, [eligible, choose]);
  // A browser Back/Forward cache restoration is a new entry, not a re-render.
  useEffect(() => {
    const restored = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      chosen.current = eligible ? choose() : null;
      setIndex(chosen.current);
    };
    window.addEventListener("pageshow", restored);
    return () => window.removeEventListener("pageshow", restored);
  }, [eligible, choose]);
  return index;
}
