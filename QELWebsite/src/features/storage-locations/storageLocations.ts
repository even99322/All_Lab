/**
 * Local preview of where each kind of file will be stored.
 * Start with one cloud drive; adding another drive later is one more entry,
 * not new code. Nothing here connects to a provider: capacity is only known
 * once a provider reports it, and unknown capacity is never treated as empty.
 */
export const STORAGE_KEY = "qel-storage-locations-v1";
export const GB = 1_000_000_000;
export const DEFAULT_QUOTA_GB = 15;
export const MAX_LOCATIONS = 6;
export const NAME_MAX = 30;
/** Provisional thresholds (the user has not fixed exact percentages). */
export const WARN_RATIO = 0.8;
export const STOP_RATIO = 0.95;

export const CONTENT_KINDS = [
  "thesis",
  "knowledge",
  "journal",
  "avatar",
  "backup",
] as const;
export type ContentKind = (typeof CONTENT_KINDS)[number];
export type Provider = "nas" | "google-drive" | "other";

export type StorageLocation = {
  id: string;
  name: string;
  provider: Provider;
  quotaGB: number;
  kinds: ContentKind[];
  active: boolean;
};

/** Provider-reported usage; null means not connected or unknown. */
export type Usage = { usedBytes: number; quotaBytes: number } | null;

export const defaultLocations = (): StorageLocation[] => [
  {
    id: "drive-a",
    name: "Google 雲端硬碟 A",
    provider: "google-drive",
    quotaGB: DEFAULT_QUOTA_GB,
    kinds: [...CONTENT_KINDS],
    active: true,
  },
];

/** Signed in as staff: the lab NAS holds everything (capacity reported by the NAS). */
export const nasLocations = (): StorageLocation[] => [
  {
    id: "nas",
    name: "實驗室 NAS",
    provider: "nas",
    quotaGB: 1,
    kinds: [...CONTENT_KINDS],
    active: true,
  },
];

export function isLocationList(value: unknown): value is StorageLocation[] {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.length <= MAX_LOCATIONS &&
    value.every(isLocation)
  );
}

export type RouteResult =
  | { status: "ok"; location: StorageLocation }
  | { status: "no-location" }
  | { status: "unknown-usage" }
  | { status: "full" };

/**
 * Pick the first active location (in priority order) that accepts this kind
 * and still has room below the stop line. Unknown usage blocks that location:
 * a failed capacity check is never read as zero used.
 */
export function routeFor(
  kind: ContentKind,
  locations: StorageLocation[],
  usage: Record<string, Usage>,
  needBytes = 0,
): RouteResult {
  const candidates = locations.filter(
    (l) => l.active && l.kinds.includes(kind),
  );
  if (!candidates.length) return { status: "no-location" };
  let sawUnknown = false;
  for (const location of candidates) {
    const u = usage[location.id] ?? null;
    if (!u) {
      sawUnknown = true;
      continue;
    }
    if (u.usedBytes + needBytes <= u.quotaBytes * STOP_RATIO)
      return { status: "ok", location };
  }
  return sawUnknown ? { status: "unknown-usage" } : { status: "full" };
}

/** Where a kind would go once connected: first active location that takes it. */
export function plannedFor(
  kind: ContentKind,
  locations: StorageLocation[],
): StorageLocation | null {
  return locations.find((l) => l.active && l.kinds.includes(kind)) ?? null;
}

export type Warning =
  | { type: "uncovered"; kind: ContentKind }
  | { type: "backup-with-originals"; locationId: string }
  | { type: "near-full"; locationId: string };

export function warnings(
  locations: StorageLocation[],
  usage: Record<string, Usage> = {},
): Warning[] {
  const list: Warning[] = [];
  for (const kind of CONTENT_KINDS)
    if (!plannedFor(kind, locations)) list.push({ type: "uncovered", kind });
  // Backups should not sit in the same drive as the files they protect.
  const backup = plannedFor("backup", locations);
  if (
    backup &&
    CONTENT_KINDS.some(
      (k) => k !== "backup" && plannedFor(k, locations)?.id === backup.id,
    )
  )
    list.push({ type: "backup-with-originals", locationId: backup.id });
  for (const l of locations) {
    const u = usage[l.id];
    if (u && u.usedBytes >= u.quotaBytes * WARN_RATIO)
      list.push({ type: "near-full", locationId: l.id });
  }
  return list;
}

export function validName(name: string): boolean {
  const n = name.trim();
  return n.length > 0 && [...n].length <= NAME_MAX;
}

export function newLocation(
  existing: StorageLocation[],
  fields: Pick<StorageLocation, "name" | "provider" | "quotaGB" | "kinds">,
): StorageLocation {
  let n = existing.length + 1;
  while (existing.some((l) => l.id === `drive-${n}`)) n++;
  return {
    id: `drive-${n}`,
    name: fields.name.trim(),
    provider: fields.provider,
    quotaGB: fields.quotaGB,
    kinds: CONTENT_KINDS.filter((k) => fields.kinds.includes(k)),
    active: true,
  };
}

export function move(
  locations: StorageLocation[],
  id: string,
  delta: -1 | 1,
): StorageLocation[] {
  const i = locations.findIndex((l) => l.id === id);
  const j = i + delta;
  if (i < 0 || j < 0 || j >= locations.length) return locations;
  const next = [...locations];
  [next[i], next[j]] = [next[j]!, next[i]!];
  return next;
}

function isLocation(value: unknown): value is StorageLocation {
  if (!value || typeof value !== "object") return false;
  const l = value as Record<string, unknown>;
  return (
    typeof l.id === "string" &&
    typeof l.name === "string" &&
    (l.provider === "nas" ||
      l.provider === "google-drive" ||
      l.provider === "other") &&
    typeof l.quotaGB === "number" &&
    l.quotaGB > 0 &&
    Array.isArray(l.kinds) &&
    l.kinds.every((k) => CONTENT_KINDS.includes(k as ContentKind)) &&
    typeof l.active === "boolean"
  );
}

export function loadLocations(
  storage: Storage = localStorage,
): StorageLocation[] {
  try {
    const raw = storage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    if (
      Array.isArray(parsed) &&
      parsed.length > 0 &&
      parsed.length <= MAX_LOCATIONS &&
      parsed.every(isLocation)
    )
      return parsed;
  } catch {
    // fall through to defaults
  }
  return defaultLocations();
}

export function writeLocations(
  locations: StorageLocation[],
  storage: Storage = localStorage,
): boolean {
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(locations));
    return true;
  } catch {
    return false;
  }
}
