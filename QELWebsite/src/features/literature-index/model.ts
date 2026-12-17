import { isConsentTimestamp } from "../research-resources/sharing";
import type { PublicThesisBibliography } from "../research-resources/sharing";
import { isThesisDate } from "../research-resources/repository";
import { topicIds } from "./types";
import type {
  LiteratureEntry,
  LiteratureFilters,
  LiteratureTopic,
} from "./types";

function object(v: unknown): Record<string, unknown> | null {
  return v && typeof v === "object" && !Array.isArray(v)
    ? (v as Record<string, unknown>)
    : null;
}
function text(v: unknown, maximum = 1000): v is string {
  return typeof v === "string" && !!v.trim() && v.length <= maximum;
}
/** Display-only text cleanup; the downloaded source title stays intact in JSON. */
export function bibliographicText(value: string): string {
  const entities: Record<string, string> = {
    amp: "&",
    lt: "<",
    gt: ">",
    quot: '"',
    apos: "'",
  };
  return value
    .replace(/<[^>]*>/g, "")
    .replace(
      /&(amp|lt|gt|quot|apos);/g,
      (_, name: string) => entities[name] ?? "",
    )
    .replace(/&#(x[0-9a-f]+|[0-9]+);/gi, (original, code: string) => {
      const number = code.toLowerCase().startsWith("x")
        ? parseInt(code.slice(1), 16)
        : Number(code);
      return number > 0 && number <= 0x10ffff
        ? String.fromCodePoint(number)
        : original;
    })
    .replace(/\s+/g, " ")
    .trim();
}
export function safeDoi(value: unknown): string | null {
  if (!text(value, 2048)) return null;
  const doi = value.replace(/^https:\/\/doi\.org\//i, "").trim();
  if (
    !/^10\.\d{4,9}\/[^\s<>"]+$/i.test(doi) ||
    Array.from(doi).some((character) => character.charCodeAt(0) < 32)
  )
    return null;
  return `https://doi.org/${doi}`;
}
/** Ingest only stored bibliography. No network requests, PDF imports or local drafts. */
export function readGlobalBibliography(value: unknown): LiteratureEntry[] {
  const snapshot = object(value);
  if (snapshot?.schemaVersion !== 1 || !Array.isArray(snapshot.articles))
    return [];
  const entries = new Map<string, LiteratureEntry>();
  for (const raw of snapshot.articles) {
    const item = object(raw);
    if (!item) continue;
    const doi = safeDoi(item.doi);
    const authors = Array.isArray(item.authors)
      ? item.authors.map((author) => object(author)?.name)
      : [];
    const topics = Array.isArray(item.categoryIds)
      ? item.categoryIds.filter((id): id is LiteratureTopic =>
          topicIds.includes(id as LiteratureTopic),
        )
      : [];
    if (
      !doi ||
      !text(item.title) ||
      !text(item.venue) ||
      !Number.isInteger(item.year) ||
      Number(item.year) < 1000 ||
      Number(item.year) > new Date().getUTCFullYear() ||
      !authors.length ||
      !authors.every((author) => text(author, 500)) ||
      !topics.length ||
      item.source !== "Crossref"
    )
      continue;
    const id = doi.toLocaleLowerCase("en");
    if (entries.has(id)) continue;
    const parts = object(item.publishedDate)?.dateParts;
    const reportedDate =
      Array.isArray(parts) &&
      parts.length >= 1 &&
      parts.length <= 3 &&
      parts.every((part) => Number.isInteger(part))
        ? parts
            .map((part, index) =>
              index === 0 ? String(part) : String(part).padStart(2, "0"),
            )
            .join("-")
        : String(item.year);
    entries.set(id, {
      id,
      source: "global",
      title: bibliographicText(item.title),
      authors: authors as string[],
      venue: bibliographicText(item.venue),
      year: Number(item.year),
      date: isThesisDate(reportedDate) ? reportedDate : String(item.year),
      doi,
      url: doi,
      topicIds: topics,
      degree: null,
    });
  }
  return [...entries.values()];
}
export function readApprovedTheses(value: unknown): PublicThesisBibliography[] {
  const registry = object(value);
  if (
    registry?.format !== "qel-approved-thesis-bibliography" ||
    registry.version !== 1 ||
    !Array.isArray(registry.records)
  )
    return [];
  const seen = new Set<string>();
  return registry.records.flatMap((raw) => {
    const r = object(raw);
    if (
      !r ||
      Object.keys(r).sort().join(",") !==
        "author,consentedAt,date,degree,id,publishedAt,title" ||
      !text(r.id, 100) ||
      !/^[A-Za-z0-9_-]+$/.test(r.id) ||
      seen.has(r.id) ||
      !text(r.title) ||
      !text(r.author, 300) ||
      !["undergraduate", "master", "doctorate"].includes(String(r.degree)) ||
      !isThesisDate(r.date) ||
      !isConsentTimestamp(r.consentedAt) ||
      !isConsentTimestamp(r.publishedAt) ||
      r.consentedAt > r.publishedAt
    )
      return [];
    seen.add(r.id);
    return [r as unknown as PublicThesisBibliography];
  });
}
type FileMap = Readonly<Record<string, { url?: string } | undefined>>;
const fileUrl = (files: FileMap, id: string) => {
  const u = files[id]?.url;
  return typeof u === "string" && /^\/api\/web\/library\/[0-9a-f]{16}$/.test(u)
    ? u
    : null;
};
/** Posters from the NAS website folder (library/壁報). */
export function posterEntries(
  posters: readonly unknown[],
  files: FileMap = {},
): LiteratureEntry[] {
  return posters.flatMap((raw) => {
    const r = object(raw);
    if (
      !r ||
      !text(r.id, 100) ||
      !/^[A-Za-z0-9_-]+$/.test(String(r.id)) ||
      !text(r.title) ||
      !text(r.author, 300) ||
      !isThesisDate(r.date)
    )
      return [];
    const date = String(r.date);
    return [
      {
        id: `poster-${String(r.id)}`,
        source: "posters" as const,
        title: String(r.title),
        authors: [String(r.author)],
        venue: null,
        year: Number(date.slice(0, 4)),
        date,
        degree: null,
        doi: null,
        url: null,
        fileUrl: fileUrl(files, String(r.id)),
        topicIds: [],
      },
    ];
  });
}
export function thesisEntries(
  records: readonly PublicThesisBibliography[],
  files: FileMap = {},
): LiteratureEntry[] {
  return records.map((r) => ({
    fileUrl: fileUrl(files, r.id),
    id: `thesis-${r.id}`,
    source: "theses",
    title: r.title,
    authors: [r.author],
    venue: null,
    year: Number(r.date.slice(0, 4)),
    date: r.date,
    degree: r.degree,
    doi: null,
    url: null,
    topicIds: [],
  }));
}
const normalize = (v: string) => v.normalize("NFKC").toLocaleLowerCase();
export function filterLiterature(
  records: readonly LiteratureEntry[],
  filters: LiteratureFilters,
): LiteratureEntry[] {
  const terms = normalize(filters.query).trim().split(/\s+/).filter(Boolean);
  return records
    .filter(
      (r) =>
        (filters.source === "all" || r.source === filters.source) &&
        (filters.topic === "all" || r.topicIds.includes(filters.topic)) &&
        (filters.degree === "all" || r.degree === filters.degree) &&
        (filters.year === "all" || String(r.year) === filters.year) &&
        terms.every((term) =>
          normalize(
            [r.title, ...r.authors, r.venue ?? "", r.doi ?? ""].join(" "),
          ).includes(term),
        ),
    )
    .sort((a, b) => {
      if (filters.sort === "title") return a.title.localeCompare(b.title);
      const order = filters.sort === "year-asc" ? 1 : -1;
      return (
        (a.year - b.year) * order ||
        b.date.localeCompare(a.date) ||
        a.title.localeCompare(b.title)
      );
    });
}
