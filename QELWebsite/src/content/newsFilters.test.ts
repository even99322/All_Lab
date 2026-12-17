import { describe, expect, it } from "vitest";
import {
  DEFAULT_NEWS_FILTERS,
  filterNewsArticles,
  paginateNews,
} from "./newsFilters";
import type { NewsArticle } from "./schema/news";

const articles: readonly NewsArticle[] = [
  {
    id: "one",
    slug: "sample-one",
    title: { "zh-TW": "量測工作坊", en: "Measurement workshop" },
    summary: { "zh-TW": "研究交流活動", en: "A research gathering" },
    body: { "zh-TW": [], en: [] },
    category: "event",
    publishedAt: "2025-06-01",
    tags: [{ "zh-TW": "量測", en: "measurement" }],
    state: "published",
    visible: true,
    featured: true,
  },
  {
    id: "two",
    slug: "sample-two",
    title: { "zh-TW": "研究消息", en: "Research note" },
    summary: { "zh-TW": "已確認消息", en: "A verified note" },
    body: { "zh-TW": [], en: [] },
    category: "announcement",
    publishedAt: "2024-02-01",
    state: "published",
    visible: true,
    featured: false,
  },
];

describe("news filtering and pagination", () => {
  it("filters by localized keyword, category, and year, then sorts", () => {
    expect(
      filterNewsArticles(
        articles,
        {
          ...DEFAULT_NEWS_FILTERS,
          keyword: "workshop",
          category: "event",
          year: 2025,
        },
        "en",
      ).map((article) => article.slug),
    ).toEqual(["sample-one"]);
  });

  it("sorts titles using the selected locale", () => {
    expect(
      filterNewsArticles(
        articles,
        { ...DEFAULT_NEWS_FILTERS, sort: "title" },
        "en",
      )[0]?.slug,
    ).toBe("sample-one");
  });

  it("bounds the page and returns the correct page slice", () => {
    expect(paginateNews(articles, 8, 1)).toEqual({
      items: [articles[1]],
      currentPage: 2,
      pageCount: 2,
    });
  });
});
