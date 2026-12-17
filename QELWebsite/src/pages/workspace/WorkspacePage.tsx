import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { pageIcons } from "../../routes/pageIcons";
import { usePageMotion } from "../../motion/usePageMotion";
import { useI18n } from "../../i18n/useI18n";
import {
  routePaths,
  WORKSPACE_PAGES,
  type WorkspacePageId,
} from "../../routes/routeDefinitions";

type WorkspacePageProps = { pageId: WorkspacePageId };

export function WorkspacePage({ pageId }: WorkspacePageProps) {
  const motionRef = usePageMotion(pageId);
  const { t } = useI18n();
  const page = WORKSPACE_PAGES.find((candidate) => candidate.id === pageId);
  if (!page) return null;

  const title = t(page.titleKey);
  return (
    <main ref={motionRef} className="page-main workspace-page directory-page">
      <Breadcrumb
        items={[
          ...(pageId === "dashboard"
            ? []
            : [
                {
                  label: t("workspace.page.dashboard.title"),
                  href: routePaths.workspaceDashboard,
                },
              ]),
          { label: title },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header data-reveal className="directory-page__header">
        <p className="eyebrow">{t("workspace.eyebrow")}</p>
        <h1>{title}</h1>
        <p className="lead">{t(page.descriptionKey)}</p>
      </header>
      <section aria-label={t("workspace.accessLabel")} className="notice-card">
        <span className="notice-icon">
          <Icon name="shield" />
        </span>
        <div>
          <h2>{t("workspace.authNotice")}</h2>
        </div>
      </section>
      <section
        aria-label={title}
        className="page-preview-card compact-preview"
        data-reveal
      >
        <span className="page-preview-card__mark">
          <Icon name={pageIcons[pageId]} />
        </span>
        <h2>{t("public.contentPendingTitle")}</h2>
        {pageId === "interactiveLab" && (
          <Link
            className="editorial-text-link"
            to={routePaths.experimentalSetup}
          >
            {t("setup.openSetup")} <Icon name="arrow" />
          </Link>
        )}
      </section>
    </main>
  );
}
