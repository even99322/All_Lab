import { Link } from "react-router-dom";
import { Breadcrumb } from "../../components/navigation/Breadcrumb";
import { Icon } from "../../components/primitives/Icon";
import { pageIcons } from "../../routes/pageIcons";
import { usePageMotion } from "../../motion/usePageMotion";
import { useI18n } from "../../i18n/useI18n";
import {
  PUBLIC_PAGES,
  routePaths,
  type PublicPageId,
} from "../../routes/routeDefinitions";

type PublicPageProps = { pageId: Exclude<PublicPageId, "home"> };

export function PublicPage({ pageId }: PublicPageProps) {
  const motionRef = usePageMotion(pageId);
  const { t } = useI18n();
  const page = PUBLIC_PAGES.find((candidate) => candidate.id === pageId);
  if (!page) return null;

  const title = t(page.titleKey);
  return (
    <main ref={motionRef} className="page-main directory-page">
      <Breadcrumb
        items={[
          { label: t("public.page.home.title"), href: routePaths.home },
          { label: title },
        ]}
        label={t("navigation.breadcrumbLabel")}
        renderLink={(href, children) => <Link to={href}>{children}</Link>}
      />
      <header data-reveal className="directory-page__header">
        <p className="eyebrow">{t("common.previewStatus")}</p>
        <h1>{title}</h1>
        <p className="lead">{t(page.descriptionKey)}</p>
      </header>
      <section
        aria-label={title}
        className="page-preview-card compact-preview"
        data-reveal
      >
        <span className="page-preview-card__mark">
          <Icon name={pageIcons[pageId]} />
        </span>
        <h2>{t("public.contentPendingTitle")}</h2>
      </section>
    </main>
  );
}
