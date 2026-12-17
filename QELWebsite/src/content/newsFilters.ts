import type { Locale } from "../i18n/resources";
import type { NewsArticle, NewsCategory } from "./schema/news";

export type NewsFilters = Readonly<{
  keyword: string;
  category: NewsCategory | "all";
  year: number | "all";
  sort: "newest" | "oldest" | "title";
}>;

export const DEFAULT_NEWS_FILTERS: NewsFilters = {
  keyword: "",
  category: "all",
  year: "all",
  sort: "newest",
};

function searchText(article: NewsArticle, locale: Locale) {
  const bodyText = article.body[locale].flatMap((block) => {
    if (block.type === "list") return block.items.map((item) => item[locale]);
    return [block.text[locale]];
  });
  return [
    article.title[locale],
    article.summary[locale],
    ...bodyText,
    ...(article.tags ?? []).map((tag) => tag[locale]),
    article.author?.[locale] ?? "",
  ]
    .join(" ")
    .normalize("NFKC")
    .toLocaleLowerCase(locale);
}

export function filterNewsArticles(
  articles: readonly NewsArticle[],
  filters: NewsFilters,
  locale: Locale,
) {
  const keyword = filters.keyword
    .trim()
    .normalize("NFKC")
    .toLocaleLowerCase(locale);
  return articles
    .filter(
      (article) =>
        filters.category === "all" || article.category === filters.category,
    )
    .filter(
      (article) =>
        filters.year === "all" ||
        Number(article.publishedAt.slice(0, 4)) === filters.year,
    )
    .filter(
      (article) => !keyword || searchText(article, locale).includes(keyword),
    )
    .slice()
    .sort((a, b) => {
      if (filters.sort === "title")
        return a.title[locale].localeCompare(b.title[locale], locale);
      const dateDifference =
        Date.parse(a.publishedAt) - Date.parse(b.publishedAt);
      return filters.sort === "oldest" ? dateDifference : -dateDifference;
    });
}

export function paginateNews<T>(
  items: readonly T[],
  page: number,
  pageSize: number,
) {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const currentPage = Math.min(Math.max(1, page), pageCount);
  return {
    items: items.slice((currentPage - 1) * pageSize, currentPage * pageSize),
    currentPage,
    pageCount,
  };
}
