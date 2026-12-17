import { useRef, useState } from "react";
import { ResearchHighlights } from "./HighlightsPage";
import { Link, useSearchParams } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { literatureCopy } from "../../features/literature-index/copy";
import {
  globalLiterature,
  publicThesisLiterature,
  posterLiterature,
  literatureRecords,
  literatureCollectedAt,
} from "../../features/literature-index/catalog";
import { filterLiterature } from "../../features/literature-index/model";
import {
  defaultLiteratureFilters,
  topicIds,
  type LiteratureEntry,
  type LiteratureFilters,
} from "../../features/literature-index/types";
import "../../features/literature-index/literature.css";

const PAGE_SIZE = 12;
const views = ["bibliography", "highlights"] as const;
function Entry({ record }: { record: LiteratureEntry }) {
  const { locale } = useI18n();
  const c = literatureCopy[locale];
  return (
    <article className="lit-entry" aria-label={record.title}>
      <div className="lit-entry-year">
        <time dateTime={record.date}>{record.year}</time>
        <span>
          {record.source === "theses"
            ? c.qel
            : record.source === "posters"
              ? c.poster
              : "Crossref"}
        </span>
      </div>
      <div className="lit-entry-body">
        <p className="lit-entry-title">
          {record.url ? (
            <a href={record.url} target="_blank" rel="noopener noreferrer">
              {record.title}
            </a>
          ) : (
            record.title
          )}
        </p>
        {record.authors.length > 4 ? (
          <details className="lit-authors">
            <summary>
              {record.authors.slice(0, 3).join("; ")} · {c.authors} (
              {record.authors.length})
            </summary>
            <p>{record.authors.join("; ")}</p>
          </details>
        ) : (
          <p className="lit-authors">{record.authors.join("; ")}</p>
        )}
        <p className="lit-entry-venue">
          {record.source === "theses" && record.degree
            ? `${c[record.degree]} · ${record.date}`
            : record.source === "posters"
              ? `${c.poster} · ${record.date}`
              : (record.venue ?? c.unknownVenue)}
        </p>
        <div className="lit-entry-bottom">
          <p className="lit-tags">
            {record.topicIds.map((id) => (
              <span key={id}>{c[id]}</span>
            ))}
          </p>
          {record.fileUrl && (
            <a
              className="lit-doi"
              href={record.fileUrl}
              target="_blank"
              rel="noopener"
              title={c.downloadNote}
            >
              {c.download}
              <span aria-hidden="true">↗</span>
            </a>
          )}
          {record.doi && (
            <a
              className="lit-doi"
              href={record.doi}
              target="_blank"
              rel="noopener noreferrer"
            >
              {c.doi}
              <span aria-hidden="true">↗</span>
            </a>
          )}
        </div>
      </div>
    </article>
  );
}
export function PublicationsPage() {
  const { locale, t } = useI18n();
  const c = literatureCopy[locale];
  const [params, setParams] = useSearchParams();
  const view =
    params.get("view") === "highlights" ? "highlights" : "bibliography";
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const selectView = (next: (typeof views)[number]) => {
    setParams((previous) => {
      const nextParams = new URLSearchParams(previous);
      if (next === "highlights") nextParams.set("view", next);
      else nextParams.delete("view");
      return nextParams;
    });
  };
  const selected = params.get("source");
  const source =
    selected === "global" || selected === "theses" || selected === "posters"
      ? selected
      : "all";
  const [filters, setFilters] = useState(defaultLiteratureFilters);
  const [page, setPage] = useState(1);
  const filtered = filterLiterature(literatureRecords, { ...filters, source });
  const scope = literatureRecords.filter(
    (r) => source === "all" || r.source === source,
  );
  const years = [...new Set(scope.map((r) => r.year))].sort((a, b) => b - a);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pages);
  const rows = filtered.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );
  const changed =
    filters.query !== "" ||
    filters.topic !== "all" ||
    filters.degree !== "all" ||
    filters.year !== "all" ||
    filters.sort !== "year-desc";
  const update = (patch: Partial<LiteratureFilters>) => {
    setFilters((previous) => ({ ...previous, ...patch }));
    setPage(1);
  };
  const counts = {
    all: literatureRecords.length,
    global: globalLiterature.length,
    theses: publicThesisLiterature.length,
    posters: posterLiterature.length,
  };
  return (
    <main className="page-main literature-page">
      <Breadcrumb
        label={t("navigation.breadcrumbLabel")}
        items={[
          { label: t("public.page.home.title"), href: routePaths.home },
          { label: t("public.page.publications.title") },
        ]}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="lit-hero">
        <h1>{t("public.page.publications.title")}</h1>
        <p>{c.combinedIntro}</p>
      </header>
      <div className="lit-view-tabs" role="tablist" aria-label={c.sections}>
        {views.map((value, index) => (
          <button
            key={value}
            ref={(element) => {
              tabRefs.current[index] = element;
            }}
            type="button"
            role="tab"
            id={`research-tab-${value}`}
            aria-selected={view === value}
            aria-controls={`research-panel-${value}`}
            tabIndex={view === value ? 0 : -1}
            onClick={() => selectView(value)}
            onKeyDown={(event) => {
              const next =
                event.key === "Home"
                  ? 0
                  : event.key === "End"
                    ? 1
                    : event.key === "ArrowRight" || event.key === "ArrowLeft"
                      ? 1 - index
                      : undefined;
              if (next === undefined) return;
              event.preventDefault();
              selectView(next === 0 ? "bibliography" : "highlights");
              tabRefs.current[next]?.focus();
            }}
          >
            {c[value]}
          </button>
        ))}
      </div>
      <section
        className="lit-view-panel"
        role="tabpanel"
        id="research-panel-bibliography"
        aria-labelledby="research-tab-bibliography"
        hidden={view !== "bibliography"}
        tabIndex={0}
      >
        <h2>{c.bibliography}</h2>
        <p className="lit-collection-intro">{c.intro}</p>
        <div className="lit-source-note">
          <span>{c.source}</span>
          {literatureCollectedAt && (
            <span>
              {c.updated}{" "}
              <time dateTime={literatureCollectedAt}>
                {literatureCollectedAt.slice(0, 10)}
              </time>
            </span>
          )}
        </div>
        <div className="lit-collections" role="group" aria-label={c.sources}>
          {(
            [
              "all",
              "global",
              "theses",
              ...(counts.posters ? (["posters"] as const) : []),
            ] as const
          ).map((value) => (
            <button
              type="button"
              key={value}
              aria-pressed={source === value}
              onClick={() => {
                setParams((previous) => {
                  const next = new URLSearchParams(previous);
                  if (value === "all") next.delete("source");
                  else next.set("source", value);
                  return next;
                });
                setFilters(defaultLiteratureFilters);
                setPage(1);
              }}
            >
              {c[value]} <span>{counts[value]}</span>
            </button>
          ))}
        </div>
        <form
          className="lit-filters"
          aria-label={c.filters}
          onSubmit={(e) => e.preventDefault()}
          data-ui
        >
          <label className="lit-search">
            <span>{c.search}</span>
            <input
              type="search"
              placeholder={c.searchPlaceholder}
              value={filters.query}
              onChange={(e) => update({ query: e.target.value })}
            />
          </label>
          {source !== "theses" && source !== "posters" && (
            <label>
              <span>{c.topic}</span>
              <select
                value={filters.topic}
                onChange={(e) =>
                  update({
                    topic: e.target.value as LiteratureFilters["topic"],
                  })
                }
              >
                <option value="all">{c.allTopics}</option>
                {topicIds.map((id) => (
                  <option value={id} key={id}>
                    {c[id]}
                  </option>
                ))}
              </select>
            </label>
          )}
          {source === "theses" && (
            <label>
              <span>{c.degree}</span>
              <select
                value={filters.degree}
                onChange={(e) =>
                  update({
                    degree: e.target.value as LiteratureFilters["degree"],
                  })
                }
              >
                <option value="all">{c.allDegrees}</option>
                {(["undergraduate", "master", "doctorate"] as const).map(
                  (id) => (
                    <option value={id} key={id}>
                      {c[id]}
                    </option>
                  ),
                )}
              </select>
            </label>
          )}
          <label>
            <span>{c.year}</span>
            <select
              value={filters.year}
              onChange={(e) => update({ year: e.target.value })}
            >
              <option value="all">{c.allYears}</option>
              {years.map((year) => (
                <option key={year}>{year}</option>
              ))}
            </select>
          </label>
          <label>
            <span>{c.sort}</span>
            <select
              value={filters.sort}
              onChange={(e) =>
                update({
                  sort: e.target.value as LiteratureFilters["sort"],
                })
              }
            >
              <option value="year-desc">{c.newest}</option>
              <option value="year-asc">{c.oldest}</option>
              <option value="title">{c.alphabetical}</option>
            </select>
          </label>
          <button
            type="button"
            className="lit-reset"
            disabled={!changed}
            onClick={() => {
              setFilters(defaultLiteratureFilters);
              setPage(1);
            }}
          >
            {c.reset}
          </button>
        </form>
        <div className="lit-results-heading">
          <p role="status">
            {filtered.length} {c.results}
          </p>
        </div>
        {rows.length ? (
          <section className="lit-entries" aria-label={c.sources}>
            {rows.map((record) => (
              <Entry record={record} key={record.id} />
            ))}
          </section>
        ) : (
          <section className="lit-empty">
            <h2>
              {source === "theses" && counts.theses === 0
                ? c.thesisEmpty
                : c.empty}
            </h2>
            <p>
              {source === "theses" && counts.theses === 0
                ? c.thesisEmptyBody
                : c.emptyBody}
            </p>
          </section>
        )}
        {pages > 1 && (
          <nav
            className="lit-pagination"
            aria-label={locale === "en" ? "Bibliography pages" : "書目分頁"}
          >
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setPage(currentPage - 1)}
            >
              {c.previous}
            </button>
            <span>
              {locale === "en"
                ? `${c.page} ${currentPage} / ${pages}`
                : `${c.page} ${currentPage} / ${pages} 頁`}
            </span>
            <button
              type="button"
              disabled={currentPage === pages}
              onClick={() => setPage(currentPage + 1)}
            >
              {c.next}
            </button>
          </nav>
        )}
        <footer className="lit-footer">
          <p>
            {c.notes} {c.thesisNote}
          </p>
        </footer>
      </section>
      <section
        className="lit-view-panel"
        role="tabpanel"
        id="research-panel-highlights"
        aria-labelledby="research-tab-highlights"
        hidden={view !== "highlights"}
        tabIndex={0}
      >
        <ResearchHighlights />
      </section>
    </main>
  );
}
