import { Link } from "react-router-dom";
import { routePaths } from "../routes/routeDefinitions";
import { Icon } from "../components/primitives/Icon";
import { useI18n } from "../i18n/useI18n";
import { AccountMenu } from "./AccountMenu";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { ThemeSwitcher } from "./ThemeSwitcher";

export function GlobalControls({
  profileSettings = false,
}: {
  profileSettings?: boolean;
}) {
  const { t } = useI18n();
  return (
    <div
      aria-label={t("common.globalControlsLabel")}
      className="header-controls"
      role="group"
    >
      <LanguageSwitcher />
      <ThemeSwitcher />
      {profileSettings ? (
        <AccountMenu />
      ) : (
        <Link
          to={routePaths.login}
          className="account-placeholder"
          aria-label={t("common.signIn")}
          title={t("common.signIn")}
        >
          <Icon name="user" />
        </Link>
      )}
    </div>
  );
}
