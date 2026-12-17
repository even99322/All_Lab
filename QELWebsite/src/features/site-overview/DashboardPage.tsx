import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { useI18n } from "../../i18n/useI18n";
import { usePageMotion } from "../../motion/usePageMotion";
import { routePaths } from "../../routes/routeDefinitions";
import { existingGuides, trainerEntrances } from "./catalog";
import {
  ApparatusPreview,
  OverviewLinks,
  OverviewStats,
} from "./OverviewBlocks";

export function DashboardPage() {
  const { locale, t } = useI18n();
  const motionRef = usePageMotion("workspace-overview-integrated");
  const zh = locale === "zh-TW";
  return (
    <main
      className="page-main workspace-page overview-dashboard"
      ref={motionRef}
    >
      <Breadcrumb
        items={[
          { label: t("public.page.home.title"), href: routePaths.home },
          { label: t("workspace.page.dashboard.title") },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header className="overview-dashboard-hero">
        <div>
          <h1>{t("workspace.page.dashboard.title")}</h1>
          <p className="lead">{t("workspace.page.dashboard.description")}</p>
          <Link className="editorial-text-link" to={routePaths.home}>
            {t("overview.visitorHome")} <Icon name="arrow" />
          </Link>
        </div>
        <OverviewStats />
      </header>
      <section className="overview-block" aria-labelledby="overview-start">
        <div className="overview-section-heading">
          <div>
            <h2 id="overview-start">{t("overview.startTitle")}</h2>
          </div>
          <span>{t("overview.ready")}</span>
        </div>
        <OverviewLinks />
      </section>
      <section
        className="overview-block overview-dashboard-learning"
        aria-labelledby="overview-learning"
      >
        <div>
          <h2 id="overview-learning">{t("overview.learningTitle")}</h2>
          <p>{t("overview.learningBody")}</p>
          <div className="overview-trainer-links">
            {trainerEntrances.map((item) => (
              <Link key={item.id} to={item.path}>
                {item.title}
                <Icon name="arrow" />
              </Link>
            ))}
          </div>
          <div className="overview-theory-note">
            <strong>{t("overview.theoryTitle")}</strong>
            <p>Transmission Dip Simulator · Physics Discovery Lab</p>
            <p>{t("overview.theoryBody")}</p>
            <Link
              className="editorial-text-link"
              to={routePaths.workspaceInteractiveLab}
            >
              {t("overview.exploreLab")} <Icon name="arrow" />
            </Link>
          </div>
        </div>
        <ApparatusPreview />
      </section>
      <section className="overview-block" aria-labelledby="overview-guides">
        <div className="overview-section-heading">
          <div>
            <h2 id="overview-guides">{t("overview.guidesTitle")}</h2>
          </div>
          <Link
            className="editorial-text-link"
            to={routePaths.workspaceSoftware}
          >
            {t("overview.allSoftware")} <Icon name="arrow" />
          </Link>
        </div>
        <div className="overview-guide-grid">
          {existingGuides.map((item) => (
            <a
              key={item.id}
              href={item.href}
              target="_blank"
              rel="noopener noreferrer"
            >
              <Icon name="book" />
              <span>
                <strong>
                  {zh ? item.resource.title : item.resource.titleEn}
                </strong>
                <small>{zh ? item.guide.label : item.guide.labelEn}</small>
              </span>
              <span className="overview-pdf">PDF ↗</span>
            </a>
          ))}
        </div>
        <p className="overview-network-note">
          <Icon name="shield" />
          {t("overview.networkNote")}
        </p>
      </section>
      <section
        className="overview-dashboard-more"
        aria-labelledby="overview-more"
      >
        <h2 id="overview-more">{t("overview.moreTitle")}</h2>
        <Link to={routePaths.workspaceResources}>
          {t("workspace.page.resources.title")}
          <Icon name="arrow" />
        </Link>
        <Link to={routePaths.people}>
          {t("public.page.people.title")}
          <Icon name="arrow" />
        </Link>
        <Link to={routePaths.professor}>
          {t("public.page.pi.title")}
          <Icon name="arrow" />
        </Link>
        <Link to={routePaths.about}>
          {t("public.page.about.title")}
          <Icon name="arrow" />
        </Link>
      </section>
    </main>
  );
}
