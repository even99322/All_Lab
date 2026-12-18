import type { PersonRecord } from "./schema/people";
import { exampleContent } from "./exampleContent";
import { applyPeopleOverlay } from "./peopleOverlay";

/**
 * Site content that must not live in the public All_Lab repository: names,
 * portraits, contact details, the bibliography snapshot and lab entrance URLs.
 * It is served by the NAS (`/site-content/content.json`, from the website
 * folder) and loaded once before the app modules evaluate (see main.tsx), so
 * modules may read `siteContent()` at import time.
 *
 * The repository only carries the clearly fake `exampleContent` used by tests
 * and local development.
 */
export type SitePi = {
  /** Short display names used in sentences (contact page, metadata). */
  zh: string;
  /** With title, e.g. "Dr. …". */
  en: string;
  /** Without title, e.g. the roman name under the portrait. */
  enName: string;
  email: string;
};
export type SiteLinks = {
  /** HTTPS entrance of the platform over VPN (kept out of the repository). */
  platformHttps?: string;
  /** Official faculty page. */
  professorPage?: string;
};
export type LibraryFile = { bytes: number; name: string; url: string };
export type PosterRecord = {
  id: string;
  title: string;
  author: string;
  date: string;
};
export type SiteLibrary = {
  format: "qel-approved-thesis-bibliography";
  version: 1;
  records: unknown[];
  posters: PosterRecord[];
  files: Record<string, LibraryFile>;
};
export type SiteContent = {
  format: "qel-site-content";
  version: 1;
  /** True only for the fake data bundled with the code. */
  example?: boolean;
  pi: SitePi;
  principalInvestigator: PersonRecord;
  currentMembers: readonly PersonRecord[];
  alumniMembers: readonly PersonRecord[];
  /** Same format as the former literature.json (Crossref snapshot). */
  literature: {
    schemaVersion: number;
    generatedAt: string | null;
    source: string;
    articles: unknown[];
  };
  links: SiteLinks;
  library: SiteLibrary;
};

let current: SiteContent = exampleContent;

export function siteContent(): SiteContent {
  return current;
}

const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

/** Merge a loaded bundle over the defaults, keeping only well-formed parts. */
export function setSiteContent(
  value: unknown,
  library?: unknown,
  base: SiteContent = exampleContent,
): SiteContent {
  const v = isObject(value) ? value : {};
  const ok = v.format === "qel-site-content" && v.version === 1;
  const pick = <K extends keyof SiteContent>(
    key: K,
    check: (x: unknown) => boolean,
  ) => (ok && check(v[key]) ? v[key] : base[key]) as SiteContent[K];
  const lib =
    isObject(library) &&
    library.format === "qel-approved-thesis-bibliography" &&
    library.version === 1 &&
    Array.isArray(library.records)
      ? ({
          format: "qel-approved-thesis-bibliography",
          version: 1,
          records: library.records,
          posters: Array.isArray(library.posters) ? library.posters : [],
          files: isObject(library.files) ? library.files : {},
        } as SiteLibrary)
      : base.library;
  current = {
    format: "qel-site-content",
    version: 1,
    example: ok ? false : base.example,
    pi: pick("pi", (x) => isObject(x) && typeof x.zh === "string"),
    principalInvestigator: pick("principalInvestigator", isObject),
    currentMembers: pick("currentMembers", Array.isArray),
    alumniMembers: pick("alumniMembers", Array.isArray),
    literature: pick(
      "literature",
      (x) => isObject(x) && Array.isArray(x.articles),
    ),
    links: { ...base.links, ...(ok && isObject(v.links) ? v.links : {}) },
    library: lib,
  };
  return current;
}

async function getJson(url: string, fetchImpl: typeof fetch): Promise<unknown> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 6000);
  try {
    const r = await fetchImpl(url, {
      headers: { Accept: "application/json" },
      signal: ctl.signal,
      credentials: "same-origin",
    });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/** Load the NAS content and the thesis/poster library; failures keep the defaults. */
export async function loadSiteContent(fetchImpl: typeof fetch = fetch) {
  const [content, library, people] = await Promise.all([
    getJson("/site-content/content.json", fetchImpl),
    getJson("/api/web/library", fetchImpl),
    getJson("/api/web/people", fetchImpl),
  ]);
  if (content === null)
    console.warn(
      "QEL: /site-content/content.json is unavailable; showing example content.",
    );
  const next = setSiteContent(content, library);
  if (people !== null) {
    const merged = applyPeopleOverlay(
      next.currentMembers,
      next.alumniMembers,
      people,
    );
    current = {
      ...next,
      currentMembers: merged.current,
      alumniMembers: merged.alumni,
    };
  }
  return current;
}
