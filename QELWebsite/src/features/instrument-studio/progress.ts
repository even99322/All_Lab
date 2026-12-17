import { useMemo, useSyncExternalStore } from "react";

export const progressKey = "qel-instrument-lessons-v1";
export const vnaProgressPrefix = "vna-zna-v2";
export const requiredLessons = {
  dc: Array.from({ length: 7 }, (_, i) => `dc-gs200-v2-${i}`),
  vna: Array.from({ length: 11 }, (_, i) => `${vnaProgressPrefix}-${i}`),
};
const changed = "qel-instrument-progress";
let volatile: string | null = null;
let storageFailed = false;
export function parseProgress(raw: string): string[] {
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value)
      ? [
          ...new Set(
            value.filter(
              (v): v is string =>
                typeof v === "string" &&
                (/^(dc|dc-gs200-v2|vna|quantum)-[0-6]$/.test(v) ||
                  /^vna-zna-v2-([0-9]|10)$/.test(v) ||
                  /^quantum-time-v1-[0-8]$/.test(v)),
            ),
          ),
        ]
      : [];
  } catch {
    return [];
  }
}
function snapshot(): string {
  if (storageFailed && volatile !== null) return volatile;
  try {
    return localStorage.getItem(progressKey) ?? "[]";
  } catch {
    return volatile ?? "[]";
  }
}
export function saveProgress(
  value: string[] | ((previous: string[]) => string[]),
) {
  const next =
    typeof value === "function" ? value(parseProgress(snapshot())) : value;
  volatile = JSON.stringify(parseProgress(JSON.stringify(next)));
  try {
    localStorage.setItem(progressKey, volatile);
    storageFailed = false;
  } catch {
    storageFailed = true;
  }
  window.dispatchEvent(new Event(changed));
}
function subscribe(listener: () => void) {
  const storage = (event: StorageEvent) => {
    if (event.key === progressKey || event.key === null) {
      volatile = null;
      storageFailed = false;
      listener();
    }
  };
  window.addEventListener(changed, listener);
  window.addEventListener("storage", storage);
  return () => {
    window.removeEventListener(changed, listener);
    window.removeEventListener("storage", storage);
  };
}
export function useLessonProgress(): [string[], typeof saveProgress] {
  const raw = useSyncExternalStore(subscribe, snapshot, () => "[]");
  return [useMemo(() => parseProgress(raw), [raw]), saveProgress];
}
export function prerequisiteCounts(progress: readonly string[]) {
  return {
    dc: requiredLessons.dc.filter((id) => progress.includes(id)).length,
    vna: requiredLessons.vna.filter((id) => progress.includes(id)).length,
  };
}
export const prerequisitesReady = (progress: readonly string[]) =>
  Object.values(requiredLessons)
    .flat()
    .every((id) => progress.includes(id));
