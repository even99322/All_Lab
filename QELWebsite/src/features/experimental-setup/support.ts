import { useSyncExternalStore } from "react";
export function canUseWebGL(): boolean {
  if (
    typeof window === "undefined" ||
    typeof window.WebGL2RenderingContext === "undefined"
  )
    return false;
  try {
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("webgl2", {
      failIfMajorPerformanceCaveat: false,
    });
    if (!context) return false;
    context.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}
const query = "(prefers-reduced-motion: reduce)";
function getReducedMotion() {
  try {
    return window.matchMedia?.(query).matches ?? false;
  } catch {
    return false;
  }
}
function subscribe(onChange: () => void) {
  if (!window.matchMedia) return () => undefined;
  const media = window.matchMedia(query);
  media.addEventListener?.("change", onChange);
  return () => media.removeEventListener?.("change", onChange);
}
export function useReducedMotion() {
  return useSyncExternalStore(subscribe, getReducedMotion, () => true);
}
