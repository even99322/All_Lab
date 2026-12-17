/**
 * Local preview of the shared alumni account's card editor.
 * Only these few fields are editable by alumni; name, group and order stay with staff.
 * Every save keeps the previous version so staff can restore it later.
 */
export const ALUMNI_KEY = "qel-alumni-card-drafts-v1";
export const MAX_VERSIONS = 10;
export const TAG_MAX = 30;
export const NOW_MAX = 40;
export const MAX_LINKS = 3;
export const PHOTO_MAX_BYTES = 1_000_000;

export type AlumniLink = { label: string; url: string };
export type AlumniFields = {
  photo: string;
  tag: string;
  graduatedYear: string;
  now: string;
  links: AlumniLink[];
};
export type AlumniVersion = { at: string; fields: AlumniFields };
export type AlumniEntry = { current: AlumniFields; versions: AlumniVersion[] };
export type AlumniStore = Record<string, AlumniEntry>;
export type FieldIssue = "tag" | "now" | "year" | "link";

export const emptyFields = (photo = ""): AlumniFields => ({
  photo,
  tag: "",
  graduatedYear: "",
  now: "",
  links: [],
});

export function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value);
    return (
      (u.protocol === "https:" || u.protocol === "http:") &&
      !u.username &&
      !u.password
    );
  } catch {
    return false;
  }
}

export function validate(
  fields: AlumniFields,
  thisYear = new Date().getFullYear(),
): FieldIssue[] {
  const issues: FieldIssue[] = [];
  if ([...fields.tag].length > TAG_MAX) issues.push("tag");
  if ([...fields.now].length > NOW_MAX) issues.push("now");
  if (fields.graduatedYear) {
    const y = Number(fields.graduatedYear);
    if (!Number.isInteger(y) || y < 2000 || y > thisYear) issues.push("year");
  }
  if (
    fields.links.length > MAX_LINKS ||
    fields.links.some(
      (l) => (l.url.trim() || l.label.trim()) && !isHttpUrl(l.url.trim()),
    )
  )
    issues.push("link");
  return issues;
}

/** Trim text and drop empty link rows before saving. */
export function normalize(fields: AlumniFields): AlumniFields {
  return {
    photo: fields.photo,
    tag: fields.tag.trim(),
    graduatedYear: fields.graduatedYear.trim(),
    now: fields.now.trim(),
    links: fields.links
      .map((l) => ({ label: l.label.trim(), url: l.url.trim() }))
      .filter((l) => l.url),
  };
}

export function sameFields(a: AlumniFields, b: AlumniFields): boolean {
  return JSON.stringify(normalize(a)) === JSON.stringify(normalize(b));
}

/** Save a card: the previous current version goes to the front of history. */
export function saveCard(
  store: AlumniStore,
  id: string,
  base: AlumniFields,
  next: AlumniFields,
  at = new Date().toISOString(),
): AlumniStore {
  const entry = store[id] ?? { current: base, versions: [] };
  const clean = normalize(next);
  if (sameFields(entry.current, clean)) return store;
  return {
    ...store,
    [id]: {
      current: clean,
      versions: [{ at, fields: entry.current }, ...entry.versions].slice(
        0,
        MAX_VERSIONS,
      ),
    },
  };
}

export function changedFields(
  before: AlumniFields,
  after: AlumniFields,
): (keyof AlumniFields)[] {
  return (Object.keys(after) as (keyof AlumniFields)[]).filter(
    (key) => JSON.stringify(before[key]) !== JSON.stringify(after[key]),
  );
}

export function loadStore(storage: Storage = localStorage): AlumniStore {
  try {
    const raw = storage.getItem(ALUMNI_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as AlumniStore)
      : {};
  } catch {
    return {};
  }
}

export function writeStore(
  store: AlumniStore,
  storage: Storage = localStorage,
): boolean {
  try {
    storage.setItem(ALUMNI_KEY, JSON.stringify(store));
    return true;
  } catch {
    return false;
  }
}
