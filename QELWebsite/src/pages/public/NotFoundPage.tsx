import { Link } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";

export function NotFoundPage() {
  const { t } = useI18n();
  return (
    <main className="page-main centered-page">
      <p aria-hidden="true" className="not-found-code">
        404
      </p>
      <h1>{t("public.notFoundTitle")}</h1>
      <p className="lead">{t("public.notFoundDescription")}</p>
      <Link className="text-link" to={routePaths.home}>
        {t("common.backHome")}
      </Link>
    </main>
  );
}
