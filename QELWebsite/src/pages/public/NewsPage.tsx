import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { EmptyState } from "../../components/feedback/EmptyState";
import { FormField } from "../../components/forms/FormField";
import { Input } from "../../components/forms/Input";
import { Select } from "../../components/forms/Select";
import { MediaSlot } from "../../components/media/MediaSlot";
import { Icon } from "../../components/primitives/Icon";
import { QuantumNewsEmptyState } from "../../features/quantum-news-empty/QuantumNewsEmptyState";
import { useQuantumSelection } from "../../features/quantum-news-empty/selection";
import { useQuantumText } from "../../features/quantum-news-empty/copy";
import { usePublishedNews } from "../../features/announcements/useAnnouncements";
import { PublicNewsNotice } from "../../features/announcements/PublicNewsNotice";
import {
  filterNewsArticles,
  DEFAULT_NEWS_FILTERS,
  paginateNews,
  type NewsFilters,
} from "../../content/newsFilters";
import type { NewsArticle, NewsCategory } from "../../content/schema/news";
import { formatDate } from "../../i18n/translate";
import type { TranslationKey } from "../../i18n/resources";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";

const pageSize = 6;
const categoryTranslationKeys: Record<NewsCategory, TranslationKey> = {
  announcement: "newsPage.categoryAnnouncement",
  event: "newsPage.categoryEvent",
  publication: "newsPage.categoryPublication",
  award: "newsPage.categoryAward",
  other: "newsPage.categoryOther",
};

function ArticleMedia({
  article,
  label,
}: {
  article: NewsArticle;
  label: string;
}) {
  if (!article.cover) return null;
  return (
    <MediaSlot
      className="news-story__media"
      label={label}
      spec={{ id: "news-thumbnail", ratio: "wide", image: article.cover }}
    />
  );
}

