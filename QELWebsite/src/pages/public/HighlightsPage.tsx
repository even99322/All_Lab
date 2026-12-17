import { Link, Navigate, useLocation } from "react-router-dom";
import { HighlightCard } from "../../components/research/HighlightCard";
import { ResearchFeature } from "../../components/research/ResearchFeature";
import { researchHighlights } from "../../content/placeholders/research";
import { selectDisplayableContent } from "../../content/visibility";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";

/** Compatibility for bookmarks; the public navigation has one canonical entry. */
export function HighlightsPage() {
  const { search, hash } = useLocation();
  const params = new URLSearchParams(search);
  if (!params.has("view")) params.set("view", "highlights");
  return (
    <Navigate replace to={`${routePaths.publications}?${params}${hash}`} />
  );
}

export function ResearchHighlights() {
  const { t } = useI18n();
  const [featured, ...others] = selectDisplayableContent(
    researchHighlights,
  ).sort((a, b) => a.displayOrder - b.displayOrder);
  return (
    <>
      <h2>{t("public.page.highlights.title")}</h2>
      {featured ? (
        <>
          <ResearchFeature record={featured} />
          {others.length > 0 && (
            <div className="highlight-grid">
              {others.map((record) => (
                <HighlightCard key={record.id} record={record} />
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="lit-empty">
          <h3>{t("editorial.highlightsEmptyTitle")}</h3>
          <p>{t("editorial.highlightsEmptyBody")}</p>
          <Link to={routePaths.experimentalSetup}>{t("setup.openSetup")}</Link>
        </div>
      )}
      <details className="lit-highlight-standards">
        <summary>{t("editorial.highlightPendingTitle")}</summary>
        {(["Source", "Context", "Media"] as const).map((kind) => (
          <div key={kind}>
            <h3>{t(`editorial.highlight${kind}Title`)}</h3>
            <p>{t(`editorial.highlight${kind}Body`)}</p>
          </div>
        ))}
      </details>
    </>
  );
}
