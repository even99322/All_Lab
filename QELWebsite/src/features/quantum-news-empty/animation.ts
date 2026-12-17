import { useState, useSyncExternalStore } from "react";
const query = "(prefers-reduced-motion: reduce)";
function snapshot() {
  return (
    typeof window.matchMedia === "function" && window.matchMedia(query).matches
  );
}
function subscribe(listener: () => void) {
  if (typeof window.matchMedia !== "function") return () => {};
  const media = window.matchMedia(query);
  media.addEventListener("change", listener);
  return () => media.removeEventListener("change", listener);
}
export function useReducedMotion() {
  return useSyncExternalStore(subscribe, snapshot, () => true);
}
/** CSS owns one-shot frames. No timers, intervals or RAF loops to leak. */
export function useIllustrativePlayback() {
  const reduced = useReducedMotion();
  const [run, setRun] = useState(0);
  const [complete, setComplete] = useState(false);
  return {
    run,
    reduced,
    complete: complete || (run > 0 && reduced),
    playing: run > 0 && !complete && !reduced,
    play: () => {
      setComplete(false);
      setRun((n) => n + 1);
    },
    finish: () => setComplete(true),
  };
}
