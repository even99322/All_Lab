import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";
import { setupPreview } from "../experimental-setup/config/previews";
import { useTheme } from "../../theme/useTheme";
import { overviewCounts, overviewEntries, professorProfile } from "./catalog";
import "./overview.css";

export function OverviewLinks({ imagery = false }: { imagery?: boolean }) {
  const { t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const previews: Record<string, string> = {
    equipment: setupPreview("instrument-dc", resolvedAppearance),
    interactive: setupPreview("assembly", resolvedAppearance),
    videos: setupPreview("instrument-vna", resolvedAppearance),
    software: "/software-logos/lab-log-viewer.png",
  };
  return (
    <div
      className={`overview-links${imagery ? " overview-links--visual" : ""}`}
    >
      {overviewEntries.map((entry, index) => (
        <Link
          className={`overview-entry overview-entry--${entry.id}`}
          key={entry.id}
          to={entry.path}
        >
          {imagery && (
            <img
              className="overview-entry-preview"
              src={previews[entry.id]}
              alt=""
              width="240"
              height="160"
              loading="lazy"
              decoding="async"
            />
          )}
          <span className="overview-entry-top" aria-hidden="true">
            <Icon name={entry.icon} />
            <small>0{index + 1}</small>
          </span>
          <h3>{t(entry.titleKey)}</h3>
          <p>{t(entry.descriptionKey)}</p>
          <span className="overview-entry-action">
            {t("overview.open")}
            <Icon name="arrow" />
          </span>
        </Link>
      ))}
    </div>
  );
}
export function OverviewStats() {
  const { t } = useI18n();
  return (
    <dl className="overview-stats">
      {(["software", "videos", "guides"] as const).map((key) => (
        <div key={key}>
          <dt>
            {t(
              `overview.count${key === "software" ? "Software" : key === "videos" ? "Videos" : "Guides"}`,
            )}
          </dt>
          <dd>{overviewCounts[key].toString()}</dd>
        </div>
      ))}
    </dl>
  );
}
export function ApparatusPreview({
  detail = false,
  priority = false,
  interactive = false,
}: {
  detail?: boolean;
  priority?: boolean;
  interactive?: boolean;
}) {
  const { t } = useI18n();
  const { resolvedAppearance } = useTheme();
  const [view, setView] = useState(detail ? "assembly" : "overview");
  return (
    <div className="overview-apparatus-frame" data-view={view}>
      {interactive && (
        <div
          className="overview-apparatus-views"
          role="group"
          aria-label={t("overview.previewViews")}
        >
          {(["overview", "assembly"] as const).map((item) => (
            <button
              type="button"
              key={item}
              aria-pressed={view === item}
              onClick={() => setView(item)}
            >
              {t(
                item === "overview"
                  ? "overview.previewWhole"
                  : "overview.previewDetail",
              )}
            </button>
          ))}
        </div>
      )}
      <Link to={routePaths.experimentalSetup} className="overview-apparatus">
        <figure>
          <div className="overview-apparatus-image">
            <img
              src={setupPreview(view, resolvedAppearance)}
              alt={t("overview.apparatusAlt")}
              width="1440"
              height="900"
              loading={priority ? "eager" : "lazy"}
              fetchPriority={priority ? "high" : "auto"}
              decoding="async"
            />
          </div>
          <figcaption>
            <span>
              <small>QEL / EXPERIMENTAL SETUP</small>
              <strong>{t("overview.apparatusTitle")}</strong>
              <span>{t("overview.apparatusCaption")}</span>
            </span>
            <Icon name="arrow" />
          </figcaption>
        </figure>
      </Link>
    </div>
  );
}
export function ProfessorOverview({ compact = false }: { compact?: boolean }) {
  const { locale, t } = useI18n();
  const { resolvedAppearance } = useTheme();
  return (
    <section
      className={`overview-professor${compact ? " overview-professor--compact" : ""}`}
      aria-labelledby="overview-professor-title"
    >
      <div>
        <h2 id="overview-professor-title">{professorProfile.name[locale]}</h2>
        <p className="overview-affiliation">
          {professorProfile.role[locale]} ·{" "}
          {professorProfile.affiliation?.[locale]}
        </p>
        <p>
          {compact
            ? t("overview.homeResearchSummary")
            : professorProfile.biography?.[locale]}
        </p>
        <Link className="editorial-text-link" to={routePaths.professor}>
          {t("overview.professorMore")} <Icon name="arrow" />
        </Link>
      </div>
      {compact && (
        <img
          className="overview-professor-portrait"
          src={`/people/professor-portrait-${resolvedAppearance}.png`}
          alt={t("peoplePage.professorPortraitAlt")}
          width="1254"
          height="1254"
          loading="lazy"
          decoding="async"
        />
      )}
      <div className="overview-topics">
        <h3>{t("overview.researchTopics")}</h3>
        <ul>
          {professorProfile.researchInterests?.map((topic) => (
            <li key={topic.en}>{topic[locale]}</li>
          ))}
        </ul>
        <Link className="editorial-text-link" to={routePaths.people}>
          {t("overview.peopleMore")} <Icon name="arrow" />
        </Link>
      </div>
    </section>
  );
}
