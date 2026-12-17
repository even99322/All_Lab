import type { Locale } from "../../i18n/resources";
import { getSafeHttpsUrl } from "../../content/externalLinks";
import type {
  Publication,
  PublicationRecord,
  PublicationType,
} from "../../content/schema/publication";

export type PublicationFilters = Readonly<{
  query: string;
  year: string;
  type: string;
  sort: string;
}>;

export const DEFAULT_PUBLICATION_FILTERS: PublicationFilters = {
  query: "",
  year: "all",
  type: "all",
  sort: "year-desc",
};

const publicationTypes = new Set<PublicationType>([
  "journal",
  "conference",
  "preprint",
  "thesis",
  "other",
]);

function normalize(value: string, locale: Locale): string {
  return value.trim().toLocaleLowerCase(locale);
}

function hasMatchingText(
  record: PublicationRecord,
  query: string,
  locale: Locale,
): boolean {
  if (!query) return true;
  const publication = record.content[locale];
  const searchable = [
    publication.title[locale],
    publication.venue ?? "",
    publication.doi ?? "",
    publication.url ?? "",
    publication.abstract?.[locale] ?? "",
    ...publication.authors,
    ...(publication.categories ?? []),
  ];
  return searchable.some((value) => normalize(value, locale).includes(query));
}

function parseYear(value: string): number | undefined {
  if (!/^\d{4}$/.test(value)) return undefined;
  const year = Number(value);
  return year >= 1000 && year <= 9999 ? year : undefined;
}

function compareTitles(
  a: PublicationRecord,
  b: PublicationRecord,
  locale: Locale,
): number {
  return a.content[locale].title[locale].localeCompare(
    b.content[locale].title[locale],
    locale,
  );
}

/** Filters and sorts local records. Unknown filter values safely fall back to All/newest. */
export function filterPublicationRecords(
  records: readonly PublicationRecord[],
  filters: PublicationFilters,
  locale: Locale,
): PublicationRecord[] {
  const query = normalize(filters.query, locale);
  const year = filters.year === "all" ? undefined : parseYear(filters.year);
  const type = publicationTypes.has(filters.type as PublicationType)
    ? (filters.type as PublicationType)
    : undefined;

  const matching = records.filter((record) => {
    const publication = record.content[locale];
    return (
      hasMatchingText(record, query, locale) &&
      (year === undefined || publication.year === year) &&
      (type === undefined || publication.type === type)
    );
  });

  if (filters.sort === "title") {
    return matching.sort((a, b) => compareTitles(a, b, locale));
  }
  if (filters.sort === "year-asc") {
    return matching.sort(
      (a, b) =>
        (a.content[locale].year ?? Number.MAX_SAFE_INTEGER) -
        (b.content[locale].year ?? Number.MAX_SAFE_INTEGER),
    );
  }
  return matching.sort(
    (a, b) =>
      (b.content[locale].year ?? Number.MIN_SAFE_INTEGER) -
      (a.content[locale].year ?? Number.MIN_SAFE_INTEGER),
  );
}

export type PublicationYearGroup = Readonly<{
  year?: number;
  records: readonly PublicationRecord[];
}>;

export function groupPublicationsByYear(
  records: readonly PublicationRecord[],
  locale: Locale,
): PublicationYearGroup[] {
  const groups = new Map<number | undefined, PublicationRecord[]>();
  for (const record of records) {
    const year = record.content[locale].year;
    groups.set(year, [...(groups.get(year) ?? []), record]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => {
      if (a === undefined) return 1;
      if (b === undefined) return -1;
      return b - a;
    })
    .map(([year, groupedRecords]) => ({ year, records: groupedRecords }));
}

export function getPublicationUrl(
  publication: Publication,
): string | undefined {
  const direct = getSafeHttpsUrl(publication.url);
  if (direct) return direct;

  const doi = publication.doi?.trim().replace(/^https?:\/\/doi\.org\//i, "");
  if (!doi || !/^10\.\d{4,9}\/[\w.()/:;-]+$/i.test(doi)) return undefined;
  return `https://doi.org/${doi}`;
}
