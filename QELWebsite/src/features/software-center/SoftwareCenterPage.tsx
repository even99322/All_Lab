import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import type { TranslationKey } from "../../i18n/resources";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import { softwareResources } from "./catalog";
import { findSoftwareResources, softwareCategories } from "./resources";
import type { SoftwareCategory } from "./types";
import { ResourceCard } from "./ResourceCard";
import "./software-center.css";

const categoryKeys: Record<SoftwareCategory, TranslationKey> = {
  official: "softwarePage.categoryOfficial",
  lab: "softwarePage.categoryLab",
  developed: "softwarePage.categoryDeveloped",
};
export function SoftwareCenterPage() {
  const { t } = useI18n();
  const motionRef = usePageMotion("software-center");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<SoftwareCategory>("official");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const focusPending = useRef(false);
  const search = query.trim().length > 0;
  const results = useMemo(
    () => findSoftwareResources(softwareResources, query, category),
    [query, category],
  );
  const selectCategory = (value: SoftwareCategory) => {
    setQuery("");
    setCategory(value);
  };
  const toggle = (id: string) =>
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const openTailscale = () => {
    focusPending.current = true;
    setQuery("");
    setCategory("official");
    setExpanded((previous) => new Set([...previous, "tailscale"]));
  };
  useEffect(() => {
    if (!focusPending.current) return;
    const frame = requestAnimationFrame(() => {
      const card = document.getElementById("software-tailscale");
      card
        ?.querySelector<HTMLButtonElement>(".software-expand")
        ?.focus({ preventScroll: true });
      card?.scrollIntoView?.({
        block: "center",
        behavior:
          (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ??
          true)
            ? "auto"
            : "smooth",
      });
      focusPending.current = false;
    });
    return () => cancelAnimationFrame(frame);
  }, [category, query, expanded]);
  return (
    <main className="page-main workspace-page software-center" ref={motionRef}>
      <Breadcrumb
        items={[
          {
            label: t("workspace.page.dashboard.title"),
            href: routePaths.workspaceDashboard,
          },
          { label: t("workspace.page.software.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="software-hero" data-reveal>
        <div>
          <p className="eyebrow">{t("softwarePage.kicker")}</p>
          <h1>{t("workspace.page.software.title")}</h1>
          <p className="lead">{t("softwarePage.summary")}</p>
        </div>
        <div
          className="software-hero-index"
          aria-label={t("softwarePage.catalogOverview")}
        >
          <span>QEL / RESOURCE INDEX</span>
          <div>
            <strong>
              {softwareCategories.length.toString().padStart(2, "0")}
              <small>{t("softwarePage.categories")}</small>
            </strong>
            <strong>
              {softwareResources.length.toString().padStart(2, "0")}
              <small>{t("softwarePage.resources")}</small>
            </strong>
          </div>
        </div>
      </header>
      <section
        className="software-discovery"
        aria-label={t("softwarePage.browse")}
      >
        <label htmlFor="software-search" className="software-search">
          <Icon name="search" />
          <span className="software-sr-only">
            {t("softwarePage.searchLabel")}
          </span>
          <input
            id="software-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("softwarePage.searchPlaceholder")}
            autoComplete="off"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label={t("softwarePage.clearSearch")}
            >
              <Icon name="close" />
            </button>
          )}
          <span className="software-search-scope">
            {t("softwarePage.globalSearch")}
          </span>
        </label>
        <div
          className="software-category-control"
          role="group"
          aria-label={t("softwarePage.categoryLabel")}
        >
          {softwareCategories.map((c, i) => (
            <button
              key={c}
              type="button"
              data-category={c}
              aria-pressed={!search && category === c}
              title={
                search ? t("softwarePage.categoryClearsSearch") : undefined
              }
              onClick={() => selectCategory(c)}
              onKeyDown={(e) => {
                if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key))
                  return;
                e.preventDefault();
                const index =
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? 2
                      : (i + (e.key === "ArrowRight" ? 1 : -1) + 3) % 3;
                const next = softwareCategories[index]!;
                selectCategory(next);
                e.currentTarget.parentElement
                  ?.querySelector<HTMLButtonElement>(
                    `[data-category="${next}"]`,
                  )
                  ?.focus();
              }}
            >
              <span>{t(categoryKeys[c])}</span>
              <small>
                {softwareResources
                  .filter((r) => r.category === c)
                  .length.toString()
                  .padStart(2, "0")}
              </small>
            </button>
          ))}
        </div>
      </section>
      <div className="software-results-heading">
        <div>
          <span className="software-section-number">
            {search ? "ALL" : "0" + (softwareCategories.indexOf(category) + 1)}
          </span>
          <h2>
            {search
              ? t("softwarePage.searchResults")
              : t(categoryKeys[category])}
          </h2>
        </div>
        <p role="status" aria-live="polite">
          {t("softwarePage.resultCount", { count: results.length })}
          {search && <small>{t("softwarePage.allCategories")}</small>}
        </p>
      </div>
      {results.length ? (
        <section
          className="software-resource-grid"
          aria-label={t("softwarePage.resourceList")}
        >
          {results.map((r) => (
            <ResourceCard
              key={r.id}
              resource={r}
              expanded={expanded.has(r.id)}
              onToggle={() => toggle(r.id)}
              onTailscale={openTailscale}
            />
          ))}
        </section>
      ) : (
        <div className="software-empty">
          <Icon name="search" />
          <h3>{t("softwarePage.noResults")}</h3>
          <p>{t("softwarePage.noResultsHint")}</p>
          <button type="button" onClick={() => setQuery("")}>
            {t("softwarePage.clearSearch")}
          </button>
        </div>
      )}
      <aside className="software-access-note">
        <Icon name="shield" />
        <div>
          <strong>{t("softwarePage.accessTitle")}</strong>
          <p>{t("softwarePage.accessNotice")}</p>
        </div>
      </aside>
    </main>
  );
}
