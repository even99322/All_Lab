import { useSyncExternalStore } from "react";
const snapshot = () =>
  window.matchMedia?.("(max-width: 600px)").matches ?? false;
function subscribe(update: () => void) {
  if (!window.matchMedia) return () => undefined;
  const query = window.matchMedia("(max-width: 600px)");
  query.addEventListener("change", update);
  return () => query.removeEventListener("change", update);
}
export const useCompactPhysics = () =>
  useSyncExternalStore(subscribe, snapshot, () => false);