export function NewsPage() {
  const motionRef = usePageMotion("news-v02d");
  const { locale, t } = useI18n();
  const [filters, setFilters] = useState<NewsFilters>(DEFAULT_NEWS_FILTERS);
  const [page, setPage] = useState(1);
  const { records, localIds, status, retry } = usePublishedNews();
  const q = useQuantumText();
  const visibleArticles = useMemo(
    () => filterNewsArticles(records, filters, locale),
    [filters, locale, records],
  );
  const featured = visibleArticles.find((article) => article.featured);
  const stories = featured
    ? visibleArticles.filter((article) => article.id !== featured.id)
    : visibleArticles;
  const paginated = paginateNews(stories, page, pageSize);
  const years = [
    ...new Set(
      records.map((article) => Number(article.publishedAt.slice(0, 4))),
    ),
  ].sort((a, b) => b - a);
  const hasFilters =
    filters.keyword.trim() !== "" ||
    filters.category !== "all" ||
    filters.year !== "all";
  const quantumIndex = useQuantumSelection(status === "empty" && !hasFilters);
  const ready = status === "empty" || status === "populated";
  const updateFilters = (next: NewsFilters) => {
    setFilters(next);
    setPage(1);
  };

  const categoryLabel = (category: NewsCategory) =>
    t(categoryTranslationKeys[category]);

  return (
    <main className="editorial-page news-page" ref={motionRef}>
      <div className="page-main">
        <Breadcrumb
          items={[
            { label: t("public.page.home.title"), href: routePaths.home },
            { label: t("public.page.news.title") },
          ]}
          label={t("navigation.breadcrumbLabel")}
          renderLink={(href, children) => <Link to={href}>{children}</Link>}
        />
        <section
          aria-labelledby="news-title"
          className={`news-hero ${status !== "populated" ? "news-hero--compact" : ""}`}
        >
          <div className="news-hero__copy">
            <p className="eyebrow" data-reveal>
              {t("newsPage.kicker")}
            </p>
            <h1 id="news-title" data-reveal>
              {t("newsPage.headline")}
            </h1>
            <p data-reveal>{t("newsPage.summary")}</p>
          </div>
          <div className="news-hero__graphic" aria-hidden="true">
            <span className="news-hero__orbit news-hero__orbit--one" />
            <span className="news-hero__orbit news-hero__orbit--two" />
            <span className="news-hero__core">
              <Icon name="bell" />
            </span>
            <span className="news-hero__index">QEL / 01</span>
          </div>
        </section>

        {localIds.size > 0 && <PublicNewsNotice />}
        {status === "loading" && (
          <div className="news-load-state" role="status" aria-busy="true">
            {q("loading")}
          </div>
        )}
        {status === "error" && (
          <div className="news-load-state" role="alert">
            <p>{q("error")}</p>
            <button className="qe-action" type="button" onClick={retry}>
              {q("retry")}
            </button>
          </div>
        )}
        {status === "empty" &&
          !hasFilters &&
          (quantumIndex === null ? (
            <p role="status">{q("loading")}</p>
          ) : (
            <QuantumNewsEmptyState index={quantumIndex} />
          ))}
        {featured ? (
          <section
            aria-labelledby="news-featured-title"
            className="news-featured"
          >
            <p className="eyebrow">
              <Icon name="spark" /> {t("newsPage.featured")}
            </p>
            <Link
              className="news-featured__link"
              to={`${routePaths.news}/${featured.slug}`}
            >
              <ArticleMedia article={featured} label={t("site.media.news")} />
              <div className="news-featured__copy">
                <p className="news-story__meta">
                  <span>{categoryLabel(featured.category)}</span>
                  <time dateTime={featured.publishedAt}>
                    {formatDate(new Date(featured.publishedAt), locale, {
                      dateStyle: "long",
                    })}
                  </time>
                </p>
                <h2 id="news-featured-title">{featured.title[locale]}</h2>
                <p>{featured.summary[locale]}</p>
                <span className="editorial-text-link">
                  {t("newsPage.readStory")} <Icon name="arrow" />
                </span>
              </div>
            </Link>
          </section>
        ) : null}

        {ready && (
          <section aria-labelledby="news-index-title" className="news-index">
            <div className="news-index__heading">
              <div>
                <p className="eyebrow">{t("newsPage.kicker")}</p>
                <h2 id="news-index-title">{t("newsPage.indexTitle")}</h2>
                <p>{t("newsPage.indexSummary")}</p>
              </div>
              <span className="news-index__count" aria-live="polite">
                {t("newsPage.results", { count: visibleArticles.length })}
              </span>
            </div>
            <div className="news-filters" role="search">
              <FormField id="news-search" label={t("newsPage.search")}>
                <Input
                  autoComplete="off"
                  onChange={(event) =>
                    updateFilters({ ...filters, keyword: event.target.value })
                  }
                  placeholder={t("newsPage.searchPlaceholder")}
                  type="search"
                  value={filters.keyword}
                />
              </FormField>
              <FormField id="news-category" label={t("newsPage.category")}>
                <Select
                  value={filters.category}
                  onChange={(event) =>
                    updateFilters({
                      ...filters,
                      category: event.target.value as NewsFilters["category"],
                    })
                  }
                >
                  <option value="all">{t("newsPage.allCategories")}</option>
                  {(Object.keys(categoryTranslationKeys) as NewsCategory[]).map(
                    (category) => (
                      <option key={category} value={category}>
                        {categoryLabel(category)}
                      </option>
                    ),
                  )}
                </Select>
              </FormField>
              <FormField id="news-year" label={t("newsPage.year")}>
                <Select
                  value={filters.year}
                  onChange={(event) =>
                    updateFilters({
                      ...filters,
                      year:
                        event.target.value === "all"
                          ? "all"
                          : Number(event.target.value),
                    })
                  }
                >
                  <option value="all">{t("newsPage.allYears")}</option>
                  {years.map((year) => (
                    <option key={year} value={year}>
                      {year}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField id="news-sort" label={t("newsPage.sort")}>
                <Select
                  value={filters.sort}
                  onChange={(event) =>
                    updateFilters({
                      ...filters,
                      sort: event.target.value as NewsFilters["sort"],
                    })
                  }
                >
                  <option value="newest">{t("newsPage.newest")}</option>
                  <option value="oldest">{t("newsPage.oldest")}</option>
                  <option value="title">{t("newsPage.titleSort")}</option>
                </Select>
              </FormField>
              {hasFilters && (
                <button
                  className="news-filter-reset"
                  type="button"
                  onClick={() => updateFilters(DEFAULT_NEWS_FILTERS)}
                >
                  {t("newsPage.reset")}
                </button>
              )}
            </div>

            {status === "empty" &&
            !hasFilters ? null : visibleArticles.length === 0 ? (
              <EmptyState
                description={t("newsPage.filteredDescription")}
                icon={<Icon name="search" />}
                title={t("newsPage.filteredTitle")}
              />
            ) : stories.length === 0 ? (
              <p className="news-list-empty">{t("newsPage.noMoreStories")}</p>
            ) : (
              <>
                <div className="news-story-grid" aria-live="polite">
                  {paginated.items.map((article) => (
                    <article className="news-story" key={article.id}>
                      <Link
                        className="news-story__link"
                        to={`${routePaths.news}/${article.slug}`}
                      >
                        <ArticleMedia
                          article={article}
                          label={t("site.media.news")}
                        />
                        <div className="news-story__copy">
                          <p className="news-story__meta">
                            <span>{categoryLabel(article.category)}</span>
                            <time dateTime={article.publishedAt}>
                              {formatDate(
                                new Date(article.publishedAt),
                                locale,
                                {
                                  dateStyle: "medium",
                                },
                              )}
                            </time>
                          </p>
                          <h3>{article.title[locale]}</h3>
                          <p>{article.summary[locale]}</p>
                          <span className="editorial-text-link">
                            {t("newsPage.readStory")} <Icon name="arrow" />
                          </span>
                        </div>
                      </Link>
                    </article>
                  ))}
                </div>
                {paginated.pageCount > 1 && (
                  <nav
                    aria-label={t("newsPage.indexTitle")}
                    className="news-pagination"
                  >
                    <button
                      disabled={paginated.currentPage <= 1}
                      onClick={() => setPage(paginated.currentPage - 1)}
                      type="button"
                    >
                      {t("newsPage.previous")}
                    </button>
                    <span aria-live="polite">
                      {t("newsPage.pageCount", {
                        page: paginated.currentPage,
                        pages: paginated.pageCount,
                      })}
                    </span>
                    <button
                      disabled={paginated.currentPage >= paginated.pageCount}
                      onClick={() => setPage(paginated.currentPage + 1)}
                      type="button"
                    >
                      {t("newsPage.next")}
                    </button>
                  </nav>
                )}
              </>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
