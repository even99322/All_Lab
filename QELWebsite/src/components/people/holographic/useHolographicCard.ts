import { useEffect, type RefObject } from "react";
import { createHoloInteraction } from "./holoInteraction";

let shared: ReturnType<typeof createHoloInteraction> | null = null;
let users = 0;
export function useHolographicCard(
  root: RefObject<HTMLElement | null>,
  enabled: boolean,
  flipped: boolean,
) {
  useEffect(() => {
    if (!enabled || !root.current || typeof window.matchMedia !== "function")
      return;
    const manager = (shared ??= createHoloInteraction());
    users++;
    const unregister = manager.register(root.current);
    return () => {
      unregister();
      if (!--users) {
        manager.dispose();
        shared = null;
      }
    };
  }, [root, enabled]);
  useEffect(() => {
    if (!enabled || !root.current) return;
    if (flipped) shared?.release(root.current);
    else shared?.refresh();
  }, [root, enabled, flipped]);
}
