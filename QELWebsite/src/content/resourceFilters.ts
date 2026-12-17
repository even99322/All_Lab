import type { Locale } from "../i18n/resources";
import type {
  PublicResource,
  ResourceCategory,
  ResourceType,
} from "./schema/resource";

export type ResourceFilters = Readonly<{
  keyword: string;
  category: ResourceCategory | "all";
  type: ResourceType | "all";
  sort: "updated" | "title";
}>;

export const DEFAULT_RESOURCE_FILTERS: ResourceFilters = {
  keyword: "",
  category: "all",
  type: "all",
  sort: "updated",
};

export function isSafeResourceDestination(
  value: string | undefined,
): value is string {
  if (!value) return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password;
  } catch {
    return false;
  }
}

export function filterPublicResources(
  records: readonly PublicResource[],
  filters: ResourceFilters,
  locale: Locale,
) {
  const keyword = filters.keyword
    .trim()
    .normalize("NFKC")
    .toLocaleLowerCase(locale);
  return records
    .filter(
      (record) =>
        record.visibility === "public" &&
        (record.state === "verified" || record.state === "published"),
    )
    .filter(
      (record) =>
        filters.category === "all" || record.category === filters.category,
    )
    .filter((record) => filters.type === "all" || record.type === filters.type)
    .filter((record) => {
      if (!keyword) return true;
      const searchable = [
        record.title[locale],
        record.description[locale],
        ...(record.tags ?? []).map((tag) => tag[locale]),
      ]
        .join(" ")
        .normalize("NFKC")
        .toLocaleLowerCase(locale);
      return searchable.includes(keyword);
    })
    .slice()
    .sort((a, b) => {
      if (filters.sort === "title")
        return a.title[locale].localeCompare(b.title[locale], locale);
      return (b.lastUpdated ?? "").localeCompare(a.lastUpdated ?? "");
    });
}
